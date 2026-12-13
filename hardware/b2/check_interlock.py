"""Verify the KiCad XML netlist and exercise the B2 digital inhibit offline.

This checker only models ideal logic levels and qualified edges. It does not
model contact mechanics, analog faults, propagation time or motion safety.
"""

import sys
from itertools import product
from pathlib import Path
from xml.etree import ElementTree


def check(path: Path) -> None:
    """Compare the exported nets to pad contracts and test the reachable gates."""
    tree = ElementTree.parse(path)
    parts = {
        c.attrib["ref"]: c.findtext("fields/field[@name='MPN']")
        for c in tree.findall("components/comp")
    }
    links = {
        n.attrib["name"].removeprefix("/"): {
            f"{p.attrib['ref']}.{p.attrib['pin']}" for p in n.findall("node")
        }
        for n in tree.findall("nets/net")
    }
    pads = {pin: net for net, pins in links.items() for pin in pins}

    def require(test: bool, message: str) -> None:
        if not test:
            raise ValueError(message)

    def part(ref: str, mpn: str, sequence: str) -> None:
        require(parts.get(ref) == mpn, f"Unexpected {ref} order code")
        for i, net in enumerate(sequence.split(), 1):
            pin = f"{ref}.{i}"
            actual = pads.get(pin, "")
            if net == "-":
                require(
                    actual.startswith("unconnected-") and len(links[actual]) == 1, pin
                )
            else:
                require(actual == net, f"{pin} should be {net}, found {actual}")

    part(
        "U100",
        "TPS26600PWPR",
        "RAW24 RAW24 UV_SET - OV_SET - - GND GND - ILIM_SET SLEW - FIELD_PG VSTORE VSTORE GND",
    )
    part("U101", "TPS3808G33DBVR", "NRST GND +3V3 - +3V3 +3V3")
    part("U102", "TPS3808G50DBVR", "COIL_PG GND +3V3 - COIL5 +3V3")
    part("U103", "TPS3808G50DBVR", "AUX_PG GND +3V3 - +5V +3V3")
    part("U104", "TPS3808G01DBVR", "FIELD_PG GND +3V3 - FIELD_SENSE +3V3")
    part(
        "U105",
        "TPS3430WDRCR",
        "+3V3 WD_SET GND - GND +3V3 WD_HEARTBEAT WDO_N - +3V3 GND",
    )
    part(
        "U106",
        "SN74HCS21PWR",
        "NRST FIELD_PG - AUX_PG COIL_PG RAILS_OK GND ACK_VALID REQUESTS_LOW FEEDBACK_LOW - WD_SEEN CHAIN_OK +3V3",
    )
    part(
        "U107",
        "SN74HCS02PWR",
        "REQUESTS_LOW PERMIT_REQUEST ALARM_REQUEST FEEDBACK_LOW K1_AUX K2_AUX GND WD_HEARTBEAT WD_HEARTBEAT WDI_FALL GND GND - +3V3",
    )
    part(
        "U108",
        "SN74HCS74PWR",
        "STABLE_N +3V3 WDI_FALL +3V3 WD_SEEN - GND WD_NQ LATCH_ON +3V3 REARM_EDGE ACK_VALID CHAIN_OK +3V3",
    )
    part(
        "U109",
        "SN74HCS08PWR",
        "RAILS_OK WDO_N POWER_WD_OK POWER_WD_OK MCU_RUN_OK CHAIN_OK GND ALARM_GATE ALARM_REQUEST LATCH_ON PERMIT_GATE PERMIT_REQUEST LATCH_ON +3V3",
    )
    part("U110", "TPS3808G33DBVR", "STABLE_N GND CHAIN_OK REARM_DELAY +3V3 +3V3")
    part("U111", "TPS3808G33DBVR", "HIGH_EN GND COIL5 - +3V3 COIL5")
    part("Q100", "AO3401A", "P_GATE COIL5 COIL_SW")
    part("Q101", "AO3400A", "HIGH_EN GND P_GATE")
    part("JP1", "61300211121", "COIL5 +5V")
    part("SW100", "B3F-1000", "+3V3 REARM_KEY")
    part("F100", "0468002.NR", "FUSED24 IN24")
    part("D100", "SMCJ30CA", "FUSED24 GND")
    part("D101", "S3M-13-F", "RECT24 FUSED24")
    part("FB100", "BLM31PG121SN1L", "RAW24 RECT24")
    part("C104", "EEU-FR1H102", "VSTORE GND")
    part("PS100", "TSR 1-4850WI", "PS100_IN GND +5V")
    part("PS101", "TSR 1-4833WI", "PS101_IN GND +3V3")
    for index in (100, 101):
        part(f"F{index + 1}", "0468001.NR", f"VSTORE PS{index}_IN")
    for i, control in enumerate(("PERMIT", "ALARM")):
        relay = f"K{i + 1}"
        require(parts[relay] == "G5V-2-H1-DC5", relay)
        # Omron G5V-2 drawing, bottom view. Pole 2 is diagnostic only.
        for pin, net in {
            1: "COIL_SW",
            4: control + "_COM",
            8: control + "_NO",
            9: relay + "_AUX",
            13: "+3V3",
            16: control + "_SINK",
        }.items():
            require(pads[f"{relay}.{pin}"] == net, f"{relay}.{pin}")
        for pin in (6, 11):
            net = pads[f"{relay}.{pin}"]
            require(
                net.startswith("unconnected-") and len(links[net]) == 1,
                f"{relay}.{pin}",
            )
        require(
            links[control + "_NO"] == {f"{relay}.8", f"J{i + 9}.1"}, control + " NO"
        )
        require(
            links[control + "_COM"] == {f"{relay}.4", f"J{i + 9}.2"}, control + " COM"
        )
        part(f"D{103 + i}", "1N4148W-7-F", "COIL_SW " + control + "_SINK")
        part(f"Q{102 + i}", "AO3400A", control + "_Q GND " + control + "_SINK")
        part(f"R{133 + i}", "RC0805FR-07220RL", control + "_Q " + control + "_GATE")
        part(f"R{135 + i}", "RC0805FR-0710KL", control + "_Q GND")
    for ref, resistance, pins in [
        (102, "121K", "UV_SET RAW24"),
        (103, "10K", "UV_SET GND"),
        (104, "249K", "OV_SET RAW24"),
        (105, "10K", "OV_SET GND"),
        (106, "8K06", "ILIM_SET GND"),
        (112, "412K", "FIELD_SENSE RAW24"),
        (113, "10K", "FIELD_SENSE GND"),
        (114, "10K", "WD_SET +3V3"),
        (115, "10K", "+3V3 WDO_N"),
        (116, "10K", "WD_HEARTBEAT GND"),
        (117, "10K", "MCU_RUN_OK GND"),
        (118, "10K", "PERMIT_REQUEST GND"),
        (119, "10K", "ALARM_REQUEST GND"),
        (120, "10K", "REARM_KEY REARM_EDGE"),
        (121, "100K", "REARM_EDGE GND"),
        (130, "10K", "P_GATE COIL5"),
        (131, "10K", "HIGH_EN LATCH_ON"),
        (132, "100K", "HIGH_EN GND"),
    ]:
        part(f"R{ref}", "RC0805FR-07" + resistance + "L", pins)
    part("C102", "GRM21BR71C105KA01L", "SLEW GND")
    part("C121", "GRM21BR71C224KA01L", "REARM_DELAY GND")
    part("C122", "GRM21BR71C105KA01L", "REARM_EDGE GND")
    for pin_index, out in enumerate(
        ("NRST", "COIL_PG", "AUX_PG", "FIELD_PG", "STABLE_N")
    ):
        index = (108, 109, 110, 111, 139)[pin_index]
        part(f"R{index}", "RC0805FR-0710KL", "+3V3 " + out)
    for i, (source, readback, pin_id) in enumerate(
        (
            ("NRST", "LOGIC_RAIL_OK", 61),
            ("FIELD_PG", "FIELD_RAIL_OK", 58),
            ("AUX_PG", "AUX_RAIL_OK", 62),
            ("COIL_PG", "COIL_RAIL_OK", 85),
            ("WD_NQ", "WD_FAULT", 88),
            ("K1_AUX", "K1_FB", 59),
            ("K2_AUX", "K2_FB", 60),
        )
    ):
        part(f"R{i + 122}", "RC0805FR-0747KL", source + " " + readback)
        require(links[readback] == {f"R{i + 122}.2", f"U9.{pin_id}"}, readback)
    for pin, name in {
        16: "MCU_RUN_OK",
        17: "PERMIT_REQUEST",
        18: "ALARM_REQUEST",
        38: "WD_HEARTBEAT",
    }.items():
        require(pads[f"U9.{pin}"] == name, name)
    require(
        links["LATCH_ON"] == {"U108.9", "U109.10", "U109.13", "R131.2"}, "latch bypass"
    )
    require(
        links["HIGH_EN"] == {"U111.1", "Q101.1", "R131.1", "R132.1"}, "clamp bypass"
    )
    require(
        links["COIL_SW"] == {"Q100.3", "K1.1", "K2.1", "D103.1", "D104.1"},
        "coil bypass",
    )

    health = ("NRST", "FIELD_PG", "AUX_PG", "COIL_PG", "WDO_N", "MCU_RUN_OK")
    conditions = (
        *health,
        "PERMIT_REQUEST",
        "ALARM_REQUEST",
        "K1_AUX",
        "K2_AUX",
        "STABLE_N",
        "WD_SEEN",
        "LATCH_ON",
        "button_rise",
    )

    def evaluate(values: dict[str, bool]) -> tuple[bool, bool, bool]:
        # Settle the asynchronous paths in topological order.
        signals = values.copy()

        def pin(u: int, p: int) -> str:
            return pads[f"U{u}.{p}"]

        def gate(u: int, y: int, *inputs: int) -> None:
            levels = [signals[pin(u, k)] for k in inputs]
            signals[pin(u, y)] = not any(levels) if u == 107 else all(levels)

        gate(106, 6, 1, 2, 4, 5)
        gate(109, 3, 1, 2)
        gate(109, 6, 4, 5)
        gate(107, 1, 2, 3)
        gate(107, 4, 5, 6)
        if not signals[pin(108, 1)]:
            signals[pin(108, 5)] = False
        gate(106, 8, 9, 10, 12, 13)
        if not signals[pin(108, 13)]:
            signals[pin(108, 9)] = False
        elif signals["button_rise"]:
            signals[pin(108, 9)] = signals[pin(108, 12)]
        gate(109, 8, 9, 10)
        gate(109, 11, 12, 13)
        return signals["LATCH_ON"], signals["PERMIT_GATE"], signals["ALARM_GATE"]

    for states in product((False, True), repeat=len(conditions)):
        trial = dict(zip(conditions, states, strict=True))
        active, permission, alarm = evaluate(trial)
        valid = all(trial[n] for n in health)
        idle = not any(states[6:10])
        qualify = trial["STABLE_N"] and trial["WD_SEEN"] and idle
        expected = valid and (qualify if trial["button_rise"] else trial["LATCH_ON"])
        require(
            (active, permission, alarm)
            == (
                expected,
                expected and trial["PERMIT_REQUEST"],
                expected and trial["ALARM_REQUEST"],
            ),
            f"Invalid inhibit result {trial}",
        )
    for fault in health:
        trial = dict.fromkeys(conditions, True)
        trial.update(button_rise=False, K1_AUX=False, K2_AUX=False, ALARM_REQUEST=False)
        require(evaluate(trial) == (True, True, False), "Positive control")
        trial[fault] = False
        low = evaluate(trial)
        require(low == (False, False, False), fault)
        trial.update(LATCH_ON=low[0])
        trial[fault] = True
        # A continuously held button produces no new qualified rising edge.
        require(evaluate(trial) == (False, False, False), fault + " restored")
        trial.update(PERMIT_REQUEST=False, button_rise=True)
        require(evaluate(trial) == (True, False, False), "Manual recovery")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
