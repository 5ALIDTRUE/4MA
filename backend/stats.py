"""إحصائيات لوحة الإدارة: صاحب الجيم يشوف كل حاجة، والكوتش يشوف المتدربين والتمارين فقط."""
from datetime import datetime, timedelta, timezone

import club
import members as ms
from database import db


def _series(rows: list, days: int) -> list[dict]:
    """يكمّل الأيام الناقصة بصفر عشان الرسم البياني يبقى متصل (آخر N يوم ينتهي النهارده، UTC)."""
    by = {r[0]: r[1] for r in rows}
    today = datetime.now(timezone.utc).date()  # قاعدة البيانات بتخزّن UTC
    out = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        out.append({"day": d, "n": by.get(d, 0)})
    return out


def analytics(role: str, days: int = 14) -> dict:
    owner = role == "owner"
    since = f"-{days} days"
    with db() as c:
        one = lambda q, *a: c.execute(q, a).fetchone()[0]  # noqa: E731
        total = one("SELECT COUNT(*) FROM members")
        active = one("SELECT COUNT(*) FROM members WHERE active=1")
        out = {
            "role": role,
            "members": {
                "total": total, "active": active, "suspended": total - active,
                "new_30d": one("SELECT COUNT(*) FROM members WHERE created_at >= datetime('now','-30 days')"),
                "telegram_linked": one("SELECT COUNT(*) FROM members WHERE telegram_chat_id IS NOT NULL"),
            },
            "workouts": {
                "total": one("SELECT COUNT(*) FROM workout_logs"),
                "last_7d": one("SELECT COUNT(*) FROM workout_logs WHERE created_at >= datetime('now','-7 days')"),
                "last_30d": one("SELECT COUNT(*) FROM workout_logs WHERE created_at >= datetime('now','-30 days')"),
                "active_members_7d": one("SELECT COUNT(DISTINCT member_id) FROM workout_logs WHERE created_at >= datetime('now','-7 days')"),
                "daily": _series([tuple(r) for r in c.execute(
                    "SELECT date(created_at) d, COUNT(*) FROM workout_logs WHERE created_at >= datetime('now',?) GROUP BY d", (since,))], days),
            },
            "top_members": [dict(r) for r in c.execute(
                """SELECT m.id, m.name, COUNT(w.id) AS n FROM workout_logs w JOIN members m ON m.id=w.member_id
                   WHERE w.created_at >= datetime('now','-30 days') GROUP BY m.id ORDER BY n DESC, m.name LIMIT 5""")],
            # متدربين نشطين ما سجلوش تمرين من 7 أيام (أو أبداً): الكوتش يتابعهم
            "inactive_members": [dict(r) for r in c.execute(
                """SELECT m.id, m.name, MAX(w.created_at) AS last_workout FROM members m LEFT JOIN workout_logs w ON w.member_id=m.id
                   WHERE m.active=1 GROUP BY m.id HAVING last_workout IS NULL OR last_workout < datetime('now','-7 days')
                   ORDER BY last_workout IS NOT NULL, last_workout LIMIT 10""")],
            "systems": {r[0]: r[1] for r in c.execute("SELECT system, COUNT(*) FROM members WHERE active=1 GROUP BY system")},
            "goals": {r[0]: r[1] for r in c.execute("SELECT goal, COUNT(*) FROM members WHERE active=1 GROUP BY goal")},
            "coach_chat": {
                "unread_from_members": one("SELECT COUNT(*) FROM coach_messages WHERE sender='member' AND seen=0"),
                "messages_7d": one("SELECT COUNT(*) FROM coach_messages WHERE created_at >= datetime('now','-7 days')"),
            },
        }
        if owner:
            subs = [ms.sub_status(r["sub_plan"], r["sub_end"]) | {"id": r["id"], "name": r["name"]}
                    for r in c.execute("SELECT id,name,sub_plan,sub_end FROM members WHERE active=1")]
            out["subscriptions"] = {
                "active": sum(1 for s in subs if s["state"] == "active"),
                "soon": sorted([s for s in subs if s["state"] == "soon"], key=lambda s: s["days_left"]),
                "expired": sorted([s for s in subs if s["state"] == "expired"], key=lambda s: s["days_left"], reverse=True)[:15],
                "none": sum(1 for s in subs if s["state"] == "none"),
                "plans": {},
            }
            for s in subs:
                if s["plan"]:
                    out["subscriptions"]["plans"][s["plan"]] = out["subscriptions"]["plans"].get(s["plan"], 0) + 1
            packs = [{"id": r["id"], "name": r["name"], **ms.sessions_status(dict(r), c)} for r in c.execute(
                "SELECT id,name,sessions_total,sessions_start FROM members WHERE active=1 AND sessions_total>0")]
            out["sessions"] = sorted([p for p in packs if p["state"] in ("low", "done")], key=lambda p: p["left"])
            out["leads"] = {
                "total": one("SELECT COUNT(*) FROM leads"),
                "last_7d": one("SELECT COUNT(*) FROM leads WHERE created_at >= datetime('now','-7 days')"),
                "daily": _series([tuple(r) for r in c.execute(
                    "SELECT date(created_at) d, COUNT(*) FROM leads WHERE created_at >= datetime('now',?) GROUP BY d", (since,))], days),
            }
            ans = one("SELECT COUNT(*) FROM messages WHERE role='assistant'")
            out["chat"] = {
                "conversations": one("SELECT COUNT(*) FROM conversations"),
                "conversations_7d": one("SELECT COUNT(*) FROM conversations WHERE created_at >= datetime('now','-7 days')"),
                "channels": {r[0]: r[1] for r in c.execute("SELECT channel, COUNT(*) FROM conversations GROUP BY channel")},
                "unanswered": one("SELECT COUNT(*) FROM messages WHERE role='assistant' AND answered=0"),
                "pending": one("SELECT COUNT(*) FROM messages WHERE role='assistant' AND answered=0 AND handled=0"),
                "unread_convs": one("""SELECT COUNT(*) FROM conversations c WHERE EXISTS
                    (SELECT 1 FROM messages u WHERE u.conversation_id=c.id AND u.role='user' AND u.id>c.admin_seen_id)"""),
                "answer_rate": round(100 * (ans - one("SELECT COUNT(*) FROM messages WHERE role='assistant' AND answered=0")) / ans) if ans else None,
                "likes": one("SELECT COUNT(*) FROM messages WHERE rating=1"),
                "dislikes": one("SELECT COUNT(*) FROM messages WHERE rating=-1"),
            }
            out["club"] = club.owner_club()
            out["cards"] = {"total": one("SELECT COUNT(*) FROM info_cards"), "visible": one("SELECT COUNT(*) FROM info_cards WHERE visible=1")}
    return out
