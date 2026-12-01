# pond: a native touch home for the SM-T280

A small C program that draws straight into `/dev/fb0` and reads the touchscreen and keys through evdev. The visual direction (plum pond, lily pads, pastel blocks, a pixel butterfly) is inspired by [Butterfly's Pond](https://www.butterfly.so/pond).

## Why not X11 or Python

Measured on the tablet (Linux 3.10, Mali-400 without a usable GPU driver):

| Path | Full-frame rate |
| --- | --- |
| Pygame on Xorg `fbdev` | ~10 fps, 48% CPU at peak |
| C + SDL2 on Xorg `fbdev` | 12 fps (14 fps for small partial updates) |
| Direct `memcpy` into `/dev/fb0` | ~250 fps |

Xorg's `fbdev` path, not the language, was the bottleneck, so pond skips X entirely for its own drawing.

Rendering keeps a cached home layer and a cached controls-sheet layer. A frame during a gesture is mostly memory copies plus the sheet offset. Shapes are drawn as anti-aliased horizontal spans, text comes from a pre-rendered Noto Sans atlas, and slow work (stats, `/proc` scans) never runs while something moves.

Measured with synthetic swipes injected into the touchscreen node (`tools/inject_swipe.py`), pulling the sheet down and dragging the brightness slider:

| Metric | p50 | p99 |
| --- | --- | --- |
| Work per frame | ~10 ms | ~13–21 ms |
| Frame interval | 16.6 ms (60 Hz) | ~20–22 ms |

This was measured with synthetic input, not a physical finger, and needs confirming by hand.

## What it does

- Home with a clock, app tiles, and a device card: CPU history bars, a RAM donut (estimated: this kernel has no `MemAvailable`), storage pills and Wi-Fi bars.
- Pull-down controls that follow the finger and settle with a spring: brightness (backlight sysfs) and speaker level (ALSA `SPKL`/`SPKR`, audible output not yet verified), plus a flip toggle that rotates pond only.
- Apps keep running under Xorg. Leaving one (Home key, back key, or the recents key) snapshots its last frame and freezes it with `SIGSTOP`; it shows as "nap". Recents lists parked apps with that snapshot, and returning restores the frame and resumes with `SIGCONT`. Freezing pauses playback as a side effect, and long pauses can drop network sessions.
- While pond is in front it holds an `EVIOCGRAB` on the touchscreen, so touches never leak into the hidden app.

The Lemuroid tile is honest: it says the Android runtime is not ready. The Waydroid images use 64-bit Binder with three contexts, and this kernel offers Binder protocol 7 with a single context.

## Build and install

```sh
./build.sh                                     # produces .build/pond
scp .build/pond tablet:/tmp/ && ssh tablet 'doas install -m755 /tmp/pond /usr/local/lib/tablet-ui/pond'
```

Install `rootfs/etc/init.d/tablet-ui`, `rootfs/usr/local/bin/tablet-ui-session` and an `/etc/conf.d/tablet-ui` based on `rootfs/etc/conf.d/tablet-ui.example`, then:

```sh
doas rc-update del tablet-screen default
doas rc-update add tablet-ui default
doas rc-service tablet-ui start
```

The session runs `pond --swap-rgb` first: the panel shows red and blue swapped compared with what `sprdfb` reports, so the framebuffer channel offsets are swapped before Xorg starts. Xorg uses `rootfs/usr/local/etc/tablet-caster/xorg.conf` (fbdev, `Rotate "UD"`, libinput touchscreen).

Warning: on this device, `apk add` runs the `postmarketos-mkinitfs` trigger, which regenerates `/boot/boot.img` from the old kernel in `/boot`. Back up `/boot` with checksums before installing packages.
