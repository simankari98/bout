# -*- coding: utf-8 -*-
"""
🦁 ربات رسمی Animal Rush — با API رسمی روبیکا (botapi.rubika.ir) بدون کتابخانه
تنظیمات از متغیرهای محیطی (Railway Variables) خوانده می‌شوند.
"""

import json
import os
import re
import threading
import time

import requests

# ================= ⚙️ تنظیمات =================
BOT_TOKEN = os.environ["BOT_TOKEN"]
DB_FILE = os.environ.get("DB_FILE", "animal_rush_db.json")
GAME_LINK = os.environ.get("GAME_LINK", "https://your-game-link")
API_URL = f"https://botapi.rubika.ir/v3/{BOT_TOKEN}"

CARD_NUMBER = "6063731288471262"
CARD_OWNER = "واسع میکائیلی"
LICENSE_PRICE = 75000  # تومان
COIN_PACKAGES = {  # نام دکمه: (تعداد سکه، قیمت به تومان) — هر ۱ سکه = ۱ تومان
    "🪙 ۱۰ هزار سکه": (10000, 10000),
    "💰 ۱۰۰ هزار سکه": (100000, 100000),
    "💎 ۵۰۰ هزار سکه": (500000, 500000),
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
        return {}


DB = load_db()
DB.setdefault("users", {})
DB.setdefault("admin", None)
DB.setdefault("offset", None)


def save():
    with _lock:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(DB, f, ensure_ascii=False, indent=2)


def user(chat_id):
    return DB["users"].setdefault(chat_id, {
        "game_id": None, "state": "idle",
        "license": False, "coins": 0, "order": None,
    })


def admin_id():
    return DB.get("admin")


# ================= 🌐 ارتباط با API رسمی روبیکا =================
session = requests.Session()


def api(method, data=None, timeout=60):
    """فراخوانی متد API رسمی: POST به botapi.rubika.ir/v3/<token>/<method> با بدنه JSON."""
    for attempt in range(1, 4):
        try:
            r = session.post(f"{API_URL}/{method}", json=data or {}, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            print(f"[{method}] تلاش {attempt} ناموفق: {e}", flush=True)
            time.sleep(2)
    return {}


def clean(text):
    # متن‌ها بدون مارک‌داون ارسال می‌شوند
    return text.replace("*", "").replace("`", "")


def send(chat_id, text, kb=None):
    payload = {"chat_id": str(chat_id), "text": clean(text), "disable_notification": False}
    if kb:
        payload["chat_keypad"] = kb
        payload["chat_keypad_type"] = "New"
    return api("sendMessage", payload)


def notify_admin(text):
    if admin_id():
        send(admin_id(), text)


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
    ["🔑 خرید مجوز", "🪙 خرید سکه"],
    ["👤 حساب من", "🐞 گزارش باگ"],
    ["💡 پیشنهاد", "📢 انتقاد"],
    ["🎧 پشتیبانی", "🚪 خروج از شناسه"],
])
BACK_KB = keypad([[BACK]])
COIN_KB = keypad([[name] for name in COIN_PACKAGES] + [[BACK]])


def to_fa(n):
    return str(n).translate(FA_DIGITS)


def clean_digits(text):
    return text.translate(EN_DIGITS).strip()


def has_file(msg):
    return any(k in msg for k in ("file_inline", "file")) or \
        any(isinstance(v, dict) and "file_id" in v for v in msg.values())


def forward_receipt_to_admin(chat, message_id, caption):
    notify_admin(caption)
    if admin_id() and message_id:
        res = api("forwardMessage", {
            "from_chat_id": str(chat),
            "message_id": str(message_id),
            "to_chat_id": str(admin_id()),
            "disable_notification": False,
        })
        if not res or res.get("status") != "OK":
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
BAD_ID = "❌ شناسه نامعتبر است. شناسه‌ی بازی را (حروف انگلیسی، عدد، _ یا -) دقیق وارد کنید."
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


ADMIN_HELP = (
    "🛠 *پنل ادمین*\n"
    "/ok <chat_id>  ← تأیید آخرین سفارش\n"
    "/no <chat_id>  ← رد سفارش\n"
    "/reply <chat_id> <متن>  ← پاسخ به بازخورد"
)


# ================= 🤖 پردازش پیام‌ها =================
def handle_message(chat, text, msg):
    message_id = msg.get("message_id")

    # اولین کسی که ربات را اجرا کند، ادمین می‌شود؛ بقیه کاربر عادی هستند.
    if admin_id() is None:
        DB["admin"] = chat
        save()
        return send(chat, "👑 شما *ادمین* ربات شدید.\n" + ADMIN_HELP, MAIN_MENU)

    if chat == admin_id():
        return handle_admin(text)

    u = user(chat)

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
        if not re.fullmatch(r"[A-Za-z0-9_\-]{3,40}", gid):
            return send(chat, BAD_ID)
        u["game_id"], u["state"] = gid, "idle"
        save()
        notify_admin(f"🟢 ورود کاربر\n👤 چت: {chat}\n🎮 شناسه بازی: {gid}")
        return send(chat, "✅ ورود موفق! خوش آمدید 🎉", MAIN_MENU)

    if not u["game_id"]:
        return send(chat, "⛔ ابتدا با /start شناسه‌ی بازی خود را وارد کنید.")

    if text == "🚪 خروج از شناسه":
        notify_admin(f"🔴 خروج کاربر\n👤 چت: {chat}\n🎮 شناسه بازی: {u['game_id']}")
        u.update(game_id=None, state="await_id")
        save()
        return send(chat, "👋 از شناسه خارج شدید.\nبرای ورود دوباره، شناسه‌ی بازی را ارسال کنید.")

    if text == BACK:
        u["state"] = "idle"
        save()
        return send(chat, MENU_TEXT, MAIN_MENU)

    if u["state"] == "await_receipt":
        if not has_file(msg):
            return send(chat, "📸 لطفاً *عکس رسید* را ارسال کنید.", BACK_KB)
        order = u["order"]
        forward_receipt_to_admin(
            chat, message_id,
            f"🧾 رسید جدید\n👤 چت کاربر: {chat}\n🎮 شناسه بازی: {u['game_id']}\n"
            f"📦 نوع: {order['title']}\n💰 مبلغ: {to_fa(order['price'])} تومان\n\n"
            f"تأیید: /ok {chat}\nرد: /no {chat}",
        )
        u["state"] = "idle"
        save()
        return send(chat, "✅ رسید دریافت شد.\nپس از تأیید ادمین، نتیجه برایتان ارسال می‌شود 🙏", MAIN_MENU)

    if u["state"].startswith("feedback:"):
        kind = u["state"].split(":", 1)[1]
        if not text:
            return send(chat, "✍️ لطفاً متن خود را به صورت نوشتاری ارسال کنید.", BACK_KB)
        notify_admin(
            f"📬 {FEEDBACK[kind]}\n👤 چت: {chat}\n🎮 شناسه بازی: {u['game_id']}\n"
            "━━━━━━━━━━━━━━━━\n"
            f"{text}\n━━━━━━━━━━━━━━━━\n"
            f"پاسخ: /reply {chat} متن پاسخ"
        )
        u["state"] = "idle"
        save()
        return send(chat, "🙏 ممنون! پیام شما ثبت شد.", MAIN_MENU)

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


def handle_admin(text):
    parts = text.split(maxsplit=2)
    if not parts:
        return send(admin_id(), ADMIN_HELP)
    cmd = parts[0]

    if cmd == "/ok" and len(parts) >= 2:
        target = parts[1]
        u = DB["users"].get(target)
        if not u or not u.get("order"):
            return notify_admin("⚠️ سفارش در انتظاری برای این کاربر نیست.")
        order = u["order"]
        if order["type"] == "license":
            u["license"] = True
            msg = "🎉 مجوز شما فعال شد!\nاز بازی لذت ببرید 🦁"
        else:
            u["coins"] += order["value"]
            msg = f"🪙 {to_fa(order['value'])} سکه به حساب شما اضافه شد! 🎁"
        u["order"] = None
        save()
        send(target, msg, MAIN_MENU)
        return notify_admin(f"✅ سفارش {order['title']} برای {target} تأیید شد.")

    if cmd == "/no" and len(parts) >= 2:
        target = parts[1]
        u = DB["users"].get(target)
        if u:
            u["order"] = None
            save()
        send(target, "❌ رسید شما تأیید نشد. در صورت اشتباه، با پشتیبانی تماس بگیرید.", MAIN_MENU)
        return notify_admin(f"🚫 سفارش {target} رد شد.")

    if cmd == "/reply" and len(parts) == 3:
        send(parts[1], f"📩 پاسخ پشتیبانی:\n{parts[2]}", MAIN_MENU)
        return notify_admin("✅ پاسخ ارسال شد.")

    send(admin_id(), ADMIN_HELP)


def handle_update(upd):
    if upd.get("type") != "NewMessage":
        return
    msg = upd.get("new_message") or {}
    chat = str(upd.get("chat_id") or msg.get("sender_id") or "")
    if not chat:
        return
    text = (msg.get("text") or "").strip()
    handle_message(chat, text, msg)


# ================= 🔁 حلقه دریافت پیام‌ها (getUpdates) =================
def poll():
    print("ربات شروع به کار کرد ✅", flush=True)
    print("getMe:", api("getMe"), flush=True)
    if DB.get("offset") is None:
        # پیام‌های قدیمیِ صف‌شده نادیده گرفته می‌شوند تا ادمین/کاربر اشتباهی ثبت نشود
        d = (api("getUpdates", {"limit": 100}, timeout=70).get("data") or {})
        if d.get("next_offset_id"):
            DB["offset"] = d["next_offset_id"]
            save()
    while True:
        data = {"limit": 100}
        if DB.get("offset"):
            data["offset_id"] = DB["offset"]
        res = api("getUpdates", data, timeout=70)
        d = res.get("data") or {}
        for upd in d.get("updates", []):
            try:
                handle_update(upd)
            except Exception as e:
                print(f"خطا در پردازش پیام: {e}", flush=True)
        if d.get("next_offset_id"):
            DB["offset"] = d["next_offset_id"]
            save()
        time.sleep(1)


if __name__ == "__main__":
    poll()
