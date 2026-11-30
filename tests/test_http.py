from tools.http import get_json


class FakeResp:
    def __init__(self, status_code, payload=None, json_error=False):
        self.status_code = status_code
        self._payload = payload
        self._json_error = json_error

    def json(self):
        if self._json_error:
            raise ValueError("not json")
        return self._payload


def make_get(responses):
    calls = []
    queue = list(responses)

    def _get(url, params=None, headers=None, timeout=None):
        calls.append({"url": url, "params": params, "headers": headers, "timeout": timeout})
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return _get, calls


def test_200_json_returns_body():
    _get, calls = make_get([FakeResp(200, {"a": 1})])
    r = get_json("http://x", params={"p": 1}, headers={"h": "v"}, _get=_get, _sleep=lambda s: None)
    assert (r.status, r.body, r.error) == (200, {"a": 1}, None)
    assert calls[0]["params"] == {"p": 1} and calls[0]["headers"] == {"h": "v"}


def test_429_then_200_retries_once_after_2s():
    _get, calls = make_get([FakeResp(429), FakeResp(200, [1])])
    slept = []
    r = get_json("http://x", _get=_get, _sleep=slept.append)
    assert r.status == 200 and r.body == [1]
    assert slept == [2] and len(calls) == 2


def test_429_twice_returns_429():
    _get, calls = make_get([FakeResp(429), FakeResp(429)])
    slept = []
    r = get_json("http://x", _get=_get, _sleep=slept.append)
    assert r.status == 429 and r.body is None
    assert slept == [2] and len(calls) == 2


def test_exception_returns_error():
    _get, _ = make_get([ConnectionError("boom")])
    r = get_json("http://x", _get=_get, _sleep=lambda s: None)
    assert r.status is None and r.body is None and "boom" in r.error


def test_non_json_body():
    _get, _ = make_get([FakeResp(200, json_error=True)])
    r = get_json("http://x", _get=_get, _sleep=lambda s: None)
    assert (r.status, r.body, r.error) == (200, None, "invalid JSON")
