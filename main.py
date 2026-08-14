import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import random
import os
from flask import Flask
from threading import Thread

# ==========================================
# 1. إعدادات خادم الويب (لحل مشكلة الـ Ports في Render)
# ==========================================
app = Flask(__name__)

@app.route('/')
def home():
    return "البوت شغال وجاهز!"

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
WEAPONS = ["سكين مطبخ", "مسدس", "حبل", "سم فئران", "وسادة", "مضرب بيسبول", "صخرة", "سلك كهربائي", "فأس", "مقص", "زجاجة مكسورة", "مطرقة", "حقيبة ثقيلة", "مكواة", "غاز سام", "إبرة ملوثة", "عصا خشبية", "مشرط طبي", "دبوس شعر", "شاحن جوال"]
EVIDENCE = ["قفاز ممزق", "نظارة مكسورة", "رسالة غامضة", "ساعة يد", "تذكرة سفر", "خاتم", "عطر", "بقعة دم", "شعرة", "بصمة حذاء", "منديل", "محفظة", "كوب قهوة", "فاتورة بقالة", "مفتاح سيارة", "سماعة بلوتوث", "روج (أحمر شفاه)", "قلم حبر", "زر قميص", "قطعة قماش"]
HINTS = {
    "سبب الوفاة": ["نزيف", "تسمم", "اختناق", "مرض مزمن", "صدمة أو ضربة"],
    "موقع الجريمة": ["غرفة النوم", "الحمام", "المطبخ", "مكان العمل", "مكان عام", "مكان مهجور"]
}

game_data = {
    "is_playing": False, "players": {}, "chat_id": None, "reg_msg_id": None,
    "killer_id": None, "forensic_id": None, "crime_details": {"weapon": None, "evidence": None},
    "hints_given": [], "accusers": [], "pending_accusations": {}
}

# ==========================================
# 4. التسجيل وتوزيع الأدوار
# ==========================================
@bot.message_handler(commands=['new_game'])
def start_registration(message):
    if game_data["is_playing"]:
        bot.reply_to(message, "اللعبة شغالة حالياً! اكتبي /reset لإنهاء اللعبة الحالية.")
        return
    game_data["chat_id"] = message.chat.id
    game_data["players"].clear()
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول 🟢", callback_data="join"), InlineKeyboardButton("خروج 🔴", callback_data="leave"))
    msg = bot.send_message(message.chat.id, "جريمة جديدة! 💀\n\nاللاعبين (0):", reply_markup=markup)
    game_data["reg_msg_id"] = msg.message_id
    try: bot.pin_chat_message(message.chat.id, msg.message_id)
    except: pass

@bot.callback_query_handler(func=lambda call: call.data in ["join", "leave"])
def handle_registration(call):
    if game_data["is_playing"]: return
    user_id = call.from_user.id
    if call.data == "join":
        if user_id not in game_data["players"]: game_data["players"][user_id] = {"name": call.from_user.first_name, "role": "", "weapons": [], "evidence": []}
    elif call.data == "leave":
        if user_id in game_data["players"]: del game_data["players"][user_id]
    
    players_list = "\n".join([f"- {p['name']}" for p in game_data["players"].values()])
    text = f"جريمة جديدة! 💀\n\nاللاعبين ({len(game_data['players'])}):\n{players_list}\n\nاكتبي /start_game"
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول 🟢", callback_data="join"), InlineKeyboardButton("خروج 🔴", callback_data="leave"))
    bot.edit_message_text(text, call.message.chat.id, game_data["reg_msg_id"], reply_markup=markup)

@bot.message_handler(commands=['start_game'])
def start_game(message):
    if len(game_data["players"]) < 3: return
    game_data["is_playing"] = True
    players_list = list(game_data["players"].keys())
    random.shuffle(players_list)
    roles = ["طبيب شرعي", "قاتل"] + ["محقق"] * (len(players_list) - 2)
    shuffled_weapons = random.sample(WEAPONS, (len(players_list)-1)*4)
    shuffled_evidence = random.sample(EVIDENCE, (len(players_list)-1)*4)
    card_index = 0
    for i, user_id in enumerate(players_list):
        role = roles[i]
        game_data["players"][user_id]["role"] = role
        if role == "قاتل": game_data["killer_id"] = user_id
        elif role == "طبيب شرعي": game_data["forensic_id"] = user_id
        if role != "طبيب شرعي":
            game_data["players"][user_id]["weapons"] = shuffled_weapons[card_index:card_index+4]
            game_data["players"][user_id]["evidence"] = shuffled_evidence[card_index:card_index+4]
            card_index += 4
        bot.send_message(user_id, f"دورك: {role} 🤫")
    bot.send_message(message.chat.id, "بدأت اللعبة! 🔪 القاتل يخطط لجريمته بالخاص...")
    prompt_killer_weapon(game_data["killer_id"])

# ==========================================
# 5. منطق اللعب (القاتل، الطبيب، الاتهام)
# ==========================================
def prompt_killer_weapon(killer_id):
    markup = InlineKeyboardMarkup()
    for w in game_data["players"][killer_id]["weapons"]: markup.add(InlineKeyboardButton(w, callback_data=f"select_weapon_{w}"))
    bot.send_message(killer_id, "اختاري سلاح الجريمة:", reply_markup=markup)

def prompt_killer_evidence(killer_id):
    markup = InlineKeyboardMarkup()
    for e in game_data["players"][killer_id]["evidence"]: markup.add(InlineKeyboardButton(e, callback_data=f"select_evidence_{e}"))
    bot.send_message(killer_id, "اختاري الدليل:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith(("select_", "hint_", "accuse_")))
def handle_actions(call):
    uid = call.from_user.id
    if call.data.startswith("select_weapon_"):
        game_data["crime_details"]["weapon"] = call.data.split("_")[2]
        prompt_killer_evidence(uid)
    elif call.data.startswith("select_evidence_"):
        game_data["crime_details"]["evidence"] = call.data.split("_")[2]
        bot.send_message(game_data["forensic_id"], "الجريمة تمت، ابدئي التلميحات.")
        send_hint_category(game_data["forensic_id"], "سبب الوفاة")
    elif call.data.startswith("hint_"):
        parts = call.data.split("_")
        bot.send_message(game_data["chat_id"], f"🔎 تقرير: {parts[1]}: {parts[2]}")
        game_data["hints_given"].append(parts[1])
        if "موقع الجريمة" not in game_data["hints_given"]: send_hint_category(uid, "موقع الجريمة")
        else: bot.send_message(game_data["chat_id"], "بدأ النقاش! /اتهام")
    elif call.data.startswith("accuse_"):
        process_accusation_buttons(call)

def send_hint_category(f_id, cat):
    markup = InlineKeyboardMarkup()
    for o in HINTS[cat]: markup.add(InlineKeyboardButton(o, callback_data=f"hint_{cat}_{o}"))
    bot.send_message(f_id, f"اختاري تلميح {cat}:", reply_markup=markup)

@bot.message_handler(func=lambda m: m.text and m.text.startswith('/اتهام'))
def init_accuse(m):
    if not m.reply_to_message: return
    suspect_id = m.reply_to_message.from_user.id
    game_data["pending_accusations"][m.from_user.id] = {"suspect_id": suspect_id}
    markup = InlineKeyboardMarkup()
    for w in [w for p in game_data["players"].values() for w in p["weapons"]]: markup.add(InlineKeyboardButton(w, callback_data=f"accuse_W_{m.from_user.id}_{w}"))
    msg = bot.send_message(m.chat.id, "اختاري السلاح:", reply_markup=markup)
    game_data["pending_accusations"][m.from_user.id]["msg_id"] = msg.message_id

def process_accusation_buttons(call):
    parts = call.data.split("_")
    uid = int(parts[2])
    if call.data.startswith("accuse_W_"):
        game_data["pending_accusations"][uid]["weapon"] = parts[3]
        markup = InlineKeyboardMarkup()
        for e in [e for p in game_data["players"].values() for e in p["evidence"]]: markup.add(InlineKeyboardButton(e, callback_data=f"accuse_E_{uid}_{e}"))
        bot.edit_message_text("اختاري الدليل:", call.message.chat.id, call.message.message_id, reply_markup=markup)
    elif call.data.startswith("accuse_E_"):
        target = game_data["pending_accusations"][uid]
        if target["suspect_id"] == game_data["killer_id"] and target["weapon"] == game_data["crime_details"]["weapon"] and parts[3] == game_data["crime_details"]["evidence"]:
            bot.send_message(game_data["chat_id"], "✅ فاز المحققون!")
        else: bot.send_message(game_data["chat_id"], "❌ اتهام خاطئ!")

# ==========================================
# 6. التشغيل النهائي
# ==========================================
if __name__ == "__main__":
    Thread(target=run_web).start()
    bot.polling(none_stop=True)
