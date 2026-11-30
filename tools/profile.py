"""The client profile file: style rules, holdings, pool and language. No secrets in it.

The real file is `profile/client.json` (not in git). `profile/example.json` is made up and is used in tests."""
import json
import re

from tools.sec import normalize_cik

EXCLUDABLE = ("alcohol", "pork", "gambling", "tobacco", "adult_entertainment",
              "weapons_defense", "banks_insurance")
REQUIRED = ("language", "holdings", "excluded_types", "rules", "pool")
LANGUAGES = ("ru", "en")
TICKER = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
SECRET_WORDS = ("token", "secret", "password", "passwd", "api_key", "apikey", "chat_id", "credential")
TOKEN_VALUE = re.compile(r"\d{6,}:[A-Za-z0-9_\-]{25,}")


def load_profile(path: str) -> dict:
    """Read the JSON file. Raises ValueError with a plain message if it cannot be read."""
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except OSError as e:
        raise ValueError(f"cannot read profile {path}: {e.strerror or e}") from e
    except ValueError as e:
        raise ValueError(f"profile {path} is not valid JSON: {e}") from e


def _is_number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _scan_secrets(node, where: str, problems: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            low = str(key).lower()
            if any(word in low for word in SECRET_WORDS):
                problems.append(f"{where}{key}: secret-like key, secrets do not belong in the profile")
            _scan_secrets(value, f"{where}{key}.", problems)
    elif isinstance(node, list):
        for i, value in enumerate(node):
            _scan_secrets(value, f"{where}{i}.", problems)
    elif isinstance(node, str) and TOKEN_VALUE.search(node):
        problems.append(f"{where.rstrip('.')}: value looks like a bot token, secrets do not belong in the profile")


def _validate_pool(pool, holdings: list, problems: list[str]) -> None:
    if not isinstance(pool, list) or not pool:
        problems.append("pool: must be a non-empty list")
        return
    seen = set()
    for i, entry in enumerate(pool):
        label = f"pool[{i}]"
        if not isinstance(entry, dict):
            problems.append(f"{label}: must be an object")
            continue
        ticker = entry.get("ticker")
        if not isinstance(ticker, str) or not TICKER.match(ticker):
            problems.append(f"{label}.ticker: {ticker!r} must be an upper case ticker")
        else:
            if ticker in seen:
                problems.append(f"{label}.ticker: duplicate {ticker}")
            seen.add(ticker)
            if ticker in holdings:
                problems.append(f"{label}.ticker: {ticker} is already held, so it must not be in the pool")
        if not isinstance(entry.get("name"), str) or not entry.get("name", "").strip():
            problems.append(f"{label}.name: missing")
        cik = entry.get("cik")
        if cik is None or normalize_cik(cik) is None:
            problems.append(f"{label}.cik: {cik!r} must be 1 to 10 digits")
        names = entry.get("news_names")
        if (not isinstance(names, list) or not names
                or not all(isinstance(n, str) and n.strip() for n in names)):
            problems.append(f"{label}.news_names: must be a non-empty list of names")


def validate_profile(profile) -> list[str]:
    """A list of plain problems. Empty means the profile is usable."""
    if not isinstance(profile, dict):
        return ["profile: must be an object"]
    problems: list[str] = []
    for key in REQUIRED:
        if key not in profile:
            problems.append(f"{key}: missing")
    if profile.get("language") is not None and profile["language"] not in LANGUAGES:
        problems.append(f"language: {profile['language']!r} must be one of {', '.join(LANGUAGES)}")

    holdings = profile.get("holdings")
    held_ok: list = []
    if "holdings" in profile:
        if not isinstance(holdings, list):
            problems.append("holdings: must be a list")
        else:
            for t in holdings:
                if isinstance(t, str) and TICKER.match(t):
                    held_ok.append(t)
                else:
                    problems.append(f"holdings: {t!r} must be an upper case ticker")

    types = profile.get("excluded_types")
    if "excluded_types" in profile:
        if not isinstance(types, list):
            problems.append("excluded_types: must be a list")
        else:
            for t in types:
                if t not in EXCLUDABLE:
                    problems.append(f"excluded_types: unknown type {t!r}, known: {', '.join(EXCLUDABLE)}")

    rules = profile.get("rules")
    if "rules" in profile:
        if not isinstance(rules, dict):
            problems.append("rules: must be an object")
        else:
            ratio = rules.get("max_payout_ratio")
            if not _is_number(ratio) or not 0 < ratio <= 1:
                problems.append("rules.max_payout_ratio: must be a number above 0 and at most 1")
            cap = rules.get("max_yield_pct")
            if not _is_number(cap) or cap <= 0:
                problems.append("rules.max_yield_pct: must be a number above 0")

    if "pool" in profile:
        _validate_pool(profile["pool"], held_ok, problems)

    _scan_secrets(profile, "", problems)
    return problems
