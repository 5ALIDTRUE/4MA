"""تحفيز المتدربين: سلسلة الالتزام، الأوسمة، الوزن، أبطال الشهر، والأرقام القياسية."""
from datetime import date

import members as ms
from database import db

LIFTS = {"bench": "بنش برس", "squat": "سكوات", "deadlift": "ديدليفت", "ohp": "ضغط كتف"}
# (الأيقونة، الاسم، النوع، المطلوب)
BADGES = [("🌱", "أول حصة", "total", 1), ("💪", "10 حصص", "total", 10), ("🏅", "50 حصة", "total", 50),
          ("👑", "100 حصة", "total", 100), ("🔥", "4 أسابيع ورا بعض", "streak", 4)]


def _visits(c, mid: int) -> list:
    return c.execute("SELECT date(created_at,'localtime') AS d, weight FROM attendance WHERE member_id=? ORDER BY created_at, id",
                     (mid,)).fetchall()


def streak_weeks(days: list[str], today: date | None = None) -> int:
    """عدد الأسابيع المتتالية (كل أسبوع 7 أيام) اللي فيها حضور. الأسبوع الحالي الفاضي مابيقطعش السلسلة."""
    today = today or date.today()
    weeks = {(today - date.fromisoformat(d)).days // 7 for d in days}
    i, n = (0 if 0 in weeks else 1), 0
    while i in weeks:
        i, n = i + 1, n + 1
    return n


def _earned(total: int, streak: int) -> list[dict]:
    have = {"total": total, "streak": streak}
    return [{"icon": i, "name": n, "earned": have[k] >= need} for i, n, k, need in BADGES]


def _best(c, mid: int | None = None) -> list[dict]:
    """أعلى وزن لكل متدرب في كل تمرين."""
    where, args = ("WHERE r.member_id=?", (mid,)) if mid else ("WHERE m.active=1", ())
    return [dict(r) for r in c.execute(
        f"""SELECT m.id, m.name, r.lift, MAX(r.kg) AS kg FROM records r JOIN members m ON m.id=r.member_id
            {where} GROUP BY m.id, r.lift ORDER BY kg DESC""", args)]


def leaderboard(c) -> list[dict]:
    return [dict(r) for r in c.execute(
        """SELECT m.id, m.name, COUNT(*) AS n FROM attendance a JOIN members m ON m.id=a.member_id
           WHERE m.active=1 AND a.created_at >= datetime('now','-30 days') GROUP BY m.id ORDER BY n DESC, m.name LIMIT 5""")]


def add_record(mid: int, lift: str, kg: float) -> None:
    with db() as c:
        c.execute("INSERT INTO records(member_id,lift,kg) VALUES(?,?,?)", (mid, lift, round(kg, 2)))


def delete_record(mid: int, rid: int) -> bool:
    with db() as c:
        return bool(c.execute("DELETE FROM records WHERE id=? AND member_id=?", (rid, mid)).rowcount)


def member_club(mid: int) -> dict:
    with db() as c:
        rows = _visits(c, mid)
        streak = streak_weeks([r["d"] for r in rows])
        return {
            "streak": streak,
            "badges": _earned(len(rows), streak),
            "weights": [{"day": r["d"], "kg": r["weight"]} for r in rows if r["weight"]][-20:],
            # الاسم الأول بس: المتدربين مايشوفوش بيانات بعض
            "leaders": [{"name": r["name"].split()[0], "n": r["n"], "me": r["id"] == mid} for r in leaderboard(c)],
            "lifts": LIFTS,
            "best": {r["lift"]: r["kg"] for r in _best(c, mid)},
            "records": [dict(r) for r in c.execute(
                "SELECT id,lift,kg,date(created_at,'localtime') AS day FROM records WHERE member_id=? ORDER BY id DESC LIMIT 8", (mid,))],
        }


def owner_club() -> dict:
    with db() as c:
        people = []
        for m in c.execute("SELECT id,name FROM members WHERE active=1").fetchall():
            rows = _visits(c, m["id"])
            weights = [r["weight"] for r in rows if r["weight"]]
            streak = streak_weeks([r["d"] for r in rows])
            people.append({"id": m["id"], "name": m["name"], "streak": streak,
                           "badges": [b["icon"] for b in _earned(len(rows), streak) if b["earned"]],
                           "first": weights[0] if weights else None, "last": weights[-1] if weights else None,
                           "weighs": len(weights)})
        return {
            "streaks": sorted([p for p in people if p["streak"]], key=lambda p: -p["streak"])[:10],
            "badges": [{"icon": i, "name": n, "count": sum(i in p["badges"] for p in people)} for i, n, _, _ in BADGES],
            "badge_holders": [p for p in people if p["badges"]],
            "weights": [p for p in people if p["weighs"] > 1],
            "leaders": leaderboard(c),
            "lifts": LIFTS,
            "records": _best(c),
        }


def analysis() -> list[dict]:
    """تحليل تفصيلي لكل متدرب لنافذة التحليل عند صاحب الجيم (بيانات المتدرب الأساسية + حضوره وتقدمه)."""
    rows = ms.list_members()
    today = date.today()
    with db() as c:
        for r in rows:
            visits = _visits(c, r["id"])
            days = [v["d"] for v in visits]
            ago = [(today - date.fromisoformat(d)).days for d in days]
            weights = [v["weight"] for v in visits if v["weight"]]
            streak = streak_weeks(days)
            r.update(total=len(days), month=sum(a < 30 for a in ago), streak=streak, last_visit=days[-1] if days else None,
                     weekly=ms.weekly_attendance(r["id"]), weights=weights[-20:],
                     badges=[b["name"] for b in _earned(len(days), streak) if b["earned"]],
                     best={b["lift"]: b["kg"] for b in _best(c, r["id"])},
                     workout_days=[x[0] for x in c.execute(
                         "SELECT date(created_at) FROM workout_logs WHERE member_id=? AND created_at >= datetime('now','-15 days')", (r["id"],))])
    return rows
