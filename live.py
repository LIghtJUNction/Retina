#!/usr/bin/env python3
"""Live instrument. The child process owns the *same* WGSL buffers as the film."""

from pathlib import Path
import argparse, json, math, os, subprocess, time, tkinter as tk
import hashlib
from PIL import Image, ImageTk

parser = argparse.ArgumentParser(description="RETINA | two million cells")
parser.add_argument("--width", type=int, default=960)
parser.add_argument("--seed", type=int, default=1374531853)
parser.add_argument("--gpu", type=int, default=0)
parser.add_argument("--test", action="store_true")
parser.add_argument(
    "--control", action="store_true", help="hold the original environment"
)
group = parser.add_mutually_exclusive_group()
group.add_argument(
    "--record",
    type=Path,
    help="store the numeric brush and camera inputs, one per frame",
)
group.add_argument("--replay", type=Path, help="rerun a recorded session")
args = parser.parse_args()
rec = None
replay = None
if args.replay:
    if args.test:
        parser.error("use either --test or --replay")
    replay = args.replay.open(encoding="utf-8")
    header = json.loads(next(replay))
    if header.get("format") != "retina.1":
        parser.error("unsupported session")
    args.seed = int(header["seed"])
    args.width = int(header["width"])
    args.control = bool(header["control"])
if args.record:
    rec = args.record.open("x", encoding="utf-8")
    rec.write(
        json.dumps(
            dict(
                format="retina.1",
                seed=args.seed,
                width=args.width,
                control=args.control,
                rate=30,
            )
        )
        + "\n"
    )
os.chdir(Path(__file__).resolve().parent)
w = args.width
assert 320 <= w <= 2560 and w % 16 == 0
h = w * 9 // 16
target = Path(
    json.loads(
        subprocess.check_output(
            ["cargo", "metadata", "--locked", "--format-version", "1", "--no-deps"]
        )
    )["target_directory"]
)
exe = target / "release" / "retina"
subprocess.run(["cargo", "build", "--locked", "-j", "3", "--release"], check=True)
proc = subprocess.Popen(
    [
        str(exe),
        "--width",
        str(w),
        "--live",
        "--seed",
        str(args.seed),
        "--gpu",
        str(args.gpu),
        "--study",
        "2" if args.control else "0",
    ],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
)


def request(line):
    proc.stdin.write((" ".join(map(str, line)) + "\n").encode())
    proc.stdin.flush()
    frame = proc.stdout.read(w * h * 4)
    if len(frame) != w * h * 4:
        raise RuntimeError("GPU process ended before a complete frame")
    return frame


def follow(t):
    def smooth(x, y):
        u = min(1.0, max(0.0, (t - x) / (y - x)))
        return u * u * (3 - 2 * u)

    def lerp(x, y, a):
        return x + (y - x) * a

    a, b, c, d = (
        smooth(-1, 11.5),
        smooth(10, 18.9),
        smooth(16.7, 29.5),
        smooth(26.8, 38.35),
    )
    z = math.exp(
        lerp(
            lerp(lerp(math.log(214), math.log(1160), a), math.log(455), b),
            math.log(2550),
            d,
        )
    )
    x = lerp(lerp(lerp(810 + t * 10.2, 887, a), 907, b), 1175, c) - 22 * math.sin(
        c * math.pi
    )
    y = lerp(lerp(lerp(794 - t * 11.7, 683, a), 732, b), 478, c) + 7 * math.sin(
        c * math.pi
    )
    return [lerp(x, 1280, d), lerp(y, 720, d), z]


def bounds(x, y, z):
    z = min(2560.0, max(160.0, z))
    return [
        min(2560 - z / 2, max(z / 2, x)),
        min(1440 - z * 9 / 32, max(z * 9 / 32, y)),
        z,
    ]


class Scope:
    def __init__(self, root):
        self.root = root
        root.title(
            "回望   /   交互回放      Esc 退出"
            if replay
            else "回望   /   左键投喂  右键驱离  滚轮缩放  中键平移    A 全景    C 跟拍    D 扰动    空格暂停    R 重置"
        )
        root.resizable(False, False)
        self.panel = tk.Label(
            root,
            background="#f5ecda",
            borderwidth=0,
            highlightthickness=0,
            cursor="crosshair",
        )
        self.panel.pack()
        self.cursor = (w // 2, h // 2)
        self.drag = None
        self.init()
        root.bind("<Escape>", lambda _: root.destroy())
        root.bind("<KeyPress>", self.key)
        root.bind("<Motion>", self.motion)
        root.bind("<FocusOut>", self.up)
        for i in (1, 2, 3):
            root.bind(f"<ButtonPress-{i}>", self.down)
            root.bind(f"<ButtonRelease-{i}>", self.up)
        root.bind("<Button-4>", lambda e: self.zoom(e, 0.83))
        root.bind("<Button-5>", lambda e: self.zoom(e, 1 / 0.83))
        root.bind(
            "<MouseWheel>", lambda e: self.zoom(e, 0.83 if e.delta > 0 else 1 / 0.83)
        )
        self.show(Image.new("RGB", (w, h), "#f5ecda"))
        self.now = time.monotonic()
        self.times = []
        self.seen = {}
        self.checked = 0
        self.bad = 0
        self.serial = 0
        self.failed = False
        root.after(50, self.tick)

    def init(self):
        self.cam = None
        self.f = 0
        self.dose = 0.0
        self.pause = False
        self.radius = 1.0
        self.shock = 0
        self.reset = 0

    def show(self, im):
        self.image = ImageTk.PhotoImage(im)
        self.panel.configure(image=self.image)

    def view(self):
        return self.cam or follow(self.f / 30)

    def coords(self, x, y):
        cx, cy, z = self.view()
        return cx + (x - w / 2) * z / w, cy + (y - h / 2) * z / w

    def key(self, e):
        c = e.keysym.lower()
        if c == "space":
            self.pause = not self.pause
        if c == "c":
            self.cam = None
        if c == "d":
            self.shock = 25
        if c == "r":
            self.init()
            self.reset = 1
        if c == "a":
            self.cam = [1280, 720, 2560]
        if c == "bracketleft":
            self.radius = max(0.2, self.radius * 0.8)
        if c == "bracketright":
            self.radius = min(4.0, self.radius * 1.25)

    def down(self, e):
        self.cursor = (e.x, e.y)
        if e.num == 2:
            self.drag = (e.x, e.y, *self.view())
        else:
            self.dose = 1.0 if e.num == 1 else -1.0

    def up(self, e):
        self.dose = 0.0
        self.drag = None

    def motion(self, e):
        self.cursor = (e.x, e.y)
        if self.drag:
            i, j, x, y, z = self.drag
            self.cam = bounds(x - (e.x - i) * z / w, y - (e.y - j) * z / w, z)

    def zoom(self, e, factor):
        px, py = self.coords(e.x, e.y)
        z = max(160.0, min(2560.0, self.view()[2] * factor))
        self.cam = bounds(px - (e.x - w / 2) * z / w, py - (e.y - h / 2) * z / w, z)

    def tick(self):
        try:
            self.advance()
        except Exception:
            self.failed = True
            self.root.destroy()
            raise

    def advance(self):
        begin = time.monotonic()
        if args.test:
            j = len(self.times)
            if j == 24:
                self.root.event_generate("<ButtonPress-1>", x=w // 2, y=h // 2)
            if j == 43:
                self.root.event_generate("<ButtonRelease-1>", x=w // 2, y=h // 2)
            if j == 46:
                self.root.event_generate("<Button-4>", x=w // 2, y=h // 2)
            if j == 55:
                self.shock = 9
            if j == 67:
                self.pause = True
            if j == 71:
                self.pause = False
            if j == 92:
                self.init()
                self.reset = 1
        point = (
            *self.coords(*self.cursor),
            self.dose,
            self.view()[2] * 0.065 * self.radius,
        )
        camera = self.cam or (0, 0, 0)
        command = (*point, *camera, min(1, self.shock / 7), int(self.pause), self.reset)
        if replay:
            line = next(replay, None)
            if line is None:
                print(
                    f"replayed frames={self.serial}, checks={self.checked}, mismatches={self.bad}"
                )
                self.root.destroy()
                return
            row = json.loads(line)
            command = row["input"]
            if len(command) != 10 or not all(
                isinstance(v, (int, float)) and math.isfinite(v) for v in command
            ):
                raise ValueError("invalid controls")
        raw = request(command)
        if rec or replay:
            digest = hashlib.sha256(raw).hexdigest() if self.serial % 30 == 0 else None
            if rec:
                rec.write(
                    json.dumps(
                        {"input": command, "check": digest}, separators=(",", ":")
                    )
                    + "\n"
                )
                if digest:
                    rec.flush()
            elif digest:
                self.checked += 1
                self.bad += int(digest != row["check"])
            self.serial += 1
        self.reset = 0
        self.show(Image.frombytes("RGBA", (w, h), raw))
        if not self.pause:
            self.f += 1
            self.shock = max(0, self.shock - 1)
        if args.test:
            self.times.append(time.monotonic() - begin)
            if j in (0, 31, 48, 66, 67, 70, 72, 92):
                self.seen[j] = hashlib.sha256(raw).hexdigest()[:16]
                print(
                    "tick",
                    j,
                    "dose",
                    self.dose,
                    "zoom",
                    self.view()[2],
                    "hash",
                    self.seen[j],
                )
            if j == 92:
                print("mean render ms", sum(self.times[1:-1]) / 91 * 1000)
                self.ok = (
                    self.seen[0] == self.seen[92]
                    and self.seen[66] == self.seen[67] == self.seen[70]
                    and self.seen[70] != self.seen[72]
                    and self.seen[31] != self.seen[48]
                )
                self.root.destroy()
                return
        self.now = max(self.now + 1 / 30, begin)
        self.root.after(max(1, round((self.now - time.monotonic()) * 1000)), self.tick)


if __name__ == "__main__":
    try:
        root = tk.Tk()
        scope = Scope(root)
        root.mainloop()
        if args.test:
            assert getattr(scope, "ok", False)
        if scope.bad or scope.failed:
            raise SystemExit(1)
    finally:
        if rec:
            rec.close()
        if replay:
            replay.close()
        proc.stdin.close()
        proc.stdout.close()
        proc.wait(timeout=15)
