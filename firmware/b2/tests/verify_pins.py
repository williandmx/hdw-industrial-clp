"""Compare implementation pins and STM32 part numbers with an exported KiCad netlist."""

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

base = Path(__file__).resolve().parents[1]
tree = ET.parse(sys.argv[1])
pins = re.findall(r"(\w+)\{GPIO([A-E]),(\d+)\}", (base / "src/board.hpp").read_text())
(mcu,) = [
    node.get("ref")
    for node in tree.findall(".//components/comp")
    if node.findtext("value") == "STM32H563VIT6"
]
nets = {
    net.get("name", "").strip("/"): (node.get("pinfunction"), node.get("pin"))
    for net in tree.findall(".//nets/net")
    for node in net.findall("node")
    if node.get("ref") == mcu
}
# LQFP100 positions from the H563VITx pinout. SWD remains at the reset AF.
expected = {
    "run": ("RUN", 87),
    "ready": ("READY", 36),
    "fault": ("FAULT", 69),
    "holder": ("HOLDER", 65),
    "end": ("END", 37),
    "arm": ("ARM", 84),
    "piece": ("PIECE", 30),
    "reject": ("REJECT", 23),
    "qrTx": ("QR_TX", 78),
    "qrRx": ("QR_RX", 79),
    "nfcTx": ("NFC_TX", 63),
    "nfcRx": ("NFC_RX", 64),
    "modemTx": ("MODEM_TX", 80),
    "modemRx": ("MODEM_RX", 83),
    "rtcScl": ("RTC_SCL", 47),
    "rtcSda": ("RTC_SDA", 51),
    "sck": ("SCK_SRC", 43),
    "miso": ("LOG_MISO", 44),
    "mosi": ("LOG_MOSI", 45),
    "framCs": ("LOG_CS_N", 95),
    "flashCs": ("NOR_CS_N", 96),
    "permit": ("PERMIT_REQUEST", 17),
    "alarm": ("ALARM_REQUEST", 18),
    "runOk": ("MCU_RUN_OK", 16),
    "coil": ("COIL_RAIL_OK", 85),
    "field": ("FIELD_RAIL_OK", 58),
    "logic": ("LOGIC_RAIL_OK", 61),
    "aux": ("AUX_RAIL_OK", 62),
    "k1": ("K1_FB", 59),
    "k2": ("K2_FB", 60),
    "wd": ("WD_HEARTBEAT", 38),
    "wdFault": ("WD_FAULT", 88),
}
if len(pins) != len(expected) or {a for a, _, _ in pins} != expected.keys():
    raise SystemExit("Undeclared/missing firmware signal")
if len({(port, bit) for _, port, bit in pins}) != len(pins):
    raise SystemExit("Overlapping GPIO")
for key, port, bit in pins:
    net_name, pad = expected[key]
    if nets.get(net_name) != (f"P{port}{bit}", str(pad)):
        raise SystemExit(f"KiCad mismatch at {net_name} on {mcu}")
for net_name, net in {"SWDIO": ("PA13", "72"), "SWCLK": ("PA14", "76")}.items():
    if nets.get(net_name) != net:
        raise SystemExit(f"SWD conflict on {mcu}")
print(f"{mcu} STM32H563VIT6 matched 32 firmware GPIOs and 2 SWD pins")
