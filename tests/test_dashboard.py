import json
from types import SimpleNamespace

from tools import dashboard
from tools.report_check import DISCLAIMER


def test_dashboard_keeps_previous_snapshot_on_invalid_report_or_replace_error(tmp_path, monkeypatch, capsys):
    out = tmp_path / "report.md"
    snapshot = tmp_path / "snapshot.json"
    args = SimpleNamespace(out=str(out), dashboard=str(snapshot))
    morning = f"Утренний отчет на 2026-11-27\nСрочного нет.\n{DISCLAIMER}"
    assert dashboard.write_report(args, morning, "morning", "2026-11-27") == 0
    prior = snapshot.read_bytes()
    assert dashboard.write_report(args, "bad report", "evening", "2026-11-27") == 1
    assert snapshot.read_bytes() == prior

    def fail_replace(_temp, _destination):
        raise PermissionError("cannot replace snapshot")

    monkeypatch.setattr(dashboard.os, "replace", fail_replace)
    capsys.readouterr()
    evening = morning.replace("Утренний", "Вечерний")
    assert dashboard.write_report(args, evening, "evening", "2026-11-27") == 0
    assert json.loads(capsys.readouterr().out)["dashboard_updated"] is False
    assert out.read_text() == evening
    assert snapshot.read_bytes() == prior
    assert sorted(path.name for path in tmp_path.iterdir()) == ["report.md", "snapshot.json"]


def test_snapshot_financials_use_the_sec_concept_and_both_pe_sources():
    date = "2026-11-27"
    eps = {"name": "eps_diluted_quarter", "value": 2.02, "period_end": "2026-06-27", "url": "https://sec.gov/eps"}
    dividend = {**eps, "name": "dividend_per_share_quarter", "value": 0.27,
                "concept": "CommonStockDividendsPerShareDeclared"}
    pe = {**eps, "name": "pe_last_quarter_x4", "value": 44.01, "url": "https://finance.yahoo.com/quote/AAPL/history/"}
    result = {"verdict": "watch", "roles": {"numbers_analyst": {"items": [eps, dividend, pe]}}}
    data = dashboard.snapshot(f"Утренний отчет на {date}\nСрочного нет.\n{DISCLAIMER}",
                              "morning", date, {"AAPL": result}, {})
    fields = data["stocks"][0]["financials"]
    assert fields[1]["label"] == "Объявленный дивиденд на акцию"
    assert fields[2]["period_end"] == "2026-06-27"
    assert fields[2]["links"] == [pe["url"], eps["url"]]


def test_dashboard_history_ends_at_completed_close_and_legacy_data_still_renders():
    price = {
        "status": "ok", "close": 9, "close_date": "2026-11-27", "price_kind": "intraday",
        "url": "https://finance.yahoo.com/quote/AAPL/history/",
        "last_completed_close": {"close": 7, "close_date": "2026-11-25"},
    }
    result = {"roles": {"price_analyst": price}}
    text = f"Утренний отчет на 2026-11-27\nСрочного нет.\n{DISCLAIMER}"

    def quote():
        return dashboard.snapshot(text, "morning", "2026-11-27", {"AAPL": result}, {})["stocks"][0]["price"]

    assert quote()["value"] == 9
    assert "history" not in quote()
    price["recent_closes"] = [{"date": "2026-11-24", "close": 6}, {"date": "2026-11-25", "close": 7}]
    assert quote()["history"] == price["recent_closes"]
    price["recent_closes"].append({"date": "2026-11-27", "close": 9})
    assert "history" not in quote()


def test_evening_summary_skips_unchanged_stocks_but_reports_data_gaps():
    text = (
        "Вечерний отчет на 2026-11-27\nСрочное проверить не удалось, данных не хватает.\n\n"
        "AAPL: без изменений\nNVDA: нет данных, проверка не удалась\n" + DISCLAIMER
    )
    data = dashboard.snapshot(text, "evening", "2026-11-27", {"AAPL": None, "NVDA": None}, {})
    assert data["summary"] == [
        "Срочное проверить не удалось, данных не хватает.",
        "NVDA: нет данных, проверка не удалась",
    ]


def test_morning_snapshot_includes_sourced_arguments_and_rebuttals():
    url = "https://example.com/filing"
    roles = {
        "bull": {"points": [
            {"claim": "Sales grew.", "evidence_url": url},
            {"claim": "Missing evidence."},
            {"claim": "Buy now.", "evidence_url": url},
        ]},
        "bear": {
            "points": [{"claim": "Costs rose.", "evidence_url": url}],
            "answers_to_bull": [{"bull_claim": "Sales grew.", "answer": "Margins fell.", "evidence_url": url}],
        },
    }
    results = {"AAPL": {"roles": roles}, "KO": None}
    text = f"Утренний отчет на 2026-11-27\nСрочного нет.\n{DISCLAIMER}"
    morning = dashboard.snapshot(text, "morning", "2026-11-27", results, {})
    assert morning["stocks"][0]["analysis"] == {
        "bull": [{"text": "Sales grew.", "links": [url]}],
        "bear": [{"text": "Costs rose.", "links": [url]}],
        "rebuttals": [{"text": "Margins fell.", "links": [url]}],
    }
    assert morning["stocks"][1]["analysis"] == {"bull": [], "bear": [], "rebuttals": []}
    evening = dashboard.snapshot(text, "evening", "2026-11-27", results, {})
    assert "analysis" not in evening["stocks"][0]
