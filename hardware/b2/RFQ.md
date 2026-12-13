# B2.0 • request for indicative pricing only

**Do not start fabrication or place component orders.** Return separate estimates for five first articles and a future batch of 100 conforming assembled boards. The engineering design is under evaluation. Any order requires a separate release with a controlled manufacturing package and signed-off first articles. No production files or firmware credentials are issued with this request.

## Pricing breakdown

1. Quote bare PCB and tooling separately. Use [this board](HDW-B2.kicad_pcb), 180 × 160 mm, four layers, nominal 1.6 mm FR-4, 35 µm finished copper target, green mask on both sides, front white legend and ENIG as the costing assumptions. Confirm stack-up, aspect ratio, annular rings, 0.15 mm track/space capability, 0.30 mm through vias, NPTH slots and holes. Include panelization, tooling rails, fiducials, net test, identification and a DFM report. Request permission for changes.
2. Use [the quote BOM](BOM-100.csv) with 62 line items and 22,300 placements per lot. Quote broker-free traceable supply, exact suffixes, available quantity, lead times, extra feeder and yield material, attrition, date codes, country of origin and certificates. Do not substitute without approval. Match the Y-series FRAM ID, exact memory width, PWP eFuse and relay coil variants.
3. Separate stencil, programming fixture, SMT (198 per unit), through-hole assembly (25 per unit), cleaning, inspection, rework and functional test. Include AOI and thermal-pad X-ray. Review stencil coverage for U100 and U105, 0.5 mm pitch, relay pins, terminal access, tall capacitors, converter slots and orientation. Quote serial traceability and individual results. Deliver JP1 **open** with no shunt. Leave J9/J10 unwired. No machine test.
4. Quote the [peripherals and gateway](peripherals.csv) separately. Provide shipping, insurance, payment terms, currency, tax status, incoterm, warranty, non-recurring costs, validity and schedule by line item. Provide an exception list.
5. Estimate inert fixture inspection for shorts, power sequencing, current, SWD identity, correct monitor hash, no unexpected contact closure, reader communication and eight field channels. Qualification, software commissioning and development of the test fixture are separate work.

## Budget model • 2026-12-13

Run `make b2-budget` or `python3 hardware/b2/estimate.py --brl-per-usd 5.50`. BRL 5.50 per USD is a planning assumption. The BOM records USD price references by distributor and tier. The TR packaging proxies for the MCU and serial NOR need procurement confirmation. Listed prices account for USD 92.688 per board. The remaining USD 16.084 consists of engineering allowances. No stock or pricing has been reserved.

| Scenario | Parts per unit USD | PCB | Assembly | Inert test | Setup per lot | USD per 100 | BRL per 100 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Lower | 96.29 | 10 | 14 | 5 | 250 | 12,778.64 | 70,282.52 |
| Base | 108.77 | 16 | 23 | 8 | 500 | 16,077.20 | 88,424.60 |
| Upper | 132.94 | 26 | 38 | 15 | 1,000 | 22,193.90 | 122,066.45 |

Totals use unrounded line amounts. Lower and upper cases apply −10% / +20% to listed references and −20% / +35% to unpriced parts. PCB, assembly, test and setup are budget assumptions pending bids. The base bare-board portion alone is USD 1,600 per lot before tooling. The two [5 V](https://www.digikey.com/en/products/detail/traco-power/TSR-1-4850WI/10438384) and [3.3 V](https://www.digikey.com/en/products/detail/traco-power/TSR-1-4833WI/10438375) converters and [FRAM](https://www.digikey.com/en/products/detail/ramxeed/MB85RS4MTYPF-G-BCERE1/13539951) account for about 46% of the base component spend. Any change there requires a new electrical and retention review.

The total excludes scrap and procurement overage, tax, import costs, freight, spares, harnesses, readers, RTC module, modem, antenna, gateway, enclosure, supply, external machine protection, installation, engineering, certification, dedicated test jig and first articles.
