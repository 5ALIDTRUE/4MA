"""محرك المحادثة المشترك بين كل القنوات (موقع • واتساب • ماسنجر • إنستجرام • تليجرام).

فصلناه عن main.py عشان البوت يستخدمه بدون ما يعتمد على الخادم.
"""
import re
import time

import telegram as tg
from assistant import Reply, ai_answer
from database import db
from inbox import CHANNEL_AR, add_feedback

PHONE_RE = re.compile(r"(?<!\d)(?:\+?20|0)?(1[0125]\d{8})(?!\d)")
_NAME_NOISE = re.compile(r"(اسمي|انا|أنا|رقمي|رقم|موبايلي|موبايل|تليفوني|تليفون|واتس|واتساب|ورقمي|و|،|,|:|-|\.)")
# «رأيي: ...» أو «اقتراح: ...» أو «شكوى: ...» من أي قناة (النقطتين لازمين)
FEEDBACK_RE = re.compile(r"^\s*(?:عندي\s+)?(رأيي|رايي|اقتراحي|(?:رأي|راي|اقتراح|شكوى|شكوي)(?=\s*[:：])|(?<=عندي )(?:اقتراح|شكوى|شكوي))[\s:：،,-]+(.{3,})", re.S)
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def save_lead(name: str, phone: str, goal: str) -> bool:
    """يسجل العميل. يرجع False لو نفس الرقم اتسجل في آخر 24 ساعة (يمنع التكرار وإزعاج الإدارة)."""
    with db() as c:
        dup = c.execute("SELECT 1 FROM leads WHERE phone=? AND created_at >= datetime('now','-1 day') LIMIT 1",
                        (phone,)).fetchone()
        if dup:
            return False
        c.execute("INSERT INTO leads(name,phone,goal) VALUES(?,?,?)", (name, phone, goal))
    return True


def normalize_phone(raw: str) -> str | None:
    """رقم مصري → 01xxxxxxxxx ؛ رقم دولي آخر يُحفظ كما هو (+...)؛ غير ذلك None."""
    raw = re.sub(r"[\s\-()]", "", raw.translate(_DIGITS))
    m = PHONE_RE.search(raw)
    if m:
        return "0" + m.group(1)
    return raw if re.fullmatch(r"\+?\d{8,15}", raw) else None


def capture_lead(text: str, channel: str, display_name: str = ""):
    """لو الرسالة فيها رقم موبايل مصري → سجّل عميلاً محتملاً تلقائياً من أي منصة.

    يرجع (الاسم، الرقم، جديد؟) أو None.
    """
    t = text.translate(_DIGITS)
    m = PHONE_RE.search(re.sub(r"[\s\-]", "", t)) if len(t) <= 200 else None
    if not m:
        return None
    phone = "0" + m.group(1)
    name = _NAME_NOISE.sub(" ", PHONE_RE.sub(" ", re.sub(r"[\s\-]", " ", t)))
    name = re.sub(r"\d+", " ", name)
    name = " ".join(name.split())[:60]
    if len(name) < 2 or "؟" in name:
        name = display_name or f"عميل من {channel}"
    is_new = save_lead(name, phone, f"من {channel}")
    return name, phone, is_new


_last_human_ping: dict[int, float] = {}


async def run_turn(cid: int, text: str, channel: str, display_name: str = ""):
    """دورة محادثة كاملة لأي قناة: تسجيل رسالة العميل ← الرد ← تسجيل الرد.

    - لو الإدارة بتتكلم بنفسها في المحادثة (human_until): المساعد يسكت وصاحب الجيم يتنبّه (Reply.silent).
    - لو المساعد معرفش يجاوب: السؤال يتسجّل «بدون إجابة» وصاحب الجيم ياخد إشعار فوري عشان يرد.
    """
    with db() as c:
        history = [dict(r) for r in c.execute(
            "SELECT role,content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT 8", (cid,))][::-1]
        c.execute("INSERT INTO messages(conversation_id,role,content) VALUES(?,?,?)", (cid, "user", text))
        c.execute("UPDATE conversations SET done_at=NULL WHERE id=?", (cid,))  # رسالة جديدة ترجّعها للقائمة
        human = c.execute("SELECT 1 FROM conversations WHERE id=? AND human_until > datetime('now')", (cid,)).fetchone()
    fb = FEEDBACK_RE.match(text)
    if fb:
        word = fb.group(1)
        kind = "اقتراح" if word.startswith("اقتراح") else "شكوى" if word.startswith("شكو") else "رأي"
        add_feedback(kind, fb.group(2).strip(), display_name, channel)
        await tg.notify_owner(f"💡 {kind} جديد من {CHANNEL_AR.get(channel, channel)}\n{fb.group(2)[:500]}")
    lead = None if fb else capture_lead(text, channel, display_name)
    if human:  # الإدارة ماسكة المحادثة: ما نردّش آلياً، بس ننبّه صاحب الجيم (مرة كل دقيقة كحد أقصى)
        if lead and lead[2]:
            await tg.notify_owner(f"🔔 عميل جديد من {channel}\nالاسم: {lead[0]}\nالهاتف: {lead[1]}")
        now = time.time()
        if now - _last_human_ping.get(cid, 0) > 60:
            _last_human_ping[cid] = now
            who = display_name or f"محادثة #{cid}"
            await tg.notify_owner(f"💬 رسالة جديدة من {who} ({CHANNEL_AR.get(channel, channel)}):\n{text[:400]}\n\nللرد: /say {cid} نص الرد")
        return Reply("", silent=True), 0
    if fb:
        r = Reply("شكراً ليك! وصل لإدارة 4MA 🙏")
    elif lead:
        name, phone, is_new = lead
        r = Reply(f"تمام يا {name}! سجّلت بياناتك ✅ وفريق 4MA هيتواصل معاك على {phone} قريباً 💪",
                  ["المواعيد", "العنوان", "الاشتراكات"])
        if is_new:
            await tg.notify_owner(f"🔔 عميل جديد من {channel}\nالاسم: {name}\nالهاتف: {phone}")
    else:
        r = await ai_answer(text, history)
    r.orig_action = r.action
    if r.code:
        with db() as c:
            c.execute("UPDATE join_codes SET conversation_id=?, channel=?, plan=? WHERE code=?", (cid, channel, r.plan, r.code))
        who = f" ({display_name})" if display_name else ""
        await tg.notify_owner(f"🎫 عميل طلب الاشتراك{who} من {CHANNEL_AR.get(channel, channel)}\nالباقة: {r.plan or "لم يحدد"}\nالكود: {r.code}\nهيجي الجيم بالكود يمضي على الورق.\nللتواصل معاه: /say {cid} نص الرد")
    if getattr(r, "join", False):
        with db() as c:
            c.execute("UPDATE conversations SET pay_plan=? WHERE id=?", (r.plan, cid))
    if channel != "website":  # قنوات بدون واجهة: حوّل الأزرار لنص
        if r.action == "calc":
            r.text, r.action = "ابعتلي وزنك وطولك كده: «وزني 80 وطولي 175» وأحسب لك مؤشر كتلة الجسم 📏", ""
        elif r.action == "lead":
            r.text += "\n\nلو حابب فريقنا يتواصل معاك ابعت اسمك ورقم موبايلك هنا 📲"
            r.action = ""
    with db() as c:
        mid = c.execute("INSERT INTO messages(conversation_id,role,content,answered) VALUES(?,?,?,?)",
                        (cid, "assistant", r.text, int(r.answered))).lastrowid
    if not r.answered:
        who = f" من {display_name}" if display_name else ""
        await tg.notify_owner(f"❓ سؤال المساعد معرفش يجاوبه{who} ({CHANNEL_AR.get(channel, channel)}):\n«{text[:400]}»\n\n"
                              f"رد عليه من لوحة الإدارة ← المحادثات، أو من هنا:\n/say {cid} نص الرد")
    return r, mid


def set_reply_ctx(cid: int, ctx: str) -> None:
    """يحفظ بيانات الرد للقناة (مثلاً phone_number_id في واتساب) عشان الإدارة تقدر ترد من اللوحة."""
    if ctx:
        with db() as c:
            c.execute("UPDATE conversations SET reply_ctx=? WHERE id=?", (ctx, cid))


def external_conversation(channel: str, external_id: str, name: str = "") -> int:
    with db() as c:
        row = c.execute("SELECT id FROM conversations WHERE channel=? AND external_id=?", (channel, external_id)).fetchone()
        if row:
            return row["id"]
        return c.execute("INSERT INTO conversations(channel,external_id,name) VALUES(?,?,?)",
                         (channel, external_id, name or external_id)).lastrowid
