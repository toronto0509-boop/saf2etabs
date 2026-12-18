# -*- coding: utf-8 -*-
"""Shared pipeline: SAF in, ETABS model out. Used by both the CLI and the GUI.

Kept free of any tkinter/console assumption so the same code path serves the
`build` command, the app window and the tests.
"""
from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from . import config
from .connectivity import ConnectivityReport
from .etabs_client import ETABSClient, ETABSError
from .model import StructuralModel
from .saf_reader import read_saf
from .section_mapper import normalize_sections

Log = Callable[[str], None]


def _print(msg: str) -> None:
    print(msg)


# ---------------------------------------------------------------------------
# load + normalize
# ---------------------------------------------------------------------------
def load_saf(path: Path) -> tuple[StructuralModel, ConnectivityReport]:
    from .connectivity import merge_coincident

    model = read_saf(path)
    report = merge_coincident(model)
    sections, mapping = normalize_sections(model.sections)
    model.sections = sections
    for f in model.frames:
        f.section_id = mapping.get(f.section_id, f.section_id)
    for a in model.areas:
        a.section_id = mapping.get(a.section_id, a.section_id)
    return model, report


def check_model(model: StructuralModel, report: ConnectivityReport) -> List[str]:
    """Human-readable warnings about what the source SAF does not provide."""
    warnings: List[str] = []
    if not model.joints:
        warnings.append("No joints found in the SAF.")
    if not model.frames:
        warnings.append("No frame members (columns/beams) found.")
    if not model.areas:
        warnings.append("No area members (walls/slabs) found.")
    if not model.materials:
        warnings.append("No material found; defaults will be incomplete.")
    if not any(j.restraint for j in model.joints):
        warnings.append("No supports/restraints in the SAF. They must be assigned "
                         "in ETABS after conversion (SAF commonly exports none).")
    if report.merges:
        warnings.append(f"{len(report.merges)} coincident joint(s) merged "
                        f"({config.NODE_MERGE_TOL_MM:.1f} mm tolerance).")
    if report.disconnected_ends:
        warnings.append(f"{len(report.disconnected_ends)} single-use joints "
                        "(check slab edges and column bases).")
    if report.residual_gaps:
        warnings.append(f"{len(report.residual_gaps)} residual gap(s) above "
                        f"{config.REPORT_GAP_THRESHOLD_MM:.1f} mm.")
    return warnings


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------
@dataclass
class BuildSummary:
    joints: int = 0
    frames: int = 0
    areas: int = 0
    restrained: int = 0
    stories: List[tuple[str, float]] = field(default_factory=list)
    preserved: dict = field(default_factory=dict)
    reload_ok: bool = False
    reload_detail: str = ""
    pruned: dict = field(default_factory=dict)
    segmentation: dict = field(default_factory=dict)
    panels: dict = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)


def connect(launch: bool = True) -> ETABSClient:
    from .launcher import ensure_running
    if not ensure_running(launch=launch):
        raise ETABSError("ETABS is not running and could not be started.")
    client = ETABSClient()
    client.attach()
    return client


def build_model(
    client: ETABSClient,
    model: StructuralModel,
    out: Path,
    *,
    log: Log = _print,
    shell: Optional[Path] = None,
    reload_test: bool = True,
    reload_timeout: float = 180.0,
    split_members: bool = False,
    split_tol_mm: float = 5.0,
    mesh_slabs: bool = True,
) -> BuildSummary:
    from .launcher import reload_probe
    from .model_builder import ModelBuilder

    summary = BuildSummary()

    if shell is None:
        shell = config.DEFAULT_SHELL
    if not shell.exists():
        raise FileNotFoundError(f"Shell model not found: {shell}")
    if shell.resolve() == out.resolve():
        raise ETABSError("The base model and the output file must not be the same file.")

    log(f"Opening shell: {shell.name}")
    client.open_file(str(shell))
    log(f"Units: present={config.EUNITS.get(client.present_units(), '?')}, "
        f"database={config.EUNITS.get(client.database_units(), '?')}")
    client.wipe_model()
    client.reset_props()
    # The OAPI transfers object data in present units; switch the transfer
    # unit to the builder's kN-m system so metre coordinates/properties land
    # correctly regardless of the shell's stored database unit.
    client.set_present_units(config.WORK_UNITS)
    log(f"API transfer unit set to {config.EUNITS.get(config.WORK_UNITS, 'kN-m')}")

    if mesh_slabs:
        from .slab_panels import prepare_panels
        summary.panels = prepare_panels(model)
        p = summary.panels
        log(f"  floor panels: {p['slabs_in']} slab(s) -> {p['panels_out']} panel(s), "
            f"{p['openings_read']} opening(s) cut, {p['joints_added']} joint(s) added")
        for d in p["detail"]:
            log(f"    {d['slab']}: {d['panels']} panels, {d['holes']} opening(s)")

    if split_members:
        from .splitter import split_frames_on_joints
        summary.segmentation = split_frames_on_joints(
            model, tol_m=split_tol_mm / 1000.0)
        seg = summary.segmentation
        log(f"  segmentation rule: {seg['frames_in']} -> {seg['frames_out']} "
            f"frames ({seg['members_split']} members split at interior joints, "
            f"tol {split_tol_mm:.1f} mm)")

    builder = ModelBuilder(client, model)
    for line in builder.build():
        log("  " + line)

    keep_mats = {builder.material_names[m.id] for m in model.materials}
    keep_frames = {s.id for s in model.sections if s.shape == "rectangle"}
    keep_areas = {s.id for s in model.sections if s.shape in ("wall", "slab")}
    summary.pruned = client.prune_props(keep_mats, keep_frames, keep_areas)
    for kind, (deleted, remaining) in summary.pruned.items():
        log(f"  {kind}: deleted={deleted}, remaining={remaining}")

    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    log(f"Saving: {out}")
    client.save(str(out))

    summary.joints = len(client.point_names())
    summary.frames = len(client.frame_names())
    summary.areas = len(client.area_names())
    summary.restrained = sum(
        1 for p in client.point_names() if any(client.point_restraint(p)))
    summary.stories = client.stories()
    log(f"  joints={summary.joints} frames={summary.frames} "
        f"areas={summary.areas} restrained={summary.restrained}")

    if reload_test:
        log("Reload test: reopening the saved file in a fresh ETABS process…")
        ok, detail = reload_probe(out, timeout=reload_timeout)
        summary.reload_ok = ok
        summary.reload_detail = detail
        log(f"  {'OK' if ok else 'FAILED'}: {detail}")
        if not ok:
            raise ETABSError("The saved file could not be reopened.")

    summary.warnings = client.warnings
    return summary
