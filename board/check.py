"""Check the proposed A0 assembly against its fixed pinout and Linux bench."""

import argparse
import csv
import logging
import tomllib
from pathlib import Path
from typing import Any, TextIO

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "board/a0.toml"

# Allowed allocation for this revision only, from ST DS10693 tables 10 and 11.
# Packages with more pins have different pad numbers and available functions.
PADS = {
    "PA0": 14, "PA1": 15, "PA2": 16, "PA3": 17, "PA4": 20, "PA5": 21,
    "PA6": 22, "PA7": 23, "PA8": 41, "PA9": 42, "PA10": 43, "PA13": 46, "PA14": 49,
    "PB0": 26, "PB1": 27, "PB5": 57, "PB6": 58, "PB7": 59, "PB8": 61, "PB9": 62,
    "PB10": 29, "PB12": 33, "PB13": 34, "PB14": 35, "PB15": 36,
    "PC0": 8, "PC1": 9, "PC2": 10, "PC4": 24, "PC5": 25, "PC6": 37, "PC7": 38,
    "PC8": 39, "PC9": 40, "PC10": 51, "PC11": 52, "PC12": 53, "PD2": 54,
}
# Each row gives the alternate function, direction, and accepted signal assignments.
GROUPS = [
    ("AF7", "out", "USART1_TX:PA9 USART2_TX:PA2 USART3_TX:PC10"),
    ("AF7", "in", "USART1_RX:PA10 USART2_RX:PA3 USART3_RX:PC11"),
    ("AF8", "out", "UART4_TX:PA0 USART6_TX:PC6"),
    ("AF8", "in", "UART4_RX:PA1 USART6_RX:PC7"),
    ("AF5", "out", "SPI1_SCK:PA5 SPI1_MOSI:PA7 SPI2_SCK:PB13 SPI2_MOSI:PB15"),
    ("AF5", "in", "SPI1_MISO:PA6 SPI2_MISO:PB14"),
    ("AF4", "io-od", "I2C1_SCL:PB8 I2C1_SDA:PB9 I2C3_SCL:PA8 I2C3_SDA:PC9"),
    ("AF0", "io", "SWDIO:PA13"),
    ("AF0", "in", "SWCLK:PA14"),
    ("GPIO", "in", "PFAIL_N:PC4 NFC_BUSY:PC0 NFC_IRQ:PC1"),
    ("GPIO", "out-od", "SAM_RST_N:PB7 RADIO_RST_N:PD2"),
    ("GPIO", "out", "PLC_DIR:PB0 AUX_DIR:PB1 NFC_CS_N:PA4 NFC_RST_N:PC2 WDI:PC5"),
    ("GPIO", "out", "NOR_CS_N:PB12 FRAM_CS_N:PB6 LED_LINK:PC8 LED_CARD:PC12"),
    ("GPIO", "out", "LED_FAULT:PB5 BUZZER:PB10"),
]


def _read(path: Path) -> dict[str, Any]:
    with path.open("rb") as stream:
        return tomllib.load(stream)


def _expect(name: str, actual: Any, expected: Any) -> None:
    if type(actual) is not type(expected) or actual != expected:
        raise ValueError(f"{name} must match {expected!r}")


def _pins(pins: dict[str, list[Any]], j5: list[str], parts: dict[str, str]) -> None:
    assignments = {}
    targets = {}
    for af, direction, group in GROUPS:
        for pair in group.split():
            net, pin = pair.split(":")
            assignments[net] = [pin, PADS[pin], af, direction]
    _expect("signal names", sorted(pins), sorted(assignments))
    for net, row in pins.items():
        _expect(net, row[:4], assignments[net])
        if len(row) != 5 or not isinstance(row[4], str) or not row[4].strip():
            raise ValueError(f"invalid endpoint for {net}")
        if net in {"USART3_TX", "USART3_RX", "AUX_DIR"}:
            _expect(net, row[4], "DNP")
            continue
        for endpoint in row[4].split():
            ref, _, contact = endpoint.partition(".")
            if ref not in parts or not contact or endpoint in targets:
                raise ValueError(f"unknown or duplicated endpoint on {net}")
            targets[endpoint] = net
    for pos, net in enumerate(j5, 1):
        if net not in {"SW_3V3", "GND"}:
            _expect(f"J5 pin {pos}", targets.get(f"J5.{pos}"), net)
    for contact, net in {
        "U2.D": "USART1_TX", "U2.R": "USART1_RX", "U2.DE": "PLC_DIR", "U2.RE_N": "PLC_DIR",
        "U4.9": "USART6_TX", "U4.10": "USART6_RX", "U4.17": "RADIO_RST_N",
        "U6.29": "I2C3_SCL", "U6.5": "I2C3_SDA", "U6.22": "SAM_RST_N",
        "U8.CS_N": "FRAM_CS_N", "U9.CS_N": "NOR_CS_N",
    }.items():
        _expect(contact, targets.get(contact), net)


def _registers(rtu: dict[str, Any]) -> None:
    with (ROOT / "docs/registers.csv").open() as stream:
        coverage: dict[int, list[int]] = {3: [], 16: []}
        for row in csv.DictReader(stream):
            start, count = int(row["offset"]), int(row["words"])
            _expect("register version", int(row["version"]), rtu["version"])
            _expect("word width", count, {"u16": 1, "u32": 2, "u64": 4}[row["type"]])
            coverage[int(row["function"])].extend(range(start, start + count))
    for key in ("read", "write"):
        function, start, words = rtu[key]
        _expect(key, coverage[function], list(range(start, start + words)))


def _radio(radio: dict[str, Any], bench: dict[str, Any]) -> None:
    for key in ("region", "channels", "uplink_port", "receipt_port"):
        _expect(f"radio.{key}", radio[key], bench[key])
    server = _read(ROOT / "lab/config/chirpstack.toml")
    region, = server["regions"]
    network = region["network"]
    _expect("enabled regions", server["network"]["enabled_regions"], [radio["region"]])
    _expect("server region", region["id"], radio["region"])
    _expect("uplink channels", network["enabled_uplink_channels"], radio["channels"])
    for key in ("min_dr", "max_dr"):
        _expect(key, network[key], radio[key])
    gateway = _read(ROOT / "lab/config/bridge.toml")["backend"]["basic_station"]
    _expect("gateway region", gateway["region"], "AU915")
    concentrator, = gateway["concentrators"]
    frequencies = [915_200_000 + channel * 200_000 for channel in radio["channels"][:-1]]
    _expect("gateway frequencies", concentrator["multi_sf"]["frequencies"], frequencies)
    _expect("gateway wide channel", concentrator["lora_std"],
            {"frequency": 917_500_000, "bandwidth": 500_000, "spreading_factor": 8})


def validate(profile: dict[str, Any]) -> None:
    """Check a decoded A0 profile and linked repository artifacts without hardware."""
    with (ROOT / "docs/components.csv").open() as stream:
        parts = {r["reference"]: r["candidate"] for r in csv.DictReader(stream)}
    _expect("board", [profile[k] for k in ("schema", "revision", "mcu", "package")],
            [1, "A0", "STM32F446RET6", "LQFP64"])
    _expect("BOM U1", parts["U1"], profile["mcu"])
    _expect("BOM U4", parts["U4"], "Wio-E5-HF")
    _expect("interfaces", profile["interfaces"], {
        "J3": "unpopulated", "J6": "reserved", "J7": "indicators", "J8": "restricted_service",
        "J9": "reserved", "J10": "RF_50_ohm", "S1": "PLC_I0_NO",
    })
    _expect("connectors", profile["connectors"], {
        "J1": ["VIN_POS", "VIN_NEG"],
        "J2": ["D1_POS", "D0_NEG", "ISO_PLC_COM", "SHIELD"],
        "J4": ["QR_TX", "QR_RX", "ISO_QR_COM", "SHIELD"],
        "J5": ["SW_3V3", "GND", "SPI1_SCK", "GND", "SPI1_MOSI", "SPI1_MISO", "NFC_CS_N", "NFC_BUSY", "NFC_IRQ", "NFC_RST_N"],
    })
    _pins(profile["pins"], profile["connectors"]["J5"], parts)
    _expect("serial", profile["serial"], {
        "USART1": ["RS485_RTU_SERVER", 19200, "8E1"], "UART4": ["RS232_QR", 9600, "8N1"],
        "USART6": ["WIO_E5_AT", 9600, "8N1"], "USART2": "service_disabled", "USART3": "unpopulated",
    })
    _expect("spi", profile["spi"], {bus: [0, 1_000_000, "MSB"] for bus in ("SPI1", "SPI2")})
    _expect("rtu", profile["rtu"], {
        "version": 1, "read": [3, 0, 20], "write": [16, 100, 20], "max_gap_ns": 859_375,
        "min_silence_ns": 2_010_000, "response_limit_ms": 100, "poll_ms": 250,
    })
    _registers(profile["rtu"])
    _expect("badge", profile["badge"],
            {"challenge_ms": 250, "timeout_ms": 1000, "refresh_ms": 500, "lease_ms": 1500})
    _expect("QR", profile["qr"],
            {"prefix": "WO1-", "suffix_byte": 13, "record_bytes": 37, "timeout_ms": 500})
    storage = profile["storage"]
    _expect("storage", storage, {
        "fram_kib": 256, "nor_mib": 16, "journal_mib": 12, "slot_bytes": 512, "hold_up_target_ms": 100,
    })
    bench = _read(ROOT / "profiles/bench.toml")
    if not 16_000 <= bench["journal_limit"] <= storage["journal_mib"] * 2**20 // storage["slot_bytes"]:
        raise ValueError("bench journal exceeds A0 capacity or misses minimum target")
    _expect("radio", profile["radio"], {
        "region": "au915_1", "channels": [*range(8, 16), 65], "activation": "OTAA", "class": "A",
        "adr": True, "min_dr": 3, "max_dr": 5, "uplink_port": 10, "uplink_bytes": 32,
        "receipt_port": 11, "receipt_bytes": 10,
    })
    _radio(profile["radio"], bench)


def export_csv(profile: dict[str, Any], output: TextIO) -> None:
    """Write a pad-ordered logical cross-reference for a validated profile."""
    writer = csv.writer(output)
    writer.writerow(["net", "gpio", "pad", "function", "direction", "destinations"])
    for name, fields in sorted(profile["pins"].items(), key=lambda item: item[1][1]):
        writer.writerow([name, *fields])


def main() -> None:
    """Check the repository profile and optionally write an ignored CSV."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", action="store_true", help="write build/a0-nets.csv")
    args = parser.parse_args()
    try:
        profile = _read(PROFILE)
        validate(profile)
        if args.csv:
            path = ROOT / "build/a0-nets.csv"
            path.parent.mkdir(exist_ok=True)
            with path.open("w", newline="") as stream:
                export_csv(profile, stream)
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.error(str(exc))
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger(__name__).info("A0: %d signals checked against the station bench.", len(profile["pins"]))


if __name__ == "__main__":
    main()
