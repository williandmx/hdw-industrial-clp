# HDW industrial station • B2 / STM32H563

**Disconnected engineering prototype. Do not connect to a machine.** One four-layer board per station integrates eight 24 V PNP inputs, operational relay contacts, serial readers, retained counters and a LoRaWAN modem interface. The default monitor firmware keeps relay requests low and RF disabled. Leave JP1 open. Independent prevention of motion is required even with permanently closed contacts.

[KiCad project](hardware/b2/HDW-B2.kicad_pro) · [Hardware and pinout](docs/hardware-b2.md) · [Relay inhibit](docs/power-b2.md) · [Firmware](docs/firmware-b2.md) · [Retained data and OEE](docs/data-b2.md) · [Validation](docs/validation-b2.md) · [100-board estimate and RFQ](hardware/b2/RFQ.md)

[3D-printable enclosure for B2](mechanical/b2/README.md) · [Tray](mechanical/b2/print/base.3mf) · [Hood](mechanical/b2/print/lid.3mf) · [Mounting hardware](mechanical/b2/hardware.csv)

[![B2 board rendered in KiCad](hardware/b2/assembly.png)](hardware/b2/assembly.png)

Run `make setup`, then `make b2-check` and `make b2-budget`. See the [Linux dependencies and firmware profiles](docs/firmware-b2.md). Keep the B1 and B2 harnesses, binaries and power procedures separate. B2 shares the version 2 radio and OEE backend with B1.

## B1 reference implementation · ESP32-S3

Each machine gets one custom I/O board with an ESP32-S3 controller. The operator keeps a badge in the holder, scans a work-order QR code and arms the station locally. The board checks the badge, holder, order and machine inputs before requesting operational permission. Run time follows measured RUN feedback. No external PLC is required.

**Engineering prototype for bench evaluation and quotation.** The stock image disables both outputs and the radio. The permission signal cannot initiate motion or perform a safety function. Keep the machine's local start, interlocks and protective functions independent. The board, readers, radio and each machine interface still need physical validation before deployment.

[KiCad carrier view](hardware/b1/assembly.png) · [Schematic](hardware/b1/HDW-B1.kicad_sch) · [100-board BOM](hardware/b1/BOM-100.csv) · [Plug-in kit and gateway](hardware/b1/peripherals.csv) · [RFQ](hardware/b1/RFQ.md)

## Try the complete software bench

From the repository root on Linux, follow the [setup and verification guide](docs/quickstart-b1.md). The demo uses synthetic data and a loopback MQTT lab. No PCB or gateway is needed.

```bash
make setup
make b1-check
make demo
make oee
```

Open the dashboard in [Portuguese](http://127.0.0.1:18081/?lang=pt) or [English](http://127.0.0.1:18081/?lang=en). A successful run produces 25 completed sessions, 5,073 parts, 112 rejects and **73.50% fleet OEE**. The last simulated heartbeat shows all machines stopped. Use Ctrl+C to close the dashboard and `make lab-down` to stop the containers without deleting data.

## How the station works

```mermaid
flowchart LR
    Badge["PN532 badge reader"] -->|UART| B1["B1 station"]
    QR["GM60 work-order scanner"] -->|UART| B1
    Inputs["RUN · READY · FAULT · HOLDER<br/>PIECE · REJECT · END · ARM"] --> B1
    B1 -->|PERMIT and ALARM| Interface["Existing machine interface"]
    B1 -->|UART| Modem["LoRaWAN Class A"]
    Modem -->|Uplinks| Gateway["Commercial gateway"]
    Gateway -->|Basics Station| Network["ChirpStack"]
    Network -->|MQTT| Store["Collector and SQLite"]
    Store --> OEE["Read-only OEE dashboard"]
    Store -.->|Persistence receipts via network| Modem
```

The station journals events locally. Removing the badge withdraws the permission request. If RUN remains active, elapsed operating time continues until measured stop. Downlinks acknowledge stored events only. The badge implementation identifies a UID and does not provide cryptographic proof of identity.

## Engineering workstreams

| Area | Start here |
| --- | --- |
| PCB and quotation for 100 units | [KiCad project](hardware/b1/HDW-B1.kicad_pro) · [PCB layout](hardware/b1/HDW-B1.kicad_pcb) · [Hardware guide](docs/hardware-b1.md) · [Export script](hardware/b1/export.sh) |
| Embedded control and event storage | [Firmware guide](docs/firmware-b1.md) · [Station logic](firmware/include/station.hpp) |
| QR code and badge readers | [Serial interfaces](docs/readers-b1.md) · [Reader drivers](firmware/include/readers.hpp) |
| LoRaWAN, gateway and collection | [Network guide](docs/network-b1.md) · [ChirpStack decoder](radio/decoder.js) · [Synthetic registry](radio/bench.toml) |
| Production reporting | [OEE configuration and formulas](docs/oee-b1.md) · [Read-only API](src/api/oee.py) |

For pricing, review the hardware guide and generate `build/HDW-B1-RFQ-100.zip` with `bash hardware/b1/export.sh`. Keep a quotation for 100 boards separate from approval to fabricate a production lot. A 25-machine installation uses 25 individually configured stations.

The [A0 archive](docs/a0.md) retains the earlier PLC, Modbus and RS485 study and its offline Docker fixture. A0 profiles and wire formats are incompatible with B1. See [CONTRIBUTING.md](CONTRIBUTING.md) for changes. Keep real identifiers, plans, credentials and installation data private.
