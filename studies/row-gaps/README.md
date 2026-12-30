# Does filling skipped rows preserve surface texture?

A predictor can reduce pixel error and still distort the distribution of spatial frequencies. This study used public measured scanning ion conductance microscopy (SICM) images.

## How the comparison worked

The test hid ten consecutive rows in each twenty-row strip, removing half of each image. A frozen boosted tree model corrected linear interpolation using nearby slopes, horizontal context and gap shape. Shape-preserving piecewise cubic interpolation (PCHIP) gave the highest mean pixel score among the conventional controls, ahead of linear interpolation and cubic splines.

The test scored only the missing pixels for peak signal-to-noise ratio (PSNR). Higher values indicate smaller pixel errors. The spectrum score averages absolute differences in log radial power over the whole image. Lower values indicate closer agreement.

| Ten-row gaps | PCHIP | Boosted predictor |
|---|---:|---:|
| Mean masked PSNR (dB) | 38.470 | 39.292 |
| Mean spectrum error | 0.0764 | 0.1193 |

| Paired comparison | Result |
|---|---:|
| Frames with higher PSNR under boosting | 112/112 |
| Frames with higher spectrum error under boosting | 108/112 |
| Acquisition dates | 4 |
| Mean PSNR gain after omitting each date in turn (dB) | 0.745 to 0.882 |

## What failed

Boosting increased spectrum error on most frames despite its higher pixel scores. The range above measures sensitivity to leaving out a date. Nearby frames share acquisition history and two dates may belong to one sequence. Only June 17 had no frames in the earlier pilot. These counts cannot establish independent replication, a safe live scanning policy or a result for electron microscopy.

## What would change the conclusion?

On an independent specimen, compare a fixed equal blend of the two estimates with both methods. Require higher masked PSNR than PCHIP and lower spectrum error than boosting on both random masks and long gaps.

## Data source

Zahra Ayar, Marcos Penedo, Jialin Shi, Barney Drake and Georg Fantner released the images as the [SICM images dataset](https://zenodo.org/records/24306933) under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). This folder holds no image and no reconstruction. The score table lists the dataset's file names with error measures computed from the images.

[Frame scores](data/scores.csv) · [Overview](../../README.md)
