import json

import pytest

from tests.test_digest import D, ev, res, with_price
from tests.test_digest_cli import run, write_result
from tests.test_explain import GOOD_OPTIONS, GOOD_RISK
from tools.explain import FALLBACK_OPTIONS


def alert():
    return with_price(res(), day_change_pct=-6.0, drop_from_20d_high_pct=-27.86)


def test_urgent_items_prints_the_agent_input(tmp_path, capsys):
    write_result(tmp_path, "NVDA", alert())
    write_result(tmp_path, "KO", res())
    code, out, _ = run(capsys, ["urgent-items", "NVDA", "KO", "--as-of", D,
                                "--results-dir", str(tmp_path)])
    data = json.loads(out)
    assert code == 0 and data["as_of"] == D
    assert list(data["tickers"]) == ["NVDA"]
    assert data["tickers"]["NVDA"]["items"][0]["id"] == "price"


def test_urgent_items_calm_day_is_empty(tmp_path, capsys):
    write_result(tmp_path, "KO", res())
    code, out, _ = run(capsys, ["urgent-items", "KO", "--as-of", D, "--results-dir", str(tmp_path)])
    assert code == 0 and json.loads(out)["tickers"] == {}


def test_urgent_items_uses_the_records_memory(tmp_path, capsys):
    write_result(tmp_path, "NVDA", res(events=[ev(url="https://n/old")]))
    rec = tmp_path / "rec"
    rec.mkdir()
    (rec / "2026-11-24.json").write_text(json.dumps({
        "version": 1, "as_of": "2026-11-24",
        "stocks": {"NVDA": {"verdict": "watch", "headlines": [
            {"url": "https://n/old", "date": "2026-11-24", "severity": "high"}]}}}), encoding="utf-8")
    code, out, _ = run(capsys, ["urgent-items", "NVDA", "--as-of", D,
                                "--results-dir", str(tmp_path), "--records-dir", str(rec)])
    assert code == 0 and json.loads(out)["tickers"] == {}


def test_urgent_items_bad_date_and_missing_dir(tmp_path, capsys):
    code, _, err = run(capsys, ["urgent-items", "KO", "--as-of", "25-11-2026"])
    assert code == 2 and "bad date" in err
    code, _, err = run(capsys, ["urgent-items", "KO", "--as-of", D,
                                "--results-dir", str(tmp_path / "nope")])
    assert code == 2 and "results dir not found" in err


def test_build_digest_adds_explanations(tmp_path, capsys):
    write_result(tmp_path, "NVDA", alert())
    ex = tmp_path / "explain.json"
    ex.write_text(json.dumps({"NVDA": {"items": [
        {"id": "price", "risk_ru": GOOD_RISK, "options_ru": GOOD_OPTIONS}]}}), encoding="utf-8")
    out = tmp_path / "d.md"
    code, o, _ = run(capsys, ["build-digest", "NVDA", "--as-of", D, "--results-dir", str(tmp_path),
                              "--explain", str(ex), "--out", str(out)])
    assert code == 0 and json.loads(o)["ok"] is True
    assert f"    Риск: {GOOD_RISK}" in out.read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("content", [None, "{bad", "[1, 2]"])
def test_build_digest_unusable_explain_file_falls_back(tmp_path, capsys, content):
    write_result(tmp_path, "NVDA", alert())
    ex = tmp_path / "explain.json"
    if content is not None:
        ex.write_text(content, encoding="utf-8")
    out = tmp_path / "d.md"
    code, _, _ = run(capsys, ["build-digest", "NVDA", "--as-of", D, "--results-dir", str(tmp_path),
                              "--explain", str(ex), "--out", str(out)])
    text = out.read_text(encoding="utf-8")
    assert code == 0
    assert f"    Варианты: {FALLBACK_OPTIONS}" in text.splitlines()
    assert "Риск:" not in text


def test_build_digest_without_explain_keeps_the_old_layout(tmp_path, capsys):
    write_result(tmp_path, "NVDA", alert())
    out = tmp_path / "d.md"
    code, _, _ = run(capsys, ["build-digest", "NVDA", "--as-of", D, "--results-dir", str(tmp_path),
                              "--out", str(out)])
    text = out.read_text(encoding="utf-8")
    assert code == 0 and "Варианты:" not in text and "Риск:" not in text
