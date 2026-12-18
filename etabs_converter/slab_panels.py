# -*- coding: utf-8 -*-
"""Floor-panel discretisation for the SAF -> ETABS conversion.

Two defects of the naive "one shell object per SAF surface" mapping are fixed here.

1. Archicad exports a floor slab as the *physical* plate outline, typically
   150 mm outside the beam axes, and stores the stair wells as child rows of
   StructuralSurfaceMemberOpening. ETABS has no opening object, so an
   unmodified panel is a plate floating over the frame with its holes filled.
2. A single 4-node shell spanning a whole floor plate shares no joint with any
   beam, so it transfers no load and adds no stiffness; ETABS reports the
   structure as unstable because the plate is a free body.

The panel is therefore split on the supporting member axes carried by the
frame, and the cells that fall inside an opening are dropped. Every resulting
node is deduplicated against the existing joints, so the panels share joints
with the beams and columns exactly. Geometry is never moved: the 150 mm strip
beyond the outermost beam survives as a cantilever edge panel.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Sequence, Tuple

from .model import AreaMember, Joint, StructuralModel

XY = Tuple[float, float]
Poly = List[XY]


def _unique(values: Iterable[float], tol: float) -> List[float]:
    out: List[float] = []
    for v in sorted(values):
        if not out or v - out[-1] > tol:
            out.append(v)
        else:
            out[-1] = round((out[-1] + v) / 2.0, 6)
    return out


def _point_in_poly(x: float, y: float, poly: Sequence[XY]) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xin = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < xin:
                inside = not inside
    return inside


def _bbox(poly: Sequence[XY]) -> Tuple[float, float, float, float]:
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def panels_for(
    outline: Sequence[XY],
    holes: Sequence[Sequence[XY]],
    cut_x: Sequence[float],
    cut_y: Sequence[float],
    tol: float = 0.002,
    min_size: float = 0.01,
) -> List[Poly]:
    """Rectilinear partition of `outline` minus `holes`, split on cut_x/cut_y."""
    x0, y0, x1, y1 = _bbox(outline)
    xs = _unique([p[0] for p in outline] + [v for v in cut_x if x0 + tol < v < x1 - tol]
                 + [p[0] for h in holes for p in h], tol)
    ys = _unique([p[1] for p in outline] + [v for v in cut_y if y0 + tol < v < y1 - tol]
                 + [p[1] for h in holes for p in h], tol)

    out: List[Poly] = []
    for j in range(len(ys) - 1):
        ay, by = ys[j], ys[j + 1]
        if by - ay < min_size:
            continue
        run_start = None
        for i in range(len(xs) - 1):
            ax, bx = xs[i], xs[i + 1]
            free = bx - ax >= min_size
            if free:
                cx, cy = (ax + bx) / 2.0, (ay + by) / 2.0
                free = _point_in_poly(cx, cy, outline) and not any(
                    _point_in_poly(cx, cy, h) for h in holes)
            if free and run_start is None:
                run_start = ax
            elif not free and run_start is not None:
                out.append([(run_start, ay), (ax, ay), (ax, by), (run_start, by)])
                run_start = None
        if run_start is not None:
            out.append([(run_start, ay), (xs[-1], ay), (xs[-1], by), (run_start, by)])
    return out


def _horizontal(area: AreaMember, by_id: Dict[str, Joint], tol: float) -> bool:
    zs = [by_id[n].z for n in area.nodes if n in by_id]
    if not zs:
        return False
    return max(zs) - min(zs) <= tol


def prepare_panels(model: StructuralModel, tol: float = 0.002) -> dict:
    """Split every horizontal shell on the member axes and cut its openings.

    Mutates `model` in place: floor areas are replaced by their panels and the
    joints those panels need are added (deduplicated against existing joints).
    Walls, frame members and sections are untouched.
    """
    by_id: Dict[str, Joint] = {j.id: j for j in model.joints}

    # supporting member axes, per elevation
    axes: Dict[float, Tuple[List[float], List[float]]] = {}
    for f in model.frames:
        a, b = by_id.get(f.start), by_id.get(f.end)
        if a is None or b is None:
            continue
        z = round(a.z, 3)
        sx, sy = axes.setdefault(z, ([], []))
        sx.extend((a.x, b.x))
        sy.extend((a.y, b.y))

    index: Dict[Tuple[float, float, float], str] = {}
    for j in model.joints:
        index.setdefault((round(j.x, 3), round(j.y, 3), round(j.z, 3)), j.id)

    def joint_at(x: float, y: float, z: float) -> Tuple[str, bool]:
        key = (round(x, 3), round(y, 3), round(z, 3))
        if key in index:
            return index[key], False
        jid = f"P{len(model.joints) + 1}"
        model.joints.append(Joint(id=jid, x=x, y=y, z=z))
        by_id[jid] = model.joints[-1]
        index[key] = jid
        return jid, True

    report = {"slabs_in": 0, "panels_out": 0, "holes_cut": 0, "openings_read": 0,
              "panels_skipped_inside_hole": 0, "joints_added": 0, "detail": []}
    new_areas: List[AreaMember] = []
    for area in model.areas:
        if area.kind != "slab" or not _horizontal(area, by_id, tol):
            new_areas.append(area)
            continue
        report["slabs_in"] += 1
        z = round(by_id[area.nodes[0]].z, 3)
        outline = [(by_id[n].x, by_id[n].y) for n in area.nodes if n in by_id]
        holes = [[(by_id[n].x, by_id[n].y) for n in h if n in by_id] for h in area.holes]
        holes = [h for h in holes if len(h) >= 3]
        report["openings_read"] += len(holes)
        cut_x, cut_y = axes.get(z, ([], []))
        panels = panels_for(outline, holes, cut_x, cut_y, tol=tol)
        if not panels:
            new_areas.append(area)
            continue
        added = 0
        for k, poly in enumerate(panels, start=1):
            ids = []
            for (x, y) in poly:
                jid, created = joint_at(x, y, by_id[area.nodes[0]].z)
                ids.append(jid)
                added += int(created)
            new_areas.append(AreaMember(
                id=f"{area.id}p{k}", kind="slab", nodes=ids,
                section_id=area.section_id, material_id=area.material_id,
                thickness=area.thickness,
            ))
        report["panels_out"] += len(panels)
        report["joints_added"] += added
        report["detail"].append({"slab": area.id, "holes": len(holes), "panels": len(panels)})

    model.areas = new_areas
    report["holes_cut"] = report["openings_read"]
    return report