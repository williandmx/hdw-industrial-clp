# B1 reader interfaces

The pilot pairs one physical badge holder and its independent presence contact with a PN532, plus a separate GM60 scanner at each machine. One station owns one operator and one order at a time. The reader harnesses carry 3.3 V logic, local ground and regulated supply. Cross TX to RX. Match every harness to the PCB net names with continuity and polarity checks before inserting the readers.

| Device | MCU TX → device RX | MCU RX ← device TX | UART | Line format |
| --- | --- | --- | --- | --- |
| DFRobot SEN0486 GM60 | GPIO1 | GPIO2 | UART0 remapped | 9600 8N1 |
| Adafruit 364 PN532 V1.6 | GPIO42 | GPIO41 | UART1 | 115200 8N1 |
| Wio-E5-HF modem | GPIO40 | GPIO39 | UART2 | 9600 8N1 |

Use short leads inside the enclosure, separated from motor and inverter wiring. Check voltage, pin order, overshoot, grounding, emissions and error rate on the assembled harness. Reject USB-only scanners, RS-232 levels and 5 V UART outputs at these connectors. Leave UART0 diagnostics on native USB CDC. A replacement reader with a different protocol requires its own adapter and qualification.

## Badge and holder

Configure the [Adafruit PN532 breakout](https://www.adafruit.com/product/364) for high-speed UART with SEL0 and SEL1 low. Follow the [board wiring guide](https://learn.adafruit.com/adafruit-pn532-rfid-nfc/breakout-wiring) and the [NXP PN532 User Manual](https://www.nxp.com/docs/en/user-guide/141520.pdf) for the actual board revision. Use a single ISO/IEC 14443 Type A badge with a stable UID of 4, 7 or 10 bytes. Test the physical design around metal, interference and nearby cards. Fit a holder sensor that presents an active 24 V PNP input to HOLDER only while the badge is inserted. Treat this as a separate field circuit from the reader UART.

Firmware sends a wake sequence, configures the SAM in normal mode, sets the passive retry limit to zero and issues `InListPassiveTarget` with up to two Type A targets. It validates ACK, framing, direction, command, checksum, target count and UID length. A single catalog match produces the current operator alias. A new poll is due every 250 ms after successful setup. An overdue response after 220 ms, bad frame, unknown or multiple targets, changed identity or missing evidence removes the grant. The additional freshness limit is 750 ms. An opening HOLDER input latches an edge and invalidates the in-flight poll. All times are software targets subject to measured reader and scheduling latency.

The UID lookup is a pilot identity check. A copied UID or emulated badge can pass it. The holder confirms presence of an object. It cannot prove that the person remains at the machine. For deployments needing proof of identity, qualify authenticated credentials, reader tamper detection and key management with the site's access-control team. A hashed short UID can still be guessed offline.

## Work-order QR

Use the [SEN0486 documentation](https://wiki.dfrobot.com/sen0486), [UART example](https://wiki.dfrobot.com/sen0486/docs/20438) and [DFRobot GM60 library](https://github.com/DFRobot/DFRobot_GM60). Select UART mode, 3.3 V supply and 9600 baud before assembly. Confirm the module variant and scan mode against a raw UART trace. Arrange a deliberate presentation or manual trigger and remove the label after each scan. A scanner in continuous mode can read a stationary label again.

At boot, with contacts open, the firmware waits 1.2 seconds and writes the following registers using the vendor's nine-byte command format. It checks a seven-byte reply starting with `02 02` after each write. Rejection or timeout keeps scanning disabled until reset. No factory reset is issued.

| Register | Value | Purpose |
| --- | --- | --- |
| 000D | 3C | UTF-8 encoding |
| 0060 | 80 | Packet protocol |
| 001A | 40 | Packet head 04 |
| 0003 | 02 | Disable setup codes and their contents |
| 002C | 02 | Enable symbology recognition |

Issue a random 128-bit token per work order. Print a QR encoding the exact ASCII string `WO1-` followed by 32 uppercase hexadecimal characters, with no whitespace or line endings. A catalog rule binds that ticket to a work-order alias, an operator and a UTC interval. Use opaque aliases shared with the OEE plan. A synthetic test input is shown below.

```text
WO1-00000000000000000000000000000001
```

The station expects binary `04 00 24` followed by those 36 bytes. This specific high length byte and the acknowledgment prefix must be confirmed on the purchased firmware. The parser requires a quiet gap over 100 ms between frames, rejects gaps over 100 ms within a frame and limits the entire frame to 500 ms. A scan only counts after validation of the inserted badge. Removing the badge clears the candidate. A new session always needs a new scan. The pilot ticket is reusable within its policy window and can be copied. The scanner reports content, so restrict enabled symbologies on the reader if QR-only provenance is required.

## Power and isolation

For USB-powered flashing, disconnect 24 V and all field, load and UART harnesses. Remove JP1 and JP2. For reader or RTC checks, power down, reconnect the required peripherals, fit JP2, leave JP1 open and power from the isolated 24 V fixture. Observe native USB CDC through a data-only connection with VBUS blocked. Keep the relay coil supply disconnected at JP1 until a separate dummy-load test. Change jumpers and harnesses only with all sources disconnected. See [hardware commissioning](hardware-b1.md).

## Acceptance fixture

1. Check both isolated field inputs and all reader UARTs with the machine disconnected. Capture baud rate, idle level, connector orientation, scanner boot acknowledgments and an exact data frame.
2. Follow [firmware commissioning](firmware-b1.md). Keep the stock firmware for clock setup. With a commissioned, locked image, check the USB fields `gm60`, `badge` and `order`. Present an unknown badge, two badges, an expired order and a malformed ticket. Verify that neither contact closes.
3. With a dummy load and the optional contact test image, present the order before the badge, hold ARM while scanning, then release it and press it again after a fresh scan. Confirm that only the fresh sequence grants permission.
4. Inject a missing poll, a reader unplug, a card swap, a HOLDER interruption, a short QR packet and a reader reset. Log the actual delay to contact opening and the station events. Confirm that restoring the card or serial link alone cannot restore permission.
5. Repeat with enclosure closed, motors cycling nearby and the intended cable lengths. Record qualified limits and environmental conditions. Reader traces, local catalogs and generated binaries are private commissioning data.
