#!/bin/sh
# Build the staging zram driver as a module for the running 3.10.108 kernel.
# Reuses the prepared tree from build-bluetooth-module.sh.
set -eu

cd /workspace/kernel-reference
build=/workspace/bluetooth-build
scripts/config --file "$build/.config" --module ZRAM
make O="$build" ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- HOSTCFLAGS=-fcommon olddefconfig
grep -E '^CONFIG_ZRAM' "$build/.config"
make -j4 O="$build" ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- HOSTCFLAGS=-fcommon modules_prepare
cp /workspace/kernel-symbol-versions.tsv "$build/Module.symvers"
make -j4 O="$build" ARCH=arm CROSS_COMPILE=arm-linux-gnueabihf- \
    HOSTCFLAGS=-fcommon KCFLAGS="-fno-pie -fno-pic -marm" M=drivers/staging/zram modules
modinfo "$build/drivers/staging/zram/zram.ko"
