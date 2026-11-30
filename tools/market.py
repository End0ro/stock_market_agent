import os
from datetime import date

from tools.http import get_json
from tools.news import _parse_ts
from tools.prices import get_prices
from tools.result import Result

FINNHUB_BASE = "https://finnhub.io/api/v1"
INDEXES = (("^GSPC", "S&P 500"), ("^IXIC", "Nasdaq"), ("^DJI", "Dow"))
SUMMARY_CLIP = 300


def get_market_news(limit: int = 10, http_get=get_json) -> Result:
    """Latest general market headlines from Finnhub. Not limited to a date."""
    headers = {"X-Finnhub-Token": os.environ.get("FINNHUB_API_KEY", "proxy-injected")}
    resp = http_get(f"{FINNHUB_BASE}/news", params={"category": "general"}, headers=headers)
    if resp.status != 200 or not isinstance(resp.body, list):
        reason = resp.error or (f"HTTP {resp.status}" if resp.status != 200 else "unexpected response format")
        return Result.unavailable(f"Finnhub market news could not be checked: {reason}")
    items = []
    for item in resp.body:
        if not isinstance(item, dict) or not item.get("headline") or not item.get("url"):
            continue
        ts = _parse_ts(item.get("datetime"))
        items.append({
            "datetime": ts.isoformat() if ts else None,
            "headline": item["headline"],
            "summary": (item.get("summary") or "")[:SUMMARY_CLIP],
            "url": item["url"],
            "source": item.get("source"),
        })
    notes = ["latest general headlines, not limited to a date"]
    if not items:
        return Result.none_found(notes=notes)
    items.sort(key=lambda i: i["datetime"] or "", reverse=True)
    items = items[:limit]
    return Result.ok({"items": items}, sources=[i["url"] for i in items], notes=notes)


def get_index_prices(as_of: date, fetch_prices=get_prices) -> Result:
    rows, sources, notes = [], [], []
    for symbol, name in INDEXES:
        res = fetch_prices(symbol, as_of)
        if res.status != "ok":
            notes.append(f"{name} could not be checked: {res.reason or res.status}")
            continue
        d = res.data
        row = {"symbol": symbol, "name": name, "close": d["close"],
               "close_date": d["close_date"], "day_change_pct": d["day_change_pct"]}
        if "price_kind" in d:
            row["price_kind"] = d["price_kind"]
        rows.append(row)
        sources.extend(res.sources)
    if not rows:
        return Result.unavailable("Yahoo index prices could not be checked: " + "; ".join(notes))
    return Result.ok({"as_of": as_of.isoformat(), "indexes": rows}, sources=sources, notes=notes)
