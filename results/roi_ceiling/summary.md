# roi_ceiling

BD-AP50：相同碼率下平均多得的 AP50（pp，正值較好）。BD-rate：相同 AP50 / GT PSNR 所需碼率（負值較好）。

| clip | family（vs anchor） | 點數 | BD-AP50 (pp) | BD-rate AP50 | BD-PSNR 人工框 (dB) | BD-rate 人工框 PSNR |
|---|---|---:|---:|---:|---:|---:|
| pets | base aq0 vs base | 6 | +3.83 | -38.6% | +1.76 | -28.4% |
| pets | gt fg-24 bg0 aq0 vs base | 6 | +2.75 | -27.5% | +1.41 | -22.7% |
| pets | gt fg-24 bg+24 vs base | 6 | +0.88 | -11.6% | +0.32 | -6.0% |
| pets | gt fg-48 bg+16 vs base | 6 | +0.48 | -7.0% | -0.17 | +3.4% |
| pets | gt fg-24 bg0 vs base | 6 | +0.00 | +1.3% | -0.19 | +3.9% |
| pets | gt fg-24 bg0 aq0 vs base aq0 | 6 | -1.12 | +16.9% | -0.43 | +8.5% |
| tud | gt fg-24 bg+24 vs base | 6 | +0.05 | +1.1% | -0.16 | +3.2% |
| tud | base aq0 vs base | 6 | -0.01 | -3.9% | +0.71 | -11.9% |
| tud | gt fg-24 bg0 vs base | 6 | -0.11 | +6.6% | -0.43 | +8.4% |
| tud | gt fg-48 bg+16 vs base | 6 | -0.17 | +8.1% | -0.65 | +13.0% |
| tud | gt fg-24 bg0 aq0 vs base | 6 | -0.56 | +11.9% | -0.04 | -0.7% |
| tud | gt fg-24 bg0 aq0 vs base aq0 | 6 | -0.78 | +17.3% | -0.88 | +14.7% |
