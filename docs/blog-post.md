# Reviving a 2016 Samsung tablet as a headless Linux box (with an AI pair)

*How an old Galaxy Tab A 7.0 (SM-T280) went from "ERROR: root partition not found" to Wi-Fi, Tailscale, zram, a live terminal on its screen and a local LLM, and everything that broke on the way.*

> **Update — the kernel experiment:** After the events below, an experimental rebuilt kernel booted on the tablet with Wi-Fi, USB SSH and zram working. Docker 27.3.1 ran an Alpine ARMv7 container using `vfs` and `--network none`. Container networking and Coolify remain unverified, and the old kernel and OS are not appropriate for untrusted workloads. The build notes and recovery caveats are in [sm-t280-kernel](https://github.com/luis-ota/sm-t280-kernel).
>
> **Storage correction:** The sparse tests described below did not establish a reliable capacity for the first counterfeit card. A replacement card failed tests at higher offsets; a single sequential write/read verified its first 384 MiB, and a smaller ext4 partition currently provides about 289 MiB. Neither test guarantees future integrity. The camera photos on the replacement card were backed up and checksummed before destructive testing.

---

## The starting point

The tablet had already run postmarketOS once. It booted, the desktop worked, but Wi-Fi never did. Then it stopped booting altogether: the initramfs printed **`ERROR: root partition not found`**.

The goal was modest: reinstall the smallest possible system, SSH into it, and fix Wi-Fi. "Smallest possible" meant no desktop, no display manager, OpenRC, and key-only SSH.

I did the work with an AI coding agent driving a shell on my laptop. It ran commands, read logs and wrote scripts, while I handled the physical parts: buttons, cables, Download Mode. A lot of this post is about where that collaboration was fast, and where the hardware simply refused.

## Problem 1: the tablet wasn't even visible

First attempt: "can you see it?" No. `lsusb` wasn't installed, and walking `/sys/bus/usb/devices` showed an ESP32 debugger and the webcam, but no Samsung device. Download Mode said *"Downloading… Do not turn off target"*, yet nothing showed up on the bus.

The fix was boring: a different cable and port. Later the tablet appeared as `18d1:d001 SAMSUNG_Android` with an RNDIS interface (the broken postmarketOS initramfs), and in Download Mode as `04e8:685d`.

**Lesson:** a charge-only cable looks exactly like a dead device.

## Problem 2: the port was archived

The current pmaports tree had moved `samsung-gtexswifi` to `device/archived/`: the maintainer had no account on the new GitLab. The **v24.12** branch still had the device package and published binaries, so that became the base, knowing it was end-of-life and that this box should never face the internet directly.

Reading the PIT with Heimdall (read-only) gave the most important fact of the whole project: the Android `boot.img` lives in a partition called **`KERNEL`**. **`BOOT` is Samsung's first-stage bootloader.** Flashing the "obvious" partition would have bricked the tablet.

## Problem 3: pmbootstrap vs. an old branch, inside Docker

The host is Arch Linux, and I let the agent use Docker instead of sudo. That turned image building into a series of small fights:

1. **pmbootstrap 3.12.1** failed in initramfs generation: `failed to stat /usr/bin/blkid`. Newer pmbootstrap assumes the merged-`/usr` layout that v24.12 doesn't fully have.
2. **pmbootstrap 3.0.0** wanted `origin/master` in pmaports (the repo now uses `main`), then crashed on `KeyError: 'v3.21'`.
3. **pmbootstrap 3.3.0** worked, but `modprobe loop` failed in the container. Mounting the host's `/lib/modules` read-only fixed that.
4. Then `Failed to find loop device`: a container's `/dev` has no loop nodes until you `mknod` them.
5. Then `Unable to find the first partition of /dev/loop0`: there's no udev in a container to create `loop0p1`. A 9-line patch to pmbootstrap creates the partition nodes from `/sys/class/block/*/dev`.
6. A sneaky one: an earlier failed run had left `loop0` attached to a *deleted* image file. The next build wrote the finished filesystem into that ghost, and the image on disk was all zeros. The agent noticed because the verification script found no MBR, traced the `(deleted)` backing file in the log, and recovered the image straight from the loop device.

Before flashing, a verification step mounted the root partition read-only and checked the label, the SSH key and the SSH service. The image was converted to **Samsung's sparse format (strategy 1)**; plain `img2simg` output doesn't flash.

```
heimdall flash --SYSTEM system.img --KERNEL boot.img
```

It booted. SSH over USB at `172.16.42.1` worked with my key: **33 MiB of RAM used** and 44 MiB on disk.

## Problem 4: Wi-Fi, the real boss fight

The kernel config said `# CONFIG_SPRDWL is not set`, which looked like the answer. It wasn't: that's a different chip. This tablet has a **Spreadtrum SC2331 (Marlin)**, and its driver (`CONFIG_SC2331=m`) produces a module confusingly named `sprdwl.ko`.

A community-built module matched the kernel's vermagic and loaded cleanly, then failed with `sdio is not ready`. The chip has to be *booted* first:

1. Power it via `/dev/power_ctl` ioctls.
2. Talk HDLC over **UART** to upload a first-stage loader (FDL).
3. Upload the firmware over **SDIO** through `/dev/download`.
4. Send RF calibration: a generic config, plus **this tablet's factory calibration**, stored in the `prodnv` partition.

Someone had already reverse-engineered this sequence for the same tablet: [jjjpanda/sm-t280](https://github.com/jjjpanda/sm-t280). Their loader expected exact SHA-256 hashes for the firmware and the module, and the files I had gathered matched.

What was missing was data unique to my tablet:

- I imaged `efs` and `prodnv` off the device first (read-only), then pulled `connectivity_calibration.back.ini` and the factory MAC out of the images with `debugfs`, never touching the live partitions.
- The loader needed the field layout used to pack the calibration. The agent extracted it from the vendor's Android `download` binary by parsing its ELF data (never executing it): 80 config fields and 53 calibration fields, validated for widths and ordering.

The loader ran: UART handshake `SPRD3`, FDL ACKs, chip ID `0x00233102`, six 128 KiB firmware chunks, calibration, `insmod`… and **`wlan0` appeared.**

### The scan that found networks but returned nothing

`iw scan` timed out, while the kernel log clearly listed nearby networks. Reading the driver source explained it: `wlan_cfg80211_scan` records the scan request *after* the synchronous firmware command returns, and the firmware can deliver "scan done" before that. The completion hits a NULL request and gets dropped.

The workaround needs no kernel change: run the caller at real-time priority (`chrt -f 95`) so it records the request before the result arrives. Then the scan returned my network at −38 dBm.

### The password, without ever seeing it

My laptop was already on that Wi-Fi. Instead of typing the password into a chat, a small script reads it from NetworkManager, derives the WPA PSK in memory (PBKDF2), and streams it over SSH into a root-only file on the tablet. The passphrase never appeared in the terminal, in logs or in the repo. `wpa_supplicant` then logged `Key negotiation completed`, and DHCP gave the tablet an address.

## Problem 5: making it a real little server

- **Tailscale:** the Alpine OpenRC service died with `Could not parse iab`: it drops capabilities through ambient sets, which Linux 3.10 doesn't have. A plain OpenRC service fixed that. Next came `exec: "iptables": executable file not found` (there is no nf_tables on 3.10): install `iptables-legacy` and symlink it to `iptables`. Rule checks still failed, so `--netfilter-mode=off`. Then it joined the tailnet, and I disabled key expiry for it.
- **btop:** sometimes 2 cores, sometimes 4. The vendor kernel hot-plugs cores (`we gonna plugin cpu1` in dmesg). That's not a bug.
- **uv:** Alpine's 0.5.x was replaced by Astral's official armv7 musl build (0.13.x).
- **tmux by default:** interactive SSH logins attach to one shared session, `main`.

## Problem 6: the kernel kept saying "not set"

Several features were simply not compiled in. Rebuilding the whole kernel would risk the closed Wi-Fi module, so the agent built **out-of-tree modules** against the running kernel instead:

- **Module versions:** there was no `Module.symvers`, so it read every exported symbol CRC straight from the live kernel (`/proc/kallsyms` + `/dev/kmem`) and generated one.
- **`Unknown symbol _GLOBAL_OFFSET_TABLE_`:** Debian's GCC defaults to PIE. Fixed with `-fno-pie -fno-pic`.
- **`unknown relocation: 10`:** GCC's armhf default is Thumb-2, and the 3.10 module loader only understands ARM relocations. Fixed with `-marm`.

That produced:

- **zram:** postmarketOS's `zram-init` ran at every boot and silently created nothing, because the kernel had no zram. Building the staging driver as a module gave **1.1 GB of compressed swap**.
- **Bluetooth:** `hci_uart` now loads, but the SC2331 still needs a vendor init (PSKEY over UART) that BlueZ doesn't know. Not done yet.

## Problem 7: the screen showed a frozen splash, upside down

The panel was stuck on the boot splash "Starting…". I had disabled the splash-killer service earlier because it showed as "crashed", so nothing cleared the screen. On top of that, the kernel has **no framebuffer console**, so a text terminal on the display was impossible.

So the agent wrote a renderer: a Python service that captures the tmux pane (with colours) and draws it into `/dev/fb0` with Pillow. The panel is mounted upside down, so frames are rotated 180°, or 90° into landscape when that allows a bigger font. The first landscape attempt came out **solid red**: `rotate(expand=True)` misbehaved. Exact `transpose()` fixed it. The renderer runs at nice 19 so it never competes with real work. Now the tablet's screen shows whatever I'm doing over SSH.

## Problem 8: "does it have a GPU?"

Yes: a Mali-400 MP2, with no compute API (no OpenCL or Vulkan, and no open driver on this kernel). btop can't show it. But the vendor driver exposes `utilization_gp_pp` in debugfs (0–256), plus the clock in sysfs. That became `gputop` and a `GPU 0% idle` segment in the tmux status bar.

## Problem 9: Bun

Bun has no 32-bit ARM build. Running the aarch64 build under `qemu-aarch64`: every QEMU user build from 5.0 to 9.1 **segfaults at startup** on this kernel, even `--version`. JavaScriptCore also reserves more virtual memory than a 32-bit address space has. Dead end, documented.

## Problem 10: an LLM on a 2016 tablet

The research subagent found no Alpine armv7 package for llama.cpp, so the agent cross-compiled it **static, Cortex-A7 + NEON** in Docker. Results:

- **SmolLM2-135M Q4_0:** 18.8 tok/s prompt, **10.9 tok/s generation**. Fast, but it answered a Portuguese greeting with gibberish.
- **Qwen3-0.6B Q4_0:** much smarter, but only 0.4 tok/s, measured while something else was hammering the system.

That "something else" was problem 11.

## Problem 11: the 999 GB microSD

The card announced **999 GB, name `APPSD`**. Classic fake.

- `f3probe --destructive` ran for **21 minutes** and concluded "damaged, usable size **0 bytes**". The card plainly stored data, so I didn't trust it on this kernel.
- A simpler test wrote unique 16 MiB blocks with direct I/O at increasing offsets and read them back. Everything up to 4 GB came back intact; everything from 8 GB came back as garbage.
- Narrowing it down, the boundary *moved between runs*: 4096 MiB passed once and failed later. The last stable good block was 3712 MiB.
- Final layout: a **3.5 GiB** partition. The first format attempt failed its end-of-partition check, and there was a second trap: modern `mkfs.ext4` enables `metadata_csum` and `64bit`, which Linux 3.10 can't use read-write. Formatting without those features, with a verified tail block, produced a working **3.4 GB ext4 card**.

Meanwhile, that probe was why chat generation had dropped to **0.1 tok/s**: random-data generation plus synchronous writes to a slow card pushed the load average to 8, with 47% of CPU in the kernel.

## Problem 12: Coolify and Docker

I wanted the tablet visible in my Coolify setup. A research subagent checked the kernel config against moby's `check-config.sh`: **no network/PID/IPC/UTS namespaces, no memory cgroup, no veth or bridge, no overlayfs** (that only landed in Linux 3.18). Coolify validates servers by installing Docker, and it documents amd64/arm64 only. With this kernel, no container runtime can work.

The pragmatic route is a node_exporter over Tailscale for monitoring. Building a Docker-capable kernel is the next experiment.

## What I'd tell someone starting this

1. **Read the PIT before flashing anything.** `KERNEL` ≠ `BOOT` on Spreadtrum Samsungs.
2. **Back up `efs` and `prodnv` first.** Your Wi-Fi calibration and MAC live there.
3. **Verify images before flashing**: mount them read-only and check the label, keys and services. That caught a zero-filled image.
4. **Old kernels need old assumptions:** no ambient capabilities, no nf_tables, no fbcon, no `metadata_csum`, ARM (not Thumb) modules.
5. **Never trust a microSD's label**, and don't fully trust f3 on an odd kernel either. Measure with direct I/O.
6. **Benchmark on an idle system.** A background disk test made a 10.9 tok/s model crawl at 0.1.

The tablet now idles at a couple of watts, a few reais of electricity per month, shows a live terminal on its screen, and answers simple questions with a tiny language model. Not bad for a device its manufacturer abandoned years ago.

*Everything (scripts, OpenRC services, build recipes and these notes) is in this repository. Vendor firmware and per-device calibration are not; you extract your own.*
