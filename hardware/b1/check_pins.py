"""Compare the exported schematic against the B1 field and controller pin contract."""

import sys
from pathlib import Path
from xml.etree import ElementTree


def check(path: Path) -> None:
    """Require expected pin membership even when PCB and schematic change together."""
    tree = ElementTree.parse(path)
    nets = {
        net.attrib["name"]: {
            f"{node.attrib['ref']}.{node.attrib['pin']}" for node in net.findall("node")
        }
        for net in tree.findall("nets/net")
    }

    def expect(name: str, *pins: str, exact: bool = False) -> None:
        actual = nets.get(f"/{name}", set())
        if not set(pins) <= actual or (exact and set(pins) != actual):
            raise ValueError(f"{name}: expected {pins}, got {sorted(actual)}")

    for i, signal in enumerate(
        ["RUN", "READY", "FAULT", "HOLDER", "PIECE", "REJECT", "END", "ARM"], 1
    ):
        expect(signal + "_P", f"J{i}.1", f"R{i}.1", exact=True)
        expect(
            signal + "_M", f"J{i}.2", f"U{i}.2", f"D{i}.2", f"R{i + 16}.2", exact=True
        )
        expect(
            signal + "_LED",
            f"U{i}.1",
            f"D{i}.1",
            f"R{i + 8}.2",
            f"R{i + 16}.1",
            exact=True,
        )
        expect(
            signal + "_N",
            f"J12.{i + 3}",
            f"U{i}.4",
            f"C{i}.1",
            f"R{i + 24}.2",
            exact=True,
        )
        expect("VDD", "J12.1", f"R{i + 24}.1")
        expect("GND", f"U{i}.3", f"C{i}.2")

    for i, signal in enumerate(("PERMIT", "ALARM"), 1):
        expect(signal, f"J12.{18 + i}", f"R{32 + i}.2", exact=True)
        expect(signal + "_G", f"Q{i}.1", f"R{32 + i}.1", f"R{34 + i}.1", exact=True)
        expect(signal + "_D", f"Q{i}.3", f"D{i + 10}.2", f"K{i}.2", exact=True)
        expect(signal + "_A", f"J{i + 8}.1", f"K{i}.10", exact=True)
        expect(signal + "_B", f"J{i + 8}.2", f"K{i}.5", f"K{i}.6", exact=True)
        expect("GND", f"R{i + 34}.2", f"Q{i}.2")
    expect("COIL5", "JP1.1", "K1.9", "K2.9", "D11.1", "D12.1", exact=True)
    expect("REG5", "JP1.2", "JP2.2", "PS1.3")
    expect("SYS5", "JP2.1", "J12.21", exact=True)
    expect("VIN", "J11.1", "F1.2", exact=True)
    expect("FUSED", "F1.1", "D9.2", exact=True)
    expect("VPROT", "D9.1", "D10.1", "PS1.1", "PS2.1", "C17.1")
    expect("GND", "J11.2", "PS1.2", "PS2.2", "J12.22", "J13.1", "J13.21", "J13.22")
    for i, signal in enumerate(
        ["QR_TX", "QR_RX", "NFC_TX", "NFC_RX", "WAN_TX", "WAN_RX", "SDA", "SCL"]
    ):
        port = f"J{14 + i // 2}"
        pin = (4, 5, 6, 7, 8, 9, 17, 18)[i]
        expect(signal, f"J13.{pin}", f"R{37 + i}.1")
        expect(signal + "_IO", f"R{37 + i}.2", f"{port}.{i % 2 + 1}", exact=True)
        expect("AUX3V3", "PS2.3", f"{port}.3")
        expect("GND", f"{port}.4")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
