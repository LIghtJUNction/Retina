#!/usr/bin/env bash
# Usage: ENCODER=nvenc bash render.sh     or     bash render.sh
set -euo pipefail
cd "$(dirname "$0")"
out=output
if [[ -e "$out" ]]; then out="$(mktemp -d output.XXXXXX)"; fi
mkdir -p "$out"
printf 'Rendering into %s\n' "$out"
cargo build --release --locked -j "${JOBS:-3}"
binary="$(cargo metadata --format-version 1 --no-deps --locked | python3 -c 'import json,sys;print(json.load(sys.stdin)["target_directory"])')/release/retina"
python3 sound.py
master="$out/Retina-1440p.mp4"
mobile="$out/Retina.mp4"
if [[ "${ENCODER:-cpu}" == nvenc ]]; then
  flags=(-c:v h264_nvenc -preset p6 -tune hq -profile:v high -rc vbr -multipass fullres -b:v 42M -maxrate 68M -bufsize 90M -cq 17 -rc-lookahead 28 -spatial-aq 1 -aq-strength 6 -g 60 -bf 3)
  scaled=(-c:v h264_nvenc -preset p7 -tune hq -profile:v high -rc vbr -multipass fullres -b:v 11M -maxrate 15M -bufsize 24M -cq 18 -rc-lookahead 30 -spatial-aq 1 -aq-strength 6 -g 60 -bf 3)
else
  flags=(-c:v libx264 -preset medium -crf 16 -g 60)
  scaled=(-c:v libx264 -preset medium -crf 18 -maxrate 15M -bufsize 24M -g 60)
fi
meta=(-colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv -movflags +faststart -metadata "title=回望 / RETINA" -metadata "comment=2,000,000 autonomous cells | 0x51edb10d | 30 steps/s | Rust, wgpu, WGSL")
"$binary" --width 2560 --seed 1374531853 --audit 2>"$out/simulation.log" | \
  ffmpeg -v warning -stats_period 10 -stats -y -f rawvideo -framerate 30 -pix_fmt rgba -s 2560x1440 -i - -i culture.wav \
    -vf 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p' "${flags[@]}" -c:a aac -b:a 256k "${meta[@]}" "$master"
ffmpeg -v warning -y -i "$master" -vf 'scale=1920:1080:flags=lanczos,format=yuv420p' "${scaled[@]}" -c:a copy "${meta[@]}" "$mobile"
for file in "$master" "$mobile"; do
  ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,nb_frames,duration,sample_rate,channels -of compact "$file"
done
sha256sum "$master" "$mobile" >"$out/SHA256SUMS"
