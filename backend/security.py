"""توكنات الإدارة الموقّعة، وتحديد معدل الطلبات."""
import base64
import hashlib
import hmac
import time
from collections import defaultdict, deque

import config


def _sign(payload: str) -> str:
    return hmac.new(config.TOKEN_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()


ROLES = ("owner", "coach")


def make_token(username: str, role: str = "owner") -> str:
    exp = int(time.time()) + config.TOKEN_TTL
    payload = f"{username}:{role}:{exp}"
    return base64.urlsafe_b64encode(payload.encode()).decode() + "." + _sign(payload)


def token_role(token: str) -> str | None:
    """يرجع الدور (owner = صاحب الجيم | coach = الكوتش) لو التوقيع سليم وغير منتهي، وإلا None."""
    try:
        b64, sig = token.split(".", 1)
        payload = base64.urlsafe_b64decode(b64.encode()).decode()
        user, role, exp = payload.rsplit(":", 2)
        if not (hmac.compare_digest(sig, _sign(payload)) and int(exp) > time.time()):
            return None
        if role == "owner" and user == config.ADMIN_USER:
            return "owner"
        if role == "coach" and config.COACH_PASS and user == config.COACH_USER:
            return "coach"
    except Exception:
        pass
    return None


def verify_token(token: str) -> bool:
    return token_role(token) == "owner"


def role_from_header(auth: str | None) -> str | None:
    return token_role(auth[7:]) if auth and auth.startswith("Bearer ") else None


class RateLimiter:
    """حد بسيط داخل الذاكرة: max_calls خلال window ثانية لكل مفتاح (IP)."""

    def __init__(self, max_calls: int, window: int):
        self.max, self.window = max_calls, window
        self.hits: dict[str, deque] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.time()
        q = self.hits[key]
        while q and q[0] <= now - self.window:
            q.popleft()
        if len(q) >= self.max:
            return False
        q.append(now)
        if len(self.hits) > 5000:  # تنظيف دوري
            for k in [k for k, v in self.hits.items() if not v or v[-1] <= now - self.window]:
                self.hits.pop(k, None)
        return True


# ---------- جلسات المتدربين ----------
MEMBER_TTL = 30 * 24 * 3600


def code_version(code: str) -> str:
    """بصمة قصيرة للكود: لو الإدارة غيّرت الكود، الجلسات القديمة تبطل تلقائياً."""
    return hashlib.sha256(("v|" + code).encode()).hexdigest()[:10]


def make_member_token(member_id: int, code: str) -> str:
    payload = f"{member_id}:{code_version(code)}:{int(time.time()) + MEMBER_TTL}"
    return base64.urlsafe_b64encode(payload.encode()).decode() + "." + _sign("member|" + payload)


def read_member_token(token: str):
    """يرجع (member_id, ver) لو التوقيع سليم وغير منتهي، وإلا None. (المطابقة مع قاعدة البيانات في الـ API)"""
    try:
        b64, sig = token.split(".", 1)
        payload = base64.urlsafe_b64decode(b64.encode()).decode()
        mid, ver, exp = payload.split(":")
        if hmac.compare_digest(sig, _sign("member|" + payload)) and int(exp) > time.time():
            return int(mid), ver
    except Exception:
        pass
    return None


# ---------- جلسة الزائر (مدة محدودة) ----------
def make_guest_token(ttl: int) -> tuple[str, int]:
    """توكن زائر موقّع بصلاحية ttl ثانية. يرجع (التوكن، وقت الانتهاء بالثواني)."""
    import secrets
    exp = int(time.time()) + ttl
    payload = f"g:{secrets.token_hex(6)}:{exp}"
    return base64.urlsafe_b64encode(payload.encode()).decode() + "." + _sign("guest|" + payload), exp


def read_guest_token(token: str):
    """يرجع وقت الانتهاء (epoch) لو التوقيع سليم، وإلا None. الانتهاء نفسه يفحصه المستدعي لتمييز «منتهي» عن «غير صالح»."""
    try:
        b64, sig = token.split(".", 1)
        payload = base64.urlsafe_b64decode(b64.encode()).decode()
        tag, _nonce, exp = payload.split(":")
        if tag == "g" and hmac.compare_digest(sig, _sign("guest|" + payload)):
            return int(exp)
    except Exception:
        pass
    return None
