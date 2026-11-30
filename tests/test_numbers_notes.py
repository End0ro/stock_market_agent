import pathlib

from tests.test_save_result import D, good_roles, has
from tools.save_result import validate_roles

ROOT = pathlib.Path(__file__).resolve().parent.parent
AGENT = ROOT / ".claude" / "agents" / "numbers-analyst.md"
SKILL = ROOT / ".claude" / "skills" / "analyze-stock" / "SKILL.md"


def test_agent_passes_the_tool_notes_on():
    text = AGENT.read_text(encoding="utf-8")
    assert "`notes`: copy the tool's `notes` list unchanged" in text
    # the output example has a notes key, so the shape shows it
    assert '"notes": [' in text


def test_skill_lists_numbers_notes_in_the_role_shape():
    text = SKILL.read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith("- numbers-analyst:"))
    assert "`notes`" in line


def test_skill_puts_numbers_notes_in_the_missing_section():
    text = SKILL.read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.startswith("- `## Чего не хватает`"))
    assert "numbers notes" in line


def test_numbers_notes_as_a_list_pass():
    r = good_roles()
    r["numbers_analyst"]["notes"] = ["revenue_quarter: period ended 2026-06-27, 151 days before 2026-11-25"]
    assert validate_roles(r, D) == []


def test_numbers_without_notes_still_pass():
    # older outputs and an analyst that forgets the key must not break a run
    assert "notes" not in good_roles()["numbers_analyst"]
    assert validate_roles(good_roles(), D) == []


def test_numbers_notes_must_be_a_list_when_present():
    r = good_roles()
    r["numbers_analyst"]["notes"] = "old value"
    assert has(validate_roles(r, D), "numbers_analyst: 'notes' must be a list")
