# ==========================================
# A MUSIC A - TELEGRAM MUSIC BOT
# PART 1 / 3
# ==========================================

import os
import logging
import sqlite3
import asyncio

from telegram import (
    Update,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

from telegram.error import RetryAfter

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

TOKEN = os.getenv("BOT_TOKEN", "").strip()

ADMIN_ID = 7910160338
ADMIN_USERNAME = "Amirabbas0919"

CHANNEL_USERNAME = "@TodayTechNews23"
CHANNEL_LINK = "https://t.me/TodayTechNews23"

DB_PATH = "music_bot.db"


logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

logger = logging.getLogger(__name__)


# ==========================================
# دسته‌بندی آهنگ‌ها
# ==========================================

CATEGORIES = {
    "ایرانی": "ایرانی",
    "افغانی": "افغانی",
    "خارجی": "خارجی",
    "شاد": "شاد",
    "غمگین": "غمگین",
    "عاشقانه": "عاشقانه",
    "بی‌کلام": "بی‌کلام",
    "سایر": "سایر",
}


# ==========================================
# اتصال به دیتابیس
# ==========================================

def db():
    return sqlite3.connect(DB_PATH)


# ==========================================
# ساخت جدول‌ها
# ==========================================

def init_db():

    with db() as con:

        con.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                first_name TEXT DEFAULT '',
                username TEXT DEFAULT '',
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS songs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                file_id TEXT NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT DEFAULT ''
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS custom_categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL
            )
        """)

        con.commit()


# ==========================================
# ثبت کاربران
# ==========================================

def register_user(user):

    if not user:
        return

    with db() as con:

        con.execute("""
            INSERT OR IGNORE INTO users
            (user_id, first_name, username)
            VALUES (?, ?, ?)
        """, (
            user.id,
            user.first_name or "",
            user.username or "",
        ))

        con.commit()


# ==========================================
# دسته‌بندی‌های اختصاصی کاربران
# ==========================================

def get_custom_categories(user_id):

    with db() as con:

        rows = con.execute("""
            SELECT name
            FROM custom_categories
            WHERE user_id = ?
            ORDER BY id DESC
        """, (user_id,)).fetchall()

    return [row[0] for row in rows]


def category_value_from_label(label):
    return label


def category_label(category):
    return category


# ==========================================
# منوی اصلی
# ==========================================

def main_keyboard(user_id):

    keyboard = [

        ["🎵 افزودن آهنگ", "🎧 آرشیو من"],

        ["🔎 جست‌وجوی آهنگ", "🆕 آهنگ‌های جدید"],

        ["📚 دسته‌بندی آهنگ‌ها", "➕ ساخت دسته‌بندی"],
        
        ["🗑 حذف آهنگ از آرشیو"],
        
        ["👤 ارتباط با مدیر"],

    ]

    if user_id == ADMIN_ID:
        keyboard.append(["⚙️ پنل مدیریت"])

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
    )


# ==========================================
# منوی دسته‌بندی آهنگ
# ==========================================

def category_keyboard(user_id):

    categories = list(CATEGORIES.values())

    categories.extend(get_custom_categories(user_id))

    keyboard = []

    for i in range(0, len(categories), 2):

        keyboard.append(categories[i:i + 2])

    keyboard.append(["❌ لغو"])

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
    )


# ==========================================
# بررسی عضویت در کانال
# ==========================================

async def gate(update, context):

    user = update.effective_user

    if not user:
        return False

    try:

        member = await context.bot.get_chat_member(
            chat_id=CHANNEL_USERNAME,
            user_id=user.id,
        )

        if member.status in ["member", "administrator", "creator"]:
            return True

    except Exception:

        logger.exception("Channel membership check failed")

    keyboard = InlineKeyboardMarkup([

        [
            InlineKeyboardButton(
                "📢 عضویت در کانال",
                url=CHANNEL_LINK,
            )
        ],

        [
            InlineKeyboardButton(
                "🔄 بررسی عضویت",
                callback_data="check_membership",
            )
        ],

    ])

    await update.effective_message.reply_text(
        "برای استفاده از ربات، ابتدا در کانال ما عضو شو:",
        reply_markup=keyboard,
    )

    return False


# ==========================================
# پایان قسمت اول
# ==========================================# ==========================================
# A MUSIC A - PART 2 / 3
# مدیریت آهنگ‌ها
# ==========================================


# ==========================================
# افزودن آهنگ
# ==========================================

async def start_add_song(update, context):

    user = update.effective_user

    context.user_data["state"] = "waiting_audio"

    await update.message.reply_text(
        "🎵 آهنگ موردنظرت را به صورت فایل صوتی ارسال کن.",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ لغو"]],
            resize_keyboard=True,
        ),
    )


# ==========================================
# دریافت آهنگ
# ==========================================

async def receive_audio(update, context):

    user = update.effective_user

    if not user:
        return

    if context.user_data.get("state") != "waiting_audio":
        await update.message.reply_text(
            "برای افزودن آهنگ، ابتدا گزینه «🎵 افزودن آهنگ» را بزن."
        )
        return

    audio = update.message.audio

    if not audio:
        return

    title = audio.title or audio.file_name or "آهنگ بدون نام"

    context.user_data["pending_song"] = {
        "file_id": audio.file_id,
        "title": title,
    }

    with db() as con:

        duplicate = con.execute("""
            SELECT id
            FROM songs
            WHERE user_id = ? AND file_id = ?
            LIMIT 1
        """, (
            user.id,
            audio.file_unique_id,
        )).fetchone()

    # بررسی آهنگ تکراری با شناسه یکتا
    # برای آهنگ‌های قبلی، file_unique_id را جداگانه ذخیره می‌کنیم.

    context.user_data["pending_song"]["file_unique_id"] = audio.file_unique_id

    with db() as con:

        duplicate = con.execute("""
            SELECT id
            FROM songs
            WHERE user_id = ? AND title = ?
            LIMIT 1
        """, (
            user.id,
            title,
        )).fetchone()

    if duplicate:

        context.user_data["state"] = "confirm_duplicate_song"

        keyboard = ReplyKeyboardMarkup(
            [
                ["✅ بله، دوباره ذخیره کن"],
                ["❌ خیر، منصرف شدم"],
            ],
            resize_keyboard=True,
        )

        await update.message.reply_text(
            "⚠️ این آهنگ قبلاً در آرشیوت ذخیره شده است.\n\n"
            "آیا می‌خواهی دوباره ذخیره شود؟",
            reply_markup=keyboard,
        )

        return

    context.user_data["state"] = "choose_save_category"

    await update.message.reply_text(
        "✅ آهنگ دریافت شد.\n\n"
        "حالا دسته‌بندی آهنگ را انتخاب کن:",
        reply_markup=category_keyboard(user.id),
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

    try:

        with db() as con:

            con.execute(
                """
                INSERT INTO songs
                (user_id, file_id, title, category)
                VALUES (?, ?, ?, ?)
                """,
                (
                    user.id,
                    pending["file_id"],
                    pending["title"],
                    category,
                ),
            )

            con.commit()

        title = pending["title"]

        context.user_data.pop("pending_song", None)
        context.user_data.pop("state", None)

        await update.message.reply_text(
            f"✅ آهنگ با موفقیت در آرشیو خصوصی تو ذخیره شد.\n\n"
            f"🎵 نام آهنگ: {title}\n"
            f"📁 دسته‌بندی: {category_label(category)}",
            reply_markup=main_keyboard(user.id),
        )

    except Exception:

        logger.exception("Could not save song")

        await update.message.reply_text(
            "❌ هنگام ذخیره آهنگ مشکلی پیش آمد.",
            reply_markup=main_keyboard(user.id),
        )


# ==========================================
# آرشیو شخصی
# ==========================================

async def show_my_songs(update, context):

    user = update.effective_user

    with db() as con:

        songs = con.execute("""
            SELECT id, title, category
            FROM songs
            WHERE user_id = ?
            ORDER BY id DESC
        """, (user.id,)).fetchall()

    if not songs:

        await update.message.reply_text(
            "🎧 آرشیو تو هنوز خالی است.",
            reply_markup=main_keyboard(user.id),
        )

        return

    keyboard = []

    for song_id, title, category in songs:

        keyboard.append([
            f"🎵 {title} | {song_id}"
        ])

    keyboard.append(["⬅️ منوی اصلی"])

    context.user_data["song_map"] = {
        f"🎵 {title} | {song_id}": song_id
        for song_id, title, category in songs
    }

    await update.message.reply_text(
        "🎧 آرشیو خصوصی تو:\n\n"
        "برای دریافت آهنگ، روی نام آن بزن.",
        reply_markup=ReplyKeyboardMarkup(
            keyboard,
            resize_keyboard=True,
        ),
    )


# ==========================================
# ارسال آهنگ ذخیره‌شده
# ==========================================

async def send_saved_song(update, context, song_id):

    user = update.effective_user

    with db() as con:

        song = con.execute("""
            SELECT file_id, title
            FROM songs
            WHERE id = ? AND user_id = ?
        """, (
            song_id,
            user.id,
        )).fetchone()

    if not song:

        await update.message.reply_text(
            "❌ این آهنگ در آرشیو شخصی تو پیدا نشد."
        )

        return

    await update.message.reply_audio(
        audio=song[0],
        title=song[1],
    )


# ==========================================
# آهنگ‌های جدید
# ==========================================

async def show_new_songs(update, context):

    user = update.effective_user

    with db() as con:

        songs = con.execute("""
            SELECT id, title, category
            FROM songs
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT 10
        """, (user.id,)).fetchall()

    if not songs:

        await update.message.reply_text(
            "هنوز آهنگی در آرشیوت وجود ندارد."
        )

        return

    keyboard = []

    for song_id, title, category in songs:

        keyboard.append([
            f"🎵 {title} | {song_id}"
        ])

    context.user_data["song_map"] = {
        f"🎵 {title} | {song_id}": song_id
        for song_id, title, category in songs
    }

    await update.message.reply_text(
        "🆕 آخرین آهنگ‌های آرشیو تو:",
        reply_markup=ReplyKeyboardMarkup(
            keyboard + [["⬅️ منوی اصلی"]],
            resize_keyboard=True,
        ),
    )


# ==========================================
# نمایش دسته‌بندی‌ها
# ==========================================

async def show_categories(update, context):

    user = update.effective_user

    categories = list(CATEGORIES.values())

    categories.extend(get_custom_categories(user.id))

    keyboard = []

    for i in range(0, len(categories), 2):

        keyboard.append(categories[i:i + 2])

    keyboard.append(["⬅️ منوی اصلی"])

    await update.message.reply_text(
        "📚 دسته‌بندی موردنظرت را انتخاب کن:",
        reply_markup=ReplyKeyboardMarkup(
            keyboard,
            resize_keyboard=True,
        ),
    )


# ==========================================
# نمایش آهنگ‌های یک دسته‌بندی
# ==========================================

async def show_category_songs(update, context, category):

    user = update.effective_user

    with db() as con:

        songs = con.execute("""
            SELECT file_id, title
            FROM songs
            WHERE user_id = ? AND category = ?
            ORDER BY id DESC
        """, (
            user.id,
            category,
        )).fetchall()

    if not songs:

        await update.message.reply_text(
            "در این دسته‌بندی هنوز آهنگی ذخیره نشده است."
        )

        return

    await update.message.reply_text(
        f"🎵 تعداد {len(songs)} آهنگ در دسته‌بندی «{category}» پیدا شد.\n"
        "در حال ارسال همه آهنگ‌ها به ترتیب..."
    )

    for index, (file_id, title) in enumerate(songs, start=1):

        try:

            await update.message.reply_audio(
                audio=file_id,
                title=title,
            )

        except RetryAfter as error:

            await asyncio.sleep(error.retry_after + 1)

            try:

                await update.message.reply_audio(
                    audio=file_id,
                    title=title,
                )

            except Exception:

                logger.exception(
                    "Could not send song %s from category %s",
                    index,
                    category,
                )

                continue

        except Exception:

            logger.exception(
                "Could not send song %s from category %s",
                index,
                category,
            )

            continue

        # رعایت محدودیت ارسال تلگرام در یک گفت‌وگو
        await asyncio.sleep(1.1)

    await update.message.reply_text(
        f"✅ ارسال آهنگ‌های دسته‌بندی «{category}» تمام شد."
    )


# ==========================================
# جست‌وجوی آهنگ
# ==========================================

async def start_search(update, context):

    context.user_data["state"] = "waiting_search"

    await update.message.reply_text(
        "🔎 نام آهنگ موردنظرت را بنویس:",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ لغو"]],
            resize_keyboard=True,
        ),
    )


async def search_songs(update, context):

    user = update.effective_user

    query = update.message.text.strip()

    with db() as con:

        songs = con.execute("""
            SELECT id, title, category
            FROM songs
            WHERE user_id = ? AND title LIKE ?
            ORDER BY id DESC
        """, (
            user.id,
            f"%{query}%",
        )).fetchall()

    context.user_data.pop("state", None)

    if not songs:

        await update.message.reply_text(
            "❌ آهنگی با این نام پیدا نشد.",
            reply_markup=main_keyboard(user.id),
        )

        return

    keyboard = []

    for song_id, title, category in songs:

        keyboard.append([
            f"🎵 {title} | {song_id}"
        ])

    context.user_data["song_map"] = {
        f"🎵 {title} | {song_id}": song_id
        for song_id, title, category in songs
    }

    await update.message.reply_text(
        "🔎 نتایج جست‌وجو:",
        reply_markup=ReplyKeyboardMarkup(
            keyboard + [["⬅️ منوی اصلی"]],
            resize_keyboard=True,
        ),
    )


# ==========================================
# ساخت دسته‌بندی اختصاصی
# ==========================================

async def start_custom_category(update, context):

    context.user_data["state"] = "waiting_custom_category"

    await update.message.reply_text(
        "➕ نام دسته‌بندی جدید را بنویس:",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ لغو"]],
            resize_keyboard=True,
        ),
    )


async def save_custom_category(update, context):

    user = update.effective_user

    name = update.message.text.strip()

    if not name or len(name) > 40:

        await update.message.reply_text(
            "نام دسته‌بندی باید بین ۱ تا ۴۰ حرف باشد."
        )

        return

    with db() as con:

        con.execute("""
            INSERT INTO custom_categories (user_id, name)
            VALUES (?, ?)
        """, (
            user.id,
            name,
        ))

        con.commit()

    context.user_data.pop("state", None)

    await update.message.reply_text(
        f"✅ دسته‌بندی «{name}» ساخته شد.",
        reply_markup=main_keyboard(user.id),
    )


# ==========================================
# پایان قسمت دوم
# ==========================================# ==========================================
# A MUSIC A - PART 3 / 3
# ارتباط با مدیر و پنل مدیریت
# ==========================================


# ==========================================
# ارتباط با مدیر
# ==========================================

async def contact_admin(update, context):

    context.user_data["state"] = "waiting_contact_method"

    keyboard = ReplyKeyboardMarkup(
        [
            ["📞 ارتباط مستقیم با مدیر"],
            ["💬 ارسال پیام در ربات"],
            ["⬅️ منوی اصلی"],
        ],
        resize_keyboard=True,
    )

    await update.message.reply_text(
        "👤 بخش ارتباط با مدیر\n\n"
        "روش ارتباط موردنظرت را انتخاب کن:",
        reply_markup=keyboard,
    )


# ==========================================
# ارسال پیام به مدیر
# ==========================================

async def forward_to_admin(update, context):

    user = update.effective_user
    message = update.message.text

    try:

        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=(
                "📩 پیام جدید برای مدیر\n\n"
                f"👤 نام: {user.first_name}\n"
                f"🆔 شناسه: {user.id}\n"
                f"🔗 نام کاربری: @{user.username or 'ندارد'}\n\n"
                f"💬 پیام:\n{message}"
            ),
        )

        context.user_data.pop("state", None)

        await update.message.reply_text(
            "✅ پیام تو برای مدیر ارسال شد.",
            reply_markup=main_keyboard(user.id),
        )

    except Exception:

        logger.exception("Could not forward admin message")

        await update.message.reply_text(
            "❌ ارسال پیام انجام نشد. کمی بعد دوباره تلاش کن."
        )


# ==========================================
# پنل مدیریت
# ==========================================

async def admin_panel(update, context):

    user = update.effective_user

    if user.id != ADMIN_ID:

        await update.message.reply_text(
            "⛔ این بخش فقط مخصوص مدیر ربات است."
        )

        return

    keyboard = ReplyKeyboardMarkup(
        [
            ["📊 آمار ربات"],
            ["📢 ارسال پیام همگانی"],
            ["📣 تنظیم تبلیغ"],
            ["⬅️ منوی اصلی"],
        ],
        resize_keyboard=True,
    )

    await update.message.reply_text(
        "⚙️ پنل مدیریت A Music A\n\n"
        "یکی از گزینه‌های زیر را انتخاب کن:",
        reply_markup=keyboard,
    )


# ==========================================
# آمار ربات
# ==========================================

async def show_stats(update, context):

    user = update.effective_user

    if user.id != ADMIN_ID:
        return

    with db() as con:

        users_count = con.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        songs_count = con.execute(
            "SELECT COUNT(*) FROM songs"
        ).fetchone()[0]

    await update.message.reply_text(
        "📊 آمار ربات\n\n"
        f"👥 تعداد کاربران: {users_count}\n"
        f"🎵 تعداد آهنگ‌های ذخیره‌شده: {songs_count}",
        reply_markup=main_keyboard(user.id),
    )


# ==========================================
# تنظیم تبلیغ
# ==========================================

async def start_ad(update, context):

    user = update.effective_user

    if user.id != ADMIN_ID:
        return

    context.user_data["state"] = "waiting_ad"

    await update.message.reply_text(
        "📣 متن تبلیغ موردنظرت را ارسال کن:",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ لغو"]],
            resize_keyboard=True,
        ),
    )


async def save_ad(update, context):

    user = update.effective_user

    if user.id != ADMIN_ID:
        return

    ad_text = update.message.text.strip()

    with db() as con:

        con.execute("""
            INSERT OR REPLACE INTO settings (key, value)
            VALUES ('advertisement', ?)
        """, (ad_text,))

        con.commit()

    context.user_data.pop("state", None)

    await update.message.reply_text(
        "✅ تبلیغ با موفقیت ذخیره شد.",
        reply_markup=main_keyboard(user.id),
    )


# ==========================================
# ارسال پیام همگانی
# ==========================================

async def start_broadcast(update, context):

    user = update.effective_user

    if user.id != ADMIN_ID:
        return

    context.user_data["state"] = "waiting_broadcast"

    await update.message.reply_text(
        "📢 پیام موردنظر برای ارسال به تمام کاربران را بنویس:",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ لغو"]],
            resize_keyboard=True,
        ),
    )


async def send_broadcast(update, context):

    user = update.effective_user

    if user.id != ADMIN_ID:
        return

    message = update.message.text

    with db() as con:

        users = con.execute(
            "SELECT user_id FROM users"
        ).fetchall()

    sent = 0

    failed = 0

    for row in users:

        try:

            await context.bot.send_message(
                chat_id=row[0],
                text=message,
            )

            sent += 1

        except Exception:

            failed += 1

    context.user_data.pop("state", None)

    await update.message.reply_text(
        "✅ ارسال پیام همگانی تمام شد.\n\n"
        f"📨 ارسال موفق: {sent}\n"
        f"❌ ارسال ناموفق: {failed}",
        reply_markup=main_keyboard(user.id),
    )


# ==========================================
# لغو عملیات
# ==========================================

async def cancel_operation(update, context):

    user = update.effective_user

    context.user_data.pop("state", None)
    context.user_data.pop("pending_song", None)

    await update.message.reply_text(
        "❌ عملیات لغو شد.",
        reply_markup=main_keyboard(user.id),
    )


# ==========================================
# شروع ربات
# ==========================================

async def start(update, context):

    user = update.effective_user

    register_user(user)

    if not await gate(update, context):
        return

    await update.message.reply_text(
        f"سلام {user.first_name} عزیز! 🎵\n\n"
        "به A Music A خوش آمدی.\n"
        "اینجا می‌توانی آهنگ‌هایت را ذخیره و مدیریت کنی.",
        reply_markup=main_keyboard(user.id),
    )


# ==========================================
# مدیریت پیام‌های متنی
# ==========================================
# ==========================================
# حذف آهنگ از آرشیو خصوصی
# ==========================================

async def start_delete_song(update, context):

    user = update.effective_user

    with db() as con:
        songs = con.execute(
            """
            SELECT id, title
            FROM songs
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (user.id,)
        ).fetchall()

    if not songs:
        await update.message.reply_text(
            "📂 آرشیوت خالی است.",
            reply_markup=main_keyboard(user.id),
        )
        return

    keyboard = []

    for song_id, title in songs:
        keyboard.append([
            InlineKeyboardButton(
                f"🗑 {title[:45]}",
                callback_data=f"delete_song_{song_id}",
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "❌ انصراف",
            callback_data="cancel_delete",
        )
    ])

    await update.message.reply_text(
        "🗑 کدام آهنگ را می‌خواهی حذف کنی؟",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


async def delete_song_callback(update, context):

    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    if data == "cancel_delete":
        await query.edit_message_text("❌ حذف آهنگ لغو شد.")
        return

    if data.startswith("delete_song_"):

        song_id = int(data.replace("delete_song_", ""))

        with db() as con:
            song = con.execute(
                """
                SELECT title FROM songs
                WHERE id = ? AND user_id = ?
                """,
                (song_id, user_id),
            ).fetchone()

        if not song:
            await query.edit_message_text(
                "❌ این آهنگ در آرشیو تو پیدا نشد."
            )
            return

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "✅ بله، حذف کن",
                    callback_data=f"confirm_delete_{song_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    "❌ خیر، منصرف شدم",
                    callback_data="cancel_delete",
                )
            ],
        ])

        await query.edit_message_text(
            f"⚠️ مطمئنی می‌خواهی این آهنگ را حذف کنی؟\n\n"
            f"🎵 {song[0]}",
            reply_markup=keyboard,
        )

    elif data.startswith("confirm_delete_"):

        song_id = int(data.replace("confirm_delete_", ""))

        with db() as con:
            result = con.execute(
                """
                DELETE FROM songs
                WHERE id = ? AND user_id = ?
                """,
                (song_id, user_id),
            )
            con.commit()

        if result.rowcount:
            await query.edit_message_text(
                "✅ آهنگ با موفقیت از آرشیو تو حذف شد."
            )
        else:
            await query.edit_message_text(
                "❌ این آهنگ پیدا نشد یا قبلاً حذف شده است."
            )
async def text_messages(update, context):

    user = update.effective_user
    message = update.message.text

    if not user:
        return

    if not await gate(update, context):
        return

    register_user(user)

    state = context.user_data.get("state")

    # لغو عملیات
    if message in ["❌ لغو", "⬅️ منوی اصلی"]:

        context.user_data.pop("state", None)
        context.user_data.pop("pending_song", None)

        await update.message.reply_text(
            "به منوی اصلی برگشتی.",
            reply_markup=main_keyboard(user.id),
        )

        return

    # انتخاب روش ارتباط با مدیر
    if state == "waiting_contact_method":

        if message == "📞 ارتباط مستقیم با مدیر":

            context.user_data["state"] = "confirm_admin_id"

            keyboard = ReplyKeyboardMarkup(
                [
                    ["✅ بله، آیدی مدیر را بفرست"],
                    ["❌ خیر، منصرف شدم"],
                ],
                resize_keyboard=True,
            )

            await update.message.reply_text(
                "📞 آیا می‌خواهی آیدی تلگرام مدیر برایت ارسال شود؟",
                reply_markup=keyboard,
            )

            return

        if message == "💬 ارسال پیام در ربات":

            context.user_data["state"] = "waiting_admin_message"

            await update.message.reply_text(
                "💬 پیام خودت را بنویس تا برای مدیر ارسال کنم."
            )

            return

    # تأیید نمایش آیدی مدیر
    if state == "confirm_admin_id":

        if message == "✅ بله، آیدی مدیر را بفرست":

            context.user_data.pop("state", None)

            await update.message.reply_text(
                "✅ آیدی تلگرام مدیر:\n\n"
                "@Amirabbas0919",
                reply_markup=main_keyboard(user.id),
            )

            return

        if message == "❌ خیر، منصرف شدم":

            context.user_data.pop("state", None)

            await update.message.reply_text(
                "عملیات لغو شد.",
                reply_markup=main_keyboard(user.id),
            )

            return

    # دریافت پیام برای مدیر
    if state == "waiting_admin_message":

        await forward_to_admin(update, context)

        return

    # تأیید ذخیره مجدد آهنگ
    if state == "confirm_duplicate_song":

        if message == "✅ بله، دوباره ذخیره کن":

            context.user_data["state"] = "choose_save_category"

            await update.message.reply_text(
                "📁 دسته‌بندی آهنگ را انتخاب کن:",
                reply_markup=category_keyboard(user.id),
            )

            return

        if message == "❌ خیر، منصرف شدم":

            context.user_data.pop("pending_song", None)
            context.user_data.pop("state", None)

            await update.message.reply_text(
                "✅ آهنگ دوباره ذخیره نشد.",
                reply_markup=main_keyboard(user.id),
            )

            return

    # انتخاب دسته‌بندی برای ذخیره آهنگ
    if state == "choose_save_category":

        categories = list(CATEGORIES.values())

        categories.extend(get_custom_categories(user.id))

        if message in categories:

            await save_song(
                update,
                context,
                category_value_from_label(message),
            )

        else:

            await update.message.reply_text(
                "لطفاً یکی از دسته‌بندی‌های نمایش‌داده‌شده را انتخاب کن."
            )

        return

    # جست‌وجوی آهنگ
    if state == "waiting_search":

        await search_songs(update, context)

        return

    # ساخت دسته‌بندی
    if state == "waiting_custom_category":

        await save_custom_category(update, context)

        return

    # تبلیغ
    if state == "waiting_ad" and user.id == ADMIN_ID:

        await save_ad(update, context)

        return

    # پیام همگانی
    if state == "waiting_broadcast" and user.id == ADMIN_ID:

        await send_broadcast(update, context)

        return

    # دریافت آهنگ از آرشیو
    song_map = context.user_data.get("song_map", {})

    if message in song_map:

        await send_saved_song(
            update,
            context,
            song_map[message],
        )

        return

    # منوی اصلی
    if message == "🎵 افزودن آهنگ":

        await start_add_song(update, context)

        return

    if message == "🎧 آرشیو من":

        await show_my_songs(update, context)

        return
        
    if message == "🗑 حذف آهنگ از آرشیو":

        await start_delete_song(update, context)

        return

    if message == "🔎 جست‌وجوی آهنگ":

        await start_search(update, context)

        return

    if message == "🆕 آهنگ‌های جدید":

        await show_new_songs(update, context)

        return

    if message == "📚 دسته‌بندی آهنگ‌ها":

        await show_categories(update, context)

        return

    if message == "➕ ساخت دسته‌بندی":

        await start_custom_category(update, context)

        return

    if message == "👤 ارتباط با مدیر":

        await contact_admin(update, context)

        return

    if message == "⚙️ پنل مدیریت":

        await admin_panel(update, context)

        return

    if message == "📊 آمار ربات" and user.id == ADMIN_ID:

        await show_stats(update, context)

        return

    if message == "📢 ارسال پیام همگانی" and user.id == ADMIN_ID:

        await start_broadcast(update, context)

        return

    if message == "📣 تنظیم تبلیغ" and user.id == ADMIN_ID:

        await start_ad(update, context)

        return

    # انتخاب دسته‌بندی برای مشاهده آهنگ‌ها
    categories = list(CATEGORIES.values())

    categories.extend(get_custom_categories(user.id))

    if message in categories:

        await show_category_songs(
            update,
            context,
            message,
        )

        return

    await update.message.reply_text(
        "لطفاً یکی از گزینه‌های منو را انتخاب کن.",
        reply_markup=main_keyboard(user.id),
    )


# ==========================================
# بررسی عضویت با دکمه
# ==========================================

async def check_membership_callback(update, context):

    query = update.callback_query

    await query.answer()

    user = query.from_user

    try:

        member = await context.bot.get_chat_member(
            chat_id=CHANNEL_USERNAME,
            user_id=user.id,
        )

        if member.status in ["member", "administrator", "creator"]:

            await query.message.reply_text(
                "✅ عضویت شما تأیید شد.\nبرای شروع /start را بزن.",
                reply_markup=main_keyboard(user.id),
            )

        else:

            await query.answer(
                "هنوز عضو کانال نشده‌ای.",
                show_alert=True,
            )

    except Exception:

        logger.exception("Membership callback failed")

        await query.answer(
            "بررسی عضویت انجام نشد.",
            show_alert=True,
        )


# ==========================================
# اجرای اصلی ربات
# ==========================================

def main():

    if not TOKEN:

        raise RuntimeError(
            "BOT_TOKEN در متغیرهای محیطی تنظیم نشده است."
        )

    init_db()

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("cancel", cancel_operation))

    app.add_handler(
        CallbackQueryHandler(
            check_membership_callback,
            pattern="^check_membership$",
        )
    )
    app.add_handler(
        CallbackQueryHandler(
            delete_song_callback,
            pattern="^(delete_song_|confirm_delete_|cancel_delete)",
        )
    )

    app.add_handler(
        MessageHandler(
            filters.AUDIO,
            receive_audio,
        )
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            text_messages,
        )
    )

    app.run_polling()


if __name__ == "__main__":

    main()


# ==========================================
# پایان A MUSIC A
# ==========================================
