# -*- coding: utf-8 -*-
"""Map source concrete grade to a GB-compliant ETABS material definition.

If the source carries no grade (Model-A IFC does not), the material must be
flagged no-design rather than silently filled with a guessed default.
"""
from __future__ import annotations
from .model import Material
from . import config


def concrete_from_grade(grade: str, material_id: str) -> Material:
    grade = (grade or "").strip()
    if grade and grade in config.GB_CONCRETE:
        E, nu, density = config.GB_CONCRETE[grade]
        return Material(
            id=material_id,
            kind="concrete",
            grade=grade,
            E=E,
            nu=nu,
            density=density,
            code=config.CONCRETE_CODE,
        )
    # Unknown / missing grade: keep a no-design marker.
    return Material(
        id=material_id,
        kind="concrete",
        grade=grade or "UNKNOWN",
        code=config.CONCRETE_CODE,
    )


def is_design_ready(mat: Material) -> bool:
    return mat.E is not None and mat.nu is not None and mat.density is not None
