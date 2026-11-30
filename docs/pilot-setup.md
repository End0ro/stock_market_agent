# Stock Market Agent pilot setup

The agent sends scheduled reports to your private Telegram chat. Open your project in the Claude app to ask stock questions. Run `/kickoff` in Claude Code to set your preferences, then review the private profile and voice guide before saving.

## Scheduled reports

Attach the project repository and its Claude Code environment to both routines. Use the `daily-digest` skill for the morning routine and `evening-report` for the evening routine. Install Python dependencies with `python -m pip install -r requirements.txt`.

Set `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, and `FINNHUB_API_KEY` in the project environment. Use the environment's proxy configuration if it supplies the Finnhub key. Set `SEC_USER_AGENT` to an application or organization name followed by a monitored contact address. Store credentials in the environment settings. Yahoo prices require no key. [SEC access requirements](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)

The pilot watchlist in `watchlist.json` contains KO, NVDA, AAPL, and TSLA. Run `python -m tools watchlist` to see which stocks the routines will use. To use your own list, set `STOCK_WATCHLIST_PATH` to a private file accessible in the scheduled environment. Each entry can include the ticker, SEC CIK, and names to match in Finnhub headlines.

```json
[
  {"ticker": "MSFT", "cik": "789019", "names": ["Microsoft", "Microsoft Corporation"]}
]
```

| Report | Pilot schedule (Moscow time) | Expected record on `claude/records` |
| --- | --- | --- |
| Morning | 10:48 daily on US market days | `records/DATE.json` |
| Evening | 19:48 Monday through Friday on US market days | `records/DATE-evening.json` |
| Market closed | Morning routine on US holidays and weekends | `records/DATE-closed.json` |

If a report is missing, check the routine's run transcript for the failed step and the `send-telegram` result, and confirm the configured chat is yours. Check the corresponding record on `claude/records`.

## Dashboard

If you use the dashboard, open the private dashboard link from your report. The evening view uses `?report=evening`. Check the report timestamp to see when the dashboard last updated. Scheduled updates require a private destination with persistent storage and access for your account.

## Read-only Freedom connection

After the pilot, confirm trading permissions are disabled on the Freedom key pair. Register `tradernet-mcp@1.1.2` under the server name `tradernet`, set `TRADERNET_PUBLIC_KEY` and `TRADERNET_PRIVATE_KEY` in the intended environment, and verify the server name in Claude Code with `/mcp`. Verify a portfolio read and confirm the configured trading tool blocks before using real holdings. [Freedom24 Tradernet API FAQ](https://freedom24.com/tradernet-api/faq?site_lang=en) · [Claude Code permissions](https://code.claude.com/docs/en/permissions)
