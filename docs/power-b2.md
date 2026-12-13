# B2 power and operational relay inhibit

**Engineering prototype. Ship JP1 open. Keep J9 and J10 disconnected from machinery.** Qualify only on an isolated, current-limited SELV fixture with inert loads. A closed contact, a false permission, a firmware fault or a welded pole must be incapable of starting motion. J9/J10 provide operational signals only. Neither output implements START, RUN, emergency stop, a guard interlock or STO.

The machine needs its own independent restart prevention, deliberate fresh local start with a held command rejected, and safety system designed and validated by a qualified professional. The board cannot see every loss of machine power. Its operator, badge, QR and cloud functions provide no safety integrity rating. The Brazilian [NR-12, especially 12.4.2 and 12.5.5](https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/nr-12-atualizada-2024.pdf#page=7) is relevant to equipment integration. No conformity, PL or SIL claim is made.

## Supply path

Design assumption for J11 is 24 VDC nominal, 20.4 to 28.8 V at the terminal, pin 1 positive and pin 2 return. Both converters share that return. Never connect mains.

| Stage | Parts | Design intent and checks |
| --- | --- | --- |
| Entry | F100, D100, D101 | [468 series](https://www.littelfuse.com/assetdocs/fuse-468-datasheet?assetguid=6b7857dc-f79c-4aae-8bcc-a9ef11ddef09) time-delay 2 A, 63 VDC. [SMCJ30CA](https://bourns.com/docs/Product-Datasheets/SMCJ.pdf) bidirectional 30 V standoff, 48.4 V specified clamp at 31 A on a 10/1000 µs waveform. S3M series reverse-polarity barrier. Actual surge energy, loop inductance and fuse clearing require measurement. |
| Filter | C100, FB100, C101, R100, R101 | 100 nF rated 100 V on each side of a ferrite bead specified at 120 Ω at 100 MHz. Two 10 kΩ bleeders on RAW24 allow the supply monitor to see removal before the reservoir discharges. |
| Electronic breaker | U100, R102–106, C102 | [TPS26600PWPR, Table 1 and §9.3.5](https://www.ti.com/lit/ds/symlink/tps2660.pdf#page=21). MODE open selects **automatic supply retry** after an overload, typically about 540 ms. R106 sets nominal breaker threshold 12 / 8.06 + 0.03 ≈ 1.52 A. Overload timer and fast trip are distinct. SHDN uses the internal bias. RTN, GND and thermal pad share ground. D101 provides reverse-input protection in this configuration. |
| Reservoir | C103, C104, D102, R107 | SS16 clamps negative excursions at VSTORE. [EEU-FR1H102](https://na.industrial.panasonic.com/products/capacitors/aluminum-electrolytic-capacitors/aluminum-electrolytic-capacitors-radial-lead-type/series/83367/model/83735) is 1,000 µF, 50 V, ±20%, 16 × 25 mm, 7.5 mm pitch. Nominal discharge time constant through R107 alone is 10 s. Check residual voltage before handling. |
| Conversion | F101, PS100, F102, PS101 | [TSR 1-4850WI and TSR 1-4833WI](https://www.tracopower.com/products/tsr1wi.pdf#page=2) are separate nonisolated 1 A modules. The 5 V rail supplies both coils and radio. The 3.3 V rail supplies logic and limited peripherals. Each branch uses a 1 A time-delay fuse at its input. TRACO recommends 1.25 A for the 5 V branch. Qualify the lower value at the reduced load budget before release. |
| Output storage | C107–110 | Each branch has 10 µF ceramic and [EEU-FR1C101](https://na.industrial.panasonic.com/products/capacitors/aluminum-electrolytic-capacitors/aluminum-electrolytic-capacitors-radial-lead-type/series/83367/model/83641) 100 µF, 16 V, 5 × 11 mm, 2 mm pitch. Include downstream capacitance in converter startup tests. |

### Preliminary margins

The RAW24 dividers use 1% resistors. The following calculations use published comparator extremes, ±100 nA pin leakage on U100 and ±25 nA on U104. The values apply after D101 and FB100. Include the actual series drop when comparing to J11.

| Event | Divider | Nominal | Estimated extremes |
| --- | --- | ---: | ---: |
| UVLO rising | R102/R103, 121 kΩ / 10 kΩ | 15.59 V | 15.10–16.36 V |
| UVLO falling | same | 14.41 V | 13.88–15.03 V |
| OVP rising | R104/R105, 249 kΩ / 10 kΩ | 30.82 V | 29.70–32.37 V |
| OVP release | same | 28.49 V | 27.54–29.73 V |
| FIELD_PG falling | R112/R113, 412 kΩ / 10 kΩ | 17.09 V | 16.42–17.79 V |

The rail may need to fall below its top operating value after an overvoltage trip. The electronic breaker can retry without a human action. Its active-low FLT and U104 share FIELD_PG. A detected low independently clears the relay latch. Restoring supply alone leaves the latch cleared.

The calculation budget is **450 mA total at 5 V and 600 mA at 3.3 V**, including radio bursts and coils. This gives 4.23 W output and 5.29 W from VSTORE at assumed 80% efficiency. Use 1.35 V as an illustrative front-end drop. The nominal slew estimate is 4.7 µA × 24.6 / 1 µF = 115.62 V/s. C104 then draws 116 mA nominal, 139 mA at its upper capacitance tolerance. Hold-up to the converters' 9 V minimum is estimated by C × (Vstart² − 9²) / (2 × 5.29 W) at 800 µF.

| J11 | Vstart | Steady input excluding bleeders | Ramp | Estimated hold-up | U100 instantaneous loss at 9 V turn-on |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 20.4 V | 19.05 V | 278 mA | 165 ms | 21 ms | 7.3 W |
| 24 V | 22.65 V | 233 mA | 196 ms | 33 ms | 9.9 W |
| 28.8 V | 27.45 V | 193 mA | 237 ms | 51 ms | 13.4 W |

The last column assumes the converters draw full power immediately at 9 V, plus 139 mA into C104. These are transient screening estimates. Startup below 9 V, dynamic load, capacitor bias, aging, ESR, thermal shutdown and conversion efficiency can materially change them. No guaranteed ride-through or time to finish a write is assumed. Qualification must include repeated starts at temperature, safe operating area, exposed-pad solder and heat spreading, power path width, fuse coordination and prospective short-circuit current. Validate radio and reader peaks simultaneously. A rail dip must inhibit operation even if the reservoir keeps the MCU alive.

## Hardware veto and recovery

[TI TPS3808](https://www.ti.com/lit/ds/symlink/tps3808.pdf) supervisors use open-drain outputs. U101 through U104 run from 3.3 V. With CT open the release delay is 12–28 ms. U101 watches 3.3 V at 3.07 V nominal and pulls NRST low. U102 monitors COIL5 downstream of the normally open link JP1 and upstream of Q100. U103 monitors the 5 V rail upstream of JP1. Both use 4.65 V nominal thresholds. U104 senses RAW24 before hold-up. None measures the power at an external machine.

Check actual converter margins including ripple, temperature, load steps and reset hysteresis. A conservative rising-threshold estimate is 4.86 V on the 5 V monitors and 3.20 V on 3.3 V. The independent SENSE rating of the supervisor permits 5 V on a device powered at 3.3 V. Its recommended SENSE limit is 6.5 V and absolute maximum is 7 V. CT has a separate limit of VDD + 0.3 V. Test partial supply, backfeed, debugger-only power and both power sequences. Absolute limits do not establish correct behavior with VDD absent.

U105 is a [TPS3430 window watchdog](https://www.ti.com/lit/ds/symlink/tps3430.pdf#page=6). SET0 is low, SET1 high, CWD pulled to VDD by 10 kΩ, CRST open. Firmware toggles after successful scans every 50 ms, yielding falling edges 100 ms apart. An autonomous timer or DMA must never service this pin. During its 170–230 ms reset interval the watchdog ignores edges. The first edge after release must precede the upper boundary. Subsequent edges should fall strictly between 10.35 ms and 165.8 ms to tolerate component spread. The actual late timeout spans 165.8–224.3 ms, before relay release time. A timely pulse alone cannot prove software correctness.

U106–U109 use Schmitt inputs and [asynchronous clear flip-flops](https://www.ti.com/lit/ds/symlink/sn74hcs74.pdf). The settled logic is

```text
RAILS_OK    = NRST & FIELD_PG & AUX_PG & COIL_PG
CHAIN_OK    = RAILS_OK & WDO_N & MCU_RUN_OK
ACK_VALID   = CHAIN_OK & WD_SEEN & !(PERMIT_REQUEST | ALARM_REQUEST | K1_AUX | K2_AUX)
PERMIT_GATE = LATCH_ON & PERMIT_REQUEST
ALARM_GATE  = LATCH_ON & ALARM_REQUEST
WD_FAULT    = !LATCH_ON
```

1. R116–119 pull the heartbeat, PC1 MCU_RUN_OK and both requests low while pins float. Any detected loss of CHAIN_OK asynchronously clears U108's second flip-flop. The independent U111 supervisor runs on COIL5 and clamps HIGH_EN when logic voltage is low, including the region below the operating range of the gates.
2. U110 holds the first flip-flop clear until CHAIN_OK has stayed high for nominally 1.26 s with C121 at 220 nF. A subsequent falling heartbeat edge clocks WD_SEEN high. Firmware must maintain healthy scans and PC1 during this wait even while WD_FAULT reads high.
3. A fresh rising edge from local SW100 samples ACK_VALID. A held key gives no new qualified edge. Pressing with a request or feedback active clears the latch. R120, R121 and C122 give approximate press and release time constants of 9 and 100 ms. Verify bounce and asynchronous edge timing on hardware.
4. This acknowledgement only restores the hardware gate. Software still requires its own local recovery and authorization sequence. Neither SW100 nor an END or ARM event is a machine start. The gates do not enforce badge validity or exclude simultaneous requests after acknowledgement.

R122–128 put 47 kΩ between operational logic and diagnostic GPIOs. Configure those pins as high impedance with no internal pulls. LOGIC_RAIL_OK includes reset state. WD_FAULT is active high for **any** missing latch, including startup. COIL_RAIL_OK indicates only the rail before the source switch. The resistors limit contention but cannot make software or a shorted output intrinsically safe.

## Outputs and failure limits

JP1 physically interrupts the coil supply. Q100 is the common PMOS source switch, with R130 pulling it off. Q101 requires HIGH_EN to pull Q100 on. Q102 and Q103 independently sink the two coils through gated requests, each with a 220 Ω gate resistor and a 10 kΩ pull-down. D103 and D104 recirculate coil current. Measure the actual release delay with these diodes fitted.

| Connector | Signal | Pin 1 | Pin 2 | Inert test load |
| --- | --- | --- | --- | --- |
| J9 | K1 permission | NO | COM | 24 VDC SELV, resistive, ≤50 mA |
| J10 | K2 indication | NO | COM | 24 VDC SELV, resistive, ≤50 mA |

The [Omron G5V-2-H1-DC5 drawing, bottom view](https://omronfs.omron.com/en_US/ecb/products/pdf/en-g5v_2.pdf#page=4) agrees with the KiCad G5V-2 pin numbers. Pins 1 and 16 are the coil, 4 and 13 are commons, 8 and 9 are normally open, and 6 and 11 are unused normally closed terminals. The custom footprint uses 1 mm finished holes. At 23 °C each sensitive coil draws 30 mA nominal. Two coils at 5.1 V and −10% resistance draw approximately 68 mA.

The second pole connects 3.3 V to K1_AUX or K2_AUX when closed. Each has a 2.2 kΩ pull-down. This is an armature indication with no forced guidance. A welded signal pole, shorted sink or corrupted firmware producing valid heartbeat and request signals can still give a false permission. A separate pole cannot prove that the field contact opened. The candidate 45 ms feedback deadline requires mechanical, thermal and lifetime measurements.

## Reproducible checks

From the repository root, with KiCad 9 and Python 3.11 or later, run

```sh
kicad-cli sch export netlist --format kicadxml -o /tmp/hdw-b2.xml hardware/b2/HDW-B2.kicad_sch
python3 hardware/b2/check_interlock.py /tmp/hdw-b2.xml
```

The checker compares MPN and pad contracts, traces the gate inputs using the schematic netlist, evaluates 16,384 Boolean combinations and tests loss and restoration of six veto inputs. A zero exit code means the checked ideal logic matches the contract. It says nothing about physical assembly, propagation delays, electromagnetic immunity, contact welding or machinery safety.

Before any release, capture all rails, NRST, WDO_N, HIGH_EN, coil currents, each NO contact and both feedback lines on a fixture. Sweep supply dips, slow ramps, open JP1, held SW100, missing and early heartbeats, reset, bootloader entry, incomplete firmware update, blocked scans, shorted outputs and contact discrepancies. Reject any unrequested closure or recovery without a fresh qualified action. Verify that a persistent erroneous command cannot cause motion independently of this board. Have a qualified lab assess ESD, EFT, surge, conducted and radiated immunity, temperature, component faults and production test coverage. Keep the lot on hold until these results and the independent machine review are accepted.
