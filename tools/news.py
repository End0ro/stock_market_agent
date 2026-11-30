import os
import re
from datetime import date, datetime, timedelta, timezone

from tools.dates import in_window, is_backtest
from tools.http import get_json
from tools.result import Result

FINNHUB_BASE = "https://finnhub.io/api/v1"
DAY_CAP = 250


def _parse_ts(raw) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromtimestamp(raw, tz=timezone.utc)
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def get_news(ticker: str, as_of: date, days: int = 7, http_get=get_json, today: date | None = None) -> Result:
    start = as_of - timedelta(days=days - 1)
    backtest = is_backtest(as_of, today)
    headers = {"X-Finnhub-Token": os.environ.get("FINNHUB_API_KEY", "proxy-injected")}
    items: dict = {}
    notes: list[str] = []
    reasons: list[str] = []
    checked = 0

    for offset in range(days):
        day = (start + timedelta(days=offset)).isoformat()
        resp = http_get(
            f"{FINNHUB_BASE}/company-news",
            params={"symbol": ticker, "from": day, "to": day},
            headers=headers,
        )
        if resp.status != 200 or not isinstance(resp.body, list):
            reason = resp.error or (
                f"HTTP {resp.status}" if resp.status != 200 else "unexpected response format"
            )
            reasons.append(reason)
            notes.append(f"news for {day} could not be checked: {reason}")
            continue
        checked += 1
        if len(resp.body) == DAY_CAP:
            notes.append(f"news for {day} may be incomplete ({DAY_CAP}-item cap)")
        for raw in resp.body:
            ts = _parse_ts(raw.get("datetime"))
            if not in_window(ts, start, as_of, backtest):
                continue
            item_id = raw.get("id")
            if item_id in items:
                continue
            items[item_id] = {
                "id": item_id,
                "datetime": ts.isoformat() if ts else None,
                "headline": raw.get("headline"),
                "summary": raw.get("summary"),
                "url": raw.get("url"),
                "source": raw.get("source"),
            }

    if checked == 0:
        return Result.unavailable(f"Finnhub news could not be checked: {reasons[0]}")
    if not items:
        return Result.none_found(notes=notes)

    ordered = sorted(items.values(), key=lambda i: i["datetime"] or "", reverse=True)
    data = {"ticker": ticker, "from": start.isoformat(), "to": as_of.isoformat(), "items": ordered}
    return Result.ok(data, sources=[i["url"] for i in ordered if i["url"]], notes=notes)


ALIASES = {
    "NVDA": ["NVIDIA", "NVDA"],
    "KO": ["Coca-Cola", "KO"],
    "AAPL": ["Apple", "AAPL"],
    "TSLA": ["Tesla", "TSLA"],
}


def mentions(item: dict, ticker: str, names: list[str] | None = None) -> bool:
    """`names` (company names for a stock outside the four) replace the built-in list; the ticker still counts."""
    text = f"{item.get('headline') or ''} {item.get('summary') or ''}"
    aliases = [*names, ticker] if names else ALIASES.get(ticker, [ticker])
    for alias in aliases:
        if re.search(rf"\b{re.escape(alias)}\b", text, re.IGNORECASE):
            return True
    return False


def _short_time(iso) -> str:
    if not iso:
        return "undated"
    try:
        return datetime.fromisoformat(iso).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return "undated"


def headlines(result: Result, ticker: str, names: list[str] | None = None) -> Result:
    if result.status != "ok":
        return result
    all_items = result.data["items"]
    kept = [i for i in all_items if mentions(i, ticker, names)]
    if not kept:
        return Result.none_found(
            notes=result.notes + [f"{len(all_items)} headlines, none mention {ticker}"]
        )
    data = {
        "ticker": result.data["ticker"],
        "from": result.data["from"],
        "to": result.data["to"],
        "count_all": len(all_items),
        "count_shown": len(kept),
        "items": [[i["id"], _short_time(i["datetime"]), i["headline"]] for i in kept],
    }
    return Result.ok(data, sources=[], notes=result.notes)


def details(result: Result, ids: list[int]) -> Result:
    if result.status != "ok":
        return result
    wanted = set(ids)
    kept = [i for i in result.data["items"] if i["id"] in wanted]
    found = {i["id"] for i in kept}
    missing = [str(i) for i in dict.fromkeys(ids) if i not in found]
    notes = list(result.notes)
    if missing:
        notes.append(f"ids not found in window: {', '.join(missing)}")
    if not kept:
        return Result.none_found(notes=notes)
    data = dict(result.data, items=kept)
    return Result.ok(data, sources=[i["url"] for i in kept if i["url"]], notes=notes)
