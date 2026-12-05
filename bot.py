# -*- coding: utf-8 -*-
"""
🦁 ربات رسمی Animal Rush — با API رسمی روبیکا (botapi.rubika.ir)
پنل ادمین کامل با دکمه‌ها: تأیید رسید، پاسخ به بازخورد، ارسال همگانی، افزودن/حذف ادمین.
"""

import json
import os
import random
import re
import threading
import time

import requests

# ================= ⚙️ تنظیمات =================
BOT_TOKEN = os.environ["BOT_TOKEN"]
DB_FILE = os.environ.get("DB_FILE", "animal_rush_db.json")
ADMIN_SECRET = os.environ.get("ADMIN_SECRET", "")  # رمز فعال‌سازی ادمین با دستور /admin <رمز>
GAME_SERVER_URL = os.environ.get("GAME_SERVER_URL", "")  # مثلاً https://ipoo.merikogames.ir
BOT_EMAIL_KEY = os.environ.get("BOT_EMAIL_KEY", "")  # باید با BOT_EMAIL_KEY سرور بازی یکی باشد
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
BACK = "🔙 بازگشت به منو"
CANCEL = "❌ انصراف"

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
EN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# ================= 🗄 ذخیره‌سازی =================
_lock = threading.Lock()


def load_db():
    try:
        with open(DB_FILE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError:
        # فایل خراب را کنار می‌گذاریم تا اطلاعات از بین نرود
        os.replace(DB_FILE, DB_FILE + ".broken")
        print("دیتابیس خراب بود و به .broken منتقل شد", flush=True)
        return {}


DB = load_db()
DB.setdefault("users", {})
DB.setdefault("admins", [])
DB.setdefault("orders", {})        # chat -> سفارش در انتظار تأیید
DB.setdefault("feedback", [])      # بازخوردها
DB.setdefault("feedback_seq", 0)
DB.setdefault("admin_state", None)
DB.setdefault("offset", None)
DB.setdefault("inspections", [])
DB.setdefault("insp_seq", 0)
if DB.get("admin") and not DB["admins"]:  # سازگاری با نسخه‌ی قبلی
    DB["admins"] = [DB.pop("admin")]


def save():
    # ذخیره‌ی امن: اول در فایل موقت نوشته می‌شود و بعد جایگزین می‌شود.
    # اگر دیسک پر باشد، فایل اصلی خراب نمی‌شود و ربات هم کرش نمی‌کند.
    with _lock:
        tmp = DB_FILE + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(DB, f, ensure_ascii=False, indent=2)
            os.replace(tmp, DB_FILE)
        except OSError as e:
            print("SAVE FAIL (دیسک پر است؟):", e, flush=True)


def user(chat):
    return DB["users"].setdefault(chat, {
        "game_id": None, "state": "idle",
        "license": False, "coins": 0, "order": None,
    })


def is_admin(chat):
    return chat in DB["admins"]


# ================= 🌐 API رسمی روبیکا =================
session = requests.Session()


def api(method, data=None, timeout=60):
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
    return text.replace("*", "").replace("`", "")


def kb(rows, resize=True):
    """ساخت کیبورد: هر دکمه یا متن است یا (متن، id)."""
    out = {"rows": [
        {"buttons": [
            {"id": b[1] if isinstance(b, tuple) else f"k{r}_{c}",
             "type": "Simple",
             "button_text": b[0] if isinstance(b, tuple) else b}
            for c, b in enumerate(row)
        ]}
        for r, row in enumerate(rows)
    ]}
    if resize:
        out["resize_keyboard"] = True
    return out


def send(chat, text, keypad=None, inline=None):
    payload = {"chat_id": str(chat), "text": clean(text), "disable_notification": False}
    if keypad:
        payload["chat_keypad"] = keypad
        payload["chat_keypad_type"] = "New"
    if inline:
        payload["inline_keypad"] = inline
    res = api("sendMessage", payload)
    if res.get("status") != "OK":
        print("SEND FAIL:", res, flush=True)
    return res


def notify_admins(text, inline=None):
    for a in DB["admins"]:
        send(a, text, inline=inline)


def forward_to_admins(chat, message_id):
    for a in DB["admins"]:
        api("forwardMessage", {
            "from_chat_id": str(chat), "message_id": str(message_id),
            "to_chat_id": str(a), "disable_notification": False,
        })


MAIN_MENU = kb([
    ["🔑 خرید مجوز", "🪙 خرید سکه"],
    ["👤 حساب من", "🆔 شناسه من"],
    ["💡 پیشنهاد", "🐞 گزارش باگ"],
    ["📢 انتقاد", "🎧 پشتیبانی"],
    ["🕵️ درخواست بازرسی", "📧 ثبت ایمیل"],
    ["🔁 تغییر شناسه"],
    ["🚪 خروج از شناسه"],
])
BACK_KB = kb([[BACK]])
COIN_KB = kb([[name] for name in COIN_PACKAGES] + [[BACK]])
ADMIN_MENU = kb([
    ["📋 رسیدهای در انتظار", "📬 بازخوردها"],
    ["🕵️ بازرسان", "🎲 انتخاب رندوم"],
    ["📢 ارسال به همه", "👥 آمار"],
    ["➕ افزودن ادمین", "➖ حذف ادمین"],
    ["🆔 شناسه من", CANCEL],
])


def sync_email_to_server(game_id, email):
    """ارسال ایمیل به سرور بازی تا روی اکانت همان شناسه در دیتابیس سرور ذخیره شود."""
    if not GAME_SERVER_URL or not BOT_EMAIL_KEY:
        return False, "تنظیمات سرور بازی کامل نیست"
    try:
        r = requests.post(
            GAME_SERVER_URL.rstrip("/") + "/bot/set_email/",
            json={"game_id": game_id, "email": email},
            headers={"X-Bot-Key": BOT_EMAIL_KEY},
            timeout=15,
        )
        if r.status_code == 200:
            return True, ""
        return False, f"کد {r.status_code}"
    except requests.RequestException as exc:
        print("EMAIL SYNC FAIL:", repr(exc), flush=True)
        return False, "اتصال برقرار نشد"


def ask_emails_once():
    """یک‌بار برای کاربرهای قدیمی‌ای که شناسه‌ی بازی دارن و ایمیل ندارن، درخواست ثبت ایمیل می‌فرسته."""
    if DB.get("email_prompt_done"):
        return
    targets = [c for c, u in DB["users"].items()
               if u.get("game_id") and not u.get("email") and not is_admin(c)]
    print(f"EMAIL PROMPT to {len(targets)} users", flush=True)
    for c in targets:
        send(c, "📧 *ثبت ایمیل*\nبرای حفظ و بازیابی حساب بازی، لطفاً ایمیل خود را از دکمه‌ی «📧 ثبت ایمیل» در منو ثبت کنید.", MAIN_MENU)
        time.sleep(0.3)
    DB["email_prompt_done"] = True
    save()


def to_fa(n):
    return str(n).translate(FA_DIGITS)


def clean_digits(text):
    return text.translate(EN_DIGITS).strip()


def has_file(msg):
    return any(k in msg for k in ("file_inline", "file")) or \
        any(isinstance(v, dict) and "file_id" in v for v in msg.values())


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
ADMIN_TEXT = "🛠 *پنل ادمین*\nیکی از گزینه‌ها را انتخاب کنید 👇"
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
        f"🪙 سکه: {to_fa(u['coins'])}\n"
        f"📧 ایمیل: {u.get('email') or '—'}"
    )


# ================= 👤 منطق کاربر =================
def handle_user(chat, text, msg):
    message_id = msg.get("message_id")
    u = user(chat)

    if text in ("/start", "start"):
        if not u["game_id"]:
            u["state"] = "await_id"
            save()
            return send(chat, WELCOME)
        u["state"] = "idle"
        save()
        return send(chat, MENU_TEXT, MAIN_MENU)

    if text == "🆔 شناسه من":
        return send(chat, f"🆔 شناسه‌ی چت شما:\n{chat}", MAIN_MENU)

    if u["state"] == "await_id":
        gid = clean_digits(text)
        if not re.fullmatch(r"[A-Za-z0-9_\-]{3,40}", gid):
            return send(chat, BAD_ID)
        u["game_id"], u["state"] = gid, "idle"
        save()
        return send(chat, "✅ ورود موفق! خوش آمدید 🎉", MAIN_MENU)

    if not u["game_id"]:
        return send(chat, "⛔ ابتدا با /start شناسه‌ی بازی خود را وارد کنید.")

    if text == "🚪 خروج از شناسه":
        u.update(game_id=None, state="await_id")
        save()
        return send(chat, "👋 از شناسه خارج شدید.\nبرای ورود دوباره، شناسه‌ی بازی را ارسال کنید.")

    if text == BACK:
        u["state"] = "idle"
        save()
        return send(chat, MENU_TEXT, MAIN_MENU)

    if text == "🔁 تغییر شناسه":
        u["state"] = "change_id"
        save()
        return send(chat, "🔁 *تغییر شناسه*\nشناسه‌ی بازی جدید خود را ارسال کنید.\nمجوز، سکه، خریدها و ایمیل به شناسه‌ی جدید منتقل می‌شود.", BACK_KB)

    if u["state"] == "change_id":
        new = clean_digits(text)
        if not re.fullmatch(r"[A-Za-z0-9_\-]{3,40}", new):
            return send(chat, BAD_ID, BACK_KB)
        if new == u["game_id"]:
            return send(chat, "⚠️ این همان شناسه‌ی فعلی شماست.", BACK_KB)
        if any(c != chat and o.get("game_id") == new for c, o in DB["users"].items()):
            return send(chat, "❌ این شناسه قبلاً به حساب دیگری در ربات وصل شده است.", BACK_KB)
        u["state"] = f"change_email:{new}"
        save()
        return send(chat, "📧 ایمیل این حساب را ارسال کنید.\nاگر ایمیل ندارید یا همان ایمیل قبلی را می‌خواهید، فقط «-» بفرستید.", BACK_KB)

    if u["state"].startswith("change_email:"):
        new = u["state"].split(":", 1)[1]
        email = clean_digits(text).strip()
        if email != "-" and not re.fullmatch(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", email):
            return send(chat, "❌ ایمیل نامعتبر است. مثال: name@example.com یا «-»", BACK_KB)
        old = u["game_id"]
        u["game_id"], u["state"] = new, "idle"
        if email != "-":
            u["email"] = email
        u.setdefault("history", []).append({
            "title": f"تغییر شناسه از {old} به {new}", "price": 0,
            "time": time.strftime("%Y-%m-%d %H:%M"),
        })
        save()
        notify_admins(f"🔁 تغییر شناسه\n👤 چت: {chat}\nاز: {old}\nبه: {new}\n📧 ایمیل: {u.get('email') or '—'}")
        sync_note = ""
        if u.get("email"):
            ok, why = sync_email_to_server(new, u["email"])
            sync_note = "\n📧 ایمیل روی سرور بازی ثبت شد." if ok else f"\n⚠️ ایمیل روی سرور بازی ثبت نشد ({why})."
        return send(chat, "✅ شناسه‌ی شما تغییر کرد و مجوز، سکه، خریدها و ایمیل روی ربات به حساب جدید منتقل شد." + sync_note, MAIN_MENU)

    if text == "📧 ثبت ایمیل":
        u["state"] = "await_email"
        save()
        cur = u.get("email")
        note = f"\n📌 ایمیل فعلی: {cur}" if cur else ""
        return send(chat, "📧 *ثبت ایمیل*\nایمیل خود را ارسال کنید.\nمثال: name@example.com" + note, BACK_KB)

    if u["state"] == "await_email":
        email = clean_digits(text).strip()
        if not re.fullmatch(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", email):
            return send(chat, "❌ ایمیل نامعتبر است. مثال: name@example.com", BACK_KB)
        u["email"], u["state"] = email, "idle"
        save()
        ok, why = sync_email_to_server(u["game_id"], email)
        if ok:
            return send(chat, f"✅ ایمیل شما ثبت شد:\n{email}", MAIN_MENU)
        return send(chat, f"⚠️ ایمیل روی ربات ذخیره شد، ولی در سرور بازی ثبت نشد ({why}).\nلطفاً بعداً دوباره تلاش کنید یا با پشتیبانی تماس بگیرید.", MAIN_MENU)

    if u["state"] == "await_receipt":
        if not has_file(msg):
            return send(chat, "📸 لطفاً *عکس رسید* را ارسال کنید.", BACK_KB)
        order = dict(u["order"], chat=chat, game_id=u["game_id"])
        DB["orders"][chat] = order
        u["order"], u["state"] = None, "idle"
        save()
        forward_to_admins(chat, message_id)
        notify_admins(
            f"🧾 رسید جدید\n👤 چت کاربر: {chat}\n🎮 شناسه بازی: {order['game_id']}\n"
            f"📦 نوع: {order['title']}\n💰 مبلغ: {to_fa(order['price'])} تومان",
        )
        return send(chat, "✅ رسید دریافت شد.\nپس از تأیید ادمین، نتیجه برایتان ارسال می‌شود 🙏", MAIN_MENU)

    if u["state"].startswith("feedback:"):
        kind = u["state"].split(":", 1)[1]
        if not text:
            return send(chat, "✍️ لطفاً متن خود را به صورت نوشتاری ارسال کنید.", BACK_KB)
        DB["feedback_seq"] += 1
        fid = DB["feedback_seq"]
        DB["feedback"].append({"id": fid, "chat": chat, "kind": kind,
                               "game_id": u["game_id"], "text": text, "done": False})
        u["state"] = "idle"
        save()
        notify_admins(
            f"📬 {FEEDBACK[kind]} #{fid}\n👤 چت: {chat}\n🎮 شناسه بازی: {u['game_id']}\n"
            "━━━━━━━━━━━━━━━━\n"
            f"{text}",
        )
        return send(chat, "🙏 ممنون! پیام شما ثبت شد.", MAIN_MENU)

    if text == "🕵️ درخواست بازرسی":
        u["state"] = "inspect"
        save()
        return send(chat, "🕵️ *درخواست بازرسی*\nشناسه‌ی بازی کسانی را که می‌خواهید بررسی شوند بفرستید.\nچند شناسه را با «,» از هم جدا کنید.\nمثال: ali_01,reza99,u123", BACK_KB)

    if u["state"] == "inspect":
        ids = list(dict.fromkeys(x for x in re.split(r"[,،\s]+", clean_digits(text)) if x))
        if not ids or not all(re.fullmatch(r"[A-Za-z0-9_\-]{3,40}", i) for i in ids):
            return send(chat, "❌ شناسه‌ها نامعتبر هستند. فقط حروف انگلیسی، عدد، _ و - را با «,» جدا کنید.", BACK_KB)
        DB["insp_seq"] += 1
        r = {"id": DB["insp_seq"], "chat": chat, "requester_game": u["game_id"], "ids": ids, "done": False}
        DB["inspections"].append(r)
        u["state"] = "idle"
        save()
        notify_admins(f"🕵️ درخواست بازرسی جدید #{r['id']}\nبرای دیدن: دکمه‌ی «🕵️ بازرسان»")
        return send(chat, "✅ درخواست بازرسی ثبت شد.", MAIN_MENU)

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


# ================= 🛠 منطق ادمین =================
def list_orders(chat):
    if not DB["orders"]:
        return send(chat, "📋 هیچ رسیدی در انتظار نیست.", ADMIN_MENU)
    for c, o in list(DB["orders"].items()):
        send(chat,
             f"🧾 رسید در انتظار\n👤 چت: {c}\n🎮 شناسه بازی: {o['game_id']}\n"
             f"📦 نوع: {o['title']}\n💰 مبلغ: {to_fa(o['price'])} تومان\n\n"
             f"برای تأیید بنویسید: تأیید {c}\nبرای رد بنویسید: رد {c}", ADMIN_MENU)


def list_feedback(chat):
    open_items = [f for f in DB["feedback"] if not f["done"]]
    if not open_items:
        return send(chat, "📬 بازخورد باز وجود ندارد.", ADMIN_MENU)
    for f in open_items:
        send(chat,
             f"📬 {FEEDBACK[f['kind']]} #{f['id']}\n👤 چت: {f['chat']}\n🎮 شناسه بازی: {f['game_id']}\n"
             "━━━━━━━━━━━━━━━━\n"
             f"{f['text']}\n━━━━━━━━━━━━━━━━\n"
             f"برای پاسخ بنویسید: پاسخ {f['id']} متن_پاسخ\nبرای بستن بنویسید: بستن {f['id']}", ADMIN_MENU)


def list_inspections(chat):
    open_items = [r for r in DB["inspections"] if not r["done"]]
    if not open_items:
        return send(chat, "🕵️ درخواست بازرسی باز وجود ندارد.", ADMIN_MENU)
    for r in open_items:
        send(chat,
             f"🕵️ درخواست بازرسی #{r['id']}\n"
             f"👤 چت درخواست‌دهنده: {r['chat']}\n🎮 شناسه‌ی درخواست‌دهنده: {r['requester_game']}\n"
             f"🔎 شناسه‌های بازرسی ({to_fa(len(r['ids']))}):\n" + "\n".join(r["ids"]) + "\n\n"
             f"بعد از بررسی بنویسید: بستن بازرسی {r['id']}", ADMIN_MENU)


def player_info(c, u):
    hist = u.get("history", [])
    last = "\n".join(f"• {h['title']} — {to_fa(h['price'])} تومان ({h['time']})" for h in hist[-5:]) \
        or "— خریدی ثبت نشده"
    lic = "✅ فعال" if u.get("license") else "❌ غیرفعال"
    return (f"👤 بازیکن\n🎮 شناسه بازی: {u['game_id']}\n🆔 شناسه (@info): {c}\n"
            f"🔑 مجوز: {lic}\n🪙 سکه: {to_fa(u.get('coins', 0))}\n🧾 خریدها:\n{last}")


def stats(chat):
    users = len(DB["users"])
    licensed = sum(1 for u in DB["users"].values() if u.get("license"))
    text = (
        "👥 *آمار ربات*\n"
        "━━━━━━━━━━━━━━━━\n"
        f"👤 کاربران: {to_fa(users)}\n"
        f"🔑 مجوز فعال: {to_fa(licensed)}\n"
        f"🧾 رسید در انتظار: {to_fa(len(DB['orders']))}\n"
        f"📬 بازخورد باز: {to_fa(sum(1 for f in DB['feedback'] if not f['done']))}\n"
        f"🛠 ادمین‌ها: {to_fa(len(DB['admins']))}"
    )
    send(chat, text, ADMIN_MENU)


def handle_state(chat, st, text):
    t = st["type"]
    if t == "broadcast":
        n = 0
        for uid in list(DB["users"]):
            if not is_admin(uid):
                send(uid, "📢 " + text, MAIN_MENU)
                n += 1
        DB["admin_state"] = None
        save()
        return send(chat, f"✅ پیام به {to_fa(n)} کاربر ارسال شد.", ADMIN_MENU)

    if t == "add_admin":
        cid = text.strip()
        if len(cid) < 4:
            return send(chat, "⚠️ شناسه‌ی معتبر بفرستید (کاربر با دکمه‌ی «🆔 شناسه من» آن را می‌بیند).")
        if cid not in DB["admins"]:
            DB["admins"].append(cid)
        DB["admin_state"] = None
        save()
        send(cid, "👑 شما *ادمین* ربات شدید.", ADMIN_MENU)
        return send(chat, "✅ ادمین اضافه شد.", ADMIN_MENU)

    if t == "del_admin":
        cid = text.strip()
        if len(DB["admins"]) <= 1:
            return send(chat, "⚠️ حداقل یک ادمین باید بماند.", ADMIN_MENU)
        if cid in DB["admins"]:
            DB["admins"].remove(cid)
            DB["admin_state"] = None
            save()
            send(cid, "ℹ️ دسترسی ادمین شما حذف شد.", MAIN_MENU)
            return send(chat, "✅ ادمین حذف شد.", ADMIN_MENU)
        return send(chat, "⚠️ این شناسه در لیست ادمین‌ها نیست.", ADMIN_MENU)

    if t == "random":
        try:
            n = int(clean_digits(text))
        except ValueError:
            return send(chat, "⚠️ فقط عدد بفرستید.", ADMIN_MENU)
        if n <= 0:
            return send(chat, "⚠️ عدد باید بزرگ‌تر از صفر باشد.", ADMIN_MENU)
        pool = [(c, u) for c, u in DB["users"].items() if u.get("game_id") and not is_admin(c)]
        DB["admin_state"] = None
        save()
        if not pool:
            return send(chat, "⚠️ هنوز بازیکنی ثبت نشده است.", ADMIN_MENU)
        picks = random.sample(pool, min(n, len(pool)))
        send(chat, f"🎲 {to_fa(len(picks))} بازیکن رندوم از {to_fa(len(pool))} نفر:", ADMIN_MENU)
        for c, u in picks:
            send(chat, player_info(c, u), ADMIN_MENU)
        return

    if t == "reply":
        for f in DB["feedback"]:
            if f["id"] == st["fid"]:
                f["done"] = True
        DB["admin_state"] = None
        save()
        send(st["chat"], "📩 پاسخ پشتیبانی:\n" + text, MAIN_MENU)
        return send(chat, "✅ پاسخ ارسال شد.", ADMIN_MENU)

    DB["admin_state"] = None
    save()
    return send(chat, ADMIN_TEXT, ADMIN_MENU)


def handle_admin(chat, text):
    parts = text.split(maxsplit=2)
    if len(parts) >= 2 and parts[0] in ("تأیید", "رد"):
        return handle_callback(chat, ("ok:" if parts[0] == "تأیید" else "no:") + parts[1])
    if len(parts) == 3 and parts[0] == "پاسخ" and parts[1].isdigit():
        fb = next((f for f in DB["feedback"] if str(f["id"]) == parts[1]), None)
        if not fb:
            return send(chat, "⚠️ این بازخورد پیدا نشد.", ADMIN_MENU)
        return handle_state(chat, {"type": "reply", "fid": fb["id"], "chat": fb["chat"]}, parts[2])
    if len(parts) == 3 and parts[0] == "بستن" and parts[1] == "بازرسی" and parts[2].isdigit():
        for r in DB["inspections"]:
            if str(r["id"]) == parts[2]:
                r["done"] = True
        save()
        return send(chat, f"✔️ بازرسی #{parts[2]} بسته شد.", ADMIN_MENU)
    if len(parts) == 2 and parts[0] == "بستن" and parts[1].isdigit():
        return handle_callback(chat, "fd:" + parts[1])

    if text in ("/start", "start", "/panel", CANCEL):
        DB["admin_state"] = None
        save()
        return send(chat, ADMIN_TEXT, ADMIN_MENU)
    if text == "🆔 شناسه من":
        return send(chat, f"🆔 شناسه‌ی چت شما:\n{chat}", ADMIN_MENU)
    if text == "🕵️ بازرسان":
        return list_inspections(chat)
    if text == "🎲 انتخاب رندوم":
        DB["admin_state"] = {"type": "random"}
        save()
        return send(chat, "🎲 چند بازیکن رندوم می‌خواهید؟ فقط عدد بفرستید.", ADMIN_MENU)
    if text == "📋 رسیدهای در انتظار":
        return list_orders(chat)
    if text == "📬 بازخوردها":
        return list_feedback(chat)
    if text == "👥 آمار":
        return stats(chat)
    if text == "📢 ارسال به همه":
        DB["admin_state"] = {"type": "broadcast"}
        save()
        return send(chat, "📢 متن پیام همگانی را بفرستید (یا «❌ انصراف»).", ADMIN_MENU)
    if text == "➕ افزودن ادمین":
        DB["admin_state"] = {"type": "add_admin"}
        save()
        return send(chat, "➕ شناسه‌ی چت ادمین جدید را بفرستید.\nکاربر با زدن «🆔 شناسه من» آن را می‌بیند.", ADMIN_MENU)
    if text == "➖ حذف ادمین":
        DB["admin_state"] = {"type": "del_admin"}
        save()
        return send(chat, "➖ شناسه‌ی چت ادمینی که باید حذف شود را بفرستید.", ADMIN_MENU)

    st = DB.get("admin_state")
    if st:
        return handle_state(chat, st, text)
    return send(chat, ADMIN_TEXT, ADMIN_MENU)


# ================= 🔘 دکمه‌های اینلاین =================
def handle_callback(chat, button_id):
    if not is_admin(chat):
        return
    action, _, arg = button_id.partition(":")

    if action in ("ok", "no"):
        order = DB["orders"].pop(arg, None)
        if not order:
            return send(chat, "⚠️ این رسید قبلاً بررسی شده است.", ADMIN_MENU)
        u = user(arg)
        u["order"] = None
        if action == "ok":
            u.setdefault("history", []).append({
                "title": order["title"], "price": order["price"],
                "time": time.strftime("%Y-%m-%d %H:%M"),
            })
            if order["type"] == "license":
                u["license"] = True
                send(arg, "🎉 مجوز شما فعال شد!\nاز بازی لذت ببرید 🦁", MAIN_MENU)
            else:
                u["coins"] += order["value"]
                send(arg, f"🪙 {to_fa(order['value'])} سکه به حساب شما اضافه شد! 🎁", MAIN_MENU)
            res = f"✅ تأیید شد: {order['title']} برای {arg}"
        else:
            send(arg, "❌ رسید شما تأیید نشد. در صورت اشتباه، با پشتیبانی تماس بگیرید.", MAIN_MENU)
            res = f"🚫 رد شد: رسید {arg}"
        save()
        return send(chat, res, ADMIN_MENU)

    if action == "rp":
        fb = next((f for f in DB["feedback"] if str(f["id"]) == arg), None)
        if not fb:
            return send(chat, "⚠️ این بازخورد پیدا نشد.", ADMIN_MENU)
        DB["admin_state"] = {"type": "reply", "fid": fb["id"], "chat": fb["chat"]}
        save()
        return send(chat, f"✍️ پاسخ خود را برای کاربر {fb['chat']} بنویسید (بازخورد #{fb['id']}).", ADMIN_MENU)

    if action == "fd":
        for f in DB["feedback"]:
            if str(f["id"]) == arg:
                f["done"] = True
        save()
        return send(chat, f"✔️ بازخورد #{arg} بسته شد.", ADMIN_MENU)


# ================= 🚦 مسیردهی =================
def handle_message(chat, text, msg):
    if text.startswith("/admin"):
        parts = text.split(maxsplit=1)
        if ADMIN_SECRET and len(parts) == 2 and parts[1].strip() == ADMIN_SECRET:
            if chat not in DB["admins"]:
                DB["admins"].append(chat)
                save()
            return send(chat, "👑 دسترسی ادمین فعال شد.", ADMIN_MENU)
        return send(chat, "⛔ دسترسی ندارید.") if not is_admin(chat) else send(chat, ADMIN_TEXT, ADMIN_MENU)
    if is_admin(chat):
        return handle_admin(chat, text)
    return handle_user(chat, text, msg)


CALLBACK_PREFIXES = ("ok:", "no:", "rp:", "fd:")


def handle_update(upd):
    print("UPDATE:", json.dumps(upd, ensure_ascii=False)[:1200], flush=True)
    t = upd.get("type")
    if t == "NewMessage":
        msg = upd.get("new_message") or {}
        chat = str(upd.get("chat_id") or msg.get("sender_id") or "")
        btn = (msg.get("aux_data") or {}).get("button_id") or ""
        if chat and btn.startswith(CALLBACK_PREFIXES):
            return handle_callback(chat, btn)
        if chat:
            handle_message(chat, (msg.get("text") or "").strip(), msg)
    elif t == "ReceiveQuery":
        inline = upd.get("inline_message") or {}
        chat = str(inline.get("chat_id") or inline.get("sender_id") or "")
        button_id = (inline.get("aux_data") or {}).get("button_id") or ""
        if chat and button_id:
            handle_callback(chat, button_id)


# ================= 🔁 حلقه دریافت پیام‌ها =================
def poll():
    print("ربات شروع به کار کرد ✅", flush=True)
    print("getMe:", api("getMe"), flush=True)
    ask_emails_once()
    if DB.get("offset") is None:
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
                print(f"خطا در پردازش: {e}", flush=True)
        if d.get("next_offset_id"):
            DB["offset"] = d["next_offset_id"]
            save()
        time.sleep(1)


if __name__ == "__main__":
    poll()
