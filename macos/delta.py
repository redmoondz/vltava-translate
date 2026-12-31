"""Generate direct patches from locally archived stable Mac releases."""

import hashlib
import json
import re
import shutil
import stat
import sys
import zipfile
from pathlib import Path

PREFIX = "Vltava Translate.app/"
PATTERN = re.compile(r"Vltava-Translate-(\d+\.\d+\.\d+)-arm64\.zip")


def digest(path: Path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(archive: zipfile.ZipFile):
    files: dict[str, dict[str, str | int]] = {}
    for item in archive.infolist():
        if item.is_dir():
            continue
        name = item.filename.removeprefix(PREFIX)
        mode = item.external_attr >> 16
        if (
            not item.filename.startswith(PREFIX + "Contents/")
            or any(part in {"", ".", ".."} for part in name.split("/"))
            or not stat.S_ISREG(mode)
            or name in files
        ):
            raise ValueError(f"Unexpected package entry {name}")
        with archive.open(item) as stream:
            hasher = hashlib.sha256()
            while chunk := stream.read(1024 * 1024):
                hasher.update(chunk)
            checksum = hasher.hexdigest()
        files[name] = {"sha256": checksum, "mode": mode & 0o777}
    return files


def versions(root: Path, target: str):
    def key(version: str):
        return tuple(map(int, version.split(".")))

    found = {}
    for archive in root.glob("release-*/Vltava-Translate-*-arm64.zip"):
        match = PATTERN.fullmatch(archive.name)
        if not match:
            continue
        version = match[1]
        if archive.parent.name == f"release-{version}" and key(version) < key(target):
            found[version] = archive
    for version in sorted(found, key=key, reverse=True)[:3]:
        archive = found[version]
        sums = (archive.parent / "SHA256SUMS").read_text().splitlines()
        if f"{digest(archive)}  {archive.name}" not in sums:
            raise ValueError(f"Checksum mismatch for {archive.name}")
        yield version, archive


def build(target: Path, root: Path):
    match = PATTERN.fullmatch(target.name)
    if not match:
        raise ValueError("Expected a stable Mac archive")
    version = match[1]
    manifest = target.with_name("manifest.json")
    outputs = [target, manifest]
    with zipfile.ZipFile(target) as package:
        files = inventory(package)

        def encode(source: str | None):
            return json.dumps(
                {"format": 1, "source": source, "target": version, "files": files},
                sort_keys=True,
                separators=(",", ":"),
            ).encode()

        manifest.write_bytes(encode(None))
        for source, archive in versions(root, version):
            with zipfile.ZipFile(archive) as previous:
                old = inventory(previous)
            patch = target.with_name(f"Vltava-Delta-{source}-{version}.zip")
            with zipfile.ZipFile(patch, "w", compression=zipfile.ZIP_DEFLATED) as out:
                out.writestr("manifest.json", encode(source))
                seen = set()
                for name, entry in files.items():
                    checksum = str(entry["sha256"])
                    if old.get(name, {}).get("sha256") == checksum or checksum in seen:
                        continue
                    seen.add(checksum)
                    with (
                        package.open(PREFIX + name) as src,
                        out.open(checksum, "w") as dst,
                    ):
                        shutil.copyfileobj(src, dst)
            outputs.append(patch)
    sums = "".join(f"{digest(path)}  {path.name}\n" for path in outputs)
    target.with_name("SHA256SUMS").write_text(sums)
    print(sums, end="")


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
