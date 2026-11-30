import argparse
import json
import os
import re
import sys

from tools.answer import send_answer
from tools.closed_day import build_closed_digest, drop_seen, price_for_digest
from tools.dashboard import write_report
from tools.dates import parse_date
from tools.digest import build_digest, load_results, urgent_for_agents
from tools.market import get_index_prices, get_market_news
from tools.market_calendar import market_status
from tools.news import details, get_news, headlines
from tools.numbers import get_numbers, pe_annualized
from tools.prices import get_prices
from tools.records import load_records_before, seen_from, since_date
from tools import evening_cmds, ideas_cmds, records_cmds
from tools.evening import prior_close_dates, prior_levels
from tools.report_check import check_report
from tools.result import Result
from tools.sec import check_cik
from tools.save_result import build_result, validate_roles
from tools.telegram import send_message
from tools.watchlist import load_watchlist

PE_KEY = "pe_last_quarter_x4"


def _memory(records_dir, as_of, slot="morning"):
    """The no-repeat memory from all earlier records: (seen urls, since date), or (None, None)."""
    if not records_dir:
        return None, None
    records = load_records_before(records_dir, as_of, slot)
    return seen_from(records), since_date(records[-1] if records else None, as_of)


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m tools")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("watchlist")
    for name in ("news", "prices", "numbers"):
        s = sub.add_parser(name)
        s.add_argument("ticker")
        s.add_argument("--as-of", required=True, dest="as_of")
        if name == "news":
            s.add_argument("--days", type=int, default=7)
            s.add_argument("--headlines", action="store_true")
            s.add_argument("--ids")
            s.add_argument("--names")
        if name == "numbers":
            s.add_argument("--cik")
            s.add_argument("--ttm", action="store_true")
    si = sub.add_parser("screen-ideas")
    si.add_argument("--as-of", required=True, dest="as_of")
    si.add_argument("--profile", default="profile/client.json")
    si.add_argument("--request")
    si.add_argument("--news")
    bi = sub.add_parser("build-ideas")
    bi.add_argument("--as-of", required=True, dest="as_of")
    bi.add_argument("--profile", default="profile/client.json")
    bi.add_argument("--result", required=True)
    bi.add_argument("--out", required=True)
    cc = sub.add_parser("check-cik")
    cc.add_argument("ticker")
    cc.add_argument("--cik", required=True)
    c = sub.add_parser("check-report")
    c.add_argument("path")
    d = sub.add_parser("build-digest")
    d.add_argument("tickers", nargs="+")
    d.add_argument("--as-of", required=True, dest="as_of")
    d.add_argument("--results-dir", default="backtest/results", dest="results_dir")
    d.add_argument("--records-dir", default=None, dest="records_dir")
    d.add_argument("--out", required=True)
    d.add_argument("--dashboard", metavar="JSON_PATH")
    d.add_argument("--explain", default=None)
    u = sub.add_parser("urgent-items")
    u.add_argument("tickers", nargs="+")
    u.add_argument("--as-of", required=True, dest="as_of")
    u.add_argument("--results-dir", default="backtest/results", dest="results_dir")
    u.add_argument("--records-dir", default=None, dest="records_dir")
    u.add_argument("--slot", choices=("morning", "evening"), default="morning")
    t = sub.add_parser("send-telegram")
    g = t.add_mutually_exclusive_group(required=True)
    g.add_argument("--text")
    g.add_argument("--file")
    s = sub.add_parser("save-result")
    s.add_argument("ticker")
    s.add_argument("--as-of", required=True, dest="as_of")
    s.add_argument("--roles", required=True)
    s.add_argument("--report", required=True)
    s.add_argument("--attempts", type=int, choices=[1, 2], default=1)
    s.add_argument("--results-dir", default="backtest/results", dest="results_dir")
    m = sub.add_parser("market-status")
    m.add_argument("--as-of", required=True, dest="as_of")
    cd = sub.add_parser("build-closed-digest")
    cd.add_argument("tickers", nargs="+")
    cd.add_argument("--as-of", required=True, dest="as_of")
    cd.add_argument("--news", required=True)
    cd.add_argument("--records-dir", default=None, dest="records_dir")
    cd.add_argument("--out", required=True)
    cd.add_argument("--dashboard", metavar="JSON_PATH")
    for name in ("records-save", "records-compare"):
        r = sub.add_parser(name)
        r.add_argument("tickers", nargs="+")
        r.add_argument("--as-of", required=True, dest="as_of")
        r.add_argument("--results-dir", default="backtest/results", dest="results_dir")
        r.add_argument("--records-dir", default="records", dest="records_dir")
        if name == "records-save":
            r.add_argument("--slot", choices=("morning", "evening", "closed"), default="morning")
            r.add_argument("--checks", default=None)
            r.add_argument("--news", default=None)
            r.add_argument("--digest", default=None)
    rp = sub.add_parser("records-pull")
    rp.add_argument("--records-dir", default="records", dest="records_dir")
    rq = sub.add_parser("records-push")
    rq.add_argument("--as-of", required=True, dest="as_of")
    rq.add_argument("--records-dir", default="records", dest="records_dir")
    rq.add_argument("--slot", choices=("morning", "evening", "closed"), default="morning")
    pv = sub.add_parser("previous-verdict")
    pv.add_argument("ticker")
    pv.add_argument("--as-of", required=True, dest="as_of")
    pv.add_argument("--records-dir", default="records", dest="records_dir")
    pv.add_argument("--slot", choices=("morning", "evening", "qa"), default="morning")
    ec = sub.add_parser("evening-check")
    ec.add_argument("tickers", nargs="+")
    ec.add_argument("--as-of", required=True, dest="as_of")
    ec.add_argument("--checks", required=True)
    ec.add_argument("--records-dir", default="records", dest="records_dir")
    be = sub.add_parser("build-evening")
    be.add_argument("tickers", nargs="+")
    be.add_argument("--as-of", required=True, dest="as_of")
    be.add_argument("--checks", required=True)
    be.add_argument("--results-dir", default="backtest/results", dest="results_dir")
    be.add_argument("--records-dir", default="records", dest="records_dir")
    be.add_argument("--explain", default=None)
    be.add_argument("--out", required=True)
    be.add_argument("--dashboard", metavar="JSON_PATH")
    mn = sub.add_parser("market-news")
    mn.add_argument("--limit", type=int, default=10)
    ip = sub.add_parser("index-prices")
    ip.add_argument("--as-of", required=True, dest="as_of")
    sa = sub.add_parser("send-answer")
    sa.add_argument("--file", required=True)
    sa.add_argument("--attempt", type=int, choices=[1, 2], default=1)
    return p


def _add_pe(res, ticker, as_of, fetch_prices):
    if res.status != "ok":
        return
    missing = res.data.setdefault("missing", [])
    eps = res.data.get("fields", {}).get("eps_diluted_quarter")
    pr = fetch_prices(ticker, as_of)
    pe = None
    if eps is not None and pr.status == "ok":
        completed = pr.data["last_completed_close"] if pr.data.get("price_kind") == "intraday" else pr.data
        close = completed["close"]
        pe = pe_annualized(close, eps["value"])
        if pe is not None:
            res.data[PE_KEY] = {
                "value": pe,
                "close": close,
                "close_date": completed["close_date"],
                "eps_quarter": eps["value"],
                "eps_period_start": eps.get("period_start"),
                "eps_period_end": eps.get("period_end"),
                "sources": [pr.sources[0], eps["url"]],
            }
    if pe is None and PE_KEY not in missing:
        missing.append(PE_KEY)


def main(argv: list[str] | None = None, fetchers: dict | None = None) -> int:
    try:
        args = _parser().parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if args.cmd == "watchlist":
        try:
            watchlist = load_watchlist()
        except (OSError, ValueError) as exc:
            print(json.dumps({"ok": False, "reason": str(exc)}, ensure_ascii=False))
            return 2
        print(json.dumps({"ok": True, "tickers": list(watchlist)}, ensure_ascii=False))
        return 0
    if args.cmd == "check-report":
        try:
            with open(args.path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError as e:
            print(f"cannot read {args.path!r}: {e}", file=sys.stderr)
            return 2
        problems = check_report(text)
        print(json.dumps({"ok": not problems, "problems": problems}, ensure_ascii=False))
        return 0 if not problems else 1
    if args.cmd == "send-telegram":
        text = args.text
        if args.file is not None:
            try:
                with open(args.file, encoding="utf-8") as fh:
                    text = fh.read()
            except OSError as e:
                print(f"cannot read {args.file!r}: {e}", file=sys.stderr)
                return 2
        token = os.environ.get("TELEGRAM_BOT_TOKEN")
        chat_id = os.environ.get("TELEGRAM_CHAT_ID")
        if not token or not chat_id:
            print("set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID", file=sys.stderr)
            return 2
        send = (fetchers or {}).get("send", send_message)
        res = send(token, chat_id, text)
        print(json.dumps({"ok": res.ok, "error": res.error}, ensure_ascii=False))
        return 0 if res.ok else 1
    if args.cmd == "send-answer":
        try:
            with open(args.file, encoding="utf-8") as fh:
                text = fh.read()
        except OSError as e:
            print(f"cannot read {args.file!r}: {e}", file=sys.stderr)
            return 2
        token = os.environ.get("TELEGRAM_BOT_TOKEN")
        chat_id = os.environ.get("TELEGRAM_CHAT_ID")
        if not token or not chat_id:
            print("set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID", file=sys.stderr)
            return 2
        out = send_answer(text, args.attempt, token, chat_id, (fetchers or {}).get("send", send_message))
        print(json.dumps(out, ensure_ascii=False))
        return 0 if out["sent"] else 1
    if args.cmd == "market-news":
        if args.limit < 1:
            print("--limit must be 1 or more", file=sys.stderr)
            return 2
        fetch = (fetchers or {}).get("market_news", get_market_news)
        print(json.dumps(fetch(limit=args.limit).to_dict(), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "index-prices":
        try:
            as_of = parse_date(args.as_of)
        except ValueError:
            print(f"bad date {args.as_of!r}, use YYYY-MM-DD", file=sys.stderr)
            return 2
        fetch = (fetchers or {}).get("indexes", get_index_prices)
        print(json.dumps(fetch(as_of).to_dict(), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "save-result":
        ticker = args.ticker.upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", ticker):
            print(f"bad ticker {args.ticker!r}", file=sys.stderr)
            return 2
        try:
            as_of = parse_date(args.as_of).isoformat()
        except ValueError:
            print(f"bad date {args.as_of!r}, use YYYY-MM-DD", file=sys.stderr)
            return 2
        try:
            with open(args.roles, encoding="utf-8") as fh:
                roles = json.load(fh)
            with open(args.report, encoding="utf-8") as fh:
                report_text = fh.read()
        except (OSError, ValueError) as e:
            print(f"cannot read input: {e}", file=sys.stderr)
            return 2
        problems = validate_roles(roles, as_of)
        if problems:
            print(json.dumps({"ok": False, "problems": problems}, ensure_ascii=False))
            return 1
        result = build_result(ticker, as_of, roles, args.report, report_text, args.attempts)
        path = os.path.join(args.results_dir, f"{ticker}-{as_of}.json")
        try:
            os.makedirs(args.results_dir, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(result, fh, ensure_ascii=False, indent=2)
        except OSError as e:
            print(f"cannot write result: {e}", file=sys.stderr)
            return 2
        print(json.dumps({"ok": True, "path": path, "report_check": result["report_check"]},
                         ensure_ascii=False))
        return 0
    if args.cmd == "build-ideas":
        return ideas_cmds.cmd_build(args)
    if args.cmd in ("evening-check", "build-evening"):
        run = {"evening-check": evening_cmds.cmd_check, "build-evening": evening_cmds.cmd_build}
        return run[args.cmd](args)
    if args.cmd == "previous-verdict":
        return records_cmds.cmd_previous(args)
    if args.cmd.startswith("records-"):
        run = {"records-save": records_cmds.cmd_save, "records-compare": records_cmds.cmd_compare,
               "records-pull": records_cmds.cmd_pull, "records-push": records_cmds.cmd_push}
        return run[args.cmd](args)
    if args.cmd in ("market-status", "build-closed-digest"):
        try:
            as_of = parse_date(args.as_of).isoformat()
        except ValueError:
            print(f"bad date {args.as_of!r}, use YYYY-MM-DD", file=sys.stderr)
            return 2
        status = market_status(as_of)
        if args.cmd == "market-status":
            print(json.dumps(status, ensure_ascii=False))
            return 0
        if status["kind"] not in ("holiday", "weekend"):
            print(f"{as_of} is not a holiday or weekend, no closed-day message", file=sys.stderr)
            return 2
        try:
            with open(args.news, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError) as e:
            print(f"cannot read {args.news!r}: {e}", file=sys.stderr)
            return 2
        if not isinstance(data, dict):
            print("news file must hold one JSON object", file=sys.stderr)
            return 2
        by = {t.upper(): data.get(t.upper()) for t in args.tickers}
        fresh_only = bool(args.records_dir)
        if fresh_only:
            seen, since = _memory(args.records_dir, as_of)
            by = drop_seen(by, seen, since)
        fetch_prices = (fetchers or {}).get("prices", get_prices)
        last_close = parse_date(status["last_close"])
        prices = {}
        for t in by:
            try:
                prices[t] = price_for_digest(fetch_prices(t, last_close))
            except Exception as exc:
                print(f"closed digest: {t} price: {exc!r}", file=sys.stderr)
                prices[t] = {"status": "unavailable"}
        text = build_closed_digest(by, as_of, status["reason"], status["last_close"], prices=prices,
                                   fresh_only=fresh_only)
        return write_report(args, text, "closed", as_of, prices=prices)
    if args.cmd in ("build-digest", "urgent-items"):
        try:
            as_of = parse_date(args.as_of).isoformat()
        except ValueError:
            print(f"bad date {args.as_of!r}, use YYYY-MM-DD", file=sys.stderr)
            return 2
        if not os.path.isdir(args.results_dir):
            print(f"results dir not found: {args.results_dir!r}", file=sys.stderr)
            return 2
        slot = getattr(args, "slot", "morning")
        seen, since = _memory(args.records_dir, as_of, slot)
        prior = prior_dates = None
        if slot == "evening":
            earlier = load_records_before(args.records_dir, as_of, slot) if args.records_dir else []
            prior, prior_dates = prior_levels(earlier), prior_close_dates(earlier)
        results = load_results(args.results_dir, args.tickers, as_of)
        if args.cmd == "urgent-items":
            print(json.dumps({"as_of": as_of, "tickers": urgent_for_agents(results, seen, since, prior=prior,
                                                                   prior_dates=prior_dates)},
                             ensure_ascii=False, indent=2))
            return 0
        explain = None
        if args.explain:
            try:
                with open(args.explain, encoding="utf-8") as fh:
                    explain = json.load(fh)
            except (OSError, ValueError) as e:
                print(f"explain file unusable, using the safe options line: {e}", file=sys.stderr)
            if not isinstance(explain, dict):
                explain = {}
        text = build_digest(results, as_of, seen=seen, since=since, explain=explain)
        return write_report(args, text, "morning", as_of, results=results)
    f = {"news": get_news, "prices": get_prices, "numbers": get_numbers, "check_cik": check_cik}
    f.update(fetchers or {})
    if args.cmd == "check-cik":
        res = f["check_cik"](args.ticker.upper(), args.cik)
        print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
        return 0
    try:
        as_of = parse_date(args.as_of)
    except ValueError:
        print(f"bad date {args.as_of!r}, use YYYY-MM-DD", file=sys.stderr)
        return 2
    if args.cmd == "screen-ideas":
        return ideas_cmds.cmd_screen(args, as_of, f)
    ticker = args.ticker.upper()
    if args.cmd == "news" and args.headlines and args.ids is not None:
        print("use --headlines or --ids, not both", file=sys.stderr)
        return 2
    company = {}
    uses_watchlist = (args.cmd == "news" and args.headlines and args.names is None
                      or args.cmd == "numbers" and args.cik is None)
    if uses_watchlist:
        try:
            company = load_watchlist().get(ticker, {})
        except (OSError, ValueError) as exc:
            print(json.dumps(Result.unavailable(f"watchlist: {exc}").to_dict(), ensure_ascii=False))
            return 0
    if args.cmd == "news":
        ids = None
        if args.ids is not None:
            try:
                ids = [int(x) for x in args.ids.split(",")]
            except ValueError:
                print(f"bad --ids {args.ids!r}, use comma-separated integers", file=sys.stderr)
                return 2
        res = f["news"](ticker, as_of, days=args.days)
        if args.headlines:
            names = [n.strip() for n in args.names.split(",") if n.strip()] if args.names else company.get("names")
            res = headlines(res, ticker, names)
        elif ids is not None:
            res = details(res, ids)
    elif args.cmd == "prices":
        res = f["prices"](ticker, as_of)
    else:
        cik = args.cik or company.get("cik")
        kw = {"cik": cik} if cik else {}
        if args.ttm:
            kw["ttm"] = True
        res = f["numbers"](ticker, as_of, **kw)
        _add_pe(res, ticker, as_of, f["prices"])
    print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
