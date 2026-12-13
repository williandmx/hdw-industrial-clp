"""Seal or check an offline H563 test binary. No programming or peripheral access."""

import argparse
import struct
from pathlib import Path
from zlib import crc32

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("binary", type=Path)
parser.add_argument("--seal", type=Path)
args = parser.parse_args()
image = args.binary.read_bytes()
if not 1024 < len(image) <= 2 * 1024 * 1024 or len(image) % 4:
    raise SystemExit("Bad H563 image size")
stack, reset = struct.unpack_from("<II", image)
if (
    stack != 0x20050000
    or not reset & 1
    or not 0x08000000 < reset < 0x08000000 + len(image)
):
    raise SystemExit("Vector table not mapped to SRAM2 and application flash")
expected = crc32(image[:-8])
record = struct.pack("<II", expected, expected ^ 0xFFFFFFFF)
if args.seal:
    if image[-8:] != bytes(8):
        raise SystemExit("Seal placeholder is not zero")
    args.seal.write_bytes(record)
elif image[-8:] != record:
    raise SystemExit("Image checksum mismatch")
else:
    print(f"H563 vectors and image CRC32 {expected:08X} verified")
