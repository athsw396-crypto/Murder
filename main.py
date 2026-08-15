import telebot
import os
import random
import threading
from collections import Counter
from flask import Flask, request
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

TOKEN = os.environ.get("BOT_TOKEN")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL")
bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

# --- قواعد وبيانات اللعبة ---
WEAPONS = [
    "سكين مطبخ", "مسدس", "حبل", "سم فئران", "وسادة", "مضرب بيسبول", "صخرة", "سلك كهربائي",
    "فأس", "مقص", "زجاجة مكسورة", "مطرقة", "حقيبة ثقيلة", "مكواة", "غاز سام", "إبرة ملوثة",
    "عصا خشبية", "مشرط طبي", "دبوس شعر", "شاحن جوال"
]

EVIDENCE = [
    "قفاز ممزق", "نظارة مكسورة", "رسالة غامضة", "ساعة يد", "تذكرة سفر", "خاتم", "عطر",
    "بقعة دم", "شعرة", "بصمة حذاء", "منديل", "محفظة", "كوب قهوة", "فاتورة بقالة",
    "مفتاح سيارة", "سماعة بلوتوث", "روج (أحمر شفاه)", "قلم حبر", "زر قميص", "قطعة قماش"
]

HINTS_CATEGORIES = {
    1: ("موقع القتل", ["غرفة النوم", "الحمام", "المطبخ", "مكان العمل", "مكان عام", "مكان مهجور"]),
    2: ("سبب الوفاة / الإصابة", ["نزيف حاد", "تسمم مباغت", "اختناق", "مرض مزمن مفاجئ", "صدمة أو ضربة قوية"]),
    3: ("الأدلة المتروكة", ["بقعة دم", "أثر حذاء", "خاتم أو إكسسوار", "منديل ورقي", "زر قميص مقطوع"]),
    4: ("دافع الجريمة", ["انتقام قديم", "طمع ورث", "غيرة وحسد", "خلاف مالي", "إخفاء سر خطير"]),
    5: ("أدلة الشاهد / ملاحظات إضافية", ["صوت عراك خفيف", "رائحة غريبة", "شخص مريب هارب", "توقيت مشبوه", "باب مفتوح"])
}

games = {}

def get_game(chat_id):
    if chat_id not in games:
        games[chat_id] = {
            "is_playing": False, "players": {}, "reg_msg_id": None, "killer_id": None,
            "partner_id": None, "witness_id": None, "crime_details": {"weapon": None, "evidence": None},
            "current_round": 0, "pending_vote": {}
        }
    return games[chat_id]

def safe_send(chat_id, text, reply_markup=None):
    try:
        return bot.send_message(chat_id, text, reply_markup=reply_markup, parse_mode="Markdown")
    except:
        return None

# ==========================================
# 1. أوامر التسجيل والبدء
# ==========================================
@bot.message_handler(commands=['new_game'])
def start_registration(message):
    chat_id = message.chat.id
    g = get_game(chat_id)
    
    if g["is_playing"] or len(g["players"]) > 0:
        bot.reply_to(message, "⚠️ توجد لعبة قائمة بالفعل أو غرفة تسجيل مفتوحة!")
        return

    g["players"].clear()
    g["current_round"] = 0
    g["pending_vote"].clear()

    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول للعبة 🟢", callback_data="join"),
               InlineKeyboardButton("خروج 🔴", callback_data="leave"))

    msg = bot.send_message(chat_id, "💀 **جريمة جديدة على وشك الحدوث!**\nالحد الأدنى للبدء: 5 لاعبين.\n(لإلغاء اللعبة اكتبوا /stop_game)\n\nاللاعبون المسجلين (0):\n", reply_markup=markup)
    g["reg_msg_id"] = msg.message_id
    try: bot.pin_chat_message(chat_id, msg.message_id)
    except: pass

@bot.message_handler(commands=['stop_game', 'stop'])
def stop_game_command(message):
    chat_id = message.chat.id
    g = get_game(chat_id)

    if not g["is_playing"] and len(g["players"]) == 0:
        return bot.reply_to(message, "ما فيه لعبة شغالة أساساً!")

    try:
        if g.get("reg_msg_id"): bot.unpin_chat_message(chat_id, g["reg_msg_id"])
    except: pass

    games[chat_id] = {"is_playing": False, "players": {}, "reg_msg_id": None, "killer_id": None, "partner_id": None, "witness_id": None, "crime_details": {"weapon": None, "evidence": None}, "current_round": 0, "pending_vote": {}}
    bot.reply_to(message, "🛑 **تم إلغاء اللعبة وتصفير الغرفة بنجاح!**")

@bot.callback_query_handler(func=lambda call: call.data in ["join", "leave"])
def handle_registration(call):
    chat_id = call.message.chat.id
    g = get_game(chat_id)
    if g["is_playing"]: return bot.answer_callback_query(call.id, "اللعبة بدأت بالفعل!")

    uid, user_name = call.from_user.id, call.from_user.first_name
    if call.data == "join":
        if uid not in g["players"]: g["players"][uid] = {"name": user_name, "role": "محقق", "weapons": [], "evidence": []}
    elif call.data == "leave" and uid in g["players"]:
        del g["players"][uid]

    players_list = "\n".join([f"- {p['name']}" for p in g["players"].values()])
    text = f"💀 **جريمة جديدة على وشك الحدوث!**\nاللاعبون المسجلين ({len(g['players'])}):\n{players_list}\n\nلبدء اللعبة اكتبي /start_game"
    
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول للعبة 🟢", callback_data="join"), InlineKeyboardButton("خروج 🔴", callback_data="leave"))
    try: bot.edit_message_text(text, chat_id, g["reg_msg_id"], reply_markup=markup)
    except: pass

@bot.message_handler(commands=['start_game'])
def start_game(message):
    chat_id = message.chat.id
    g = get_game(chat_id)

    if g["is_playing"]: return bot.send_message(chat_id, "⚠️ اللعبة قائمة بالفعل!")
    if len(g["players"]) < 5: return bot.send_message(chat_id, "يجب أن يكون 5 لاعبين على الأقل لبدء اللعبة!")

    players_list = list(g["players"].keys())
    random.shuffle(players_list)

    g["killer_id"] = players_list[0]
    g["players"][g["killer_id"]]["role"] = "قاتل"

    if len(players_list) >= 6:
        g["partner_id"], g["witness_id"] = players_list[1], players_list[2]
        g["players"][g["partner_id"]]["role"] = "شريك"
        g["players"][g["witness_id"]]["role"] = "شاهد عيان"
        investigators = players_list[3:]
    else:
        g["partner_id"] = g["witness_id"] = None
        investigators = players_list[1:]

    for uid in investigators: g["players"][uid]["role"] = "محقق"

    needed_cards = len(players_list) * 4
    shuffled_weapons = random.sample(WEAPONS, min(needed_cards, len(WEAPONS)))
    shuffled_evidence = random.sample(EVIDENCE, min(needed_cards, len(EVIDENCE)))

    failed_users = []
    card_idx = 0
    for uid in players_list:
        p_weapons = shuffled_weapons[card_idx : card_idx + 4]
        p_evidence = shuffled_evidence[card_idx : card_idx + 4]
        card_idx += 4

        g["players"][uid]["weapons"] = p_weapons
        g["players"][uid]["evidence"] = p_evidence

        role_desc = f"دورك هو: **{g['players'][uid]['role']}** 🤫\n\n🔪 أسلحتك:\n" + ", ".join(p_weapons) + "\n\n🩸 أدلتك:\n" + ", ".join(p_evidence)
        if g['players'][uid]['role'] == "شاهد عيان": role_desc += f"\n\n👀 معلومة الشاهد: القاتل هو ({g['players'][g['killer_id']]['name']})!"
        elif g['players'][uid]['role'] == "شريك": role_desc += f"\n\n🤝 معلومة الشريك: القاتل هو ({g['players'][g['killer_id']]['name']})!"

        if safe_send(uid, role_desc) is None: failed_users.append(g["players"][uid]["name"])

    # لوجيك إجهاض اللعبة لو فيه بنات ما فتحوا خاص
    if failed_users:
        names_str = "، ".join(failed_users)
        bot.send_message(chat_id, f"⚠️ **تنبيه:** لم تستطع الآتية أسمائهن استلام البطاقات:\n**{names_str}**\n\n❌ **تم إيقاف بدء اللعبة مؤقتاً!**\nرجاءً افتحن الخاص واكتبن أي شيء للبوت، ثم اكتبن /start_game مرة أخرى!")
        return # نوقف هنا تماماً ولا نكمل

    try:
        if g["reg_msg_id"]: bot.unpin_chat_message(chat_id, g["reg_msg_id"])
    except: pass
    g["is_playing"] = True

    bot.send_message(chat_id, "🚨 **أغلقوا الأبواب! وقعت الجريمة!**\nالقاتل يختار سلاحه ودليله بالخاص الآن...")
    prompt_killer_selection(chat_id, g["killer_id"])

# ==========================================
# 2. اختيارات القاتل (بالأرقام لتفادي التعليق)
# ==========================================
def prompt_killer_selection(chat_id, killer_id):
    g = get_game(chat_id)
    markup = InlineKeyboardMarkup(row_width=2)
    for w in g["players"][killer_id]["weapons"]:
        w_idx = WEAPONS.index(w)
        markup.add(InlineKeyboardButton(w, callback_data=f"kw_{chat_id}_{w_idx}"))
    safe_send(killer_id, "أنتِ القاتل 🔪!\nاختاري **سلاح الجريمة** من بطاقاتك:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("kw_") or call.data.startswith("ke_"))
def handle_killer_choices(call):
    parts = call.data.split("_")
    chat_id, item_idx = int(parts[1]), int(parts[2])
    g = get_game(chat_id)

    if call.from_user.id != g["killer_id"]: return bot.answer_callback_query(call.id, "هذا الاختيار للقاتل فقط!", show_alert=True)

    if call.data.startswith("kw_"):
        weapon = WEAPONS[item_idx]
        g["crime_details"]["weapon"] = weapon
        markup = InlineKeyboardMarkup(row_width=2)
        for e in g["players"][call.from_user.id]["evidence"]:
            e_idx = EVIDENCE.index(e)
            markup.add(InlineKeyboardButton(e, callback_data=f"ke_{chat_id}_{e_idx}"))
        try: bot.edit_message_text(f"اخترتِ السلاح: {weapon} 🔪\nالآن اختاري **الدليل الساقط**:", call.message.chat.id, call.message.message_id, reply_markup=markup)
        except: pass

    elif call.data.startswith("ke_"):
        evidence = EVIDENCE[item_idx]
        g["crime_details"]["evidence"] = evidence
        try: bot.edit_message_text(f"تم تسجيل جريمتك ✅\nالسلاح: {g['crime_details']['weapon']}\nالدليل: {evidence}", call.message.chat.id, call.message.message_id)
        except: pass
        bot.send_message(chat_id, "🕵️‍♂️ **بدأت التحقيقات الرسمية!**\nالطبيب الشرعي يبدأ الجولة الأولى...")
        start_round(chat_id, 1)

# ==========================================
# 3. نظام الجولات والتايمر
# ==========================================
def start_round(chat_id, round_num):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    g["current_round"] = round_num

    if round_num > 5: return start_final_round(chat_id)

    cat_name, options = HINTS_CATEGORIES[round_num]
    bot.send_message(chat_id, f"🩺 **[الجولة رقم {round_num}] تقرير الطبيب الشرعي:**\n- {cat_name}: **{random.choice(options)}**\n\n⏳ أمامكم 7 دقائق للتفكير والتشاور.")

    def timer_callback():
        g_current = get_game(chat_id)
        # حماية التايمر: يتأكد أن اللعبة ما زالت شغالة ولم يتم إيقافها أو الانتقال لجولة أخرى
        if not g_current["is_playing"] or g_current["current_round"] != round_num: return
        
        if round_num < 3:
            bot.send_message(chat_id, "⏳ انتهت الـ 7 دقائق، ننتقل للجولة التالية...")
            start_round(chat_id, round_num + 1)
        else:
            prompt_vote_question(chat_id)

    threading.Timer(420, timer_callback).start()

def prompt_vote_question(chat_id):
    if not get_game(chat_id)["is_playing"]: return
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("نعم 🛑 (بدء التصويت)", callback_data=f"vote_yes_{chat_id}"),
               InlineKeyboardButton("لا ⏩ (إكمال التلميحات)", callback_data=f"vote_no_{chat_id}"))
    bot.send_message(chat_id, "🕵️‍♀️ **انتهت الـ 7 دقائق.**\nهل ترغبون في توجيه الاتهام الرسمي الآن؟", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("vote_"))
def handle_vote_decision(call):
    chat_id = int(call.data.split("_")[2])
    g = get_game(chat_id)
    if not g["is_playing"]: return
    if call.from_user.id not in g["players"]: return bot.answer_callback_query(call.id, "للاعبين فقط!", show_alert=True)

    try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
    except: pass

    if "yes" in call.data:
        start_triple_voting(chat_id, is_final=False)
    else:
        bot.send_message(chat_id, "تم اختيار الاستمرار. ننتظر الجولة التالية...")
        start_round(chat_id, g["current_round"] + 1)

# ==========================================
# 4. نظام التصويت الثلاثي المستعاد
# ==========================================
def start_triple_voting(chat_id, is_final=False):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    g["pending_vote"] = {"suspects": {}, "weapons": {}, "evidence": {}, "is_final": is_final}
    
    markup = InlineKeyboardMarkup(row_width=2)
    for uid, p in g["players"].items():
        markup.add(InlineKeyboardButton(p['name'], callback_data=f"vs_{chat_id}_{uid}"))

    bot.send_message(chat_id, "🗳️ **التصويت (1/3): من هو القاتل؟**\nأمامكم دقيقة ونصف لاختيار المشتبه به:", reply_markup=markup)
    threading.Timer(90, lambda: process_suspect_vote(chat_id)).start()

@bot.callback_query_handler(func=lambda call: call.data.startswith("vs_") or call.data.startswith("vw_") or call.data.startswith("ve_"))
def collect_votes(call):
    parts = call.data.split("_")
    chat_id = int(parts[1])
    g = get_game(chat_id)
    if not g["is_playing"]: return
    
    uid = call.from_user.id
    if uid not in g["players"]: return bot.answer_callback_query(call.id, "للاعبين فقط!")

    if call.data.startswith("vs_"):
        g["pending_vote"]["suspects"][uid] = int(parts[2])
        bot.answer_callback_query(call.id, "تم تسجيل صوتك للمشتبه به!")
    elif call.data.startswith("vw_"):
        g["pending_vote"]["weapons"][uid] = int(parts[2])
        bot.answer_callback_query(call.id, "تم تسجيل صوتك للسلاح!")
    elif call.data.startswith("ve_"):
        g["pending_vote"]["evidence"][uid] = int(parts[2])
        bot.answer_callback_query(call.id, "تم تسجيل صوتك للدليل!")

def process_suspect_vote(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"] or "suspects" not in g["pending_vote"]: return
    
    votes = g["pending_vote"]["suspects"]
    if not votes: return bot.send_message(chat_id, "⏰ انتهى الوقت ولم تصوت أي محققة! تستمر اللعبة...")
        
    top_suspect_id = Counter(votes.values()).most_common(1)[0][0]
    g["pending_vote"]["chosen_suspect"] = top_suspect_id
    bot.send_message(chat_id, f"🎯 المشتبه به الأغلبية: **{g['players'][top_suspect_id]['name']}**\n\nننتقل للسلاح...")
    
    markup = InlineKeyboardMarkup(row_width=2)
    for i, w in enumerate(WEAPONS[:14]): # عرض أول 14 سلاح كخيارات
        markup.add(InlineKeyboardButton(w, callback_data=f"vw_{chat_id}_{i}"))
    bot.send_message(chat_id, "🗳️ **التصويت (2/3): سلاح الجريمة؟**\n(دقيقة ونصف):", reply_markup=markup)
    threading.Timer(90, lambda: process_weapon_vote(chat_id)).start()

def process_weapon_vote(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"] or "weapons" not in g["pending_vote"]: return
    votes = g["pending_vote"]["weapons"]
    top_w_idx = Counter(votes.values()).most_common(1)[0][0] if votes else 0
    g["pending_vote"]["chosen_weapon"] = WEAPONS[top_w_idx]
    bot.send_message(chat_id, f"🔪 السلاح المختار: **{WEAPONS[top_w_idx]}**\n\nننتقل للدليل...")
    
    markup = InlineKeyboardMarkup(row_width=2)
    for i, e in enumerate(EVIDENCE[:14]):
        markup.add(InlineKeyboardButton(e, callback_data=f"ve_{chat_id}_{i}"))
    bot.send_message(chat_id, "🗳️ **التصويت (3/3): الدليل المتروك؟**\n(دقيقة ونصف):", reply_markup=markup)
    threading.Timer(90, lambda: evaluate_final_accusation(chat_id)).start()

def evaluate_final_accusation(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    votes = g["pending_vote"]["evidence"]
    top_e_idx = Counter(votes.values()).most_common(1)[0][0] if votes else 0
    g["pending_vote"]["chosen_evidence"] = EVIDENCE[top_e_idx]

    c_sus = g["pending_vote"]["chosen_suspect"]
    c_wea = g["pending_vote"]["chosen_weapon"]
    c_evi = g["pending_vote"]["chosen_evidence"]

    bot.send_message(chat_id, f"🔍 **نتيجة الاتهام:**\nالمشتبه به: {g['players'][c_sus]['name']}\nالسلاح: {c_wea}\nالدليل: {c_evi}")

    if c_sus == g["killer_id"] and c_wea == g["crime_details"]["weapon"] and c_evi == g["crime_details"]["evidence"]:
        trigger_witness_guess_opportunity(chat_id)
    else:
        if g["pending_vote"].get("is_final"):
            bot.send_message(chat_id, f"❌ **اتهام خاطئ ونهائي!**\nفاز القاتل: {g['players'][g['killer_id']]['name']}!\nالسلاح: {g['crime_details']['weapon']}\nالدليل: {g['crime_details']['evidence']}")
            games[chat_id] = {"is_playing": False, "players": {}}
        else:
            bot.send_message(chat_id, "❌ **الاتهام خاطئ!** ضاعت الفرصة، تستمر الجولات...")
            start_round(chat_id, g["current_round"] + 1)

def trigger_witness_guess_opportunity(chat_id):
    g = get_game(chat_id)
    bot.send_message(chat_id, "✅ **تطابق تام!**\nفرصة القاتل والشريك لإنقاذ أنفسهم بمعرفة (شاهد العيان) بالخاص!")
    
    if not g["witness_id"]:
        bot.send_message(chat_id, "🎉 **فاز المحققون!** لا يوجد شاهد عيان لتصفيته.")
        games[chat_id] = {"is_playing": False, "players": {}}
        return

    markup = InlineKeyboardMarkup(row_width=2)
    for uid, p in g["players"].items():
        if p["role"] not in ["قاتل", "شريك"]:
            markup.add(InlineKeyboardButton(p['name'], callback_data=f"wit_{chat_id}_{uid}"))

    safe_send(g["killer_id"], "فرصة أخيرة! من هو الشاهد؟", reply_markup=markup)
    if g["partner_id"]: safe_send(g["partner_id"], "فرصة أخيرة! من هو الشاهد؟", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("wit_"))
def handle_witness_guess(call):
    chat_id = int(call.data.split("_")[1])
    g = get_game(chat_id)
    if not g["is_playing"] or call.from_user.id not in [g["killer_id"], g["partner_id"]]: return
    
    guessed_id = int(call.data.split("_")[2])
    if guessed_id == g["witness_id"]:
        bot.send_message(chat_id, f"🔥 **صدمة!** كشف القاتل الشاهد ({g['players'][guessed_id]['name']}) وقام بتصفيته! فاز القاتل!")
    else:
        bot.send_message(chat_id, "❌ **فشل القاتل!** فاز المحققون بانتصار ساحق!")
    games[chat_id] = {"is_playing": False, "players": {}}

def start_final_round(chat_id):
    bot.send_message(chat_id, "⚡ **الجولة الحاسمة!** التصويت الإجباري يبدأ الآن.")
    start_triple_voting(chat_id, is_final=True)

# ==========================================
# 5. السيرفر والتشغيل
# ==========================================
@app.route(f'/{TOKEN}', methods=['POST'])
def get_message():
    json_str = request.get_data().decode('UTF-8')
    update = telebot.types.Update.de_json(json_str)
    bot.process_new_updates([update])
    return "!", 200

@app.route('/')
def home():
    return "البوت يعمل بنظام Webhook ومستعد للتحقيق!"

if __name__ == "__main__":
    bot.remove_webhook()
    bot.set_webhook(url=WEBHOOK_URL + TOKEN)
    app.run(host='0.0.0.0', port=int(os.environ.get("PORT", 8080)))
