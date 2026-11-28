import html
import itertools
import os
import random
import threading
import time
from collections import Counter
from functools import wraps

import telebot
from flask import Flask, request
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

TOKEN = os.environ.get("BOT_TOKEN")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL")
bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

# ==========================================
# الإعدادات (عدّلها براحتك)
# ==========================================
MIN_PLAYERS = 5            # طبيب شرعي + قاتل + 3 محققين
MAX_PLAYERS = 10
EXTRA_ROLES_FROM = 6       # من 6 لاعبين وفوق: يدخل الشريك وشاهد العيان
CARDS_PER_PLAYER = 4
TOTAL_ROUNDS = 5           # بعد آخر جولة يجي الاتهام النهائي الإجباري
FIRST_VOTE_ROUND = 1       # من هالجولة يبدأ سؤال "نتهم ولا نكمل؟"
ACCUSATIONS_ALLOWED = 2    # عدد فرص الاتهام للمحققين في اللعبة كلها

KILLER_SECONDS = 180       # وقت القاتل يختار السلاح والدليل
FORENSIC_SECONDS = 180     # وقت الطبيب الشرعي يكتب تقرير الجولة
DISCUSSION_SECONDS = 300   # وقت النقاش بعد كل تقرير
FINAL_DISCUSSION_SECONDS = 420  # نقاش الجولة الأخيرة قبل الاتهام النهائي
PRE_VOTE_SECONDS = 60      # تصويت "نتهم ولا نكمل؟"
VOTE_SECONDS = 90          # كل مرحلة من مراحل الاتهام
RUNOFF_SECONDS = 60        # إعادة التصويت عند التعادل
WITNESS_GUESS_SECONDS = 90 # وقت القاتل يخمن الشاهد

ROLE_FORENSIC = "الطبيب الشرعي"
ROLE_KILLER = "القاتل"
ROLE_PARTNER = "الشريك"
ROLE_WITNESS = "شاهد العيان"
ROLE_INVESTIGATOR = "محقق"

# ==========================================
# البطاقات
# ==========================================
WEAPONS = [
    "سكين مطبخ", "مسدس", "حبل", "سم فئران", "وسادة", "مضرب بيسبول", "صخرة", "سلك كهربائي",
    "فأس", "مقص", "زجاجة مكسورة", "مطرقة", "حقيبة ثقيلة", "مكواة", "غاز سام", "إبرة ملوثة",
    "عصا خشبية", "مشرط طبي", "دبوس شعر", "شاحن جوال", "مبيد حشري", "منشار", "شفرة حلاقة",
    "مفك براغي", "سم ثعابين", "عصا بلياردو", "طفاية حريق", "مادة كاوية", "سيف أثري", "رمح",
    "بندقية صيد", "قنبلة موقوتة", "سوط معدني", "قوس وسهم", "سلسلة حديدية", "مادة مشعة",
    "خنجر مسموم", "مقص شجر", "رمح صيد", "قرميدة ثقيلة",
]

EVIDENCE = [
    "قفاز ممزق", "نظارة مكسورة", "رسالة غامضة", "ساعة يد", "تذكرة سفر", "خاتم", "عطر",
    "بقعة دم", "شعرة", "بصمة حذاء", "منديل", "محفظة", "كوب قهوة", "فاتورة بقالة",
    "مفتاح سيارة", "سماعة بلوتوث", "روج (أحمر شفاه)", "قلم حبر", "زر قميص", "قطعة قماش",
    "إيصال مطعم", "ميدالية مفاتيح", "ولاعة", "بطاقة بنكية", "خصلة شعر مستعار", "عدسة لاصقة",
    "قصاصة جريدة", "غطاء قلم", "زر معدني", "علكة", "نظارة شمسية", "عقب سيجارة", "قطعة زجاج",
    "تذكرة سينما", "مشبك ورق", "خريطة ممزقة", "سلسلة مفاتيح", "بطاقة هوية مزيفة", "عدسة مكبرة", "قفاز جلدي",
]

# ==========================================
# بطاقات تقرير الطبيب الشرعي
# البطاقة 0 و 1 ثابتة في الجولة الأولى، والباقي يختار منها الطبيب كل جولة
# ==========================================
TILES = [
    ("سبب الوفاة", ["اختناق", "ضربة قوية", "نزيف حاد", "تسمم", "حرق أو صعق", "مرض أو مضاعفات"]),
    ("موقع الجريمة", ["غرفة نوم", "مطبخ", "حمام", "مكان عمل", "مكان عام", "مكان مهجور"]),
    ("مادة السلاح", ["معدن", "خشب", "مادة كيميائية", "قماش أو حبال", "زجاج أو حجر", "كهربائي أو إلكتروني"]),
    ("شكل السلاح", ["حاد", "ثقيل", "طويل", "صغير", "سائل أو غاز", "ناري"]),
    ("نوع الدليل", ["شيء شخصي", "ورقة", "ملابس أو إكسسوار", "جهاز إلكتروني", "أثر جسدي", "أداة يومية"]),
    ("حجم الدليل", ["أصغر من الإصبع", "بحجم الكف", "بحجم الكتاب", "كبير", "خفيف جداً", "ثقيل"]),
    ("حالة الجثة", ["دافئة", "باردة", "متيبسة", "منقولة من مكانها", "مغطاة", "سليمة ظاهرياً"]),
    ("مسرح الجريمة", ["مرتب", "فوضوي", "آثار سحب", "زجاج مكسور", "آثار أقدام", "رائحة حريق"]),
    ("وقت الجريمة", ["الفجر", "الصباح", "الظهر", "العصر", "المغرب", "منتصف الليل"]),
    ("مدة الجريمة", ["لحظات", "دقائق", "أقل من ساعة", "ساعات", "على مراحل", "غير معروفة"]),
    ("دافع الجريمة", ["انتقام", "طمع أو ورث", "غيرة", "خلاف مالي", "إخفاء سر", "بدون دافع واضح"]),
    ("انطباع عن القاتل", ["هادئ ومخطط", "متهور", "عنده خبرة", "مرتبك", "قريب من الضحية", "غريب عن الضحية"]),
    ("ملاحظة شاهد", ["صوت عراك", "رائحة غريبة", "شخص يهرب", "ضوء مطفأ", "باب مفتوح", "لا شيء غريب"]),
]
FIXED_TILES = [0, 1]
TILE_OFFER_SIZE = 3

assert (MAX_PLAYERS - 1) * CARDS_PER_PLAYER <= min(len(WEAPONS), len(EVIDENCE)), "البطاقات ما تكفي لهذا العدد"

# ==========================================
# الحالة والأدوات المساعدة
# ==========================================
games = {}
lock = threading.RLock()          # يمنع تداخل الأزرار والمؤقتات مع بعض
_phase_ids = itertools.count(1)   # رقم فريد لكل مرحلة: أي زر أو مؤقت قديم يُتجاهل تلقائياً


def locked(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        with lock:
            return fn(*args, **kwargs)
    return wrapper


def esc(text):
    return html.escape(str(text), quote=False)


def send(chat_id, text, markup=None):
    try:
        return bot.send_message(chat_id, text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        return None


def edit(chat_id, msg_id, text, markup=None):
    if not msg_id:
        return
    try:
        bot.edit_message_text(text, chat_id, msg_id, reply_markup=markup, parse_mode="HTML")
    except Exception:
        pass


def clear_buttons(chat_id, msg_id):
    if not msg_id:
        return
    try:
        bot.edit_message_reply_markup(chat_id, msg_id, reply_markup=None)
    except Exception:
        pass


def answer(call, text="", alert=False):
    try:
        bot.answer_callback_query(call.id, text, show_alert=alert)
    except Exception:
        pass


def msg_id_of(msg):
    return msg.message_id if msg else None


def cb(prefix, chat_id, pid, *args):
    return ":".join([prefix, str(chat_id), str(pid), *map(str, args)])


def keyboard(buttons, row_width=2):
    markup = InlineKeyboardMarkup(row_width=row_width)
    markup.add(*[InlineKeyboardButton(text, callback_data=data) for text, data in buttons])
    return markup


def new_game_state():
    return {
        "phase": "registration", "phase_id": next(_phase_ids),
        "players": {}, "reg_msg_id": None,
        "forensic_id": None, "killer_id": None, "partner_id": None, "witness_id": None,
        "weapon": None, "evidence": None, "killer_msg_id": None,
        "round": 0, "hints": [], "used_tiles": set(), "forensic": None,
        "accusations_left": ACCUSATIONS_ALLOWED,
        "pre_vote": None, "accusation": None, "vote": None, "witness_msgs": [],
        "discussion_ends": 0, "early_round": 0,
    }


def new_phase(g, name):
    g["phase"] = name
    g["phase_id"] = next(_phase_ids)
    return g["phase_id"]


def schedule(chat_id, seconds, fn, *args):
    """مؤقت مربوط بالمرحلة الحالية: لو تغيرت المرحلة قبل ما يخلص، ما يسوي شي."""
    pid = games[chat_id]["phase_id"]

    def run():
        with lock:
            g = games.get(chat_id)
            if g is None or g["phase_id"] != pid:
                return
            fn(chat_id, *args)

    timer = threading.Timer(seconds, run)
    timer.daemon = True
    timer.start()


def name_of(g, uid):
    return esc(g["players"][uid]["name"])


def voters(g):
    """كل اللاعبين يصوتون ما عدا الطبيب الشرعي (القاتل والشريك يصوتون عشان ما ينكشفون)."""
    return [uid for uid in g["players"] if uid != g["forensic_id"]]


def minutes(seconds):
    m, sec = divmod(int(seconds), 60)
    if m == 0:
        return f"{sec} ثانية"
    words = {1: "دقيقة", 2: "دقيقتين"}
    text = words.get(m, f"{m} دقائق" if m <= 10 else f"{m} دقيقة")
    return text + (f" و{sec} ثانية" if sec else "")


def reset_game(chat_id):
    g = games.pop(chat_id, None)
    if g and g.get("reg_msg_id"):
        try:
            bot.unpin_chat_message(chat_id, g["reg_msg_id"])
        except Exception:
            pass


def crime_summary(g):
    return (f"🔪 القاتل: <b>{name_of(g, g['killer_id'])}</b>\n"
            f"🗡️ السلاح: <b>{esc(WEAPONS[g['weapon']])}</b>\n"
            f"🩸 الدليل: <b>{esc(EVIDENCE[g['evidence']])}</b>")


def report_text(g):
    if not g["hints"]:
        return "(ما فيه تلميحات للحين)"
    return "\n".join(f"• {esc(TILES[t][0])}: <b>{esc(TILES[t][1][o])}</b>" for _, t, o in g["hints"])


# ==========================================
# 1. التسجيل
# ==========================================
def registration_text(g):
    names = "\n".join(f"- {esc(p['name'])}" for p in g["players"].values()) or "(لا أحد للحين)"
    return ("💀 <b>جريمة جديدة على وشك الحدوث!</b>\n"
            f"من {MIN_PLAYERS} إلى {MAX_PLAYERS} لاعبين.\n"
            "⚠️ لازم كل لاعب يفتح خاص البوت ويضغط Start قبل البدء.\n\n"
            f"اللاعبون المسجلون ({len(g['players'])}):\n{names}\n\n"
            "للبدء: /start_game | للإلغاء: /stop_game | الشرح: /rules")


def registration_markup():
    return keyboard([("دخول للعبة 🟢", "join"), ("خروج 🔴", "leave")])


@bot.message_handler(commands=["rules", "help"])
def cmd_rules(message):
    send(message.chat.id,
         "📖 <b>طريقة اللعب</b>\n\n"
         f"🩺 <b>{ROLE_FORENSIC}</b>: يعرف الحل كامل، وممنوع يكتب في القروب. "
         "كل جولة يختار تلميح من تقريره عشان يوجّه المحققين.\n"
         f"🔪 <b>{ROLE_KILLER}</b>: يختار سلاح ودليل من بطاقاته، ويحاول يضلل الكل.\n"
         f"🤝 <b>{ROLE_PARTNER}</b> (من {EXTRA_ROLES_FROM} لاعبين): يعرف القاتل والجريمة ويساعده.\n"
         f"👀 <b>{ROLE_WITNESS}</b> (من {EXTRA_ROLES_FROM} لاعبين): يعرف القاتل وشريكه بدون ما يعرف مين مين.\n"
         f"🕵️ <b>{ROLE_INVESTIGATOR}</b>: يحلل التقرير ويكشف القاتل.\n\n"
         "🎯 <b>الفوز</b>: المحققون لازم يحددون القاتل والسلاح والدليل صح. "
         "السلاح والدليل لازم يكونون من بطاقات المتهم نفسه.\n"
         f"🛡️ عندكم {ACCUSATIONS_ALLOWED} فرص اتهام بس، والاتهام الخاطئ يخصم فرصة.\n"
         "😈 لو انكشف القاتل، يقدر يربح إذا عرف مين شاهد العيان!")


@bot.message_handler(commands=["new_game"])
@locked
def cmd_new_game(message):
    chat_id = message.chat.id
    if message.chat.type == "private":
        return bot.reply_to(message, "اللعبة تنلعب داخل قروب، ضيف البوت للقروب واكتب /new_game هناك.")
    if chat_id in games:
        return bot.reply_to(message, "⚠️ فيه لعبة شغالة أو تسجيل مفتوح! للإلغاء: /stop_game")

    g = games[chat_id] = new_game_state()
    g["reg_msg_id"] = msg_id_of(send(chat_id, registration_text(g), registration_markup()))
    try:
        bot.pin_chat_message(chat_id, g["reg_msg_id"])
    except Exception:
        pass


@bot.message_handler(commands=["stop_game", "stop"])
@locked
def cmd_stop_game(message):
    if message.chat.id not in games:
        return bot.reply_to(message, "ما فيه لعبة شغالة أساساً!")
    reset_game(message.chat.id)
    bot.reply_to(message, "🛑 <b>تم إلغاء اللعبة وتصفير الغرفة!</b>", parse_mode="HTML")


@bot.callback_query_handler(func=lambda call: call.data in ("join", "leave"))
@locked
def on_registration(call):
    chat_id = call.message.chat.id
    g = games.get(chat_id)
    if not g or g["phase"] != "registration":
        return answer(call, "التسجيل مقفل!", True)

    uid = call.from_user.id
    if call.data == "join":
        if uid in g["players"]:
            return answer(call, "أنت مسجل من قبل!")
        if len(g["players"]) >= MAX_PLAYERS:
            return answer(call, f"اكتمل العدد ({MAX_PLAYERS} لاعبين)!", True)
        g["players"][uid] = {"name": call.from_user.first_name or "لاعب", "role": None,
                             "weapons": [], "evidence": []}
        answer(call, "تم تسجيلك ✅")
    else:
        if uid not in g["players"]:
            return answer(call, "أنت مو مسجل أصلاً!")
        del g["players"][uid]
        answer(call, "تم خروجك")

    edit(chat_id, g["reg_msg_id"], registration_text(g), registration_markup())


# ==========================================
# 2. توزيع الأدوار والبطاقات
# ==========================================
def cards_text(p):
    return ("🔪 أسلحتك:\n" + "، ".join(WEAPONS[i] for i in p["weapons"]) +
            "\n\n🩸 أدلتك:\n" + "، ".join(EVIDENCE[i] for i in p["evidence"]))


def role_message(g, uid):
    p = g["players"][uid]
    role = p["role"]
    if role == ROLE_FORENSIC:
        return (f"🩺 أنت <b>{ROLE_FORENSIC}</b>!\n\n"
                "تعرف الحل كامل، ودورك تساعد المحققين بالتلميحات فقط.\n"
                "🚫 ممنوع تكتب أي شي في القروب!\n"
                "بتوصلك تفاصيل الجريمة أول ما يختار القاتل.")

    text = f"دورك: <b>{role}</b> 🤫\n\n{esc(cards_text(p))}"
    if role == ROLE_KILLER:
        text += "\n\n😈 هدفك: تضلل المحققين لين تخلص الجولات."
        if g["partner_id"]:
            text += f"\n🤝 شريكك: <b>{name_of(g, g['partner_id'])}</b>"
    elif role == ROLE_PARTNER:
        text += (f"\n\n🤝 القاتل هو: <b>{name_of(g, g['killer_id'])}</b>\n"
                 "ساعده يضلل المحققين، وبتوصلك تفاصيل الجريمة بعد ما يختار.")
    elif role == ROLE_WITNESS:
        pair = [g["killer_id"], g["partner_id"]]
        random.shuffle(pair)
        text += (f"\n\n👀 شفت اثنين: <b>{name_of(g, pair[0])}</b> و <b>{name_of(g, pair[1])}</b>\n"
                 "واحد منهم القاتل والثاني شريكه، بس ما تعرف مين مين.\n"
                 "⚠️ انتبه! لو انكشف القاتل وعرف إنك الشاهد، يفوز هو.")
    else:
        text += "\n\n🕵️ هدفك: تحلل تقرير الطبيب الشرعي وتكشف القاتل وسلاحه ودليله."
    return text


@bot.message_handler(commands=["start_game"])
@locked
def cmd_start_game(message):
    chat_id = message.chat.id
    g = games.get(chat_id)
    if not g:
        return bot.reply_to(message, "ما فيه تسجيل مفتوح، اكتبوا /new_game أول.")
    if g["phase"] != "registration":
        return bot.reply_to(message, "⚠️ اللعبة بدأت من قبل!")
    if len(g["players"]) < MIN_PLAYERS:
        return bot.reply_to(message, f"لازم {MIN_PLAYERS} لاعبين على الأقل! (المسجلين: {len(g['players'])})")

    ids = list(g["players"])
    random.shuffle(ids)
    g["forensic_id"], g["killer_id"] = ids[0], ids[1]
    rest = ids[2:]
    g["partner_id"] = g["witness_id"] = None
    if len(ids) >= EXTRA_ROLES_FROM:
        g["partner_id"], g["witness_id"] = rest[0], rest[1]

    for uid in ids:
        g["players"][uid].update(role=ROLE_INVESTIGATOR, weapons=[], evidence=[])
    g["players"][g["forensic_id"]]["role"] = ROLE_FORENSIC
    g["players"][g["killer_id"]]["role"] = ROLE_KILLER
    if g["partner_id"]:
        g["players"][g["partner_id"]]["role"] = ROLE_PARTNER
        g["players"][g["witness_id"]]["role"] = ROLE_WITNESS

    holders = [uid for uid in ids if uid != g["forensic_id"]]
    needed = len(holders) * CARDS_PER_PLAYER
    weapons = random.sample(range(len(WEAPONS)), needed)
    evidence = random.sample(range(len(EVIDENCE)), needed)
    for i, uid in enumerate(holders):
        part = slice(i * CARDS_PER_PLAYER, (i + 1) * CARDS_PER_PLAYER)
        g["players"][uid]["weapons"] = weapons[part]
        g["players"][uid]["evidence"] = evidence[part]

    failed = [name_of(g, uid) for uid in ids if send(uid, role_message(g, uid)) is None]
    if failed:
        return send(chat_id,
                    "⚠️ <b>ما قدرت أرسل البطاقات لـ:</b>\n" + "، ".join(failed) +
                    "\n\n❌ <b>توقف البدء!</b> افتحوا خاص البوت واضغطوا Start، "
                    "وبعدها اكتبوا /start_game مرة ثانية (الأدوار بتتوزع من جديد).")

    try:
        bot.unpin_chat_message(chat_id, g["reg_msg_id"])
    except Exception:
        pass

    extras = " وشريكه وشاهد عيان" if g["partner_id"] else ""
    send(chat_id,
         "🚨 <b>أغلقوا الأبواب! وقعت الجريمة!</b>\n\n"
         f"🩺 {ROLE_FORENSIC}: <b>{name_of(g, g['forensic_id'])}</b>\n"
         "(يعرف الحل، وممنوع يتكلم في القروب. يساعدكم بالتقارير فقط)\n\n"
         f"👥 بينكم قاتل{extras}.\n"
         f"🛡️ عندكم {ACCUSATIONS_ALLOWED} فرص اتهام في اللعبة كلها.\n\n"
         "القاتل يختار سلاحه ودليله بالخاص الحين...")
    start_killer_pick(chat_id)


# ==========================================
# 3. اختيار القاتل
# ==========================================
def start_killer_pick(chat_id):
    g = games[chat_id]
    pid = new_phase(g, "killer_pick")
    killer = g["players"][g["killer_id"]]
    markup = keyboard([(WEAPONS[i], cb("kw", chat_id, pid, i)) for i in killer["weapons"]])
    g["killer_msg_id"] = msg_id_of(send(
        g["killer_id"], f"🔪 اختر <b>سلاح الجريمة</b> من بطاقاتك ({minutes(KILLER_SECONDS)}):", markup))
    schedule(chat_id, KILLER_SECONDS, killer_timeout)


def on_killer_weapon(call, chat_id, g, args):
    if call.from_user.id != g["killer_id"]:
        return answer(call, "هذا الاختيار للقاتل فقط!", True)
    idx = int(args[0])
    if g["weapon"] is not None or idx not in g["players"][g["killer_id"]]["weapons"]:
        return answer(call)
    g["weapon"] = idx
    answer(call, "تم اختيار السلاح")
    markup = keyboard([(EVIDENCE[i], cb("ke", chat_id, g["phase_id"], i))
                       for i in g["players"][g["killer_id"]]["evidence"]])
    edit(call.message.chat.id, call.message.message_id,
         f"🗡️ السلاح: <b>{esc(WEAPONS[idx])}</b>\nالحين اختر <b>الدليل اللي طاح منك</b>:", markup)


def on_killer_evidence(call, chat_id, g, args):
    if call.from_user.id != g["killer_id"]:
        return answer(call, "هذا الاختيار للقاتل فقط!", True)
    idx = int(args[0])
    if g["weapon"] is None or g["evidence"] is not None or idx not in g["players"][g["killer_id"]]["evidence"]:
        return answer(call)
    g["evidence"] = idx
    answer(call, "تم تسجيل الجريمة")
    edit(call.message.chat.id, call.message.message_id,
         f"✅ تم تسجيل جريمتك\n🗡️ السلاح: {esc(WEAPONS[g['weapon']])}\n🩸 الدليل: {esc(EVIDENCE[idx])}")
    finish_killer_pick(chat_id)


def killer_timeout(chat_id):
    g = games[chat_id]
    killer = g["players"][g["killer_id"]]
    if g["weapon"] is None:
        g["weapon"] = random.choice(killer["weapons"])
    if g["evidence"] is None:
        g["evidence"] = random.choice(killer["evidence"])
    edit(g["killer_id"], g["killer_msg_id"],
         f"⌛ خلص وقتك، فاخترت لك:\n🗡️ السلاح: {esc(WEAPONS[g['weapon']])}\n🩸 الدليل: {esc(EVIDENCE[g['evidence']])}")
    finish_killer_pick(chat_id)


def finish_killer_pick(chat_id):
    g = games[chat_id]
    send(g["forensic_id"], f"🩺 <b>تفاصيل الجريمة (سرية):</b>\n{crime_summary(g)}\n\n"
                           "بيوصلك طلب التقرير مع بداية كل جولة.")
    if g["partner_id"]:
        send(g["partner_id"], f"🤝 <b>القاتل نفّذ الجريمة:</b>\n{crime_summary(g)}")
    send(chat_id, "🕵️ <b>بدأت التحقيقات الرسمية!</b>")
    start_round(chat_id, 1)


# ==========================================
# 4. الجولات وتقرير الطبيب الشرعي
# ==========================================
def start_round(chat_id, n):
    g = games[chat_id]
    g["round"] = n
    if n > TOTAL_ROUNDS:
        return start_accusation(chat_id, final=True)

    # الجولة الأولى: سبب الوفاة + الموقع. بعدها: الطبيب يختار بطاقة جديدة كل جولة
    queue = list(FIXED_TILES) if n == 1 else [None]
    g["forensic"] = {"queue": queue, "tile": None, "offer": [], "msg_id": None}
    new_phase(g, "forensic")
    send(chat_id, f"🩺 <b>الجولة {n}/{TOTAL_ROUNDS}</b>: الطبيب الشرعي يكتب تقريره...")
    prompt_forensic(chat_id)
    schedule(chat_id, FORENSIC_SECONDS, forensic_timeout)


def prompt_forensic(chat_id):
    g = games[chat_id]
    f = g["forensic"]
    pid = g["phase_id"]
    item = f["queue"].pop(0)
    header = f"{crime_summary(g)}\n\n📋 التقرير الحالي:\n{report_text(g)}\n\n"

    if item is None:
        unused = [t for t in range(len(TILES)) if t not in g["used_tiles"]]
        f["offer"] = random.sample(unused, min(TILE_OFFER_SIZE, len(unused)))
        markup = keyboard([(TILES[t][0], cb("ft", chat_id, pid, t)) for t in f["offer"]], row_width=1)
        text = header + f"🃏 <b>الجولة {g['round']}</b>: اختر نوع التلميح اللي بتضيفه:"
    else:
        f["tile"] = item
        text = header + option_prompt(item)
        markup = option_markup(chat_id, pid, item)

    f["msg_id"] = msg_id_of(send(g["forensic_id"], text, markup))


def option_prompt(tile):
    return f"🩺 <b>{esc(TILES[tile][0])}</b>: اختر الخيار الأقرب للجريمة:"


def option_markup(chat_id, pid, tile):
    return keyboard([(opt, cb("fo", chat_id, pid, i)) for i, opt in enumerate(TILES[tile][1])])


def on_forensic_tile(call, chat_id, g, args):
    if call.from_user.id != g["forensic_id"]:
        return answer(call, "للطبيب الشرعي فقط!", True)
    f = g["forensic"]
    tile = int(args[0])
    if f["tile"] is not None or tile not in f["offer"]:
        return answer(call)
    f["tile"] = tile
    answer(call)
    edit(call.message.chat.id, call.message.message_id, option_prompt(tile),
         option_markup(chat_id, g["phase_id"], tile))


def on_forensic_option(call, chat_id, g, args):
    if call.from_user.id != g["forensic_id"]:
        return answer(call, "للطبيب الشرعي فقط!", True)
    f = g["forensic"]
    tile, opt = f["tile"], int(args[0])
    if tile is None or not 0 <= opt < len(TILES[tile][1]):
        return answer(call)

    g["hints"].append((g["round"], tile, opt))
    g["used_tiles"].add(tile)
    f["tile"] = None
    answer(call, "تم إرسال التلميح")
    edit(call.message.chat.id, call.message.message_id,
         f"✅ أرسلت: {esc(TILES[tile][0])} ← <b>{esc(TILES[tile][1][opt])}</b>")
    send(chat_id,
         f"🩺 <b>تقرير الطبيب الشرعي (الجولة {g['round']})</b>\n"
         f"🆕 {esc(TILES[tile][0])}: <b>{esc(TILES[tile][1][opt])}</b>\n\n"
         f"📋 <b>التقرير كامل:</b>\n{report_text(g)}")

    if f["queue"]:
        prompt_forensic(chat_id)
    else:
        begin_discussion(chat_id)


def forensic_timeout(chat_id):
    g = games[chat_id]
    clear_buttons(g["forensic_id"], g["forensic"]["msg_id"])
    send(g["forensic_id"], "⌛ خلص وقت التقرير لهالجولة.")
    send(chat_id, "⌛ تأخر الطبيب الشرعي، فهالجولة ما فيها تلميح جديد.")
    begin_discussion(chat_id)


def begin_discussion(chat_id, seconds=None):
    g = games[chat_id]
    pid = new_phase(g, "discussion")
    resumed = seconds is not None
    last_round = g["round"] >= TOTAL_ROUNDS
    if seconds is None:
        seconds = FINAL_DISCUSSION_SECONDS if last_round else DISCUSSION_SECONDS
    g["discussion_ends"] = time.time() + seconds

    if last_round:
        after = "بعدها <b>الاتهام النهائي</b>!"
    elif g["round"] >= FIRST_VOTE_ROUND:
        after = "بعدها تصوتون: نتهم الحين ولا نكمل؟"
    else:
        after = "بعدها ننتقل للجولة التالية."
    text = f"💬 عندكم <b>{minutes(seconds)}</b> للنقاش. {after}"

    # زر الاتهام المبكر: مرة وحدة كل جولة (عشان محد يزعج بالتصويت)
    markup = None
    if not last_round and g["round"] >= FIRST_VOTE_ROUND and g["early_round"] != g["round"]:
        text += "\n\nلو عرفتوا من بدري، اضغطوا الزر ونصوّت على الاتهام الحين 👇"
        markup = keyboard([("🛑 عرفنا! نبي نتهم", cb("ea", chat_id, pid))], row_width=1)
    if resumed:
        text = "🔄 نكمل النقاش. " + text
    g["discussion_msg"] = msg_id_of(send(chat_id, text, markup))
    schedule(chat_id, seconds, end_discussion)


def on_early_accuse(call, chat_id, g, args):
    uid = call.from_user.id
    if uid not in voters(g):
        return answer(call, "للاعبين فقط (الطبيب الشرعي ما يصوت)!", True)
    answer(call)
    clear_buttons(chat_id, g.get("discussion_msg"))
    g["early_round"] = g["round"]
    send(chat_id, f"🛑 <b>{name_of(g, uid)}</b> يطلب اتهام مبكر!")
    start_pre_vote(chat_id, early=True)


def end_discussion(chat_id):
    g = games[chat_id]
    clear_buttons(chat_id, g.get("discussion_msg"))
    send(chat_id, "⏳ انتهى وقت النقاش.")
    if g["round"] >= TOTAL_ROUNDS:
        start_round(chat_id, g["round"] + 1)   # الاتهام النهائي
    elif g["round"] >= FIRST_VOTE_ROUND:
        start_pre_vote(chat_id)
    else:
        start_round(chat_id, g["round"] + 1)


# ==========================================
# 5. تصويت "نتهم ولا نكمل؟"
# ==========================================
def start_pre_vote(chat_id, early=False):
    g = games[chat_id]
    remaining = max(0, int(g["discussion_ends"] - time.time())) if early else 0
    pid = new_phase(g, "pre_vote")
    g["pre_vote"] = {"votes": {}, "msg_id": None, "remaining": remaining}
    markup = keyboard([("نعم 🛑 نتهم", cb("pv", chat_id, pid, "y")),
                       ("لا ⏩ نكمل", cb("pv", chat_id, pid, "n"))])
    g["pre_vote"]["msg_id"] = msg_id_of(send(
        chat_id,
        "🕵️ <b>توجهون اتهام رسمي الحين؟</b>\n"
        f"باقي لكم <b>{g['accusations_left']}</b> فرصة اتهام. القرار للأغلبية ({minutes(PRE_VOTE_SECONDS)}).",
        markup))
    schedule(chat_id, PRE_VOTE_SECONDS, close_pre_vote)


def on_pre_vote(call, chat_id, g, args):
    uid = call.from_user.id
    if uid not in voters(g):
        return answer(call, "التصويت للاعبين فقط (الطبيب الشرعي ما يصوت)!", True)
    votes = g["pre_vote"]["votes"]
    if uid in votes:
        return answer(call, "صوتك محسوب!")
    votes[uid] = args[0]
    answer(call, f"تم تسجيل صوتك: {'نعم' if args[0] == 'y' else 'لا'}")
    if len(votes) >= len(voters(g)):
        close_pre_vote(chat_id)


def close_pre_vote(chat_id):
    g = games[chat_id]
    clear_buttons(chat_id, g["pre_vote"]["msg_id"])
    values = list(g["pre_vote"]["votes"].values())
    yes, no = values.count("y"), values.count("n")
    send(chat_id, f"📊 <b>النتيجة:</b> نعم {yes} | لا {no}")
    if yes > no:
        start_accusation(chat_id, final=False)
    elif g["pre_vote"]["remaining"] >= 30:
        send(chat_id, "⏩ ما فيه أغلبية للاتهام.")
        begin_discussion(chat_id, g["pre_vote"]["remaining"])
    else:
        send(chat_id, "⏩ ما فيه أغلبية للاتهام، نكمل للجولة التالية...")
        start_round(chat_id, g["round"] + 1)


# ==========================================
# 6. الاتهام: المتهم ← سلاحه ← دليله
# ==========================================
STAGES = {
    "suspect": ("1/3", "من هو القاتل؟"),
    "weapon": ("2/3", "وش سلاح الجريمة؟"),
    "evidence": ("3/3", "وش الدليل اللي تركه؟"),
}


def stage_label(g, stage, value):
    if stage == "suspect":
        return g["players"][value]["name"]
    return WEAPONS[value] if stage == "weapon" else EVIDENCE[value]


def start_accusation(chat_id, final):
    g = games[chat_id]
    g["accusation"] = {"final": final, "suspect": None, "weapon": None}
    if final:
        send(chat_id, "⚡ <b>الاتهام النهائي!</b>\nهذي آخر فرصة، والاتهام الخاطئ يعني فوز القاتل.")
    else:
        send(chat_id, "🛑 <b>الأغلبية قررت الاتهام!</b>")
    start_vote_stage(chat_id, "suspect", voters(g))


def start_vote_stage(chat_id, stage, options, runoff=False):
    g = games[chat_id]
    pid = new_phase(g, "vote")
    g["vote"] = {"stage": stage, "options": options, "votes": {}, "runoff": runoff, "msg_id": None}

    step, question = STAGES[stage]
    text = f"🗳️ <b>التصويت ({step}): {question}</b>\n"
    if stage != "suspect":
        text += f"(من بطاقات المتهم <b>{name_of(g, g['accusation']['suspect'])}</b>)\n"
    if runoff:
        text += "🔁 <b>تعادل!</b> إعادة التصويت بين المتعادلين بس.\n"
    seconds = RUNOFF_SECONDS if runoff else VOTE_SECONDS
    text += f"⏳ {minutes(seconds)}، وينتهي أول ما يصوت الكل."

    markup = keyboard([(stage_label(g, stage, v), cb("v", chat_id, pid, i)) for i, v in enumerate(options)])
    g["vote"]["msg_id"] = msg_id_of(send(chat_id, text, markup))
    schedule(chat_id, seconds, close_vote_stage)


def on_vote(call, chat_id, g, args):
    uid = call.from_user.id
    if uid not in voters(g):
        return answer(call, "التصويت للاعبين فقط (الطبيب الشرعي ما يصوت)!", True)
    vote = g["vote"]
    i = int(args[0])
    if not 0 <= i < len(vote["options"]):
        return answer(call)
    if uid in vote["votes"]:
        return answer(call, "صوتك محسوب!")
    vote["votes"][uid] = i
    answer(call, f"صوتك: {stage_label(g, vote['stage'], vote['options'][i])}")
    if len(vote["votes"]) >= len(voters(g)):
        close_vote_stage(chat_id)


def close_vote_stage(chat_id):
    g = games[chat_id]
    vote = g["vote"]
    clear_buttons(chat_id, vote["msg_id"])
    stage, options = vote["stage"], vote["options"]

    if not vote["votes"]:
        return cancel_accusation(chat_id, "ما صوّت أحد")

    counts = Counter(vote["votes"].values())
    top = max(counts.values())
    leaders = [i for i, c in counts.items() if c == top]
    tally = "\n".join(f"• {esc(stage_label(g, stage, options[i]))}: {c}" for i, c in counts.most_common())
    send(chat_id, f"📊 <b>الأصوات:</b>\n{tally}")

    if len(leaders) > 1:
        if not vote["runoff"]:
            return start_vote_stage(chat_id, stage, [options[i] for i in leaders], runoff=True)
        return cancel_accusation(chat_id, "استمر التعادل")

    winner = options[leaders[0]]
    acc = g["accusation"]
    if stage == "suspect":
        acc["suspect"] = winner
        send(chat_id, f"🎯 المتهم: <b>{name_of(g, winner)}</b>")
        start_vote_stage(chat_id, "weapon", list(g["players"][winner]["weapons"]))
    elif stage == "weapon":
        acc["weapon"] = winner
        send(chat_id, f"🗡️ السلاح: <b>{esc(WEAPONS[winner])}</b>")
        start_vote_stage(chat_id, "evidence", list(g["players"][acc["suspect"]]["evidence"]))
    else:
        evaluate_accusation(chat_id, winner)


def cancel_accusation(chat_id, reason):
    g = games[chat_id]
    if g["accusation"]["final"]:
        return end_game(chat_id, killers_win=True, reason=f"{reason} في الاتهام النهائي!")
    send(chat_id, f"🚫 <b>انلغى الاتهام</b> ({reason}). ما انخصمت فرصة، نكمل للجولة التالية...")
    start_round(chat_id, g["round"] + 1)


def evaluate_accusation(chat_id, evidence):
    g = games[chat_id]
    acc = g["accusation"]
    g["accusations_left"] -= 1
    send(chat_id,
         "🔍 <b>الاتهام الرسمي:</b>\n"
         f"المتهم: {name_of(g, acc['suspect'])}\n"
         f"السلاح: {esc(WEAPONS[acc['weapon']])}\n"
         f"الدليل: {esc(EVIDENCE[evidence])}")

    correct = (acc["suspect"] == g["killer_id"] and acc["weapon"] == g["weapon"]
               and evidence == g["evidence"])
    if correct:
        return start_witness_phase(chat_id)
    if acc["final"] or g["accusations_left"] <= 0:
        return end_game(chat_id, killers_win=True, reason="الاتهام خاطئ وخلصت فرصكم!")
    send(chat_id, f"❌ <b>الاتهام خاطئ!</b> فيه شي غلط على الأقل.\n"
                  f"🛡️ باقي لكم <b>{g['accusations_left']}</b> فرصة. نكمل للجولة التالية...")
    start_round(chat_id, g["round"] + 1)


# ==========================================
# 7. فرصة القاتل الأخيرة: كشف الشاهد
# ==========================================
def start_witness_phase(chat_id):
    g = games[chat_id]
    if not g["witness_id"]:
        return end_game(chat_id, killers_win=False, reason="كشفتوا القاتل وسلاحه ودليله!")

    pid = new_phase(g, "witness")
    send(chat_id, "✅ <b>تطابق تام!</b>\nبس للقاتل وشريكه فرصة أخيرة: "
                  f"لو عرفوا مين شاهد العيان، يفوزون! ({minutes(WITNESS_GUESS_SECONDS)})")
    bad = (g["killer_id"], g["partner_id"], g["forensic_id"])
    candidates = [uid for uid in g["players"] if uid not in bad]
    g["witness_msgs"] = []
    for uid in (g["killer_id"], g["partner_id"]):
        markup = keyboard([(g["players"][c]["name"], cb("w", chat_id, pid, c)) for c in candidates])
        msg = send(uid, "🎯 انكشفتوا! مين تتوقع شاهد العيان؟\n(أول اختيار منك أو من شريكك هو المعتمد)", markup)
        g["witness_msgs"].append((uid, msg_id_of(msg)))
    schedule(chat_id, WITNESS_GUESS_SECONDS, witness_timeout)


def on_witness_guess(call, chat_id, g, args):
    if call.from_user.id not in (g["killer_id"], g["partner_id"]):
        return answer(call)
    guess = int(args[0])
    if guess not in g["players"] or guess in (g["killer_id"], g["partner_id"], g["forensic_id"]):
        return answer(call)
    answer(call)
    for uid, mid in g["witness_msgs"]:
        clear_buttons(uid, mid)
    if guess == g["witness_id"]:
        end_game(chat_id, killers_win=True,
                 reason=f"🔥 صدمة! القاتل كشف الشاهد ({name_of(g, guess)}) وقضى عليه!")
    else:
        end_game(chat_id, killers_win=False,
                 reason=f"القاتل اتهم {name_of(g, guess)} إنه الشاهد، وطلع غلطان!")


def witness_timeout(chat_id):
    g = games[chat_id]
    for uid, mid in g["witness_msgs"]:
        clear_buttons(uid, mid)
    end_game(chat_id, killers_win=False, reason="القاتل ما لحق يكشف الشاهد!")


# ==========================================
# 8. نهاية اللعبة
# ==========================================
def end_game(chat_id, killers_win, reason):
    g = games[chat_id]
    title = "💀 <b>فاز القاتل!</b>" if killers_win else "🎉 <b>فاز المحققون!</b>"
    lines = [title, reason, "", "🕵️ <b>كشف الحقيقة:</b>",
             f"🔪 القاتل: {name_of(g, g['killer_id'])}"]
    if g["partner_id"]:
        lines.append(f"🤝 الشريك: {name_of(g, g['partner_id'])}")
        lines.append(f"👀 شاهد العيان: {name_of(g, g['witness_id'])}")
    lines += [f"🩺 الطبيب الشرعي: {name_of(g, g['forensic_id'])}",
              f"🗡️ السلاح: {esc(WEAPONS[g['weapon']])}",
              f"🩸 الدليل: {esc(EVIDENCE[g['evidence']])}",
              "", "للعب مرة ثانية: /new_game"]
    send(chat_id, "\n".join(lines))
    reset_game(chat_id)


# ==========================================
# موزّع الأزرار: يتأكد إن الزر تابع للمرحلة الحالية قبل تنفيذه
# ==========================================
CALLBACKS = {
    "kw": on_killer_weapon, "ke": on_killer_evidence,
    "ft": on_forensic_tile, "fo": on_forensic_option,
    "pv": on_pre_vote, "ea": on_early_accuse, "v": on_vote, "w": on_witness_guess,
}


@bot.callback_query_handler(func=lambda call: ":" in (call.data or ""))
@locked
def on_game_callback(call):
    try:
        prefix, chat_id, pid, *args = call.data.split(":")
        chat_id, pid = int(chat_id), int(pid)
    except ValueError:
        return answer(call)
    g = games.get(chat_id)
    if g is None or g["phase_id"] != pid or prefix not in CALLBACKS:
        return answer(call, "⌛ انتهى وقت هذا الخيار.", True)
    try:
        CALLBACKS[prefix](call, chat_id, g, args)
    except (ValueError, IndexError):
        answer(call)


# ==========================================
# السيرفر والتشغيل
# ==========================================
@app.route(f"/{TOKEN}", methods=["POST"])
def get_message():
    update = telebot.types.Update.de_json(request.get_data().decode("UTF-8"))
    bot.process_new_updates([update])
    return "!", 200


@app.route("/")
def home():
    return "بوت الجريمة شغال ✅"


if __name__ == "__main__":
    bot.remove_webhook()
    bot.set_webhook(url=WEBHOOK_URL + TOKEN)
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
