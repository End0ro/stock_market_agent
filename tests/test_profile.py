"""Stage 3 step 1: the client profile file."""
import copy
import json

import pytest

from tools.profile import EXCLUDABLE, load_profile, validate_profile

EXAMPLE = "profile/example.json"


def good():
    return {
        "language": "ru",
        "holdings": ["KO"],
        "excluded_types": ["alcohol", "tobacco"],
        "rules": {"max_payout_ratio": 0.8, "max_yield_pct": 6.0},
        "pool": [
            {"ticker": "PEP", "name": "PepsiCo", "cik": "0000077476", "news_names": ["PepsiCo", "Pepsi"]},
            {"ticker": "PG", "name": "Procter & Gamble", "cik": "80424", "news_names": ["Procter & Gamble"]},
        ],
    }


def test_valid_profile_passes():
    assert validate_profile(good()) == []


def test_example_file_is_valid_and_loads():
    p = load_profile(EXAMPLE)
    assert validate_profile(p) == []


def test_example_holds_no_banned_type_name_in_pool():
    # the example pool is made up for tests, and still must not hold held tickers
    p = load_profile(EXAMPLE)
    pool = {e["ticker"] for e in p["pool"]}
    assert not pool & set(p["holdings"])


@pytest.mark.parametrize("key", ["language", "holdings", "excluded_types", "rules", "pool"])
def test_missing_key(key):
    p = good()
    del p[key]
    problems = validate_profile(p)
    assert any(key in x for x in problems)


def test_not_a_dict():
    assert validate_profile([]) != []
    assert validate_profile(None) != []


def test_unknown_excluded_type():
    p = good()
    p["excluded_types"] = ["alcohol", "pizza"]
    assert any("pizza" in x for x in validate_profile(p))


def test_all_agreed_types_are_excludable():
    assert set(EXCLUDABLE) == {"alcohol", "pork", "gambling", "tobacco", "adult_entertainment",
                               "weapons_defense", "banks_insurance"}


def test_tickers_must_be_upper_case():
    p = good()
    p["holdings"] = ["ko"]
    assert any("ko" in x for x in validate_profile(p))
    p = good()
    p["pool"][0]["ticker"] = "pep"
    assert any("pep" in x for x in validate_profile(p))


def test_pool_entry_needs_fields_and_good_cik():
    p = good()
    del p["pool"][0]["cik"]
    assert validate_profile(p) != []
    p = good()
    p["pool"][0]["cik"] = "abc"
    assert any("cik" in x.lower() for x in validate_profile(p))
    p = good()
    p["pool"][0]["news_names"] = []
    assert validate_profile(p) != []
    p = good()
    p["pool"][0]["news_names"] = [""]
    assert validate_profile(p) != []


def test_duplicate_pool_ticker():
    p = good()
    p["pool"][1]["ticker"] = "PEP"
    assert any("duplicate" in x for x in validate_profile(p))


def test_holding_inside_pool_is_a_problem():
    p = good()
    p["holdings"] = ["PEP"]
    assert any("PEP" in x and "pool" in x for x in validate_profile(p))


def test_rules_numbers():
    for bad in (0, 1.5, -1, "0.8", True, None):
        p = good()
        p["rules"]["max_payout_ratio"] = bad
        assert validate_profile(p) != [], bad
    for bad in (0, -2, "6", True):
        p = good()
        p["rules"]["max_yield_pct"] = bad
        assert validate_profile(p) != [], bad
    p = good()
    del p["rules"]["max_yield_pct"]
    assert validate_profile(p) != []


def test_language_values():
    p = good()
    p["language"] = "de"
    assert validate_profile(p) != []


@pytest.mark.parametrize("key", ["telegram_token", "TELEGRAM_BOT_TOKEN", "api_key", "apikey",
                                 "password", "chat_id", "secret"])
def test_secret_like_keys_rejected_anywhere(key):
    p = good()
    p[key] = "x"
    assert any(key in x for x in validate_profile(p))
    p = good()
    p["rules"][key] = "x"
    assert validate_profile(p) != []
    p = good()
    p["pool"][0][key] = "x"
    assert validate_profile(p) != []


def test_secret_like_value_rejected():
    p = good()
    p["holdings"] = ["KO"]
    p["note"] = "123456789:AAH1234567890abcdefghijklmnopqrstuvwxyz"
    assert any("token" in x.lower() for x in validate_profile(p))


def test_validate_does_not_change_input():
    p = good()
    before = copy.deepcopy(p)
    validate_profile(p)
    assert p == before


def test_load_profile_reads_json(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps(good()), encoding="utf-8")
    assert load_profile(str(f)) == good()


def test_load_profile_errors(tmp_path):
    with pytest.raises(ValueError):
        load_profile(str(tmp_path / "missing.json"))
    f = tmp_path / "bad.json"
    f.write_text("{nope", encoding="utf-8")
    with pytest.raises(ValueError):
        load_profile(str(f))


def test_client_profile_is_git_ignored():
    with open(".gitignore", encoding="utf-8") as fh:
        lines = [x.strip() for x in fh]
    assert "profile/client.json" in lines
