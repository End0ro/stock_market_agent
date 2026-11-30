"""Rules for ideas about new stocks. Pure code, no network.

Dividend, profit and payout use twelve months (the `*_ttm` fields of `numbers --ttm`), not one quarter.

Each rule gives True (met), False (not met) or None (the data is missing or too old).
A name with a missing answer is skipped and named, never guessed. There is no overall label:
the result is a count of rules met and the list of rules not met."""
from tools.alerts import alert_level
from tools.numbers import FRESH_DAYS
from tools.profile import EXCLUDABLE

RULE_IDS = ("dividend", "profit", "payout", "price_alert", "news", "sma200", "yield_cap")
REQUEST_KEYS = ("max_payout_ratio", "max_yield_pct", "min_yield_pct",
                "add_excluded_types", "remove_excluded_types")


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _data(result) -> dict | None:
    if isinstance(result, dict) and result.get("status") == "ok" and isinstance(result.get("data"), dict):
        return result["data"]
    return None


def _field(numbers_data: dict | None, name: str) -> dict | None:
    """A fresh numeric field (at most FRESH_DAYS old), else None."""
    if not numbers_data:
        return None
    f = (numbers_data.get("fields") or {}).get(name)
    if not isinstance(f, dict) or not _num(f.get("value")):
        return None
    age = f.get("age_days")
    if not _num(age) or age > FRESH_DAYS:
        return None
    return f


def _src(*fields) -> list[str]:
    """Every filing a field was built from (a twelve-month value uses up to three)."""
    urls: list[str] = []
    for f in fields:
        if isinstance(f, dict):
            urls += f.get("urls") or ([f["url"]] if f.get("url") else [])
    return list(dict.fromkeys(urls))


def _rule(rid: str, ok, value, sources, text: str) -> dict:
    return {"id": rid, "ok": ok, "value": value, "sources": sources, "text": text}


def evaluate(candidate: dict, rules: dict) -> dict:
    """Run every rule on one name. `candidate` holds the tool results as dicts:
    ticker, numbers, prices, news_high (True, False or None when not checked) and news_sources."""
    num = _data(candidate.get("numbers"))
    pr = _data(candidate.get("prices"))
    num_src = list((candidate.get("numbers") or {}).get("sources") or []) if num else []
    pr_src = list((candidate.get("prices") or {}).get("sources") or []) if pr else []

    div_f = _field(num, "dividend_per_share_ttm")
    eps_f = _field(num, "eps_diluted_ttm")
    ni_f = _field(num, "net_income_ttm")
    div = div_f["value"] if div_f else None
    eps = eps_f["value"] if eps_f else None
    ni = ni_f["value"] if ni_f else None
    close = pr.get("close") if pr and _num(pr.get("close")) else None
    day = pr.get("day_change_pct") if pr else None
    drop = pr.get("drop_from_20d_high_pct") if pr else None

    out = []

    # Twelve months, so a 0 is a real "no dividend" (one quarter of 0 could be only timing).
    div_ok = None if div is None else div > 0
    out.append(_rule("dividend", div_ok, div, _src(div_f), "pays a dividend (last twelve months, per share)"))

    if ni is None or eps is None:
        profit_ok = None
    else:
        profit_ok = ni > 0 and eps > 0
    out.append(_rule("profit", profit_ok, {"net_income": ni, "eps": eps}, _src(ni_f, eps_f),
                     "profit in the last twelve months (net income and EPS above zero)"))

    limit = rules.get("max_payout_ratio")
    if div is None or eps is None:
        pay_ok, ratio = None, None
    elif eps <= 0:
        pay_ok, ratio = False, None
    else:
        ratio = round(div / eps, 4)
        pay_ok = div / eps <= limit
    out.append(_rule("payout", pay_ok, ratio, _src(div_f, eps_f),
                     f"dividend covered by profit (dividend / EPS at most {limit})"))

    level = alert_level(day, drop) if (_num(day) or _num(drop)) else None
    out.append(_rule("price_alert", None if level is None else level == "none",
                     {"day_change_pct": day, "drop_from_20d_high_pct": drop}, pr_src,
                     "no price alert (not down 5 percent in a day, not 15 percent below the 20-day high)"))

    nh = candidate.get("news_high")
    out.append(_rule("news", None if nh is None else (not nh),
                     None if nh is None else ("high-severity news found" if nh else "none found"),
                     list(candidate.get("news_sources") or []),
                     "no high-severity news in the last 7 days"))

    above = pr.get("above_sma200") if pr else None
    out.append(_rule("sma200", above if isinstance(above, bool) else None,
                     {"close": close, "sma200": pr.get("sma200") if pr else None}, pr_src,
                     "price above the 200-day average"))

    yield_pct = None
    if div is not None and close:
        yield_pct = round(div / close * 100, 2)
    ysrc = _src(div_f) + pr_src if yield_pct is not None else []
    cap = rules.get("max_yield_pct")
    out.append(_rule("yield_cap", None if yield_pct is None else yield_pct <= cap, yield_pct, ysrc,
                     f"yield not above {cap} percent (a very high yield often means a cut is expected)"))

    floor = rules.get("min_yield_pct")
    if floor is not None:
        out.append(_rule("min_yield", None if yield_pct is None else yield_pct >= floor, yield_pct, ysrc,
                         f"yield at least {floor} percent (asked for in the request)"))

    return {
        "ticker": candidate["ticker"],
        "rules": out,
        "met": sum(1 for r in out if r["ok"] is True),
        "total": len(out),
        "failed": [r["id"] for r in out if r["ok"] is False],
        "missing": [r["id"] for r in out if r["ok"] is None],
        "yield_pct": yield_pct,
        "yield_sources": ysrc,
        "close": close,
        "close_date": pr.get("close_date") if pr else None,
    }


def rank_key(ev: dict):
    """Highest yield first, then ticker, so the same input always gives the same order."""
    y = ev.get("yield_pct")
    return (0 if y is not None else 1, -(y or 0), ev["ticker"])


def pick(evals: list[dict], holdings: list[str], limit: int = 3, need_news: bool = True) -> dict:
    """Choose up to `limit` names that meet every rule. With need_news False the news answer may
    still be unknown (used to shortlist before the news check)."""
    held = [e["ticker"] for e in evals if e["ticker"] in holdings]
    picks, failed, skipped = [], [], []
    for ev in sorted(evals, key=rank_key):
        if ev["ticker"] in holdings:
            continue
        missing = [m for m in ev["missing"] if need_news or m != "news"]
        if ev["failed"]:
            failed.append({"ticker": ev["ticker"], "failed": list(ev["failed"]),
                           "met": ev["met"], "total": ev["total"]})
        elif missing:
            skipped.append({"ticker": ev["ticker"], "missing": missing})
        else:
            picks.append(ev)
    return {"picks": picks[:max(limit, 0)], "failed": failed, "skipped": skipped, "held": held}


def apply_request(profile_rules: dict, changes: dict) -> tuple[dict, list[str]]:
    """Apply a request to the profile rules. Returns (rules, beyond_profile).
    Narrowing is normal. Loosening is applied but listed in `beyond_profile`, and the answer must say so."""
    for key in changes:
        if key not in REQUEST_KEYS:
            raise ValueError(f"unknown request key {key!r}, known: {', '.join(REQUEST_KEYS)}")
    rules = {k: (list(v) if isinstance(v, list) else v) for k, v in profile_rules.items()}
    beyond: list[str] = []

    if "max_payout_ratio" in changes:
        v = changes["max_payout_ratio"]
        if not _num(v) or not 0 < v <= 1:
            raise ValueError("max_payout_ratio must be above 0 and at most 1")
        if v > profile_rules.get("max_payout_ratio", 1):
            beyond.append("max_payout_ratio")
        rules["max_payout_ratio"] = v
    if "max_yield_pct" in changes:
        v = changes["max_yield_pct"]
        if not _num(v) or v <= 0:
            raise ValueError("max_yield_pct must be above 0")
        if v > profile_rules.get("max_yield_pct", float("inf")):
            beyond.append("max_yield_pct")
        rules["max_yield_pct"] = v
    if "min_yield_pct" in changes:
        v = changes["min_yield_pct"]
        if not _num(v) or v <= 0:
            raise ValueError("min_yield_pct must be above 0")
        rules["min_yield_pct"] = v
    if rules.get("min_yield_pct") is not None and rules.get("max_yield_pct") is not None \
            and rules["min_yield_pct"] > rules["max_yield_pct"]:
        raise ValueError("min_yield_pct is above max_yield_pct")

    excluded = set(profile_rules.get("excluded_types", []))
    for key in ("add_excluded_types", "remove_excluded_types"):
        for t in changes.get(key, []):
            if t not in EXCLUDABLE:
                raise ValueError(f"unknown business type {t!r}")
    if "add_excluded_types" in changes or "remove_excluded_types" in changes:
        excluded |= set(changes.get("add_excluded_types", []))
        removed = set(changes.get("remove_excluded_types", [])) & set(profile_rules.get("excluded_types", []))
        excluded -= set(changes.get("remove_excluded_types", []))
        if removed:
            beyond.append("excluded_types")
        rules["excluded_types"] = sorted(excluded)
    return rules, beyond
