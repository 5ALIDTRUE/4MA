"""واجهات المتدربين: دخول بالكود، برنامج التمرين والأكل، شات الكوتش، وإدارة المتدربين."""
import re
import secrets
import time
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

import cards as cards_svc
import club
import config
import members as svc
import telegram as tg
import training as T
from security import (RateLimiter, code_version, make_guest_token, make_member_token, read_guest_token,
                      read_member_token, role_from_header)

router = APIRouter()
login_limiter = RateLimiter(max_calls=10, window=600)
guest_limiter = RateLimiter(max_calls=config.GUEST_MAX_PER_IP, window=24 * 3600)
msg_limiter = RateLimiter(max_calls=12, window=60)
_last_notify: dict[int, float] = {}


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _admin(auth: Optional[str]) -> None:
    """صاحب الجيم فقط: إنشاء/حذف المتدربين، الأكواد، الاشتراكات، وبياناتهم الشخصية."""
    role = role_from_header(auth)
    if role == "coach":
        raise HTTPException(403, "الصلاحية دي لصاحب الجيم فقط.")
    if role != "owner":
        raise HTTPException(401, "انتهت الجلسة أو بيانات الدخول غير صحيحة")


def _staff(auth: Optional[str]) -> str:
    """صاحب الجيم أو الكوتش (التمرين والأكل والرد على المتدربين). يرجع الدور."""
    role = role_from_header(auth)
    if not role:
        raise HTTPException(401, "انتهت الجلسة أو بيانات الدخول غير صحيحة")
    return role


def _member(auth: Optional[str]) -> dict:
    parsed = read_member_token(auth[7:]) if auth and auth.startswith("Bearer ") else None
    m = svc.get_member(parsed[0]) if parsed else None
    if not m or not m["active"] or not secrets.compare_digest(parsed[1].encode(), code_version(m["code"]).encode()):
        raise HTTPException(401, "سجّل الدخول بكودك من جديد")  # يشمل: كود اتغيّر أو الحساب اتوقف
    return m


# ---------- صفحة المتدرب + بيانات الأنظمة (عامة) ----------
@router.get("/member", include_in_schema=False)
def member_page():
    return FileResponse(config.FRONTEND / "member.html")


@router.get("/explore", include_in_schema=False)
def explore_page():
    return FileResponse(config.FRONTEND / "explore.html")


# ---------- وضع الزائر: يشوف التمارين والخدمات مدة محدودة ----------
def _bearer(auth: Optional[str]) -> str:
    return auth[7:] if auth and auth.startswith("Bearer ") else ""


def _guest_left(auth: Optional[str]) -> int | None:
    """الثواني المتبقية لجلسة الزائر. None = توكن غير صالح، 0 = منتهية."""
    exp = read_guest_token(_bearer(auth))
    return None if exp is None else max(0, exp - int(time.time()))


@router.post("/api/guest/start")
def guest_start(request: Request, authorization: Optional[str] = Header(None)):
    left = _guest_left(authorization)
    if left:  # عنده جلسة شغالة (ريفرش مثلاً): نرجّع نفسها بدون ما نحسب جلسة جديدة
        return {"token": _bearer(authorization), "seconds_left": left}
    if left == 0:
        raise HTTPException(403, "انتهت فترة الزائر. سجّل دخولك عشان تكمل.")
    if not guest_limiter.allow(_ip(request)):
        raise HTTPException(429, "استخدمت دخول الزائر كذا مرة النهارده. سجّل دخولك بالكود أو كلّم الإدارة.")
    token, _exp = make_guest_token(config.GUEST_MINUTES * 60)
    return {"token": token, "seconds_left": config.GUEST_MINUTES * 60}


@router.get("/api/explore")
def explore(authorization: Optional[str] = Header(None)):
    """بيانات صفحة «التمارين والخدمات». متاحة لـ: متدرب مسجّل | صاحب الجيم/الكوتش | زائر خلال مدته."""
    role, left, audience = None, None, "public"
    tok = _bearer(authorization)
    if tok and read_guest_token(tok) is not None:
        left = _guest_left(authorization)
        if not left:
            raise HTTPException(401, "guest_expired")
        role = "guest"
    elif role_from_header(authorization):
        role = "staff"
    else:
        _member(authorization)  # 401 لو مش متدرب سليم
        role, audience = "member", "members"
    return {"role": role, "seconds_left": left, "systems": T.public_systems(), "categories": cards_svc.CATEGORIES,
            "cards": [{k: r[k] for k in ("id", "category", "title", "price", "content")}
                      for r in cards_svc.list_cards(audience=audience, only_visible=True)]}


@router.get("/api/training/systems")
def training_systems():
    return {"systems": T.public_systems()}


# ---------- المتدرب ----------
class CodeIn(BaseModel):
    code: str = Field(min_length=4, max_length=40)


class MsgIn(BaseModel):
    content: str = Field(min_length=1, max_length=1000)

    @field_validator("content")
    @classmethod
    def not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("الرسالة فارغة")
        return v


@router.post("/api/member/login")
def member_login(data: CodeIn, request: Request):
    if not login_limiter.allow(_ip(request)):
        raise HTTPException(429, "محاولات كتير. حاول بعد شوية.")
    m = svc.find_by_code(data.code)
    if not m:  # نفس الرسالة لكل الحالات (كود غلط/موقوف) عشان ما نكشفش حاجة
        raise HTTPException(401, "الكود غير صحيح. راجعه مع الإدارة.")
    return {"token": make_member_token(m["id"], m["code"]), "name": m["name"]}


@router.get("/api/member/me")
def member_me(authorization: Optional[str] = Header(None)):
    m = _member(authorization)
    return {**svc.build_view(m), "attendance": svc.attendance_stats(m["id"]),
            "sessions": svc.sessions_status(m), "weekly": svc.weekly_attendance(m["id"]), "club": club.member_club(m["id"])}


class RecordIn(BaseModel):
    lift: Literal["bench", "squat", "deadlift", "ohp"]
    kg: float = Field(gt=0, le=500)


@router.post("/api/member/records")
def member_record_add(data: RecordIn, authorization: Optional[str] = Header(None)):
    m = _member(authorization)
    if not msg_limiter.allow(f"rec{m['id']}"):
        raise HTTPException(429, "محاولات كتير. استنى شوية.")
    club.add_record(m["id"], data.lift, data.kg)
    return club.member_club(m["id"])


@router.delete("/api/member/records/{rid}")
def member_record_delete(rid: int, authorization: Optional[str] = Header(None)):
    m = _member(authorization)
    if not club.delete_record(m["id"], rid):
        raise HTTPException(404, "غير موجود")
    return club.member_club(m["id"])


@router.get("/api/member/cards")
def member_cards(authorization: Optional[str] = Header(None)):
    """كل الخانات الظاهرة للمتدرب (العامة + الخاصة بالمتدربين): أسعار، اشتراكات، تدريب، عروض..."""
    _member(authorization)
    return {"categories": cards_svc.CATEGORIES, "cards": [{k: r[k] for k in ("id", "category", "title", "price", "content")}
                                                           for r in cards_svc.list_cards(audience="members", only_visible=True)]}


@router.post("/api/member/workout/done")
def member_workout_done(authorization: Optional[str] = Header(None)):
    ok, view = svc.log_workout(_member(authorization))
    if not ok:
        if view["next_index"] is None:
            raise HTTPException(400, "مفيش برنامج تمرين لسه.")
        raise HTTPException(409, f"سجّلت تمرين من أقل من {svc.WORKOUT_GAP_HOURS} ساعات. كمّل راحتك 💪")
    return view


@router.get("/api/member/messages")
def member_messages(after: int = Query(0, ge=0), authorization: Optional[str] = Header(None)):
    m = _member(authorization)
    return {"messages": svc.member_messages(m["id"], after)}


@router.post("/api/member/messages")
def member_send(data: MsgIn, background: BackgroundTasks, authorization: Optional[str] = Header(None)):
    m = _member(authorization)
    if not msg_limiter.allow(str(m["id"])):
        raise HTTPException(429, "رسائل كتير في وقت قصير. استنى شوية.")
    mid = svc.add_message(m["id"], "member", data.content)
    now = time.time()
    if now - _last_notify.get(m["id"], 0) > 60:  # إشعار واحد كل دقيقة كحد أقصى لكل متدرب
        _last_notify[m["id"]] = now
        background.add_task(tg.notify_owner,
                            f"💬 رسالة من المتدرب {m['name']}:\n{data.content[:500]}\n\nللرد: /reply {m['id']} نص الرد")
    return {"ok": True, "id": mid}


# ---------- الإدارة ----------
class MemberIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: str = Field(default="", max_length=20)
    system: Literal["ppl", "arnold", "pt"] = "ppl"
    days: Literal[3, 6] = 6
    goal: Literal["fat", "muscle", "fit"] = "fit"
    notes: str = Field(default="", max_length=1000)
    plan_text: str = Field(default="", max_length=6000)
    meal_text: str = Field(default="", max_length=4000)
    active: bool = True
    sub_plan: str = Field(default="", max_length=100)
    sub_end: str = Field(default="", max_length=10)  # YYYY-MM-DD أو فاضي

    sessions_total: int = Field(default=0, ge=0, le=500)  # 0 = بدون باقة حصص
    sessions_start: str = Field(default="", max_length=10)

    @field_validator("sub_end")
    @classmethod
    def valid_end(cls, v: str) -> str:
        v = v.strip()
        if v and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            raise ValueError("تاريخ نهاية الاشتراك لازم يكون بصيغة YYYY-MM-DD")
        return v

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return v.strip()

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, v: str) -> str:
        v = re.sub(r"[\s\-()]", "", v)
        if v and not re.fullmatch(r"\+?\d{8,15}", v):
            raise ValueError("رقم الموبايل غير صالح")
        return v


class ProgramIn(BaseModel):
    """اللي الكوتش يقدر يكتبه: ملاحظات + برنامج التمرين + الأكل."""
    notes: str = Field(default="", max_length=1000)
    plan_text: str = Field(default="", max_length=6000)
    meal_text: str = Field(default="", max_length=4000)


def _detail(m: dict, role: str = "owner") -> dict:
    view = T.resolve(m)
    d = {**{k: m[k] for k in ("id", "name", "system", "days", "goal", "notes", "plan_text", "meal_text", "created_at")},
         "active": bool(m["active"]), "telegram_linked": bool(m["telegram_chat_id"]), "plan_source": view["plan_source"],
         "meals_source": view["meals_source"], "logs": svc.recent_logs(m["id"]), "attendance": svc.attendance_stats(m["id"]), "role": role}
    if role == "owner":  # الكود والموبايل والاشتراك: صاحب الجيم فقط
        d.update(phone=m["phone"], code=m["code"], code_display=T.format_code(m["code"]),
                 sub_plan=m.get("sub_plan") or "", sub_end=m.get("sub_end") or "", sub=svc.sub_status(m.get("sub_plan"), m.get("sub_end")),
                 sessions_total=m.get("sessions_total") or 0, sessions_start=m.get("sessions_start") or "",
                 sessions=svc.sessions_status(m))
    return d


@router.get("/api/admin/analysis")
def admin_analysis(authorization: Optional[str] = Header(None)):
    _admin(authorization)
    return {"lifts": club.LIFTS, "members": club.analysis()}


@router.get("/api/admin/members")
def admin_members(authorization: Optional[str] = Header(None)):
    role = _staff(authorization)
    rows = svc.list_members()
    if role == "coach":  # الكوتش مايشوفش الأكواد ولا الموبايلات ولا الاشتراكات
        for r in rows:
            for k in ("code", "code_display", "phone", "sub", "sessions"):
                r.pop(k, None)
    return rows


@router.post("/api/admin/members")
def admin_member_create(data: MemberIn, authorization: Optional[str] = Header(None)):
    _admin(authorization)
    return _detail(svc.create_member(data.model_dump()))


@router.get("/api/admin/members/{mid}")
def admin_member_get(mid: int, authorization: Optional[str] = Header(None)):
    role = _staff(authorization)
    m = svc.get_member(mid)
    if not m:
        raise HTTPException(404, "غير موجود")
    return _detail(m, role)


@router.post("/api/admin/members/{mid}/attendance")
def admin_check_in(mid: int, weight: Optional[float] = Query(None, gt=20, lt=350),
                   authorization: Optional[str] = Header(None)):
    _staff(authorization)
    if not svc.get_member(mid):
        raise HTTPException(404, "غير موجود")
    if not svc.check_in(mid, weight):
        raise HTTPException(409, "الحضور متسجل بالفعل من أقل من 3 ساعات.")
    return {"ok": True}


@router.put("/api/admin/members/{mid}")
def admin_member_update(mid: int, data: MemberIn, authorization: Optional[str] = Header(None)):
    _admin(authorization)
    m = svc.update_member(mid, data.model_dump())
    if not m:
        raise HTTPException(404, "غير موجود")
    return _detail(m)


@router.put("/api/admin/members/{mid}/program")
def admin_member_program(mid: int, data: ProgramIn, authorization: Optional[str] = Header(None)):
    """الكوتش (أو المالك) يكتب التمرين والأكل والملاحظات فقط."""
    role = _staff(authorization)
    m = svc.update_program(mid, data.notes, data.plan_text, data.meal_text)
    if not m:
        raise HTTPException(404, "غير موجود")
    return _detail(m, role)


@router.delete("/api/admin/members/{mid}")
def admin_member_delete(mid: int, authorization: Optional[str] = Header(None)):
    _admin(authorization)
    if not svc.delete_member(mid):
        raise HTTPException(404, "غير موجود")
    return {"ok": True}


@router.post("/api/admin/members/{mid}/regen-code")
def admin_member_regen(mid: int, authorization: Optional[str] = Header(None)):
    _admin(authorization)
    m = svc.regenerate_code(mid)
    if not m:
        raise HTTPException(404, "غير موجود")
    return _detail(m)


@router.get("/api/admin/members/{mid}/messages")
def admin_member_messages(mid: int, authorization: Optional[str] = Header(None)):
    _staff(authorization)
    if not svc.get_member(mid):
        raise HTTPException(404, "غير موجود")
    return {"messages": svc.admin_messages(mid)}


@router.post("/api/admin/members/{mid}/messages")
def admin_member_reply(mid: int, data: MsgIn, background: BackgroundTasks, authorization: Optional[str] = Header(None)):
    _staff(authorization)
    m = svc.get_member(mid)
    if not m:
        raise HTTPException(404, "غير موجود")
    msg_id = svc.add_message(mid, "coach", data.content)
    if m["telegram_chat_id"]:  # لو المتدرب ربط حسابه بتليجرام توصله الرسالة هناك كمان
        background.add_task(tg.send_message, m["telegram_chat_id"], f"💬 رسالة من الكوتش:\n{data.content}")
    return {"ok": True, "id": msg_id}


@router.get("/api/admin/training/template")
def admin_template(system: Literal["ppl", "arnold"] = "ppl", days: int = Query(6, ge=1, le=7),
                   goal: Literal["fat", "muscle", "fit"] = "fit", authorization: Optional[str] = Header(None)):
    """قالب جاهز بصيغة نص عشان الكوتش يعدّل عليه بدل ما يكتب من الصفر."""
    _staff(authorization)
    days = 3 if days <= 3 else 6  # الأنظمة متاحة على 3 أو 6 أيام
    return {"plan_text": T.plan_to_text(T.template_days(system, days)), "meal_text": T.meals_to_text(T.default_meals(goal))}
