"""بوت تليجرام لـ 4MA: قائمة وأزرار وأوامر، تسجيل عملاء، لوحة تحكم للإدارة من تليجرام نفسه.

وضعين تشغيل (TELEGRAM_MODE):
  polling  ← الافتراضي على جهازك: بس التوكن، بدون دومين ولا HTTPS.
  webhook  ← على سيرفر عام: اكتب PUBLIC_URL وهيتسجل الـ webhook تلقائياً.
"""
import payments
import httpx
import asyncio
import logging
import re
import secrets
import time
from collections import OrderedDict, defaultdict

import config
import engine
import inbox
import members as ms
import telegram as tg
from assistant import CHIP_QUERY
from database import db, get_settings
from security import RateLimiter

log = logging.getLogger("4ma.bot")
STATUS = {"mode": "off", "username": "", "running": False, "error": ""}

PUBLIC_COMMANDS = [
    ("start", "ابدأ"), ("menu", "القائمة الرئيسية"), ("prices", "الاشتراكات والأسعار"), ("offers", "العروض"),
    ("hours", "المواعيد"), ("location", "العنوان"), ("cafe", "الكافيه"), ("plan", "جدول تمرين"),
    ("nutrition", "نصائح تغذية"), ("bmi", "حاسبة BMI"), ("join", "سجّلني / اشترك"), ("systems", "أنظمة التمرين"),
    ("code", "دخول بكود المتدرب"), ("today", "تمرينك الجاي"), ("meals", "أكلك"), ("coach", "رسالة للكوتش"), ("help", "مساعدة"),
]
OWNER_COMMANDS = [
    ("admin", "أوامر الإدارة"), ("stats", "إحصائيات"), ("leads", "آخر العملاء"), ("unanswered", "أسئلة بدون إجابة"),
    ("faqs", "الأسئلة الشائعة"), ("broadcast", "رسالة لكل العملاء"), ("members", "المتدربين"), ("reply", "رد على متدرب"), ("say", "رد على عميل في محادثة"),
]
COMMAND_QUERY = {
    "prices": "عايز أعرف أسعار الاشتراكات", "offers": "فيه عروض؟", "hours": "مواعيد الجيم إيه؟",
    "location": "عنوان الجيم فين؟", "contact": "رقم التواصل", "phone": "رقم التواصل",
    "cafe": "فيه كافيه؟ إيه الخدمات؟", "plan": "عايز جدول تمرين", "nutrition": "عايز نظام أكل",
    "bmi": "عايز أحسب BMI", "join": "عايز أشترك", "systems": "إيه أنظمة التمرين عندكم؟",
}
SET_ALIASES = {"prices": "prices", "offers": "offers", "hours": "hours", "location": "location", "phone": "phone",
               "whatsapp": "whatsapp", "facebook": "facebook", "instagram": "instagram", "telegram": "telegram",
               "map": "map_url", "name": "gym_name"}
SET_LABELS = {"prices": "الأسعار", "offers": "العروض", "hours": "المواعيد", "location": "العنوان", "phone": "الهاتف",
              "whatsapp": "واتساب", "facebook": "فيسبوك", "instagram": "إنستجرام", "telegram": "تليجرام",
              "map_url": "رابط الخريطة", "gym_name": "اسم الجيم"}
CHANNEL_AR = {"website": "الموقع", "whatsapp": "واتساب", "facebook": "ماسنجر", "instagram": "إنستجرام", "telegram": "تليجرام"}

OWNER_HELP = (
    "🛠 **أوامر الإدارة**\n"
    "/stats — إحصائيات سريعة\n"
    "/leads — آخر 10 عملاء سجّلوا\n"
    "/unanswered — أسئلة البوت معرفش يجاوبها\n"
    "/faqs — الأسئلة الشائعة المسجلة\n"
    "/addfaq السؤال | الجواب | كلمات مفتاحية (اختياري)\n"
    "/delfaq رقم — حذف سؤال شائع\n"
    "/setprices النص الجديد — تغيير الأسعار (وبنفس الشكل: /setoffers /sethours /setlocation /setphone "
    "/setwhatsapp /setfacebook /setinstagram /settelegram /setmap /setname)\n"
    "/broadcast النص — رسالة لكل اللي كلموا البوت (بتطلب تأكيد قبل الإرسال)\n"
    "/members — المتدربين والرسائل الجديدة\n"
    "/reply رقم_المتدرب النص — رد على متدرب (الإنشاء والتعديل من لوحة الإدارة)\n"
    "/say رقم_المحادثة النص — رد على عميل في محادثة (الرقم بيجيلك في الإشعار). المساعد الآلي بيسكت في المحادثة دي ساعة بعد ردك"
)

_seen: "OrderedDict[int, None]" = OrderedDict()           # منع معالجة نفس التحديث مرتين (webhook بيعيد المحاولة)
_locks: dict = defaultdict(asyncio.Lock)                 # ترتيب الردود لكل شات
_sem = asyncio.Semaphore(20)                             # حد للمعالجة المتزامنة
_tasks: set = set()
_pending_broadcast: dict[str, tuple[str, float]] = {}
_chat_limiter = RateLimiter(max_calls=30, window=60)
_admin_limiter = RateLimiter(max_calls=5, window=600)
_code_limiter = RateLimiter(max_calls=6, window=600)
_coach_limiter = RateLimiter(max_calls=10, window=60)


def _say(msg: str) -> None:
    """طباعة آمنة على الكونسول (ويندوز قد لا يدعم الإيموجي/العربي في بعض الإعدادات)."""
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:
        print(msg.encode("ascii", "replace").decode(), flush=True)


def _spawn(coro) -> None:
    t = asyncio.ensure_future(coro)
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


# ---------- نقطة الدخول لأي تحديث (polling أو webhook) ----------
async def handle_update(update: dict) -> None:
    uid = update.get("update_id")
    if uid is not None:
        if uid in _seen:
            return
        _seen[uid] = None
        if len(_seen) > 2000:
            _seen.popitem(last=False)
    m = tg.extract(update)
    if not m:
        return
    if len(_locks) > 5000:
        _locks.clear()
    async with _locks[m["chat_id"]], _sem:
        try:
            await _dispatch(m)
        except Exception:  # لا نسمح لخطأ واحد يوقف البوت
            log.exception("خطأ أثناء معالجة رسالة تليجرام")
            try:
                await tg.send_message(m["chat_id"], "حصلت مشكلة مؤقتة 🙏 جرّب تاني بعد شوية.")
            except Exception:
                pass


async def _dispatch(m: dict) -> None:
    chat_id = m["chat_id"]
    if not _chat_limiter.allow(str(chat_id)):
        return  # رسائل كتير جداً: نتجاهل بهدوء
    kind = m["kind"]
    if kind == "callback":
        await tg.answer_callback(m["callback_id"])
        data = m["text"]
        if data.startswith("bc:"):
            return await _broadcast_confirm(m, data[3:])
        await tg.clear_buttons(chat_id, m.get("message_id"))
        if data == "act:lead":
            return await _ask_contact(chat_id)
        if data == "act:done":
            return await _done(chat_id)
        if data.startswith("q:"):
            label = data[2:]
            return await _answer(m, CHIP_QUERY.get(label, label))
        return
    if kind == "photo":
        return await _handle_photo(m)
    if kind == "contact":
        return await _handle_contact(m)
    text = m["text"].strip()
    if text.startswith("/"):
        return await _command(m, text)
    if text == "إلغاء":
        return await tg.send_message(chat_id, "تمام ✅", reply_markup=tg.main_menu())
    if text == "🔑 تمريني":
        return await _today(m)
    await _answer(m, tg.MENU_QUERY.get(text, text))


# ---------- الرد العادي ----------
async def _answer(m: dict, text: str) -> None:
    chat_id = m["chat_id"]
    _spawn(tg.send_action(chat_id))  # «يكتب الآن…» أثناء التفكير
    cid = engine.external_conversation("telegram", str(chat_id), m["name"])
    r, _ = await engine.run_turn(cid, text[:1500], "telegram", m["name"])
    if r.silent:  # الإدارة ماسكة المحادثة دي بنفسها
        return
    extra = [("📲 سجّلني", "act:lead")] if r.orig_action == "lead" else []
    kb = tg.inline_keyboard(r.suggestions, extra)
    if kb:
        await tg.send_message(chat_id, r.text, reply_markup=kb)
    else:
        await tg.send_message(chat_id, r.text)


async def _handle_photo(m: dict) -> None:
    reply = None
    info = await tg.call("getFile", file_id=m["file_id"])
    if info:
        url = f"https://api.telegram.org/file/bot{config.TELEGRAM_BOT_TOKEN}/{info['file_path']}"
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                res = await client.get(url)
            if res.status_code == 200:
                cid = engine.external_conversation("telegram", str(m["chat_id"]), m["name"])
                reply = await payments.add(cid, "telegram", res.content)
        except httpx.HTTPError:
            pass  # ما نسجّلش الرابط لأنه فيه التوكن
    await tg.send_message(m["chat_id"], reply or "معرفتش أستلم الصورة، ابعتها تاني.")


async def _ask_contact(chat_id) -> None:
    await tg.send_message(chat_id, "اضغط الزر تحت 👇 عشان تبعت رقمك بضغطة واحدة،\nأو اكتب اسمك ورقم موبايلك في رسالة.",
                          reply_markup=tg.contact_keyboard())


async def _handle_contact(m: dict) -> None:
    phone = engine.normalize_phone(m["phone"])
    if not phone:
        return await tg.send_message(m["chat_id"], "الرقم ده مش واضح 🤔 اكتب اسمك ورقم موبايلك في رسالة.",
                                     reply_markup=tg.main_menu())
    name = m["name"] or "عميل من تليجرام"
    if engine.save_lead(name, phone, "من telegram"):
        await tg.notify_owner(f"🔔 عميل جديد من telegram\nالاسم: {name}\nالهاتف: {phone}")
    await tg.send_message(m["chat_id"], f"تمام يا {name}! سجّلت رقمك ✅ وفريق 4MA هيتواصل معاك قريباً 💪",
                          reply_markup=tg.main_menu())


# ---------- الأوامر ----------
async def _command(m: dict, text: str) -> None:
    chat_id = m["chat_id"]
    mt = re.match(r"^/(\w+)(?:@\w+)?(?:\s+(.*))?$", text, re.S)
    if not mt:
        return await _answer(m, text)
    cmd, arg = mt.group(1).lower(), (mt.group(2) or "").strip()
    is_owner = str(chat_id) in tg.owner_ids()
    s = get_settings()
    if cmd == "start":
        hint = "\n\n🛠 إنت مسجّل كمدير — اكتب /admin لأوامر الإدارة." if is_owner else ""
        return await tg.send_message(chat_id, f"أهلاً بيك في {s['gym_name']} 🔥\nأنا المساعد الذكي: بجاوبك على الاشتراكات "
                                              f"والمواعيد والعنوان والكافيه، وأعملك جدول تمرين وأحسب BMI.\n"
                                              f"اختار من القائمة تحت أو اكتب سؤالك 👇{hint}", reply_markup=tg.main_menu())
    if cmd == "menu":
        return await tg.send_message(chat_id, "القائمة الرئيسية 👇", reply_markup=tg.main_menu())
    if cmd == "help":
        lines = "\n".join(f"/{c} — {d}" for c, d in PUBLIC_COMMANDS)
        return await tg.send_message(chat_id, f"الأوامر المتاحة:\n{lines}\n\nأو اكتب سؤالك بأي طريقة وهفهمك 😉",
                                     reply_markup=tg.main_menu())
    if cmd == "cancel":
        return await tg.send_message(chat_id, "تمام ✅", reply_markup=tg.main_menu())
    if cmd == "myid":
        return await tg.send_message(chat_id, f"رقم الشات بتاعك: {chat_id}")
    if cmd == "admin":
        return await _admin(m, arg, is_owner)
    member_cmds = {"code": _code, "today": _today, "meals": _meals, "coach": _coach}
    if cmd in member_cmds:
        return await member_cmds[cmd](m, arg)
    if cmd in COMMAND_QUERY:
        return await _answer(m, COMMAND_QUERY[cmd])
    if is_owner:
        handler = {"stats": _stats, "leads": _leads, "unanswered": _unanswered, "faqs": _faqs,
                   "addfaq": _addfaq, "delfaq": _delfaq, "broadcast": _broadcast,
                   "members": _members, "reply": _reply, "say": _say_cmd}.get(cmd)
        if handler:
            return await handler(chat_id, arg)
        if cmd.startswith("set") and cmd[3:] in SET_ALIASES:
            return await _set(chat_id, SET_ALIASES[cmd[3:]], arg)
    await tg.send_message(chat_id, "مش فاهم الأمر ده 🤔 اكتب /help أو اختار من القائمة.", reply_markup=tg.main_menu())



# ---------- المتدربين (كود + تمرين + أكل + كوتش) ----------
async def _code(m: dict, arg: str = "") -> None:
    chat_id = m["chat_id"]
    if not arg:
        return await tg.send_message(chat_id, "ابعت كود المتدرب اللي الكوتش أداهولك كده:\n/code 4MA-XXXX-XXXX")
    await tg.delete_message(chat_id, m.get("message_id"))  # نمسح رسالة الكود من الشات
    if not _code_limiter.allow(str(chat_id)):
        return await tg.send_message(chat_id, "محاولات كتير. استنى شوية وحاول تاني.")
    member = ms.find_by_code(arg)
    if not member:
        return await tg.send_message(chat_id, "الكود غير صحيح ❌ راجعه مع الإدارة.")
    ms.link_telegram(member["id"], chat_id)
    await tg.send_message(chat_id, f"✅ اتفعّل حسابك يا {member['name']}!\n/today تمرينك الجاي • /meals أكلك • /coach رسالة للكوتش\n\n"
                          + ms.workout_text(ms.build_view(member)), reply_markup=tg.main_menu())


def _linked(chat_id) -> dict | None:
    return ms.by_telegram(chat_id)


async def _need_code(chat_id) -> None:
    await tg.send_message(chat_id, "الأمر ده للمتدربين 🔑 ابعت كودك الأول:\n/code 4MA-XXXX-XXXX\n(الكود بيديهولك الكوتش)", reply_markup=tg.main_menu())


async def _today(m: dict, _arg: str = "") -> None:
    member = _linked(m["chat_id"])
    if not member:
        return await _need_code(m["chat_id"])
    view = ms.build_view(member)
    kb = tg.inline_keyboard([], [("✅ خلّصت التمرين", "act:done")]) if view["next_index"] is not None else None
    await tg.send_message(m["chat_id"], ms.workout_text(view), reply_markup=kb)


async def _meals(m: dict, _arg: str = "") -> None:
    member = _linked(m["chat_id"])
    if not member:
        return await _need_code(m["chat_id"])
    await tg.send_message(m["chat_id"], ms.meals_text(ms.build_view(member)))


async def _done(chat_id) -> None:
    member = _linked(chat_id)
    if not member:
        return await _need_code(chat_id)
    ok, view = ms.log_workout(member)
    if ok:
        return await tg.send_message(chat_id, f"برافو يا {member['name']}! اتسجّل تمرينك 🔥 ({view['done_count']} تمرين)\nاكتب /today تشوف الجاي.")
    await tg.send_message(chat_id, "سجّلت تمرين من وقت قريب 💪 كمّل راحتك وبعدين سجّل اللي بعده."
                          if view["next_index"] is not None else "مفيش برنامج تمرين لسه. كلّم الكوتش بـ /coach")


async def _coach(m: dict, arg: str = "") -> None:
    chat_id = m["chat_id"]
    member = _linked(chat_id)
    if not member:
        return await _need_code(chat_id)
    if len(arg) < 2:
        return await tg.send_message(chat_id, "اكتب رسالتك بعد الأمر كده:\n/coach عايز أغيّر تمرين الصدر")
    if not _coach_limiter.allow(str(chat_id)):
        return await tg.send_message(chat_id, "رسائل كتير. استنى شوية.")
    ms.add_message(member["id"], "member", arg)
    await tg.notify_owner(f"💬 رسالة من المتدرب {member['name']} (تليجرام):\n{arg[:500]}\n\nللرد: /reply {member['id']} نص الرد")
    await tg.send_message(chat_id, "وصلت رسالتك للكوتش ✅ هيرد عليك هنا في تليجرام.")


async def _members(chat_id, _arg) -> None:
    rows = ms.list_members()[:20]
    if not rows:
        return await tg.send_message(chat_id, "مفيش متدربين لسه. أضفهم من لوحة الإدارة (/admin على الموقع).")
    await tg.send_message(chat_id, "🏋️ **المتدربين**\n" + "\n".join(
        f"{r['id']}. {r['name']} — {r['workouts']} تمرين" + (f" 💬{r['unread']}" if r["unread"] else "") for r in rows)
        + "\n\nللرد: /reply رقم النص")


async def _reply(chat_id, arg) -> None:
    head, _, text = arg.partition(" ")
    member = ms.get_member(int(head)) if head.isdigit() else None
    if not member or len(text.strip()) < 1:
        return await tg.send_message(chat_id, "الصيغة: /reply رقم_المتدرب نص الرد  (الأرقام من /members)")
    ms.add_message(member["id"], "coach", text)
    if member["telegram_chat_id"]:
        await tg.send_message(member["telegram_chat_id"], f"💬 رسالة من الكوتش:\n{text.strip()[:1000]}")
        return await tg.send_message(chat_id, f"✅ اتبعتت لـ {member['name']} على تليجرام.")
    await tg.send_message(chat_id, f"✅ اتسجّل الرد. {member['name']} هيشوفه في صفحته (مش مربوط بتليجرام).")


async def _say_cmd(chat_id, arg) -> None:
    head, _, text = arg.partition(" ")
    if not head.isdigit() or not text.strip():
        return await tg.send_message(chat_id, "الصيغة: /say رقم_المحادثة نص الرد\n(الرقم بيظهر في إشعار السؤال أو في لوحة الإدارة ← المحادثات)")
    r = await inbox.send_admin_reply(int(head), text)
    if not r:
        return await tg.send_message(chat_id, "مفيش محادثة بالرقم ده.")
    await tg.send_message(chat_id, "✅ " + r["note"])


async def _admin(m: dict, arg: str, is_owner: bool) -> None:
    chat_id = m["chat_id"]
    if is_owner and not arg:
        return await tg.send_message(chat_id, OWNER_HELP)
    if not arg:
        return await tg.send_message(chat_id, "الأمر ده للإدارة. لو إنت صاحب الجيم اكتب:\n/admin كلمة_مرور_الإدارة")
    await tg.delete_message(chat_id, m.get("message_id"))  # نمسح الرسالة اللي فيها كلمة المرور
    if not _admin_limiter.allow(str(chat_id)):
        return await tg.send_message(chat_id, "محاولات كتير. استنى شوية وحاول تاني.")
    if not secrets.compare_digest(arg.encode(), config.ADMIN_PASS.encode()):
        return await tg.send_message(chat_id, "كلمة المرور غلط ❌")
    with db() as c:
        c.execute("INSERT OR IGNORE INTO bot_owners(chat_id,name) VALUES(?,?)", (str(chat_id), m["name"]))
    await apply_commands()
    await tg.send_message(chat_id, "✅ اتسجلت كمدير. هيجيلك إشعار فوري بكل عميل جديد.\n\n" + OWNER_HELP)


async def _stats(chat_id, _arg) -> None:
    with db() as c:
        one = lambda q: c.execute(q).fetchone()[0]  # noqa: E731 (استعلامات ثابتة)
        chans = {r["channel"]: r["n"] for r in c.execute("SELECT channel, COUNT(*) n FROM conversations GROUP BY channel")}
        data = dict(leads=one("SELECT COUNT(*) FROM leads"), today=one("SELECT COUNT(*) FROM leads WHERE date(created_at)=date('now')"),
                    convs=one("SELECT COUNT(*) FROM conversations"), msgs=one("SELECT COUNT(*) FROM messages"),
                    unans=one("SELECT COUNT(*) FROM messages WHERE role='assistant' AND answered=0"),
                    faq=one("SELECT COUNT(*) FROM faq"), up=one("SELECT COUNT(*) FROM messages WHERE rating=1"),
                    down=one("SELECT COUNT(*) FROM messages WHERE rating=-1"))
    by = "، ".join(f"{CHANNEL_AR.get(k, k)} {v}" for k, v in chans.items()) or "—"
    await tg.send_message(chat_id, (
        f"📊 **إحصائيات 4MA**\n👥 العملاء: {data['leads']} (النهارده {data['today']})\n"
        f"💬 المحادثات: {data['convs']} ← {by}\n✉️ الرسائل: {data['msgs']}\n"
        f"❓ أسئلة بدون إجابة: {data['unans']}\n📚 الأسئلة الشائعة: {data['faq']}\n👍 {data['up']}  👎 {data['down']}"))


async def _leads(chat_id, _arg) -> None:
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT name,phone,goal,created_at FROM leads ORDER BY id DESC LIMIT 10")]
    if not rows:
        return await tg.send_message(chat_id, "مفيش عملاء لسه.")
    await tg.send_message(chat_id, "👥 **آخر العملاء**\n" + "\n".join(
        f"• {r['name']} — {r['phone']}\n   {r['goal'] or ''} ({r['created_at'][:16]})" for r in rows))


async def _unanswered(chat_id, _arg) -> None:
    rows = inbox.unanswered()[:10]
    rows = [r for r in rows if r["question"]]
    if not rows:
        return await tg.send_message(chat_id, "مفيش أسئلة معلّقة 👌")
    await tg.send_message(chat_id, "❓ **أسئلة معرفتش أجاوبها**\n" + "\n".join(
        f"• [{r['conversation_id']}] {r['question'][:120]}" for r in rows)
        + "\n\nللرد على العميل: /say رقم_المحادثة النص\nولإضافة إجابة دايمة: /addfaq السؤال | الجواب | كلمات مفتاحية")


async def _faqs(chat_id, _arg) -> None:
    with db() as c:
        rows = [dict(r) for r in c.execute("SELECT id,question FROM faq ORDER BY id DESC LIMIT 30")]
    if not rows:
        return await tg.send_message(chat_id, "مفيش أسئلة شائعة لسه. ضيف بـ:\n/addfaq السؤال | الجواب | كلمات مفتاحية")
    await tg.send_message(chat_id, "📚 **الأسئلة الشائعة**\n" + "\n".join(f"{r['id']}. {r['question'][:70]}" for r in rows)
                          + "\n\nللحذف: /delfaq رقم")


async def _addfaq(chat_id, arg) -> None:
    parts = [p.strip() for p in arg.split("|")]
    if len(parts) < 2 or len(parts[0]) < 3 or len(parts[1]) < 2:
        return await tg.send_message(chat_id, "الصيغة:\n/addfaq السؤال | الجواب | كلمات مفتاحية (اختياري)\n"
                                              "مثال:\n/addfaq فيه ساونا؟ | أيوه عندنا ساونا للأعضاء | ساونا, بخار")
    q, a, kw = parts[0][:300], parts[1][:2000], (parts[2] if len(parts) > 2 else "")[:300]
    with db() as c:
        fid = c.execute("INSERT INTO faq(question,answer,keywords) VALUES(?,?,?)", (q, a, kw)).lastrowid
    await tg.send_message(chat_id, f"✅ اتضاف سؤال رقم {fid}. البوت هيجاوب بيه من دلوقتي.")


async def _delfaq(chat_id, arg) -> None:
    if not arg.isdigit():
        return await tg.send_message(chat_id, "الصيغة: /delfaq رقم  (الأرقام من /faqs)")
    with db() as c:
        n = c.execute("DELETE FROM faq WHERE id=?", (int(arg),)).rowcount
    await tg.send_message(chat_id, "✅ اتحذف." if n else "مفيش سؤال بالرقم ده.")


async def _set(chat_id, key: str, arg: str) -> None:
    label = SET_LABELS[key]
    if not arg:
        cur = get_settings().get(key, "") or "(فاضي)"
        return await tg.send_message(chat_id, f"{label} الحالي:\n{cur}\n\nلتغييره اكتب الأمر ومعاه القيمة الجديدة.")
    with db() as c:
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, arg[:2000]))
    await tg.send_message(chat_id, f"✅ اتحدّث {label}. البوت والموقع هيستخدموا القيمة الجديدة فوراً.")


def _recipients() -> list[str]:
    owners = tg.owner_ids()
    with db() as c:
        ids = [r["external_id"] for r in c.execute(
            "SELECT DISTINCT external_id FROM conversations WHERE channel='telegram' AND external_id IS NOT NULL")]
    return [i for i in ids if i not in owners]


async def _broadcast(chat_id, arg) -> None:
    if len(arg) < 3:
        return await tg.send_message(chat_id, "الصيغة: /broadcast نص الرسالة\nهتشوف معاينة وتأكد قبل ما تتبعت.")
    n = len(_recipients())
    if not n:
        return await tg.send_message(chat_id, "مفيش حد كلّم البوت لسه عشان يستقبل رسالة.")
    _pending_broadcast[str(chat_id)] = (arg[:3500], time.time())
    kb = tg.inline_keyboard([], [(f"✅ ابعت لـ {n} شخص", "bc:yes"), ("❌ إلغاء", "bc:no")])
    await tg.send_message(chat_id, f"📣 معاينة الرسالة:\n\n{arg[:3500]}", reply_markup=kb)


async def _broadcast_confirm(m: dict, choice: str) -> None:
    chat_id = m["chat_id"]
    if str(chat_id) not in tg.owner_ids():
        return
    await tg.clear_buttons(chat_id, m.get("message_id"))
    item = _pending_broadcast.pop(str(chat_id), None)
    if choice != "yes":
        return await tg.send_message(chat_id, "اتلغى ✅")
    if not item or time.time() - item[1] > 600:
        return await tg.send_message(chat_id, "انتهت صلاحية الرسالة. ابعتها تاني بـ /broadcast")
    sent = failed = 0
    for rid in _recipients():
        if await tg.send_message(rid, item[0]):
            sent += 1
        else:
            failed += 1
        await asyncio.sleep(0.06)  # أقل من حد تليجرام (30 رسالة/ثانية)
    await tg.send_message(chat_id, f"📣 تم الإرسال: {sent} نجح" + (f"، {failed} فشل (غالباً حظروا البوت)" if failed else ""))


# ---------- التشغيل ----------
async def apply_commands() -> None:
    """قائمة / داخل تليجرام: أوامر للجميع + أوامر إضافية لشات كل مدير."""
    pub = [{"command": c, "description": d} for c, d in PUBLIC_COMMANDS]
    await tg.call("setMyCommands", commands=pub)
    for oid in tg.owner_ids():
        try:
            await tg.call("setMyCommands", commands=pub + [{"command": c, "description": d} for c, d in OWNER_COMMANDS],
                          scope={"type": "chat", "chat_id": int(oid)})
        except ValueError:
            continue


def resolve_mode() -> str:
    if not config.TELEGRAM_BOT_TOKEN or config.TELEGRAM_MODE == "off":
        return "off"
    mode = config.TELEGRAM_MODE if config.TELEGRAM_MODE in ("polling", "webhook") else "auto"
    if mode == "auto":
        mode = "webhook" if config.PUBLIC_URL else "polling"
    if mode == "webhook" and not config.PUBLIC_URL:
        _say("⚠️ TELEGRAM_MODE=webhook محتاج PUBLIC_URL (رابط HTTPS). هشغّل البوت بوضع polling مؤقتاً.")
        mode = "polling"
    return mode


async def _connect() -> dict | None:
    """يتأكد إن التوكن شغال. يعيد المحاولة لو مفيش إنترنت، ويتوقف لو التوكن غلط."""
    delay = 2
    while True:
        d = await tg._post("getMe", {}, timeout=15)
        if d.get("ok"):
            return d["result"]
        if d.get("error_code") == 401:
            STATUS.update(running=False, error="TELEGRAM_BOT_TOKEN غلط")
            _say("❌ توكن تليجرام غلط. انسخه من @BotFather ثاني وحطه في TELEGRAM_BOT_TOKEN داخل backend/.env")
            return None
        STATUS["error"] = str(d.get("description"))
        _say(f"⚠️ مش قادر أوصل لتليجرام ({d.get('description')}). هحاول تاني بعد {delay} ثانية…")
        await asyncio.sleep(delay)
        delay = min(delay * 2, 60)


def _link_site(username: str) -> None:
    """لو خانة «تليجرام» في بيانات الجيم فاضية، نكتب يوزر البوت فيها فيظهر زر تليجرام في الموقع تلقائياً."""
    if username and not get_settings()["telegram"].strip():
        with db() as c:
            c.execute("INSERT INTO settings(key,value) VALUES('telegram',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      (username,))


async def poll_forever() -> None:
    me = await _connect()
    if not me:
        return
    STATUS.update(username=me.get("username", ""), running=True, error="")
    _link_site(STATUS["username"])
    await tg.call("deleteWebhook", drop_pending_updates=False)  # لازم يتشال عشان getUpdates يشتغل
    await apply_commands()
    _say(f"🤖 بوت تليجرام شغّال: @{STATUS['username']}  ←  https://t.me/{STATUS['username']}")
    offset, delay = None, 1
    while True:
        params = {"timeout": 50, "allowed_updates": ["message", "callback_query"]}
        if offset is not None:
            params["offset"] = offset
        d = await tg._post("getUpdates", params, timeout=65)
        if not d.get("ok"):
            code = d.get("error_code")
            if code == 401:
                STATUS.update(running=False, error="TELEGRAM_BOT_TOKEN غلط")
                _say("❌ توكن تليجرام اتغيّر أو اتلغى. البوت وقف.")
                return
            if code == 409:
                _say("⚠️ فيه نسخة تانية من البوت شغالة بنفس التوكن (أو webhook مفعّل). اقفل النسخة التانية.")
                await tg.call("deleteWebhook")
                await asyncio.sleep(5)
                continue
            STATUS["error"] = str(d.get("description"))
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)
            continue
        delay, STATUS["error"] = 1, ""
        for u in d.get("result") or []:
            offset = u["update_id"] + 1
            _spawn(handle_update(u))


async def setup_webhook() -> None:
    me = await _connect()
    if not me:
        return
    STATUS.update(username=me.get("username", ""), running=True, error="")
    _link_site(STATUS["username"])
    url = f"{config.PUBLIC_URL}/api/telegram/webhook/{config.TELEGRAM_WEBHOOK_SECRET}"
    ok = await tg.call("setWebhook", url=url, allowed_updates=["message", "callback_query"])
    await apply_commands()
    if ok:
        _say(f"🤖 بوت تليجرام شغّال (webhook): @{STATUS['username']}  ←  https://t.me/{STATUS['username']}")
    else:
        STATUS["error"] = "فشل setWebhook"
        _say("❌ فشل تسجيل الـ webhook. تأكد إن PUBLIC_URL رابط HTTPS عام صحيح.")


def start() -> "asyncio.Task | None":
    """يُستدعى عند تشغيل الخادم. يرجع المهمة الخلفية (أو None لو البوت متوقف)."""
    STATUS["mode"] = resolve_mode()
    if STATUS["mode"] == "polling":
        return asyncio.ensure_future(poll_forever())
    if STATUS["mode"] == "webhook":
        return asyncio.ensure_future(setup_webhook())
    if not config.TELEGRAM_BOT_TOKEN:
        _say("ℹ️ بوت تليجرام متوقف: ضيف TELEGRAM_BOT_TOKEN في backend/.env لتشغيله.")
    return None
