import json
import sys

from tools.dates import parse_date
from tools.digest import load_results
from tools.evening import evening_states, unchecked_tickers
from tools.evening_cmds import evening_memory
from tools.records import (build_closed_record, build_evening_record, build_record, compare,
                           latest_before, previous_verdict, shown_only, write_record)
from tools import records_git


def _date(raw: str):
    try:
        return parse_date(raw).isoformat()
    except ValueError:
        print(f"bad date {raw!r}, use YYYY-MM-DD", file=sys.stderr)
        return None


def _print(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def _record_for(args, as_of: str) -> dict:
    results = load_results(args.results_dir, args.tickers, as_of)
    return build_record(results, as_of)


def _build(args, as_of: str):
    """The record for the chosen slot, or None after printing what is missing."""
    slot = args.slot
    if slot == "morning":
        return _record_for(args, as_of)
    path = args.checks if slot == "evening" else args.news
    flag = "--checks" if slot == "evening" else "--news"
    if not path:
        print(f"records-save --slot {slot} needs {flag}", file=sys.stderr)
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as e:
        print(f"cannot read {path!r}: {e}", file=sys.stderr)
        return None
    if not isinstance(data, dict):
        print(f"{path!r} must hold one JSON object", file=sys.stderr)
        return None
    keep = {t.upper(): data.get(t.upper()) for t in args.tickers}
    if slot == "closed":
        if args.digest:
            try:
                with open(args.digest, encoding="utf-8") as fh:
                    text = fh.read()
            except (OSError, ValueError) as e:
                print(f"cannot read {args.digest!r}: {e}", file=sys.stderr)
                return None
            keep = shown_only(keep, text)
        return build_closed_record(keep, as_of)
    results = load_results(args.results_dir, args.tickers, as_of)
    seen, since, prior, prior_dates = evening_memory(args.records_dir, as_of)
    states = evening_states(list(keep), keep, seen, since, prior, prior_dates)
    return build_evening_record(keep, results, as_of, skip_news=unchecked_tickers(states, results))


def cmd_save(args) -> int:
    as_of = _date(args.as_of)
    if as_of is None:
        return 2
    record = _build(args, as_of)
    if record is None:
        return 2
    if not record["stocks"]:
        _print({"ok": False, "problem": "no valid results"})
        return 1
    try:
        path = write_record(record, args.records_dir)
    except OSError as e:
        print(f"cannot write record: {e}", file=sys.stderr)
        return 2
    _print({"ok": True, "path": path, "stocks": list(record["stocks"])})
    return 0


def cmd_compare(args) -> int:
    as_of = _date(args.as_of)
    if as_of is None:
        return 2
    record = _record_for(args, as_of)
    if not record["stocks"]:
        _print({"ok": False, "problem": "no valid results"})
        return 1
    out = compare(latest_before(args.records_dir, as_of), record)
    _print({"ok": True, **out})
    return 0


def cmd_pull(args) -> int:
    out = records_git.pull(args.records_dir)
    _print(out)
    return 0 if out["ok"] else 1


def cmd_push(args) -> int:
    as_of = _date(args.as_of)
    if as_of is None:
        return 2
    out = records_git.push(as_of, args.records_dir, slot=args.slot)
    _print(out)
    return 0 if out["ok"] else 1


def cmd_previous(args) -> int:
    as_of = _date(args.as_of)
    if as_of is None:
        return 2
    found = previous_verdict(args.records_dir, args.ticker.upper(), as_of, args.slot)
    print("none" if found is None else json.dumps(found, ensure_ascii=False))
    return 0
