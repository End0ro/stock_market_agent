"""Stage 3: a twelve-month (four quarter) number built from SEC facts. Pure code, fake facts."""
from tools.ttm import ttm

AS_OF = "2026-11-25"


def e(val, start, end, filed, accn, form="10-Q"):
    return {"start": start, "end": end, "val": val, "form": form, "filed": filed, "accn": accn}


# Calendar company. FY2025 = 100. This year: 9 months = 80, same 9 months last year = 70.
FY25 = e(100, "2025-01-01", "2025-12-31", "2026-02-20", "k-25", "10-K")
Y9_26 = e(80, "2026-01-01", "2026-09-30", "2026-10-30", "q3-26")
Y9_25 = e(70, "2025-01-01", "2025-09-30", "2026-10-30", "q3-26")  # comparative, in the same filing
Q3_26 = e(30, "2026-07-01", "2026-09-30", "2026-10-30", "q3-26")


def gaap(*entries, concept="NetIncomeLoss", unit="USD"):
    return {concept: {"units": {unit: list(entries)}}}


def run(g, concepts=("NetIncomeLoss",), unit="USD", as_of=AS_OF):
    return ttm(g, concepts, unit, as_of)


def test_annual_plus_this_year_minus_same_months_last_year():
    r = run(gaap(FY25, Y9_26, Y9_25, Q3_26))
    assert r["value"] == 110                      # 100 + 80 - 70
    assert r["period_start"] == "2025-10-01" and r["period_end"] == "2026-09-30"
    assert r["accns"] == ["q3-26", "k-25"]        # newest filing first, no repeats
    assert r["concept"] == "NetIncomeLoss"
    assert len(r["parts"]) == 3


def test_a_twelve_month_value_is_used_as_it_is():
    r = run(gaap(FY25))
    assert r["value"] == 100 and r["accns"] == ["k-25"]
    assert r["period_start"] == "2025-01-01" and r["period_end"] == "2025-12-31"


def test_first_quarter_uses_the_same_quarter_last_year():
    q1_26 = e(25, "2026-01-01", "2026-03-31", "2026-05-01", "q1-26")
    q1_25 = e(15, "2025-01-01", "2025-03-31", "2026-05-01", "q1-26")
    r = run(gaap(FY25, q1_26, q1_25), as_of="2026-06-01")
    assert r["value"] == 110 and r["period_end"] == "2026-03-31"


def test_six_months_work_too():
    h1_26 = e(50, "2026-01-01", "2026-06-30", "2026-07-30", "q2-26")
    h1_25 = e(45, "2025-01-01", "2025-06-30", "2026-07-30", "q2-26")
    r = run(gaap(FY25, h1_26, h1_25), as_of="2026-08-30")
    assert r["value"] == 105 and r["period_end"] == "2026-06-30"


def test_missing_last_year_comparison_is_not_guessed():
    r = run(gaap(FY25, Y9_26, Q3_26))             # no nine months of last year
    assert r["value"] == 100 and r["period_end"] == "2025-12-31"   # falls back to the annual value


def test_missing_last_year_falls_back_to_an_older_complete_period():
    h1_26 = e(50, "2026-01-01", "2026-06-30", "2026-07-30", "q2-26")
    h1_25 = e(45, "2025-01-01", "2025-06-30", "2026-07-30", "q2-26")
    r = run(gaap(FY25, Y9_26, h1_26, h1_25))      # nine-month comparison is missing
    assert r["value"] == 105 and r["period_end"] == "2026-06-30"


def test_missing_annual_value_gives_none():
    assert run(gaap(Y9_26, Y9_25)) is None


def test_only_three_month_values_mid_year_give_none():
    # a Q3 quarter alone does not start at the fiscal year start, so it cannot make a twelve-month sum
    assert run(gaap(Q3_26)) is None
    r = run(gaap(FY25, Q3_26))                    # the lone quarter is ignored
    assert r["value"] == 100 and r["period_end"] == "2025-12-31"


def test_entries_filed_after_the_date_are_ignored():
    r = run(gaap(FY25, Y9_26, Y9_25), as_of="2026-10-01")  # Q3 not filed yet
    assert r["value"] == 100 and r["period_end"] == "2025-12-31"


def test_latest_filed_value_wins_for_the_same_period():
    restated = e(72, "2025-01-01", "2025-09-30", "2026-11-10", "q3-26-a")
    r = run(gaap(FY25, Y9_26, Y9_25, restated))
    assert r["value"] == 108                      # 100 + 80 - 72
    assert "q3-26-a" in r["accns"]


def test_restated_after_the_date_is_not_used():
    restated = e(72, "2025-01-01", "2025-09-30", "2026-12-10", "late")
    assert run(gaap(FY25, Y9_26, Y9_25, restated))["value"] == 110


def test_second_concept_is_used_when_the_first_has_nothing():
    g = {"NetIncomeLoss": {"units": {"USD": []}},
         "ProfitLoss": {"units": {"USD": [FY25]}}}
    r = run(g, concepts=("NetIncomeLoss", "ProfitLoss"))
    assert r["value"] == 100 and r["concept"] == "ProfitLoss"


def test_a_concept_with_a_newer_complete_period_wins():
    old = gaap(FY25, concept="A")
    new = gaap(FY25, Y9_26, Y9_25, concept="B")
    g = {**old, **new}
    r = run(g, concepts=("A", "B"))
    assert r["concept"] == "B" and r["period_end"] == "2026-09-30"


def test_fifty_two_week_year_still_matches():
    fy = e(100, "2024-12-30", "2025-12-28", "2026-02-20", "k", "10-K")
    cur = e(80, "2025-12-29", "2026-09-27", "2026-10-30", "q3")      # 273 days
    prior = e(70, "2024-12-30", "2025-09-28", "2026-10-30", "q3")
    r = run(gaap(fy, cur, prior))
    assert r["value"] == 110 and r["period_end"] == "2026-09-27"


def test_wrong_length_or_unusable_entries_are_skipped():
    bad = [e(1, "2026-01-01", "2026-02-10", "2026-03-01", "x"),          # 40 days
           e(None, "2026-01-01", "2026-09-30", "2026-10-30", "y"),       # no value
           e(2, None, "2026-09-30", "2026-10-30", "z"),                  # no start
           e(3, "2026-01-01", "2026-09-30", "2026-10-30", ""),           # no accession
           e(True, "2026-01-01", "2026-09-30", "2026-10-30", "b")]       # not a number
    assert run(gaap(*bad)) is None
    assert run({}) is None and run({"NetIncomeLoss": {}}) is None


def test_per_share_floats_do_not_pick_up_noise():
    fy = e(0.30, "2025-01-01", "2025-12-31", "2026-02-20", "k", "10-K")
    cur = e(0.20, "2026-01-01", "2026-09-30", "2026-10-30", "q")
    prior = e(0.10, "2025-01-01", "2025-09-30", "2026-10-30", "q")
    r = run({"EPS": {"units": {"USD/shares": [fy, cur, prior]}}}, concepts=("EPS",), unit="USD/shares")
    assert r["value"] == 0.4


# Some companies tag only single quarters (no six or nine month totals). The totals are then built from quarters.

def qtr(val, start, end, filed, accn):
    return e(val, start, end, filed, accn)


Q = [qtr(10, "2026-01-01", "2026-03-31", "2026-05-01", "q1-26"),
     qtr(12, "2026-04-01", "2026-06-30", "2026-07-30", "q2-26"),
     qtr(14, "2026-07-01", "2026-09-30", "2026-10-30", "q3-26")]
P = [qtr(8, "2025-01-01", "2025-03-31", "2025-05-01", "q1-25"),
     qtr(9, "2025-04-01", "2025-06-30", "2025-07-30", "q2-25"),
     qtr(11, "2025-07-01", "2025-09-30", "2025-10-30", "q3-25")]


def test_nine_months_are_built_from_three_quarters_when_the_total_is_not_tagged():
    r = run(gaap(FY25, *Q, *P))
    assert r["value"] == 100 + 36 - 28            # 108
    assert r["period_end"] == "2026-09-30" and r["period_start"] == "2025-10-01"
    assert set(r["accns"]) == {"k-25", "q1-26", "q2-26", "q3-26", "q1-25", "q2-25", "q3-25"}
    assert r["parts"][0]["label"] == "last full year"
    assert len(r["parts"]) == 7                   # the year and six quarters, each with its filing


def test_a_missing_quarter_means_no_made_up_total():
    r = run(gaap(FY25, Q[0], Q[2], *P))           # the second quarter of this year is missing
    # no nine-month total can be made, so the newest complete period is the first quarter
    assert r["period_end"] == "2026-03-31" and r["value"] == 100 + 10 - 8


def test_a_tagged_total_is_preferred_over_summed_quarters():
    total_now = e(99, "2026-01-01", "2026-09-30", "2026-10-30", "tot-26")
    total_prior = e(30, "2025-01-01", "2025-09-30", "2026-10-30", "tot-26")
    r = run(gaap(FY25, *Q, *P, total_now, total_prior))
    assert r["value"] == 100 + 99 - 30
    assert "tot-26" in r["accns"] and len(r["parts"]) == 3


def test_first_and_second_quarter_totals_can_be_built_too():
    r = run(gaap(FY25, Q[0], Q[1], P[0], P[1]), as_of="2026-08-30")
    assert r["value"] == 100 + 22 - 17 and r["period_end"] == "2026-06-30"
