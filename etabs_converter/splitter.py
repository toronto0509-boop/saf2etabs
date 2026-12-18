# -*- coding: utf-8 -*-
"""Member segmentation rule for SAF imports.

Archicad's SAF exporter emits one continuous StructuralCurveMember per beam
line even when the line passes over interior column nodes: the node table
carries those points, but the member connectivity ignores them.  ETABS then
creates a beam that spans several bays without a node at the intermediate
columns, so those columns are not nodally tied to the framing.

This module splits every frame member at any joint that lies on its axis
(collinear within tolerance, strictly between the ends), which reproduces the
member topology an engineer would author by hand.  It is purely geometric and
deterministic: no end coordinates change, only connectivity.
"""
from __future__ import annotations

import math
from typing import List, Tuple

from .model import FrameMember, Joint, StructuralModel


def split_frames_on_joints(model: StructuralModel,
                           tol_m: float = 0.005,
                           t_min: float = 0.02,
                           t_max: float = 0.98) -> dict:
    """Split frames at interior joints lying on their axis.

    tol_m   perpendicular tolerance: a joint counts as lying on the member
            if its distance to the member axis is <= tol_m.
    t_min/t_max  parameter window, so joints sitting effectively on an end
            point never create a degenerate zero-length segment.
    """
    by_id = {j.id: j for j in model.joints}
    new_frames: List[FrameMember] = []
    splits_per_frame: List[Tuple[str, int, List[str]]] = []
    degenerate_skipped = 0

    for f in model.frames:
        a, b = by_id[f.start], by_id[f.end]
        dx, dy, dz = b.x - a.x, b.y - a.y, b.z - a.z
        L2 = dx * dx + dy * dy + dz * dz
        if L2 <= 0.0:
            new_frames.append(f)
            continue

        hits = []
        for j in model.joints:
            if j.id in (f.start, f.end):
                continue
            px, py, pz = j.x - a.x, j.y - a.y, j.z - a.z
            t = (px * dx + py * dy + pz * dz) / L2
            if t <= t_min or t >= t_max:
                continue
            # perpendicular distance from the joint to the member axis
            ex, ey, ez = px - t * dx, py - t * dy, pz - t * dz
            perp = math.sqrt(ex * ex + ey * ey + ez * ez)
            if perp <= tol_m:
                hits.append((t, j.id))

        if not hits:
            new_frames.append(f)
            continue

        hits.sort()
        chain = [f.start] + [jid for _t, jid in hits] + [f.end]
        kept = [chain[0]]
        for nxt in chain[1:]:
            if by_id[kept[-1]].id == nxt:
                degenerate_skipped += 1
                continue
            kept.append(nxt)
        if len(kept) < 2:
            new_frames.append(f)
            continue

        made = 0
        for k, (s, e) in enumerate(zip(kept[:-1], kept[1:])):
            new_frames.append(FrameMember(
                id=f"{f.id}_s{k}",
                kind=f.kind,
                start=s,
                end=e,
                section_id=f.section_id,
                material_id=f.material_id,
                release=f.release,
                ecc_y=f.ecc_y,
                ecc_z=f.ecc_z,
            ))
            made += 1
        splits_per_frame.append((f.id, made, [jid for _t, jid in hits]))

    n_in = len(model.frames)
    model.frames = new_frames
    model.notes.append(
        f"segmentation rule: {len(splits_per_frame)} of {n_in} members split at "
        f"interior joints (tol {tol_m*1000:.1f} mm), {n_in} -> {len(new_frames)} frames")

    by_kind_in = {}
    for f in new_frames:
        by_kind_in[f.kind] = by_kind_in.get(f.kind, 0) + 1

    return {
        "frames_in": n_in,
        "frames_out": len(new_frames),
        "members_split": len(splits_per_frame),
        "added_frames": len(new_frames) - n_in,
        "degenerate_skipped": degenerate_skipped,
        "frames_by_kind": by_kind_in,
        "detail": splits_per_frame[:20],
    }
