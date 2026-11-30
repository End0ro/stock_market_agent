import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def settings():
    return json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]


def test_plugin_send_tools_are_denied():
    assert "mcp__plugin_telegram_telegram__*" in settings()["deny"]


def test_old_rules_are_kept():
    p = settings()
    assert "Bash(python -m tools *)" in p["allow"]
    assert "Bash(date -u +%F)" in p["allow"]
    assert "Edit(reports/**)" in p["allow"]
    for rule in ("WebSearch", "WebFetch", "Bash(curl *)", "Bash(wget *)"):
        assert rule in p["deny"]


def test_qa_skill_has_its_rules():
    text = (ROOT / ".claude" / "skills" / "qa" / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\nname: qa\n")
    for needle in ("send-answer", "--attempt 2", "analyze-stock", "market-news", "index-prices",
                   "Never place, change or cancel an order", "analysis only"):
        assert needle in text
