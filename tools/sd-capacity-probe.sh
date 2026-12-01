#!/bin/sh
# Destructive capacity check: write unique 16 MiB blocks at increasing offsets,
# flush, then read every block back. Fake cards wrap writes onto earlier areas,
# so blocks past the real capacity read back wrong (or overwrite earlier ones).
set -u
dev=${1:-/dev/mmcblk1}
tmp=/tmp/sdprobe
rm -rf "$tmp"; mkdir -p "$tmp"
# Offsets in MiB.
offsets="${OFFSETS:-0 64 256 1024 2048 4096 8192 12288 16384 24576 32768 49152 65536 98304 131072 196608 262144 393216 524288 786432 950000}"
size_mib=$(( $(cat /sys/block/${dev##*/}/size) / 2048 ))
for o in $offsets; do
    [ $((o + 16)) -le "$size_mib" ] || continue
    # Unique, verifiable content per offset.
    { printf 'SDPROBE offset=%s\n' "$o"; head -c 16777200 /dev/urandom; } | head -c 16777216 > "$tmp/$o.bin"
    dd if="$tmp/$o.bin" of="$dev" bs=1M seek="$o" count=16 conv=fsync oflag=direct 2>/dev/null \
        || echo "write failed at ${o} MiB"
    sha256sum "$tmp/$o.bin" | cut -d' ' -f1 > "$tmp/$o.sha"
    rm -f "$tmp/$o.bin"
done
sync
echo 3 > /proc/sys/vm/drop_caches
good=0
for o in $offsets; do
    [ -f "$tmp/$o.sha" ] || continue
    got=$(dd if="$dev" bs=1M skip="$o" count=16 iflag=direct 2>/dev/null | sha256sum | cut -d' ' -f1)
    if [ "$got" = "$(cat "$tmp/$o.sha")" ]; then
        echo "OK   ${o} MiB"; good=$o
    else
        echo "BAD  ${o} MiB  (header: $(dd if="$dev" bs=1M skip="$o" count=1 iflag=direct 2>/dev/null | head -c 32 | tr -c '[:print:]' '.'))"
    fi
done
echo "Last good offset: ${good} MiB"
