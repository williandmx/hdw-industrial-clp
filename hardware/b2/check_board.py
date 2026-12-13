"""Match the 100-unit quote, signal chain and MCU rails to a fresh KiCad export."""

import csv
import sys
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def check(path: Path) -> None:
    tree = ElementTree.parse(path)
    parts = {node.attrib["ref"]: node for node in tree.findall("components/comp")}
    pads = {
        (node.attrib["ref"], node.attrib["pin"]): net.attrib["name"].lstrip("/")
        for net in tree.findall("nets/net")
        for node in net.findall("node")
    }
    quoted: set[str] = set()
    with Path(__file__).with_name("BOM-100.csv").open() as source:
        for row in csv.DictReader(source):
            refs = row["references"].split()
            require(int(row["per_board"]) == len(refs), row["mpn"])
            require(int(row["qty_100"]) == len(refs) * 100, row["mpn"])
            require(Decimal(row["usd_each"]) > 0, row["mpn"])
            for ref in refs:
                require(ref not in quoted, f"Repeated part {ref}")
                quoted.add(ref)
                comp = parts[ref]
                for key, xml in (
                    ("mpn", "fields/field[@name='MPN']"),
                    ("manufacturer", "fields/field[@name='Manufacturer']"),
                    ("footprint", "footprint"),
                    ("value", "value"),
                ):
                    require(row[key] == comp.findtext(xml), f"{ref} {key}")
    required = set(parts) - {"H1", "H2", "H3", "H4"}
    require(quoted == required, str(quoted ^ required))

    def pin(ref: str, number: int, wanted: str) -> None:
        net = pads.get((ref, str(number)), "")
        require(net == wanted, f"{ref}.{number} is {net}, expected {wanted}")

    def links(ref: str, order: str) -> None:
        for number, wanted in enumerate(order.split(), 1):
            pin(ref, number, wanted)

    for pad in [6, 11, 21, 22, 28, 50, 73, 75, 100]:
        pin("U9", pad, "+3V3")
    for pad in [10, 19, 20, 27, 49, 74, 99]:
        pin("U9", pad, "GND")
    for pad in [48, 98]:
        pin("U9", pad, "VCAP")
    for ref in ["C27", "C28"]:
        links(ref, "VCAP GND")
    require(list(pads.values()).count("VCAP") == 4, "Core regulator has external load")
    pin("U9", 94, "BOOT0")
    links("R17", "BOOT0 GND")
    links("J12", "+3V3 SWDIO GND SWCLK GND NRST")
    links("U10", "LOG_CS_N LOG_MISO +3V3 GND LOG_MOSI LOG_SCK +3V3 +3V3")
    links("U11", "NOR_CS_N LOG_MISO +3V3 GND LOG_MOSI LOG_SCK +3V3 +3V3")
    links("R18", "LOG_CS_N +3V3")
    links("R19", "NOR_CS_N +3V3")
    links("R20", "SCK_SRC LOG_SCK")

    for i, name in enumerate(["RUN", "READY", "FAULT", "HOLDER", "PIECE", "REJECT", "END", "ARM"], 1):
        links(f"J{i}", f"{name}_P {name}_M")
        links(f"R{i}", f"{name}_P {name}_S")
        links(f"R{i + 8}", f"{name}_S {name}_I")
        for ref in [f"C{i}", f"D{i}"]:
            links(ref, f"{name}_S {name}_M")
        links(f"U{i}", f"+3V3 +3V3 {name} GND")
        for pad, suffix in enumerate(["M", "I", "S"], 6):
            pin(f"U{i}", pad, f"{name}_{suffix}")
        links(f"C{i + 8}", "+3V3 GND")
        for suffix, count in {"P": 2, "M": 4, "I": 2, "S": 5}.items():
            require(list(pads.values()).count(f"{name}_{suffix}") == count, name)

    links("D14", "VFM +5V")
    for i, n in enumerate(["QR", "NFC", "MODEM", "RTC"]):
        links(f"J{i + 14}", f"{n}_A {n}_B {n}_V GND")
        links(f"D{i + 10}", f"{n}_A {n}_B GND")
        rail = "VFM" if n == "MODEM" else "+3V3"
        links(f"F{i + 1}", f"{rail} {n}_V")
        if n != "RTC":
            links(f"U{i + 12}", f"{n}_TX GND {n}_LP {n}_RX +3V3 {n}_DRV")
            links(f"R{i + 21}", f"{n}_DRV {n}_A")
            links(f"R{i + 24}", f"{n}_LP {n}_B")
            links(f"R{i + 27}", f"{n}_TX +3V3")
            links(f"R{i + 30}", f"{n}_B +3V3")
    links("R33", "RTC_SDA RTC_A")
    links("R34", "RTC_SCL RTC_B")
    links("R35", "RTC_SDA +3V3")
    links("R36", "RTC_SCL +3V3")
    print(f"Validated {len(quoted)} parts, MCU rails, SPI, 8 inputs and 4 port chains")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
