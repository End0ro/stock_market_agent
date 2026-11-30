import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
AGENT = ROOT / ".claude" / "agents" / "numbers-analyst.md"
SKILL = ROOT / ".claude" / "skills" / "analyze-stock" / "SKILL.md"

RU = "P/E (последний квартал × 4)"
EN = "P/E (last quarter × 4)"


def test_skill_labels_pe_in_russian():
    text = SKILL.read_text(encoding="utf-8")
    assert RU in text
    assert EN not in text


def test_agent_labels_pe_in_russian():
    text = AGENT.read_text(encoding="utf-8")
    assert RU in text
    assert EN not in text
