# -*- coding: utf-8 -*-
"""Build an ETABS model from the normalized StructuralModel.

Order mirrors the OAPI group model:
  materials -> frame sections -> area sections -> joints -> frames -> areas -> restraints
"""
from __future__ import annotations
from typing import Dict, List

from .model import StructuralModel
from .etabs_client import ETABSClient, ETABSError, _column_label
from . import config

# ETABS eMatType: 1 steel, 2 concrete, 3 no-design, 6 rebar
MAT_TYPE_CONCRETE = 2
MAT_TYPE_NO_DESIGN = 3

# Base fixity carried over from Model-B (SAF carries no restraint data).
BASE_RESTRAINT = (True, True, True, False, False, False)


def _is_gb_grade(label: str) -> bool:
    """GB concrete grades are C15..C80 with no slash, e.g. 'C30'."""
    return (
        len(label) >= 2
        and label[0].upper() == "C"
        and label[1:].isdigit()
        and "/" not in label
    )


def safe_name(label: str) -> str:
    """ETABS object names cannot contain '/' or other shell-ish characters."""
    out = str(label).strip()
    for ch in '/\\:*?"<>|':
        out = out.replace(ch, "-")
    return out or "MAT"


class ModelBuilder:
    def __init__(self, client: ETABSClient, model: StructuralModel):
        self.client = client
        self.model = model
        self.material_names: Dict[str, str] = {}
        self.joint_names: Dict[str, str] = {}     # SAF node -> ETABS joint
        self.frame_names: Dict[str, str] = {}
        self.area_names: Dict[str, str] = {}
        self.log: List[str] = []

    # ------------------------------------------------------------------
    def build(self) -> List[str]:
        self._materials()
        self._sections()
        self._stories()
        self._joints()
        self._grid()
        self._frames()
        self._areas()
        self._restraints()
        return self.log

    # ------------------------------------------------------------------
    def _materials(self) -> None:
        for mat in self.model.materials:
            E = (mat.E or 0.0) * 1.0e6  # GPa -> kN/m² (1 GPa = 1e6 kN/m²)
            raw_grade = (mat.grade or "").strip()
            gb_grade = raw_grade if _is_gb_grade(raw_grade) else ""
            name_in = safe_name(mat.id)
            if gb_grade:
                name = self.client.add_material(
                    name_in, MAT_TYPE_CONCRETE, "China", "GB", gb_grade)
            else:
                # SAF carries a non-GB grade label: create a no-design material
                # so ETABS does not silently substitute a code grade.
                name = self.client.add_material(
                    name_in, MAT_TYPE_NO_DESIGN, "", "", "")
            self.material_names[mat.id] = name
            if E > 0:
                self.client.set_isotropic(name, E, mat.nu or 0.2)
            self.log.append(
                f"material {mat.id} -> '{name}' "
                f"({'GB grade ' + gb_grade if gb_grade else 'NO-DESIGN, SAF grade kept'}), "
                f"E={E:.0f} kN/m², nu={mat.nu}")
            if not gb_grade:
                self.log.append(
                    f"  note: SAF grade '{raw_grade}' is not a GB grade; "
                    "material created as No-design with SAF mechanical properties")

    # ------------------------------------------------------------------
    def _sections(self) -> None:
        for sec in self.model.sections:
            mat = self.material_names.get(
                next((m.id for m in self.model.materials), ""), "")
            if not mat:
                self.client._warn(f"no material for section {sec.id}")
                continue
            if sec.shape == "rectangle":
                self.client.add_rect_section(sec.id, mat, sec.depth, sec.width)
                self.log.append(
                    f"frame section {sec.id}: T3(depth)={sec.depth:.3f} m, "
                    f"T2(width)={sec.width:.3f} m, mat={mat}")
            elif sec.shape == "slab":
                self.client.add_slab_section(sec.id, mat, sec.thickness)
                self.log.append(f"slab section {sec.id}: {sec.thickness*1000:.0f} mm, mat={mat}")
            else:
                self.client.add_wall_section(sec.id, mat, sec.thickness)
                self.log.append(f"wall section {sec.id}: {sec.thickness*1000:.0f} mm, mat={mat}")

    # ------------------------------------------------------------------
    def _snapped_levels(self) -> List[float]:
        """Distinct joint elevations, snapping offsets inside the merge tol.

        A sub-millimetre elevation spread (e.g. 2.8799 vs 2.8800 m) must not
        spawn a ghost storey with a ~0 height.
        """
        tol = config.NODE_MERGE_TOL_MM / 1000.0
        raw = sorted({round(j.z, 6) for j in self.model.joints})
        levels: List[float] = []
        for z in raw:
            if levels and abs(z - levels[-1]) <= tol:
                levels[-1] = round((levels[-1] + z) / 2.0, 4)
            else:
                levels.append(z)
        return levels

    def _stories(self) -> None:
        levels = self._snapped_levels()
        heights = [round(levels[i + 1] - levels[i], 4) for i in range(len(levels) - 1)]
        n = len(heights)
        if n == 0:
            self.log.append("stories: single-level model, no storeys defined")
            return
        names = [f"Story{i:02d}" for i in range(1, n + 1)]
        elevations = [round(levels[0], 4)] + [round(levels[i + 1], 4) for i in range(n)]
        master = [True] + [False] * (n - 1)
        similar = ["None"] + [names[0]] * (n - 1)
        splice = [False] * n
        splice_height = [0.0] * n
        try:
            self.client.set_stories(names, elevations, heights, master, similar,
                                    splice, splice_height)
        except ETABSError as exc:
            # Story.SetStories is rejected by some ETABS 22 builds whenever the
            # shell already carries story levels (returns 1). If the shell's
            # story table already matches the model, keep it untouched.
            st = self.client.stories()
            if len(st) != n:
                raise ETABSError(
                    f"SetStories returned 1 and the shell has {len(st)} "
                    f"storeys, the model needs {n}.") from exc
            if all(abs(z - e) <= 0.001 for (_nm, z), e in zip(st, elevations)):
                self.log.append(
                    f"stories: SetStories rejected ({exc}); the shell's {n} "
                    "storey levels already match, table left as is")
                return
            for (name, _z), h in zip(st, heights):
                self.client.set_story_height(name, h)
            self.log.append(
                f"stories: SetStories rejected ({exc}); heights set per storey "
                f"on the shell's {n} storeys: {heights}")
            return
        self.log.append(
            f"stories: base {levels[0]:.3f} m, {n} storey level(s) at "
            f"{[round(levels[i + 1], 3) for i in range(n)]} m (heights {heights})")

    # ------------------------------------------------------------------
    def _joints(self) -> None:
        for j in self.model.joints:
            self.joint_names[j.id] = self.client.add_joint(j.x, j.y, j.z)
        self.log.append(f"joints created: {len(self.joint_names)}")

    # ------------------------------------------------------------------
    def _cluster_ordinates(self, values: List[float], tol_m: float) -> List[float]:
        out: List[float] = []
        for v in sorted(round(x, 6) for x in values):
            if out and abs(v - out[-1]) <= tol_m:
                out[-1] = round((out[-1] + v) / 2.0, 4)
            else:
                out.append(v)
        return out

    def _grid(self) -> None:
        """Derive a clean reference grid from the structural columns.

        The SAF export carries no grid/axis sheet, so ETABS keeps the shell's
        default two-line grid. The structural grid is defined by column
        intersections: X-ordinates become constant-X vertical lines labeled
        A, B, ..., Y-ordinates constant-Y horizontal lines labeled 1, 2, ...
        Wall, slab and beam-edge nodes often carry section eccentricity or
        sit on non-grid offsets, so they are not used as grid anchors unless
        the model has no columns at all (fall back to every joint).
        """
        joint_by_id = {j.id: j for j in self.model.joints}
        column_ids = set()
        for frame in self.model.frames:
            if frame.kind == "column":
                column_ids.update((frame.start, frame.end))
        if column_ids:
            anchors = [joint_by_id[i] for i in column_ids if i in joint_by_id]
            anchor_desc = f"{len(anchors)} column nodes"
        else:
            anchors = list(self.model.joints)
            anchor_desc = f"{len(anchors)} joints"

        tol = config.GRID_MERGE_TOL_MM / 1000.0
        xs = self._cluster_ordinates([j.x for j in anchors], tol)
        ys = self._cluster_ordinates([j.y for j in anchors], tol)
        if not xs or not ys:
            return
        try:
            total = self.client.write_grid_lines(xs, ys)
        except ETABSError as exc:
            self.log.append(f"  grid skipped: {exc}")
            return
        self.log.append(
            f"grid lines from {anchor_desc}: {len(xs)} X-lines "
            f"(A..{_column_label(len(xs)-1)}), "
            f"{len(ys)} Y-lines (1..{len(ys)}) — {total} total")

    # ------------------------------------------------------------------
    def _frames(self) -> None:
        by_id = {j.id: j for j in self.model.joints}
        for f in self.model.frames:
            self.frame_names[f.id] = self.client.add_frame_by_points(
                self.joint_names[f.start], self.joint_names[f.end], f.section_id)
        self.log.append(f"frames created: {len(self.frame_names)}")

    # ------------------------------------------------------------------
    def _areas(self) -> None:
        """Create shells from joint *names*, never from coordinates.

        AddByCoord mints a fresh joint for every corner it is given, so a wall
        corner shared by four panels ends up as four unrelated joints and the
        model fills with joints that belong to no member. Creating from the
        names built in _joints/_frames keeps every panel tied to the frame.
        """
        by_id = {j.id: j for j in self.model.joints}
        for a in self.model.areas:
            names = [self.joint_names[n] for n in a.nodes]
            self.area_names[a.id] = self.client.add_area_by_points(names, a.section_id)
        self.log.append(f"areas created: {len(self.area_names)}")

    # ------------------------------------------------------------------
    def _restraints(self) -> None:
        by_id = {j.id: j for j in self.model.joints}
        base_z = min(j.z for j in self.model.joints)
        applied = 0
        for j in self.model.joints:
            if abs(j.z - base_z) < 1e-6:
                self.client.set_restraint(self.joint_names[j.id], BASE_RESTRAINT)
                applied += 1
        self.log.append(
            f"base restraints applied to {applied} joints at Z={base_z:.3f} m "
            "(UX/UY/UZ fixed, rotations free — carried over from Model-B; "
            "SAF carries no restraint data)")
