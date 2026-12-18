"""Offline test suite — no ETABS required.

Covers the pure-Python half of the pipeline: SAF parsing, node merging,
section de-duplication, joint matching and the preservation metric. The parts
that talk to ETABS are exercised by ``saf2etabs build --reload-test``.
"""
import sys
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from etabs_converter.connectivity import merge_coincident          # noqa: E402
from etabs_converter.model import FrameMember, Joint, Section      # noqa: E402
from etabs_converter.model import StructuralModel                   # noqa: E402
from etabs_converter.model_builder import ModelBuilder              # noqa: E402
from etabs_converter.saf_reader import read_saf                     # noqa: E402
from etabs_converter.section_mapper import normalize_sections       # noqa: E402
from etabs_converter.validator import match_joints, preservation    # noqa: E402

SHEETS = {
    "StructuralMaterial": ["Name", "Type", "Quality",
                           "E modulus [MPa]", "Poisson Coefficient",
                           "Unit mass [kg/m3]"],
    "StructuralCrossSection": ["Name", "Shape", "Parameters [mm]", "Material"],
    "StructuralPointConnection": ["Name", "Coordinate X [m]",
                                  "Coordinate Y [m]", "Coordinate Z [m]"],
    "StructuralCurveMember": ["Name", "Type", "Begin node", "End node",
                              "Cross section",
                              "Analysis Y Eccentricity of E",
                              "Analysis Z Eccentricity of E"],
    "StructuralSurfaceMember": ["Name", "Type", "Thickness [mm]",
                                "Nodes", "Material"],
}


@pytest.fixture()
def saf_file(tmp_path: Path) -> Path:
    """Minimal but schema-faithful SAF workbook: 6 nodes, 4 members, 1 surface."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, headers in SHEETS.items():
        wb.create_sheet(name).append(headers)

    wb["StructuralMaterial"].append(
        ["C30/37", "Concrete", "C30/37", 33000, 0.2, 2500])
    wb["StructuralCrossSection"].append(["CS1", "Rectangle", "250;250", "C30/37"])
    wb["StructuralCrossSection"].append(["CS2", "Rectangle", "500;250", "C30/37"])

    # 4 base nodes + 2 upper nodes; N7 duplicates N4 to 0.5 mm
    nodes = [
        ("N1", 0.0, 0.0, 0.0), ("N2", 5.0, 0.0, 0.0),
        ("N3", 5.0, 4.0, 0.0), ("N4", 0.0, 4.0, 0.0),
        ("N5", 0.0, 0.0, 2.9), ("N6", 5.0, 0.0, 2.9),
        ("N7", -0.0005, 4.0, 0.0),          # 0.5 mm from N4
    ]
    for row in nodes:
        wb["StructuralPointConnection"].append(list(row))

    members = [
        ("C1", "Column", "N1", "N5", "CS1"),
        ("C2", "Column", "N2", "N6", "CS1"),
        ("B1", "Beam", "N5", "N6", "CS2"),
        ("B2", "Beam", "N1", "N2", "CS2"),
        ("B3", "Beam", "N7", "N3", "CS2"),   # references the duplicate node
    ]
    for name, kind, a, b, sec in members:
        wb["StructuralCurveMember"].append([name, kind, a, b, sec, 0, 0])

    wb["StructuralSurfaceMember"].append(
        ["S1", "Wall", 200, "N1;N2;N6;N5", "C30/37"])

    path = tmp_path / "synthetic_saf.xlsx"
    wb.save(path)
    return path


def test_read_saf_schema(saf_file: Path):
    model = read_saf(saf_file)
    assert len(model.joints) == 7
    assert {f.id for f in model.frames} == {"C1", "C2", "B1", "B2", "B3"}
    assert [a.id for a in model.areas] == ["S1"]

    cs1 = next(s for s in model.sections if s.id == "CS1")
    assert cs1.depth == pytest.approx(0.25) and cs1.width == pytest.approx(0.25)

    mat = model.materials[0]
    assert mat.E == pytest.approx(33.0)          # MPa -> GPa
    assert mat.nu == pytest.approx(0.2)
    assert mat.density == pytest.approx(2500.0)

    wall = model.areas[0]
    assert wall.thickness == pytest.approx(0.200)
    assert wall.nodes == ["N1", "N2", "N6", "N5"]


def test_duplicate_node_is_merged(saf_file: Path):
    model = read_saf(saf_file)
    report = merge_coincident(model)
    assert len(model.joints) == 6                # N7 folded into N4
    assert report.merges[0]["old"] == "N7"
    assert report.merges[0]["into"] == "N4"
    assert report.merges[0]["distance_mm"] < 5.0
    # the beam referencing N7 must now reference the surviving node N4
    b3 = next(f for f in model.frames if f.id == "B3")
    assert b3.start == "N4"


def test_far_nodes_are_not_merged(saf_file: Path):
    model = read_saf(saf_file)
    merge_coincident(model)
    assert "N1" in {j.id for j in model.joints}


def test_section_deduplication():
    secs = [
        Section(id="A", shape="rectangle", depth=0.25, width=0.25),
        Section(id="B", shape="rectangle", depth=0.2500001, width=0.25),
        Section(id="C", shape="rectangle", depth=0.50, width=0.25),
    ]
    canonical, mapping = normalize_sections(secs)
    assert [s.id for s in canonical] == ["A", "C"]
    assert mapping == {"B": "A"}


def test_joint_matching_exact_and_tolerance():
    model = StructuralModel(
        joints=[Joint(id="a", x=0, y=0, z=0), Joint(id="b", x=5, y=0, z=0)])
    built = [("J1", 0.0, 0.0, 0.0), ("J2", 5.0, 0.0, 0.0003)]
    mapping, unmatched, worst = match_joints(model, built)
    assert mapping == {"a": "J1", "b": "J2"}
    assert unmatched == []
    assert worst * 1000 < 5.0


def test_joint_matching_reports_missing():
    model = StructuralModel(
        joints=[Joint(id="a", x=0, y=0, z=0), Joint(id="b", x=9, y=9, z=9)])
    built = [("J1", 0.0, 0.0, 0.0)]
    mapping, unmatched, _ = match_joints(model, built)
    assert mapping["a"] == "J1"
    assert mapping["b"] == ""
    assert unmatched == []


def test_preservation_counts_areas():
    model = StructuralModel(
        frames=[FrameMember(id="C1", kind="column", start="a", end="b",
                            section_id="CS1", material_id="M"),
                FrameMember(id="B1", kind="beam", start="a", end="b",
                            section_id="CS2", material_id="M")],
        areas=[])
    stats = preservation(model, built_frames=2, built_areas=0)
    assert stats["frames_total"] == (2, 2)
    assert stats["areas"] == (0, 0)


class _GridStub:
    """Records the grid axes handed to the ETABS client."""

    def __init__(self) -> None:
        self.grid = None

    def write_grid_lines(self, x_ordinates_m, y_ordinates_m):
        self.grid = (list(x_ordinates_m), list(y_ordinates_m))
        return len(x_ordinates_m) + len(y_ordinates_m)


def test_grid_anchored_on_columns_excludes_wall_offset_node():
    model = StructuralModel(
        joints=[
            Joint(id="J1", x=0.0, y=0.0, z=0.0),
            Joint(id="J2", x=5.0, y=0.0, z=0.0),
            Joint(id="J3", x=5.0, y=4.0, z=0.0),
            Joint(id="J4", x=0.0, y=4.0, z=0.0),
            Joint(id="J5", x=-1.22, y=3.5, z=0.0),  # wall edge, off the grid
        ],
        frames=[
            FrameMember(id="C1", kind="column", start="J1", end="J4",
                        section_id="CS1", material_id="M"),
            FrameMember(id="C2", kind="column", start="J2", end="J3",
                        section_id="CS1", material_id="M"),
        ])
    stub = _GridStub()
    ModelBuilder(stub, model)._grid()
    xs, ys = stub.grid
    assert xs == pytest.approx([0.0, 5.0])
    assert ys == pytest.approx([0.0, 4.0])
    assert all(abs(x + 1.22) > 0.01 for x in xs)   # wall ordinate excluded


def test_grid_merges_close_column_nodes():
    model = StructuralModel(
        joints=[
            Joint(id="J1", x=0.0, y=0.0, z=0.0),
            Joint(id="J2", x=5.0, y=0.03, z=0.0),   # 30 mm eccentricity pair
            Joint(id="J3", x=5.0, y=4.0, z=0.0),
            Joint(id="J4", x=0.0, y=4.0, z=0.0),
        ],
        frames=[
            FrameMember(id="C1", kind="column", start="J1", end="J4",
                        section_id="CS1", material_id="M"),
            FrameMember(id="C2", kind="column", start="J2", end="J3",
                        section_id="CS1", material_id="M"),
        ])
    stub = _GridStub()
    ModelBuilder(stub, model)._grid()
    assert len(stub.grid[1]) == 2                 # one Y cluster, not three


def test_grid_falls_back_to_all_joints_without_columns():
    model = StructuralModel(
        joints=[
            Joint(id="J1", x=0.0, y=0.0, z=0.0),
            Joint(id="J2", x=6.0, y=3.0, z=0.0),
        ],
        frames=[
            FrameMember(id="B1", kind="beam", start="J1", end="J2",
                        section_id="CS2", material_id="M"),
        ])
    stub = _GridStub()
    ModelBuilder(stub, model)._grid()
    xs, ys = stub.grid
    assert xs == pytest.approx([0.0, 6.0])
    assert ys == pytest.approx([0.0, 3.0])
