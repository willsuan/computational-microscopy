# Can an AFM warn of tip wear during a scan?

A frequency classifier caught more gradual damage overall. The choice depends on what changes under the tip.

## How the comparison worked

The simulation varied tip condition and surface texture at pixel sizes of one and five nanometers. The tables show the coarser setting. A logistic model used changes in spatial frequencies along the scan. The strongest eligible simple control for gradual wear compared contrasts at lags of one and two pixels. Both rules used the incoming scan without a second pass. To qualify, a rule needed a one-sided upper confidence limit on false stops, adjusted for the number of rules tested, of at most 5% in each clean population.

| Simulated outcome | Frequency classifier | Simple ratio |
|---|---:|---:|
| Pixel size | 5 nm per pixel | 5 nm per pixel |
| Gradual wear, both textures | 130/144 | 99/144 |
| Stationary fibers | 70/72 | 28/72 |
| Changing fibers | 60/72 | 71/72 |
| Fractures | 19/48 | 21/48 |
| False stops on clean fields | 0/448 | 1/448 |
| Gradual events caught within 64 rows | 0 | 2 |

A valid alert comes at or after damage starts. The score counts rows until the alert and charges the rest of the scan for a miss or premature alert. Positive savings favor the classifier. The fracture comparison below uses the stronger fracture control, a ratio at lags of four and eight pixels.

| Damage | Best simple control, detections | Mean penalty rows saved per event | Paired bootstrap interval |
|---|---:|---:|---:|
| Gradual | 99/144 | 92.9 | 61.5 to 125.2 |
| Fracture | 30/48 | −91.6 | −202.4 to 8.0 |

## What failed

The planned classifier combined frequency and geometry. Its limits were 8.21% at 5 nm and 6.32% at 1 nm, so it failed the clean-scan criterion at both pixel sizes. At 1 nm per pixel the frequency classifier also failed that criterion and caught 1/144 gradual events. A ratio at lags of four and eight pixels passed and caught 58/144. The frequency-only result came from a comparison after the outcomes were known. It reduced misses on stationary fibers but gave no prompt gradual warnings. The intervals describe those simulated fields and the selection of controls. They cannot establish performance on new material.

## What would change the conclusion?

Compare the frozen rules on independent surfaces with known tip condition, labeled onset times and ordinary texture changes. Require earlier warnings at matched false-stop risk and count the cost of interrupting clean scans before recommending an automatic stop.

[Detection and delay counts](data/passive-lines.csv) · [Paired comparisons](data/post-release.csv) · [Overview](../../README.md)
