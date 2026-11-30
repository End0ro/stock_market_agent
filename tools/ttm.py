"""A twelve-month number from SEC facts, for the idea rules.

One quarter is a weak base for dividend and EPS (timing, seasonality), so the idea rules use the
last twelve months. The fourth quarter is not filed on its own, so a twelve-month sum is built like this:

    last full year + this year so far - the same months last year

Nothing is guessed: if a part is missing, that period is skipped and an older complete one is used
(its age is then checked by the caller). If nothing is complete, the answer is None."""
from datetime import date, timedelta

YEAR = (350, 380)                     # days in a full fiscal year (52/53 week years included)
PARTS = ((80, 100), (170, 200), (260, 290))   # three, six, nine months from the start of the year


def _d(s) -> date | None:
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def _length(entry: dict) -> int:
    return (entry["_end"] - entry["_start"]).days


def _in(days: int, bounds: tuple[int, int]) -> bool:
    return bounds[0] <= days <= bounds[1]


def _collect(gaap: dict, concept: str, unit: str, as_of_iso: str) -> dict:
    """Usable entries by (start, end). For one period the latest filed value wins."""
    best: dict = {}
    for raw in gaap.get(concept, {}).get("units", {}).get(unit, []) or []:
        if not isinstance(raw, dict):
            continue
        val, accn, filed = raw.get("val"), raw.get("accn"), raw.get("filed")
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            continue
        if not isinstance(accn, str) or not accn or not isinstance(filed, str) or filed > as_of_iso:
            continue
        start, end = _d(raw.get("start")), _d(raw.get("end"))
        if start is None or end is None or end < start:
            continue
        entry = {"val": val, "accn": accn, "filed": filed, "form": raw.get("form"),
                 "start": raw["start"], "end": raw["end"], "_start": start, "_end": end}
        entry["members"] = [entry]
        key = (raw["start"], raw["end"])
        if key not in best or filed > best[key]["filed"]:
            best[key] = entry
    best.update(_summed_quarters(best))
    return best


def _summed_quarters(entries: dict) -> dict:
    """Six and nine month totals built from single quarters, only where the filings do not tag the total.

    Every quarter must be there and each must follow the one before it, or no total is made."""
    quarters = sorted((x for x in entries.values() if _in(_length(x), PARTS[0])), key=lambda x: x["_start"])
    extra: dict = {}
    for first in quarters:
        chain = [first]
        while len(chain) < 3:
            follow = [q for q in quarters if 1 <= (q["_start"] - chain[-1]["_end"]).days <= 7]
            if not follow:
                break
            chain.append(max(follow, key=lambda q: q["filed"]))
            key = (first["start"], chain[-1]["end"])
            if key in entries or key in extra:
                continue
            last = max(chain, key=lambda q: q["filed"])
            extra[key] = {"val": sum(q["val"] for q in chain), "accn": last["accn"], "filed": last["filed"],
                          "form": None, "start": first["start"], "end": chain[-1]["end"],
                          "_start": first["_start"], "_end": chain[-1]["_end"], "members": list(chain)}
    return extra


def _part(entry: dict, label: str) -> list[dict]:
    """One part per filing value. A total built from quarters lists each quarter."""
    parts = []
    for m in entry["members"]:
        name = label if m is entry else f"{label} (quarter)"
        parts.append({"label": name, "value": m["val"], "start": m["start"], "end": m["end"],
                      "form": m["form"], "filed": m["filed"], "accn": m["accn"]})
    return parts


def _result(value, start: str, end: str, parts: list[dict], concept: str, method: str) -> dict:
    accns = list(dict.fromkeys(p["accn"] for p in sorted(parts, key=lambda p: p["filed"], reverse=True)))
    return {"value": round(value, 6), "period_start": start, "period_end": end,
            "parts": parts, "accns": accns, "concept": concept, "method": method}


def _one(entries: dict, concept: str) -> dict | None:
    years = [x for x in entries.values() if _in(_length(x), YEAR)]
    parts_now = [x for x in entries.values() if any(_in(_length(x), p) for p in PARTS)]
    # newest end first, longest period first (nine months before three months of the same end)
    cands = sorted(years + parts_now, key=lambda x: (x["_end"], _length(x), x["filed"]), reverse=True)
    for cur in cands:
        if _in(_length(cur), YEAR):
            return _result(cur["val"], cur["start"], cur["end"], _part(cur, "twelve months"),
                           concept, "one twelve-month value")
        fy = [x for x in years if 1 <= (cur["_start"] - x["_end"]).days <= 7]
        if not fy:
            continue
        fy = max(fy, key=lambda x: (x["_end"], x["filed"]))
        for prior in entries.values():
            same_len = abs(_length(prior) - _length(cur)) <= 10
            same_start = abs((prior["_start"] - fy["_start"]).days) <= 7
            year_back = 350 <= (cur["_end"] - prior["_end"]).days <= 380
            if same_len and same_start and year_back and prior["_end"] <= fy["_end"]:
                value = fy["val"] + cur["val"] - prior["val"]
                start = (prior["_end"] + timedelta(days=1)).isoformat()
                parts = [*_part(fy, "last full year"), *_part(cur, "this year so far"),
                         *_part(prior, "same months last year")]
                return _result(value, start, cur["end"], parts, concept,
                               "last full year + this year so far - same months last year")
    return None


def ttm(gaap: dict, concepts, unit: str, as_of_iso: str) -> dict | None:
    """The twelve-month value with the newest period end across the concepts (earlier concept wins a tie)."""
    best = None
    for concept in concepts:
        r = _one(_collect(gaap, concept, unit, as_of_iso), concept)
        if r and (best is None or r["period_end"] > best["period_end"]):
            best = r
    return best
