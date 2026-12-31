import json
import os
from email.message import Message
from http.client import HTTPConnection
from threading import Thread
from urllib.error import HTTPError

import pytest

import bridge


@pytest.fixture
def config_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, "ROOT", tmp_path)
    monkeypatch.delenv("AZURE_TRANSLATOR_KEY", raising=False)
    monkeypatch.delenv("AZURE_TRANSLATOR_REGION", raising=False)
    monkeypatch.delenv("UNRELATED_SETTING", raising=False)
    (tmp_path / ".env").write_text(
        'AZURE_TRANSLATOR_KEY="test-value"\n'
        "AZURE_TRANSLATOR_REGION=WestEurope\nUNRELATED_SETTING=ignore\n"
    )
    return tmp_path


def test_azure_reads_only_selected_settings(config_dir, monkeypatch, capsys):
    monkeypatch.chdir(config_dir.parent)
    bridge.configure_azure(True)
    assert os.environ["AZURE_TRANSLATOR_KEY"] == "test-value"
    assert os.environ["AZURE_TRANSLATOR_REGION"] == "westeurope"
    assert "UNRELATED_SETTING" not in os.environ
    captured = capsys.readouterr()
    assert "test-value" not in captured.out + captured.err


def test_offline_never_enables_azure(config_dir, monkeypatch):
    monkeypatch.setenv("AZURE_TRANSLATOR_KEY", "inherited-test-value")
    bridge.configure_azure(False)
    assert not os.getenv("AZURE_TRANSLATOR_KEY")
    assert not os.getenv("AZURE_TRANSLATOR_REGION")


def test_shell_settings_override_file(config_dir, monkeypatch):
    monkeypatch.setenv("AZURE_TRANSLATOR_KEY", "shell-test-value")
    monkeypatch.setenv("AZURE_TRANSLATOR_REGION", "global")
    bridge.configure_azure(True)
    assert os.environ["AZURE_TRANSLATOR_KEY"] == "shell-test-value"
    assert os.getenv("AZURE_TRANSLATOR_REGION", "") in ("", "global")


@pytest.mark.parametrize("exists", [True, False])
def test_blank_config_keeps_secure_prompt(config_dir, monkeypatch, exists):
    env_file = config_dir / ".env"
    if exists:
        env_file.write_text("AZURE_TRANSLATOR_KEY=\nAZURE_TRANSLATOR_REGION=\n")
    else:
        env_file.unlink()
    monkeypatch.setattr(bridge.getpass, "getpass", lambda prompt: "")
    bridge.configure_azure(True)
    assert not os.getenv("AZURE_TRANSLATOR_KEY")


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

    def post(data=None, headers=None, raw=None, path="/translate"):
        client = HTTPConnection("127.0.0.1", server.server_port, timeout=20)
        payload = {"provider": "local", "target": "en", "texts": ["D\u011bkuji."]} | (
            data or {}
        )
        client.request(
            "POST",
            path,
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


@pytest.mark.parametrize(
    ("http", "body", "reason"),
    [
        (403, b'{"error":{"code":403001}}', "azure_limit"),
        (403, b'{"error":{"code":"403001"}}', "azure_limit"),
        (403, b'{"error":{"code":403000,"message":"403001"}}', "azure_auth"),
        (403, b'{"error":null}', "azure_auth"),
        (403, b"wrong key 403001", "azure_auth"),
        (401, b'{"error":{"code":403001}}', "azure_auth"),
        (429, b'{"error":{"code":429001}}', "azure_busy"),
        (429, b"", "azure_busy"),
    ],
)
def test_distinguish_azure_limits(call, monkeypatch, http, body, reason):
    from io import BytesIO

    monkeypatch.setenv("AZURE_TRANSLATOR_KEY", "dummy")

    def fail(*args, **kwargs):
        raise HTTPError("", http, "private", Message(), BytesIO(body))

    monkeypatch.setattr(bridge, "urlopen", fail)
    status, data = call({"provider": "azure"})
    assert status == (403 if reason == "azure_auth" else 429)
    assert data == {"error": reason}


def test_quota_probe(call, monkeypatch):
    checks = []

    def probe(target, texts):
        checks.append((target, texts))
        if len(checks) == 1:
            raise bridge.ServiceError(429, "azure_limit")
        return ["yes"]

    monkeypatch.setattr(bridge, "translate_azure", probe)

    def check(manual):
        return call(raw=json.dumps({"manual": manual}), path="/quota")

    assert check(False) == (429, {"error": "azure_limit"})
    assert check(False) == (429, {"error": "azure_limit"})
    assert checks == [("en", ["ano"])]
    assert check(True) == (200, {"available": True})
    assert len(checks) == 2
    assert check(False) == (200, {"available": True})
    assert len(checks) == 2


def test_probe_rejects_page_data_and_untrusted_origin(call, monkeypatch):
    monkeypatch.setattr(
        bridge, "translate_azure", lambda *_: pytest.fail("unexpected probe")
    )
    assert call(path="/quota")[0] == 400
    assert call(path="/quota", raw='{"manual":"yes"}')[0] == 400
    assert call(path="/quota", raw='{"manual":true,"texts":["private"]}')[0] == 400
    assert (
        call(path="/quota", headers={"Origin": "https://unrelated.example"})[0] == 403
    )


def test_language_catalog(call, monkeypatch):
    from io import BytesIO

    monkeypatch.setenv("VLTAVA_LANGUAGES", "en-US,ru-RU,en-GB,zh-TW,cs-CZ")
    calls = []

    def catalog(url, timeout):
        calls.append(url)
        assert "scope=translation" in url
        return BytesIO(
            json.dumps(
                {
                    "translation": {
                        code: {"name": code, "nativeName": code}
                        for code in ("ru", "en", "cs", "de", "zh-Hant", "bad&x")
                    }
                }
            ).encode()
        )

    monkeypatch.setattr(bridge, "urlopen", catalog)
    status, data = call(path="/languages", raw='{"provider":"local"}')
    assert status == 200 and data["preferred"] == ["en", "ru"]
    assert set(data["languages"]) == {"ru", "en"} and not calls
    for _ in range(2):
        status, data = call(path="/languages", raw='{"provider":"azure"}')
        assert status == 200 and data["preferred"] == ["en", "ru", "zh-Hant"]
        assert set(data["languages"]) == {"ru", "en", "de", "zh-Hant"}
    assert len(calls) == 1
    assert call(path="/languages", raw='{"provider":"unknown"}')[0] == 400
    assert call(path="/languages", headers={"Origin": "https://example.com"})[0] == 403
    monkeypatch.setattr(bridge, "translate_azure", lambda target, texts: [target])
    assert call({"provider": "azure", "target": "zh-Hant"}) == (
        200,
        {"translations": ["zh-Hant"]},
    )
    for code in ("cs", "bad&x", "de&to=ru", "zz", []):
        assert call({"provider": "azure", "target": code})[0] == 400
    assert call({"target": "de"})[0] == 400


def test_catalog_offline_fallback(call, monkeypatch):
    def offline(*args, **kwargs):
        raise OSError

    monkeypatch.setattr(bridge, "urlopen", offline)
    monkeypatch.setenv("VLTAVA_LANGUAGES", "fr-CA,pt-PT,zh-CN,uk-UA")
    status, data = call(path="/languages", raw='{"provider":"azure"}')
    assert status == 200 and len(data["languages"]) > 100
    assert data["preferred"] == ["fr-CA", "pt-PT", "zh-Hans", "uk"]
