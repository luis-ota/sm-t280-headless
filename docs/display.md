# Screen: mirroring tmux on the panel

The kernel has `CONFIG_FRAMEBUFFER_CONSOLE` disabled, so there is no text console on the display: after boot the panel keeps showing the frozen pbsplash "Starting…" frame. The bootloader's `fbcon=rotate:2` does nothing without fbcon.

Instead of rebuilding the kernel, `tablet-screen` runs `tmux-screen.py`, which draws the active pane of the shared tmux session `main` straight into `/dev/fb0`:

- `tmux capture-pane -p -e` plus `display-message` for cursor and size.
- ANSI SGR colours (16, 256 and truecolor), bold and reverse video, rendered with DejaVu Sans Mono via Pillow.
- Redraws only when content changes (SHA-1 of the captured frame), every 0.5 s.
- The panel is mounted upside down: portrait frames are rotated 180°. When landscape gives a larger font (wide SSH windows), frames are rotated 90° instead.
- Runs as the admin user in the `video` group at nice 19, so it never steals CPU from real work.

`rootfs/home/user/.profile` attaches interactive SSH logins to the same session (`tmux new-session -A -s main`), so the screen shows whatever you are doing. Non-interactive `ssh tablet 'cmd'` and `scp` are unaffected.

Packages: `py3-pillow font-dejavu tmux` (and `uv`).

```sh
doas rc-update add tablet-screen default
doas rc-service tablet-screen start
```

## Reading the framebuffer from your computer

Useful for checking what the panel shows (800×1280, 32 bpp, stride 3200, BGRA):

```sh
ssh tablet 'doas cat /dev/fb0' | head -c 4096000 > fb.raw
uv run --with pillow python -c '
from PIL import Image
d=open("fb.raw","rb").read()
Image.frombuffer("RGBA",(800,1280),d,"raw","BGRA",3200,1).save("screen.png")'
```

## GPU

The Mali-400 MP2 has no compute API on this kernel (no DRM/lima, only the vendor Utgard driver). It can still be observed:

- `gpu-status`: one line for the tmux status bar (usage % and clock).
- `gputop`: live usage bars (total, GP, PP), clock, active pixel cores and GPU memory.

Usage comes from `/sys/kernel/debug/mali0/utilization_*` (0–256 scale), so debugfs must be mounted (`debugfs /sys/kernel/debug debugfs defaults,nofail 0 0` in fstab). btop cannot show it: btop only supports NVIDIA/AMD/Intel and Alpine builds it with `GPU_SUPPORT=false`.

CPU cores appear and disappear in btop because the vendor kernel hot-plugs cores (`we gonna plugin cpu1` in dmesg). That is power management, not a bug.
