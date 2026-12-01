# sm-t280-headless

Turn a **Samsung Galaxy Tab A 7.0 (2016), SM-T280** (`samsung-gtexswifi`) into a small headless Linux box: postmarketOS, SSH, working Wi-Fi, Tailscale, zram, a tmux mirror on the built-in screen, and a local LLM with llama.cpp.

📖 **The full story, with every problem and fix: [docs/blog-post.md](docs/blog-post.md).**

This repository holds the scripts, OpenRC services and documentation used to bring one of these tablets back to life. It does **not** redistribute vendor firmware, factory data or third-party code without a license; those are fetched or extracted locally (see [docs/wifi.md](docs/wifi.md)).

> [!WARNING]
> Flashing replaces the `KERNEL` and `SYSTEM` partitions. Never flash `BOOT`, `BOOT2`, `SBOOT*`, `efs`, `prodnv` or any calibration partition. Back up `efs` and `prodnv` before anything else (see [docs/install.md](docs/install.md)).

## Status

| Feature | Status | Notes |
| --- | --- | --- |
| Boot, SSH over USB (RNDIS) | ✅ Working | `172.16.42.1`, key-only SSH |
| Wi-Fi (SC2331 / Marlin) | ✅ Working | UART FDL + SDIO firmware + factory RF calibration, then `sprdwl`; 2.4 GHz WPA2 |
| DHCP, internet | ✅ Working | `dhcpcd` on `wlan0` only |
| Tailscale | ✅ Working | Alpine 1.76.6; `iptables-legacy`, `--netfilter-mode=off` |
| zram swap | ✅ Working | Kernel lacks zram; staging driver built as a module (LZO) |
| microSD | ⚠️ Experimental | The replacement counterfeit card has 289 MiB available; do not use it for important data ([docs/storage.md](docs/storage.md)) |
| Screen | ✅ Working | No fbcon in kernel; a Python renderer mirrors tmux to `/dev/fb0` |
| GPU (Mali-400 MP2) | 👀 Monitor only | `gputop` reads usage from debugfs; no compute API |
| Local LLM | ✅ Working | llama.cpp static ARMv7 NEON; SmolLM2-135M ≈ 11 tok/s |
| uv | ✅ Working | Official armv7 musl build |
| Bun | ❌ Not possible | No 32-bit ARM builds; QEMU user mode crashes on this kernel |
| Bluetooth | 🚧 Partial | `hci_uart` builds and loads; SC2331 PSKEY/attach not done |
| Docker / Coolify | 🧪 Docker tested; Coolify unverified | An experimental kernel ran an ARMv7 container without networking using `vfs`; see [the kernel repository](https://github.com/luis-ota/sm-t280-kernel). Coolify ARMv7 support remains a separate blocker. |

## Hardware

| | |
| --- | --- |
| SoC | Spreadtrum SC7730SW (sc8830), 4× Cortex-A7 @ 1.3 GHz, ARMv7 + NEON |
| RAM | 1.5 GB |
| Storage | 8 GB eMMC (`SYSTEM` partition = 2 GiB) + microSD |
| GPU | Mali-400 MP2 |
| Wi-Fi/BT | Spreadtrum SC2331 (Marlin) |
| Kernel | Downstream Linux 3.10.108 (postmarketOS v24.12 `linux-samsung-gtexswifi`) |

The device port is archived in current pmaports; this setup uses the **v24.12** branch, which still has it.

## Repository layout

```
build/image/           pmbootstrap container, config and image verification
build/kernel-modules/  out-of-tree builds (zram, hci_uart) against the running kernel
build/llm/             llama.cpp static ARMv7 cross-compile
host/                  scripts that run on your computer (SSH helper, Wi-Fi secret transfer)
patches/               pmbootstrap fix for building inside Docker (loop partition nodes)
rootfs/                files installed on the tablet (OpenRC services, configs, tools)
tools/                 on-device tools (microSD capacity probe/format, RF table extractor)
docs/                  detailed guides
```

## Quick start

1. **Install postmarketOS** (headless, OpenRC) and flash with Heimdall: [docs/install.md](docs/install.md).
2. **SSH in over USB:** `TABLET_USER=you host/ssh-tablet`
3. **Copy the overlay:** install the files from `rootfs/` (replace `user` with your user name in `doas.d` and `conf.d/tablet-screen`).
4. **Wi-Fi:** extract firmware and calibration, then run the loader: [docs/wifi.md](docs/wifi.md).
5. **Extras:** [screen mirror](docs/display.md), [zram and modules](docs/kernel-modules.md), [microSD](docs/storage.md), [LLM](docs/llm.md), [Tailscale and monitoring](docs/monitoring-and-coolify.md).

## Measured numbers

| Metric | Value |
| --- | --- |
| RAM used after boot (headless) | ~33 MiB |
| Root filesystem used (minimal image) | ~44 MiB |
| llama.cpp SmolLM2-135M Q4_0, 4 threads | 18.8 tok/s prompt, 10.9 tok/s generation |
| Wi-Fi signal near the router | −35 to −38 dBm, WPA2-PSK CCMP |

## Credits

- postmarketOS and the `samsung-gtexswifi` port (19atlas): <https://gitlab.postmarketos.org/postmarketOS/pmaports>
- Downstream kernel: <https://github.com/bfourk/android_kernel_samsung_gtexswifi>
- SC2331 bring-up research and loader: <https://github.com/jjjpanda/sm-t280>
- Wi-Fi module and notes: <https://github.com/19atlas/samsung-gtexswifi-pmos>
- LineageOS device tree / vendor blobs: <https://github.com/underscoremone>
- llama.cpp: <https://github.com/ggml-org/llama.cpp>

## License

MIT for the files in this repository. Referenced projects keep their own licenses; vendor firmware is proprietary and is never committed here.
