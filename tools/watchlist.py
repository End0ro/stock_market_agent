import json
import os
import re
from pathlib import Path

from tools.sec import normalize_cik

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "watchlist.json"
TICKER = re.compile(r"[A-Z0-9][A-Z0-9.-]{0,9}")


def load_watchlist():
    """Read the default or environment-selected report watchlist in its display order."""
    path = Path(os.environ.get("STOCK_WATCHLIST_PATH") or DEFAULT_PATH)
    entries = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(entries, list) or not entries:
        raise ValueError("watchlist must hold a non-empty array of stocks")
    stocks = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("ticker"), str):
            raise ValueError("watchlist entries need a ticker")
        ticker = entry["ticker"].upper()
        if not TICKER.fullmatch(ticker) or ticker in stocks:
            raise ValueError(f"invalid or duplicate watchlist ticker: {ticker!r}")
        stock = {}
        if "cik" in entry:
            cik = normalize_cik(entry["cik"])
            if cik is None:
                raise ValueError(f"invalid SEC CIK for {ticker}")
            stock["cik"] = cik
        if "names" in entry:
            names = entry["names"]
            if not isinstance(names, list) or not names or not all(isinstance(n, str) and n.strip() for n in names):
                raise ValueError(f"invalid company names for {ticker}")
            stock["names"] = [n.strip() for n in names]
        stocks[ticker] = stock
    return stocks
