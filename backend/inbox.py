"""صندوق المحادثات: صاحب الجيم يشوف كل المحادثات (موقع • تليجرام • واتساب • ماسنجر • إنستجرام) ويرد عليها بنفسه،
والأسئلة اللي المساعد معرفش يجاوبها بتتجمّع هنا لحد ما الإدارة تتعامل معاها."""
import logging
import secrets

import config
import meta
import telegram as tg
from database import db

log = logging.getLogger("4ma.inbox")
CHANNEL_AR = {"website": "الموقع", "whatsapp": "واتساب", "facebook": "ماسنجر", "instagram": "إنستجرام", "telegram": "تليجرام"}

_HUMAN = "(c.human_until IS NOT NULL AND c.human_until > datetime('now'))"


def list_conversations(limit: int = 80) -> list[dict]:
    """المحادثات: اللي محتاجة رد أولاً ثم الأحدث. unread = رسائل عميل لسه ماتشافتش، pending = أسئلة المساعد معرفش يجاوبها."""
    with db() as c:
        rows = c.execute(
            f"""SELECT c.id, c.channel, c.name, c.external_id, c.created_at,
                  (SELECT MAX(id) FROM messages m WHERE m.conversation_id=c.id) AS last_id,
                  (SELECT MAX(created_at) FROM messages m WHERE m.conversation_id=c.id) AS last_at,
                  (SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.id) AS messages,
                  (SELECT content FROM messages f WHERE f.conversation_id=c.id AND f.role='user' ORDER BY f.id DESC LIMIT 1) AS last_user,
                  (SELECT COUNT(*) FROM messages u WHERE u.conversation_id=c.id AND u.role='user' AND u.id>c.admin_seen_id) AS unread,
                  (SELECT COUNT(*) FROM messages a WHERE a.conversation_id=c.id AND a.role='assistant' AND a.answered=0 AND a.handled=0) AS pending,
                  {_HUMAN} AS human,
                  (SELECT code FROM join_codes j WHERE j.conversation_id=c.id ORDER BY created_at DESC LIMIT 1) AS join_code
               FROM conversations c
               WHERE EXISTS (SELECT 1 FROM messages x WHERE x.conversation_id=c.id) AND c.done_at IS NULL
               ORDER BY (pending>0) DESC, last_id DESC LIMIT ?""", (limit,)).fetchall()
    return [dict(r) | {"human": bool(r["human"])} for r in rows]


def get_conversation(cid: int, mark_seen: bool = True) -> dict | None:
    with db() as c:
        conv = c.execute(f"SELECT c.id, c.channel, c.name, c.external_id, c.created_at, c.human_until, {_HUMAN} AS human "
                         "FROM conversations c WHERE c.id=?", (cid,)).fetchone()
        if not conv:
            return None
        msgs = [dict(r) for r in c.execute(
            "SELECT id,role,content,rating,answered,handled,created_at FROM messages WHERE conversation_id=? ORDER BY id", (cid,))]
        if mark_seen and msgs:
            c.execute("UPDATE conversations SET admin_seen_id=? WHERE id=?", (msgs[-1]["id"], cid))
    return {"conversation": dict(conv) | {"human": bool(conv["human"])}, "messages": msgs}


def counts() -> dict:
    """أرقام الشارات على التبويبات: محادثات فيها رسائل جديدة + أسئلة منتظرة رد."""
    with db() as c:
        unread = c.execute("""SELECT COUNT(*) FROM conversations c WHERE EXISTS
            (SELECT 1 FROM messages u WHERE u.conversation_id=c.id AND u.role='user' AND u.id>c.admin_seen_id)""").fetchone()[0]
        pending = c.execute("SELECT COUNT(*) FROM messages WHERE role='assistant' AND answered=0 AND handled=0").fetchone()[0]
        fb = c.execute("SELECT COUNT(*) FROM feedback WHERE done_at IS NULL").fetchone()[0]
        pay = c.execute("SELECT COUNT(*) FROM payments WHERE status='pending'").fetchone()[0]
    return {"unread": unread, "pending": pending, "fb": fb, "pay": pay}


# بنسجّل أرقام المحادثة قبل مسحها (من غير محتوى الرسائل)
_LOG_DELETED = """INSERT INTO deleted_chats(channel,messages,user_messages)
    SELECT c.channel, COUNT(m.id), COALESCE(SUM(m.role='user'),0) FROM conversations c
    JOIN messages m ON m.conversation_id=c.id {where} GROUP BY c.id"""


def chat_stats() -> dict:
    live = """SELECT c.channel, COUNT(DISTINCT c.id) chats, COUNT(m.id) messages, COALESCE(SUM(m.role='user'),0) user_messages
              FROM conversations c JOIN messages m ON m.conversation_id=c.id GROUP BY c.channel"""
    gone = """SELECT channel, COUNT(*) chats, SUM(messages) messages, SUM(user_messages) user_messages
              FROM deleted_chats GROUP BY channel"""
    with db() as c:
        return {"current": [dict(r) for r in c.execute(live)], "deleted": [dict(r) for r in c.execute(gone)]}


def add_feedback(kind: str, content: str, name: str = "", channel: str = "website") -> None:
    with db() as c:
        c.execute("INSERT INTO feedback(kind,content,name,channel) VALUES(?,?,?,?)", (kind, content[:1000], name[:60], channel))


def list_feedback() -> list[dict]:
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM feedback WHERE done_at IS NULL ORDER BY id DESC LIMIT 200")]


def set_done(kind: str, iid: int, done: bool) -> bool:
    with db() as c:
        if kind == "q":
            return c.execute("UPDATE messages SET handled=? WHERE id=? AND role='assistant' AND answered=0", (int(done), iid)).rowcount > 0
        table = {"lead": "leads", "conv": "conversations", "fb": "feedback"}[kind]
        value = "CURRENT_TIMESTAMP" if done else "NULL"
        ok = c.execute(f"UPDATE {table} SET done_at={value} WHERE id=?", (iid,)).rowcount > 0
        if ok and done and kind == "conv":
            c.execute("UPDATE messages SET handled=1 WHERE conversation_id=? AND role='assistant' AND answered=0", (iid,))
            c.execute("UPDATE conversations SET admin_seen_id=COALESCE((SELECT MAX(id) FROM messages WHERE conversation_id=?),0) WHERE id=?", (iid, iid))
        return ok


def list_done() -> list[dict]:
    with db() as c:
        return [dict(r) for r in c.execute("""
            SELECT 'lead' kind, id, '📲 طلب تواصل: '||name||' • '||phone AS text, done_at FROM leads WHERE done_at IS NOT NULL
            UNION ALL SELECT 'conv', id, '💬 محادثة #'||id||' '||COALESCE(name,'')||COALESCE(' 🎫 '||(SELECT group_concat(code) FROM join_codes j WHERE j.conversation_id=conversations.id),''), done_at FROM conversations WHERE done_at IS NOT NULL
            UNION ALL SELECT 'fb', id, '💡 '||kind||': '||content, done_at FROM feedback WHERE done_at IS NOT NULL
            UNION ALL SELECT 'q', m.id, '❓ سؤال: '||COALESCE((SELECT content FROM messages u WHERE u.conversation_id=m.conversation_id AND u.role='user' AND u.id<m.id ORDER BY u.id DESC LIMIT 1),''), m.created_at
              FROM messages m WHERE m.role='assistant' AND m.answered=0 AND m.handled=1
            ORDER BY done_at DESC LIMIT 200""")]


def delete_feedback(fid: int) -> bool:
    with db() as c:
        return c.execute("DELETE FROM feedback WHERE id=?", (fid,)).rowcount > 0


def delete_conversation(cid: int) -> bool:
    """يمسح المحادثة ورسائلها نهائياً (أكواد الاشتراك المسجّلة بتفضل محفوظة)."""
    with db() as c:
        c.execute("DELETE FROM payments WHERE conversation_id=? AND status='pending'", (cid,))
        c.execute(_LOG_DELETED.format(where="WHERE c.id=?"), (cid,))
        c.execute("DELETE FROM messages WHERE conversation_id=?", (cid,))
        c.execute("UPDATE join_codes SET conversation_id=NULL WHERE conversation_id=?", (cid,))
        return c.execute("DELETE FROM conversations WHERE id=?", (cid,)).rowcount > 0


def delete_all_conversations() -> int:
    with db() as c:
        c.execute("DELETE FROM payments WHERE status='pending'")
        c.execute(_LOG_DELETED.format(where=""))
        c.execute("DELETE FROM messages")
        c.execute("UPDATE join_codes SET conversation_id=NULL")
        return c.execute("DELETE FROM conversations").rowcount


def unanswered() -> list[dict]:
    with db() as c:
        return [dict(r) for r in c.execute(
            """SELECT m.id, m.conversation_id, m.created_at, cv.channel, cv.name,
                 (SELECT content FROM messages u WHERE u.conversation_id=m.conversation_id
                    AND u.role='user' AND u.id<m.id ORDER BY u.id DESC LIMIT 1) AS question
               FROM messages m JOIN conversations cv ON cv.id=m.conversation_id
               WHERE m.role='assistant' AND m.answered=0 AND m.handled=0 ORDER BY m.id DESC LIMIT 100""")]


def mark_handled(message_id: int) -> bool:
    with db() as c:
        return c.execute("UPDATE messages SET handled=1 WHERE id=? AND role='assistant' AND answered=0", (message_id,)).rowcount > 0


def conversation_of(message_id: int) -> int | None:
    with db() as c:
        r = c.execute("SELECT conversation_id FROM messages WHERE id=?", (message_id,)).fetchone()
    return r["conversation_id"] if r else None


def set_bot(cid: int, on: bool) -> bool:
    """on=True ← رجّع المساعد الآلي فوراً. on=False ← خلّيه ساكت المدة العادية."""
    with db() as c:
        if on:
            return c.execute("UPDATE conversations SET human_until=NULL WHERE id=?", (cid,)).rowcount > 0
        return c.execute("UPDATE conversations SET human_until=datetime('now',?) WHERE id=?",
                         (f"+{config.HUMAN_PAUSE_MINUTES} minutes", cid)).rowcount > 0


async def _deliver(conv: dict, text: str) -> tuple[bool | None, str]:
    """يوصّل الرد للعميل على قناته. يرجع (نجح؟، ملاحظة). None = الموقع (العميل بيستلمه من الشات نفسه)."""
    ch, ext = conv["channel"], conv["external_id"]
    if ch == "website":
        return None, "الرد هيظهر للعميل في شات الموقع لو لسه فاتحه (أو أول ما يفتحه)."
    if not ext:
        return False, "مفيش معرّف للعميل على القناة دي، فالرد اتسجّل بس."
    if ch == "telegram":
        ok = await tg.send_message(ext, text)
        return ok, "اتبعتت على تليجرام ✓" if ok else "اتسجّلت لكن تليجرام رفض الإرسال (غالباً العميل حظر البوت)."
    if ch == "whatsapp":
        pid = conv.get("reply_ctx") or config.META_PHONE_NUMBER_ID
        ok = await meta.send_whatsapp_text(pid, ext, text) if pid else False
        return ok, ("اتبعتت على واتساب ✓" if ok else
                    "اتسجّلت لكن واتساب ما قبلهاش (واتساب بيسمح بالرد خلال 24 ساعة من آخر رسالة للعميل، وتأكد من META_ACCESS_TOKEN).")
    if ch in ("facebook", "instagram"):
        ok = await meta.send_page_text(ext, text)
        return ok, ("اتبعتت ✓" if ok else "اتسجّلت لكن Meta ما قبلتهاش (الرد مسموح خلال 24 ساعة من آخر رسالة للعميل، وتأكد من META_PAGE_ACCESS_TOKEN).")
    return False, "قناة غير معروفة."


async def send_admin_reply(cid: int, text: str, pause_bot: bool = True) -> dict | None:
    """رد الإدارة: يتسجّل في المحادثة، المساعد يسكت فيها شوية، الأسئلة المعلّقة فيها تتقفل، ويتبعت للعميل."""
    text = text.strip()
    with db() as c:
        conv = c.execute("SELECT id,channel,external_id,reply_ctx FROM conversations WHERE id=?", (cid,)).fetchone()
        if not conv:
            return None
        mid = c.execute("INSERT INTO messages(conversation_id,role,content) VALUES(?,?,?)", (cid, "admin", text)).lastrowid
        c.execute("UPDATE messages SET handled=1 WHERE conversation_id=? AND role='assistant' AND answered=0", (cid,))
        c.execute("UPDATE conversations SET admin_seen_id=? WHERE id=?", (mid, cid))
        if pause_bot:
            c.execute("UPDATE conversations SET human_until=datetime('now',?) WHERE id=?", (f"+{config.HUMAN_PAUSE_MINUTES} minutes", cid))
    label = "💬 فريق 4MA:\n" + text
    delivered, note = await _deliver(dict(conv), label if conv["channel"] != "website" else text)
    return {"ok": True, "id": mid, "delivered": delivered, "note": note, "channel": conv["channel"]}


def website_poll(cid: int, token: str, after: int) -> dict | None:
    """ردود الإدارة لزائر الموقع (يتحقق من سر المحادثة)."""
    with db() as c:
        conv = c.execute("SELECT token, human_until > datetime('now') AS human FROM conversations WHERE id=? AND channel='website'", (cid,)).fetchone()
        if not conv or not conv["token"] or not token:
            return None
        if not secrets.compare_digest(conv["token"].encode(), token.encode()):
            return None
        rows = [dict(r) for r in c.execute(
            "SELECT id,content,created_at FROM messages WHERE conversation_id=? AND role='admin' AND id>? ORDER BY id LIMIT 20", (cid, after))]
    return {"messages": rows, "human": bool(conv["human"])}
