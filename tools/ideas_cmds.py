"""The screen-ideas command: run the rules over the pool and print JSON."""
import json
import sys

from tools.ideas import apply_request, evaluate, pick
from tools.profile import load_profile, validate_profile
from tools.result import Result


def _print(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _read_json(path: str, label: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        print(f"cannot read {label} {path!r}: {e}", file=sys.stderr)
        return None


def _safe(fetch, *args, **kw) -> dict:
    """One failing name never breaks the rest: any error becomes an unavailable result."""
    try:
        return fetch(*args, **kw).to_dict()
    except Exception as e:  # noqa: BLE001
        return Result.unavailable(f"{type(e).__name__}: {e}").to_dict()


def cmd_screen(args, as_of, f) -> int:
    try:
        profile = load_profile(args.profile)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    problems = validate_profile(profile)
    if problems:
        print("profile problems:\n" + "\n".join(f"- {p}" for p in problems), file=sys.stderr)
        return 2

    rules = dict(profile["rules"], excluded_types=list(profile["excluded_types"]))
    beyond: list[str] = []
    if args.request:
        try:
            changes = json.loads(args.request)
        except ValueError as e:
            print(f"bad --request, not JSON: {e}", file=sys.stderr)
            return 2
        if not isinstance(changes, dict):
            print("bad --request, use one JSON object", file=sys.stderr)
            return 2
        try:
            rules, beyond = apply_request(rules, changes)
        except ValueError as e:
            print(f"bad --request: {e}", file=sys.stderr)
            return 2

    news = None
    if args.news:
        news = _read_json(args.news, "news file")
        if not isinstance(news, dict) or not all(isinstance(v, bool) for v in news.values()):
            if news is not None:
                print("news file must be one JSON object of TICKER: true or false", file=sys.stderr)
            return 2

    as_of_iso = as_of.isoformat()
    evals = []
    for entry in profile["pool"]:
        t = entry["ticker"]
        evals.append(evaluate({
            "ticker": t,
            "numbers": _safe(f["numbers"], t, as_of, cik=entry["cik"], ttm=True),
            "prices": _safe(f["prices"], t, as_of),
            "news_high": None if news is None else news.get(t),
            "news_sources": [],
        }, rules))

    final = news is not None
    out = pick(evals, profile["holdings"], limit=3 if final else len(evals), need_news=final)
    _print({
        "phase": "final" if final else "shortlist",
        "as_of": as_of_iso,
        "rules_used": rules,
        "beyond_profile": beyond,
        "checked": len(evals),
        **out,
    })
    return 0


def cmd_build(args) -> int:
    """Turn a final screen-ideas result into the checked Russian message file."""
    import os

    from tools.answer import check_answer
    from tools.ideas_message import build_ideas_message

    try:
        profile = load_profile(args.profile)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    problems = validate_profile(profile)
    if problems:
        print("profile problems:\n" + "\n".join(f"- {p}" for p in problems), file=sys.stderr)
        return 2
    result = _read_json(args.result, "result file")
    if not isinstance(result, dict):
        if result is not None:
            print("result file must hold the screen-ideas JSON object", file=sys.stderr)
        return 2
    try:
        text = build_ideas_message(result, args.as_of, profile)
    except (ValueError, KeyError, TypeError) as e:
        print(f"cannot build the message: {e}", file=sys.stderr)
        return 2
    problems = check_answer(text)
    if problems:
        _print({"ok": False, "problems": problems})
        return 1
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(json.dumps({"ok": True, "problems": [], "path": args.out}, ensure_ascii=False))
    return 0
