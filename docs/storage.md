# microSD (and counterfeit cards)

The card used during this project reported **999 GB**, named `APPSD`. It is a ~3.7 GB card with a forged capacity: writes beyond the real size are silently discarded.

## Measuring the real capacity

`f3probe --destructive` took 21 minutes and reported "damaged, usable size 0 bytes", which was wrong: the card did hold data. So `tools/sd-capacity-probe.sh` does a simpler direct-I/O test:

1. Write unique 16 MiB blocks (a header plus random data) at chosen offsets with `oflag=direct conv=fsync`.
2. Drop caches, read every block back with `iflag=direct`, compare SHA-256.

```sh
doas sh tools/sd-capacity-probe.sh /dev/mmcblk1                       # coarse: 0 MiB … 950 GB
doas env OFFSETS="0 2048 3072 3584 3712 3840 4096" sh tools/sd-capacity-probe.sh /dev/mmcblk1
```

**Destructive:** it overwrites data at those offsets.

The boundary was not stable between runs (4096 MiB passed once, failed later; the last stable good block was 3712 MiB). Cheap counterfeit cards behave like this, so leave a margin and keep nothing important on them.

## Formatting

`tools/sd-format.sh SIZE_MIB [OWNER]` partitions up to `SIZE_MIB`, verifies the last 16 MiB of the partition, and formats ext4 **without** `metadata_csum`, `metadata_csum_seed`, `64bit` and `orphan_file`. Modern `mkfs.ext4` enables those by default, and Linux 3.10 cannot use them.

```sh
doas sh tools/sd-format.sh 3584 user
```

It mounts the card at `/mnt/sdcard` with `nofail`, so boot continues without it.

exFAT also works (the kernel has Samsung's `exfat`/`sdfat`) if the card must be readable on Windows or phones, but it has no permissions or symlinks.

`lsblk` is not in the minimal image: `apk add lsblk`.
