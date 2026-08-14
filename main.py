import telebot
import os
import random
import threading
from flask import Flask, request
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from collections import Counter

# --- الإعدادات ---
TOKEN = os.environ.get("BOT_TOKEN")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL")
bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

# --- القواعد والبيانات ---
WEAPONS = ["سكين مطبخ", "مسدس", "حبل", "سم فئران", "وسادة", "مضرب بيسبول", "صخرة", "سلك كهربائي", "فأس", "مقص", "زجاجة مكسورة", "مطرقة", "حقيبة ثقيلة", "مكواة", "غاز سام", "إبرة ملوثة", "عصا خشبية", "مشرط طبي", "دبوس شعر", "شاحن جوال"]
EVIDENCE = ["قفاز ممزق", "نظارة مكسورة", "رسالة غامضة", "ساعة يد", "تذكرة سفر", "خاتم", "عطر", "بقعة دم", "شعرة", "بصمة حذاء", "منديل", "محفظة", "كوب قهوة", "فاتورة بقالة", "مفتاح سيارة", "سماعة بلوتوث", "روج (أحمر شفاه)", "قلم حبر", "زر قميص", "قطعة قماش"]
HINTS_CATEGORIES = {
    1: ("موقع القتل", ["غرفة النوم", "الحمام", "المطبخ", "مكان العمل", "مكان عام", "مكان مهجور"]),
    2: ("سبب الوفاة / الإصابة", ["نزيف حاد", "تسمم مباغت", "اختناق", "مرض مزمن مفاجئ", "صدمة أو ضربة قوية"]),
    3: ("الأدلة المتروكة", ["بقعة دم", "أثر حذاء", "خاتم أو إكسسوار", "منديل ورقي", "زر قميص مقطوع"]),
    4: ("دافع الجريمة", ["انتقام قديم", "طمع ورث", "غيرة وحسد", "خلاف مالي", "إخفاء سر خطير"]),
    5: ("أدلة الشاهد / ملاحظات إضافية", ["صوت عراك خفيف", "رائحة غريبة", "شخص مريب هارب", "توقيت مشبوه", "باب مفتوح"])
}

# --- تخزين الحالات ---
games = {}

def get_game(chat_id):
    if chat_id not in games:
        games[chat_id] = {
            "is_playing": False, "players": {}, "reg_msg_id": None, "killer_id": None, 
            "partner_id": None, "witness_id": None, "crime_details": {"weapon": None, "evidence": None}, 
            "current_round": 0, "pending_vote": {}
        }
    return games[chat_id]

# --- الأوامر ---
@bot.message_handler(commands=['new_game'])
def start_registration(message):
    chat_id = message.chat.id
    g = get_game(chat_id)
    if g["is_playing"] or len(g["players"]) > 0:
        bot.reply_to(message, "⚠️ توجد لعبة قائمة بالفعل أو غرفة تسجيل مفتوحة!")
        return
    g["players"].clear()
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول للعبة 🟢", callback_data="join"), InlineKeyboardButton("خروج 🔴", callback_data="leave"))
    msg = bot.send_message(chat_id, "💀 **جريمة جديدة!**\nالحد الأدنى 5 لاعبين.\nلإلغاء اللعبة اكتبي /stop_game", reply_markup=markup)
    g["reg_msg_id"] = msg.message_id

@bot.message_handler(commands=['stop_game', 'stop'])
def stop_game_command(message):
    chat_id = message.chat.id
    games[chat_id] = {"is_playing": False, "players": {}, "reg_msg_id": None, "killer_id": None, "partner_id": None, "witness_id": None, "crime_details": {"weapon": None, "evidence": None}, "current_round": 0, "pending_vote": {}}
    bot.reply_to(message, "🛑 تم إلغاء اللعبة.")

@bot.callback_query_handler(func=lambda call: call.data in ["join", "leave"])
def handle_registration(call):
    chat_id = call.message.chat.id
    g = get_game(chat_id)
    if g["is_playing"]: return
    
    uid = call.from_user.id
    if call.data == "join":
        g["players"][uid] = {"name": call.from_user.first_name, "role": "محقق", "weapons": [], "evidence": []}
    elif call.data == "leave" and uid in g["players"]:
        del g["players"][uid]
    
    players_list = "\n".join([f"- {p['name']}" for p in g["players"].values()])
    text = f"💀 **جريمة جديدة!**\nاللاعبون ({len(g['players'])}):\n{players_list}\nلبدء اللعبة اكتبي /start_game"
    bot.edit_message_text(text, chat_id, g["reg_msg_id"], reply_markup=call.message.reply_markup)

@bot.message_handler(commands=['start_game'])
def start_game(message):
    chat_id = message.chat.id
    g = get_game(chat_id)
    if len(g["players"]) < 5: return bot.reply_to(message, "يجب 5 لاعبين!")
    
    g["is_playing"] = True
    players_list = list(g["players"].keys())
    random.shuffle(players_list)
    g["killer_id"] = players_list[0]
    
    # توزيع الأدوار
    if len(players_list) >= 6:
        g["partner_id"], g["witness_id"] = players_list[1], players_list[2]
        investigators = players_list[3:]
    else:
        investigators = players_list[1:]
    
    # توزيع الكروت
    for uid in players_list:
        g["players"][uid]["weapons"] = random.sample(WEAPONS, 4)
        g["players"][uid]["evidence"] = random.sample(EVIDENCE, 4)
        bot.send_message(uid, f"دورك: {g['players'][uid]['role']}\n🔪 الأسلحة: {', '.join(g['players'][uid]['weapons'])}")
    
    bot.send_message(chat_id, "🚨 وقعت الجريمة! القاتل يختار سلاحه بالخاص.")
    prompt_killer_selection(chat_id, g["killer_id"])

def prompt_killer_selection(chat_id, killer_id):
    g = get_game(chat_id)
    markup = InlineKeyboardMarkup()
    for w in g["players"][killer_id]["weapons"]:
        markup.add(InlineKeyboardButton(w, callback_data=f"k_w_{chat_id}_{w}"))
    bot.send_message(killer_id, "أنت القاتل! اختر السلاح:", reply_markup=markup)

# --- الجولات ---
def start_round(chat_id, round_num):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    g["current_round"] = round_num
    if round_num > 5: return start_final_round(chat_id)
    
    cat, opts = HINTS_CATEGORIES[round_num]
    bot.send_message(chat_id, f"🩺 **[الجولة {round_num}]**\n{cat}: {random.choice(opts)}")
    
    # التايمر: 7 دقائق (420 ثانية)
    def timer_callback():
        if round_num < 3:
            bot.send_message(chat_id, "⏳ انتهى الوقت، ننتقل للجولة التالية...")
            start_round(chat_id, round_num + 1)
        else:
            prompt_vote_question(chat_id)
            
    threading.Timer(420, timer_callback).start()

def prompt_vote_question(chat_id):
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("نعم (تصويت)", callback_data=f"vote_yes_{chat_id}"), InlineKeyboardButton("لا (تكملة)", callback_data=f"vote_no_{chat_id}"))
    bot.send_message(chat_id, "هل ترغبون في الاتهام الآن؟", reply_markup=markup)

# --- Webhook Routes ---
@app.route(f'/{TOKEN}', methods=['POST'])
def get_message():
    json_str = request.get_data().decode('UTF-8')
    update = telebot.types.Update.de_json(json_str)
    bot.process_new_updates([update])
    return "!", 200

@app.route('/')
def home():
    return "البوت يعمل!"

if __name__ == "__main__":
    bot.remove_webhook()
    bot.set_webhook(url=WEBHOOK_URL + TOKEN)
    app.run(host='0.0.0.0', port=int(os.environ.get("PORT", 8080)))
