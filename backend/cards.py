"""الخانات (Cards): صاحب الجيم يضيف أي خانة (سعر • اشتراك • تدريب • عرض • كافيه • عام) من لوحة الإدارة.

بتظهر في الموقع وفي صفحة المتدرب، والمساعد الذكي بيجاوب منها. الكوتش مالوش صلاحية عليها.
"""
from database import db

CATEGORIES = {
    "prices": "الأسعار",
    "subscriptions": "الاشتراكات",
    "training": "التدريب",
    "offers": "العروض",
    "cafe": "الكافيه",
    "general": "معلومات عامة",
}
AUDIENCES = ("public", "members")  # public = الموقع + المتدربين | members = المتدربين فقط
FIELDS = ("category", "title", "price", "content", "audience", "visible")


def _clean(d: dict) -> dict:
    out = {
        "category": d.get("category") if d.get("category") in CATEGORIES else "general",
        "title": (d.get("title") or "").strip(),
        "price": (d.get("price") or "").strip(),
        "content": (d.get("content") or "").strip(),
        "audience": d.get("audience") if d.get("audience") in AUDIENCES else "public",
        "visible": 0 if d.get("visible") in (0, False) else 1,
    }
    return out


def list_cards(*, audience: str | None = None, only_visible: bool = False, categories: tuple | None = None) -> list[dict]:
    """audience=None → الكل (للمالك) | "public" → خانات الموقع | "members" → للمتدرب (العام + الخاص بالمتدربين)."""
    sql, args = "SELECT * FROM info_cards WHERE 1=1", []
    if only_visible:
        sql += " AND visible=1"
    if audience == "public":
        sql += " AND audience='public'"
    if categories:
        sql += f" AND category IN ({','.join('?' * len(categories))})"
        args += list(categories)
    sql += " ORDER BY position, id"
    with db() as c:
        rows = [dict(r) for r in c.execute(sql, args)]
    for r in rows:
        r["visible"] = bool(r["visible"])
    return rows


def create_card(d: dict) -> dict:
    d = _clean(d)
    with db() as c:
        pos = (c.execute("SELECT COALESCE(MAX(position),0) FROM info_cards WHERE category=?", (d["category"],)).fetchone()[0]) + 1
        cid = c.execute(
            "INSERT INTO info_cards(category,title,price,content,audience,visible,position) VALUES(?,?,?,?,?,?,?)",
            (d["category"], d["title"], d["price"], d["content"], d["audience"], d["visible"], pos)).lastrowid
    return get_card(cid)


def get_card(cid: int) -> dict | None:
    with db() as c:
        r = c.execute("SELECT * FROM info_cards WHERE id=?", (cid,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["visible"] = bool(d["visible"])
    return d


def update_card(cid: int, d: dict) -> dict | None:
    d = _clean(d)
    with db() as c:
        old = c.execute("SELECT category FROM info_cards WHERE id=?", (cid,)).fetchone()
        if not old:
            return None
        pos_sql = ""
        args = [d["category"], d["title"], d["price"], d["content"], d["audience"], d["visible"]]
        if old["category"] != d["category"]:  # اتنقلت لقسم تاني: تروح آخر القسم
            pos_sql = ",position=?"
            args.append((c.execute("SELECT COALESCE(MAX(position),0) FROM info_cards WHERE category=?", (d["category"],)).fetchone()[0]) + 1)
        c.execute(f"UPDATE info_cards SET category=?,title=?,price=?,content=?,audience=?,visible=?{pos_sql} WHERE id=?", (*args, cid))
    return get_card(cid)


def delete_card(cid: int) -> bool:
    with db() as c:
        return bool(c.execute("DELETE FROM info_cards WHERE id=?", (cid,)).rowcount)


def move_card(cid: int, direction: str) -> bool:
    """يحرّك الخانة لفوق/تحت جوه نفس القسم (بتبديل الترتيب مع الجارة)."""
    with db() as c:
        me = c.execute("SELECT id,category,position FROM info_cards WHERE id=?", (cid,)).fetchone()
        if not me:
            return False
        rows = [dict(r) for r in c.execute("SELECT id FROM info_cards WHERE category=? ORDER BY position, id", (me["category"],))]
        ids = [r["id"] for r in rows]
        i = ids.index(cid)
        j = i - 1 if direction == "up" else i + 1
        if 0 <= j < len(ids):
            ids[i], ids[j] = ids[j], ids[i]
        for n, x in enumerate(ids, 1):  # نعيد ترقيم القسم كله عشان مفيش ترتيبات متساوية
            c.execute("UPDATE info_cards SET position=? WHERE id=?", (n, x))
    return True


def cards_text(categories: tuple, audience: str = "public") -> str:
    """نص جاهز للمساعد/البوت: كل خانة ظاهرة في سطر (العنوان — السعر) والتفاصيل تحتها."""
    lines = []
    for r in list_cards(audience=audience, only_visible=True, categories=categories):
        head = f"• {r['title']}" + (f" — {r['price']}" if r["price"] else "")
        lines.append(head + (f"\n  {r['content']}" if r["content"] else ""))
    return "\n".join(lines)
