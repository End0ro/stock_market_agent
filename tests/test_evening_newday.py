import json

from tests.test_digest_evening_floor import D, event, result
from tools.__main__ import main
from tools.digest import _urgent_picks, urgent_for_agents
from tools.evening import build_evening, check_state, evening_states, prior_close_dates

PREV = "2026-11-26"


def chk(day=-1.0, drop=-2.0, close_date=D):
    return {"price": {"status": "ok", "close": 100.0, "close_date": close_date,
                      "day_change_pct": day, "drop_from_20d_high_pct": drop,
                      "url": "https://finance.yahoo.com/quote/KO/history/", "comment": "c"},
            "news": {"status": "ok", "events": [], "notes": []}}


def test_new_day_drop_on_the_same_level_is_new():
    got = check_state(chk(day=-6.0), set(), None, "warning", PREV)
    assert got == {"state": "full", "reasons": ["price"]}


def test_same_close_date_and_same_level_stays_quiet():
    assert check_state(chk(day=-6.0), set(), None, "warning", D)["state"] == "quiet"


def test_missing_prior_close_date_counts_as_different():
    assert check_state(chk(day=-6.0), set(), None, "warning", None)["state"] == "full"


def test_new_day_and_calm_move_stays_quiet():
    assert check_state(chk(day=-1.0), set(), None, "none", PREV)["state"] == "quiet"


def test_long_drawdown_on_a_new_day_does_not_trigger():
    got = check_state(chk(day=-1.0, drop=-27.0), set(), None, "urgent", PREV)
    assert got["state"] == "quiet"


def test_without_prior_close_date_the_old_rule_stays():
    assert check_state(chk(day=-6.0), set(), None, "warning")["state"] == "quiet"


def test_prior_close_dates_come_from_the_last_record():
    old = {"stocks": {"KO": {"close_date": "2026-11-20"}}}
    last = {"stocks": {"KO": {"close_date": PREV}, "NVDA": {}, "AAPL": {"close_date": 5}}}
    assert prior_close_dates([old, last]) == {"KO": PREV, "NVDA": None, "AAPL": None}
    assert prior_close_dates([]) == {}


def test_evening_states_passes_the_dates():
    checks = {"KO": chk(day=-6.0)}
    got = evening_states(["KO"], checks, None, None, {"KO": "warning"}, {"KO": PREV})
    assert got["KO"]["reasons"] == ["price"]
    same = evening_states(["KO"], checks, None, None, {"KO": "warning"}, {"KO": D})
    assert same["KO"]["state"] == "quiet"
    old = evening_states(["KO"], checks, None, None, {"KO": "warning"})
    assert old["KO"]["state"] == "quiet"


def kinds(prior, dates, **kw):
    items, _ = _urgent_picks({"KO": result(**kw)}, 2, {}, None, prior, dates)
    return [i[1] for i in items]


def test_message_shows_a_new_day_drop_on_the_same_level():
    assert kinds({"KO": "warning"}, {"KO": PREV}, day=-6.0) == ["price"]
    assert kinds({"KO": "warning"}, {}, day=-6.0) == ["price"]


def test_message_hides_the_same_day_same_level_alert():
    assert kinds({"KO": "warning"}, {"KO": D}, day=-6.0) == []


def test_message_hides_a_long_drawdown_on_a_new_day():
    assert kinds({"KO": "urgent"}, {"KO": PREV}, day=-1.0, drop=-27.0) == []


def test_message_without_dates_keeps_the_old_rule():
    assert kinds({"KO": "warning"}, None, day=-6.0) == []


def test_urgent_for_agents_uses_the_dates():
    out = urgent_for_agents({"KO": result(day=-6.0)}, prior={"KO": "warning"}, prior_dates={"KO": PREV})
    assert [i["kind"] for i in out["KO"]["items"]] == ["price"]
    assert urgent_for_agents({"KO": result(day=-6.0)}, prior={"KO": "warning"},
                             prior_dates={"KO": D}) == {}


def test_build_evening_shows_the_price_line_on_a_new_day():
    st = {"KO": {"state": "full", "reasons": ["price"]}}
    text = build_evening(st, {"KO": result(day=-6.0)}, D, prior={"KO": "warning"},
                         prior_dates={"KO": PREV})
    assert "KO: цена, внимание:" in text
    same = build_evening(st, {"KO": result(day=-6.0)}, D, prior={"KO": "warning"},
                         prior_dates={"KO": D})
    assert "цена в 20:00" not in same


def run(capsys, argv):
    code = main(argv)
    return code, capsys.readouterr().out


def write(tmp_path, level, close_date, day):
    rec = tmp_path / "rec"
    rec.mkdir()
    stock = {"verdict": "watch", "alert_level": level, "headlines": []}
    if close_date:
        stock["close_date"] = close_date
    (rec / f"{PREV}.json").write_text(json.dumps(
        {"version": 1, "slot": "morning", "as_of": PREV, "stocks": {"KO": stock}}), encoding="utf-8")
    checks = tmp_path / "checks.json"
    checks.write_text(json.dumps({"KO": chk(day=day)}), encoding="utf-8")
    return str(rec), str(checks)


def test_cli_evening_check_new_day_drop_on_the_same_level(tmp_path, capsys):
    rec, checks = write(tmp_path, "warning", PREV, -6.0)
    code, out = run(capsys, ["evening-check", "KO", "--as-of", D, "--checks", checks,
                             "--records-dir", rec])
    o = json.loads(out)
    assert code == 0 and o["full"] == ["KO"] and o["states"]["KO"]["reasons"] == ["price"]


def test_cli_evening_check_same_close_date_is_quiet(tmp_path, capsys):
    rec, checks = write(tmp_path, "warning", D, -6.0)
    _, out = run(capsys, ["evening-check", "KO", "--as-of", D, "--checks", checks,
                          "--records-dir", rec])
    assert json.loads(out)["quiet"] == ["KO"]


def test_cli_urgent_items_evening_uses_the_dates(tmp_path, capsys):
    rec, _ = write(tmp_path, "warning", PREV, -6.0)
    res = tmp_path / "res"
    res.mkdir()
    (res / f"KO-{D}.json").write_text(json.dumps(result(day=-6.0)), encoding="utf-8")
    _, out = run(capsys, ["urgent-items", "KO", "--as-of", D, "--results-dir", str(res),
                          "--records-dir", rec, "--slot", "evening"])
    assert "KO" in json.loads(out)["tickers"]
