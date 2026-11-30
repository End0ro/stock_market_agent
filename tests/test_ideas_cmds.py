"""Stage 3 step 4: the screen-ideas command, with fake fetchers."""
import json

from tools.__main__ import main
from tools.result import Result

SEC = "https://www.sec.gov/Archives/edgar/data/1/x/"
YAHOO = "https://finance.yahoo.com/quote/X/history/"
PROFILE = "profile/example.json"  # pool PEP, PG, JNJ; holds KO


def num(div):
    f = lambda v: {"value": v, "age_days": 40, "period_end": "2026-09-05", "url": SEC}
    return Result.ok({"ticker": "X", "fields": {
        "dividend_per_share_ttm": f(div), "eps_diluted_ttm": f(10.0),
        "net_income_ttm": f(1_000_000_000)}, "missing": []}, sources=[SEC])


def price(above=True):
    return Result.ok({"close": 100.0, "close_date": "2026-11-25", "day_change_pct": 0.1,
                      "drop_from_20d_high_pct": -1.0, "above_sma200": above, "sma200": 90.0},
                     sources=[YAHOO])


def fetchers(divs=None, above=None, boom=(), calls=None):
    divs = divs or {"PEP": 4.0, "PG": 3.6, "JNJ": 4.8}   # twelve-month dividends: 4.0, 3.6, 4.8 percent
    above = above or {}

    def numbers(ticker, as_of, **kw):
        if calls is not None:
            calls.append((ticker, kw))
        if ticker in boom:
            raise RuntimeError("down")
        return num(divs[ticker])

    def prices(ticker, as_of, **kw):
        if ticker in boom:
            raise RuntimeError("down")
        return price(above.get(ticker, True))

    return {"numbers": numbers, "prices": prices}


def run(capsys, extra, f):
    code = main(["screen-ideas", "--as-of", "2026-11-25", "--profile", PROFILE, *extra], f)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_shortlist_phase_without_news_file(capsys):
    code, out, _ = run(capsys, [], fetchers())
    d = json.loads(out)
    assert code == 0 and d["phase"] == "shortlist"
    assert [e["ticker"] for e in d["picks"]] == ["JNJ", "PEP", "PG"]  # yield order
    assert d["checked"] == 3 and d["skipped"] == [] and d["failed"] == []
    assert d["rules_used"]["max_yield_pct"] == 6.0 and d["beyond_profile"] == []


def test_numbers_get_the_pool_cik(capsys):
    calls = []
    run(capsys, [], fetchers(calls=calls))
    assert ("PEP", {"cik": "0000077476", "ttm": True}) in calls and len(calls) == 3


def test_failing_name_does_not_break_the_rest(capsys):
    code, out, _ = run(capsys, [], fetchers(boom=("PG",)))
    d = json.loads(out)
    assert code == 0
    assert [e["ticker"] for e in d["picks"]] == ["JNJ", "PEP"]
    assert d["skipped"][0]["ticker"] == "PG"
    assert "dividend" in d["skipped"][0]["missing"]


def test_failed_rule_listed(capsys):
    code, out, _ = run(capsys, [], fetchers(above={"PEP": False}))
    d = json.loads(out)
    assert [e["ticker"] for e in d["picks"]] == ["JNJ", "PG"]
    assert d["failed"][0]["ticker"] == "PEP" and d["failed"][0]["failed"] == ["sma200"]


def test_final_phase_with_news_file(tmp_path, capsys):
    news = tmp_path / "news.json"
    news.write_text(json.dumps({"PEP": False, "PG": True}), encoding="utf-8")
    code, out, _ = run(capsys, ["--news", str(news)], fetchers())
    d = json.loads(out)
    assert code == 0 and d["phase"] == "final"
    assert [e["ticker"] for e in d["picks"]] == ["PEP"]
    assert d["failed"][0]["ticker"] == "PG" and d["failed"][0]["failed"] == ["news"]
    assert d["skipped"] == [{"ticker": "JNJ", "missing": ["news"]}]  # not in the news file


def test_request_narrows_and_flags_loosening(capsys):
    code, out, _ = run(capsys, ["--request", '{"max_yield_pct": 3.0}'], fetchers())
    d = json.loads(out)
    assert d["rules_used"]["max_yield_pct"] == 3.0 and d["picks"] == []
    assert all(f["failed"] == ["yield_cap"] for f in d["failed"])
    code, out, _ = run(capsys, ["--request", '{"max_yield_pct": 9.0}'], fetchers())
    assert json.loads(out)["beyond_profile"] == ["max_yield_pct"]


def test_bad_request_json_or_key_returns_2(capsys):
    code, _, err = run(capsys, ["--request", "{nope"], fetchers())
    assert code == 2 and "request" in err
    code, _, err = run(capsys, ["--request", '{"max_risk": 1}'], fetchers())
    assert code == 2 and "max_risk" in err
    code, _, err = run(capsys, ["--request", "[1]"], fetchers())
    assert code == 2


def test_bad_news_file_returns_2(tmp_path, capsys):
    code, _, err = run(capsys, ["--news", str(tmp_path / "missing.json")], fetchers())
    assert code == 2 and "news" in err
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"PEP": "yes"}), encoding="utf-8")
    code, _, err = run(capsys, ["--news", str(bad)], fetchers())
    assert code == 2


def test_bad_profile_returns_2_and_names_the_problem(tmp_path, capsys):
    p = tmp_path / "p.json"
    p.write_text(json.dumps({"language": "ru"}), encoding="utf-8")
    code = main(["screen-ideas", "--as-of", "2026-11-25", "--profile", str(p)], fetchers())
    err = capsys.readouterr().err
    assert code == 2 and "holdings" in err
    code = main(["screen-ideas", "--as-of", "2026-11-25", "--profile", str(tmp_path / "none.json")], fetchers())
    assert code == 2


def test_held_names_are_reported_not_picked(tmp_path, capsys):
    prof = json.load(open(PROFILE, encoding="utf-8"))
    prof["holdings"] = ["PEP"]
    prof["pool"] = [e for e in prof["pool"]]  # PEP stays in the pool on purpose
    p = tmp_path / "p.json"
    p.write_text(json.dumps(prof), encoding="utf-8")
    # a held name in the pool is a profile problem, so the command refuses
    code = main(["screen-ideas", "--as-of", "2026-11-25", "--profile", str(p)], fetchers())
    assert code == 2 and "PEP" in capsys.readouterr().err


def test_bad_date_returns_2(capsys):
    code = main(["screen-ideas", "--as-of", "nope", "--profile", PROFILE], fetchers())
    assert code == 2


# build-ideas: screen result -> message file

def test_build_ideas_writes_a_checked_message(tmp_path, capsys):
    news = tmp_path / "news.json"
    news.write_text(json.dumps({"PEP": False, "PG": False, "JNJ": False}), encoding="utf-8")
    code, out, _ = run(capsys, ["--news", str(news)], fetchers())
    res = tmp_path / "res.json"
    res.write_text(out, encoding="utf-8")
    msg = tmp_path / "out" / "ideas.txt"
    code = main(["build-ideas", "--as-of", "2026-11-25", "--profile", PROFILE,
                 "--result", str(res), "--out", str(msg)])
    d = json.loads(capsys.readouterr().out)
    assert code == 0 and d == {"ok": True, "problems": [], "path": str(msg)}
    text = msg.read_text(encoding="utf-8")
    assert "Идеи по вашим правилам" in text and text.rstrip().endswith("решение принимаете вы.")


def test_build_ideas_refuses_the_shortlist_phase(tmp_path, capsys):
    code, out, _ = run(capsys, [], fetchers())
    res = tmp_path / "res.json"
    res.write_text(out, encoding="utf-8")
    code = main(["build-ideas", "--as-of", "2026-11-25", "--profile", PROFILE,
                 "--result", str(res), "--out", str(tmp_path / "x.txt")])
    assert code == 2 and "final" in capsys.readouterr().err
    assert not (tmp_path / "x.txt").exists()


def test_build_ideas_bad_inputs_return_2(tmp_path, capsys):
    code = main(["build-ideas", "--as-of", "2026-11-25", "--profile", PROFILE,
                 "--result", str(tmp_path / "none.json"), "--out", str(tmp_path / "x.txt")])
    assert code == 2
    bad = tmp_path / "bad.json"
    bad.write_text("[1]", encoding="utf-8")
    code = main(["build-ideas", "--as-of", "2026-11-25", "--profile", PROFILE,
                 "--result", str(bad), "--out", str(tmp_path / "x.txt")])
    assert code == 2
