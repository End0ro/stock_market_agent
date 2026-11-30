---
name: daily-digest
description: Build and send the morning report for the configured watchlist to Telegram. Use only from the daily scheduled task, or when Ahmed asks for a digest run. On US market holidays and on Saturdays and Sundays it sends a closed-day news message instead.
---

# Daily digest

One Telegram message for the configured watchlist. The report text is built by code from the result files, not written by you. Do not edit or rewrite it.

Use `send-telegram` for the report or failure notice. The scheduled task handles its configured phone push notification.

## Steps

0. Check the Python packages. Run `python -c "import requests"`. If it fails, run `python -m pip install -q -r requirements.txt`, then run the check again. If it still fails, stop and reply: failed: install requests. This is a safety net in case the environment setup script did not run.
1. Get today's date in UTC: `date -u +%F`. Call it DATE. Run `python -m tools watchlist` once. If it returns `"ok": false` or fails, stop and report the watchlist error. In each command below replace TICKERS with the returned tickers in order, separated by spaces.
1b. Run `python -m tools market-status --as-of DATE`. It prints JSON with `open`, `kind`, `reason`, `last_close`, `notice` and `calendar_ok`.
   - If `calendar_ok` is false, end your final reply with: `календарь праздников устарел`.
   - If `open` is true, go on with step 2.
   - If `kind` is `holiday` or `weekend`, do the closed-day steps below and stop. Do not run `analyze-stock`.
   - If the command itself fails, stop and reply: failed: market-status.
1c. Run `python -m tools records-pull`. It copies the last saved days into `records/`. If it fails, go on anyway: the report is then built without the no-repeat memory. Note the failure in your final reply.
2. For each ticker in TICKERS, one after another, use the `analyze-stock` skill with `TICKER DATE`. If one stock fails, go on with the others.
2b. Explain the urgent items. Run `python -m tools urgent-items TICKERS --as-of DATE --records-dir records`. It prints JSON: `{"as_of": ..., "tickers": {"NVDA": {"verdict": ..., "reason": ..., "items": [...]}}}`.
   - If the command fails, or `tickers` is empty: write `{}` to `reports/explain-DATE.json`. If it failed, note the failure in your final reply.
   - Otherwise, read `profile/investor-context.md` and `voice.md` if available. When relevant, add a short `Reader preferences:` note to the agent prompt describing how to explain the risk or options in light of the client's goals and familiarity with terms. Pass only the relevant preferences and omit personal details. This note guides the explanation. In one message, make one Agent call to `risk-explainer` for each ticker in `tickers`. Each prompt is: `TICKER: <TICKER>`, `DATE: <DATE>`, then `Urgent items:` and that ticker's JSON copied exactly from the command output.
   - Take the JSON inside each reply's ```json fence. If a reply has no valid JSON, leave that ticker out.
   - Write `reports/explain-DATE.json`: one object with the tickers as keys, each holding that agent's JSON exactly as returned. Copy in full. Do not shorten, translate, fix or retype any text. The code checks every text, and a text that fails is replaced by a fixed line.
3. Run: `python -m tools build-digest TICKERS --as-of DATE --records-dir records --explain reports/explain-DATE.json --out reports/digest-DATE.md --dashboard dashboard/snapshot.json`
4. If it printed `"ok": true`, publish `dashboard/snapshot.json` to the configured private dashboard only if `dashboard_updated` is true. Use the classic morning view at the dashboard root. After confirming publication, send «Утренний отчёт готов» and the root link via `python -m tools send-telegram --text`. If dashboard hosting is unconfigured or the update fails, send the validated report via `python -m tools send-telegram --file reports/digest-DATE.md` and mention the dashboard failure in the run reply.
5. If build-digest failed (exit code 1 or 2), send a short notice instead, so he is not left in silence: `python -m tools send-telegram --text "Дайджест на DATE не собран, проверка не прошла."` Put the real date in place of DATE.
6. Only if the digest was sent in step 4: do the records steps below. If the digest was not sent, skip them.
7. Reply with one line: sent or failed, the verdict per stock, and the records result (saved, skipped, or failed with the step name).

## Closed day (`kind` is `holiday` or `weekend`)

Only the news is read, for 2 days.

0. Run `python -m tools records-pull`. It copies the last saved days into `records/`, so news that earlier reports showed is not shown again. If it fails, go on anyway and note the failure in your final reply.
1. In one message, call `news-analyst` once per ticker in TICKERS. Each prompt is:
   ```
   TICKER: <TICKER>
   DATE: <DATE>
   DAYS: 2
   ```
2. Take the JSON inside each reply's ```json fence. If a reply has no valid JSON, use `null` for that ticker.
3. Write `reports/news-<DATE>.json`, one object keyed by the configured tickers. Each value holds that analyst's JSON exactly as returned. Copy in full. Do not shorten, translate or retype anything. In commands, put the real date in place of DATE.
4. Run: `python -m tools build-closed-digest TICKERS --as-of DATE --news reports/news-DATE.json --records-dir records --out reports/digest-DATE.md`
5. If it printed `"ok": true`, run: `python -m tools send-telegram --file reports/digest-DATE.md`
6. Only if step 5 sent the message: keep the news record, so the next trading day does not show the same news as new. Run `python -m tools records-save TICKERS --as-of DATE --slot closed --news reports/news-DATE.json --digest reports/digest-DATE.md`. The --digest file makes the record keep only the news the message showed. Then `python -m tools records-push --as-of DATE --slot closed`. If one fails, note the step name and go on. It never changes the message.
7. If build-closed-digest failed (exit code 1 or 2), or the send in step 5 failed, send the `notice` text from `market-status`, copied exactly: `python -m tools send-telegram --text "<notice>"`
8. Reply with one line: sent, notice sent, or failed (say which step), and the reason.

## Records (normal days only, after the send)

These steps keep a small summary of the day. A failure here never changes the digest and never sends a second message. Run them one by one. If a step fails, note the step name and go on.

1. `python -m tools records-compare TICKERS --as-of DATE`. Put the `verdict_changed` tickers and the count of `new_urls` per ticker in your final reply, copied from the output. Do not add them to the Telegram message.
2. `python -m tools records-save TICKERS --as-of DATE`
3. `python -m tools records-push --as-of DATE`

Never run git yourself. Never push anywhere except through records-push. On holidays and weekends only the closed-day record in the closed-day steps is written.

## Rules

- Never print or echo `TELEGRAM_BOT_TOKEN` or `TELEGRAM_CHAT_ID`.
- Do not fetch data yourself and do not use web search, web fetch, curl or wget. Only `python -m tools ...`, the analyze-stock skill, the `risk-explainer` agent in step 2b, or on a closed day the news-analyst agent.
- Do not add facts, numbers or advice to the message. If a step fails, say which step failed.
- Never place or change an order.
- The risk and options text comes only from `risk-explainer`, copied unchanged. Never write or edit it yourself. On a closed day there is no `risk-explainer` step.
- On a closed day run only `news-analyst`. No price, numbers, bull, bear or risk checker.
- Never run git commands. Records go through python -m tools records-* only.
