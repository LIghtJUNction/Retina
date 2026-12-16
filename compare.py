#!/usr/bin/env python3
"""Generate a pair of observations from your GPU at t=38 s."""

import json
import re
import subprocess
from pathlib import Path
from PIL import Image

root = Path(__file__).resolve().parent


def run(*args):
    return subprocess.run(args, cwd=root, check=True, capture_output=True)


subprocess.run(["cargo", "build", "--locked", "--release", "-j3"], cwd=root, check=True)
info = run("cargo", "metadata", "--no-deps", "--format-version", "1", "--locked")
binary = Path(json.loads(info.stdout)["target_directory"]) / "release" / "retina"
page = (root / "compare.html").read_text(encoding="utf-8")
for mode, filename, reference in [
    (2, "no-signal.jpg", "183,489"),
    (0, "signal.jpg", "709,062"),
]:
    print("Rendering", filename, flush=True)
    sample = run(
        binary,
        "--study",
        str(mode),
        "--width",
        "1920",
        "--audit",
        "--start",
        "1140",
        "--end",
        "1141",
    )
    count = int(re.search(rb"state frame=1140 .*?central_r340=(\d+)", sample.stderr)[1])
    page = page.replace(reference, f"{count:,}", 1)
    Image.frombytes("RGBA", (1920, 1080), sample.stdout).convert("RGB").save(
        root / "proof" / filename, quality=95
    )
(root / "comparison.html").write_text(page, encoding="utf-8")
print(root / "comparison.html")
