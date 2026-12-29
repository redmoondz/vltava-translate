"""Loopback-only bridge for Safari. No page or credential logging."""

import getpass
import json
import os
import re
import select
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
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
                    [sys.executable, str(ROOT / "engines.py"), target, "20"],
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
        if exc.code == 429 or (exc.code == 403 and b"403001" in exc.read(1024)):
            raise ServiceError(429, "azure_limit") from None
        if exc.code in (401, 403):
            raise ServiceError(403, "azure_auth") from None
        raise ServiceError(502, "azure_error") from None
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        raise ServiceError(502, "azure_error") from None


def translate(payload):
    if not isinstance(payload, dict):
        raise ServiceError(400, "bad_request")
    target = payload.get("target")
    provider = payload.get("provider")
    texts = payload.get("texts")
    if (
        provider not in ("azure", "local")
        or target not in ("en", "ru")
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
                self.path != "/translate"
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
            result = translate(json.loads(self.rfile.read(length)))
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
