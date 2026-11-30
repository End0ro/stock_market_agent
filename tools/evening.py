# tools/evening.py
from math import isfinite

from tools.alerts import price_alert_is_new
from tools.digest import (MAX_LEN, NO_URGENT, URGENT_CUT, URGENT_MAX, VERDICT_RU, _Sources, _num,
                          _is_num, _urgent_lines, _urgent_picks, fresh_high_events)
from tools.explain import explanation_map
from tools.report_check import DISCLAIMER

QUIET_LINE = "Срочного нет, с утреннего отчета ничего нового."
UNCHANGED = "без изменений"
NO_DATA = "нет данных, проверка не удалась"
NO_ANALYSIS = "нет данных, анализ не получен"
UNKNOWN_URGENT = "Срочное проверить не удалось, данных не хватает."
EVENING_MOVE_PCT = 5
NO_MORNING = "Утренний отчёт за эту дату недоступен для сравнения."
URGENT_CUT_EVENING = "  Есть ещё срочное, показаны не все"


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def prior_levels(records: list[dict]) -> dict:
    """Alert level per ticker in the last record. A stock with no level maps to None."""
    if not records:
        return {}
    return {t: _dict(s).get("alert_level") for t, s in _dict(records[-1].get("stocks")).items()}


def prior_close_dates(records: list[dict]) -> dict:
    """Close date per ticker in the last record. A stock with no valid date maps to None."""
    if not records:
        return {}
    out = {}
    for t, s in _dict(records[-1].get("stocks")).items():
        d = _dict(s).get("close_date")
        out[t] = d if isinstance(d, str) and d else None
    return out


_NOT_GIVEN = object()


def check_state(check, known: set, since: str | None, prior_level,
                prior_close_date=_NOT_GIVEN) -> dict:
    check = _dict(check)
    news, price = _dict(check.get("news")), _dict(check.get("price"))
    if (price.get("status") != "ok" or news.get("status") == "unavailable"
            or "invalid_output" in news or not isinstance(news.get("events"), list)):
        return {"state": "failed", "reasons": []}
    reasons = []
    if fresh_high_events(news, known, since):
        reasons.append("news")
    dates_known = prior_close_date is not _NOT_GIVEN
    if price_alert_is_new(price.get("day_change_pct"), price.get("drop_from_20d_high_pct"),
                          prior_level, price.get("close_date"),
                          prior_close_date if dates_known else None, dates_known):
        reasons.append("price")
    return {"state": "full" if reasons else "quiet", "reasons": reasons}


def evening_states(tickers: list[str], checks: dict, seen: dict | None, since: str | None,
                   prior: dict | None, prior_dates: dict | None = None) -> dict:
    seen, prior = seen or {}, prior or {}
    out = {}
    for t in (x.upper() for x in tickers):
        extra = () if prior_dates is None else (prior_dates.get(t),)
        out[t] = check_state(checks.get(t), seen.get(t, set()), since, prior.get(t), *extra)
    return out


def valid_result(res) -> bool:
    """A full analysis result that can be shown: a verdict keep, watch or review, no failed
    role, a usable price and usable news."""
    if not isinstance(res, dict) or res.get("verdict") not in VERDICT_RU:
        return False
    reason = res.get("reason")
    if isinstance(reason, str) and reason.startswith("analysis failed:"):
        return False
    roles = _dict(res.get("roles"))
    price, news = _dict(roles.get("price_analyst")), _dict(roles.get("news_analyst"))
    if price.get("status") != "ok" or not _is_num(price.get("close")) or not price.get("url"):
        return False
    return (news.get("status") != "unavailable" and "invalid_output" not in news
            and isinstance(news.get("events"), list))


def unchecked_tickers(states: dict, results: dict) -> set:
    """Stocks the evening could not check: failed, or full without a valid analysis result."""
    return {t for t, s in states.items()
            if s["state"] == "failed" or (s["state"] == "full" and not valid_result(results.get(t)))}


def _body_line(ticker: str, state: str, res) -> str:
    if state == "quiet":
        return f"{ticker}: {UNCHANGED}"
    if state == "failed":
        return f"{ticker}: {NO_DATA}"
    if valid_result(res):
        return f"{ticker}: {VERDICT_RU[res['verdict']]}"
    return f"{ticker}: {NO_ANALYSIS}"


def quote_change(previous, current):
    if all(_is_num(value) and isfinite(value) and value > 0 for value in (previous, current)):
        return (current - previous) / previous * 100
    return None


def material_quote_change(change):
    return change is not None and abs(round(change, 2)) >= EVENING_MOVE_PCT


def _quote_lines(stocks, prices, src):
    lines = {}
    for ticker, current in prices.items():
        previous = _dict(stocks.get(ticker))
        current = _dict(current)
        before, after = previous.get("close"), current.get("close")
        change = quote_change(before, after)
        if (current.get("status") != "ok" or not current.get("url") or not material_quote_change(change)
                or not previous.get("close_date") or not current.get("close_date")):
            continue
        source = src.mark(current["url"])
        old_source = " " + src.mark(previous["price_url"]) if previous.get("price_url") else ""
        lines[ticker] = (f"{ticker}: утром {_num(before)} $ ({previous['close_date']}){old_source}, "
                         f"вечером {_num(after)} $ ({current['close_date']}), изменение {_num(change, True)}% {source}")
    return lines


def _render(states: dict, results: dict, as_of: str, seen, since, prior, emap,
            prior_dates=None, morning=None, prices=None) -> str:
    src = _Sources()
    full = {t: results.get(t) for t, s in states.items() if s["state"] == "full"}
    items, shown = _urgent_picks(full, 2, seen or {}, since, prior or {}, prior_dates)
    urgent = _urgent_lines(shown, len(items) > URGENT_MAX, src, emap)
    if urgent == [NO_URGENT] and unchecked_tickers(states, results):
        urgent = [UNKNOWN_URGENT]
    urgent = [URGENT_CUT_EVENING if line == URGENT_CUT else line for line in urgent]
    quotes = _quote_lines(_dict(_dict(morning).get("stocks")), prices or {}, src)
    body = []
    for ticker, state in states.items():
        if ticker not in quotes or state["state"] != "quiet":
            body.append(_body_line(ticker, state["state"], results.get(ticker)))
        if ticker in quotes:
            body.append(quotes[ticker])
    gap = [NO_MORNING] if morning is not None and not morning.get("stocks") else []
    lines = [f"Вечерний отчет на {as_of}", ""] + urgent + [""] + gap + body + [""]
    lines += [f"[{i}]: {u}" for i, u in enumerate(src.urls, 1)]
    lines.append(DISCLAIMER)
    return "\n".join(lines)


def build_evening(states: dict, results: dict, as_of: str, seen: dict | None = None,
                  since: str | None = None, prior: dict | None = None,
                  explain: dict | None = None, prior_dates: dict | None = None,
                  *, morning: dict | None = None, prices: dict | None = None) -> str:
    if not any(s["state"] in ("full", "failed") for s in states.values()):
        if not _quote_lines(_dict(_dict(morning).get("stocks")), prices or {}, _Sources()):
            message = QUIET_LINE if morning is None or morning.get("stocks") else NO_MORNING
            return "\n".join([f"Вечерний отчет на {as_of}", message, DISCLAIMER])
    emap = None if explain is None else explanation_map(explain, set(states))
    attempts = [emap] if emap is None else [emap, {}, None]
    text = ""
    for attempt in attempts:
        text = _render(states, results, as_of, seen, since, prior, attempt, prior_dates, morning, prices)
        if len(text) <= MAX_LEN:
            break
    return text
