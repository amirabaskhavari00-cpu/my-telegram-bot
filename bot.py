import os
import logging
import sqlite3
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters
)

# ---------------- تنظیمات اصلی ----------------
BOT_NAME = "A Music A"
TOKEN = os.getenv("BOT_TOKEN", "").strip()

ADMIN_ID = 7910160338
ADMIN_USERNAME = "Amirabbas0919"

CHANNEL_USERNAME = "@TodayTechNews23"
CHANNEL_LINK = "https://t.me/TodayTechNews23"

DB_PATH = os.path.join(os.path.dirname(__file__), "music_bot.db")

CATEGORIES = {
    "sad": "غمگین",
    "happy": "شاد",
    "romantic": "عاشقانه",
    "remix": "ریمیکس",
    "other": "سایر آهنگ‌ها",
}

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


# ---------------- پایگاه داده ----------------
def db():
    return sqlite3.connect(DB_PATH)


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
                name TEXT NOT NULL,
                UNIQUE(user_id, name)
            )
        """)


def register_user(user):
    with db() as con:
        con.execute(
            """INSERT INTO users(user_id, first_name, username)
               VALUES (?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET
               first_name=excluded.first_name, username=excluded.username""",
            (user.id, user.first_name or "", user.username or "")
        )


def get_custom_categories(user_id):
    with db() as con:
        rows = con.execute(
            "SELECT name FROM custom_categories WHERE user_id=? ORDER BY name",
            (user_id,)
        ).fetchall()
    return [row[0] for row in rows]


def category_label(category):
    return category_label(category)


def add_custom_category(user_id, name):
    with db() as con:
        con.execute(
            "INSERT OR IGNORE INTO custom_categories(user_id, name) VALUES (?, ?)",
            (user_id, name)
        )


def get_ad():
    with db() as con:
        row = con.execute(
            "SELECT value FROM settings WHERE key='ad_text'"
        ).fetchone()
    return row[0] if row else ""


def set_ad(value):
    with db() as con:
        con.execute(
            """INSERT INTO settings(key, value) VALUES('ad_text', ?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
            (value,)
        )


# ---------------- ابزارهای کمکی ----------------
def is_admin(user_id):
    return user_id == ADMIN_ID


def main_keyboard(user_id):
    rows = [
        [InlineKeyboardButton("🎵 افزودن آهنگ", callback_data="add_song")],
        [InlineKeyboardButton("🎧 آهنگ‌های من", callback_data="my_songs")],
        [InlineKeyboardButton("🔎 جست‌وجوی آهنگ", callback_data="search")],
        [InlineKeyboardButton("📚 دسته‌بندی آهنگ‌ها", callback_data="categories")],
        [InlineKeyboardButton("👤 ارتباط با مدیر", url=f"https://t.me/{ADMIN_USERNAME}")],
    ]
    if is_admin(user_id):
        rows.append([InlineKeyboardButton("⚙️ پنل مدیریت", callback_data="admin_panel")])
    return InlineKeyboardMarkup(rows)


def category_keyboard(prefix, user_id):
    items = list(CATEGORIES.items())
    items.extend((name, name) for name in get_custom_categories(user_id))
    rows = [
        [InlineKeyboardButton(label, callback_data=f"{prefix}:{key}")]
        for key, label in items
    ]
    if prefix == "viewcat":
        rows.append([InlineKeyboardButton("➕ ساخت دسته‌بندی جدید", callback_data="new_category")])
    return InlineKeyboardMarkup(rows)


async def joined_channel(context, user_id):
    try:
        member = await context.bot.get_chat_member(
            chat_id=CHANNEL_USERNAME, user_id=user_id
        )
        return member.status in ("member", "administrator", "creator")
    except Exception:
        logger.exception("Could not check channel membership")
        return False


async def show_join(update_or_query, context, user_id):
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 عضویت در کانال", url=CHANNEL_LINK)],
        [InlineKeyboardButton("✅ عضو شدم؛ بررسی کن", callback_data="check_join")]
    ])
    text = (
        "برای استفاده از ربات، ابتدا باید عضو کانال ما شوی.\n\n"
        "بعد از عضویت، روی «عضو شدم؛ بررسی کن» بزن."
    )
    if hasattr(update_or_query, "message") and update_or_query.message:
        await update_or_query.message.reply_text(text, reply_markup=keyboard)
    else:
        await update_or_query.edit_message_text(text, reply_markup=keyboard)


async def gate(update, context):
    user = update.effective_user
    if not user:
        return False
    if await joined_channel(context, user.id):
        return True
    if update.callback_query:
        await show_join(update.callback_query, context, user.id)
    else:
        await show_join(update, context, user.id)
    return False


async def send_ad(chat_id, context):
    ad = get_ad()
    if ad:
        try:
            await context.bot.send_message(
                chat_id=chat_id, text="📣 پیام تبلیغاتی:\n\n" + ad
            )
        except Exception:
            logger.exception("Could not send advertisement")


# ---------------- فرمان‌ها ----------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    register_user(user)
    if not await gate(update, context):
        return
    await update.message.reply_text(
        f"سلام {user.first_name or 'دوست من'}! 🎵\n"
        f"به ربات {BOT_NAME} خوش آمدی.\n\n"
        "از منوی زیر استفاده کن:",
        reply_markup=main_keyboard(user.id)
    )
    await send_ad(user.id, context)


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "عملیات لغو شد.", reply_markup=main_keyboard(update.effective_user.id)
    )


# ---------------- دریافت و مدیریت آهنگ ----------------
async def save_received_audio(update, context):
    if not await gate(update, context):
        return
    audio = update.message.audio
    if not audio:
        await update.message.reply_text("لطفاً فایل را به شکل Audio ارسال کن.")
        return

    title = audio.title or audio.file_name or "آهنگ بدون نام"
    context.user_data["pending_song"] = {
        "file_id": audio.file_id,
        "title": title
    }
    await update.message.reply_text(
        f"🎵 آهنگ دریافت شد: {title}\n\nحالا دسته‌بندی آن را انتخاب کن:",
        reply_markup=category_keyboard("savecat", update.effective_user.id)
    )


async def save_song(update, context, category):
    query = update.callback_query
    await query.answer()
    pending = context.user_data.get("pending_song")
    if not pending:
        await query.edit_message_text("فایلی برای ذخیره پیدا نشد. دوباره آهنگ بفرست.")
        return
    with db() as con:
        con.execute(
            "INSERT INTO songs(user_id, file_id, title, category) VALUES (?, ?, ?, ?)",
            (query.from_user.id, pending["file_id"], pending["title"], category)
        )
    context.user_data.pop("pending_song", None)
    await query.edit_message_text(
        f"✅ آهنگ «{pending['title']}» در دسته «{category_label(category)}» ذخیره شد."
    )
    await send_ad(query.from_user.id, context)


async def show_my_songs(query):
    with db() as con:
        rows = con.execute(
            "SELECT id, title, category FROM songs WHERE user_id=? ORDER BY id DESC LIMIT 30",
            (query.from_user.id,)
        ).fetchall()
    if not rows:
        await query.edit_message_text("هنوز آهنگی ذخیره نکرده‌ای.")
        return
    buttons = [
        [InlineKeyboardButton(
            f"🎵 {title[:35]} ({category_label(category)})",
            callback_data=f"song:{song_id}"
        )]
        for song_id, title, category in rows
    ]
    await query.edit_message_text(
        "آهنگ‌های ذخیره‌شده تو (۳۰ مورد اخیر):",
        reply_markup=InlineKeyboardMarkup(buttons)
    )


async def show_category_songs(query, category):
    with db() as con:
        rows = con.execute(
            "SELECT id, title FROM songs WHERE user_id=? AND category=? ORDER BY id DESC LIMIT 30",
            (query.from_user.id, category)
        ).fetchall()
    if not rows:
        await query.edit_message_text("در این دسته هنوز آهنگی نداری.")
        return
    buttons = [
        [InlineKeyboardButton(f"🎵 {title[:40]}", callback_data=f"song:{song_id}")]
        for song_id, title in rows
    ]
    await query.edit_message_text(
        f"آهنگ‌های دسته «{category_label(category)}»:",
        reply_markup=InlineKeyboardMarkup(buttons)
    )


async def send_saved_song(query, context, song_id):
    with db() as con:
        row = con.execute(
            "SELECT file_id, title FROM songs WHERE id=? AND user_id=?",
            (song_id, query.from_user.id)
        ).fetchone()
    if not row:
        await query.answer("این آهنگ پیدا نشد یا متعلق به حساب تو نیست.", show_alert=True)
        return
    await query.answer()
    await context.bot.send_audio(
        chat_id=query.from_user.id,
        audio=row[0],
        caption=f"🎵 {row[1]}"
    )


async def search_prompt(query, context):
    context.user_data["waiting_search"] = True
    await query.edit_message_text("نام یا بخشی از نام آهنگ را در یک پیام بفرست.")


async def search_songs(update, context):
    if not context.user_data.get("waiting_search"):
        return False
    context.user_data.pop("waiting_search", None)
    term = update.message.text.strip()
    with db() as con:
        rows = con.execute(
            """SELECT id, title, category FROM songs
               WHERE user_id=? AND title LIKE ? ORDER BY id DESC LIMIT 30""",
            (update.effective_user.id, f"%{term}%")
        ).fetchall()
    if not rows:
        await update.message.reply_text("آهنگی با این نام پیدا نشد.")
        return True
    buttons = [
        [InlineKeyboardButton(
            f"🎵 {title[:35]} ({category_label(category)})",
            callback_data=f"song:{song_id}"
        )]
        for song_id, title, category in rows
    ]
    await update.message.reply_text(
        "نتیجه جست‌وجو:", reply_markup=InlineKeyboardMarkup(buttons)
    )
    return True


# ---------------- پنل مدیریت ----------------
def admin_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 آمار ربات", callback_data="admin_stats")],
        [InlineKeyboardButton("📣 تنظیم تبلیغ", callback_data="admin_set_ad")],
        [InlineKeyboardButton("🗑 حذف تبلیغ", callback_data="admin_del_ad")],
        [InlineKeyboardButton("📨 پیام همگانی", callback_data="admin_broadcast")],
        [InlineKeyboardButton("⬅️ منوی اصلی", callback_data="home")],
    ])


async def admin_panel(query):
    await query.edit_message_text(
        "⚙️ پنل مدیریت A Music A",
        reply_markup=admin_keyboard()
    )


async def admin_stats(query):
    with db() as con:
        users = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        songs = con.execute("SELECT COUNT(*) FROM songs").fetchone()[0]
    await query.edit_message_text(
        f"📊 آمار ربات\n\n👥 کاربران ثبت‌شده: {users}\n🎵 آهنگ‌های ذخیره‌شده: {songs}",
        reply_markup=admin_keyboard()
    )


async def admin_text(update, context):
    state = context.user_data.get("admin_state")
    if not state or not is_admin(update.effective_user.id):
        return False

    text = update.message.text.strip()
    if state == "set_ad":
        set_ad(text)
        context.user_data.pop("admin_state", None)
        await update.message.reply_text(
            "✅ متن تبلیغ ذخیره شد. از این پس برای کاربران ارسال می‌شود.",
            reply_markup=admin_keyboard()
        )
        return True

    if state == "broadcast":
        context.user_data.pop("admin_state", None)
        with db() as con:
            user_ids = [r[0] for r in con.execute("SELECT user_id FROM users").fetchall()]
        sent = 0
        failed = 0
        status = await update.message.reply_text("در حال ارسال پیام همگانی...")
        for uid in user_ids:
            try:
                await context.bot.send_message(chat_id=uid, text=text)
                sent += 1
            except Exception:
                failed += 1
        await status.edit_text(
            f"ارسال همگانی تمام شد.\n✅ ارسال‌شده: {sent}\n❌ ناموفق: {failed}",
            reply_markup=admin_keyboard()
        )
        return True

    return False


# ---------------- دکمه‌ها ----------------
async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data

    if data == "check_join":
        await query.answer()
        if await joined_channel(context, query.from_user.id):
            await query.edit_message_text(
                "✅ عضویت تأیید شد! حالا می‌توانی از ربات استفاده کنی.",
                reply_markup=main_keyboard(query.from_user.id)
            )
        else:
            await query.answer(
                "هنوز عضویتت تأیید نشده. ابتدا عضو کانال شو.", show_alert=True
            )
        return

    if not await gate(update, context):
        return

    if data == "new_category":
        await query.answer()
        context.user_data["waiting_category_name"] = True
        await query.edit_message_text(
            "نام دسته‌بندی جدیدت را در پیام بعدی بفرست.\n"
            "مثلاً: آهنگ‌های اسید یا آهنگ‌های موردعلاقه"
        )
    elif data == "home":
        await query.answer()
        await query.edit_message_text(
            "منوی اصلی A Music A:",
            reply_markup=main_keyboard(query.from_user.id)
        )
    elif data == "add_song":
        await query.answer()
        await query.edit_message_text(
            "🎵 حالا فایل موسیقی را به شکل Audio برای ربات بفرست.\n"
            "برای لغو، دستور /cancel را ارسال کن."
        )
    elif data == "my_songs":
        await query.answer()
        await show_my_songs(query)
    elif data == "categories":
        await query.answer()
        await query.edit_message_text(
            "یک دسته را انتخاب کن:",
            reply_markup=category_keyboard("viewcat", query.from_user.id)
        )
    elif data.startswith("savecat:"):
        await save_song(update, context, data.split(":", 1)[1])
    elif data.startswith("viewcat:"):
        await query.answer()
        await show_category_songs(query, data.split(":", 1)[1])
    elif data.startswith("song:"):
        await send_saved_song(query, context, int(data.split(":", 1)[1]))
    elif data == "search":
        await query.answer()
        await search_prompt(query, context)
    elif data == "admin_panel" and is_admin(query.from_user.id):
        await query.answer()
        await admin_panel(query)
    elif data == "admin_stats" and is_admin(query.from_user.id):
        await query.answer()
        await admin_stats(query)
    elif data == "admin_set_ad" and is_admin(query.from_user.id):
        await query.answer()
        context.user_data["admin_state"] = "set_ad"
        await query.edit_message_text("متن تبلیغ را در پیام بعدی بفرست.")
    elif data == "admin_del_ad" and is_admin(query.from_user.id):
        await query.answer()
        set_ad("")
        await query.edit_message_text("تبلیغ حذف شد.", reply_markup=admin_keyboard())
    elif data == "admin_broadcast" and is_admin(query.from_user.id):
        await query.answer()
        context.user_data["admin_state"] = "broadcast"
        await query.edit_message_text("متن پیام همگانی را بفرست.")


# ---------------- پیام‌های متنی ----------------
async def text_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await gate(update, context):
        return

    if context.user_data.pop("waiting_category_name", False):
        name = update.message.text.strip()
        if len(name) < 2 or len(name) > 30:
            await update.message.reply_text("نام دسته‌بندی باید بین ۲ تا ۳۰ نویسه باشد. دوباره تلاش کن.")
            context.user_data["waiting_category_name"] = True
            return
        if name in CATEGORIES:
            await update.message.reply_text("این نام از قبل جزو دسته‌بندی‌های پیش‌فرض است.")
            return
        add_custom_category(update.effective_user.id, name)
        await update.message.reply_text(
            f"✅ دسته‌بندی «{name}» ساخته شد. از این به بعد هنگام ذخیره آهنگ می‌توانی آن را انتخاب کنی.",
            reply_markup=main_keyboard(update.effective_user.id)
        )
        return

    if await admin_text(update, context):
        return
    if await search_songs(update, context):
        return
    await update.message.reply_text(
        "از دکمه‌های منوی اصلی استفاده کن.",
        reply_markup=main_keyboard(update.effective_user.id)
    )


# ---------------- اجرای ربات ----------------
def main():
    if not TOKEN:
        raise RuntimeError(
            "توکن پیدا نشد. متغیر BOT_TOKEN را در تنظیمات محیطی قرار بده."
        )

    init_db()
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(MessageHandler(filters.AUDIO, save_received_audio))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_messages))

    logger.info("%s is starting...", BOT_NAME)
    app.run_polling()


if __name__ == "__main__":
    main()
