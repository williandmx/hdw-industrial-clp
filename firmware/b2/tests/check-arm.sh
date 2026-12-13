#!/usr/bin/env bash
# Compile only. The disposable image has expired, synthetic work orders.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export B2_SDK_CACHE="${B2_SDK_CACHE:-$PWD/build/sdk}"
if ! command -v arm-none-eabi-g++ >/dev/null && [[ -d ../../build/qualificacao/tmp/binarm/usr ]]; then
    export PATH="$(realpath ../../build/qualificacao/tmp/binarm/usr/bin):$PATH"
    export NEWLIB="$(realpath ../../build/qualificacao/tmp/binarm/usr/include/newlib)"
fi
mkdir -p "$tmp/firmware/b2"
cp -r src include tests data toolchain.sh profile.py "$tmp/firmware/b2/"
mkdir "$tmp/firmware/include"
cp ../include/{wire,rtc,readers}.hpp "$tmp/firmware/include/"
mkdir "$tmp/firmware/tools"
cp ../tools/configure.py "$tmp/firmware/tools/"
cd "$tmp/firmware/b2"
python3 - <<'PY'
with open("fixture.csv", "w") as f:
    f.write("uid,ticket,person,order,start,until\n")
    for n in range(1,257):
        f.write(f"{n:08X},WO1-{n:032X},{n},{n},1000000000,1000000300\n")
PY
unset B2_CATALOG B2_EPOCH B2_STATION B2_REVIEWED_UTC
export B2_INERT_CONTACTS=YES B2_ISOLATED_NETWORK=YES
if bash toolchain.sh > refusal.log 2>&1 || ! grep -q 'A private fixture profile is required' refusal.log; then
    echo "Synthetic fixture guard missing or unexpected compiler failure" >&2
    exit 1
fi
export B2_CATALOG=fixture.csv B2_EPOCH=29 B2_STATION=25
bash toolchain.sh
file=build/local.fixture.rf/b2
arm-none-eabi-nm "$file.elf" > syms
for sym in __stack_chk_fail __stack_chk_guard b2_diagnostics SystemInit SysTick_Handler UART4_IRQHandler UART5_IRQHandler USART6_IRQHandler EXTI4_IRQHandler EXTI7_IRQHandler; do
    grep -q " $sym$" syms
done
python3 - <<'PY'
from pathlib import Path
image = Path('build/local.fixture.rf/b2.bin').read_bytes()
Path("corrupt.bin").write_bytes(image[:4096] + bytes([image[4096] ^ 1]) + image[4097:])
PY
if python3 tests/image.py corrupt.bin > corrupt.log 2>&1 || ! grep -q 'checksum mismatch' corrupt.log; then
    echo "Unexpected CRC test result" >&2
    exit 1
fi
unset B2_INERT_CONTACTS B2_ISOLATED_NETWORK
export B2_REVIEWED_UTC=1000000200
bash toolchain.sh
test -f build/local.clock/b2.elf
echo 'ARM checks passed for a synthetic 256-rule fixture, inert clock service, vector table, canary symbols, profile gate and damaged image'
