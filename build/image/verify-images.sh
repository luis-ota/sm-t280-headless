#!/bin/sh
set -eu

work=/workspace/work-legacy
boot="$work/chroot_rootfs_samsung-gtexswifi/boot/boot.img"
image="$work/chroot_native/home/pmos/rootfs/samsung-gtexswifi.img"

test -s "$boot"
test -s "$image"
test "$(stat -c %s "$boot")" -le 16777216
test "$(stat -c %s "$image")" -le 2147483648

printf 'Boot image: '
stat -c '%s bytes' "$boot"
printf 'System image: '
stat -c '%s bytes' "$image"
printf 'Image checksums:\n'
sha256sum "$boot" "$image"

uv run --no-project /workspace/image-layout.py "$image"
offset=$(uv run --no-project /workspace/image-layout.py "$image" root-offset)
for n in $(seq 0 31); do
    test -b /dev/loop$n || mknod /dev/loop$n b 7 "$n"
done
loop=$(losetup --find --show --read-only --offset "$offset" "$image")
rootfs=/mnt/tablet-image
mkdir -p "$rootfs"
trap 'umount "$rootfs"; losetup -d "$loop"' EXIT
mount -o ro "$loop" "$rootfs"
test "$(blkid -s LABEL -o value "$loop")" = pmOS_root
user=${TABLET_USER:-user}
test -f "$rootfs/home/$user/.ssh/authorized_keys"
cmp /workspace/ssh/*.pub "$rootfs/home/$user/.ssh/authorized_keys"
test -L "$rootfs/etc/runlevels/default/sshd"
test ! -d "$rootfs/usr/share/xfce4"
test -f "$rootfs/etc/ssh/sshd_config.d/00-headless.conf"
test -f "$rootfs/etc/doas.d/20-headless.conf"
printf 'SSH public key and boot service verified; XFCE absent.\n'
