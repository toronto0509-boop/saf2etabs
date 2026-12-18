# -*- coding: utf-8 -*-
"""Global configuration: paths, ETABS discovery, units, tolerances, GB table.

Nothing here is tied to one machine or one study folder. ETABS is discovered
at import-free call time so the package can be installed anywhere.
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Optional

# When packaged by PyInstaller, bundled data lives under the _MEIPASS temp dir;
# otherwise next to the installed package.
if getattr(sys, "frozen", False):
    _BASE = Path(sys._MEIPASS)  # type: ignore[attr-defined]
else:
    _BASE = Path(__file__).resolve().parent

PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = _BASE / "etabs_converter" / "data"
if not DATA_DIR.exists():
    DATA_DIR = _BASE / "data"

# Bundled shell: a file-born, wiped ETABS model used as the build base.
# A model created by the API (InitializeNewModel / NewBlank) cannot be saved
# into a reopenable .EDB, so every build starts from one of these instead.
DEFAULT_SHELL = DATA_DIR / "blank_shell.EDB"

ETABS_PROGID = "CSI.ETABS.API.ETABSObject"
ETABS_REL_TLB = Path("NativeAPI") / "x64" / "ETABSv1.tlb"

# ---------------------------------------------------------------------------
# Units: ETABS eUnits enum (subset confirmed against ETABSv1.tlb)
# ---------------------------------------------------------------------------
EUNITS = {
    1: "eUnits_lb_in_F",
    2: "eUnits_lb_ft_F",
    3: "eUnits_kip_in_F",
    4: "eUnits_kip_ft_F",
    5: "eUnits_kN_mm_C",
    6: "eUnits_kN_m_C",
    7: "eUnits_kgf_mm_C",
    8: "eUnits_kgf_m_C",
    9: "eUnits_N_mm_C",
    10: "eUnits_N_m_C",
    11: "eUnits_Ton_mm_C",
    12: "eUnits_Ton_m_C",
    13: "eUnits_kN_cm_C",
    14: "eUnits_kgf_cm_C",
    15: "eUnits_N_cm_C",
    16: "eUnits_Ton_cm_C",
}
WORK_UNITS = 6          # kN-m — the unit system the builder writes in
MM_PER_M = 1000.0

# ---------------------------------------------------------------------------
# Geometry / connectivity
# ---------------------------------------------------------------------------
NODE_MERGE_TOL_MM = 5.0     # coincident-node merge tolerance
GRID_MERGE_TOL_MM = 50.0    # reference-grid axis clustering tolerance (mm)
REPORT_GAP_THRESHOLD_MM = 1.0

# ---------------------------------------------------------------------------
# GB concrete table (verify against GB 55008-2021 before design use)
# grade: (E_GPa, nu, mass_density_kg_m3)
# ---------------------------------------------------------------------------
GB_CONCRETE = {
    "C25": (28.0, 0.20, 2500.0),
    "C30": (30.0, 0.20, 2500.0),
    "C35": (31.5, 0.20, 2500.0),
    "C40": (32.5, 0.20, 2500.0),
}
DEFAULT_GRADE = "C30"

CONCRETE_CODE = "GB 55008-2021"
LOAD_CODE = "GB 50009-2012"
SEISMIC_CODE = "GB 55002-2021"

# ---------------------------------------------------------------------------
# Convenience defaults for the bundled dev tools (never machine-specific).
# The CLI always takes explicit paths; these only save typing when running
# scripts from inside a study folder that holds SAF.xlsx.
# ---------------------------------------------------------------------------
PROJECT_DIR = Path.cwd()
SOURCE_SAF = PROJECT_DIR / "SAF.xlsx"
OUTPUT_EDB = PROJECT_DIR / "Model_C_converter.EDB"


# ---------------------------------------------------------------------------
# ETABS installation discovery
# ---------------------------------------------------------------------------
def _candidate_installs() -> list[Path]:
    out: list[Path] = []
    env = os.environ.get("ETABS_EXE")
    if env:
        out.append(Path(env))
    roots = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
    ]
    for root in roots:
        base = root / "Computers and Structures"
        if not base.is_dir():
            continue
        out.extend(sorted(base.glob("ETABS */ETABS.exe")))
        out.extend(sorted(base.glob("ETABS/ETABS.exe")))
    return out


@lru_cache(maxsize=1)
def find_etabs_exe() -> Path:
    """Return the newest ETABS executable found, or raise a clear error."""
    found = sorted(_candidate_installs())
    if not found:
        raise FileNotFoundError(
            "ETABS not found. Install ETABS 19+ or set the ETABS_EXE "
            "environment variable to the full path of ETABS.exe.")
    return found[-1]


def etabs_tlb(exe: Optional[Path] = None) -> Path:
    exe = Path(exe) if exe else find_etabs_exe()
    tlb = exe.parent / ETABS_REL_TLB
    if not tlb.exists():
        raise FileNotFoundError(f"ETABS API type library not found: {tlb}")
    return tlb
