"""Check the B2 mechanical release without needing the CAD kernel in CI."""

import math
import re
from pathlib import Path
from zipfile import ZipFile

from mechanical.b2 import design, mesh

ROOT = Path(__file__).resolve().parents[2]


def test_footprints_match_enclosure() -> None:
    pcb = (ROOT / "hardware/b2/HDW-B2.kicad_pcb").read_text()
    pos = {}
    for block in pcb.split('\n\t(footprint "')[1:]:
        ref = re.search(r'\(property "Reference" "([^"]+)"', block)
        loc = re.search(r"\(at ([0-9.-]+) ([0-9.-]+)(?: ([0-9.-]+))?\)", block)
        assert ref and loc
        x, y, angle = loc.groups()
        pos[ref[1]] = (
            round(float(x) - 55, 4),
            round(float(y) - 25, 4),
            float(angle or 0),
        )
    assert len(pos) == 227
    for i, pt in enumerate(design.HOLES, 1):
        assert pos[f"H{i}"][:2] == pt
    for i, y in enumerate(design.LEFT, 1):
        assert pos[f"J{i}"] == (6, round(y - 2.54, 4), -90)
    for i, y in enumerate(design.JST, 14):
        assert pos[f"J{i}"] == (171, y - 3.75, -90)
    assert pos["J11"] == (round(design.POWER - 2.54, 4), 154, 0)
    assert design.HEIGHT - design.ROOF - 3 - design.BOARD_TOP > 27.5
    assert (
        min(b - a for a, b in zip(design.LEFT, design.LEFT[1:])) - design.FIELD_SLOT
        >= 1.8
    )
    assert len(design.RAIL) == 4
    assert sorted({y for x, y in design.RAIL}) == [80 - 29.75 / 2, 80 + 29.75 / 2]


def test_print_files_are_closed_and_aligned() -> None:
    for name, size in {
        "base": (208, 192, 29.6),
        "lid": (208, 192, 30),
        "gauge": (56, 12, 9),
    }.items():
        stl = ROOT / f"mechanical/b2/print/{name}.stl"
        points, _ = mesh.read_mesh(stl)
        for expected, axis in zip(size, zip(*points, strict=True), strict=True):
            assert math.isclose(min(axis), 0, abs_tol=0.001)
            assert math.isclose(max(axis), expected, abs_tol=0.001)
        with ZipFile(stl.with_suffix(".3mf")) as package:
            assert package.testzip() is None
            assert package.read("3D/3dmodel.model") == mesh.encode(stl)
