from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from tools.dates import window_end
from tools.http import get_json
from tools.market_calendar import regular_close
from tools.result import Result

YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart"
LOOKBACK_DAYS = 420
NEW_YORK = ZoneInfo("America/New_York")
PRICE_LABEL_RU = {"close": "цена закрытия", "intraday": "цена на момент проверки"}


def _sma(values: list[float], n: int) -> float | None:
    if len(values) < n:
        return None
    return round(sum(values[-n:]) / n, 2)


def summarize(closes: list[tuple[date, float]]) -> dict:
    """Trend math on closes sorted oldest first."""
    values = [c for _, c in closes]
    last_date, last = closes[-1]
    prev = values[-2]
    high_20d = max(values[-20:])
    sma50 = _sma(values, 50)
    sma200 = _sma(values, 200)
    return {
        "close_date": last_date.isoformat(),
        "close": round(last, 2),
        "day_change_pct": round((last / prev - 1) * 100, 2),
        "high_20d": round(high_20d, 2),
        "drop_from_20d_high_pct": round((last / high_20d - 1) * 100, 2),
        "sma50": sma50,
        "sma200": sma200,
        "above_sma50": None if sma50 is None else last > sma50,
        "above_sma200": None if sma200 is None else last > sma200,
    }


def _session_end(day: date, meta: dict | None) -> datetime:
    """Use Yahoo's regular session when it is for this day, including early closes."""
    try:
        period = meta["currentTradingPeriod"]["regular"]
        start = datetime.fromtimestamp(period["start"], NEW_YORK)
        end = datetime.fromtimestamp(period["end"], NEW_YORK)
        if start.date() == end.date() == day and start < end:
            return end
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        pass
    return datetime.combine(day, regular_close(day), NEW_YORK)


def get_prices(ticker: str, as_of: date, http_get=get_json, *, now: datetime | None = None) -> Result:
    checked_at = (now if now is not None else datetime.now(timezone.utc)).astimezone(NEW_YORK)
    start = datetime.combine(as_of - timedelta(days=LOOKBACK_DAYS), time.min, tzinfo=timezone.utc)
    resp = http_get(
        f"{YAHOO_CHART}/{ticker}",
        params={
            "period1": int(start.timestamp()),
            "period2": int(window_end(as_of).timestamp()),
            "interval": "1d",
        },
        headers={"User-Agent": "Mozilla/5.0"},
    )
    if resp.status != 200 or resp.body is None:
        reason = resp.error or (f"HTTP {resp.status}" if resp.status != 200 else "empty response")
        return Result.unavailable(f"Yahoo prices could not be checked: {reason}")
    try:
        result = resp.body["chart"]["result"][0]
        stamps = result["timestamp"]
        raw = result["indicators"]["quote"][0]["close"]
        closes = []
        for stamp, value in zip(stamps, raw):
            if value is None:
                continue
            day = datetime.fromtimestamp(stamp, tz=NEW_YORK).date()
            if day <= min(as_of, checked_at.date()):
                closes.append((day, float(value)))
    except (KeyError, IndexError, TypeError, ValueError, OverflowError, OSError):
        return Result.unavailable("Yahoo prices could not be checked: unexpected response format")
    closes.sort(key=lambda c: c[0])
    if len(closes) < 2:
        return Result.unavailable("not enough price history")
    data = summarize(closes) | {"ticker": ticker, "price_kind": "close"}
    day = closes[-1][0]
    completed = closes
    if day == checked_at.date() and checked_at < _session_end(day, result.get("meta")):
        completed = closes[:-1]
        previous_day, previous_close = closes[-2]
        data["price_kind"] = "intraday"
        data["last_completed_close"] = {"close": round(previous_close, 2),
                                        "close_date": previous_day.isoformat()}
    data["recent_closes"] = [
        {"date": session.isoformat(), "close": round(value, 2)}
        for session, value in completed[-5:]
    ]
    return Result.ok(data, sources=[f"https://finance.yahoo.com/quote/{ticker}/history/"])
