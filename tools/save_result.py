from tools.report_check import check_report

ROLES = ("news_analyst", "numbers_analyst", "price_analyst", "bull", "bear", "risk_checker")
VERDICTS = ("keep", "watch", "review")
EVENT_KEYS = ("date", "headline", "url", "type", "severity", "why")
ITEM_KEYS = ("name", "value", "period_end", "filed", "url")
PRICE_KEYS = ("status", "close", "close_date", "day_change_pct", "drop_from_20d_high_pct",
              "sma50", "sma200", "url", "comment")
POINT_KEYS = ("claim", "evidence_url")
ANSWER_KEYS = ("bull_claim", "answer", "evidence_url")
RISK_KEYS = ("verdict", "reason", "key_evidence", "rule_problems", "changed_from_previous")


def _missing(obj: dict, keys, where: str) -> list[str]:
    return [f"{where}: missing key {k!r}" for k in keys if k not in obj]


def _items(obj: dict, key: str, keys, where: str) -> tuple[list[str], list]:
    items = obj.get(key)
    if not isinstance(items, list):
        return [f"{where}: {key!r} must be a list"], []
    problems = []
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            problems.append(f"{where}.{key}[{i}]: must be an object")
        else:
            problems += _missing(it, keys, f"{where}.{key}[{i}]")
    return problems, items


def _after(value, as_of: str) -> bool:
    return isinstance(value, str) and value > as_of


def _news(r: dict, as_of: str) -> list[str]:
    problems = _missing(r, ("status", "notes"), "news_analyst")
    more, events = _items(r, "events", EVENT_KEYS, "news_analyst")
    problems += more
    for i, e in enumerate(events):
        if isinstance(e, dict) and _after(e.get("date"), as_of):
            problems.append(f"news_analyst.events[{i}]: date {e['date']} is after {as_of}")
    return problems


def _numbers(r: dict, as_of: str) -> list[str]:
    problems = _missing(r, ("status", "missing"), "numbers_analyst")
    more, items = _items(r, "items", ITEM_KEYS, "numbers_analyst")
    problems += more
    if "notes" in r and not isinstance(r["notes"], list):
        problems.append("numbers_analyst: 'notes' must be a list")
    for i, it in enumerate(items):
        if isinstance(it, dict) and _after(it.get("filed"), as_of):
            problems.append(f"numbers_analyst.items[{i}]: filed {it['filed']} is after {as_of}")
    return problems


def _price(r: dict, as_of: str) -> list[str]:
    problems = _missing(r, PRICE_KEYS, "price_analyst")
    if _after(r.get("close_date"), as_of):
        problems.append(f"price_analyst: close_date {r['close_date']} is after {as_of}")
    if r.get("status") == "ok" and "price_kind" in r:
        if r["price_kind"] not in ("close", "intraday"):
            problems.append("price_analyst: price_kind must be close or intraday")
        if r["price_kind"] == "intraday":
            previous = r.get("last_completed_close")
            previous_date = previous.get("close_date") if isinstance(previous, dict) else None
            if (not isinstance(previous_date, str) or not isinstance(r.get("close_date"), str)
                    or previous_date >= r["close_date"]):
                problems.append("price_analyst: intraday price needs a completed close from an earlier session")
    return problems


def _bull(r: dict, as_of: str) -> list[str]:
    return _items(r, "points", POINT_KEYS, "bull")[0]


def _bear(r: dict, as_of: str) -> list[str]:
    problems = _items(r, "points", POINT_KEYS, "bear")[0]
    problems += _items(r, "answers_to_bull", ANSWER_KEYS, "bear")[0]
    return problems


def _risk(r: dict, as_of: str) -> list[str]:
    problems = _missing(r, RISK_KEYS, "risk_checker")
    if "verdict" in r and r["verdict"] not in VERDICTS:
        problems.append(f"risk_checker: verdict {r['verdict']!r} is not one of {', '.join(VERDICTS)}")
    for key in ("key_evidence", "rule_problems"):
        if key in r and not isinstance(r[key], list):
            problems.append(f"risk_checker: {key!r} must be a list")
    return problems


CHECKS = {"news_analyst": _news, "numbers_analyst": _numbers, "price_analyst": _price,
          "bull": _bull, "bear": _bear, "risk_checker": _risk}


def failed_role(roles: dict) -> str | None:
    for name in ROLES:
        r = roles.get(name)
        if isinstance(r, dict) and "invalid_output" in r:
            return name
    return None


def validate_roles(roles, as_of: str) -> list[str]:
    if not isinstance(roles, dict):
        return ["roles file must hold one JSON object"]
    problems = [f"unknown role {k!r}" for k in roles if k not in ROLES]
    problems += [f"missing role {n!r} (use null if it was not run)" for n in ROLES if n not in roles]
    if problems:
        return problems
    failed = failed_role(roles)
    for name in ROLES:
        r = roles[name]
        if r is None:
            if failed is None:
                problems.append(f"{name}: null, but no role failed")
        elif not isinstance(r, dict):
            problems.append(f"{name}: must be an object")
        elif "invalid_output" not in r:
            problems += CHECKS[name](r, as_of)
    return problems


def build_result(ticker: str, as_of: str, roles: dict, report_path: str,
                 report_text: str, attempts: int) -> dict:
    failed = failed_role(roles)
    if failed:
        verdict, reason = "review", f"analysis failed: {failed.replace('_', '-')}"
    else:
        verdict, reason = roles["risk_checker"]["verdict"], roles["risk_checker"]["reason"]
    news = roles["news_analyst"]
    events = news.get("events", []) if isinstance(news, dict) else []
    high = [e for e in events if isinstance(e, dict) and e.get("severity") == "high"]
    problems = check_report(report_text)
    return {
        "ticker": ticker,
        "as_of": as_of,
        "verdict": verdict,
        "reason": reason,
        "high_severity_events": high,
        "roles": roles,
        "report_path": report_path,
        "report_check": {"ok": not problems, "problems": problems, "attempts": attempts},
    }
