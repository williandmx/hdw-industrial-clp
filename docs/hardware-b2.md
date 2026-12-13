# HDW B2.0 • board guide

**For quotation, engineering review and disconnected bench evaluation.** Ship JP1 open. Keep J9 and J10 disconnected from machines. A failed station can produce an incorrect permission even after these changes. Motion prevention, a fresh local start and all protective functions must remain independent of the station. Read [power, supervision and restart](power-b2.md) and the [acceptance plan](validation-b2.md) before any physical work.

[Project](../hardware/b2/HDW-B2.kicad_pro) · [Schematic](../hardware/b2/HDW-B2.kicad_sch) · [PCB](../hardware/b2/HDW-B2.kicad_pcb) · [Render](../hardware/b2/assembly.png) · [Pricing assumptions](../hardware/b2/RFQ.md)

## Assembly

B2 uses the STM32H563VIT6 directly on the board. The four-layer 180 × 160 mm stack uses front components and routing, internal GND and +3V3 planes cut back at field interfaces, and rear routing. Board rules use 0.15 mm minimum track and gap, 0.60/0.30 mm through vias and 0.50 mm copper to edge clearance. Four NPTH 3.2 mm holes accept M3 hardware. Review actual fastener clearance, insulation, cable access, vibration, thermal rise, creepage and the stack-up with the fabricator.

Open the project folder in KiCad 9 with the standard libraries and 3D packages. Local HDW symbol and footprint tables travel with the project. Electrical pin labels, part numbers and nets are embedded. Functional legends are on front silkscreen and references on F.Fab. The supply modules use a local body and slot model. F1–F4 use an 1812 body envelope and U100 uses an equivalent external HTSSOP body for visualization. The copper and drill artwork is defined by the board. Confirm geometry against mechanical drawings before ordering. The local Omron footprint is derived from the [KiCad footprint library](https://www.kicad.org/libraries/license/) under CC BY-SA 4.0 with library exception, with pad and drill adjustments. Confirm the exact [relay](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g5v_2.pdf), pin numbering and unused NC poles on first articles.

U9 uses the LDO package with 100 pins, local rail decoupling and two 2.2 µF capacitors on the common VCAP net. Pins 48 and 98 are tied together per [ST AN5711](https://www.st.com/resource/en/application_note/an5711-getting-started-with-stm32h5-mcu-hardware-development-stmicroelectronics.pdf#page=42). The symbol models the two pads of that same regulator as one power output and one passive pin. VCAP has no user load. R17 pulls BOOT0 down. The board has no USB power path. Keep external UART, SWD and I²C power sources isolated. Confirm actual reset, debug and boot configurations before use. U100 has top ground copper and four dedicated ground vias outside the exposed pad. Verify solder voids and junction temperature during reservoir inrush.

## Connector map

| Ref | Function | Pin order from pad 1 |
| --- | --- | --- |
| J1, J2, J3, J4 | RUN, READY, FAULT, HOLDER | 24 V PNP signal, individual field return |
| J5, J6, J7, J8 | Total PIECE, REJECT, END, ARM | 24 V PNP signal, individual field return |
| J9, J10 | Operational permission, indication | Normally open, common. Inert signal fixture only, project limit 24 VDC 50 mA resistive |
| J11 | Protected input supply | +24 V SELV, return |
| J12 | 2.54 mm SWD | 3.3 V sense, SWDIO, ground, SWCLK, ground, NRST. Pin 1 at the right viewed from the front |
| J14 | GM60, 9600 8N1 | Board TX, RX, fused 3.3 V, ground |
| J15 | PN532 HSU, 115200 8N1 | Board TX, RX, fused 3.3 V, ground |
| J16 | Grove Wio-E5 HF, 9600 8N1 | Board TX, RX, diode-fed and fused modem supply, ground |
| J17 | DS3231, 0x68 | SDA, SCL, fused 3.3 V, ground |
| JP1 | Coil supply disconnect | Leave open. Never supply power through these pins |
| SW100 | Local hardware acknowledgement | A fresh edge qualifies the hardware latch only |

### Field inputs

Each input uses a pulse-rated 1 kΩ series resistor, SMAJ33CA bidirectional clamp, 10 nF filter, 562 Ω sense resistor and [ISO1211](https://www.ti.com/lit/ds/symlink/iso1211.pdf) with the enable tied high. Preserve return separation. The PCB provides a signal barrier per channel. The complete installation can bridge barriers through field wiring. Measure positive and negative thresholds, OFF leakage, sensor faults, input dissipation, filtering, crosstalk and simultaneous 10 Hz pulses at voltage and temperature extremes. Qualify short pulses and contact bounce separately. An absent FAULT alone never proves a machine is safe.

### Accessory wiring

Use the [peripheral list](../hardware/b2/peripherals.csv) and separate labelled, continuity-tested harnesses. J14–J17 share a connector shape with different functions. Key or otherwise prevent swaps in the fixture. The modem is external and needs its own antenna and provisioning. J16 is for the regulated [Grove board](https://wiki.seeedstudio.com/Grove_LoRa_E5_New_Version/). Do not connect a bare radio IC. D14 drops the nominal 5 V rail ahead of F3. Check idle and TX extremes against the actual module limits. A diode does not regulate voltage.

All signals are local 3.3 V logic. Cross TX and RX. Avoid RS-232, RS-485 electrical levels and external pull-ups to 5 V. U12–14 buffer the reader and modem lines with Schmitt inputs. The receive paths include 1 kΩ and 220 pF, the transmitters use 100 Ω. Confirm idle and worst-case levels, edge timing, startup, backfeed and serial error rates. Verify combined RTC pull-ups, battery isolation and oscillator status. D10–13 protect two signal lines each. They cannot absorb sustained 24 V wiring errors. Prevent field supply misconnection mechanically.

Each port has a [Bourns MF-MSMF035/33X-2](https://www.bourns.com/docs/product-datasheets/mfmsmf.pdf) resettable fuse. Its 350 mA hold rating at room temperature is not a port power budget. At 70 mA, 1.7 Ω and 3.3 V minus 2%, the available voltage falls to 3.115 V before wiring losses. Measure the GM60, PN532, RTC and Wio-E5 minimum and maximum supplies with real harnesses under simultaneous traffic, overload and temperature. Confirm the overall [rail budget](power-b2.md). Stop qualification on any out-of-spec reading.

## Linux verification

From the repository root after setup use `make b2-cad` for KiCad ERC, full DRC, schematic parity, BOM and net topology. Use `make b2-check` to include host and ARM builds. The symbols use passive contacts and discrete components, so ERC alone cannot validate device behavior. The separate netlist checks, [firmware mapping](firmware-b2.md) and bench fault plan complement it.

```sh
mkdir -p build/b2
kicad-cli sch export pdf -o build/b2/B2.pdf hardware/b2/HDW-B2.kicad_sch
kicad-cli pcb export step -f -o build/b2/B2.step hardware/b2/HDW-B2.kicad_pcb
kicad-cli pcb export glb -f -o build/b2/B2.glb --include-silkscreen --include-pads --include-soldermask --user-origin 145x105mm hardware/b2/HDW-B2.kicad_pcb
```
