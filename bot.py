# ==========================================
# A MUSIC A - TELEGRAM MUSIC BOT
# PART 1 / 3
# ==========================================

import os
import logging
import sqlite3

from telegram import (
    Update,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

# ==========================================
# تنظیمات اصلی
# ==========================================

BOT_TOKEN = os.getenv("BOT_TOKEN")

ADMIN_ID = 7910160338

CHANNEL_USERNAME = "@TodayTechNews23"

DB_NAME = "music.db"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

logger = logging.getLogger(__name__)


# ==========================================
# اتصال به دیتابیس
# ==========================================

def get_db():

    return sqlite3.connect(DB_NAME)


# ==========================================
# ساخت دیتابیس
# ==========================================

def init_db():

    con = get_db()

    con.execute("""
        CREATE TABLE IF NOT EXISTS songs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            file_id TEXT NOT NULL,
            file_unique_id TEXT,
            title TEXT,
            category TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL
        )
    """)

    con.commit()
    con.close()


# ==========================================
# منوی اصلی
# ==========================================

def main_keyboard(user_id):

    buttons = [
        [
            KeyboardButton("🎵 افزودن آهنگ"),
            KeyboardButton("🔎 جستجوی آهنگ"),
        ],
        [
            KeyboardButton("🎧 آرشیو من"),
            KeyboardButton("🗑 حذف آهنگ از آرشیو"),
        ],
        [
            KeyboardButton("📁 دسته‌بندی‌ها"),
            KeyboardButton("📩 ارتباط با مدیر"),
        ],
    ]

    return ReplyKeyboardMarkup(
        buttons,
        resize_keyboard=True,
    )


# ==========================================
# بررسی عضویت در کانال
# ==========================================

async def gate(update, context):

    user = update.effective_user

    try:

        member = await context.bot.get_chat_member(
            CHANNEL_USERNAME,
            user.id,
        )

        if member.status in ("member", "administrator", "creator"):
            return True

    except Exception as e:

        logger.warning("Channel check error: %s", e)

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "📢 عضویت در کانال",
                url=f"https://t.me/{CHANNEL_USERNAME.lstrip('@')}",
            )
        ],
        [
            InlineKeyboardButton(
                "✅ بررسی عضویت",
                callback_data="check_membership",
            )
        ],
    ])

    if update.message:

        await update.message.reply_text(
            "برای استفاده از ربات ابتدا در کانال عضو شو.",
            reply_markup=keyboard,
        )

    return False


# ==========================================
# شروع ربات
# ==========================================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not await gate(update, context):
        return

    user = update.effective_user

    await update.message.reply_text(
        f"سلام {user.first_name} عزیز! 🎵\n\n"
        "به ربات A Music A خوش اومدی.\n"
        "از منوی پایین یکی از گزینه‌ها رو انتخاب کن.",
        reply_markup=main_keyboard(user.id),
    )
    # ==========================================
# افزودن آهنگ
# ==========================================

async def start_add_song(update, context):

    if not await gate(update, context):
        return

    context.user_data["state"] = "waiting_for_song"

    await update.message.reply_text(
        "🎵 آهنگ موردنظرت رو ارسال کن."
    )


# ==========================================
# دریافت آهنگ
# ==========================================

async def receive_audio(update, context):

    if not await gate(update, context):
        return

    audio = update.message.audio
    user = update.effective_user

    context.user_data["pending_song"] = {
        "file_id": audio.file_id,
        "file_unique_id": audio.file_unique_id,
        "title": audio.file_name or "آهنگ بدون نام",
    }

    context.user_data["state"] = "waiting_for_category"

    await update.message.reply_text(
        "✅ آهنگ دریافت شد.\n"
        "حالا نام دسته‌بندی رو بنویس.\n"
        "برای ذخیره بدون دسته‌بندی، بنویس: عمومی"
    )


# ==========================================
# ذخیره آهنگ
# ==========================================

async def save_song(update, context, category):

    user = update.effective_user

    pending = context.user_data.get("pending_song")

    if not pending:

        context.user_data.pop("state", None)

        await update.message.reply_text(
            "❌ آهنگی برای ذخیره پیدا نشد.",
            reply_markup=main_keyboard(user.id),
        )

        return

    con = get_db()

    con.execute(
        """
        INSERT INTO songs
        (user_id, file_id, file_unique_id, title, category)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            user.id,
            pending["file_id"],
            pending["file_unique_id"],
            pending["title"],
            category,
        ),
    )

    con.commit()
    con.close()

    context.user_data.pop("pending_song", None)
    context.user_data.pop("state", None)

    await update.message.reply_text(
        "✅ آهنگ با موفقیت به آرشیو من اضافه شد.",
        reply_markup=main_keyboard(user.id),
    )


# ==========================================
# نمایش آرشیو شخصی
# ==========================================

async def show_my_songs(update, context):

    if not await gate(update, context):
        return

    user = update.effective_user

    con = get_db()

    songs = con.execute(
        """
        SELECT id, title, category
        FROM songs
        WHERE user_id = ?
        ORDER BY id DESC
        """,
        (user.id,),
    ).fetchall()

    con.close()

    if not songs:

        await update.message.reply_text(
            "📂 آرشیو من خالیه.",
            reply_markup=main_keyboard(user.id),
        )

        return

    text = "🎧 آرشیو من:\n\n"

    for song in songs:

        text += (
            f"🎵 {song[1]}\n"
            f"📁 دسته: {song[2] or 'عمومی'}\n\n"
        )

    await update.message.reply_text(
        text,
        reply_markup=main_keyboard(user.id),
    )


# ==========================================
# جستجوی آهنگ
# ==========================================

async def search_song(update, context):

    if not await gate(update, context):
        return

    context.user_data["state"] = "waiting_for_search"

    await update.message.reply_text(
        "🔎 نام آهنگ موردنظرت رو بنویس."
    )


async def search_results(update, context):

    user = update.effective_user
    query = update.message.text.strip()

    con = get_db()

    songs = con.execute(
        """
        SELECT file_id, title
        FROM songs
        WHERE user_id = ?
        AND title LIKE ?
        ORDER BY id DESC
        LIMIT 10
        """,
        (user.id, f"%{query}%"),
    ).fetchall()

    con.close()

    context.user_data.pop("state", None)

    if not songs:

        await update.message.reply_text(
            "❌ آهنگی پیدا نشد.",
            reply_markup=main_keyboard(user.id),
        )

        return

    for file_id, title in songs:

        await update.message.reply_audio(
            audio=file_id,
            caption=f"🎵 {title}",
        )
        # ==========================================
# حذف آهنگ از آرشیو
# ==========================================

async def start_delete_song(update, context):

    if not await gate(update, context):
        return

    user = update.effective_user

    con = get_db()

    songs = con.execute(
        """
        SELECT id, title
        FROM songs
        WHERE user_id = ?
        ORDER BY id DESC
        """,
        (user.id,),
    ).fetchall()

    con.close()

    if not songs:

        await update.message.reply_text(
            "📂 آرشیوت خالیه."
        )

        return

    buttons = []

    for song_id, title in songs:

        buttons.append([
            InlineKeyboardButton(
                f"🗑 {title[:35]}",
                callback_data=f"delete_{song_id}",
            )
        ])

    await update.message.reply_text(
        "آهنگی که می‌خوای حذف کنی انتخاب کن:",
        reply_markup=InlineKeyboardMarkup(buttons),
    )


async def delete_song_callback(update, context):

    query = update.callback_query

    await query.answer()

    user_id = query.from_user.id

    song_id = int(query.data.split("_")[1])

    con = get_db()

    result = con.execute(
        """
        DELETE FROM songs
        WHERE id = ? AND user_id = ?
        """,
        (song_id, user_id),
    )

    con.commit()

    deleted = result.rowcount

    con.close()

    if deleted:

        await query.edit_message_text(
            "✅ آهنگ از آرشیو من حذف شد."
        )

    else:

        await query.edit_message_text(
            "❌ آهنگ پیدا نشد یا قبلاً حذف شده."
        )


# ==========================================
# ارتباط با مدیر
# ==========================================

async def contact_admin(update, context):

    if not await gate(update, context):
        return

    context.user_data["state"] = "waiting_for_admin_message"

    await update.message.reply_text(
        "📩 پیامت رو برای مدیر بنویس."
    )


async def send_admin_message(update, context):

    user = update.effective_user

    message = update.message.text

    await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=(
            "📩 پیام جدید از کاربر:\n\n"
            f"نام: {user.first_name}\n"
            f"شناسه: {user.id}\n\n"
            f"پیام:\n{message}"
        ),
    )

    context.user_data.pop("state", None)

    await update.message.reply_text(
        "✅ پیامت برای مدیر ارسال شد.",
        reply_markup=main_keyboard(user.id),
    )


# ==========================================
# مدیریت پیام‌های متنی
# ==========================================

async def handle_text(update, context):

    message = update.message.text.strip()

    user = update.effective_user

    if not await gate(update, context):
        return

    if message == "🎵 افزودن آهنگ":

        await start_add_song(update, context)

        return

    if message == "🔎 جستجوی آهنگ":

        await search_song(update, context)

        return

    if message == "🎧 آرشیو من":

        await show_my_songs(update, context)

        return

    if message == "🗑 حذف آهنگ از آرشیو":

        await start_delete_song(update, context)

        return

    if message == "📩 ارتباط با مدیر":

        await contact_admin(update, context)

        return

    state = context.user_data.get("state")

    if state == "waiting_for_category":

        await save_song(update, context, message)

        return

    if state == "waiting_for_search":

        await search_results(update, context)

        return

    if state == "waiting_for_admin_message":

        await send_admin_message(update, context)

        return

    await update.message.reply_text(
        "از منوی پایین یک گزینه انتخاب کن.",
        reply_markup=main_keyboard(user.id),
    )


# ==========================================
# دریافت فایل صوتی
# ==========================================

async def audio_handler(update, context):

    if context.user_data.get("state") == "waiting_for_song":

        await receive_audio(update, context)

    else:

        await update.message.reply_text(
            "برای افزودن آهنگ، ابتدا دکمه 🎵 افزودن آهنگ رو بزن."
        )


# ==========================================
# بررسی عضویت
# ==========================================

async def membership_callback(update, context):

    query = update.callback_query

    await query.answer()

    try:

        member = await context.bot.get_chat_member(
            CHANNEL_USERNAME,
            query.from_user.id,
        )

        if member.status in ("member", "administrator", "creator"):

            await query.edit_message_text(
                "✅ عضویتت تأیید شد. حالا دستور /start رو بزن."
            )

        else:

            await query.answer(
                "هنوز عضو کانال نشدی.",
                show_alert=True,
            )

    except Exception:

        await query.answer(
            "بررسی عضویت ناموفق بود.",
            show_alert=True,
        )


# ==========================================
# اجرای ربات
# ==========================================

def main():

    if not BOT_TOKEN:

        raise ValueError("BOT_TOKEN در تنظیمات محیطی تنظیم نشده است.")

    init_db()

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))

    app.add_handler(
        CallbackQueryHandler(
            membership_callback,
            pattern="^check_membership$",
        )
    )

    app.add_handler(
        CallbackQueryHandler(
            delete_song_callback,
            pattern="^delete_",
        )
    )

    app.add_handler(
        MessageHandler(
            filters.AUDIO,
            audio_handler,
        )
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            handle_text,
        )
    )

    print("A Music A is running...")

    app.run_polling()


if __name__ == "__main__":

    main()
