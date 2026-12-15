import os
import logging
import sqlite3

from telegram import Update, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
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
    level=logging.INFO,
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
            """
            INSERT INTO users(user_id, first_name, username)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
            first_name=excluded.first_name,
            username=excluded.username
            """,
            (
                user.id,
                user.first_name or "",
                user.username or "",
            ),
        )


def get_custom_categories(user_id):
    with db() as con:
        rows = con.execute(
            """
            SELECT name FROM custom_categories
            WHERE user_id=?
            ORDER BY name
            """,
            (user_id,),
        ).fetchall()

    return [row[0] for row in rows]


def category_label(category):
    return CATEGORIES.get(category, category)


def add_custom_category(user_id, name):
    with db() as con:
        con.execute(
            """
            INSERT OR IGNORE INTO custom_categories(user_id, name)
            VALUES (?, ?)
            """,
            (user_id, name),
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
            """
            INSERT INTO settings(key, value)
            VALUES('ad_text', ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """,
            (value,),
        )


# ---------------- ابزارهای کمکی ----------------

def is_admin(user_id):
    return user_id == ADMIN_ID


def main_keyboard(user_id):
    rows = [
        ["🎵 افزودن آهنگ", "🎧 آرشیو من"],
        ["🔎 جست‌وجوی آهنگ", "🆕 آهنگ‌های جدید"],
        ["📚 دسته‌بندی آهنگ‌ها", "➕ ساخت دسته‌بندی"],
        ["👤 ارتباط با مدیر"],
    ]

    if is_admin(user_id):
        rows.append(["⚙️ پنل مدیریت"])

    return ReplyKeyboardMarkup(
        rows,
        resize_keyboard=True,
        is_persistent=True,
    )


def category_keyboard(user_id):
    categories = list(CATEGORIES.values())
    categories.extend(get_custom_categories(user_id))

    rows = []
    for i in range(0, len(categories), 2):
        rows.append(categories[i:i + 2])

    rows.append(["❌ لغو"])

    return ReplyKeyboardMarkup(
        rows,
        resize_keyboard=True,
        is_persistent=True,
    )


def admin_keyboard():
    rows = [
        ["📊 آمار ربات", "📣 تنظیم تبلیغ"],
        ["🗑 حذف تبلیغ", "📨 پیام همگانی"],
        ["⬅️ منوی اصلی"],
    ]

    return ReplyKeyboardMarkup(
        rows,
        resize_keyboard=True,
        is_persistent=True,
    )


# ---------------- بررسی عضویت کانال ----------------

async def joined_channel(context, user_id):
    try:
        member = await context.bot.get_chat_member(
            chat_id=CHANNEL_USERNAME,
            user_id=user_id,
        )

        return member.status in (
            "member",
            "administrator",
            "creator",
        )

    except Exception:
        logger.exception("Could not check channel membership")
        return False


async def gate(update, context):
    user = update.effective_user

    if not user:
        return False

    if await joined_channel(context, user.id):
        return True

    await update.effective_message.reply_text(
        "برای استفاده از ربات ابتدا عضو کانال شو:\n\n"
        f"{CHANNEL_LINK}\n\n"
        "بعد از عضویت، دکمه «✅ عضو شدم؛ بررسی کن» را بزن.",
        reply_markup=ReplyKeyboardMarkup(
            [["✅ عضو شدم؛ بررسی کن"]],
            resize_keyboard=True,
        ),
    )

    return False


# ---------------- تبلیغات ----------------

async def send_ad(chat_id, context):
    ad = get_ad()

    if ad:
        try:
            await context.bot.send_message(
                chat_id=chat_id,
                text="📣 پیام تبلیغاتی:\n\n" + ad,
            )
        except Exception:
            logger.exception("Could not send advertisement")
            # ---------------- تبدیل نام دسته‌بندی ----------------

def category_value_from_label(label):
    for key, value in CATEGORIES.items():
        if label == value:
            return key

    return label


# ---------------- شروع افزودن آهنگ ----------------

async def start_add_song(update, context):
    context.user_data["state"] = "waiting_audio"
    context.user_data.pop("pending_song", None)

    await update.message.reply_text(
        "🎵 آهنگ موردنظرت را به‌صورت Audio ارسال کن.\n\n"
        "⚠️ فقط فایل صوتی قابل ذخیره است.\n"
        "عکس و ویدیو وارد آرشیو نمی‌شوند.",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ لغو"]],
            resize_keyboard=True,
        ),
    )


# ---------------- دریافت آهنگ ----------------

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

    context.user_data["state"] = "choose_save_category"

    await update.message.reply_text(
        "✅ آهنگ دریافت شد.\n\n"
        "حالا دسته‌بندی آهنگ را انتخاب کن:",
        reply_markup=category_keyboard(user.id),
    )


# ---------------- ذخیره آهنگ ----------------

async def save_song(update, context, category):
    user = update.effective_user
    pending = context.user_data.get("pending_song")

    if not pending:
        context.user_data.pop("state", None)

        await update.message.reply_text(
            "❌ آهنگی برای ذخیره پیدا نشد.\n"
            "لطفاً دوباره گزینه افزودن آهنگ را بزن.",
            reply_markup=main_keyboard(user.id),
        )
        return

    try:
        with db() as con:
            con.execute(
                """
                INSERT INTO songs(user_id, file_id, title, category)
                VALUES (?, ?, ?, ?)
                """,
                (
                    user.id,
                    pending["file_id"],
                    pending["title"],
                    category,
                ),
            )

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
            "❌ هنگام ذخیره آهنگ مشکلی پیش آمد. دوباره تلاش کن.",
            reply_markup=main_keyboard(user.id),
        )


# ---------------- ساخت فهرست آهنگ‌ها ----------------

async def show_song_list(update, context, songs, heading):
    user = update.effective_user

    if not songs:
        await update.message.reply_text(
            "📭 هنوز آهنگی در این بخش وجود ندارد.",
            reply_markup=main_keyboard(user.id),
        )
        return

    button_map = {}
    rows = []

    for index, song in enumerate(songs, start=1):
        song_id, title, category = song

        button = f"🎵 {index}. {title[:28]}"

        button_map[button] = song_id
        rows.append([button])

    rows.append(["⬅️ منوی اصلی"])

    context.user_data["song_button_map"] = button_map
    context.user_data["state"] = "choose_saved_song"

    await update.message.reply_text(
        heading,
        reply_markup=ReplyKeyboardMarkup(
            rows,
            resize_keyboard=True,
            is_persistent=True,
        ),
    )


# ---------------- آرشیو خصوصی من ----------------

async def show_my_songs(update, context):
    user_id = update.effective_user.id

    with db() as con:
        songs = con.execute(
            """
            SELECT id, title, category
            FROM songs
            WHERE user_id=?
            ORDER BY id DESC
            """,
            (user_id,),
        ).fetchall()

    await show_song_list(
        update,
        context,
        songs,
        "🎧 آرشیو خصوصی تو\n\n"
        "فقط آهنگ‌هایی که خودت ذخیره کرده‌ای اینجا نمایش داده می‌شوند.",
    )


# ---------------- آهنگ‌های جدید ----------------

async def show_new_songs(update, context):
    user_id = update.effective_user.id

    with db() as con:
        songs = con.execute(
            """
            SELECT id, title, category
            FROM songs
            WHERE user_id=?
            ORDER BY id DESC
            LIMIT 20
            """,
            (user_id,),
        ).fetchall()

    await show_song_list(
        update,
        context,
        songs,
        "🆕 آخرین آهنگ‌های آرشیو تو:",
    )


# ---------------- نمایش دسته‌بندی‌ها ----------------

async def show_categories(update, context):
    user_id = update.effective_user.id

    categories = list(CATEGORIES.values())
    categories.extend(get_custom_categories(user_id))

    rows = []

    for i in range(0, len(categories), 2):
        rows.append(categories[i:i + 2])

    rows.append(["➕ ساخت دسته‌بندی"])
    rows.append(["⬅️ منوی اصلی"])

    context.user_data["state"] = "view_categories"

    await update.message.reply_text(
        "📚 دسته‌بندی موردنظرت را انتخاب کن:",
        reply_markup=ReplyKeyboardMarkup(
            rows,
            resize_keyboard=True,
            is_persistent=True,
        ),
    )


# ---------------- آهنگ‌های یک دسته‌بندی ----------------

async def show_category_songs(update, context, category_label_text):
    user_id = update.effective_user.id
    category = category_value_from_label(category_label_text)

    with db() as con:
        songs = con.execute(
            """
            SELECT id, title, category
            FROM songs
            WHERE user_id=? AND category=?
            ORDER BY id DESC
            """,
            (user_id, category),
        ).fetchall()

    await show_song_list(
        update,
        context,
        songs,
        f"📁 آهنگ‌های دسته «{category_label_text}»:",
    )


# ---------------- جست‌وجوی آهنگ ----------------

async def start_search(update, context):
    context.user_data["state"] = "waiting_search"

    await update.message.reply_text(
        "🔎 نام آهنگ موردنظرت را بنویس تا در آرشیو خصوصی خودت جست‌وجو کنم.",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ لغو"]],
            resize_keyboard=True,
        ),
    )


async def search_songs(update, context, search_text):
    user_id = update.effective_user.id

    with db() as con:
        songs = con.execute(
            """
            SELECT id, title, category
            FROM songs
            WHERE user_id=? AND title LIKE ?
            ORDER BY id DESC
            LIMIT 30
            """,
            (user_id, f"%{search_text}%"),
        ).fetchall()

    await show_song_list(
        update,
        context,
        songs,
        f"🔎 نتایج جست‌وجو برای «{search_text}»:",
    )


# ---------------- ارسال آهنگ انتخاب‌شده ----------------

async def send_saved_song(update, context):
    user = update.effective_user
    button_text = update.message.text

    button_map = context.user_data.get("song_button_map", {})
    song_id = button_map.get(button_text)

    if not song_id:
        await update.message.reply_text(
            "❌ این آهنگ پیدا نشد. دوباره از آرشیو انتخاب کن.",
            reply_markup=main_keyboard(user.id),
        )
        context.user_data.pop("state", None)
        return

    try:
        with db() as con:
            song = con.execute(
                """
                SELECT file_id, title, category
                FROM songs
                WHERE id=? AND user_id=?
                """,
                (song_id, user.id),
            ).fetchone()

        if not song:
            await update.message.reply_text(
                "❌ این آهنگ در آرشیو خصوصی تو پیدا نشد.",
                reply_markup=main_keyboard(user.id),
            )
            return

        file_id, title, category = song

        await update.message.reply_audio(
            audio=file_id,
            caption=(
                f"🎵 {title}\n"
                f"📁 {category_label(category)}"
            ),
            reply_markup=main_keyboard(user.id),
        )

        context.user_data.pop("state", None)

    except Exception:
        logger.exception("Could not send saved song")

        await update.message.reply_text(
            "❌ ارسال آهنگ با مشکل مواجه شد.",
            reply_markup=main_keyboard(user.id),
        )


# ---------------- رسانه‌های غیرمجاز برای آرشیو ----------------

async def unsupported_media(update, context):
    state = context.user_data.get("state")

    if state == "waiting_audio":
        await update.message.reply_text(
            "⚠️ برای افزودن به آرشیو، فقط فایل Audio ارسال کن.\n"
            "عکس و ویدیو ذخیره نمی‌شوند."
        )
        return

    await update.message.reply_text(
        "⚠️ این ربات برای آرشیو موسیقی طراحی شده است.\n"
        "عکس و ویدیو در آرشیو آهنگ‌ها ذخیره نمی‌شوند."
    )
    # ---------------- ساخت دسته‌بندی شخصی ----------------

async def start_custom_category(update, context):
    context.user_data["state"] = "waiting_category_name"

    await update.message.reply_text(
        "➕ نام دسته‌بندی جدید را بنویس:",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ لغو"]],
            resize_keyboard=True,
        ),
    )


async def save_custom_category(update, context, name):
    user_id = update.effective_user.id
    name = name.strip()

    if not name or len(name) > 40:
        await update.message.reply_text(
            "❌ نام دسته‌بندی باید بین ۱ تا ۴۰ کاراکتر باشد."
        )
        return

    if name in CATEGORIES.values():
        await update.message.reply_text(
            "این دسته‌بندی از قبل وجود دارد."
        )
        return

    add_custom_category(user_id, name)
    context.user_data.pop("state", None)

    await update.message.reply_text(
        f"✅ دسته‌بندی «{name}» ساخته شد.",
        reply_markup=main_keyboard(user_id),
    )


# ---------------- ارتباط با مدیر ----------------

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


# ---------------- پنل مدیریت ----------------

async def show_admin_panel(update, context):
    user_id = update.effective_user.id

    if not is_admin(user_id):
        await update.message.reply_text("⛔ دسترسی غیرمجاز.")
        return

    context.user_data.pop("state", None)

    await update.message.reply_text(
        "⚙️ پنل مدیریت A Music A\n\n"
        "یکی از گزینه‌های زیر را انتخاب کن:",
        reply_markup=admin_keyboard(),
    )


async def admin_stats(update, context):
    if not is_admin(update.effective_user.id):
        return

    with db() as con:
        users = con.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        songs = con.execute(
            "SELECT COUNT(*) FROM songs"
        ).fetchone()[0]

    await update.message.reply_text(
        "📊 آمار ربات\n\n"
        f"👥 تعداد کاربران: {users}\n"
        f"🎵 تعداد آهنگ‌های ذخیره‌شده: {songs}",
        reply_markup=admin_keyboard(),
    )


async def start_set_ad(update, context):
    if not is_admin(update.effective_user.id):
        return

    context.user_data["state"] = "set_ad"

    await update.message.reply_text(
        "📣 متن تبلیغ جدید را ارسال کن.\n"
        "برای لغو، دکمه لغو را بزن.",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ لغو"]],
            resize_keyboard=True,
        ),
    )


async def delete_ad(update, context):
    if not is_admin(update.effective_user.id):
        return

    set_ad("")

    await update.message.reply_text(
        "✅ تبلیغ حذف شد.",
        reply_markup=admin_keyboard(),
    )


async def start_broadcast(update, context):
    if not is_admin(update.effective_user.id):
        return

    context.user_data["state"] = "broadcast"

    await update.message.reply_text(
        "📨 متن پیام همگانی را ارسال کن.\n"
        "این پیام برای تمام کاربران ثبت‌شده فرستاده می‌شود.",
        reply_markup=ReplyKeyboardMarkup(
            [["❌ لغو"]],
            resize_keyboard=True,
        ),
    )


async def process_admin_text(update, context):
    user = update.effective_user
    state = context.user_data.get("state")
    message = update.message.text

    if not is_admin(user.id):
        context.user_data.pop("state", None)
        return False

    if state == "set_ad":
        set_ad(message)
        context.user_data.pop("state", None)

        await update.message.reply_text(
            "✅ تبلیغ جدید ذخیره شد.",
            reply_markup=admin_keyboard(),
        )
        return True

    if state == "broadcast":
        context.user_data.pop("state", None)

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

        await update.message.reply_text(
            "📨 ارسال همگانی تمام شد.\n\n"
            f"✅ ارسال موفق: {sent}\n"
            f"❌ ارسال ناموفق: {failed}",
            reply_markup=admin_keyboard(),
        )
        return True

    return False


# ---------------- لغو عملیات ----------------

async def cancel_operation(update, context):
    user_id = update.effective_user.id

    context.user_data.pop("state", None)
    context.user_data.pop("pending_song", None)
    context.user_data.pop("song_button_map", None)

    await update.message.reply_text(
        "عملیات لغو شد.",
        reply_markup=main_keyboard(user_id),
    )


# ---------------- شروع ربات ----------------

async def start(update, context):
    user = update.effective_user

    register_user(user)

    if not await gate(update, context):
        return

    context.user_data.pop("state", None)

    await update.message.reply_text(
        "🎵 به A Music A خوش آمدی!\n\n"
        "اینجا می‌توانی آهنگ‌هایت را ذخیره کنی، "
        "در آرشیو خصوصی خودت جست‌وجو کنی و "
        "آهنگ‌ها را دسته‌بندی کنی.\n\n"
        "از منوی پایین استفاده کن.",
        reply_markup=main_keyboard(user.id),
    )

    await send_ad(user.id, context)


# ---------------- مدیریت پیام‌های متنی ----------------

async def text_messages(update, context):
    user = update.effective_user
    message = update.message.text
    user_id = user.id

    register_user(user)

    if message == "❌ لغو":
        await cancel_operation(update, context)
        return

    if message == "⬅️ منوی اصلی":
        context.user_data.pop("state", None)

        await update.message.reply_text(
            "منوی اصلی:",
            reply_markup=main_keyboard(user_id),
        )
        return

    if message == "✅ عضو شدم؛ بررسی کن":
        if await joined_channel(context, user_id):
            await update.message.reply_text(
                "✅ عضویت تأیید شد. خوش آمدی!",
                reply_markup=main_keyboard(user_id),
            )
        else:
            await gate(update, context)
        return

    if not await gate(update, context):
        return

    state = context.user_data.get("state")

    # عملیات‌های در حال انجام

    if state == "choose_save_category":
        categories = list(CATEGORIES.values())
        categories.extend(get_custom_categories(user_id))

        if message in categories:
            await save_song(
                update,
                context,
                category_value_from_label(message),
            )
        else:
            await update.message.reply_text(
                "لطفاً یکی از دسته‌بندی‌های نمایش‌داده‌شده را انتخاب کن.",
                reply_markup=category_keyboard(user_id),
            )
        return

    if state == "waiting_search":
        await search_songs(update, context, message)
        return

    if state == "waiting_category_name":
        await save_custom_category(update, context, message)
        return

    if state == "view_categories":
        categories = list(CATEGORIES.values())
        categories.extend(get_custom_categories(user_id))

        if message in categories:
            await show_category_songs(update, context, message)
        elif message == "➕ ساخت دسته‌بندی":
            await start_custom_category(update, context)
        else:
            await update.message.reply_text(
                "لطفاً یک دسته‌بندی انتخاب کن.",
            )
        return

    if state == "choose_saved_song":
        if message in context.user_data.get("song_button_map", {}):
            await send_saved_song(update, context)
        return
if state == "waiting_contact_method":

    if message == "📞 ارتباط مستقیم با مدیر":
        context.user_data["state"] = "confirm_admin_id"

        await update.message.reply_text(
            "📞 آیا می‌خواهی آیدی تلگرام مدیر برایت ارسال شود؟",
            reply_markup=ReplyKeyboardMarkup(
                [
                    ["✅ بله، آیدی مدیر را بفرست"],
                    ["❌ خیر، منصرف شدم"],
                ],
                resize_keyboard=True,
            ),
        )
        return

    elif message == "💬 ارسال پیام در ربات":
        context.user_data["state"] = "waiting_admin_message"

        await update.message.reply_text(
            "💬 پیام خودت را بنویس تا برای مدیر ارسال کنم.",
            reply_markup=ReplyKeyboardMarkup(
                [["❌ لغو"]],
                resize_keyboard=True,
            ),
        )
        return


if state == "confirm_admin_id":

    if message == "✅ بله، آیدی مدیر را بفرست":
        context.user_data.pop("state", None)

        await update.message.reply_text(
            "✅ آیدی تلگرام مدیر:\n\n"
            "@Amirabbas0919",
            reply_markup=main_keyboard(user_id),
        )
        return

    elif message == "❌ خیر، منصرف شدم":
        context.user_data.pop("state", None)

        await update.message.reply_text(
            "عملیات لغو شد.",
            reply_markup=main_keyboard(user_id),
        )
        return
    if state == "waiting_admin_message":
        await forward_to_admin(update, context)
        return

    if state in ("set_ad", "broadcast"):
        await process_admin_text(update, context)
        return

    if state == "waiting_audio":
        await update.message.reply_text(
            "🎵 منتظر فایل Audio هستم. لطفاً آهنگ را به‌صورت صوتی ارسال کن."
        )
        return

    # منوی اصلی

    if message == "🎵 افزودن آهنگ":
        await start_add_song(update, context)

    elif message == "🎧 آرشیو من":
        await show_my_songs(update, context)

    elif message == "🆕 آهنگ‌های جدید":
        await show_new_songs(update, context)

    elif message == "🔎 جست‌وجوی آهنگ":
        await start_search(update, context)

    elif message == "📚 دسته‌بندی آهنگ‌ها":
        await show_categories(update, context)

    elif message == "➕ ساخت دسته‌بندی":
        await start_custom_category(update, context)

    elif message == "👤 ارتباط با مدیر":
        await contact_admin(update, context)

    elif message == "⚙️ پنل مدیریت":
        await show_admin_panel(update, context)

    elif message == "📊 آمار ربات":
        await admin_stats(update, context)

    elif message == "📣 تنظیم تبلیغ":
        await start_set_ad(update, context)

    elif message == "🗑 حذف تبلیغ":
        await delete_ad(update, context)

    elif message == "📨 پیام همگانی":
        await start_broadcast(update, context)

    else:
        await update.message.reply_text(
            "لطفاً از دکمه‌های منوی پایین استفاده کن.",
            reply_markup=main_keyboard(user_id),
        )


# ---------------- اجرای برنامه ----------------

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
        MessageHandler(
            filters.AUDIO,
            receive_audio,
        )
    )

    app.add_handler(
        MessageHandler(
            filters.PHOTO | filters.VIDEO | filters.Document.ALL,
            unsupported_media,
        )
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            text_messages,
        )
    )

    logger.info("A Music A is running...")

    app.run_polling(
        drop_pending_updates=True,
    )


if __name__ == "__main__":
    main()
