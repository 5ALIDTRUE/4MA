"""إعدادات التطبيق من متغيرات البيئة (.env)."""
import hashlib
import os
import secrets
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ROOT = BASE_DIR.parent
FRONTEND = ROOT / "frontend"
load_dotenv(BASE_DIR / ".env")

APP_NAME = os.getenv("APP_NAME", "4MA GYM & CAFFE")
DB_PATH = BASE_DIR / os.getenv("DATABASE_PATH", "4ma.db")
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

ADMIN_USER = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASS = os.getenv("ADMIN_PASSWORD", "")
# حساب الكوتش (اختياري): بيضيف التمرين والأكل ويرد على المتدربين فقط، ومعندوش صلاحية على الأسعار والإعدادات والأكواد
COACH_USER = os.getenv("COACH_USERNAME", "coach").strip() or "coach"
COACH_PASS = os.getenv("COACH_PASSWORD", "")
TOKEN_SECRET = os.getenv("ADMIN_TOKEN_SECRET", "")
TOKEN_TTL = int(os.getenv("ADMIN_TOKEN_TTL_HOURS", "12")) * 3600
# وضع الزائر: يشوف التمارين والخدمات GUEST_MINUTES دقيقة، وبعدها لازم تسجيل دخول. GUEST_MAX_PER_IP = أقصى جلسات زائر للـ IP في اليوم
GUEST_MINUTES = max(1, int(os.getenv("GUEST_MINUTES", "10")))
GUEST_MAX_PER_IP = max(1, int(os.getenv("GUEST_MAX_PER_IP", "5")))

GEMINI_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

META_VERIFY_TOKEN = os.getenv("META_VERIFY_TOKEN", "")
META_APP_SECRET = os.getenv("META_APP_SECRET", "").strip()
META_ACCESS_TOKEN = os.getenv("META_ACCESS_TOKEN", "").strip()
META_GRAPH_VERSION = os.getenv("META_GRAPH_VERSION", "v22.0")
META_PAGE_ACCESS_TOKEN = os.getenv("META_PAGE_ACCESS_TOKEN", "").strip()  # ماسنجر + إنستجرام
META_PHONE_NUMBER_ID = os.getenv("META_PHONE_NUMBER_ID", "").strip()  # (اختياري) رقم واتساب للرد من اللوحة لو مفيش رسالة محفوظة
HUMAN_PAUSE_MINUTES = int(os.getenv("HUMAN_PAUSE_MINUTES", "60"))  # المساعد يسكت كام دقيقة بعد ما الإدارة تردّ

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
TELEGRAM_OWNER_CHAT_ID = os.getenv("TELEGRAM_OWNER_CHAT_ID", "").strip()  # يصلك إشعار بكل عميل جديد (يقبل أكثر من رقم بفاصلة)
# auto = polling على جهازك بدون دومين، أو webhook تلقائي لو PUBLIC_URL مضبوط | polling | webhook | off
TELEGRAM_MODE = os.getenv("TELEGRAM_MODE", "auto").strip().lower()
PUBLIC_URL = os.getenv("PUBLIC_URL", "").strip().rstrip("/")  # رابط HTTPS العام (للـ webhook فقط)
if not TELEGRAM_WEBHOOK_SECRET and TELEGRAM_BOT_TOKEN:  # سر مشتق تلقائياً، مش لازم تكتبه
    TELEGRAM_WEBHOOK_SECRET = hashlib.sha256(("4ma|" + TELEGRAM_BOT_TOKEN).encode()).hexdigest()[:40]

ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]

_PLACEHOLDERS = {"", "CHANGE_ME", "CHANGE_THIS_TO_A_LONG_RANDOM_PASSWORD", "CHANGE_THIS_SECRET_TOO"}


def check_secrets() -> None:
    """يمنع التشغيل بكلمات مرور افتراضية؛ ويولّد سرّاً مؤقتاً للتوكن إن لم يُضبط."""
    global TOKEN_SECRET
    if ADMIN_PASS in _PLACEHOLDERS or len(ADMIN_PASS) < 8:
        sys.exit("خطأ: اضبط ADMIN_PASSWORD في ملف .env (8 أحرف على الأقل) قبل التشغيل.")
    if COACH_PASS and (COACH_PASS in _PLACEHOLDERS or len(COACH_PASS) < 8):
        sys.exit("خطأ: COACH_PASSWORD لازم يكون 8 أحرف على الأقل (أو سيبه فاضي لو مش عايز حساب كوتش).")
    if COACH_PASS and COACH_USER == ADMIN_USER:
        sys.exit("خطأ: COACH_USERNAME لازم يختلف عن ADMIN_USERNAME.")
    if TOKEN_SECRET in _PLACEHOLDERS:
        TOKEN_SECRET = secrets.token_urlsafe(48)
        print("تنبيه: ADMIN_TOKEN_SECRET غير مضبوط؛ تم توليد سر مؤقت (سيُطلب تسجيل الدخول بعد كل إعادة تشغيل).")
