#!/bin/sh
set -eu

cd /workspace/kernel-reference
patches=/workspace/pmaports/device/testing/linux-samsung-gtexswifi
for name in gcc8-fix-put-user.patch replace-solaris-style-directive.patch printk-fix.patch fix-check-lxdialog-makefile.patch fix-check-lxdialog.patch; do
    if patch -p1 --dry-run < "$patches/$name" >/dev/null 2>&1; then
        patch -p1 < "$patches/$name"
    elif ! patch -p1 --reverse --dry-run < "$patches/$name" >/dev/null 2>&1; then
        echo "Cannot safely apply the existing downstream patch: $name" >&2
        exit 1
    fi
done

test -e include/linux/compiler-gcc12.h || ln -s compiler-gcc7.h include/linux/compiler-gcc12.h
touch .scmversion
mkdir -p /workspace/bluetooth-build
cp /workspace/kernel-running.config /workspace/bluetooth-build/.config
scripts/config --file /workspace/bluetooth-build/.config \
    --module BT_HCIUART --enable BT_HCIUART_H4 --disable LOCALVERSION_AUTO

make O=/workspace/bluetooth-build ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- \
    HOSTCFLAGS=-fcommon olddefconfig
make -j4 O=/workspace/bluetooth-build ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- \
    HOSTCFLAGS=-fcommon modules_prepare
cp /workspace/kernel-symbol-versions.tsv /workspace/bluetooth-build/Module.symvers
make -j4 O=/workspace/bluetooth-build ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- \
    HOSTCFLAGS=-fcommon KCFLAGS="-fno-pie -fno-pic -marm" M=drivers/bluetooth modules
modinfo /workspace/bluetooth-build/drivers/bluetooth/hci_uart.ko
