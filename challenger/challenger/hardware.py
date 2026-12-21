"""Machine fingerprint for match records, and the oversubscription guard."""

from __future__ import annotations

import os
import platform


def fingerprint() -> dict:
    model = None
    try:
        for line in open("/proc/cpuinfo"):
            if line.startswith("model name"):
                model = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    mem = None
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemTotal"):
                mem = int(line.split()[1]) // 1024
                break
    except OSError:
        pass
    return {"cpu": model, "logical_cpus": os.cpu_count(), "mem_mb": mem, "platform": platform.platform(),
            "loadavg": list(os.getloadavg()) if hasattr(os, "getloadavg") else None}


def check_threads(concurrency: int, threads_per_game: int, cpus: int | None = None, reserve: int = 0) -> None:
    """Each game runs two engines, but only one thinks at a time (no pondering), so a
    game needs `threads_per_game` cores. Refuse to oversubscribe: time-based matches
    on an oversubscribed machine measure the scheduler, not the engines."""
    cpus = (cpus or os.cpu_count() or 1) - reserve
    if concurrency * threads_per_game > cpus:
        raise RuntimeError(f"concurrency {concurrency} x {threads_per_game} threads > {cpus} usable CPUs")
