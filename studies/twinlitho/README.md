# Can any legal dose plan make this pattern?

A forecast can reject a poor plan even when a better one would work. TwinLitho tested whether a screen could flag targets beyond the process limits.

## How the comparison worked

Each simulated request supplied a noisy calibration patch, a target and a charge budget. Success required at least 0.80 intersection over union between the written pattern and target. All methods considered the same proposed plan. The target-only control bounded how much exposure could reach the target. The joint screen also penalized spill outside it. A simpler forecast estimated the overlap for the proposed plan alone. Separate calibration requests set the cutoffs.

Only the later audit knew the true simulated blur and gain. It ruled out a request only when no legal allocation could pass in any of nine specified process and motion states. Each plan had to spend its assigned charge on exactly 1,536 sites in increments of 1/16, with at most four units per site. The audit counted requests once across states.

| Rule | Deferred / requested | Ruled out later | Unresolved | Deferred plans that could pass | Realized successes kept | Gross waste saved |
|---|---:|---:|---:|---:|---:|---:|
| Joint screen | 603/3,000 | 600 | 3 | 0 | 462/462 | 15.28% |
| Target only | 603/3,000 | 600 | 3 | 0 | 462/462 | 15.28% |
| Current-plan overlap forecast, calibrated cutoff | 2,009/3,000 | 902 | 1,100 | 7 | 461/462 | 51.97% |

A plan could pass in some state yet fail in the single state drawn for its request. Gross waste includes every calibration patch and the expected target charge on failed writes. Savings use writing every plan as the baseline.

| Comparison | Result |
|---|---:|
| Realized successes lost by forecasting the current plan | 1 |
| Joint screen exclusions as a share of requests | 20.00% |
| One-sided 95% lower limit on that share | 18.80% |
| One-sided 95% upper limit on unverified share of deferrals | 1.28% |
| Joint screen waste saving minus best eligible rival, percentage points (paired interval) | −36.69 (−37.97 to −35.40) |
| Extra charge for the joint screen versus writing all requests after initial calibration, simulated units | 198,016 |

## What failed

The target-only rule tied the joint screen. The current-plan forecast avoided more wasted charge but rejected some plans that could pass. The initial calibration campaign cost more than the joint screen saved on this batch. Without its calibration allowance, the joint screen needed no such campaign. It deferred 912 requests, ruled out 851 and saved 23.29% of gross waste with all 462 successes kept, but left 61 deferrals unresolved instead of 3. The paired interval reselects the best eligible rival in each resample and conditions on one calibration. Registration errors, other motions and different dose constraints fall outside the exclusion argument. A prospective refusal alone cannot establish impossibility.

## What would change the conclusion?

Test whether the screen can suggest a specific layout change that rescues more requests than the simple forecast at the same total charge. Include calibration and count successful writes lost through refusals.

[Grouped counts](data/groups.csv) · [Charges and retention](data/summary.csv) · [Paired intervals](data/decision.json) · [Overview](../../README.md)
