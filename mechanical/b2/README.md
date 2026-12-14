# HDW B2.0 • ENC 01

A removable printed hood and a universal tray for the [original B2 PCB](../../hardware/b2/HDW-B2.kicad_pcb). The case uses the existing 180 × 160 mm outline, all four off-center mounting holes, Phoenix Contact MKDS terminals and JST XH headers. There is no board, wiring pinout, electronics BOM or firmware revision in this change. The mechanical parts are a separate quotation.

**Isolated engineering samples only.** Keep JP1 open and J9/J10 physically disconnected from machinery. This ventilated enclosure is open to the environment. No sealing, electrical insulation, fire, impact, EMC, safety or machine-use rating is claimed. Verify fit and material behavior on the physical assembly before ordering a batch.

[![B2 enclosure with adhesive faceplate](assembly.jpg)](assembly.jpg)

## Print one set

Print one object per job. The [3MF files](print/) contain geometry in millimetres, with no firmware, machine profile or G-code. STL is an alternative format for the same parts. Do not print the PCB, the assembly STEP or both file formats. Use the full exterior surface of each part as the first layer, as supplied.

| Part | 3MF | STL | Size on bed, mm | PETG | Time model |
| --- | --- | --- | ---: | ---: | ---: |
| Pilot gauge | [3MF](print/gauge.3mf) | [STL](print/gauge.stl) | 56 × 12 × 9 | 5.64 g | 38 min |
| Tray | [3MF](print/base.3mf) | [STL](print/base.stl) | 208 × 192 × 29.6 | 196.68 g | 16 h 49 min |
| Hood, exterior down | [3MF](print/lid.3mf) | [STL](print/lid.stl) | 208 × 192 × 30 | 198.21 g | 16 h 40 min |

**Installed shell** measures 208 × 192 × 53.6 mm before clips, cables and decal. The alignment lips and cable supports nest inside the hood. Use an actual clear print area of at least 220 × 220 mm. Check machine exclusions, purge lines and bed clips. The enclosure uses an estimated 394.89 g in 33 h 29 min. Figures are slicer predictions. Use PETG as the prototype assumption. Test dimensional stability, creep, thermal limits and flammability for the selected material and environment.

- Sliced in PrusaSlicer 2.9.4 with 0.4 mm nozzle, 0.20 mm layers, 0.45 mm line width, four walls, five top and bottom layers, 20% gyroid, no supports, no skirt and a 3 mm outer brim on both large prints. Model density 1.27 g/cm³, flow limit 8 mm³/s, external perimeter 35 mm/s and infill 60 mm/s. Use the printer and filament manufacturer's temperature and bed profiles. Print at 100% scale. Allow full cooling before removal.
- All three parts are closed single meshes. The 343 sliced layers passed an independent section check for floating islands. The smallest simulated bed margin is 4.43 mm. Inspect 3.8 mm cable tie bridges, 1.2 mm detail grooves, countersinks, warping and first-layer expansion. See [slice metrics](slicing.csv).
- From the chamfered end of the test piece the nominal pilot diameters are 3.9, 4.0, 4.1, 4.2 and 4.3 mm. Check both insert types on coupons. The released CAD uses a 4.1 mm pilot for a target printed bore near 4.0 mm. Match the actual insert manufacturer's drawing, fit, installed depth and retention. Change the pilot parameter if needed. Keep heat away from electronics.

## Assembly and access

Use the [separate mechanical parts list](hardware.csv). Its quantities exclude spare and test hardware. Fit the four M2.5 inserts in the inner standoffs and four M3 inserts in the corner bosses before adding the board. Seat them flush. Inspect for protrusions and cracks. Mount the empty tray using **one** of these options.

1. **Panel**. Four M4 clearance holes, Ø4.6, on a 116 × 174.5 mm pattern. Centers measured from the case upper-left corner are X 46 and 162, Y 8.75 and 183.25 mm. Use hardware with a flat bearing face and verify the substrate, grip and retention. With the cover facing up, J11 is on the bottom edge.
2. **35 mm rail**. Two commercial [Hammond 1427DINCLIP clips](https://www.hammfg.com/electronics/small-case/accessories/1427dinclip) on the back, spaced 110 mm apart. Align both alike according to the [manufacturer drawing](https://www.hammfg.com/files/parts/pdf/1427DINCLIP.pdf). Each pair of mounting points is 29.75 mm apart, with a tolerance slot at the lower end. Use the four supplied #6 × 1/4 inch pan-head screws from inside the 3.2 mm floor. Confirm actual thread engagement and access to release the clips. Verify retention under assembly weight, vibration and cable loads using the real rail before installation. The clips are purchased accessories.

Fit the unpowered board, keeping its underside at Z 12 mm above the exterior of the tray floor. Use four **M2.5 × 8 mm** screws with 0.5 mm thick, 6 mm OD insulating washers. Start all screws loosely. Do not bend or drill the PCB to correct misalignment. Verify electrical clearances around metal parts.

- J1–J10 exit through the left wall, J11 exits through the lower wall. Cable slots stay open during installation. Access the terminal screws from above with the cover off. Keep signal contacts disconnected from machinery. Confirm polarity on the PCB itself.
- J14–J17 point up. Connect marked XHP-4 harnesses before closing. Route them to the corresponding right-hand passages with gentle bends and use the four tie saddles. Add external cable anchoring. The identical JST housings can be interchanged by mistake. J16 supplies a different voltage. Verify continuity and segregate harnesses. J12 and SW100 remain under the hood for controlled access with the cover removed.
- Fit the hood with its four large harness passages on the right and ventilation rows at the upper and lower edges. Check for trapped wires and avoid contact with SW100. Use four M3 × 35 mm, 90° countersunk screws, **including head in the length**. Avoid overtightening. Printed supports and inserts require physical pull and cycling tests. Keep vents clear.
- Print the [adhesive legend](faceplate.pdf) on matte stock at actual size, 180 × 160 mm. Center it on the flat cover with 14 mm lateral and 16 mm end margins. Match J11 to the supply opening. There is no exposed start or rearm control on the lid.

## Fit and source

[Tray STEP](model/base.step) · [Hood STEP](model/lid.step) · [Assembled STEP](model/case.step) · [Independent mechanical report](fit-report.txt)

The CAD frame uses the upper-left PCB corner as XY zero, +X right, −Y down and exterior floor at Z 0. The PCB top plane is Z 13.6 mm. For the original KiCad STEP with the project origin, translate by (−55, 25, 12.005) mm. The independent review used the 223 placed components with a 0.5 mm allowance, corrected capacitor body heights, 22 wire paths, 22 driver envelopes, four mating plugs and 16 bent leads. The tall capacitor envelope clears the lid by at least 7.74 mm. A digital fit cannot validate actual cable stiffness, insulation, clip fit, component tolerances, fastener retention or heat rise.

Run the following from the repository root. The generator uses Python 3.12 and the OpenCascade bindings. The dimension file uses positive Y downward for correspondence with KiCad. The kernel converts Y when building the STEP solids. Re-run fit and slicing checks after any change.

```sh
python3.12 -m venv build/enc-env
build/enc-env/bin/python -m pip install cadquery-ocp-novtk==8.0.1.1.0 cadquery-ocp-proxy==8.0.1.1.0
build/enc-env/bin/python mechanical/b2/enclosure.py --pilot 4.1
build/enc-env/bin/python mechanical/b2/mesh.py
.venv/bin/python -m pytest -q tests/unit/test_enclosure.py
```
