"""Measure a short, in-memory sample in a fresh macOS process, with no network calls."""

import ctypes
import json
import os
import resource
import statistics
import sys
import time
from typing import Any


class Usage(ctypes.Structure):
    # Darwin sys/resource.h, rusage_info_v6, up to and including ri_energy_nj.
    _fields_ = [
        ("uuid", ctypes.c_ubyte * 16),
        ("before_energy", ctypes.c_uint64 * 40),
        ("energy_nj", ctypes.c_uint64),
        ("remaining", ctypes.c_uint64 * 15),
    ]


def energy() -> float:
    usage = Usage()
    read = ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage
    if read(os.getpid(), 6, ctypes.byref(usage)) != 0:
        return 0
    return usage.energy_nj / 1e9


def stamp():
    return (time.perf_counter(), time.process_time(), energy())


def diff(start, end):
    return [(b - a) * 1000 for a, b in zip(start, end, strict=True)]


def benchmark(
    route: str, target: str, texts: list[str], repeats: int
) -> dict[str, Any]:
    start = stamp()
    from engines import Route

    translator = Route(route, target)
    ready = stamp()
    result = translator.translate(texts)
    first = stamp()
    timings = []
    for _ in range(repeats):
        begin = stamp()
        other = translator.translate(texts)
        timings.append(diff(begin, stamp()))
        if result != other:
            raise RuntimeError("Unexpected translation variation")
    wall, cpu, mj = map(statistics.median, zip(*timings))
    idle = stamp()
    time.sleep(0.5)
    _, idle_cpu, idle_mj = diff(idle, stamp())
    return {
        "route": route,
        "target": target,
        "count": len(texts),
        "characters": sum(map(len, texts)),
        "init_ms": round(diff(start, ready)[0]),
        "first_ms": round(diff(start, first)[0]),
        "first_mj": round(diff(start, first)[2], 2),
        "warm_ms": round(wall, 2),
        "cpu_ms": round(cpu, 2),
        "warm_mj": round(mj, 2),
        "idle_cpu_ms": round(idle_cpu, 2),
        "idle_mj": round(idle_mj, 2),
        "rss_mib": round(
            resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024**2, 1
        ),
        "outputs": result,
    }


if __name__ == "__main__":
    print(
        json.dumps(
            benchmark(sys.argv[1], sys.argv[2], json.load(sys.stdin), int(sys.argv[3]))
        )
    )
