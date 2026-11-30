---
name: evening-report
description: Build and send the short 20:00 report for the configured watchlist to Telegram. Use only from the evening scheduled task, or when Ahmed asks for an evening run. Sends nothing on weekends and US market holidays.
---

# Evening report

Use the same private dashboard and stock card design as the morning report. Show material evening changes first and include the morning and evening quotes with their dates and sources. Show the morning verdict when available and the new verdict only when a full evening analysis produced one. A change of at least 5% versus the morning quote also gets a card. Keep the morning dashboard file intact. When no material changes were found, show the quiet summary. If the same-day comparison is unavailable, show the data gap.

Use `send-telegram` for the report or failure notice. The scheduled task handles its configured phone push notification.

## Steps

0. Run `python -c "import requests"`. If it fails, run `python -m pip install -q -r requirements.txt`, then check again. If it still fails, stop and reply: failed: install requests.
1. Get today's date in UTC: `date -u +%F`. Call it DATE. Run `python -m tools market-status --as-of DATE`. If `open` is not true (weekend or holiday), stop and say so. Send nothing. If the command fails, stop and reply: failed: market-status. If `calendar_ok` is false, end your final reply with: `календарь праздников устарел`.
2. Run `python -m tools watchlist` once. If it returns `"ok": false` or fails, stop and report the watchlist error. In each command below replace TICKERS with the returned tickers in order, separated by spaces. Run `python -m tools records-pull`. If it fails, go on and note the failure in your final reply. The report is then built without the memory of earlier reports.
3. Quick check. In one message, call `news-analyst` and `price-analyst` for each ticker in TICKERS. The `news-analyst` prompt is `TICKER: <TICKER>`, `DATE: <DATE>`, `DAYS: 2`. The `price-analyst` prompt is `TICKER: <TICKER>`, `DATE: <DATE>`.
4. Take the JSON inside each reply's ```json fence. If a reply has no valid JSON, use `null` for that part.
5. Create the `reports/` folder if it does not exist. Write `reports/evening-checks-DATE.json` with one `{"news": {...}, "price": {...}}` object per configured ticker. Copy each reply exactly. Do not shorten, translate or retype anything.
6. Run `python -m tools evening-check TICKERS --as-of DATE --checks reports/evening-checks-DATE.json --records-dir records`. It prints JSON with `full`, `quiet` and `failed` lists. The code decides who gets the full analysis. Do not change the lists. If the command fails, skip steps 7 to 10 and send the notice from step 11.
7. For each ticker in `full`, one after another, use the `analyze-stock` skill with `TICKER DATE evening`. If one fails, go on with the others.
8. If `full` is not empty, explain the urgent items. Run `python -m tools urgent-items <the full tickers> --as-of DATE --records-dir records --slot evening` once, exactly as written here. Then follow the reader preferences, Agent calls, and file write in step 2b of the `daily-digest` skill, but write the file to `reports/explain-evening-DATE.json`, not to the name given there. Do not run the `urgent-items` command from step 2b of `daily-digest`: it lacks the `--slot evening` option and would give the wrong list. If `tickers` in the output is empty, or the command fails, write `{}` to `reports/explain-evening-DATE.json`. If `full` is empty, skip this step and omit `--explain` below.
9. Run `python -m tools build-evening TICKERS --as-of DATE --checks reports/evening-checks-DATE.json --records-dir records --explain reports/explain-evening-DATE.json --out reports/evening-DATE.md --dashboard dashboard/evening.json` (leave out `--explain` when step 8 was skipped).
10. If it printed `"ok": true`, publish `dashboard/evening.json` to the configured private dashboard only if `dashboard_updated` is true. Confirm publication and send «Вечерний отчёт готов» and the dashboard link ending in `?report=evening` via `python -m tools send-telegram --text`. If dashboard hosting is unconfigured or the update fails, send the validated report via `python -m tools send-telegram --file reports/evening-DATE.md` and mention the dashboard failure in the run reply.
11. If evening-check or build-evening failed (exit code 1 or 2), send: `python -m tools send-telegram --text "Вечерний отчет на DATE не собран, проверка не прошла."` with the real date.
12. Only if the report was sent in step 10, keep the record. Run one by one; if a step fails, note its name and go on. It never changes the report and never sends a second message.
    - `python -m tools records-save TICKERS --as-of DATE --slot evening --checks reports/evening-checks-DATE.json`
    - `python -m tools records-push --as-of DATE --slot evening`
13. Reply with one line: sent or failed, the three lists (`full`, `quiet`, `failed`), and the records result.

## Rules

- Never print or echo `TELEGRAM_BOT_TOKEN` or `TELEGRAM_CHAT_ID`.
- Do not fetch data yourself. No web search, web fetch, curl or wget. Only `python -m tools ...`, the `news-analyst`, `price-analyst` and `risk-explainer` agents, and the `analyze-stock` skill.
- Do not add facts, numbers or advice to the message. If a step fails, say which step failed.
- The risk and options text comes only from `risk-explainer`, copied unchanged.
- Never run git commands. Records go through `python -m tools records-*` only.
- Never place or change an order.
