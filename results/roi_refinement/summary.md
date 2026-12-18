# roi_refinement

BD-AP50：相同碼率下平均多得的 AP50（pp，正值較好）。BD-rate：相同 AP50 / GT PSNR 所需碼率（負值較好）。

| clip | family（vs anchor） | 點數 | BD-AP50 (pp) | BD-rate AP50 | BD-PSNR 人工框 (dB) | BD-rate 人工框 PSNR |
|---|---|---:|---:|---:|---:|---:|
| pets | blur[gt] s=4 aq0 vs base | 6 | +11.71 | -77.1% | +3.21 | -46.4% |
| pets | blur[gt] s=2 aq0 vs base | 6 | +9.04 | -71.7% | +2.91 | -42.9% |
| pets | blur[gt] s=4 aq0 vs base aq0 | 6 | +7.61 | -62.8% | +1.52 | -25.1% |
| pets | blur[adaptive] s=2 aq0 + roi vs base | 6 | +6.55 | -52.6% | +1.16 | -22.7% |
| pets | blur[adaptive] s=2 aq0 vs base | 6 | +6.54 | -57.7% | +1.41 | -28.3% |
| pets | blur[adaptive] s=4 aq0 vs base | 6 | +5.67 | -53.7% | +0.66 | -19.7% |
| pets | base half vs base | 6 | +5.22 | -32.3% | +0.36 | -10.2% |
| pets | base aq0 half vs base | 6 | +5.22 | -32.3% | +0.36 | -10.2% |
| pets | blur[gt] s=2 aq0 vs base aq0 | 6 | +5.20 | -54.0% | +1.20 | -20.2% |
| pets | blur[adaptive] s=4 aq0 + roi vs base | 6 | +5.08 | -48.4% | +0.36 | -12.2% |
| pets | roi overlap>=25% aq0 vs base | 6 | +3.85 | -37.4% | +1.67 | -26.9% |
| pets | base aq0 vs base | 6 | +3.83 | -38.6% | +1.76 | -28.4% |
| pets | roi aq0 vs base | 6 | +3.24 | -34.8% | +1.72 | -26.9% |
| pets | roi small-48 aq0 vs base | 6 | +3.18 | -31.9% | +1.58 | -25.0% |
| pets | blur[adaptive] s=2 aq0 vs base aq0 | 6 | +2.48 | -31.2% | -0.11 | -1.1% |
| pets | blur[adaptive] s=2 aq0 + roi vs base aq0 | 6 | +2.36 | -22.8% | -0.45 | +7.3% |
| pets | blur[adaptive] s=4 aq0 vs base aq0 | 6 | +1.58 | -24.6% | -0.74 | +8.0% |
| pets | blur[adaptive] s=4 aq0 + roi vs base aq0 | 6 | +1.11 | -16.1% | -1.12 | +18.8% |
| pets | roi overlap>=25% aq0 vs base aq0 | 6 | -0.12 | +2.0% | -0.13 | +2.4% |
| pets | roi aq0 vs base aq0 | 6 | -0.53 | +6.4% | -0.12 | +2.5% |
| pets | roi small-48 aq0 vs base aq0 | 6 | -0.69 | +11.0% | -0.27 | +5.2% |
| pets | base half vs base aq0 | 6 | -1.17 | +8.8% | -1.04 | +18.0% |
| pets | base aq0 half vs base aq0 | 6 | -1.17 | +8.8% | -1.04 | +18.0% |
| pets | base vs base aq0 | 6 | -3.83 | +63.0% | -1.76 | +39.7% |
| tud | roi overlap>=25% aq0 vs base | 6 | +0.08 | -2.1% | +0.38 | -7.1% |
| tud | base aq0 vs base | 6 | -0.01 | -3.9% | +0.71 | -11.9% |
| tud | base half vs base | 6 | n/a | n/a% | n/a | n/a% |
| tud | base aq0 half vs base | 6 | n/a | n/a% | n/a | n/a% |
| tud | blur[gt] s=4 aq0 vs base aq0 | 6 | +2.32 | -32.5% | +1.10 | -16.5% |
| tud | blur[gt] s=4 aq0 vs base | 6 | +1.93 | -37.5% | +1.70 | -26.3% |
| tud | blur[adaptive] s=4 aq0 vs base aq0 | 6 | +1.79 | -27.8% | +0.78 | -12.3% |
| tud | blur[adaptive] s=4 aq0 vs base | 6 | +1.55 | -30.9% | +1.42 | -22.5% |
| tud | blur[adaptive] s=4 aq0 + roi vs base aq0 | 6 | +1.34 | -22.3% | +0.07 | -0.9% |
| tud | blur[adaptive] s=2 aq0 vs base | 6 | +1.06 | -16.4% | +1.29 | -20.6% |
| tud | blur[adaptive] s=4 aq0 + roi vs base | 6 | +1.06 | -22.6% | +0.83 | -13.6% |
| tud | blur[adaptive] s=2 aq0 + roi vs base aq0 | 6 | +0.92 | -10.1% | -0.01 | +0.4% |
| tud | blur[adaptive] s=2 aq0 + roi vs base | 6 | +0.92 | -15.7% | +0.78 | -12.8% |
| tud | blur[adaptive] s=2 aq0 vs base aq0 | 6 | +0.90 | -9.2% | +0.64 | -10.0% |
| tud | blur[gt] s=2 aq0 vs base | 6 | +0.76 | -13.0% | +1.42 | -22.3% |
| tud | blur[gt] s=2 aq0 vs base aq0 | 6 | +0.74 | -10.6% | +0.76 | -11.7% |
| tud | roi aq0 vs base | 6 | +0.03 | -0.2% | +0.28 | -5.6% |
| tud | base vs base aq0 | 6 | +0.01 | +4.1% | -0.71 | +13.5% |
| tud | roi small-48 aq0 vs base | 6 | -0.02 | +0.3% | +0.24 | -5.0% |
| tud | roi overlap>=25% aq0 vs base aq0 | 6 | -0.09 | +6.2% | -0.41 | +6.8% |
| tud | roi aq0 vs base aq0 | 6 | -0.15 | +7.2% | -0.52 | +8.8% |
| tud | roi small-48 aq0 vs base aq0 | 6 | -0.16 | +7.1% | -0.57 | +9.5% |
| tud | base half vs base aq0 | 6 | -0.87 | +6.5% | -0.12 | +1.8% |
| tud | base aq0 half vs base aq0 | 6 | -0.87 | +6.5% | -0.12 | +1.8% |
