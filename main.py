import os
import logging
from flask import Flask, request, abort
import telebot
from google import genai
from google.genai import types

# Add BOT_TOKEN and GEMINI_API_KEY in Render -> Environment Variables.
BOT_TOKEN = os.environ["BOT_TOKEN"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
PUBLIC_URL = os.environ["RENDER_EXTERNAL_URL"].rstrip("/")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("awg-ai")

bot = telebot.TeleBot(BOT_TOKEN, threaded=False)
ai = genai.Client(api_key=GEMINI_API_KEY)
app = Flask(__name__)

# Short in-memory conversation history for each chat.
history = {}
MAX_HISTORY_MESSAGES = 10

SYSTEM_INSTRUCTION = (
    "Ты AWG AI — полезный ИИ-помощник сообщества AWG. "
    "Отвечай на языке пользователя, обычно на русском или кыргызском. "
    "Пиши понятно, не выдумывай факты и честно говори, если чего-то не знаешь. "
    "Помогай с учёбой, Python, Roblox, Minecraft и проектами AWG. "
    "Не проси пользователей отправлять пароли, токены или личные секреты."
)

@bot.message_handler(commands=["start"])
def start(message):
    bot.reply_to(
        message,
        "Привет! Я AWG AI — ИИ-помощник AWG.\\n\\n"
        "Напиши сообщение, и я постараюсь помочь.\\n"
        "Команды: /start, /help, /clear"
    )

@bot.message_handler(commands=["help"])
def help_command(message):
    bot.reply_to(
        message,
        "Я отвечаю на вопросы и помогаю с Python, Roblox, Minecraft "
        "и идеями для проектов.\\n\\n"
        "/clear — очистить историю диалога."
    )

@bot.message_handler(commands=["clear"])
def clear_command(message):
    history.pop(message.chat.id, None)
    bot.reply_to(message, "История диалога очищена.")

@bot.message_handler(content_types=["text"])
def chat(message):
    chat_id = message.chat.id
    user_text = (message.text or "").strip()
    if not user_text:
        return

    bot.send_chat_action(chat_id, "typing")

    try:
        contents = history.get(chat_id, []).copy()
        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=user_text)]
            )
        )

        result = ai.models.generate_content(
            model="gemini-3.8-flash",
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.7,
                max_output_tokens=1200,
            ),
        )

        answer = (result.text or "").strip()
        if not answer:
            answer = "Не получилось сформировать ответ. Попробуй задать вопрос иначе."

        contents.append(
            types.Content(
                role="model",
                parts=[types.Part.from_text(text=answer)]
            )
        )
        history[chat_id] = contents[-MAX_HISTORY_MESSAGES:]

        for index in range(0, len(answer), 4000):
            bot.send_message(chat_id, answer[index:index + 4000])

    except Exception:
        logger.exception("AI request failed")
        bot.reply_to(
            message,
            "Не удалось получить ответ от ИИ. Попробуй позже. "
            "Возможно, закончился лимит API или неверно настроен ключ."
        )

@app.get("/")
def health():
    return "AWG AI is running", 200

@app.post("/telegram")
def telegram_webhook():
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        abort(403)
    update = telebot.types.Update.de_json(request.get_data().decode("utf-8"))
    bot.process_new_updates([update])
    return "OK", 200

# Register Telegram webhook when Gunicorn imports this module.
bot.set_webhook(url=f"{PUBLIC_URL}/telegram")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "10000")))
