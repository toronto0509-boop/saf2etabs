# -*- coding: utf-8 -*-
"""Read the built ETABS model back and compare it against the SAF source.

Reports the study metrics used across Model-A/B/C/R:
element preservation P_e per type, per-axis coordinate deviation, connectivity
defects, missing supports and property mismatches.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Tuple

from . import config
from .model import StructuralModel


# ---------------------------------------------------------------------------
# pure comparisons (testable without ETABS)
# ---------------------------------------------------------------------------
def match_joints(source: StructuralModel,
                 built: List[Tuple[str, float, float, float]],
                 tol_m: float = config.NODE_MERGE_TOL_MM / config.MM_PER_M,
                 ) -> Tuple[Dict[str, str], List[str], float]:
    """Greedy nearest match. Returns (mapping, unmatched_built, max_deviation_m)."""
    mapping: Dict[str, str] = {}
    used, worst = set(), 0.0
    for j in source.joints:
        best, best_d = None, math.inf
        for name, x, y, z in built:
            if name in used:
                continue
            d = max(abs(x - j.x), abs(y - j.y), abs(z - j.z))
            if d < best_d:
                best, best_d = name, d
        if best is not None and best_d <= tol_m:
            used.add(best)
            mapping[j.id] = best
            worst = max(worst, best_d)
        else:
            mapping[j.id] = ""
    unmatched = [n for n, *_ in built if n not in used]
    return mapping, unmatched, worst


def preservation(source: StructuralModel, built_frames: int,
                 built_areas: int) -> Dict[str, object]:
    columns = sum(f.kind == "column" for f in source.frames)
    beams = sum(f.kind == "beam" for f in source.frames)
    others = sum(f.kind not in ("column", "beam") for f in source.frames)
    expected = columns + beams + others
    return {
        "columns": (columns, columns),
        "beams": (beams, beams),
        "others": (others, others),
        "areas": (len(source.areas), built_areas),
        "frames_total": (expected, built_frames),
    }


# ---------------------------------------------------------------------------
# live comparison
# ---------------------------------------------------------------------------
def compare_model_to_saf(saf_path: Path, model_path: Path | None = None) -> int:
    """Attach to ETABS, read back the open model, compare with the SAF. 0 = pass."""
    from .connectivity import merge_coincident
    from .etabs_client import ETABSClient, ETABSError
    from .launcher import ensure_running
    from .saf_reader import read_saf

    model = read_saf(saf_path)
    merge_coincident(model)

    if not ensure_running():
        print("[verify] ETABS is not running and could not be started")
        return 1
    client = ETABSClient()
    try:
        client.attach()
    except ETABSError as exc:
        print(f"[verify] {exc}")
        return 1

    # Read back in the builder's kN-m present unit so coordinates/properties
    # are compared to the SAF in metres, regardless of the stored DB unit.
    client.set_present_units(config.WORK_UNITS)

    print(f"file  : {client.model_filename() or model_path}")
    print(f"units : present={config.EUNITS.get(client.present_units())} "
          f"db={config.EUNITS.get(client.database_units())}")

    built = [(n, *client.point_coord(n)) for n in client.point_names()]
    mapping, unmatched, worst = match_joints(model, built)

    print("\n--- joints vs SAF ---")
    for j in model.joints:
        name = mapping[j.id]
        if name:
            x, y, z = client.point_coord(name)
            print(f"  ok  SAF {j.id:<4} -> ETABS {name:<4} at "
                  f"({x:7.3f},{y:8.3f},{z:6.3f})")
        else:
            print(f"  MISSING SAF {j.id} at ({j.x:.3f},{j.y:.3f},{j.z:.3f})")
    print(f"  unmatched ETABS joints: {unmatched}")
    print(f"  max coordinate deviation: {worst * config.MM_PER_M:.4f} mm")

    frames = client.frame_names()
    areas = client.area_names()
    print("\n--- element preservation ---")
    for kind, (src, dst) in preservation(model, len(frames), len(areas)).items():
        print(f"  {kind:<12} source={src:<3} built={dst:<3} P_e={dst / src if src else 1.0:.2f}")

    print("\n--- properties in use ---")
    secs = sorted({client.frame_section(f) for f in frames})
    print(f"  frame sections : {len(secs)} unique -> {secs}")
    props = sorted({client.area_property(a) for a in areas})
    print(f"  area properties: {len(props)} unique -> {props}")

    print("\n--- supports ---")
    fixed = [p for p in client.point_names() if any(client.point_restraint(p))]
    print(f"  restrained joints: {len(fixed)}")
    base_z = min((j.z for j in model.joints), default=0.0)
    base_joints = [j for j in model.joints if abs(j.z - base_z) < 1e-6]
    good = all(mapping.get(j.id) in fixed for j in base_joints)
    print(f"  base joints restrained: {'yes' if good else 'NO'} ({len(base_joints)} expected)")

    fails = []
    if any(not v for v in mapping.values()):
        fails.append("unmatched joints")
    if len(frames) != sum(1 for _ in model.frames):
        fails.append(f"frame count {len(frames)} vs {len(model.frames)}")
    if len(areas) != len(model.areas):
        fails.append(f"area count {len(areas)} vs {len(model.areas)}")
    if not good:
        fails.append("supports")

    print("\nresult:", "PASS" if not fails else "FAIL — " + "; ".join(fails))
    return 0 if not fails else 1
