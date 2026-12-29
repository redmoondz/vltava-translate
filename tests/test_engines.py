import json
import subprocess
import sys

import pytest

from engines import Route, split_text
from measure import benchmark


def test_segments():
    original = "Before. " + "part " * 300 + "end."
    pieces = split_text(original)
    assert " ".join(pieces) == original
    assert max(map(len, pieces)) <= 400
    assert "".join(split_text("x" * 1000)) == "x" * 1000


@pytest.mark.parametrize("route", ["opus", "argos"])
@pytest.mark.parametrize("target", ["en", "ru"])
def test_real_models(route, target):
    translator = Route(route, target)
    inputs = ["Dobr\u00fd den.", "D\u011bkuji.", "Cena je 100 korun."]
    results = translator.translate(inputs)
    assert len(results) == 3
    assert "100" in results[2]
    options = (
        ["thank"]
        if target == "en"
        else [
            "\u0441\u043f\u0430\u0441\u0438\u0431",
            "\u0431\u043b\u0430\u0433\u043e\u0434\u0430\u0440",
        ]
    )
    assert any(o in results[1].lower() for o in options)


def test_benchmark():
    result = benchmark("opus", "en", ["Dobr\u00fd den."], 2)
    assert result["count"] == 1
    assert result["warm_ms"] > 0 and result["rss_mib"] > 0
    assert len(result["outputs"]) == 1
    assert result["cpu_ms"] > 0


def test_idle_worker_exits():
    p = subprocess.Popen(
        [sys.executable, "engines.py", "en", "0.3"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert p.stdin and p.stdout
    p.stdin.write(json.dumps(["Dobr\u00fd den."]) + "\n")
    p.stdin.flush()
    assert json.loads(p.stdout.readline())[0]
    assert p.wait(timeout=10) == 0
