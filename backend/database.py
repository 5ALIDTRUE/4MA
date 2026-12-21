"""طبقة قاعدة البيانات (SQLite)."""
import sqlite3
from contextlib import contextmanager

from config import DB_PATH

DEFAULT_SETTINGS = {
    "gym_name": "4MA GYM & CAFFE",
    "location": "الواسطى، بني سويف، مصر",
    "instagram": "https://www.instagram.com/gym_4ma/",
    "hours": "مفتوح 24 ساعة. لمعرفة تفاصيل يوم الجمعة تواصل مع الإدارة.",
    "prices": "لم تُضف الأسعار بعد. يُرجى التواصل مع الإدارة لمعرفة أحدث الأسعار.",
    "offers": "لا توجد عروض مسجلة حالياً.",
    "phone": "",
    "whatsapp": "201010696916",
    "facebook": "https://www.facebook.com/profile.php?id=61577718734188",
    "map_url": "",
    "telegram": "",
    "payment_info": "",
    "instapay": "",
}
PUBLIC_KEYS = ("gym_name", "location", "instagram", "hours", "phone", "whatsapp", "facebook", "map_url", "telegram")


@contextmanager
def db():
    """اتصال يُغلق دائماً ويُحفظ (commit) عند النجاح."""
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def init_db() -> None:
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS conversations(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT DEFAULT '',
                channel TEXT DEFAULT 'website',
                external_id TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS messages(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS deleted_chats(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel TEXT, messages INTEGER, user_messages INTEGER,
                deleted_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS feedback(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT, name TEXT DEFAULT '', channel TEXT, content TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS leads(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                goal TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS join_codes(
                code TEXT PRIMARY KEY,
                conversation_id INTEGER,
                channel TEXT DEFAULT '',
                plan TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS faq(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                keywords TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS bot_owners(
                chat_id TEXT PRIMARY KEY,
                name TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS members(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                phone TEXT DEFAULT '',
                system TEXT DEFAULT 'ppl',
                days INTEGER DEFAULT 6,
                goal TEXT DEFAULT 'fit',
                notes TEXT DEFAULT '',
                plan_text TEXT DEFAULT '',
                meal_text TEXT DEFAULT '',
                active INTEGER DEFAULT 1,
                telegram_chat_id TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS coach_messages(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                member_id INTEGER NOT NULL,
                sender TEXT NOT NULL,
                content TEXT NOT NULL,
                seen INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS attendance(
                id INTEGER PRIMARY KEY AUTOINCREMENT, member_id INTEGER NOT NULL,
                weight REAL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS records(
                id INTEGER PRIMARY KEY AUTOINCREMENT, member_id INTEGER NOT NULL,
                lift TEXT NOT NULL, kg REAL NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS workout_logs(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                member_id INTEGER NOT NULL,
                day_title TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS info_cards(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL DEFAULT 'general',
                title TEXT NOT NULL,
                price TEXT DEFAULT '',
                content TEXT DEFAULT '',
                audience TEXT DEFAULT 'public',
                visible INTEGER DEFAULT 1,
                position INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE INDEX IF NOT EXISTS idx_cards_pos ON info_cards(category, position, id);
            CREATE INDEX IF NOT EXISTS idx_coach_msgs ON coach_messages(member_id, id);
            CREATE INDEX IF NOT EXISTS idx_workout_logs ON workout_logs(member_id, id);
            CREATE INDEX IF NOT EXISTS idx_members_tg ON members(telegram_chat_id);
            CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, id);
            CREATE INDEX IF NOT EXISTS idx_conv_ext ON conversations(channel, external_id);
            """
        )
        # قواعد بيانات قديمة: أضف العمود الجديد إن لزم
        cols = {r["name"] for r in c.execute("PRAGMA table_info(conversations)")}
        if "external_id" not in cols:
            c.execute("ALTER TABLE conversations ADD COLUMN external_id TEXT")
        memcols = {r["name"] for r in c.execute("PRAGMA table_info(members)")}
        if "sub_plan" not in memcols:  # اشتراك المتدرب (بيراه صاحب الجيم والمتدرب)
            c.execute("ALTER TABLE members ADD COLUMN sub_plan TEXT DEFAULT ''")
        if "sub_end" not in memcols:
            c.execute("ALTER TABLE members ADD COLUMN sub_end TEXT DEFAULT ''")
        if "sessions_total" not in memcols:  # باقة الحصص: عددها وتاريخ بدايتها (0 = بدون باقة)
            c.execute("ALTER TABLE members ADD COLUMN sessions_total INTEGER DEFAULT 0")
        if "sessions_start" not in memcols:
            c.execute("ALTER TABLE members ADD COLUMN sessions_start TEXT DEFAULT ''")
        jcols = {r["name"] for r in c.execute("PRAGMA table_info(join_codes)")}
        if "plan" not in jcols:
            c.execute("ALTER TABLE join_codes ADD COLUMN plan TEXT DEFAULT ''")
        mcols = {r["name"] for r in c.execute("PRAGMA table_info(messages)")}
        if "answered" not in mcols:
            c.execute("ALTER TABLE messages ADD COLUMN answered INTEGER DEFAULT 1")
        if "rating" not in mcols:
            c.execute("ALTER TABLE messages ADD COLUMN rating INTEGER DEFAULT 0")
        if "handled" not in mcols:  # سؤال بدون إجابة الإدارة تعاملت معه (رد/FAQ/تجاهل)
            c.execute("ALTER TABLE messages ADD COLUMN handled INTEGER DEFAULT 0")
        ccols = {r["name"] for r in c.execute("PRAGMA table_info(conversations)")}
        if "token" not in ccols:  # سر محادثة الموقع (يمنع حد يقرا/يكتب في محادثة غيره)
            c.execute("ALTER TABLE conversations ADD COLUMN token TEXT")
        if "human_until" not in ccols:  # لحد امتى المساعد ساكت لأن الإدارة بتتكلم بنفسها
            c.execute("ALTER TABLE conversations ADD COLUMN human_until TEXT")
        if "reply_ctx" not in ccols:  # بيانات الرد (phone_number_id لواتساب)
            c.execute("ALTER TABLE conversations ADD COLUMN reply_ctx TEXT")
        if "admin_seen_id" not in ccols:  # آخر رسالة شافها صاحب الجيم (لحساب غير المقروء)
            c.execute("ALTER TABLE conversations ADD COLUMN admin_seen_id INTEGER DEFAULT 0")
            c.execute("UPDATE conversations SET admin_seen_id=COALESCE((SELECT MAX(id) FROM messages WHERE conversation_id=conversations.id),0)")
        for t in ("leads", "conversations", "feedback"):  # «تم الإنجاز»
            if "done_at" not in {r["name"] for r in c.execute(f"PRAGMA table_info({t})")}:
                c.execute(f"ALTER TABLE {t} ADD COLUMN done_at TEXT")
        c.execute("""CREATE TABLE IF NOT EXISTS payments(
            id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER, channel TEXT, plan TEXT DEFAULT '',
            image TEXT, status TEXT DEFAULT 'pending', code TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
        if "token" not in {r["name"] for r in c.execute("PRAGMA table_info(payments)")}:  # عشان «ملفي» يعرض الكود
            c.execute("ALTER TABLE payments ADD COLUMN token TEXT")
            c.execute("UPDATE payments SET token=(SELECT token FROM conversations WHERE id=payments.conversation_id)")
        if "pay_plan" not in {r["name"] for r in c.execute("PRAGMA table_info(conversations)")}:
            c.execute("ALTER TABLE conversations ADD COLUMN pay_plan TEXT DEFAULT ''")
        for k, v in DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        # تحديث القيم القديمة: واتساب وفيسبوك وإنستجرام لو فاضيين
        c.execute("UPDATE settings SET value=? WHERE key='whatsapp' AND TRIM(value)=''", (DEFAULT_SETTINGS["whatsapp"],))
        c.execute("UPDATE settings SET value=? WHERE key='facebook' AND TRIM(value)=''", (DEFAULT_SETTINGS["facebook"],))
        c.execute("UPDATE settings SET value=? WHERE key='instagram' AND TRIM(value)=''", (DEFAULT_SETTINGS["instagram"],))
    # أول تشغيل بعد التحديث: حمّل أسعار وأسئلة 4MA الرسمية مرة واحدة فقط (بعدها تعديلاتك من اللوحة لا تُمسح)
    con = sqlite3.connect(DB_PATH, timeout=10)
    try:
        if not con.execute("SELECT 1 FROM settings WHERE key='prices_seed_v1'").fetchone():
            import seed_prices
            seed_prices.apply(con)
    finally:
        con.close()


def get_settings() -> dict:
    with db() as c:
        s = {r["key"]: r["value"] for r in c.execute("SELECT key,value FROM settings")}
    return {**DEFAULT_SETTINGS, **s}
