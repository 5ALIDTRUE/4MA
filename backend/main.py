"""4MA GYM & CAFFE — الخادم الرئيسي (FastAPI)."""
import asyncio
import base64
import csv
import io
import logging
import re
import secrets
from collections import OrderedDict
from contextlib import asynccontextmanager, suppress
from typing import Literal, Optional

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

import bot
import cards
import config
import inbox
import stats as analytics_svc
import members_api
import meta
import payments
import telegram as tg
from database import PUBLIC_KEYS, db, get_settings, init_db
from engine import capture_lead, external_conversation, run_turn, set_reply_ctx  # noqa: F401 (يُستورد منها للتوافق)
from security import RateLimiter, make_token, role_from_header

config.check_secrets()
init_db()
log = logging.getLogger("4ma")



@asynccontextmanager
async def lifespan(_app: FastAPI):
    """يشغّل بوت تليجرام مع الخادم (polling على جهازك أو webhook على السيرفر) ويوقفه بنظافة."""
    task = bot.start()
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title=f"{config.APP_NAME} API", version="1.4.0", docs_url=None, redoc_url=None, lifespan=lifespan)

if config.ALLOWED_ORIGINS:
    app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS, allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT"], allow_headers=["*"])

app.include_router(members_api.router)  # المتدربين: كود + برنامج + أكل + شات الكوتش

CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; script-src 'self'; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Content-Security-Policy", CSP)
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


chat_limiter = RateLimiter(max_calls=20, window=60)
lead_limiter = RateLimiter(max_calls=5, window=600)
login_limiter = RateLimiter(max_calls=8, window=600)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# ---------- نماذج الإدخال ----------
class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1500)
    conversation_id: Optional[int] = None
    token: Optional[str] = Field(default=None, max_length=100)  # سر المحادثة (بيرجع من أول رد)

    @field_validator("message")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("الرسالة فارغة")
        return v


class LeadIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=7, max_length=20)
    goal: str = Field(default="", max_length=500)

    @field_validator("name", "goal")
    @classmethod
    def strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("phone")
    @classmethod
    def valid_phone(cls, v: str) -> str:
        v = re.sub(r"[\s\-()]", "", v)
        if not re.fullmatch(r"\+?\d{8,15}", v):
            raise ValueError("رقم الموبايل غير صالح")
        return v


class LoginIn(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=200)


class SettingIn(BaseModel):
    value: str = Field(max_length=2000)


ALLOWED_SETTINGS = {"gym_name", "location", "instagram", "hours", "prices", "offers", "phone", "whatsapp", "facebook", "map_url", "telegram", "payment_info", "instapay"}


# ---------- الصفحات ----------
def page(name: str) -> FileResponse:
    return FileResponse(config.FRONTEND / name)


@app.get("/", include_in_schema=False)
def home():
    return page("index.html")


@app.get("/admin", include_in_schema=False)
def admin_page():
    return page("admin.html")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    # يجب تقديمه من الجذر ليغطي كل الموقع
    return FileResponse(config.FRONTEND / "sw.js", media_type="application/javascript",
                        headers={"Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(config.FRONTEND / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/robots.txt", include_in_schema=False)
def robots():
    return PlainTextResponse("User-agent: *\nDisallow: /admin\nDisallow: /api/\n")


app.mount("/static", StaticFiles(directory=config.FRONTEND), name="static")


# ---------- API العامة ----------
@app.get("/api/health")
def health():
    return {"status": "ok", "project": config.APP_NAME,
            "ai_mode": "gemini" if config.GEMINI_KEY else "faq_fallback",
            "telegram": {"mode": bot.STATUS["mode"], "running": bot.STATUS["running"], "username": bot.STATUS["username"]}}


@app.get("/api/info")
def public_info():
    s = get_settings()
    return {k: s[k] for k in PUBLIC_KEYS}


@app.get("/api/cards")
def public_cards():
    """خانات الأسعار والاشتراكات والتدريب... اللي صاحب الجيم قرر يعرضها في الموقع."""
    return {"categories": cards.CATEGORIES,
            "cards": [{k: r[k] for k in ("id", "category", "title", "price", "content")}
                      for r in cards.list_cards(audience="public", only_visible=True)]}


@app.post("/api/chat")
async def chat(data: ChatIn, request: Request):
    if not chat_limiter.allow(client_ip(request)):
        raise HTTPException(429, "رسائل كتير في وقت قصير. استنى شوية وحاول تاني.")
    token = None
    with db() as c:
        row = None
        if data.conversation_id and data.token:  # لازم سر المحادثة، عشان محدش يكتب في محادثة غيره
            row = c.execute("SELECT id, token FROM conversations WHERE id=? AND channel='website'", (data.conversation_id,)).fetchone()
            if row and not (row["token"] and secrets.compare_digest(row["token"].encode(), data.token.encode())):
                row = None
        if row:
            cid, token = row["id"], row["token"]
        else:
            token = secrets.token_urlsafe(16)
            cid = c.execute("INSERT INTO conversations(channel,token) VALUES('website',?)", (token,)).lastrowid
    r, mid = await run_turn(cid, data.message, "website")
    return {"conversation_id": cid, "token": token, "message_id": mid, "reply": r.text, "suggestions": r.suggestions,
            "action": r.action, "answered": r.answered, "silent": r.silent}


poll_limiter = RateLimiter(max_calls=40, window=60)


@app.get("/api/chat/poll")
def chat_poll(conversation_id: int, token: str, after: int = 0, request: Request = None):
    """ردود الإدارة (بشر) لزائر الموقع: الودجت بيسأل عنها كل كام ثانية."""
    if not poll_limiter.allow(client_ip(request)):
        raise HTTPException(429, "حاول لاحقاً.")
    d = inbox.website_poll(conversation_id, token, max(after, 0))
    if d is None:
        raise HTTPException(404, "المحادثة غير موجودة")
    return d


class FeedbackIn(BaseModel):
    conversation_id: int
    message_id: int
    rating: int = Field(ge=-1, le=1)


@app.post("/api/chat/feedback")
def chat_feedback(data: FeedbackIn, request: Request):
    if not chat_limiter.allow(client_ip(request)):
        raise HTTPException(429, "حاول لاحقاً.")
    with db() as c:
        n = c.execute("UPDATE messages SET rating=? WHERE id=? AND conversation_id=? AND role='assistant'",
                      (data.rating, data.message_id, data.conversation_id)).rowcount
    if not n:
        raise HTTPException(404, "الرسالة غير موجودة")
    return {"ok": True}


class OpinionIn(BaseModel):
    kind: Literal["رأي", "اقتراح", "شكوى"] = "رأي"
    name: str = Field(default="", max_length=60)
    content: str = Field(min_length=3, max_length=1000)

    @field_validator("content")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if len(v.strip()) < 3:
            raise ValueError("اكتب رأيك")
        return v.strip()


@app.post("/api/feedback")
def create_feedback(data: OpinionIn, request: Request, background: BackgroundTasks):
    if not lead_limiter.allow(client_ip(request)):
        raise HTTPException(429, "بعتّ كتير. حاول بعد شوية.")
    inbox.add_feedback(data.kind, data.content, data.name.strip())
    background.add_task(tg.notify_owner, f"💡 {data.kind} جديد من الموقع\n{data.name.strip() or 'بدون اسم'}: {data.content[:500]}")
    return {"ok": True}


@app.get("/api/admin/chat-stats")
def chat_stats(authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    return inbox.chat_stats()


@app.get("/api/admin/feedback")
def feedback_list(authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    return inbox.list_feedback()


@app.delete("/api/admin/feedback/{fid}")
def feedback_delete(fid: int, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    if not inbox.delete_feedback(fid):
        raise HTTPException(404, "غير موجود")
    return {"ok": True}


class DoneIn(BaseModel):
    kind: Literal["lead", "conv", "fb", "q"]
    id: int
    done: bool = True


@app.post("/api/admin/done")
def done_set(data: DoneIn, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    if not inbox.set_done(data.kind, data.id, data.done):
        raise HTTPException(404, "غير موجود")
    return {"ok": True}


@app.get("/api/admin/done")
def done_list(authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    return inbox.list_done()


class ReceiptIn(BaseModel):
    conversation_id: int
    token: str = Field(min_length=1, max_length=100)
    image: str = Field(max_length=4_200_000)


class DecideIn(BaseModel):
    approve: bool


receipt_limiter = RateLimiter(max_calls=5, window=600)


@app.post("/api/chat/receipt")
async def receipt(data: ReceiptIn, request: Request):
    if not receipt_limiter.allow(client_ip(request)):
        raise HTTPException(429, "بعت صور كتير. استنى شوية.")
    with db() as c:
        row = c.execute("SELECT token FROM conversations WHERE id=? AND channel='website'", (data.conversation_id,)).fetchone()
    if not row or not row["token"] or not secrets.compare_digest(row["token"].encode(), data.token.encode()):
        raise HTTPException(404, "ابدأ المحادثة الأول")
    try:
        raw = base64.b64decode(data.image.split(",", 1)[-1], validate=True)
    except ValueError:
        raw = b""
    reply = await payments.add(data.conversation_id, "website", raw)
    if not reply:
        raise HTTPException(400, "الملف مش صورة مقبولة")
    return {"reply": reply}


@app.get("/api/admin/payments")
def payments_list(authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    return payments.listing()


@app.post("/api/admin/payments/{pid}")
async def payments_decide(pid: int, data: DecideIn, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    note = await payments.decide(pid, data.approve)
    if note is None:
        raise HTTPException(404, "الطلب اتراجع قبل كده أو المحادثة اتمسحت")
    return {"ok": True, "note": note}


class ChatRef(BaseModel):
    id: int
    token: str = Field(min_length=1, max_length=100)


class ProfileIn(BaseModel):
    chats: list[ChatRef] = Field(max_length=20)


@app.post("/api/chat/profile")
def chat_profile(data: ProfileIn, request: Request):
    if not poll_limiter.allow(client_ip(request)):
        raise HTTPException(429, "استنى شوية وحاول تاني.")
    return payments.mine([(x.id, x.token) for x in data.chats])


@app.post("/api/leads")
def create_lead(data: LeadIn, request: Request, background: BackgroundTasks):
    if not lead_limiter.allow(client_ip(request)):
        raise HTTPException(429, "تم إرسال طلبات كتير. حاول لاحقاً.")
    with db() as c:
        c.execute("INSERT INTO leads(name,phone,goal) VALUES(?,?,?)", (data.name, data.phone, data.goal))
    background.add_task(tg.notify_owner, f"🔔 عميل جديد من الموقع\nالاسم: {data.name}\nالهاتف: {data.phone}\nالهدف: {data.goal or '—'}")
    return {"ok": True, "message": "تم تسجيل بياناتك. فريق 4MA هيتواصل معاك قريباً."}


# ---------- الإدارة ----------
def require_admin(auth: Optional[str]) -> None:
    """صاحب الجيم فقط (الأسعار، الخانات، الإعدادات، الأسئلة، العملاء...)."""
    role = role_from_header(auth)
    if role == "coach":
        raise HTTPException(403, "الصلاحية دي لصاحب الجيم فقط.")
    if role != "owner":
        raise HTTPException(401, "انتهت الجلسة أو بيانات الدخول غير صحيحة")


def require_staff(auth: Optional[str]) -> str:
    """صاحب الجيم أو الكوتش. يرجع الدور."""
    role = role_from_header(auth)
    if not role:
        raise HTTPException(401, "انتهت الجلسة أو بيانات الدخول غير صحيحة")
    return role


@app.post("/api/admin/login")
def login(data: LoginIn, request: Request):
    if not login_limiter.allow(client_ip(request)):
        raise HTTPException(429, "محاولات كتير. حاول بعد قليل.")
    u, pw = data.username.encode(), data.password.encode()
    is_owner = secrets.compare_digest(u, config.ADMIN_USER.encode()) & secrets.compare_digest(pw, config.ADMIN_PASS.encode())
    is_coach = bool(config.COACH_PASS) & secrets.compare_digest(u, config.COACH_USER.encode()) & secrets.compare_digest(pw, config.COACH_PASS.encode())
    if is_owner:
        return {"token": make_token(config.ADMIN_USER, "owner"), "role": "owner"}
    if is_coach:
        return {"token": make_token(config.COACH_USER, "coach"), "role": "coach"}
    raise HTTPException(401, "اسم المستخدم أو كلمة المرور غير صحيحة")


@app.get("/api/admin/whoami")
def whoami(authorization: Optional[str] = Header(None)):
    return {"role": require_staff(authorization)}


@app.get("/api/admin/analytics")
def analytics(authorization: Optional[str] = Header(None)):
    """الإحصائيات: صاحب الجيم يشوف كل حاجة، والكوتش المتدربين والتمارين بس."""
    return analytics_svc.analytics(require_staff(authorization))


# ---------- الخانات (صاحب الجيم فقط) ----------
class CardIn(BaseModel):
    category: Literal[tuple(cards.CATEGORIES)] = "general"  # type: ignore[valid-type]
    title: str = Field(min_length=2, max_length=100)
    price: str = Field(default="", max_length=60)
    content: str = Field(default="", max_length=2000)
    audience: Literal["public", "members"] = "public"
    visible: bool = True


class MoveIn(BaseModel):
    direction: Literal["up", "down"]


@app.get("/api/admin/cards")
def admin_cards(authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    return {"categories": cards.CATEGORIES, "cards": cards.list_cards()}


@app.post("/api/admin/cards")
def admin_card_add(data: CardIn, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    return cards.create_card(data.model_dump())


@app.put("/api/admin/cards/{cid}")
def admin_card_edit(cid: int, data: CardIn, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    r = cards.update_card(cid, data.model_dump())
    if not r:
        raise HTTPException(404, "غير موجودة")
    return r


@app.delete("/api/admin/cards/{cid}")
def admin_card_delete(cid: int, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    if not cards.delete_card(cid):
        raise HTTPException(404, "غير موجودة")
    return {"ok": True}


@app.post("/api/admin/cards/{cid}/move")
def admin_card_move(cid: int, data: MoveIn, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    if not cards.move_card(cid, data.direction):
        raise HTTPException(404, "غير موجودة")
    return {"ok": True}


@app.get("/api/admin/stats")
def stats(authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    with db() as c:
        count = lambda t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # noqa: E731 (أسماء ثابتة)
        return {
            "conversations": count("conversations"),
            "messages": count("messages"),
            "leads": count("leads"),
            "faq": count("faq"),
            "channels": {r["channel"]: r["n"] for r in c.execute("SELECT channel, COUNT(*) n FROM conversations GROUP BY channel")},
            "likes": c.execute("SELECT COUNT(*) FROM messages WHERE rating=1").fetchone()[0],
            "dislikes": c.execute("SELECT COUNT(*) FROM messages WHERE rating=-1").fetchone()[0],
            "unanswered": c.execute("SELECT COUNT(*) FROM messages WHERE role='assistant' AND answered=0").fetchone()[0],
            "recent_leads": [dict(r) for r in c.execute("SELECT * FROM leads WHERE done_at IS NULL ORDER BY id DESC LIMIT 100")],
            "settings": get_settings(),
        }


@app.get("/api/admin/leads.csv")
def leads_csv(authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    safe = lambda v: ("'" + v) if v and v[0] in "=+-@\t\r" else v  # noqa: E731 (حماية CSV injection)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "name", "phone", "goal", "created_at"])
    with db() as c:
        for r in c.execute("SELECT * FROM leads ORDER BY id DESC"):
            w.writerow([r["id"], safe(r["name"]), safe(r["phone"]), safe(r["goal"] or ""), r["created_at"]])
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=4ma-leads.csv"})


class FaqIn(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    answer: str = Field(min_length=2, max_length=2000)
    keywords: str = Field(default="", max_length=300)
    from_message: Optional[int] = None      # لو السؤال جاي من «أسئلة لم يُجَب عنها»: نعتبره اتعالج
    send_to_customer: bool = False          # وابعت الإجابة دي للعميل في محادثته


@app.get("/api/admin/faq")
def faq_list(authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM faq ORDER BY id DESC")]


@app.post("/api/admin/faq")
async def faq_add(data: FaqIn, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    with db() as c:
        fid = c.execute("INSERT INTO faq(question,answer,keywords) VALUES(?,?,?)",
                        (data.question.strip(), data.answer.strip(), data.keywords.strip())).lastrowid
    sent = None
    if data.from_message:
        cid = inbox.conversation_of(data.from_message)
        inbox.mark_handled(data.from_message)
        if cid and data.send_to_customer:  # الإجابة تروح للعميل من غير ما نوقّف المساعد في محادثته
            sent = await inbox.send_admin_reply(cid, data.answer, pause_bot=False)
    return {"ok": True, "id": fid, "sent": sent}


@app.put("/api/admin/faq/{fid}")
def faq_edit(fid: int, data: FaqIn, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    with db() as c:
        n = c.execute("UPDATE faq SET question=?,answer=?,keywords=? WHERE id=?",
                      (data.question.strip(), data.answer.strip(), data.keywords.strip(), fid)).rowcount
    if not n:
        raise HTTPException(404, "غير موجود")
    return {"ok": True}


@app.delete("/api/admin/faq/{fid}")
def faq_delete(fid: int, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    with db() as c:
        c.execute("DELETE FROM faq WHERE id=?", (fid,))
    return {"ok": True}


@app.get("/api/admin/unanswered")
def unanswered(authorization: Optional[str] = Header(None)):
    """أسئلة المساعد معرفش يجاوبها ولسه ماتعالجتش: رد على العميل، أو ضيفها كسؤال شائع، أو تجاهلها."""
    require_admin(authorization)
    return inbox.unanswered()


@app.post("/api/admin/unanswered/{mid}/done")
def unanswered_done(mid: int, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    if not inbox.mark_handled(mid):
        raise HTTPException(404, "السؤال غير موجود أو اتعالج قبل كده")
    return {"ok": True}


@app.get("/api/admin/inbox-counts")
def inbox_counts(authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    return inbox.counts()


@app.get("/api/admin/conversations")
def conversations(authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    return inbox.list_conversations()


@app.delete("/api/admin/conversations/{cid}")
def conversation_delete(cid: int, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    if not inbox.delete_conversation(cid):
        raise HTTPException(404, "المحادثة غير موجودة")
    return {"ok": True}


@app.delete("/api/admin/conversations")
def conversations_delete_all(authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    return {"ok": True, "deleted": inbox.delete_all_conversations()}


@app.get("/api/admin/conversations/{cid}")
def conversation_detail(cid: int, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    d = inbox.get_conversation(cid)
    if not d:
        raise HTTPException(404, "المحادثة غير موجودة")
    return d


class ReplyIn(BaseModel):
    content: str = Field(min_length=1, max_length=1500)

    @field_validator("content")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("الرسالة فارغة")
        return v


class BotToggleIn(BaseModel):
    on: bool


@app.post("/api/admin/conversations/{cid}/reply")
async def conversation_reply(cid: int, data: ReplyIn, authorization: Optional[str] = Header(None)):
    """صاحب الجيم يرد بنفسه على العميل: الرد بيوصل على نفس قناته (موقع/تليجرام/واتساب/ماسنجر/إنستجرام)."""
    require_admin(authorization)
    r = await inbox.send_admin_reply(cid, data.content)
    if not r:
        raise HTTPException(404, "المحادثة غير موجودة")
    return r


@app.post("/api/admin/conversations/{cid}/bot")
def conversation_bot(cid: int, data: BotToggleIn, authorization: Optional[str] = Header(None)):
    """on=true ← رجّع المساعد الآلي للمحادثة دي فوراً."""
    require_admin(authorization)
    if not inbox.set_bot(cid, data.on):
        raise HTTPException(404, "المحادثة غير موجودة")
    return {"ok": True}


@app.put("/api/admin/settings/{key}")
def update_setting(key: str, data: SettingIn, authorization: Optional[str] = Header(None)):
    require_admin(authorization)
    if key not in ALLOWED_SETTINGS:
        raise HTTPException(400, "إعداد غير مسموح")
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, data.value.strip()))
    return {"ok": True}


# ---------- Meta Webhook ----------
@app.get("/api/meta/webhook", include_in_schema=False)
def meta_verify(request: Request):
    q = request.query_params
    token = q.get("hub.verify_token", "")
    if (config.META_VERIFY_TOKEN and q.get("hub.mode") == "subscribe"
            and secrets.compare_digest(token.encode(), config.META_VERIFY_TOKEN.encode())):
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise HTTPException(403, "Webhook verification failed")


_seen_msgs: "OrderedDict[str, None]" = OrderedDict()


def _fresh(mid) -> bool:
    """Meta بتعيد إرسال الـ webhook أحياناً: نتجاهل الرسالة لو عالجناها قبل كده."""
    if not mid:
        return True
    if mid in _seen_msgs:
        return False
    _seen_msgs[mid] = None
    if len(_seen_msgs) > 2000:
        _seen_msgs.popitem(last=False)
    return True


async def handle_whatsapp(msg: dict) -> None:
    cid = external_conversation("whatsapp", msg["from"])
    set_reply_ctx(cid, msg.get("phone_number_id") or "")
    r, _ = await run_turn(cid, msg["text"][:1500], "whatsapp")
    if not r.silent:
        await meta.send_whatsapp_text(msg["phone_number_id"], msg["from"], r.text)


async def handle_page_event(ev: dict) -> None:
    cid = external_conversation(ev["channel"], ev["from"])
    r, _ = await run_turn(cid, ev["text"][:1500], ev["channel"])
    if not r.silent:
        await meta.send_page_text(ev["from"], r.text)


@app.post("/api/meta/webhook", include_in_schema=False)
async def meta_receive(request: Request, background: BackgroundTasks):
    """نقطة واحدة لواتساب + ماسنجر + إنستجرام."""
    body = await request.body()
    if not meta.valid_signature(body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(403, "Invalid signature")
    try:
        payload = await request.json()
    except ValueError:
        raise HTTPException(400, "Invalid JSON")
    for m in meta.extract_text_messages(payload):
        if _fresh(m.get("id")):
            background.add_task(handle_whatsapp, m)
    for ev in meta.extract_messaging_events(payload):
        if _fresh(ev.get("id")):
            background.add_task(handle_page_event, ev)
    return {"received": True}


# ---------- Telegram (webhook؛ وضع polling يشتغل تلقائياً من bot.py) ----------
@app.post("/api/telegram/webhook/{secret}", include_in_schema=False)
async def telegram_receive(secret: str, request: Request, background: BackgroundTasks):
    if not config.TELEGRAM_WEBHOOK_SECRET or not secrets.compare_digest(secret.encode(), config.TELEGRAM_WEBHOOK_SECRET.encode()):
        raise HTTPException(403, "Forbidden")
    try:
        update = await request.json()
    except ValueError:
        raise HTTPException(400, "Invalid JSON")
    if isinstance(update, dict):
        background.add_task(bot.handle_update, update)
    return {"ok": True}
