import sys

from tools.digest import MAX_LEN, NO_TRANSLATION, RANK, SEVERITY_RU, _Sources, _price_line, headline_text
from tools.report_check import DISCLAIMER
from tools.save_result import CHECKS

PARTIAL_LINE = "  Часть новостей проверить не удалось"


def _news_block(ticker: str, news, as_of: str, src: _Sources, limit: int) -> list[str]:
    unavailable = [f"{ticker}: новости недоступны"]
    if not isinstance(news, dict) or "invalid_output" in news or news.get("status") == "unavailable":
        return unavailable
    problems = CHECKS["news_analyst"](news, as_of)
    if problems:
        print(f"closed digest: {ticker}: {problems}", file=sys.stderr)
        return unavailable
    if any(isinstance(e, dict) and not isinstance(e.get("date"), str) for e in news["events"]):
        print(f"closed digest: {ticker}: event date is not a string", file=sys.stderr)
        return unavailable
    events = [e for e in news["events"] if e.get("severity") in RANK]
    partial = any(isinstance(n, str) and "could not be checked" in n for n in news.get("notes") or [])
    if not events:
        return [f"{ticker}: важных новостей нет"] + ([PARTIAL_LINE] if partial else [])
    events.sort(key=lambda e: e["date"], reverse=True)
    events.sort(key=lambda e: RANK[e["severity"]])
    out = [f"{ticker}:"]
    for e in events[:limit]:
        word = SEVERITY_RU[e["severity"]]
        url = e.get("url")
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            out.append(f"  • {e['date']} {word}: {headline_text(e)} {src.mark(url)}")
        else:
            out.append(f"  • {e['date']} {word}: важная новость, ссылку получить не удалось")
    if len(events) > limit:
        out.append("  Показаны не все важные новости")
    if partial:
        out.append(PARTIAL_LINE)
    return out


def price_for_digest(res) -> dict:
    """Turn a prices Result into the small dict that the digest price line reads."""
    try:
        if res.status != "ok":
            return {"status": res.status}
        d = res.data
        completed = d["last_completed_close"] if d.get("price_kind") == "intraday" else d
        price = {"status": "ok", "close": completed["close"], "close_date": completed["close_date"],
                 "day_change_pct": completed.get("day_change_pct"), "url": res.sources[0]}
        if "price_kind" in d:
            price["price_kind"] = "close"
        return price
    except Exception:
        return {"status": "unavailable"}


def _price_block(prices: dict, src: _Sources) -> list[str]:
    lines = ["Последние цены:"]
    for ticker, price in prices.items():
        mark = len(src.urls)
        try:
            line = _price_line(price if isinstance(price, dict) else {}, src).strip()
        except Exception as exc:
            print(f"closed digest: {ticker} price: {exc!r}", file=sys.stderr)
            del src.urls[mark:]
            line = "Цена недоступна"
        lines.append(f"{ticker}: {line}")
    return lines + [""]


def drop_seen(news_by_ticker: dict, seen: dict, since: str | None) -> dict:
    """Copy of the news without events already shown (link in `seen`) or dated before `since`."""
    out = {}
    for ticker, news in news_by_ticker.items():
        if not isinstance(news, dict) or not isinstance(news.get("events"), list):
            out[ticker] = news
            continue
        known = seen.get(ticker, set())
        kept = []
        for e in news["events"]:
            if isinstance(e, dict):
                url = e.get("url")
                if isinstance(url, str) and url in known:
                    continue
                date = e.get("date")
                if since and isinstance(date, str) and date < since:
                    continue
            kept.append(e)
        out[ticker] = {**news, "events": kept}
    return out


def _render(by: dict, as_of: str, reason: str, last_close: str, limit: int,
            prices: dict | None = None, fresh_only: bool = False) -> str:
    src = _Sources()
    lines = [f"Рынок США сегодня закрыт: {reason}.",
             f"Цены не менялись с последнего закрытия ({last_close}).", ""]
    if prices is not None:
        lines += _price_block(prices, src)
    lines.append("Новости за последние два дня (без уже показанных):" if fresh_only
                 else "Новости за последние два дня:")
    for ticker, news in by.items():
        mark = len(src.urls)
        try:
            block = _news_block(ticker, news, as_of, src, limit)
        except Exception as exc:
            print(f"closed digest: {ticker}: {exc!r}", file=sys.stderr)
            del src.urls[mark:]
            block = [f"{ticker}: новости недоступны"]
        lines += block
    lines.append("")
    lines += [f"[{i}]: {u}" for i, u in enumerate(src.urls, 1)]
    lines.append(DISCLAIMER)
    return "\n".join(lines)


def build_closed_digest(news_by_ticker: dict, as_of: str, reason: str, last_close: str,
                        max_news: int = 2, prices: dict | None = None,
                        fresh_only: bool = False) -> str:
    for limit in range(max_news, -1, -1):
        text = _render(news_by_ticker, as_of, reason, last_close, limit, prices, fresh_only)
        if len(text) <= MAX_LEN:
            break
    return text
