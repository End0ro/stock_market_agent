import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIGEST = (ROOT / ".claude/skills/daily-digest/SKILL.md").read_text(encoding="utf-8")
EVENING = (ROOT / ".claude/skills/evening-report/SKILL.md").read_text(encoding="utf-8")


def closed_section() -> str:
    return DIGEST.split("## Closed day", 1)[1].split("## Records", 1)[0]


def test_digest_no_longer_stops_on_a_weekend():
    assert "date -u +%u" not in DIGEST
    assert "stop and say so. Do not send anything" not in DIGEST


def test_weekend_takes_the_closed_day_path():
    assert "If `kind` is `holiday` or `weekend`, do the closed-day steps" in DIGEST
    assert "## Closed day (`kind` is `holiday` or `weekend`)" in DIGEST


def test_closed_path_pulls_records_before_building():
    section = closed_section()
    pull = section.index("0. Run `python -m tools records-pull`")
    assert pull < section.index("python -m tools build-closed-digest")


def test_closed_path_builds_with_the_records_memory():
    command = ("build-closed-digest TICKERS --as-of DATE "
               "--news reports/news-DATE.json --records-dir records --out")
    assert command in closed_section()


def test_closed_record_is_saved_from_the_sent_message():
    section = closed_section()
    assert "--slot closed --news reports/news-DATE.json --digest reports/digest-DATE.md" in section
    assert "--digest reports/digest-DATE.md" in section
    assert "The --digest file makes the record keep only the news the message showed." in section


def test_weekend_records_rule():
    assert "Do not write records on weekends" not in DIGEST
    assert "On holidays and weekends only the closed-day record" in DIGEST


def test_evening_report_stays_silent_on_weekends():
    assert "Sends nothing on weekends and US market holidays" in EVENING
    assert "If `open` is not true (weekend or holiday), stop" in EVENING
