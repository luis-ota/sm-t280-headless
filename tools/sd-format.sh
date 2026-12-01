#!/bin/sh
# Repartition a (counterfeit) microSD to a verified size and format it as ext4
# with features the 3.10 kernel understands. DESTROYS ALL DATA ON THE CARD.
#
# Usage: doas sh sd-format.sh SIZE_MIB [OWNER] [DEVICE]
#   SIZE_MIB  end of the partition, at or below the last offset that
#             sd-capacity-probe.sh verified as good (leave a margin).
#   OWNER     user that should own the mount point (default: user)
#   DEVICE    block device (default: /dev/mmcblk1)
set -eu
size_mib=${1:?usage: sd-format.sh SIZE_MIB [OWNER] [DEVICE]}
owner=${2:-user}
dev=${3:-/dev/mmcblk1}
part=${dev}p1
grep -q "^${dev}" /proc/mounts && { echo "card is mounted; aborting"; exit 1; }

dd if=/dev/zero of="$dev" bs=1M count=8 conv=fsync oflag=direct 2>/dev/null
parted -s "$dev" mklabel msdos mkpart primary ext4 1MiB "${size_mib}MiB"
partprobe "$dev" 2>/dev/null || blockdev --rereadpt "$dev" || true
sleep 2
[ -b "$part" ] || mknod "$part" b 179 129

# Verify the last 16 MiB of the partition really stores data (direct I/O).
end_mib=$(( $(cat "/sys/class/block/${part##*/}/size") / 2048 ))
off=$((end_mib - 16))
head -c 16777216 /dev/urandom > /tmp/sdtail.bin
dd if=/tmp/sdtail.bin of="$part" bs=1M seek="$off" count=16 conv=fsync oflag=direct 2>/dev/null
echo 3 > /proc/sys/vm/drop_caches
want=$(sha256sum < /tmp/sdtail.bin | cut -d' ' -f1)
got=$(dd if="$part" bs=1M skip="$off" count=16 iflag=direct 2>/dev/null | sha256sum | cut -d' ' -f1)
rm -f /tmp/sdtail.bin
if [ "$want" != "$got" ]; then
    echo "End-of-partition check FAILED at ${off} MiB; choose a smaller SIZE_MIB." >&2
    exit 1
fi
echo "End-of-partition check OK"

# Linux 3.10 cannot mount metadata_csum/64bit/orphan_file filesystems read-write.
mkfs.ext4 -q -F -L sdcard -m 0 \
    -O ^metadata_csum,^metadata_csum_seed,^64bit,^orphan_file "$part"
uuid=$(blkid -s UUID -o value "$part")
sed -i '/[[:space:]]\/mnt\/sdcard[[:space:]]/d' /etc/fstab
echo "UUID=${uuid} /mnt/sdcard ext4 rw,noatime,nofail 0 2" >> /etc/fstab
mkdir -p /mnt/sdcard
mount /mnt/sdcard
chown "$owner:$owner" /mnt/sdcard
df -h /mnt/sdcard
