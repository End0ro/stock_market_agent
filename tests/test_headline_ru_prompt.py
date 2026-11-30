import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
AGENT = (ROOT / ".claude" / "agents" / "news-analyst.md").read_text(encoding="utf-8")


def test_only_names_stay_in_latin():
    assert "Only company names, product names and tickers stay in Latin letters." in AGENT


def test_other_words_get_russian_wording():
    assert "Every other word gets Russian wording" in AGENT
    assert "amicus brief" in AGENT and "robotaxi" in AGENT


def test_old_wide_rule_is_gone():
    assert "Keep company names, tickers and numbers exactly as in the headline." not in AGENT
