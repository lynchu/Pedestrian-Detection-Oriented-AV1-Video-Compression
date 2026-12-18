#!/bin/sh
# Rebuild the detection-schedule study (two clips, CRF 36/44), its timing tables and the playback demo.
# The rate-curve, block-ROI, blur, propagation, latency and generalization experiments are in experiments/ (see README).
set -eu
cd "$(dirname "$0")"
for tool in uv curl ffmpeg ffprobe SvtAv1EncApp cc pkg-config; do
    command -v "$tool" >/dev/null || { echo "Missing dependency: $tool" >&2; exit 1; }
done
pkg-config --exists SvtAv1Enc libswscale libavutil
mkdir -p inputs models results/schedules/runs deliverables
uv run --no-project python scripts/check_assets.py
for clip in tud pets; do
    uv run --script pipeline/detect_run.py "$clip" source
done
uv run --no-project python scripts/encode.py
uv run --no-project python scripts/score_pixels.py
for clip in tud pets; do
    uv run --script pipeline/detect_run.py "$clip" base-36 full-36 fixed4-36 adaptive-36 base-44 full-44 fixed4-44 adaptive-44
    uv run --script pipeline/task_score.py "$clip" source base-36 full-36 fixed4-36 adaptive-36 base-44 full-44 fixed4-44 adaptive-44
done
uv run --script scripts/roi_coverage.py
uv run --script scripts/latency.py
uv run --script pipeline/detect_run.py tud base full fixed4 adaptive --artifact-dir results/schedules/latency
uv run --script pipeline/task_score.py tud base full fixed4 adaptive --artifact-dir results/schedules/latency
uv run --no-project python scripts/summarize.py
uv run --script scripts/demo.py
