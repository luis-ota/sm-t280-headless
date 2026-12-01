"""Print validated MBR or GPT offsets for this tablet's combined image."""

import json
import struct
import sys

with open(sys.argv[1], "rb") as image:
    mbr = image.read(512)
    gpt_header = image.read(512)

if len(mbr) != 512 or mbr[510:512] != b"\x55\xaa":
    raise SystemExit("Expected a raw MBR disk image")

partitions = []
for number in range(4):
    entry = mbr[446 + number * 16 : 462 + number * 16]
    _, _, kind, _, start, sectors = struct.unpack("<B3sB3sII", entry)
    if kind and sectors:
        partitions.append(
            {
                "number": number + 1,
                "type": kind,
                "offset": start * 512,
                "size": sectors * 512,
            }
        )

if partitions and partitions[0]["type"] == 0xEE:
    if gpt_header[:8] != b"EFI PART":
        raise SystemExit("Protective MBR has no valid GPT header")
    entries_lba, entry_count, entry_size = struct.unpack_from("<QII", gpt_header, 72)
    if entry_size < 128 or entry_size > 4096 or entry_count > 4096:
        raise SystemExit("Invalid GPT entry dimensions")
    partitions = []
    with open(sys.argv[1], "rb") as image:
        image.seek(entries_lba * 512)
        for number in range(entry_count):
            entry = image.read(entry_size)
            if entry[:16] != bytes(16):
                start, end = struct.unpack_from("<QQ", entry, 32)
                partitions.append(
                    {
                        "number": number + 1,
                        "type": "gpt",
                        "offset": start * 512,
                        "size": (end - start + 1) * 512,
                    }
                )

if len(partitions) != 2:
    raise SystemExit(f"Expected two subpartitions, found {len(partitions)}")
if max(part["offset"] + part["size"] for part in partitions) > 2 * 1024**3:
    raise SystemExit("Image exceeds the tablet's SYSTEM partition capacity")

if len(sys.argv) > 2 and sys.argv[2] == "root-offset":
    print(partitions[1]["offset"])
else:
    print(json.dumps(partitions, indent=2))
