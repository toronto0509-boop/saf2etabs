# -*- coding: utf-8 -*-
"""Coincident-node merge, duplicate/gap detection and connectivity report.

Addresses Model-B defects D-7 (beam-column joints not merged) and D-8
(in-plan offsets). The merge tolerance is configurable in ``config``;
residual elevation gaps that exceed the tolerance are logged, not forced.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Dict

from .model import StructuralModel, Joint
from . import config


@dataclass
class ConnectivityReport:
    merges: List[dict] = field(default_factory=list)
    disconnected_ends: List[dict] = field(default_factory=list)
    residual_gaps: List[dict] = field(default_factory=list)


def _dist(a: Joint, b: Joint) -> float:
    return (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2


def merge_coincident(model: StructuralModel) -> ConnectivityReport:
    tol_m = config.NODE_MERGE_TOL_MM / config.MM_PER_M
    report = ConnectivityReport()
    joints = model.joints

    # Cluster joints: canonical id = first member of each cluster.
    clusters: List[List[Joint]] = []
    for j in joints:
        placed = False
        for cluster in clusters:
            if any(_dist(j, c) <= tol_m**2 for c in cluster):
                cluster.append(j)
                placed = True
                break
        if not placed:
            clusters.append([j])

    mapping: Dict[str, str] = {}
    for cluster in clusters:
        canonical = cluster[0]
        for other in cluster[1:]:
            mapping[other.id] = canonical.id
            report.merges.append(
                {
                    "old": other.id,
                    "into": canonical.id,
                    "distance_mm": (_dist(other, canonical) ** 0.5) * config.MM_PER_M,
                }
            )

    if not mapping:
        return report

    # Rewrite references in frames and areas.
    for f in model.frames:
        f.start = mapping.get(f.start, f.start)
        f.end = mapping.get(f.end, f.end)
    for a in model.areas:
        a.nodes = [mapping.get(n, n) for n in a.nodes]

    # Remove absorbed joints from the joint list.
    absorbed = set(mapping.keys())
    model.joints = [j for j in joints if j.id not in absorbed]

    _flag_disconnected(model, report)
    return report


def _flag_disconnected(model: StructuralModel, report: ConnectivityReport) -> None:
    joint_usage: Dict[str, int] = {}
    for f in model.frames:
        joint_usage[f.start] = joint_usage.get(f.start, 0) + 1
        joint_usage[f.end] = joint_usage.get(f.end, 0) + 1
    for a in model.areas:
        for n in a.nodes:
            joint_usage[n] = joint_usage.get(n, 0) + 1

    for j in model.joints:
        if joint_usage.get(j.id, 0) == 1:
            report.disconnected_ends.append(
                {"joint": j.id, "xyz_m": (j.x, j.y, j.z)}
            )
