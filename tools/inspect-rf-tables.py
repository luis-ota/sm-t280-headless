"""Inspect vendor loader table records without executing the Android binary."""

import struct
import sys
import json
from pathlib import Path

from elftools.elf.elffile import ELFFile

with open(sys.argv[1], "rb") as source:
    elf = ELFFile(source)
    sections = [
        (int(section["sh_addr"]), section.data())
        for section in elf.iter_sections()
        if section["sh_type"] == "SHT_PROGBITS"
    ]
    data_section = elf.get_section_by_name(".data")
    data = data_section.data()


def string_at(address):
    for base, content in sections:
        offset = address - base
        if 0 <= offset < len(content):
            raw = content[offset:].split(b"\0", 1)[0]
            if raw and len(raw) < 100 and all(byte in b"_0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ" for byte in raw):
                return raw.decode("ascii")
    return None


records = {}
for offset in range(0, len(data) - 12 + 1, 4):
    pointer, value1, value2 = struct.unpack_from("<III", data, offset)
    key = string_at(pointer)
    if key and value1 < 8192 and value2 < 8192:
        records[offset] = {"key": key, "offset": value1, "width": value2}

if len(sys.argv) > 2:
    tables = {}
    for name, first_key, count in (("config", "conf_version", 80), ("calibration", "cali_version", 53)):
        starts = [offset for offset, row in records.items() if row["key"] == first_key]
        if len(starts) != 1:
            raise SystemExit(f"Expected one {first_key} table start")
        rows = [records[starts[0] + number * 12] for number in range(count)]
        if any(row["width"] not in (1, 2, 4) for row in rows):
            raise SystemExit("Unsupported RF field width")
        if [row["offset"] for row in rows] != sorted(row["offset"] for row in rows):
            raise SystemExit("RF table offsets are not ordered")
        tables[name] = rows
    Path(sys.argv[2]).write_text(json.dumps(tables, indent=2) + "\n")
    print("Extracted and validated 80 configuration and 53 calibration fields")
else:
    for offset, row in records.items():
        print(hex(offset), row["key"], row["offset"], row["width"])
