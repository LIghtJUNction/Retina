#!/usr/bin/env bash
# Usage: bash film/cut.sh output/Retina.mp4 Retina-Open.mp4
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
input="$(realpath "${1:-output/Retina.mp4}")"
output="${2:-Retina-Open.mp4}"
if [ -e "$output" ]; then echo "Choose a new output name" >&2; exit 1; fi
temp="$(mktemp -d)"
trap 'rm -rf -- "$temp"' EXIT
export OPENBLAS_NUM_THREADS=1
python3 "$here/mix.py" "$input" "$temp/mix.wav"
encode(){
  python3 "$here/edit.py" "$input" --start "$1" --end "$2" | \
  ffmpeg -nostdin -v error -f rawvideo -pix_fmt bgr24 -s 1920x1080 -r 30 -i - \
   -filter_threads 2 -vf 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p' \
   -colorspace bt709 -color_trc bt709 -color_primaries bt709 -color_range tv \
   -c:v libx264 -threads 3 -preset fast -crf 16 -maxrate 21M -bufsize 38M -g 60 \
   -an "$temp/$1.mp4"
}
encode 0 258 &
first=$!
encode 258 636 &
second=$!
encode 636 1200 &
third=$!
result=0
for job in "$first" "$second" "$third"; do wait "$job" || result=1;done
if ((result));then echo "One or more segments failed." >&2; exit 1;fi
printf 'file %s.mp4\n' 0 258 636 > "$temp/segments"
ffmpeg -v error -f concat -safe 1 -i "$temp/segments" -i "$temp/mix.wav" \
  -c:v copy -c:a aac -b:a 256k -af volume=1.4dB -ar 48000 -movflags +faststart \
  -metadata "title=回望 · 200 万个体怎样走出一张网" \
  -metadata "comment=https://github.com/LIghtJUNction/Retina" -n "$output"
ffprobe -v error -show_entries stream=codec_name,duration,nb_frames,width,height,avg_frame_rate -of compact "$output"
sha256sum "$output"
