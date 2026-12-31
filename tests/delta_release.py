"""Run explicitly with VLTAVA_ZIP pointing to the release build."""

import os
import subprocess
from pathlib import Path

import pytest
from test_delta import APP, digest, run_delta


@pytest.mark.parametrize("version", ["1.4.1", "1.4.2", "1.5.0"])
def test_real_delta(tmp_path: Path, version: str):
    target = Path(os.environ["VLTAVA_ZIP"]).resolve()
    patch = target.with_name(f"Vltava-Delta-{version}-1.6.0.zip")
    source = Path(f"work/release-{version}/Vltava-Translate-{version}-arm64.zip")
    subprocess.run(["ditto", "-x", "-k", source, tmp_path], check=True)
    subprocess.run(["ditto", "-x", "-k", target, tmp_path / "full"], check=True)
    run_delta(tmp_path, tmp_path / APP, target, patch, version)

    def inventory(root: Path):
        return {
            p.relative_to(root): (digest(p), p.stat().st_mode)
            for p in root.rglob("*")
            if p.is_file()
        }

    assert inventory(tmp_path / "result.app") == inventory(tmp_path / "full" / APP)
