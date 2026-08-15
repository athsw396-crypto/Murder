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

# --- قواعد وبيانات اللعبة (40 بطاقة لتدعم 10 لاعبين) ---
WEAPONS = [
    "سكين مطبخ", "مسدس", "حبل", "سم فئران", "وسادة", "مضرب بيسبول", "صخرة", "سلك كهربائي",
    "فأس", "مقص", "زجاجة مكسورة", "مطرقة", "حقيبة ثقيلة", "مكواة", "غاز سام", "إبرة ملوثة",
    "عصا خشبية", "مشرط طبي", "دبوس شعر", "شاحن جوال", "مبيد حشري", "منشار", "شفرة حلاقة", 
    "مفك براغي", "سم ثعابين", "عصا بلياردو", "طفاية حريق", "مادة كاوية", "سيف أثري", "رمح",
    "بندقية صيد", "قنبلة موقوتة", "سوط معدني", "قوس وسهم", "سلسلة حديدية", "مادة مشعة", 
    "خنجر مسموم", "مقص شجر", "رمح صيد", "قرميدة ثقيلة"
]

EVIDENCE = [
    "قفاز ممزق", "نظارة مكسورة", "رسالة غامضة", "ساعة يد", "تذكرة سفر", "خاتم", "عطر",
    "بقعة دم", "شعرة", "بصمة حذاء", "منديل", "محفظة", "كوب قهوة", "فاتورة بقالة",
    "مفتاح سيارة", "سماعة بلوتوث", "روج (أحمر شفاه)", "قلم حبر", "زر قميص", "قطعة قماش",
    "إيصال مطعم", "ميدالية مفاتيح", "ولاعة", "بطاقة بنكية", "خصلة شعر مستعار", "عدسة لاصقة", 
    "قصاصة جريدة", "غطاء قلم", "زر معدني", "علكة", "نظارة شمسية", "عقب سيجارة", "قطعة زجاج", 
    "تذكرة سينما", "مشبك ورق", "خريطة ممزقة", "سلسلة مفاتيح", "بطاقة هوية مزيفة", "عدسة مكبرة", "قفاز جلدي"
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
            "current_round": 0, "pending_vote": {},
            "pre_vote": {"active": False, "votes": {}, "round_num": 0, "msg_id": None}
        }
    return games[chat_id]

def reset_game(chat_id):
    if chat_id in games:
        del games[chat_id]

def safe_send(chat_id, text, reply_markup=None):
    try:
        return bot.send_message(chat_id, text, reply_markup=reply_markup, parse_mode="HTML")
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

    reset_game(chat_id) 
    g = get_game(chat_id)

    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول للعبة 🟢", callback_data="join"),
               InlineKeyboardButton("خروج 🔴", callback_data="leave"))

    msg = bot.send_message(chat_id, "💀 <b>جريمة جديدة على وشك الحدوث!</b>\nالحد الأقصى: 10 لاعبين.\n(لإلغاء اللعبة اكتبوا /stop_game)\n\nاللاعبون المسجلين (0):\n", reply_markup=markup, parse_mode="HTML")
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

    reset_game(chat_id)
    bot.reply_to(message, "🛑 <b>تم إلغاء اللعبة وتصفير الغرفة بنجاح!</b>", parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data in ["join", "leave"])
def handle_registration(call):
    chat_id = call.message.chat.id
    g = get_game(chat_id)
    if g["is_playing"]: return bot.answer_callback_query(call.id, "اللعبة بدأت بالفعل!", show_alert=True)

    uid = call.from_user.id
    user_name = call.from_user.first_name.replace('<', '').replace('>', '')

    if call.data == "join":
        if uid in g["players"]: return bot.answer_callback_query(call.id, "أنتِ مسجلة بالفعل!")
        if len(g["players"]) >= 10: return bot.answer_callback_query(call.id, "عذراً، اكتمل العدد (10 لاعبات)!", show_alert=True)
        g["players"][uid] = {"name": user_name, "role": "محقق", "weapons": [], "evidence": []}
        bot.answer_callback_query(call.id, "تم تسجيلك!")
    elif call.data == "leave":
        if uid not in g["players"]: return bot.answer_callback_query(call.id, "أنتِ غير مسجلة أصلاً!")
        del g["players"][uid]
        bot.answer_callback_query(call.id, "تم خروجك!")

    players_list = "\n".join([f"- {p['name']}" for p in g["players"].values()])
    text = f"💀 <b>جريمة جديدة على وشك الحدوث!</b>\nاللاعبون المسجلين ({len(g['players'])}):\n{players_list}\n\nلبدء اللعبة اكتبي /start_game"
    
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("دخول للعبة 🟢", callback_data="join"), InlineKeyboardButton("خروج 🔴", callback_data="leave"))
    try: bot.edit_message_text(text, chat_id, g["reg_msg_id"], reply_markup=markup, parse_mode="HTML")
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
    shuffled_weapons = random.sample(WEAPONS, needed_cards)
    shuffled_evidence = random.sample(EVIDENCE, needed_cards)

    failed_users = []
    card_idx = 0
    for uid in players_list:
        p_weapons = shuffled_weapons[card_idx : card_idx + 4]
        p_evidence = shuffled_evidence[card_idx : card_idx + 4]
        card_idx += 4

        g["players"][uid]["weapons"] = p_weapons
        g["players"][uid]["evidence"] = p_evidence

        role_desc = f"دورك هو: <b>{g['players'][uid]['role']}</b> 🤫\n\n🔪 أسلحتك:\n" + "، ".join(p_weapons) + "\n\n🩸 أدلتك:\n" + "، ".join(p_evidence)
        if g['players'][uid]['role'] == "شاهد عيان": role_desc += f"\n\n👀 معلومة الشاهد: القاتل هو (<b>{g['players'][g['killer_id']]['name']}</b>)!"
        elif g['players'][uid]['role'] == "شريك": role_desc += f"\n\n🤝 معلومة الشريك: القاتل هو (<b>{g['players'][g['killer_id']]['name']}</b>)!"

        if safe_send(uid, role_desc) is None: failed_users.append(g["players"][uid]["name"])

    if failed_users:
        names_str = "، ".join(failed_users)
        bot.send_message(chat_id, f"⚠️ <b>تنبيه:</b> لم تستطع الآتية أسمائهن استلام البطاقات:\n<b>{names_str}</b>\n\n❌ <b>تم إيقاف بدء اللعبة!</b>\nافتحن الخاص واكتبن أي شيء للبوت، ثم اكتبن /start_game مرة أخرى!", parse_mode="HTML")
        return 

    try:
        if g["reg_msg_id"]: bot.unpin_chat_message(chat_id, g["reg_msg_id"])
    except: pass
    g["is_playing"] = True

    bot.send_message(chat_id, "🚨 <b>أغلقوا الأبواب! وقعت الجريمة!</b>\nالقاتل يختار سلاحه ودليله بالخاص الآن...", parse_mode="HTML")
    prompt_killer_selection(chat_id, g["killer_id"])

# ==========================================
# 2. اختيارات القاتل
# ==========================================
def prompt_killer_selection(chat_id, killer_id):
    g = get_game(chat_id)
    markup = InlineKeyboardMarkup(row_width=2)
    for w in g["players"][killer_id]["weapons"]:
        w_idx = WEAPONS.index(w)
        markup.add(InlineKeyboardButton(w, callback_data=f"kw_{chat_id}_{w_idx}"))
    safe_send(killer_id, "أنتِ القاتل 🔪!\nاختاري <b>سلاح الجريمة</b> من بطاقاتك:", reply_markup=markup)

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
        try: bot.edit_message_text(f"اخترتِ السلاح: {weapon} 🔪\nالآن اختاري <b>الدليل الساقط</b>:", call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="HTML")
        except: pass

    elif call.data.startswith("ke_"):
        evidence = EVIDENCE[item_idx]
        g["crime_details"]["evidence"] = evidence
        try: bot.edit_message_text(f"تم تسجيل جريمتك ✅\nالسلاح: {g['crime_details']['weapon']}\nالدليل: {evidence}", call.message.chat.id, call.message.message_id)
        except: pass
        bot.send_message(chat_id, "🕵️‍♂️ <b>بدأت التحقيقات الرسمية!</b>\nالطبيب الشرعي يبدأ الجولة الأولى...", parse_mode="HTML")
        start_round(chat_id, 1)

# ==========================================
# 3. نظام الجولات وتصويت الأغلبية المبدئي (نعم/لا) مباشرة بعد الدليل
# ==========================================
def start_round(chat_id, round_num):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    g["current_round"] = round_num

    if round_num > 5: return start_final_round(chat_id)

    cat_name, options = HINTS_CATEGORIES[round_num]
    hint_msg = f"🩺 <b>[الجولة رقم {round_num}] تقرير الطبيب الشرعي:</b>\n- {cat_name}: <b>{random.choice(options)}</b>"
    
    if round_num < 3:
        bot.send_message(chat_id, f"{hint_msg}\n\n⏳ أمامكم 7 دقائق للتشاور.", parse_mode="HTML")
        def timer_normal():
            g_c = get_game(chat_id)
            if not g_c["is_playing"] or g_c["current_round"] != round_num: return
            bot.send_message(chat_id, "⏳ انتهت الـ 7 دقائق، ننتقل للجولة التالية...")
            start_round(chat_id, round_num + 1)
        threading.Timer(420, timer_normal).start()
    else:
        # إرسال التلميح مباشرة مع سؤال التصويت
        bot.send_message(chat_id, hint_msg, parse_mode="HTML")
        prompt_vote_question(chat_id, round_num)

def prompt_vote_question(chat_id, round_num):
    g = get_game(chat_id)
    if not g["is_playing"] or g["current_round"] != round_num: return
    
    g["pre_vote"] = {"active": True, "votes": {}, "round_num": round_num, "msg_id": None}
    
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(InlineKeyboardButton("نعم 🛑 (تصويت)", callback_data=f"pvote_yes_{chat_id}"),
               InlineKeyboardButton("لا ⏩ (إكمال)", callback_data=f"pvote_no_{chat_id}"))
    
    msg = bot.send_message(chat_id, "🕵️‍♀️ <b>هل ترغبون في توجيه الاتهام الرسمي الآن؟</b>\n(أمامكم دقيقة للتصويت، والقرار للأغلبية)", reply_markup=markup, parse_mode="HTML")
    g["pre_vote"]["msg_id"] = msg.message_id
    
    threading.Timer(60, lambda: evaluate_pre_vote(chat_id, round_num)).start()

@bot.callback_query_handler(func=lambda call: call.data.startswith("pvote_"))
def handle_pre_vote(call):
    parts = call.data.split("_")
    decision, chat_id = parts[1], int(parts[2])
    g = get_game(chat_id)
    
    if not g["is_playing"] or not g.get("pre_vote", {}).get("active"): 
        return bot.answer_callback_query(call.id, "انتهى وقت هذا التصويت!", show_alert=True)
        
    uid = call.from_user.id
    if uid not in g["players"]: return bot.answer_callback_query(call.id, "للاعبين فقط!", show_alert=True)
    
    if uid in g["pre_vote"]["votes"]:
        return bot.answer_callback_query(call.id, "صوتك محسوب مسبقاً!")
        
    g["pre_vote"]["votes"][uid] = decision
    bot.answer_callback_query(call.id, f"تم تسجيل صوتك: {'نعم' if decision == 'yes' else 'لا'}")
    
    # إنهاء التصويت مبكراً لو الكل صوت
    if len(g["pre_vote"]["votes"]) >= len(g["players"]):
        evaluate_pre_vote(chat_id, g["pre_vote"]["round_num"])

def evaluate_pre_vote(chat_id, round_num):
    g = get_game(chat_id)
    if not g["is_playing"] or not g.get("pre_vote", {}).get("active"): return
    if g["pre_vote"]["round_num"] != round_num: return
    
    g["pre_vote"]["active"] = False
    try: bot.edit_message_reply_markup(chat_id, g["pre_vote"]["msg_id"], reply_markup=None)
    except: pass
    
    votes = g["pre_vote"]["votes"].values()
    yes_count = sum(1 for v in votes if v == 'yes')
    no_count = sum(1 for v in votes if v == 'no')
    
    bot.send_message(chat_id, f"📊 <b>نتيجة التصويت المبدئي:</b>\nنعم (نريد الاتهام): {yes_count}\nلا (نكمل الجولة): {no_count}", parse_mode="HTML")
    
    if yes_count > no_count:
        bot.send_message(chat_id, "🛑 <b>الأغلبية اختارت (نعم)!</b> ننتقل فوراً إلى التصويت النهائي...", parse_mode="HTML")
        start_triple_voting(chat_id, is_final=False)
    else:
        # إذا كانت الإجابة لا، البوت ينتظر باقي الـ 7 دقائق (يعني 6 دقائق متبقية بعد استهلاك دقيقة بالتصويت)
        bot.send_message(chat_id, "⏩ <b>الأغلبية اختارت (لا) أو حدث تعادل.</b>\nستكمل الجولة وقتها المتبقي (6 دقائق)...", parse_mode="HTML")
        def timer_resume():
            g_c = get_game(chat_id)
            if not g_c["is_playing"] or g_c["current_round"] != round_num: return
            bot.send_message(chat_id, "⏳ اكتمل وقت الجولة، ننتقل للتالية...")
            start_round(chat_id, round_num + 1)
        threading.Timer(360, timer_resume).start()

# ==========================================
# 4. نظام التصويت الديناميكي الثلاثي (مع العقاب إذا كان خاطئ)
# ==========================================
def start_triple_voting(chat_id, is_final=False):
    g = get_game(chat_id)
    if not g["is_playing"]: return
    g["pending_vote"] = {"suspects": {}, "weapons": {}, "evidence": {}, "is_final": is_final, "s_done": False, "w_done": False, "e_done": False}
    
    markup = InlineKeyboardMarkup(row_width=2)
    for uid, p in g["players"].items():
        markup.add(InlineKeyboardButton(p['name'], callback_data=f"vs_{chat_id}_{uid}"))

    bot.send_message(chat_id, "🗳️ <b>التصويت (1/3): من هو القاتل؟</b>\n(أمامكم دقيقة ونصف، وسينتهي فور تصويت الجميع):", reply_markup=markup, parse_mode="HTML")
    threading.Timer(90, lambda: process_suspect_vote(chat_id)).start()

@bot.callback_query_handler(func=lambda call: call.data.startswith("vs_") or call.data.startswith("vw_") or call.data.startswith("ve_"))
def collect_votes(call):
    parts = call.data.split("_")
    chat_id = int(parts[1])
    g = get_game(chat_id)
    if not g["is_playing"]: return
    
    uid = call.from_user.id
    if uid not in g["players"]: return bot.answer_callback_query(call.id, "للاعبين فقط!")

    total_players = len(g["players"])

    if call.data.startswith("vs_"):
        if uid in g["pending_vote"]["suspects"]: return bot.answer_callback_query(call.id, "صوتك محسوب مسبقاً!")
        g["pending_vote"]["suspects"][uid] = int(parts[2])
        bot.answer_callback_query(call.id, "تم تسجيل صوتك للمشتبه به!")
        if len(g["pending_vote"]["suspects"]) >= total_players and not g["pending_vote"]["s_done"]:
            process_suspect_vote(chat_id)

    elif call.data.startswith("vw_"):
        if uid in g["pending_vote"]["weapons"]: return bot.answer_callback_query(call.id, "صوتك محسوب مسبقاً!")
        g["pending_vote"]["weapons"][uid] = int(parts[2])
        bot.answer_callback_query(call.id, "تم تسجيل صوتك للسلاح!")
        if len(g["pending_vote"]["weapons"]) >= total_players and not g["pending_vote"]["w_done"]:
            process_weapon_vote(chat_id)

    elif call.data.startswith("ve_"):
        if uid in g["pending_vote"]["evidence"]: return bot.answer_callback_query(call.id, "صوتك محسوب مسبقاً!")
        g["pending_vote"]["evidence"][uid] = int(parts[2])
        bot.answer_callback_query(call.id, "تم تسجيل صوتك للدليل!")
        if len(g["pending_vote"]["evidence"]) >= total_players and not g["pending_vote"]["e_done"]:
            evaluate_final_accusation(chat_id)

def process_suspect_vote(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"] or g["pending_vote"].get("s_done"): return
    g["pending_vote"]["s_done"] = True
    
    votes = g["pending_vote"]["suspects"]
    if not votes: 
        bot.send_message(chat_id, "⏰ انتهى الوقت ولم تصوت أي محققة!")
        if g["pending_vote"].get("is_final"):
            bot.send_message(chat_id, "💀 <b>انتهت اللعبة! فاز القاتل لعدم حسمكم الأمر.</b>", parse_mode="HTML")
            reset_game(chat_id)
        else:
            bot.send_message(chat_id, "⏩ ننتقل للجولة التالية مباشرة...")
            start_round(chat_id, g["current_round"] + 1)
        return
        
    top_suspect_id = Counter(votes.values()).most_common(1)[0][0]
    g["pending_vote"]["chosen_suspect"] = top_suspect_id
    bot.send_message(chat_id, f"🎯 المشتبه به الأغلبية: <b>{g['players'][top_suspect_id]['name']}</b>\n\nننتقل للسلاح...", parse_mode="HTML")
    
    markup = InlineKeyboardMarkup(row_width=2)
    for i, w in enumerate(WEAPONS): 
        markup.add(InlineKeyboardButton(w, callback_data=f"vw_{chat_id}_{i}"))
    bot.send_message(chat_id, "🗳️ <b>التصويت (2/3): سلاح الجريمة؟</b>\n(أمامكم دقيقة ونصف):", reply_markup=markup, parse_mode="HTML")
    threading.Timer(90, lambda: process_weapon_vote(chat_id)).start()

def process_weapon_vote(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"] or g["pending_vote"].get("w_done"): return
    g["pending_vote"]["w_done"] = True

    votes = g["pending_vote"]["weapons"]
    top_w_idx = Counter(votes.values()).most_common(1)[0][0] if votes else 0
    g["pending_vote"]["chosen_weapon"] = WEAPONS[top_w_idx]
    bot.send_message(chat_id, f"🔪 السلاح المختار: <b>{WEAPONS[top_w_idx]}</b>\n\nننتقل للدليل...", parse_mode="HTML")
    
    markup = InlineKeyboardMarkup(row_width=2)
    for i, e in enumerate(EVIDENCE):
        markup.add(InlineKeyboardButton(e, callback_data=f"ve_{chat_id}_{i}"))
    bot.send_message(chat_id, "🗳️ <b>التصويت (3/3): الدليل المتروك؟</b>\n(أمامكم دقيقة ونصف):", reply_markup=markup, parse_mode="HTML")
    threading.Timer(90, lambda: evaluate_final_accusation(chat_id)).start()

def evaluate_final_accusation(chat_id):
    g = get_game(chat_id)
    if not g["is_playing"] or g["pending_vote"].get("e_done"): return
    g["pending_vote"]["e_done"] = True

    votes = g["pending_vote"]["evidence"]
    top_e_idx = Counter(votes.values()).most_common(1)[0][0] if votes else 0
    g["pending_vote"]["chosen_evidence"] = EVIDENCE[top_e_idx]

    c_sus = g["pending_vote"]["chosen_suspect"]
    c_wea = g["pending_vote"]["chosen_weapon"]
    c_evi = g["pending_vote"]["chosen_evidence"]

    bot.send_message(chat_id, f"🔍 <b>نتيجة الاتهام:</b>\nالمشتبه به: {g['players'][c_sus]['name']}\nالسلاح: {c_wea}\nالدليل: {c_evi}", parse_mode="HTML")

    if c_sus == g["killer_id"] and c_wea == g["crime_details"]["weapon"] and c_evi == g["crime_details"]["evidence"]:
        trigger_witness_guess_opportunity(chat_id)
    else:
        if g["pending_vote"].get("is_final"):
            bot.send_message(chat_id, f"❌ <b>اتهام خاطئ ونهائي!</b>\nفاز القاتل: {g['players'][g['killer_id']]['name']}!\nالسلاح الحقيقي: {g['crime_details']['weapon']}\nالدليل الحقيقي: {g['crime_details']['evidence']}", parse_mode="HTML")
            reset_game(chat_id)
        else:
            # هنا العقاب اللي سألتي عنه: خسارة الجولة والانتقال للتي تليها مباشرة
            bot.send_message(chat_id, "❌ <b>الاتهام خاطئ!</b> ضاعت فرصتكم في هذه الجولة، ننتقل للجولة التالية مباشرة...", parse_mode="HTML")
            start_round(chat_id, g["current_round"] + 1)

def trigger_witness_guess_opportunity(chat_id):
    g = get_game(chat_id)
    bot.send_message(chat_id, "✅ <b>تطابق تام!</b>\nفرصة القاتل والشريك لإنقاذ أنفسهم بمعرفة (شاهد العيان) بالخاص!", parse_mode="HTML")
    
    if not g["witness_id"]:
        bot.send_message(chat_id, "🎉 <b>فاز المحققون!</b> لا يوجد شاهد عيان لتصفيته.", parse_mode="HTML")
        reset_game(chat_id)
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
        bot.send_message(chat_id, f"🔥 <b>صدمة!</b> كشف القاتل الشاهد ({g['players'][guessed_id]['name']}) وقام بتصفيته! فاز القاتل!", parse_mode="HTML")
    else:
        bot.send_message(chat_id, "❌ <b>فشل القاتل في تخمين الشاهد!</b> فاز المحققون بانتصار ساحق!", parse_mode="HTML")
    reset_game(chat_id)

def start_final_round(chat_id):
    bot.send_message(chat_id, "⚡ <b>الجولة الحاسمة السادسة!</b> التصويت الإجباري يبدأ الآن.", parse_mode="HTML")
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
    return "البوت يعمل بنظام التصويت الفوري المطور!"

if __name__ == "__main__":
    bot.remove_webhook()
    bot.set_webhook(url=WEBHOOK_URL + TOKEN)
    app.run(host='0.0.0.0', port=int(os.environ.get("PORT", 8080)))
