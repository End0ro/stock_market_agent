from datetime import date, datetime, time, timedelta, timezone

UTC = timezone.utc


def parse_date(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def window_end(as_of: date) -> datetime:
    return datetime.combine(as_of + timedelta(days=1), time.min, tzinfo=UTC)


def in_window(ts: datetime | None, start: date, as_of: date, backtest: bool) -> bool:
    if ts is None:
        return not backtest
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    start_dt = datetime.combine(start, time.min, tzinfo=UTC)
    return start_dt <= ts < window_end(as_of)


def is_backtest(as_of: date, today: date | None = None) -> bool:
    return as_of < (today or date.today())
