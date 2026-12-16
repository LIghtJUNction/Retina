#!/usr/bin/env python3
"""Compare all 2M agents at six times against the submitted GPU run."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

os.chdir(Path(__file__).resolve().parent)
cfg = json.loads(Path("run.json").read_text())
shader = Path("src/colony.wgsl").read_bytes()
if hashlib.sha256(shader).hexdigest() != cfg["evidence"]["shader_sha256"]:
    sys.exit("Shader changed. Restore the original to check the recorded trajectory.")
subprocess.run(["cargo", "build", "--release", "--locked", "-j", "3"], check=True)
metadata = subprocess.check_output(["cargo", "metadata", "--locked", "--no-deps", "--format-version", "1"])
binary = Path(json.loads(metadata)["target_directory"]) / "release" / "retina"
gpu = sys.argv[1] if len(sys.argv) > 1 else "0"
p = subprocess.run(
    [str(binary), "--gpu", gpu, "--width", "960", "--stride", "60",
     "--seed", str(cfg["seed_u32"]), "--audit", "--bench"],
    capture_output=True, text=True, check=True)
print(p.stderr, end="")
reference = Path("proof/master.log").read_text()
extract = lambda log: re.findall(r"^state .*", log, re.MULTILINE)
actual, expected = extract(p.stderr), extract(reference)
if len(actual) != 6 or any("moving=2000000 " not in s for s in actual):
    sys.exit("Missing checkpoint or stationary agent.")
if actual != expected:
    sys.exit("State hashes differ. Check the GPU, compiler, math library and driver versions.")
print("PASS 6/6 · all agent-state digests match the film run.")
