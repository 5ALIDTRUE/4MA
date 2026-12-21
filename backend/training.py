"""أنظمة التمرين في 4MA: Push/Pull/Legs • Arnold Split • مدرب خاص.

ملف نقي (بدون قاعدة بيانات ولا FastAPI): قوالب البرامج، تحويل نص الكوتش إلى برنامج منظّم،
الوجبات الافتراضية حسب الهدف، وتوليد/تطبيع كود المتدرب.
"""
import re
import secrets

from coach import DISCLAIMER, NOTES

# ---------- كود المتدرب ----------
# بدون أحرف متشابهة (I L O) ولا 0 1 عشان ما يحصلش لبس لما المتدرب يكتبه
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LEN = 8
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))


def format_code(code: str) -> str:
    return f"4MA-{code[:4]}-{code[4:]}" if len(code) == CODE_LEN else code


def normalize_code(raw: str) -> str:
    """يقبل 4MA-ABCD-2345 أو abcd2345 أو بمسافات/أرقام عربية. يرجع الكود (8 رموز) أو '' لو الشكل غلط."""
    s = re.sub(r"[^A-Z0-9]", "", (raw or "").translate(_DIGITS).upper())
    if s.startswith("4MA") and len(s) > CODE_LEN:
        s = s[3:]
    if len(s) != CODE_LEN or any(ch not in CODE_ALPHABET for ch in s):
        return ""
    return s


# ---------- تعريف الأنظمة ----------
GOAL_KEYS = ("fat", "muscle", "fit")
SYSTEM_KEYS = ("ppl", "arnold", "pt")
GOAL_AR = {"fat": "تخسيس", "muscle": "تضخيم", "fit": "لياقة"}

SYSTEMS = {
    "ppl": {
        "name": "Push / Pull / Legs",
        "ar": "دفع • سحب • أرجل",
        "tagline": "ثلاث أنواع تمرين بتتكرر: دفع، سحب، أرجل.",
        "audience": "مناسب للمبتدئ والمتوسط",
        "days_options": [3, 6],
        "description": ("بنقسّم عضلات الجسم على ثلاث أيام: الدفع (صدر وكتف وتراي)، السحب (ظهر وباي)، والأرجل. "
                        "على 3 أيام بتضرب كل عضلة مرة في الأسبوع، وعلى 6 أيام بتضربها مرتين وبتاخد راحة كافية بين الضربتين."),
        "highlights": ["كل عضلة بتاخد راحة كاملة قبل ما تتضرب تاني", "منظم وسهل تتابع فيه تقدمك", "يتظبط على 3 أو 6 أيام في الأسبوع"],
    },
    "arnold": {
        "name": "Arnold Split",
        "ar": "نظام أرنولد",
        "tagline": "صدر وظهر • كتف وذراع • أرجل.",
        "audience": "مناسب للمتوسط والمتقدم",
        "days_options": [3, 6],
        "description": ("النظام الكلاسيكي اللي اشتهر بيه أرنولد: يوم للصدر والظهر مع بعض، يوم للكتف والذراعين، ويوم للأرجل. "
                        "حجم تمرين أعلى، وبيتكرر مرتين في الأسبوع على 6 أيام عشان تضغط على كل عضلة بقوة."),
        "highlights": ["عضلتين متضادتين في نفس اليوم (صدر + ظهر)", "حجم تمرين عالي للتضخيم", "بيحتاج التزام ونوم وأكل كويس"],
    },
    "pt": {
        "name": "Personal Training",
        "ar": "مدرب خاص",
        "tagline": "برنامج متفصّل عليك إنت مع كوتش بيتابعك.",
        "audience": "لأي مستوى، وللإصابات والحالات الخاصة بعد استشارة الطبيب",
        "days_options": [],
        "description": ("الكوتش بيقيّمك وبيكتب لك برنامج تمرين ونظام أكل مخصوص حسب هدفك ومستواك ومواعيدك، "
                        "وبيعدّله معاك كل ما تتقدم، وتقدر تكلمه مباشرة من صفحتك."),
        "highlights": ["برنامج وأكل مخصوصين ليك", "متابعة وتعديل مستمر", "شات مباشر مع الكوتش"],
    },
}


def _ex(name: str, sets: str, note: str = "") -> dict:
    return {"name": name, "sets": sets, "note": note}


# ---------- قوالب التمارين (A و B للتنويع في نظام 6 أيام) ----------
# كل قالب: (اسم اليوم، التركيز، [التمارين])
PPL = {
    "A": [
        ("Push — دفع", "صدر • كتف • تراي", [
            _ex("ضغط صدر بالبار", "4 × 6-8"), _ex("ضغط صدر مائل بالدامبل", "3 × 8-10"), _ex("ضغط كتف بالدامبل", "3 × 8-10"),
            _ex("رفرفة جانبي", "3 × 12-15"), _ex("ترايسبس كابل (بوش داون)", "3 × 10-12"), _ex("ضغط فرنساوي", "3 × 10-12")]),
        ("Pull — سحب", "ظهر • باي", [
            _ex("سحب علوي (لات بول داون)", "4 × 8-10"), _ex("تجديف بالبار", "4 × 8-10"), _ex("تجديف كابل جلوس", "3 × 10-12"),
            _ex("سحب وجه (فيس بول)", "3 × 12-15"), _ex("باي بالبار", "3 × 8-10"), _ex("باي هامر", "3 × 10-12")]),
        ("Legs — أرجل", "فخذ • سمانة • بطن", [
            _ex("سكوات بالبار", "4 × 6-8"), _ex("ليج بريس", "3 × 10-12"), _ex("رومانيان ديدلفت", "3 × 8-10"),
            _ex("ليج إكستنشن", "3 × 12-15"), _ex("سمانة واقف", "4 × 12-15"), _ex("بطن (كرانش)", "3 × 15-20")]),
    ],
    "B": [
        ("Push — دفع", "كتف • صدر • تراي", [
            _ex("ضغط كتف بالبار", "4 × 6-8"), _ex("ضغط صدر بالدامبل", "3 × 8-10"), _ex("تجميع كابل (كروس أوفر)", "3 × 12-15"),
            _ex("رفرفة جانبي كابل", "3 × 12-15"), _ex("ديبس", "3 × 8-12"), _ex("ترايسبس خلف الرأس", "3 × 10-12")]),
        ("Pull — سحب", "ظهر • باي", [
            _ex("عقلة (أو بمساعدة)", "4 × 6-10"), _ex("تجديف دامبل بذراع واحدة", "3 × 8-10"), _ex("سحب علوي قبضة ضيقة", "3 × 10-12"),
            _ex("شراغز", "3 × 10-12"), _ex("باي مركّز", "3 × 10-12"), _ex("باي كابل", "3 × 12-15")]),
        ("Legs — أرجل", "فخذ • سمانة • بطن", [
            _ex("ديدلفت", "3 × 5-6", "الشكل الصح أهم من الوزن"), _ex("هاك سكوات", "3 × 8-10"), _ex("طعن (لانجز)", "3 × 10 لكل رجل"),
            _ex("ليج كيرل", "3 × 10-12"), _ex("سمانة جالس", "4 × 12-15"), _ex("رفع أرجل (بطن)", "3 × 15-20")]),
    ],
}
ARNOLD = {
    "A": [
        ("Chest & Back — صدر وظهر", "صدر • ظهر", [
            _ex("ضغط صدر بالبار", "4 × 8-10"), _ex("ضغط صدر مائل بالدامبل", "4 × 8-10"), _ex("سحب علوي", "4 × 8-10"),
            _ex("تجديف بالبار", "4 × 8-10"), _ex("بول أوفر بالدامبل", "3 × 10-12")]),
        ("Shoulders & Arms — كتف وذراع", "كتف • باي • تراي", [
            _ex("ضغط كتف بالبار", "4 × 8-10"), _ex("رفرفة جانبي", "4 × 12-15"), _ex("رفرفة خلفي", "3 × 12-15"),
            _ex("باي بالبار", "3 × 8-10"), _ex("ترايسبس كابل", "3 × 10-12"), _ex("باي هامر", "3 × 10-12")]),
        ("Legs — أرجل", "فخذ • سمانة • بطن", [
            _ex("سكوات", "4 × 8-10"), _ex("ليج بريس", "3 × 10-12"), _ex("رومانيان ديدلفت", "3 × 8-10"),
            _ex("ليج كيرل", "3 × 10-12"), _ex("سمانة واقف", "4 × 12-15"), _ex("بطن (كرانش)", "3 × 15-20")]),
    ],
    "B": [
        ("Chest & Back — صدر وظهر", "صدر • ظهر", [
            _ex("ضغط صدر بالدامبل", "4 × 8-10"), _ex("تجميع كابل", "3 × 12-15"), _ex("عقلة (أو بمساعدة)", "4 × 6-10"),
            _ex("تجديف كابل جلوس", "4 × 10-12"), _ex("ديدلفت", "3 × 5-6", "الشكل الصح أهم من الوزن")]),
        ("Shoulders & Arms — كتف وذراع", "كتف • باي • تراي", [
            _ex("ضغط أرنولد (دامبل بدوران)", "4 × 8-10"), _ex("رفرفة جانبي كابل", "3 × 12-15"), _ex("سحب وجه (فيس بول)", "3 × 12-15"),
            _ex("باي كابل", "3 × 10-12"), _ex("ترايسبس خلف الرأس", "3 × 10-12"), _ex("باي مركّز", "3 × 10-12")]),
        ("Legs — أرجل", "فخذ • سمانة • بطن", [
            _ex("هاك سكوات", "4 × 8-10"), _ex("طعن (لانجز)", "3 × 10 لكل رجل"), _ex("ليج إكستنشن", "3 × 12-15"),
            _ex("ستيف ليج ديدلفت", "3 × 8-10"), _ex("سمانة جالس", "4 × 12-15"), _ex("رفع أرجل (بطن)", "3 × 15-20")]),
    ],
}
TEMPLATES = {"ppl": PPL, "arnold": ARNOLD}
WARMUP = "سخّن 5–10 دقايق ومجموعة تسخين خفيفة قبل أول تمرين، وزوّد الوزن تدريجياً لما توصل لأعلى تكرارات."


def template_days(system: str, days: int = 6) -> list[dict]:
    """برنامج الأسبوع من القالب: 3 أيام = دورة واحدة، 6 أيام = دورتين (A ثم B) + يوم راحة."""
    tpl = TEMPLATES.get(system)
    if not tpl:
        return []
    cycles = ["A"] if days <= 3 else ["A", "B"]
    out, n = [], 0
    for cyc in cycles:
        for name, focus, exs in tpl[cyc]:
            n += 1
            out.append({"title": f"اليوم {n} — {name}", "focus": focus, "rest": False, "exercises": [dict(e) for e in exs]})
    if days > 3:
        out.append({"title": f"اليوم {n + 1} — راحة", "focus": "راحة تامة أو مشي خفيف", "rest": True, "exercises": []})
    return out


# ---------- الوجبات الافتراضية حسب الهدف ----------
MEAL_TEMPLATES = {
    "fat": [
        ("فطار", ["بيضتين + بياض بيضة (مسلوق أو أومليت)", "نص رغيف عيش بلدي", "خيار وطماطم", "شاي أو قهوة بدون سكر"]),
        ("سناك", ["زبادي", "ثمرة فاكهة"]),
        ("غدا", ["150–200 جم صدور فراخ أو سمك مشوي", "½ كوب رز أو بطاطس مسلوقة", "طبق سلطة كبير"]),
        ("قبل التمرين بساعة", ["موزة + معلقة زبدة فول سوداني"]),
        ("عشا", ["تونة أو جبنة قريش", "خضار سوتيه أو سلطة"]),
    ],
    "muscle": [
        ("فطار", ["3 بيضات كاملة", "رغيفين عيش بلدي", "فول أو جبنة", "كوب لبن"]),
        ("سناك", ["شوفان بالحليب والموز", "حفنة مكسرات"]),
        ("غدا", ["200–250 جم فراخ أو لحمة", "كوب رز أو مكرونة", "خضار وسلطة"]),
        ("قبل التمرين بساعة", ["ساندوتش تونة أو جبنة", "ثمرة فاكهة"]),
        ("بعد التمرين", ["شيك بروتين أو لبن + موزة"]),
        ("عشا", ["سمك أو فراخ", "بطاطس مشوية", "سلطة"]),
    ],
    "fit": [
        ("فطار", ["بيضتين", "رغيف عيش بلدي", "خضار", "كوب لبن أو زبادي"]),
        ("سناك", ["فاكهة", "حفنة مكسرات"]),
        ("غدا", ["150–200 جم فراخ أو سمك أو لحمة", "½ إلى 1 كوب رز أو بطاطس", "سلطة"]),
        ("عشا", ["جبنة قريش أو تونة أو بيض", "خضار", "رغيف خفيف لو جعان"]),
    ],
}
MEAL_NOTE = "ده نظام عام للأصحاء والكميات تقريبية. الكوتش بيظبطه معاك حسب وزنك وهدفك، ولو عندك مرض استشر طبيب أو أخصائي تغذية."


def default_meals(goal: str) -> list[dict]:
    return [{"title": t, "items": list(items)} for t, items in MEAL_TEMPLATES.get(goal, MEAL_TEMPLATES["fit"])]


# ---------- تحويل نص الكوتش إلى برنامج منظّم ----------
MAX_DAYS, MAX_EX, MAX_MEALS = 14, 20, 12
_HEAD = re.compile(r"^#+\s*(.+?)\s*$")
_FOCUS = re.compile(r"^(.*?)\s*\((.*)\)\s*$")


def _is_rest(title: str) -> bool:
    t = title.lower()
    return "راحة" in title or "راحه" in title or "rest" in t


def parse_plan_text(text: str) -> list[dict]:
    """صيغة الكوتش:
        # اليوم 1 — Push (صدر وكتف)
        ضغط صدر بالبار | 4 × 8 | ملاحظة اختيارية
    سطر يبدأ بـ # = يوم جديد، وأي سطر تاني = تمرين (الاسم | المجموعات | ملاحظة).
    """
    days: list[dict] = []
    cur = None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        h = _HEAD.match(line)
        if h:
            if len(days) >= MAX_DAYS:
                break
            title, focus = h.group(1), ""
            f = _FOCUS.match(title)
            if f:
                title, focus = f.group(1).strip() or title, f.group(2).strip()
            cur = {"title": title[:80], "focus": focus[:80], "rest": False, "exercises": []}
            days.append(cur)
            continue
        if cur is None:
            cur = {"title": "اليوم 1", "focus": "", "rest": False, "exercises": []}
            days.append(cur)
        if len(cur["exercises"]) >= MAX_EX:
            continue
        parts = [p.strip() for p in line.lstrip("-•* ").split("|")]
        if parts[0]:
            cur["exercises"].append(_ex(parts[0][:80], (parts[1] if len(parts) > 1 else "")[:30], (parts[2] if len(parts) > 2 else "")[:160]))
    for d in days:
        d["rest"] = not d["exercises"] and _is_rest(d["title"])
    return days


def parse_meal_text(text: str) -> list[dict]:
    """# فطار  ثم سطور الأكل (تبدأ بـ - أو عادية)."""
    meals: list[dict] = []
    cur = None
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        h = _HEAD.match(line)
        if h:
            if len(meals) >= MAX_MEALS:
                break
            cur = {"title": h.group(1)[:60], "items": []}
            meals.append(cur)
            continue
        if cur is None:
            cur = {"title": "الوجبات", "items": []}
            meals.append(cur)
        item = line.lstrip("-•* ").strip()
        if item and len(cur["items"]) < 15:
            cur["items"].append(item[:160])
    return [m for m in meals if m["items"]]


def plan_to_text(days: list[dict]) -> str:
    out = []
    for d in days:
        out.append(f"# {d['title']}" + (f" ({d['focus']})" if d.get("focus") else ""))
        for e in d["exercises"]:
            parts = [e["name"], e.get("sets", "")] + ([e["note"]] if e.get("note") else [])
            out.append(" | ".join(parts) if len(parts) > 2 or parts[1] else parts[0])
        out.append("")
    return "\n".join(out).strip()


def meals_to_text(meals: list[dict]) -> str:
    out = []
    for m in meals:
        out.append(f"# {m['title']}")
        out += [f"- {i}" for i in m["items"]]
        out.append("")
    return "\n".join(out).strip()


# ---------- الربط: عضو ← برنامج جاهز للعرض ----------
def resolve(member: dict) -> dict:
    system = member.get("system") if member.get("system") in SYSTEM_KEYS else "ppl"
    goal = member.get("goal") if member.get("goal") in GOAL_KEYS else "fit"
    try:
        n_days = 3 if int(member.get("days") or 6) <= 3 else 6
    except (TypeError, ValueError):
        n_days = 6
    custom = parse_plan_text(member.get("plan_text") or "")
    if custom:
        days, source = custom, "custom"
    elif system == "pt":
        days, source = [], "pending"
    else:
        days, source = template_days(system, n_days), "template"
    meals_custom = parse_meal_text(member.get("meal_text") or "")
    meals = meals_custom or default_meals(goal)
    return {
        "system": system, "system_name": SYSTEMS[system]["name"], "system_ar": SYSTEMS[system]["ar"],
        "goal": goal, "goal_ar": GOAL_AR[goal], "days": days, "plan_source": source,
        "meals": meals, "meals_source": "custom" if meals_custom else "template",
        "warmup": WARMUP, "goal_note": NOTES[goal], "disclaimer": DISCLAIMER, "meal_note": MEAL_NOTE,
    }


def next_index(days: list[dict], done_count: int) -> int | None:
    """رقم اليوم التالي (بيتخطى أيام الراحة) حسب عدد التمارين اللي خلّصها المتدرب."""
    idx = [i for i, d in enumerate(days) if not d["rest"]]
    return idx[done_count % len(idx)] if idx else None


def public_systems() -> list[dict]:
    """بيانات الأنظمة للعرض في الموقع (بدون أي بيانات متدربين)."""
    out = []
    for key in SYSTEM_KEYS:
        s = SYSTEMS[key]
        out.append({"key": key, "name": s["name"], "ar": s["ar"], "tagline": s["tagline"], "audience": s["audience"],
                    "description": s["description"], "highlights": s["highlights"], "days_options": s["days_options"],
                    "schedule": template_days(key, 6) if key in TEMPLATES else []})
    return out
