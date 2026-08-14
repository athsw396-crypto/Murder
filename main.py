import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import random
import os
from flask import Flask
from threading import Thread

# ==========================================
# 1. إعدادات خادم الويب الوهمي (لحل مشكلة Render Ports)
# ==========================================
app = Flask(__name__)

@app.route('/')
def home():
    return "البوت شغال وجاهز!"

def run_web():
    # سحب البورت من ريندر، أو استخدام 8080 كافتراضي
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

# ==========================================
# 2. الإعدادات الأساسية للبوت
# ==========================================
TOKEN = os.environ.get("BOT_TOKEN") 
bot = telebot.TeleBot(TOKEN)

# ==========================================
# 3. القواعد والبيانات (Data & State)
# ==========================================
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

HINTS = {
    "سبب الوفاة": ["نزيف", "تسمم", "اختناق", "مرض مزمن", "صدمة أو ضربة"],
    "موقع الجريمة": ["غرفة النوم", "الحمام", "المطبخ", "مكان العمل", "مكان عام", "مكان مهجور"]
}

game_data = {
    "is_playing": False,
    "players": {},
    "chat_id": None,
    "reg_msg_id": None,
    "killer_id": None,
    "forensic_id": None,
    "crime_details": {"weapon": None, "evidence": None},
    "hints_given": [],
    "accusers": [],
    "pending_accusations": {}
}

# ==========================================
# 4. مرحلة التسجيل وتوزيع الأدوار (في الجروب)
# ==========================================

@bot.message_handler(commands=['new_game'])
def start_registration(message):
    if game_data["is_playing"]:
        bot.reply_to(message, "اللعبة شغالة حالياً! اكتب /reset لإنهاء اللعبة الحالية.")
        return

    game_data["chat_id"] = message.chat.id
    game_data["players"].clear()

    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول 🟢", callback_data="join"),
               InlineKeyboardButton("خروج 🔴", callback_data="leave"))

    msg = bot.send_message(message.chat.id, "جريمة جديدة على وشك الحدوث! 💀\n\nاللاعبين المسجلين (0):\n", reply_markup=markup)
    game_data["reg_msg_id"] = msg.message_id
    
    try: bot.pin_chat_message(message.chat.id, msg.message_id)
    except: pass

@bot.callback_query_handler(func=lambda call: call.data in ["join", "leave"])
def handle_registration(call):
    if game_data["is_playing"]:
        bot.answer_callback_query(call.id, "التسجيل مغلق، اللعبة بدأت!")
        return

    user_id = call.from_user.id
    user_name = call.from_user.first_name

    if call.data == "join":
        if user_id not in game_data["players"]:
            game_data["players"][user_id] = {"name": user_name, "role": "", "weapons": [], "evidence": []}
            bot.answer_callback_query(call.id, "تم تسجيلك بنجاح! 🕵️‍♀️")
        else:
            bot.answer_callback_query(call.id, "أنتِ مسجلة بالفعل!")
            return
            
    elif call.data == "leave":
        if user_id in game_data["players"]:
            del game_data["players"][user_id]
            bot.answer_callback_query(call.id, "تم خروجك من اللعبة.")
        else:
            bot.answer_callback_query(call.id, "أنتِ غير مسجلة أصلاً!")
            return

    players_list = "\n".join([f"- {p['name']}" for p in game_data["players"].values()])
    text = f"جريمة جديدة على وشك الحدوث! 💀\n\nاللاعبين المسجلين ({len(game_data['players'])}):\n{players_list}\n\nلبدء اللعبة اكتبي /start_game"
    
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول 🟢", callback_data="join"),
               InlineKeyboardButton("خروج 🔴", callback_data="leave"))
    bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=game_data["reg_msg_id"], reply_markup=markup)

@bot.message_handler(commands=['start_game'])
def start_game(message):
    players_list = list(game_data["players"].keys())
    num_players = len(players_list)

    if num_players < 3:
        bot.reply_to(message, "نحتاج على الأقل 3 لاعبين لبدء اللعبة!")
        return

    game_data["is_playing"] = True
    try: bot.unpin_chat_message(message.chat.id, game_data["reg_msg_id"])
    except: pass

    bot.send_message(message.chat.id, "بدأت اللعبة! جاري توزيع الأدوار والبطاقات في الخاص... ⏳\nالمدينة تنام، والقاتل يخطط لجريمته بالخاص! 🔪")

    random.shuffle(players_list)
    roles = ["طبيب شرعي", "قاتل"] + ["محقق"] * (num_players - 2)
    
    needed_cards = (num_players - 1) * 4 
    shuffled_weapons = random.sample(WEAPONS, needed_cards)
    shuffled_evidence = random.sample(EVIDENCE, needed_cards)

    card_index = 0
    group_announcement = "📜 **بطاقات اللاعبين (المحققين والقاتل):**\n\n"

    for i, user_id in enumerate(players_list):
        player_role = roles[i]
        game_data["players"][user_id]["role"] = player_role
        player_name = game_data["players"][user_id]["name"]
        
        if player_role == "قاتل": game_data["killer_id"] = user_id
        elif player_role == "طبيب شرعي": game_data["forensic_id"] = user_id

        try: bot.send_message(user_id, f"دورك في هذه اللعبة هو: **{player_role}** 🤫")
        except: bot.send_message(message.chat.id, f"تنبيه: {player_name} لازم تكلم البوت بالخاص أول عشان توصله الأدوار!")

        if player_role != "طبيب شرعي":
            p_weapons = shuffled_weapons[card_index : card_index + 4]
            p_evidence = shuffled_evidence[card_index : card_index + 4]
            game_data["players"][user_id]["weapons"] = p_weapons
            game_data["players"][user_id]["evidence"] = p_evidence
            card_index += 4
            
            group_announcement += f"👤 **{player_name}**:\n🔪 الأسلحة: {', '.join(p_weapons)}\n🩸 الأدلة: {', '.join(p_evidence)}\n\n"
        else:
            group_announcement += f"👤 **{player_name}** (الطبيب الشرعي 👨‍⚕️)\n\n"

    bot.send_message(message.chat.id, group_announcement, parse_mode="Markdown")
    prompt_killer_weapon(game_data["killer_id"])

@bot.message_handler(commands=['reset'])
def reset_game(message):
    game_data["is_playing"] = False
    game_data["players"].clear()
    game_data["accusers"].clear()
    game_data["pending_accusations"].clear()
    game_data["hints_given"].clear()
    game_data["crime_details"] = {"weapon": None, "evidence": None}
    bot.reply_to(message, "تم تصفير اللعبة، لفتح تسجيل جديد اكتبي /new_game 🔄")

# ==========================================
# 5. مرحلة الجريمة والتحقيق السري (في الخاص)
# ==========================================

def prompt_killer_weapon(killer_id):
    weapons = game_data["players"][killer_id]["weapons"]
    markup = InlineKeyboardMarkup(row_width=2)
    for w in weapons:
        markup.add(InlineKeyboardButton(w, callback_data=f"select_weapon_{w}"))
    bot.send_message(killer_id, "أنتِ القاتل! 🤫 اختاري **سلاح الجريمة** من بطاقاتك:", reply_markup=markup)

def prompt_killer_evidence(killer_id):
    evidence = game_data["players"][killer_id]["evidence"]
    markup = InlineKeyboardMarkup(row_width=2)
    for e in evidence:
        markup.add(InlineKeyboardButton(e, callback_data=f"select_evidence_{e}"))
    bot.send_message(killer_id, "ممتاز. الآن اختاري **الدليل** الذي سقط منك:", reply_markup=markup)

def prompt_forensic_turn():
    bot.send_message(game_data["killer_id"], "تم تنفيذ الجريمة! الطبيب الشرعي يحقق الآن.")
    bot.send_message(game_data["chat_id"], "تم اكتشاف الجثة! الطبيب الشرعي يفحص مسرح الجريمة بالخاص ليرسل لكم التلميحات... 👨‍⚕️🔎")
    
    f_id = game_data["forensic_id"]
    k_name = game_data["players"][game_data["killer_id"]]["name"]
    w = game_data["crime_details"]["weapon"]
    e = game_data["crime_details"]["evidence"]
    
    bot.send_message(f_id, f"**تفاصيل الجريمة السرية:**\nالقاتلة: {k_name}\nالسلاح: {w}\nالدليل: {e}\n\nدورك الآن مساعدة المحققين.")
    send_hint_category(f_id, "سبب الوفاة")

def send_hint_category(f_id, category):
    options = HINTS[category]
    markup = InlineKeyboardMarkup(row_width=2)
    for opt in options:
        markup.add(InlineKeyboardButton(opt, callback_data=f"hint_{category}_{opt}"))
    bot.send_message(f_id, f"اختاري تلميحاً يصف **{category}**:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("select_weapon_") or call.data.startswith("select_evidence_") or call.data.startswith("hint_"))
def handle_private_actions(call):
    user_id = call.from_user.id
    
    if call.data.startswith("select_weapon_"):
        if user_id != game_data["killer_id"]: return
        weapon = call.data.replace("select_weapon_", "")
        game_data["crime_details"]["weapon"] = weapon
        bot.edit_message_text(f"اخترتِ السلاح: {weapon} 🔪", chat_id=user_id, message_id=call.message.message_id)
        prompt_killer_evidence(user_id)
        
    elif call.data.startswith("select_evidence_"):
        if user_id != game_data["killer_id"]: return
        evidence = call.data.replace("select_evidence_", "")
        game_data["crime_details"]["evidence"] = evidence
        bot.edit_message_text(f"اخترتِ الدليل: {evidence} 🩸", chat_id=user_id, message_id=call.message.message_id)
        prompt_forensic_turn()

    elif call.data.startswith("hint_"):
        if user_id != game_data["forensic_id"]: return
        parts = call.data.split("_")
        category, value = parts[1], parts[2]
        
        bot.edit_message_text(f"أرسلتِ تلميح {category}: {value}", chat_id=user_id, message_id=call.message.message_id)
        bot.send_message(game_data["chat_id"], f"🔎 **تقرير الطبيب الشرعي:**\n- {category}: {value}")
        game_data["hints_given"].append(category)
        
        if "موقع الجريمة" not in game_data["hints_given"]:
             send_hint_category(user_id, "موقع الجريمة")
        else:
             bot.send_message(game_data["chat_id"], "انتهى تقرير الطبيب الشرعي.\n\nبدأ النقاش! 🗣️\nلتوجيه اتهام رسمي، سوي (Reply) على رسالة المشتبه بها واكتبي: `/اتهام`")

# ==========================================
# 6. مرحلة النقاش وتوجيه الاتهام بالأزرار (في الجروب)
# ==========================================

@bot.message_handler(func=lambda message: message.text and message.text.startswith('/اتهام'))
def initiate_accusation(message):
    if not game_data["is_playing"]: return
    if "موقع الجريمة" not in game_data["hints_given"]:
        bot.reply_to(message, "انتظروا حتى ينهي الطبيب الشرعي تقريره!")
        return

    accuser_id = message.from_user.id
    if accuser_id not in game_data["players"]: return
    
    if game_data["players"][accuser_id]["role"] in ["قاتل", "طبيب شرعي"]:
        bot.reply_to(message, "أنتِ لا تستطيعين توجيه اتهام لأنك (قاتل/طبيب شرعي)!")
        return
        
    if "accusers" not in game_data: game_data["accusers"] = []
    if accuser_id in game_data["accusers"]:
        bot.reply_to(message, "لقد استنفدتِ فرصتك الوحيدة في الاتهام! ❌")
        return

    if not message.reply_to_message:
        bot.reply_to(message, "⚠️ لتوجيه اتهام، يجب أن تقومي بالرد (Reply) على رسالة المشتبه بها وتكتبي: `/اتهام`")
        return

    suspect_id = message.reply_to_message.from_user.id
    if suspect_id not in game_data["players"]:
        bot.reply_to(message, "الشخص الذي قمتِ بالرد عليه ليس جزءاً من اللعبة الحالية!")
        return

    game_data["pending_accusations"][accuser_id] = {"suspect_id": suspect_id, "weapon": None}
    suspect_name = game_data["players"][suspect_id]["name"]
    
    all_weapons_in_game = []
    for uid, data in game_data["players"].items():
        if data["role"] != "طبيب شرعي":
             all_weapons_in_game.extend(data["weapons"])
             
    markup = InlineKeyboardMarkup(row_width=2)
    for w in all_weapons_in_game:
        markup.add(InlineKeyboardButton(w, callback_data=f"accuse_W_{accuser_id}_{w}"))

    msg = bot.send_message(message.chat.id, f"المحققة {message.from_user.first_name} تتهم ({suspect_name}).\n\nالرجاء اختيار **سلاح الجريمة** من القائمة:", reply_markup=markup)
    game_data["pending_accusations"][accuser_id]["msg_id"] = msg.message_id

@bot.callback_query_handler(func=lambda call: call.data.startswith("accuse_"))
def process_accusation_buttons(call):
    parts = call.data.split("_")
    step = parts[1]             
    button_owner_id = int(parts[2]) 
    selected_item = parts[3]    
    
    clicker_id = call.from_user.id
    
    if clicker_id != button_owner_id:
        bot.answer_callback_query(call.id, "هذا الاتهام لا يخصك! ✋", show_alert=True)
        return
        
    accuser_name = game_data["players"][clicker_id]["name"]
    suspect_id = game_data["pending_accusations"][clicker_id]["suspect_id"]
    suspect_name = game_data["players"][suspect_id]["name"]
    msg_id = game_data["pending_accusations"][clicker_id]["msg_id"]

    if step == "W":
        game_data["pending_accusations"][clicker_id]["weapon"] = selected_item
        
        all_evidence_in_game = []
        for uid, data in game_data["players"].items():
            if data["role"] != "طبيب شرعي":
                 all_evidence_in_game.extend(data["evidence"])
                 
        markup = InlineKeyboardMarkup(row_width=2)
        for e in all_evidence_in_game:
            markup.add(InlineKeyboardButton(e, callback_data=f"accuse_E_{clicker_id}_{e}"))
            
        bot.edit_message_text(f"تم اختيار السلاح: {selected_item} 🔪\n\nالآن، اختاري **الدليل**:", chat_id=call.message.chat.id, message_id=msg_id, reply_markup=markup)

    elif step == "E":
        guessed_weapon = game_data["pending_accusations"][clicker_id]["weapon"]
        guessed_evidence = selected_item
        
        bot.edit_message_text(f"🚨 تم توجيه الاتهام لـ ({suspect_name})!", chat_id=call.message.chat.id, message_id=msg_id)
        
        game_data["accusers"].append(clicker_id)
        del game_data["pending_accusations"][clicker_id]
        
        actual_killer_id = game_data["killer_id"]
        actual_weapon = game_data["crime_details"]["weapon"]
        actual_evidence = game_data["crime_details"]["evidence"]

        if suspect_id == actual_killer_id and guessed_weapon == actual_weapon and guessed_evidence == actual_evidence:
            bot.send_message(game_data["chat_id"], f"✅ **اتهام صحيح 100%!** ✅\n\n🎉 **فاز المحققون!** 🎉\nتم القبض على القاتلة {game_data['players'][actual_killer_id]['name']}.\n\nالعبوا جريمة جديدة بـ /new_game")
            game_data["is_playing"] = False
            
        else:
            bot.send_message(game_data["chat_id"], f"❌ **اتهام خاطئ!** ❌\nالمحققة {accuser_name} اختارت (سلاح/دليل/متهم) خاطئ، وبذلك تخسر شارة التحقيق (ذهبت فرصتها الوحيدة).")
            
            num_investigators = sum(1 for p in game_data["players"].values() if p["role"] == "محقق")
            if len(game_data["accusers"]) >= num_investigators:
                bot.send_message(game_data["chat_id"], f"💀 **انتهت اللعبة!** 💀\nجميع المحققين فشلوا في توجيه الاتهام الصحيح ونجت القاتلة بفعلتها.\n\n🎉 **فاز القاتل!** 🎉\nالقاتلة الحقيقية هي: {game_data['players'][actual_killer_id]['name']}\nالسلاح: {actual_weapon}\nالدليل: {actual_evidence}\n\nالعبوا جريمة جديدة بـ /new_game")
                game_data["is_playing"] = False

# ==========================================
# 7. تشغيل البوت مع الويب
# ==========================================
if __name__ == "__main__":
    # تشغيل خادم الويب في الخلفية
    t = Thread(target=run_web)
    t.start()
    
    # تشغيل البوت
    bot.polling(none_stop=True)
