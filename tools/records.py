# tools/records.py
import json
import os
import re
from datetime import date, timedelta

from tools.alerts import alert_level

VERSION = 1
VERDICTS = ("keep", "watch", "review")
SLOTS = ("morning", "evening", "closed")
REASON_MAX = 300
_DATE_FILE = re.compile(r"(\d{4}-\d{2}-\d{2})\.json")
_RECORD_FILE = re.compile(r"(\d{4}-\d{2}-\d{2})(?:-(evening|closed))?\.json")
_SLOT_ORDER = {"morning": 0, "closed": 1, "evening": 2, "qa": 3}  # "qa" is only a reading point, never a record slot


def record_filename(as_of: str, slot: str = "morning") -> str:
    if slot not in SLOTS:
        raise ValueError(f"bad slot {slot!r}")
    return f"{as_of}.json" if slot == "morning" else f"{as_of}-{slot}.json"


def _clip(text, n: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def _headlines(news: dict) -> list[dict]:
    events = news.get("events")
    if not isinstance(events, list):
        return []
    out = []
    for e in events:
        if isinstance(e, dict) and e.get("severity") in ("high", "medium") and e.get("url"):
            out.append({"url": e["url"], "date": e.get("date"), "severity": e["severity"]})
    return out


def build_record(results: dict, as_of: str) -> dict:
    stocks = {}
    for ticker, res in results.items():
        if not isinstance(res, dict) or res.get("verdict") not in VERDICTS:
            continue
        roles = _dict(res.get("roles"))
        price = _dict(roles.get("price_analyst"))
        ok = price.get("status") == "ok"
        stocks[ticker] = {
            "verdict": res["verdict"],
            "reason": _clip(res.get("reason") or "", REASON_MAX),
            "close": price.get("close") if ok else None,
            "close_date": price.get("close_date") if ok else None,
            "day_change_pct": price.get("day_change_pct") if ok else None,
            "alert_level": alert_level(price.get("day_change_pct"),
                                       price.get("drop_from_20d_high_pct")) if ok else None,
            "headlines": _headlines(_dict(roles.get("news_analyst"))),
        }
        if ok and price.get("url"):
            stocks[ticker]["price_url"] = price["url"]
        if ok and "price_kind" in price:
            stocks[ticker]["price_kind"] = price["price_kind"]
    return {"version": VERSION, "slot": "morning", "as_of": as_of, "stocks": stocks}


def _join_headlines(*groups: list[dict]) -> list[dict]:
    seen: set = set()
    out = []
    for group in groups:
        for h in group:
            if h["url"] not in seen:
                seen.add(h["url"])
                out.append(h)
    return out


def build_evening_record(checks: dict, results: dict, as_of: str,
                         skip_news: set | frozenset = frozenset()) -> dict:
    stocks = {}
    for ticker, check in checks.items():
        if not isinstance(check, dict):
            continue
        price, news = _dict(check.get("price")), _dict(check.get("news"))
        res = results.get(ticker)
        res = res if isinstance(res, dict) else {}
        full_news = _dict(_dict(res.get("roles")).get("news_analyst"))
        verdict = res.get("verdict") if res.get("verdict") in VERDICTS else None
        ok = price.get("status") == "ok"
        stocks[ticker] = {
            "verdict": verdict,
            "reason": _clip(res.get("reason") or "", REASON_MAX) if verdict else "",
            "close": price.get("close") if ok else None,
            "close_date": price.get("close_date") if ok else None,
            "day_change_pct": price.get("day_change_pct") if ok else None,
            "alert_level": alert_level(price.get("day_change_pct"),
                                       price.get("drop_from_20d_high_pct")) if ok else None,
            "headlines": [] if ticker in skip_news
            else _join_headlines(_headlines(news), _headlines(full_news)),
        }
        if ok and "price_kind" in price:
            stocks[ticker]["price_kind"] = price["price_kind"]
    return {"version": VERSION, "slot": "evening", "as_of": as_of, "stocks": stocks}


def build_closed_record(news_by_ticker: dict, as_of: str) -> dict:
    stocks = {t: {"verdict": None, "headlines": _headlines(n)}
              for t, n in news_by_ticker.items() if isinstance(n, dict)}
    return {"version": VERSION, "slot": "closed", "as_of": as_of, "stocks": stocks}


def shown_only(news_by_ticker: dict, digest_text: str) -> dict:
    """Copy of the news keeping only events whose link is listed in the sent message."""
    shown = set()
    for line in digest_text.splitlines():
        if line.startswith("[") and "]: " in line:
            shown.add(line.split("]: ", 1)[1].strip())
    out = {}
    for ticker, news in news_by_ticker.items():
        if isinstance(news, dict) and isinstance(news.get("events"), list):
            kept = [e for e in news["events"]
                    if isinstance(e, dict) and isinstance(e.get("url"), str) and e["url"] in shown]
            out[ticker] = {**news, "events": kept}
        else:
            out[ticker] = news
    return out


def write_record(record: dict, records_dir: str) -> str:
    os.makedirs(records_dir, exist_ok=True)
    path = os.path.join(records_dir, record_filename(record["as_of"], record.get("slot", "morning")))
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, ensure_ascii=False, indent=2)
    return path


def latest_before(records_dir: str, as_of: str) -> dict | None:
    try:
        names = os.listdir(records_dir)
    except OSError:
        return None
    dates = sorted(m.group(1) for n in names
                   if (m := _DATE_FILE.fullmatch(n)) and m.group(1) < as_of)
    if not dates:
        return None
    try:
        with open(os.path.join(records_dir, f"{dates[-1]}.json"), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("stocks"), dict) else None


def _urls(stock: dict) -> list[str]:
    hs = stock.get("headlines")
    if not isinstance(hs, list):
        return []
    return [h["url"] for h in hs if isinstance(h, dict) and h.get("url")]


def compare(prev: dict | None, today: dict) -> dict:
    prev_stocks = _dict(prev.get("stocks")) if prev else {}
    out = {"previous_date": prev.get("as_of") if prev else None, "stocks": {}}
    for ticker, now in today["stocks"].items():
        before = _dict(prev_stocks.get(ticker))
        seen = set(_urls(before))
        urls = _urls(now)
        out["stocks"][ticker] = {
            "previous_verdict": before.get("verdict"),
            "verdict": now["verdict"],
            "verdict_changed": bool(before.get("verdict")) and before["verdict"] != now["verdict"],
            "new_urls": [u for u in urls if u not in seen],
            "repeated_urls": [u for u in urls if u in seen],
        }
    return out


def seen_urls(prev: dict | None) -> dict[str, set[str]]:
    """Headline URLs per ticker in the previous record. Empty when there is no record."""
    if not prev:
        return {}
    return {t: set(_urls(_dict(s))) for t, s in _dict(prev.get("stocks")).items()}


def since_date(prev: dict | None, as_of: str) -> str:
    """News dated before this day is not new. Previous record's day, else two days back."""
    if prev and isinstance(prev.get("as_of"), str):
        try:
            date.fromisoformat(prev["as_of"])
            return prev["as_of"]
        except ValueError:
            pass
    return (date.fromisoformat(as_of) - timedelta(days=2)).isoformat()


def load_records_before(records_dir: str, as_of: str, slot: str = "morning") -> list[dict]:
    """Every readable record older than this run, oldest first. Any slot counts."""
    try:
        names = os.listdir(records_dir)
    except OSError:
        return []
    now = (as_of, _SLOT_ORDER.get(slot, 0))
    found = []
    for n in names:
        m = _RECORD_FILE.fullmatch(n)
        if m and (m.group(1), _SLOT_ORDER[m.group(2) or "morning"]) < now:
            found.append(((m.group(1), _SLOT_ORDER[m.group(2) or "morning"]), n))
    out = []
    for _, n in sorted(found):
        try:
            with open(os.path.join(records_dir, n), encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("stocks"), dict):
            out.append(data)
    return out


def seen_from(records: list[dict]) -> dict[str, set[str]]:
    """Headline URLs per ticker over all the given records."""
    out: dict[str, set[str]] = {}
    for rec in records:
        for ticker, urls in seen_urls(rec).items():
            out.setdefault(ticker, set()).update(urls)
    return out


def previous_verdict(records_dir: str, ticker: str, as_of: str, slot: str = "morning") -> dict | None:
    """Newest verdict for this ticker in any record older than this run, or None."""
    for rec in reversed(load_records_before(records_dir, as_of, slot)):
        stock = _dict(_dict(rec.get("stocks")).get(ticker))
        if stock.get("verdict") in VERDICTS:
            return {"as_of": rec.get("as_of"), "verdict": stock["verdict"],
                    "reason": stock.get("reason") or ""}
    return None
