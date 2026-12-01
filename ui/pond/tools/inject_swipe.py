"""Inject a synthetic single-finger swipe into the touchscreen evdev node (test only)."""
import struct
import sys
import time

x0, y0, x1, y1, steps = (int(v) for v in sys.argv[1:6])
ev = struct.Struct("IIHHi")
with open("/dev/input/event3", "wb", buffering=0) as f:
    def emit(*events):
        f.write(b"".join(ev.pack(0, 0, t, c, v) for t, c, v in events) + ev.pack(0, 0, 0, 0, 0))

    emit((3, 47, 0), (3, 57, 1), (3, 53, x0), (3, 54, y0))
    for i in range(1, steps + 1):
        time.sleep(0.016)
        emit((3, 53, x0 + (x1 - x0) * i // steps), (3, 54, y0 + (y1 - y0) * i // steps))
    time.sleep(0.03)
    emit((3, 57, -1))
