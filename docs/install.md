# Installing headless postmarketOS

## 1. Enter Download Mode

Power off, then hold **Power + Home + Volume Down**; press **Volume Up** on the warning screen. Linux sees the tablet as `04e8:685d`.

Read the partition table first (nothing is written):

```sh
heimdall print-pit --no-reboot
```

Relevant partitions:

| Partition | Content | Size |
| --- | --- | --- |
| `KERNEL` (`mmcblk0p20`) | Android `boot.img` (with DHTB header) | 16 MiB |
| `SYSTEM` (`mmcblk0p25`) | postmarketOS disk image | 2 GiB |
| `RECOVERY` | keep | 16 MiB |

**`BOOT` is Samsung's first-stage bootloader. Never flash it.**

## 2. Build the image (Docker)

pmbootstrap 3.12 fails on this archived v24.12 port (initramfs generation can't find `/usr/bin/blkid`). pmbootstrap **3.3.0** works, with the patch in `patches/` so loop partition nodes exist inside a container without udev.

```sh
git clone --depth 1 --branch v24.12 https://gitlab.postmarketos.org/postmarketOS/pmaports.git pmaports
git -C pmaports update-ref refs/remotes/origin/master HEAD   # pmbootstrap 3.3.0 reads origin/master
git clone --depth 1 --branch 3.3.0 https://gitlab.postmarketos.org/postmarketOS/pmbootstrap.git pmbootstrap-legacy
git -C pmbootstrap-legacy apply ../patches/pmbootstrap-3.3.0-loop-partition-nodes.patch
mkdir -p work-legacy ssh && echo 8 > work-legacy/version && cp ~/.ssh/id_ed25519.pub ssh/
docker build -t tablet-recovery-tools -f build/image/Dockerfile .
```

Key `build/image/pmbootstrap.cfg` settings: `ui = none`, `systemd = never` (OpenRC), `ssh_keys = True`, `extra_packages = openssh`.

```sh
docker run --rm --privileged -v "$PWD":/workspace -v /lib/modules:/lib/modules:ro \
  --entrypoint sh tablet-recovery-tools -c '
    for n in $(seq 0 31); do test -b /dev/loop$n || mknod /dev/loop$n b 7 $n; done
    uv run --no-project /workspace/pmbootstrap-legacy/pmbootstrap.py --as-root \
      -c /workspace/build/image/pmbootstrap.cfg install --no-split --no-sparse \
      --password "$(openssl rand -hex 24)"'
```

The random password is never used: SSH is key-only.

> [!NOTE]
> If a previous failed run left a loop device pointing at a deleted image, a later run may populate that stale device. Detach stale loop devices before rebuilding.

## 3. Convert and verify

The bootloader needs **Samsung sparse format, strategy 1**:

```sh
img2simg samsung-gtexswifi.img android-sparse.img
sm_sparse_image_tool samsungify --strategy 1 android-sparse.img system.img
```

`build/image/verify-images.sh` checks sizes (`boot.img` ≤ 16 MiB, image ≤ 2 GiB), mounts the root partition read-only, and checks the `pmOS_root` label, the authorized key and the SSH service.

## 4. Flash

```sh
heimdall flash --SYSTEM system.img --KERNEL boot.img
```

If the transfer stalls after `KERNEL`, re-enter Download Mode and flash `--SYSTEM` alone.

## 5. First login

The tablet exposes USB RNDIS at `172.16.42.1`. Give your host `172.16.42.2/24` on that interface (NetworkManager example, no default route):

```sh
nmcli connection add type ethernet ifname <usb-iface> con-name tablet-usb \
  ipv4.method manual ipv4.addresses 172.16.42.2/24 ipv4.never-default yes ipv6.method disabled
TABLET_USER=you host/ssh-tablet
```

## 6. Post-install basics

- Install `rootfs/` files; enable services: `rc-update add <service> default`.
- `rootfs/etc/local.d/headless.start` brings up loopback (no network manager in the image).
- Remove `kill-pbsplash` from the default runlevel; `tablet-screen` stops the splash instead.
- The RTC starts in 2014/2015; set the clock once (`date -u -s ...; hwclock -w -u`) until NTP is configured.

## Factory data backup

Before experimenting, copy `efs` (`mmcblk0p17`) and `prodnv` (`mmcblk0p18`) off the device and keep them private. They contain the Wi-Fi MAC and per-device RF calibration:

```sh
ssh tablet 'doas dd if=/dev/mmcblk0p17 bs=1M' > efs.img
ssh tablet 'doas dd if=/dev/mmcblk0p18 bs=1M' > prodnv.img
```
