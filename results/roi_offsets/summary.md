# roi_offsets

BD-AP50：相同碼率下平均多得的 AP50（pp，正值較好）。BD-rate：相同 AP50 / GT PSNR 所需碼率（負值較好）。

| clip | family（vs anchor） | 點數 | BD-AP50 (pp) | BD-rate AP50 | BD-PSNR 人工框 (dB) | BD-rate 人工框 PSNR |
|---|---|---:|---:|---:|---:|---:|
| pets | adaptive fg-8 bg+24 vs base | 6 | +0.88 | -10.8% | +0.34 | -6.4% |
| pets | adaptive fg-40 bg+16 vs base | 6 | +0.83 | -10.4% | -0.08 | +1.6% |
| pets | adaptive fg-16 bg+24 vs base | 6 | +0.72 | -10.3% | +0.34 | -6.3% |
| pets | adaptive fg-63 bg+24 vs base | 6 | +0.61 | -7.6% | -0.28 | +5.9% |
| pets | adaptive fg-40 bg+24 vs base | 6 | +0.59 | -6.8% | +0.06 | -1.2% |
| pets | adaptive fg-8 bg+16 vs base | 6 | +0.48 | -4.7% | +0.21 | -3.9% |
| pets | adaptive fg-24 bg+16 vs base | 6 | +0.47 | -5.1% | +0.09 | -1.8% |
| pets | adaptive fg-63 bg+8 vs base | 6 | +0.45 | -6.1% | -0.56 | +11.8% |
| pets | adaptive fg-24 bg+8 vs base | 6 | +0.34 | -4.6% | -0.05 | +0.9% |
| pets | adaptive fg-24 bg+24 vs base | 6 | +0.34 | -3.7% | +0.27 | -5.0% |
| pets | adaptive fg-8 bg+8 vs base | 6 | +0.34 | -4.4% | +0.04 | -0.6% |
| pets | adaptive fg-16 bg+8 vs base | 6 | +0.30 | -4.5% | +0.01 | -0.2% |
| pets | adaptive fg-16 bg+16 vs base | 6 | +0.13 | -3.5% | +0.19 | -3.5% |
| pets | adaptive fg-40 bg+0 vs base | 6 | +0.11 | -1.3% | -0.38 | +7.9% |
| pets | adaptive fg-16 bg+0 vs base | 6 | -0.17 | +2.2% | -0.15 | +3.0% |
| pets | adaptive fg-8 bg+0 vs base | 6 | -0.25 | +2.0% | -0.14 | +2.7% |
| pets | adaptive fg-40 bg+8 vs base | 6 | -0.30 | +6.3% | -0.23 | +4.6% |
| pets | adaptive fg-63 bg+0 vs base | 6 | -0.38 | +4.3% | -0.69 | +14.5% |
| pets | adaptive fg-24 bg+0 vs base | 6 | -0.42 | +5.9% | -0.20 | +4.0% |
| pets | adaptive fg-63 bg+16 vs base | 6 | -0.58 | +7.8% | -0.42 | +8.9% |
| tud | adaptive fg-16 bg+24 vs base | 6 | +0.25 | -6.8% | -0.09 | +1.7% |
| tud | adaptive fg-16 bg+0 vs base | 6 | +0.14 | +9.7% | -0.36 | +6.9% |
| tud | adaptive fg-24 bg+16 vs base | 6 | +0.13 | -1.3% | -0.28 | +5.5% |
| tud | adaptive fg-8 bg+0 vs base | 6 | +0.06 | +24.9% | -0.30 | +5.9% |
| tud | adaptive fg-40 bg+16 vs base | 6 | +0.04 | +2.5% | -0.53 | +10.5% |
| tud | adaptive fg-24 bg+8 vs base | 6 | +0.04 | +1.6% | -0.37 | +7.1% |
| tud | adaptive fg-63 bg+24 vs base | 6 | +0.00 | +1.3% | -0.85 | +17.5% |
| tud | adaptive fg-63 bg+8 vs base | 6 | -0.05 | +10.4% | -1.00 | +20.8% |
| tud | adaptive fg-16 bg+16 vs base | 6 | -0.14 | +7.5% | -0.17 | +3.2% |
| tud | adaptive fg-16 bg+8 vs base | 6 | -0.14 | +6.3% | -0.26 | +5.1% |
| tud | adaptive fg-24 bg+0 vs base | 6 | -0.19 | +6.4% | -0.46 | +8.9% |
| tud | adaptive fg-8 bg+16 vs base | 6 | -0.24 | +9.1% | -0.09 | +1.7% |
| tud | adaptive fg-24 bg+24 vs base | 6 | -0.25 | +7.5% | -0.20 | +4.0% |
| tud | adaptive fg-8 bg+24 vs base | 6 | -0.27 | +7.3% | -0.01 | +0.3% |
| tud | adaptive fg-40 bg+8 vs base | 6 | -0.40 | +17.4% | -0.64 | +12.8% |
| tud | adaptive fg-63 bg+16 vs base | 6 | -0.44 | +17.4% | -0.92 | +19.0% |
| tud | adaptive fg-40 bg+24 vs base | 6 | -0.49 | +17.3% | -0.48 | +9.4% |
| tud | adaptive fg-40 bg+0 vs base | 6 | -0.52 | +19.6% | -0.72 | +14.4% |
| tud | adaptive fg-8 bg+8 vs base | 6 | -0.70 | +21.5% | -0.20 | +3.9% |
| tud | adaptive fg-63 bg+0 vs base | 6 | -0.91 | +30.7% | -1.10 | +22.8% |
