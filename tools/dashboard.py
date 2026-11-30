import json
import os
import re
import sys
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from tools.digest import VERDICT_RU, check_digest
from tools.evening import NO_MORNING, QUIET_LINE, UNCHANGED, material_quote_change, quote_change
from tools.numbers import CONCEPT_LABELS
from tools.prices import PRICE_LABEL_RU
from tools.report_check import DISCLAIMER, FORBIDDEN

SOURCE = re.compile(r"^\[(\d+)\]: (\S+)$")
MARKER = re.compile(r"\[(\d+)\]")
METRICS = {
    "revenue_quarter": ("Выручка за квартал", "млрд $"),
    "net_income_quarter": ("Чистая прибыль за квартал", "млрд $"),
    "eps_diluted_quarter": ("Разводнённая прибыль на акцию", "$"),
    "dividend_per_share_quarter": ("Дивиденд на акцию", "$"),
    "long_term_debt": ("Долгосрочный долг", "млрд $"),
    "pe_last_quarter_x4": ("P/E (последний квартал × 4)", ""),
}


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _safe_url(url):
    if not isinstance(url, str):
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme in ("http", "https") and parsed.hostname and not parsed.username:
            return url
    except ValueError:
        pass
    return None


def _numeric(value):
    return type(value) in (float, int) and isfinite(value)


def _analyst_points(role, key, text_key):
    points = _mapping(role).get(key)
    if not isinstance(points, list):
        return []
    rows = []
    for point in points:
        point = _mapping(point)
        text = point.get(text_key)
        url = _safe_url(point.get("evidence_url"))
        if (isinstance(text, str) and text.strip() and url
                and not any(phrase in text.lower() for phrase in FORBIDDEN)):
            rows.append({"text": text, "links": [url]})
    return rows


def _report_sections(text, tickers, slot):
    lines = text.splitlines()
    sources = {m[1]: url for line in lines if (m := SOURCE.fullmatch(line)) and (url := _safe_url(m[2]))}
    urgent, summary, news = [], [], {t: [] for t in tickers}
    ticker = None
    in_urgent = False
    for line in lines[1:] if slot != "closed" else lines:
        if not line:
            in_urgent = False
            continue
        if SOURCE.fullmatch(line) or line == DISCLAIMER:
            continue
        if line == "Срочное:":
            in_urgent = True
            continue
        entry = {"text": MARKER.sub("", line).strip(),
                 "links": list(dict.fromkeys(sources[n] for n in MARKER.findall(line) if n in sources))}
        if in_urgent:
            entry["detail"] = line.startswith("    ")
            urgent.append(entry)
        elif line.startswith(("Срочного нет", "Срочное проверить", "Рынок США сегодня", NO_MORNING)):
            summary.append(entry["text"])
        elif slot == "evening" and line.partition(":")[0] in news:
            if line.partition(":")[2].strip() != UNCHANGED:
                summary.append(entry["text"])
        elif line.partition(":")[0] in news:
            ticker = line.partition(":")[0]
        elif ticker and line.startswith("  • "):
            news[ticker].append({**entry, "text": entry["text"].removeprefix("• ")})
    return urgent, summary, news


def _stock(result, price):
    roles = _mapping(_mapping(result).get("roles"))
    price = _mapping(price if price is not None else roles.get("price_analyst"))
    numbers = _mapping(roles.get("numbers_analyst"))
    quote, financials, gaps = None, [], []
    if str(_mapping(result).get("reason")).startswith("analysis failed:"):
        gaps.append("Не удалось завершить анализ")
    url = _safe_url(price.get("url"))
    if price.get("status") == "ok" and _numeric(price.get("close")) and url:
        quote = {"value": price["close"], "date": price.get("close_date"), "link": url,
                 "label": PRICE_LABEL_RU.get(str(price.get("price_kind")), "цена")}
        if _numeric(price.get("day_change_pct")):
            quote["change"] = price["day_change_pct"]
        history = price.get("recent_closes")
        if isinstance(history, list):
            points = [_mapping(point) for point in history[-5:]]
            boundary = (_mapping(price.get("last_completed_close")).get("close_date")
                        if price.get("price_kind") == "intraday" else price.get("close_date"))
            if isinstance(boundary, str) and all(
                isinstance(point.get("date"), str) and point["date"] <= boundary
                and _numeric(point.get("close")) for point in points
            ):
                dates = [point["date"] for point in points]
                if len(points) >= 2 and dates == sorted(set(dates)) and dates[-1] == boundary:
                    quote["history"] = points
    else:
        gaps.append("Цена недоступна")
    for item in numbers.get("items", []):
        item = _mapping(item)
        name = str(item.get("name"))
        url = _safe_url(item.get("url"))
        if name not in METRICS or not _numeric(item.get("value")) or not url:
            continue
        label, unit = METRICS[name]
        value = item["value"] / 1e9 if unit == "млрд $" else item["value"]
        row = {"label": CONCEPT_LABELS.get(str(item.get("concept")), label), "value": value,
               "unit": unit, "period_end": item.get("period_end"), "links": [url]}
        if name == "pe_last_quarter_x4":
            eps = next((field for field in financials if field["label"] == METRICS["eps_diluted_quarter"][0]), None)
            if eps is None:
                continue
            row["links"].extend(eps["links"])
        financials.append(row)
    for missing in numbers.get("missing", []):
        if str(missing) in METRICS:
            gaps.append(f"Нет данных: {METRICS[str(missing)][0].lower()}")
    for note in numbers.get("notes", []):
        name = str(note).partition(":")[0]
        if name in METRICS:
            gaps.append(f"Данные за прошлый период: {METRICS[name][0].lower()}")
    notes = _mapping(roles.get("news_analyst")).get("notes", [])
    if any(str(note).startswith("ids not found in window:") for note in notes):
        gaps.append("Не удалось получить подробности по некоторым из найденных новостей.")
    return {"price": quote, "financials": financials, "gaps": list(dict.fromkeys(gaps))}


def _evening_comparison(stock, previous, analyzed):
    price = stock["price"]
    value = previous.get("close")
    previous_date = previous.get("close_date")
    before = None
    if _numeric(value) and value > 0 and isinstance(previous_date, str):
        before = {"value": value, "date": previous_date, "link": _safe_url(previous.get("price_url")),
                  "label": PRICE_LABEL_RU.get(str(previous.get("price_kind")), "цена")}
    change = quote_change(value, price["value"]) if before and price else None
    if not analyzed and not material_quote_change(change):
        return None
    return {"previous_price": before, "previous_verdict": VERDICT_RU.get(str(previous.get("verdict"))),
            "change_pct": change}


def snapshot(text, slot, date, results, prices, *, morning=None):
    problems = check_digest(text)
    if problems:
        raise ValueError("; ".join(problems))
    tickers = dict.fromkeys([*results, *prices])
    urgent, summary, news = _report_sections(text, tickers, slot)
    stocks = []
    before = _mapping(_mapping(morning).get("stocks"))
    for ticker in tickers:
        result = _mapping(results.get(ticker))
        stock = _stock(result, prices.get(ticker))
        stock.update(ticker=ticker, verdict=VERDICT_RU.get(str(result.get("verdict"))), news=news[ticker])
        if slot == "morning":
            roles = _mapping(result.get("roles"))
            stock["analysis"] = {
                "bull": _analyst_points(roles.get("bull"), "points", "claim"),
                "bear": _analyst_points(roles.get("bear"), "points", "claim"),
                "rebuttals": _analyst_points(roles.get("bear"), "answers_to_bull", "answer"),
            }
        if slot == "evening" and morning is not None:
            comparison = _evening_comparison(stock, _mapping(before.get(ticker)), ticker in results)
            if comparison is not None:
                stock["comparison"] = comparison
        stocks.append(stock)
    if slot == "evening" and morning is not None:
        shown = {stock["ticker"] for stock in stocks if "comparison" in stock}
        summary = [line for line in summary if not (
            (shown and line == QUIET_LINE)
            or (line.partition(":")[0] in shown and line.partition(":")[2].lstrip().startswith("утром "))
        )]
    return {"version": 1, "slot": slot, "date": date, "updated_at": datetime.now(timezone.utc).isoformat(),
            "urgent": urgent, "summary": summary, "stocks": stocks, "disclaimer": DISCLAIMER}


def save_snapshot(path, data):
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent, delete=False) as file:
            temporary = Path(file.name)
            json.dump(data, file, ensure_ascii=False, allow_nan=False)
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def write_report(args, text, slot, date, *, results=None, prices=None, morning=None):
    problems = check_digest(text)
    if problems:
        print(json.dumps({"ok": False, "problems": problems}, ensure_ascii=False))
        return 1
    out = Path(args.out)
    if args.dashboard and out.resolve() == Path(args.dashboard).resolve():
        print(json.dumps({"ok": False, "problems": ["dashboard and report paths must differ"]}))
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    response = {"ok": True, "problems": [], "path": args.out}
    if args.dashboard:
        try:
            save_snapshot(args.dashboard, snapshot(text, slot, date, results or {}, prices or {}, morning=morning))
        except (OSError, TypeError, ValueError) as exc:
            print(f"dashboard update failed: {exc}", file=sys.stderr)
            response["dashboard_updated"] = False
        else:
            response["dashboard_updated"] = True
    print(json.dumps(response, ensure_ascii=False))
    return 0
