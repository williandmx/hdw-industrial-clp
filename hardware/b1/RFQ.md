# HDW B1.1 • Request for quotation only

Quote **100 identical boards** with separate 5-unit first article and 25-unit price breaks. These are alternative quantities. This package authorizes neither purchasing nor manufacture. Return DFM and component availability before tooling. A first article requires written approval. Hold the balance for separate acceptance.

## Itemized quotation

1. Bare boards, panel tooling, stencil, setup, electrical test and inspection.
2. Components and assembly. Return the filled assembly/BOM-100.csv with source, MOQ, unit price, currency and lead time. Quantities are net fitted pieces. Quote attrition, excess reels, tooling, replacements and remaining material separately.
3. Functional fixture and tests priced separately from assembly. Include traceability, serialized inspection report and rework terms.
4. Quote peripherals.csv separately. Include the controller, readers, radio, clock, holder, harnesses and shunts for complete stations. Line items inside a harness set are for cost breakdown only. A single shared gateway is a pilot option. Site materials depend on survey. Exclude machine modifications and any safety functions.
5. List delivery terms, shipping, taxes, validity, warranty, lot codes, origin and payment terms. No substitutions, layout edits, voltage changes, programming or radio activation without written authorization. Do not solicit or provision operational credentials.

## Board specification

- 161 × 138 mm rectangular, two copper layers, FR-4 Tg ≥ 150 °C, 1.60 mm ±10%, nominal 35 µm finished copper each side, ENIG, green solder mask both sides, white top legend. Lead-free assembly. Request IPC Class 2 workmanship, full bare-board continuity/isolation test against IPC-D-356 and supplier DFM review.
- Fabrication package has Gerber X2 layers, drill maps and separate metric absolute Excellon PTH and NPTH files. Four 3.20 mm mounting holes and **four routed non-plated 1.90 × 3.80 mm slots** for the two PSU case tabs. Check the drawing and sample parts before release. Do not discard the route commands. No panel rails or fiducials on the single-board artwork. Supplier to propose panelization, global fiducials and tooling clear of connectors.
- Assemble all parts on top. 81 SMT and 34 through-hole placements per board. Use assembly/smt.csv for placement and all.csv for inspection. Both use KiCad absolute mm coordinates, positive X right and Y up. Board top left is X55 Y−31. Confirm rotations at the feeder, pin 1, polarity, the alternate relay orientation relative to the optocouplers, outer terminal openings and solder profiles. All H references are mechanical.
- Verify PS1 = 5 V and PS2 = 3.3 V, straight leads and side tabs. J12 and J13 are aligned sockets 22.86 mm apart. Ship with JP1 and JP2 open, no module inserted, modem disconnected and batteries loose. Include a harness continuity sheet keyed to the following table. XH pin 1 is the marked square pad. The field terminals carry only SELV signals.

| Board connector | Pin 1 to device | Pin 2 to device | Pin 3 | Pin 4 |
| --- | --- | --- | --- | --- |
| J14 GM60 UART | RX/SCL | TX/SDA | 3.3 V | GND |
| J15 PN532 HSU | RX | TX | 3.3 V | GND |
| J16 Grove Wio-E5 AT | RX | TX | 3.3 V | GND |
| J17 DS3231 I2C | SDA | SCL | 3.3 V | GND |

Use keyed, labeled harnesses, 150 mm provisional length. Match **signal names** at the peripheral end. Verify each variant and supply polarity before mating. Do not use straight-through generic cables. No USB, RS-232 or 5 V logic at J14–J17.

## Acceptance before volume

Check optical inspection, THT solder joints, polarity, fit, isolation and shorts unpowered. With the board alone on a current-limited 24 V fixture check both supplies, open contacts and no abnormal heating. Qualify one populated first article with the owner on isolated test loads. Exercise all PNP inputs, permission withdrawal, power cycling, actual relay opening, scanner data, badge removal, RTC holdover, simultaneous part and reject pulses and offline storage. Radio testing requires an approved site profile. Return the observations before any series release. Never connect this fixture to machinery. The CAD checks establish file consistency only.
