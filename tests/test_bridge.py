import json
from email.message import Message
from http.client import HTTPConnection
from threading import Thread
from urllib.error import HTTPError

import pytest

import bridge


def test_exited_process_is_reaped_without_another_request():
    import time

    try:
        bridge.translate_local("en", ["Example"])
        child = bridge.PROCESS
        assert child and child.stdin
        child.stdin.close()
        deadline = time.monotonic() + 2
        while child.returncode is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert child.returncode == 0
    finally:
        bridge.stop_worker()


@pytest.mark.parametrize(
    ("source", "result", "expected"),
    [
        ("2 500 K\u010d", "2500 RUB", False),
        ("20 K\u010d", "Only 20", False),
        ("2 500 K\u010d", "CZK 2,500", True),
        ("10 K\u010d", "10 \u043a\u0440\u043e\u043d", True),
        ("15 min", "50 minutes", False),
        ("14:25", "14:35", False),
        ("14", "1.4", False),
        ("5 ks", "5 pcs", True),
    ],
)
def test_validate_numbers(source, result, expected):
    assert bridge.safe_numbers(source, result) == expected


def test_restore_unsafe_translation(call, monkeypatch):
    monkeypatch.setattr(bridge, "translate_local", lambda target, texts: ["2500 RUB"])
    status, data = call({"texts": ["2500 CZK"]})
    assert status == 200 and data == {"translations": ["2500 CZK"], "preserved": [0]}


@pytest.fixture
def call():
    server = bridge.make_server(0)
    thread = Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.04}, daemon=True
    )
    thread.start()

    def post(data=None, headers=None, raw=None):
        client = HTTPConnection("127.0.0.1", server.server_port, timeout=20)
        payload = {"provider": "local", "target": "en", "texts": ["D\u011bkuji."]} | (
            data or {}
        )
        client.request(
            "POST",
            "/translate",
            body=raw or json.dumps(payload),
            headers={"Content-Type": "application/json", "X-Czech-Pages": "1"}
            | (headers or {}),
        )
        response = client.getresponse()
        assert not response.getheader("Access-Control-Allow-Origin")
        result = response.status, json.loads(response.read())
        client.close()
        return result

    yield post
    server.shutdown()
    server.server_close()
    bridge.stop_worker()


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://unrelated.example"},
        {"Host": "localhost.invalid"},
        {"X-Czech-Pages": ""},
        {"Content-Type": "text/plain"},
    ],
)
def test_browser_request_rejected(call, headers):
    assert call(headers=headers)[0] == 403


@pytest.mark.parametrize(
    "data",
    [
        {"target": "de"},
        {"provider": "another"},
        {"texts": []},
        {"texts": [1]},
        {"texts": ["too long" * 3000]},
        {"texts": [" "]},
        {"texts": ["one"] * 101},
    ],
)
def test_bad_request(call, data):
    assert call(data)[0] == 400


def test_oversized_and_malformed(call):
    assert call(raw="invalid")[0] == 400
    assert call(raw="a" * 75000)[0] == 413


def test_local(call):
    status, result = call(headers={"Origin": "safari-web-extension://example"})
    assert status == 200 and "thank" in result["translations"][0].lower()


def test_azure_missing(call, monkeypatch):
    monkeypatch.delenv("AZURE_TRANSLATOR_KEY", raising=False)
    assert call({"provider": "azure"}) == (503, {"error": "azure_unavailable"})


def test_azure_request_and_quota(call, monkeypatch):
    from io import BytesIO

    monkeypatch.setenv("AZURE_TRANSLATOR_KEY", "dummy")
    monkeypatch.setenv("AZURE_TRANSLATOR_REGION", "westeurope")

    def send(request, timeout):
        assert request.full_url.startswith(
            "https://api-eur.cognitive.microsofttranslator.com/translate?"
        )
        assert "from=cs" in request.full_url and "to=en" in request.full_url
        assert request.get_header("Ocp-apim-subscription-region") == "westeurope"
        assert request.get_header("Ocp-apim-subscription-key") == "dummy"
        assert json.loads(request.data) == [{"Text": "D\u011bkuji."}]
        return BytesIO(b'[{"translations":[{"text":"Thanks."}]}]')

    monkeypatch.setattr(bridge, "urlopen", send)
    assert call({"provider": "azure"}) == (200, {"translations": ["Thanks."]})

    def refuse(*args, **kwargs):
        raise HTTPError(
            "", 403, "dummy", Message(), BytesIO(b'{"error":{"code":403001}}')
        )

    monkeypatch.setattr(bridge, "urlopen", refuse)
    assert call({"provider": "azure"}) == (429, {"error": "azure_limit"})
