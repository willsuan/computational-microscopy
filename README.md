# Computational microscopy

When can a microscope repeat a scan, stop collecting images or skip a write? This project brings together seven studies. Each compares a decision with a simpler rule under the same measurement constraints. The comparisons below use simulations unless stated otherwise. The row-gap study masks public measured images. None of these results validates an instrument or a hardware saving.

The [cross-study analysis](across-studies/ANALYSIS.md) asks when a more complicated method earns its place. It compares each gain with a stronger simple rule, checks what changed across conditions and reports costs on other measures.

## Can we trust the instrument?

| Question | Main comparison | Main limit | Evidence |
|---|---|---|---|
| [**AFM thermal drift**](studies/afm-thermal-drift/) · When can a heated scan restart? | With exact readings, the four-probe rule matched the full-state restart time in 4,096 cases. It cut mean wait by 12.849 s (95% interval 12.747–12.953) versus the earlier four-probe bound. | A varying 1 mK error erased the gain in a separate test. The model limits relative tip motion to 1 nm. | [README](studies/afm-thermal-drift/README.md) · [Analysis](studies/afm-thermal-drift/ANALYSIS.md) · [Paper](studies/afm-thermal-drift/article/Thermal-Drift-paper.pdf) |
| [**Microscope geometry**](studies/electron-microscope-calibration/) · Where does the electron beam bend? | On 63 instruments, adding spot width and recalibrating cut mean absolute axial error from 582 to 448 µm at equal image cost (95% interval for the reduction 79–196 µm). | Without the extra current term, error averaged 452 µm. The term’s gain remains uncertain (95% interval −15 to +21 µm). Independent optics remain untested. | [README](studies/electron-microscope-calibration/README.md) · [Analysis](studies/electron-microscope-calibration/ANALYSIS.md) · [Paper](studies/electron-microscope-calibration/docs/Geometry-paper.pdf) |
| **Tip wear** · Can a scan warn of a blunting tip? | At 5 nm per pixel, a frequency classifier caught 130/144 gradual events versus 99 for a simple contrast ratio. | On changing textures it caught 60/72 versus 71 for the ratio. A simple rule also caught more fractures. The classifier failed at the finer pixel size, where a simple ratio did better. | [Evidence pack](studies/tip-wear/README.md) |

**What to check next.** Record temperature and tip position together on an independent holder. On a separate panel of 512 histories at 1 mK, the simple rule using heating and cooling saved 4.141 s over cooling alone (95% interval 3.963–4.311). Joint optimization added just 0.004 s (0–0.010). Keep the simple rule as the benchmark.

## How much data do we need?

| Question | Main comparison | Main limit | Evidence |
|---|---|---|---|
| [**Electron holography**](studies/adaptive-electron-holography/) · When should acquisition stop? | Across 19,200 attempts, the boosted forecast used 2.14% fewer frames than simple power projection (95% interval 1.51–2.75%) and 13.46% fewer than quadratic forecasting (13.08–13.85%). | Without the startup condition, power projection used fewer frames. In a separate test at the simulator default, fixed pooling reported every field within tolerance and the forecast declined them all. The forecast declined 58.3% of attempts. Late brightening can reverse the advantage. | [README](studies/adaptive-electron-holography/README.md) · [Analysis](studies/adaptive-electron-holography/ANALYSIS.md) · [Paper](studies/adaptive-electron-holography/docs/Holography-paper.pdf) |
| [**Sparse STEM**](studies/sparse-stem-defect-detection/) · Should a detector fill gaps first? | With 20% of pixels, direct detection took 52.34 versus 71.48 ms per field for local filling. The pooled detection F1 difference was +0.34 percentage points (95% interval −0.04 to +0.73). | Fourier filling located its own matches more precisely (0.526 vs 0.581 pixels). Noise pushed direct precision below target. Timings cover CPU work only. | [README](studies/sparse-stem-defect-detection/README.md) · [Analysis](studies/sparse-stem-defect-detection/ANALYSIS.md) · [Paper](studies/sparse-stem-defect-detection/docs/Sparse-STEM-paper.pdf) |
| **Row gaps** · Does filling missing rows preserve texture? | On measured scanning ion conductance images with ten-row gaps, boosting beat shape-preserving cubic interpolation on masked PSNR in 112/112 frames. | Spectrum error rose in 108 frames. Four dates supplied correlated images. | [Evidence pack](studies/row-gaps/README.md) |

## Can this pattern be made?

| Question | Main comparison | Main limit | Evidence |
|---|---|---|---|
| **TwinLitho** · Could any permitted dose plan work? | The screen deferred 603 of 3,000 requests. A retrospective check ruled out every legal plan for 600 and left 3 unresolved. The target-only rule tied. | A calibrated forecast of the current plan saved 51.97% of wasted charge versus 15.28% for the screen before setup, but lost 1 realized success. | [Evidence pack](studies/twinlitho/README.md) |

[What did not work](studies/what-did-not-work.md) covers the interrupted cascade test, atomic fabrication and SEM autofocus.

## Verify the records

From the repository root, run `python3 check.py` with Python 3.10 or later. It uses only the standard library. It checks the four study manifests and the [pack hashes](SOURCES.csv), recalculates the three packs and compares [studies.json](studies.json) with the overview and pack READMEs. It also checks the cross-study tables and figure against the saved study tables. Run `python3 across-studies/analyze.py` to rebuild them. It computes exact binomial limits and reads archived bootstrap endpoints.

The registry gives each calculation. Release sources start in the listed study folder. Original pack and parked study paths start at the archived workspace root.

For the four offline study checks, use Python 3.12 with NumPy and SciPy.

```sh
python3 check.py --full --python /path/to/venv/bin/python
```

The checks run in parallel with a ten-minute timeout each. The checker compares each study’s files before and after the run. Both modes skip parked studies. Neither trains models or validates hardware.

Run the checker tests with `python3 -m unittest discover -s tests -v`.

## Credits and reuse

[CREDITS.md](CREDITS.md) records contributions and data sources. No license has been granted yet for this project’s own code. Third-party parts keep their own terms.
