import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
ANALYZE = (ROOT / ".claude/skills/analyze-stock/SKILL.md").read_text(encoding="utf-8")
EVENING = (ROOT / ".claude/skills/evening-report/SKILL.md").read_text(encoding="utf-8")
DIGEST = (ROOT / ".claude/skills/daily-digest/SKILL.md").read_text(encoding="utf-8")


def test_analyze_stock_asks_the_command_first():
    assert "python -m tools previous-verdict TICKER --as-of DATE --slot SLOT --records-dir records" in ANALYZE
    command = "python -m tools previous-verdict TICKER"
    assert ANALYZE.index(command) < ANALYZE.index("backtest/results/`, for files")


def test_analyze_stock_binds_the_slot_word():
    assert "Slot word: `$2`" in ANALYZE


def test_analyze_stock_takes_the_evening_word():
    assert "TICKER YYYY-MM-DD [evening|qa]" in ANALYZE
    assert "SLOT is `evening` if the slot word is `evening`" in ANALYZE


def test_evening_report_passes_evening():
    assert "`analyze-stock` skill with `TICKER DATE evening`" in EVENING


def test_daily_digest_stays_morning():
    assert "`analyze-stock` skill with `TICKER DATE`" in DIGEST
    assert "TICKER DATE evening" not in DIGEST


QA = (ROOT / ".claude/skills/qa/SKILL.md").read_text(encoding="utf-8")


def test_analyze_stock_takes_the_qa_word():
    assert "TICKER YYYY-MM-DD [evening|qa]" in ANALYZE
    assert "`qa` if the slot word is `qa`" in ANALYZE


def test_qa_passes_qa():
    assert "`analyze-stock` skill with `TICKER DATE qa`" in QA
    assert "`analyze-stock` skill with `TICKER DATE`" not in QA
