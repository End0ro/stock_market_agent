---
name: analyze-stock
description: Run the analysis team on one stock for one as-of date, write the Russian report and the result JSON. Use for the backtest, the daily digest, or after an urgent alert. Arguments are TICKER DATE, such as NVDA 2026-11-05. An optional third word, `evening` (the 20:00 run) or `qa` (a client question during the day).
argument-hint: TICKER YYYY-MM-DD [evening|qa]
---

# Analyze one stock

Ticker: `$0`. As-of date: `$1`. Slot word: `$2` (may be empty).

If the ticker or the date is missing, or the date is not YYYY-MM-DD, stop and say so. Use the ticker in upper case. Below, TICKER and DATE mean these two values.

SLOT is `evening` if the slot word is `evening`, `qa` if the slot word is `qa`, and `morning` if it is empty. If a slot word is given and it is anything else, stop and say so. SLOT `qa` compares with the newest record of any slot, today's included, so a flip since this morning is explained.

## Rules for you, the main agent

- You do not fetch data. Only the three analysts run `python -m tools ...`. Never use web search, web fetch, curl or wget.
- Use only what the roles return. Do not add facts from memory, and nothing you know from after DATE.
- The verdict is the risk checker's. Do not change it.
- Pass each role its inputs inline in the Agent prompt, as the exact JSON the earlier roles returned. Roles do not read each other's files.
- During a run, do not read anything in `docs/`, `reports/` or `backtest/`. The exceptions are the previous-verdict command and its fallback in step 5, and the files for DATE that you are about to overwrite. Earlier reports and results can hold facts from after DATE.

## Step 1: three analysts, in parallel

In one message, make three Agent calls: `news-analyst`, `numbers-analyst`, `price-analyst`. Each prompt is:

```
TICKER: <TICKER>
DATE: <DATE>
```

## Step 2: check each role's output

Take the JSON inside the role's ```json fence. It is valid only if it parses and has the right keys and values:

- news-analyst: `status` (ok, none_found, unavailable), `events` (list; each has `date`, `headline`, `url`, `type`, `severity`, `why`; `headline_ru`, the headline in Russian, is used by the report text), `notes` (list).
- numbers-analyst: `status`, `items` (list; each has `name`, `value`, `period_end`, `filed`, `url`), `missing` (list), `notes` (list, age notes; optional, a missing key counts as an empty list).
- price-analyst: `status`, `close`, `close_date`, `day_change_pct`, `drop_from_20d_high_pct`, `sma50`, `sma200`, `url`, `comment`. For a successful result, also keep `price_kind` and any `last_completed_close`.
- bull: `points` (list; each has `claim`, `evidence_url`).
- bear: `points`, `answers_to_bull` (list; each has `bull_claim`, `answer`, `evidence_url`).
- risk-checker: `verdict` (keep, watch, review), `reason`, `key_evidence` (list), `rule_problems` (list), `changed_from_previous` (null or object with `previous`, `why`).

Nothing may be dated after DATE. The output is also not valid if:

- any news event `date` is after DATE,
- the price `close_date` is after DATE,
- any numbers item `filed` is after DATE.

Apply this check to every role, in this step and in steps 3 to 5. If a role's output is not valid, run that role once more with the same prompt, plus this line at the end: `Your last answer was not valid: <what was wrong, such as the JSON parse error>. Fix it and answer again.` If it is still not valid: the verdict is `review`, the reason is `analysis failed: <role name>`, skip the remaining roles and go to step 6. Keep the bad output in the roles file (step 8) as `{"invalid_output": "<the text>"}`.

## Step 3: bull

Agent call `bull`. Prompt: TICKER, DATE, then the three analyst JSONs, each under a label (`News report:`, `Numbers report:`, `Price report:`).

## Step 4: bear

Agent call `bear`. Prompt: the same as step 3, plus `Bull output:` and the bull JSON.

## Step 5: risk checker

Run `python -m tools previous-verdict TICKER --as-of DATE --slot SLOT --records-dir records`. It prints `{"as_of", "verdict", "reason"}` from the newest saved record older than this run, or the word `none`. If it prints JSON, pass that JSON. If it prints `none`, or the command fails, look only in `backtest/results/`, for files named `<TICKER>-<date>.json`. Use only the one with the latest date before DATE, and read no other file there. Never use a file dated on or after DATE. If there is one, pass `{"as_of", "verdict", "reason"}` from it. If not, pass `none`.

Agent call `risk-checker`. Prompt: TICKER, DATE, the three analyst JSONs, the bull JSON, the bear JSON, and `Previous verdict:` with the value above.

## Step 6: write the report

Create the `reports/` folder if it does not exist. Write `reports/<TICKER>-<DATE>.md` in clear, conversational Russian, using only the role outputs. Use short sentences and explain technical or legal terms when the reader needs them. Put the most important risk first.

Read `profile/investor-context.md` and `voice.md` at this step if available. Use the investor's goals to explain why supported developments matter to them and point out relevant moves that meet their attention thresholds when the sourced comparison period matches. Use the voice guide to choose the level of detail and explain unfamiliar terms within the report format below. Cite the observed move and describe the preference in words. Keep private notes out of the report and role inputs. Treat the profile as preferences. The role outputs determine facts and the risk checker determines the verdict.

- `# <TICKER> на <DATE>`: use the company name with the ticker if the name appears in the role outputs. The date may be YYYY-MM-DD or written as `29 ноября 2026 года`.
- Start with a short paragraph about the main risk: what happened, how serious it is, and what is still uncertain. Link to the evidence. If there is no material risk, say so plainly. Keep the risk checker's verdict in the result JSON. If it changed, explain what changed and why in the report.
- `## Что ещё произошло`: summarize the remaining material news. Group related items and put a descriptive source link after each claim or group of related claims. If an event has `url: null`, say its source link could not be fetched. You may give its YYYY-MM-DD date, but leave out other digits that cannot be sourced. If there are no events, say no material company news was found.
- `## Цена и цифры`: group related figures. Give the reported price and `close_date`, day move, drop from the 20-day high, position versus the 50-day and 200-day averages, and the price alert level. Use `цена на момент проверки` for `price_kind: intraday` and `цена закрытия` for `price_kind: close`. If you mention `last_completed_close`, label it as the previous completed close and give its own date. Give the reporting periods and use `label_ru` for dividend and debt, preserving the meaning of the SEC concept. Show large values in млрд $ with two decimals, such as `96,22 млрд $`. Explain `P/E (последний квартал × 4)` as the ratio of price to profit using the last completed close and quarterly earnings per share multiplied by four. Give the earnings period and link to both sources.
- `## Чего не хватает`: include relevant gaps when present: missing fields, failed sources, news notes (such as a day that could not be checked or hit the item cap), and numbers notes (name the affected value and say how old it is in words). You may put an age note beside its figure instead. For `ids not found in window`, say `Не удалось получить подробности по одной из найденных новостей.` Use `по некоторым из найденных новостей` when several IDs are missing. Treat it as an article lookup issue. Restate the notes in words, with no digits except YYYY-MM-DD dates.
- `## Что можно сделать`: give exactly two bullets beginning with `**Держать**` and `**Продать**`, each with a short condition tied to the evidence and the reader's tolerance for risk. Phrase both as options. Never tell the reader to act now.
- The last line is exactly: `Это только анализ, решение принимаете вы.`

Use descriptive Markdown links such as `[Отчёт Apple за июньский квартал](https://...)`. Copy URLs exactly from the role outputs. Put a source on the same line as each numerical claim, with multiple links when the figures come from different sources. If a number has no source, leave it out. Use bullets and omit numbered reference markers and the source list.

The checker in step 7 checks the closing line, forbidden instructions such as `купите сейчас`, and whether lines with digits have a source. ISO dates and the spelled-out date at the end of the title are exempt. The checker cannot tell whether a link supports a specific claim. You must match them yourself.

If a role failed after its retry, report which role failed and which evidence is available, with links. Keep the fallback `review` verdict in the saved result. Explain the limits of the analysis and make both options conditional on what the available evidence supports.

## Step 7: check the report

Run `python -m tools check-report reports/<TICKER>-<DATE>.md`. It prints `{"ok": ..., "problems": [...]}`. If there are problems, fix the report once and run the check again. If it still fails, leave it and record the problems.

## Step 8: save the result JSON

Write one file, `reports/<TICKER>-<DATE>.roles.json`, holding the six role outputs exactly as returned. Copy each in full. Do not shorten, summarize or retype a claim.

```json
{
  "news_analyst": {}, "numbers_analyst": {}, "price_analyst": {},
  "bull": {}, "bear": {}, "risk_checker": {}
}
```

- A role that was not run is `null`. A role whose output was not valid is `{"invalid_output": "<the text>"}`.

Then run:

`python -m tools save-result TICKER --as-of DATE --roles reports/TICKER-DATE.roles.json --report reports/TICKER-DATE.md --attempts N`

`N` is 1, or 2 if you fixed the report once in step 7.

- The command writes `backtest/results/<TICKER>-<DATE>.json` itself. It fills the verdict, reason, high-severity events, report path and report check. Never write that file by hand.
- If it prints `"ok": false`, re-copy the named role's output in full from what that role returned, into the roles file, and run the command again. Never write role content yourself and never invent list items to pass the check.
- If it fails a second time, or exits with code 2 (plain error text on stderr, no JSON), stop. Do not write the result file by hand. Say in your one-line reply that saving the result failed for TICKER, with the problems.

Then reply with one line: TICKER, DATE, verdict, and whether the report check passed.
