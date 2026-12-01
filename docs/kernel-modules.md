# Building modules for the running kernel (zram, hci_uart)

The v24.12 kernel ships without zram and without any Bluetooth HCI driver. Rebuilding and reflashing the kernel is risky (the closed Wi-Fi module must keep matching symbol CRCs), so these are built **out of tree** against the exact running kernel and loaded normally, never with `insmod -f`.

## Recipe

1. Source: <https://github.com/bfourk/android_kernel_samsung_gtexswifi> at `d2e4ebf84f685a87acd90650f998facdefe06c51`, plus the pmaports v24.12 patches for `linux-samsung-gtexswifi`.
2. Config: `zcat /proc/config.gz` from the tablet, then enable the wanted option as `=m`.
3. **Module.symvers**: there is no published one, so `build/kernel-modules/read-kernel-symbol-crcs.py` reads every `__kcrctab_*` word from the running kernel (`/proc/kallsyms` + `/dev/kmem`, `CONFIG_DEVKMEM=y`). That keeps modversions CRCs identical to the live kernel.
4. Build in Docker (`build/kernel-modules/Dockerfile.kernel`, Debian bookworm GCC 12 cross).

## Pitfalls that cost time

| Symptom | Cause | Fix |
| --- | --- | --- |
| `include/linux/compiler-gcc12.h` missing | 3.10 predates GCC 12 | symlink to `compiler-gcc7.h` |
| host tools fail to link | GCC 10+ defaults to `-fno-common` | `HOSTCFLAGS=-fcommon` |
| `Unknown symbol _GLOBAL_OFFSET_TABLE_` | Debian GCC defaults to PIE | `KCFLAGS="-fno-pie -fno-pic"` |
| `unknown relocation: 10` (`R_ARM_THM_CALL`) | GCC armhf defaults to Thumb-2; the 3.10 module loader only handles ARM relocations | add `-marm` to `KCFLAGS` |
| Kconfig can't find `init/Kconfig` | sparse checkout | use a full checkout |

Verify before copying: `readelf -rW x.ko | grep -c THM_` must be `0`, and `modinfo` must show `vermagic: 3.10.108 SMP preempt mod_unload modversions ARMv7`.

## zram

`CONFIG_ZRAM=m` (staging driver, LZO only on 3.10). The stock `zram-init` service runs but silently creates nothing because the driver is missing, and its `zstd` setting is meaningless here. Replace it:

```sh
doas install -m 644 zram.ko /lib/modules/3.10.108/extra/zram.ko
doas rc-update del zram-init default
doas rc-update add tablet-zram default
```

`tablet-zram` sizes the device at 75% of RAM (~1.1 GB), enables it as priority-100 swap and sets `vm.swappiness=100`.

## Bluetooth (unfinished)

`hci_uart.ko` with H4 builds and loads. The SC2331 still needs its vendor init: the PSKEY blob over UART and an attach method that BlueZ's `hciattach` does not know (`sprd`). The Android sources in the LineageOS device tree (`libs/libbt`) describe the sequence; porting it is future work.
