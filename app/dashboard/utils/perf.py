"""
Timing logs for finding slow pages. Debug only: does nothing unless MARKETPILOT_TIMING=1.

    $env:MARKETPILOT_TIMING = "1"; python -m streamlit run app.py

Each run then prints one line in the terminal, for example:
    [timing] /dashboard 0.41s | page 0.30s | session.restore 0.00s | team_db.status 0.00s (x3) ...

It wraps a few functions from the outside (session restore, project load, database reads, the agents'
health checks), so those files are not changed. It only measures; it never changes what they return.
"""

from __future__ import annotations

import functools
import os
import sys
import threading
import time
from contextlib import contextmanager

ON = os.environ.get("MARKETPILOT_TIMING") == "1"
_local = threading.local()  # Streamlit runs each visitor's script in its own thread
_installed = False

# (module, function) pairs to measure
_TARGETS = [
    ("utils.session", "restore"),
    ("utils.state", "init_state"),
    ("data.data_loader", "load_project"),
    ("team_db", "status"),
    ("team_db", "_rows"),
    ("cs_data", "_read"),
    ("agents_bridge", "team_server_reachable"),
    ("agents_bridge", "main_agent_reachable"),
    ("agents_bridge", "agent_status"),
]


def _add(label: str, seconds: float) -> None:
    run = getattr(_local, "run", None)
    if run is not None:
        total, count = run.get(label, (0.0, 0))
        run[label] = (total + seconds, count + 1)


def _wrap(fn, label):
    if getattr(fn, "_mp_timed", False):
        return fn

    @functools.wraps(fn)
    def timed(*args, **kwargs):
        if getattr(_local, "depth", {}).get(label):  # nested call of the same function: count once
            return fn(*args, **kwargs)
        _local.depth = getattr(_local, "depth", {})
        _local.depth[label] = True
        start = time.perf_counter()
        try:
            return fn(*args, **kwargs)
        finally:
            _local.depth[label] = False
            _add(label, time.perf_counter() - start)

    timed._mp_timed = True
    return timed


def install() -> None:
    """Wrap the functions above (once per server)."""
    global _installed
    if not ON or _installed:
        return
    import importlib
    for mod_name, fn_name in _TARGETS:
        try:
            mod = importlib.import_module(mod_name)
            setattr(mod, fn_name, _wrap(getattr(mod, fn_name), f"{mod_name.split('.')[-1]}.{fn_name}"))
        except (ImportError, AttributeError):
            pass
    _installed = True


def begin() -> None:
    if ON:
        _local.run, _local.start = {}, time.perf_counter()


@contextmanager
def step(label: str):
    """Time a block, e.g. `with perf.step("page"): nav.run()`."""
    if not ON:
        yield
        return
    start = time.perf_counter()
    try:
        yield
    finally:
        _add(label, time.perf_counter() - start)


def end(page: str) -> None:
    run = getattr(_local, "run", None)
    if not ON or run is None:
        return
    total = time.perf_counter() - _local.start
    parts = sorted(run.items(), key=lambda kv: -kv[1][0])
    detail = " | ".join(f"{k} {v[0]:.2f}s" + (f" (x{v[1]})" if v[1] > 1 else "") for k, v in parts)
    print(f"[timing] {page} {total:.2f}s | {detail}", file=sys.stderr, flush=True)
    _local.run = None
