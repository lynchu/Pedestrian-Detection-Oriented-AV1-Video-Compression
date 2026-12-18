# box_propagation_blur

BD-AP50：相同碼率下平均多得的 AP50（pp，正值較好）。BD-rate：相同 AP50 / GT PSNR 所需碼率（負值較好）。

| clip | family（vs anchor） | 點數 | BD-AP50 (pp) | BD-rate AP50 | BD-PSNR 人工框 (dB) | BD-rate 人工框 PSNR |
|---|---|---:|---:|---:|---:|---:|
| pets | N=8 flow vs base aq0 | 6 | +3.77 | -39.0% | -0.10 | -1.2% |
| pets | N=8 hold vs base aq0 | 6 | +3.45 | -39.3% | -0.61 | +5.9% |
| pets | N=4 hold vs base aq0 | 6 | +3.35 | -39.2% | -0.08 | -1.7% |
| pets | N=1 every-frame vs base aq0 | 6 | +3.27 | -40.2% | +0.06 | -3.2% |
| pets | N=12 hold vs base aq0 | 6 | +3.20 | -32.4% | -0.77 | +7.5% |
| pets | N=12 flow vs base aq0 | 6 | +3.19 | -42.4% | +0.08 | -4.3% |
| pets | N=4 flow vs base aq0 | 6 | +3.05 | -37.3% | +0.05 | -3.3% |
| tud | N=8 flow vs base aq0 | 6 | +1.23 | -17.0% | +0.65 | -10.0% |
| tud | N=12 hold vs base aq0 | 6 | +1.01 | -17.8% | +0.51 | -8.1% |
| tud | N=1 every-frame vs base aq0 | 6 | +1.01 | -15.3% | +0.66 | -10.2% |
| tud | N=12 flow vs base aq0 | 6 | +1.00 | -16.7% | +0.59 | -9.3% |
| tud | N=8 hold vs base aq0 | 6 | +0.86 | -13.3% | +0.62 | -9.6% |
| tud | N=4 flow vs base aq0 | 6 | +0.84 | -11.1% | +0.64 | -9.9% |
| tud | N=4 hold vs base aq0 | 6 | +0.77 | -11.5% | +0.65 | -10.1% |
