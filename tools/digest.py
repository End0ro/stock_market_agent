import json
import os
import re
import sys

from tools.alerts import URGENT_DROP, WARNING_DAY, alert_level, price_alert_is_new
from tools.explain import explain_lines, explanation_map
from tools.prices import PRICE_LABEL_RU
from tools.report_check import DISCLAIMER, FORBIDDEN, check_report

MAX_LEN = 4096
HEADLINE_MAX = 200
VERDICT_RU = {"keep": "держать", "watch": "наблюдать", "review": "пересмотреть"}
SEVERITY_RU = {"high": "серьёзно", "medium": "заметно"}
RANK = {"high": 0, "medium": 1}
NO_TRANSLATION = "важная новость, заголовок на английском по ссылке"
_CYRILLIC = re.compile(r"[а-яё]", re.IGNORECASE)
LEVEL_RU = {"urgent": "срочно", "warning": "внимание"}
URGENT_MAX = 4
NO_URGENT = "Срочного нет."
URGENT_CUT = "  Есть ещё срочное, смотрите ниже"
NEWS_ABOVE = "  Важные новости указаны выше"


def _is_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _num(x: float, signed: bool = False) -> str:
    s = f"{x:+.2f}" if signed else f"{x:.2f}"
    return s.replace(".", ",")


def _clip(text, n: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def headline_text(event: dict) -> str:
    ru = event.get("headline_ru")
    if not isinstance(ru, str) or not _CYRILLIC.search(ru):
        return NO_TRANSLATION
    ru = _clip(ru, HEADLINE_MAX)
    if any(p in ru.lower() for p in FORBIDDEN):
        return NO_TRANSLATION
    return ru


class _Sources:
    def __init__(self):
        self.urls: list[str] = []

    def mark(self, url: str) -> str:
        if url not in self.urls:
            self.urls.append(url)
        return f"[{self.urls.index(url) + 1}]"


def _price_line(price: dict, src: _Sources) -> str:
    close, url = price.get("close"), price.get("url")
    if price.get("status") != "ok" or not _is_num(close) or not url:
        return "  Цена недоступна"
    label = PRICE_LABEL_RU.get(price.get("price_kind"), "цена")
    line = f"  {label.capitalize()} {_num(close)} $"
    if price.get("close_date"):
        line += f" на {price['close_date']}"
    if _is_num(price.get("day_change_pct")):
        line += f", за день {_num(price['day_change_pct'], True)}%"
    return f"{line} {src.mark(url)}"


def _has_url(e: dict) -> bool:
    return isinstance(e.get("url"), str) and bool(e["url"])


def _skip_key(e: dict):
    """What marks an event as shown: its URL, or its identity when it has none."""
    return e["url"] if _has_url(e) else id(e)


def _news_lines(news: dict, src: _Sources, limit: int, skip=frozenset()) -> list[str]:
    if (news.get("status") == "unavailable" or "invalid_output" in news
            or not isinstance(news.get("events"), list)):
        return ["  Новости недоступны"]
    events = [e for e in news["events"] if e.get("severity") in RANK]
    if not events:
        return ["  Важных новостей нет"]
    events = [e for e in events if _skip_key(e) not in skip]
    if not events:
        return [NEWS_ABOVE]
    events.sort(key=lambda e: e.get("date") or "", reverse=True)
    events.sort(key=lambda e: RANK[e["severity"]])
    out = []
    for e in events[:limit]:
        word = SEVERITY_RU[e["severity"]]
        date = e.get("date") or ""
        if e.get("url"):
            out.append(f"  • {date} {word}: {headline_text(e)} {src.mark(e['url'])}")
        else:
            out.append(f"  • {date} {word}: важная новость, ссылку получить не удалось")
    if len(events) > limit:
        out.append("  Показаны не все важные новости")
    return out


def _stock_block(ticker: str, res: dict | None, src: _Sources, limit: int,
                 skip=frozenset()) -> list[str]:
    if res is None:
        return [f"{ticker}: нет данных, анализ не получен"]
    verdict = res.get("verdict")
    if verdict in VERDICT_RU:
        lines = [f"{ticker}: {VERDICT_RU[verdict]}"]
    else:
        lines = [f"{ticker}: нет вердикта"]
    reason = res.get("reason")
    if isinstance(reason, str) and reason.startswith("analysis failed:"):
        m = re.match(r"analysis failed:\s*([a-z-]+)", reason)
        lines.append(f"  Анализ не удался: {m.group(1)}" if m else "  Анализ не удался")
    roles = res.get("roles")
    if not isinstance(roles, dict):
        roles = {}
    price = roles.get("price_analyst")
    news = roles.get("news_analyst")
    lines.append(_price_line(price if isinstance(price, dict) else {}, src))
    lines += _news_lines(news if isinstance(news, dict) else {}, src, limit, skip)
    return lines


def _dict(x) -> dict:
    return x if isinstance(x, dict) else {}


def _price_reasons(price: dict) -> list[str]:
    day, drop = price.get("day_change_pct"), price.get("drop_from_20d_high_pct")
    reasons = []
    if _is_num(day) and day <= WARNING_DAY:
        reasons.append(f"{_num(day, True)}% за день")
    if _is_num(drop) and drop <= URGENT_DROP:
        reasons.append(f"{_num(drop, True)}% от максимума за 20 дней")
    return reasons


def fresh_high_events(news: dict, known: set, since: str | None) -> list[dict]:
    """High-severity events not seen before and not older than `since`, newest first."""
    events = news.get("events")
    if news.get("status") == "unavailable" or "invalid_output" in news or not isinstance(events, list):
        return []
    fresh = []
    for e in events:
        if not isinstance(e, dict) or e.get("severity") != "high":
            continue
        url = e.get("url")
        if isinstance(url, str) and url in known:
            continue
        date = e.get("date")
        if since and isinstance(date, str) and date < since:
            continue
        fresh.append(e)
    fresh.sort(key=lambda e: e.get("date") or "", reverse=True)
    return fresh


def _urgent_candidates(ticker: str, res, seen: dict, since: str | None,
                       prior: dict | None = None, prior_dates: dict | None = None) -> list[tuple]:
    """Price alert first (only if new against `prior` and `prior_dates`, when given), then new
    high-severity news."""
    roles = _dict(_dict(res).get("roles"))
    price, news = _dict(roles.get("price_analyst")), _dict(roles.get("news_analyst"))
    out = []
    if price.get("status") == "ok" and price.get("url") and _is_num(price.get("close")):
        level = alert_level(price.get("day_change_pct"), price.get("drop_from_20d_high_pct"))
        reasons = _price_reasons(price)
        worse = prior is None or price_alert_is_new(
            price.get("day_change_pct"), price.get("drop_from_20d_high_pct"), prior.get(ticker),
            price.get("close_date"), (prior_dates or {}).get(ticker), prior_dates is not None)
        if level in LEVEL_RU and reasons and worse:
            out.append((ticker, "price", price, level, reasons))
    fresh = fresh_high_events(news, seen.get(ticker, set()), since)
    out += [(ticker, "news", e) for e in fresh]
    return out


def _urgent_picks(results: dict, limit: int, seen: dict, since: str | None,
                  prior: dict | None = None, prior_dates: dict | None = None):
    """All urgent candidates of healthy stocks, and the first URGENT_MAX of them."""
    items: list[tuple] = []
    for ticker, res in results.items():
        try:
            _checked_block(ticker, res, _Sources(), limit, frozenset())
        except Exception:
            continue
        try:
            items += _urgent_candidates(ticker, res, seen, since, prior, prior_dates)
        except Exception as exc:
            print(f"digest urgent: {ticker}: {exc!r}", file=sys.stderr)
    return items, items[:URGENT_MAX]


def item_id(item: tuple) -> str | None:
    """Stable name of an urgent item: 'price', or the news url. None for news without a url."""
    if item[1] == "price":
        return "price"
    url = item[2].get("url")
    return url if isinstance(url, str) and url else None


def _agent_item(item: tuple, iid: str) -> dict:
    if item[1] == "price":
        _, _, price, level, _ = item
        return {"id": iid, "kind": "price", "level": level,
                "close": price.get("close"), "close_date": price.get("close_date"),
                "price_kind": price.get("price_kind"),
                "day_change_pct": price.get("day_change_pct"),
                "drop_from_20d_high_pct": price.get("drop_from_20d_high_pct"),
                "url": price.get("url")}
    e = item[2]
    out = {"id": iid, "kind": "news"}
    for k in ("date", "headline", "headline_ru", "type", "severity", "why", "url"):
        out[k] = e.get(k)
    return out


def urgent_for_agents(results: dict, seen: dict | None = None, since: str | None = None,
                      limit: int = 2, prior: dict | None = None,
                      prior_dates: dict | None = None) -> dict:
    """What the risk-explainer needs: the urgent items of each stock, same picks as the report."""
    _, shown = _urgent_picks(results, limit, seen or {}, since, prior, prior_dates)
    out: dict = {}
    for item in shown:
        iid = item_id(item)
        if iid is None:
            continue
        res = results[item[0]]
        block = out.setdefault(item[0], {"verdict": res.get("verdict"),
                                         "reason": res.get("reason"), "items": []})
        block["items"].append(_agent_item(item, iid))
    return out


def _urgent_line(item: tuple, src: _Sources) -> str:
    if item[1] == "price":
        ticker, _, price, level, reasons = item
        price_label = PRICE_LABEL_RU.get(price.get("price_kind"), "цена")
        return f"  {ticker}: {price_label}, {LEVEL_RU[level]}: {', '.join(reasons)} {src.mark(price['url'])}"
    ticker, _, e = item
    date = e.get("date") or ""
    if not isinstance(e.get("url"), str) or not e["url"]:
        return f"  {ticker}: {date} важная новость, ссылку получить не удалось"
    return f"  {ticker}: {date} {headline_text(e)} {src.mark(e['url'])}"


def _urgent_lines(shown: list[tuple], cut: bool, src: _Sources, emap=None) -> list[str]:
    if not shown:
        return [NO_URGENT]
    lines = ["Срочное:"]
    for item in shown:
        mark = len(src.urls)
        try:
            line = _urgent_line(item, src)
        except Exception as exc:
            print(f"digest urgent: {item[0]}: {exc!r}", file=sys.stderr)
            del src.urls[mark:]
            continue
        lines.append(line)
        if emap is not None:
            lines += explain_lines(emap, item[0], item_id(item))
    if cut:
        lines.append(URGENT_CUT)
    return lines


def _checked_block(ticker: str, res, src: _Sources, limit: int, skip) -> list[str]:
    if res is not None and not isinstance(res, dict):
        raise TypeError("result is not a dict")
    return _stock_block(ticker, res, src, limit, skip)


def _render(results: dict, as_of: str, limit: int, seen: dict | None = None,
            since: str | None = None, emap: dict | None = None) -> str:
    src = _Sources()
    items, shown = _urgent_picks(results, limit, seen or {}, since)
    skip: dict[str, set] = {}
    for item in shown:
        if item[1] == "news":
            skip.setdefault(item[0], set()).add(_skip_key(item[2]))
    body, ok = [], set()
    for ticker, res in results.items():
        mark = len(src.urls)
        try:
            block = _checked_block(ticker, res, src, limit, skip.get(ticker, frozenset()))
            ok.add(ticker)
        except Exception as exc:
            print(f"digest: {ticker}: {exc!r}", file=sys.stderr)
            del src.urls[mark:]
            block = [f"{ticker}: нет данных, результат повреждён"]
        body += block + [""]
    shown = [i for i in shown if i[0] in ok]
    urgent = _urgent_lines(shown, len(items) > URGENT_MAX, src, emap)
    lines = [f"Утренний отчет на {as_of}", ""] + urgent + [""] + body
    lines += [f"[{i}]: {u}" for i, u in enumerate(src.urls, 1)]
    lines.append(DISCLAIMER)
    return "\n".join(lines)


def build_digest(results: dict, as_of: str, max_news: int = 2, seen: dict | None = None,
                 since: str | None = None, explain: dict | None = None) -> str:
    emap = None if explain is None else explanation_map(explain, set(results))
    for limit in range(max_news, -1, -1):
        text = _render(results, as_of, limit, seen, since, emap)
        if len(text) <= MAX_LEN:
            break
    else:
        if emap:
            text = _render(results, as_of, 0, seen, since, {})
        if emap is not None and len(text) > MAX_LEN:
            text = _render(results, as_of, 0, seen, since, None)
    return text


def check_digest(text: str) -> list[str]:
    problems = check_report(text)
    if len(text) > MAX_LEN:
        problems.append(f"too long: {len(text)} characters, Telegram allows {MAX_LEN}")
    return problems


def load_results(results_dir: str, tickers: list[str], as_of: str) -> dict:
    out = {}
    for t in tickers:
        t = t.upper()
        try:
            with open(os.path.join(results_dir, f"{t}-{as_of}.json"), encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = None
        out[t] = data if isinstance(data, dict) and data.get("as_of") == as_of else None
    return out
