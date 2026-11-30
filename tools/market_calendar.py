from datetime import time, timedelta

from tools.dates import parse_date

# NYSE full-day closures. Half days are open days, so they are not listed.
# Refresh this list every year. COVERED_YEARS says which years it covers.
HOLIDAYS = {
    "2026-01-01": "Новый год",
    "2026-01-19": "День Мартина Лютера Кинга",
    "2026-02-16": "День президентов",
    "2026-04-03": "Страстная пятница",
    "2026-05-25": "День памяти",
    "2026-06-19": "День освобождения",
    "2026-07-03": "День независимости (выходной перенесён)",
    "2026-09-07": "День труда",
    "2026-11-26": "День благодарения",
    "2026-12-25": "Рождество",
    "2027-01-01": "Новый год",
    "2027-01-18": "День Мартина Лютера Кинга",
    "2027-02-15": "День президентов",
    "2027-03-26": "Страстная пятница",
    "2027-05-31": "День памяти",
    "2027-06-18": "День освобождения (выходной перенесён)",
    "2027-07-05": "День независимости (выходной перенесён)",
    "2027-09-06": "День труда",
    "2027-11-25": "День благодарения",
    "2027-12-24": "Рождество (выходной перенесён)",
}
COVERED_YEARS = {2026, 2027}
EARLY_CLOSES = {"2026-11-27", "2026-12-24", "2027-11-26"}
WEEKEND_REASON = "выходной"


def _trading_day(d) -> bool:
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS


def regular_close(day) -> time:
    """Scheduled US equities close in New York local time."""
    return time(13 if day.isoformat() in EARLY_CLOSES else 16)


def market_status(day: str) -> dict:
    d = parse_date(day)
    iso = d.isoformat()
    if d.weekday() >= 5:
        kind, reason = "weekend", WEEKEND_REASON
    elif iso in HOLIDAYS:
        kind, reason = "holiday", HOLIDAYS[iso]
    else:
        kind, reason = "open", None
    prev = d - timedelta(days=1)
    while not _trading_day(prev):
        prev -= timedelta(days=1)
    notice = None
    if kind in ("holiday", "weekend"):
        notice = f"Рынок США сегодня закрыт: {reason}. Новости собрать не удалось."
    return {
        "date": iso,
        "open": kind == "open",
        "kind": kind,
        "reason": reason,
        "last_close": prev.isoformat(),
        "calendar_ok": d.year in COVERED_YEARS,
        "notice": notice,
    }
