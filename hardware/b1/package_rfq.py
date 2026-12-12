"""Check the B1.1 assembly counts, total each order size and seal a clean RFQ."""

import csv
import hashlib
import re
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def rows(file: Path) -> list[dict[str, str]]:
    """Read the UTF-8 CSV records without coercing part numbers."""
    with file.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def validate(ok: bool, message: str) -> None:
    """Stop on an invalid quote artifact, including under optimized Python."""
    if not ok:
        raise ValueError(message)


def bill(root: Path) -> None:
    """Validate every fitted reference against the board, including its value."""
    assembly = root / "assembly"
    all_parts = rows(assembly / "all.csv")
    smt = rows(assembly / "smt.csv")
    fitted = {part["Ref"]: part["Val"] for part in all_parts}
    chips = {part["Ref"] for part in smt}
    validate(len(all_parts) == len(fitted) == 115, "Expected 115 placements")
    validate(len(smt) == len(chips) == 81, "Expected 81 SMT placements")
    validate(all(part in all_parts for part in smt), "SMT placement mismatch")
    validate(all(part["Side"] == "top" for part in all_parts), "Check sides")
    grouped = rows(root.parent / "grouped.csv")
    seen: set[str] = set()
    for part in grouped:
        refs = part["References"].split()
        count = int(part["PerBoard"])
        validate(bool(part["Manufacturer"] and part["MPN"]), "Missing part identity")
        validate(len(set(refs)) == len(refs) == count, "Reference count mismatch")
        validate(seen.isdisjoint(refs), "Repeated reference")
        seen.update(refs)
        validate(all(fitted.get(r) == part["Value"] for r in refs), "Value mismatch")
        validate(len({r in chips for r in refs}) == 1, "Mixed placement technologies")
        part["Mount"] = "SMT" if refs[0] in chips else "THT"
        for size in (5, 25, 100):
            part[f"Qty{size}"] = str(size * count)
        for column in ("UnitPrice", "Currency", "MOQ", "LeadDays", "SupplierNotes"):
            part[column] = ""
    validate(set(fitted) == seen, "Missing or unexpected placements")
    with (assembly / "BOM-100.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(grouped[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(grouped)


def check_tabs(parts: list[dict[str, str]], drills: str) -> None:
    """Require all four routed slots at manufacturer offsets from each pin 1."""
    # The position CSV and Excellon files both have +Y up, opposite KiCad's top view.
    routes = re.findall(
        r"G00X([-\d.]+)Y([-\d.]+)\s+M15\s+G01X([-\d.]+)Y([-\d.]+)\s+M16",
        drills,
    )
    actual = {tuple(round(float(coord), 3) for coord in route) for route in routes}
    expected = set()
    for part in parts:
        if part["Ref"] in ("PS1", "PS2"):
            validate(float(part["Rot"]) == 0, "Recheck rotated converter slot offsets")
            center = float(part["PosY"]) - 1.1
            for dx in (-3.21, 8.29):
                x = round(float(part["PosX"]) + dx, 3)
                expected.add((x, round(center + 0.95, 3), x, round(center - 0.95, 3)))
    validate(len(expected) == 4 and actual == expected, "Converter case tab alignment")


def pack(root: Path) -> None:
    """Fail before replacing a previous package if any B1 export is incomplete."""
    fab = root / "fabrication"
    drills = (fab / "HDW-B1-NPTH.drl").read_text()
    validate(drills.count("M15") == 4, "Missing isolated case slots")
    validate("C3.200" in drills and "C1.900" in drills, "Incorrect NPTH tools")
    validate(len(list(fab.glob("*.gbr"))) == 9, "Expected nine Gerber layers")
    validate((fab / "HDW-B1-PTH.drl").stat().st_size > 0, "Missing PTH drill")
    bill(root)
    check_tabs(rows(root / "assembly" / "all.csv"), drills)
    published = Path(__file__).with_name("BOM-100.csv")
    validate(
        rows(root / "assembly" / "BOM-100.csv") == rows(published),
        "Reconcile the published BOM-100.csv with the current KiCad design",
    )
    files = sorted(p for p in root.rglob("*") if p.is_file())
    manifest = root / "SHA256SUMS"
    with manifest.open("w", encoding="ascii") as stream:
        for path in files:
            data = path.read_bytes()
            validate(bool(data), f"Empty export {path.name}")
            stream.write(
                f"{hashlib.sha256(data).hexdigest()}  {path.relative_to(root)}\n"
            )
    target = root.parent / f"{root.name}.zip"
    with ZipFile(target, "w", ZIP_DEFLATED) as archive:
        for path in [*files, manifest]:
            archive.write(path, path.relative_to(root))
    with ZipFile(target) as archive:
        validate(archive.testzip() is None, "Corrupt archive")
    target.replace(Path("build") / target.name)


if __name__ == "__main__":
    pack(Path(sys.argv[1]))
