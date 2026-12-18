# Pedestrian-Detection-Oriented AV1 Video Compression

Can a camera that knows where the pedestrians are help a remote detector find more of them at the same bitrate?
This project encodes video with AV1 (SVT-AV1) for **machine detection** rather than for human viewing: a
sender runs a light detector (YOLOX-Tiny), uses its boxes to decide where the bits go, and a receiver decodes the
stream and runs the same detector. Accuracy is measured with AP50 against MOT15 annotations, and the sender's
cost with detector calls and per-frame latency.

The final pipeline changes only the pixels before encoding, so the output is a **standard AV1 stream** and the
receiver is unchanged:

![Pipeline, step by step on one PETS09-S2L1 frame](report/figures_en/fig01_pipeline.png)

1. **Sparse, asynchronous detection**: YOLOX-Tiny runs on every 12th frame on a worker thread; the encoder never waits.
2. **Optical-flow box updates**: batched Lucas–Kanade flow moves the latest boxes to the current frame (about 2 ms per frame).
3. **Pixel-level background blur**: outside the boxes (dilated by 8 px, 8 px soft edge) Y is blurred with σ=2 and U/V with σ=1.
4. **AV1 with `--aq-mode 0`**: SVT-AV1's default temporal AQ spends bits on static background, so it is turned off.

## Results

Nine MOT15 clips (640×480 to 1920×1080, 7–30 fps, static and moving cameras). Each method is encoded at six CRFs
in the range where compression starts to hurt detection, and compared with Bjøntegaard deltas on the rate–AP50
curve. 95% confidence intervals come from a paired 15-frame block bootstrap.

| Comparison (BD-AP50, percentage points) | Mean | Median | Significantly better | Significantly worse |
|---|---:|---:|---:|---:|
| **Final pipeline vs plain AV1** | **+2.84** | **+2.61** | **5 / 9** | **0 / 9** |
| Final pipeline vs AQ off only | +1.92 | +1.57 | 6 / 9 | 0 / 9 |
| AQ off only vs plain AV1 | +0.90 | +0.42 | 3 / 9 | 0 / 9 |
| Block ROI (64×64, qindex −24) vs plain AV1 | −0.14 | −0.19 | 0 / 9 | 0 / 9 |

- At equal AP50 the final pipeline needs a median of about **30% less bitrate** (PETS09-S2L1 −69%, Venice-2 −64%).
- Detection runs on **8.4% of the frames** with the same accuracy as detecting every frame.
- Per-frame processing time P95 is **29 ms**, with **0%** of frames over the 40 ms period at 25 fps
  (synchronous detection every 4th frame: 89 ms and 44%).
- The gain follows how much compression hurts detection (Spearman ρ = 0.90 across clips): it is largest at low
  bitrate with small, distant pedestrians, and absent on clips whose AP–rate curve is flat.
- The price is a degraded background (PETS at ~15 kbps: background PSNR 33.8 → 27.6 dB, pedestrian PSNR 20.3 → 22.1 dB),
  so the method suits machine-oriented applications.

![BD-AP50 per clip](report/figures_en/fig09_forest.png)

### How we got there

| Step | Observation that motivated it | Outcome |
|---|---|---|
| Detection schedules | How often must the sender detect? | Every-4th and adaptive schedules save 75% of calls at no AP cost, but every block-ROI version stays within ±0.7 pp of plain AV1 |
| Rate–detection curve | Compressed AP50 ≈ uncompressed AP50 at CRF 36 / 44 | Those points are saturated; comparisons move to CRF 49–63 with BD metrics |
| Block-ROI ceiling | ROI PSNR was lower than plain AV1 even with human boxes | Block ROI gives +0.00 pp even with perfect boxes; turning AQ off gives +3.83 pp (PETS) |
| Background blur | Only 18% of the protected 64×64 area lies on pedestrians | First method significant on both clips (+0.9 to +2.5 pp over aq0) |
| Sparse async detection | Synchronous detection makes 25–44% of frames late | Every 12th frame + flow matches every-frame accuracy; 0% late frames |
| Generalization | Only two clips so far | 9 clips, results above |

The full report (Chinese and English) and the slides are in [`deliverables/`](deliverables/).

## Repository layout

```
pipeline/        detector (YOLOX-Tiny, schedules, 64×64 ROI grid), sender/receiver runs, AP50 scoring
scripts/         MOT15 download and Y4M build, rate-matched encoding, pixel metrics, live latency (C bridge), demo video
experiments/     rate curve, block-ROI ceiling and offset sweep, background blur, box propagation,
                 asynchronous latency, generalization; shared harness and block bootstrap
results/         result tables of every experiment (CSV / JSON / Markdown summaries)
  schedules/       detection-schedule study at CRF 36 / 44, incl. encoded streams and traces (runs/) and latency
report/          figure, report and slide builders, and the figures (figures/ Chinese, figures_en/ English)
deliverables/    report (DOCX / PDF, Chinese and English), slides (PPTX), demo video
docs/            detector and scoring details, latency method, experiment framework, experiment log
inputs/<clip>/   source.json only; frames and annotations are rebuilt locally (not in git)
work/            experiment cache: encodes, detections, maps, blurred Y4M (not in git, ~6 GB)
```

## Getting started

Requirements: Python 3.12, FFmpeg 8.0.1, SVT-AV1 4.0.1 (all in [`environment.yml`](environment.yml)), about 10 GB of disk.

```sh
micromamba create -y -p ./.venv -f environment.yml        # or conda env create -p ./.venv -f environment.yml
export PATH="$PWD/.venv/Library/bin:$PWD/.venv:$PATH"     # Windows/Git Bash; on Linux/macOS: $PWD/.venv/bin
python scripts/check_assets.py                            # downloads and verifies the YOLOX-Tiny weights
python scripts/prepare_inputs.py --local tud pets         # rebuilds the MOT15 clips (frames + gt.txt) from motchallenge.net
for c in tud pets; do python pipeline/detect_run.py $c source --artifact-dir work/sender/$c; done
```

The dataset is not redistributed: `prepare_inputs.py` fetches only the needed byte ranges of the official
MOT15 archive and checks the annotations against the SHA-256 in `inputs/<clip>/source.json`. `--local` accepts
a Y4M that differs only by this machine's JPEG decoder.

### Reproducing the experiments

| Experiment | Command | Output |
|---|---|---|
| Detection schedules (macOS, uv) | `sh reproduce.sh` | `results/schedules/` |
| Rate–detection curve | `python experiments/rate_curve.py --resize` | `results/rate_curve/` |
| Block-ROI ceiling | `python experiments/roi_offsets.py ceiling` | `results/roi_ceiling/` |
| Block-ROI offset sweep | `python experiments/roi_offsets.py sweep --fgs -8 -16 -24 -40 -63 --bgs 0 8 16 24` (and `--aq0`) | `results/roi_offsets*/` |
| Background blur | `python experiments/roi_refinement.py --aq0 --oracle --fg -16 --bg 24` | `results/roi_refinement/` |
| Box propagation | `python experiments/box_propagation.py --coverage-only`, then `--blur 2 --rules hold flow` | `results/box_propagation*/` |
| Asynchronous latency | `python experiments/async_latency.py --clip tud --crf 60 --aq 0 --blur 2 --modes base sync4 async4 async4-flow sync12 async12 async12-flow` | `results/async_latency/` |
| Generalization (9 clips) | `python scripts/prepare_inputs.py --local <clips>`, then `python experiments/generalization.py --reps 300` | `results/generalization/` |
| Confidence intervals | `python experiments/bootstrap.py <experiment> <clip> <family> <anchor> --reps 500` | `results/<experiment>/bootstrap.csv` |
| Figures, report, slides | `python report/make_figures.py [--lang en]`, `python report/build_report.py [--lang en]`, `python report/build_slides.py` | `report/figures*/`, `deliverables/` |

Encodes and detections are cached in `work/`, so re-running an experiment only does the missing work. The
generalization run takes 1.5–2 hours on an 8-core laptop CPU. See [docs/experiments.md](docs/experiments.md)
for the framework and [docs/experiment-log.md](docs/experiment-log.md) for every command, result and decision.

## Method details

- **Detector**: official COCO-pretrained YOLOX-Tiny ONNX, 416×416 input, person class, NMS IoU 0.45; the sender keeps
  boxes with score ≥ 0.25, the receiver keeps candidates ≥ 0.01 for AP50 ([docs/detector-method.md](docs/detector-method.md)).
- **Encoder**: SVT-AV1 4.0.1, preset 8, lp 2, keyint 100, random access, CRF in quarter steps; the latency tests use
  the low-delay mode through the native C API ([docs/latency.md](docs/latency.md)).
- **Metrics**: AP50 at IoU 0.5 over each clip, recall / precision / false positives at score 0.25, AP50 on small
  boxes (< 64 px), PSNR-Y inside and outside the annotated boxes; BD-AP50 and BD-rate from a least-squares quadratic
  fit of AP50 over log bitrate.

## Limitations

- Sender and receiver use the same detector; a different receiver model needs its own validation.
- Pedestrians the sender misses are blurred too.
- The nine-clip comparison simulates the asynchronous schedule offline; the live version was verified on TUD at one CRF.
- Clips are short (71–179 frames).

## Data and tools

- MOTChallenge 2015 ([dataset](https://motchallenge.net/data/2D_MOT_2015/)): Leal-Taixé et al., *MOTChallenge 2015: Towards a Benchmark for Multi-Target Tracking*.
- YOLOX ([code and weights](https://github.com/Megvii-BaseDetection/YOLOX)): Ge et al., *YOLOX: Exceeding YOLO Series in 2021*.
- SVT-AV1 ([encoder](https://gitlab.com/AOMediaCodec/SVT-AV1)), Alliance for Open Media.

Video Compression course final project, 2026.
