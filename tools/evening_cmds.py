# tools/evening_cmds.py
import json
import sys

from tools.dashboard import write_report
from tools.dates import parse_date
from tools.digest import load_results
from tools.evening import build_evening, evening_states, prior_close_dates, prior_levels, valid_result
from tools.records import load_records_before, seen_from, since_date


def _print(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def evening_memory(records_dir: str, as_of: str):
    """What the earlier records say: (seen, since, prior levels, prior close dates)."""
    records = load_records_before(records_dir, as_of, "evening")
    return (seen_from(records), since_date(records[-1] if records else None, as_of),
            prior_levels(records), prior_close_dates(records))


def _context(args):
    """(as_of, tickers, states, seen, since, prior, prior_dates), or None after printing the problem."""
    try:
        as_of = parse_date(args.as_of).isoformat()
    except ValueError:
        print(f"bad date {args.as_of!r}, use YYYY-MM-DD", file=sys.stderr)
        return None
    try:
        with open(args.checks, encoding="utf-8") as fh:
            checks = json.load(fh)
    except (OSError, ValueError) as e:
        print(f"cannot read {args.checks!r}: {e}", file=sys.stderr)
        return None
    if not isinstance(checks, dict):
        print("checks file must hold one JSON object", file=sys.stderr)
        return None
    tickers = [t.upper() for t in args.tickers]
    seen, since, prior, prior_dates = evening_memory(args.records_dir, as_of)
    states = evening_states(tickers, checks, seen, since, prior, prior_dates)
    return as_of, tickers, states, seen, since, prior, prior_dates, checks


def cmd_check(args) -> int:
    ctx = _context(args)
    if ctx is None:
        return 2
    as_of, tickers, states = ctx[:3]
    names = list(states)
    _print({"as_of": as_of, "states": states,
            "full": [t for t in names if states[t]["state"] == "full"],
            "quiet": [t for t in names if states[t]["state"] == "quiet"],
            "failed": [t for t in names if states[t]["state"] == "failed"]})
    return 0


def cmd_build(args) -> int:
    ctx = _context(args)
    if ctx is None:
        return 2
    as_of, tickers, states, seen, since, prior, prior_dates, checks = ctx
    explain = None
    if args.explain:
        try:
            with open(args.explain, encoding="utf-8") as fh:
                explain = json.load(fh)
        except (OSError, ValueError) as e:
            print(f"explain file unusable, using the safe options line: {e}", file=sys.stderr)
        if not isinstance(explain, dict):
            explain = {}
    results = load_results(args.results_dir, tickers, as_of)
    full = {t: results[t] for t, state in states.items()
            if state["state"] == "full" and valid_result(results.get(t))}
    prices = {t: checks[t].get("price") if isinstance(checks.get(t), dict) else None for t in states}
    morning = None
    if args.dashboard:
        morning = next((record for record in reversed(load_records_before(args.records_dir, as_of, "evening"))
                        if record.get("as_of") == as_of and record.get("slot", "morning") == "morning"), {})
    text = build_evening(states, results, as_of, seen=seen, since=since, prior=prior,
                         explain=explain, prior_dates=prior_dates, morning=morning, prices=prices)
    return write_report(args, text, "evening", as_of, results=full, prices=prices, morning=morning)
