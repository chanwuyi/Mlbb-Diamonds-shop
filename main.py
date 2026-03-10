import asyncio
import logging
import os
import sqlite3
import uuid
from datetime import datetime
from typing import Optional

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update,
)
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

# =========================
# CONFIG
# =========================
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "")  # Telegram numeric chat id
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin_username")
SHOP_NAME = os.getenv("SHOP_NAME", "APEX BOT SERVICE")
SUPPORT_PHONE = os.getenv("SUPPORT_PHONE", "09-XXX-XXX-XXX")
SUPPORT_EMAIL = os.getenv("SUPPORT_EMAIL", "example@gmail.com")
DELETE_DELAY = int(os.getenv("DELETE_DELAY", "45"))  # seconds
DB_PATH = os.getenv("DB_PATH", "orders.db")

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN is missing. Please set BOT_TOKEN environment variable.")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Conversation states
ORDER_NAME, ORDER_AMOUNT, ORDER_PLAYER_ID, ORDER_PHONE, ORDER_CONFIRM = range(5)


# =========================
# DATABASE
# =========================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT UNIQUE NOT NULL,
            user_id INTEGER NOT NULL,
            username TEXT,
            full_name TEXT,
            product_name TEXT NOT NULL,
            amount TEXT NOT NULL,
            player_id TEXT NOT NULL,
            phone TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING',
            created_at TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()


def create_order(
    user_id: int,
    username: str,
    full_name: str,
    product_name: str,
    amount: str,
    player_id: str,
    phone: str,
) -> str:
    order_id = f"APX-{datetime.now().strftime('%Y%m%d')}-{str(uuid.uuid4())[:8].upper()}"
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO orders (
            order_id, user_id, username, full_name,
            product_name, amount, player_id, phone, status, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
    """, (
        order_id,
        user_id,
        username,
        full_name,
        product_name,
        amount,
        player_id,
        phone,
        created_at
    ))
    conn.commit()
    conn.close()
    return order_id


def get_user_orders(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT order_id, product_name, amount, status, created_at
        FROM orders
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 10
    """, (user_id,))
    rows = cur.fetchall()
    conn.close()
    return rows


# =========================
# UTILITIES
# =========================
def main_menu_keyboard():
    keyboard = [
        [InlineKeyboardButton("🛍 Order Now", callback_data="menu_order")],
        [InlineKeyboardButton("📦 My Orders", callback_data="menu_my_orders")],
        [InlineKeyboardButton("ℹ️ About Us", callback_data="menu_about")],
        [InlineKeyboardButton("📞 Contact & Support", callback_data="menu_contact")],
    ]
    return InlineKeyboardMarkup(keyboard)


def confirm_keyboard():
    keyboard = [
        [
            InlineKeyboardButton("✅ Confirm", callback_data="confirm_order"),
            InlineKeyboardButton("❌ Cancel", callback_data="cancel_order"),
        ]
    ]
    return InlineKeyboardMarkup(keyboard)


def back_menu_keyboard():
    keyboard = [[InlineKeyboardButton("🏠 Main Menu", callback_data="back_main")]]
    return InlineKeyboardMarkup(keyboard)


async def auto_delete_message(bot, chat_id: int, message_id: int, delay: int = DELETE_DELAY):
    await asyncio.sleep(delay)
    try:
        await bot.delete_message(chat_id=chat_id, message_id=message_id)
    except Exception as e:
        logger.warning("Failed to auto delete message: %s", e)


async def send_and_auto_delete(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str):
    msg = await update.effective_chat.send_message(text=text, parse_mode=ParseMode.MARKDOWN)
    context.application.create_task(
        auto_delete_message(context.bot, msg.chat_id, msg.message_id)
    )


def format_about_text() -> str:
    return f"""
🏢 *ကျွန်တော်တို့အကြောင်း*

*{SHOP_NAME}* သည် MLBB Diamonds ဝန်ဆောင်မှုကို လျင်မြန်စိတ်ချရစွာ ပေးနေသော service ဖြစ်ပါတယ်။

✔️ လုပ်ငန်းစတင်သည့်ခုနှစ် - 2024
✔️ ဝန်ဆောင်မှုပေးချိန် - 24/7
✔️ ဝန်ဆောင်မှုအမျိုးအစား - MLBB Diamonds Top Up
✔️ Order စနစ် - Telegram Bot ဖြင့် အလိုအလျောက်လက်ခံခြင်း
""".strip()


def format_contact_text() -> str:
    return f"""
📞 *ဆက်သွယ်ရန်*

📱 ဖုန်း - {SUPPORT_PHONE}
📧 Email - {SUPPORT_EMAIL}
👤 Admin - @{ADMIN_USERNAME}

အကူအညီလိုအပ်ပါက အပေါ်ပါ contact များမှ ဆက်သွယ်နိုင်ပါတယ်။
""".strip()


def welcome_text() -> str:
    return f"""
👋 မင်္ဂလာပါရှင့်/ခင်ဗျာ။

ဒီနေရာလေးကတော့ *{SHOP_NAME}* ရဲ့ တရားဝင် Telegram လိုင်းလေးပါ။
ကျွန်တော်တို့ဆီမှာ *MLBB Diamonds* ကို 24/7 မှာယူလို့ရအောင် စနစ်တကျ ပြင်ဆင်ထားပါတယ်။

အောက်က Menu လေးကနေ သင်လုပ်ချင်တာကို ရွေးချယ်လိုက်ပါ။
""".strip()


# =========================
# COMMAND HANDLERS
# =========================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        welcome_text(),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=main_menu_keyboard(),
    )


async def about_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        format_about_text(),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=back_menu_keyboard(),
    )


async def contact_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        format_contact_text(),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=back_menu_keyboard(),
    )


async def my_orders_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    rows = get_user_orders(user_id)

    if not rows:
        text = "📦 *သင့်မှာယူထားသော အော်ဒါမရှိသေးပါ။*"
    else:
        lines = ["📦 *My Orders*"]
        for row in rows:
            order_id, product_name, amount, status, created_at = row
            lines.append(
                f"\n• *{order_id}*\n"
                f"  Item: {product_name}\n"
                f"  Amount: {amount}\n"
                f"  Status: {status}\n"
                f"  Time: {created_at}"
            )
        text = "\n".join(lines)

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=back_menu_keyboard(),
    )


# =========================
# CALLBACK HANDLERS
# =========================
async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data

    if data == "back_main":
        await query.message.reply_text(
            "🏠 *Main Menu*",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=main_menu_keyboard(),
        )

    elif data == "menu_about":
        await query.message.reply_text(
            format_about_text(),
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=back_menu_keyboard(),
        )

    elif data == "menu_contact":
        await query.message.reply_text(
            format_contact_text(),
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=back_menu_keyboard(),
        )

    elif data == "menu_my_orders":
        user_id = query.from_user.id
        rows = get_user_orders(user_id)

        if not rows:
            text = "📦 *သင့်မှာယူထားသော အော်ဒါမရှိသေးပါ။*"
        else:
            lines = ["📦 *My Orders*"]
            for row in rows:
                order_id, product_name, amount, status, created_at = row
                lines.append(
                    f"\n• *{order_id}*\n"
                    f"  Item: {product_name}\n"
                    f"  Amount: {amount}\n"
                    f"  Status: {status}\n"
                    f"  Time: {created_at}"
                )
            text = "\n".join(lines)

        await query.message.reply_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=back_menu_keyboard(),
        )


# =========================
# ORDER FLOW
# =========================
async def order_start_from_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🛒 *ပစ္စည်းမှာယူခြင်း*\n\n"
        "ပထမအဆင့်အနေနဲ့ ပစ္စည်းအမည်ကို ရိုက်ပေးပါ။\n"
        "ဥပမာ - `Weekly Pass`, `86 Diamonds`, `172 Diamonds`, `Twilight Pass`",
        parse_mode=ParseMode.MARKDOWN,
    )
    return ORDER_NAME


async def order_start_from_button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    await query.message.reply_text(
        "🛒 *ပစ္စည်းမှာယူခြင်း*\n\n"
        "ပထမအဆင့်အနေနဲ့ ပစ္စည်းအမည်ကို ရိုက်ပေးပါ။\n"
        "ဥပမာ - `Weekly Pass`, `86 Diamonds`, `172 Diamonds`, `Twilight Pass`",
        parse_mode=ParseMode.MARKDOWN,
    )
    return ORDER_NAME


async def order_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["product_name"] = update.message.text.strip()

    await update.message.reply_text(
        "2️⃣ အရေအတွက် ရိုက်ပေးပါ။\n"
        "ဥပမာ - `1`, `2`, `5`"
    )
    return ORDER_AMOUNT


async def order_amount(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["amount"] = update.message.text.strip()

    await update.message.reply_text(
        "3️⃣ MLBB Player ID / Server ID ကို ရိုက်ပေးပါ။\n"
        "ဥပမာ - `123456789 (1234)`\n\n"
        "⚠️ ဒီအချက်အလက်ကို လုံခြုံရေးအတွက် အလိုအလျောက်ဖျက်ပေးပါမယ်။"
    )
    return ORDER_PLAYER_ID


async def order_player_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    context.user_data["player_id"] = text

    # Auto-delete sensitive user message
    context.application.create_task(
        auto_delete_message(context.bot, update.effective_chat.id, update.message.message_id)
    )

    warn = await update.message.reply_text(
        "4️⃣ ဆက်သွယ်ရန် ဖုန်းနံပါတ်ကို ရိုက်ပေးပါ။\n"
        "ဥပမာ - `09xxxxxxxxx`\n\n"
        "⚠️ ဒီ message ကိုလည်း အလိုအလျောက်ဖျက်ပေးပါမယ်။"
    )
    context.application.create_task(
        auto_delete_message(context.bot, warn.chat_id, warn.message_id)
    )

    return ORDER_PHONE


async def order_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    phone = update.message.text.strip()
    context.user_data["phone"] = phone

    # Auto-delete sensitive user message
    context.application.create_task(
        auto_delete_message(context.bot, update.effective_chat.id, update.message.message_id)
    )

    summary = (
        "📋 *Order Summary*\n\n"
        f"🛍 Item: {context.user_data['product_name']}\n"
        f"🔢 Quantity: {context.user_data['amount']}\n"
        f"🆔 Player ID: `{context.user_data['player_id']}`\n"
        f"📞 Phone: `{context.user_data['phone']}`\n\n"
        "အချက်အလက်မှန်ကန်ပါက Confirm နှိပ်ပါ။"
    )

    sent = await update.message.reply_text(
        summary,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=confirm_keyboard(),
    )

    # Summary contains sensitive data too, so auto-delete later
    context.application.create_task(
        auto_delete_message(context.bot, sent.chat_id, sent.message_id, delay=DELETE_DELAY)
    )

    return ORDER_CONFIRM


async def order_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "cancel_order":
        await query.message.reply_text("❌ အော်ဒါမှာယူမှုကို ပယ်ဖျက်လိုက်ပါပြီ။", reply_markup=main_menu_keyboard())
        context.user_data.clear()
        return ConversationHandler.END

    user = query.from_user
    product_name = context.user_data.get("product_name", "")
    amount = context.user_data.get("amount", "")
    player_id = context.user_data.get("player_id", "")
    phone = context.user_data.get("phone", "")

    order_id = create_order(
        user_id=user.id,
        username=user.username or "",
        full_name=user.full_name,
        product_name=product_name,
        amount=amount,
        player_id=player_id,
        phone=phone,
    )

    now_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    await query.message.reply_text(
        "✅ *အော်ဒါတင်ပြီးပါပြီ!*\n\n"
        "ကျေးဇူးတင်ပါတယ်။ သင့်အော်ဒါကို လက်ခံရရှိပါပြီ။\n"
        f"အော်ဒါနံပါတ်: *{order_id}*\n"
        f"အချိန်: `{now_text}`\n\n"
        "ကျွန်တော်တို့အဖွဲ့သားများ မကြာမီ ဆက်သွယ်ပါမည်။",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=main_menu_keyboard(),
    )

    # Notify admin
    admin_text = (
        "🆕 *New MLBB Order Received*\n\n"
        f"Order ID: *{order_id}*\n"
        f"User: {user.full_name}\n"
        f"Username: @{user.username if user.username else 'NoUsername'}\n"
        f"User ID: `{user.id}`\n\n"
        f"Item: {product_name}\n"
        f"Quantity: {amount}\n"
        f"Player ID: `{player_id}`\n"
        f"Phone: `{phone}`\n"
        f"Time: `{now_text}`"
    )

    if ADMIN_CHAT_ID:
        try:
            await context.bot.send_message(
                chat_id=int(ADMIN_CHAT_ID),
                text=admin_text,
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception as e:
            logger.error("Failed to send admin notification: %s", e)

    context.user_data.clear()
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "❌ လုပ်ဆောင်နေသော အော်ဒါကို ပယ်ဖျက်လိုက်ပါပြီ။",
        reply_markup=main_menu_keyboard(),
    )
    return ConversationHandler.END


# =========================
# FALLBACK AUTO REPLY
# =========================
async def auto_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "⏰ *အလိုအလျောက်ပြန်စက်ဖြစ်ပါသည်။*\n\n"
        "ကျွန်တော်တို့ရဲ့ Bot က 24/7 အလုပ်လုပ်နေပါတယ်။\n"
        "အော်ဒါတင်လိုပါက *Order Now* ကိုနှိပ်ပြီး ဆက်လုပ်နိုင်ပါတယ်။\n\n"
        "ကျေးဇူးတင်ပါတယ်။ 🙏"
    )
    await update.message.reply_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=main_menu_keyboard(),
    )


# =========================
# MAIN
# =========================
def main():
    init_db()

    app = Application.builder().token(BOT_TOKEN).build()

    order_conv = ConversationHandler(
        entry_points=[
            CommandHandler("order", order_start_from_command),
            CallbackQueryHandler(order_start_from_button, pattern="^menu_order$"),
        ],
        states={
            ORDER_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, order_name)],
            ORDER_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, order_amount)],
            ORDER_PLAYER_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, order_player_id)],
            ORDER_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, order_phone)],
            ORDER_CONFIRM: [
                CallbackQueryHandler(order_confirm, pattern="^(confirm_order|cancel_order)$")
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        per_chat=True,
        per_user=True,
        per_message=False,
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("about", about_command))
    app.add_handler(CommandHandler("contact", contact_command))
    app.add_handler(CommandHandler("my_orders", my_orders_command))
    app.add_handler(order_conv)

    app.add_handler(CallbackQueryHandler(menu_callback, pattern="^(menu_about|menu_contact|menu_my_orders|back_main)$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, auto_reply))

    logger.info("Bot is running...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
