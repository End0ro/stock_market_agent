import os
from datetime import date

from tools.http import get_json
from tools.result import Result
from tools.sec import normalize_cik
from tools.ttm import ttm as twelve_months

CIKS = {"KO": "0000021344", "NVDA": "0001045810", "AAPL": "0000320193", "TSLA": "0001318605"}
SEC_FACTS = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

FRESH_DAYS = 150  # up to this age a value is normal
MAX_DAYS = 400    # older than this a value is not used

# field name -> (concepts in order, unit, kind)
FIELDS = {
    "revenue_quarter": (("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"), "USD", "quarter"),
    "net_income_quarter": (("NetIncomeLoss",), "USD", "quarter"),
    "eps_diluted_quarter": (("EarningsPerShareDiluted",), "USD/shares", "quarter"),
    "dividend_per_share_quarter": (
        ("CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid"),
        "USD/shares", "quarter"),
    "long_term_debt": (
        ("LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"),
        "USD", "instant"),
}

CONCEPT_LABELS = {
    "CommonStockDividendsPerShareDeclared": "Объявленный дивиденд на акцию",
    "CommonStockDividendsPerShareCashPaid": "Выплаченный денежный дивиденд на акцию",
    "LongTermDebt": "Долгосрочный долг, всего",
    "LongTermDebtNoncurrent": "Долгосрочный долг без текущей части",
    "LongTermDebtAndCapitalLeaseObligations": "Долгосрочный долг и обязательства по финансовой аренде",
}

# twelve-month fields for the idea rules: name -> the quarter field whose concepts they reuse
TTM_FIELDS = {
    "net_income_ttm": "net_income_quarter",
    "eps_diluted_ttm": "eps_diluted_quarter",
    "dividend_per_share_ttm": "dividend_per_share_quarter",
}


def _url(cik: str, accn: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accn.replace('-', '')}/"


def _days(start: str, end: str) -> int | None:
    try:
        return (date.fromisoformat(end) - date.fromisoformat(start)).days
    except (TypeError, ValueError):
        return None


def _usable(entry: dict, as_of_iso: str, kind: str) -> bool:
    filed = entry.get("filed")
    if not isinstance(filed, str) or filed > as_of_iso:
        return False
    if not entry.get("end") or entry.get("val") is None:
        return False
    if not isinstance(entry.get("accn"), str) or not entry["accn"]:
        return False
    start = entry.get("start")
    if kind == "instant":
        return not start
    if not start:
        return False
    days = _days(start, entry["end"])
    return days is not None and 80 <= days <= 100


def _pick(gaap: dict, concepts, unit: str, kind: str, as_of_iso: str) -> tuple[dict | None, str | None]:
    """Latest end, then latest filed, across all concepts. Earlier concept wins a full tie.

    Returns the entry and the name of the concept it came from."""
    best, best_key, best_concept = None, None, None
    for i, concept in enumerate(concepts):
        entries = gaap.get(concept, {}).get("units", {}).get(unit, [])
        for e in entries:
            if not _usable(e, as_of_iso, kind):
                continue
            key = (e["end"], e["filed"], -i)
            if best_key is None or key > best_key:
                best, best_key, best_concept = e, key, concept
    return best, best_concept


def get_numbers(ticker: str, as_of: date, http_get=get_json, cik: str | None = None,
                ttm: bool = False) -> Result:
    """An explicit `cik` (any stock) wins over the built-in table (the four test stocks).

    With `ttm` the twelve-month fields (net income, EPS, dividend) are added as well."""
    if cik is not None:
        padded = normalize_cik(cik)
        if padded is None:
            return Result.unavailable(f"bad CIK {cik!r}, use 1 to 10 digits")
        cik = padded
    else:
        cik = CIKS.get(ticker)
    if cik is None:
        return Result.unavailable(f"no SEC CIK for {ticker}")
    ua = os.environ.get("SEC_USER_AGENT", "stock-marker-agent research admin@example.com")
    resp = http_get(SEC_FACTS.format(cik=cik), headers={"User-Agent": ua})
    if resp.status != 200 or resp.body is None:
        reason = resp.error or (f"HTTP {resp.status}" if resp.status != 200 else "empty response")
        return Result.unavailable(f"SEC EDGAR could not be checked: {reason}")
    try:
        gaap = resp.body["facts"]["us-gaap"]
        as_of_iso = as_of.isoformat()
        fields, missing, notes = {}, [], []
        for name, (concepts, unit, kind) in FIELDS.items():
            e, concept = _pick(gaap, concepts, unit, kind, as_of_iso)
            if e is None:
                missing.append(name)
                continue
            age = _days(e["end"], as_of_iso)
            if age is not None and age > MAX_DAYS:
                missing.append(name)
                notes.append(f"{name}: newest value is from {e['end']} ({age} days before "
                             f"{as_of_iso}), older than {MAX_DAYS} days, so it is not used")
                continue
            if age is not None and age > FRESH_DAYS:
                notes.append(f"{name}: period ended {e['end']}, {age} days before {as_of_iso}")
            fields[name] = {
                "value": e["val"],
                "period_start": e.get("start") or None,
                "period_end": e["end"],
                "form": e.get("form"),
                "filed": e["filed"],
                "concept": concept,
                "age_days": age,
                "url": _url(cik, e["accn"]),
            }
            if concept in CONCEPT_LABELS:
                fields[name]["label_ru"] = CONCEPT_LABELS[concept]
        if ttm:
            for name, base in TTM_FIELDS.items():
                concepts, unit, _kind = FIELDS[base]
                t = twelve_months(gaap, concepts, unit, as_of_iso)
                if t is None:
                    missing.append(name)
                    notes.append(f"{name}: no complete twelve months in the SEC facts filed up to {as_of_iso}")
                    continue
                age = _days(t["period_end"], as_of_iso)
                if age is not None and age > MAX_DAYS:
                    missing.append(name)
                    notes.append(f"{name}: newest twelve months end {t['period_end']} ({age} days before "
                                 f"{as_of_iso}), older than {MAX_DAYS} days, so it is not used")
                    continue
                if age is not None and age > FRESH_DAYS:
                    notes.append(f"{name}: twelve months ended {t['period_end']}, {age} days before {as_of_iso}")
                urls = [_url(cik, a) for a in t["accns"]]
                fields[name] = {
                    "value": t["value"],
                    "period_start": t["period_start"],
                    "period_end": t["period_end"],
                    "concept": t["concept"],
                    "age_days": age,
                    "method": t["method"],
                    "parts": t["parts"],
                    "url": urls[0],
                    "urls": urls,
                }
    except (KeyError, TypeError, AttributeError):
        return Result.unavailable("SEC EDGAR could not be checked: unexpected response format")
    if not fields:
        return Result.none_found(notes=notes + [f"no SEC numbers filed on or before {as_of_iso}"])
    sources = list(dict.fromkeys(u for f in fields.values() for u in f.get("urls", [f["url"]])))
    data = {"ticker": ticker, "as_of": as_of_iso, "fields": fields, "missing": missing}
    return Result.ok(data, sources=sources, notes=notes)


def pe_annualized(close: float, eps_quarter: float) -> float | None:
    """P/E (last quarter × 4)."""
    if eps_quarter <= 0:
        return None
    return round(close / (eps_quarter * 4), 2)
