"""Read archived study evidence and orient saved contrasts toward the added step."""
import csv
import json
import math
from functools import lru_cache
from pathlib import Path
from statistics import fmean

if __package__:
    from .catalog import METHODS
else:
    from catalog import METHODS

HERE = Path(__file__).resolve().parent
STUDIES = HERE.parent / "studies"
A = "afm-thermal-drift"
G = "electron-microscope-calibration"
H = "adaptive-electron-holography/study/science/data/matched"
S = "sparse-stem-defect-detection/study/science/data"
R = "row-gaps/data/scores.csv"
P = "tip-wear/data"
L = "twinlitho/data"
MAIN, PART, OTHER, SECOND, WEAK = "main", "part", "other", "second", "weaker rival"
MAPS = H.rsplit("/", 1)[0]
MOTION = "adaptive-electron-holography/motion-check/evidence"
SITE = "sparse-stem-defect-detection/follow-up"


def record(path):
    return json.loads((STUDIES / path).read_text(encoding="utf-8"))


@lru_cache(None)
def read(path):
    with (STUDIES / path).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def one(rows, **keys):
    found = [r for r in rows if all(r[k] == v for k, v in keys.items())]
    if len(found) != 1:
        raise ValueError(f"Expected one row for {keys}, found {len(found)}")
    return found[0]


def values(row, fields):
    return tuple(int(row[k]) for k in fields.split())


def effect(row, fields, factor=1):
    d, lo, hi = (factor * float(row[k]) for k in fields.split())
    return (d, hi, lo) if factor < 0 else (d, lo, hi)


def counts(deltas):
    return tuple(sum((x > 0) - (x < 0) == sign for x in deltas) for sign in (1, 0, -1))


def result(code, role, panel, rival, measure, unit, source, key, delta,
           paired=("", "", ""), n="", arms=("", ""), frames_saved="", *, kind="", n_unit="", equal=False, withheld=False, note=""):
    """Positive favors the added step. Never infer pair agreement from equal means."""
    m = METHODS[code]
    if role == OTHER:
        kind = kind or "change"
    if (n or paired[1] != "") and not n_unit:
        n_unit = dict(T="histories", G="instruments", H="attempts", S="fields",
                      R="frames", P="scans", L="requests")[code[0]]
    d, lo, hi = delta if isinstance(delta, tuple) else (delta, "", "")
    w, t, lost = paired
    if t != "":
        if n != "" and int(n) != w + t + lost:
            raise ValueError(f"Pair count mismatch for {key}")
        n = w + t + lost
    if withheld:
        outcome = "both withheld"
    elif (w == lost == 0 and t) or equal or (t == "" and d == 0 and lo == ""):
        if d != 0 or (equal and (w or lost)):
            raise ValueError(f"Unequal results for {key}")
        outcome = "same result"
        if t == "":
            note = (note + " Equal totals only, pairs not saved.").strip()
    elif lo != "":
        outcome = "gain" if lo > 0 else "loss" if hi < 0 else "no clear difference"
    else:
        outcome = "better*" if d > 0 else "worse*" if d < 0 else "equal totals*"
    if m.guarantee and role in (MAIN, OTHER, PART) and (d < 0 or lost):
        raise ValueError(f"{code}: unexpected reversal in {key}")
    if outcome == "equal totals*":
        note = "Discordant pairs cancel on this secondary count."
    path, *extra = source.split(" + ")
    if extra:
        key += " (also " + ", ".join(extra) + ")"
    return dict(contrast=code, study=path.split("/")[0], role=role, kind=kind, panel=panel,
                rival=rival, measure=measure, unit=unit, difference=d, low=lo, high=hi,
                wins=w, ties=t, losses=lost, outcome=outcome, source_file="studies/" + path,
                row_key=key, n=n, c_value=arms[0], rival_value=arms[1], frames_saved=frames_saved,
                n_unit=n_unit, method=m.name, how_built=m.built, cannot_lose="yes" if m.guarantee else "no",
                construction_source=m.guarantee, met_target=m.target, chosen_after_results=m.after, note=note)


def thermal():
    for panel in ("regular1", "regular3", "up1", "down1", "up3", "down3"):
        base = f"{A}/learning/study/{panel}"
        path = base + "/paired.csv"
        cases = read(base + "/releases.csv")
        for rival in ("thermal", "protected"):
            row = one(read(path), group=rival)
            wait = [int(x[rival]) - int(x["ridge"]) for x in cases]
            if not math.isclose(fmean(wait), float(row["wait_saved"]), abs_tol=1e-10):
                raise ValueError(f"{path}: wait_saved vs releases")
            role = (WEAK if rival == "protected" else MAIN) if panel == "regular1" else (SECOND if rival == "protected" else OTHER)
            key = f"group={rival} vs ridge"
            yield result("T1", role, panel, rival, "wait saved", "s",
                         path + " + releases.csv", key + ", all i", effect(row, "wait_saved lo hi"), counts(wait))
            yield result("T1", SECOND, panel, rival, "valid repeats", "repeats/h",
                         path, key, effect(row, "gain_hr vl vh"), n=len(cases))
            early = [[int(x[m]) < int(x["oracle"]) for x in cases] for m in ("ridge", rival)]
            c, s = map(sum, early)
            yield result("T1", SECOND, panel, rival, "early starts avoided", "starts",
                         base + "/releases.csv", f"all i, ridge and {rival} < oracle", s-c,
                         counts([b-a for a, b in zip(*early)]), arms=(c, s))

    for panel in ("regular1", "regular3", "shift1", "shift3"):
        path = f"{A}/heating/study/{panel}/comparisons.csv"
        before = one(read(path), candidate="control", control="before")
        yield result("T2", SECOND, panel, "before", "heating record saving", "s", path,
                     "control vs before", effect(before, "wait_saved lo hi"), values(before, "earlier ties later"))
        outcomes = f"{A}/heating/study/{panel}/outcomes.csv"
        c, s = [float(one(read(outcomes), method=m)["mean_wait_s"]) for m in ("direct", "control")]
        yield result("T2", SECOND, panel, "control", "standalone joint saving", "s", outcomes,
                     "direct vs control", s-c, arms=(c, s))
        for rival in (["control", "before", "single"] if panel == "regular1" else ["control"]):
            row = one(read(path), candidate="complete", control=rival)
            role = WEAK if rival == "before" else MAIN if panel == "regular1" else OTHER
            if rival == "single":
                role = SECOND  # The archived controller combines multiple bounds.
            key = f"complete vs {rival}"
            paired = values(row, "earlier ties later")
            yield result("T2", role, panel, rival, "wait saved", "s", path, key,
                         effect(row, "wait_saved lo hi"), paired)
            yield result("T2", SECOND, panel, rival, "valid repeats", "repeats/h", path,
                         key, effect(row, "rate_gain rate_lower rate_upper"), n=sum(paired))

    yield from cooling()
    yield from contacts()
    path = A + "/noise/audit/effects.csv"
    for r in read(path):
        if r["rival"] != "union_control":
            continue
        panel = r["panel"]
        key = panel + ",combined vs union_control"
        pairs = values(r, "faster same slower")
        yield result("T5", MAIN if panel == "regular1" else OTHER, panel, r["rival"], "wait saved", "s",
                     path, key, effect(r, "mean_seconds lo95 hi95"), pairs)
        yield result("T5", SECOND, panel, r["rival"], "valid repeats", "repeats/h", path, key,
                     effect(r, "mean_extra_valid_per_h rate_lo rate_hi"), n=sum(pairs))

    path = A + "/calibration/protocol/study/summary.json"
    row = one(record(path)["comparison"], against="matched_prefix", strongest="prefix_running")
    lo, hi = row["block_interval_nm"]
    yield result("T7", MAIN, "measured approaches", "prefix_setup", "absolute error saved", "nm",
                 path, "comparison.matched_prefix reversed", (-row["average_advantage_nm"], -hi, -lo),
                 values(row, "losses ties wins"), n_unit="approaches",
                 note="Reversed setup vs best equal-cost alternative, reselected in each block draw.")


def cooling():
    base = A + "/cooling/study/"
    for code, method, rival, role in [
        ("T3", "observer", "fixed_rate", MAIN), ("T3", "observer", "four", WEAK),
        ("T3", "observer", "raw_decay_history", SECOND), ("T6", "cap_hybrid", "cap_decay_history", MAIN),
        ("T9", "fixed_rate", "HF", MAIN)]:
        for bank, prefix, panel in [("test", "", "exact"), ("shift", "", "shift exact"), ("shift", "noise_", "shift 1 mK")]:
            if (bank == "shift" and role != MAIN) or (prefix and code == "T6"):
                continue
            a, b = prefix + method, prefix + rival
            path, totals = [base + bank + "-" + f + ".csv" for f in ("waits", "outcomes")]
            cases = read(path)
            diffs = [int(r[b])-int(r[a]) for r in cases]
            x, y = [one(read(totals), method=m) for m in (a, b)]
            wait = fmean(diffs)
            rate = float(x["valid_per_hr"]) - float(y["valid_per_hr"])
            key = f"{a} vs {b}, all i"
            source = path + " + " + bank + "-outcomes.csv"
            if bank == "test" and rival not in ("HF", "raw_decay_history"):
                r = one(read(base+"comparison.csv"), candidate=a, fastest=b)
                source += " + comparison.csv"
                iv = effect(r, "seconds lo95 hi95")
                rv = effect(r, "valid_gain_per_hr gain_lo gain_hi")
                if iv[0] != wait or not math.isclose(rv[0], rate) or counts(diffs) != values(r, "faster ties slower"):
                    raise ValueError(key)
                wait, rate = iv, rv
            if code == "T3" and bank == "shift":
                if prefix and not all(r[a] == r[b] == r["noise_HF"] for r in cases):
                    raise ValueError("Changed probe fallback")
                if not prefix and not all((d > 0) == bool(int(r["i"]) % 2) for r, d in zip(cases, diffs)):
                    raise ValueError("Changed fast-rate cases")
            yield result(code, role if bank == "test" else OTHER, panel, rival, "wait saved", "s",
                         source, key, wait, counts(diffs), arms=(x["mean_wait_s"], y["mean_wait_s"]))
            yield result(code, SECOND, panel, rival, "valid repeats", "repeats/h", source, key, rate, n=len(cases))
            c, s = int(x["fail"]), int(y["fail"])
            yield result(code, SECOND, panel, rival, "early starts avoided", "starts", totals, key, s-c,
                         n=len(cases), arms=(c, s), equal=c == s == 0)


def contacts():
    base = A + "/ramp/study/"
    path = base + "outcomes.csv"
    for (code, method, rival) in [("T4", "signed", "common"), ("T8", "common", "point")]:
        for r in read(path):
            if r["method"] != method:
                continue
            err, loss = r["error_mK"], r["loss"]
            panel = f"{err} mK, {float(loss):.0%} loss"
            key = f"{err},{loss},{method} vs {rival}"
            b = one(read(path), error_mK=err, loss=loss, method=rival)
            if loss == "0.0":
                c, s = int(r["by20"]), int(b["by20"])
                yield result(code, SECOND, panel, rival, "false alerts avoided", "alerts", path, key,
                             s-c, n=r["n"], arms=(c,s), equal=c == s, n_unit="holders")
                continue
            role = MAIN if (err, loss) == ("3", "0.25") else OTHER
            for field in ("by5", "by20"):
                c, s = int(r[field]), int(b[field])
                delta = 100*(c-s)/int(r["episodes"])
                pairs, source = ("", "", ""), path
                if code == "T4" and field == "by5":
                    source = base + "comparisons.csv + outcomes.csv"
                    match = one(read(base+"comparisons.csv"), error_mK=err, loss=loss, vs=rival)
                    pairs = values(match, "better tied worse")
                    if delta != float(match["gain"])*100:
                        raise ValueError(key)
                    delta = effect(match, "gain lo hi", 100)
                yield result(code, role if field == "by5" else SECOND, panel, rival, "faults " + field,
                             "pp", source, key + "," + field, delta, pairs, r["n"], (c,s),
                             n_unit="holders", equal=c == s and pairs[1] == "",
                             note="Arm totals count fault locations, four per holder.")


def geometry():
    base = f"{G}/study/evidence/recovery/assessment"
    path = base + "/contrasts.csv"
    history = f"{G}/study/science/data/contrasts.csv"
    for code, rival in [("G1", "distance"), ("G2", "no_current")]:
        for metric, arm, role, unit in [
            ("height_saved_mm", rival, MAIN, "mm"), ("height_saved_mm", "original", WEAK, "mm"),
            ("total", rival, SECOND, "score"), ("coverage", rival, SECOND, "fraction"),
            ("whole_column", rival, SECOND, "fraction")]:
            row = one(read(path), metric=metric, against=arm)
            name = "axial error saved" if metric == "height_saved_mm" else metric
            yield result(code, role, "assessment", arm, name, unit, path,
                         f"{metric},full vs {arm}", effect(row, "full_advantage lower upper"),
                         values(row, "wins ties losses"), row["columns"])
        adverse = base + "/adverse.csv"
        row = one(read(adverse), comparator=rival)
        removed, new = values(row, "removed_false_tight new_false_tight")
        total = int(one(read(base + "/summary.csv"), arm="full")["properties"])
        yield result(code, SECOND, "assessment", rival, "false claims avoided", "claims",
                     adverse + " + summary.csv", f"{rival}: removed/new_false_tight, full: properties",
                     removed-new, (removed, total-removed-new, new), n_unit="properties")
        for r in read(history):
            control = r["control"].removeprefix("learned_")
            if control != rival and not (code == "G1" and control == "original"):
                continue
            panel = r["panel"] + "/" + r["conditions"]
            metric = r["metric"]
            height = metric == "height_mae_mm"
            role = OTHER if control == rival and height else SECOND
            w, n = values(r, "wins n")
            pairs = (w, "", "")
            if r["losses"]:
                lost = int(r["losses"])
                pairs = w, n-w-lost, lost
            name = "axial error saved" if height else "total"
            yield result(code, role, panel, control, name, "mm" if height else "score",
                         history, f"{panel},learned vs {r['control']},{metric}",
                         effect(r, "gain low high"), pairs, n,
                         kind="repeat" if role == OTHER and r["conditions"] == "natural" else "")

    path = base + "/properties.csv"
    for code, rival in (("G1","distance"), ("G2","no_current")):
        c, s = [int(one(read(path), arm=arm, parameter="gun_deflector.z_mm")["covered"]) for arm in ("full",rival)]
        yield result(code, SECOND, "assessment", rival, "positions covered", "instruments", path,
                     "gun_deflector.z_mm,full vs "+rival, c-s, n=one(read(path), arm="full", parameter="gun_deflector.z_mm")["columns"], arms=(c,s))
    path = f"{G}/study/science/data/reported.csv"
    for key in ("correction_fallbacks","over_five_mm_nonfallback"):
        count = int(one(read(path), panel="joint40", key=key)["value"])
        yield result("G1", SECOND, "joint40/natural", "zero events", key, "instruments", path,
                     "joint40,"+key, -count, n=40, arms=(count,0), note="Reliability check, not a method comparison.")

    path = f"{G}/follow-up/contrasts.csv"
    for r in read(path):
        pop, rival = r["population"], r["against"]
        role = SECOND
        if rival == "best_non_neural":
            role = MAIN if pop == "nominal" else OTHER
        elif pop == "nominal" and rival == "mlp_32":
            role = WEAK
        key = f"{pop},mlp_2048 vs {rival},selected={r['selected']}"
        if r["neural"] != "mlp_2048":
            raise ValueError(key)
        yield result("G3", role, pop, r["selected"], "axial error saved", "mm", path, key,
                     effect(r, "saved_mm lower upper"), values(r, "improved tied worse"))
        if rival == "best_non_neural":
            summary = f"{G}/follow-up/summary.csv"
            a, b = [one(read(summary), population=pop, arm=m) for m in (r["neural"], r["selected"])]
            for field, sign in [("above2", -1), ("issued", 1)]:
                c, s = int(a[field]), int(b[field])
                yield result("G3", SECOND, pop, r["selected"], field, "instruments", summary,
                             f"{pop},mlp_2048 vs {r['selected']},{field}", sign*(c-s),
                             (0, int(a["n"]), 0) if c == s == 0 else ("", "", ""),
                             n=a["n"], arms=(c, s))


    path = base + "/contrasts.csv"
    row = one(read(path), metric="total", against="best_7")
    yield result("G1", SECOND, "assessment", "best_7", "total", "score", path, "total,best_7",
                 effect(row, "full_advantage lower upper"), n=row["columns"])

    path = G + "/follow-up/cross-fit-paired.csv"
    r = one(read(path), against="local")
    yield result("G4", MAIN, "cross-fit", "local", "axial error saved", "mm", path,
                 "joint_gp vs local", float(r["mm_saved"]), values(r, "better tied worse"))
    path = G + "/follow-up/cross-fit.csv"
    for field, unit in [("radial_um_mean", "µm"), ("height_mm_p95", "mm")]:
        c, s = [float(one(read(path), method=m)[field]) for m in ("joint_gp", "local")]
        yield result("G4", SECOND, "cross-fit", "local", field, unit, path, "joint_gp vs local,"+field,
                     s-c, n=32, arms=(c, s))

    for panel, role, size in [("assessment", MAIN, 63), ("first32/natural", OTHER, 32),
                              ("support16/natural", OTHER, 16), ("support16/masked", OTHER, 16)]:
        path = base + "/summary.csv" if role == MAIN else history.rsplit("/",1)[0]+"/source/"+panel.split("/")[0]+".csv"
        field, arm = ("height_mae_mm", "arm") if role == MAIN else ("z_mm", "method" if size == 32 else "rule")
        stage = {"stage": "stress" if "masked" in panel else "natural"} if size == 16 else {}
        c, s = [float(one(read(path), **stage, **{arm:m})[field]) for m in ("static", "physics")]
        yield result("G5", role, panel, "physics", "axial error saved", "mm", path,
                     f"{panel},static vs physics,{field}", s-c, n=size, arms=(c, s),
                     kind="repeat" if panel.endswith("natural") else "")


def scope_role(scope):
    return MAIN if scope == "eight" else OTHER if scope == "step" else PART


def holography():
    path = H + "/comparisons.csv"
    boot = H + "/bootstrap.csv"
    for r in read(path):
        scope, rival = r["scope"], r["comparator"]
        if r["trial"] != "compact" or rival not in ("projection", "quadratic", "generous", "pair_compact"):
            continue
        role = SECOND
        if rival == "projection":
            role = scope_role(scope)
        elif scope == "eight" and rival == "quadratic":
            role = WEAK
        key = f"{scope},compact vs {rival}"
        a, b = [one(read(H + "/summary.csv"), scope=scope, arm=m) for m in ("compact", rival)]
        n = int(r["n"])
        if rival != "pair_compact":
            c,s = [float(x["object_counts_per_px"]) for x in (a,b)]
            yield result("H1", SECOND, scope, rival, "specimen counts saved", "counts/px",
                         H + "/summary.csv", key + ",object_counts_per_px", s-c, n=n, arms=(c,s))
        if int(b["frames"])-int(a["frames"]) != int(r["frames_saved"]):
            raise ValueError(f"{key}: frames_saved vs summary")
        yes, no = values(r, "trial_only comparator_only")
        right, wrong = values(r, "comparator_only_wrong trial_only_wrong")
        opportunities = int(a["opportunities"])
        for field, metric, paired in [
                ("frames", "frame_saving", ("", "", "")),
                ("issued", "issue_delta", (yes, n-yes-no, no)),
                ("wrong", "wrong_reduction_per_attempt", (right, n-right-wrong, wrong)),
                ("missed_opportunities", "misses avoided", (yes, opportunities-yes-no, no))]:
            waves = rival == "pair_compact"
            if waves and field == "missed_opportunities":
                continue
            c, s = int(a[field]), int(b[field])
            source = path + " + summary.csv"
            frames = field == "frames"
            if field == "missed_opportunities":
                # Only a report at the common crossing can retain an opportunity.
                if s-c != yes-no:
                    raise ValueError(key)
                delta, unit = s-c, "opportunities"
            else:
                delta, unit = 100*float(r[metric]), "%" if frames else "pp"
                if scope in ("eight", "seven_no_startup"):
                    interval = one(read(boot), scope=scope, trial="compact", comparator=rival, metric=metric)
                    delta = effect(interval, "value low high", 100)
                    source = boot + " + comparisons.csv + summary.csv"
                if not math.isclose(float(r[metric]), (c-s if field == "issued" else s-c) /
                                    (s if frames else n), abs_tol=1e-12):
                    raise ValueError(f"{key}: {metric} vs summary")
            total = opportunities if field == "missed_opportunities" else n
            if waves:
                if yes or no or int(r["frames_saved"]) or r["both_issued"] != r["same_look_common"]:
                    raise ValueError("Unmatched wave stops")
                role = scope_role(scope) if field == "wrong" else SECOND
            yield result("H2" if waves else "H1", role if waves or frames else SECOND, scope, rival, metric, unit,
                         source, f"{key},{metric}", delta, paired, total, (c, s), s-c if frames else "",
                         n_unit="opportunities" if field == "missed_opportunities" else "attempts",
                         equal=waves and frames)


    path = H + "/summary.csv"
    for code, method, rival in [("H7", "quadratic", "projection"), ("H8", "projection", "wait")]:
        for a in read(path):
            if a["arm"] != method:
                continue
            scope = a["scope"]
            b = one(read(path), scope=scope, arm=rival)
            c, s = int(a["frames"]), int(b["frames"])
            key = f"{scope},{method} vs {rival}"
            yield result(code, scope_role(scope), scope, rival, "frame_saving", "%", path,
                         key, 100*(s-c)/s, n=a["attempts"], arms=(c,s), frames_saved=s-c)
            c, s = int(a["missed_opportunities"]), int(b["missed_opportunities"])
            yield result(code, SECOND, scope, rival, "misses avoided", "opportunities", path, key,
                         s-c, n=a["opportunities"], arms=(c,s), n_unit="opportunities")


def other_forecasts():
    """Same scheduled arms in later experiments. Do not use the later nominees' intervals."""
    banks = [
        ("protection", "recovery test", "scope"),
        ("boost", "intermediate test", "group"),
        ("union", "combined test", "group"),
        ("stationary", "stationary settings", "setting"),
    ]
    for bank, name, field in banks:
        stationary = bank == "stationary"
        base = "adaptive-electron-holography/study/evidence/recovery/aggregates" if stationary else MAPS+"/"+bank
        path = base+"/summary.csv"
        # The eight-law total and nine-law total overlap. The latter includes step.
        panels = {"all_seven":""} if stationary else {
            "eight":"original mix", "step":"step", "late":"late rise", "smooth_step":"smooth rise"}
        for scope, setting in panels.items():
            panel = (name+" "+setting).strip()
            arms = {r["method" if stationary else "arm"]:r for r in read(path) if r[field]==scope}
            for code, method, rival in [("H1","compact","projection"), ("H1","compact","generous"),
                                        ("H7","quadratic","projection"), ("H8","projection","wait")]:
                x,y = arms[method],arms[rival]
                c,s = int(x["frames"]),int(y["frames"])
                n = int(x["attempts"])
                if n != int(y["attempts"]) or x["opportunities"] != y["opportunities"]:
                    raise ValueError(panel)
                delta, source, note = 100*(s-c)/s, path, ""
                key = f"{scope},{method} vs {rival}"
                pairs = ("","","")
                if bank == "protection" and code == "H1":
                    # Reverse 1 - projection/compact, a decreasing transformation.
                    query = dict(scope=scope,trial=rival,comparator=method)
                    b = one(read(base+"/bootstrap.csv"), **query, metric="frame_saving")
                    raw = effect(b,"value high low")
                    reversed_ratio = tuple(-100*x/(1-x) for x in raw)
                    if not math.isclose(reversed_ratio[0],delta):
                        raise ValueError(key)
                    delta = reversed_ratio
                    pair = one(read(base+"/comparisons.csv"), **query)
                    w,lost = values(pair,"paid_longer paid_shorter")
                    pairs = w,n-w-lost,lost
                    source = base+"/bootstrap.csv + comparisons.csv + summary.csv"
                    note = "Reversed ratio and interval by f(x) = -x/(1-x)."
                role = SECOND if rival=="generous" else OTHER
                kind = "repeat" if scope=="eight" and role==OTHER else ""
                yield result(code,role,panel,rival,"frame_saving","%",source,key,delta,pairs,n,(c,s),s-c,
                             kind=kind,note=note)
                field_missed = "lost" if stationary else "missed"
                c,s = int(x[field_missed]),int(y[field_missed])
                yield result(code,SECOND,panel,rival,"misses avoided","opportunities",path,key,s-c,
                             n=x["opportunities"], arms=(c,s),n_unit="opportunities")


def maps():
    for code, bank, method, rival in [("H3","phase","adaptive","linear"), ("H3","repeat","adaptive","linear"),
                                      ("H5","repeat","gate_adaptive","adaptive")]:
        path = f"{MAPS}/{bank}/summary.csv"
        for a in read(path):
            if a["arm"] != method or a["subset"] != "attempted":
                continue
            law = a["law"]
            b = one(read(path), arm=rival, subset="attempted", law=law)
            c, s, n = int(a["valid"]), int(b["valid"]), int(a["attempts"])
            role = MAIN if law in ("all", "main") else OTHER if law == "dipole" else PART
            kind = ""
            if code == "H3" and bank == "repeat":
                role = OTHER if law in ("main","dipole") else SECOND
                kind = "repeat" if law == "main" else ""
            source, pairs, delta = path, ("","",""), 100*(c-s)/n
            if bank == "phase" and role == MAIN:
                source = f"{MAPS}/phase/decision.json + summary.csv"
                row = record(source.split(" + ")[0])["absolute_valid_gain"]
                delta = effect(row, "observed low high", 100)
            if code == "H5":
                source = f"{MAPS}/repeat/paired.csv + summary.csv"
                row = one(read(f"{MAPS}/repeat/paired.csv"), law=law, comparison=rival)
                delta = effect(row, "absolute_gain gain_low gain_high", 100)
                w, lost = values(b, "primary_only comparator_only")
                pairs = (w, n-w-lost, lost)
            if isinstance(delta,tuple) and not math.isclose(delta[0], 100*(c-s)/n):
                raise ValueError(f"{code} map count mismatch")
            yield result(code, role, f"{bank} {law}", rival, "complete maps", "pp", source,
                         f"{law},attempted,{method} vs {rival}", delta, pairs, n, (c,s), kind=kind, n_unit="maps")
            if law == "static":
                w = one(read(path), arm="weighted", subset="attempted", law=law)
                v, u = [float(r["mean_normalized_error"]) for r in (a,w)]
                yield result(code, SECOND, bank+" static", "weighted", "normalized error saved", "%", path,
                             f"static,attempted,{method} vs weighted", 100*(u-v)/u, n=n, arms=(v,u), n_unit="maps")
                yield result(code, SECOND, bank+" static", "weighted", "complete maps", "pp", path,
                             f"static,attempted,{method} vs weighted", 100*(c-int(w["valid"]))/n,
                             n=n, arms=(c,int(w["valid"])), n_unit="maps")
    # Keep the familiar mixture intact and the extra starter fields separate.
    path = MAPS + "/display/mix_bounds.csv"
    for code, a, b, rival in [("H3","linear","adaptive","linear"), ("H5","adaptive","switched","adaptive")]:
        for group, panel, role, kind in [("static+fast+sharp", "display repeat", OTHER, "repeat"),
                                         ("starter", "display starter", OTHER, "change"),
                                         ("fast+sharp", "display changing", SECOND, "")]:
            r = one(read(path), group=group, arm=a, reference=b)
            yield result(code, role, panel, rival, "complete maps", "pp", path,
                         f"{group},{b} vs {a}", effect(r, "gain low high", -100), n=r["n"],
                         arms=values(r, "second first"), n_unit="maps", kind=kind, note="Simultaneous aggregate bounds.")


def motion():
    path = MOTION + "/summary.csv"
    paired = MOTION + "/paired.csv"
    for pop in ("native_changing", "shift_changing", "pulse", "wave_pulse",
                "low_order_static", "varied_static", "wave_static"):
        shift = pop.startswith(("wave", "shift"))
        scope = "shift" if shift else "native"
        changing = pop.endswith("changing")
        prefix = "aligned_" if shift else "raw_"
        network = prefix + "local"
        control = "aligned_multiscale4" if shift else "raw_elliptic5"
        if not changing:
            control = prefix + "pool"  # ties for the highest non-neural count on each stress
        for code, method, rival, extra in [
            ("H3", "prior_adaptive", "prior_linear", False), ("H3", "prior_adaptive", "raw_template5", True),
            ("H4", network, control, False), ("H4", network, prefix + "global", True),
            ("H5", "prior_switched", "prior_adaptive", False),
            ("H6", "raw_elliptic5", "raw_template5", False), ("H6", "raw_elliptic5", "raw_pool", True)]:
            a, b = [one(read(path), population=pop, method=m) for m in (method, rival)]
            c, s, n = int(a["valid"]), int(b["valid"]), int(a["n"])
            key, source = f"{pop},{method} vs {rival}", path
            delta = 100*(c-s)/n
            role = SECOND if extra else MAIN if code in ("H4","H6") and pop == "native_changing" else OTHER
            pairs = ("","","")
            if code == "H4":
                w,lost = values(b, "aligned_only control_vs_aligned" if shift else "raw_only control_vs_raw")
                if w-lost != c-s:
                    raise ValueError(key)
                pairs = w,n-w-lost,lost
            if code == "H4" and not extra:
                best = max(int(r["valid"]) for r in read(path) if r["population"] == pop
                           and not r["method"].endswith(("_local","_global")))
                if s != best:
                    raise ValueError(key)
            if code == "H4" and changing:
                test = "matched_global" if extra else "all_non_neural"
                r = one(read(paired), scope=scope, candidate=method, comparison=test)
                if r["valid_method"] != rival or int(r["extra_valid"]) != c-s:
                    raise ValueError(key)
                key += ","+test
                source = paired + " + summary.csv"
                delta = effect(r,"valid_gain valid_lower valid_upper",100)
                if not extra:
                    fixed = one(read(paired), scope=scope, candidate=method, comparison=rival)
                    yield result(code, SECOND, pop, rival, "complete maps, fixed rival", "pp", paired,
                                 f"{scope},{method},{rival}", effect(fixed,"valid_gain valid_lower valid_upper",100),
                                 pairs, n, (c,s), n_unit="maps")
                yield result(code, SECOND, pop, rival, "relative error saved", "%", source, key,
                             effect(r, "relative_error_reduction error_lower error_upper", 100), n=n, n_unit="maps")
            yield result(code, role, pop, rival, "complete maps", "pp", source, key, delta, pairs, n=n,
                         arms=(c,s), n_unit="maps", equal=c == s and pairs[1]=="",
                         note="Camera-specific best non-neural method." if code=="H4" and not extra else "")


def grid_role(percent, pooled):
    if float(percent) == 20:
        return MAIN if pooled else PART
    return OTHER if pooled else SECOND


def stem():
    path = S + "/cnn/effects.csv"
    for code, method in [("S1", "local_marked"), ("S2", "marked")]:
        for r in read(path):
            if (r["subset"], r["rule"], r["reference"]) != ("screened", "primary", method):
                continue
            k, noise = r["n"], r["noisy"]
            view = {"-1": "pooled", "0": "clean", "1": "noisy"}[noise]
            panel = f"{int(k)*2.5:g}% {view}"
            key = f"screened,{k},{noise},primary,{method}"
            role = grid_role(int(k)*2.5, view == "pooled")
            stress = {"-1": "pooled", "0": "clean", "1": "read_noise"}[noise]
            n = one(read(S + "/cnn/emseek.csv"), percent=str(int(k)*2.5), stress=stress, model="direct")["groups"]
            yield result(code, role, panel, "direct", "F1", "pp", path, key,
                         effect(r, "F1 F1_low F1_high", -100), n=n)
            # Error already has the desired sign: direct minus filling.
            yield result(code, SECOND, panel, "direct", "position error saved", "px", path,
                         key, effect(r, "error error_low error_high"), n=n)
            if view == "pooled":
                timing = S + "/cnn/timing.csv"
                c, s = [float(one(read(timing), n=k, arm=m)["wall_ms"]) for m in (method, "direct")]
                yield result(code, SECOND, panel, "direct", "median time saved", "ms",
                             timing, f"n={k},{method} vs direct", s-c, arms=(c, s))

    path = "sparse-stem-defect-detection/paper/comparison.csv"
    for code, method in (("S1","local_marked"), ("S2","marked")):
        for field,sign in [("hits",1), ("false",-1)]:
            c,s = [int(one(read(path),method=m)[field]) for m in (method,"direct")]
            yield result(code, SECOND, "20% pooled", "direct", field, "calls", path,
                         f"{method} vs direct,{field}", sign*(c-s), arms=(c,s))
    # Independent confirmation of the continuous physical reader, using all bands.
    path = S + "/confirmation/contrasts.csv"
    for r in read(path):
        if (r["rule"],r["condition"],r["metric"]) != ("continuous","pooled","f1"):
            continue
        frac = r["fraction"]
        arms = [one(read(S + "/confirmation/summary.csv"), fraction=frac, arm=m, band="all",
                    condition="pooled", rule="continuous") for m in ("completed","direct")]
        c,s = [100*float(x["f1"]) for x in arms]
        effect_pp = effect(r, "gap low high", -100)
        if not math.isclose(effect_pp[0], c-s):
            raise ValueError("Confirmation gap at "+frac)
        yield result("S3", OTHER, f"confirmation {frac}%", "direct", "F1", "pp", path+" + summary.csv",
                     f"{frac},continuous,all,pooled,f1", effect_pp, n=arms[0]["parents"], arms=(c,s))
    path = S + "/emseek/paired.csv"
    for r in read(path):
        if r["metric"] not in ("f1", "total_ms") or r["rule"] not in ("continuous", "top40", "top150"):
            continue
        k, view, rule = r["fraction"], r["stress"], r["rule"]
        key = f"{k},{rule},{view},{r['metric']}"
        panel = f"{k}% {view}" + ("" if rule == "continuous" else " "+rule)
        base = one(read(S + "/emseek/summary.csv"), fraction=k, stress=view, rule=rule, arm="direct")
        f1 = r["metric"] == "f1"
        role = grid_role(k, view=="pooled") if f1 and rule=="continuous" else SECOND
        mult = 100 if f1 else 1
        yield result("S3", role, panel, "direct", "F1" if f1 else "time saved", "pp" if f1 else "ms",
                     path + " + summary.csv", key, effect(r,"delta low high",-100 if f1 else 1),
                     n=base["parents"], arms=tuple(mult*float(r[m]) for m in ("completed","direct")))
    example = "sparse-stem-defect-detection/study/example/expected.json"
    a, b = [record(example)["outputs"][m]["count"] for m in ("completed","direct")]
    yield result("S3", SECOND, "drawing", "direct", "calls avoided", "calls", example,
                 "outputs,completed vs direct,count", b-a, n=1, arms=(a,b))

    # Original cutoffs only. Never treat a withheld decision as agreement.
    path = S + "/transfer/paired.csv"
    for r in read(path):
        if r["metric"] != "f1":
            continue
        family = r["kind"]
        code = {"cnn":"S1","physical":"S3"}[family]
        panel = f"transfer {float(r['percent']):g}% {r['condition']} {r['rule']}"
        role = OTHER if r["rule"] == "original" and r["condition"] == "pooled" else SECOND
        key = f"{r['percent']},{family},{r['rule']},{r['condition']}"
        summary = S + "/transfer/summary.csv"
        a, b = [one(read(summary), percent=r["percent"], rule=r["rule"], condition=r["condition"],
                    method=m) for m in (family+"_completed", family+"_direct")]
        n = int(a["views"])
        withheld = a["withheld"] == b["withheld"] == str(n)
        yield result(code, role, panel, "direct", "F1", "pp", path + " + summary.csv",
                     key + ",f1", effect(r, "delta low high", -100), n=n, withheld=withheld, n_unit="views")
        if r["rule"] not in ("original","top150"):
            continue
        for field, measure, unit in [("mean_error", "position error saved", "px"),
                                      ("median_ms", "median time saved", "ms"),
                                      ("incidents","intact alerts avoided","fields"),
                                      ("false_calls","false calls avoided","calls"),
                                      ("precision","precision","fraction"), ("recall","recall","fraction")]:
            c, s = [float(x[field]) if "." in x[field] else int(x[field]) for x in (a,b)]
            alerts = field == "incidents"
            yield result(code, SECOND, panel, "direct", measure, unit, summary,
                         f"{key},completed vs direct,{field}", c-s if field in ("precision","recall") else s-c,
                         n=a["blank"] if alerts else n, arms=(c, s), n_unit="intact fields" if alerts else "views")


def sites():
    path = SITE + "/paired.csv"
    decision = record(SITE + "/decision.json")
    for r in read(path):
        if r["rival"] not in ("completed", "normalized"):
            continue
        fill = r["rival"] == "completed"
        code = "S4" if fill else "S5"
        law, cal = r["law"], r["calibration"]
        panel = law+" "+cal
        primary = panel == "B local"
        rival = "direct" if fill else "normalized"
        a, b = [one(read(SITE+"/summary.csv"), law=law, calibration=cal, arm=m)
                for m in (("completed","direct") if fill else ("direct","normalized"))]
        c, s, n = int(a["correct"]), int(b["correct"]), int(a["singletons"])
        pairs = values(r,"paired_wins paired_ties paired_losses")
        if fill:
            pairs = pairs[::-1]
        if c-s != pairs[0]-pairs[2]:
            raise ValueError(panel)
        delta, source, note = 100*(c-s)/n, path+" + summary.csv", ""
        if fill and primary:
            lo, hi = decision["paired_interval95"]
            if decision["rival"] != "completed" or decision["gain_count"] != s-c:
                raise ValueError(panel)
            delta = delta, -100*hi, -100*lo
            source += " + decision.json"
            note = "Reversed direct vs best of five, reselected per draw. Completion led the observed controls."
        key = f"{panel},direct vs {r['rival']}"
        # The inherited cutoff regrades the same shifted fields.
        role = MAIN if primary else OTHER if law == "A" else SECOND
        yield result(code, role, panel, rival, "correct sites", "pp", source,
                     key, delta, pairs, n, (c,s), note=note, n_unit="single-defect fields")
        c, s = int(a["intact_alarms"]), int(b["intact_alarms"])
        yield result(code, SECOND, panel, rival, "intact alerts avoided", "fields", SITE+"/summary.csv",
                     key, s-c, n=a["intact"], arms=(c,s), n_unit="intact fields")


def gaps():
    for mask in ("block10", "random", "regular0", "regular1"):
        by_frame = {}
        for r in read(R):
            if r["mask"] == mask:
                frame = by_frame.setdefault(r["file"], {})
                if r["method"] in frame:
                    raise ValueError("Duplicate score for " + r["file"])
                frame[r["method"]] = r
        for code, method, rival in [("R1","boost","pchip"), ("R1","boost","linear"), ("R2","pchip","linear")]:
            dates = sorted({file.split("/")[1][:10] for file in by_frame})
            for date in ["all", *dates]:
                frames = [f for file, f in by_frame.items() if date == "all" or date in file]
                panel = mask if date == "all" else f"{mask} {date}"
                for metric, unit, sign in [("PSNR", "dB", 1), ("spectrum_error", "log power", -1)]:
                    role = SECOND
                    if date == "all" and metric == "PSNR":
                        if code == "R1" and rival == "linear":
                            role = WEAK if mask == "block10" else SECOND
                        else:
                            role = MAIN if mask == "block10" else OTHER
                    if date != "all" and mask == "block10" and metric == "PSNR" and (code == "R2" or rival == "pchip"):
                        role = PART
                    diffs = [sign*(float(f[method][metric])-float(f[rival][metric])) for f in frames]
                    yield result(code, role, panel, rival, metric, unit, R,
                                 f"{mask},{method} vs {rival},file={date}*,{metric}", fmean(diffs), counts(diffs))


def wear():
    for code, method in [("P1", "new_logfreq"), ("P2", "new_joint")]:
        yield from classifier(code, method)


def classifier(code, method):
    lines, post = P + "/passive-lines.csv", P + "/post-release.csv"
    if one(read(post), pitch="1", threshold="alarm", reference="physical", target="gradual")["choice"] != "new_freq48_level":
        raise ValueError("Changed fine-pitch control")
    for pitch, domain in [("5", "pooled"), ("5", "stationary"), ("5", "change"),
                          ("1", "pooled"), ("1", "stationary"), ("1", "change")]:
        panel = f"{pitch} nm {domain}"
        for damage, rival in [("gradual", "new_freq12_level"), ("fracture", "new_freq12_level"),
                              ("fracture" if pitch == "5" else "gradual", "new_freq48_level")]:
            a, b = [one(read(lines), pitch_nm=pitch, domain=domain, method=m, damage=damage)
                    for m in (method, rival)]
            key = f"{pitch},{domain},{method} vs {rival},{damage}"
            role = SECOND
            if damage == "gradual" and rival == ("new_freq12_level" if pitch == "5" else "new_freq48_level"):
                if pitch == "5":
                    role = MAIN if domain == "pooled" else PART
                elif domain == "pooled":
                    role = OTHER
            source = lines
            c, s = float(a["mean_penalty_rows"]), float(b["mean_penalty_rows"])
            delta = s-c
            pairs = ("", "", "")
            if a["missed"] == b["missed"] == a["n"] and a["premature"] == b["premature"] == "0":
                pairs = 0, int(a["n"]), 0
            if code == "P1" and panel == "5 nm pooled" and (role == MAIN or rival == "new_freq48_level"):
                row = one(read(post), pitch=pitch, threshold="alarm", reference="physical",
                          target=damage, choice="new_logfreq", rival=rival)
                delta = effect(row, "saved low high")
                if not math.isclose(delta[0], s-c):
                    raise ValueError("Penalty disagreement for " + key)
                source = post + " + passive-lines.csv"
                key += ",alarm,physical"
            if pitch == "1" and role == OTHER:
                source += " + post-release.csv"
                key += ",ratio chosen at 1 nm"
            yield result(code, role, panel, rival, damage + " penalty saved", "rows",
                         source, key, delta, pairs, a["n"], (c, s))
            for field in ("valid", "valid_within_64", "clean_stops"):
                if field == "clean_stops" and damage == "fracture":
                    continue
                c, s = int(a[field]), int(b[field])
                clean = field == "clean_stops"
                n = int(a["clean_n" if clean else "n"])
                pairs = ("", "", "")
                if min(c, s) == 0:
                    pairs = (s, n-c-s, c) if clean else (c, n-c-s, s)
                yield result(code, SECOND, panel, rival, damage + " " + field, "scans",
                             lines, key.split(",alarm")[0], s-c if clean else c-s, pairs, n, (c, s))


def lithography():
    path = L + "/summary.csv"
    summary = read(path)
    contrasts = json.loads((STUDIES / L / "decision.json").read_text())["contrasts"]
    joint = one(summary, method="joint")
    for rival, role, group in [("hit_only", MAIN, "qualified-certificate"), ("old", WEAK, ""),
                               ("old_portfolio", SECOND, ""), ("cal_iou", SECOND, "qualified-any"),
                               ("uncalibrated", SECOND, "")]:
        other = one(summary, method=rival)
        if role == MAIN and any(joint[k] != other[k] for k in joint if k != "method"):
            raise ValueError("Different exclusion totals")
        c, s = [100*float(x["avoidance"]) for x in (joint, other)]
        source, key = path, "joint vs " + rival
        delta = c-s
        if group:
            ref = contrasts[group]
            if ref["best_waste"] != rival:
                raise ValueError(f"Changed comparator in {group}")
            delta = (100*ref["saving_diff"], *(100*x for x in ref["saving_interval"]))
            if not math.isclose(delta[0], c-s, abs_tol=1e-10):
                raise ValueError(f"{group}: saving vs summary")
            source = L + "/decision.json + summary.csv"
            key += f",contrasts.{group}.saving"
        yield result("L1", role, "all", rival, "gross waste saved", "pp",
                     source, key, delta, n=joint["attempts"], arms=(c, s), equal=role==MAIN,
                     note="Rival reselected in each draw." if group else "")
        c, s = [int(x["realized_retained"]) for x in (joint, other)]
        total = int(joint["realized_denominator"])
        if c != total:
            raise ValueError("Cannot infer paired counts if joint drops successes")
        yield result("L1", SECOND, "all", rival, "successes retained", "writes", path,
                     "joint vs " + rival + ",realized_retained", c-s, (total-s, s, 0), total, (c, s), n_unit="successful writes")
        if rival == "cal_iou":
            for field in ("counterexamples", "unresolved", "setup_minus_saved"):
                c,s = [int(float(x[field])) for x in (joint,other)]
                yield result("L1", SECOND, "all", rival, field, "charge" if field=="setup_minus_saved" else "requests",
                             path, "joint vs cal_iou,"+field, s-c, n=joint["attempts"], arms=(c,s))
    path = L + "/groups.csv"
    for row in read(path):
        panel = row["group"]
        if panel == "all" or row["method"] != "joint":
            continue
        rival, base = [one(read(path), group=panel, method=m) for m in ("hit_only", "always")]
        c, s = [100*(1-float(x["waste"])/float(base["waste"])) for x in (row, rival)]
        if any(row[k] != rival[k] for k in row if k != "method"):
            raise ValueError(f"Exclusion totals differ in {panel}")
        yield result("L1", PART, panel, "hit_only", "gross waste saved", "pp", path,
                     f"{panel},joint vs hit_only,baseline=always", c-s, n=row["n"], arms=(c, s), equal=True)


def collect():
    sources = (thermal, geometry, holography, other_forecasts, maps, motion, stem, sites, gaps, wear, lithography)
    rows = [r for source in sources for r in source()]
    roles = (MAIN, OTHER, PART, WEAK, SECOND)
    for code in METHODS:
        main = one(rows, contrast=code, role=MAIN)
        panels = [r for r in rows if r["contrast"] == code and r["role"] == OTHER]
        if len({r["panel"] for r in panels}) != len(panels):
            raise ValueError(f"{code}: duplicate other panel")
        if any((r["measure"],r["unit"]) != (main["measure"],main["unit"]) for r in panels):
            raise ValueError(f"{code}: different measure in other panels")
    return sorted(rows, key=lambda r: (list(METHODS).index(r["contrast"]), roles.index(r["role"])))


