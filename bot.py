# -*- coding: utf-8 -*-
"""
🦁 ربات رسمی Animal Rush — با کتابخانه rubka
تنظیمات از متغیرهای محیطی (Railway Variables) خوانده می‌شوند.
"""

import json
import os
import re
import threading

import rubka

# ================= ⚙️ تنظیمات (از Variables) =================
BOT_TOKEN = os.environ["BOT_TOKEN"]
# ادمین: اولین کاربری که ربات را اجرا (/start) کند، ادمین می‌شود و در دیتابیس ذخیره می‌شود.
DB_FILE = os.environ.get("DB_FILE", "animal_rush_db.json")
GAME_LINK = os.environ.get("GAME_LINK", "https://your-game-link")
CARD_NUMBER = "6063731288471262"
CARD_OWNER = "واسع میکائیلی"
LICENSE_PRICE = 75  # تومان
COIN_PACKAGES = {  # نام دکمه: (تعداد سکه، قیمت به تومان)
    "🪙 ۱۰۰ سکه": (100, 20),  # قیمت‌ها نمونه‌اند؛ عوضشان کنید
    "💰 ۵۰۰ سکه": (500, 90),
    "💎 ۱۰۰۰ سکه": (1000, 170),
}
FEEDBACK = {
    "bug": "🐞 گزارش باگ",
    "suggest": "💡 پیشنهاد",
    "critic": "📢 انتقاد",
    "support": "🎧 پشتیبانی",
}

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
EN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
BACK = "🔙 بازگشت به منو"

# ================= 🗄 ذخیره‌سازی =================
_lock = threading.Lock()


def load_db():
    try:
        with open(DB_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"users": {}, "admin": None}


DB = load_db()
DB.setdefault("users", {})
DB.setdefault("admin", None)


def admin_id():
    return DB.get("admin")


def save():
    with _lock:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(DB, f, ensure_ascii=False, indent=2)


def user(chat_id):
    return DB["users"].setdefault(chat_id, {
        "game_id": None, "state": "idle",
        "license": False, "coins": 0, "order": None,
    })


# ================= ⌨️ کیبورد و ارسال =================
def keypad(rows):
    return {
        "rows": [
            {"buttons": [
                {"id": f"{r}_{c}", "type": "Simple", "button_text": text}
                for c, text in enumerate(row)
            ]}
            for r, row in enumerate(rows)
        ],
        "resize_keyboard": True,
    }


MAIN_MENU = keypad([
    ["🎮 شروع بازی", "🔑 خرید مجوز"],
    ["🪙 خرید سکه", "👤 حساب من"],
    ["🐞 گزارش باگ", "💡 پیشنهاد"],
    ["📢 انتقاد", "🎧 پشتیبانی"],
    ["🚪 خروج از شناسه"],
])
BACK_KB = keypad([[BACK]])
COIN_KB = keypad([[name] for name in COIN_PACKAGES] + [[BACK]])

bot = rubka.Robot(BOT_TOKEN, timeout=60, retries=5, retry_delay=3)


def send(chat_id, text, kb=None):
    bot.send_message(chat_id, text, chat_keypad=kb)


def notify_admin(text):
    if admin_id():
        send(admin_id(), text)


def to_fa(n):
    return str(n).translate(FA_DIGITS)


def clean_digits(text):
    return text.translate(EN_DIGITS).strip()


def has_file(message):
    return bool(getattr(message, "file", None)) or \
        getattr(message, "type", "") in ("Image", "File", "Video")


def forward_receipt_to_admin(message, caption):
    notify_admin(caption)
    try:
        message.forward(admin_id())  # عکس رسید برای ادمین
    except Exception:
        notify_admin("⚠️ ارسال خودکار عکس رسید ناموفق بود؛ با کاربر هماهنگ کنید.")


# ================= 🧾 متن‌ها =================
WELCOME = (
    "━━━━━━━━━━━━━━━━\n"
    "🦁 به ربات رسمی Animal Rush خوش آمدید! 🐘\n"
    "━━━━━━━━━━━━━━━━\n"
    "🏃 بدو، بپر، از موانع رد شو و رکورد بزن!\n\n"
    "🔐 برای ورود، لطفاً *شناسه بازی* خود را ارسال کنید."
)
MENU_TEXT = "🎛 *منوی اصلی*\nیکی از گزینه‌های زیر را انتخاب کنید 👇"
BAD_ID = "❌ شناسه نامعتبر است. فقط عدد وارد کنید (۴ تا ۲۰ رقم)."
FEEDBACK_PROMPT = {
    "bug": "🐞 *گزارش باگ*\nمشکل را با جزئیات بنویسید تا تیم فنی بررسی کند.",
    "suggest": "💡 *پیشنهاد*\nایده‌ی خود را برای بهتر شدن بازی بنویسید.",
    "critic": "📢 *انتقاد*\nنظر صادقانه‌ی خود را بنویسید؛ همه‌ی پیام‌ها خوانده می‌شوند.",
    "support": "🎧 *پشتیبانی*\nسوال یا مشکل حساب خود را بنویسید تا پاسخ داده شود.",
}


def payment_text(title, price):
    return (
        f"💳 *پرداخت {title}*\n"
        "━━━━━━━━━━━━━━━━\n"
        f"💰 مبلغ: {to_fa(price)} تومان\n"
        f"🏦 شماره کارت: {to_fa(CARD_NUMBER)}\n"
        f"👤 به نام: {CARD_OWNER}\n"
        "━━━━━━━━━━━━━━━━\n"
        "📸 پس از واریز، *عکس رسید* را همینجا ارسال کنید."
    )


def account_text(u):
    lic = "✅ فعال" if u["license"] else "❌ غیرفعال"
    return (
        "👤 *حساب شما*\n"
        "━━━━━━━━━━━━━━━━\n"
        f"🎮 شناسه بازی: {u['game_id']}\n"
        f"🔑 مجوز: {lic}\n"
        f"🪙 سکه: {to_fa(u['coins'])}"
    )


# ================= 🤖 پیام‌های کاربران =================
@bot.on_message()
def on_message(_, message):
    chat = str(message.chat_id)
    text = (getattr(message, "text", None) or "").strip()

    # اولین کسی که ربات را اجرا کند، ادمین می‌شود؛ بقیه فقط کاربر عادی هستند.
    if admin_id() is None:
        DB["admin"] = chat
        save()
        return send(chat, "👑 شما *ادمین* ربات شدید.\n" + ADMIN_HELP, MAIN_MENU)

    if chat == admin_id():
        return handle_admin(text)

    u = user(chat)

    # --- ورود / شروع ---
    if text in ("/start", "start"):
        if not u["game_id"]:
            u["state"] = "await_id"
            save()
            return send(chat, WELCOME)
        u["state"] = "idle"
        save()
        return send(chat, MENU_TEXT, MAIN_MENU)

    if u["state"] == "await_id":
        gid = clean_digits(text)
        if not re.fullmatch(r"\d{4,20}", gid):
            return send(chat, BAD_ID)
        u["game_id"], u["state"] = gid, "idle"
        save()
        notify_admin(f"🟢 *ورود کاربر*\n👤 چت: `{chat}`\n🎮 شناسه بازی: {gid}")
        return send(chat, "✅ ورود موفق! خوش آمدید 🎉", MAIN_MENU)

    if not u["game_id"]:
        return send(chat, "⛔ ابتدا با /start شناسه‌ی بازی خود را وارد کنید.")

    # --- خروج از شناسه ---
    if text == "🚪 خروج از شناسه":
        notify_admin(f"🔴 *خروج کاربر*\n👤 چت: `{chat}`\n🎮 شناسه بازی: {u['game_id']}")
        u.update(game_id=None, state="await_id")
        save()
        return send(chat, "👋 از شناسه خارج شدید.\nبرای ورود دوباره، شناسه‌ی بازی را ارسال کنید.")

    if text == BACK:
        u["state"] = "idle"
        save()
        return send(chat, MENU_TEXT, MAIN_MENU)

    # --- منتظر رسید ---
    if u["state"] == "await_receipt":
        if not has_file(message):
            return send(chat, "📸 لطفاً *عکس رسید* را ارسال کنید.", BACK_KB)
        order = u["order"]
        forward_receipt_to_admin(
            message,
            f"🧾 *رسید جدید*\n👤 چت کاربر: `{chat}`\n🎮 شناسه بازی: {u['game_id']}\n"
            f"📦 نوع: {order['title']}\n💰 مبلغ: {to_fa(order['price'])} تومان\n\n"
            f"تأیید: /ok {chat}\nرد: /no {chat}",
        )
        u["state"] = "idle"
        save()
        return send(chat, "✅ رسید دریافت شد.\nپس از تأیید ادمین، نتیجه برایتان ارسال می‌شود 🙏", MAIN_MENU)

    # --- منتظر پیام بازخورد ---
    if u["state"].startswith("feedback:"):
        kind = u["state"].split(":", 1)[1]
        if not text:
            return send(chat, "✍️ لطفاً متن خود را به صورت نوشتاری ارسال کنید.", BACK_KB)
        notify_admin(
            f"📬 *{FEEDBACK[kind]}*\n👤 چت: `{chat}`\n🎮 شناسه بازی: {u['game_id']}\n"
            "━━━━━━━━━━━━━━━━\n"
            f"{text}\n━━━━━━━━━━━━━━━━\n"
            f"پاسخ: /reply {chat} متن پاسخ"
        )
        u["state"] = "idle"
        save()
        return send(chat, "🙏 ممنون! پیام شما ثبت شد.", MAIN_MENU)

    # --- منوی اصلی ---
    if text == "🎮 شروع بازی":
        return send(chat, f"🎮 بازی را از این لینک شروع کنید:\n{GAME_LINK}", MAIN_MENU)

    if text == "🔑 خرید مجوز":
        if u["license"]:
            return send(chat, "🔑 مجوز شما از قبل فعال است ✅", MAIN_MENU)
        u["order"] = {"type": "license", "title": "مجوز", "price": LICENSE_PRICE, "value": 0}
        u["state"] = "await_receipt"
        save()
        return send(chat, payment_text("مجوز", LICENSE_PRICE), BACK_KB)

    if text == "🪙 خرید سکه":
        return send(chat, "🪙 *فروشگاه سکه*\nیک بسته را انتخاب کنید 👇", COIN_KB)

    if text in COIN_PACKAGES:
        coins, price = COIN_PACKAGES[text]
        u["order"] = {"type": "coin", "title": f"{to_fa(coins)} سکه", "price": price, "value": coins}
        u["state"] = "await_receipt"
        save()
        return send(chat, payment_text(f"{to_fa(coins)} سکه", price), BACK_KB)

    if text == "👤 حساب من":
        return send(chat, account_text(u), MAIN_MENU)

    for kind, title in FEEDBACK.items():
        if text == title:
            u["state"] = f"feedback:{kind}"
            save()
            return send(chat, FEEDBACK_PROMPT[kind], BACK_KB)

    return send(chat, MENU_TEXT, MAIN_MENU)


# ================= 🛠 دستورات ادمین =================
ADMIN_HELP = (
    "🛠 *پنل ادمین*\n"
    "/ok <chat_id>  ← تأیید آخرین سفارش\n"
    "/no <chat_id>  ← رد سفارش\n"
    "/reply <chat_id> <متن>  ← پاسخ به بازخورد"
)


def handle_admin(text):
    parts = text.split(maxsplit=2)
    if not parts:
        return notify_admin(ADMIN_HELP)
    cmd = parts[0]

    if cmd == "/ok" and len(parts) >= 2:
        target = parts[1]
        u = DB["users"].get(target)
        if not u or not u.get("order"):
            return notify_admin("⚠️ سفارش در انتظاری برای این کاربر نیست.")
        order = u["order"]
        if order["type"] == "license":
            u["license"] = True
            msg = "🎉 *مجوز شما فعال شد!*\nاز بازی لذت ببرید 🦁"
        else:
            u["coins"] += order["value"]
            msg = f"🪙 *{to_fa(order['value'])} سکه* به حساب شما اضافه شد! 🎁"
        u["order"] = None
        save()
        send(target, msg, MAIN_MENU)
        return notify_admin(f"✅ سفارش {order['title']} برای `{target}` تأیید شد.")

    if cmd == "/no" and len(parts) >= 2:
        target = parts[1]
        u = DB["users"].get(target)
        if u:
            u["order"] = None
            save()
        send(target, "❌ رسید شما تأیید نشد. در صورت اشتباه، با پشتیبانی تماس بگیرید.", MAIN_MENU)
        return notify_admin(f"🚫 سفارش `{target}` رد شد.")

    if cmd == "/reply" and len(parts) == 3:
        send(parts[1], f"📩 *پاسخ پشتیبانی:*\n{parts[2]}", MAIN_MENU)
        return notify_admin("✅ پاسخ ارسال شد.")

    notify_admin(ADMIN_HELP)


if __name__ == "__main__":
    bot.run()
