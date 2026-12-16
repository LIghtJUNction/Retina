"""Mix the original generated foley with mechanical focus and agar changes."""

import numpy as np
from scipy.signal import butter, sosfilt
from scipy.io.wavfile import write
import subprocess
import sys
from pathlib import Path

S = 48000
n = 40 * S
t = np.arange(n) / S
r = np.random.default_rng(0x51EDB10D)
origin = np.frombuffer(
    subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            sys.argv[1],
            "-vn",
            "-ac",
            "2",
            "-ar",
            str(S),
            "-f",
            "f32le",
            "-",
        ]
    ),
    "<f4",
).reshape(-1, 2)[:n]
assert len(origin) == n


def band(x, lo, hi):
    return sosfilt(butter(3, [lo, hi], fs=S, btype="band", output="sos"), x, axis=0)


def curve(points):
    return np.interp(t, *zip(*points))[:, None]


def run(alt):
    # Place the dry sound close to the listener inside the magnifier.
    room = curve(
        [
            (0, 0.97),
            (2.59, 0.94),
            (2.96, 0.35),
            (3.65, 0.57),
            (7.94, 0.68),
            (8.59, 0.25),
            (8.74, 1),
            (12.8, 0.79),
            (15.32, 0.71),
            (15.4, 0.24),
            (16.6, 0.73),
            (19.5, 0.77),
            (21.1, 0.46),
            (21.38, 0.95),
            (25.8, 0.61),
            (27, 1),
            (33.7, 0.92),
            (34.8, 0.52),
            (35.6, 0.48),
            (37.69, 0.73),
            (38.8, 0.45),
            (39, 1),
        ]
    )
    mix = origin * room
    m = curve(
        [
            (0, 0),
            (2.96, 0),
            (3.38, 0.53),
            (6.9, 0.49),
            (8.63, 0),
            (15.4, 0),
            (15.6, 0.32),
            (18, 0.25),
            (21.2, 0),
            (40, 0),
        ]
    )
    slow = np.interp(t, [0, 2.93, 8.6, 15.4, 21.2, 40], [0, 2.93, 5.765, 16, 18.9, 40])
    close = np.column_stack([np.interp(slow, t, origin[:, i]) for i in [0, 1]])
    mix += band(close, 110, 4900) * m

    def seed(at, z, pan=0.0):
        off = round(at * S)
        end = min(off + len(z), n)
        mix[off:end] += z[: end - off, None] * np.sqrt([1 - pan, 1 + pan])

    def click(at, gain, pan, shift=1):
        x = np.arange(int(0.135 * S)) / S
        g = band(r.normal(0, 1, len(x)), 850 * shift, 7640 * shift)
        p = (
            0.48 * g + 0.25 * np.sin(x * 2 * np.pi * (345 * shift - 555 * x))
        ) * np.exp(-x * 110)
        p += 0.09 * np.sin(x * 2 * np.pi * (168 * shift - 134 * x)) * np.exp(-x * 27)
        seed(at, p * gain, pan)

    def brush(at, dur, vol, pan):
        x = np.arange(int(S * dur)) / S
        g = band(r.normal(0, 1, len(x)), 240, 3140)
        seed(
            at,
            g * np.sin(np.pi * x / dur) ** 2 * vol * (0.6 + 0.4 * np.cos(83 * x) ** 2),
            pan,
        )

    if alt:
        m = curve([(0, 0), (2.88, 0), (3.01, 1), (8.48, 1), (8.59, 0)])
        mix *= 1 - m
        mix += np.column_stack((close[:, 0], origin[:, 1])) * m
        brush(2.89, 0.38, 0.21, -0.5)
        brush(3.35, 0.4, 0.22, 0.6)
    else:
        brush(2.69, 0.57, 0.13, -0.15)
        for i in range(5):
            click(2.943 + i * 0.046, 0.28 - 0.036 * i, 0.38, 0.85 + i * 0.094)
        click(3.49, 0.24, 0.23, 0.77)
        click(8.535, 0.42, -0.25, 0.65)
        brush(8.38, 0.5, 0.105, 0.14)
    for at, pan, g in [(13, -0.49, 0.44), (13.8, 0.33, 0.25), (14.6, -0.11, 0.54)]:
        click(at, g, pan, 0.64)
        brush(at - 0.058, 0.23, 0.127, pan)
    brush(15.24, 0.62, 0.11, 0.38)
    brush(20.92, 0.85, 0.13, -0.4)
    brush(25.45, 0.92, 0.087, 0.12)
    brush(34.45, 0.84, 0.11, 0.42)
    click(35.38, 0.21, 0.34, 0.88)
    mix *= 0.88
    print("peak", abs(mix).max())
    write(
        Path(sys.argv[2]), S, np.round(np.clip(mix, -0.93, 0.93) * 32767).astype("<i2")
    )


run("--alt" in sys.argv)
