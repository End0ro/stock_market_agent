import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Tools of the Tradernet MCP server (github.com/verbart/tradernet-mcp-server, src/index.ts,
# read Nov 26 2026) that act at the broker or change the account. The server name is
# "tradernet", from the README install command `claude mcp add tradernet -- npx -y tradernet-mcp`.
BLOCKED = (
    "place_order",
    "cancel_order",
    "set_stop_loss_take_profit",
    "raw_api_call",
    "add_price_alert",
    "delete_price_alert",
)
# The agent needs these to read the portfolio. They must stay open.
READ_ONLY = ("get_portfolio", "get_user_data", "get_security_info", "get_quotes_history",
             "search_tickers", "get_security_sessions")


def deny():
    data = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    return data["permissions"]["deny"]


def test_broker_write_tools_are_denied():
    rules = deny()
    for tool in BLOCKED:
        assert f"mcp__tradernet__{tool}" in rules, tool


def test_broker_read_tools_are_not_denied():
    rules = deny()
    for tool in READ_ONLY:
        assert f"mcp__tradernet__{tool}" not in rules, tool
    assert "mcp__tradernet__*" not in rules


def test_mcp_rules_have_no_parentheses():
    # Claude Code skips any mcp__ rule that has parentheses (docs: permissions).
    for rule in deny():
        if rule.startswith("mcp__"):
            assert "(" not in rule and ")" not in rule, rule
