import telebot
import os
import random
import threading
from flask import Flask, request
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from collections import Counter

TOKEN = os.environ.get("BOT_TOKEN")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL")
bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

# --- قواعد اللعبة ---
WEAPONS = ["سكين مطبخ", "مسدس", "حبل", "سم فئران", "وسادة", "مضرب بيسبول", "صخرة", "سلك كهربائي", "فأس", "مقص", "زجاجة مكسورة", "مطرقة", "حقيبة ثقيلة", "مكواة", "غاز سام", "إبرة ملوثة", "عصا خشبية", "مشرط طبي", "دبوس شعر", "شاحن جوال"]
EVIDENCE = ["قفاز ممزق", "نظارة مكسورة", "رسالة غامضة", "ساعة يد", "تذكرة سفر", "خاتم", "عطر", "بقعة دم", "شعرة", "بصمة حذاء", "منديل", "محفظة", "كوب قهوة", "فاتورة بقالة", "مفتاح سيارة", "سماعة بلوتوث", "روج (أحمر شفاه)", "قلم حبر", "زر قميص", "قطعة قماش"]
HINTS_CATEGORIES = {
    1: ("موقع القتل", ["غرفة النوم", "الحمام", "المطبخ", "مكان العمل", "مكان عام", "مكان مهجور"]),
    2: ("سبب الوفاة / الإصابة", ["نزيف حاد", "تسمم مباغت", "اختناق", "مرض مزمن مفاجئ", "صدمة أو ضربة قوية"]),
    3: ("الأدلة المتروكة", ["بقعة دم", "أثر حذاء", "خاتم أو إكسسوار", "منديل ورقي", "زر قميص مقطوع"]),
    4: ("دافع الجريمة", ["انتقام قديم", "طمع ورث", "غيرة وحسد", "خلاف مالي", "إخفاء سر خطير"]),
    5: ("أدلة الشاهد / ملاحظات إضافية", ["صوت عراك خفيف", "رائحة غريبة", "شخص مريب هارب", "توقيت مشبوه", "باب مفتوح"])
}

games = {}

# --- وظائف مساعدة ---
def get_game(chat_id):
    if chat_id not in games:
        games[chat_id] = {"is_playing": False, "players": {}, "reg_msg_id": None, "killer_id": None, "partner_id": None, "witness_id": None, "crime_details": {"weapon": None, "evidence": None}, "current_round": 0, "pending_vote": {}}
    return games[chat_id]

def safe_send(chat_id, text, reply_markup=None):
    try: return bot.send_message(chat_id, text, reply_markup=reply_markup, parse_mode="Markdown")
    except: return None

# --- الأوامر ---
@bot.message_handler(commands=['new_game'])
def start_registration(message):
    chat_id = message.chat.id
    g = get_game(chat_id)
    if g["is_playing"]: return bot.reply_to(message, "اللعبة شغالة، اكتبي /stop_game للإيقاف.")
    g["players"] = {}
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول 🟢", callback_data="join"), InlineKeyboardButton("خروج 🔴", callback_data="leave"))
    msg = bot.send_message(chat_id, "💀 **جريمة جديدة!** سجلوا دخولكم (الحد 5):", reply_markup=markup)
    g["reg_msg_id"] = msg.message_id

@bot.message_handler(commands=['stop_game'])
def stop(message):
    games[message.chat.id] = {"is_playing": False, "players": {}, "reg_msg_id": None}
    bot.reply_to(message, "🛑 تم الإيقاف.")

@bot.callback_query_handler(func=lambda call: call.data in ["join", "leave"])
def register(call):
    chat_id = call.message.chat.id
    g = get_game(chat_id)
    if g["is_playing"]: return
    uid = call.from_user.id
    if call.data == "join": g["players"][uid] = {"name": call.from_user.first_name, "role": "محقق"}
    elif call.data == "leave" and uid in g["players"]: del g["players"][uid]
    
    players_list = "\n".join([f"- {p['name']}" for p in g["players"].values()])
    bot.edit_message_text(f"اللاعبون ({len(g['players'])}):\n{players_list}\nاكتبي /start_game للبدء", chat_id, g["reg_msg_id"], reply_markup=call.message.reply_markup)

@bot.message_handler(commands=['start_game'])
def start_game(message):
    chat_id = message.chat.id
    g = get_game(chat_id)
    if len(g["players"]) < 5: return bot.reply_to(message, "يجب 5 لاعبين!")
    
    g["is_playing"] = True
    players = list(g["players"].keys())
    random.shuffle(players)
    g["killer_id"] = players[0]
    g["players"][g["killer_id"]]["role"] = "قاتل"
    
    # توزيع الأدوار والأدوات
    for uid in players:
        g["players"][uid]["weapons"] = random.sample(WEAPONS, 4)
        g["players"][uid]["evidence"] = random.sample(EVIDENCE, 4)
        safe_send(uid, f"دورك: {g['players'][uid]['role']}\n🔪 الأسلحة: {', '.join(g['players'][uid]['weapons'])}\n🩸 الأدلة: {', '.join(g['players'][uid]['evidence'])}")
    
    bot.send_message(chat_id, "🚨 وقعت الجريمة! القاتل يختار سلاحه بالخاص.")
    # (هنا يتم استدعاء دالة اختيار القاتل)
    prompt_killer_selection(chat_id, g["killer_id"])

def prompt_killer_selection(chat_id, killer_id):
    markup = InlineKeyboardMarkup()
    for w in get_game(chat_id)["players"][killer_id]["weapons"]:
        markup.add(InlineKeyboardButton(w, callback_data=f"k_w_{chat_id}_{w}"))
    safe_send(killer_id, "أنت القاتل! اختر السلاح:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("k_"))
def handle_killer_choices(call):
    parts = call.data.split("_")
    chat_id = int(parts[2])
    g = get_game(chat_id)
    if call.from_user.id != g["killer_id"]: return
    
    if "k_w_" in call.data:
        g["crime_details"]["weapon"] = parts[3]
        markup = InlineKeyboardMarkup()
        for e in g["players"][g["killer_id"]]["evidence"]:
            markup.add(InlineKeyboardButton(e, callback_data=f"k_e_{chat_id}_{e}"))
        bot.edit_message_text("اختر الدليل:", call.message.chat.id, call.message.message_id, reply_markup=markup)
    elif "k_e_" in call.data:
        g["crime_details"]["evidence"] = parts[3]
        bot.edit_message_text("تم تسجيل الجريمة!", call.message.chat.id, call.message.message_id)
        start_round(chat_id, 1)

# --- نظام الجولات ---
def start_round(chat_id, round_num):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    g["current_round"] = round_num
    if round_num > 5: return bot.send_message(chat_id, "انتهت اللعبة!")
    
    cat, opts = HINTS_CATEGORIES[round_num]
    bot.send_message(chat_id, f"🩺 **[الجولة {round_num}]**\n{cat}: {random.choice(opts)}")
    
    def timer_callback():
        if round_num < 3: start_round(chat_id, round_num + 1)
        else: prompt_vote_question(chat_id)
            
    threading.Timer(420, timer_callback).start()

def prompt_vote_question(chat_id):
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("نعم (تصويت)", callback_data=f"vote_yes_{chat_id}"), InlineKeyboardButton("لا (تكملة)", callback_data=f"vote_no_{chat_id}"))
    bot.send_message(chat_id, "هل ترغبون في الاتهام الآن؟", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("vote_"))
def handle_vote(call):
    chat_id = int(call.data.split("_")[2])
    if "yes" in call.data: bot.send_message(chat_id, "ابدأ التصويت!")
    else: 
        bot.send_message(chat_id, "نكمل الجولات...")
        start_round(chat_id, get_game(chat_id)["current_round"] + 1)

# --- تشغيل ---
@app.route(f'/{TOKEN}', methods=['POST'])
def get_message():
    bot.process_new_updates([telebot.types.Update.de_json(request.get_data().decode('UTF-8'))])
    return "!", 200

if __name__ == "__main__":
    bot.remove_webhook()
    bot.set_webhook(url=WEBHOOK_URL + TOKEN)
    app.run(host='0.0.0.0', port=int(os.environ.get("PORT", 8080)))
