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
EARLY_ACCUSATIONS = 1      # فرص الاتهام المبكر بالزر (والاتهام النهائي مضمون دايماً)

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
# خيارات تقرير الطبيب الشرعي
# ==========================================
LOCATIONS = [
    "المطبخ", "الحمام", "غرفة النوم", "المجلس", "غرفة فندق", "المطعم", "المكتب",
    "المستشفى", "المختبر", "صالون التجميل", "النادي الرياضي", "المسبح", "السطح",
    "الكراج", "الحديقة", "المزرعة", "البر", "الشارع", "مستودع مهجور", "المتحف",
]
CAUSES = [
    "طعنة أو جرح", "ضربة قوية أو كسور", "خنق", "كتم الأنفاس أو غرق", "تسمم",
    "استنشاق غاز أو دخان", "حروق", "صعق كهربائي", "طلق ناري", "انفجار", "مرض غامض",
]
EVIDENCE_TYPES = [
    "شيء يُلبس", "أثر من الجسم أو بصمة", "ورقة أو تذكرة أو قرطاسية", "جهاز إلكتروني أو صورة",
    "مفتاح أو بطاقة", "مكياج أو عطر أو دواء", "أكل أو شرب أو تدخين", "فلوس أو شيء ثمين",
]
MOTIVES = [
    "انتقام قديم", "طمع بالورث", "ديون وخلاف مالي", "غيرة أو خيانة",
    "حب من طرف واحد", "ابتزاز", "إخفاء سر خطير", "منافسة بالشغل",
    "سرقة", "هروب من الماضي", "اضطراب نفسي",
]
NOTES = [
    "رائحة غريبة", "صوت عالي", "دم كثير في المكان", "ما فيه ولا قطرة دم",
    "آثار حرق", "آثار عراك ومقاومة", "القاتل كان قريب جداً من الضحية",
    "الضربة جات من بعيد", "الضحية كانت نايمة أو مخدرة", "الكهرباء انقطعت",
    "شيء ثمين مفقود", "أثر سحب", "ورقة قريبة من الجثة", "باب أو شباك مكسور",
]

# (الاسم، الخيارات، مفتاح الربط بالبطاقات، وش يوصف: 🔪 السلاح / 🩸 الدليل)
# تلميح واحد كل جولة وبنفس الترتيب، والطبيب الشرعي يختار الإجابة
TILES = [
    ("موقع القتل", LOCATIONS, "loc", "🔪"),
    ("سبب الوفاة / الإصابة", CAUSES, "cause", "🔪"),
    ("الأدلة المتروكة", EVIDENCE_TYPES, "type", "🩸"),
    ("دافع الجريمة", MOTIVES, "motive", "🩸"),
    ("ملاحظات إضافية", NOTES, "note", "🔪🩸"),
]

# ==========================================
# البطاقات: كل بطاقة مربوطة بالخيارات اللي تناسبها
# ==========================================
WEAPON_TAGS = {
    "سكين مطبخ": {"loc": ["المطبخ", "المطعم", "المجلس", "الشارع", "غرفة النوم", "غرفة فندق", "البر"], "cause": ["طعنة أو جرح"], "note": ["دم كثير في المكان", "القاتل كان قريب جداً من الضحية", "آثار عراك ومقاومة"]},
    "ساطور": {"loc": ["المطبخ", "المطعم", "مستودع مهجور", "المزرعة", "الكراج", "الشارع"], "cause": ["طعنة أو جرح", "ضربة قوية أو كسور"], "note": ["دم كثير في المكان", "آثار عراك ومقاومة", "القاتل كان قريب جداً من الضحية"]},
    "مقلاة حديد": {"loc": ["المطبخ", "المطعم", "المجلس", "البر", "غرفة النوم", "مستودع مهجور", "المزرعة"], "cause": ["ضربة قوية أو كسور", "حروق"], "note": ["آثار عراك ومقاومة", "باب أو شباك مكسور", "القاتل كان قريب جداً من الضحية"]},
    "كيس بلاستيك": {"loc": ["المطبخ", "الشارع", "مستودع مهجور", "الكراج", "غرفة فندق", "السطح"], "cause": ["كتم الأنفاس أو غرق", "خنق"], "note": ["ما فيه ولا قطرة دم", "القاتل كان قريب جداً من الضحية", "آثار عراك ومقاومة"]},
    "سم فئران": {"loc": ["المطبخ", "مستودع مهجور", "المزرعة", "الكراج", "المطعم", "المكتب"], "cause": ["تسمم", "مرض غامض"], "note": ["ما فيه ولا قطرة دم", "رائحة غريبة", "الضحية كانت نايمة أو مخدرة"]},
    "حوض الاستحمام": {"loc": ["الحمام", "غرفة فندق", "النادي الرياضي", "صالون التجميل", "المستشفى"], "cause": ["كتم الأنفاس أو غرق", "صعق كهربائي"], "note": ["ما فيه ولا قطرة دم", "آثار عراك ومقاومة", "القاتل كان قريب جداً من الضحية"]},
    "شفرة حلاقة": {"loc": ["الحمام", "صالون التجميل", "غرفة فندق", "المستشفى", "غرفة النوم", "النادي الرياضي"], "cause": ["طعنة أو جرح"], "note": ["دم كثير في المكان", "القاتل كان قريب جداً من الضحية"]},
    "مجفف شعر": {"loc": ["الحمام", "صالون التجميل", "غرفة فندق", "النادي الرياضي", "المسبح", "غرفة النوم"], "cause": ["صعق كهربائي", "حروق"], "note": ["الكهرباء انقطعت", "ما فيه ولا قطرة دم", "آثار حرق"]},
    "كلور": {"loc": ["الحمام", "المختبر", "الكراج", "المطبخ", "مستودع مهجور", "المسبح"], "cause": ["حروق", "تسمم", "استنشاق غاز أو دخان"], "note": ["آثار حرق", "رائحة غريبة"]},
    "وسادة": {"loc": ["غرفة النوم", "غرفة فندق", "المستشفى", "المجلس", "صالون التجميل"], "cause": ["كتم الأنفاس أو غرق"], "note": ["الضحية كانت نايمة أو مخدرة", "ما فيه ولا قطرة دم", "القاتل كان قريب جداً من الضحية"]},
    "حبوب منومة": {"loc": ["غرفة النوم", "غرفة فندق", "المستشفى", "المجلس", "الحمام", "المطعم", "المكتب"], "cause": ["تسمم", "مرض غامض"], "note": ["الضحية كانت نايمة أو مخدرة", "ما فيه ولا قطرة دم"]},
    "مسدس": {"loc": ["غرفة النوم", "الشارع", "المكتب", "مستودع مهجور", "السطح", "غرفة فندق", "المجلس", "الكراج"], "cause": ["طلق ناري", "ضربة قوية أو كسور"], "note": ["صوت عالي", "الضربة جات من بعيد", "دم كثير في المكان"]},
    "مكواة": {"loc": ["غرفة النوم", "غرفة فندق", "صالون التجميل", "المطبخ", "المكتب", "المجلس"], "cause": ["حروق", "ضربة قوية أو كسور"], "note": ["آثار حرق", "آثار عراك ومقاومة"]},
    "شاي مسموم": {"loc": ["المجلس", "المكتب", "المطعم", "المستشفى", "غرفة فندق", "المتحف", "المطبخ"], "cause": ["تسمم", "مرض غامض"], "note": ["ما فيه ولا قطرة دم", "الضحية كانت نايمة أو مخدرة", "رائحة غريبة"]},
    "تمثال برونزي": {"loc": ["المجلس", "المتحف", "المكتب", "غرفة فندق", "الحديقة", "غرفة النوم"], "cause": ["ضربة قوية أو كسور"], "note": ["شيء ثمين مفقود", "آثار عراك ومقاومة", "دم كثير في المكان"]},
    "سلك كهربائي": {"loc": ["المجلس", "الكراج", "المكتب", "مستودع مهجور", "المسبح", "المختبر"], "cause": ["صعق كهربائي", "خنق"], "note": ["الكهرباء انقطعت", "آثار حرق", "ما فيه ولا قطرة دم"]},
    "حبل": {"loc": ["الكراج", "البر", "مستودع مهجور", "المزرعة", "السطح", "المسبح", "النادي الرياضي"], "cause": ["خنق", "ضربة قوية أو كسور"], "note": ["أثر سحب", "آثار عراك ومقاومة", "ما فيه ولا قطرة دم"]},
    "مطرقة": {"loc": ["الكراج", "مستودع مهجور", "الحديقة", "المطبخ", "السطح", "الشارع", "المزرعة"], "cause": ["ضربة قوية أو كسور"], "note": ["دم كثير في المكان", "باب أو شباك مكسور", "آثار عراك ومقاومة"]},
    "منشار": {"loc": ["الكراج", "المزرعة", "الحديقة", "مستودع مهجور", "البر"], "cause": ["طعنة أو جرح"], "note": ["دم كثير في المكان", "أثر سحب"]},
    "مفك براغي": {"loc": ["الكراج", "المكتب", "الشارع", "مستودع مهجور", "السطح", "المطبخ"], "cause": ["طعنة أو جرح", "ضربة قوية أو كسور"], "note": ["القاتل كان قريب جداً من الضحية", "دم كثير في المكان"]},
    "بنزين وولاعة": {"loc": ["الكراج", "مستودع مهجور", "الشارع", "البر", "المزرعة"], "cause": ["حروق", "استنشاق غاز أو دخان"], "note": ["رائحة غريبة", "آثار حرق"]},
    "ربطة عنق": {"loc": ["المكتب", "غرفة النوم", "غرفة فندق", "المجلس", "المطعم", "الشارع"], "cause": ["خنق", "كتم الأنفاس أو غرق"], "note": ["ما فيه ولا قطرة دم", "آثار عراك ومقاومة", "القاتل كان قريب جداً من الضحية"]},
    "فتاحة رسائل": {"loc": ["المكتب", "المجلس", "المتحف", "غرفة فندق", "المستشفى"], "cause": ["طعنة أو جرح"], "note": ["ورقة قريبة من الجثة", "القاتل كان قريب جداً من الضحية", "دم كثير في المكان"]},
    "طفاية حريق": {"loc": ["المكتب", "المطبخ", "المستشفى", "المختبر", "المطعم", "النادي الرياضي", "الشارع", "غرفة فندق"], "cause": ["ضربة قوية أو كسور", "استنشاق غاز أو دخان"], "note": ["باب أو شباك مكسور", "آثار عراك ومقاومة"]},
    "إبرة حقن": {"loc": ["المستشفى", "المختبر", "صالون التجميل", "النادي الرياضي", "غرفة فندق", "غرفة النوم"], "cause": ["تسمم", "مرض غامض"], "note": ["الضحية كانت نايمة أو مخدرة", "ما فيه ولا قطرة دم", "القاتل كان قريب جداً من الضحية"]},
    "مشرط طبي": {"loc": ["المستشفى", "المختبر", "صالون التجميل", "المتحف"], "cause": ["طعنة أو جرح"], "note": ["دم كثير في المكان", "القاتل كان قريب جداً من الضحية"]},
    "غاز سام": {"loc": ["المختبر", "مستودع مهجور", "الكراج", "المكتب", "المستشفى", "غرفة فندق"], "cause": ["استنشاق غاز أو دخان", "تسمم"], "note": ["رائحة غريبة", "ما فيه ولا قطرة دم", "الضحية كانت نايمة أو مخدرة"]},
    "مادة مشعة": {"loc": ["المختبر", "المستشفى", "مستودع مهجور", "المتحف"], "cause": ["مرض غامض", "حروق"], "note": ["ما فيه ولا قطرة دم"]},
    "مبيد حشري": {"loc": ["الحديقة", "المزرعة", "المطبخ", "مستودع مهجور", "الكراج", "المطعم"], "cause": ["استنشاق غاز أو دخان", "تسمم"], "note": ["رائحة غريبة"]},
    "فأس": {"loc": ["الحديقة", "المزرعة", "البر", "الكراج", "مستودع مهجور", "الشارع"], "cause": ["طعنة أو جرح", "ضربة قوية أو كسور"], "note": ["دم كثير في المكان", "باب أو شباك مكسور"]},
    "أفعى سامة": {"loc": ["البر", "المزرعة", "الحديقة", "مستودع مهجور", "المسبح"], "cause": ["تسمم", "مرض غامض"], "note": ["ما فيه ولا قطرة دم", "الضحية كانت نايمة أو مخدرة"]},
    "بندقية صيد": {"loc": ["البر", "المزرعة", "السطح", "المجلس", "مستودع مهجور"], "cause": ["طلق ناري", "ضربة قوية أو كسور"], "note": ["صوت عالي", "الضربة جات من بعيد"]},
    "قوس وسهم": {"loc": ["البر", "النادي الرياضي", "الحديقة", "المزرعة", "المتحف", "السطح"], "cause": ["طعنة أو جرح"], "note": ["الضربة جات من بعيد", "دم كثير في المكان"]},
    "مضرب بيسبول": {"loc": ["النادي الرياضي", "غرفة النوم", "الشارع", "الكراج", "الحديقة", "البر"], "cause": ["ضربة قوية أو كسور"], "note": ["آثار عراك ومقاومة", "باب أو شباك مكسور"]},
    "ثقل حديد (رياضة)": {"loc": ["النادي الرياضي", "غرفة النوم", "الكراج", "مستودع مهجور", "المسبح"], "cause": ["ضربة قوية أو كسور", "كتم الأنفاس أو غرق"], "note": ["دم كثير في المكان", "آثار عراك ومقاومة"]},
    "سيارة مسرعة": {"loc": ["الشارع", "الكراج", "البر", "مستودع مهجور", "المزرعة"], "cause": ["ضربة قوية أو كسور", "حروق"], "note": ["صوت عالي", "أثر سحب", "باب أو شباك مكسور"]},
    "ألعاب نارية": {"loc": ["الشارع", "البر", "السطح", "المزرعة", "مستودع مهجور"], "cause": ["انفجار", "حروق"], "note": ["صوت عالي", "آثار حرق"]},
    "قنبلة موقوتة": {"loc": ["مستودع مهجور", "الشارع", "المكتب", "المتحف", "غرفة فندق", "المطعم", "السطح"], "cause": ["انفجار", "حروق"], "note": ["صوت عالي", "باب أو شباك مكسور", "آثار حرق"]},
    "سلسلة حديدية": {"loc": ["مستودع مهجور", "الكراج", "الشارع", "النادي الرياضي", "المزرعة"], "cause": ["خنق", "ضربة قوية أو كسور"], "note": ["أثر سحب", "آثار عراك ومقاومة"]},
    "سيف أثري": {"loc": ["المتحف", "المجلس", "المكتب", "غرفة فندق", "مستودع مهجور"], "cause": ["طعنة أو جرح"], "note": ["شيء ثمين مفقود", "دم كثير في المكان"]},
    "مقص": {"loc": ["صالون التجميل", "المكتب", "المطبخ", "المستشفى", "الحديقة", "المجلس", "الحمام"], "cause": ["طعنة أو جرح"], "note": ["القاتل كان قريب جداً من الضحية", "دم كثير في المكان"]},
}

EVIDENCE_TAGS = {
    "خاتم خطوبة": {"type": ["شيء يُلبس", "فلوس أو شيء ثمين"], "motive": ["غيرة أو خيانة", "حب من طرف واحد", "طمع بالورث", "سرقة"]},
    "ساعة فخمة": {"type": ["شيء يُلبس", "فلوس أو شيء ثمين"], "motive": ["سرقة", "ديون وخلاف مالي", "طمع بالورث", "منافسة بالشغل"], "note": ["شيء ثمين مفقود"]},
    "حلق مكسور": {"type": ["شيء يُلبس", "فلوس أو شيء ثمين"], "motive": ["غيرة أو خيانة", "انتقام قديم", "سرقة", "حب من طرف واحد"], "note": ["آثار عراك ومقاومة"]},
    "قفاز جلدي": {"type": ["شيء يُلبس", "أثر من الجسم أو بصمة"], "motive": ["سرقة", "انتقام قديم", "إخفاء سر خطير", "هروب من الماضي"]},
    "زر قميص مقطوع": {"type": ["شيء يُلبس"], "motive": ["انتقام قديم", "غيرة أو خيانة", "منافسة بالشغل", "اضطراب نفسي"], "note": ["آثار عراك ومقاومة"]},
    "شال حرير": {"type": ["شيء يُلبس", "مكياج أو عطر أو دواء"], "motive": ["حب من طرف واحد", "غيرة أو خيانة", "طمع بالورث"]},
    "بقعة دم": {"type": ["أثر من الجسم أو بصمة", "شيء يُلبس"], "motive": ["انتقام قديم", "اضطراب نفسي", "غيرة أو خيانة", "هروب من الماضي"], "note": ["دم كثير في المكان"]},
    "خصلة شعر": {"type": ["أثر من الجسم أو بصمة", "مكياج أو عطر أو دواء"], "motive": ["غيرة أو خيانة", "حب من طرف واحد", "اضطراب نفسي"], "note": ["آثار عراك ومقاومة"]},
    "بصمة حذاء": {"type": ["أثر من الجسم أو بصمة", "شيء يُلبس"], "motive": ["سرقة", "هروب من الماضي", "انتقام قديم", "إخفاء سر خطير"], "note": ["أثر سحب", "باب أو شباك مكسور"]},
    "بصمة إصبع": {"type": ["أثر من الجسم أو بصمة"], "motive": ["اضطراب نفسي", "ابتزاز", "سرقة", "إخفاء سر خطير"]},
    "رسالة تهديد": {"type": ["ورقة أو تذكرة أو قرطاسية"], "motive": ["ابتزاز", "انتقام قديم", "ديون وخلاف مالي", "إخفاء سر خطير"], "note": ["ورقة قريبة من الجثة"]},
    "رسالة حب": {"type": ["ورقة أو تذكرة أو قرطاسية"], "motive": ["حب من طرف واحد", "غيرة أو خيانة", "اضطراب نفسي"], "note": ["ورقة قريبة من الجثة"]},
    "وصية": {"type": ["ورقة أو تذكرة أو قرطاسية"], "motive": ["طمع بالورث", "انتقام قديم", "ديون وخلاف مالي"], "note": ["ورقة قريبة من الجثة"]},
    "مذكرات شخصية": {"type": ["ورقة أو تذكرة أو قرطاسية"], "motive": ["إخفاء سر خطير", "اضطراب نفسي", "حب من طرف واحد", "ابتزاز"]},
    "دفتر شيكات": {"type": ["ورقة أو تذكرة أو قرطاسية", "فلوس أو شيء ثمين"], "motive": ["ديون وخلاف مالي", "طمع بالورث", "سرقة", "ابتزاز"]},
    "تذكرة سفر": {"type": ["ورقة أو تذكرة أو قرطاسية"], "motive": ["هروب من الماضي", "غيرة أو خيانة", "سرقة", "إخفاء سر خطير"]},
    "إيصال فندق": {"type": ["ورقة أو تذكرة أو قرطاسية"], "motive": ["غيرة أو خيانة", "ابتزاز", "حب من طرف واحد", "إخفاء سر خطير"]},
    "كشف حساب بنكي": {"type": ["ورقة أو تذكرة أو قرطاسية"], "motive": ["ديون وخلاف مالي", "طمع بالورث", "سرقة", "ابتزاز"]},
    "جوال مكسور": {"type": ["جهاز إلكتروني أو صورة"], "motive": ["ابتزاز", "إخفاء سر خطير", "غيرة أو خيانة", "منافسة بالشغل"], "note": ["آثار عراك ومقاومة"]},
    "فلاش ميموري": {"type": ["جهاز إلكتروني أو صورة"], "motive": ["إخفاء سر خطير", "منافسة بالشغل", "ابتزاز", "سرقة"]},
    "كاميرا صغيرة": {"type": ["جهاز إلكتروني أو صورة"], "motive": ["ابتزاز", "غيرة أو خيانة", "منافسة بالشغل", "اضطراب نفسي"]},
    "لابتوب": {"type": ["جهاز إلكتروني أو صورة", "فلوس أو شيء ثمين"], "motive": ["منافسة بالشغل", "إخفاء سر خطير", "سرقة", "ديون وخلاف مالي"], "note": ["شيء ثمين مفقود"]},
    "مفتاح سيارة": {"type": ["مفتاح أو بطاقة", "فلوس أو شيء ثمين"], "motive": ["سرقة", "هروب من الماضي", "طمع بالورث"]},
    "بطاقة بنكية": {"type": ["مفتاح أو بطاقة", "فلوس أو شيء ثمين"], "motive": ["ديون وخلاف مالي", "سرقة", "طمع بالورث"]},
    "بطاقة موظف": {"type": ["مفتاح أو بطاقة", "ورقة أو تذكرة أو قرطاسية"], "motive": ["منافسة بالشغل", "انتقام قديم", "إخفاء سر خطير"]},
    "هوية مزيفة": {"type": ["مفتاح أو بطاقة", "ورقة أو تذكرة أو قرطاسية"], "motive": ["هروب من الماضي", "إخفاء سر خطير", "سرقة", "ابتزاز"]},
    "مفتاح خزنة": {"type": ["مفتاح أو بطاقة", "فلوس أو شيء ثمين"], "motive": ["طمع بالورث", "سرقة", "ديون وخلاف مالي", "إخفاء سر خطير"], "note": ["شيء ثمين مفقود"]},
    "روج": {"type": ["مكياج أو عطر أو دواء"], "motive": ["غيرة أو خيانة", "حب من طرف واحد", "اضطراب نفسي"]},
    "زجاجة عطر": {"type": ["مكياج أو عطر أو دواء", "فلوس أو شيء ثمين"], "motive": ["حب من طرف واحد", "غيرة أو خيانة", "انتقام قديم"], "note": ["رائحة غريبة"]},
    "كوب قهوة": {"type": ["أكل أو شرب أو تدخين", "أثر من الجسم أو بصمة"], "motive": ["منافسة بالشغل", "انتقام قديم", "اضطراب نفسي"]},
    "علبة شوكولاتة": {"type": ["أكل أو شرب أو تدخين"], "motive": ["حب من طرف واحد", "اضطراب نفسي", "غيرة أو خيانة"]},
    "عقب سيجارة": {"type": ["أكل أو شرب أو تدخين", "أثر من الجسم أو بصمة"], "motive": ["انتقام قديم", "هروب من الماضي", "منافسة بالشغل"], "note": ["رائحة غريبة"]},
    "ولاعة فضية": {"type": ["أكل أو شرب أو تدخين", "فلوس أو شيء ثمين"], "motive": ["هروب من الماضي", "انتقام قديم", "طمع بالورث"], "note": ["آثار حرق"]},
    "علبة دواء": {"type": ["مكياج أو عطر أو دواء"], "motive": ["اضطراب نفسي", "إخفاء سر خطير", "طمع بالورث"], "note": ["الضحية كانت نايمة أو مخدرة"]},
    "وصفة طبية": {"type": ["مكياج أو عطر أو دواء", "ورقة أو تذكرة أو قرطاسية"], "motive": ["اضطراب نفسي", "إخفاء سر خطير", "طمع بالورث"]},
    "صورة ممزقة": {"type": ["جهاز إلكتروني أو صورة", "ورقة أو تذكرة أو قرطاسية"], "motive": ["انتقام قديم", "غيرة أو خيانة", "حب من طرف واحد", "اضطراب نفسي"]},
    "صورة سرية": {"type": ["جهاز إلكتروني أو صورة", "ورقة أو تذكرة أو قرطاسية"], "motive": ["ابتزاز", "غيرة أو خيانة", "إخفاء سر خطير"]},
    "رزمة فلوس": {"type": ["فلوس أو شيء ثمين"], "motive": ["سرقة", "ديون وخلاف مالي", "ابتزاز", "منافسة بالشغل"], "note": ["شيء ثمين مفقود"]},
    "عملة أثرية": {"type": ["فلوس أو شيء ثمين"], "motive": ["طمع بالورث", "سرقة", "هروب من الماضي"], "note": ["شيء ثمين مفقود"]},
    "قلم حبر فخم": {"type": ["ورقة أو تذكرة أو قرطاسية", "فلوس أو شيء ثمين"], "motive": ["منافسة بالشغل", "طمع بالورث", "انتقام قديم"]},
    "ختم شركة": {"type": ["ورقة أو تذكرة أو قرطاسية"], "motive": ["منافسة بالشغل", "ديون وخلاف مالي", "إخفاء سر خطير", "سرقة"]},
}

WEAPONS = list(WEAPON_TAGS)
EVIDENCE = list(EVIDENCE_TAGS)


def _check_cards():
    """يتأكد إن كل بطاقة لها خيار يناسبها في كل تلميح يخصها."""
    for _, options, key, about in TILES:
        for cards, tags in (("🔪", WEAPON_TAGS), ("🩸", EVIDENCE_TAGS)):
            for card, card_tags in tags.items():
                for tag in card_tags.get(key, []):
                    assert tag in options, f"{card}: '{tag}' مو موجود في الخيارات"
                if about == cards:
                    assert card_tags.get(key), f"{card}: ما له خيار في تلميح {key}"
    for card, card_tags in WEAPON_TAGS.items():
        assert card_tags.get("note"), f"{card}: ما له ملاحظة"


_check_cards()
assert len(TILES) >= TOTAL_ROUNDS, "لازم يكون فيه تلميح لكل جولة"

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


_my_username = None


def for_me(message):
    """يتجاهل الأمر لو كان موجّه لبوت ثاني، مثل /stop_game@MafiaBot."""
    global _my_username
    first = (message.text or "").split()[0] if message.text else ""
    if "@" not in first:
        return True
    if _my_username is None:
        try:
            _my_username = bot.get_me().username or ""
        except Exception:
            return True
    return first.split("@", 1)[1].lower() == _my_username.lower()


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
        "players": {}, "reg_msg_id": None, "cards_msg_id": None,
        "forensic_id": None, "killer_id": None, "partner_id": None, "witness_id": None,
        "weapon": None, "evidence": None, "killer_msg_id": None,
        "round": 0, "hints": [], "forensic": None,
        "accusations_left": EARLY_ACCUSATIONS,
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
    if not g:
        return
    for key in ("reg_msg_id", "cards_msg_id"):
        if g.get(key):
            try:
                bot.unpin_chat_message(chat_id, g[key])
            except Exception:
                pass


def crime_summary(g):
    return (f"🔪 القاتل: <b>{name_of(g, g['killer_id'])}</b>\n"
            f"🗡️ السلاح: <b>{esc(WEAPONS[g['weapon']])}</b>\n"
            f"🩸 الدليل: <b>{esc(EVIDENCE[g['evidence']])}</b>")


def report_text(g):
    if not g["hints"]:
        return "(ما فيه تلميحات للحين)"
    return "\n".join(f"{TILES[t][3]} {esc(TILES[t][0])}: <b>{esc(TILES[t][1][o])}</b>" for _, t, o in g["hints"])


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


@bot.message_handler(commands=["rules"], func=lambda m: for_me(m))
def cmd_rules(message):
    order = "\n".join(f"{i}. {t[0]} {t[3]}" for i, t in enumerate(TILES[:TOTAL_ROUNDS], 1))
    send(message.chat.id,
         "📖 <b>طريقة اللعب</b>\n\n"
         "<b>الأدوار:</b>\n"
         f"🩺 <b>{ROLE_FORENSIC}</b>: يعرف الحل كامل، وممنوع يكتب في القروب. "
         "كل جولة يختار إجابة التلميح اللي تناسب الجريمة.\n"
         f"🔪 <b>{ROLE_KILLER}</b>: يختار سلاح ودليل من بطاقاته، ويحاول يضلل الكل.\n"
         f"🤝 <b>{ROLE_PARTNER}</b> (من {EXTRA_ROLES_FROM} لاعبين): يعرف القاتل والجريمة ويساعده.\n"
         f"👀 <b>{ROLE_WITNESS}</b> (من {EXTRA_ROLES_FROM} لاعبين): يعرف القاتل وشريكه بدون ما يعرف مين مين. "
         "يلمّح للمحققين بالكلام بس بحذر، لأن لو انكشف يخسرون!\n"
         f"🕵️ <b>{ROLE_INVESTIGATOR}</b>: يحلل التقرير ويكشف القاتل.\n\n"
         "<b>التلميحات:</b>\n"
         f"📋 {TOTAL_ROUNDS} جولات، كل جولة تلميح واحد بهالترتيب:\n{order}\n"
         "🔪 = يوصف السلاح | 🩸 = يوصف الدليل\n"
         "مثال: \"المطبخ\" + \"طعنة أو جرح\" يعني دوّروا سلاح حاد ممكن يكون بالمطبخ.\n\n"
         "<b>الاتهام:</b>\n"
         f"💬 بعد كل تلميح {minutes(DISCUSSION_SECONDS)} نقاش.\n"
         f"🛑 قبل الجولة الأخيرة عندكم {EARLY_ACCUSATIONS} فرصة اتهام مبكر: تضغطون الزر متى ما بغيتوا "
         "ولو وافقت الأغلبية ينزل التصويت. لو غلطتوا تكملون الجولات عادي.\n"
         f"⚡ الجولة الأخيرة: زر الاتهام النهائي متاح متى ما جهزتوا، وإذا ما ضغطتوه يبدأ تلقائياً بعد {minutes(FINAL_DISCUSSION_SECONDS)}.\n\n"
         "<b>الفوز:</b>\n"
         "🎯 المحققون يصوتون على القاتل، وبعده سلاحه، وبعده دليله. "
         "السلاح والدليل لازم يكونون من بطاقات المتهم نفسه، ولازم الثلاثة يطلعون صح.\n"
         "😈 لو انكشف القاتل، يقدر يربح إذا عرف مين شاهد العيان!")


@bot.message_handler(commands=["new_game"], func=lambda m: for_me(m))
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


@bot.message_handler(commands=["stop_game"], func=lambda m: for_me(m))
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


@bot.message_handler(commands=["start_game"], func=lambda m: for_me(m))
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
         f"🛑 عندكم {EARLY_ACCUSATIONS} فرصة اتهام مبكر، والاتهام النهائي في آخر جولة.\n\n"
         "القاتل يختار سلاحه ودليله بالخاص الحين...")
    post_all_cards(chat_id)
    start_killer_pick(chat_id)


def post_all_cards(chat_id):
    """ينشر بطاقات كل اللاعبين في القروب ويثبتها، عشان محد يقدر يكذب في بطاقاته."""
    g = games[chat_id]
    lines = ["🃏 <b>بطاقات اللاعبين</b> (ارجعوا لها وقت النقاش)\n"]
    for uid, p in g["players"].items():
        if uid == g["forensic_id"]:
            continue
        lines.append(f"👤 <b>{esc(p['name'])}</b>\n"
                     f"🔪 {esc('، '.join(WEAPONS[i] for i in p['weapons']))}\n"
                     f"🩸 {esc('، '.join(EVIDENCE[i] for i in p['evidence']))}\n")
    g["cards_msg_id"] = msg_id_of(send(chat_id, "\n".join(lines)))
    if g["cards_msg_id"]:
        try:
            bot.pin_chat_message(chat_id, g["cards_msg_id"], disable_notification=True)
        except Exception:
            pass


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

    g["forensic"] = {"tile": n - 1, "msg_id": None}
    new_phase(g, "forensic")
    send(chat_id, f"🩺 <b>الجولة {n}/{TOTAL_ROUNDS}</b>: الطبيب الشرعي يكتب تقريره...")
    prompt_forensic(chat_id)
    schedule(chat_id, FORENSIC_SECONDS, forensic_timeout)


def prompt_forensic(chat_id):
    g = games[chat_id]
    tile = g["forensic"]["tile"]
    text = (f"{crime_summary(g)}\n\n📋 التقرير الحالي:\n{report_text(g)}\n\n"
            f"🃏 <b>الجولة {g['round']}</b>\n" + option_prompt(tile))
    g["forensic"]["msg_id"] = msg_id_of(send(g["forensic_id"], text, option_markup(chat_id, g["phase_id"], tile, g)))


def matching_options(g, tile):
    """الخيارات اللي تناسب سلاح ودليل الجريمة الحقيقيين."""
    key = TILES[tile][2]
    return (set(WEAPON_TAGS[WEAPONS[g["weapon"]]].get(key, []))
            | set(EVIDENCE_TAGS[EVIDENCE[g["evidence"]]].get(key, [])))


def option_prompt(tile):
    about = {"🔪": "يلمّح للسلاح 🔪", "🩸": "يلمّح للدليل 🩸", "🔪🩸": "يلمّح للسلاح أو الدليل 🔪🩸"}[TILES[tile][3]]
    return (f"🩺 <b>{esc(TILES[tile][0])}</b> ({about}): اختر خيار.\n"
            "✅ = يناسب الجريمة. تقدر تختار أي خيار، بس اللي عليه ✅ هو اللي يوصل المحققين للحل.")


def option_markup(chat_id, pid, tile, g):
    good = matching_options(g, tile)
    return keyboard([(("✅ " if opt in good else "") + opt, cb("fo", chat_id, pid, i))
                     for i, opt in enumerate(TILES[tile][1])])


def on_forensic_option(call, chat_id, g, args):
    if call.from_user.id != g["forensic_id"]:
        return answer(call, "للطبيب الشرعي فقط!", True)
    f = g["forensic"]
    tile, opt = f["tile"], int(args[0])
    if tile is None or not 0 <= opt < len(TILES[tile][1]):
        return answer(call)

    g["hints"].append((g["round"], tile, opt))
    f["tile"] = None
    answer(call, "تم إرسال التلميح")
    edit(call.message.chat.id, call.message.message_id,
         f"✅ أرسلت: {esc(TILES[tile][0])} ← <b>{esc(TILES[tile][1][opt])}</b>")
    send(chat_id,
         f"🩺 <b>تقرير الطبيب الشرعي (الجولة {g['round']})</b>\n"
         f"🆕 {TILES[tile][3]} {esc(TILES[tile][0])}: <b>{esc(TILES[tile][1][opt])}</b>\n\n"
         f"📋 <b>التقرير كامل:</b>\n{report_text(g)}")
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
        after = "وبعدها يبدأ <b>الاتهام النهائي</b> تلقائياً."
    else:
        after = "بعدها ننتقل للجولة التالية."
    text = f"💬 عندكم <b>{minutes(seconds)}</b> للنقاش. {after}"

    markup = None
    if last_round:
        # الجولة الأخيرة: زر الاتهام النهائي متاح دايماً، ما تحتاجون تنتظرون الوقت كامل
        text += "\n\n⚡ إذا جاهزين قبل ما يخلص الوقت، اضغطوا الزر ونصوّت 👇"
        markup = keyboard([("⚡ جاهزين للاتهام النهائي", cb("ea", chat_id, pid))], row_width=1)
    # زر الاتهام المبكر: مرة وحدة كل جولة (عشان محد يزعج بالتصويت)
    elif g["accusations_left"] > 0 and g["early_round"] != g["round"]:
        text += (f"\n\n🛑 باقي لكم <b>{g['accusations_left']}</b> فرصة اتهام مبكر. "
                 "لو عرفتوا القاتل، اضغطوا الزر متى ما بغيتوا ونصوّت 👇")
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
    final = g["round"] >= TOTAL_ROUNDS
    if final:
        send(chat_id, f"⚡ <b>{name_of(g, uid)}</b> يقول جاهزين للاتهام النهائي!")
    else:
        g["early_round"] = g["round"]
        send(chat_id, f"🛑 <b>{name_of(g, uid)}</b> يطلب اتهام مبكر!")
    start_pre_vote(chat_id, final)


def end_discussion(chat_id):
    g = games[chat_id]
    clear_buttons(chat_id, g.get("discussion_msg"))
    send(chat_id, "⏳ انتهى وقت النقاش.")
    start_round(chat_id, g["round"] + 1)   # بعد الجولة الأخيرة يبدأ الاتهام النهائي


# ==========================================
# 5. تصويت "نتهم ولا نكمل؟"
# ==========================================
def start_pre_vote(chat_id, final=False):
    g = games[chat_id]
    remaining = max(0, int(g["discussion_ends"] - time.time()))
    pid = new_phase(g, "pre_vote")
    g["pre_vote"] = {"votes": {}, "msg_id": None, "remaining": remaining, "final": final}
    markup = keyboard([("نعم 🛑 نتهم", cb("pv", chat_id, pid, "y")),
                       ("لا ⏩ نكمل", cb("pv", chat_id, pid, "n"))])
    if final:
        question = ("⚡ <b>نبدأ الاتهام النهائي الحين؟</b>\n"
                    "لو قلتوا لا، يكمل وقت النقاش ويقدر أي أحد يضغط الزر مرة ثانية.")
    else:
        question = ("🕵️ <b>توجهون اتهام رسمي الحين؟</b>\n"
                    "لو غلطتوا تروح فرصة الاتهام المبكر وتكملون للجولة الأخيرة.")
    g["pre_vote"]["msg_id"] = msg_id_of(send(
        chat_id, f"{question}\nالقرار للأغلبية ({minutes(PRE_VOTE_SECONDS)}).", markup))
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
        start_accusation(chat_id, final=g["pre_vote"]["final"])
    elif g["pre_vote"]["remaining"] >= 30:
        send(chat_id, "⏩ ما فيه أغلبية للاتهام.")
        begin_discussion(chat_id, g["pre_vote"]["remaining"])
    else:
        send(chat_id, "⏩ ما فيه أغلبية، والوقت قرب يخلص...")
        start_round(chat_id, g["round"] + 1)   # الجولة التالية، أو الاتهام النهائي لو كانت الأخيرة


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
    if not acc["final"]:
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
    if acc["final"]:
        return end_game(chat_id, killers_win=True, reason="الاتهام النهائي خاطئ!")
    send(chat_id, "❌ <b>الاتهام خاطئ!</b> فيه شي غلط على الأقل.\n"
                  "راحت فرصة الاتهام المبكر، نكمل الجولات لين الاتهام النهائي...")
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
    "fo": on_forensic_option,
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


BOT_COMMANDS = [
    ("new_game", "فتح تسجيل لعبة جديدة"),
    ("start_game", "بدء اللعبة بعد التسجيل"),
    ("stop_game", "إلغاء اللعبة الحالية"),
    ("rules", "شرح طريقة اللعب"),
]


if __name__ == "__main__":
    # يضيف الأوامر لقائمة "/" في تليجرام تلقائياً (بدون BotFather)
    try:
        bot.set_my_commands([telebot.types.BotCommand(c, d) for c, d in BOT_COMMANDS])
    except Exception:
        pass
    bot.remove_webhook()
    bot.set_webhook(url=WEBHOOK_URL + TOKEN)
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
