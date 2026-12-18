# -*- coding: utf-8 -*-
"""Unit conversion, origin normalization and member orientation helpers."""
from __future__ import annotations
from typing import Tuple, List

from .model import Joint, FrameMember
from . import config


def mm_to_m(value_mm: float) -> float:
    return value_mm / config.MM_PER_M


def remove_origin_offset(
    joints: List[Joint], origin: Tuple[float, float, float]
) -> Tuple[float, float, float]:
    """Translate joint coordinates by the survey origin.

    ``origin`` is the point subtracted from every joint (m). Returns the
    recorded original offset for the validation report.
    """
    ox, oy, oz = origin
    for j in joints:
        j.source_xyz = (j.x, j.y, j.z)
        j.x -= ox
        j.y -= oy
        j.z -= oz
    return origin


def member_kind(start: Joint, end: Joint) -> str:
    """Classify a member as column / beam / brace from end-point elevation."""
    dz = abs(end.z - start.z)
    if dz > 0.7 * max(_plan_length(start, end), 1e-9):
        return "column"
    if abs(_plan_length(start, end)) > 1e-9:
        return "beam"
    return "brace"


def _plan_length(a: Joint, b: Joint) -> float:
    return ((a.x - b.x) ** 2 + (a.y - b.y) ** 2) ** 0.5


def member_endpoints(frame: FrameMember, joints: List[Joint]):
    by_id = {j.id: j for j in joints}
    return by_id[frame.start], by_id[frame.end]
