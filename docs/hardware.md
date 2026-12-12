# Station board A0 · electrical design proposal

Build a **custom PCB with a soldered Wio-E5-HF module**, one isolated PLC port, a card pocket and a serial QR reader. The PLC is the Modbus RTU client. Each board is a server with its own address. The two changes from the early hardware tickets are an integrated radio and a badge that stays inserted. Leave the second isolated port unpopulated. See the [component list](components.csv) and [controls handoff](automation.md).

This is the input to schematic capture for a fixed 24 V cabinet. The values below are design targets. A reviewed schematic, layout, fabrication data, approved equivalents, firmware and measurements are still required. The board has **no machine actuation output**.

## Circuit partitions

```text
                                  +-- fused, switched peripherals (5 V, 3.3 V, 3 V)
J1 -> protection -> isolated 12 V |
                                  +-- reverse block / buffer -> retained 3.3 V
                                                                    |
J2 PLC <-> clamps <-> isolated RS485 <-> USART1    +----------------+-----+
J4 QR  <-> clamps <-> isolated RS232 <-> UART4     |   STM32F446RET6      |
J5 card pocket <-> PN5180            <-> SPI1      |                      |
                   MIFARE SAM AV3    <-> I2C3      |                      |
                   RTC + device keys <-> I2C1      |                      |
                   FRAM + SPI NOR    <-> SPI2      |                      |
J10 antenna <-> Wio-E5-HF            <-> USART6    +----------------------+

Pocket switch COM/NO -----------------> dedicated PLC input, outside the PCB
```

Use the PCB at the operator station, behind a nonmetallic reader face. Place the processor and NFC head in the same enclosure. Run the protected differential link to the cabinet. A centrally mounted card reader shared between machines cannot prove which pocket contains the badge. For a shared PLC keep one independent operator station per machine.

## Processor and interface allocation

The table uses the **LQFP64** package of U1. Pad numbers are in signal order. The reference is [ST DS10693, tables 10–11 and 18](https://www.st.com/resource/en/datasheet/stm32f446re.pdf). Use the [NUCLEO-F446RE Morpho connectors, UM1724 table 29](https://www.st.com/resource/en/user_manual/um1724-.pdf#page=59) only for low-voltage interface experiments. The Nucleo regulator, user LED on PA5, serial routing and ST-LINK clock can change results. Recheck independent cold boot, PA5 signal integrity and the full power budget on A0.

| Circuit | U1 pins | LQFP64 pads | Direction or function |
| --- | --- | --- | --- |
| PLC, USART1 AF7 | PA9, PA10, PB0 | 42, 43, 26 | TX, RX, driver direction GPIO |
| Reserved expansion, USART3 AF7 | PC10, PC11, PB1 | 51, 52, 27 | TX, RX, direction held low |
| QR, UART4 AF8 | PA0, PA1 | 14, 15 | TX, RX |
| Radio, USART6 AF8 | PC6, PC7, PD2 | 37, 38, 54 | TX, RX, open-drain reset |
| Card reader, SPI1 AF5 | PA5, PA6, PA7, PA4 | 21, 22, 23, 20 | SCK, MISO, MOSI, software NSS |
| Reader control | PC0, PC1, PC2 | 8, 9, 10 | BUSY in, IRQ in, RESET_N out |
| Journal, SPI2 AF5 | PB13, PB14, PB15 | 34, 35, 36 | SCK, MISO, MOSI |
| Memory select GPIO | PB12, PB6 | 33, 58 | NOR_CS_N, FRAM_CS_N |
| RTC and device key store, I2C1 AF4 | PB8, PB9 | 61, 62 | SCL, SDA |
| Credential SAM, I2C3 AF4 | PA8, PC9, PB7 | 41, 40, 59 | SCL, SDA, open-drain RESET_N |
| Power monitor | PC4, PC5 | 24, 25 | PFAIL_N input, WDI output |
| Local indications | PC8, PC12, PB5, PB10 | 39, 53, 57, 29 | Link, credential, fault, buzzer driver |
| Service, USART2 AF7 | PA2, PA3 | 16, 17 | TX, RX |
| Programming, SWD AF0 | PA13, PA14 | 46, 49 | SWDIO, SWCLK |

Use the internal regulator, one 4.7 µF effective VCAP_1 capacitor at pad 30, a 100 nF ceramic at every supply pair and local bulk capacitance. Connect all VSS, VDD, VSSA and VDDA pins. Feed VDDA with local filtering, tie unused VBAT to VDD and use the external RTC for calendar backup. Reserve PH0/PH1 for the HSE crystal and qualified load capacitors, NRST for the supervisor and service header, BOOT0 and PB2 for defined normal boot straps. See [ST AN4488](https://www.st.com/resource/en/application_note/dm00115714-getting-started-with-stm32f4xxxx-mcu-hardware-development-stmicroelectronics.pdf). Check boot strapping, crystal error, alternate functions, IRQ priorities, memory use and simultaneous peripheral service before freezing the part. Ensure NFC retries, flash erases and AT command timeouts cannot stall PLC replies.

## Connectors and serial circuits

These are **board-side** connector positions, independent of cable colors. Use mechanically keyed, locking connectors with strain relief. Label power, isolated references and signal directions. Never join isolated returns in copper, through service equipment or through a shield.

| Interface | Position order and behavior |
| --- | --- |
| J1 | 1 VIN+, 2 VIN−. Separate chassis stud for the enclosure and cable bonds. No mains on the board. |
| J2 | 1 D1/+, 2 D0/−, 3 ISO_PLC_COM, 4 shield clamp to chassis provision. No distributed power. |
| J3 | Expansion footprint only, dedicated isolated domain if populated. No forwarding between buses. |
| J4 | 1 QR_TX from board, 2 QR_RX into board, 3 ISO_QR_COM, 4 shield provision. Use the scanner maker's separately powered serial cable. |
| J5 | Short internal header. 1 switched 3.3 V, 2 GND, 3 SCK, 4 GND, 5 MOSI, 6 MISO, 7 NSS, 8 BUSY, 9 IRQ, 10 RESET_N. |
| J6 | Reserved. No auxiliary identification path enabled. |
| J7 | Internal indicator harness. Switched supply, local return, current-limited LED channels, transistor-driven buzzer. Power LED senses the upstream logic supply. |
| J8 | Restricted service pads. GND, target voltage sense, UART TX/RX, SWDIO, SWCLK, NRST, BOOT0. No external power injection. |
| J9 | Reserved. The pocket contact goes directly to the PLC. |
| J10 | 50 Ω antenna launch for approved cable and antenna. Keep the shield/ground plan consistent with the isolation design. |

**J2.** Use [TI ISOW1412, figures 9-2 and 9-3](https://www.ti.com/lit/ds/symlink/isow1412.pdf) as U2. Connect D to host TX and R to host RX. Tie DE and active-low RE to PB0 with a 10 kΩ pull-down. Enable transmission only for an addressed reply and release after the last stop bit clears the shift register. Combine A with Y for D1/+ and B with Z for D0/−. Confirm polarity using the peer manual and a known frame. Use VIO at 3.3 V, VDD at 5 V, MODE to GND2 and a dedicated isolated return. Connect VISOOUT to VISOIN and GND2 to GISOIN per the filter layout. Follow TI's bypass placement including the local 10 nF, 1 µF and 10 µF network on both sides. Never power a reader from the isolated converter.

Use shielded twisted pair with a signal reference, trunk topology, short stubs and selectable 120 Ω termination at the physical ends only for 120 Ω cable. Document existing terminations and polarization first. Leave bridge bias unpopulated if the PLC provides it. Check idle differential voltage, common mode, cable loss and error counters under real switching noise. At each field connector coordinate cable-entry protection, pulse-rated series impedance and TVS clamps with the bus limits. A low-energy ESD part alone cannot absorb a specified surge. [TI TIDA-00731](https://www.ti.com/tool/TIDA-00731) provides example test circuits. Requalify them for the selected transceiver, topology and cable exposure.

**J4.** A [Zebra DS2208](https://www.zebra.com/us/en/products/spec-sheets/scanners/general-purpose-scanners/handheld/ds2200-series.html) with its RS-232 cable is a bench candidate. Verify temperature, dust, ingress, gloves, trigger access, cable routing and reading distance before site selection. Use a protected external 5 V supply per the scanner accessory guide. Route serial data through [ADM3252E](https://www.analog.com/en/products/adm3252e.html) at 3.3 V with the specified charge-pump and bypass capacitors. Verify the cable's signal crossover and reference. Keep USB, logic UART and bipolar RS-232 electrically distinct. Configure standard RS-232, 9,600 bit/s, 8N1, no flow control, QR only, no prefix and a single CR suffix per the [scanner reference, chapter 9 and data formatting](https://prod-www.zebra.com/content/dam/support-dam/en/documentation/unrestricted/guide/product/ds2208-prg-en.pdf). Capture the exact bytes on the bench. Discard incomplete or oversized records through the next delimiter. Repeated input cannot renew card presence.

## Continuous badge presence

- **Mechanics.** Use a top-loading, single-card, nonconductive pocket with guides, a positive bottom stop, light retention and an exposed grip. Prototype around a bare ID-1 badge, nominally 85.60 × 53.98 × 0.76 mm. Gauge the actual laminated badges, reject stacked cards and test insertion with gloves and vibration. The stop takes the insertion force. Actuate a protected low-force [Omron D2F-01FL](https://omronfs.omron.com/en_US/ecb/products/pdf/en-d2f.pdf) lever only at full depth. Check the contact load, travel, bounce, wetting current and enclosure against the actual PLC input and environment. Its normally open contact closes on insertion. A broken wire indicates absence. Test welded contacts separately.
- **J5 head.** Place a [PN5180 C3/C4](https://www.nxp.com/docs/en/data-sheet/PN5180A0XX_C3_C4.pdf) immediately behind the pocket. Start with local SPI at or below 1 MHz, MSB first, verify edges against figure 10 and enforce bounded BUSY and IRQ waits. Keep NSS high during reset. Use 3.3 V for VBAT, PVDD and TVDD with local decoupling, meet section 11.2 power sequencing, and connect the internal VDD output only as specified for AVDD/DVDD. Use [NXP AN11744](https://www.nxp.com/docs/en/application-note/AN11744.pdf) for the reference circuit. Tune the 13.56 MHz loop and matching network in the final housing with the cabinet, ferrite backing if needed and badge in place. Measure the field outside the pocket, including behind and alongside the reader. Do not extend SPI down the shop floor.
- **Identity.** Use a provisioned [DESFire EV3](https://www.nxp.com/docs/en/data-sheet/MF3D_H_X3_SDS.pdf) application with diversified AES keys and fresh mutual authentication. Reserve [MIFARE SAM AV3, HVQFN32](https://www.nxp.com/docs/en/data-sheet/MF4SAM3X_S.pdf) for credential secrets. Use its host I²C target option, pad 30 high, SCL pad 29, SDA pad 5, reset pad 22, dedicated regulated 3.0 V and compatible open-drain interface. Resolve the exact ordering code, clock and reset circuit, voltage translation, licensed protocol information, personalization and library support with the issuer before layout. An existing UID-only fleet requires a credential migration decision. Never silently downgrade.
- **Presence.** Challenge the same credential every 250 ms. Invalidate evidence on removal, a different credential, multiple cards or failed authentication. Expire unavailable evidence within 1 s, independent of a cached ID or last successful read. The PLC independently checks the contact and grant age. Record worst-case reader response under simultaneous scans, RF transmission, reset, blocked buses and card exchange. A retained badge cannot establish human presence. Apply the [local loss policy](automation.md) and require deliberate reauthorization.

## Integrated radio and local indicators

Use the [Wio-E5-HF module, table 1](https://files.seeedstudio.com/products/317990687/res/LoRa-E5%20module%20datasheet_V1.1.pdf), powered from a switched 3.3 V rail. Connect host PC6 to module pad 9, PC7 to pad 10 and PD2 to pad 17 with the pull-up on the radio side. Pull **module** PB13, pad 24, high for normal [factory AT operation](https://wiki.seeedstudio.com/Grove_LoRa_E5_New_Version/). Keep that pin separate from U1 PB13. Verify the firmware revision and 9,600 bit/s UART response before provisioning. Route RFIO pad 15 as a short controlled-impedance 50 Ω trace to J10. Follow the module land pattern and ground requirements. Reserve matching pads, RF-rated ESD protection, return vias and antenna clearance. Use the actual board stack-up to calculate trace width. Measure mismatch and coexistence with NFC before release.

Provide link, credential and fault LEDs with distinct blink codes and a printed legend. A credential indication means accepted identity only. The PLC owns the actual permission lamp. Make reader faults, missing work order, expired cache, unsynchronized time and queue exhaustion distinguishable without the cloud. Limit the buzzer to local scan feedback. Verify legibility and audible feedback in the working environment.

## Protected power and loss of supply

1. Survey the fixed supply. The **proposed continuous input** is 18–30 V DC. Feed J1 from an approved protected extra-low-voltage branch. Coordinate a DC input fuse, bidirectional transient clamp, [TPS26601](https://www.ti.com/product/TPS2660) reverse-polarity/current/overvoltage cutoff and damped EMI network. Select TVS stand-off above the continuous maximum including tolerances. Check clamp voltage at the actual surge current, edge overshoot, fuse clearing energy, inrush, thermal limits and the converter's transient envelope. Set UV/OV trips around the usable range with tolerance analysis. The sustained DC rating gives no surge guarantee.
2. Use [THD 15-2412WIN](https://www.tracopower.com/int/model/thd-15-2412win) for functional isolation and a 12 V intermediate rail. Its nominal output budget is 15 W before derating. Feed independently current-limited peripheral rails via [TPS62133](https://www.ti.com/product/TPS62133) for 5 V, [TPS62132](https://www.ti.com/product/TPS62132) for 3.3 V and [TPS7A20](https://www.ti.com/product/TPS7A20) for the SAM's 3.0 V. Keep the card head, radio, LEDs, buzzer and serial converters off the retained supply. Provide hardware load shedding, partial-power-down-safe buffers and local decoupling. Check for parasitic powering through signal lines.
3. Feed a separate TPS62132 retained converter through a reverse-blocked path from 12 V with a current-limited reservoir charging path and low-loss discharge path. Keep U1, FRAM, NOR, RTC, key store, supervisor and required pull-ups alive. Detect upstream loss **before** the reservoir via a [TPS3700](https://www.ti.com/product/TPS3700) supplied by retained 3.3 V. Target a falling 12 V rail threshold of 10.4 V using a nominal 25:1 upper-to-lower divider and verify tolerances. Monitor reservoir readiness separately before accepting work. Gate off high loads on loss, invalidate new grants and stop accepting new mailbox transactions. Finish only already captured durable writes. Never wait for radio transmission.
4. Connect [TPS3828-33](https://www.ti.com/product/TPS3828) open-drain reset to NRST on retained 3.3 V. Set the MCU brownout option and memory chip-select pull-ups to keep writes within ratings. Feed WDI after critical tasks advance. Verify watchdog, supervisor threshold spread, write inhibition, slow ramp behavior and repeated dips. A PLC event without a durable receipt stays in the PLC's retained queue for retry.

**Sizing example, pending measurement.** Sum worst-case simultaneous loads as `P12 = Σ(Vrail × Ipeak / efficiency) + losses + reservoir recharge`. Check against converter derating at maximum cabinet temperature. Verify radio TX, NFC field, serial drivers, memory write and reader startup together. Budget external scanner, PLC and gateway supplies separately. For a retained output load of 1 W for 100 ms, 80% efficiency, 10 V available after drop and a 4.5 V converter input floor,

```text
Cmin = 2 × P × t / (efficiency × (Vhigh² − Vlow²))
     = 0.2 / (0.8 × (100 − 20.25)) = 3.14 mF
```

Evaluate a 6,800 µF, 25 V low-ESR reservoir **behind the charge limiter**. Verify effective capacitance, ESR step, aging, cold temperature, charge/recharge time, safe discharge and the upstream converter's capacitive-load limit. Require at least 100 ms measured above the write-safe limit at worst-case retained load, with margin for commit and verification. Measure from PFAIL_N to the last valid write and reset. Increase capacity or change the power design if the actual load or qualification data require it.

## Durable storage and time

Use [FM25V20A-G](https://www.infineon.com/assets/row/public/documents/10/49/infineon-fm25v20a-2-mbit-256k-8-serial-spi-f-ram-serial-spi-256k-8-40-mhz-industrial-datasheet-en.pdf) for 256 KiB of retained staging and [W25Q128JVSIQ](https://www.winbond.com/hq/product/code-storage-flash/qspi-nor/w25q-jv/?__locale=en&partNo=W25Q128JVSIQ) for 16 MiB of NOR. Use separate chip selects, pull-ups on both selects and inactive write-protect/hold inputs, common mode-0 SPI and a single bus arbiter. Check JEDEC identification and part-specific timing. Release the SPI bus between flash status polls.

- Allocate 64 KiB of FRAM for alternating generation-stamped metadata, checkpoints, queue cursors and durable acceptance records. Use the remaining 192 KiB for pending writes. Write each body and integrity field before its commit marker. Commit and verify the complete NOR slot, then persist and verify the FRAM source receipt before exposing it to the PLC. Staging alone cannot release an event. Recover the newest complete generation after reset and reconcile it with committed slots per the [wire and storage contract](protocol.md). Duplicates across memories share the same immutable event identity.
- Reserve 12 MiB of NOR for the journal, 4 MiB for two cache banks, metadata and spares. At a conservative 512 bytes per event, including a separate commit page, the gross journal holds 24,576 slots. Seven days at 60 events/hour use 10,080 slots. Measure all event classes and downtime recovery before accepting this margin. Reserve space for pending stop and fault records. Pre-erase only sectors already retired by durable application acknowledgment. Account for erase wear, recovery during interrupted erases and sequence persistence. A link-layer confirmation cannot retire a record.
- Use [DS3231SN](https://www.analog.com/en/products/ds3231.html) on I²C1 at 7-bit address 0x68, with an appropriate nonrechargeable backup cell and no charging circuit. Validate the oscillator-stop flag, calendar range, battery service history and rollback against a persisted trusted time floor before using UTC for grants. A previous validated clock may continue within its approved drift window. Source corrections only from authenticated commissioning or a validated synchronization service. Mark untrusted time explicitly. Use a separate monotonic timebase for deadlines and the PLC's actual run feedback for accounting. Never infer run time from RTC changes or gateway receipt times.
- Reserve [ATECC608C](https://www.microchip.com/en-us/product/atecc608c) for device identity and provisioning verification. Confirm slot policy, I²C address, wake timing, key rotation and recovery with a nonproduction part before locking any configuration. Provision device, radio and credential keys separately. Never log raw badges, scanner contents or key material.

## Release gates

Use at least four layers as a layout starting point. Maintain continuous local returns, isolation keep-outs on every layer, protection at cable entry, short converter loops and physical separation between RF, NFC, switching and serial circuits. Size spacing from the applicable environment, working voltage and contamination assessment. Label board revision, serial number, connector polarity and termination switches. Provide test points on both sides of each barrier, all rails, reservoir, reset, PFAIL_N, direction and serial lines.

| Test | Evidence required before connection to a machine |
| --- | --- |
| Bench power | Current-limited startup, branch faults, controlled polarity reversal, hot/cold load, random removal during write/erase, repeated dips and recharge. Save scope traces, current peaks, thermal data and recovery logs. |
| Interface and EMC | Verify reference isolation, common mode, termination, no idle drive and simultaneous traffic. Test ESD, EFT/burst, surge, conducted and radiated immunity and emissions at levels set by the site and applicable product standards. Include cable and shield configuration. |
| Reader and radio | Demonstrate absence detection, failed challenges, jammed switch, scan corruption, tag changes, interference, cache integrity, clock loss, replay after outage, antenna match and cabinet coverage. |
| Manufacturing and service | Review ERC, DRC, creepage, footprints, stack-up, enclosure fit and test fixture. Control firmware signing, service access, provisioning and diagnostics. On replacement preserve pending records, reconcile the last acknowledged sequence, rotate credentials and commission a fresh installation identity before enabling new work. |

For a Brazilian installation, the responsible professionals must review the applicable [NR-10](https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/norma-regulamentadora-no-10-nr-10) and [NR-12](https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/norma-regulamentadora-no-12-nr-12) requirements. Verify [ANATEL approval](https://www.gov.br/pt-br/servicos/homologar-produtos-de-telecomunicacoes-anatel) for the actual radio, NFC, antenna and final product configuration before RF use. No compliance or safety rating is established here. Mobile equipment needs a separate supply, transient, vibration, harness and coverage qualification.
