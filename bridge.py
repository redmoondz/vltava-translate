"""Loopback-only bridge for Safari. No page or credential logging."""

import getpass
import json
import os
import re
import select
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import cast
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from dotenv import dotenv_values

HOST = "127.0.0.1"
PORT = 17831
ROOT = Path(__file__).resolve().parent
LOCK = threading.RLock()
PROCESS: subprocess.Popen[str] | None = None
LANGUAGE = ""


class ServiceError(Exception):
    def __init__(self, status: int, code: str):
        self.status = status
        self.code = code


def numbers(text: str):
    normalized = re.sub(r"(?<=\d)[, .\u00a0\u202f](?=\d{3}(?!\d))", "", text)
    return re.findall(r"\d+(?:[.,]\d+)?", normalized.replace(",", "."))


def safe_numbers(source: str, result: str) -> bool:
    if numbers(source) != numbers(result):
        return False
    if "%" in source and "%" not in result:
        return False
    czk = r"(?:K\u010d|CZK|korun\w*|\u043a\u0440\u043e\u043d\w*|crowns?)(?!\w)"
    if re.search(czk, source, re.IGNORECASE):
        if len(re.findall(czk, result, re.IGNORECASE)) != len(
            re.findall(czk, source, re.IGNORECASE)
        ):
            return False
        if re.search(
            r"\u20bd|\u0440\u0443\u0431(?:\.|\u043b\w*)|RUB|rou?bles?",
            result,
            re.IGNORECASE,
        ):
            return False
    return True


def stop_worker():
    global PROCESS
    with LOCK:
        if PROCESS:
            if PROCESS.stdin:
                PROCESS.stdin.close()
            try:
                PROCESS.wait(timeout=1)
            except subprocess.TimeoutExpired:
                PROCESS.kill()
                PROCESS.wait()
            if PROCESS.stdout:
                PROCESS.stdout.close()
            PROCESS = None


def worker_command(target: str, *, isolated: bool) -> list[str]:
    entry = ["-I", "-B", "-m", "engines"] if isolated else [str(ROOT / "engines.py")]
    return [sys.executable, *entry, target, "20"]


def translate_local(target: str, texts: list[str]) -> list[str]:
    global PROCESS, LANGUAGE
    with LOCK:
        if target != LANGUAGE:
            stop_worker()
        for _ in range(2):
            if PROCESS is None or PROCESS.poll() is not None:
                stop_worker()
                LANGUAGE = target
                PROCESS = subprocess.Popen(
                    worker_command(target, isolated=bool(sys.flags.isolated)),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                    env={
                        "PATH": "/usr/bin:/bin",
                        "PYTHONUTF8": "1",
                        "OMP_WAIT_POLICY": "PASSIVE",
                    },
                )
                # Reap an idle exit even if the user never sends another request.
                threading.Thread(target=PROCESS.wait, daemon=True).start()
            assert PROCESS.stdin and PROCESS.stdout
            try:
                PROCESS.stdin.write(json.dumps(texts) + "\n")
                PROCESS.stdin.flush()
                if not select.select([PROCESS.stdout], [], [], 40)[0]:
                    stop_worker()
                    raise ServiceError(504, "local_timeout")
                raw = PROCESS.stdout.readline()
                if raw:
                    return json.loads(raw)
            except BrokenPipeError:
                pass
            stop_worker()
    raise ServiceError(503, "model_unavailable")


def free_quota_exceeded(body: bytes) -> bool:
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        return False
    error = payload.get("error") if isinstance(payload, dict) else None
    return isinstance(error, dict) and error.get("code") in (403001, "403001")


def translate_azure(target: str, texts: list[str]) -> list[str]:
    key = os.environ.get("AZURE_TRANSLATOR_KEY", "").strip()
    if not key:
        raise ServiceError(503, "azure_unavailable")
    headers = {"Content-Type": "application/json", "Ocp-Apim-Subscription-Key": key}
    region = os.environ.get("AZURE_TRANSLATOR_REGION", "").strip()
    if region and region != "global":
        headers["Ocp-Apim-Subscription-Region"] = region
    req = Request(
        "https://api-eur.cognitive.microsofttranslator.com/translate?api-version=3.0&from=cs&to="
        + target,
        data=json.dumps([{"Text": t} for t in texts]).encode(),
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(req, timeout=12) as res:
            return [item["translations"][0]["text"] for item in json.load(res)]
    except HTTPError as exc:
        if exc.code == 429:
            raise ServiceError(429, "azure_busy") from None
        if exc.code == 403 and free_quota_exceeded(exc.read(4096)):
            raise ServiceError(429, "azure_limit") from None
        if exc.code in (401, 403):
            raise ServiceError(403, "azure_auth") from None
        raise ServiceError(502, "azure_error") from None
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        raise ServiceError(502, "azure_error") from None


LOCAL_TARGETS = ("en", "ru")
CATALOG_URL = "https://api.cognitive.microsofttranslator.com/languages?api-version=3.0&scope=translation"
BUNDLED = json.loads((ROOT / "languages.json").read_text())


def preferred_codes(languages):
    available = {code.lower(): code for code in languages}
    result = []
    for tag in os.getenv("VLTAVA_LANGUAGES", "").split(","):
        tag = tag.lower().replace("_", "-")
        parts = tag.split("-")
        base = parts[0]
        candidates = [tag]
        if base == "zh":
            traditional = {"hant", "hk", "tw", "mo"}.intersection(parts)
            candidates.append("zh-hant" if traditional else "zh-hans")
        elif base in ("sr", "mn"):
            candidates.append(
                base
                + (
                    "-latn"
                    if "latn" in parts
                    else "-mong"
                    if "mong" in parts
                    else "-cyrl"
                )
            )
        elif base == "no":
            candidates.append("nb")
        candidates.extend(("-".join(parts[:2]), base))
        match = next((available[c] for c in candidates if c in available), None)
        if match and match not in result:
            result.append(match)
    return result


class LanguageCatalog:
    def __init__(self):
        self.languages = BUNDLED
        self.until = 0.0
        self.lock = threading.Lock()

    def refresh(self):
        with self.lock:
            if time.monotonic() < self.until:
                return
            self.until = time.monotonic() + 300
            try:
                with urlopen(CATALOG_URL, timeout=3) as response:
                    entries = json.loads(response.read(512_000))["translation"]
                if not isinstance(entries, dict):
                    return
                valid = {
                    code: {key: item[key] for key in ("name", "nativeName")}
                    for code, item in entries.items()
                    if re.fullmatch(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", code)
                    and code != "cs"
                    and isinstance(item, dict)
                    and all(
                        isinstance(item.get(k), str) and 0 < len(item[k]) <= 128
                        for k in ("name", "nativeName")
                    )
                }
                if all(code in valid for code in LOCAL_TARGETS):
                    self.languages = valid
                    self.until = time.monotonic() + 86400
            except (OSError, ValueError, TypeError, KeyError, RecursionError):
                return

    def get(self, data):
        if (
            not isinstance(data, dict)
            or set(data) != {"provider"}
            or data["provider"] not in ("local", "azure")
        ):
            raise ServiceError(400, "bad_request")
        if data["provider"] == "azure":
            self.refresh()
            languages = self.languages
        else:
            languages = {code: BUNDLED[code] for code in LOCAL_TARGETS}
        return {"languages": languages, "preferred": preferred_codes(languages)}


def translate(payload, catalog: LanguageCatalog | None = None):
    if not isinstance(payload, dict):
        raise ServiceError(400, "bad_request")
    target = payload.get("target")
    provider = payload.get("provider")
    texts = payload.get("texts")
    azure_targets = catalog.languages if catalog else BUNDLED
    allowed = LOCAL_TARGETS if provider == "local" else azure_targets
    if (
        provider not in ("azure", "local")
        or not isinstance(target, str)
        or target not in allowed
        or not isinstance(texts, list)
        or not 1 <= len(texts) <= 100
        or not all(isinstance(t, str) and t.strip() and len(t) <= 4000 for t in texts)
        or sum(map(len, texts)) > 10000
    ):
        raise ServiceError(400, "bad_request")
    fn = translate_local if provider == "local" else translate_azure
    outputs = fn(target, texts)
    if len(outputs) != len(texts) or not all(isinstance(t, str) for t in outputs):
        raise ServiceError(502, "bad_response")
    kept = []
    for i, (before, after) in enumerate(zip(texts, outputs, strict=True)):
        if not after.strip() or not safe_numbers(before, after):
            outputs[i] = before
            kept.append(i)
    data = {"translations": outputs}
    if kept:
        data["preserved"] = kept
    return data


class QuotaProbe:
    """Coalesce automatic checks from multiple tabs without saving credentials or text."""

    def __init__(self):
        self.lock = threading.Lock()
        self.until = 0.0
        self.failure: tuple[int, str] | None = None

    def check(self, data):
        if (
            not isinstance(data, dict)
            or set(data) != {"manual"}
            or not isinstance(data["manual"], bool)
        ):
            raise ServiceError(400, "bad_request")
        with self.lock:
            if data["manual"] or time.monotonic() >= self.until:
                try:
                    result = translate_azure("en", ["ano"])
                    if (
                        len(result) != 1
                        or not isinstance(result[0], str)
                        or not result[0].strip()
                    ):
                        raise ServiceError(502, "azure_error")
                except ServiceError as exc:
                    self.failure = (exc.status, exc.code)
                    self.until = time.monotonic() + 86400
                else:
                    self.failure = None
                    self.until = time.monotonic() + 30
            if self.failure:
                raise ServiceError(*self.failure)
            return {"available": True}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def send_json(self, status, payload):
        encoded = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_POST(self):
        try:
            origin = self.headers.get("Origin", "")
            if (
                self.path not in ("/translate", "/quota", "/languages")
                or self.headers.get("Host")
                != f"{HOST}:{self.connection.getsockname()[1]}"
                or self.headers.get("X-Czech-Pages") != "1"
                or self.headers.get_content_type() != "application/json"
                or (origin and not origin.startswith("safari-web-extension://"))
            ):
                raise ServiceError(403, "blocked")
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 65536:
                raise ServiceError(413, "too_large")
            data = json.loads(self.rfile.read(length))
            server = cast(Server, self.server)
            if self.path == "/languages":
                result = server.catalog.get(data)
            elif self.path == "/quota":
                result = server.probe.check(data)
            else:
                result = translate(data, server.catalog)
            self.send_json(200, result)
        except ServiceError as exc:
            self.send_json(exc.status, {"error": exc.code})
        except (ValueError, RecursionError):
            self.send_json(400, {"error": "bad_request"})
        except (ConnectionError, TimeoutError):
            return
        except (OSError, RuntimeError, TypeError):
            self.send_json(500, {"error": "bridge_error"})


class Server(ThreadingHTTPServer):
    def __init__(self, address, handler):
        self.catalog = LanguageCatalog()
        self.probe = QuotaProbe()
        super().__init__(address, handler)

    def handle_error(self, request, client_address):
        pass


def make_server(port=PORT):
    return Server((HOST, port), Handler)


def configure_azure(enabled: bool) -> None:
    key_name, region_name = "AZURE_TRANSLATOR_KEY", "AZURE_TRANSLATOR_REGION"
    if not enabled:
        os.environ.pop(key_name, None)
        os.environ.pop(region_name, None)
        return
    settings = dotenv_values(ROOT / ".env", interpolate=False)
    key = (os.getenv(key_name) or settings.get(key_name) or "").strip()
    region = (os.getenv(region_name, settings.get(region_name) or "")).strip().lower()
    if not key:
        print("Use a Translator F0 resource. Leave the key blank for offline mode.")
        key = getpass.getpass("Translator key (hidden, session only): ").strip()
        if key and not region:
            region = input("Resource region (blank for global): ").strip().lower()
    if key:
        os.environ[key_name] = key
        os.environ[region_name] = region
    else:
        os.environ.pop(key_name, None)


def main():
    try:
        server = make_server()
    except OSError:
        sys.exit(
            "Cannot bind port 17831. Close any other Vltava Translate window first."
        )
    configure_azure("--azure" in sys.argv)
    print("Vltava Translate is ready. Keep this window open. Press Control-C to stop.")
    print(
        "Azure is available on request."
        if os.getenv("AZURE_TRANSLATOR_KEY")
        else "Offline only."
    )
    with server:
        try:
            server.serve_forever(poll_interval=1)
        except KeyboardInterrupt:
            pass
        finally:
            stop_worker()


if __name__ == "__main__":
    main()
