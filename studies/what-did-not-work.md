# What did not work

## Cascades · 2.3

**Can a spectrum recover a twist angle when the simulation grid changes?** A dense search used either of two spectral libraries. At the same calibration cost, a simpler control interpolated between the libraries and refined the angle with a quadratic fit. It recovered the correct family and angle across all three grids on 673/720 draws versus 656/720 for dense search. The difference for dense search minus control was −2.36 percentage points (descriptive 95% paired interval −4.72 to −0.69).

**A power interruption left the test incomplete.** Only ten complete angle blocks contributed. The interval conditions on those blocks. Agreement across grids can still hide errors in the fitted angle. A fresh, complete comparison would need to test uncertainty in charge neutrality too.

## Atomic fabrication · 3.18

**Can a learned tie breaker finish more simulated silicon layouts?** A learned ranker chose between atom moves with equal immediate expected progress. Under the same action and exposure limits, it completed 182/256 builds. Ordinary analytical tie breaking and an explicit calculation of the next layout each completed 182/256. Against ordinary tie breaking the paired difference was zero percentage points (bootstrap interval −1.17 to +1.17).

The ranker improved a local measure of progress without improving final completion on the two fixed targets. Judge the policy on finished layouts and damage.

## SEM autofocus · 3.25

**Can a focus controller find the optimum on another acquisition date?** The test replayed recorded scanning electron micrographs with synthetic frames at the simulator boundary. Across six held dates weighted equally, ridge regression reached the exact optimum in 13.2% of trials and a randomized forest in 22.8%. The supplied reinforcement learning policy reached 64.2%. Returning to the sharpest image it had seen on truncated searches raised that rate to 73.3%.

The simple fallback improved the supplied policy, which had trained on all 40 volumes. Dates alone cannot separate specimens. Test on unseen specimens and compare against the same fallback before claiming transfer.

[Study registry](../studies.json) · [Overview](../README.md)
