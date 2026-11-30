# Stock Market Agent

An AI agent that watches one investor's US stocks, analyzes them, and reports in Telegram. It never trades.

See the [pilot setup guide](docs/pilot-setup.md) for account setup and scheduled reports.

## The agent in one picture

- Runs inside Claude Code, always on.
- Sends scheduled reports to Telegram. The client asks stock questions in the Claude app.
- Reads the portfolio from Freedom broker through the Tradernet MCP server. Read only.
- Trading tools are blocked with deny rules in `.claude/settings.json`, not only with the prompt.
- Starts on a made-up portfolio (KO, NVDA, AAPL, TSLA). The real account comes last.

## Team

- When the investor invokes `/kickoff` in an interactive session, use the kickoff skill. In later conversations with the investor, read `profile/investor-context.md` and `voice.md` if available. Use the profile to identify relevant developments and the voice guide to tailor explanations. Follow the client's current language or explicit language request in direct conversation. Treat it as preferences. Use the broker for current holdings and the research tools for market facts.

- To analyze one stock, use the `analyze-stock` skill (`.claude/skills/analyze-stock/SKILL.md`) with `TICKER DATE`. It reads the previous verdict with `python -m tools previous-verdict` from `records/`.
- To send the morning digest, use the `daily-digest` skill (`.claude/skills/daily-digest/SKILL.md`). It runs `analyze-stock` for each stock, builds the digest with `python -m tools build-digest`, and sends it with `python -m tools send-telegram --file`. On US holidays and on Saturdays and Sundays it sends a closed-day message instead (news and last close price, no verdicts).
- To send the 20:00 short report, use the `evening-report` skill (`.claude/skills/evening-report/SKILL.md`). It runs a quick news and price check per stock, lets `python -m tools evening-check` decide which stocks get the full `analyze-stock` run, builds the message with `python -m tools build-evening` and sends it. Records get an evening slot (`DATE-evening.json`); a holiday message writes a closed slot (`DATE-closed.json`).
- After a sent digest on a normal day, the `daily-digest` skill keeps a small daily record with `python -m tools records-pull`, `records-compare`, `records-save` and `records-push`. Git goes only through these commands.
- Sub-agents in `.claude/agents/`: `news-analyst`, `numbers-analyst`, `price-analyst`, `bull`, `bear`, `risk-checker`, `risk-explainer`. Adapted from TradingAgents (Apache-2.0) role prompts.
- After the analysis, the `daily-digest` skill runs `python -m tools urgent-items` and the `risk-explainer` agent for each stock with urgent items. Its Russian risk and options lines go under the urgent item. Code checks the text and swaps in a fixed safe line if it fails.
- Data only comes from `python -m tools ...`. Web search, web fetch, curl and wget are denied in `.claude/settings.json`.
- Verdicts are exactly `keep`, `watch`, `review`.
- For stock questions in the Claude app, answer in the conversation using `python -m tools ...` and `analyze-stock` when a full analysis is needed. Include sources and use the private investor profile and voice guide if available.
- For an existing deployment using the legacy Telegram channel, every message arriving through that channel is a client question. Use the `qa` skill (`.claude/skills/qa/SKILL.md`). It answers about the 4 stocks, any other stock, and the market, from `python -m tools ...` only. Answers go out only through `python -m tools send-answer`, which runs the report check first. The plugin's own send tools are denied in `.claude/settings.json`. The older `send-telegram` command stays allowed there (the cloud digest needs it), so on the Q&A machine it must be denied in a local, untracked `.claude/settings.local.json` with `Bash(python -m tools send-telegram *)`; the skill also forbids it.

## Hard rules for the agent

1. No number without a source. Each report links its news and data.
2. Never "buy now" or "sell now". Always: what happened, how serious, options.
3. If data is missing or a source fails, say so instead of guessing.
4. Every report ends with: analysis only, the decision is his.
5. Same input gives the same verdict. A flip needs a stated reason.
6. Never place, change or cancel an order.
