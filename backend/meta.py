"""ربط Meta (WhatsApp Cloud API): التحقق من التوقيع واستقبال الرسائل والرد."""
import hashlib
import hmac
import logging
import re

import httpx

import config

log = logging.getLogger("4ma.meta")


def _wa_format(text: str) -> str:
    """**غامق** (صيغة الموقع) ← *غامق* (صيغة واتساب)."""
    return re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)


def _plain(text: str) -> str:
    """ماسنجر/إنستجرام لا يدعمان التنسيق: نشيل علامات **."""
    return text.replace("**", "")


def valid_signature(body: bytes, header: str | None) -> bool:
    """يتحقق من X-Hub-Signature-256. يرفض الطلب إذا لم يُضبط META_APP_SECRET."""
    if not config.META_APP_SECRET or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(config.META_APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[7:])


def extract_text_messages(payload: dict) -> list[dict]:
    """يستخرج الرسائل النصية: [{from, text, phone_number_id}]"""
    out = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            pid = value.get("metadata", {}).get("phone_number_id")
            for m in value.get("messages", []):
                if m.get("type") == "text" and m.get("from"):
                    out.append({"from": m["from"], "text": m["text"].get("body", ""), "phone_number_id": pid, "id": m.get("id")})
    return out


async def send_whatsapp_text(phone_number_id: str, to: str, text: str) -> bool:
    if not config.META_ACCESS_TOKEN or not phone_number_id:
        log.warning("META_ACCESS_TOKEN أو phone_number_id غير متوفر؛ لم يتم إرسال الرد.")
        return False
    url = f"https://graph.facebook.com/{config.META_GRAPH_VERSION}/{phone_number_id}/messages"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(
                url,
                headers={"Authorization": f"Bearer {config.META_ACCESS_TOKEN}"},
                json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": _wa_format(text)[:4000]}},
            )
        if r.status_code >= 400:
            log.error("Graph API error %s: %s", r.status_code, r.text[:300])
            return False
        return True
    except httpx.HTTPError as e:
        log.error("Graph API request failed: %s", e)
        return False


def extract_messaging_events(payload: dict) -> list[dict]:
    """رسائل ماسنجر (object=page) وإنستجرام (object=instagram): [{channel, from, text}]"""
    channel = {"page": "facebook", "instagram": "instagram"}.get(payload.get("object", ""))
    if not channel:
        return []
    out = []
    for entry in payload.get("entry", []):
        for ev in entry.get("messaging", []):
            msg = ev.get("message") or {}
            if msg.get("is_echo") or not msg.get("text"):
                continue
            sender = (ev.get("sender") or {}).get("id")
            if sender:
                out.append({"channel": channel, "from": sender, "text": msg["text"], "id": msg.get("mid")})
    return out


async def send_page_text(recipient_id: str, text: str) -> bool:
    """الرد على ماسنجر/إنستجرام عبر Page Access Token."""
    if not config.META_PAGE_ACCESS_TOKEN:
        log.warning("META_PAGE_ACCESS_TOKEN غير مضبوط؛ لم يتم إرسال الرد.")
        return False
    url = f"https://graph.facebook.com/{config.META_GRAPH_VERSION}/me/messages"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(url, headers={"Authorization": f"Bearer {config.META_PAGE_ACCESS_TOKEN}"},
                                  json={"recipient": {"id": recipient_id}, "messaging_type": "RESPONSE",
                                        "message": {"text": _plain(text)[:1900]}})
        if r.status_code >= 400:
            log.error("Graph API error %s: %s", r.status_code, r.text[:300])
            return False
        return True
    except httpx.HTTPError as e:
        log.error("Graph API request failed: %s", e)
        return False
