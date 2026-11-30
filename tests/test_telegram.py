from tools.telegram import send_message

TOKEN = "123:SECRET"


class FakeResp:
    def __init__(self, status_code, payload=None, json_error=False):
        self.status_code = status_code
        self._payload = payload
        self._json_error = json_error

    def json(self):
        if self._json_error:
            raise ValueError("not json")
        return self._payload


def make_post(item):
    calls = []

    def _post(url, json=None, timeout=None):
        calls.append({"url": url, "json": json, "timeout": timeout})
        if isinstance(item, Exception):
            raise item
        return item

    return _post, calls


def test_ok_sends_to_right_url_and_body():
    post, calls = make_post(FakeResp(200, {"ok": True}))
    r = send_message(TOKEN, "42", "hi", _post=post)
    assert r.ok and r.error is None
    assert calls[0]["url"] == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert calls[0]["json"] == {"chat_id": "42", "text": "hi"}


def test_telegram_error_returns_description():
    post, _ = make_post(FakeResp(400, {"ok": False, "description": "chat not found"}))
    r = send_message(TOKEN, "42", "hi", _post=post)
    assert not r.ok and "chat not found" in r.error and "400" in r.error


def test_network_error_hides_token():
    post, _ = make_post(RuntimeError(f"failed for https://api.telegram.org/bot{TOKEN}/sendMessage"))
    r = send_message(TOKEN, "42", "hi", _post=post)
    assert not r.ok and TOKEN not in r.error and "<token>" in r.error


def test_invalid_json():
    post, _ = make_post(FakeResp(502, json_error=True))
    r = send_message(TOKEN, "42", "hi", _post=post)
    assert not r.ok and "invalid JSON" in r.error


def test_text_over_4096_is_refused_without_sending():
    post, calls = make_post(FakeResp(200, {"ok": True}))
    r = send_message(TOKEN, "42", "x" * 4097, _post=post)
    assert not r.ok and "4096" in r.error and calls == []
