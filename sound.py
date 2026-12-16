"""An acoustic miniature for the culture. No sample files or network access."""

import sys
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve
from scipy.io.wavfile import write

S = 48000
N = S * 40
rng = np.random.default_rng(0x51EDB10D)
t = np.arange(N) / S
U = rng.uniform
pi = np.pi


def seq(length):
    return np.arange(round(length * S)) / S


def air(n, lo, hi, order=2):
    b = butter(order, [lo, hi], fs=S, btype="bandpass", output="sos")
    x = sosfilt(b, rng.normal(size=n))
    return x / (1e-7 + x.std())


def env(a, points):
    return np.interp(a, *zip(*points))


def mod(x, f=17):
    z = np.arange(0, x[-1] + 2 / f, 1 / f)
    return np.interp(x, z, rng.normal(size=len(z)))


def lay(z, at, m, pan):
    where = round(at * S)
    size = min(len(m), N - where)
    if size <= 0:
        return
    pan = np.clip(pan, -0.98, 0.98)
    g = np.cos((pan + 1) * (pi / 4))
    h = np.sin((pan + 1) * (pi / 4))
    z[where : where + size, 0] += (m * g)[:size]
    z[where : where + size, 1] += (m * h)[:size]


def voice():
    return np.zeros((N, 2), np.float32)


breath, grit, silk, wing, leaf = [voice() for i in range(5)]
# Turbulence in the chest and mouth, long inhales and a dark, resonating exhale.
cycle = [
    (-0.0, 3.45, 0.53, 0),
    (3.15, 3.26, 0.7, 1),
    (6.96, 3.6, 0.8, 0),
    (10.5, 3.26, 0.88, 1),
    (14.07, 3.38, 1.0, 0),
    (17.45, 2.96, 1.05, 1),
    (20.66, 2.84, 0.73, 0),
    (23.52, 3.26, 0.63, 1),
    (26.68, 4.55, 1.05, 0),
    (31.17, 5.98, 1.31, 1),
    (37.29, 1.43, 0.30, 0),
    (39.0, 1.3, 1.65, 1),
]
for start, length, vol, out in cycle:
    x = seq(length)
    k = x / length
    if out:
        curve = (1 - np.exp(-k * 13.0)) * (1.0 - k) ** 1.34
    else:
        curve = np.sin(pi * k) ** 1.3 * (0.46 + 0.78 * k)
    curve *= vol * (1 + 0.066 * mod(x, 8) + 0.025 * mod(x, 37))
    lo = air(len(x), 36, 69, 3) * 0.47 + air(len(x), 81, 150) * 0.27
    # soft, irregular membrane vibration constrains the air column
    base = 58 if out else 52
    ph = 2 * pi * np.cumsum(base + 6 * np.sin(pi * k) - 6 * k + 1.27 * mod(x, 7)) / S
    w = (np.sin(ph) + 0.38 * np.sin(2 * ph + 0.4) + 0.17 * np.sin(3 * ph - 1.7)) * (
        0.87 + 0.12 * mod(x, 5)
    )
    throat = (
        air(len(x), 195, 352) * 0.23
        + air(len(x), 520, 985) * 0.092
        + air(len(x), 1030, 2700) * 0.049
    )
    lay(
        breath,
        start,
        curve * (0.135 * lo + 0.082 * w + 0.163 * throat) * (0.91 if out else 0.81),
        0.09 * np.sin(x * 1.7 + start),
    )
for ch in range(2):
    breath[:, ch] += 0.0065 * air(N, 87, 235) + 0.0021 * air(N, 370, 1430)
# Abrasion in short, overlapping strokes, envelopes driven by the change of medium.
strokes = [
    (0.0, 0.57, 0.33),
    (0.53, 1.65, 0.82),
    (2.3, 0.64, 0.56),
    (3.28, 0.96, 0.61),
    (4.1, 1.7, 0.49),
    (6.0, 1.14, 0.33),
    (7.4, 1.26, 0.57),
    (9.37, 2.12, 0.39),
    (11.72, 1.57, 0.87),
    (13.68, 0.95, 0.46),
    (14.47, 0.84, 0.67),
    (15.21, 1.65, 0.93),
    (16.83, 1.56, 1.11),
    (17.74, 0.92, 0.82),
    (19.26, 1.05, 0.28),
    (20.16, 1.26, 0.41),
    (21.32, 2.08, 0.67),
    (23.5, 1.42, 0.88),
    (24.82, 1.65, 0.57),
    (26.15, 1.67, 0.64),
    (28.16, 1.21, 0.51),
    (29.4, 2.52, 0.44),
    (31.35, 2.6, 0.39),
    (34.2, 1.12, 0.21),
    (37.26, 0.43, 0.16),
    (39.0, 1.2, 1.3),
]
for j, (start, length, amp) in enumerate(strokes):
    x = seq(length)
    z = x / length
    pp = U(-0.9, 0.9)
    contact = (
        air(len(x), 420, 1800) * 0.55
        + air(len(x), 2250, 5370) * 0.23
        + air(len(x), 5700, 9300) * 0.14
    )
    drag = np.abs(0.83 + 0.22 * mod(x, 33) + 0.31 * mod(x, 125) + 0.21 * mod(x, 8))
    e = np.sin(pi * z ** U(0.56, 1.9)) ** 1.72
    lay(silk, start, 0.041 * amp * e * contact * drag, pp * (1.0 - 1.7 * z))
# Dry mineral grains with paired, decaying irregular contacts.
bursts = [
    (0.018, 0.49, 0.93),
    (0.73, 1.32, 0.82),
    (2.14, 1.63, 0.52),
    (4.1, 2.3, 0.44),
    (6.03, 0.8, 0.62),
    (7.7, 1.96, 0.36),
    (10.8, 2.74, 0.52),
    (14.15, 1.65, 0.65),
    (16.04, 2.86, 1.1),
    (18.21, 1.51, 0.66),
    (20.24, 2.07, 0.34),
    (22.37, 2.96, 0.69),
    (25.92, 1.9, 0.58),
    (28.0, 2.65, 0.51),
    (30.73, 1.29, 0.42),
    (32.43, 2.35, 0.20),
    (36.8, 0.64, 0.23),
    (39.0, 1.14, 1.28),
]
for j, (start, length, amp) in enumerate(bursts):
    center = U(-0.78, 0.78)
    for u in U(0, 1, int(length * U(111, 287))):
        x = seq(U(0.0016, 0.012))
        f = U(1550, 6850)
        damp = np.exp(-x * U(550, 1450))
        snd = (
            np.sin(2 * pi * f * x)
            + 0.52 * np.sin(2 * pi * 1.49 * f * x + 0.4)
            + rng.normal(0, 0.68, len(x))
        ) * damp
        volume = (
            amp
            * (0.008 + 0.10 * rng.random() ** 6)
            * (0.24 + 0.76 * np.sin(pi * u) ** 2)
        )
        pan = center * (1 - 2 * u) + U(-0.28, 0.28)
        lay(grit, start + u * length, volume * snd, pan)
        if U(0, 1) < 0.17:
            lay(grit, start + u * length + U(0.004, 0.026), volume * snd * 0.42, pan)
# Two asynchronous pairs of wings, with a slowly changing beating frequency.
for at, dur, pitch, amp, pan in [
    (0.07, 0.69, 167, 0.50, -0.55),
    (2.68, 1.06, 119, 0.65, 0.42),
    (5.72, 2.19, 145, 0.81, -0.76),
    (9.6, 1.7, 96, 0.53, 0.5),
    (12.16, 0.83, 172, 0.66, -0.4),
    (14.85, 2.6, 133, 0.8, 0.68),
    (16.8, 1.54, 95, 0.73, -0.68),
    (19.95, 0.72, 176, 0.21, 0.63),
    (21.99, 1.62, 151, 0.55, 0.55),
    (24.15, 2.3, 113, 0.67, -0.61),
    (26.47, 2.49, 185, 0.62, 0.69),
    (29.54, 2.68, 123, 0.61, -0.84),
    (32.16, 1.44, 103, 0.28, 0.3),
    (39.01, 1.0, 93, 0.98, 0.7),
]:
    x = seq(dur)
    z = x / dur
    for root in (pitch, pitch * 1.022):
        freq = root * (
            0.91 + 0.16 * np.sin(z * 4.76) + 0.042 * mod(x, 23) + 0.014 * mod(x, 121)
        )
        phase = 2 * pi * np.cumsum(freq) / S
        flutter = np.maximum(0, np.sin(phase + 0.44 * np.sin(phase))) ** 4
        buzz = (
            0.62 * np.sin(phase)
            + 0.25 * np.sin(2 * phase)
            + 0.19 * np.sin(phase * 3 + 0.34)
        )
        y = 0.58 * buzz + flutter * (
            0.82 * air(len(x), 331, 2857) + 0.23 * air(len(x), 3200, 4510)
        )
        lay(
            wing,
            at,
            0.05 * amp * np.sin(z * pi) ** 1.42 * y * (0.85 + 0.17 * mod(x, 12)),
            pan * (1 - 2 * z),
        )
# Fibres tearing on the bridge, and the final fracture of the sheet.
for at, length, amp, pan in [
    (0.08, 0.12, 0.32, 0.22),
    (2.54, 0.31, 0.25, -0.61),
    (6.86, 0.54, 0.32, 0.71),
    (10.71, 0.42, 0.29, -0.44),
    (13.7, 0.36, 0.44, 0.44),
    (16.07, 0.94, 0.33, -0.72),
    (17.13, 1.49, 0.69, -0.9),
    (18.42, 0.36, 0.72, 0.47),
    (21.82, 0.31, 0.24, -0.26),
    (25.75, 0.69, 0.39, -0.55),
    (28.58, 0.33, 0.24, 0.3),
    (32.84, 0.5, 0.16, 0.63),
    (38.99, 1.24, 0.82, -0.87),
]:
    for q in np.sort(U(0, 1, round(length * 166))):
        x = seq(U(0.005, 0.035))
        ph = 2 * pi * x * U(270, 1400)
        crack = (
            rng.normal(size=len(x)) * 0.74
            + 0.56 * np.cos(ph)
            + 0.72 * np.cos(ph * 2.35)
        )
        y = crack * np.exp(-x * U(143, 570)) * np.minimum(1.0, x * 4190)
        lay(
            leaf,
            at + length * q,
            amp * (0.17 + 0.83 * np.sin(q * pi)) * (0.008 + 0.128 * U(0, 1) ** 4) * y,
            pan * (1 - 2 * q),
        )
    x = seq(length)
    lay(
        leaf,
        at,
        amp
        * 0.039
        * (0.7 * air(len(x), 189, 631) + 0.51 * air(len(x), 980, 3310))
        * np.sin(pi * x / length),
        pan * 0.7,
    )
for at, amp in [
    (0.126, 0.29),
    (6.95, 0.24),
    (17.46, 0.61),
    (18.62, 0.32),
    (32.22, 0.39),
    (39.019, 0.86),
]:
    x = seq(0.51)
    lay(
        leaf,
        at,
        amp
        * (
            0.34 * np.sin(2 * pi * x * (46 + 74 * np.exp(-x * 14)))
            + 0.057 * air(len(x), 86, 880)
        )
        * (1.0 - np.exp(-330 * x))
        * np.exp(-9 * x),
        0.0,
    )
leaf[:] = sosfilt(butter(2, 9180, fs=S, output="sos"), leaf, axis=0)
layers = {"lung": breath, "sand": grit, "friction": silk, "wings": wing, "paper": leaf}
if "--stems" in sys.argv:
    Path("stems").mkdir(exist_ok=True)
    for k, v in layers.items():
        write(f"stems/{k}.wav", S, v.astype(np.float32))


def mix(raw, path):
    z = raw.copy()
    for ch in (0, 1):
        r = seq(0.45)
        room = air(len(r), 380, 5600) * np.exp(-r / 0.063)
        room[: round(0.014 * S)] = 0
        z[:, ch] += 0.093 * fftconvolve(raw[:, 1 - ch], room / np.linalg.norm(room))[:N]
    z[:] = sosfilt(butter(2, 30, fs=S, btype="highpass", output="sos"), z, axis=0)
    master = np.tanh(3.66 * z) * 0.874
    master *= env(
        t,
        [
            (0, 0),
            (0.025, 1),
            (37.3, 1),
            (38.4, 0.68),
            (38.936, 0.14),
            (39, 1),
            (39.78, 1),
            (40, 0),
        ],
    )[:, None]
    print(path, "peak", np.max(abs(master)), "rms", np.sqrt((master**2).mean()))
    write(path, S, np.round(master * 32767).astype("<i2"))


mix(breath + 0.83 * grit + 0.77 * silk + 0.87 * wing + 0.93 * leaf, "culture.wav")
if "--compare" in sys.argv:
    cut = env(
        t, [(0, 1), (17.64, 0.89), (17.997, 0.03), (18.18, 0.08), (18.29, 1), (40, 1)]
    )[:, None]
    mix(
        (0.71 * breath + 1.52 * wing + 0.64 * silk + 1.46 * leaf + 0.6 * grit) * cut,
        "fault.wav",
    )
