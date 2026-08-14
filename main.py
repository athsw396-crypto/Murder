import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import random
import os
import time
from flask import Flask
from threading import Thread

# ==========================================
# 1. إعدادات خادم الويب (لحل مشكلة الـ Ports في Render)
# ==========================================
app = Flask(__name__)

@app.route('/')
def home():
    return "البوت شغال وجاهز للعبة الجريمة والغموض!"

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
    "مفتاح سيارة", "سماعة بلوتوث", "روج (أحمر شفاه)", "قلم حبر", "زر قميص", "قطعة قماش"
]

HINTS_CATEGORIES = {
    1: ("موقع القتل", ["غرفة النوم", "الحمام", "المطبخ", "مكان العمل", "مكان عام", "مكان مهجور"]),
    2: ("سبب الوفاة / الإصابة", ["نزيف حاد", "تسمم مباغت", "اختناق", "مرض مزمن مفاجئ", "صدمة أو ضربة قوية"]),
    3: ("الأدلة المتروكة", ["بقعة دم", "أثر حذاء", "خاتم أو إكسسوار", "منديل ورقي", "زر قميص مقطوع"]),
    4: ("دافع الجريمة", ["انتقام قديم", "طمع ورث", "غيرة وحسد", "خلاف مالي", "إخفاء سر خطير"]),
    5: ("أدلة الشاهد / ملاحظات إضافية", ["صوت عراك خفيف", "رائحة غريبة", "شخص مريب هارب", "توقيت مشبوه", "باب مفتوح"])
}

game_data = {
    "is_playing": False,
    "players": {},          # user_id: {"name": str, "role": str, "weapons": [], "evidence": []}
    "chat_id": None,
    "reg_msg_id": None,
    "killer_id": None,
    "partner_id": None,
    "witness_id": None,
    "crime_details": {"weapon": None, "evidence": None},
    "current_round": 0,     # من 1 إلى 6
    "accusers": [],         # قائمة من خسروا فرصة الاتهام
    "pending_vote": {}      # لتخزين حالة التصويت الجماعي
}

# ==========================================
# 4. مرحلة التسجيل (يبدأ من 5 لاعبين بدون البوت)
# ==========================================
@bot.message_handler(commands=['new_game'])
def start_registration(message):
    if game_data["is_playing"]:
        bot.reply_to(message, "اللعبة قائمة بالفعل! اكتبي /reset لإنهاء اللعبة الحالية.")
        return

    game_data["chat_id"] = message.chat.id
    game_data["players"].clear()
    game_data["current_round"] = 0
    game_data["accusers"].clear()
    game_data["pending_vote"].clear()

    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول للعبة 🟢", callback_data="join"),
               InlineKeyboardButton("خروج 🔴", callback_data="leave"))

    msg = bot.send_message(message.chat.id, "💀 **جريمة جديدة على وشك الحدوث!**\n\nالبوت هو الطبيب الشرعي 👨‍⚕️.\nالحد الأدنى للبدء: 5 لاعبين.\n\nاللاعبون المسجلين (0):\n", reply_markup=markup)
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
            game_data["players"][user_id] = {"name": user_name, "role": "محقق", "weapons": [], "evidence": []}
            bot.answer_callback_query(call.id, "تم تسجيلك كمحقق بنجاح! 🕵️‍♀️")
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
    text = f"💀 **جريمة جديدة على وشك الحدوث!**\n\nالبوت هو الطبيب الشرعي 👨‍⚕️.\nاللاعبون المسجلين ({len(game_data['players'])}):\n{players_list}\n\nلبدء اللعبة (عند الوصول لـ 5 لاعبين فأكثر) اكتبي /start_game"
    
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول للعبة 🟢", callback_data="join"),
               InlineKeyboardButton("خروج 🔴", callback_data="leave"))
    try:
        bot.edit_message_text(text, chat_id=call.message.chat.id, message_id=game_data["reg_msg_id"], reply_markup=markup)
    except:
        pass

@bot.message_handler(commands=['start_game'])
def start_game(message):
    num_players = len(game_data["players"])
    if num_players < 5:
        bot.reply_to(message, f"عذراً، العدد الحالي ({num_players})، ويجب أن يكون 5 لاعبين على الأقل لبدء اللعبة!")
        return

    game_data["is_playing"] = True
    try: bot.unpin_chat_message(message.chat.id, game_data["reg_msg_id"])
    except: pass

    bot.send_message(message.chat.id, "🚨 **أغلقوا الأبواب! وقعت الجريمة!**\nالبوت (الطبيب الشرعي) يستعد لفحص مسرح الجريمة وتوزيع الأدوار بالخاص... ⏳")

    players_list = list(game_data["players"].keys())
    random.shuffle(players_list)

    # توزيع الأدوار حسب العدد
    # 5 لاعبين: 1 قاتل، والباقي محققون
    # 6 لاعبين فأكثر: 1 قاتل، 1 شريك، 1 شاهد عيان، والباقي محققون
    game_data["killer_id"] = players_list[0]
    game_data["players"][game_data["killer_id"]]["role"] = "قاتل"

    if num_players >= 6:
        game_data["partner_id"] = players_list[1]
        game_data["witness_id"] = players_list[2]
        game_data["players"][game_data["partner_id"]]["role"] = "شريك"
        game_data["players"][game_data["witness_id"]]["role"] = "شاهد عيان"
        investigators = players_list[3:]
    else:
        game_data["partner_id"] = None
        game_data["witness_id"] = None
        investigators = players_list[1:]

    for uid in investigators:
        game_data["players"][uid]["role"] = "محقق"

    # توزيع البطاقات (4 أسلحة و4 أدلة لكل لاعب عدا الطبيب)
    needed_cards = len(players_list) * 4
    shuffled_weapons = random.sample(WEAPONS, min(needed_cards, len(WEAPONS)))
    shuffled_evidence = random.sample(EVIDENCE, min(needed_cards, len(EVIDENCE)))

    card_idx = 0
    for uid in players_list:
        p_weapons = shuffled_weapons[card_idx : card_idx + 4]
        p_evidence = shuffled_evidence[card_idx : card_idx + 4]
        card_idx += 4

        game_data["players"][uid]["weapons"] = p_weapons
        game_data["players"][uid]["evidence"] = p_evidence

        role_desc = f"دورك هو: **{game_data['players'][uid]['role']}** 🤫\n\n🔪 أسلحتك:\n" + ", ".join(p_weapons) + "\n\n🩸 أدلتك:\n" + ", ".join(p_evidence)
        if game_data['players'][uid]['role'] == "شاهد عيان":
            role_desc += f"\n\n👀 معلومة الشاهد: القاتل هو ({game_data['players'][game_data['killer_id']]['name']})!"
        elif game_data['players'][uid]['role'] == "شريك":
            role_desc += f"\n\n🤝 معلومة الشريك: القاتل هو ({game_data['players'][game_data['killer_id']]['name']})!"

        try:
            bot.send_message(uid, role_desc, parse_mode="Markdown")
        except:
            bot.send_message(message.chat.id, f"تنبيه: يجب على {game_data['players'][uid]['name']} مراسلة البوت بالخاص أولاً لتصلهم البطاقات!")

    # مطالبة القاتل باختيار السلاح والدليل سراً
    prompt_killer_selection(game_data["killer_id"])

@bot.message_handler(commands=['reset'])
def reset_game(message):
    game_data["is_playing"] = False
    game_data["players"].clear()
    game_data["current_round"] = 0
    game_data["accusers"].clear()
    game_data["pending_vote"].clear()
    game_data["crime_details"] = {"weapon": None, "evidence": None}
    bot.reply_to(message, "🔄 تم تصفير اللعبة وإلغاؤها. لبدء لعبة جديدة اكتبي /new_game")

# ==========================================
# 5. اختيار القاتل لجريمته بالخاص
# ==========================================
def prompt_killer_selection(killer_id):
    weapons = game_data["players"][killer_id]["weapons"]
    markup = InlineKeyboardMarkup(row_width=2)
    for w in weapons:
        markup.add(InlineKeyboardButton(w, callback_data=f"k_weapon_{w}"))
    bot.send_message(killer_id, "أنتِ القاتل 🔪!\nاختاري **سلاح الجريمة** من بطاقاتك:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("k_weapon_") or call.data.startswith("k_evidence_"))
def handle_killer_choices(call):
    uid = call.from_user.id
    if uid != game_data["killer_id"]:
        bot.answer_callback_query(call.id, "هذا الاختيار للقاتل فقط!", show_alert=True)
        return

    if call.data.startswith("k_weapon_"):
        weapon = call.data.replace("k_weapon_", "")
        game_data["crime_details"]["weapon"] = weapon
        bot.edit_message_text(f"اخترتِ السلاح: {weapon} 🔪\n\nالآن اختاري **الدليل الساقط** من بطاقاتك:", chat_id=uid, message_id=call.message.message_id)
        
        evidence = game_data["players"][uid]["evidence"]
        markup = InlineKeyboardMarkup(row_width=2)
        for e in evidence:
            markup.add(InlineKeyboardButton(e, callback_data=f"k_evidence_{e}"))
        bot.edit_message_reply_markup(chat_id=uid, message_id=call.message.message_id, reply_markup=markup)

    elif call.data.startswith("k_evidence_"):
        evidence = call.data.replace("k_evidence_", "")
        game_data["crime_details"]["evidence"] = evidence
        bot.edit_message_text(f"تم تسجيل جريمتك بنجاح ✅\nالسلاح: {game_data['crime_details']['weapon']}\nالدليل: {evidence}", chat_id=uid, message_id=call.message.message_id)
        
        bot.send_message(game_data["chat_id"], "🕵️‍♂️ **بدأت التحقيقات الرسمية!**\nالطبيب الشرعي (البوت) يبدأ الآن الجولة الأولى من التلميحات...")
        # بدء الجولة الأولى
        start_round(1)

# ==========================================
# 6. نظام الجولات (من 1 إلى 5 مع التايمر)
# ==========================================
def start_round(round_num):
    if not game_data["is_playing"]: return
    game_data["current_round"] = round_num

    if round_num > 5:
        # الانتقال للجولة الحاسمة السادسة
        start_final_round()
        return

    cat_name, options = HINTS_CATEGORIES[round_num]
    chosen_hint = random.choice(options)

    # حفظ التلميح أو تنفيذه (هنا البوت كمستكشف يختار التلميح ويرسله)
    bot.send_message(game_data["chat_id"], f"🩺 **[الجولة رقم {round_num}] تقرير الطبيب الشرعي:**\n- {cat_name}: **{chosen_hint}**\n\n⏳ أمامكم 7 دقائق للتفكير والتشاور قبل سؤال الاتهام.")

    # جدولة سؤال التصويت بعد 7 دقائق (420 ثانية)
    # ملاحظة: في بيئة البوت الحقيقية، نستخدم threading.Timer للانتظار 7 دقائق
    import threading
    timer = threading.Timer(420, prompt_vote_question)
    timer.start()

def prompt_vote_question():
    if not game_data["is_playing"]: return
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("نعم 🛑 (بدء التصويت)", callback_data="vote_yes"),
               InlineKeyboardButton("لا ⏩ (إكمال التلميحات)", callback_data="vote_no"))
    
    bot.send_message(game_data["chat_id"], "🕵️‍♀️ **انتهت الـ 7 دقائق أو ترغبون بالقرار؟**\nهل ترغبون في توجيه الاتهام الرسمي الآن؟", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data in ["vote_yes", "vote_no"])
def handle_vote_decision(call):
    if not game_data["is_playing"]: return
    if call.from_user.id not in game_data["players"]:
        bot.answer_callback_query(call.id, "المشاركون في اللعبة فقط يمكنهم التصويت!", show_alert=True)
        return

    if call.data == "vote_yes":
        bot.answer_callback_query(call.id, "تم اختيار (نعم)، نبدأ التصويت الثلاثي!")
        try: bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=None)
        except: pass
        start_triple_voting(is_final=False)
    else:
        bot.answer_callback_query(call.id, "تم اختيار (لا)، ننتظر التلميح القادم.")
        try: bot.edit_message_text("تم اختيار الاستمرار والتأني. ننتظر الجولة التالية...", call.message.chat.id, call.message.message_id)
        except: pass
        
        # الانتقال للجولة التالية بعد انتهاء الوقت أو فوراً إذا اختاروا لا
        next_r = game_data["current_round"] + 1
        start_round(next_r)

# ==========================================
# 7. مرحلة التصويت الثلاثي (دقيقة ونص للجولات، دقيقتان للأخيرة)
# ==========================================
def start_triple_voting(is_final=False):
    # الخطوة 1: التصويت على المشتبه به (القاتل)
    game_data["pending_vote"] = {"suspects": {}, "weapons": {}, "evidence": {}, "step": "suspect", "is_final": is_final}
    
    duration_text = "دقيقتين (120 ثانية)" if is_final else "دقيقة ونص (90 ثانية)"
    markup = InlineKeyboardMarkup(row_width=1)
    for uid, p in game_data["players"].items():
        if p["role"] != "طبيب شرعي":
            markup.add(InlineKeyboardButton(p['name'], callback_data=f"v_sus_{uid}"))

    bot.send_message(game_data["chat_id"], f"🗳️ **مرحلة التصويت (1/3): من هو القاتل؟**\nأمامكم **{duration_text}** لاختيار المشتبه به:", reply_markup=markup)
    
    import threading
    time_limit = 120 if is_final else 90
    threading.Timer(time_limit, process_suspect_vote_result).start()

@bot.callback_query_handler(func=lambda call: call.data.startswith("v_sus_") or call.data.startswith("v_wea_") or call.data.startswith("v_evi_"))
def collect_votes(call):
    uid = call.from_user.id
    if uid not in game_data["players"]: return
    
    data = call.data
    if data.startswith("v_sus_"):
        target_id = int(data.replace("v_sus_", ""))
        game_data["pending_vote"]["suspects"][uid] = target_id
        bot.answer_callback_query(call.id, "تم تسجيل صوتك للمشتبه به!")
    elif data.startswith("v_wea_"):
        w_name = data.replace("v_wea_", "")
        game_data["pending_vote"]["weapons"][uid] = w_name
        bot.answer_callback_query(call.id, "تم تسجيل صوتك للسلاح!")
    elif data.startswith("v_evi_"):
        e_name = data.replace("v_evi_", "")
        game_data["pending_vote"]["evidence"][uid] = e_name
        bot.answer_callback_query(call.id, "تم تسجيل صوتك للدليل!")

def process_suspect_vote_result():
    if not game_data["is_playing"] or "suspects" not in game_data["pending_vote"]: return
    
    votes = game_data["pending_vote"]["suspects"]
    if not votes:
        bot.send_message(game_data["chat_id"], "⏰ انتهى وقت التصويت على المشتبه به ولم تصوت أي محققة!")
        return
        
    # حساب الأكثر تصويتاً
    from collections import Counter
    counts = Counter(votes.values())
    top_suspect_id, _ = counts.most_common(1)[0]
    game_data["pending_vote"]["chosen_suspect"] = top_suspect_id
    
    suspect_name = game_data["players"][top_suspect_id]["name"]
    bot.send_message(game_data["chat_id"], f"🎯 النتيجة للأغلبية في المشتبه به: **{suspect_name}**\n\nالان ننتقل للتصويت الثاني...")
    
    # الانتقال للتصويت الثاني (السلاح)
    start_weapon_vote()

def start_weapon_vote():
    is_final = game_data["pending_vote"].get("is_final", False)
    duration_text = "دقيقتين" if is_final else "دقيقة ونص"
    
    markup = InlineKeyboardMarkup(row_width=2)
    for w in WEAPONS[:10]: # عينة من الأسلحة المتاحة للتصويت
        markup.add(InlineKeyboardButton(w, callback_data=f"v_wea_{w}"))

    bot.send_message(game_data["chat_id"], f"🗳️ **مرحلة التصويت (2/3): ما هو سلاح الجريمة؟**\nأمامكم **{duration_text}** لاختيار السلاح:", reply_markup=markup)
    
    import threading
    time_limit = 120 if is_final else 90
    threading.Timer(time_limit, process_weapon_vote_result).start()

def process_weapon_vote_result():
    if not game_data["is_playing"] or "weapons" not in game_data["pending_vote"]: return
    votes = game_data["pending_vote"]["weapons"]
    
    if votes:
        from collections import Counter
        counts = Counter(votes.values())
        top_weapon, _ = counts.most_common(1)[0]
    else:
        top_weapon = WEAPONS[0]
        
    game_data["pending_vote"]["chosen_weapon"] = top_weapon
    bot.send_message(game_data["chat_id"], f"🔪 السلاح الأكثر تصويتاً هو: **{top_weapon}**\n\nالآن ننتقل للتصويت الأخير...")
    
    start_evidence_vote()

def start_evidence_vote():
    is_final = game_data["pending_vote"].get("is_final", False)
    duration_text = "دقيقتين" if is_final else "دقيقة ونص"
    
    markup = InlineKeyboardMarkup(row_width=2)
    for e in EVIDENCE[:10]:
        markup.add(InlineKeyboardButton(e, callback_data=f"v_evi_{e}"))

    bot.send_message(game_data["chat_id"], f"🗳️ **مرحلة التصويت (3/3): ما هو الدليل المتروك؟**\nأمامكم **{duration_text}** لاختيار الدليل النهائي:", reply_markup=markup)
    
    import threading
    time_limit = 120 if is_final else 90
    threading.Timer(time_limit, evaluate_final_accusation).start()

# ==========================================
# 8. تقييم الاتهام وفرصة شاهد العيان الأخيرة
# ==========================================
def evaluate_final_accusation():
    if not game_data["is_playing"]: return
    votes = game_data["pending_vote"].get("evidence", {})
    if votes:
        from collections import Counter
        counts = Counter(votes.values())
        top_evidence, _ = counts.most_common(1)[0]
    else:
        top_evidence = EVIDENCE[0]

    game_data["pending_vote"]["chosen_evidence"] = top_evidence

    chosen_suspect = game_data["pending_vote"].get("chosen_suspect")
    chosen_weapon = game_data["pending_vote"].get("chosen_weapon")
    chosen_evidence = game_data["pending_vote"].get("chosen_evidence")

    actual_killer = game_data["killer_id"]
    actual_weapon = game_data["crime_details"]["weapon"]
    actual_evidence = game_data["crime_details"]["evidence"]

    bot.send_message(game_data["chat_id"], f"🔍 **نتيجة الاتهام الرسمي:**\n- المشتبه به: {game_data['players'][chosen_suspect]['name']}\n- السلاح: {chosen_weapon}\n- الدليل: {chosen_evidence}")

    # التحقق هل الاتهام صحيح 100%
    if chosen_suspect == actual_killer and chosen_weapon == actual_weapon and chosen_evidence == actual_evidence:
        # الاتهام صحيح! لا يفوزون فوراً، بل نبدأ فرصة شاهد العيان الأخيرة للقاتل والشريك
        trigger_witness_guess_opportunity()
    else:
        # الاتهام خاطئ
        is_final = game_data["pending_vote"].get("is_final", False)
        if is_final:
            # إذا كانت الجولة الأخيرة وخطأ ➔ فوز القاتل والشريك وتنهي اللعبة
            killer_name = game_data["players"][actual_killer]["name"]
            bot.send_message(game_data["chat_id"], f"❌ **اتهام خاطئ في الجولة الحاسمة!**\n\n💀 **انتهت اللعبة! فاز القاتل والشريك!**\nالقاتل الحقيقي كان: {killer_name}\nالسلاح: {actual_weapon}\nالدليل: {actual_evidence}\n\nللبدء من جديد اكتبي /new_game")
            game_data["is_playing"] = False
        else:
            bot.send_message(game_data["chat_id"], "❌ **الاتهام خاطئ!** ضاعت فرصة الاتهام لهذه الجولة، وتستمر الغموض والجولات التالية...")
            # الانتقال للجولة التالية
            next_r = game_data["current_round"] + 1
            start_round(next_r)

def trigger_witness_guess_opportunity():
    bot.send_message(game_data["chat_id"], "✅ **لقد اخترتم العناصر الصحيحة للجريمة بدقة تامة!**\n\nلكن انتظروا... قبل إعلان فوز المحققين رسمياً، يحصل **[القاتل والشريك]** على فرصة أخيره لإنقاذ أنفسهم ومعرفة **(شاهد العيان)**!")
    
    killer_id = game_data["killer_id"]
    partner_id = game_data["partner_id"]
    witness_id = game_data["witness_id"]

    if not witness_id:
        # لو ما فيه شاهد (عدد أقل من 6)، يفوزون المحققين فوراً
        bot.send_message(game_data["chat_id"], "🎉 **فاز المحققون تماماً!** تم القبض على القاتل وكشف الحقيقة بدون شاهد عيان يعيقهم!\n\nلبدء لعبة جديدة اكتبي /new_game")
        game_data["is_playing"] = False
        return

    # إرسال أزرار للقاتل (أو الشريك) لتحديد شاهد العيان
    markup = InlineKeyboardMarkup(row_width=1)
    for uid, p in game_data["players"].items():
        if p["role"] not in ["قاتل", "شريك"]:
            markup.add(InlineKeyboardButton(p['name'], callback_data=f"wit_guess_{uid}"))

    bot.send_message(killer_id, "أمامكم فرصة أخيرة! من هو (شاهد العيان) الذي كشفكم؟", reply_markup=markup)
    if partner_id:
        bot.send_message(partner_id, "أمامكم فرصة أخيرة! من هو (شاهد العيان) الذي كشفكم؟", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("wit_guess_"))
def handle_witness_guess(call):
    uid = call.from_user.id
    if uid not in [game_data["killer_id"], game_data["partner_id"]]:
        bot.answer_callback_query(call.id, "هذا الاختيار خاص بالقاتل والشريك فقط!", show_alert=True)
        return

    guessed_id = int(call.data.replace("wit_guess_", ""))
    actual_witness = game_data["witness_id"]

    if guessed_id == actual_witness:
        witness_name = game_data["players"][actual_witness]["name"]
        bot.send_message(game_data["chat_id"], f"🔥 **مفاجأة صادمة!**\nعرف القاتل والشريك أن ({witness_name}) هو شاهد العيان وقاما بإسكاته في اللحظة الأخيرة!\n\n👑 **فاز القاتل والشريك ونجيا بفعلتهما!**\n\nللبدء من جديد اكتبي /new_game")
        game_data["is_playing"] = False
    else:
        bot.send_message(game_data["chat_id"], "❌ **فشل القاتل والشريك في تخمين شاهد العيان!**\n\n🎉 **فاز المحققون انتصاراً ساحقاً!**\n\nللبدء من جديد اكتبي /new_game")
        game_data["is_playing"] = False

# ==========================================
# 9. الجولة السادسة والأخيرة (الحاسمة)
# ==========================================
def start_final_round():
    if not game_data["is_playing"]: return
    bot.send_message(game_data["chat_id"], "⚡ **[الجولة السادسة والأخيرة - الحاسمة!]**\n\nانتهت جميع التلميحات المتاحة للطبيب الشرعي.\nلا توجد أسئلة استباقية الآن؛ يبدأ **التصويت الثلاثي الإجباري** فوراً لتحديد مصير المدينة!\n\n⏳ كل مرحلة تصويت ستستغرق **دقيقتين كاملتين** للتفكير العميق.")
    
    # بدء التصويت الثلاثي بنظام الجولة الأخيرة (دقيقتين لكل مرحلة)
    start_triple_voting(is_final=True)

# ==========================================
# 10. التشغيل النهائي (Web Service متوافق مع Render)
# ==========================================
if __name__ == "__main__":
    # تشغيل البوت في خلفية الآلة
    Thread(target=lambda: bot.polling(none_stop=True)).start()
    # تشغيل خادم الويب في الواجهة الرئيسية لمنع أخطاء Render Ports
    run_web()
