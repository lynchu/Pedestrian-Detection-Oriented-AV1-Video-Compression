# roi_offsets_aq0

BD-AP50：相同碼率下平均多得的 AP50（pp，正值較好）。BD-rate：相同 AP50 / GT PSNR 所需碼率（負值較好）。

| clip | family（vs anchor） | 點數 | BD-AP50 (pp) | BD-rate AP50 | BD-PSNR 人工框 (dB) | BD-rate 人工框 PSNR |
|---|---|---:|---:|---:|---:|---:|
| pets | adaptive fg-24 bg+16 aq0 vs base aq0 | 6 | -0.17 | +3.5% | -0.30 | +5.8% |
| pets | adaptive fg-16 bg+16 aq0 vs base aq0 | 6 | -0.40 | +6.1% | -0.21 | +4.1% |
| pets | adaptive fg-8 bg+0 aq0 vs base aq0 | 6 | -0.49 | +7.0% | -0.33 | +6.4% |
| pets | adaptive fg-8 bg+16 aq0 vs base aq0 | 6 | -0.50 | +6.9% | -0.15 | +2.9% |
| pets | adaptive fg-16 bg+8 aq0 vs base aq0 | 6 | -0.83 | +13.2% | -0.29 | +5.6% |
| pets | adaptive fg-24 bg+8 aq0 vs base aq0 | 6 | -0.97 | +14.4% | -0.36 | +7.1% |
| pets | adaptive fg-8 bg+8 aq0 vs base aq0 | 6 | -1.06 | +15.7% | -0.23 | +4.5% |
| pets | adaptive fg-16 bg+0 aq0 vs base aq0 | 6 | -1.19 | +18.7% | -0.38 | +7.4% |
| pets | adaptive fg-24 bg+0 aq0 vs base aq0 | 6 | -1.64 | +25.3% | -0.45 | +8.8% |
| tud | adaptive fg-8 bg+8 aq0 vs base aq0 | 6 | +0.25 | +1.1% | -0.48 | +8.0% |
| tud | adaptive fg-16 bg+0 aq0 vs base aq0 | 6 | -0.07 | +4.5% | -0.72 | +12.0% |
| tud | adaptive fg-24 bg+0 aq0 vs base aq0 | 6 | -0.32 | +10.3% | -0.87 | +14.7% |
| tud | adaptive fg-8 bg+0 aq0 vs base aq0 | 6 | -0.36 | +9.1% | -0.55 | +9.3% |
| tud | adaptive fg-8 bg+16 aq0 vs base aq0 | 6 | -0.40 | +9.5% | -0.41 | +6.9% |
| tud | adaptive fg-16 bg+8 aq0 vs base aq0 | 6 | -0.46 | +11.3% | -0.64 | +10.8% |
| tud | adaptive fg-24 bg+16 aq0 vs base aq0 | 6 | -0.49 | +11.8% | -0.74 | +12.3% |
| tud | adaptive fg-24 bg+8 aq0 vs base aq0 | 6 | -0.73 | +16.1% | -0.83 | +13.8% |
| tud | adaptive fg-16 bg+16 aq0 vs base aq0 | 6 | -0.75 | +15.3% | -0.56 | +9.3% |
