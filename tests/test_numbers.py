from datetime import date

from tools.http import Response
from tools.numbers import get_numbers, pe_annualized

AS_OF = date(2026, 8, 26)
ACCN = "0001045810-26-000075"
URL = "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000075/"


def q(val, start="2026-04-27", end="2026-07-26", filed="2026-08-26", accn=ACCN, **kw):
    e = {"start": start, "end": end, "val": val, "fy": 2027, "fp": "Q2",
         "form": "10-Q", "filed": filed, "accn": accn}
    e.update(kw)
    return e


def facts(**concepts):
    gaap = {name: {"units": {unit: entries}} for name, (unit, entries) in concepts.items()}
    return {"facts": {"us-gaap": gaap}}


def full():
    return facts(
        Revenues=("USD", [q(96221000000)]),
        NetIncomeLoss=("USD", [q(50000000000)]),
        EarningsPerShareDiluted=("USD/shares", [q(2.5)]),
        CommonStockDividendsPerShareDeclared=("USD/shares", [q(0.01)]),
        LongTermDebt=("USD", [{"start": None, "end": "2026-07-26", "val": 8000000000,
                               "form": "10-Q", "filed": "2026-08-26", "accn": ACCN}]),
    )


def fake(body, status=200, error=None, calls=None):
    def http_get(url, params=None, headers=None, **kw):
        if calls is not None:
            calls.append((url, params, headers))
        return Response(status, body, error)
    return http_get


def test_all_fields_and_url():
    calls = []
    r = get_numbers("NVDA", AS_OF, http_get=fake(full(), calls=calls))
    assert r.status == "ok"
    assert r.data["missing"] == []
    f = r.data["fields"]
    assert f["revenue_quarter"]["value"] == 96221000000
    assert f["revenue_quarter"]["url"] == URL
    assert f["revenue_quarter"]["period_start"] == "2026-04-27"
    assert f["long_term_debt"]["period_start"] is None
    assert f["long_term_debt"]["label_ru"] == "Долгосрочный долг, всего"
    assert f["dividend_per_share_quarter"]["label_ru"] == "Объявленный дивиденд на акцию"
    assert r.sources == [URL]
    assert calls[0][0] == "https://data.sec.gov/api/xbrl/companyfacts/CIK0001045810.json"
    assert "User-Agent" in calls[0][2]


def test_entry_filed_after_as_of_not_used():
    old = q(90, start="2026-01-26", end="2026-04-26", filed="2026-05-27", accn="a-1")
    new = q(96, filed="2026-08-27")
    r = get_numbers("NVDA", AS_OF, http_get=fake(facts(Revenues=("USD", [old, new]))))
    assert r.data["fields"]["revenue_quarter"]["value"] == 90


def test_entry_filed_on_as_of_used():
    r = get_numbers("NVDA", AS_OF, http_get=fake(facts(Revenues=("USD", [q(96)]))))
    assert r.data["fields"]["revenue_quarter"]["value"] == 96


def test_six_month_entry_ignored():
    six = q(999, start="2026-01-26", end="2026-07-26")
    r = get_numbers("NVDA", AS_OF, http_get=fake(facts(Revenues=("USD", [six, q(96)]))))
    assert r.data["fields"]["revenue_quarter"]["value"] == 96


def test_revenue_fallback_concept():
    b = facts(RevenueFromContractWithCustomerExcludingAssessedTax=("USD", [q(77)]))
    r = get_numbers("NVDA", AS_OF, http_get=fake(b))
    assert r.data["fields"]["revenue_quarter"]["value"] == 77


def test_missing_dividend_listed():
    b = full()
    del b["facts"]["us-gaap"]["CommonStockDividendsPerShareDeclared"]
    r = get_numbers("NVDA", AS_OF, http_get=fake(b))
    assert r.status == "ok"
    assert r.data["missing"] == ["dividend_per_share_quarter"]
    assert "dividend_per_share_quarter" not in r.data["fields"]


def test_tie_on_end_picks_latest_filed():
    a = q(1, filed="2026-08-01", accn="a-1")
    b = q(2, filed="2026-08-20", accn="a-2")
    r = get_numbers("NVDA", AS_OF, http_get=fake(facts(Revenues=("USD", [b, a]))))
    assert r.data["fields"]["revenue_quarter"]["value"] == 2


def test_instant_without_start_key():
    e = {"end": "2026-07-26", "val": 5, "form": "10-Q", "filed": "2026-08-26", "accn": ACCN}
    r = get_numbers("NVDA", AS_OF, http_get=fake(facts(LongTermDebtNoncurrent=("USD", [e]))))
    debt = r.data["fields"]["long_term_debt"]
    assert debt["value"] == 5
    assert debt["label_ru"] == "Долгосрочный долг без текущей части"


def test_paid_dividend_and_debt_with_leases_keep_filing_period_and_source():
    payload = facts(CommonStockDividendsPerShareCashPaid=("USD/shares", [q(0.53)]),
                    LongTermDebtAndCapitalLeaseObligations=("USD", [q(36_623_000_000, start=None)]))
    fields = get_numbers("NVDA", AS_OF, http_get=fake(payload)).data["fields"]
    dividend = fields["dividend_per_share_quarter"]
    debt = fields["long_term_debt"]
    assert dividend["label_ru"] == "Выплаченный денежный дивиденд на акцию"
    assert debt["label_ru"] == "Долгосрочный долг и обязательства по финансовой аренде"
    assert dividend["period_end"] == debt["period_end"] == "2026-07-26"
    assert dividend["url"] == debt["url"] == URL


def test_nothing_found():
    r = get_numbers("NVDA", AS_OF, http_get=fake(facts()))
    assert r.status == "none_found"


def test_unknown_ticker():
    r = get_numbers("ZZZZ", AS_OF, http_get=fake(full()))
    assert r.status == "unavailable"
    assert r.reason == "no SEC CIK for ZZZZ"


def test_failed_request():
    r = get_numbers("NVDA", AS_OF, http_get=fake(None, status=None, error="boom"))
    assert r.status == "unavailable"
    assert r.reason == "SEC EDGAR could not be checked: boom"


def test_bad_format():
    r = get_numbers("NVDA", AS_OF, http_get=fake({"nope": 1}))
    assert r.status == "unavailable"


def test_pe_annualized():
    assert pe_annualized(100.0, 2.5) == 10.0
    assert pe_annualized(100.0, -1) is None
    assert pe_annualized(100.0, 0) is None


def test_newer_fallback_concept_beats_old_first_concept():
    old = q(1, start="2018-01-01", end="2018-03-31", filed="2018-05-01", accn="a-1")
    new = q(2)
    b = facts(Revenues=("USD", [old]),
              RevenueFromContractWithCustomerExcludingAssessedTax=("USD", [new]))
    r = get_numbers("NVDA", AS_OF, http_get=fake(b))
    assert r.data["fields"]["revenue_quarter"]["value"] == 2


def test_newer_first_concept_still_wins():
    old = q(1, start="2018-01-01", end="2018-03-31", filed="2018-05-01", accn="a-1")
    new = q(2)
    b = facts(Revenues=("USD", [new]),
              RevenueFromContractWithCustomerExcludingAssessedTax=("USD", [old]))
    r = get_numbers("NVDA", AS_OF, http_get=fake(b))
    assert r.data["fields"]["revenue_quarter"]["value"] == 2


def test_equal_end_and_filed_first_concept_wins():
    b = facts(Revenues=("USD", [q(1)]),
              RevenueFromContractWithCustomerExcludingAssessedTax=("USD", [q(2)]))
    r = get_numbers("NVDA", AS_OF, http_get=fake(b))
    assert r.data["fields"]["revenue_quarter"]["value"] == 1


def test_long_term_debt_latest_across_concepts():
    old = {"end": "2025-07-26", "val": 1, "filed": "2025-08-26", "accn": "a-1"}
    new = {"end": "2026-07-26", "val": 2, "filed": "2026-08-26", "accn": ACCN}
    b = facts(LongTermDebt=("USD", [old]), LongTermDebtNoncurrent=("USD", [new]))
    r = get_numbers("NVDA", AS_OF, http_get=fake(b))
    assert r.data["fields"]["long_term_debt"]["value"] == 2


def test_bad_accn_entry_skipped():
    older = q(1, start="2026-01-26", end="2026-04-26", filed="2026-05-27", accn="a-1")
    for bad in (None, 123, ""):
        newer = q(2, accn=bad)
        r = get_numbers("NVDA", AS_OF, http_get=fake(facts(Revenues=("USD", [older, newer]))))
        assert r.status == "ok"
        assert r.data["fields"]["revenue_quarter"]["value"] == 1
    nokey = q(2)
    del nokey["accn"]
    r = get_numbers("NVDA", AS_OF, http_get=fake(facts(Revenues=("USD", [nokey]))))
    assert r.status == "none_found"


def test_newer_tags_beat_old_ones_for_dividend_and_debt():
    old_div = q(0.39, start="2018-06-30", end="2018-09-28", filed="2018-10-30", accn="a-1")
    old_debt = {"end": "2024-03-29", "val": 36496, "filed": "2024-05-02", "accn": "a-3"}
    new_debt = {"end": "2026-07-26", "val": 36623, "filed": "2026-08-26", "accn": ACCN}
    b = facts(
        CommonStockDividendsPerShareDeclared=("USD/shares", [old_div]),
        CommonStockDividendsPerShareCashPaid=("USD/shares", [q(0.53)]),
        LongTermDebt=("USD", [old_debt]),
        LongTermDebtAndCapitalLeaseObligations=("USD", [new_debt]),
    )
    f = get_numbers("KO", AS_OF, http_get=fake(b)).data["fields"]
    assert f["dividend_per_share_quarter"]["value"] == 0.53
    assert f["dividend_per_share_quarter"]["concept"] == "CommonStockDividendsPerShareCashPaid"
    assert f["long_term_debt"]["value"] == 36623
    assert f["long_term_debt"]["concept"] == "LongTermDebtAndCapitalLeaseObligations"


def test_declared_dividend_wins_a_tie_with_cash_paid():
    b = facts(
        CommonStockDividendsPerShareDeclared=("USD/shares", [q(0.01)]),
        CommonStockDividendsPerShareCashPaid=("USD/shares", [q(0.02)]),
    )
    f = get_numbers("NVDA", AS_OF, http_get=fake(b)).data["fields"]
    assert f["dividend_per_share_quarter"]["value"] == 0.01
    assert f["dividend_per_share_quarter"]["concept"] == "CommonStockDividendsPerShareDeclared"


def _debt(end):
    return {"end": end, "val": 7, "filed": "2026-08-26", "accn": ACCN}


def test_value_over_400_days_old_is_missing_with_note():
    b = full()
    b["facts"]["us-gaap"]["LongTermDebt"]["units"]["USD"] = [_debt("2025-07-21")]  # 401 days
    r = get_numbers("KO", AS_OF, http_get=fake(b))
    assert "long_term_debt" in r.data["missing"]
    assert "long_term_debt" not in r.data["fields"]
    assert any("long_term_debt" in n and "2025-07-21" in n for n in r.notes)


def test_value_400_days_old_is_kept_with_note():
    b = full()
    b["facts"]["us-gaap"]["LongTermDebt"]["units"]["USD"] = [_debt("2025-07-22")]  # 400 days
    r = get_numbers("KO", AS_OF, http_get=fake(b))
    assert r.data["fields"]["long_term_debt"]["age_days"] == 400
    assert any("long_term_debt" in n and "400" in n for n in r.notes)


def test_151_days_old_kept_with_note_and_150_has_none():
    old = q(96, start="2025-12-28", end="2026-03-28", filed="2026-04-30")   # 151 days
    r = get_numbers("AAPL", AS_OF, http_get=fake(facts(Revenues=("USD", [old]))))
    assert r.data["fields"]["revenue_quarter"]["age_days"] == 151
    assert any("revenue_quarter" in n and "151" in n for n in r.notes)
    edge = q(96, start="2025-12-29", end="2026-03-29", filed="2026-04-30")  # 150 days
    r = get_numbers("AAPL", AS_OF, http_get=fake(facts(Revenues=("USD", [edge]))))
    assert r.data["fields"]["revenue_quarter"]["age_days"] == 150
    assert r.notes == []
