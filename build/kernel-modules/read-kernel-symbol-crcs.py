"""Read only exported module-version CRC words from this tablet's kernel."""

import os
import platform
import struct
from pathlib import Path

if platform.release() != "3.10.108" or os.geteuid() != 0:
    raise SystemExit("Run as root on the matching tablet kernel")

symbols = []
for line in Path("/proc/kallsyms").read_text().splitlines():
    fields = line.split()
    if len(fields) == 3 and fields[2].startswith("__kcrctab_"):
        address = int(fields[0], 16)
        if not 0xC0000000 <= address <= 0xCFFFFFFF:
            raise SystemExit("Unexpected export CRC address")
        symbols.append((address, fields[2].removeprefix("__kcrctab_")))

with open("/dev/kmem", "rb", buffering=0) as memory:
    for address, name in symbols:
        word = os.pread(memory.fileno(), 4, address)
        if len(word) != 4:
            raise SystemExit("Truncated exported CRC word")
        crc = struct.unpack("<I", word)[0]
        print(f"0x{crc:08x}\t{name}\tvmlinux\tEXPORT_SYMBOL")
