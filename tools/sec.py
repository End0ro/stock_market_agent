import os

from tools.http import get_json
from tools.result import Result

SEC_SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik}.json"


def normalize_cik(cik) -> str | None:
    """A CIK as a 10 digit string, or None if it is not 1 to 10 digits."""
    text = str(cik).strip() if cik is not None else ""
    if not text.isascii() or not text.isdigit() or len(text) > 10:
        return None
    return text.zfill(10)


def check_cik(ticker: str, cik, http_get=get_json) -> Result:
    """Check that a SEC CIK belongs to a ticker, using the `tickers` list on the SEC submissions page.

    Also returns the company name and the SEC industry code. The industry code is one code per
    company, so it is a hint only, not proof of what the company sells."""
    ticker = ticker.upper()
    padded = normalize_cik(cik)
    if padded is None:
        return Result.unavailable(f"bad CIK {cik!r}, use 1 to 10 digits")
    url = SEC_SUBMISSIONS.format(cik=padded)
    ua = os.environ.get("SEC_USER_AGENT", "stock-marker-agent research admin@example.com")
    resp = http_get(url, headers={"User-Agent": ua})
    if resp.status != 200 or resp.body is None:
        reason = resp.error or (f"HTTP {resp.status}" if resp.status != 200 else "empty response")
        return Result.unavailable(f"SEC EDGAR could not be checked: {reason}")
    try:
        listed = [str(t).upper() for t in resp.body["tickers"]]
        name = resp.body["name"]
        sic = resp.body.get("sic") or None
        sic_description = resp.body.get("sicDescription") or None
    except (KeyError, TypeError, AttributeError):
        return Result.unavailable("SEC EDGAR could not be checked: unexpected response format")
    if ticker not in listed:
        shown = ", ".join(listed) if listed else "none"
        return Result.unavailable(f"CIK {padded} lists tickers {shown}, not {ticker}")
    data = {"ticker": ticker, "cik": padded, "name": name, "sic": sic, "sic_description": sic_description}
    return Result.ok(data, sources=[url])
