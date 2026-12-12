#!/usr/bin/env bash
# Export only whitelisted RFQ artifacts from the reviewed KiCad sources.
set -euo pipefail
cd "$(dirname "$0")/../.."
command -v kicad-cli >/dev/null
[[ $(kicad-cli version) == 9.* ]] || { echo 'Use KiCad 9.x with matching standard libraries.' >&2; exit 1; }
mkdir -p build
out=$(mktemp -d build/b1-quote.XXXXXXXX)
trap 'rm -rf -- "$out"' EXIT
name=HDW-B1
src="hardware/b1/$name"
pcb=$src.kicad_pcb
sch=$src.kicad_sch
dest=$out/$name-RFQ-100
fab=$dest/fabrication
assy=$dest/assembly
mkdir -p "$fab" "$assy" "$dest/checks"
kicad-cli version > "$dest/checks/kicad.txt"
kicad-cli sch erc --exit-code-violations -o "$dest/checks/ERC.txt" "$sch"
kicad-cli pcb drc --all-track-errors --schematic-parity --exit-code-violations -o "$dest/checks/DRC.txt" "$pcb"
kicad-cli sch export netlist --format kicadxml -o "$out/pins.xml" "$sch"
python3 hardware/b1/check_pins.py "$out/pins.xml"
kicad-cli pcb export gerbers --no-protel-ext --subtract-soldermask \
    -l F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts -o "$fab/" "$pcb"
kicad-cli pcb export drill --format excellon --excellon-units mm --excellon-oval-format route \
    --drill-origin absolute --excellon-separate-th --generate-map --map-format pdf -o "$fab/" "$pcb"
kicad-cli pcb export ipcd356 -o "$fab/$name.d356" "$pcb"
kicad-cli pcb export pos --side front --units mm --format csv --exclude-dnp -o "$assy/all.csv" "$pcb"
kicad-cli pcb export pos --side front --units mm --format csv --exclude-dnp --smd-only -o "$assy/smt.csv" "$pcb"
kicad-cli pcb export pdf --black-and-white -l F.Silkscreen,F.Mask,Edge.Cuts -o "$assy/placement.pdf" "$pcb"
kicad-cli pcb export pdf -l Edge.Cuts,F.Cu,B.Cu -o "$assy/routing.pdf" "$pcb"
kicad-cli sch export pdf -o "$assy/schematic.pdf" "$sch"
kicad-cli sch export bom --exclude-dnp --ref-delimiter ' ' --ref-range-delimiter '' \
    --fields 'Reference,Manufacturer,MPN,Value,Footprint,Description,${QUANTITY}' \
    --labels 'References,Manufacturer,MPN,Value,Footprint,Description,PerBoard' \
    --group-by 'Manufacturer,MPN,Value,Footprint' -o "$out/grouped.csv" "$sch"
cp hardware/b1/{RFQ.md,peripherals.csv} "$dest/"
python3 hardware/b1/package_rfq.py "$dest"
