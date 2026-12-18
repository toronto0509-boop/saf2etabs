# -*- coding: utf-8 -*-
"""Reload probe: open one .EDB in a fresh ETABS and report the inventory.

Runs either as a standalone child process (source/dev mode) or in a daemon
thread inside the frozen onefile app. The out-of-process path exists because
comtypes' OpenFile can block indefinitely in the calling process; the thread
path is joined with a timeout so a hang can still be killed.

Exit codes / result codes: 0 loaded, 1 could not attach, 2 open raised,
3 open returned error.
"""
from __future__ import annotations

import sys
from pathlib import Path

from .etabs_client import ETABSClient, ETABSError
from .launcher import ensure_running


def probe(edb: Path) -> tuple[int, str]:
    """Open *edb* in a fresh ETABS; return (code, report text)."""
    if not ensure_running(wait=60):
        return 1, "FAIL: could not start ETABS"

    client = ETABSClient(log=lambda *_a: None)
    try:
        client.attach(retries=20, delay=1.5)
    except ETABSError as exc:
        return 1, f"FAIL: {exc}"

    try:
        ret = client.sap.File.OpenFile(str(edb))
    except Exception as exc:  # noqa: BLE001
        return 2, f"FAIL: OpenFile raised: {str(exc).splitlines()[0][:180]}"
    if ret != 0:
        return 3, f"FAIL: OpenFile returned {ret}"

    text = (f"OK joints={len(client.point_names())} "
            f"frames={len(client.frame_names())} "
            f"areas={len(client.area_names())} "
            f"stories={len(client.stories())} "
            f"file={client.model_filename()}")
    return 0, text


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("usage: python -m etabs_converter.reload_probe <model.edb>")
        return 64
    code, text = probe(Path(argv[0]).resolve())
    print(text)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
