# -*- coding: utf-8 -*-
"""ETABS process control: launch, and post-save reload verification.

The reload probe exists because of a defect found the hard way: a model built
on a fresh API-created model saves to an .EDB that reads back perfectly
through the API but **cannot be reopened** — ETABS shows a blank window and
then stops responding. Only an out-of-process reload catches that, because
comtypes' OpenFile call blocks indefinitely inside the calling process.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from . import config


def etabs_processes() -> list[str]:
    """PIDs of running ETABS processes (Windows only)."""
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq ETABS.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=20,
        ).stdout
    except Exception:  # noqa: BLE001
        return []
    return [ln.split(",")[0].strip('"') for ln in out.splitlines()
            if ln.lower().startswith('"etabs.exe"')]


def ensure_running(wait: float = 45.0, launch: bool = True) -> bool:
    """Make sure an ETABS instance exists; returns True if one is available."""
    if etabs_processes():
        return True
    if not launch:
        return False
    subprocess.Popen([str(config.find_etabs_exe())])
    deadline = time.time() + wait
    while time.time() < deadline:
        if etabs_processes():
            time.sleep(4)  # let the API server register in the ROT
            return True
        time.sleep(1)
    return False


def kill_all() -> None:
    for pid in etabs_processes():
        subprocess.run(["taskkill", "/PID", pid, "/F"],
                       capture_output=True, text=True)


def reload_probe(edb: Path, timeout: float = 90.0) -> tuple[bool, str]:
    """Open *edb* in a fresh ETABS; True if it loads within *timeout*.

    The probe runs out of process in source/dev mode. In a PyInstaller
    onefile bundle ``sys.executable`` is the GUI exe itself, so a child
    process would relaunch the converter window instead of the probe; there
    the probe runs in a daemon thread with a hard join timeout.
    """
    kill_all()
    time.sleep(3)

    if getattr(sys, "frozen", False):
        return _probe_in_thread(edb, timeout)

    try:
        proc = subprocess.run(
            [sys.executable, "-m", "etabs_converter.reload_probe", str(edb)],
            capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        kill_all()
        return False, f"reload hung for more than {timeout:.0f} s (file is unloadable)"
    if proc.returncode != 0:
        return False, (proc.stdout.strip() or proc.stderr.strip())[-400:]
    return True, proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "ok"


def _probe_in_thread(edb: Path, timeout: float) -> tuple[bool, str]:
    import threading

    comtypes = None  # imported lazily to keep source-mode import light
    try:
        import comtypes  # type: ignore
    except ImportError:
        comtypes = None

    result: dict[str, tuple[int, str]] = {}

    def worker() -> None:
        if comtypes is not None:
            comtypes.CoInitialize()
        try:
            from .reload_probe import probe
            result["out"] = probe(edb.resolve())
        except Exception as exc:  # noqa: BLE001
            result["out"] = (2, str(exc).splitlines()[0][:180])
        finally:
            if comtypes is not None:
                comtypes.CoUninitialize()

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        kill_all()
        return False, f"reload hung for more than {timeout:.0f} s (file is unloadable)"
    code, text = result.get("out", (2, "probe produced no result"))
    return code == 0, text
