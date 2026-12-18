# -*- coding: utf-8 -*-
"""CLI entry point (console script: ``saf2etabs``).

  saf2etabs doctor                     environment check, no ETABS writes
  saf2etabs inspect                    inventory of the running ETABS model
  saf2etabs dry-run model.xlsx         parse SAF, print the build plan
  saf2etabs build model.xlsx -o out.EDB   build the model and save the .EDB
  saf2etabs verify model.xlsx          read back and compare against the SAF
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import config
from .etabs_client import ETABSError
from . import pipeline


# ---------------------------------------------------------------------------
def cmd_doctor(_args) -> int:
    import importlib.util
    import platform

    ok = True
    print("saf2etabs — environment check")
    print(f"  python        : {platform.python_version()} ({platform.machine()})")
    if platform.system() != "Windows":
        print("  ! Windows is required (ETABS COM API)")
        ok = False

    for dep in ("comtypes", "openpyxl"):
        present = importlib.util.find_spec(dep) is not None
        print(f"  {dep:<13}: {'ok' if present else 'MISSING'}")
        ok &= present

    try:
        exe = config.find_etabs_exe()
        print(f"  ETABS exe     : {exe}")
    except FileNotFoundError as exc:
        print(f"  ETABS exe     : MISSING — {exc}")
        return 1

    try:
        print(f"  API type lib  : {config.etabs_tlb(exe)}")
    except FileNotFoundError as exc:
        print(f"  API type lib  : MISSING — {exc}")
        ok = False

    shell = config.DEFAULT_SHELL
    if shell.exists():
        print(f"  shell EDB     : {shell.name} ({shell.stat().st_size} bytes)")
    else:
        print(f"  shell EDB     : MISSING — {shell}")
        ok = False

    from .launcher import etabs_processes
    procs = etabs_processes()
    print(f"  ETABS running : {'yes, pid ' + procs[0] if procs else 'no (build will launch it)'}")

    print("result:", "ready" if ok else "problems found")
    return 0 if ok else 1


# ---------------------------------------------------------------------------
def cmd_inspect(args) -> int:
    client = pipeline.connect(launch=not getattr(args, "no_launch", False))
    print("model file :", client.model_filename())
    print("units      :", config.EUNITS.get(client.present_units(), client.present_units()),
          "| db:", config.EUNITS.get(client.database_units(), client.database_units()))
    print("joints     :", len(client.point_names()))
    print("frames     :", len(client.frame_names()))
    print("areas      :", len(client.area_names()))
    print("stories    :", client.stories())
    return 0


# ---------------------------------------------------------------------------
def cmd_dry_run(args) -> int:
    from .model_builder import ModelBuilder

    saf_path = Path(args.saf)
    if not saf_path.exists():
        print(f"[dry-run] SAF workbook not found: {saf_path}")
        return 2

    model, report = pipeline.load_saf(saf_path)
    print(f"[dry-run] joints={len(model.joints)} frames={len(model.frames)} "
          f"areas={len(model.areas)} sections={len(model.sections)}")
    for w in pipeline.check_model(model, report):
        print(f"[dry-run] note: {w}")

    class _NoopClient:
        def __init__(self):
            self.warnings = []

        def _warn(self, msg):
            self.warnings.append(msg)

        def add_material(self, name, *_a):
            return name

        set_isotropic = add_rect_section = add_slab_section = add_wall_section = \
            lambda *a, **k: None

        def add_joint(self, *_a):
            return "?"

        add_frame = add_area = add_joint

        def set_restraint(self, *_a):
            return None

        def story_names(self):
            return ["Story1", "Story2"]

        def stories(self):
            return [("Story1", 3.0), ("Story2", 6.0)]

        def set_story_height(self, *_a):
            return None

        def set_stories(self, *_a, **_k):
            return None

        def existing_grid_sys(self):
            return "G1"

        def write_grid_lines(self, *_a, **_k):
            return 0

        def set_present_units(self, *_a, **_k):
            return None

    builder = ModelBuilder(_NoopClient(), model)
    for line in builder.build():
        print("  -", line)
    return 0


# ---------------------------------------------------------------------------
def cmd_build(args) -> int:
    saf_path = Path(args.saf)
    out = Path(args.out)
    shell = Path(args.shell) if args.shell else config.DEFAULT_SHELL

    if not saf_path.exists():
        print(f"[build] SAF workbook not found: {saf_path}")
        return 2
    if not shell.exists():
        print(f"[build] shell model not found: {shell}")
        print("        pass --shell <an existing .EDB>, or rebuild the package")
        return 2
    if out.exists() and not args.force:
        print(f"[build] output exists: {out}  (use --force to overwrite)")
        return 3

    model, report = pipeline.load_saf(saf_path)
    print(f"[build] SAF: joints={len(model.joints)} frames={len(model.frames)} "
          f"areas={len(model.areas)} sections={len(model.sections)}")
    for w in pipeline.check_model(model, report):
        print(f"[build] note: {w}")

    client = pipeline.connect(launch=not getattr(args, "no_launch", False))
    summary = pipeline.build_model(
        client, model, out,
        shell=shell,
        reload_test=args.reload_test,
        reload_timeout=args.reload_timeout,
    )
    if not summary.reload_ok and args.reload_test:
        return 5
    print(f"[build] done -> {out}")
    return 0


# ---------------------------------------------------------------------------
def cmd_verify(args) -> int:
    from .validator import compare_model_to_saf

    model = Path(args.model) if args.model else None
    return compare_model_to_saf(Path(args.saf), model)


# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="saf2etabs",
                                     description="Archicad SAF (.xlsx) -> ETABS 22 converter")
    sub = parser.add_subparsers(dest="command", required=True)

    d = sub.add_parser("doctor", help="check the environment")
    d.add_argument("--no-launch", action="store_true")

    sub.add_parser("inspect", help="inventory of the running ETABS model")

    dry = sub.add_parser("dry-run", help="normalize SAF and print the build plan")
    dry.add_argument("saf")

    b = sub.add_parser("build", help="build the model in ETABS and save the .EDB")
    b.add_argument("saf")
    b.add_argument("-o", "--out", required=True, help="output .EDB path")
    b.add_argument("--shell", help=f"base EDB (default: bundled {config.DEFAULT_SHELL.name})")
    b.add_argument("--force", action="store_true", help="overwrite the output file")
    b.add_argument("--reload-test", action="store_true",
                   help="kill ETABS and reopen the result to prove it loads")
    b.add_argument("--reload-timeout", type=float, default=120.0)
    b.add_argument("--no-launch", action="store_true", help="do not start ETABS")

    v = sub.add_parser("verify", help="compare an ETABS model against the SAF")
    v.add_argument("saf")
    v.add_argument("-m", "--model", help="model path for reporting (default: current)")

    args = parser.parse_args(argv)
    handlers = {
        "doctor": cmd_doctor,
        "inspect": cmd_inspect,
        "dry-run": cmd_dry_run,
        "build": cmd_build,
        "verify": cmd_verify,
    }
    try:
        return handlers[args.command](args)
    except ETABSError as exc:
        print(f"[error] {exc}")
        return 1
    except FileNotFoundError as exc:
        print(f"[error] {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
