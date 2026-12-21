"""خدمة المتدربين: إنشاء/تعديل، الكود، البرنامج والأكل، تسجيل التمارين، ورسائل الكوتش.

مشتركة بين واجهة الويب (members_api.py) وبوت تليجرام (bot.py) عشان نفس القواعد تنطبق في كل مكان.
"""
import re
import sqlite3
from datetime import date, timedelta

import training as T
from database import db

EDITABLE = ("name", "phone", "system", "days", "goal", "notes", "plan_text", "meal_text", "active", "sub_plan", "sub_end", "sessions_total", "sessions_start")
WORKOUT_GAP_HOURS = 6  # يمنع تسجيل نفس التمرين مرتين بالغلط


def _clean(d: dict) -> dict:
    out = {k: d[k] for k in EDITABLE if k in d}
    if out.get("system") not in T.SYSTEM_KEYS:
        out["system"] = "ppl"
    if out.get("goal") not in T.GOAL_KEYS:
        out["goal"] = "fit"
    out["days"] = 3 if int(out.get("days") or 6) <= 3 else 6
    out["active"] = 0 if out.get("active") in (0, False) else 1
    for k in ("name", "phone", "notes", "plan_text", "meal_text"):
        out[k] = (out.get(k) or "").strip()
    out["sub_plan"] = (out.get("sub_plan") or "").strip()[:100]
    end = (out.get("sub_end") or "").strip()
    out["sub_end"] = end if re.fullmatch(r"\d{4}-\d{2}-\d{2}", end) and _valid_date(end) else ""
    out["sessions_total"] = max(0, min(500, int(out.get("sessions_total") or 0)))
    start = (out.get("sessions_start") or "").strip()
    if not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", start) and _valid_date(start)):
        start = date.today().isoformat() if out["sessions_total"] else ""
    out["sessions_start"] = start
    return out


def _valid_date(s: str) -> bool:
    try:
        date.fromisoformat(s)
        return True
    except ValueError:
        return False


def sub_status(sub_plan: str, sub_end: str) -> dict:
    """حالة اشتراك المتدرب: none (مش مسجّل) | active | soon (باقي 7 أيام أو أقل) | expired."""
    if not sub_end or not _valid_date(sub_end):
        return {"plan": sub_plan or "", "end": "", "days_left": None, "state": "none"}
    left = (date.fromisoformat(sub_end) - date.today()).days
    return {"plan": sub_plan or "", "end": sub_end, "days_left": left,
            "state": "expired" if left < 0 else "soon" if left <= 7 else "active"}


def sessions_status(m: dict, con=None) -> dict:
    """باقة الحصص: كل حضور من تاريخ بداية الباقة بيخصم حصة. state: none | ok | low (باقي 2 أو أقل) | done."""
    total, start = m.get("sessions_total") or 0, m.get("sessions_start") or ""
    if not total:
        return {"total": 0, "start": "", "used": 0, "left": None, "state": "none"}
    def q(c):
        return c.execute("SELECT COUNT(*) FROM attendance WHERE member_id=? AND date(created_at,'localtime') >= ?",
                         (m["id"], start)).fetchone()[0]
    if con is not None:
        used = q(con)
    else:
        with db() as c:
            used = q(c)
    left = max(0, total - used)
    return {"total": total, "start": start, "used": used, "left": left,
            "state": "done" if left == 0 else "low" if left <= 2 else "ok"}


def weekly_attendance(mid: int, weeks: int = 8) -> list[dict]:
    """عدد الحصص في كل أسبوع (7 أيام) لآخر عدد أسابيع، الأقدم الأول، عشان الرسم البياني."""
    today = date.today()
    out = [{"from": (today - timedelta(days=7 * i + 6)).isoformat(), "n": 0} for i in range(weeks - 1, -1, -1)]
    with db() as c:
        for r in c.execute("SELECT date(created_at,'localtime') FROM attendance WHERE member_id=?", (mid,)):
            ago = (today - date.fromisoformat(r[0])).days
            if 0 <= ago < 7 * weeks:
                out[weeks - 1 - ago // 7]["n"] += 1
    return out


def create_member(data: dict) -> dict:
    d = _clean({"active": 1, **data})
    with db() as c:
        for _ in range(30):
            code = T.new_code()
            try:
                mid = c.execute(
                    "INSERT INTO members(code,name,phone,system,days,goal,notes,plan_text,meal_text,active,sub_plan,sub_end,sessions_total,sessions_start) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (code, d["name"], d["phone"], d["system"], d["days"], d["goal"], d["notes"], d["plan_text"], d["meal_text"], d["active"],
                     d["sub_plan"], d["sub_end"], d["sessions_total"], d["sessions_start"]),
                ).lastrowid
                return get_member(mid, c)
            except sqlite3.IntegrityError:
                continue
    raise RuntimeError("تعذر توليد كود فريد")


def get_member(mid: int, con=None) -> dict | None:
    def q(c):
        r = c.execute("SELECT * FROM members WHERE id=?", (mid,)).fetchone()
        return dict(r) if r else None
    if con is not None:
        return q(con)
    with db() as c:
        return q(c)


def update_member(mid: int, data: dict) -> dict | None:
    d = _clean(data)
    with db() as c:
        n = c.execute(
            "UPDATE members SET name=?,phone=?,system=?,days=?,goal=?,notes=?,plan_text=?,meal_text=?,active=?,sub_plan=?,sub_end=?,sessions_total=?,sessions_start=? WHERE id=?",
            (d["name"], d["phone"], d["system"], d["days"], d["goal"], d["notes"], d["plan_text"], d["meal_text"], d["active"],
             d["sub_plan"], d["sub_end"], d["sessions_total"], d["sessions_start"], mid),
        ).rowcount
    return get_member(mid) if n else None


def update_program(mid: int, notes: str, plan_text: str, meal_text: str) -> dict | None:
    """اللي الكوتش يقدر يعدّله بس: ملاحظات + برنامج التمرين + الأكل. (باقي بيانات المتدرب للمالك فقط)"""
    with db() as c:
        n = c.execute("UPDATE members SET notes=?,plan_text=?,meal_text=? WHERE id=?",
                      ((notes or "").strip()[:1000], (plan_text or "").strip()[:6000], (meal_text or "").strip()[:4000], mid)).rowcount
    return get_member(mid) if n else None


def delete_member(mid: int) -> bool:
    with db() as c:
        n = c.execute("DELETE FROM members WHERE id=?", (mid,)).rowcount
        c.execute("DELETE FROM attendance WHERE member_id=?", (mid,))
        c.execute("DELETE FROM records WHERE member_id=?", (mid,))
        c.execute("DELETE FROM coach_messages WHERE member_id=?", (mid,))
        c.execute("DELETE FROM workout_logs WHERE member_id=?", (mid,))
    return bool(n)


def regenerate_code(mid: int) -> dict | None:
    with db() as c:
        for _ in range(30):
            try:
                n = c.execute("UPDATE members SET code=?, telegram_chat_id=NULL WHERE id=?", (T.new_code(), mid)).rowcount
                break
            except sqlite3.IntegrityError:
                continue
        else:
            return None
    return get_member(mid) if n else None


def find_by_code(raw: str) -> dict | None:
    code = T.normalize_code(raw)
    if not code:
        return None
    with db() as c:
        r = c.execute("SELECT * FROM members WHERE code=? AND active=1", (code,)).fetchone()
    return dict(r) if r else None


def list_members() -> list[dict]:
    with db() as c:
        rows = c.execute(
            """SELECT m.id, m.code, m.name, m.phone, m.system, m.days, m.goal, m.active, m.created_at, m.sub_plan, m.sub_end, m.sessions_total, m.sessions_start,
               (SELECT COUNT(*) FROM coach_messages x WHERE x.member_id=m.id AND x.sender='member' AND x.seen=0) AS unread,
               (SELECT COUNT(*) FROM workout_logs w WHERE w.member_id=m.id) AS workouts,
               (SELECT MAX(created_at) FROM workout_logs w WHERE w.member_id=m.id) AS last_workout
               FROM members m ORDER BY unread DESC, m.id DESC""").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["code_display"] = T.format_code(d["code"])
        d["sub"] = sub_status(d.pop("sub_plan"), d.pop("sub_end"))
        d["sessions"] = sessions_status(d)
        del d["sessions_total"], d["sessions_start"]
        out.append(d)
    return out


# ---------- العرض (للمتدرب) ----------
def build_view(m: dict) -> dict:
    r = T.resolve(m)
    with db() as c:
        done = c.execute("SELECT COUNT(*) FROM workout_logs WHERE member_id=?", (m["id"],)).fetchone()[0]
        logs = [dict(x) for x in c.execute(
            "SELECT day_title, created_at FROM workout_logs WHERE member_id=? ORDER BY id DESC LIMIT 10", (m["id"],))]
        unread = c.execute("SELECT COUNT(*) FROM coach_messages WHERE member_id=? AND sender='coach' AND seen=0",
                           (m["id"],)).fetchone()[0]
    r.update(name=m["name"], code=T.format_code(m["code"]), notes=m["notes"] or "", done_count=done, recent_logs=logs, coach_unread=unread,
             next_index=T.next_index(r["days"], done), subscription=sub_status(m.get("sub_plan"), m.get("sub_end")))
    return r


def log_workout(m: dict) -> tuple[bool, dict]:
    """يسجّل إن المتدرب خلّص تمرين اليوم التالي. يرجع (نجح؟، العرض المحدّث)."""
    view = build_view(m)
    if view["next_index"] is None:
        return False, view
    with db() as c:
        recent = c.execute(
            "SELECT 1 FROM workout_logs WHERE member_id=? AND created_at >= datetime('now', ?) LIMIT 1",
            (m["id"], f"-{WORKOUT_GAP_HOURS} hours")).fetchone()
        if recent:
            return False, view
        c.execute("INSERT INTO workout_logs(member_id, day_title) VALUES(?,?)",
                  (m["id"], view["days"][view["next_index"]]["title"]))
    return True, build_view(m)


# ---------- رسائل الكوتش ----------
def add_message(mid: int, sender: str, content: str) -> int:
    with db() as c:
        return c.execute("INSERT INTO coach_messages(member_id,sender,content,seen) VALUES(?,?,?,0)",
                         (mid, sender, content.strip()[:1000])).lastrowid


def member_messages(mid: int, after: int = 0) -> list[dict]:
    """للمتدرب: رسائله ورسائل الكوتش، ويعتبر رسائل الكوتش اتقرت."""
    with db() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT id,sender,content,created_at FROM (SELECT * FROM coach_messages WHERE member_id=? AND id>? ORDER BY id DESC LIMIT 100) ORDER BY id",
            (mid, max(after, 0)))]
        c.execute("UPDATE coach_messages SET seen=1 WHERE member_id=? AND sender='coach' AND seen=0", (mid,))
    return rows


def admin_messages(mid: int) -> list[dict]:
    """للكوتش: المحادثة كلها، ويعتبر رسائل المتدرب اتقرت."""
    with db() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT id,sender,content,created_at FROM (SELECT * FROM coach_messages WHERE member_id=? ORDER BY id DESC LIMIT 200) ORDER BY id",
            (mid,))]
        c.execute("UPDATE coach_messages SET seen=1 WHERE member_id=? AND sender='member' AND seen=0", (mid,))
    return rows


def recent_logs(mid: int, limit: int = 15) -> list[dict]:
    with db() as c:
        return [dict(r) for r in c.execute(
            "SELECT day_title, created_at FROM workout_logs WHERE member_id=? ORDER BY id DESC LIMIT ?", (mid, limit))]


# ---------- تليجرام ----------
def link_telegram(mid: int, chat_id) -> None:
    with db() as c:
        c.execute("UPDATE members SET telegram_chat_id=NULL WHERE telegram_chat_id=?", (str(chat_id),))
        c.execute("UPDATE members SET telegram_chat_id=? WHERE id=?", (str(chat_id), mid))


def by_telegram(chat_id) -> dict | None:
    with db() as c:
        r = c.execute("SELECT * FROM members WHERE telegram_chat_id=? AND active=1", (str(chat_id),)).fetchone()
    return dict(r) if r else None


# ---------- نصوص جاهزة (تليجرام) ----------
def day_text(day: dict) -> str:
    if day["rest"]:
        return f"😴 **{day['title']}**\n{day['focus'] or 'خد راحتك النهارده.'}"
    lines = [f"💪 **{day['title']}**" + (f"\n{day['focus']}" if day["focus"] else "")]
    for i, e in enumerate(day["exercises"], 1):
        lines.append(f"{i}. {e['name']}" + (f" — {e['sets']}" if e["sets"] else "") + (f" ({e['note']})" if e["note"] else ""))
    return "\n".join(lines)


def workout_text(view: dict) -> str:
    if not view["days"]:
        return "برنامجك الخاص لسه قيد التجهيز من الكوتش 🙏 ابعتله رسالة بـ /coach وهيرد عليك."
    i = view["next_index"]
    head = f"أهلاً {view['name']} 👋\nنظامك: {view['system_name']} • هدفك: {view['goal_ar']}\nتمرينك الجاي:\n\n"
    return head + day_text(view["days"][i]) + f"\n\n{view['warmup']}\n(خلّصت {view['done_count']} تمرين لحد دلوقتي)"


def meals_text(view: dict) -> str:
    lines = [f"🥗 **أكلك يا {view['name']}**"]
    for m in view["meals"]:
        lines.append(f"\n**{m['title']}**")
        lines += [f"• {i}" for i in m["items"]]
    return "\n".join(lines) + "\n\n" + view["meal_note"]


def check_in(mid: int, weight=None) -> bool:
    with db() as c:
        if c.execute("SELECT 1 FROM attendance WHERE member_id=? AND created_at > datetime('now','-3 hours')", (mid,)).fetchone():
            return False
        c.execute("INSERT INTO attendance(member_id,weight) VALUES(?,?)", (mid, weight))
    return True


def attendance_stats(mid: int) -> dict:
    with db() as c:
        rows = c.execute("SELECT created_at, weight, created_at > datetime('now','-7 days') AS w, "
                         "created_at > datetime('now','-30 days') AS m FROM attendance "
                         "WHERE member_id=? ORDER BY id DESC", (mid,)).fetchall()
    weights = [r["weight"] for r in rows if r["weight"]]
    return {"total": len(rows), "week": sum(r["w"] for r in rows), "month": sum(r["m"] for r in rows),
            "first_weight": weights[-1] if weights else None, "last_weight": weights[0] if weights else None,
            "recent": [{"at": r["created_at"], "weight": r["weight"]} for r in rows[:20]]}
