# microSD (and counterfeit cards)

The first card reported **999 GB**, named `APPSD`. Sparse tests suggested a much smaller capacity, but did not establish a reliable usable size. It was replaced by another suspect card advertising 7.65 GiB.

The replacement card failed sparse checks at and above 512 MiB. A single sequential write and read of its first 384 MiB matched SHA-256; a partition ending at 320 MiB was formatted and mounted, leaving about 289 MiB available. This is not a guarantee of future integrity. Its camera files were copied and checksum-verified before destructive tests. Never keep the only copy of important data on this card.

## Measuring the real capacity

`f3probe --destructive` took 21 minutes and reported "damaged, usable size 0 bytes", which was wrong: the card did hold data. So `tools/sd-capacity-probe.sh` does a simpler direct-I/O test:

1. Write unique 16 MiB blocks (a header plus random data) at chosen offsets with `oflag=direct conv=fsync`.
2. Drop caches, read every block back with `iflag=direct`, compare SHA-256.

```sh
doas sh tools/sd-capacity-probe.sh /dev/mmcblk1                       # coarse: 0 MiB … 950 GB
doas env OFFSETS="0 2048 3072 3584 3712 3840 4096" sh tools/sd-capacity-probe.sh /dev/mmcblk1
```

**Destructive:** it overwrites data at those offsets.

The boundary was not stable between runs (4096 MiB passed once and failed later). Sparse samples cannot verify the intervening space or establish a safe capacity; even a full sequential pass cannot guarantee future reliability.

## Formatting

`tools/sd-format.sh SIZE_MIB [OWNER]` partitions up to `SIZE_MIB`, checks the last 16 MiB of the partition, and formats ext4 without `metadata_csum`, `metadata_csum_seed`, `64bit` and `orphan_file`. The tail check alone does not establish integrity for the whole partition. Review the script and device identity before using it; it destroys card data and changes `/etc/fstab`.

```sh
doas sh tools/sd-format.sh 3584 user
```

It mounts the card at `/mnt/sdcard` with `nofail`, so boot continues without it.

exFAT also works (the kernel has Samsung's `exfat`/`sdfat`) if the card must be readable on Windows or phones, but it has no permissions or symlinks.

`lsblk` is not in the minimal image: `apk add lsblk`.
