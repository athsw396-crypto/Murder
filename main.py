import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import random
import os
import threading
from flask import Flask
from threading import Thread

# ==========================================
# 1. إعدادات خادم الويب (Render Ports)
# ==========================================
app = Flask(__name__)

@app.route('/')
def home():
    return "البوت الاحترافي لألعاب الجريمة شغال!"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

# ==========================================
# 2. الإعدادات الأساسية للبوت
# ==========================================
TOKEN = os.environ.get("BOT_TOKEN") 
bot = telebot.TeleBot(TOKEN)

# ==========================================
# 3. القواعد والبيانات
# ==========================================
WEAPONS = [
    "سكين مطبخ", "مسدس", "حبل", "سم فئران", "وسادة", "مضرب بيسبول", "صخرة", "سلك كهربائي",
    "فأس", "مقص", "زجاجة مكسورة", "مطرقة", "حقيبة ثقيلة", "مكواة", "غاز سام", "إبرة ملوثة",
    "عصا خشبية", "مشرط طبي", "دبوس شعر", "شاحن جوال"
]

EVIDENCE = [
    "قفاز ممزق", "نظارة مكسورة", "رسالة غامضة", "ساعة يد", "تذكرة سفر", "خاتم", "عطر",
    "بقعة دم", "شعرة", "بصمة حذاء", "منديل", "محفظة", "كوب قهوة", "فاتورة بقالة",
    "مفتاح سيارة", "سماعة بلوتوث", "روج (أحمر شفاه)", "قلم hبر", "زر قميص", "قطعة قماش"
]

HINTS_CATEGORIES = {
    1: ("موقع القتل", ["غرفة النوم", "الحمام", "المطبخ", "مكان العمل", "مكان عام", "مكان مهجور"]),
    2: ("سبب الوفاة / الإصابة", ["نزيف حاد", "تسمم مباغت", "اختناق", "مرض مزمن مفاجئ", "صدمة أو ضربة قوية"]),
    3: ("الأدلة المتروكة", ["بقعة دم", "أثر حذاء", "خاتم أو إكسسوار", "منديل ورقي", "زر قميص مقطوع"]),
    4: ("دافع الجريمة", ["انتقام قديم", "طمع ورث", "غيرة وحسد", "خلاف مالي", "إخفاء سر خطير"]),
    5: ("أدلة الشاهد / ملاحظات إضافية", ["صوت عراك خفيف", "رائحة غريبة", "شخص مريب هارب", "توقيت مشبوه", "باب مفتوح"])
}

# قاموس القروبات المستقل تماماً (مثل نظام المافيا الاحترافي)
# games[chat_id] = { "is_playing": bool, "players": {}, "killer_id": ..., etc }
games = {}

def get_game(chat_id):
    if chat_id not in games:
        games[chat_id] = {
            "is_playing": False,
            "players": {},
            "reg_msg_id": None,
            "killer_id": None,
            "partner_id": None,
            "witness_id": None,
            "crime_details": {"weapon": None, "evidence": None},
            "current_round": 0,
            "pending_vote": {}
        }
    return games[chat_id]

# ==========================================
# 4. الأوامر الرئيسية (مع التحقق الصارم مثل المافيا)
# ==========================================
@bot.message_handler(commands=['new_game'])
def start_registration(message):
    chat_id = message.chat.id
    g = get_game(chat_id)

    if g["is_playing"] or len(g["players"]) > 0:
        bot.reply_to(message, "⚠️ توجد لعبة قائمة بالفعل أو غرفة تسجيل مفتوحة في هذه المجموعة!\nإذا أردتم إلغاءها، اكتشفوا الأمر بـ /stop_game")
        return

    g["players"].clear()
    g["current_round"] = 0
    g["pending_vote"].clear()

    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول للعبة 🟢", callback_data="join"),
               InlineKeyboardButton("خروج 🔴", callback_data="leave"))

    msg = bot.send_message(chat_id, "💀 **جريمة جديدة على وشك الحدوث!**\n\nالبوت هو الطبيب الشرعي 👨‍⚕️.\nالحد الأدنى للبدء: 5 لاعبين.\n(لإلغاء اللعبة اكتبوا /stop_game)\n\nاللاعبون المسجلين (0):\n", reply_markup=markup)
    g["reg_msg_id"] = msg.message_id
    try: bot.pin_chat_message(chat_id, msg.message_id)
    except: pass

@bot.message_handler(commands=['stop_game', 'stop'])
def stop_game_command(message):
    chat_id = message.chat.id
    g = get_game(chat_id)

    if not g["is_playing"] and len(g["players"]) == 0:
        bot.reply_to(message, "ما فيه لعبة شغالة أساساً في هذه المجموعة!")
        return

    try:
        if g["reg_msg_id"]:
            bot.unpin_chat_message(chat_id, g["reg_msg_id"])
            bot.delete_message(chat_id, g["reg_msg_id"])
    except:
        pass

    # حذف بيانات هذه المجموعة بالكامل
    games[chat_id] = {
        "is_playing": False, "players": {}, "reg_msg_id": None,
        "killer_id": None, "partner_id": None, "witness_id": None,
        "crime_details": {"weapon": None, "evidence": None}, "current_round": 0, "pending_vote": {}
    }

    bot.send_message(chat_id, "🛑 **تم إلغاء اللعبة وتصفير الغرفة بنجاح!**\nيمكنكم فتح غرفة جديدة بـ /new_game ✨")

@bot.callback_query_handler(func=lambda call: call.data in ["join", "leave"])
def handle_registration(call):
    chat_id = call.message.chat.id
    g = get_game(chat_id)

    if g["is_playing"]:
        bot.answer_callback_query(call.id, "التسجيل مغلق، اللعبة بدأت بالفعل!")
        return

    user_id = call.from_user.id
    user_name = call.from_user.first_name

    if call.data == "join":
        if user_id not in g["players"]:
            g["players"][user_id] = {"name": user_name, "role": "محقق", "weapons": [], "evidence": []}
            bot.answer_callback_query(call.id, "تم تسجيلك كمحقق بنجاح! 🕵️‍♀️")
        else:
            bot.answer_callback_query(call.id, "أنتِ مسجلة بالفعل!")
            return
    elif call.data == "leave":
        if user_id in g["players"]:
            del g["players"][user_id]
            bot.answer_callback_query(call.id, "تم خروجك من اللعبة.")
        else:
            bot.answer_callback_query(call.id, "أنتِ غير مسجلة أصلاً!")
            return

    players_list = "\n".join([f"- {p['name']}" for p in g["players"].values()])
    text = f"💀 **جريمة جديدة على وشك الحدوث!**\n\nالبوت هو الطبيب الشرعي 👨‍⚕️.\nاللاعبون المسجلين ({len(g['players'])}):\n{players_list}\n\nلبدء اللعبة (عند الوصول لـ 5 لاعبين فأكثر) اكتبي /start_game"
    
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول للعبة 🟢", callback_data="join"),
               InlineKeyboardButton("خروج 🔴", callback_data="leave"))
    try:
        bot.edit_message_text(text, chat_id=chat_id, message_id=g["reg_msg_id"], reply_markup=markup)
    except:
        pass

@bot.message_handler(commands=['start_game'])
def start_game(message):
    chat_id = message.chat.id
    g = get_game(chat_id)

    if g["is_playing"]:
        bot.send_message(chat_id, "⚠️ اللعبة قائمة بالفعل في هذه المجموعة!")
        return

    num_players = len(g["players"])
    if num_players < 5:
        bot.send_message(chat_id, f"عذراً، العدد الحالي ({num_players})، ويجب أن يكون 5 لاعبين على الأقل لبدء اللعبة!")
        return

    g["is_playing"] = True
    try: bot.unpin_chat_message(chat_id, g["reg_msg_id"])
    except: pass

    bot.send_message(chat_id, "🚨 **أغلقوا الأبواب! وقعت الجريمة!**\nالبوت (الطبيب الشرعي) يستعد لفحص مسرح الجريمة وتوزيع الأدوار بالخاص... ⏳")

    players_list = list(g["players"].keys())
    random.shuffle(players_list)

    g["killer_id"] = players_list[0]
    g["players"][g["killer_id"]]["role"] = "قاتل"

    if num_players >= 6:
        g["partner_id"] = players_list[1]
        g["witness_id"] = players_list[2]
        g["players"][g["partner_id"]]["role"] = "شريك"
        g["players"][g["witness_id"]]["role"] = "شاهد عيان"
        investigators = players_list[3:]
    else:
        g["partner_id"] = None
        g["witness_id"] = None
        investigators = players_list[1:]

    for uid in investigators:
        g["players"][uid]["role"] = "محقق"

    needed_cards = len(players_list) * 4
    shuffled_weapons = random.sample(WEAPONS, min(needed_cards, len(WEAPONS)))
    shuffled_evidence = random.sample(EVIDENCE, min(needed_cards, len(EVIDENCE)))

    card_idx = 0
    for uid in players_list:
        p_weapons = shuffled_weapons[card_idx : card_idx + 4]
        p_evidence = shuffled_evidence[card_idx : card_idx + 4]
        card_idx += 4

        g["players"][uid]["weapons"] = p_weapons
        g["players"][uid]["evidence"] = p_evidence

        role_desc = f"دورك هو: **{g['players'][uid]['role']}** 🤫\n\n🔪 أسلحتك:\n" + ", ".join(p_weapons) + "\n\n🩸 أدلتك:\n" + ", ".join(p_evidence)
        if g['players'][uid]['role'] == "شاهد عيان":
            role_desc += f"\n\n👀 معلومة الشاهد: القاتل هو ({g['players'][g['killer_id']]['name']})!"
        elif g['players'][uid]['role'] == "شريك":
            role_desc += f"\n\n🤝 معلومة الشريك: القاتل هو ({g['players'][g['killer_id']]['name']})!"

        try:
            bot.send_message(uid, role_desc, parse_mode="Markdown")
        except:
            bot.send_message(chat_id, f"تنبيه: يجب على {g['players'][uid]['name']} مراسلة البوت بالخاص أولاً لتصلهم البطاقات!")

    prompt_killer_selection(chat_id, g["killer_id"])

# ==========================================
# 5. اختيار القاتل لجريمته بالخاص
# ==========================================
def prompt_killer_selection(chat_id, killer_id):
    g = get_game(chat_id)
    weapons = g["players"][killer_id]["weapons"]
    markup = InlineKeyboardMarkup(row_width=2)
    for w in weapons:
        markup.add(InlineKeyboardButton(w, callback_data=f"k_weapon_{chat_id}_{w}"))
    bot.send_message(killer_id, "أنتِ القاتل 🔪!\nاختاري **سلاح الجريمة** من بطاقاتك:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("k_weapon_") or call.data.startswith("k_evidence_"))
def handle_killer_choices(call):
    uid = call.from_user.id
    parts = call.data.split("_")
    chat_id = int(parts[2])
    g = get_game(chat_id)

    if uid != g["killer_id"]:
        bot.answer_callback_query(call.id, "هذا الاختيار للقاتل فقط!", show_alert=True)
        return

    if "k_weapon_" in call.data:
        weapon = "_".join(parts[3:])
        g["crime_details"]["weapon"] = weapon
        bot.edit_message_text(f"اخترتِ السلاح: {weapon} 🔪\n\nالآن اختاري **الدليل الساقط** من بطاقاتك:", chat_id=uid, message_id=call.message.message_id)
        
        evidence = g["players"][uid]["evidence"]
        markup = InlineKeyboardMarkup(row_width=2)
        for e in evidence:
            markup.add(InlineKeyboardButton(e, callback_data=f"k_evidence_{chat_id}_{e}"))
        bot.edit_message_reply_markup(chat_id=uid, message_id=call.message.message_id, reply_markup=markup)

    elif "k_evidence_" in call.data:
        evidence = "_".join(parts[3:])
        g["crime_details"]["evidence"] = evidence
        bot.edit_message_text(f"تم تسجيل جريمتك بنجاح ✅\nالسلاح: {g['crime_details']['weapon']}\nالدليل: {evidence}", chat_id=uid, message_id=call.message.message_id)
        
        bot.send_message(chat_id, "🕵️‍♂️ **بدأت التحقيقات الرسمية!**\nالطبيب الشرعي (البوت) يبدأ الآن الجولة الأولى من التلميحات...")
        start_round(chat_id, 1)

# ==========================================
# 6. نظام الجولات والتايمر لكل قروب
# ==========================================
def start_round(chat_id, round_num):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    g["current_round"] = round_num

    if round_num > 5:
        start_final_round(chat_id)
        return

    cat_name, options = HINTS_CATEGORIES[round_num]
    chosen_hint = random.choice(options)

    bot.send_message(chat_id, f"🩺 **[الجولة رقم {round_num}] تقرير الطبيب الشرعي:**\n- {cat_name}: **{chosen_hint}**\n\n⏳ أمامكم 7 دقائق للتفكير والتشاور قبل سؤال الاتهام.")

    timer = threading.Timer(420, lambda: prompt_vote_question(chat_id))
    timer.start()

def prompt_vote_question(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("نعم 🛑 (بدء التصويت)", callback_data=f"vote_yes_{chat_id}"),
               InlineKeyboardButton("لا ⏩ (إكمال التلميحات)", callback_data=f"vote_no_{chat_id}"))
    
    bot.send_message(chat_id, "🕵️‍♀️ **انتهت الـ 7 دقائق أو ترغبون بالقرار؟**\nهل ترغبون في توجيه الاتهام الرسمي الآن؟", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("vote_yes_") or call.data.startswith("vote_no_"))
def handle_vote_decision(call):
    parts = call.data.split("_")
    action = parts[0]
    chat_id = int(parts[2])
    g = get_game(chat_id)

    if not g["is_playing"]: return
    if call.from_user.id not in g["players"]:
        bot.answer_callback_query(call.id, "المشاركون في اللعبة فقط يمكنهم التصويت!", show_alert=True)
        return

    if action == "yes":
        bot.answer_callback_query(call.id, "تم اختيار (نعم)، نبدأ التصويت الثلاثي!")
        try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
        except: pass
        start_triple_voting(chat_id, is_final=False)
    else:
        bot.answer_callback_query(call.id, "تم اختيار (لا)، ننتظر التلميح القادم.")
        try: bot.edit_message_text("تم اختيار الاستمرار والتأني. ننتظر الجولة التالية...", call.message.chat.id, call.message.message_id)
        except: pass
        
        next_r = g["current_round"] + 1
        start_round(chat_id, next_r)

# ==========================================
# 7. التصويت الثلاثي
# ==========================================
def start_triple_voting(chat_id, is_final=False):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    g["pending_vote"] = {"suspects": {}, "weapons": {}, "evidence": {}, "is_final": is_final}
    
    duration_text = "دقيقتين" if is_final else "دقيقة ونص"
    markup = InlineKeyboardMarkup(row_width=1)
    for uid, p in g["players"].items():
        if p["role"] != "طبيب شرعي":
            markup.add(InlineKeyboardButton(p['name'], callback_data=f"v_sus_{chat_id}_{uid}"))

    bot.send_message(chat_id, f"🗳️ **مرحلة التصويت (1/3): من هو القاتل؟**\nأمامكم **{duration_text}** لاختيار المشتبه به:", reply_markup=markup)
    
    time_limit = 120 if is_final else 90
    threading.Timer(time_limit, lambda: process_suspect_vote_result(chat_id)).start()

@bot.callback_query_handler(func=lambda call: call.data.startswith("v_sus_") or call.data.startswith("v_wea_") or call.data.startswith("v_evi_"))
def collect_votes(call):
    parts = call.data.split("_")
    prefix = parts[1]
    chat_id = int(parts[2])
    g = get_game(chat_id)

    if not g["is_playing"]: return
    uid = call.from_user.id
    if uid not in g["players"]: return

    if prefix == "sus":
        target_id = int(parts[3])
        g["pending_vote"]["suspects"][uid] = target_id
        bot.answer_callback_query(call.id, "تم تسجيل صوتك للمشتبه به!")
    elif prefix == "wea":
        w_name = "_".join(parts[3:])
        g["pending_vote"]["weapons"][uid] = w_name
        bot.answer_callback_query(call.id, "تم تسجيل صوتك للسلاح!")
    elif prefix == "evi":
        e_name = "_".join(parts[3:])
        g["pending_vote"]["evidence"][uid] = e_name
        bot.answer_callback_query(call.id, "تم تسجيل صوتك للدليل!")

def process_suspect_vote_result(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"] or "suspects" not in g["pending_vote"]: return
    
    votes = g["pending_vote"]["suspects"]
    if not votes:
        bot.send_message(chat_id, "⏰ انتهى وقت التصويت على المشتبه به ولم تصوت أي محققة!")
        return
        
    from collections import Counter
    counts = Counter(votes.values())
    top_suspect_id, _ = counts.most_common(1)[0]
    g["pending_vote"]["chosen_suspect"] = top_suspect_id
    
    suspect_name = g["players"][top_suspect_id]["name"]
    bot.send_message(chat_id, f"🎯 النتيجة للأغلبية في المشتبه به: **{suspect_name}**\n\nالآن ننتقل للتصويت الثاني...")
    start_weapon_vote(chat_id)

def start_weapon_vote(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    is_final = g["pending_vote"].get("is_final", False)
    duration_text = "دقيقتين" if is_final else "دقيقة ونص"
    
    markup = InlineKeyboardMarkup(row_width=2)
    for w in WEAPONS[:10]:
        markup.add(InlineKeyboardButton(w, callback_data=f"v_wea_{chat_id}_{w}"))

    bot.send_message(chat_id, f"🗳️ **مرحلة التصويت (2/3): ما هو سلاح الجريمة؟**\nأمامكم **{duration_text}** لاختيار السلاح:", reply_markup=markup)
    
    time_limit = 120 if is_final else 90
    threading.Timer(time_limit, lambda: process_weapon_vote_result(chat_id)).start()

def process_weapon_vote_result(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"] or "weapons" not in g["pending_vote"]: return
    votes = g["pending_vote"]["weapons"]
    
    top_weapon = Counter(votes.values()).most_common(1)[0][0] if votes else WEAPONS[0]
    g["pending_vote"]["chosen_weapon"] = top_weapon
    bot.send_message(chat_id, f"🔪 السلاح الأكثر تصويتاً هو: **{top_weapon}**\n\nالآن ننتقل للتصويت الأخير...")
    start_evidence_vote(chat_id)

def start_evidence_vote(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    is_final = g["pending_vote"].get("is_final", False)
    duration_text = "دقيقتين" if is_final else "دقيقة ونص"
    
    markup = InlineKeyboardMarkup(row_width=2)
    for e in EVIDENCE[:10]:
        markup.add(InlineKeyboardButton(e, callback_data=f"v_evi_{chat_id}_{e}"))

    bot.send_message(chat_id, f"🗳️ **مرحلة التصويت (3/3): ما هو الدليل المتروك؟**\nأمامكم **{duration_text}** لاختيار الدليل النهائي:", reply_markup=markup)
    
    time_limit = 120 if is_final else 90
    threading.Timer(time_limit, lambda: evaluate_final_accusation(chat_id)).start()

# ==========================================
# 8. تقييم الاتهام والشاهد
# ==========================================
def evaluate_final_accusation(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    votes = g["pending_vote"].get("evidence", {})
    top_evidence = Counter(votes.values()).most_common(1)[0][0] if votes else EVIDENCE[0]
    g["pending_vote"]["chosen_evidence"] = top_evidence

    chosen_suspect = g["pending_vote"].get("chosen_suspect")
    chosen_weapon = g["pending_vote"].get("chosen_weapon")
    chosen_evidence = g["pending_vote"].get("chosen_evidence")

    actual_killer = g["killer_id"]
    actual_weapon = g["crime_details"]["weapon"]
    actual_evidence = g["crime_details"]["evidence"]

    bot.send_message(chat_id, f"🔍 **نتيجة الاتهام الرسمي:**\n- المشتبه به: {g['players'][chosen_suspect]['name']}\n- السلاح: {chosen_weapon}\n- الدليل: {chosen_evidence}")

    if chosen_suspect == actual_killer and chosen_weapon == actual_weapon and chosen_evidence == actual_evidence:
        trigger_witness_guess_opportunity(chat_id)
    else:
        is_final = g["pending_vote"].get("is_final", False)
        if is_final:
            killer_name = g["players"][actual_killer]["name"]
            bot.send_message(chat_id, f"❌ **اتهام خاطئ في الجولة الحاسمة!**\n\n💀 **انتهت اللعبة! فاز القاتل والشريك!**\nالقاتل الحقيقي كان: {killer_name}\nالسلاح: {actual_weapon}\nالدليل: {actual_evidence}\n\nللبدء من جديد اكتبي /new_game")
            g["is_playing"] = False
            g["players"].clear()
        else:
            bot.send_message(chat_id, "❌ **الاتهام خاطئ!** ضاعت فرصة الاتهام لهذه الجولة، وتستمر الجولات التالية...")
            next_r = g["current_round"] + 1
            start_round(chat_id, next_r)

def trigger_witness_guess_opportunity(chat_id):
    g = get_game(chat_id)
    bot.send_message(chat_id, "✅ **لقد اخترتم العناصر الصحيحة للجريمة بدقة تامة!**\n\nلكن انتظروا... قبل إعلان فوز المحققين رسمياً، يحصل **[القاتل والشريك]** على فرصة أخيرة لمعرفة **(شاهد العيان)**!")
    
    killer_id = g["killer_id"]
    partner_id = g["partner_id"]
    witness_id = g["witness_id"]

    if not witness_id:
        bot.send_message(chat_id, "🎉 **فاز المحققون تماماً!** تم القبض على القاتل وكشف الحقيقة بدون شاهد عيان!\n\nلبدء لعبة جديدة اكتبي /new_game")
        g["is_playing"] = False
        g["players"].clear()
        return

    markup = InlineKeyboardMarkup(row_width=1)
    for uid, p in g["players"].items():
        if p["role"] not in ["قاتل", "شريك"]:
            markup.add(InlineKeyboardButton(p['name'], callback_data=f"wit_guess_{chat_id}_{uid}"))

    bot.send_message(killer_id, "أمامكم فرصة أخيرة! من هو (شاهد العيان) الذي كشفكم؟", reply_markup=markup)
    if partner_id:
        bot.send_message(partner_id, "أمامكم فرصة أخيرة! من هو (شاهد العيان) الذي كشفكم؟", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("wit_guess_"))
def handle_witness_guess(call):
    parts = call.data.split("_")
    chat_id = int(parts[2])
    g = get_game(chat_id)

    if not g["is_playing"]: return
    uid = call.from_user.id
    if uid not in [g["killer_id"], g["partner_id"]]:
        bot.answer_callback_query(call.id, "هذا الاختيار خاص بالقاتل والشريك فقط!", show_alert=True)
        return

    guessed_id = int(parts[3])
    actual_witness = g["witness_id"]

    if guessed_id == actual_witness:
        witness_name = g["players"][actual_witness]["name"]
        bot.send_message(chat_id, f"🔥 **مفاجأة صادمة!**\nعرف القاتل والشريك أن ({witness_name}) هو شاهد العيان وقاما بإسكاته في اللحظة الأخيرة!\n\n👑 **فاز القاتل والشريك ونجيا بفعلتهما!**\n\nللبدء من جديد اكتبي /new_game")
    else:
        bot.send_message(chat_id, f"❌ **فشل القاتل والشريك في تخمين شاهد العيان!**\n\n🎉 **فاز المحققون انتصاراً ساحقاً!**\n\nللبدء من جديد اكتبي /new_game")
    
    g["is_playing"] = False
    g["players"].clear()

# ==========================================
# 9. الجولة الحاسمة الأخيرة
# ==========================================
def start_final_round(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    bot.send_message(chat_id, "⚡ **[الجولة السادسة والأخيرة - الحاسمة!]**\n\nانتهت جميع التلميحات المتاحة للطبيب الشرعي.\nيبدأ **التصويت الثلاثي الإجباري** فوراً لتحديد مصير المدينة!\n\n⏳ كل مرحلة تصويت ستستغرق **دقيقتين كاملتين** للتفكير العميق.")
    start_triple_voting(chat_id, is_final=True)

# ==========================================
# 10. التشغيل النهائي
# ==========================================
if __name__ == "__main__":
    from collections import Counter
    Thread(target=lambda: bot.polling(none_stop=True)).start()
    run_web()
