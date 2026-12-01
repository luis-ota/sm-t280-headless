"""Mirror the active pane of the shared tmux session onto the tablet framebuffer.

The kernel has no framebuffer console, so this draws text directly to /dev/fb0.
The panel is mounted upside down, so each frame is rotated 180 degrees.
"""

import hashlib
import os
import re
import subprocess
import time

from PIL import Image, ImageDraw, ImageFont

SESSION = "main"
FB = "/dev/fb0"
FONT = "/usr/share/fonts/dejavu/DejaVuSansMono.ttf"
FONT_BOLD = "/usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf"
INTERVAL = 0.5

with open("/sys/class/graphics/fb0/virtual_size") as f:
    WIDTH, HEIGHT = (int(v) for v in f.read().strip().split(","))
with open("/sys/class/graphics/fb0/stride") as f:
    STRIDE = int(f.read())

BASE = [
    (0, 0, 0), (205, 49, 49), (13, 188, 121), (229, 229, 16),
    (36, 114, 200), (188, 63, 188), (17, 168, 205), (229, 229, 229),
    (102, 102, 102), (241, 76, 76), (35, 209, 139), (245, 245, 67),
    (59, 142, 234), (214, 112, 214), (41, 184, 219), (255, 255, 255),
]
DEFAULT_FG, DEFAULT_BG = (229, 229, 229), (0, 0, 0)
SGR = re.compile(r"\x1b\[([0-9;:]*)m")
fonts = {}


def color256(n):
    if n < 16:
        return BASE[n]
    if n < 232:
        n -= 16
        steps = [0, 95, 135, 175, 215, 255]
        return steps[n // 36], steps[n // 6 % 6], steps[n % 6]
    v = 8 + (n - 232) * 10
    return v, v, v


def apply_sgr(params, state):
    codes = [int(p) if p else 0 for p in re.split(r"[;:]", params)] or [0]
    i = 0
    while i < len(codes):
        c = codes[i]
        if c == 0:
            state.update(fg=None, bg=None, bold=False, reverse=False)
        elif c == 1:
            state["bold"] = True
        elif c == 22:
            state["bold"] = False
        elif c == 7:
            state["reverse"] = True
        elif c == 27:
            state["reverse"] = False
        elif 30 <= c <= 37:
            state["fg"] = BASE[c - 30]
        elif 90 <= c <= 97:
            state["fg"] = BASE[c - 82]
        elif 40 <= c <= 47:
            state["bg"] = BASE[c - 40]
        elif 100 <= c <= 107:
            state["bg"] = BASE[c - 92]
        elif c == 39:
            state["fg"] = None
        elif c == 49:
            state["bg"] = None
        elif c in (38, 48) and i + 1 < len(codes):
            key = "fg" if c == 38 else "bg"
            if codes[i + 1] == 5 and i + 2 < len(codes):
                state[key] = color256(codes[i + 2])
                i += 2
            elif codes[i + 1] == 2 and i + 4 < len(codes):
                state[key] = tuple(codes[i + 2:i + 5])
                i += 4
        i += 1


def tmux(*args):
    return subprocess.run(["tmux", *args], capture_output=True, text=True, check=False)


def font_for(columns, rows, width, height):
    for size in range(26, 7, -1):
        if size not in fonts:
            fonts[size] = (ImageFont.truetype(FONT, size), ImageFont.truetype(FONT_BOLD, size))
        cw = fonts[size][0].getlength("M")
        ch = size + max(2, size // 6)
        if columns * cw <= width and rows * ch <= height:
            break
    return size, fonts[size], cw, ch


def layout(columns, rows):
    """Use landscape when the session is wide enough that it gives larger text."""
    portrait = font_for(columns, rows, WIDTH, HEIGHT)
    landscape = font_for(columns, rows, HEIGHT, WIDTH)
    if landscape[0] > portrait[0]:
        return (HEIGHT, WIDTH), Image.Transpose.ROTATE_90, landscape[1:]
    return (WIDTH, HEIGHT), Image.Transpose.ROTATE_180, portrait[1:]


def render(text, cursor, columns, rows):
    canvas, rotation, ((regular, bold), cw, ch) = layout(columns, rows)
    image = Image.new("RGB", canvas, DEFAULT_BG)
    draw = ImageDraw.Draw(image)
    state = {"fg": None, "bg": None, "bold": False, "reverse": False}
    for y, line in enumerate(text.split("\n")[:rows]):
        x = 0
        pos = 0
        for match in list(SGR.finditer(line)) + [None]:
            end = match.start() if match else len(line)
            segment = line[pos:end]
            if segment:
                fg = state["fg"] or DEFAULT_FG
                bg = state["bg"]
                if state["reverse"]:
                    fg, bg = bg or DEFAULT_BG, fg
                left = x * cw
                if bg:
                    draw.rectangle([left, y * ch, left + len(segment) * cw, (y + 1) * ch], fill=bg)
                draw.text((left, y * ch), segment, font=bold if state["bold"] else regular, fill=fg)
                x += len(segment)
            if match:
                apply_sgr(match.group(1), state)
                pos = match.end()
    cx, cy = cursor
    draw.rectangle([cx * cw, cy * ch, (cx + 1) * cw, (cy + 1) * ch], outline=(255, 255, 255))
    return image.transpose(rotation)


def write(image):
    data = image.convert("RGBA").tobytes("raw", "BGRA")
    with open(FB, "r+b", buffering=0) as fb:
        if STRIDE == WIDTH * 4:
            fb.write(data)
        else:
            for row in range(HEIGHT):
                fb.seek(row * STRIDE)
                fb.write(data[row * WIDTH * 4:(row + 1) * WIDTH * 4])


def waiting_screen():
    image = Image.new("RGB", (WIDTH, HEIGHT), DEFAULT_BG)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT, 24)
    draw.text((20, 20), f"Waiting for tmux session '{SESSION}'...", font=font, fill=DEFAULT_FG)
    return image.transpose(Image.Transpose.ROTATE_180)


def main():
    last = None
    while True:
        info = tmux("display-message", "-p", "-t", SESSION,
                    "#{cursor_x} #{cursor_y} #{pane_width} #{pane_height}")
        if info.returncode:
            frame_key = b"waiting"
            if frame_key != last:
                write(waiting_screen())
                last = frame_key
            time.sleep(2)
            continue
        cx, cy, columns, rows = (int(v) for v in info.stdout.split())
        content = tmux("capture-pane", "-p", "-e", "-t", SESSION).stdout
        key = hashlib.sha1(f"{cx},{cy},{columns},{rows}\n{content}".encode()).digest()
        if key != last:
            write(render(content, (cx, cy), columns, rows))
            last = key
        time.sleep(INTERVAL)


if __name__ == "__main__":
    os.environ.setdefault("TMUX_TMPDIR", "/tmp")
    main()
