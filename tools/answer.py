import re

from tools.report_check import DISCLAIMER, check_report
from tools.telegram import MAX_LEN, send_message

_LINK_LOOSE = re.compile(r"^\s*\[\d+\]:\s*https?://")
_LINK_CLEAN = re.compile(r"^\s*\[\d+\]:\s*https?://\S+\s*$")

FALLBACK = "Не могу ответить на это с источником.\n" + DISCLAIMER


def check_answer(text: str) -> list[str]:
    """Same check as a report, plus the Telegram length limit."""
    problems = check_report(text)
    if "\u2014" in text:
        problems.append("em dash in text")
    for ln in text.splitlines():
        if _LINK_LOOSE.match(ln) and not _LINK_CLEAN.match(ln):
            problems.append(f"text after the source link: {ln.strip()}")
    if len(text) > MAX_LEN:
        problems.append(f"too long: {len(text)} characters, Telegram allows {MAX_LEN}")
    return problems


def send_answer(text: str, attempt: int, token, chat_id, send=send_message) -> dict:
    """Send the answer only if it passes the check. On a second failure send the fixed fallback."""
    problems = check_answer(text)
    if token and token in text:
        problems.append("text contains the bot token")
    if not problems:
        res = send(token, chat_id, text)
        return {"ok": res.ok, "sent": res.ok, "fallback_sent": False, "problems": [], "error": res.error}
    if attempt >= 2:
        res = send(token, chat_id, FALLBACK)
        return {"ok": False, "sent": False, "fallback_sent": res.ok, "problems": problems, "error": res.error}
    return {"ok": False, "sent": False, "fallback_sent": False, "problems": problems, "error": None}
