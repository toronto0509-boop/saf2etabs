# -*- coding: utf-8 -*-
"""Generate a representative twin-wing group-housing SAF (.xlsx) for testing
the saf2etabs converter.

Scheme (simplified from the reference architectural sheet):
  * Two RC frame wings side by side, 2.0 m gap.
  * Wing A: 4 bays x 3 bays @ 3.5 m; Wing B: 3 bays x 3 bays @ 3.5 m.
  * 10 storeys @ 3.0 m (levels 0 .. 30 m).
  * Columns 250x250, beams 500x250, slab 200 mm, core walls 200 mm, C30.
  * Core shear walls around the central lift/stair core of each wing.

The workbook follows the Archicad 29 SAF schema the converter reads; see
``etabs_converter/saf_reader.py`` for the column mapping.
"""
from __future__ import annotations

import uuid
from pathlib import Path

import openpyxl

# ---------------------------------------------------------------------------
# Scheme geometry
# ---------------------------------------------------------------------------
STOREY_H = 3.0
N_FLOORS = 10
BAY = 3.5

WING_A = {
    "label": "A",
    "xs": [0.0, BAY, 2 * BAY, 3 * BAY, 4 * BAY],
    "ys": [0.0, BAY, 2 * BAY, 3 * BAY],
    "core": (5.25, 8.75, 3.5, 7.0),   # x0, x1, y0, y1
}
WING_B = {
    "label": "B",
    "xs": [16.0, 16.0 + BAY, 16.0 + 2 * BAY, 16.0 + 3 * BAY],
    "ys": [0.0, BAY, 2 * BAY, 3 * BAY],
    "core": (17.75, 21.25, 3.5, 7.0),
}
WINGS = [WING_A, WING_B]

MATERIAL = "C30"
COL_SEC = "CS1"
BEAM_SEC = "CS2"
SLAB_THICK_MM = 200
WALL_THICK_MM = 200


def guid() -> str:
    return str(uuid.uuid4()).upper()


def levels() -> list[float]:
    return [round(STOREY_H * i, 4) for i in range(N_FLOORS + 1)]


def build():
    joints: dict[str, tuple[float, float, float]] = {}
    frames: list[dict] = []
    areas: list[dict] = []

    def add_joint(jid: str, x: float, y: float, z: float) -> str:
        if jid not in joints:
            joints[jid] = (round(x, 4), round(y, 4), round(z, 4))
        return jid

    lv = levels()

    # -- columns and grid joints -------------------------------------------
    for wing in WINGS:
        w = wing["label"]
        for li, z in enumerate(lv):
            for xi, x in enumerate(wing["xs"]):
                for yi, y in enumerate(wing["ys"]):
                    add_joint(f"N{w}{li:02d}_{xi}{yi}", x, y, z)

        # columns, storey by storey
        for k in range(N_FLOORS):
            for xi, x in enumerate(wing["xs"]):
                for yi, y in enumerate(wing["ys"]):
                    a = f"N{w}{k:02d}_{xi}{yi}"
                    b = f"N{w}{k + 1:02d}_{xi}{yi}"
                    frames.append({
                        "Name": f"C{w}{k + 1:02d}_{xi}{yi}",
                        "Type": "Column",
                        "Cross section": COL_SEC,
                        "Begin node": a,
                        "End node": b,
                    })

        # beams at every floor level
        for k in range(1, N_FLOORS + 1):
            # X-direction: along each Y row, adjacent X lines
            for yi, y in enumerate(wing["ys"]):
                for xi in range(len(wing["xs"]) - 1):
                    a = f"N{w}{k:02d}_{xi}{yi}"
                    b = f"N{w}{k:02d}_{xi + 1}{yi}"
                    frames.append({
                        "Name": f"BX{w}{k:02d}_{xi}{yi}",
                        "Type": "Beam",
                        "Cross section": BEAM_SEC,
                        "Begin node": a,
                        "End node": b,
                    })
            # Y-direction: along each X line, adjacent Y lines
            for xi, x in enumerate(wing["xs"]):
                for yi in range(len(wing["ys"]) - 1):
                    a = f"N{w}{k:02d}_{xi}{yi}"
                    b = f"N{w}{k:02d}_{xi}{yi + 1}"
                    frames.append({
                        "Name": f"BY{w}{k:02d}_{xi}{yi}",
                        "Type": "Beam",
                        "Cross section": BEAM_SEC,
                        "Begin node": a,
                        "End node": b,
                    })

        # slabs: one footprint panel per floor
        x0, x1 = wing["xs"][0], wing["xs"][-1]
        y0, y1 = wing["ys"][0], wing["ys"][-1]
        for k in range(1, N_FLOORS + 1):
            corners = [
                f"N{w}{k:02d}_00",
                f"N{w}{k:02d}_{len(wing['xs']) - 1}0",
                f"N{w}{k:02d}_{len(wing['xs']) - 1}{len(wing['ys']) - 1}",
                f"N{w}{k:02d}_0{len(wing['ys']) - 1}",
            ]
            areas.append({
                "Name": f"S{w}{k:02d}",
                "Type": "Shell",
                "Material": MATERIAL,
                "Thickness [mm]": SLAB_THICK_MM,
                "Nodes": ";".join(corners),
            })

        # core shear walls, four panels per storey
        cx0, cx1, cy0, cy1 = wing["core"]
        core_pts = {
            "SW": (cx0, cy0), "SE": (cx1, cy0),
            "NE": (cx1, cy1), "NW": (cx0, cy1),
        }
        for k in range(N_FLOORS):
            z0, z1 = lv[k], lv[k + 1]
            corner_ids = {}
            for cname, (x, y) in core_pts.items():
                bottom = add_joint(f"W{w}{k:02d}_{cname}B", x, y, z0)
                top = add_joint(f"W{w}{k + 1:02d}_{cname}T", x, y, z1)
                corner_ids[cname] = (bottom, top)
            # west, east, south, north panels
            wall_panels = [
                ("W", ["NW", "SW"]),
                ("E", ["SE", "NE"]),
                ("S", ["SW", "SE"]),
                ("N", ["NE", "NW"]),
            ]
            for side, corners in wall_panels:
                (b1, t1), (b2, t2) = corner_ids[corners[0]], corner_ids[corners[1]]
                areas.append({
                    "Name": f"W{w}{k + 1:02d}{side}",
                    "Type": "Wall",
                    "Material": MATERIAL,
                    "Thickness [mm]": WALL_THICK_MM,
                    "Nodes": ";".join([b1, b2, t2, t1]),
                })

    return joints, frames, areas


def write_workbook(out: Path) -> None:
    joints, frames, areas = build()
    wb = openpyxl.Workbook()

    # Project / Model metadata
    ws = wb.active
    ws.title = "Project"
    ws.append(["Name", "Group Housing twin-wing scheme"])
    ws.append(["Description", "10-storey RC frame + core walls, generated for SAF2ETABS"])
    ws.append(["Project nr", "GH-01"])
    ws.append(["Created", "2026-11-30"])

    ws = wb.create_sheet("Model")
    ws.append(["Name", "Group Housing"])
    ws.append(["Description", "Representative structural skeleton"])
    ws.append(["Level of detail", "Analytical"])
    ws.append(["Status", "Draft"])

    # Material
    ws = wb.create_sheet("StructuralMaterial")
    ws.append(["Name", "Type", "Subtype", "Quality", "Unit mass [kg/m3]",
               "E modulus [MPa]", "G modulus [MPa]", "Poisson Coefficient",
               "Thermal expansion [1/K]", "Design properties", "Id"])
    ws.append([MATERIAL, "Concrete", None, "C30", 2500, 30000, 12500.0, 0.2,
               1e-05, None, guid()])

    # Cross sections
    ws = wb.create_sheet("StructuralCrossSection")
    ws.append(["Name", "Material", "Cross-section type", "Shape", "Parameters [mm]",
               "Profile", "Form code", "Description ID of the profile",
               "A [m2]", "Iy [m4]", "Iz [m4]", "It [m4]", "Iw [m6]",
               "Wply [m3]", "Wplz [m3]", "Id"])
    ws.append([COL_SEC, MATERIAL, "Parametric", "Rectangle", "250.000;250.000",
               None, None, None, None, None, None, None, None, None, None, guid()])
    ws.append([BEAM_SEC, MATERIAL, "Parametric", "Rectangle", "500.000;250.000",
               None, None, None, None, None, None, None, None, None, None, guid()])

    # Point connections
    ws = wb.create_sheet("StructuralPointConnection")
    ws.append(["Name", "Coordinate X [m]", "Coordinate Y [m]", "Coordinate Z [m]", "Id"])
    for jid, (x, y, z) in sorted(joints.items()):
        ws.append([jid, x, y, z, guid()])

    # Curve members
    ws = wb.create_sheet("StructuralCurveMember")
    ws.append(["Name", "Type", "Cross section", "Arbitrary definition", "Nodes",
               "Segments", "Begin node", "End node", "Internal nodes", "Length [m]",
               "Geometrical shape", "LCS", "LCS Rotation [deg]",
               "Coordinate X [m]", "Coordinate Y [m]", "Coordinate Z [m]",
               "System line", "Structural Y Eccentricity of Beg Node [mm]",
               "Structural Z Eccentricity of Beg Node [mm]",
               "Structural Y Eccentricity of End Node [mm]",
               "Structural Z Eccentricity of End Node [mm]",
               "Analysis Y Eccentricity of Beg Node [mm]",
               "Analysis Z Eccentricity of Beg Node [mm]",
               "Analysis Y Eccentricity of End Node [mm]",
               "Analysis Z Eccentricity of End Node [mm]",
               "Layer", "Behaviour in analysis", "Color", "Parent Id", "Id"])
    for f in frames:
        ws.append([f["Name"], f["Type"], f["Cross section"], None,
                   f"{f['Begin node']};{f['End node']}", "Line",
                   f["Begin node"], f["End node"], None, 0, "Line",
                   "y by vector", 0, 1, 0, 0, "Centre",
                   None, None, None, None, 0, 0, 0, 0,
                   "结构 - 承载", "Standard", None, None, guid()])

    # Surface members
    ws = wb.create_sheet("StructuralSurfaceMember")
    ws.append(["Name", "Type", "Material", "Thickness type", "Thickness [mm]",
               "System plane at", "Nodes", "Internal nodes", "Edges", "Area [m2]",
               "Layer", "LCS Type", "Coordinate X [m]", "Coordinate Y [m]",
               "Coordinate Z [m]", "LCS Rotation [deg]",
               "Structural Z Eccentricity [mm]", "Analysis Z Eccentricity [mm]",
               "Shape", "Behavior in analysis", "Color", "Parent Id", "Id"])
    for a in areas:
        edges = ";".join(["Line"] * len(a["Nodes"].split(";")))
        ws.append([a["Name"], a["Type"], a["Material"], "Constant",
                   f"{a['Thickness [mm]']:.3f}", "Centre", a["Nodes"], None, edges,
                   None, "结构 - 承载", "y by vector", 0, 0, 1, 0, None, 0,
                   "Flat", "Isotropic", None, None, guid()])

    # Load metadata (loads themselves are out of transfer scope)
    ws = wb.create_sheet("StructuralLoadGroup")
    ws.append(["Name", "Load group type", "Relation", "Load type", "Id"])
    ws.append(["Dead", "Permanent", "Standard", None, guid()])
    ws.append(["Live", "Variable", "Standard", None, guid()])

    ws = wb.create_sheet("StructuralLoadCase")
    ws.append(["Name", "Description", "Action type", "Load group", "Load type",
               "Duration", "Id"])
    ws.append(["Dead case", None, "Permanent", "Dead", "Standard", None, guid()])
    ws.append(["Live case", None, "Variable", "Live", "Static", "Short", guid()])

    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)

    n_cols = sum(1 for f in frames if f["Type"] == "Column")
    n_beams = sum(1 for f in frames if f["Type"] == "Beam")
    n_walls = sum(1 for a in areas if a["Type"] == "Wall")
    n_slabs = sum(1 for a in areas if a["Type"] == "Shell")
    print(f"wrote {out}")
    print(f"  joints={len(joints)} columns={n_cols} beams={n_beams} "
          f"walls={n_walls} slabs={n_slabs}")


if __name__ == "__main__":
    default = Path(__file__).resolve().parents[2] / "GROUP HOUSING" / "GROUP_HOUSING_SAF.xlsx"
    write_workbook(default)
