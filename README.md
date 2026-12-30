# Computational microscopy

When can a microscope repeat a scan, stop collecting images or skip a write? These four releases and three smaller studies compare each decision with a simpler rule under the same measurement constraints. The comparisons below use simulations unless stated otherwise. The row-gap study masks public measured images. None of these results validates an instrument or a hardware saving.

## Can we trust the instrument?

| Question | Main comparison | Main limit | Evidence |
|---|---|---|---|
| **AFM thermal drift** · When can a heated scan restart? | With exact readings, the four-probe rule matched the full-state restart time in 4,096 cases. It cut mean wait by 12.849 s (95% interval 12.747–12.953) versus the earlier four-probe bound. | A varying 1 mK error erased the gain in a separate test. The model limits relative tip motion to 1 nm. | [Release](https://github.com/willsuan/afm-thermal-drift/blob/425623c73ba1eac00d461b6fba0def1fa59d5495/ANALYSIS.md) |
| **Microscope geometry** · Where does the electron beam bend? | On 63 instruments, adding spot width and recalibrating cut mean absolute axial error from 582 to 448 µm at equal image cost (95% interval for the reduction 79–196 µm). | Without the extra current term, error averaged 452 µm. The term’s gain remains uncertain (95% interval −15 to +21 µm). Independent optics remain untested. | [Release](https://github.com/willsuan/electron-microscope-calibration/blob/b6277e616498aafda6fff28c814daba69c1b4720/ANALYSIS.md) |
| **Tip wear** · Can a scan warn of a blunting tip? | At 5 nm per pixel, a frequency classifier caught 130/144 gradual events versus 99 for a simple contrast ratio. | On changing textures it caught 60/72 versus 71 for the ratio. A simple rule also caught more fractures. The classifier failed at the finer pixel size, where a simple ratio did better. | [Evidence pack](studies/tip-wear/README.md) |

**What to check next.** Record temperature and tip position together on an independent holder. On a separate panel of 512 histories at 1 mK, the simple rule using heating and cooling saved 4.141 s over cooling alone (95% interval 3.963–4.311). Joint optimization added just 0.004 s (0–0.010). Keep the simple rule as the benchmark.

## How much data do we need?

| Question | Main comparison | Main limit | Evidence |
|---|---|---|---|
| **Electron holography** · When should acquisition stop? | Across 19,200 attempts, the boosted forecast used 2.14% fewer frames than simple power projection (95% interval 1.51–2.75%) and 13.46% fewer than quadratic forecasting (13.08–13.85%). | Without the startup condition, power projection used fewer frames. In a separate test at the simulator default, fixed pooling reported every field within tolerance and the forecast declined them all. The forecast declined 58.3% of attempts. Late brightening can reverse the advantage. | [Release](https://github.com/willsuan/adaptive-electron-holography/blob/3a121a123dfef3793d33b8893d96969b5adfee59/ANALYSIS.md) |
| **Sparse STEM** · Should a detector fill gaps first? | With 20% of pixels, direct detection took 52.34 versus 71.48 ms per field for local filling. The pooled detection F1 difference was +0.34 percentage points (95% interval −0.04 to +0.73). | Fourier filling located its own matches more precisely (0.526 vs 0.581 pixels). Noise pushed direct precision below target. Timings cover CPU work only. | [Release](https://github.com/willsuan/sparse-stem-defect-detection/blob/ae120cf652b3439a88dadb67e999d080c542c8cd/ANALYSIS.md) |
| **Row gaps** · Does filling missing rows preserve texture? | On measured scanning ion conductance images with ten-row gaps, boosting beat shape-preserving cubic interpolation on masked PSNR in 112/112 frames. | Spectrum error rose in 108 frames. Four dates supplied correlated images. | [Evidence pack](studies/row-gaps/README.md) |

## Can this pattern be made?

| Question | Main comparison | Main limit | Evidence |
|---|---|---|---|
| **TwinLitho** · Could any permitted dose plan work? | The screen deferred 603 of 3,000 requests. A retrospective check ruled out every legal plan for 600 and left 3 unresolved. The target-only rule tied. | A calibrated forecast of the current plan saved 51.97% of wasted charge versus 15.28% for the screen before setup, but lost 1 realized success. | [Evidence pack](studies/twinlitho/README.md) |

[What did not work](studies/what-did-not-work.md) covers the interrupted cascade test, atomic fabrication and SEM autofocus.

## Verify the records

Run this command from the repository root with Python 3.10 or later. It needs only the standard library.

```sh
python3 check.py
```

The checker verifies the [table hashes](SOURCES.csv), recalculates the three packs and compares the results with [studies.json](studies.json) and both levels of READMEs. It computes exact binomial limits and reads archived bootstrap endpoints.

The registry gives calculations and release revisions. Release paths start at each pinned repository root. Original paths for the packs and parked studies start at the archived workspace root.

With all four clean sibling clones in the parent directory, run their offline checks in parallel. Use Python 3.12 with NumPy and SciPy for the thermal check. Each check has a ten-minute timeout.

```sh
python3 check.py --repos .. --python /path/to/venv/bin/python
```

The default check marks releases as SKIPPED. Both modes skip the parked studies. Neither command trains models or validates hardware.

Run the checker tests with `python3 -m unittest discover -s tests -v`.

## Credits and reuse

[CREDITS.md](CREDITS.md) records contributions and data sources. No license has been granted yet for this project’s own code. Third-party parts keep their own terms.
