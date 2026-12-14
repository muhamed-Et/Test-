# -*- coding: utf-8 -*-
"""😭
"""
import os
import math
import io
import re
import csv
import json
import html
import time
import random
import string
import sqlite3
import calendar
import logging
import tempfile
import threading

import telebot
from telebot import types

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("p2p")

BASE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(BASE, "settings.json")  # በራሱ ይፈጠራል
DB_FILE = os.path.join(BASE, "p2p.db")               # በራሱ ይፈጠራል

# ════════════════════════════════════════════════════════════════
#  ✏️ እዚህ ብቻ ይሙሉ  (ወይም Environment Variables: BOT_TOKEN, OWNERS="111,222")
# ════════════════════════════════════════════════════════════════
TOKEN = os.getenv("BOT_TOKEN", "PASTE_NEW_TOKEN_HERE").strip()
OWNERS = [int(x) for x in os.getenv("OWNERS", os.getenv("ADMIN_ID", "")).replace(" ", "").split(",") if x.isdigit()]

if not OWNERS or not TOKEN or "PASTE" in TOKEN:
    print("❌ MX VpS Env Vars: BOT_TOKEN and OWNERS (or ADMIN_ID) required.")
    raise SystemExit(1)


# ════════════════════════════════════════════════════════════════
#  SETTINGS  (በ /admin ፓነል የሚቀየር — settings.json)
# ════════════════════════════════════════════════════════════════
DEFAULTS = {
    "bot_name": "💎 P2P Exchange PRO",
    "service_open": True,
    "banner_file_id": "",
    "currency": "ETB",
    "max_pending": 3,
    "log_channel": "",
    "support": "@MR_mXPro",
    "extra_admins": [],
    "platforms": {
        "Binance": {"enabled": True, "uid": "000000000", "buy": 160.0, "sell": 155.0, "min": 5.0, "max": 1000.0},
        "Bybit": {"enabled": True, "uid": "000000000", "buy": 160.0, "sell": 155.0, "min": 5.0, "max": 1000.0},
    },
    "methods": [
        {"name": "Telebirr", "account": "09XXXXXXXX", "holder": "የእርስዎ ስም"},
    ],
    "welcome": "እንኳን ደህና መጡ! 👋\nበ Binance እና Bybit UID ዶላር በፍጥነት፣ በደህንነትና በግልጽ ዋጋ ይግዙ ወይም ይሽጡ።",
    "howto": (
        "1️⃣ ግዛ ወይም ሽጥ ይምረጡ\n"
        "2️⃣ Platform (Binance / Bybit) ይምረጡ\n"
        "3️⃣ UID እና የዶላር መጠን ያስገቡ\n"
        "4️⃣ በሚሰጥዎ መመሪያ መሰረት ክፍያ/ዝውውር ያድርጉ\n"
        "5️⃣ የ screenshot ፎቶ ይላኩ\n"
        "6️⃣ አድሚን አረጋግጦ ሲጨርስ መልዕክት ይደርስዎታል ✅"
    ),
    # ── Store ──
    "store_open": True,
    "store_title": "🛍 Store",
    "store_welcome": "የሚፈልጉትን አገልግሎት ከዚህ ይምረጡ 👇",
    "store_usd_rate": 160.0,
    "wallets": [],
    # ── PRO ──
    "vip_enabled": True,
    "vip_tiers": [
        {"name": "🥉 Bronze", "min": 0, "bonus": 0.0},
        {"name": "🥈 Silver", "min": 100, "bonus": 0.3},
        {"name": "🥇 Gold", "min": 500, "bonus": 0.6},
        {"name": "💠 Platinum", "min": 2000, "bonus": 1.0},
        {"name": "💎 Diamond", "min": 10000, "bonus": 1.5},
    ],
    "ref_enabled": True,
    "ref_pct": 10,          # ጋባዡ የሚያገኘው የኩፖን ቅናሽ %
    "work_hours": "",       # ለምሳሌ "8-23" (የኢትዮጵያ ሰዓት) — ባዶ = 24 ሰዓት
    "daily_limit": 0.0,     # በተጠቃሚ በቀን ከፍተኛ $ (0 = ገደብ የለም)
    "remind_min": 15,       # ትዕዛዝ ከዚህ ደቂቃ በላይ ከቆየ ለአድሚን ያስታውሳል
    "report_hour": 22,      # የዕለት ሪፖርት ሰዓት (የኢትዮጵያ)
    "backup_enabled": True,
    "flood_limit": 8,       # በ 5 ሰከንድ ውስጥ ከፍተኛ ድርጊት
}

S_LOCK = threading.RLock()


def load_settings():
    merged = json.loads(json.dumps(DEFAULTS))
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                merged.update(json.load(f))
        except Exception:
            log.exception("settings.json ማንበብ አልተቻለም — ነባሪ ይጠቀማል")
    merged["methods"] = [m for m in merged.get("methods", []) if m.get("name", "").lower() == "telebirr"][:1] or DEFAULTS["methods"]
    return merged


SET = load_settings()


def save_settings():
    with S_LOCK:
        tmp = SETTINGS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(SET, f, ensure_ascii=False, indent=2)
        os.replace(tmp, SETTINGS_FILE)


save_settings()


# ════════════════════════════════════════════════════════════════
#  DATABASE
# ════════════════════════════════════════════════════════════════
DB = sqlite3.connect(DB_FILE, check_same_thread=False)
DB.row_factory = sqlite3.Row
D_LOCK = threading.RLock()
with D_LOCK:
    DB.executescript(
        """
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY, username TEXT, name TEXT, joined TEXT, banned INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT, name TEXT,
            kind TEXT, platform TEXT, puid TEXT, amount REAL, rate REAL, total REAL,
            method TEXT, account TEXT, proof TEXT, status TEXT, note TEXT,
            created TEXT, handled_by INTEGER, handled_at TEXT);
        CREATE TABLE IF NOT EXISTS logs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, cat TEXT, uid INTEGER, text TEXT);
        CREATE TABLE IF NOT EXISTS categories(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, enabled INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS services(
            id INTEGER PRIMARY KEY AUTOINCREMENT, cat_id INTEGER, name TEXT, descr TEXT DEFAULT '',
            price REAL DEFAULT 0, cur TEXT DEFAULT 'USD', prompt TEXT DEFAULT '', delivery TEXT DEFAULT '',
            stock INTEGER DEFAULT -1, enabled INTEGER DEFAULT 1, pin INTEGER DEFAULT 0, photo TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS sorders(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT, name TEXT,
            service_id INTEGER, service_name TEXT, input TEXT DEFAULT '',
            pay_kind TEXT DEFAULT '', pay_label TEXT DEFAULT '', pay_detail TEXT DEFAULT '',
            amount REAL DEFAULT 0, unit TEXT DEFAULT '', proof TEXT DEFAULT '', txid TEXT DEFAULT '',
            status TEXT, note TEXT DEFAULT '', delivery TEXT DEFAULT '',
            created TEXT, handled_by INTEGER, handled_at TEXT);
        CREATE TABLE IF NOT EXISTS cbtns(
            id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT, kind TEXT, content TEXT,
            photo TEXT DEFAULT '', enabled INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS coupons(
            code TEXT PRIMARY KEY, pct REAL, max_uses INTEGER DEFAULT 1, used INTEGER DEFAULT 0,
            expires TEXT DEFAULT '', owner INTEGER DEFAULT 0, enabled INTEGER DEFAULT 1, created TEXT);
        CREATE TABLE IF NOT EXISTS reviews(
            kind TEXT, order_id INTEGER, user_id INTEGER, stars INTEGER, created TEXT,
            PRIMARY KEY(kind, order_id));
        CREATE TABLE IF NOT EXISTS tickets(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, username TEXT, name TEXT,
            thread TEXT DEFAULT '', status TEXT DEFAULT 'open', created TEXT, updated TEXT);
        CREATE TABLE IF NOT EXISTS faq(
            id INTEGER PRIMARY KEY AUTOINCREMENT, q TEXT, a TEXT);
        """
    )
    DB.commit()


def _col_add(table, col, ddl):
    try:
        with D_LOCK:
            DB.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
            DB.commit()
    except sqlite3.OperationalError:
        pass  # ቀድሞ አለ


_col_add("users", "ref_by", "INTEGER DEFAULT 0")
_col_add("users", "ref_paid", "INTEGER DEFAULT 0")
_col_add("users", "last_seen", "TEXT DEFAULT ''")
_col_add("sorders", "coupon", "TEXT DEFAULT ''")
_col_add("sorders", "disc_pct", "REAL DEFAULT 0")


def run(sql, args=()):
    with D_LOCK:
        cur_ = DB.execute(sql, args)
        DB.commit()
        return cur_


def get(sql, args=()):
    with D_LOCK:
        return DB.execute(sql, args).fetchone()


def all_(sql, args=()):
    with D_LOCK:
        return DB.execute(sql, args).fetchall()


def eat_struct(ts=None):
    return time.gmtime((ts or time.time()) + 3 * 3600)


def now_str():  # የኢትዮጵያ ሰዓት (UTC+3)
    return time.strftime("%Y-%m-%d %H:%M:%S", eat_struct())


def today_str():
    return time.strftime("%Y-%m-%d", eat_struct())


def age_min(created):
    try:
        return (time.time() + 3 * 3600 - calendar.timegm(time.strptime(created, "%Y-%m-%d %H:%M:%S"))) / 60
    except Exception:
        return 0


# ════════════════════════════════════════════════════════════════
#  LOGS
# ════════════════════════════════════════════════════════════════
LOG_CATS = {"p2p": "🧾", "store": "🛍", "admin": "⚙️", "user": "👤", "error": "⚠️", "ticket": "🎫"}
LOG_PAGE = 8


def log_event(cat, uid, text):
    try:
        run("INSERT INTO logs(ts,cat,uid,text) VALUES(?,?,?,?)", (now_str(), cat, int(uid or 0), str(text)[:500]))
        run("DELETE FROM logs WHERE id <= (SELECT MAX(id) FROM logs) - 5000")
    except Exception:
        log.exception("log_event failed")


# ════════════════════════════════════════════════════════════════
#  BOT + 🎨 COLORED BUTTONS
# ════════════════════════════════════════════════════════════════
bot = telebot.TeleBot(TOKEN, parse_mode="HTML", threaded=True)
STATE = {}        # user_id -> {"step": ..., ...}
SVC_MSGS = set()  # (chat_id, message_id) — ፎቶ ያላቸው መልዕክቶች
_BOT_USER = {}


class SBtn(types.InlineKeyboardButton):
    """Telegram button style (primary=ሰማያዊ • success=አረንጓዴ • danger=ቀይ) ይጨምራል — ከማንኛውም telebot ስሪት ጋር ይሰራል"""

    def __init__(self, *a, style=None, **k):
        super().__init__(*a, **k)
        self._sty = style

    def to_dict(self):
        d = super().to_dict()
        if self._sty:
            d["style"] = self._sty
        return d

    def to_json(self):
        return json.dumps(self.to_dict())


_OK = ("✅", "🟢", "➕", "📥", "📤", "💾", "🚀", "▶️", "🔓")
_NO = ("❌", "🗑", "🔴", "🚫", "⛔", "🔒")
_PRI = ("⚙️", "🛍", "🛒", "💎", "📢", "💱", "🧮", "🎟", "⭐", "👤", "🆘", "📜", "📊", "🪙", "💳", "🔘", "📦",
        "💬", "✉️", "🔎", "📋", "🎁", "💠", "🎫", "❓", "📖", "🏅", "🧾", "🔄", "🖼", "✏️", "👥", "👑", "🗂", "📂", "🛠")


def auto_style(text):
    t = (text or "").strip()
    if t.startswith(_NO):
        return "danger"
    if t.startswith(_OK):
        return "success"
    if t.startswith(_PRI):
        return "primary"
    return None


def kb(rows):
    """ቁልፍ: (ጽሑፍ, ዳታ) ወይም (ጽሑፍ, ዳታ, style|"none"). ዳታው http(s):// ወይም tg:// ከሆነ URL ቁልፍ ይሆናል።
    ቀለም በጽሑፉ መጀመሪያ emoji በራስ-ሰር ይመረጣል (✅🟢 አረንጓዴ • ❌🔴🗑 ቀይ • ሌሎች ሰማያዊ • ⬅️🏠↩️ ግራጫ)"""
    m = types.InlineKeyboardMarkup()
    for row in rows:
        btns = []
        for item in row:
            t, d = item[0], item[1]
            sty = item[2] if len(item) > 2 else auto_style(t)
            if sty == "none":
                sty = None
            if d.startswith(("http://", "https://", "tg://")):
                btns.append(SBtn(t, url=d, style=sty))
            else:
                btns.append(SBtn(t, callback_data=d, style=sty))
        m.row(*btns)
    return m


def esc(x):
    return html.escape(str(x if x is not None else ""))


def short(v, n=40):
    v = str(v).replace("\n", " ")
    return v if len(v) <= n else v[: n - 1] + "…"


PLAT_EMO = {"Binance": "🟡", "Bybit": "🟠"}
STATUS = {"pending": "⏳ በመጠባበቅ ላይ", "completed": "✅ ተጠናቅቋል", "rejected": "❌ ውድቅ ተደርጓል",
          "cancelled": "🚫 በተጠቃሚ ተሰርዟል"}
STATUS_EMO = {"pending": "⏳", "completed": "✅", "rejected": "❌", "cancelled": "🚫"}
LINE = "━━━━━━━━━━━━━━━━"


def cur():
    return SET["currency"]


def is_owner(uid):
    return uid in OWNERS


def all_admins():
    return list(dict.fromkeys(OWNERS + [int(x) for x in SET.get("extra_admins", [])]))


def is_admin(uid):
    return uid in all_admins()


def is_banned(uid):
    r = get("SELECT banned FROM users WHERE id=?", (uid,))
    return bool(r and r["banned"])


def bot_username():
    if "u" not in _BOT_USER:
        try:
            _BOT_USER["u"] = bot.get_me().username
        except Exception:
            return "bot"
    return _BOT_USER["u"]


def touch_user(u):
    name = ((u.first_name or "") + (" " + u.last_name if u.last_name else "")).strip()
    isnew = get("SELECT 1 FROM users WHERE id=?", (u.id,)) is None
    run("INSERT OR IGNORE INTO users(id,username,name,joined) VALUES(?,?,?,?)",
        (u.id, u.username or "", name, now_str()))
    run("UPDATE users SET username=?, name=?, last_seen=? WHERE id=?", (u.username or "", name, now_str(), u.id))
    if isnew:
        log_event("user", u.id, f"አዲስ ተጠቃሚ: {name} @{u.username or '-'}")
    return isnew


def send(chat, text, markup=None):
    return bot.send_message(chat, text, reply_markup=markup, parse_mode="HTML")


def safe_delete(chat, mid):
    try:
        bot.delete_message(chat, mid)
    except Exception:
        pass


def send_screen(chat, text, markup=None):
    """ባነር + ጽሑፍ + ቁልፎች — ባነር ከሌለ ጽሑፍ ብቻ"""
    fid = SET.get("banner_file_id")
    if fid and len(text) <= 1000:
        try:
            return bot.send_photo(chat, fid, caption=text, reply_markup=markup, parse_mode="HTML")
        except Exception:
            log.exception("ባነር መላክ አልተቻለም")
    return send(chat, text, markup)


def show(c, text, markup=None):
    """ያለውን መልዕክት በቦታው ማዘመን"""
    m = c.message
    key = (m.chat.id, m.message_id)
    if key in SVC_MSGS:
        SVC_MSGS.discard(key)
        safe_delete(m.chat.id, m.message_id)
        send_screen(m.chat.id, text, markup)
        return
    try:
        if m.content_type == "photo":
            bot.edit_message_caption(text, m.chat.id, m.message_id, reply_markup=markup, parse_mode="HTML")
        else:
            bot.edit_message_text(text, m.chat.id, m.message_id, reply_markup=markup, parse_mode="HTML")
    except Exception as e:
        if "not modified" in str(e):
            return
        safe_delete(m.chat.id, m.message_id)
        send_screen(m.chat.id, text, markup)


def refresh_msg(ref, text):
    if not ref:
        return
    try:
        bot.edit_message_caption(text, ref[0], ref[1], parse_mode="HTML")
    except Exception:
        try:
            bot.edit_message_text(text, ref[0], ref[1], parse_mode="HTML")
        except Exception:
            pass


def notify_admins(text, markup=None, photo=None):
    for aid in all_admins():
        try:
            if photo:
                bot.send_photo(aid, photo, caption=text, reply_markup=markup, parse_mode="HTML")
            else:
                send(aid, text, markup)
        except Exception:
            log.warning("አድሚን %s ጋር መላክ አልተቻለም", aid)


def log_channel_send(text, photo=None):
    ch = str(SET.get("log_channel") or "").strip()
    if not ch:
        return
    try:
        if photo:
            bot.send_photo(int(ch), photo, caption=text, parse_mode="HTML")
        else:
            send(int(ch), text)
    except Exception:
        log.warning("Log ቻናል ላይ መላክ አልተቻለም")


def pager(prefix, page, total, per):
    """prefix:  'xx:yy:' → ሲጨመር page ቁጥር ይሆናል"""
    pages = max(1, (total + per - 1) // per)
    nav = []
    if page > 0:
        nav.append(("◀️", f"{prefix}{page - 1}", "none"))
    nav.append((f"📄 {page + 1}/{pages}", f"{prefix}{page}", "none"))
    if page < pages - 1:
        nav.append(("▶️", f"{prefix}{page + 1}", "none"))
    return nav


def bar(pct, n=10):
    pct = max(0.0, min(1.0, pct))
    k = int(round(pct * n))
    return "▰" * k + "▱" * (n - k)


# ════════════════════════════════════════════════════════════════
#  🛡 FLOOD • 🕒 WORK HOURS • 🏅 VIP • 🔺 RATES • 🎟 COUPONS
# ════════════════════════════════════════════════════════════════
FLOOD = {}


def flooded(uid):
    if is_admin(uid):
        return False
    now = time.time()
    q = [t for t in FLOOD.get(uid, []) if now - t < 5]
    q.append(now)
    FLOOD[uid] = q
    return len(q) > int(SET.get("flood_limit", 8))


def work_window():
    wh = str(SET.get("work_hours") or "").strip()
    mt = re.fullmatch(r"(\d{1,2})\s*-\s*(\d{1,2})", wh)
    return (int(mt.group(1)), int(mt.group(2))) if mt else None


def is_open():
    if not SET["service_open"]:
        return False
    w = work_window()
    if not w:
        return True
    a, b = w
    h = eat_struct().tm_hour
    return (a <= h < b) if a < b else (h >= a or h < b)


def closed_reason():
    w = work_window()
    if SET["service_open"] and w:
        return f"🕒 የስራ ሰዓታችን ከ <b>{w[0]}:00</b> እስከ <b>{w[1]}:00</b> (የኢትዮጵያ ሰዓት) ነው።"
    return "🔴 <b>አገልግሎት ለጊዜው ዝግ ነው።</b>"


def user_stats(uid):
    r = get("SELECT COUNT(*) n, COALESCE(SUM(amount),0) a FROM orders WHERE user_id=? AND status='completed'", (uid,))
    return r["n"], float(r["a"])


def vip_of(uid):
    tiers = sorted(SET.get("vip_tiers") or DEFAULTS["vip_tiers"], key=lambda t: t["min"])
    n, vol = user_stats(uid)
    cur_t, nxt = tiers[0], None
    for t in tiers:
        if vol >= t["min"]:
            cur_t = t
    for t in tiers:
        if t["min"] > vol:
            nxt = t
            break
    return cur_t, vol, nxt


def vip_bonus(uid):
    if not SET.get("vip_enabled", True):
        return 0.0
    return float(vip_of(uid)[0].get("bonus", 0))


def base_rate(pl, kind):
    return pl["buy"] if kind == "buy" else pl["sell"]


def eff_rate(uid, pl, kind):
    r, b = base_rate(pl, kind), vip_bonus(uid)
    return round(r * (1 - b / 100), 2) if kind == "buy" else round(r * (1 + b / 100), 2)


def trend(pl, kind):
    prev = pl.get("prev_" + kind)
    if prev is None or prev == pl[kind]:
        return ""
    return " 🔺" if pl[kind] > prev else " 🔻"


def used_today(uid):
    r = get("SELECT COALESCE(SUM(amount),0) a FROM orders WHERE user_id=? AND created LIKE ? "
            "AND status IN ('pending','completed')", (uid, today_str() + "%"))
    return float(r["a"])


def coupon_check(code, uid):
    code = (code or "").strip().upper()
    r = get("SELECT * FROM coupons WHERE code=?", (code,))
    if not r or not r["enabled"]:
        return None, "⚠️ ኩፖኑ አልተገኘም።"
    if r["max_uses"] > 0 and r["used"] >= r["max_uses"]:
        return None, "⚠️ ኩፖኑ ተጠቅሞ አልቋል።"
    if r["expires"] and r["expires"] < today_str():
        return None, "⚠️ የኩፖኑ ጊዜ አልፏል።"
    if r["owner"] and r["owner"] != uid:
        return None, "⚠️ ይህ ኩፖን ለእርስዎ አይደለም።"
    if get("SELECT 1 FROM sorders WHERE user_id=? AND coupon=? AND status!='rejected'", (uid, code)):
        return None, "⚠️ ይህን ኩፖን ቀድሞ ተጠቅመዋል።"
    return r, None


def gen_code(prefix="REF"):
    while True:
        code = prefix + "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
        if not get("SELECT 1 FROM coupons WHERE code=?", (code,)):
            return code


def reward_referrer(uid):
    """የተጋበዘው የመጀመሪያ ትዕዛዙ ሲጸድቅ ጋባዡ ኩፖን ያገኛል"""
    if not SET.get("ref_enabled", True):
        return
    r = get("SELECT ref_by, ref_paid FROM users WHERE id=?", (uid,))
    if not r or not r["ref_by"] or r["ref_paid"]:
        return
    run("UPDATE users SET ref_paid=1 WHERE id=?", (uid,))
    code, pct = gen_code("REF"), float(SET.get("ref_pct", 10))
    run("INSERT INTO coupons(code,pct,max_uses,owner,created) VALUES(?,?,?,?,?)", (code, pct, 1, r["ref_by"], now_str()))
    try:
        send(r["ref_by"], f"🎁 <b>ሽልማት!</b>\n{LINE}\nየጋበዙት ጓደኛ የመጀመሪያ ግብይቱን አጠናቋል።\n"
                          f"🎟 የ Store ኩፖንዎ: <code>{code}</code> — <b>{pct:g}% ቅናሽ</b>", kb([[("🛍 Store", "sh:home")]]))
    except Exception:
        pass
    log_event("user", r["ref_by"], f"Referral ሽልማት: {code} ({pct:g}%) ← {uid}")


def rating_stats():
    r = get("SELECT COUNT(*) n, AVG(stars) a FROM reviews")
    return int(r["n"] or 0), float(r["a"] or 0)


# ════════════════════════════════════════════════════════════════
#  SCREENS (ተጠቃሚ)
# ════════════════════════════════════════════════════════════════
def main_kb(uid):
    rows = [[("🟢 ዶላር ግዛ", "t:buy"), ("🔴 ዶላር ሽጥ", "t:sell")]]
    if SET.get("store_open", True):
        rows.append([(SET.get("store_title") or "🛍 Store", "sh:home", "primary"), ("💱 የዛሬ ዋጋ", "m:rates")])
    else:
        rows.append([("💱 የዛሬ ዋጋ", "m:rates")])
    rows += [
        [("🧮 ካልኩሌተር", "m:calc"), ("👤 መገለጫዬ", "m:me")],
        [("📜 ትዕዛዞቼ", "m:orders"), ("🎁 ጓደኛ ጋብዝ", "m:ref")],
        [("❓ FAQ", "fq:list"), ("📖 እንዴት ይሰራል?", "m:help")],
        [("🆘 ድጋፍ", "m:support")],
    ]
    for s in all_("SELECT id,name FROM services WHERE pin=1 AND enabled=1 ORDER BY id"):
        rows.append([(f"🛒 {s['name']}", f"sv:{s['id']}")])
    pair = []
    for b in all_("SELECT * FROM cbtns WHERE enabled=1 ORDER BY id"):
        pair.append((b["label"], f"cb:{b['id']}" if b["kind"] == "info" else b["content"], "none"))
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    if is_admin(uid):
        rows.append([("⚙️ አድሚን ፓነል", "ad:home"), ("📜 View Logs", "lg:home")])
    return kb(rows)


def home_text(uid=None):
    status = "🟢 ክፍት" if is_open() else "🔴 ዝግ"
    lines = [f"<b>{esc(SET['bot_name'])}</b>\n{LINE}\n{esc(SET['welcome'])}\n", f"📡 አገልግሎት: <b>{status}</b>"]
    w = work_window()
    if w:
        lines.append(f"🕒 የስራ ሰዓት: {w[0]}:00 – {w[1]}:00")
    n, avg = rating_stats()
    done = get("SELECT COUNT(*) n FROM orders WHERE status='completed'")["n"]
    if done >= 5:
        lines.append(f"✅ <b>{done:,}</b> ትዕዛዞች ተጠናቅቀዋል" + (f"  •  ⭐ <b>{avg:.1f}</b> ({n})" if n >= 3 else ""))
    if uid and SET.get("vip_enabled", True):
        t = vip_of(uid)[0]
        lines.append(f"🏅 ደረጃዎ: <b>{esc(t['name'])}</b>" + (f" (+{t['bonus']:g}% ዋጋ)" if t.get("bonus") else ""))
    return "\n".join(lines)


def send_home(chat, uid):
    return send_screen(chat, home_text(uid), main_kb(uid))


def go_home(c):
    uid = c.from_user.id
    STATE.pop(uid, None)
    if c.message.content_type == "photo" and (c.message.chat.id, c.message.message_id) not in SVC_MSGS:
        show(c, home_text(uid), main_kb(uid))
    else:
        SVC_MSGS.discard((c.message.chat.id, c.message.message_id))
        safe_delete(c.message.chat.id, c.message.message_id)
        send_home(c.message.chat.id, uid)


def back_kb(to="m:home", label="🏠 ወደ ዋና"):
    return kb([[(label, to)]])


def cancel_kb():
    return kb([[("❌ ሰርዝ", "x:cancel")]])


def rates_text(uid=None):
    lines = [f"💱 <b>የዛሬ ዋጋ</b>\n{LINE}"]
    b = vip_bonus(uid) if uid else 0
    for name, pl in SET["platforms"].items():
        st = "🟢" if pl["enabled"] else "⛔️"
        buy = eff_rate(uid, pl, "buy") if uid else pl["buy"]
        sell = eff_rate(uid, pl, "sell") if uid else pl["sell"]
        lines.append(
            f"\n{PLAT_EMO.get(name, '🏦')} <b>{name}</b> {st}\n"
            f"🟢 ግዢ: 1$ = <b>{buy:,.2f}</b> {cur()}{trend(pl, 'buy')}\n"
            f"🔴 ሽያጭ: 1$ = <b>{sell:,.2f}</b> {cur()}{trend(pl, 'sell')}\n"
            f"📉 ${pl['min']:g}  —  📈 ${pl['max']:g}"
        )
    if b:
        lines.append(f"\n🏅 <b>VIP ቅናሽዎ ተካቷል: +{b:g}%</b>")
    lines.append("\n<i>ዋጋ በማንኛውም ጊዜ ሊቀየር ይችላል።  🔺 ጨምሯል • 🔻 ቀንሷል</i>")
    return "\n".join(lines)


def order_text(o, admin=False):
    cu = cur()
    kind = "🟢 ግዢ" if o["kind"] == "buy" else "🔴 ሽያጭ"
    lines = [f"🧾 <b>ትዕዛዝ #{o['id']}</b> • {kind}", LINE]
    if admin:
        who = f'<a href="tg://user?id={o["user_id"]}">{esc(o["name"] or "—")}</a>'
        if o["username"]:
            who += f" @{esc(o['username'])}"
        lines.append(f"👤 {who} (<code>{o['user_id']}</code>)")
        t = vip_of(o["user_id"])[0]
        lines.append(f"🏅 {esc(t['name'])}")
    lines += [
        f"🏦 Platform: <b>{esc(o['platform'])}</b>",
        f"🆔 UID: <code>{esc(o['puid'])}</code>",
        f"💵 መጠን: <b>${o['amount']:,.2f}</b>",
        f"💱 ዋጋ: {o['rate']:,.2f} {cu}",
        f"💰 ጠቅላላ: <b>{o['total']:,.2f} {cu}</b>",
        f"💳 መንገድ: {esc(o['method'])}",
    ]
    if o["account"]:
        lines.append(f"🔢 አካውንት: <code>{esc(o['account'])}</code>")
    lines.append(f"📌 ሁኔታ: <b>{STATUS.get(o['status'], o['status'])}</b>")
    if o["note"]:
        lines.append(f"📝 ማስታወሻ: {esc(o['note'])}")
    lines.append(f"🕒 {o['created']}")
    if admin and o["status"] == "pending":
        hint = ("➡️ ብሩን ተቀብለዋል? ዶላሩን ወደ ተጠቃሚው UID ይላኩ።" if o["kind"] == "buy"
                else "➡️ ዶላሩን ተቀብለዋል? ብሩን ወደ ተጠቃሚው አካውንት ይላኩ።")
        lines.append(f"\n{hint}")
    return "\n".join(lines)


def admin_order_kb(oid):
    return kb([[("✅ አጽድቅ", f"a:ok:{oid}"), ("❌ ውድቅ", f"a:no:{oid}")]])


def get_order(oid):
    return get("SELECT * FROM orders WHERE id=?", (oid,))


def profile_screen(uid):
    u = get("SELECT * FROM users WHERE id=?", (uid,))
    tier, vol, nxt = vip_of(uid)
    n, _ = user_stats(uid)
    sn = get("SELECT COUNT(*) n FROM sorders WHERE user_id=? AND status='completed'", (uid,))["n"]
    refs = get("SELECT COUNT(*) n FROM users WHERE ref_by=?", (uid,))["n"]
    lines = [f"👤 <b>መገለጫዬ</b>\n{LINE}",
             f"🆔 ID: <code>{uid}</code>",
             f"📅 የተቀላቀሉበት: {esc((u['joined'] if u else '')[:10])}",
             f"🏅 ደረጃ: <b>{esc(tier['name'])}</b>" + (f"  (+{tier['bonus']:g}% የተሻለ ዋጋ)" if tier.get("bonus") else ""),
             f"📈 ጠቅላላ ግብይት: <b>${vol:,.2f}</b> • {n} ትዕዛዝ",
             f"🛍 Store: <b>{sn}</b> ትዕዛዝ • 👥 የጋበዟቸው: <b>{refs}</b>"]
    if nxt and SET.get("vip_enabled", True):
        span = max(1, nxt["min"] - tier["min"])
        lines.append(f"\n🎯 ወደ {esc(nxt['name'])}: {bar((vol - tier['min']) / span)}  "
                     f"<b>${max(0, nxt['min'] - vol):,.0f}</b> ቀርቷል")
    elif SET.get("vip_enabled", True):
        lines.append("\n👑 ከፍተኛው ደረጃ ላይ ደርሰዋል!")
    return "\n".join(lines), kb([[("📜 ትዕዛዞቼ", "m:orders"), ("🎁 ጓደኛ ጋብዝ", "m:ref")], [("🏠 ወደ ዋና", "m:home")]])


def ref_screen(uid):
    if not SET.get("ref_enabled", True):
        return "🎁 Referral ለጊዜው ዝግ ነው።", back_kb()
    link = f"https://t.me/{bot_username()}?start=ref_{uid}"
    n = get("SELECT COUNT(*) n FROM users WHERE ref_by=?", (uid,))["n"]
    paid = get("SELECT COUNT(*) n FROM users WHERE ref_by=? AND ref_paid=1", (uid,))["n"]
    cps = all_("SELECT * FROM coupons WHERE owner=? AND enabled=1 AND used<max_uses ORDER BY created DESC LIMIT 5", (uid,))
    lines = [f"🎁 <b>ጓደኛ ጋብዝ — ኩፖን ያግኙ</b>\n{LINE}",
             f"ጓደኛዎ በሊንክዎ ገብቶ የመጀመሪያ ግብይቱን ሲያጠናቅቅ <b>{float(SET.get('ref_pct', 10)):g}% የ Store ኩፖን</b> ያገኛሉ።\n",
             f"🔗 ሊንክዎ:\n<code>{link}</code>\n",
             f"👥 የጋበዙት: <b>{n}</b>  •  ✅ የተሳካ: <b>{paid}</b>"]
    if cps:
        lines.append("\n🎟 <b>ያልተጠቀሙባቸው ኩፖኖች:</b>")
        lines += [f"• <code>{c_['code']}</code> — {c_['pct']:g}%" for c_ in cps]
    share = f"https://t.me/share/url?url={link}&text=" + "💎 P2P Exchange — ዶላር በፍጥነትና በታማኝነት!"
    return "\n".join(lines), kb([[("📤 ሊንኩን አጋራ", share, "success")], [("🏠 ወደ ዋና", "m:home")]])


def calc_screen(uid, amt=None):
    if amt is None:
        return (f"🧮 <b>ካልኩሌተር</b>\n{LINE}\nየዶላር መጠን ይላኩ (ለምሳሌ <code>50</code>) 👇",
                kb([[("🏠 ወደ ዋና", "m:home")]]))
    lines = [f"🧮 <b>${amt:,.2f}</b> ዋጋ\n{LINE}"]
    for n, pl in SET["platforms"].items():
        if not pl["enabled"]:
            continue
        b, s = eff_rate(uid, pl, "buy"), eff_rate(uid, pl, "sell")
        lines.append(f"\n{PLAT_EMO.get(n, '🏦')} <b>{n}</b>\n🟢 ለመግዛት: <b>{amt * b:,.2f}</b> {cur()}\n"
                     f"🔴 ለመሸጥ: <b>{amt * s:,.2f}</b> {cur()} ያገኛሉ")
    lines.append("\n<i>ሌላ መጠን ይላኩ ወይም ይቀጥሉ 👇</i>")
    return "\n".join(lines), kb([[("🟢 ዶላር ግዛ", "t:buy"), ("🔴 ዶላር ሽጥ", "t:sell")], [("🏠 ወደ ዋና", "m:home")]])


def support_screen(uid):
    n = get("SELECT COUNT(*) n FROM tickets WHERE user_id=? AND status='open'", (uid,))["n"]
    text = (f"🆘 <b>ድጋፍ</b>\n{LINE}\nጥያቄ ወይም ችግር ካለ ትኬት ይክፈቱ — አድሚን እዚሁ ቦት ውስጥ ይመልስልዎታል።\n"
            f"ወይም በቀጥታ: {esc(SET['support'])}")
    rows = [[("✉️ አዲስ ትኬት ክፈት", "tk:new", "success")],
            [(f"🎫 ትኬቶቼ ({n})", "tk:list"), ("❓ FAQ", "fq:list")],
            [("🏠 ወደ ዋና", "m:home")]]
    return text, kb(rows)


def ticket_text(t, admin=False):
    head = f"🎫 <b>ትኬት #{t['id']}</b> • {'🟢 ክፍት' if t['status'] == 'open' else '🔒 ዝግ'}\n{LINE}\n"
    if admin:
        head += (f"👤 <a href=\"tg://user?id={t['user_id']}\">{esc(t['name'] or '—')}</a> "
                 f"(<code>{t['user_id']}</code>)\n\n")
    th = t["thread"] or ""
    return head + esc(th[-2600:])


def faq_screen():
    items = all_("SELECT * FROM faq ORDER BY id")
    if not items:
        return f"❓ <b>FAQ</b>\n{LINE}\nለጊዜው ምንም የለም።", back_kb()
    rows = [[(f"❓ {short(f['q'], 45)}", f"fq:v:{f['id']}", "primary")] for f in items]
    rows.append([("🏠 ወደ ዋና", "m:home")])
    return f"❓ <b>ተደጋጋሚ ጥያቄዎች</b>\n{LINE}\nጥያቄ ይምረጡ 👇", kb(rows)


def ask_review(uid, kind, oid):
    rows = [[(f"{i}⭐", f"rv:{kind}:{oid}:{i}", "primary") for i in range(1, 6)]]
    try:
        send(uid, f"⭐ <b>አገልግሎታችንን ይገምግሙ</b>\n{LINE}\nትዕዛዝ {'#S' if kind == 's' else '#'}{oid} እንዴት ነበር?", kb(rows))
    except Exception:
        pass


# ════════════════════════════════════════════════════════════════
#  STORE — ተጠቃሚ ክፍል
# ════════════════════════════════════════════════════════════════
def get_svc(i):
    return get("SELECT * FROM services WHERE id=?", (i,))


def get_cat(i):
    return get("SELECT * FROM categories WHERE id=?", (i,))


def get_sorder(i):
    return get("SELECT * FROM sorders WHERE id=?", (i,))


def usd_rate():
    try:
        return float(SET.get("store_usd_rate", 160)) or 160.0
    except Exception:
        return 160.0


def price_text(s):
    if s["price"] <= 0:
        return "🆓 ነጻ"
    if s["cur"] == "USD":
        return f"${s['price']:,.2f} (≈ {s['price'] * usd_rate():,.0f} {cur()})"
    return f"{s['price']:,.2f} {esc(s['cur'])}"


def price_short(s):
    if s["price"] <= 0:
        return "ነጻ"
    return f"${s['price']:g}" if s["cur"] == "USD" else f"{s['price']:g} {s['cur']}"


def quote(s, kind, pct=0.0):
    p = float(s["price"]) * (1 - pct / 100.0)
    if kind == "bank":
        return (round(p * usd_rate(), 2) if s["cur"] == "USD" else round(p, 2)), cur()
    return (round(p, 2) if s["cur"] == "USD" else round(p / usd_rate(), 2)), "USD"


def svc_text(s):
    if s["stock"] < 0:
        stock = ""
    elif s["stock"] > 0:
        stock = f"\n📊 ስቶክ: <b>{s['stock']}</b>" + (" 🔥 የቀረው ጥቂት!" if s["stock"] <= 3 else "")
    else:
        stock = "\n⛔️ <b>ተሽጧል</b>"
    d = f"{esc(s['descr'])}\n\n" if s["descr"] else "\n"
    return f"🛍 <b>{esc(s['name'])}</b>\n{LINE}\n{d}💰 ዋጋ: <b>{price_text(s)}</b>{stock}"


def send_svc(chat, s, text, markup):
    if s["photo"]:
        try:
            msg = bot.send_photo(chat, s["photo"], caption=text, reply_markup=markup, parse_mode="HTML")
            SVC_MSGS.add((chat, msg.message_id))
            return msg
        except Exception:
            log.exception("የአገልግሎት ፎቶ መላክ አልተቻለም")
    return send_screen(chat, text, markup)


def store_home():
    title = esc(SET.get("store_title") or "🛍 Store")
    if not SET.get("store_open", True):
        return f"<b>{title}</b>\n{LINE}\n🔴 Store ለጊዜው ዝግ ነው።", back_kb()
    cats = all_("SELECT c.* FROM categories c WHERE c.enabled=1 AND EXISTS("
                "SELECT 1 FROM services s WHERE s.cat_id=c.id AND s.enabled=1) ORDER BY c.id")
    rows = [[(f"📂 {c['name']}", f"sc:{c['id']}")] for c in cats]
    text = f"<b>{title}</b>\n{LINE}\n{esc(SET.get('store_welcome', ''))}"
    if not cats:
        text += "\n\n<i>ለጊዜው የሚገኝ አገልግሎት የለም።</i>"
    rows.append([("📦 የStore ትዕዛዞቼ", "so:list")])
    rows.append([("🏠 ወደ ዋና", "m:home")])
    return text, kb(rows)


def pay_options():
    rows = []
    for i, mt in enumerate(SET["methods"]):
        rows.append([(f"🏦 {mt['name']}", f"sp:b:{i}")])
    for i, w in enumerate(SET.get("wallets", [])):
        if w.get("enabled", True):
            rows.append([(f"🪙 {w['coin']} • {w['network']}", f"sp:w:{i}")])
    return rows


def pay_screen(s, st):
    pct = float(st.get("pct", 0) or 0)
    ptxt = price_text(s)
    if pct:
        ptxt = f"<s>{price_text(s)}</s> → <b>-{pct:g}%</b> 🎟 <code>{esc(st['coupon'])}</code>"
    rows = pay_options()
    if pct:
        rows.append([("🗑 ኩፖን አስወግድ", "cp:rm")])
    else:
        rows.append([("🎟 ኩፖን አለኝ", "cp:ask")])
    rows.append([("❌ ሰርዝ", "x:cancel")])
    text = f"🛍 <b>{esc(s['name'])}</b>\n{LINE}\n💰 ዋጋ: {ptxt}\n\n💳 የክፍያ መንገድ ይምረጡ 👇"
    return text, kb(rows)


def store_next(u, chat, st, c=None):
    s = get_svc(st["sid"])
    if not s:
        STATE.pop(u.id, None)
        return send(chat, "⛔️ አገልግሎቱ አይገኝም።", back_kb())
    if s["price"] <= 0:
        STATE.pop(u.id, None)
        return create_sorder(u, chat, st, "", "")
    if not pay_options():
        STATE.pop(u.id, None)
        t = "⚠️ የክፍያ መንገድ ገና አልተዘጋጀም። ድጋፍን ያነጋግሩ።"
        return show(c, t, back_kb()) if c else send(chat, t, back_kb())
    st["step"] = "s_pay"
    text, mk = pay_screen(s, st)
    return show(c, text, mk) if c else send(chat, text, mk)


def sorder_text(o, admin=False):
    lines = [f"🛍 <b>ትዕዛዝ #S{o['id']}</b>", LINE]
    if admin:
        who = f'<a href="tg://user?id={o["user_id"]}">{esc(o["name"] or "—")}</a>'
        if o["username"]:
            who += f" @{esc(o['username'])}"
        lines.append(f"👤 {who} (<code>{o['user_id']}</code>)")
    lines.append(f"📦 አገልግሎት: <b>{esc(o['service_name'])}</b>")
    if o["input"]:
        lines.append(f"✍️ መረጃ: <code>{esc(o['input'])}</code>")
    if o["pay_kind"] and o["pay_kind"] != "free":
        lines.append(f"💳 {esc(o['pay_label'])}")
        lines.append(f"💰 መጠን: <b>{o['amount']:,.2f} {esc(o['unit'])}</b>")
    if o["coupon"]:
        lines.append(f"🎟 ኩፖን: <code>{esc(o['coupon'])}</code> (-{o['disc_pct']:g}%)")
    if o["txid"]:
        lines.append(f"🔗 TXID: <code>{esc(o['txid'])}</code>")
    lines.append(f"📌 ሁኔታ: <b>{STATUS.get(o['status'], o['status'])}</b>")
    if o["note"]:
        lines.append(f"📝 ማስታወሻ: {esc(o['note'])}")
    if o["status"] == "completed" and o["delivery"]:
        lines.append(f"📦 ርክክብ: {esc(o['delivery'])}")
    lines.append(f"🕒 {o['created']}")
    return "\n".join(lines)


def admin_sorder_kb(oid):
    return kb([[("✅ አጽድቅ / አስረክብ", f"sa:ok:{oid}"), ("❌ ውድቅ", f"sa:no:{oid}")]])


def send_proof(chat, o, text, markup=None):
    if o["proof"]:
        try:
            return bot.send_photo(chat, o["proof"], caption=text, reply_markup=markup, parse_mode="HTML")
        except Exception:
            pass
    return send(chat, text, markup)


def create_sorder(u, chat, st, proof, txid):
    s = get_svc(st["sid"])
    if not s or s["stock"] == 0:
        return send(chat, "⛔️ ይቅርታ፣ አገልግሎቱ አሁን አይገኝም።", back_kb())
    name = ((u.first_name or "") + (" " + u.last_name if u.last_name else "")).strip()
    code, pct = st.get("coupon", ""), float(st.get("pct", 0) or 0)
    if code:  # እንደገና ማረጋገጥ
        r, err = coupon_check(code, u.id)
        if err:
            code, pct = "", 0.0
        else:
            run("UPDATE coupons SET used=used+1 WHERE code=?", (code,))
    cu = run(
        "INSERT INTO sorders(user_id,username,name,service_id,service_name,input,pay_kind,pay_label,pay_detail,"
        "amount,unit,proof,txid,status,created,coupon,disc_pct) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (u.id, u.username or "", name, s["id"], s["name"], st.get("input", ""),
         st.get("pay_kind", "free"), st.get("pay_label", ""), st.get("pay_detail", ""),
         st.get("amount", 0), st.get("unit", ""), proof or "", txid or "", "pending", now_str(), code, pct))
    oid = cu.lastrowid
    o = get_sorder(oid)
    send(chat, f"✅ <b>ትዕዛዝ #S{oid} ተቀብለናል!</b>\n{LINE}\nአድሚን እያረጋገጠ ነው፤ ሲጨርስ መልዕክት ይደርስዎታል። ⏳\n\n"
               f"{sorder_text(o)}", kb([[("📦 የStore ትዕዛዞቼ", "so:list"), ("🏠 ዋና", "m:home")]]))
    notify_admins("🔔 <b>አዲስ Store ትዕዛዝ!</b>\n" + sorder_text(o, admin=True), admin_sorder_kb(oid), o["proof"] or None)
    log_event("store", u.id, f"አዲስ Store ትዕዛዝ #S{oid}: {s['name']} • {st.get('amount', 0)} {st.get('unit', '')}")
    log_channel_send("🔔 Store\n" + sorder_text(o, admin=True), o["proof"] or None)


def finalize_s_ok(oid, admin_id, text, photo, ref=None):
    cu = run("UPDATE sorders SET status='completed', handled_by=?, handled_at=? WHERE id=? AND status='pending'",
             (admin_id, now_str(), oid))
    if cu.rowcount == 0:
        return send(admin_id, f"ℹ️ ትዕዛዝ #S{oid} ቀድሞ ተስተናግዷል።")
    o = get_sorder(oid)
    s = get_svc(o["service_id"])
    body = text or (s["delivery"] if s and s["delivery"] else "ትዕዛዝዎ ተጠናቅቋል።")
    run("UPDATE sorders SET delivery=? WHERE id=?", (body, oid))
    if s:
        run("UPDATE services SET stock=stock-1 WHERE id=? AND stock>0", (s["id"],))
    msg = (f"🎉 <b>ትዕዛዝ #S{oid} ተጠናቅቋል!</b>\n{LINE}\n📦 {esc(o['service_name'])}\n\n{esc(body)}\n\n"
           f"ስለተጠቀሙን እናመሰግናለን! 🙏")
    try:
        if photo:
            try:
                bot.send_photo(o["user_id"], photo, caption=msg, parse_mode="HTML")
            except Exception:
                send(o["user_id"], msg)
                bot.send_photo(o["user_id"], photo)
        else:
            send(o["user_id"], msg)
        ask_review(o["user_id"], "s", oid)
    except Exception:
        send(admin_id, "⚠️ ለተጠቃሚው መልዕክት መላክ አልተቻለም (ቦቱን አግዷል ሊሆን ይችላል)።")
    send(admin_id, f"✅ ትዕዛዝ #S{oid} ተጠናቅቋል።")
    o = get_sorder(oid)
    refresh_msg(ref, "🔔 " + sorder_text(o, admin=True))
    log_event("store", admin_id, f"Store ትዕዛዝ #S{oid} ጸድቋል ({o['service_name']})")
    reward_referrer(o["user_id"])


def finalize_s_no(oid, admin_id, reason, ref=None):
    cu = run("UPDATE sorders SET status='rejected', note=?, handled_by=?, handled_at=? WHERE id=? AND status='pending'",
             (reason, admin_id, now_str(), oid))
    if cu.rowcount == 0:
        return send(admin_id, f"ℹ️ ትዕዛዝ #S{oid} ቀድሞ ተስተናግዷል።")
    o = get_sorder(oid)
    if o["coupon"]:  # ኩፖኑ ይመለሳል
        run("UPDATE coupons SET used=MAX(0,used-1) WHERE code=?", (o["coupon"],))
    text = (f"❌ <b>ትዕዛዝ #S{oid} ውድቅ ተደርጓል</b>\n{LINE}\n"
            + (f"📝 ምክንያት: {esc(reason)}\n\n" if reason else "\n")
            + f"ጥያቄ ካለዎት ድጋፍን ያነጋግሩ: {esc(SET['support'])}")
    try:
        send(o["user_id"], text)
    except Exception:
        send(admin_id, "⚠️ ለተጠቃሚው መልዕክት መላክ አልተቻለም።")
    send(admin_id, f"❌ ትዕዛዝ #S{oid} ውድቅ ተደርጓል።")
    refresh_msg(ref, "🔔 " + sorder_text(o, admin=True))
    log_event("store", admin_id, f"Store ትዕዛዝ #S{oid} ውድቅ ({o['service_name']}) {reason}")


# ════════════════════════════════════════════════════════════════
#  SCREENS (አድሚን)
# ════════════════════════════════════════════════════════════════
TEXT_KEYS = [
    ("bot_name", "🏷 የቦት ስም"),
    ("welcome", "👋 የእንኳን ደህና መጡ ጽሑፍ"),
    ("howto", "📖 የአጠቃቀም ጽሑፍ"),
    ("support", "🆘 የድጋፍ አድራሻ"),
    ("currency", "💱 የገንዘብ ስም (ETB)"),
    ("max_pending", "⏳ ከፍተኛ የሚጠባበቁ ትዕዛዞች/ተጠቃሚ"),
    ("daily_limit", "📏 ዕለታዊ ገደብ $ በተጠቃሚ (0 = የለም)"),
    ("work_hours", "🕒 የስራ ሰዓት (ለምሳሌ 8-23 • - = 24 ሰዓት)"),
    ("remind_min", "⏰ የዘገየ ትዕዛዝ አስታዋሽ (ደቂቃ)"),
    ("report_hour", "🗞 የዕለት ሪፖርት ሰዓት (0-23)"),
    ("ref_pct", "🎁 የጋባዥ ኩፖን ቅናሽ %"),
    ("log_channel", "📣 Log ቻናል ID"),
    ("store_title", "🛍 የStore ቁልፍ ስም"),
    ("store_welcome", "🛍 የStore ማስተዋወቂያ ጽሑፍ"),
    ("store_usd_rate", "💲 1$ = ? ብር (ለStore ልወጣ)"),
]
NUM_MIN = {"max_pending": 1, "remind_min": 1, "report_hour": 0, "ref_pct": 1}
NUM_MAX = {"report_hour": 23, "ref_pct": 90}
FLOAT_MIN = {"store_usd_rate": 0.0001, "daily_limit": 0.0}
FEATURES = [("vip_enabled", "🏅 VIP ደረጃዎች"), ("ref_enabled", "🎁 Referral"), ("backup_enabled", "💾 ራስ-ሰር Backup")]


def pending_counts():
    return (get("SELECT COUNT(*) n FROM orders WHERE status='pending'")["n"],
            get("SELECT COUNT(*) n FROM sorders WHERE status='pending'")["n"],
            get("SELECT COUNT(*) n FROM tickets WHERE status='open'")["n"])


def admin_home():
    pend, spend, tk = pending_counts()
    opened = is_open()
    toggle = ("🔴 አገልግሎት ዝጋ" if SET["service_open"] else "🟢 አገልግሎት ክፈት")
    text = (f"⚙️ <b>አድሚን ፓነል</b>\n{LINE}\n"
            f"ሁሉንም ቅንብር ከዚህ ይቀይሩ — ኮድ መንካት አያስፈልግም።\n\n"
            f"⏳ P2P በመጠባበቅ ላይ: <b>{pend}</b>\n"
            f"🛍 Store በመጠባበቅ ላይ: <b>{spend}</b>\n"
            f"🎫 ክፍት ትኬቶች: <b>{tk}</b>\n"
            f"📡 አገልግሎት አሁን: <b>{'🟢 ክፍት' if opened else '🔴 ዝግ'}</b>")
    if not SET.get("banner_file_id"):
        text += "\n\n🖼 <i>ባነር ገና አልተጨመረም — «🖼 ባነር» ተጭነው ፎቶ ይላኩ።</i>"
    rows = [
        [(f"⏳ P2P ትዕዛዞች ({pend})", "ol:p:pending:0", "success"), (f"🛍 Store ({spend})", "sm:home")],
        [(f"🎫 ትኬቶች ({tk})", "ta:l:open:0"), ("📊 ስታቲስቲክስ", "ad:stats")],
        [("💱 ዋጋ • ገደብ • UID", "ad:plat"), ("💳 የክፍያ መንገዶች", "ad:methods")],
        [("🪙 Crypto Wallets", "wl:home"), ("🎟 ኩፖኖች", "cu:home")],
        [("👥 ተጠቃሚዎች", "us:l:0"), ("🔎 ትዕዛዝ ፈልግ", "ol:find")],
        [("🔘 Custom Buttons", "cm:home"), ("❓ FAQ", "fa:home")],
        [("📢 ብሮድካስት", "ad:bc"), ("🚫 Ban / Unban", "ad:ban")],
        [("🖼 ባነር", "ad:banner"), ("✏️ ጽሑፎች እና ቅንብሮች", "ad:texts")],
        [("🏅 ባህሪያት On/Off", "ad:feat"), ("📜 View Logs", "lg:home")],
        [("💾 Backup • Export", "ex:home"), ("👑 አድሚኖች", "ad:admins")],
        [(toggle, "ad:svc")],
        [("🏠 ወደ ዋና", "m:home")],
    ]
    return text, kb(rows)


def plat_list():
    rows = [[(f"{PLAT_EMO.get(n, '🏦')} {n} {'🟢' if p['enabled'] else '⛔️'}", f"ad:pl:{n}", "primary")]
            for n, p in SET["platforms"].items()]
    rows.append([("⬅️ ተመለስ", "ad:home")])
    return "💱 <b>Platform ይምረጡ</b>", kb(rows)


def plat_detail(n):
    p = SET["platforms"][n]
    text = (f"{PLAT_EMO.get(n, '🏦')} <b>{n}</b> • {'🟢 ክፍት' if p['enabled'] else '⛔️ ዝግ'}\n{LINE}\n"
            f"🆔 የእኛ UID: <code>{esc(p['uid'])}</code>\n"
            f"🟢 ግዢ ዋጋ: <b>{p['buy']:,.2f}</b> {cur()}{trend(p, 'buy')}\n"
            f"🔴 ሽያጭ ዋጋ: <b>{p['sell']:,.2f}</b> {cur()}{trend(p, 'sell')}\n"
            f"📉 ዝቅተኛ: <b>${p['min']:g}</b>\n"
            f"📈 ከፍተኛ: <b>${p['max']:g}</b>")
    rows = [
        [("🟢 ግዢ ዋጋ", f"ep:{n}:buy"), ("🔴 ሽያጭ ዋጋ", f"ep:{n}:sell")],
        [("📉 ዝቅተኛ", f"ep:{n}:min"), ("📈 ከፍተኛ", f"ep:{n}:max")],
        [("🆔 የእኛ UID", f"ep:{n}:uid")],
        [("⛔️ ዝጋ" if p["enabled"] else "🟢 ክፈት", f"ad:tog:{n}")],
        [("⬅️ ተመለስ", "ad:plat")],
    ]
    return text, kb(rows)


def methods_screen():
    lines = [f"💳 <b>የክፍያ መንገዶች (ባንክ / Telebirr)</b>\n{LINE}"]
    rows = []
    for i, m in enumerate(SET["methods"]):
        lines.append(f"{i + 1}. <b>{esc(m['name'])}</b> — <code>{esc(m['account'])}</code> ({esc(m['holder'])})")
        rows.append([(f"🗑 {m['name']} ሰርዝ", f"ad:mdel:{i}")])
    if not SET["methods"]:
        lines.append("ምንም የለም።")
    rows.append([("➕ አዲስ ጨምር", "ad:madd")])
    rows.append([("⬅️ ተመለስ", "ad:home")])
    return "\n".join(lines), kb(rows)


def texts_screen():
    lines = [f"✏️ <b>ጽሑፎች እና ቅንብሮች</b>\n{LINE}"]
    rows = []
    for key, label in TEXT_KEYS:
        lines.append(f"{label}: <i>{esc(short(SET.get(key, ''), 35)) or '—'}</i>")
        rows.append([(label, f"ed:{key}", "primary")])
    rows.append([("⬅️ ተመለስ", "ad:home")])
    return "\n".join(lines), kb(rows)


def features_screen():
    lines = [f"🏅 <b>ባህሪያት On / Off</b>\n{LINE}"]
    rows = []
    for key, label in FEATURES:
        on = SET.get(key, True)
        lines.append(f"{'🟢' if on else '⛔️'} {label}")
        rows.append([(f"{'🟢' if on else '⛔️'} {label}", f"ad:ft:{key}")])
    rows.append([("⬅️ ተመለስ", "ad:home")])
    return "\n".join(lines), kb(rows)


def admins_screen():
    lines = [f"👥 <b>አድሚኖች</b>\n{LINE}", "👑 ባለቤቶች (በ bot.py / OWNERS ውስጥ):"]
    lines += [f"• <code>{a}</code>" for a in OWNERS]
    rows = []
    extra = SET.get("extra_admins", [])
    if extra:
        lines.append("\n🛡 ተጨማሪ አድሚኖች:")
        for a in extra:
            lines.append(f"• <code>{a}</code>")
            rows.append([(f"🗑 {a} አስወግድ", f"ad:adel:{a}")])
    rows.append([("➕ አድሚን ጨምር", "ad:aadd")])
    rows.append([("⬅️ ተመለስ", "ad:home")])
    return "\n".join(lines), kb(rows)


# ──────────── 📊 Analytics ────────────
def day_bars(days=7):
    data = []
    for i in range(days - 1, -1, -1):
        day = time.strftime("%Y-%m-%d", eat_struct(time.time() - i * 86400))
        r = get("SELECT COALESCE(SUM(amount),0) a, COUNT(*) n FROM orders WHERE status='completed' AND created LIKE ?",
                (day + "%",))
        data.append((day[5:], float(r["a"]), r["n"]))
    mx = max([d[1] for d in data] + [1])
    out = []
    for d, a, n in data:
        k = int(round(a / mx * 10))
        out.append(f"<code>{d}</code> {'█' * k}{'░' * (10 - k)} <b>${a:,.0f}</b> ({n})")
    return out


def avg_completion_min():
    rows = all_("SELECT created, handled_at FROM orders WHERE status='completed' AND handled_at IS NOT NULL "
                "ORDER BY id DESC LIMIT 100")
    ds = []
    for r in rows:
        try:
            a = calendar.timegm(time.strptime(r["created"], "%Y-%m-%d %H:%M:%S"))
            b = calendar.timegm(time.strptime(r["handled_at"], "%Y-%m-%d %H:%M:%S"))
            if b >= a:
                ds.append((b - a) / 60)
        except Exception:
            pass
    return sum(ds) / len(ds) if ds else 0


def stats_text():
    users = get("SELECT COUNT(*) n FROM users")["n"]
    new_t = get("SELECT COUNT(*) n FROM users WHERE joined LIKE ?", (today_str() + "%",))["n"]
    new_w = get("SELECT COUNT(*) n FROM users WHERE joined >= ?",
                (time.strftime("%Y-%m-%d", eat_struct(time.time() - 6 * 86400)),))["n"]
    tday = get("SELECT COUNT(*) n FROM orders WHERE created LIKE ?", (today_str() + "%",))["n"]
    by = {r["status"]: r["n"] for r in all_("SELECT status, COUNT(*) n FROM orders GROUP BY status")}
    n_rev, avg = rating_stats()
    lines = [f"📊 <b>ስታቲስቲክስ</b>\n{LINE}",
             f"👥 ተጠቃሚዎች: <b>{users}</b>  (ዛሬ +{new_t} • 7 ቀን +{new_w})",
             f"📅 የዛሬ P2P ትዕዛዞች: <b>{tday}</b>",
             f"⏳ {by.get('pending', 0)} • ✅ {by.get('completed', 0)} • ❌ {by.get('rejected', 0)} • 🚫 {by.get('cancelled', 0)}",
             f"⚡️ አማካይ የማጠናቀቂያ ጊዜ: <b>{avg_completion_min():.0f} ደቂቃ</b>",
             f"⭐ አማካይ ግምገማ: <b>{avg:.2f}</b> ({n_rev})" if n_rev else "⭐ ግምገማ: —",
             "\n<b>📈 የመጨረሻ 7 ቀን (የተጠናቀቁ $):</b>"]
    lines += day_bars(7)
    lines.append("\n<b>የተጠናቀቁ P2P:</b>")
    for r in all_("SELECT kind, platform, COUNT(*) n, SUM(amount) a, SUM(total) t FROM orders "
                  "WHERE status='completed' GROUP BY kind, platform"):
        k = "🟢 ግዢ" if r["kind"] == "buy" else "🔴 ሽያጭ"
        lines.append(f"{k} {r['platform']}: {r['n']} • ${r['a']:,.2f} • {r['t']:,.2f} {cur()}")
    top = all_("SELECT o.user_id, u.name, SUM(o.amount) a, COUNT(*) n FROM orders o LEFT JOIN users u ON u.id=o.user_id "
               "WHERE o.status='completed' GROUP BY o.user_id ORDER BY a DESC LIMIT 5")
    if top:
        lines.append("\n<b>🏆 Top ተጠቃሚዎች:</b>")
        for i, r in enumerate(top, 1):
            lines.append(f"{i}. {esc(short(r['name'] or '—', 18))} <code>{r['user_id']}</code> — ${r['a']:,.0f} ({r['n']})")
    sby = {r["status"]: r["n"] for r in all_("SELECT status, COUNT(*) n FROM sorders GROUP BY status")}
    lines.append(f"\n<b>🛍 Store:</b>\n⏳ {sby.get('pending', 0)} • ✅ {sby.get('completed', 0)} • ❌ {sby.get('rejected', 0)}")
    for r in all_("SELECT unit, COUNT(*) n, SUM(amount) a FROM sorders "
                  "WHERE status='completed' AND pay_kind!='free' GROUP BY unit"):
        lines.append(f"💰 {r['n']} ትዕዛዝ • {r['a']:,.2f} {esc(r['unit'])}")
    refs = get("SELECT COUNT(*) n FROM users WHERE ref_by>0")["n"]
    lines.append(f"\n🎁 በ Referral የመጡ: <b>{refs}</b>")
    return "\n".join(lines)


def daily_report_text():
    t = today_str() + "%"
    r = get("SELECT COUNT(*) n, COALESCE(SUM(amount),0) a, COALESCE(SUM(total),0) tt FROM orders "
            "WHERE status='completed' AND handled_at LIKE ?", (t,))
    buy = get("SELECT COALESCE(SUM(amount),0) a FROM orders WHERE status='completed' AND kind='buy' AND handled_at LIKE ?", (t,))["a"]
    sell = get("SELECT COALESCE(SUM(amount),0) a FROM orders WHERE status='completed' AND kind='sell' AND handled_at LIKE ?", (t,))["a"]
    new_o = get("SELECT COUNT(*) n FROM orders WHERE created LIKE ?", (t,))["n"]
    new_u = get("SELECT COUNT(*) n FROM users WHERE joined LIKE ?", (t,))["n"]
    s = get("SELECT COUNT(*) n FROM sorders WHERE status='completed' AND handled_at LIKE ?", (t,))["n"]
    pend, spend, tk = pending_counts()
    return (f"🗞 <b>የዕለት ሪፖርት • {today_str()}</b>\n{LINE}\n"
            f"🆕 አዲስ ተጠቃሚ: <b>{new_u}</b> • አዲስ P2P ትዕዛዝ: <b>{new_o}</b>\n"
            f"✅ የተጠናቀቁ P2P: <b>{r['n']}</b> • ${r['a']:,.2f} • {r['tt']:,.2f} {cur()}\n"
            f"🟢 ግዢ ${buy:,.2f} • 🔴 ሽያጭ ${sell:,.2f}\n"
            f"🛍 የተጠናቀቁ Store: <b>{s}</b>\n\n"
            f"⏳ አሁንም በመጠባበቅ: P2P <b>{pend}</b> • Store <b>{spend}</b> • 🎫 <b>{tk}</b>")


# ──────────── Logs screens ────────────
def logs_home(uid):
    total = get("SELECT COUNT(*) n FROM logs")["n"]
    text = f"📜 <b>Logs</b>\n{LINE}\nጠቅላላ ዝርዝር: <b>{total}</b>\nየሚፈልጉትን ይምረጡ 👇"
    rows = [
        [("📋 ሁሉም", "lg:v:all:0"), ("🧾 P2P", "lg:v:p2p:0")],
        [("🛍 Store", "lg:v:store:0"), ("⚙️ Admin", "lg:v:admin:0")],
        [("👤 Users", "lg:v:user:0"), ("⚠️ Errors", "lg:v:error:0")],
        [("🎫 Tickets", "lg:v:ticket:0"), ("🔎 በ User ID ፈልግ", "lg:find")],
        [("📥 አውርድ (.txt)", "lg:dl")],
    ]
    if is_owner(uid):
        rows.append([("🗑 Logs አጽዳ", "lg:clr")])
    rows.append([("⬅️ ተመለስ", "ad:home")])
    return text, kb(rows)


def logs_view(cat, page, uid_filter=None):
    where, args = [], []
    if cat != "all":
        where.append("cat=?")
        args.append(cat)
    if uid_filter:
        where.append("uid=?")
        args.append(uid_filter)
    w = (" WHERE " + " AND ".join(where)) if where else ""
    total = get(f"SELECT COUNT(*) n FROM logs{w}", args)["n"]
    pages = max(1, (total + LOG_PAGE - 1) // LOG_PAGE)
    page = max(0, min(page, pages - 1))
    rows_db = all_(f"SELECT * FROM logs{w} ORDER BY id DESC LIMIT ? OFFSET ?", args + [LOG_PAGE, page * LOG_PAGE])
    title = f"👤 <code>{uid_filter}</code>" if uid_filter else {
        "all": "📋 ሁሉም", "p2p": "🧾 P2P", "store": "🛍 Store", "admin": "⚙️ Admin",
        "user": "👤 Users", "error": "⚠️ Errors", "ticket": "🎫 Tickets"}.get(cat, cat)
    lines = [f"📜 <b>Logs</b> • {title}\n{LINE}"]
    if not rows_db:
        lines.append("ምንም ዝርዝር የለም።")
    for r in rows_db:
        lines.append(f"{LOG_CATS.get(r['cat'], '•')} <i>{r['ts'][5:16]}</i> <code>{r['uid']}</code>\n   {esc(short(r['text'], 110))}")
    lines.append(f"\nገጽ {page + 1}/{pages} • ጠቅላላ {total}")
    base = f"lg:u:{uid_filter}:" if uid_filter else f"lg:v:{cat}:"
    return "\n".join(lines), kb([pager(base, page, total, LOG_PAGE), [("⬅️ Logs", "lg:home")]])


def logs_file():
    rows = all_("SELECT * FROM logs ORDER BY id DESC LIMIT 1000")
    txt = "\n".join(f"{r['ts']} | {r['cat']} | {r['uid']} | {r['text']}" for r in reversed(rows)) or "empty"
    buf = io.BytesIO(txt.encode("utf-8"))
    buf.name = "logs.txt"
    return buf


# ──────────── P2P orders list (admin) ────────────
OL_PER = 8
OL_FILTERS = [("pending", "⏳"), ("completed", "✅"), ("rejected", "❌"), ("cancelled", "🚫"), ("all", "📋")]


def orders_list_screen(status, page):
    w, args = "", []
    if status != "all":
        w, args = " WHERE status=?", [status]
    total = get(f"SELECT COUNT(*) n FROM orders{w}", args)["n"]
    pages = max(1, (total + OL_PER - 1) // OL_PER)
    page = max(0, min(page, pages - 1))
    rows_db = all_(f"SELECT * FROM orders{w} ORDER BY id DESC LIMIT ? OFFSET ?", args + [OL_PER, page * OL_PER])
    title = {"pending": "⏳ በመጠባበቅ", "completed": "✅ የተጠናቀቁ", "rejected": "❌ ውድቅ", "cancelled": "🚫 የተሰረዙ", "all": "📋 ሁሉም"}[status]
    text = f"🧾 <b>P2P ትዕዛዞች</b> • {title}\n{LINE}\nጠቅላላ: <b>{total}</b>"
    rows = [[(f"{e}", f"ol:p:{s_}:0", "primary" if s_ == status else "none") for s_, e in OL_FILTERS]]
    for o in rows_db:
        k = "🟢" if o["kind"] == "buy" else "🔴"
        rows.append([(f"{STATUS_EMO[o['status']]} #{o['id']} {k} ${o['amount']:g} • {o['platform']} • {short(o['name'], 10)}",
                      f"a:v:{o['id']}", "none")])
    if total > OL_PER:
        rows.append(pager(f"ol:p:{status}:", page, total, OL_PER))
    rows.append([("🔎 ፈልግ", "ol:find"), ("⬅️ ተመለስ", "ad:home")])
    return text, kb(rows)


# ──────────── Store admin screens ────────────
def store_admin_home():
    pend = get("SELECT COUNT(*) n FROM sorders WHERE status='pending'")["n"]
    ncat = get("SELECT COUNT(*) n FROM categories")["n"]
    nsvc = get("SELECT COUNT(*) n FROM services")["n"]
    opened = SET.get("store_open", True)
    text = (f"🛍 <b>Store አስተዳደር</b>\n{LINE}\n"
            f"📂 ምድቦች: <b>{ncat}</b>\n🛠 አገልግሎቶች: <b>{nsvc}</b>\n"
            f"⏳ በመጠባበቅ ላይ: <b>{pend}</b>\n"
            f"📡 Store: <b>{'🟢 ክፍት' if opened else '🔴 ዝግ'}</b>\n"
            f"🪙 Wallets: <b>{len(SET.get('wallets', []))}</b> • 🏦 ባንክ: <b>{len(SET['methods'])}</b>")
    rows = [
        [("📂 ምድቦች", "sm:cats"), ("🛠 አገልግሎቶች", "sm:svcs")],
        [(f"⏳ ትዕዛዞች ({pend})", "sm:ord:pending", "success"), ("🗂 ታሪክ", "sm:ord:all")],
        [("🔴 Store ዝጋ" if opened else "🟢 Store ክፈት", "sm:tog")],
        [("⬅️ ተመለስ", "ad:home")],
    ]
    return text, kb(rows)


def cats_screen():
    lines = [f"📂 <b>ምድቦች</b>\n{LINE}"]
    rows = []
    for c in all_("SELECT * FROM categories ORDER BY id"):
        n = get("SELECT COUNT(*) n FROM services WHERE cat_id=?", (c["id"],))["n"]
        e = "🟢" if c["enabled"] else "⛔️"
        lines.append(f"{e} <b>{esc(c['name'])}</b> ({n})")
        rows.append([(f"{e} {c['name']}", f"sm:ctog:{c['id']}"), ("🗑", f"sm:cdel:{c['id']}")])
    if len(lines) == 1:
        lines.append("ምንም ምድብ የለም።")
    lines.append("\n<i>ስሙን መጫን ያበራል/ያጠፋል • 🗑 ይሰርዛል (ባዶ ከሆነ ብቻ)</i>")
    rows.append([("➕ አዲስ ምድብ", "sm:cadd")])
    rows.append([("⬅️ ተመለስ", "sm:home")])
    return "\n".join(lines), kb(rows)


def svcs_screen():
    lines = [f"🛠 <b>አገልግሎቶች</b>\n{LINE}"]
    rows = []
    for s in all_("SELECT * FROM services ORDER BY cat_id, id LIMIT 60"):
        e = "🟢" if s["enabled"] else "⛔️"
        rows.append([(f"{e} {s['name']} • {price_short(s)}", f"sm:s:{s['id']}")])
    if not rows:
        lines.append("ምንም አገልግሎት የለም። መጀመሪያ ምድብ ይፍጠሩ፣ ከዚያ አገልግሎት ይጨምሩ።")
    rows.append([("➕ አዲስ አገልግሎት", "sm:sadd")])
    rows.append([("⬅️ ተመለስ", "sm:home")])
    return "\n".join(lines), kb(rows)


def svc_admin(sid):
    s = get_svc(sid)
    cat = get_cat(s["cat_id"])
    text = (f"🛠 <b>{esc(s['name'])}</b> • {'🟢 ክፍት' if s['enabled'] else '⛔️ ዝግ'}\n{LINE}\n"
            f"📂 ምድብ: {esc(cat['name']) if cat else '—'}\n"
            f"📄 መግለጫ: <i>{esc(short(s['descr'], 80)) or '—'}</i>\n"
            f"💰 ዋጋ: <b>{price_text(s)}</b>\n"
            f"📊 ስቶክ: <b>{'ገደብ የለም' if s['stock'] < 0 else s['stock']}</b>\n"
            f"❓ የሚጠየቅ መረጃ: <i>{esc(short(s['prompt'], 60)) or '—'}</i>\n"
            f"📦 ርክክብ: <i>{esc(short(s['delivery'], 60)) or '—'}</i>\n"
            f"🖼 ፎቶ: {'✅' if s['photo'] else '❌'} • 📌 በዋና ገጽ: {'✅' if s['pin'] else '❌'}")
    rows = [
        [("📝 ስም", f"sm:se:{sid}:name"), ("📄 መግለጫ", f"sm:se:{sid}:descr")],
        [("💰 ዋጋ", f"sm:se:{sid}:price"), ("📊 ስቶክ", f"sm:se:{sid}:stock")],
        [("❓ የሚጠየቅ መረጃ", f"sm:se:{sid}:prompt"), ("📦 ርክክብ", f"sm:se:{sid}:delivery")],
        [("🖼 ፎቶ", f"sm:se:{sid}:photo")],
        [("⛔️ ዝጋ" if s["enabled"] else "🟢 ክፈት", f"sm:stog:{sid}"),
         ("📌 Unpin" if s["pin"] else "📌 በዋና ገጽ አሳይ", f"sm:spin:{sid}")],
        [("🗑 ሰርዝ", f"sm:sdel:{sid}")],
        [("⬅️ ተመለስ", "sm:svcs")],
    ]
    return text, kb(rows)


SW_FIELDS = [
    ("name", "📝 <b>የአገልግሎት ስም</b> ይላኩ\nለምሳሌ: <i>Telegram Premium 3 ወር</i>"),
    ("descr", "📄 <b>መግለጫ</b> ይላኩ (ለመዝለል <code>-</code>)"),
    ("price", "💰 <b>ዋጋ</b> ይላኩ\n<code>5 USD</code> ወይም <code>300 ETB</code> • ነጻ ለማድረግ <code>0</code>"),
    ("prompt", "❓ ከገዢው የሚጠየቅ <b>መረጃ</b> — ለምሳሌ «Telegram username ያስገቡ»\n(ለመዝለል <code>-</code>)"),
    ("delivery", "📦 ነባሪ <b>የርክክብ መልዕክት</b> (መመሪያ/ኮድ/ሊንክ) — ለመዝለል <code>-</code>\n"
                 "<i>ሲያጸድቁ ሌላ ልዩ መልዕክት መላክም ይችላሉ።</i>"),
    ("stock", "📊 <b>ስቶክ ብዛት</b> ቁጥር ይላኩ — ገደብ ለሌለው <code>-</code>"),
    ("photo", "🖼 የአገልግሎት <b>ፎቶ</b> ይላኩ — ለመዝለል <code>-</code>"),
]
SW_DICT = dict(SW_FIELDS)


def read_field(d, field, m):
    """የአድሚን መልዕክትን አንብቦ በ d ውስጥ ያስቀምጣል። ስህተት ካለ የስህተት ጽሑፍ ይመልሳል።"""
    t = (m.text or "").strip() if m.content_type == "text" else ""
    if field == "photo":
        if m.content_type == "photo":
            d["photo"] = m.photo[-1].file_id
            return None
        if t == "-":
            d["photo"] = ""
            return None
        return "🖼 ፎቶ ይላኩ ወይም <code>-</code> ይላኩ።"
    if not t:
        return "✍️ ጽሑፍ ይላኩ።"
    if field == "name":
        d["name"] = t[:60]
    elif field == "descr":
        d["descr"] = "" if t == "-" else t[:600]
    elif field in ("prompt", "delivery"):
        d[field] = "" if t == "-" else t[:800]
    elif field == "stock":
        if t == "-":
            d["stock"] = -1
        elif t.isdigit():
            d["stock"] = int(t)
        else:
            return "⚠️ ቁጥር ወይም <code>-</code> ይላኩ።"
    elif field == "price":
        mt = re.fullmatch(r"([\d.,]+)\s*([A-Za-z$]{0,5})", t)
        if not mt:
            return "⚠️ ቅርጸት: <code>5 USD</code> ወይም <code>300 ETB</code> ወይም <code>0</code>"
        try:
            val = round(float(mt.group(1).replace(",", ".")), 2)
        except ValueError:
            return "⚠️ ትክክለኛ ቁጥር ያስገቡ።"
        unit = mt.group(2).upper().replace("$", "USD") or "USD"
        if unit not in ("USD", cur().upper()):
            return f"⚠️ ገንዘቡ <code>USD</code> ወይም <code>{esc(cur())}</code> መሆን አለበት።"
        d["price"], d["cur"] = val, unit
    return None


# ──────────── Wallet screens ────────────
NETWORKS = ["BEP20", "TRC20", "ERC20", "TON", "SOL", "BTC", "LTC", "POLYGON"]
_EVM = r"0x[a-fA-F0-9]{40}"
ADDR_RE = {
    "BEP20": _EVM, "ERC20": _EVM, "POLYGON": _EVM,
    "TRC20": r"T[1-9A-HJ-NP-Za-km-z]{33}",
    "BTC": r"(bc1|[13])[a-zA-HJ-NP-Z0-9]{25,62}",
    "LTC": r"(ltc1|[LM3])[a-zA-HJ-NP-Z0-9]{26,60}",
    "SOL": r"[1-9A-HJ-NP-Za-km-z]{32,44}",
    "TON": r"(EQ|UQ|kQ|0Q)[A-Za-z0-9_\-]{46}",
}


def valid_addr(net, a):
    rx = ADDR_RE.get(net.upper())
    if rx:
        return bool(re.fullmatch(rx, a))
    return 3 <= len(a) <= 120 and " " not in a


def wallets_screen():
    ws = SET.get("wallets", [])
    lines = [f"🪙 <b>Crypto Wallets</b>\n{LINE}"]
    rows = []
    for i, w in enumerate(ws):
        e = "🟢" if w.get("enabled", True) else "⛔️"
        lines.append(f"{i + 1}. {e} <b>{esc(w['coin'])}</b> • {esc(w['network'])}\n    <code>{esc(w['address'])}</code>")
        rows.append([(f"{e} {w['coin']} • {w['network']}", f"wl:v:{i}")])
    if not ws:
        lines.append("ምንም አድራሻ የለም።")
    lines.append("\n<i>💡 Stable coin (USDT/USDC) ይመከራል — የ Store ዋጋ በ USD እኩል ይሰላል።</i>")
    rows.append([("➕ አዲስ አድራሻ ጨምር", "wl:add")])
    rows.append([("⬅️ ተመለስ", "ad:home")])
    return "\n".join(lines), kb(rows)


def wallet_detail(i):
    w = SET["wallets"][i]
    e = w.get("enabled", True)
    text = (f"🪙 <b>{esc(w['coin'])}</b> • {esc(w['network'])} • {'🟢 ክፍት' if e else '⛔️ ዝግ'}\n{LINE}\n"
            f"📍 አድራሻ:\n<code>{esc(w['address'])}</code>\n"
            f"🏷 Memo/Tag: <code>{esc(w.get('memo') or '—')}</code>")
    rows = [
        [("⛔️ ዝጋ" if e else "🟢 ክፈት", f"wl:tog:{i}")],
        [("✏️ አድራሻ ቀይር", f"wl:ea:{i}"), ("🏷 Memo ቀይር", f"wl:em:{i}")],
        [("🗑 ሰርዝ", f"wl:del:{i}")],
        [("⬅️ ተመለስ", "wl:home")],
    ]
    return text, kb(rows)


# ──────────── Custom buttons screen ────────────
def cbtn_screen():
    lines = [f"🔘 <b>Custom Buttons</b>\n{LINE}",
             "በዋና ገጽ ላይ የሚታዩ የራስዎ ቁልፎች — 📄 መረጃ (ጽሑፍ + ፎቶ) ወይም 🔗 ሊንክ።\n"
             "<i>ለሽያጭ/screenshot የሚቀበሉ አገልግሎቶችን በ «🛍 Store» ውስጥ ይፍጠሩና 📌 ዋና ገጽ ላይ ያስሩ።</i>\n"]
    rows = []
    for b in all_("SELECT * FROM cbtns ORDER BY id"):
        e = "🟢" if b["enabled"] else "⛔️"
        ic = "📄" if b["kind"] == "info" else "🔗"
        lines.append(f"{e} {ic} {esc(b['label'])}")
        rows.append([(f"{e} {ic} {b['label']}", f"cm:tog:{b['id']}"), ("🗑", f"cm:del:{b['id']}")])
    rows.append([("➕ አዲስ ቁልፍ", "cm:add")])
    rows.append([("⬅️ ተመለስ", "ad:home")])
    return "\n".join(lines), kb(rows)


# ──────────── 🎟 Coupons / ❓ FAQ / 👥 Users / 🎫 Tickets (admin) ────────────
def coupons_screen():
    lines = [f"🎟 <b>ኩፖኖች</b>\n{LINE}", "ለ Store ክፍያ ቅናሽ። በ Referral የሚፈጠሩም እዚህ ይታያሉ።\n"]
    rows = []
    for c_ in all_("SELECT * FROM coupons ORDER BY created DESC LIMIT 20"):
        e = "🟢" if c_["enabled"] else "⛔️"
        mu = "∞" if c_["max_uses"] <= 0 else c_["max_uses"]
        extra = (f" • 📅{c_['expires']}" if c_["expires"] else "") + (f" • 👤{c_['owner']}" if c_["owner"] else "")
        lines.append(f"{e} <code>{c_['code']}</code> • {c_['pct']:g}% • {c_['used']}/{mu}{extra}")
        rows.append([(f"{e} {c_['code']} • {c_['pct']:g}%", f"cu:tog:{c_['code']}"), ("🗑", f"cu:del:{c_['code']}")])
    if len(lines) == 2:
        lines.append("ምንም ኩፖን የለም።")
    rows.append([("➕ አዲስ ኩፖን", "cu:add")])
    rows.append([("⬅️ ተመለስ", "ad:home")])
    return "\n".join(lines), kb(rows)


def faq_admin_screen():
    lines = [f"❓ <b>FAQ አስተዳደር</b>\n{LINE}"]
    rows = []
    for f in all_("SELECT * FROM faq ORDER BY id"):
        lines.append(f"• {esc(short(f['q'], 50))}")
        rows.append([(f"🗑 {short(f['q'], 35)}", f"fa:del:{f['id']}")])
    if len(lines) == 1:
        lines.append("ምንም የለም።")
    rows.append([("➕ አዲስ ጥያቄ", "fa:add")])
    rows.append([("⬅️ ተመለስ", "ad:home")])
    return "\n".join(lines), kb(rows)


US_PER = 8


def users_screen(page):
    total = get("SELECT COUNT(*) n FROM users")["n"]
    pages = max(1, (total + US_PER - 1) // US_PER)
    page = max(0, min(page, pages - 1))
    rows_db = all_("SELECT * FROM users ORDER BY joined DESC LIMIT ? OFFSET ?", (US_PER, page * US_PER))
    rows = [[(f"{'🚫' if u['banned'] else '👤'} {short(u['name'] or '—', 18)} • {u['id']}", f"us:v:{u['id']}", "none")]
            for u in rows_db]
    if total > US_PER:
        rows.append(pager("us:l:", page, total, US_PER))
    rows.append([("🔎 ፈልግ (ID / @username / ስም)", "us:find")])
    rows.append([("⬅️ ተመለስ", "ad:home")])
    return f"👥 <b>ተጠቃሚዎች</b> ({total})\n{LINE}\nአዳዲሶች መጀመሪያ 👇", kb(rows)


def user_admin(uid):
    u = get("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        return None, None
    tier, vol, _ = vip_of(uid)
    n, _ = user_stats(uid)
    pen = get("SELECT COUNT(*) n FROM orders WHERE user_id=? AND status='pending'", (uid,))["n"]
    sn = get("SELECT COUNT(*) n FROM sorders WHERE user_id=?", (uid,))["n"]
    refs = get("SELECT COUNT(*) n FROM users WHERE ref_by=?", (uid,))["n"]
    text = (f"👤 <b><a href=\"tg://user?id={uid}\">{esc(u['name'] or '—')}</a></b>"
            + (f" @{esc(u['username'])}" if u["username"] else "") + f"\n{LINE}\n"
            f"🆔 <code>{uid}</code>\n📅 ተቀላቀለ: {esc(u['joined'])}\n👀 መጨረሻ: {esc(u['last_seen'] or '—')}\n"
            f"🏅 {esc(tier['name'])} • ${vol:,.2f} • {n} ትዕዛዝ (⏳{pen})\n"
            f"🛍 Store ትዕዛዞች: {sn} • 👥 የጋበዛቸው: {refs}"
            + (f"\n🎁 የጋበዘው: <code>{u['ref_by']}</code>" if u["ref_by"] else "")
            + f"\n🚦 ሁኔታ: <b>{'🚫 ታግዷል' if u['banned'] else '🟢 ንቁ'}</b>")
    rows = [
        [("✅ Unban" if u["banned"] else "🚫 Ban", f"us:b:{uid}"), ("✉️ መልዕክት ላክ", f"us:m:{uid}")],
        [("📜 Logs", f"lg:u:{uid}:0")],
        [("⬅️ ተጠቃሚዎች", "us:l:0")],
    ]
    return text, kb(rows)


TK_PER = 8


def tickets_admin_screen(status, page):
    w, args = ("", []) if status == "all" else (" WHERE status=?", [status])
    total = get(f"SELECT COUNT(*) n FROM tickets{w}", args)["n"]
    pages = max(1, (total + TK_PER - 1) // TK_PER)
    page = max(0, min(page, pages - 1))
    rows_db = all_(f"SELECT * FROM tickets{w} ORDER BY updated DESC LIMIT ? OFFSET ?", args + [TK_PER, page * TK_PER])
    rows = [[("🟢 ክፍት", "ta:l:open:0", "primary" if status == "open" else "none"),
             ("🔒 ዝግ", "ta:l:closed:0", "primary" if status == "closed" else "none"),
             ("📋 ሁሉም", "ta:l:all:0", "primary" if status == "all" else "none")]]
    for t in rows_db:
        rows.append([(f"{'🟢' if t['status'] == 'open' else '🔒'} #{t['id']} • {short(t['name'] or '—', 14)} • {t['updated'][5:16]}",
                      f"ta:v:{t['id']}", "none")])
    if total > TK_PER:
        rows.append(pager(f"ta:l:{status}:", page, total, TK_PER))
    rows.append([("⬅️ ተመለስ", "ad:home")])
    return f"🎫 <b>ትኬቶች</b> ({total})\n{LINE}", kb(rows)


def ticket_admin_kb(t):
    tid = t["id"]
    return kb([[("💬 መልስ", f"ta:r:{tid}"),
                ("🔒 ዝጋ" if t["status"] == "open" else "🔓 እንደገና ክፈት", f"ta:c:{tid}" if t["status"] == "open" else f"ta:o:{tid}")]])


# ──────────── 💾 Export / Backup ────────────
def csv_file(name, header, rows):
    sio = io.StringIO()
    w = csv.writer(sio)
    w.writerow(header)
    w.writerows(rows)
    buf = io.BytesIO(("\ufeff" + sio.getvalue()).encode("utf-8"))
    buf.name = name
    return buf


def export_orders():
    rows = all_("SELECT * FROM orders ORDER BY id")
    return csv_file("p2p_orders.csv",
                    ["id", "user_id", "username", "name", "kind", "platform", "uid", "usd", "rate", "total", "method",
                     "account", "status", "note", "created", "handled_by", "handled_at"],
                    [[r["id"], r["user_id"], r["username"], r["name"], r["kind"], r["platform"], r["puid"], r["amount"],
                      r["rate"], r["total"], r["method"], r["account"], r["status"], r["note"], r["created"],
                      r["handled_by"], r["handled_at"]] for r in rows])


def export_sorders():
    rows = all_("SELECT * FROM sorders ORDER BY id")
    return csv_file("store_orders.csv",
                    ["id", "user_id", "username", "service", "input", "pay", "amount", "unit", "coupon", "txid",
                     "status", "note", "created", "handled_at"],
                    [[r["id"], r["user_id"], r["username"], r["service_name"], r["input"], r["pay_label"], r["amount"],
                      r["unit"], r["coupon"], r["txid"], r["status"], r["note"], r["created"], r["handled_at"]] for r in rows])


def export_users():
    rows = all_("SELECT * FROM users ORDER BY joined")
    return csv_file("users.csv", ["id", "username", "name", "joined", "last_seen", "banned", "ref_by"],
                    [[r["id"], r["username"], r["name"], r["joined"], r["last_seen"], r["banned"], r["ref_by"]] for r in rows])


def make_backup():
    path = os.path.join(tempfile.gettempdir(), f"p2p_backup_{time.time_ns()}.db")
    if os.path.exists(path):
        os.remove(path)
    dst = sqlite3.connect(path)
    with D_LOCK:
        DB.backup(dst)
    dst.close()
    return path


def send_backup(chat, caption="💾 Backup"):
    path = make_backup()
    try:
        with open(path, "rb") as f:
            bot.send_document(chat, f, caption=f"{caption} • p2p.db • {now_str()}")
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE, "rb") as f:
                bot.send_document(chat, f, caption="⚙️ settings.json")
    finally:
        try:
            os.remove(path)
        except Exception:
            pass


# ════════════════════════════════════════════════════════════════
#  P2P ትዕዛዝ መፍጠር / ማጠናቀቅ
# ════════════════════════════════════════════════════════════════
def create_order(m, st, file_id):
    u = m.from_user
    name = (u.first_name or "") + (" " + u.last_name if u.last_name else "")
    cur_ = run(
        "INSERT INTO orders(user_id,username,name,kind,platform,puid,amount,rate,total,method,account,proof,status,created)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (u.id, u.username or "", name.strip(), st["kind"], st["plat"], st["puid"], st["amount"], st["rate"],
         st["total"], st["method"], st.get("account", ""), file_id, "pending", now_str()),
    )
    oid = cur_.lastrowid
    o = get_order(oid)
    send(m.chat.id,
         f"✅ <b>ትዕዛዝ #{oid} ተቀብለናል!</b>\n{LINE}\n"
         f"አድሚን እያረጋገጠ ነው፤ ሲጨርስ መልዕክት ይደርስዎታል። ⏳\n\n{order_text(o)}",
         kb([[("📜 ትዕዛዞቼ", "m:orders"), ("🏠 ዋና", "m:home")]]))
    notify_admins("🔔 <b>አዲስ ትዕዛዝ!</b>\n" + order_text(o, admin=True), admin_order_kb(oid), file_id)
    log_channel_send("🔔 አዲስ ትዕዛዝ\n" + order_text(o, admin=True), file_id)
    log_event("p2p", u.id, f"አዲስ ትዕዛዝ #{oid}: {'ግዢ' if st['kind'] == 'buy' else 'ሽያጭ'} {st['plat']} ${st['amount']:g} = {st['total']:,.2f} {cur()}")


def refresh_admin_msg(ref, o):
    refresh_msg(ref, "🔔 " + order_text(o, admin=True))


def finalize_ok(oid, admin_id, receipt, ref=None):
    cu = run("UPDATE orders SET status='completed', handled_by=?, handled_at=? WHERE id=? AND status='pending'",
             (admin_id, now_str(), oid))
    o = get_order(oid)
    if cu.rowcount == 0:
        send(admin_id, f"ℹ️ ትዕዛዝ #{oid} ቀድሞ ተስተናግዷል።")
        return
    if o["kind"] == "buy":
        body = f"ዶላሩ ወደ <b>{esc(o['platform'])}</b> UID <code>{esc(o['puid'])}</code> ተልኳል። 💵"
    else:
        body = f"ብሩ ወደ <b>{esc(o['method'])}</b> አካውንትዎ ተልኳል። 💰"
    text = f"🎉 <b>ትዕዛዝ #{oid} ተጠናቅቋል!</b>\n{LINE}\n{body}\n\nስለተጠቀሙን እናመሰግናለን! 🙏"
    try:
        if receipt:
            bot.send_photo(o["user_id"], receipt, caption=text, parse_mode="HTML")
        else:
            send(o["user_id"], text)
        # 🏅 VIP ደረጃ ከፍ ካለ እንኳን ደስ አለዎት
        tier = vip_of(o["user_id"])[0]
        if SET.get("vip_enabled", True) and tier.get("bonus") and tier["min"] > 0:
            n_prev = get("SELECT COALESCE(SUM(amount),0) a FROM orders WHERE user_id=? AND status='completed' AND id!=?",
                         (o["user_id"], oid))["a"]
            if float(n_prev) < tier["min"]:
                send(o["user_id"], f"🎊 <b>እንኳን ደስ አለዎት!</b>\nወደ <b>{esc(tier['name'])}</b> ደረጃ ከፍ ብለዋል — "
                                   f"ከአሁን ጀምሮ <b>+{tier['bonus']:g}%</b> የተሻለ ዋጋ ያገኛሉ! 🚀")
        ask_review(o["user_id"], "p", oid)
    except Exception:
        send(admin_id, "⚠️ ለተጠቃሚው መልዕክት መላክ አልተቻለም (ቦቱን አግዷል ሊሆን ይችላል)።")
    send(admin_id, f"✅ ትዕዛዝ #{oid} ተጠናቅቋል።")
    refresh_admin_msg(ref, o)
    log_channel_send("✅ ተጠናቅቋል\n" + order_text(o, admin=True), o["proof"])
    log_event("p2p", admin_id, f"ትዕዛዝ #{oid} ጸድቋል (${o['amount']:g} {o['platform']})")
    reward_referrer(o["user_id"])


def finalize_no(oid, admin_id, reason, ref=None):
    cu = run("UPDATE orders SET status='rejected', note=?, handled_by=?, handled_at=? WHERE id=? AND status='pending'",
             (reason, admin_id, now_str(), oid))
    o = get_order(oid)
    if cu.rowcount == 0:
        send(admin_id, f"ℹ️ ትዕዛዝ #{oid} ቀድሞ ተስተናግዷል።")
        return
    text = (f"❌ <b>ትዕዛዝ #{oid} ውድቅ ተደርጓል</b>\n{LINE}\n"
            + (f"📝 ምክንያት: {esc(reason)}\n\n" if reason else "\n")
            + f"ጥያቄ ካለዎት ድጋፍን ያነጋግሩ: {esc(SET['support'])}")
    try:
        send(o["user_id"], text, kb([[("✉️ ትኬት ክፈት", "tk:new")]]))
    except Exception:
        send(admin_id, "⚠️ ለተጠቃሚው መልዕክት መላክ አልተቻለም።")
    send(admin_id, f"❌ ትዕዛዝ #{oid} ውድቅ ተደርጓል።")
    refresh_admin_msg(ref, o)
    log_channel_send("❌ ውድቅ\n" + order_text(o, admin=True), o["proof"])
    log_event("p2p", admin_id, f"ትዕዛዝ #{oid} ውድቅ {reason}")


def do_broadcast(admin_chat, src_chat, src_mid):
    ids = [r["id"] for r in all_("SELECT id FROM users WHERE banned=0")]
    ok = fail = 0
    prog = None
    try:
        prog = send(admin_chat, f"📤 እየተላከ ነው… 0/{len(ids)}")
    except Exception:
        pass
    for i, u in enumerate(ids, 1):
        try:
            bot.copy_message(u, src_chat, src_mid)
            ok += 1
        except Exception:
            fail += 1
        time.sleep(0.05)
        if prog and i % 50 == 0:
            try:
                bot.edit_message_text(f"📤 እየተላከ ነው… {i}/{len(ids)}", admin_chat, prog.message_id)
            except Exception:
                pass
    send(admin_chat, f"📢 <b>ብሮድካስት ተጠናቅቋል</b>\n✅ ተልኳል: {ok}\n❌ አልደረሰም: {fail}")
    log_event("admin", admin_chat, f"ብሮድካስት: ✅{ok} ❌{fail}")


def send_admin_order(cid, o):
    kbm = admin_order_kb(o["id"]) if o["status"] == "pending" else None
    try:
        bot.send_photo(cid, o["proof"], caption=order_text(o, admin=True), reply_markup=kbm, parse_mode="HTML")
    except Exception:
        send(cid, order_text(o, admin=True), kbm)


# ════════════════════════════════════════════════════════════════
#  COMMANDS
# ════════════════════════════════════════════════════════════════
def blocked(m):
    if is_banned(m.from_user.id) and not is_admin(m.from_user.id):
        send(m.chat.id, "🚫 መለያዎ ታግዷል። ለበለጠ መረጃ ድጋፍን ያነጋግሩ።")
        return True
    return False


def _prep(m, touch=True):
    """በግል ቻት ብቻ • flood • ban ማረጋገጫ — True ከሆነ መቀጠል ይቻላል"""
    if m.chat.type != "private":
        return False
    if flooded(m.from_user.id):
        return False
    if touch:
        touch_user(m.from_user)
        if blocked(m):
            return False
    return True


@bot.message_handler(commands=["start"])
def cmd_start(m):
    if m.chat.type != "private" or flooded(m.from_user.id):
        return
    isnew = touch_user(m.from_user)
    if blocked(m):
        return
    uid = m.from_user.id
    parts = (m.text or "").split(maxsplit=1)
    if isnew and len(parts) > 1 and parts[1].startswith("ref_") and SET.get("ref_enabled", True):
        rid = parts[1][4:]
        if rid.isdigit() and int(rid) != uid and get("SELECT 1 FROM users WHERE id=?", (int(rid),)):
            run("UPDATE users SET ref_by=? WHERE id=?", (int(rid), uid))
            log_event("user", uid, f"Referral ← {rid}")
            try:
                send(int(rid), "👥 <b>አዲስ ጓደኛ በሊንክዎ ተቀላቅሏል!</b>\nየመጀመሪያ ግብይቱን ሲያጠናቅቅ ኩፖን ያገኛሉ 🎁")
            except Exception:
                pass
    STATE.pop(uid, None)
    send_home(m.chat.id, uid)


@bot.message_handler(commands=["cancel"])
def cmd_cancel(m):
    if m.chat.type != "private":
        return
    STATE.pop(m.from_user.id, None)
    send(m.chat.id, "❎ ተሰርዟል።", kb([[("🏠 ወደ ዋና", "m:home")]]))


@bot.message_handler(commands=["help"])
def cmd_help(m):
    if not _prep(m, touch=False):
        return
    send(m.chat.id, f"📖 <b>እንዴት ይሰራል?</b>\n{LINE}\n<blockquote>{esc(SET['howto'])}</blockquote>", back_kb())


@bot.message_handler(commands=["myid"])
def cmd_myid(m):
    send(m.chat.id, f"🆔 የእርስዎ Telegram ID: <code>{m.from_user.id}</code>")


@bot.message_handler(commands=["admin"])
def cmd_admin(m):
    if m.chat.type != "private" or not is_admin(m.from_user.id):
        return
    STATE.pop(m.from_user.id, None)
    t, mk = admin_home()
    send_screen(m.chat.id, t, mk)


@bot.message_handler(commands=["logs"])
def cmd_logs(m):
    if m.chat.type != "private" or not is_admin(m.from_user.id):
        return
    STATE.pop(m.from_user.id, None)
    t, mk = logs_home(m.from_user.id)
    send(m.chat.id, t, mk)


@bot.message_handler(commands=["store"])
def cmd_store(m):
    if not _prep(m):
        return
    STATE.pop(m.from_user.id, None)
    t, mk = store_home()
    send_screen(m.chat.id, t, mk)


@bot.message_handler(commands=["me", "profile"])
def cmd_me(m):
    if not _prep(m):
        return
    STATE.pop(m.from_user.id, None)
    t, mk = profile_screen(m.from_user.id)
    send(m.chat.id, t, mk)


@bot.message_handler(commands=["rates"])
def cmd_rates(m):
    if not _prep(m):
        return
    send(m.chat.id, rates_text(m.from_user.id), back_kb())


@bot.message_handler(commands=["ref"])
def cmd_ref(m):
    if not _prep(m):
        return
    t, mk = ref_screen(m.from_user.id)
    send(m.chat.id, t, mk)


@bot.message_handler(commands=["calc"])
def cmd_calc(m):
    if not _prep(m):
        return
    STATE[m.from_user.id] = {"step": "calc"}
    t, mk = calc_screen(m.from_user.id)
    send(m.chat.id, t, mk)


@bot.message_handler(commands=["support", "ticket"])
def cmd_support(m):
    if not _prep(m):
        return
    STATE.pop(m.from_user.id, None)
    t, mk = support_screen(m.from_user.id)
    send(m.chat.id, t, mk)


# ════════════════════════════════════════════════════════════════
#  CALLBACK ROUTER
# ════════════════════════════════════════════════════════════════
@bot.callback_query_handler(func=lambda c: True)
def on_callback(c):
    if not c.message or c.message.chat.type != "private":
        return
    if flooded(c.from_user.id):
        try:
            bot.answer_callback_query(c.id, "⏳ እባክዎ ቀስ ብለው ይጫኑ", show_alert=False)
        except Exception:
            pass
        return
    try:
        bot.answer_callback_query(c.id)
    except Exception:
        pass
    try:
        touch_user(c.from_user)
        if is_banned(c.from_user.id) and not is_admin(c.from_user.id):
            return
        route(c, c.data)
    except Exception as e:
        log.exception("callback error: %s", c.data)
        log_event("error", c.from_user.id, f"callback {c.data}: {e}")


ADMIN_KEYS = ("ad", "ep", "ed", "a", "sa", "sm", "wl", "cm", "lg", "ol", "us", "cu", "ex", "ta", "fa")
NAV_KEYS = ("m", "x", "ad", "sh", "sc", "sv", "so", "lg", "sm", "wl", "cm", "cb", "ol", "us", "cu", "ex", "fa",
            "fq", "tk", "ta", "rv", "oc", "ock", "o")
PER_PAGE = 8


def route(c, d):
    uid = c.from_user.id
    cid = c.message.chat.id
    p = d.split(":")
    k = p[0]

    if k in ADMIN_KEYS and not is_admin(uid):
        return
    if k in NAV_KEYS and d != "ad:bcgo":
        STATE.pop(uid, None)

    # ─────────── ተጠቃሚ ───────────
    if d in ("m:home", "x:cancel"):
        return go_home(c)

    if d == "m:rates":
        return show(c, rates_text(uid), kb([[("🧮 ካልኩሌተር", "m:calc"), ("🏠 ወደ ዋና", "m:home")]]))

    if d == "m:help":
        return show(c, f"📖 <b>እንዴት ይሰራል?</b>\n{LINE}\n<blockquote>{esc(SET['howto'])}</blockquote>", back_kb())

    if d == "m:support":
        t, mk = support_screen(uid)
        return show(c, t, mk)

    if d == "m:me":
        t, mk = profile_screen(uid)
        return show(c, t, mk)

    if d == "m:ref":
        t, mk = ref_screen(uid)
        return show(c, t, mk)

    if d == "m:calc":
        STATE[uid] = {"step": "calc"}
        t, mk = calc_screen(uid)
        return show(c, t, mk)

    if k == "m" and p[1] == "orders":
        page = int(p[2]) if len(p) > 2 else 0
        total = get("SELECT COUNT(*) n FROM orders WHERE user_id=?", (uid,))["n"]
        if not total:
            return show(c, f"📜 <b>ትዕዛዞቼ</b>\n{LINE}\nእስካሁን ምንም ትዕዛዝ የለም።", back_kb())
        page = max(0, min(page, (total - 1) // PER_PAGE))
        rows_db = all_("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT ? OFFSET ?", (uid, PER_PAGE, page * PER_PAGE))
        rows = [[(f"{STATUS_EMO[o['status']]} #{o['id']} • {'🟢' if o['kind'] == 'buy' else '🔴'} ${o['amount']:g} • {o['platform']}",
                  f"o:{o['id']}", "none")] for o in rows_db]
        if total > PER_PAGE:
            rows.append(pager("m:orders:", page, total, PER_PAGE))
        rows.append([("🏠 ወደ ዋና", "m:home")])
        return show(c, f"📜 <b>ትዕዛዞቼ</b> ({total})\n{LINE}\nለዝርዝር ይጫኑ:", kb(rows))

    if k == "o":
        o = get_order(int(p[1]))
        if not o or o["user_id"] != uid:
            return
        rows = []
        if o["status"] == "pending":
            rows.append([("🚫 ትዕዛዝ ሰርዝ", f"oc:{o['id']}")])
        rows += [[("⬅️ ትዕዛዞቼ", "m:orders")], [("🏠 ዋና", "m:home")]]
        return show(c, order_text(o), kb(rows))

    if k == "oc":
        o = get_order(int(p[1]))
        if not o or o["user_id"] != uid or o["status"] != "pending":
            return show(c, "ℹ️ ይህ ትዕዛዝ ሊሰረዝ አይችልም።", back_kb("m:orders", "⬅️ ትዕዛዞቼ"))
        return show(c, f"🚫 ትዕዛዝ <b>#{o['id']}</b> መሰረዝ ይፈልጋሉ?\n<i>ክፍያ ከፈጸሙ እባክዎ መጀመሪያ አድሚኑን ያነጋግሩ።</i>",
                    kb([[("✅ አዎ ሰርዝ", f"ock:{o['id']}"), ("❌ አይ", f"o:{o['id']}")]]))

    if k == "ock":
        oid = int(p[1])
        cu = run("UPDATE orders SET status='cancelled', handled_at=? WHERE id=? AND user_id=? AND status='pending'",
                 (now_str(), oid, uid))
        if cu.rowcount == 0:
            return show(c, "ℹ️ ይህ ትዕዛዝ ሊሰረዝ አይችልም (ቀድሞ ተስተናግዷል)።", back_kb("m:orders", "⬅️ ትዕዛዞቼ"))
        notify_admins(f"🚫 ተጠቃሚ <code>{uid}</code> ትዕዛዝ <b>#{oid}</b> ሰርዟል።")
        log_event("p2p", uid, f"ትዕዛዝ #{oid} በተጠቃሚ ተሰርዟል")
        return show(c, f"🚫 ትዕዛዝ #{oid} ተሰርዟል።", kb([[("📜 ትዕዛዞቼ", "m:orders"), ("🏠 ዋና", "m:home")]]))

    if k == "rv":  # rv:kind:oid:stars
        kind, oid, n = p[1], int(p[2]), max(1, min(5, int(p[3])))
        o = get(f"SELECT user_id FROM {'orders' if kind == 'p' else 'sorders'} WHERE id=?", (oid,))
        if not o or o["user_id"] != uid:
            return
        cu = run("INSERT OR IGNORE INTO reviews(kind,order_id,user_id,stars,created) VALUES(?,?,?,?,?)",
                 (kind, oid, uid, n, now_str()))
        if cu.rowcount == 0:
            return show(c, "✅ ቀድሞ ገምግመዋል። እናመሰግናለን!")
        log_event("user", uid, f"ግምገማ {'⭐' * n} ({'S' if kind == 's' else ''}#{oid})")
        if n <= 2:
            notify_admins(f"⚠️ <b>ዝቅተኛ ግምገማ {'⭐' * n}</b> — ትዕዛዝ {'#S' if kind == 's' else '#'}{oid} • ተጠቃሚ <code>{uid}</code>")
        return show(c, f"🙏 <b>እናመሰግናለን!</b>\n{'⭐' * n}\nግምገማዎ ተመዝግቧል።")

    if k == "t":  # t:buy | t:sell
        kind = p[1]
        if not is_open():
            return show(c, closed_reason() + "\nእባክዎ ቆይተው ይሞክሩ።", back_kb())
        pend = get("SELECT COUNT(*) n FROM orders WHERE user_id=? AND status='pending'", (uid,))["n"]
        if pend >= int(SET["max_pending"]):
            return show(c, f"⏳ <b>{pend} ትዕዛዞች በመጠባበቅ ላይ ናቸው።</b>\nአዲስ ከመጀመርዎ በፊት እነሱ እስኪጠናቀቁ ይጠብቁ።",
                        kb([[("📜 ትዕዛዞቼ", "m:orders")], [("🏠 ዋና", "m:home")]]))
        title = "🟢 ዶላር ግዛ" if kind == "buy" else "🔴 ዶላር ሽጥ"
        lines = [f"<b>{title}</b>\n{LINE}"]
        rows = []
        for n, pl in SET["platforms"].items():
            if pl["enabled"]:
                rate = eff_rate(uid, pl, kind)
                lines.append(f"{PLAT_EMO.get(n, '🏦')} <b>{n}</b>: 1$ = {rate:,.2f} {cur()}{trend(pl, kind)}")
                rows.append([(f"{PLAT_EMO.get(n, '🏦')} {n}", f"p:{kind}:{n}", "primary")])
        if not rows:
            return show(c, "⛔️ ለጊዜው የሚገኝ Platform የለም።", back_kb())
        b = vip_bonus(uid)
        if b:
            lines.append(f"\n🏅 VIP ቅናሽዎ ተካቷል: <b>+{b:g}%</b>")
        lines.append("\nPlatform ይምረጡ 👇")
        rows.append([("🏠 ወደ ዋና", "m:home")])
        return show(c, "\n".join(lines), kb(rows))

    if k == "p":  # p:kind:platform
        kind, plat = p[1], p[2]
        pl = SET["platforms"].get(plat)
        if not pl or not pl["enabled"] or not is_open():
            return show(c, "⛔️ ይህ አገልግሎት አሁን አይገኝም።", back_kb())
        if not SET["methods"]:
            return show(c, "⚠️ የክፍያ መንገድ ገና አልተዘጋጀም። ድጋፍን ያነጋግሩ።", back_kb())
        STATE[uid] = {"step": "uid", "kind": kind, "plat": plat}
        rate = eff_rate(uid, pl, kind)
        head = "🟢 ግዢ" if kind == "buy" else "🔴 ሽያጭ"
        ask = ("ዶላሩ የሚላክበትን <b>የእርስዎን {p} UID</b> ያስገቡ (ቁጥር ብቻ)።" if kind == "buy"
               else "ዶላሩን የሚልኩበትን <b>የእርስዎን {p} UID</b> ያስገቡ (ቁጥር ብቻ)።").format(p=plat)
        lim = float(SET.get("daily_limit", 0) or 0)
        limtxt = f"\n📏 የዛሬ ቀሪ ገደብ: <b>${max(0, lim - used_today(uid)):,.2f}</b>" if lim > 0 else ""
        return show(c, f"{head} • {PLAT_EMO.get(plat, '🏦')} <b>{plat}</b>\n{LINE}\n"
                       f"💱 ዋጋ: 1$ = <b>{rate:,.2f}</b> {cur()}" + (f"  🏅+{vip_bonus(uid):g}%" if vip_bonus(uid) else "") + "\n"
                       f"📉 ዝቅተኛ ${pl['min']:g}  •  📈 ከፍተኛ ${pl['max']:g}{limtxt}\n\n{ask}", cancel_kb())

    if k == "pm":  # pm:index
        st = STATE.get(uid)
        if not st or st.get("step") != "method":
            return
        i = int(p[1])
        if i >= len(SET["methods"]):
            return
        mth = SET["methods"][i]
        st["method"] = mth["name"]
        summary = (f"🧾 <b>የትዕዛዝ ማጠቃለያ</b>\n{LINE}\n"
                   f"🏦 {esc(st['plat'])} • UID <code>{esc(st['puid'])}</code>\n"
                   f"💵 ${st['amount']:,.2f} ⇄ 💰 <b>{st['total']:,.2f} {cur()}</b>\n")
        if st["kind"] == "buy":
            st["account"] = ""
            st["step"] = "proof"
            return show(c, summary +
                        f"\n💳 <b>{esc(mth['name'])}</b>\n👤 {esc(mth['holder'])}\n🔢 <code>{esc(mth['account'])}</code>\n\n"
                        f"📸 ከላይ ወዳለው አካውንት <b>{st['total']:,.2f} {cur()}</b> ከላኩ በኋላ የክፍያውን "
                        f"<b>screenshot</b> እዚህ ይላኩ።\n⚠️ ትክክለኛውን መጠን ብቻ ይላኩ።", cancel_kb())
        st["step"] = "acct"
        return show(c, summary + f"\n💳 ብሩ የሚላክልዎትን <b>{esc(mth['name'])}</b> አካውንት ቁጥር እና ስም ያስገቡ።\n"
                                 f"<i>ለምሳሌ: 0911223344 - አበበ ከበደ</i>", cancel_kb())

    # ─────────── ❓ FAQ ───────────
    if k == "fq":
        if p[1] == "list":
            t, mk = faq_screen()
            return show(c, t, mk)
        f = get("SELECT * FROM faq WHERE id=?", (int(p[2]),))
        if not f:
            return
        return show(c, f"❓ <b>{esc(f['q'])}</b>\n{LINE}\n{esc(f['a'])}",
                    kb([[("⬅️ FAQ", "fq:list"), ("🆘 ድጋፍ", "m:support")]]))

    # ─────────── 🎫 TICKETS (ተጠቃሚ) ───────────
    if k == "tk":
        act = p[1]
        if act == "new":
            STATE[uid] = {"step": "t_new"}
            return show(c, f"✉️ <b>አዲስ ትኬት</b>\n{LINE}\nችግርዎን ወይም ጥያቄዎን ይጻፉ (ፎቶ ማያያዝም ይችላሉ) 👇",
                        kb([[("↩️ ተመለስ", "m:support")]]))
        if act == "list":
            rows_db = all_("SELECT * FROM tickets WHERE user_id=? ORDER BY updated DESC LIMIT 10", (uid,))
            if not rows_db:
                return show(c, f"🎫 <b>ትኬቶቼ</b>\n{LINE}\nእስካሁን ምንም ትኬት የለም።", back_kb("m:support", "⬅️ ድጋፍ"))
            rows = [[(f"{'🟢' if t['status'] == 'open' else '🔒'} #{t['id']} • {t['updated'][5:16]}", f"tk:v:{t['id']}", "none")]
                    for t in rows_db]
            rows.append([("⬅️ ድጋፍ", "m:support")])
            return show(c, f"🎫 <b>ትኬቶቼ</b>\n{LINE}", kb(rows))
        t = get("SELECT * FROM tickets WHERE id=?", (int(p[2]),))
        if not t or t["user_id"] != uid:
            return
        if act == "v":
            rows = []
            if t["status"] == "open":
                rows.append([("💬 ምላሽ ስጥ", f"tk:u:{t['id']}")])
            rows.append([("⬅️ ትኬቶቼ", "tk:list")])
            return show(c, ticket_text(t), kb(rows))
        if act == "u":
            if t["status"] != "open":
                return
            STATE[uid] = {"step": "t_reply", "tid": t["id"]}
            return show(c, f"💬 <b>ትኬት #{t['id']}</b>\nመልዕክትዎን ይላኩ 👇", kb([[("↩️ ተመለስ", f"tk:v:{t['id']}")]]))
        return

    # ─────────── 🛍 STORE (ተጠቃሚ) ───────────
    if k == "sh":
        t, mk = store_home()
        return show(c, t, mk)

    if k == "sc":  # sc:catId
        cat = get_cat(int(p[1]))
        if not cat or not cat["enabled"] or not SET.get("store_open", True):
            return show(c, "⛔️ ይህ ምድብ አይገኝም።", back_kb("sh:home", "⬅️ Store"))
        rows = []
        for s in all_("SELECT * FROM services WHERE cat_id=? AND enabled=1 ORDER BY id", (cat["id"],)):
            tag = "⛔️ " if s["stock"] == 0 else ""
            rows.append([(f"{tag}{s['name']} • {price_short(s)}", f"sv:{s['id']}", "none")])
        rows.append([("⬅️ Store", "sh:home"), ("🏠 ዋና", "m:home")])
        return show(c, f"📂 <b>{esc(cat['name'])}</b>\n{LINE}\nአገልግሎት ይምረጡ 👇", kb(rows))

    if k == "sv":  # sv:serviceId
        s = get_svc(int(p[1]))
        if not s or not s["enabled"]:
            return show(c, "⛔️ ይህ አገልግሎት አይገኝም።", back_kb())
        rows = []
        if s["stock"] != 0 and SET.get("store_open", True):
            rows.append([("🛒 ይዘዙ" if s["price"] > 0 else "📩 ይጠይቁ", f"sb:{s['id']}", "success")])
        rows.append([("⬅️ ተመለስ", f"sc:{s['cat_id']}"), ("🏠 ዋና", "m:home")])
        if s["photo"]:
            safe_delete(cid, c.message.message_id)
            SVC_MSGS.discard((cid, c.message.message_id))
            send_svc(cid, s, svc_text(s), kb(rows))
            return
        return show(c, svc_text(s), kb(rows))

    if k == "sb":  # sb:serviceId
        s = get_svc(int(p[1]))
        if not s or not s["enabled"] or not SET.get("store_open", True):
            return show(c, "⛔️ ይህ አገልግሎት አሁን አይገኝም።", back_kb())
        if s["stock"] == 0:
            return show(c, "⛔️ ይቅርታ፣ ተሽጧል።", back_kb())
        pend = get("SELECT COUNT(*) n FROM sorders WHERE user_id=? AND status='pending'", (uid,))["n"]
        if pend >= int(SET["max_pending"]):
            return show(c, f"⏳ <b>{pend} የStore ትዕዛዞች በመጠባበቅ ላይ ናቸው።</b>\nእስኪጠናቀቁ ይጠብቁ።",
                        kb([[("📦 የStore ትዕዛዞቼ", "so:list")], [("🏠 ዋና", "m:home")]]))
        st = {"step": "s_input", "sid": s["id"]}
        STATE[uid] = st
        if s["prompt"]:
            return show(c, f"🛍 <b>{esc(s['name'])}</b>\n{LINE}\n✍️ {esc(s['prompt'])}", cancel_kb())
        st["input"] = ""
        return store_next(c.from_user, cid, st, c)

    if k == "cp":  # coupon
        st = STATE.get(uid)
        if not st or st.get("sid") is None:
            return
        if p[1] == "ask":
            st["step"] = "s_coupon"
            return show(c, f"🎟 <b>ኩፖን</b>\n{LINE}\nየኩፖን ኮድዎን ይላኩ 👇", kb([[("↩️ ተመለስ", "cp:back")]]))
        if p[1] == "rm":
            st.pop("coupon", None)
            st["pct"] = 0
        return store_next(c.from_user, cid, st, c)

    if k == "sp":  # sp:b:i | sp:w:i
        st = STATE.get(uid)
        if not st or st.get("step") != "s_pay":
            return
        s = get_svc(st["sid"])
        if not s:
            return
        i = int(p[2])
        pct = float(st.get("pct", 0) or 0)
        ctxt = f"🎟 ኩፖን <code>{esc(st.get('coupon'))}</code>: <b>-{pct:g}%</b>\n" if pct else ""
        if p[1] == "b":
            if i >= len(SET["methods"]):
                return
            mth = SET["methods"][i]
            amt, unit = quote(s, "bank", pct)
            st.update(pay_kind="bank", pay_label=mth["name"], amount=amt, unit=unit,
                      pay_detail=f"{mth['account']} ({mth['holder']})", step="s_proof")
            text = (f"🧾 <b>{esc(s['name'])}</b>\n{LINE}\n"
                    f"💳 <b>{esc(mth['name'])}</b>\n👤 {esc(mth['holder'])}\n🔢 <code>{esc(mth['account'])}</code>\n\n"
                    f"{ctxt}💰 ይክፈሉ: <b>{amt:,.2f} {esc(unit)}</b>\n\n"
                    f"📸 ከከፈሉ በኋላ የክፍያውን <b>screenshot</b> እዚህ ይላኩ።\n⚠️ ትክክለኛውን መጠን ብቻ ይላኩ።")
        else:
            ws = SET.get("wallets", [])
            if i >= len(ws):
                return
            w = ws[i]
            amt, _ = quote(s, "crypto", pct)
            st.update(pay_kind="crypto", pay_label=f"{w['coin']} ({w['network']})", amount=amt, unit=w["coin"],
                      pay_detail=w["address"], step="s_proof")
            memo = f"\n🏷 Memo/Tag: <code>{esc(w['memo'])}</code>" if w.get("memo") else ""
            text = (f"🧾 <b>{esc(s['name'])}</b>\n{LINE}\n"
                    f"🪙 <b>{esc(w['coin'])}</b> • Network: <b>{esc(w['network'])}</b>\n"
                    f"📍 አድራሻ:\n<code>{esc(w['address'])}</code>{memo}\n\n"
                    f"{ctxt}💰 ይላኩ: <b>{amt:,.2f} {esc(w['coin'])}</b>\n\n"
                    f"⚠️ <b>{esc(w['network'])}</b> network ብቻ ይጠቀሙ — ሌላ network ከተጠቀሙ ገንዘቡ ይጠፋል።\n"
                    f"📸 ከላኩ በኋላ <b>screenshot</b> ወይም <b>TXID</b> (Hash) እዚህ ይላኩ።")
        return show(c, text, cancel_kb())

    if k == "so":  # so:list | so:v:id
        if p[1] == "list":
            rows_db = all_("SELECT * FROM sorders WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,))
            if not rows_db:
                return show(c, f"📦 <b>የStore ትዕዛዞቼ</b>\n{LINE}\nእስካሁን ምንም ትዕዛዝ የለም።", back_kb("sh:home", "⬅️ Store"))
            rows = [[(f"{STATUS_EMO[o['status']]} #S{o['id']} • {short(o['service_name'], 25)}", f"so:v:{o['id']}", "none")]
                    for o in rows_db]
            rows.append([("⬅️ Store", "sh:home"), ("🏠 ዋና", "m:home")])
            return show(c, f"📦 <b>የStore ትዕዛዞቼ</b>\n{LINE}\nየመጨረሻዎቹ 10 — ለዝርዝር ይጫኑ:", kb(rows))
        o = get_sorder(int(p[2]))
        if not o or o["user_id"] != uid:
            return
        return show(c, sorder_text(o), kb([[("⬅️ ትዕዛዞቼ", "so:list")], [("🏠 ዋና", "m:home")]]))

    if k == "cb":  # custom info button
        b = get("SELECT * FROM cbtns WHERE id=? AND enabled=1", (int(p[1]),))
        if not b:
            return show(c, "⛔️ ይህ ገጽ አይገኝም።", back_kb())
        text = f"<b>{esc(b['label'])}</b>\n{LINE}\n{esc(b['content'])}"
        if b["photo"]:
            safe_delete(cid, c.message.message_id)
            SVC_MSGS.discard((cid, c.message.message_id))
            try:
                msg = bot.send_photo(cid, b["photo"], caption=text, reply_markup=back_kb(), parse_mode="HTML")
                SVC_MSGS.add((cid, msg.message_id))
                return
            except Exception:
                log.exception("custom button ፎቶ መላክ አልተቻለም")
            return send_screen(cid, text, back_kb())
        return show(c, text, back_kb())

    # ─────────── አድሚን: P2P ትዕዛዞች ───────────
    if k == "a":
        act = p[1]
        if act == "back":
            STATE.pop(uid, None)
            return safe_delete(cid, c.message.message_id)
        oid = int(p[2])
        o = get_order(oid)
        if not o:
            return
        if act == "v":
            return send_admin_order(cid, o)
        if o["status"] != "pending":
            return send(cid, f"ℹ️ ትዕዛዝ #{oid} ቀድሞ ተስተናግዷል — {STATUS[o['status']]}")
        ref = (cid, c.message.message_id)
        if act == "ok":
            STATE[uid] = {"step": "adm_receipt", "oid": oid, "ref": ref}
            return send(cid, f"📎 <b>ትዕዛዝ #{oid}</b>\nለተጠቃሚው የሚላክ የዝውውር ደረሰኝ (screenshot) ይላኩ፤ ወይም ያለ ደረሰኝ ይጨርሱ።",
                        kb([[("⏭ ያለ ደረሰኝ ጨርስ", f"a:skip:{oid}", "success")], [("↩️ ተመለስ", "a:back")]]))
        if act == "skip":
            st = STATE.pop(uid, None)
            safe_delete(cid, c.message.message_id)
            return finalize_ok(oid, uid, None, st["ref"] if st and st.get("oid") == oid else None)
        if act == "no":
            STATE[uid] = {"step": "adm_reject", "oid": oid, "ref": ref}
            return send(cid, f"❌ <b>ትዕዛዝ #{oid}</b>\nምክንያቱን ይጻፉ (ለተጠቃሚው ይላካል)። ያለ ምክንያት ለመቀጠል <code>-</code> ይላኩ።",
                        kb([[("↩️ ተመለስ", "a:back")]]))
        return

    # ─────────── አድሚን: Store ትዕዛዞች ───────────
    if k == "sa":
        act = p[1]
        if act == "back":
            STATE.pop(uid, None)
            return safe_delete(cid, c.message.message_id)
        oid = int(p[2])
        o = get_sorder(oid)
        if not o:
            return
        if act == "v":
            return send_proof(cid, o, sorder_text(o, admin=True),
                              admin_sorder_kb(oid) if o["status"] == "pending" else None)
        if o["status"] != "pending":
            return send(cid, f"ℹ️ ትዕዛዝ #S{oid} ቀድሞ ተስተናግዷል — {STATUS[o['status']]}")
        ref = (cid, c.message.message_id)
        if act == "ok":
            STATE[uid] = {"step": "adm_s_deliver", "oid": oid, "ref": ref}
            return send(cid, f"📦 <b>ትዕዛዝ #S{oid}</b>\nለገዢው የሚላከውን <b>የርክክብ መልዕክት</b> (ጽሑፍ ወይም ፎቶ + ጽሑፍ) ይላኩ።\n"
                             f"ወይም የአገልግሎቱን ነባሪ መልዕክት ለመጠቀም «ነባሪ» ይጫኑ።",
                        kb([[("⏭ ነባሪ መልዕክት ተጠቀም", f"sa:skip:{oid}", "success")], [("↩️ ተመለስ", "sa:back")]]))
        if act == "skip":
            st = STATE.pop(uid, None)
            safe_delete(cid, c.message.message_id)
            return finalize_s_ok(oid, uid, "", None, st["ref"] if st and st.get("oid") == oid else None)
        if act == "no":
            STATE[uid] = {"step": "adm_s_reject", "oid": oid, "ref": ref}
            return send(cid, f"❌ <b>ትዕዛዝ #S{oid}</b>\nምክንያቱን ይጻፉ (ለገዢው ይላካል)። ያለ ምክንያት <code>-</code> ይላኩ።",
                        kb([[("↩️ ተመለስ", "sa:back")]]))
        return

    # ─────────── 🧾 P2P ዝርዝር / ፍለጋ ───────────
    if k == "ol":
        if p[1] == "p":
            t, mk = orders_list_screen(p[2], int(p[3]))
            return show(c, t, mk)
        if p[1] == "find":
            STATE[uid] = {"step": "adm_olfind"}
            return show(c, f"🔎 <b>ትዕዛዝ ፈልግ</b>\n{LINE}\nየትዕዛዝ ቁጥር ይላኩ:\n<code>123</code> = P2P • <code>S45</code> = Store",
                        kb([[("↩️ ተመለስ", "ad:home")]]))
        return

    # ─────────── 🎫 TICKETS (አድሚን) ───────────
    if k == "ta":
        act = p[1]
        if act == "l":
            t, mk = tickets_admin_screen(p[2], int(p[3]))
            return show(c, t, mk)
        if act == "back":
            STATE.pop(uid, None)
            return safe_delete(cid, c.message.message_id)
        t = get("SELECT * FROM tickets WHERE id=?", (int(p[2]),))
        if not t:
            return
        if act == "v":
            return send(cid, ticket_text(t, admin=True), ticket_admin_kb(t))
        if act == "r":
            STATE[uid] = {"step": "adm_tk_reply", "tid": t["id"]}
            return send(cid, f"💬 <b>ትኬት #{t['id']}</b>\nየምላሽ መልዕክትዎን ይላኩ 👇", kb([[("↩️ ተመለስ", "ta:back")]]))
        if act in ("c", "o"):
            new = "closed" if act == "c" else "open"
            run("UPDATE tickets SET status=?, updated=? WHERE id=?", (new, now_str(), t["id"]))
            t = get("SELECT * FROM tickets WHERE id=?", (t["id"],))
            if new == "closed":
                try:
                    send(t["user_id"], f"🔒 <b>ትኬት #{t['id']} ተዘግቷል።</b>\nሌላ ጥያቄ ካለዎት አዲስ ትኬት ይክፈቱ።",
                         kb([[("✉️ አዲስ ትኬት", "tk:new")]]))
                except Exception:
                    pass
            log_event("ticket", uid, f"ትኬት #{t['id']} {'ተዘግቷል' if new == 'closed' else 'ተከፍቷል'}")
            refresh_msg((cid, c.message.message_id), ticket_text(t, admin=True))
            try:
                bot.edit_message_reply_markup(cid, c.message.message_id, reply_markup=ticket_admin_kb(t))
            except Exception:
                pass
            return
        return

    # ─────────── 📜 LOGS ───────────
    if k == "lg":
        act = p[1]
        if act == "home":
            t, mk = logs_home(uid)
            return show(c, t, mk)
        if act == "v":
            t, mk = logs_view(p[2], int(p[3]))
            return show(c, t, mk)
        if act == "u":
            t, mk = logs_view("all", int(p[3]), int(p[2]))
            return show(c, t, mk)
        if act == "find":
            STATE[uid] = {"step": "adm_lgfind"}
            return show(c, f"🔎 <b>በ User ID ፈልግ</b>\n{LINE}\nየተጠቃሚውን Telegram ID ይላኩ 👇", kb([[("↩️ ተመለስ", "lg:home")]]))
        if act == "dl":
            try:
                bot.send_document(cid, logs_file(), caption="📥 የመጨረሻዎቹ 1000 logs")
            except Exception:
                log.exception("logs file")
            return
        if act == "clr":
            if not is_owner(uid):
                return send(cid, "⛔️ ይህ ለባለቤቶች ብቻ ነው።")
            return show(c, "🗑 <b>ሁሉንም logs ማጽዳት</b> ይፈልጋሉ? ይህ አይመለስም።",
                        kb([[("✅ አዎ አጽዳ", "lg:clrok"), ("❌ ተመለስ", "lg:home")]]))
        if act == "clrok":
            if not is_owner(uid):
                return
            run("DELETE FROM logs")
            log_event("admin", uid, "Logs ጸድተዋል")
            t, mk = logs_home(uid)
            return show(c, "✅ ጸድቷል።\n\n" + t, mk)
        return

    # ─────────── 👥 ተጠቃሚዎች (አድሚን) ───────────
    if k == "us":
        act = p[1]
        if act == "l":
            t, mk = users_screen(int(p[2]))
            return show(c, t, mk)
        if act == "find":
            STATE[uid] = {"step": "adm_usfind"}
            return show(c, f"🔎 <b>ተጠቃሚ ፈልግ</b>\n{LINE}\nTelegram ID፣ @username ወይም ስም ይላኩ 👇", kb([[("↩️ ተመለስ", "us:l:0")]]))
        tid = int(p[2])
        if act == "v":
            t, mk = user_admin(tid)
            if not t:
                return show(c, "⚠️ ተጠቃሚው አልተገኘም።", back_kb("us:l:0", "⬅️ ተመለስ"))
            return show(c, t, mk)
        if act == "b":
            if is_admin(tid):
                return send(cid, "⛔️ አድሚንን ban ማድረግ አይቻልም።")
            new = 0 if is_banned(tid) else 1
            run("UPDATE users SET banned=? WHERE id=?", (new, tid))
            log_event("admin", uid, f"{'Ban' if new else 'Unban'}: {tid}")
            t, mk = user_admin(tid)
            return show(c, t, mk)
        if act == "m":
            STATE[uid] = {"step": "adm_dm", "to": tid}
            return show(c, f"✉️ <b>ለ <code>{tid}</code> መልዕክት</b>\n{LINE}\nጽሑፍ ወይም ፎቶ + ጽሑፍ ይላኩ 👇",
                        kb([[("↩️ ተመለስ", f"us:v:{tid}")]]))
        return

    # ─────────── 🎟 ኩፖኖች ───────────
    if k == "cu":
        act = p[1]
        if act == "home":
            t, mk = coupons_screen()
            return show(c, t, mk)
        if act == "add":
            STATE[uid] = {"step": "adm_cu"}
            return show(c, f"🎟 <b>አዲስ ኩፖን</b>\n{LINE}\nበዚህ ቅርጸት ይላኩ:\n<code>ኮድ | ቅናሽ% | ከፍተኛ አጠቃቀም | ማብቂያ ቀን</code>\n\n"
                           f"ምሳሌ:\n<code>WELCOME10 | 10 | 100 | 2026-12-31</code>\n"
                           f"<i>ማብቂያ ቀን አማራጭ ነው • ገደብ የሌለው አጠቃቀም = 0 • ኮድ በራስ-ሰር ለማመንጨት <code>AUTO</code> ይጻፉ</i>",
                        kb([[("↩️ ተመለስ", "cu:home")]]))
        code = p[2]
        if act == "tog":
            r = get("SELECT * FROM coupons WHERE code=?", (code,))
            if r:
                run("UPDATE coupons SET enabled=? WHERE code=?", (0 if r["enabled"] else 1, code))
        elif act == "del":
            run("DELETE FROM coupons WHERE code=?", (code,))
            log_event("admin", uid, f"ኩፖን ተሰርዟል: {code}")
        t, mk = coupons_screen()
        return show(c, t, mk)

    # ─────────── ❓ FAQ (አድሚን) ───────────
    if k == "fa":
        act = p[1]
        if act == "home":
            t, mk = faq_admin_screen()
            return show(c, t, mk)
        if act == "add":
            STATE[uid] = {"step": "adm_fq_q"}
            return show(c, f"❓ <b>አዲስ ጥያቄ</b>\n{LINE}\nጥያቄውን ይላኩ 👇", kb([[("↩️ ተመለስ", "fa:home")]]))
        if act == "del":
            run("DELETE FROM faq WHERE id=?", (int(p[2]),))
            t, mk = faq_admin_screen()
            return show(c, t, mk)
        return

    # ─────────── 💾 Backup / Export ───────────
    if k == "ex":
        act = p[1]
        if act == "home":
            return show(c, f"💾 <b>Backup • Export</b>\n{LINE}\nCSV ፋይሎች (Excel ይከፍታቸዋል) እና የ DB ቅጂ።\n"
                           f"<i>ራስ-ሰር Backup በየቀኑ ለባለቤቶች ይላካል።</i>",
                        kb([[("📥 P2P ትዕዛዞች CSV", "ex:o"), ("📥 Store ትዕዛዞች CSV", "ex:s")],
                            [("📥 ተጠቃሚዎች CSV", "ex:u")],
                            [("💾 DB Backup አሁን", "ex:bk")],
                            [("⬅️ ተመለስ", "ad:home")]]))
        try:
            if act == "o":
                bot.send_document(cid, export_orders(), caption="📥 P2P ትዕዛዞች")
            elif act == "s":
                bot.send_document(cid, export_sorders(), caption="📥 Store ትዕዛዞች")
            elif act == "u":
                bot.send_document(cid, export_users(), caption="📥 ተጠቃሚዎች")
            elif act == "bk":
                if not is_owner(uid):
                    return send(cid, "⛔️ ይህ ለባለቤቶች ብቻ ነው።")
                send_backup(cid)
                log_event("admin", uid, "Manual backup")
        except Exception:
            log.exception("export")
            send(cid, "⚠️ ፋይሉን መላክ አልተቻለም።")
        return

    # ─────────── 🛍 STORE አስተዳደር ───────────
    if k == "sm":
        act = p[1]
        if act == "home":
            t, mk = store_admin_home()
            return show(c, t, mk)
        if act == "tog":
            SET["store_open"] = not SET.get("store_open", True)
            save_settings()
            log_event("admin", uid, f"Store {'ተከፍቷል' if SET['store_open'] else 'ተዘግቷል'}")
            t, mk = store_admin_home()
            return show(c, t, mk)
        if act == "ord":  # sm:ord:pending|all
            if p[2] == "pending":
                rows_db = all_("SELECT * FROM sorders WHERE status='pending' ORDER BY id LIMIT 20")
                title = "⏳ <b>በመጠባበቅ ላይ ያሉ Store ትዕዛዞች</b>"
            else:
                rows_db = all_("SELECT * FROM sorders ORDER BY id DESC LIMIT 20")
                title = "🗂 <b>የStore ትዕዛዞች ታሪክ (የመጨረሻ 20)</b>"
            if not rows_db:
                return show(c, "✅ ምንም ትዕዛዝ የለም።", back_kb("sm:home", "⬅️ ተመለስ"))
            rows = [[(f"{STATUS_EMO[o['status']]} #S{o['id']} • {short(o['service_name'], 22)}", f"sa:v:{o['id']}", "none")]
                    for o in rows_db]
            rows.append([("⬅️ ተመለስ", "sm:home")])
            return show(c, title, kb(rows))
        if act == "cats":
            t, mk = cats_screen()
            return show(c, t, mk)
        if act == "cadd":
            STATE[uid] = {"step": "adm_cadd"}
            return show(c, f"📂 <b>አዲስ ምድብ</b>\n{LINE}\nየምድቡን ስም ይላኩ\nለምሳሌ: <i>⭐️ Premium</i>",
                        kb([[("↩️ ተመለስ", "sm:cats")]]))
        if act == "ctog":
            cat = get_cat(int(p[2]))
            if cat:
                run("UPDATE categories SET enabled=? WHERE id=?", (0 if cat["enabled"] else 1, cat["id"]))
            t, mk = cats_screen()
            return show(c, t, mk)
        if act == "cdel":
            cid_ = int(p[2])
            n = get("SELECT COUNT(*) n FROM services WHERE cat_id=?", (cid_,))["n"]
            if n:
                return send(cid, f"⚠️ ይህ ምድብ {n} አገልግሎት አለው። መጀመሪያ እነሱን ይሰርዙ ወይም ያጥፉ።")
            run("DELETE FROM categories WHERE id=?", (cid_,))
            log_event("admin", uid, f"ምድብ #{cid_} ተሰርዟል")
            t, mk = cats_screen()
            return show(c, t, mk)
        if act == "svcs":
            t, mk = svcs_screen()
            return show(c, t, mk)
        if act == "sadd":
            cats = all_("SELECT * FROM categories ORDER BY id")
            if not cats:
                return show(c, "⚠️ መጀመሪያ ምድብ ይፍጠሩ።", kb([[("➕ ምድብ ፍጠር", "sm:cadd")], [("⬅️ ተመለስ", "sm:svcs")]]))
            rows = [[(f"📂 {x['name']}", f"sm:sac:{x['id']}")] for x in cats]
            rows.append([("⬅️ ተመለስ", "sm:svcs")])
            return show(c, "➕ <b>አዲስ አገልግሎት</b>\nየትኛው ምድብ ውስጥ ይግባ?", kb(rows))
        if act == "sac":
            STATE[uid] = {"step": "adm_sw", "i": 0, "d": {"cat_id": int(p[2])}}
            return show(c, f"➕ <b>አዲስ አገልግሎት</b> (1/{len(SW_FIELDS)})\n{LINE}\n{SW_FIELDS[0][1]}",
                        kb([[("↩️ ተመለስ", "sm:svcs")]]))
        if act == "s":
            if not get_svc(int(p[2])):
                return
            t, mk = svc_admin(int(p[2]))
            return show(c, t, mk)
        if act == "se":  # sm:se:id:field
            sid, field = int(p[2]), p[3]
            if field not in SW_DICT or not get_svc(sid):
                return
            STATE[uid] = {"step": "adm_se", "sid": sid, "field": field}
            return show(c, f"✏️ <b>ማስተካከያ</b>\n{LINE}\n{SW_DICT[field]}", kb([[("↩️ ተመለስ", f"sm:s:{sid}")]]))
        if act == "stog":
            s = get_svc(int(p[2]))
            if s:
                run("UPDATE services SET enabled=? WHERE id=?", (0 if s["enabled"] else 1, s["id"]))
                t, mk = svc_admin(s["id"])
                return show(c, t, mk)
            return
        if act == "spin":
            s = get_svc(int(p[2]))
            if s:
                run("UPDATE services SET pin=? WHERE id=?", (0 if s["pin"] else 1, s["id"]))
                t, mk = svc_admin(s["id"])
                return show(c, t, mk)
            return
        if act == "sdel":
            s = get_svc(int(p[2]))
            if not s:
                return
            return show(c, f"🗑 «<b>{esc(s['name'])}</b>» ይሰረዝ?",
                        kb([[("✅ አዎ ሰርዝ", f"sm:sdelok:{s['id']}"), ("❌ ተመለስ", f"sm:s:{s['id']}")]]))
        if act == "sdelok":
            s = get_svc(int(p[2]))
            if s:
                run("DELETE FROM services WHERE id=?", (s["id"],))
                log_event("admin", uid, f"አገልግሎት ተሰርዟል: {s['name']}")
            t, mk = svcs_screen()
            return show(c, t, mk)
        return

    # ─────────── 🪙 WALLETS ───────────
    if k == "wl":
        act = p[1]
        ws = SET.setdefault("wallets", [])
        if act == "home":
            t, mk = wallets_screen()
            return show(c, t, mk)
        if act == "add":
            rows, row = [], []
            for n in NETWORKS:
                row.append((n, f"wl:net:{n}", "primary"))
                if len(row) == 3:
                    rows.append(row)
                    row = []
            if row:
                rows.append(row)
            rows.append([("✍️ ሌላ network", "wl:net:OTHER")])
            rows.append([("⬅️ ተመለስ", "wl:home")])
            return show(c, f"➕ <b>አዲስ Wallet</b>\n{LINE}\nNetwork ይምረጡ 👇", kb(rows))
        if act == "net":
            if p[2] == "OTHER":
                STATE[uid] = {"step": "adm_w_net"}
                return show(c, "✍️ የ Network ስም ይላኩ (ለምሳሌ <code>ARBITRUM</code>)", kb([[("↩️ ተመለስ", "wl:home")]]))
            STATE[uid] = {"step": "adm_w_coin", "net": p[2]}
            return show(c, f"🪙 Network: <b>{esc(p[2])}</b>\nCoin ይላኩ (ለምሳሌ <code>USDT</code>)", kb([[("↩️ ተመለስ", "wl:home")]]))
        if act in ("v", "tog", "del", "ea", "em"):
            i = int(p[2])
            if i >= len(ws):
                return
            if act == "v":
                t, mk = wallet_detail(i)
                return show(c, t, mk)
            if act == "tog":
                ws[i]["enabled"] = not ws[i].get("enabled", True)
                save_settings()
                log_event("admin", uid, f"Wallet {ws[i]['coin']}/{ws[i]['network']} {'ተከፍቷል' if ws[i]['enabled'] else 'ተዘግቷል'}")
                t, mk = wallet_detail(i)
                return show(c, t, mk)
            if act == "del":
                w = ws.pop(i)
                save_settings()
                log_event("admin", uid, f"Wallet ተሰርዟል {w['coin']}/{w['network']}")
                t, mk = wallets_screen()
                return show(c, t, mk)
            what = "addr" if act == "ea" else "memo"
            STATE[uid] = {"step": "adm_w_edit", "i": i, "what": what}
            ask = "📍 አዲሱን አድራሻ ይላኩ 👇" if what == "addr" else "🏷 አዲሱን Memo/Tag ይላኩ (ለማጽዳት <code>-</code>) 👇"
            return show(c, ask, kb([[("↩️ ተመለስ", f"wl:v:{i}")]]))
        return

    # ─────────── 🔘 CUSTOM BUTTONS ───────────
    if k == "cm":
        act = p[1]
        if act == "home":
            t, mk = cbtn_screen()
            return show(c, t, mk)
        if act == "add":
            return show(c, f"➕ <b>አዲስ ቁልፍ</b>\n{LINE}\nየቁልፉ አይነት ይምረጡ 👇",
                        kb([[("📄 መረጃ (ጽሑፍ + ፎቶ)", "cm:t:info")], [("🔗 ሊንክ", "cm:t:url")],
                            [("⬅️ ተመለስ", "cm:home")]]))
        if act == "t":
            STATE[uid] = {"step": "adm_cb", "kind": p[2], "stage": "label"}
            return show(c, "🏷 የቁልፉን <b>ስም</b> ይላኩ\nለምሳሌ: <i>💎 Premium ዋጋ</i>", kb([[("↩️ ተመለስ", "cm:home")]]))
        if act == "tog":
            b = get("SELECT * FROM cbtns WHERE id=?", (int(p[2]),))
            if b:
                run("UPDATE cbtns SET enabled=? WHERE id=?", (0 if b["enabled"] else 1, b["id"]))
            t, mk = cbtn_screen()
            return show(c, t, mk)
        if act == "del":
            run("DELETE FROM cbtns WHERE id=?", (int(p[2]),))
            log_event("admin", uid, f"Custom button #{p[2]} ተሰርዟል")
            t, mk = cbtn_screen()
            return show(c, t, mk)
        return

    # ─────────── አድሚን ፓነል ───────────
    if d == "ad:home":
        t, mk = admin_home()
        return show(c, t, mk)

    if d == "ad:svc":
        SET["service_open"] = not SET["service_open"]
        save_settings()
        log_event("admin", uid, f"P2P አገልግሎት {'ተከፍቷል' if SET['service_open'] else 'ተዘግቷል'}")
        t, mk = admin_home()
        return show(c, t, mk)

    if d == "ad:stats":
        return show(c, stats_text(), kb([[("🔄 አድስ", "ad:stats"), ("🗞 የዛሬ ሪፖርት", "ad:report")], [("⬅️ ተመለስ", "ad:home")]]))

    if d == "ad:report":
        return show(c, daily_report_text(), back_kb("ad:stats", "⬅️ ስታቲስቲክስ"))

    if d == "ad:pend":
        t, mk = orders_list_screen("pending", 0)
        return show(c, t, mk)

    if d == "ad:feat":
        t, mk = features_screen()
        return show(c, t, mk)

    if k == "ad" and p[1] == "ft":
        key = p[2]
        if key in dict(FEATURES):
            SET[key] = not SET.get(key, True)
            save_settings()
            log_event("admin", uid, f"{key} → {SET[key]}")
        t, mk = features_screen()
        return show(c, t, mk)

    if d == "ad:plat":
        t, mk = plat_list()
        return show(c, t, mk)

    if k == "ad" and p[1] == "pl":
        if p[2] in SET["platforms"]:
            t, mk = plat_detail(p[2])
            return show(c, t, mk)
        return

    if k == "ad" and p[1] == "tog":
        if p[2] in SET["platforms"]:
            SET["platforms"][p[2]]["enabled"] = not SET["platforms"][p[2]]["enabled"]
            save_settings()
            log_event("admin", uid, f"{p[2]} {'ተከፍቷል' if SET['platforms'][p[2]]['enabled'] else 'ተዘግቷል'}")
            t, mk = plat_detail(p[2])
            return show(c, t, mk)
        return

    if k == "ep":  # ep:platform:field
        plat, field = p[1], p[2]
        if plat not in SET["platforms"] or field not in ("buy", "sell", "min", "max", "uid"):
            return
        names = {"buy": "🟢 የግዢ ዋጋ", "sell": "🔴 የሽያጭ ዋጋ", "min": "📉 ዝቅተኛ መጠን ($)",
                 "max": "📈 ከፍተኛ መጠን ($)", "uid": f"🆔 የእኛ {plat} UID"}
        STATE[uid] = {"step": "adm_plat", "plat": plat, "field": field}
        return show(c, f"{names[field]}\n{LINE}\nአሁን: <b>{esc(SET['platforms'][plat][field])}</b>\n\nአዲስ ዋጋ ይላኩ 👇",
                    kb([[("↩️ ተመለስ", f"ad:pl:{plat}")]]))

    if d == "ad:methods":
        t, mk = methods_screen()
        return show(c, t, mk)

    if k == "ad" and p[1] == "mdel":
        i = int(p[2])
        if i < len(SET["methods"]):
            m_ = SET["methods"].pop(i)
            save_settings()
            log_event("admin", uid, f"የክፍያ መንገድ ተሰርዟል: {m_['name']}")
        t, mk = methods_screen()
        return show(c, t, mk)

    if d == "ad:madd":
        STATE[uid] = {"step": "adm_madd"}
        return show(c, f"➕ <b>አዲስ የክፍያ መንገድ</b>\n{LINE}\nበዚህ ቅርጸት ይላኩ:\n\n"
                       f"<code>ስም | አካውንት | የባለቤት ስም</code>\n\nለምሳሌ:\n<code>Telebirr | 0911223344 | አበበ ከበደ</code>",
                    kb([[("↩️ ተመለስ", "ad:methods")]]))

    if d == "ad:texts":
        t, mk = texts_screen()
        return show(c, t, mk)

    if k == "ed":
        key = p[1]
        label = dict(TEXT_KEYS).get(key)
        if not label:
            return
        STATE[uid] = {"step": "adm_text", "key": key}
        hint = "\n(ለማጽዳት <code>-</code> ይላኩ)" if key in ("log_channel", "work_hours") else ""
        return show(c, f"{label}\n{LINE}\nአሁን:\n<code>{esc(SET.get(key, ''))}</code>\n\nአዲሱን ይላኩ 👇{hint}",
                    kb([[("↩️ ተመለስ", "ad:texts")]]))

    if d == "ad:banner":
        STATE[uid] = {"step": "adm_banner"}
        return show(c, f"🖼 <b>ባነር</b>\n{LINE}\nየሚፈልጉትን ባነር <b>ፎቶ</b> እዚህ ይላኩ (ይመረጣል 2:1 — ለምሳሌ 1280×640)።\n"
                       f"አሁን: {'✅ አለ' if SET.get('banner_file_id') else '❌ የለም'}",
                    kb([[("🗑 ባነር አጥፋ", "ad:bnr_reset")], [("↩️ ተመለስ", "ad:home")]]))

    if d == "ad:bnr_reset":
        SET["banner_file_id"] = ""
        save_settings()
        log_event("admin", uid, "ባነር ተወግዷል")
        t, mk = admin_home()
        return show(c, "🗑 ባነር ተወግዷል።\n\n" + t, mk)

    if d == "ad:bc":
        STATE[uid] = {"step": "adm_bc"}
        return show(c, f"📢 <b>ብሮድካስት</b>\n{LINE}\nለሁሉም ተጠቃሚዎች የሚላከውን መልዕክት ይላኩ (ጽሑፍ፣ ፎቶ + ጽሑፍ...)።",
                    kb([[("↩️ ተመለስ", "ad:home")]]))

    if d == "ad:bcgo":
        st = STATE.pop(uid, None)
        if not st or st.get("step") != "adm_bc_confirm":
            return
        safe_delete(cid, c.message.message_id)
        threading.Thread(target=do_broadcast, args=(cid, st["src"][0], st["src"][1]), daemon=True).start()
        return

    if d == "ad:ban":
        STATE[uid] = {"step": "adm_ban"}
        return show(c, f"🚫 <b>Ban / Unban</b>\n{LINE}\nየተጠቃሚውን Telegram ID ይላኩ። (ታግዶ ከሆነ ይፈታል፤ ካልሆነ ይታገዳል)",
                    kb([[("↩️ ተመለስ", "ad:home")]]))

    if d == "ad:admins":
        if not is_owner(uid):
            return send(cid, "⛔️ ይህ ለባለቤቶች ብቻ ነው።")
        t, mk = admins_screen()
        return show(c, t, mk)

    if d == "ad:aadd":
        if not is_owner(uid):
            return
        STATE[uid] = {"step": "adm_aadd"}
        return show(c, f"➕ <b>አድሚን ጨምር</b>\n{LINE}\nየአዲሱን አድሚን Telegram ID ይላኩ። (/myid ይጠቀሙ)",
                    kb([[("↩️ ተመለስ", "ad:admins")]]))

    if k == "ad" and p[1] == "adel":
        if not is_owner(uid):
            return
        aid = int(p[2])
        SET["extra_admins"] = [x for x in SET.get("extra_admins", []) if int(x) != aid]
        save_settings()
        log_event("admin", uid, f"አድሚን ተወግዷል: {aid}")
        t, mk = admins_screen()
        return show(c, t, mk)


# ════════════════════════════════════════════════════════════════
#  MESSAGE ROUTER (ጽሑፍ / ፎቶ በ state መሰረት)
# ════════════════════════════════════════════════════════════════
@bot.message_handler(content_types=["text", "photo"])
def on_message(m):
    if m.chat.type != "private":
        return
    uid = m.from_user.id
    if flooded(uid):
        return
    touch_user(m.from_user)
    if blocked(m):
        return
    if m.content_type == "text" and m.text.startswith("/"):
        return
    st = STATE.get(uid)
    if not st:
        if m.content_type == "text":
            send_home(m.chat.id, uid)
        return
    try:
        if st["step"].startswith("adm_"):
            if is_admin(uid):
                admin_step(m, st)
        else:
            user_step(m, st)
    except Exception as e:
        log.exception("message step error")
        log_event("error", uid, f"step {st.get('step')}: {e}")
        send(m.chat.id, "⚠️ ስህተት ተፈጠረ። እባክዎ /start ብለው እንደገና ይሞክሩ።")


def new_ticket_notice(t, photo=None):
    notify_admins("🔔 <b>አዲስ ትኬት መልዕክት</b>\n" + ticket_text(t, admin=True), ticket_admin_kb(t), photo)


def user_step(m, st):
    uid = m.from_user.id
    cid = m.chat.id
    step = st["step"]
    t = (m.text or "").strip() if m.content_type == "text" else ""
    pl = SET["platforms"].get(st.get("plat"))

    if step == "calc":
        try:
            amt = round(float(t.replace(",", ".").replace("$", "")), 2)
            if not math.isfinite(amt):
                raise ValueError("Invalid amount")
            assert 0 < amt < 10_000_000
        except Exception:
            return send(cid, "⚠️ ቁጥር ብቻ ያስገቡ (ለምሳሌ: <code>50</code>)።", back_kb())
        tx, mk = calc_screen(uid, amt)
        return send(cid, tx, mk)

    if step == "uid":
        if not (t.isdigit() and 4 <= len(t) <= 15):
            return send(cid, "⚠️ UID ትክክል አይደለም። ቁጥር ብቻ ያስገቡ (ለምሳሌ: <code>123456789</code>)።", cancel_kb())
        st["puid"] = t
        st["step"] = "amount"
        rate = eff_rate(uid, pl, st["kind"])
        return send(cid, f"💵 <b>የዶላር መጠን</b> ያስገቡ\n{LINE}\n💱 1$ = {rate:,.2f} {cur()}\n"
                         f"📉 ዝቅተኛ ${pl['min']:g}  •  📈 ከፍተኛ ${pl['max']:g}", cancel_kb())

    if step == "amount":
        try:
            amt = round(float(t.replace(",", ".").replace("$", "")), 2)
            if not math.isfinite(amt):
                raise ValueError("Invalid amount")
        except ValueError:
            return send(cid, "⚠️ ቁጥር ብቻ ያስገቡ (ለምሳሌ: <code>50</code>)።", cancel_kb())
        if amt < pl["min"] or amt > pl["max"]:
            return send(cid, f"⚠️ መጠኑ በ <b>${pl['min']:g}</b> እና <b>${pl['max']:g}</b> መካከል መሆን አለበት።", cancel_kb())
        lim = float(SET.get("daily_limit", 0) or 0)
        if lim > 0 and used_today(uid) + amt > lim:
            left = max(0.0, lim - used_today(uid))
            return send(cid, f"📏 ዕለታዊ ገደብ <b>${lim:,.2f}</b> ነው። ዛሬ የቀረዎት: <b>${left:,.2f}</b>።", cancel_kb())
        rate = eff_rate(uid, pl, st["kind"])
        st.update(amount=amt, rate=rate, total=round(amt * rate, 2), step="method")
        rows = [[(f"💳 {mt['name']}", f"pm:{i}")] for i, mt in enumerate(SET["methods"])]
        rows.append([("❌ ሰርዝ", "x:cancel")])
        q = "በየትኛው መንገድ ይከፍላሉ?" if st["kind"] == "buy" else "ብሩ በየትኛው መንገድ ይላክልዎት?"
        return send(cid, f"💵 ${amt:,.2f} ⇄ 💰 <b>{st['total']:,.2f} {cur()}</b>\n{LINE}\n💳 {q}", kb(rows))

    if step == "acct":
        if not (3 <= len(t) <= 120):
            return send(cid, "⚠️ አካውንት ቁጥር እና ስም በትክክል ያስገቡ።", cancel_kb())
        st["account"] = t
        st["step"] = "proof"
        return send(cid, f"🧾 <b>የትዕዛዝ ማጠቃለያ</b>\n{LINE}\n"
                         f"🏦 {esc(st['plat'])} • የእርስዎ UID <code>{esc(st['puid'])}</code>\n"
                         f"💰 የሚያገኙት: <b>{st['total']:,.2f} {cur()}</b>\n"
                         f"💳 {esc(st['method'])}: <code>{esc(t)}</code>\n\n"
                         f"👉 አሁን <b>${st['amount']:,.2f}</b> ወደ የእኛ {esc(st['plat'])} UID ይላኩ (Internal Transfer):\n"
                         f"🆔 <code>{esc(pl['uid'])}</code>\n\n"
                         f"📸 ከላኩ በኋላ የዝውውሩን <b>screenshot</b> እዚህ ይላኩ።", cancel_kb())

    if step == "proof":
        if m.content_type != "photo":
            return send(cid, "📸 እባክዎ <b>screenshot ፎቶ</b> ይላኩ።", cancel_kb())
        STATE.pop(uid, None)
        return create_order(m, st, m.photo[-1].file_id)

    # ── Store ──
    if step == "s_input":
        if not (1 <= len(t) <= 300):
            return send(cid, "⚠️ እባክዎ መረጃውን በጽሑፍ ያስገቡ።", cancel_kb())
        st["input"] = t
        return store_next(m.from_user, cid, st)

    if step == "s_pay":
        return send(cid, "💳 እባክዎ ከላይ ካሉት የክፍያ መንገዶች አንዱን ይጫኑ።", cancel_kb())

    if step == "s_coupon":
        r, err = coupon_check(t, uid)
        if err:
            return send(cid, err + "\nሌላ ኮድ ይላኩ ወይም ተመለስ ይጫኑ።", kb([[("↩️ ተመለስ", "cp:back")]]))
        st["coupon"], st["pct"] = r["code"], float(r["pct"])
        send(cid, f"✅ ኩፖን ተተግብሯል: <b>-{r['pct']:g}%</b> 🎉")
        return store_next(m.from_user, cid, st)

    if step == "s_proof":
        if m.content_type == "photo":
            STATE.pop(uid, None)
            return create_sorder(m.from_user, cid, st, m.photo[-1].file_id, (m.caption or "").strip()[:200])
        if st.get("pay_kind") == "crypto" and 8 <= len(t) <= 200 and " " not in t:
            STATE.pop(uid, None)
            return create_sorder(m.from_user, cid, st, "", t)
        msg = ("📸 <b>screenshot</b> ወይም <b>TXID</b> ይላኩ።" if st.get("pay_kind") == "crypto"
               else "📸 እባክዎ <b>screenshot ፎቶ</b> ይላኩ።")
        return send(cid, msg, cancel_kb())

    # ── 🎫 Tickets ──
    if step in ("t_new", "t_reply"):
        body = t or (m.caption or "").strip()
        if not body and m.content_type != "photo":
            return send(cid, "✍️ መልዕክት ይጻፉ።")
        line = f"👤 {now_str()[5:16]}: {body[:800] or '[📸 ፎቶ]'}" + (" [📸]" if m.content_type == "photo" and body else "")
        photo = m.photo[-1].file_id if m.content_type == "photo" else None
        name = ((m.from_user.first_name or "") + (" " + m.from_user.last_name if m.from_user.last_name else "")).strip()
        STATE.pop(uid, None)
        if step == "t_new":
            cu = run("INSERT INTO tickets(user_id,username,name,thread,status,created,updated) VALUES(?,?,?,?,?,?,?)",
                     (uid, m.from_user.username or "", name, line, "open", now_str(), now_str()))
            tid = cu.lastrowid
        else:
            tid = st["tid"]
            tk = get("SELECT * FROM tickets WHERE id=? AND user_id=?", (tid, uid))
            if not tk or tk["status"] != "open":
                return send(cid, "ℹ️ ይህ ትኬት ተዘግቷል።", back_kb("m:support", "⬅️ ድጋፍ"))
            run("UPDATE tickets SET thread=?, updated=? WHERE id=?", ((tk["thread"] + "\n" + line)[-3500:], now_str(), tid))
        tk = get("SELECT * FROM tickets WHERE id=?", (tid,))
        send(cid, f"✅ <b>ትኬት #{tid}</b> ተልኳል። አድሚን በቅርቡ ይመልስልዎታል። 🙏",
             kb([[("🎫 ትኬቶቼ", "tk:list"), ("🏠 ዋና", "m:home")]]))
        new_ticket_notice(tk, photo)
        log_event("ticket", uid, f"ትኬት #{tid} {'ተከፍቷል' if step == 't_new' else 'ምላሽ'}")
        return


def admin_step(m, st):
    uid = m.from_user.id
    cid = m.chat.id
    step = st["step"]
    t = (m.text or "").strip() if m.content_type == "text" else ""

    if step == "adm_receipt":
        if m.content_type != "photo":
            return send(cid, "📸 እባክዎ screenshot ፎቶ ይላኩ።")
        STATE.pop(uid, None)
        return finalize_ok(st["oid"], uid, m.photo[-1].file_id, st.get("ref"))

    if step == "adm_reject":
        if not t:
            return send(cid, "✍️ ምክንያት ይጻፉ ወይም <code>-</code> ይላኩ።")
        STATE.pop(uid, None)
        return finalize_no(st["oid"], uid, "" if t == "-" else t[:300], st.get("ref"))

    # ── Store orders ──
    if step == "adm_s_deliver":
        if m.content_type == "photo":
            text, photo = (m.caption or "").strip()[:800], m.photo[-1].file_id
        elif t:
            text, photo = t[:1500], None
        else:
            return send(cid, "✍️ ጽሑፍ ወይም ፎቶ ይላኩ።")
        STATE.pop(uid, None)
        return finalize_s_ok(st["oid"], uid, text, photo, st.get("ref"))

    if step == "adm_s_reject":
        if not t:
            return send(cid, "✍️ ምክንያት ይጻፉ ወይም <code>-</code> ይላኩ።")
        STATE.pop(uid, None)
        return finalize_s_no(st["oid"], uid, "" if t == "-" else t[:300], st.get("ref"))

    # ── 🎫 Ticket reply ──
    if step == "adm_tk_reply":
        body = t or (m.caption or "").strip()
        if not body:
            return send(cid, "✍️ ጽሑፍ ይላኩ።")
        tk = get("SELECT * FROM tickets WHERE id=?", (st["tid"],))
        if not tk:
            STATE.pop(uid, None)
            return
        run("UPDATE tickets SET thread=?, updated=?, status='open' WHERE id=?",
            ((tk["thread"] + f"\n🛡 {now_str()[5:16]}: {body[:800]}")[-3500:], now_str(), tk["id"]))
        STATE.pop(uid, None)
        msg = f"💬 <b>ከድጋፍ ቡድን • ትኬት #{tk['id']}</b>\n{LINE}\n{esc(body)}"
        mk = kb([[("💬 ምላሽ ስጥ", f"tk:u:{tk['id']}")]])
        try:
            if m.content_type == "photo":
                bot.send_photo(tk["user_id"], m.photo[-1].file_id, caption=msg[:1000], reply_markup=mk, parse_mode="HTML")
            else:
                send(tk["user_id"], msg, mk)
            send(cid, f"✅ ለትኬት #{tk['id']} ምላሽ ተልኳል።")
        except Exception:
            send(cid, "⚠️ ለተጠቃሚው መላክ አልተቻለም (ቦቱን አግዷል ሊሆን ይችላል)።")
        log_event("ticket", uid, f"ለትኬት #{tk['id']} ምላሽ")
        return

    # ── Logs / Search ──
    if step == "adm_lgfind":
        if not t.isdigit():
            return send(cid, "⚠️ ቁጥር (Telegram ID) ብቻ ይላኩ።")
        STATE.pop(uid, None)
        tx, mk = logs_view("all", 0, int(t))
        return send(cid, tx, mk)

    if step == "adm_olfind":
        mt = re.fullmatch(r"(?i)(s?)#?(\d+)", t.replace(" ", ""))
        if not mt:
            return send(cid, "⚠️ ቅርጸት: <code>123</code> ወይም <code>S45</code>")
        STATE.pop(uid, None)
        if mt.group(1):
            o = get_sorder(int(mt.group(2)))
            if not o:
                return send(cid, "⚠️ አልተገኘም።")
            return send_proof(cid, o, sorder_text(o, admin=True), admin_sorder_kb(o["id"]) if o["status"] == "pending" else None)
        o = get_order(int(mt.group(2)))
        if not o:
            return send(cid, "⚠️ አልተገኘም።")
        return send_admin_order(cid, o)

    if step == "adm_usfind":
        if not t:
            return send(cid, "✍️ ID፣ @username ወይም ስም ይላኩ።")
        if t.isdigit():
            res = all_("SELECT * FROM users WHERE id=?", (int(t),))
        else:
            q = "%" + t.lstrip("@").lower() + "%"
            res = all_("SELECT * FROM users WHERE lower(username) LIKE ? OR lower(name) LIKE ? LIMIT 10", (q, q))
        STATE.pop(uid, None)
        if not res:
            return send(cid, "⚠️ ተጠቃሚ አልተገኘም።", kb([[("🔎 ደግመህ ፈልግ", "us:find"), ("⬅️ ተመለስ", "us:l:0")]]))
        if len(res) == 1:
            tx, mk = user_admin(res[0]["id"])
            return send(cid, tx, mk)
        rows = [[(f"👤 {short(u['name'] or '—', 18)} • {u['id']}", f"us:v:{u['id']}", "none")] for u in res]
        rows.append([("⬅️ ተመለስ", "us:l:0")])
        return send(cid, f"🔎 <b>{len(res)}</b> ውጤቶች", kb(rows))

    if step == "adm_dm":
        to = st["to"]
        try:
            if m.content_type == "photo":
                bot.send_photo(to, m.photo[-1].file_id,
                               caption=f"✉️ <b>መልዕክት ከአድሚን</b>\n{esc((m.caption or '')[:900])}", parse_mode="HTML")
            elif t:
                send(to, f"✉️ <b>መልዕክት ከአድሚን</b>\n{LINE}\n{esc(t)}", kb([[("✉️ ትኬት ክፈት", "tk:new")]]))
            else:
                return send(cid, "✍️ ጽሑፍ ወይም ፎቶ ይላኩ።")
            send(cid, f"✅ ለ <code>{to}</code> ተልኳል።", kb([[("⬅️ ተጠቃሚ", f"us:v:{to}")]]))
            log_event("admin", uid, f"DM → {to}")
        except Exception:
            send(cid, "⚠️ መላክ አልተቻለም (ቦቱን አግዷል ሊሆን ይችላል)።")
        STATE.pop(uid, None)
        return

    # ── 🎟 Coupons / ❓ FAQ ──
    if step == "adm_cu":
        parts = [x.strip() for x in t.split("|")]
        if len(parts) < 2:
            return send(cid, "⚠️ ቅርጸት: <code>ኮድ | ቅናሽ% | ከፍተኛ አጠቃቀም | ማብቂያ ቀን</code>")
        code = gen_code("PROMO") if parts[0].upper() == "AUTO" else re.sub(r"[^A-Z0-9_]", "", parts[0].upper())[:20]
        if not code:
            return send(cid, "⚠️ ኮዱ ፊደል/ቁጥር መሆን አለበት።")
        try:
            pct = float(parts[1].replace("%", ""))
            assert 0 < pct <= 100
            mx = int(parts[2]) if len(parts) > 2 and parts[2] else 1
        except Exception:
            return send(cid, "⚠️ ቅናሹ 1-100 እና አጠቃቀሙ ሙሉ ቁጥር መሆን አለበት።")
        exp = parts[3] if len(parts) > 3 else ""
        if exp and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", exp):
            return send(cid, "⚠️ ቀን ቅርጸት: <code>2026-12-31</code>")
        if get("SELECT 1 FROM coupons WHERE code=?", (code,)):
            return send(cid, "⚠️ ይህ ኮድ ቀድሞ አለ።")
        run("INSERT INTO coupons(code,pct,max_uses,expires,created) VALUES(?,?,?,?,?)", (code, pct, mx, exp, now_str()))
        STATE.pop(uid, None)
        log_event("admin", uid, f"አዲስ ኩፖን: {code} {pct:g}%")
        tx, mk = coupons_screen()
        return send(cid, f"✅ ተፈጥሯል: <code>{code}</code>\n\n" + tx, mk)

    if step == "adm_fq_q":
        if not t:
            return send(cid, "✍️ ጥያቄውን ይላኩ።")
        st.update(step="adm_fq_a", q=t[:120])
        return send(cid, "💬 አሁን <b>መልሱን</b> ይላኩ 👇")

    if step == "adm_fq_a":
        if not t:
            return send(cid, "✍️ መልሱን ይላኩ።")
        run("INSERT INTO faq(q,a) VALUES(?,?)", (st["q"], t[:1500]))
        STATE.pop(uid, None)
        tx, mk = faq_admin_screen()
        return send(cid, "✅ ተጨምሯል!\n\n" + tx, mk)

    # ── Store: categories / services ──
    if step == "adm_cadd":
        if not t:
            return send(cid, "✍️ ስም ይላኩ።")
        run("INSERT INTO categories(name) VALUES(?)", (t[:40],))
        log_event("admin", uid, f"አዲስ ምድብ: {t[:40]}")
        STATE.pop(uid, None)
        tx, mk = cats_screen()
        return send(cid, "✅ ተጨምሯል!\n\n" + tx, mk)

    if step == "adm_sw":
        i = st["i"]
        field = SW_FIELDS[i][0]
        err = read_field(st["d"], field, m)
        if err:
            return send(cid, err)
        i += 1
        if i < len(SW_FIELDS):
            st["i"] = i
            return send(cid, f"➕ <b>አዲስ አገልግሎት</b> ({i + 1}/{len(SW_FIELDS)})\n{LINE}\n{SW_FIELDS[i][1]}",
                        kb([[("↩️ ተመለስ", "sm:svcs")]]))
        d = st["d"]
        cu = run("INSERT INTO services(cat_id,name,descr,price,cur,prompt,delivery,stock,photo) VALUES(?,?,?,?,?,?,?,?,?)",
                 (d["cat_id"], d["name"], d.get("descr", ""), d.get("price", 0), d.get("cur", "USD"),
                  d.get("prompt", ""), d.get("delivery", ""), d.get("stock", -1), d.get("photo", "")))
        STATE.pop(uid, None)
        log_event("admin", uid, f"አዲስ አገልግሎት: {d['name']}")
        tx, mk = svc_admin(cu.lastrowid)
        return send(cid, "✅ አገልግሎቱ ተፈጥሯል!\n\n" + tx, mk)

    if step == "adm_se":
        sid, field = st["sid"], st["field"]
        d = {}
        err = read_field(d, field, m)
        if err:
            return send(cid, err)
        sets = ", ".join(f"{key}=?" for key in d)
        run(f"UPDATE services SET {sets} WHERE id=?", list(d.values()) + [sid])
        STATE.pop(uid, None)
        log_event("admin", uid, f"አገልግሎት #{sid} ተስተካክሏል ({field})")
        tx, mk = svc_admin(sid)
        return send(cid, "✅ ተቀምጧል!\n\n" + tx, mk)

    # ── Wallets ──
    if step == "adm_w_net":
        if not re.fullmatch(r"[A-Za-z0-9\- ]{2,20}", t or ""):
            return send(cid, "⚠️ ትክክለኛ የ network ስም ይላኩ።")
        st.update(step="adm_w_coin", net=t.upper())
        return send(cid, f"🪙 Network: <b>{esc(st['net'])}</b>\nCoin ይላኩ (ለምሳሌ <code>USDT</code>)")

    if step == "adm_w_coin":
        if not re.fullmatch(r"[A-Za-z0-9]{2,10}", t or ""):
            return send(cid, "⚠️ ትክክለኛ coin ይላኩ (ለምሳሌ <code>USDT</code>)።")
        st.update(step="adm_w_addr", coin=t.upper())
        return send(cid, f"📍 <b>{esc(st['coin'])}</b> • {esc(st['net'])}\nየ wallet <b>አድራሻ</b> ይላኩ 👇")

    if step == "adm_w_addr":
        if not valid_addr(st["net"], t):
            return send(cid, f"⚠️ አድራሻው ለ <b>{esc(st['net'])}</b> ትክክል አይመስልም። በጥንቃቄ እንደገና ይላኩ።")
        st.update(step="adm_w_memo", addr=t)
        return send(cid, "🏷 <b>Memo/Tag</b> ካለ ይላኩ (ለምሳሌ TON/XRP) — ከሌለ <code>-</code> ይላኩ።")

    if step == "adm_w_memo":
        if not t:
            return send(cid, "✍️ Memo ወይም <code>-</code> ይላኩ።")
        SET.setdefault("wallets", []).append({
            "coin": st["coin"], "network": st["net"], "address": st["addr"],
            "memo": "" if t == "-" else t[:60], "enabled": True})
        save_settings()
        STATE.pop(uid, None)
        log_event("admin", uid, f"አዲስ wallet: {st['coin']} {st['net']}")
        tx, mk = wallets_screen()
        return send(cid, "✅ ተጨምሯል!\n\n" + tx, mk)

    if step == "adm_w_edit":
        ws = SET.get("wallets", [])
        i = st["i"]
        if i >= len(ws):
            STATE.pop(uid, None)
            return
        if st["what"] == "addr":
            if not valid_addr(ws[i]["network"], t):
                return send(cid, "⚠️ አድራሻው ትክክል አይመስልም። እንደገና ይላኩ።")
            ws[i]["address"] = t
        else:
            if not t:
                return send(cid, "✍️ Memo ወይም <code>-</code> ይላኩ።")
            ws[i]["memo"] = "" if t == "-" else t[:60]
        save_settings()
        STATE.pop(uid, None)
        log_event("admin", uid, f"Wallet ተስተካክሏል: {ws[i]['coin']} {ws[i]['network']}")
        tx, mk = wallet_detail(i)
        return send(cid, "✅ ተቀምጧል!\n\n" + tx, mk)

    # ── Custom buttons ──
    if step == "adm_cb":
        stage = st["stage"]
        if stage == "label":
            if not t:
                return send(cid, "✍️ ስም ይላኩ።")
            st["label"] = t[:30]
            st["stage"] = "content"
            if st["kind"] == "url":
                return send(cid, "🔗 <b>ሊንክ</b> ይላኩ (<code>https://...</code> ወይም <code>@username</code>)")
            return send(cid, "📝 ቁልፉ ሲነካ የሚታየውን <b>ጽሑፍ</b> ይላኩ")
        if stage == "content":
            if st["kind"] == "url":
                link = ("https://t.me/" + t[1:]) if t.startswith("@") else t
                if not link.startswith(("http://", "https://", "tg://")):
                    return send(cid, "⚠️ ሊንኩ <code>https://</code> ወይም <code>@username</code> መሆን አለበት።")
                run("INSERT INTO cbtns(label,kind,content) VALUES(?,?,?)", (st["label"], "url", link))
                STATE.pop(uid, None)
                log_event("admin", uid, f"አዲስ link button: {st['label']}")
                tx, mk = cbtn_screen()
                return send(cid, "✅ ተጨምሯል!\n\n" + tx, mk)
            if not t:
                return send(cid, "✍️ ጽሑፍ ይላኩ።")
            st["content"] = t[:900]
            st["stage"] = "photo"
            return send(cid, "🖼 ፎቶ ማያያዝ ከፈለጉ ፎቶ ይላኩ — ካልሆነ <code>-</code> ይላኩ።")
        if stage == "photo":
            photo = ""
            if m.content_type == "photo":
                photo = m.photo[-1].file_id
            elif t != "-":
                return send(cid, "🖼 ፎቶ ወይም <code>-</code> ይላኩ።")
            run("INSERT INTO cbtns(label,kind,content,photo) VALUES(?,?,?,?)",
                (st["label"], "info", st["content"], photo))
            STATE.pop(uid, None)
            log_event("admin", uid, f"አዲስ info button: {st['label']}")
            tx, mk = cbtn_screen()
            return send(cid, "✅ ተጨምሯል!\n\n" + tx, mk)

    # ── Settings ──
    if step == "adm_plat":
        plat, field = st["plat"], st["field"]
        pl = SET["platforms"][plat]
        if field == "uid":
            if not (t.isdigit() and 3 <= len(t) <= 20):
                return send(cid, "⚠️ ቁጥር ብቻ ያስገቡ።")
            pl["uid"] = t
        else:
            try:
                v = round(float(t.replace(",", ".")), 4)
                assert v > 0
            except Exception:
                return send(cid, "⚠️ ትክክለኛ ቁጥር ያስገቡ (ከ 0 በላይ)።")
            if field == "min" and v > pl["max"]:
                return send(cid, "⚠️ ዝቅተኛው ከከፍተኛው መብለጥ አይችልም።")
            if field == "max" and v < pl["min"]:
                return send(cid, "⚠️ ከፍተኛው ከዝቅተኛው በታች መሆን አይችልም።")
            if field in ("buy", "sell") and pl[field] != v:
                pl["prev_" + field] = pl[field]   # 🔺🔻 አቅጣጫ ለማሳየት
            pl[field] = v
        save_settings()
        STATE.pop(uid, None)
        log_event("admin", uid, f"{plat} {field} → {pl[field]}")
        tx, mk = plat_detail(plat)
        return send(cid, "✅ ተቀምጧል!\n\n" + tx, mk)

    if step == "adm_madd":
        parts = [x.strip() for x in t.split("|")]
        if len(parts) < 2 or not parts[0] or not parts[1]:
            return send(cid, "⚠️ ቅርጸት: <code>ስም | አካውንት | የባለቤት ስም</code>")
        if parts[0].lower() != "telebirr" or not re.fullmatch(r"(?:09|07)\d{8}", parts[1]):
            return send(cid, "⚠️ Telebirr | 09XXXXXXXX | Name")
        SET["methods"][:] = [{"name": "Telebirr", "account": parts[1][:60],
                               "holder": (parts[2] if len(parts) > 2 else "")[:60]}]
        save_settings()
        STATE.pop(uid, None)
        log_event("admin", uid, f"አዲስ የክፍያ መንገድ: {parts[0][:30]}")
        tx, mk = methods_screen()
        return send(cid, "✅ ተጨምሯል!\n\n" + tx, mk)

    if step == "adm_text":
        key = st["key"]
        if not t:
            return send(cid, "✍️ ጽሑፍ ይላኩ።")
        if key in NUM_MIN:
            if not t.isdigit() or int(t) < NUM_MIN[key] or int(t) > NUM_MAX.get(key, 10 ** 9):
                return send(cid, f"⚠️ ከ {NUM_MIN[key]} እስከ {NUM_MAX.get(key, '∞')} ሙሉ ቁጥር ያስገቡ።")
            SET[key] = int(t)
        elif key in FLOAT_MIN:
            try:
                v = float(t.replace(",", "."))
                assert v >= FLOAT_MIN[key]
            except Exception:
                return send(cid, f"⚠️ ቁጥር ያስገቡ (ቢያንስ {FLOAT_MIN[key]:g})።")
            SET[key] = v
        elif key == "work_hours":
            if t == "-":
                SET[key] = ""
            elif re.fullmatch(r"\d{1,2}\s*-\s*\d{1,2}", t) and all(0 <= int(x) <= 24 for x in re.findall(r"\d+", t)):
                SET[key] = t.replace(" ", "")
            else:
                return send(cid, "⚠️ ቅርጸት: <code>8-23</code> (የኢትዮጵያ ሰዓት) ወይም ለማጽዳት <code>-</code>")
        elif key == "log_channel":
            if t == "-":
                SET[key] = ""
            elif t.lstrip("-").isdigit():
                SET[key] = t
            else:
                return send(cid, "⚠️ የቻናል ID ቁጥር መሆን አለበት (ለምሳሌ <code>-1001234567890</code>)።")
        else:
            SET[key] = t
        save_settings()
        STATE.pop(uid, None)
        log_event("admin", uid, f"ቅንብር ተቀይሯል: {key}")
        tx, mk = texts_screen()
        return send(cid, "✅ ተቀምጧል!\n\n" + tx, mk)

    if step == "adm_banner":
        if m.content_type != "photo":
            return send(cid, "🖼 እባክዎ ፎቶ ይላኩ።")
        SET["banner_file_id"] = m.photo[-1].file_id
        save_settings()
        STATE.pop(uid, None)
        log_event("admin", uid, "ባነር ተቀይሯል")
        return send_screen(cid, "✅ <b>ባነር ተቀይሯል!</b>\n\n" + home_text(uid), main_kb(uid))

    if step == "adm_bc":
        st["step"] = "adm_bc_confirm"
        st["src"] = (cid, m.message_id)
        n = get("SELECT COUNT(*) n FROM users WHERE banned=0")["n"]
        try:
            bot.copy_message(cid, cid, m.message_id)
        except Exception:
            pass
        return send(cid, f"👆 ይህ መልዕክት ለ <b>{n}</b> ተጠቃሚዎች ይላካል። እርግጠኛ ነዎት?",
                    kb([[("✅ ላክ", "ad:bcgo"), ("❌ ሰርዝ", "ad:home")]]))

    if step == "adm_ban":
        if not t.isdigit():
            return send(cid, "⚠️ ቁጥር (Telegram ID) ብቻ ይላኩ።")
        tid = int(t)
        if is_admin(tid):
            return send(cid, "⛔️ አድሚንን ban ማድረግ አይቻልም።")
        run("INSERT OR IGNORE INTO users(id,username,name,joined) VALUES(?,?,?,?)", (tid, "", "", now_str()))
        new = 0 if is_banned(tid) else 1
        run("UPDATE users SET banned=? WHERE id=?", (new, tid))
        STATE.pop(uid, None)
        log_event("admin", uid, f"{'Ban' if new else 'Unban'}: {tid}")
        return send(cid, f"{'🚫 ታግዷል' if new else '✅ ተፈትቷል'}: <code>{tid}</code>",
                    kb([[("⬅️ አድሚን ፓነል", "ad:home")]]))

    if step == "adm_aadd":
        if not is_owner(uid) or not t.isdigit():
            return send(cid, "⚠️ ቁጥር (Telegram ID) ብቻ ይላኩ።")
        aid = int(t)
        if aid not in all_admins():
            SET.setdefault("extra_admins", []).append(aid)
            save_settings()
            log_event("admin", uid, f"አድሚን ተጨምሯል: {aid}")
        STATE.pop(uid, None)
        tx, mk = admins_screen()
        return send(cid, "✅ ተጨምሯል!\n\n" + tx, mk)


# ════════════════════════════════════════════════════════════════
#  ⏰ BACKGROUND JOBS (አስታዋሽ • ዕለታዊ ሪፖርት • Backup) + KEEP-ALIVE
# ════════════════════════════════════════════════════════════════
REMINDED = set()
_LAST = {"report": ""}


def scheduler():
    while True:
        try:
            time.sleep(30)
            # ⏰ የዘገዩ ትዕዛዞች
            lim = int(SET.get("remind_min", 15))
            for o in all_("SELECT id, created, amount, platform FROM orders WHERE status='pending'"):
                key = ("p", o["id"])
                if key not in REMINDED and age_min(o["created"]) >= lim:
                    REMINDED.add(key)
                    notify_admins(f"⏰ <b>ትዕዛዝ #{o['id']}</b> (${o['amount']:g} {esc(o['platform'])}) "
                                  f"ከ {lim} ደቂቃ በላይ እየጠበቀ ነው!", kb([[("👁 ክፈት", f"a:v:{o['id']}", "primary")]]))
            for o in all_("SELECT id, created, service_name FROM sorders WHERE status='pending'"):
                key = ("s", o["id"])
                if key not in REMINDED and age_min(o["created"]) >= lim:
                    REMINDED.add(key)
                    notify_admins(f"⏰ <b>Store #S{o['id']}</b> ({esc(o['service_name'])}) ከ {lim} ደቂቃ በላይ እየጠበቀ ነው!",
                                  kb([[("👁 ክፈት", f"sa:v:{o['id']}", "primary")]]))
            # 🗞 ዕለታዊ ሪፖርት + 💾 Backup
            st_ = eat_struct()
            if st_.tm_hour == int(SET.get("report_hour", 22)) and _LAST["report"] != today_str():
                _LAST["report"] = today_str()
                rep = daily_report_text()
                notify_admins(rep)
                log_channel_send(rep)
                if SET.get("backup_enabled", True):
                    for oid_ in OWNERS:
                        try:
                            send_backup(oid_, "💾 ራስ-ሰር Backup")
                        except Exception:
                            log.exception("auto backup")
                log_event("admin", 0, "ዕለታዊ ሪፖርት + backup ተልኳል")
        except Exception:
            log.exception("scheduler")


def keepalive():
    port = os.getenv("PORT")
    if not port:
        return
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")

        def log_message(self, *a):
            pass

    threading.Thread(target=HTTPServer(("0.0.0.0", int(port)), H).serve_forever, daemon=True).start()
    log.info("🌐 keep-alive server on :%s", port)


# ════════════════════════════════════════════════════════════════
#  RUN
# ════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    try:
        bot.set_my_commands([
            types.BotCommand("start", "🏠 ዋና ገጽ"),
            types.BotCommand("store", "🛍 Store"),
            types.BotCommand("rates", "💱 የዛሬ ዋጋ"),
            types.BotCommand("calc", "🧮 ካልኩሌተር"),
            types.BotCommand("me", "👤 መገለጫዬ"),
            types.BotCommand("ref", "🎁 ጓደኛ ጋብዝ"),
            types.BotCommand("support", "🆘 ድጋፍ / ትኬት"),
            types.BotCommand("help", "📖 እንዴት ይሰራል?"),
            types.BotCommand("cancel", "❌ ሂደት ሰርዝ"),
            types.BotCommand("myid", "🆔 የእኔ ID"),
        ])
    except Exception:
        pass
    #keepalive()
    threading.Thread(target=scheduler, daemon=True).start()
    log_event("user", 0, "ቦቱ ተነስቷል")
    log.info("✅ ቦቱ ተነስቷል: @%s", bot.get_me().username)
    bot.infinity_polling(skip_pending=False, timeout=30, long_polling_timeout=30)
