import re
import sys

from tools.report_check import FORBIDDEN

RISK_MAX = 220
OPTIONS_MAX = 160
FALLBACK_OPTIONS = "держать, наблюдать, сократить долю. Решение за вами."

_LATIN = re.compile(r"[A-Za-z]+")
_CYRILLIC = re.compile(r"[а-яё]", re.IGNORECASE)
_IMPERATIVES = re.compile(
    r"\b(?:купите|докупите|покупайте|продайте|продавайте|распродайте|закрывайте"
    r"|немедленно|срочно|незамедлительно)\b")
_NUMBER_WORDS = re.compile(
    r"\b(?:два|две|двух|три|трёх|трех|четыре|четырёх|четырех|пять|пяти|шесть|шести"
    r"|семь|семи|восемь|восьми|девять|девяти|десять|десяти|двадцать|тридцать|сорок"
    r"|пятьдесят|сто|полтора)\b"
    r"|\b(?:тысяч|миллион|миллиард|процент)\w*"
    r"|\b(?:один|одна|одно|одну)\s+процент\w*"
    r"|[²³¹¼½¾\u2150-\u218f\u2460-\u24ff]",
    re.IGNORECASE)
_RISK_LABEL = re.compile(r"^\s*риск\s*:\s*", re.IGNORECASE)
_OPTIONS_LABEL = re.compile(r"^\s*варианты\s*:\s*", re.IGNORECASE)


def _strip_tickers(text: str, tickers) -> str:
    for t in sorted(tickers, key=len, reverse=True):
        text = re.sub(rf"(?<![A-Za-z]){re.escape(t)}(?![A-Za-z])", " ", text)
    return text


def check_text(text, tickers, limit: int) -> list[str]:
    """Problems with one explanation text. An empty list means it can go in the report."""
    if not isinstance(text, str) or not text.strip():
        return ["empty text"]
    flat = " ".join(text.split())
    problems = []
    if len(flat) > limit:
        problems.append(f"too long: {len(flat)} characters, limit {limit}")
    if re.search(r"\d", flat):
        problems.append("digits are not allowed")
    if "[" in flat or "]" in flat or "http" in flat.lower():
        problems.append("source markers and links are not allowed")
    low = flat.lower()
    for phrase in FORBIDDEN:
        if phrase in low:
            problems.append(f"forbidden phrase: {phrase}")
    for m in _IMPERATIVES.finditer(low):
        problems.append(f"advice to act now: {m.group(0)}")
    for m in _NUMBER_WORDS.finditer(low):
        problems.append(f"number words are not allowed: {m.group(0)}")
    if not _CYRILLIC.search(flat):
        problems.append("no Russian text")
    for word in _LATIN.findall(_strip_tickers(flat, tickers)):
        problems.append(f"English word: {word}")
    return problems


def _clean(text, label: re.Pattern):
    return label.sub("", text, count=1) if isinstance(text, str) else text


def explanation_map(raw, tickers) -> dict:
    """(ticker, item id) -> (risk, options), only for texts that pass the check."""
    out: dict = {}
    if not isinstance(raw, dict):
        return out
    for ticker, block in raw.items():
        items = block.get("items") if isinstance(block, dict) else None
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            key = it.get("id")
            if not isinstance(key, str) or not key:
                continue
            risk = _clean(it.get("risk_ru"), _RISK_LABEL)
            options = _clean(it.get("options_ru"), _OPTIONS_LABEL)
            problems = check_text(risk, tickers, RISK_MAX) + check_text(options, tickers, OPTIONS_MAX)
            if problems:
                print(f"explain: {ticker} {key}: rejected: {problems}", file=sys.stderr)
                continue
            out.setdefault((ticker, key), (" ".join(risk.split()), " ".join(options.split())))
    return out


def explain_lines(emap: dict, ticker: str, item_id) -> list[str]:
    """The lines under one urgent item: risk and options, or only the safe options line."""
    hit = emap.get((ticker, item_id)) if item_id else None
    if hit:
        return [f"    Риск: {hit[0]}", f"    Варианты: {hit[1]}"]
    return [f"    Варианты: {FALLBACK_OPTIONS}"]
