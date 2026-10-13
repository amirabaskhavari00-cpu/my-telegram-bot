import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

TOKEN = os.environ["BOT_TOKEN"]

ADMIN_USERNAME = "@YOUR_USERNAME"

INFO_TEXT = """
📋 اطلاعات بیشتر

به ربات ما خوش آمدید!

برای دریافت اطلاعات بیشتر با مدیر ارتباط بگیرید.
"""

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("👤 ارتباط با مدیر", callback_data="admin")],
        [InlineKeyboardButton("📋 اطلاعات بیشتر", callback_data="info")]
    ]

    await update.message.reply_text(
        "👋 به ربات ما خوش آمدید!\n\nلطفاً یکی از گزینه‌های زیر را انتخاب کنید:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "admin":
        await query.message.reply_text(
            f"👤 آیدی مدیر:\n{ADMIN_USERNAME}"
        )

    elif query.data == "info":
        await query.message.reply_text(INFO_TEXT)

def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button))
    app.run_polling()

if __name__ == "__main__":
    main()
