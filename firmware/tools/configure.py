"""Build a local per-station policy without storing plaintext reader values in firmware."""

import argparse
import csv
import hashlib
import os
import re
import tempfile
from pathlib import Path

HEADER = Path(__file__).resolve().parents[1] / "include/config.local.h"
FIELDS = ["uid", "ticket", "person", "order", "start", "until"]


def number(raw: str, maximum: int = 0xFFFFFFFF) -> int:
    """Accept canonical, nonzero decimal fields in the wire range."""
    if not re.fullmatch(r"[1-9][0-9]{0,9}", raw) or int(raw) > maximum:
        raise ValueError("invalid number")
    return int(raw)


def digest(data: bytes) -> str:
    """Match the SHA-256 lookup key used by the embedded reader."""
    return hashlib.sha256(data).hexdigest()


def render(source: Path, station: str, epoch: str, contacts: bool, radio: bool) -> str:
    """Reject ambiguous mappings and return a local C++ header."""
    lines = [
        "// Local provisioning. Keep this file and derived images private.",
        f"constexpr uint8_t stationId = {number(station, 25)};",
        f"constexpr uint32_t streamEpoch = {number(epoch)}u;",
        f"constexpr bool allowContacts = {str(contacts).lower()};",
        f"constexpr bool allowRadio = {str(radio).lower()};",
        "constexpr Rule rules[] = {",
    ]
    people: dict[str, int] = {}
    orders: dict[str, int] = {}
    with source.open(encoding="ascii", newline="") as handle:
        rows = csv.reader(handle, strict=True)
        if next(rows, None) != FIELDS:
            raise ValueError("invalid header")
        for index, row in enumerate(rows, 1):
            if len(row) != len(FIELDS) or index > 256:
                raise ValueError("invalid catalog dimensions")
            uid, ticket, raw_person, raw_order, raw_start, raw_until = row
            person, order = number(raw_person), number(raw_order)
            start, until = number(raw_start), number(raw_until)
            if start < 946684800 or until > 4102444800 or start >= until:
                raise ValueError("invalid UTC window")
            if not re.fullmatch(r"[0-9A-F]{8}|[0-9A-F]{14}|[0-9A-F]{20}", uid):
                raise ValueError("invalid UID")
            if not re.fullmatch(r"WO1-[0-9A-F]{32}", ticket):
                raise ValueError("invalid ticket")
            for mapping, key, value in ((people, uid, person), (orders, ticket, order)):
                if (
                    mapping.setdefault(key, value) != value
                    or list(mapping.values()).count(value) != 1
                ):
                    raise ValueError("ambiguous mapping")
            badge = digest(bytes.fromhex(uid))
            work = digest(ticket.encode("ascii"))
            lines.append(
                f'  {{"{badge}", "{work}", {person}u, {order}u, {start}u, {until}u}},'
            )
    if not people:
        raise ValueError("empty catalog")
    return "\n".join([*lines, "};", ""])


def main() -> None:
    """Generate only the ignored header and default to locked contacts and silent RF."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("--station", required=True)
    parser.add_argument("--epoch", required=True)
    parser.add_argument("--dummy-contacts", action="store_true")
    parser.add_argument("--radio", action="store_true")
    args = parser.parse_args()
    try:
        content = render(
            args.catalog, args.station, args.epoch, args.dummy_contacts, args.radio
        )
    except (csv.Error, OSError, ValueError):
        parser.error(
            "Provisioning rejected. Check CSV syntax, mappings, ranges and file access."
        )
    with tempfile.NamedTemporaryFile("w", dir=HEADER.parent, delete=False) as handle:
        handle.write(content)
    os.replace(handle.name, HEADER)


if __name__ == "__main__":
    main()
