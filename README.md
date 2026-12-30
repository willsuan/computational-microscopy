# Computational microscopy

**Better software can get more from the readings a microscope already takes.** Each gain has limits, so it needs a new check when the instrument, the sample or the goal changes.

We compare that idea with the results of seven studies. Within each study, the methods we compare receive the same readings, though a simpler method may ignore some of them. The row-gap study hides rows of public measured images, and the other main results come from simulations. We have not tested any result on a working microscope.

![What was left of the wait, errors or processing time after switching to the better method, for four studies](across-studies/thesis.svg)

## What better software gained

| Study | What the same readings gave | Where the gain stops |
|---|---|---|
| [**AFM thermal drift**](studies/afm-thermal-drift/) · When can a heated scan restart? | With exact readings, a new rule for the same four thermometers cut the mean wait from 303.8 to 290.9 s. Neither rule started early in 4,096 cases. | With 1 mK of sensor error on 512 new cases, the gain fell to zero. A later rule built for sensor error still shortened the wait. |
| [**Electron holography**](studies/adaptive-electron-holography/) · How should repeated images be combined? | Combining the waves before measuring phase cut wrong reports from 523 to 2 of 8,002. A report is wrong when its phase misses the study's tolerance. | A single simulated condition supplied 429 of the 521 avoided errors. Alignment and weighting changed too. |
| [**Microscope geometry**](studies/electron-microscope-calibration/) · Where does the electron beam bend? | Using the width of each spot as well as its position cut the mean position error from 582 to 448 µm on 63 instruments. Each method had its own calibration. | Error rose on 19 instruments. The reported range held the true position on 54 of 63. |
| [**Sparse STEM**](studies/sparse-stem-defect-detection/) · Do gaps need filling before we look for defects? | Reading the measured pixels directly cut processing from 71.5 to 52.3 ms per field, with no clear change in detection. | On a different simulated camera with noise, it flagged 50 of 80 intact fields. Filling the gaps first flagged even more. |
| [**TwinLitho**](studies/twinlitho/) · Can any allowed exposure plan make this pattern? | The calibration patch that every method shares let a screen stop 603 of 3,000 writes and keep all 462 that would have succeeded. | A simpler screen did just as well. A forecast of the proposed plan avoided more waste but lost a write that would have succeeded. The separate run that set the cutoffs cost more than the screen saved on this batch. |

Geometry and holography support the idea best. The thermal gain in the table needs exact readings. Sparse STEM saves computing time and shows no clear gain in detection. TwinLitho supports the idea weakly.

## What the limits look like

| Study | What happened |
|---|---|
| [**Tip wear**](studies/tip-wear/) · Can a scan warn of a blunting tip? | A classifier caught 130 of 144 cases of gradual wear at 5 nm per pixel, against 99 for a simple ratio. At 1 nm per pixel it caught 1. The planned version failed, and we picked out this version after seeing the results. |
| [**Row gaps**](studies/row-gaps/) · Does filling missing rows preserve texture? | Boosted trees improved the pixel score on all 112 frames and made the texture spectrum worse on 108. The better score hid a loss of texture. |

## Where the gains came from

Three studies use something that the simpler method leaves out. The thermal rule uses how the temperatures changed over time to bound the heat left in the holder. The holography method lines up the waves and gives clearer fringes more weight before measuring phase, and the study cannot say which step helped. The geometry fit reads the width of the beam spot. Sparse STEM works the other way, because it drops a step that did not clearly help.

More complicated methods often showed no clear gain. The [cross-study analysis](across-studies/ANALYSIS.md) compares 32 more complicated methods with simpler rules. Ten showed a clear gain on the main measure, and only two of those held up with saved intervals in the other tests. Both come from other thermal drift tests, not from the tables above. Neither could lose on its main measure, so only the size of the gain tells us something.

## How far to trust this

We wrote the thesis after seeing the results, and the studies were not designed together to test it. The gains differ in kind, so they cannot be added or ranked. No study showed that a microscope could use a lower dose. A fair next test would fix one method in advance and run it on a real instrument.

[Results by study](RESULTS.md) gives the main numbers, intervals and papers. [What did not work](studies/what-did-not-work.md) covers three projects that we set aside.

## Verify the records

From the repository root, run `python3 check.py` with Python 3.10 or later. It uses only the standard library. It checks the four study manifests and the [pack hashes](SOURCES.csv), recalculates the three packs and compares [studies.json](studies.json) with the [results page](RESULTS.md) and pack READMEs. It also checks this page, the cross-study tables and both figures against the saved study tables. Run `python3 across-studies/analyze.py` to rebuild them. It computes exact binomial limits and reads archived bootstrap endpoints.

[studies.json](studies.json) lists the source and calculation for each number. The three packs are tip wear, row gaps and TwinLitho, which keep only small result tables here. Source paths for the other four studies start in the study folder. The original paths in SOURCES.csv and the paths for the projects we set aside refer to an archive that is not in this repository.

For the four offline study checks, use Python 3.12 with NumPy and SciPy.

```sh
python3 check.py --full --python /path/to/venv/bin/python
```

The checks run in parallel with a ten-minute timeout each. The checker compares each study’s files before and after the run. Both modes skip parked studies. Neither trains models or validates hardware.

Run the checker tests with `python3 -m unittest discover -s tests -v`.

## Credits and reuse

The studies answer challenges from [Microscopy Hackathon 3](https://kaliningroup.github.io/mic_hackathon_3/). William Suan directed the project, set the research questions and developed the theoretical results. Claude Code and OpenAI Codex agents wrote nearly all project-specific code. [CREDITS.md](CREDITS.md) gives the full record and the data sources. No license has been granted yet for this project’s own code. Third-party parts keep their own terms.
