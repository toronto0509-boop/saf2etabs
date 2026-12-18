# -*- coding: utf-8 -*-
"""Section normalization: de-duplicate equal sections, flag orientation issues.

Model-B produced 16 separate rectangle definitions for only two real section
types. Equal sections are collapsed to one canonical property here.
"""
from __future__ import annotations
from typing import List, Dict, Tuple
from .model import Section, FrameMember


def normalize_sections(sections: List[Section]) -> Tuple[List[Section], Dict[str, str]]:
    """Collapse sections with identical shape/depth/width/thickness.

    Returns (canonical sections, mapping old_id -> canonical_id).
    """
    canonical: List[Section] = []
    mapping: Dict[str, str] = {}
    index: Dict[Tuple, str] = {}

    for sec in sections:
        key = (sec.shape, round(sec.depth, 6), round(sec.width, 6),
               round(sec.thickness, 6))
        if key in index:
            mapping[sec.id] = index[key]
        else:
            index[key] = sec.id
            canonical.append(sec)

    return canonical, mapping


def beam_orientation_warning(frame: FrameMember, sec: Section) -> str:
    """Flag a beam whose depth appears smaller than width (possible swap).

    ETABS rectangle: t3 = depth (local Z), t2 = width (local Y). A standard
    beam section 250 wide x 500 deep should have depth > width.
    """
    if frame.kind == "beam" and sec.shape == "rectangle" and sec.depth < sec.width:
        return (
            f"{frame.id}: beam depth {sec.depth:.3f} m < width {sec.width:.3f} m; "
            "verify depth/width against local axes (D-5)."
        )
    return ""
