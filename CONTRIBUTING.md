# Contributing to Retina / 回望

Retina is a GPU-based colony artwork. Keep the artistic model, numerical evidence and biological interpretation distinct. Welcome focused fixes to simulation, interactive control, reproducibility, rendering and sound.

## Local verification

Use Linux x86-64 with Vulkan/wgpu support, the Rust toolchain and Python dependencies described in README. The recorded full run needs a capable GPU and substantial time/memory; do not run it automatically for docs-only changes.

```sh
cargo build --release --locked
python3 live.py --width 640
```

For changes to the original recorded simulation, `python3 verify.py` reproduces the six all-agent checkpoints against the recorded shader hash; a changed shader intentionally requires new separately identified evidence. For visual comparisons, follow the documented `python3 compare.py` and replay commands. The encoded film and sound checks are separate.

## Review evidence

State the GPU, driver/compiler, seed, render dimensions, sampling and frame range. Retain real checkpoint logs and describe cross-device floating-point differences as such. Compare actual rendered frames and playback for visual changes; never turn a syntax check into a verified GPU run. Preserve the raw RGBA stdout stream, diagnostics on stderr, and the distinction between artistic simulation and calibrated biology. Keep incidental recordings, frames, caches and generated binaries outside routine source changes.


## Contribution workflow

Use the account-level shared issue and PR templates and submit one focused branch from the default branch. Search existing discussions, state the problem and reproduction, list actual checks and unverified behavior, and keep unrelated changes out of the review. Security-sensitive information belongs in private vulnerability reporting if enabled, or a private maintainer contact; omit credentials and private content.

Contributions must be yours to submit and compatible with the existing [MIT license](LICENSE). Preserve all applicable notices. Human and AI-assisted contributions follow the same evidence and review standard.
