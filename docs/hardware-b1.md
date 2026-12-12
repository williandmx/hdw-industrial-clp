# B1.1 standalone controller • engineering release for quotation

One station per machine, up to 25 registered stations per receiver. The custom two-layer carrier integrates the field interface, power, relay drivers and module sockets. A removable ESP32-S3 executes the local logic. The two readers, RTC and AT modem attach by short harnesses. No external PLC or RS485 bus is required. The earlier [A0 study](a0.md) has different wiring and firmware.

**Status** • Routed KiCad prototype. No fabricated sample has been powered. The stock firmware inhibits both contacts and radio transmissions. A working prototype requires assembly, a local operator/order policy, clock commissioning, the site-specific RF profile and a verified machine interface.

B1 requests production permission only. The independent machine controls must handle local start, restart prevention, emergency stop, guarding and response to faults or loss of permission. A stuck relay, loss of feedback, software failure, reader spoofing or unexpected restart must not create a hazard. Keep outputs disconnected during development. Have a qualified machinery team assess the actual installation and applicable requirements, including [NR-12 for a Brazilian site](https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/nr-12-atualizada-2024.pdf). There is no claim of safety integrity, EMC compliance, regulatory approval or IEC 61131-2 input certification.

## Open and export

Install KiCad 9, the matching footprint, symbol and 3D model packages and Python 3. On Debian or Ubuntu with KiCad 9 available the package names are `kicad kicad-symbols kicad-footprints kicad-packages3d`. Initialize the standard footprint table when prompted. Keep the project tables, HDW library, custom PSU footprint and its STEP envelope together. Start in the repository root.

```bash
kicad hardware/b1/HDW-B1.kicad_pro
# After saving both editors and refilling zones in PCB Editor
make rfq
```

The [exporter](../hardware/b1/export.sh) runs [ERC, DRC and schematic parity](https://docs.kicad.org/9.0/en/cli/cli.html) with warnings enabled. It checks interface nets, all 115 placements and the NPTH drill routes before creating `build/HDW-B1-RFQ-100.zip`. Send the archive with the [quotation instructions](../hardware/b1/RFQ.md). The [peripheral list](../hardware/b1/peripherals.csv) is separate from the 81 SMT and 34 THT line placements per board. The volume quote includes 11,500 fitted components for 100 carriers, plus selected plug-in kits, harnesses, tooling and tests. The 5, 25 and 100 quantities are independent pricing tiers. No spare allowances are silently added.

The board is 161 × 138 mm with M3 mounting centers at (5, 3.8), (156, 3.8), (5, 133.5) and (156, 133.5) mm from the upper left, Y positive downward. Allow room for field wiring at left, input power below, reader harnesses at right, service access and insulating supports. Stock library STEP models are indicative. The custom PSU model represents the case and tabs. The loose ESP module and external accessories are outside the placement model. Confirm clearances and retention on the actual assembly under expected shock, vibration and temperature.

![B1 carrier populated with top-side parts before fitting the plug-in controller or external harnesses](../hardware/b1/assembly.png)

## Wire the bench

Use a current-limited regulated **24 VDC SELV** fixture, with upstream protection appropriate for the source and wiring. No mains, motors, valves, coils, safety loops or machine loads at these terminals. Disconnect all power before moving jumpers or harnesses. Do not join isolated signal pairs through board ground.

| Terminal | Pin 1 | Pin 2 | Controller signal |
| --- | --- | --- | --- |
| J1 | PNP RUN | sensor 0 V | GPIO4 actual running |
| J2 | PNP READY | sensor 0 V | GPIO5 ready throughout operation |
| J3 | PNP FAULT | sensor 0 V | GPIO6 asserted fault |
| J4 | PNP HOLDER | sensor 0 V | GPIO7 occupied badge pocket |
| J5 | PNP PIECE | sensor 0 V | GPIO15 total units, including rejects |
| J6 | PNP REJECT | sensor 0 V | GPIO16 additional pulse for a rejected unit |
| J7 | PNP END | sensor 0 V | GPIO17 local end / acknowledgment |
| J8 | PNP ARM | sensor 0 V | GPIO18 local request after identification |
| J9 | K1 NO | K1 common | GPIO13 operational permission |
| J10 | K2 NO | K2 common | GPIO14 attention |
| J11 | +24 V | board 0 V | controller supply |

Pin 1 is square. On J1–J10 it is the upper terminal in the top view. A PNP output sources the positive voltage on pin 1 relative to its own return on pin 2. A dry pocket switch or pushbutton requires an externally supplied, protected 24 V signal. Each pair is independent on the PCB. Commoning the returns externally changes the isolation of the system. An open FAULT or RUN lead can mimic a deasserted state. Validate wiring diagnostics at the machine.

Each input has two 2.2 kΩ resistors, a 1 kΩ LED shunt and reverse diode. The [LTV-817-C](https://optoelectronics.liteon.com/upload/download/ds-70-96-0016/ltv-8x7%20series%20201610%20.pdf) sinks a 10 kΩ pull-up with 10 nF filtering. At 24 V with assumed 1.2 V LED drop, source current is 5.18 mA, LED current approximately 3.98 mA. At 30 V each series resistor dissipates approximately 94 mW. Rank C is specified at 5 mA under defined conditions. The available CTR at low input current, temperature, aging, source leakage and fall time need measurement. Test 18, 24 and 30 V as proposed corners. Check residual leakage with the actual sensor off. There is no guaranteed field threshold until verified. Use clean pulses ≥20 ms high and low, initially ≤10 Hz per channel. Count every unit once on PIECE and add REJECT within the same open session for each rejected unit. See [firmware timing](firmware-b1.md) and [ideal cycle configuration](oee-b1.md).

K1/K2 are [G5V-1-DC5 mechanical relays](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g5v_1.pdf). Pins 2/9 drive the 5 V coil, 5/6 share common, 10 is normally open and 1 is unused. [AO3400A](https://www.aosmd.com/sites/default/files/res/datasheets/AO3400A.pdf) low-side switches use 220 Ω gate resistors, 10 kΩ pull-downs and D11/D12 flyback protection. The coil budget is about 30 mA each. Limit external circuits to dry signal inputs at **24 VDC, 50 mA maximum**, resistive. Verify minimum load, bounce, release delay with flyback and service life. Measure contact stability after full-shift continuous energization and across inactive periods per the relay manufacturer’s precautions. An open JP1 removes coil power for bench work. It cannot detect welded contacts.

## Power and service

J11 feeds F1, a 1 A [0466001.NR](https://www.digikey.com/en/products/detail/littelfuse-inc/0466001-NR/521337), S1M polarity diode, SMBJ33A clamp and a 63 V reservoir capacitor. Coordinate overcurrent, fault energy and surge protection with the installation. The clamp has finite pulse capability. This arrangement needs conducted surge, ESD and EFT testing. Do not assume continuous overvoltage protection.

[TRACO TSR 1WI](https://www.tracopower.com/products/tsr1wi.pdf#page=4) straight-pin converters share ground. PS1 supplies REG5 to the coil link and to the processor link. PS2 supplies AUX3V3 for peripherals only. Each rail is nominally 1 A before thermal derating. Start with design budgets of 700 mA for the processor plus 60 mA for both coils, and 700 mA total for the four peripherals. At 80% assumed conversion efficiency this is about 7.64 W before input diode losses. Measure simultaneous startup and peaks with the actual scanner illumination, radio TX, relays and temperature. Account separately for field sensors. Check both metal case tabs against the non-plated slots at offsets (−3.21, +1.10) and (+8.29, +1.10) mm from pad 1 in the top view, Y positive down. These offsets account for the bottom view in the drawing and the [straight-pin model](https://www.tracopower.com/product-assets-field/model/1325/3d-drawing). Verify finished slot tolerances, tab insulation, lead and enclosure fit with samples before approving a production panel.

| Power mode | JP1 coils | JP2 5 V | Connections |
| --- | --- | --- | --- |
| Shipping / unpowered inspection | Open | Open | All sources disconnected |
| USB firmware load | Open | Open | Prefer module removed. Only native USB powered. Disconnect J1–J11 and J14–J17 |
| Reader, clock or I/O observation | Open | Fitted | 24 V at J11. For diagnostics use verified data-only USB with VBUS blocked |
| Qualified dummy contact test | Fitted | Fitted | 24 V, isolated current-limited indicator loads, commissioned test profile |

Never power J11 with the module installed and JP2 open. Never power through USB while REG5 is connected. Disconnect all four peripherals for USB programming. Powered GPIOs or RTC pull-ups can feed unpowered rails through protection diodes. Check startup and decay of both rails at the GPIOs, including brownout and single-rail faults. Reject any sequencing that violates module limits. Verify that both outputs stay open with an empty socket, reset, failed boot and the locked image.

## Controller and serial kit

Align both 1 × 22 headers of the [ESP32-S3-DevKitC-1-N8R8 v1.1](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html) with J12 left and J13 right. Antenna toward the top edge and USB toward the bottom. Match the [mechanical drawing](https://dl.espressif.com/dl/schematics/esp_idf/DXF_ESP32-S3-DevKitC-1_V1.1_20220429.pdf) and header spacing. J12.1 supplies VDD for the input pull-ups. Never bridge VDD and AUX3V3. Fit a positive module retainer for vibration tests.

Use dedicated, short internal 3.3 V interconnects. J14–J16 are TX, RX, AUX3V3, GND from the MCU perspective. Cross the data signals to each peripheral. J17 is SDA, SCL, AUX3V3, GND. Measure the assembled pull-up resistance with R45/R46 and the breakout in parallel. Validate clock rise time, low level and the bus during power cycling. Keep all harnesses inside one enclosure. Confirm polarity and 3.3 V idle levels. Extended field cables need an engineered interface.

| Port | Reference hardware | Interface |
| --- | --- | --- |
| J14 | [DFRobot SEN0486 GM60](https://wiki.dfrobot.com/sen0486/) | GPIO1 TX, GPIO2 RX, UART 9600 |
| J15 | [Adafruit 364 PN532](https://www.adafruit.com/product/364) | GPIO42 TX, GPIO41 RX, HSU 115200 |
| J16 | [Seeed Grove Wio-E5](https://wiki.seeedstudio.com/Grove_LoRa_E5_New_Version/) | GPIO40 TX, GPIO39 RX, factory AT UART 9600 |
| J17 | [Adafruit 3013 DS3231](https://www.adafruit.com/product/3013) | GPIO47 SDA, GPIO21 SCL, 100 kHz and CR1220 |

Use the [reader procedure](readers-b1.md) for the pocket, stable UID, order encoding and UART checks. UID matching is susceptible to copying. Require stronger credential authentication when necessary. Confirm legal radio parameters, exact modem firmware, antenna and [ChirpStack pilot](network-b1.md) before connecting the modem.

## Release records

1. Price a pilot of five and a separate lot of 100. Record per-board serial, assembly lot, PCB revision, pin checks and supplier exceptions. Close all DFM and replacement questions first.
2. Inspect soldering, polarity, terminal access, 3.2 mm holes, four slots, module retention and power-off isolation. Capture startup, decay, inrush, loaded rail ripple and thermal results. Test relay contacts under a dummy load.
3. Exercise every input independently, simultaneous count edges, 100 total with three rejects, unexpected RUN, removal during RUN, a different card, stuck ARM, expired QR, open wiring, drift, reset, storage exhaustion and restoration without a fresh grant. Compare real output opening and measured stop timestamps.
4. On an isolated test network verify OTAA join and receipt, power loss, deduplication, offline backlog, 25-node capacity, interference and closed-enclosure RF coverage. Compare OEE against independent timing and counts. Validate data backup, retention and access controls before processing employee data.
5. Record the machinery team's assessment and applicable approvals. Proceed through one supervised machine, then a small group, then the surveyed 25. Freeze a reviewed revision, lot-specific test plan and written release before any volume build.
