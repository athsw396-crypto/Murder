import telebot
import os
import random
import threading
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

# --- تخزين الحالات لكل مجموعة بشكل مستقل ---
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

def safe_send(chat_id, text, reply_markup=None):
    try:
        return bot.send_message(chat_id, text, reply_markup=reply_markup, parse_mode="Markdown")
    except:
        return None

# --- الأوامر الرئيسية ---
@bot.message_handler(commands=['new_game'])
def start_registration(message):
    chat_id = message.chat.id
    g = get_game(chat_id)
    
    # منع فتح غرفة جديدة لو كانت اللعبة شغالـة أو فيه غرفة تسجيل مفتوحة أساساً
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
    try:
        bot.pin_chat_message(chat_id, msg.message_id)
    except:
        pass

@bot.message_handler(commands=['stop_game', 'stop'])
def stop_game_command(message):
    chat_id = message.chat.id
    g = get_game(chat_id)

    try:
        if g.get("reg_msg_id"):
            bot.unpin_chat_message(chat_id, g["reg_msg_id"])
    except:
        pass

    games[chat_id] = {
        "is_playing": False, "players": {}, "reg_msg_id": None,
        "killer_id": None, "partner_id": None, "witness_id": None,
        "crime_details": {"weapon": None, "evidence": None}, "current_round": 0, "pending_vote": {}
    }

    bot.reply_to(message, "🛑 **تم إلغاء اللعبة وتصفير الغرفة بنجاح!**\nيمكنكم فتح غرفة جديدة بـ /new_game ✨")

@bot.callback_query_handler(func=lambda call: call.data in ["join", "leave"])
def handle_registration(call):
    chat_id = call.message.chat.id
    g = get_game(chat_id)

    if g["is_playing"]:
        bot.answer_callback_query(call.id, "التسجيل مغلق، اللعبة بدأت بالفعل!")
        return

    uid = call.from_user.id
    user_name = call.from_user.first_name

    if call.data == "join":
        if uid not in g["players"]:
            g["players"][uid] = {"name": user_name, "role": "محقق", "weapons": [], "evidence": []}
            bot.answer_callback_query(call.id, "تم تسجيلك كمحقق بنجاح! 🕵️‍♀️")
        else:
            bot.answer_callback_query(call.id, "أنتِ مسجلة بالفعل!")
            return
    elif call.data == "leave":
        if uid in g["players"]:
            del g["players"][uid]
            bot.answer_callback_query(call.id, "تم خروجك من اللعبة.")
        else:
            bot.answer_callback_query(call.id, "أنتِ غير مسجلة أصلاً!")
            return

    players_list = "\n".join([f"- {p['name']}" for p in g["players"].values()])
    text = f"💀 **جريمة جديدة على وشك الحدوث!**\n\nالبوت هو الطبيب الشرعي 👨‍⚕️.\nاللاعبون المسجلين ({len(g['players'])}):\n{players_list}\n\nلبدء اللعبة اكتبي /start_game"
    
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

    # فك تثبيت رسالة التسجيل فور بدء اللعبة
    try:
        if g["reg_msg_id"]:
            bot.unpin_chat_message(chat_id, g["reg_msg_id"])
    except:
        pass

    g["is_playing"] = True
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

        safe_send(uid, role_desc)

    bot.send_message(chat_id, "🚨 **أغلقوا الأبواب! وقعت الجريمة!**\nالقاتل يختار سلاحه ودليله بالخاص الآن...")
    prompt_killer_selection(chat_id, g["killer_id"])

def prompt_killer_selection(chat_id, killer_id):
    g = get_game(chat_id)
    weapons = g["players"][killer_id]["weapons"]
    markup = InlineKeyboardMarkup(row_width=2)
    for w in weapons:
        markup.add(InlineKeyboardButton(w, callback_data=f"k_weapon_{chat_id}_{w}"))
    safe_send(killer_id, "أنتِ القاتل 🔪!\nاختاري **سلاح الجريمة** من بطاقاتك:")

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
        try:
            bot.edit_message_text(f"اخترتِ السلاح: {weapon} 🔪\n\nالآن اختاري **الدليل الساقط** من بطاقاتك:", chat_id=uid, message_id=call.message.message_id)
        except:
            pass
        
        evidence = g["players"][uid]["evidence"]
        markup = InlineKeyboardMarkup(row_width=2)
        for e in evidence:
            markup.add(InlineKeyboardButton(e, callback_data=f"k_evidence_{chat_id}_{e}"))
        try:
            bot.edit_message_reply_markup(chat_id=uid, message_id=call.message.message_id, reply_markup=markup)
        except:
            pass

    elif "k_evidence_" in call.data:
        evidence = "_".join(parts[3:])
        g["crime_details"]["evidence"] = evidence
        try:
            bot.edit_message_text(f"تم تسجيل جريمتك بنجاح ✅\nالسلاح: {g['crime_details']['weapon']}\nالدليل: {evidence}", chat_id=uid, message_id=call.message.message_id)
        except:
            pass
        
        bot.send_message(chat_id, "🕵️‍♂️ **بدأت التحقيقات الرسمية!**\nالطبيب الشرعي يبدأ الآن الجولة الأولى من التلميحات...")
        start_round(chat_id, 1)

# --- نظام الجولات والتوقيت ---
def start_round(chat_id, round_num):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    g["current_round"] = round_num

    if round_num > 5:
        bot.send_message(chat_id, "⚡ **انتهت جميع الجولات!**")
        g["is_playing"] = False
        g["players"].clear()
        return

    cat_name, options = HINTS_CATEGORIES[round_num]
    chosen_hint = random.choice(options)
    bot.send_message(chat_id, f"🩺 **[الجولة رقم {round_num}] تقرير الطبيب الشرعي:**\n- {cat_name}: **{chosen_hint}**\n\n⏳ أمامكم 7 دقائق للتفكير والتشاور.")

    def timer_callback():
        if round_num < 3:
            bot.send_message(chat_id, "⏳ انتهت الـ 7 دقائق، ننتقل للجولة التالية...")
            start_round(chat_id, round_num + 1)
        else:
            prompt_vote_question(chat_id)

    threading.Timer(420, timer_callback).start()

def prompt_vote_question(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("نعم 🛑 (بدء التصويت)", callback_data=f"vote_yes_{chat_id}"),
               InlineKeyboardButton("لا ⏩ (إكمال التلميحات)", callback_data=f"vote_no_{chat_id}"))
    bot.send_message(chat_id, "🕵️‍♀️ **انتهت الـ 7 دقائق.**\nهل ترغبون في توجيه الاتهام الرسمي الآن؟", reply_markup=markup)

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
        bot.answer_callback_query(call.id, "تم اختيار (نعم)، يبدأ التصويت!")
        try:
            bot.edit_message_reply_markup(chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=None)
        except:
            pass
        bot.send_message(chat_id, "🗳️ تم تفعيل مرحلة التصويت الحالية!")
    else:
        bot.answer_callback_query(call.id, "تم اختيار (لا)، ننتظر التلميح القادم.")
        try:
            bot.edit_message_text("تم اختيار الاستمرار. ننتظر الجولة التالية...", chat_id=call.message.chat.id, message_id=call.message.message_id)
        except:
            pass
        start_round(chat_id, g["current_round"] + 1)

# --- إعدادات خادم الويب و Webhook ---
@app.route(f'/{TOKEN}', methods=['POST'])
def get_message():
    json_str = request.get_data().decode('UTF-8')
    update = telebot.types.Update.de_json(json_str)
    bot.process_new_updates([update])
    return "!", 200

@app.route('/')
def home():
    return "البوت يعمل بنظام Webhook الاحترافي بنجاح!"

if __name__ == "__main__":
    bot.remove_webhook()
    bot.set_webhook(url=WEBHOOK_URL + TOKEN)
    app.run(host='0.0.0.0', port=int(os.environ.get("PORT", 8080)))
