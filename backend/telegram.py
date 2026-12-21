"""تليجرام: طبقة الاتصال بـ Bot API (إرسال/استقبال/أزرار/تنسيق) + إشعار الإدارة."""
import html
import logging
import re

import httpx

import config
from database import db

log = logging.getLogger("4ma.telegram")
API = "https://api.telegram.org"

# ---------- قائمة الأزرار الثابتة (تظهر أسفل الشات) ----------
MENU_QUERY = {  # نص الزر ← السؤال الفعلي اللي يفهمه المساعد
    "💳 الاشتراكات": "عايز أعرف أسعار الاشتراكات",
    "⏰ المواعيد": "مواعيد الجيم إيه؟",
    "📍 العنوان": "عنوان الجيم فين؟",
    "☕ الكافيه": "فيه كافيه؟ إيه الخدمات؟",
    "🏋️ جدول تمرين": "عايز جدول تمرين",
    "🥗 التغذية": "عايز نظام أكل",
    "📏 حاسبة BMI": "عايز أحسب BMI",
    "📲 سجّلني": "عايز أشترك",
    "💪 أنظمة التمرين": "إيه أنظمة التمرين عندكم؟",
}
_MENU_ROWS = [["💳 الاشتراكات", "⏰ المواعيد"], ["📍 العنوان", "☕ الكافيه"],
              ["🏋️ جدول تمرين", "🥗 التغذية"], ["📏 حاسبة BMI", "📲 سجّلني"], ["💪 أنظمة التمرين", "🔑 تمريني"]]


def main_menu() -> dict:
    return {"keyboard": [[{"text": t} for t in row] for row in _MENU_ROWS],
            "resize_keyboard": True, "is_persistent": True, "input_field_placeholder": "اكتب سؤالك أو اختار من القائمة…"}


def contact_keyboard() -> dict:
    return {"keyboard": [[{"text": "📲 ابعت رقمي", "request_contact": True}], [{"text": "إلغاء"}]],
            "resize_keyboard": True, "one_time_keyboard": True}


def inline_keyboard(labels: list[str], extra: list[tuple[str, str]] | None = None, per_row: int = 2) -> dict | None:
    """أزرار تحت الرسالة. callback_data محدود بـ 64 بايت فنتجاهل الأزرار الأطول."""
    btns = [{"text": t, "callback_data": "q:" + t} for t in labels if len(("q:" + t).encode()) <= 64]
    rows = [btns[i:i + per_row] for i in range(0, len(btns), per_row)]
    rows += [[{"text": t, "callback_data": d}] for t, d in (extra or [])]
    return {"inline_keyboard": rows} if rows else None


# ---------- التنسيق ----------
def to_html(text: str) -> str:
    """نص الردود بصيغة **غامق** ← HTML تفهمه تليجرام (مع تهريب أي رموز)."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text, quote=False))


def _chunks(text: str, limit: int = 3900) -> list[str]:
    out = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        cut = cut if cut > limit // 2 else limit
        out.append(text[:cut])
        text = text[cut:].lstrip("\n")
    return out + [text]


# ---------- الاتصال ----------
async def _post(method: str, params: dict, timeout: float = 20) -> dict:
    """يرجع دائماً dict فيه ok/result أو error_code/description ولا يرفع استثناء."""
    if not config.TELEGRAM_BOT_TOKEN:
        return {"ok": False, "error_code": 0, "description": "TELEGRAM_BOT_TOKEN غير مضبوط"}
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(f"{API}/bot{config.TELEGRAM_BOT_TOKEN}/{method}", json=params)
        try:
            data = r.json()
        except ValueError:
            data = {"ok": False, "description": r.text[:200]}
        if not isinstance(data, dict):
            data = {"ok": False, "description": str(data)[:200]}
        if r.status_code >= 400:
            data["ok"] = False
            data.setdefault("error_code", r.status_code)
        return data
    except httpx.HTTPError as e:
        return {"ok": False, "error_code": 0, "description": f"network: {e}"}


async def call(method: str, **params):
    """يرجع result أو None عند الفشل (مع تسجيل السبب)."""
    d = await _post(method, params)
    if not d.get("ok"):
        log.warning("Telegram %s failed: %s %s", method, d.get("error_code"), d.get("description"))
        return None
    return d.get("result", True)


async def send_message(chat_id: str | int, text: str, reply_markup: dict | None = None) -> bool:
    if not config.TELEGRAM_BOT_TOKEN:
        return False
    parts, ok = _chunks(text), True
    for i, part in enumerate(parts):
        last = i == len(parts) - 1
        payload = {"chat_id": chat_id, "text": to_html(part), "parse_mode": "HTML", "disable_web_page_preview": True}
        if reply_markup and last:
            payload["reply_markup"] = reply_markup
        d = await _post("sendMessage", payload)
        if not d.get("ok") and d.get("error_code") == 400 and "parse" in str(d.get("description", "")).lower():
            payload.update(text=part)  # تنسيق مرفوض ← أعد الإرسال كنص عادي
            payload.pop("parse_mode")
            d = await _post("sendMessage", payload)
        if not d.get("ok"):
            log.error("Telegram sendMessage error %s: %s", d.get("error_code"), d.get("description"))
        ok = ok and bool(d.get("ok"))
    return ok


async def send_action(chat_id, action: str = "typing") -> None:
    await _post("sendChatAction", {"chat_id": chat_id, "action": action}, timeout=8)


async def answer_callback(callback_id: str, text: str = "") -> None:
    await _post("answerCallbackQuery", {"callback_query_id": callback_id, "text": text[:200]}, timeout=8)


async def clear_buttons(chat_id, message_id) -> None:
    """يشيل أزرار الرسالة القديمة بعد الضغط عليها عشان ما تتراكم أزرار قديمة."""
    if message_id:
        await _post("editMessageReplyMarkup", {"chat_id": chat_id, "message_id": message_id,
                                               "reply_markup": {"inline_keyboard": []}}, timeout=8)


async def delete_message(chat_id, message_id) -> None:
    if message_id:
        await _post("deleteMessage", {"chat_id": chat_id, "message_id": message_id}, timeout=8)


# ---------- الاستقبال ----------
def extract(update: dict) -> dict | None:
    """يحوّل تحديث تليجرام لشكل موحّد: kind = message | callback | contact."""
    cb = update.get("callback_query")
    if cb:
        m = cb.get("message") or {}
        chat = (m.get("chat") or {}).get("id")
        if not chat or not cb.get("data"):
            return None
        return {"kind": "callback", "chat_id": chat, "text": cb["data"], "callback_id": cb.get("id"),
                "message_id": m.get("message_id"), "name": (cb.get("from") or {}).get("first_name", ""),
                "update_id": update.get("update_id")}
    m = update.get("message") or {}
    chat = m.get("chat") or {}
    if not chat.get("id") or chat.get("type", "private") != "private":  # نرد في الخاص فقط
        return None
    base = {"chat_id": chat["id"], "name": (m.get("from") or {}).get("first_name", ""),
            "message_id": m.get("message_id"), "update_id": update.get("update_id")}
    contact = m.get("contact")
    if contact and contact.get("phone_number"):
        return {**base, "kind": "contact", "text": "", "phone": str(contact["phone_number"]),
                "name": contact.get("first_name") or base["name"]}
    if m.get("photo"):
        return {**base, "kind": "photo", "text": "", "file_id": m["photo"][-1]["file_id"]}
    if not m.get("text"):
        return None
    return {**base, "kind": "message", "text": m["text"]}


# ---------- الإدارة ----------
def owner_ids() -> set[str]:
    """أرقام شاتات الإدارة: من .env + اللي سجّلت نفسها بأمر /admin."""
    ids = {x.strip() for x in config.TELEGRAM_OWNER_CHAT_ID.split(",") if x.strip()}
    with db() as c:
        ids |= {r["chat_id"] for r in c.execute("SELECT chat_id FROM bot_owners")}
    return ids


async def notify_owner(text: str) -> None:
    """إشعار فوري لكل أصحاب الجيم المسجلين."""
    for chat_id in owner_ids():
        await send_message(chat_id, text)
