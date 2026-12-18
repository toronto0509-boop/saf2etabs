# -*- coding: utf-8 -*-
"""SAF (.xlsx) reader — real Archicad 29 schema as found in ``SAF.xlsx``.

Verified sheets (2026-11-25):
  Project, Model, StructuralMaterial, StructuralCrossSection,
  StructuralPointConnection, StructuralCurveMember, StructuralSurfaceMember,
  StructuralLoadGroup, StructuralLoadCase

Unit notes from the workbook:
  - Point coordinates: metres [m]
  - Cross-section parameters: millimetres [mm]
  - Surface thickness: millimetres [mm]
  - Material E/G: megapascals [MPa]; density: kg/m³
  - Member eccentricity: millimetres [mm]

Internal model stores geometry in metres; E is kept in GPa (= kN/mm²).
"""
from __future__ import annotations
from pathlib import Path
from typing import Dict, List, Optional

import openpyxl

from .model import (
    StructuralModel, Joint, FrameMember, AreaMember, Section, Material, Story,
)
from . import config


def _sheet_dicts(ws) -> List[dict]:
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(h).strip() if h is not None else "" for h in rows[0]]
    out: List[dict] = []
    for r in rows[1:]:
        if any(v is not None and str(v).strip() != "" for v in r):
            out.append({headers[i]: r[i] for i in range(len(headers))})
    return out


def _to_float(value) -> Optional[float]:
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _split_nodes(value) -> List[str]:
    if value is None:
        return []
    return [v.strip() for v in str(value).split(";") if v.strip()]


def read_saf(path) -> StructuralModel:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"SAF workbook not found: {path}")

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    model = StructuralModel(source_units="m")

    def sheet(name: str) -> List[dict]:
        return _sheet_dicts(wb[name]) if name in wb.sheetnames else []

    # -- Project / Model metadata -------------------------------------------
    project = {r.get("Name"): r.get("Description") or r.get("Last update")
               for r in sheet("Project")}
    model.notes.append(f"SAF project: {project}")

    # -- Materials -----------------------------------------------------------
    materials: Dict[str, Material] = {}
    for r in sheet("StructuralMaterial"):
        name = str(r["Name"]).strip()
        e_mpa = _to_float(r.get("E modulus [MPa]"))
        materials[name] = Material(
            id=name,
            kind="concrete" if str(r.get("Type", "")).lower() == "concrete" else "other",
            grade=str(r.get("Quality") or name),
            E=e_mpa / 1000.0 if e_mpa is not None else None,  # MPa -> GPa
            nu=_to_float(r.get("Poisson Coefficient")),
            density=_to_float(r.get("Unit mass [kg/m3]")),
            code="SAF",
        )
    model.materials = list(materials.values())

    # -- Cross sections ------------------------------------------------------
    sections: Dict[str, Section] = {}
    for r in sheet("StructuralCrossSection"):
        name = str(r["Name"]).strip()
        params = _split_nodes(r.get("Parameters [mm]"))
        dims = [_to_float(p) for p in params]
        shape = str(r.get("Shape", "")).strip()
        if shape.lower() == "rectangle" and len(dims) >= 2:
            depth = (dims[0] or 0.0) / config.MM_PER_M
            width = (dims[1] or 0.0) / config.MM_PER_M
        else:
            depth = width = 0.0
        sections[name] = Section(
            id=name, shape="rectangle", depth=depth, width=width,
        )
    model.sections = list(sections.values())

    # -- Point connections ---------------------------------------------------
    for r in sheet("StructuralPointConnection"):
        name = str(r["Name"]).strip()
        model.joints.append(Joint(
            id=name,
            x=_to_float(r.get("Coordinate X [m]")) or 0.0,
            y=_to_float(r.get("Coordinate Y [m]")) or 0.0,
            z=_to_float(r.get("Coordinate Z [m]")) or 0.0,
        ))

    # -- Curve members -------------------------------------------------------
    def material_for_section(sec_name: str) -> str:
        sec_row = next((x for x in sheet("StructuralCrossSection")
                         if str(x["Name"]).strip() == sec_name), None)
        return str(sec_row.get("Material", "")).strip() if sec_row else ""

    for r in sheet("StructuralCurveMember"):
        name = str(r["Name"]).strip()
        mtype = str(r.get("Type", "")).strip().lower()
        kind = "column" if mtype == "column" else "beam" if mtype == "beam" else "brace"
        sec_name = str(r.get("Cross section", "")).strip()
        model.frames.append(FrameMember(
            id=name,
            kind=kind,
            start=str(r.get("Begin node", "")).strip(),
            end=str(r.get("End node", "")).strip(),
            section_id=sec_name,
            material_id=material_for_section(sec_name),
            ecc_y=(_to_float(r.get("Analysis Y Eccentricity of E")) or 0.0) / config.MM_PER_M,
            ecc_z=(_to_float(r.get("Analysis Z Eccentricity of E")) or 0.0) / config.MM_PER_M,
        ))

    # -- Surface members ------------------------------------------------------
    for r in sheet("StructuralSurfaceMember"):
        name = str(r["Name"]).strip()
        stype = str(r.get("Type", "")).strip().lower()
        kind = "wall" if stype == "wall" else "slab"
        thickness = (_to_float(r.get("Thickness [mm]")) or 0.0) / config.MM_PER_M
        model.areas.append(AreaMember(
            id=name,
            kind=kind,
            nodes=_split_nodes(r.get("Nodes")),
            section_id=f"SEC-{name}",
            material_id=str(r.get("Material", "")).strip(),
            thickness=thickness,
        ))
        model.sections.append(Section(
            id=f"SEC-{name}", shape="wall" if kind == "wall" else "slab",
            thickness=thickness,
        ))

    # -- Surface openings (inner boundaries of a panel) -----------------------
    # Archicad writes stair wells and service voids here, as child rows of the
    # parent surface. They are not surfaces of their own, so a reader that
    # ignores this sheet silently fills every hole in the building.
    by_name = {a.id: a for a in model.areas}
    openings = 0
    for r in sheet("StructuralSurfaceMemberOpening"):
        parent = by_name.get(str(r.get("2D Member", "")).strip())
        if parent is None:
            continue
        nodes = _split_nodes(r.get("Nodes"))
        if len(nodes) >= 3:
            parent.holes.append(nodes)
            openings += 1
    if openings:
        model.notes.append(f"surface openings: {openings} inner boundaries read")

    # -- Load groups / cases (metadata only; loads are out of transfer scope)
    for r in sheet("StructuralLoadGroup"):
        model.notes.append(
            f"load group: {r.get('Name')} ({r.get('Load group type')})"
        )
    for r in sheet("StructuralLoadCase"):
        model.notes.append(
            f"load case: {r.get('Name')} -> group {r.get('Load group')}, "
            f"action {r.get('Action type')}"
        )

    # -- Stories inferred from distinct joint elevations ----------------------
    elevations = sorted({round(j.z, 3) for j in model.joints})
    model.stories = [Story(name=f"Level {i}", elevation=z)
                     for i, z in enumerate(elevations)]

    wb.close()
    return model
