# -*- coding: utf-8 -*-
"""Normalized internal model dataclasses.

All geometry stored in metres after normalization. Source mm coordinates
are kept on the joint for traceability in the validation report.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Tuple, List


@dataclass
class Joint:
    id: str
    x: float
    y: float
    z: float
    restraint: Optional[Tuple[bool, bool, bool, bool, bool, bool]] = None
    source_xyz: Optional[Tuple[float, float, float]] = None  # original mm


@dataclass
class Release:
    # True = released at that end; rigid if all False. Order per ETABS:
    # MX, MY, MZ, FX, FY, FZ at each end.
    start: Tuple[bool, bool, bool, bool, bool, bool] = (False,) * 6
    end: Tuple[bool, bool, bool, bool, bool, bool] = (False,) * 6
    start_offset: float = 0.0
    end_offset: float = 0.0


@dataclass
class FrameMember:
    id: str
    kind: str  # column | beam | brace
    start: str
    end: str
    section_id: str
    material_id: str
    release: Release = field(default_factory=Release)
    ecc_y: float = 0.0  # analysis eccentricity, m
    ecc_z: float = 0.0


@dataclass
class AreaMember:
    id: str
    kind: str  # wall | slab
    nodes: List[str]  # polygon order
    section_id: str
    material_id: str
    thickness: float  # m
    # Inner boundaries carried by the SAF (StructuralSurfaceMemberOpening),
    # each a closed polygon of joint ids. ETABS has no opening object, so the
    # builder splits the panel around them; the converter reports how many it cut.
    holes: List[List[str]] = field(default_factory=list)


@dataclass
class Section:
    id: str
    shape: str  # rectangle | slab | wall
    depth: float = 0.0   # frame t3, m
    width: float = 0.0   # frame t2, m
    thickness: float = 0.0  # area section, m


@dataclass
class Material:
    id: str
    kind: str  # concrete | steel | rebar
    grade: str = ""
    E: Optional[float] = None       # kN/mm² (GPa)
    nu: Optional[float] = None
    density: Optional[float] = None
    code: str = ""


@dataclass
class Story:
    name: str
    elevation: float  # m
    height: float = 0.0


@dataclass
class StructuralModel:
    joints: List[Joint] = field(default_factory=list)
    frames: List[FrameMember] = field(default_factory=list)
    areas: List[AreaMember] = field(default_factory=list)
    sections: List[Section] = field(default_factory=list)
    materials: List[Material] = field(default_factory=list)
    stories: List[Story] = field(default_factory=list)
    origin: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # removed survey offset, m
    source_units: str = "mm"
    notes: List[str] = field(default_factory=list)

    def joint(self, id_: str) -> Joint:
        return next(j for j in self.joints if j.id == id_)
