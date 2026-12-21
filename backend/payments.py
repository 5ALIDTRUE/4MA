"""طلبات الدفع: العميل يبعت صورة التحويل ← الإدارة تراجع ← بعد الموافقة بس يتبعتله الكود."""
import base64

import inbox
import telegram as tg
from assistant import new_join_code
from database import db

MAX_BYTES = 3_000_000
_KINDS = ((b"\xff\xd8\xff", "jpeg"), (b"\x89PNG", "png"), (b"RIFF", "webp"))
RECEIVED = "وصلت صورة التحويل ✅ الإدارة هتراجعها، وبعد الموافقة كود اشتراكك هيوصلك هنا."


async def add(cid: int, channel: str, raw: bytes) -> str | None:
    """يسجّل طلب الدفع ويرجع رد البوت، أو None لو الملف مش صورة مقبولة."""
    kind = next((k for magic, k in _KINDS if raw.startswith(magic)), None)
    if not kind or len(raw) > MAX_BYTES:
        return None
    image = f"data:image/{kind};base64," + base64.b64encode(raw).decode()
    with db() as c:
        plan = c.execute("SELECT pay_plan FROM conversations WHERE id=?", (cid,)).fetchone()["pay_plan"] or ""
        old = c.execute("SELECT id FROM payments WHERE conversation_id=? AND status='pending'", (cid,)).fetchone()
        if old:  # صورة أحدث تحل محل القديمة
            c.execute("UPDATE payments SET image=?, plan=? WHERE id=?", (image, plan, old["id"]))
        else:
            c.execute("INSERT INTO payments(conversation_id,channel,plan,image) VALUES(?,?,?,?)", (cid, channel, plan, image))
        c.execute("UPDATE payments SET token=(SELECT token FROM conversations WHERE id=?) WHERE conversation_id=? AND status='pending'", (cid, cid))
        c.execute("INSERT INTO messages(conversation_id,role,content) VALUES(?,?,?)", (cid, "user", "📷 صورة تحويل"))
        c.execute("INSERT INTO messages(conversation_id,role,content) VALUES(?,?,?)", (cid, "assistant", RECEIVED))
        c.execute("UPDATE conversations SET done_at=NULL WHERE id=?", (cid,))
    await tg.notify_owner(f"🧾 طلب دفع جديد (محادثة #{cid}) {plan}\nراجعه من لوحة الإدارة ← طلبات الدفع.")
    return RECEIVED


def listing() -> list[dict]:
    with db() as c:
        return [dict(r) for r in c.execute(
            """SELECT id, conversation_id, channel, plan, status, code, created_at,
                 CASE WHEN status='pending' THEN image ELSE '' END AS image
               FROM payments ORDER BY (status='pending') DESC, id DESC LIMIT 60""")]


def mine(chats: list[tuple[int, str]]) -> list[dict]:
    """طلبات الاشتراك الخاصة بمحادثات الزائر ده بس (بسر كل محادثة)."""
    out = []
    with db() as c:
        for cid, token in set(chats):
            out += [dict(r) for r in c.execute(
                "SELECT id, plan, status, code, created_at FROM payments WHERE conversation_id=? AND token=?", (cid, token))]
    return sorted(out, key=lambda r: -r["id"])


async def decide(pid: int, approve: bool) -> str | None:
    """يرجع ملاحظة التوصيل، أو None لو الطلب مش موجود أو اتراجع قبل كده."""
    with db() as c:
        p = c.execute("""SELECT p.conversation_id, p.channel, p.plan FROM payments p
                         JOIN conversations v ON v.id=p.conversation_id WHERE p.id=?""", (pid,)).fetchone()
        status = "approved" if approve else "rejected"
        if not p or not c.execute("UPDATE payments SET status=? WHERE id=? AND status='pending'", (status, pid)).rowcount:
            return None
    if approve:
        code = new_join_code()
        with db() as c:
            c.execute("UPDATE payments SET code=? WHERE id=?", (code, pid))
            c.execute("UPDATE join_codes SET conversation_id=?, channel=?, plan=? WHERE code=?",
                      (p["conversation_id"], p["channel"], p["plan"], code))
        text = (f"✅ تم تأكيد التحويل.\n🎫 كود اشتراكك: {code}\n"
                "روح الجيم ومعاك الكود ده عشان تمضي على ورق الاشتراك. ماتبعتوش لحد.\nهتلاقي الكود كمان في «ملفي» على الموقع.") if p["channel"] == "website" else (
            f"✅ تم تأكيد التحويل.\n🎫 كود اشتراكك: {code}\nروح الجيم ومعاك الكود ده. ماتبعتوش لحد.")
    else:
        text = "❌ معرفناش نأكد التحويل. ابعت صورة أوضح للإيصال، أو اكتب استفسارك هنا."
    r = await inbox.send_admin_reply(p["conversation_id"], text, pause_bot=False)
    return r["note"]
