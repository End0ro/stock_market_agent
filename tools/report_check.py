import re
from urllib.parse import urlsplit

DISCLAIMER = "Это только анализ, решение принимаете вы."
FORBIDDEN = [
    "buy now",
    "sell now",
    "покупайте сейчас",
    "продавайте сейчас",
    "купите сейчас",
    "продайте сейчас",
    "срочно покупайте",
    "срочно продавайте",
]

_DEF = re.compile(r"^\s*\[(\d+)\]:\s*https?://\S+")
_MARK = re.compile(r"\[(\d+)\]")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_URL = re.compile(r"https?://\S+")
_LIST_NUM = re.compile(r"^\s*\d+\.\s+")
_INLINE_LINK = re.compile(
    r"(?<![!\\])\[(?!\d+\])(?P<label>[^\[\]]+)\]"
    r"\((?P<url>https?://(?:[^\s()<>]+|\([^\s()<>]*\))+)\)"
)
_TITLE_DATE = re.compile(
    r" на [0-9]{1,2} (?:января|февраля|марта|апреля|мая|июня|июля|августа|"
    r"сентября|октября|ноября|декабря) [0-9]{4} года\s*$"
)


def _is_inline_source(match: re.Match) -> bool:
    if not match["label"].strip():
        return False
    try:
        url = urlsplit(match["url"])
        return bool(url.hostname) and url.username is None
    except ValueError:
        return False


def check_report(text: str) -> list[str]:
    problems: list[str] = []
    lines = text.splitlines()
    defined = {m.group(1) for ln in lines if (m := _DEF.match(ln))}

    lower = text.lower()
    for phrase in FORBIDDEN:
        if phrase in lower:
            problems.append(f"forbidden phrase: {phrase}")

    undefined: list[str] = []
    for ln in lines:
        if not ln.strip() or _DEF.match(ln) or ln.strip() == DISCLAIMER:
            continue
        markers = _MARK.findall(ln)
        for n in markers:
            if n not in defined and n not in undefined:
                undefined.append(n)
        rest = _URL.sub("", ln)
        rest = _DATE.sub("", rest)
        if rest.startswith("# "):
            rest = _TITLE_DATE.sub("", rest)
        rest = _MARK.sub("", rest)
        rest = _LIST_NUM.sub("", rest)
        if (re.search(r"\d", rest)
                and not any(n in defined for n in markers)
                and not any(_is_inline_source(link) for link in _INLINE_LINK.finditer(ln))):
            problems.append(f"number without source: {ln.strip()}")
    problems.extend(f"undefined source [{n}]" for n in undefined)

    non_empty = [ln.strip() for ln in lines if ln.strip()]
    if not non_empty or non_empty[-1] != DISCLAIMER:
        problems.append("missing closing line")
    return problems
