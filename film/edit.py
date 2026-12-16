#!/usr/bin/env python3
"""Re-cut a 1920x1080, 30 fps Retina take. Frame indices are zero-based."""

import argparse
import math
import os
import sys
from pathlib import Path
from functools import lru_cache
import numpy as np
import cv2 as cv
from PIL import Image, ImageFont, ImageDraw

ROOT = Path(__file__).resolve().parent
URL = "https://github.com/LIghtJUNction/Retina"
W, H, F = 1920, 1080, 30
cv.setNumThreads(3)
PAPER = (222, 239, 247)
INK = (20, 18, 30)
RUST = (22, 41, 143)
CORAL = (128, 171, 255)
LIGHT = (218, 236, 252)
TT = "/usr/share/fonts/truetype/"
CJK = "/usr/share/fonts/opentype/noto/"


def fontPath(env, *paths):
    for p in [os.getenv(env), *paths]:
        if p and Path(p).is_file():
            return p
    raise SystemExit("Missing font. Set " + env + " to a font path.")


fonts = {
    "song": fontPath("RETINA_SERIF", CJK + "NotoSerifCJK-Bold.ttc"),
    "hei": fontPath("RETINA_SANS", CJK + "NotoSansCJK-Bold.ttc"),
    "latin": fontPath(
        "RETINA_LATIN",
        TT + "artifacts/bodoni-moda/BodoniModa_700Bold.ttf",
        TT + "dejavu/DejaVuSerif-Bold.ttf",
    ),
    "mono": fontPath(
        "RETINA_MONO",
        TT + "artifacts/dm-mono/DMMono_400Regular.ttf",
        TT + "dejavu/DejaVuSansMono.ttf",
    ),
    "url": fontPath(
        "RETINA_URL",
        TT + "dejavu/DejaVuSans-Bold.ttf",
        TT + "liberation/LiberationSans-Bold.ttf",
    ),
}


def smooth(a, b, t):
    x = max(0.0, min(1.0, (t - a) / (b - a)))
    return x * x * (3 - 2 * x)


def gate(t, a, b, c, d):
    return smooth(a, b, t) * (1 - smooth(c, d, t))


def ink(url=URL):
    p = cv.QRCodeEncoder_Params()
    p.mode = cv.QRCodeEncoder_MODE_BYTE
    p.correction_level = cv.QRCodeEncoder_CORRECT_LEVEL_Q
    arr = cv.QRCodeEncoder_create(p).encode(url)
    return cv.copyMakeBorder(arr, 3, 3, 3, 3, cv.BORDER_CONSTANT, value=255)


qr = ink()


@lru_cache(128)
def letters(s, font, sz, tracking, wide):
    path = fonts[font]
    f = ImageFont.truetype(path, int(sz), index=2 if path.endswith(".ttc") else 0)
    pad = sz // 2
    width = math.ceil(f.getlength(s) + len(s) * (max(0, tracking) + 5) + sz * 2)
    img = Image.new("L", (width, sz * 3))
    d = ImageDraw.Draw(img)
    if tracking:
        x = pad
        for char in s:
            d.text((round(x), pad), char, font=f, fill=255)
            x += f.getlength(char) + tracking
    else:
        d.text((pad, pad), s, font=f, fill=255)
    m = np.array(img.crop(img.getbbox()))
    # Reserve space for the Chinese title even with wider fallback fonts.
    if s in ("200", "RETINA"):
        wide = min(wide, (665 if s == "200" else 285) / m.shape[1])
    if wide != 1:
        m = cv.resize(
            m, (max(1, int(m.shape[1] * wide)), m.shape[0]), interpolation=cv.INTER_AREA
        )
    return m


def blend(dst, img, m):
    if m.ndim == 2:
        m = m[..., None]
    if not isinstance(img, np.ndarray):
        img = np.uint8(img)
    dst[:] = dst + (img.astype(np.float32) - dst) * m


def typeon(
    im,
    s,
    x,
    y,
    sz,
    font="song",
    color=INK,
    a=1,
    spacing=0,
    align="left",
    wide=1.0,
    texture=None,
    reveal=1,
):
    if a <= 0:
        return
    m = letters(s, font, sz, spacing, wide)
    h, w = m.shape
    x = round(x - {"left": 0, "mid": w / 2, "right": w}[align])
    y = int(y)
    assert x >= 0 and y >= 0 and x + w <= W and y + h <= H, (s, x, y, w, h)
    sl = np.s_[y : y + h, x : x + w]
    target = im[sl]
    mm = m.astype(np.float32) * (a / 255)
    if reveal < 1:
        mm *= np.clip((reveal * (w + 96) - np.arange(w)) / 96, 0, 1)[None, :]
    if texture is not None:
        fill = cv.addWeighted(texture[sl], 0.29, np.full_like(target, color), 0.86, -10)
    else:
        fill = color
    blend(target, fill, mm)


def rule(im, pts, color, weight=1):
    cv.polylines(im, [np.rint(pts).astype(np.int32)], False, color, weight, cv.LINE_AA)


def circle(im, x, y, r, color, w):
    cv.circle(im, (int(x), int(y)), int(r), color, w, cv.LINE_AA)


def resize(img, w, h):
    return cv.resize(
        img, (w, h), interpolation=cv.INTER_AREA if w < img.shape[1] else cv.INTER_CUBIC
    )


def crop(im, px, py, z):
    if z <= 1.00001:
        return im.copy()
    offx = np.clip(px * z - W / 2, 0, W * (z - 1))
    offy = np.clip(py * z - H / 2, 0, H * (z - 1))
    return cv.warpAffine(
        im,
        np.float32([[z, 0, -offx], [0, z, -offy]]),
        (W, H),
        flags=cv.INTER_CUBIC,
        borderMode=cv.BORDER_REPLICATE,
    )


def defocus(im, sz=13):
    return cv.resize(
        cv.GaussianBlur(
            cv.resize(im, (480, 270), interpolation=cv.INTER_AREA), (sz, sz), 0
        ),
        (W, H),
        interpolation=cv.INTER_LINEAR,
    )


xx = np.arange(W, dtype=np.float32)[None, :] / W
yy = np.arange(H, dtype=np.float32)[:, None] / H
rng = np.random.default_rng(3425)
paper = np.clip(
    np.array(PAPER) + rng.normal(0, 1.9, (H, W, 1)) + (xx * 2 - 2 * yy)[:, :, None],
    0,
    255,
).astype("uint8")


def veil(im, plate, pct, side=0.55, span=0.44, right=False, slope=0.1):
    if pct <= 0:
        return
    s = np.clip(
        0.5 + (side - (1 - xx if right else xx) + slope * (yy - 0.5)) / span, 0, 1
    )
    s *= s * (3 - 2 * s)
    m = (s * pct).astype(np.float32)
    cv.blendLinear(im, plate, m * -1 + 1, m, dst=im)


def plate(original, dark=0):
    if dark:
        return cv.addWeighted(
            defocus(original), 0.124, np.full_like(original, (11, 10, 21)), 1, 0
        )
    return cv.addWeighted(defocus(original), 0.084, paper, 0.94, -1)


def clock(t):
    a = smooth(-1, 11.5, t)
    return (
        810 + t * 10.2 + (887 - 810 - t * 10.2) * a,
        794 - t * 11.7 + (683 - 794 + t * 11.7) * a,
        math.exp(math.log(214) + (math.log(1160) - math.log(214)) * a),
    )


track = np.loadtxt(
    os.getenv("RETINA_TRACK", ROOT / "track.csv"), delimiter=",", usecols=range(1, 11)
)


if (
    track.ndim != 2
    or not np.array_equal(track[:, 0], np.arange(75, 186))
    or not np.all(track[:, 1] == track[0, 1])
):
    raise SystemExit("Expected frames 75 to 185 for one cell in RETINA_TRACK.")


def state(pos):
    j = int(pos) - int(track[0, 0])
    k = pos - int(pos)
    f = track[j] * (1 - k) + track[j + 1] * k
    x, y, w = clock(pos / F)
    p = (f[2:4] - (x, y)) * W / w + (W / 2, H / 2)
    v = f[4:6]
    # Pre-switch span and theta from walk(). Reconstruct the next look direction.
    r = f[-1]
    az = math.atan2(v[1], v[0])
    angle = 0.76 - 0.39 * r
    following = track[j + 1] * (1 - k) + track[j + 2] * k
    hunger = np.clip(3.5 * (f[7] - following[7]) / 0.034, 0, 1)
    span = (4.7 + 17.3 * r * r + 4 * hunger) * W / w
    return p, [(az - angle), (az), (az + angle)], span, int(f[1])


def lens(im, src, p, angles, span, open_factor, alt=False):
    cx, cy = 1336, 533
    radius = max(4, int(429 * open_factor))
    pad = 16
    x0 = cx - radius - pad
    y0 = cy - radius - pad
    side = (radius + pad) * 2
    roi = im[y0 : y0 + side, x0 : x0 + side]
    hy, hx = np.mgrid[
        -radius - pad : radius + pad, -radius - pad : radius + pad
    ].astype(np.float32)
    rr = np.hypot(hx, hy) / radius
    z = 2.4
    power = (1 + 0.07 * rr**6) / z
    close = cv.remap(
        src,
        hx * power + float(p[0]),
        hy * power + float(p[1]),
        cv.INTER_CUBIC,
        borderMode=cv.BORDER_REFLECT_101,
    )
    close = cv.addWeighted(close, 1.08, cv.GaussianBlur(close, (7, 7), 0), -0.13, 10)
    glow = (
        13 * np.exp(-(((rr - 0.94) * 35) ** 2))
        - 44 * np.exp(-(((rr - 0.987) * 110) ** 2))
    ) * (0.77 - hy / radius * 0.35)
    close = cv.add(close, cv.merge([glow, glow, glow]), dtype=cv.CV_8U)
    blend(roi, close, np.clip((1 - rr) * radius + 0.8, 0, 1))
    circle(im, cx, cy, radius + 1, (30, 26, 40), 3)
    circle(im, cx, cy, radius + 4, LIGHT, 2)
    circle(im, cx, cy, radius + 9, LIGHT, 1)
    if open_factor < 0.89:
        return
    if alt:
        return
    # Direction markers follow the on-GPU velocity and receptor of this cell.
    for i, rad in enumerate(angles):
        ray = np.array([math.cos(rad), math.sin(rad)])
        tip = np.array([cx, cy]) + ray * span * z
        base = np.array([cx, cy]) + ray * 27
        rule(im, [base, tip], (232, 241, 254), 5)
        rule(im, [base, tip], RUST, 2)
        circle(im, *tip, 13, LIGHT, -1)
        circle(im, *tip, 10, RUST, 3)
        circle(im, *tip, 4, RUST, -1)
    circle(im, cx, cy, 23, (255, 246, 250), 5)
    circle(im, cx, cy, 24, RUST, 2)
    for a in (207, 245, 293):
        cv.ellipse(
            im, (cx, cy), (radius - 9, radius - 9), 0, a, a + 25, LIGHT, 3, cv.LINE_AA
        )


def original_frame(j):
    # Sharp cuts deliberately skip intermediate time on three changes of scale.
    if j < 88:
        return j
    if j < 258:
        return 88 + (j - 88) / 2
    if j < 390:
        return 242 + (j - 258)
    if j < 414:
        return 383 + j - 390
    if j < 438:
        return 420 + j - 414
    if j < 462:
        return 449 + j - 438
    if j < 636:
        return 480 + (j - 462) / 2
    if j < 778:
        return 578 + (j - 636) * 1.33
    if j < 1038:
        return 798 + (j - 778) * 315 / 260
    if j < 1170:
        return 1113 + (j - 1038) * 57 / 132
    return j


class Frames:
    def __init__(self, path):
        self.cap = cv.VideoCapture(str(path))
        if not self.cap.isOpened():
            raise ValueError(path)
        self.prev = -1
        self.cache = {}
        self.flow = cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_FAST)
        self.flow.setFinestScale(0)
        gy, gx = np.mgrid[0:H, 0:W].astype(np.float32)
        self.xy = np.dstack((gx, gy))
        self.motion = (-1, None, None)

    def get(self, num):
        n = int(num)
        if n in self.cache:
            return self.cache[n]
        if n < self.prev or n > self.prev + 36:
            self.cap.set(cv.CAP_PROP_POS_FRAMES, n)
            self.prev = n - 1
        while self.prev < n:
            if not self.cap.grab():
                raise ValueError(n)
            self.prev += 1
        img = self.cap.retrieve()[1]
        assert img.shape == (H, W, 3)
        self.cache[n] = img
        if len(self.cache) > 4:
            self.cache.pop(next(iter(self.cache)))
        return img

    def find(self, j, fast=False):
        x = original_frame(j)
        n = int(x)
        r = x - n
        if fast or r < 0.01 or (636 <= j < 1038):
            return self.get(round(x))
        a = self.get(n)
        b = self.get(n + 1)
        if self.motion[0] != n:

            def gray(im):
                return cv.cvtColor(
                    cv.resize(im, (960, 540), interpolation=cv.INTER_AREA),
                    cv.COLOR_BGR2GRAY,
                )

            prev_gray = gray(a)
            next_gray = gray(b)
            fwd = cv.resize(self.flow.calc(prev_gray, next_gray, None), (W, H)) * 2
            bwd = cv.resize(self.flow.calc(next_gray, prev_gray, None), (W, H)) * 2
            self.motion = (n, fwd, bwd)
        _, fwd, bwd = self.motion

        def warp(im, f, t):
            return cv.remap(
                im,
                self.xy - f * t,
                None,
                cv.INTER_LINEAR,
                borderMode=cv.BORDER_REPLICATE,
            )

        return cv.addWeighted(warp(a, fwd, r), 1 - r, warp(b, bwd, 1 - r), r, 0)


def paint(src, j, alt=False):
    im = src.copy()
    if j < 88:
        op = 1 - smooth(71, 88, j)
        veil(im, plate(src), op, 0.60, 0.64, False, -0.16)
        y = 266 - round(12 * smooth(0, 68, j))
        typeon(im, "RETINA", 111, 130, 60, "latin", RUST, op, 7)
        typeon(im, "回望  ·  群体智能模拟", 423, 137, 43, "song", RUST, op, 6)
        typeon(im, "200", 82, y, 355, "latin", (18, 12, 23), op, -8, texture=src)
        typeon(im, "万个体", 762, y + 95, 166, "song", INK, op, -3, texture=src)
        typeon(im, "循着信息素，走出一张网", 113, 636, 82, "song", RUST, op, 0)
        typeon(im, "Rust  /  wgpu  /  WGSL", 116, 831, 40, "mono", INK, op, 0)
    elif j < 258:
        op = gate(j, 88, 106, 245, 258)
        point, rays, span, idx = state(original_frame(j))
        if alt:
            im = crop(src, point[0], point[1], 1.8)
            im[0:H, 0 : W // 2] = resize(src[:, 0 : W // 2], W // 2, H)
            rule(im, [(960, 0), (960, H)], LIGHT, 4)
            veil(im, plate(src), op, 0.25, 0.4)
            typeon(im, "三个方向", 92, 343, 132, "song", INK, op, 0)
            typeon(im, "比较食物、光和气味", 96, 565, 59, "hei", RUST, op)
            typeon(im, "0.5 ×", 103, 707, 55, "mono", INK, op)
            return im
        veil(im, plate(src, 1), op, 0.62, 0.83, False, -0.13)
        if op > 0.02:
            lens(im, src, point, rays, span, op**0.65)
        typeon(im, "#" + str(idx), 115, 198, 45, "mono", CORAL, op, 1)
        typeon(
            im, "探路", 106, 292, 202, "song", LIGHT, op, 7, reveal=smooth(90, 114, j)
        )
        typeon(im, "只向前方三处探测，", 117, 570, 64, "hei", LIGHT, op, 1)
        typeon(im, "比较食物、光和气味。", 117, 668, 64, "hei", LIGHT, op, 1)
        typeon(im, "放大 2.4 倍    /    半速", 118, 846, 42, "hei", CORAL, op)
    elif j < 390:
        op = gate(j, 264, 278, 377, 390)
        veil(im, plate(src), op, 0.309, 0.374, True, 0.11)
        typeon(
            im,
            "成网",
            1798,
            268,
            192,
            "song",
            RUST,
            op,
            10,
            "right",
            texture=src,
            reveal=smooth(264, 282, j),
        )
        typeon(im, "气味引来同类，", 1800, 552, 61, "hei", INK, op, 0, "right")
        typeon(im, "同类留下更多气味。", 1800, 649, 61, "hei", INK, op, 0, "right")
    elif j < 462:
        if j < 414:
            im = crop(src, 654, 396, 1.58 + 0.15 * (j - 390) / 24)
        elif j < 438:
            im = crop(src, 1168, 396, 2.05 + 0.12 * (j - 414) / 24)
        else:
            im = crop(src, 934, 598, 1.36 + 0.04 * (j - 438) / 24)
    elif j < 636:
        t = smooth(462, 636, j)
        im = crop(src, 858 + t * 163, 590 - 80 * t, 1.06 + 0.44 * math.sin(t * math.pi))
        clean = im.copy()
        op = gate(j, 469, 488, 614, 634)
        veil(im, plate(im), op, 0.345, 0.36, False, 0.04)
        typeon(
            im,
            "迁徙",
            111,
            259,
            189,
            "song",
            RUST,
            op,
            8,
            texture=clean,
            reveal=smooth(470, 491, j),
        )
        typeon(im, "养分和光照变了。", 120, 547, 62, "hei", INK, op)
        typeon(im, "旧路上的气味散了。", 120, 642, 62, "hei", INK, op)
        typeon(im, "慢动作   /   0.5×", 120, 812, 42, "hei", RUST, op)
    elif j < 778:
        op = gate(j, 640, 657, 752, 771)
        veil(im, plate(src), op, 0.28, 0.41, False, -0.19)
        typeon(
            im,
            "再生",
            111,
            263,
            182,
            "song",
            RUST,
            op,
            8,
            texture=src,
            reveal=smooth(640, 662, j),
        )
        typeon(im, "新的养分沿弧线分布，", 118, 551, 60, "hei", INK, op)
        typeon(im, "它们在这里重新结网。", 118, 646, 60, "hei", INK, op)
    elif j < 1038:
        pass
    else:
        # Move the live plate into the end spread. Keep the code still during the shock.
        k = smooth(1038, 1062, j)
        a = smooth(1046, 1064, j)
        side = 1 - 0.348 * k
        tx = -22 * k
        ty = (H - H * side) * 0.5 + 18 * k
        M = np.float32([[side, 0, tx], [0, side, ty]])
        layer = cv.warpAffine(
            src, M, (W, H), flags=cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE
        )
        dock = plate(src)
        relx = (xx * W - tx) / side / W
        rely = (yy * H - ty) / side / H
        d = np.minimum(np.minimum(relx, 1 - relx), np.minimum(rely, 1 - rely))
        m = (np.clip(d * 9.5, 0, 1) * k + (1 - k)).astype(np.float32)
        m *= m * (3 - 2 * m)
        im = cv.blendLinear(layer, dock, m, 1 - m)
        typeon(im, "回望", 92, 84, 109, "song", INK, a, 5)
        typeon(im, "Retina", 370, 117, 82, "latin", RUST, a, 1)
        typeon(im, "github.com/LIghtJUNction/Retina", 98, 908, 56, "url", INK, a, 0)
        if a > 0:
            qsize = qr.shape[0] * 12
            qx = 1530 - qsize // 2
            qy = 176
            qimg = cv.cvtColor(
                cv.resize(qr, (qsize, qsize), interpolation=cv.INTER_NEAREST),
                cv.COLOR_GRAY2BGR,
            )
            sub = im[qy : qy + qsize, qx : qx + qsize]
            cv.addWeighted(sub, 1 - a, qimg, a, 0, dst=sub)
            typeon(im, "扫码打开源码", 1530, 741, 72, "song", RUST, a, 1, "mid")
            typeon(im, "点「在线运行」试试", 1530, 860, 46, "hei", INK, a, 0, "mid")
    return im


def main():
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--end", type=int, default=1200)
    p.add_argument("--alt", action="store_true")
    p.add_argument("--stills", type=int, nargs="+")
    args = p.parse_args()
    video = Frames(args.source)
    for j in args.stills or range(args.start, args.end):
        src = video.find(j, bool(args.stills))
        final = paint(src, j, args.alt)
        if args.stills:
            cv.imwrite(
                "still-%04d.jpg" % j,
                resize(final, 800, 450),
                [cv.IMWRITE_JPEG_QUALITY, 92],
            )
        else:
            sys.stdout.buffer.write(final.tobytes())
        if j % 120 == 0:
            print("frame", j, file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
