from dataclasses import dataclass

import requests

API = "https://api.telegram.org/bot{token}/sendMessage"
MAX_LEN = 4096


@dataclass
class SendResult:
    ok: bool
    error: str | None


def _clean(msg: str, token: str) -> str:
    return msg.replace(token, "<token>")


def send_message(token, chat_id, text, timeout=20, _post=requests.post) -> SendResult:
    """Send one Telegram message. Never raises. The token never appears in the error."""
    if len(text) > MAX_LEN:
        return SendResult(False, f"text is {len(text)} characters, Telegram allows {MAX_LEN}")
    try:
        resp = _post(API.format(token=token), json={"chat_id": chat_id, "text": text}, timeout=timeout)
    except Exception as exc:
        return SendResult(False, _clean(str(exc) or type(exc).__name__, token))
    try:
        body = resp.json()
    except Exception:
        return SendResult(False, f"HTTP {resp.status_code}, invalid JSON")
    if resp.status_code == 200 and isinstance(body, dict) and body.get("ok") is True:
        return SendResult(True, None)
    desc = body.get("description", "unknown error") if isinstance(body, dict) else "unknown error"
    return SendResult(False, _clean(f"HTTP {resp.status_code}: {desc}", token))
