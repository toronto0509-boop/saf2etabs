# -*- coding: utf-8 -*-
"""ETABS 22 OAPI client over comtypes — verified call forms (2026-11-25).

Transport: comtypes early binding on ETABSv1.tlb + GetActiveObject(ProgID).
Verified working signatures (returns are tuples: [out..., ret]; ret 0 = OK):

  InitializeNewModel(units)                                    -> ret
  File.Save(FileName)                                          -> ret
  PropMaterial.AddMaterial(Name, MatType, Region, Standard, Grade, Notes)
                                                               -> (NewName, ret)
  PropMaterial.SetMPIsotropic(Name, E, U, A)                   -> ret
  PropFrame.SetRectangle(Name, MatProp, T3, T2, Color, Notes, GUID)
                                                               -> ret
  PropArea.SetSlab(Name, SlabType, ShellType, MatProp, Thickness, Color, Notes, GUID)
                                                               -> ret
  PropArea.SetWall(Name, WallPropType, ShellType, MatProp, Thickness, Color, Notes, GUID)
                                                               -> ret
  PointObj.AddCartesian(X, Y, Z, Name, UserName, CSys)         -> (Name, ret)
  PointObj.SetRestraint(Name, Value[6])                        -> (Value, ret)
  FrameObj.AddByCoord(XI,YI,ZI,XJ,YJ,ZJ,Name,PropName,UserName,CSys)
                                                               -> (Name, ret)
  AreaObj.AddByCoord(NumberPoints, X[], Y[], Z[], Name, PropName, UserName, CSys)
                                                               -> (X,Y,Z,Name,ret)

Units: InitializeNewModel(6) = kN-m. Lengths in metres, E in kN/m² (1 MPa = 1000 kN/m²).
"""
from __future__ import annotations
from typing import List, Optional, Sequence
import time

import comtypes.client

from . import config

RET_OK = 0


def _column_label(index: int) -> str:
    """Spreadsheet-style axis label: A..Z, AA, AB, ..."""
    letters = ""
    n = index
    while True:
        letters = chr(65 + n % 26) + letters
        n = n // 26 - 1
        if n < 0:
            break
    return letters


class ETABSError(RuntimeError):
    pass


class ETABSClient:
    def __init__(self, log=print):
        self.sap = None
        self._obj = None
        self.log = log
        self.warnings: List[str] = []

    # -- connection ---------------------------------------------------------
    def attach(self, retries: int = 15, delay: float = 2.0) -> None:
        comtypes.client.GetModule(str(config.etabs_tlb()))
        last: Optional[Exception] = None
        for _ in range(retries):
            try:
                self._obj = comtypes.client.GetActiveObject(config.ETABS_PROGID)
                self.sap = self._obj.SapModel
                return
            except Exception as exc:  # noqa: BLE001
                last = exc
                time.sleep(delay)
        raise ETABSError(f"cannot attach to ETABS: {last}")

    def initialize_new_model(self, units: int = 6) -> None:
        """Start a blank model. 6 = kN-m (lengths in metres).

        WARNING (verified 2026-11-25): models born this way cannot be reloaded —
        the .EDB written by File.Save hangs ETABS on open (blank window, then
        "not responding"), even in the same session. Use open_file() on a
        file-born shell instead; see open_file().
        """
        self._check("InitializeNewModel", self.sap.InitializeNewModel(units))
        self.log(f"  blank model created, units enum = {self.sap.GetPresentUnits()}")

    def open_file(self, path: str) -> None:
        """Open an existing, file-born model (a valid .EDB) as the working base."""
        self._check("File.OpenFile", self.sap.File.OpenFile(str(path)))
        self.log(f"  opened shell: {path}")

    def wipe_model(self) -> None:
        """Delete every area, frame and point, leaving an empty file-backed model."""
        removed = {}
        for label, coll, getter in (
            ("areas", self.sap.AreaObj, self.area_names),
            ("frames", self.sap.FrameObj, self.frame_names),
            ("points", self.sap.PointObj, self.point_names),
        ):
            gone = 0
            for name in getter():
                for attempt in (lambda n=name: coll.Delete(n),
                                lambda n=name: coll.Delete(n, 0)):
                    try:
                        if attempt() == RET_OK:
                            gone += 1
                            break
                    except Exception:  # noqa: BLE001
                        continue
            removed[label] = gone
        self.log(f"  wiped: {removed}")

    def reset_props(self) -> None:
        """Best-effort removal of leftover sections and materials.

        Used after wipe_model when the base model was itself an earlier build:
        its old properties would otherwise collide with the ones we recreate.
        Code-default props refuse deletion; those are skipped and stay inert.
        """
        for label, coll in (
            ("frame sections", self.sap.PropFrame),
            ("area sections", self.sap.PropArea),
            ("materials", self.sap.PropMaterial),
        ):
            gone = 0
            for name in list(coll.GetNameList()[1]):
                try:
                    if coll.Delete(name) == RET_OK:
                        gone += 1
                except Exception:  # noqa: BLE001
                    pass
            self.log(f"  reset {label}: deleted {gone}")

    def prune_props(self, keep_materials, keep_frames, keep_areas) -> dict:
        """Delete unused sections and materials; returns {kind: (deleted, remaining)}."""
        out = {}
        for label, coll, keep in (
            ("frame sections", self.sap.PropFrame, set(keep_frames)),
            ("area sections", self.sap.PropArea, set(keep_areas)),
            ("materials", self.sap.PropMaterial, set(keep_materials)),
        ):
            deleted = 0
            for name in list(coll.GetNameList()[1]):
                if name in keep:
                    continue
                try:
                    if coll.Delete(name) == RET_OK:
                        deleted += 1
                except Exception:  # noqa: BLE001
                    pass
            out[label] = (deleted, list(coll.GetNameList()[1]))
        return out

    def save(self, path: str) -> None:
        self._check("File.Save", self.sap.File.Save(str(path)))
        self.log(f"  saved: {path}")

    # -- helpers ------------------------------------------------------------
    def _check(self, label: str, ret: int) -> None:
        if ret != RET_OK:
            raise ETABSError(f"{label} returned {ret}")

    def _warn(self, msg: str) -> None:
        self.warnings.append(msg)
        self.log(f"  ! {msg}")

    def model_filename(self) -> str:
        return self.sap.GetModelFilename()

    def present_units(self) -> int:
        return self.sap.GetPresentUnits()

    def database_units(self) -> int:
        return self.sap.GetDatabaseUnits()

    def set_present_units(self, units: int) -> None:
        """Set the unit used for API data transfer.

        The CSI OAPI exchanges object coordinates and property values in the
        **present units** (not the stored database units); present units only
        affect the transfer, not the model's saved database unit system.
        """
        self._check("SetPresentUnits", self.sap.SetPresentUnits(units))

    # -- read helpers -------------------------------------------------------
    def point_names(self) -> List[str]:
        count, names, _ret = self.sap.PointObj.GetNameList()
        return list(names)

    def frame_names(self) -> List[str]:
        count, names, _ret = self.sap.FrameObj.GetNameList()
        return list(names)

    def area_names(self) -> List[str]:
        count, names, _ret = self.sap.AreaObj.GetNameList()
        return list(names)

    def point_coord(self, name: str) -> tuple[float, float, float]:
        x, y, z, _ret = self.sap.PointObj.GetCoordCartesian(name)
        return x, y, z

    def point_restraint(self, name: str) -> tuple:
        rest, _ret = self.sap.PointObj.GetRestraint(name)
        return tuple(rest)

    def frame_section(self, name: str) -> str:
        prop, _ptype, _ret = self.sap.FrameObj.GetSection(name)
        return prop

    def frame_points(self, name: str) -> List[str]:
        # FrameObj.GetPoints returns (p1, p2, ret) — the two end joints — but some
        # builds/type libraries hand back a 2-tuple, so take the first two values.
        res = self.sap.FrameObj.GetPoints(name)
        return list(res[:2])

    def area_property(self, name: str) -> str:
        # AreaObj.GetProperty returns either (prop, ret) or (prop, ptype, ret)
        # depending on the ETABS build; take the first element either way.
        res = self.sap.AreaObj.GetProperty(name)
        return res[0]

    # -- write helpers ------------------------------------------------------
    def material_names(self) -> List[str]:
        res = self.sap.PropMaterial.GetNameList()
        return list(res[1])

    def add_material(self, name: str, mat_type: int, region: str, standard: str,
                     grade: str) -> str:
        """Create a material, collision-safe.

        ETABS treats the first argument as an OUT parameter and names the
        material from the grade (or auto-names it for No-design), so the
        requested name is applied afterwards with ChangeName. If the target
        name already exists in the base model, that material is reused
        instead of failing the rename.
        """
        existing = set(self.material_names())
        if name in existing:
            self.log(f"  material '{name}' already present; reused")
            return name

        new_name, ret = self.sap.PropMaterial.AddMaterial(
            name, mat_type, region, standard, grade, "")
        if ret != RET_OK:
            raise ETABSError(f"AddMaterial({name}) returned {ret}")

        if new_name != name:
            rename_ret = self.sap.PropMaterial.ChangeName(new_name, name)
            if rename_ret != RET_OK:
                if name in set(self.material_names()):
                    # Target already exists (base model leftover): drop the
                    # auto-named copy we just made and reuse the existing one.
                    try:
                        self.sap.PropMaterial.Delete(new_name)
                    except Exception:  # noqa: BLE001
                        pass
                    self.log(f"  material '{name}' reused after rename collision")
                    return name
                self._check(f"ChangeName({new_name}->{name})", rename_ret)
            return name
        return new_name

    def set_isotropic(self, name: str, E_kN_m2: float, nu: float, alpha: float = 1e-5) -> None:
        self._check(f"SetMPIsotropic({name})",
                    self.sap.PropMaterial.SetMPIsotropic(name, E_kN_m2, nu, alpha))

    def add_rect_section(self, name: str, mat: str, depth: float, width: float) -> None:
        """depth = T3 (local 3 axis), width = T2."""
        self._check(f"SetRectangle({name})",
                    self.sap.PropFrame.SetRectangle(name, mat, depth, width, 0, "", ""))

    def add_slab_section(self, name: str, mat: str, thickness: float) -> None:
        self._check(f"SetSlab({name})",
                    self.sap.PropArea.SetSlab(name, 1, 1, mat, thickness, 0, "", ""))

    def add_wall_section(self, name: str, mat: str, thickness: float) -> None:
        self._check(f"SetWall({name})",
                    self.sap.PropArea.SetWall(name, 1, 1, mat, thickness, 0, "", ""))

    def add_joint(self, x: float, y: float, z: float) -> str:
        name, ret = self.sap.PointObj.AddCartesian(x, y, z, "", "", "Global")
        if ret != RET_OK:
            raise ETABSError(f"AddCartesian({x},{y},{z}) returned {ret}")
        return name

    def add_frame(self, start: Sequence[float], end: Sequence[float], prop: str) -> str:
        xi, yi, zi = start
        xj, yj, zj = end
        name, ret = self.sap.FrameObj.AddByCoord(
            xi, yi, zi, xj, yj, zj, "", prop, "", "Global")
        if ret != RET_OK:
            raise ETABSError(f"AddByCoord(frame) returned {ret}")
        return name

    def add_area(self, xyz: Sequence[Sequence[float]], prop: str) -> str:
        xs = [p[0] for p in xyz]
        ys = [p[1] for p in xyz]
        zs = [p[2] for p in xyz]
        _x, _y, _z, name, ret = self.sap.AreaObj.AddByCoord(
            len(xyz), xs, ys, zs, "", prop, "", "Global")
        if ret != RET_OK:
            raise ETABSError(f"AddByCoord(area) returned {ret}")
        return name

    def add_frame_by_points(self, start: str, end: str, prop: str) -> str:
        """Frame between two *existing* joints, so it shares their nodes.

        FrameObj.AddByPoint(Point1, Point2, Name, PropName, UserName)
        """
        name, ret = self.sap.FrameObj.AddByPoint(start, end, "", prop, "")
        if ret != RET_OK:
            raise ETABSError(f"AddByPoint(frame) returned {ret}")
        return name

    def add_area_by_points(self, points: Sequence[str], prop: str) -> str:
        """Shell bounded by *existing* joints; never mints a new joint.

        AreaObj.AddByPoint(NumberPoints, Point, Name, PropName, UserName)
        """
        res = self.sap.AreaObj.AddByPoint(len(points), list(points), "", prop, "")
        name, ret = res[0], res[-1]
        if ret != RET_OK:
            raise ETABSError(f"AddByPoint(area) returned {ret}")
        return name

    def set_restraint(self, joint: str, values: Sequence[bool]) -> None:
        self._check(f"SetRestraint({joint})",
                    self.sap.PointObj.SetRestraint(joint, list(values))[1])

    def story_names(self) -> List[str]:
        count, names, _ret = self.sap.Story.GetNameList()
        return list(names)

    def stories(self) -> list[tuple[str, float]]:
        """(name, elevation) pairs ordered by elevation ascending.

        GetNameList returns stories in reverse elevation order, so heights must
        never be assigned straight from that list.
        """
        st = self.sap.Story.GetStories_2()
        names, elevs = list(st[2]), list(st[3])
        return sorted(zip(names, elevs), key=lambda p: p[1])

    def set_story_height(self, name: str, height: float) -> None:
        self._check(f"SetHeight({name})", self.sap.Story.SetHeight(name, height))

    def set_stories(self, names: Sequence[str], elevations: Sequence[float],
                    heights: Sequence[float], is_master: Sequence[bool],
                    similar_to: Sequence[str], splice_above: Sequence[bool],
                    splice_height: Sequence[float]) -> None:
        """Replace the whole story set via cStory.SetStories.

        Array contract (CSI OAPI): names/heights/master/similar/splice/splh have
        length N; elevations have length N+1 with index 0 = Base elevation.
        """
        ret = self.sap.Story.SetStories(
            list(names), list(elevations), list(heights),
            list(is_master), list(similar_to), list(splice_above),
            list(splice_height))
        self._check("SetStories", ret)

    # -- grid ---------------------------------------------------------------
    GRID_LINES_TABLE = "Grid Definitions - Grid Lines"

    def existing_grid_sys(self) -> str:
        names = list(self.sap.GridSys.GetNameList()[1])
        return names[0] if names else "G1"

    def write_grid_lines(self, x_ordinates_m: Sequence[float],
                         y_ordinates_m: Sequence[float]) -> int:
        """Replace the Cartesian grid with lines derived from joint ordinates.

        ``x_ordinates_m`` -> constant-X vertical lines labeled A, B, ...
        ``y_ordinates_m`` -> constant-Y horizontal lines labeled 1, 2, ...

        The OAPI has no object-level axis writer, so the grid is set through
        the editable database table. Table values follow the API present units
        (the client sets those to kN-m), so ordinates are written in metres.
        Line types follow the CSI table convention: ``X (Cartesian)`` lines are
        located by their X coordinate (constant X, vertical), ``Y (Cartesian)``
        lines by their Y coordinate (constant Y, horizontal).
        """
        dt = self.sap.DatabaseTables
        grid = self.existing_grid_sys()
        tv, _nf, fields, _names, _desc, _units, _imp, ret = \
            dt.GetAllFieldsInTable(self.GRID_LINES_TABLE)
        self._check("GetAllFields(grid)", ret)

        rows: List[list] = []
        for i, x in enumerate(x_ordinates_m):
            rows.append([grid, "X (Cartesian)", _column_label(i),
                         f"{x:.4f}", "", "", "", "", "", "End", ""])
        for i, y in enumerate(y_ordinates_m, start=1):
            rows.append([grid, "Y (Cartesian)", str(i),
                         f"{y:.4f}", "", "", "", "", "", "End", ""])

        flat = [v for row in rows for v in row]
        set_ret = dt.SetTableForEditingArray(
            self.GRID_LINES_TABLE, tv, list(fields), len(rows), flat)
        # Signature returns (Version, Fields, Data, retval); ret is last.
        self._check("SetTable(grid lines)", set_ret[-1])

        fatal, errors, warns, _info, log, apply_ret = dt.ApplyEditedTables(False)
        self._check("ApplyEditedTables(grid)", apply_ret)
        if fatal or errors:
            self._warn(f"grid import: {fatal} fatal, {errors} errors, {warns} warnings")
        return len(rows)
