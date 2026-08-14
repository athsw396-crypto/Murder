import telebot
import os
import random
import threading
from flask import Flask, request
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

TOKEN = os.environ.get("BOT_TOKEN")
WEBHOOK_URL = os.environ.get("WEBHOOK_URL") # الرابط حق ريندر اللي ينتهي بـ /
bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

# [هنا ضعي نفس القواعد، البيانات، والمتغيرات (games, WEAPONS, etc) من الكود السابق]
# (اختصاراً للوقت، الكود بالأسفل يحتوي على الربط فقط)

@app.route(f'/{TOKEN}', methods=['POST'])
def get_message():
    json_str = request.get_data().decode('UTF-8')
    update = telebot.types.Update.de_json(json_str)
    bot.process_new_updates([update])
    return "!", 200

@app.route('/')
def home():
    return "البوت يعمل بنظام Webhook الاحترافي!"

def set_webhook():
    bot.remove_webhook()
    bot.set_webhook(url=WEBHOOK_URL + TOKEN)

if __name__ == "__main__":
    set_webhook()
    app.run(host='0.0.0.0', port=int(os.environ.get("PORT", 8080)))
