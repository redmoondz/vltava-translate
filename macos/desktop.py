"""Noninteractive entry point for the macOS app and its script installer."""

import os
import sys
import threading
from pathlib import Path

from dotenv import dotenv_values

import bridge


def configure(path: Path | None, *, secret: str | None = None) -> str:
    bridge.configure_azure(False)
    if secret is not None:
        return set_credentials(secret, "")
    if path is None:
        return "LOCAL"
    try:
        if not path.is_file() or path.stat().st_size > 65536:
            return "NO_KEY"
        settings = dotenv_values(path, interpolate=False)
    except (OSError, ValueError):
        return "NO_KEY"
    key = (settings.get("AZURE_TRANSLATOR_KEY") or "").strip()
    region = (settings.get("AZURE_TRANSLATOR_REGION") or "").strip().lower()
    return set_credentials(key, region)


def set_credentials(key: str, region: str) -> str:
    if (
        not key
        or not key.isascii()
        or not key.isprintable()
        or not region.isascii()
        or not region.isprintable()
    ):
        return "NO_KEY"
    os.environ["AZURE_TRANSLATOR_KEY"] = key
    os.environ["AZURE_TRANSLATOR_REGION"] = region
    return "AZURE"


def install(source: Path, folder: Path) -> None:
    if folder.is_symlink() or folder.resolve() != folder.absolute():
        raise OSError("Choose a real folder")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / source.name
    data = source.read_bytes()
    try:
        with target.open("xb") as f:
            f.write(data)
    except FileExistsError:
        if (
            target.is_symlink()
            or not target.is_file()
            or target.stat().st_size != len(data)
            or target.read_bytes() != data
        ):
            raise


def serve(path: Path | None, port: int = bridge.PORT, *, read_key: bool = False):
    try:
        server = bridge.make_server(port)
    except OSError:
        print("BUSY", flush=True)
        raise SystemExit(2) from None
    with server:
        if read_key:
            line = sys.stdin.buffer.readline(1026)
            value = (
                line[:-1].decode("utf-8", errors="replace")
                if line.endswith(b"\n")
                else ""
            )
            mode = configure(None, secret=value)
            del line, value
        else:
            mode = configure(path)
        # EOF also stops the server if the menu app exits unexpectedly.
        thread = threading.Thread(target=server.serve_forever, args=(0.1,), daemon=True)
        thread.start()
        print(mode, flush=True)
        try:
            sys.stdin.buffer.read(1)
        finally:
            server.shutdown()
            bridge.stop_worker()


def main(args: list[str]):
    if len(args) == 2 and args[0] == "--install":
        try:
            install(Path(__file__).with_name("VltavaTranslate.user.js"), Path(args[1]))
        except FileExistsError:
            raise SystemExit(3) from None
        except OSError:
            raise SystemExit(4) from None
    elif len(args) == 2 and args[0] == "--config":
        serve(Path(args[1]))
    elif args == ["--key-stdin"]:
        serve(None, read_key=True)
    elif not args:
        serve(None)
    else:
        raise SystemExit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
