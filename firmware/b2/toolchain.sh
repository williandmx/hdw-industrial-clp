#!/usr/bin/env bash
# Build an offline image only. No upload target is provided.
set -euo pipefail
cd -- "$(dirname -- "$0")"
mkdir -p build/sdk
local_cache="$(realpath -m ../../build/qualificacao/tmp)"
sdk="${B2_SDK_CACHE:-$PWD/build/sdk}"
if ! command -v arm-none-eabi-g++ >/dev/null && [[ -x "$local_cache/binarm/usr/bin/arm-none-eabi-g++" ]]; then
    export PATH="$local_cache/binarm/usr/bin:$PATH"
    NEWLIB="${NEWLIB:-$local_cache/binarm/usr/include/newlib}"
fi
mkdir -p "$sdk"
fetch() {
    local archive="${1#*/}.tgz"
    if [[ ! -f "$sdk/$archive" ]]; then
        if [[ -f "$local_cache/$archive" ]]; then
            cp "$local_cache/$archive" "$sdk/$archive"
        else
            curl -fsSL --max-time 120 --retry 2 "https://codeload.github.com/$1/tar.gz/refs/tags/$2" -o "$sdk/$archive.part"
            mv "$sdk/$archive.part" "$sdk/$archive"
        fi
    fi
    echo "$3  $sdk/$archive" | sha256sum -c -
    tar -xzf "$sdk/$archive" -C "$sdk"
}
fetch ARM-software/CMSIS_6 v6.1.0 d8a044e4b50b7112476d6855a12c729ae2b70b3f77a2a038c23890e9a3515973
fetch STMicroelectronics/cmsis-device-h5 v1.4.0 c9043f90cda1509a594170be984cf6ad678745e30cb6e691a8512bc2ca28a59b
flags=(-mcpu=cortex-m33 -mthumb -mfloat-abi=soft)
ccopts=(-std=c++17 -ffreestanding -fno-exceptions -fno-threadsafe-statics -fno-rtti -fno-builtin -ffunction-sections -fdata-sections -fstack-protector-strong -fstack-usage -g -Os -Wall -Wextra -Werror -pedantic)
headers=(-I. -Iinclude -I../include -isystem "$sdk/CMSIS_6-6.1.0/CMSIS/Core/Include" -isystem "$sdk/cmsis-device-h5-1.4.0/Include")
if [[ -z "${NEWLIB:-}" && -d /usr/include/newlib ]]; then NEWLIB=/usr/include/newlib; fi
if [[ -n "${NEWLIB:-}" ]]; then
    ver=$(arm-none-eabi-g++ -dumpfullversion)
    headers+=(-isystem "$NEWLIB/c++/$ver" -isystem "$NEWLIB/c++/$ver/arm-none-eabi" -isystem "$NEWLIB")
fi
umask 077
profile=monitor
args=(--reviewed-utc "${B2_REVIEWED_UTC:-0}")
if [[ -n "${B2_CATALOG:-}" ]]; then
    profile=local
    args+=(--station "${B2_STATION:?Missing B2_STATION}" --epoch "${B2_EPOCH:?Missing B2_EPOCH}" --catalog "$B2_CATALOG")
fi
if [[ "${B2_INERT_CONTACTS:-}" == YES ]]; then
    profile+=".fixture"
    ccopts+=(-DB2_LOAD_FIXTURE)
fi
if [[ "${B2_ISOLATED_NETWORK:-}" == YES ]]; then
    profile+=".rf"
    ccopts+=(-DB2_TEST_NETWORK)
fi
if [[ "${B2_REVIEWED_UTC:-0}" != 0 ]]; then profile+=".clock"; fi
out="build/$profile"
mkdir -p "$out"
# Never reuse an older image after a failed rebuild.
rm -f "$out/b2.elf" "$out/b2.bin"
python3 profile.py "${args[@]}" --output "$out/profile.inc"
arm-none-eabi-gcc "${flags[@]}" -c "$sdk/cmsis-device-h5-1.4.0/Source/Templates/gcc/startup_stm32h563xx.s" -o "$out/boot.o"
for src in main runtime board; do
    arm-none-eabi-g++ "${flags[@]}" "${headers[@]}" -I"$out" "${ccopts[@]}" -c "src/$src.cpp" -o "$out/$src.o"
done
arm-none-eabi-g++ "${flags[@]}" -nostdlib -Wl,--gc-sections,-Map="$out/b2.map" -Tsrc/h563.ld "$out"/{boot,main,runtime,board}.o -lgcc -o "$out/b2.elf"
arm-none-eabi-objcopy -O binary "$out/b2.elf" "$out/unsealed.bin"
python3 tests/image.py "$out/unsealed.bin" --seal "$out/checksum"
arm-none-eabi-objcopy --update-section .image_seal="$out/checksum" "$out/b2.elf"
arm-none-eabi-objcopy -O binary "$out/b2.elf" "$out/b2.bin"
rm -f "$out/unsealed.bin"
python3 tests/image.py "$out/b2.bin"
arm-none-eabi-size "$out/b2.elf"
sha256sum "$out/b2.bin"
