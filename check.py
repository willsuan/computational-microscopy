#!/usr/bin/env python3
"""Check study manifests, archived tables and printed numbers offline."""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import signal
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parent
TIMEOUT = 600
RELEASES = {
    "afm-thermal-drift": "-IB verify.py",
    "electron-microscope-calibration": "-IBS verify_results.py",
    "adaptive-electron-holography": "-IBS check_acquisition.py",
    "sparse-stem-defect-detection": "-IBS check_results.py",
}
PARKED = {"cascades", "atomfab", "sem-autofocus"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def one(records, **filters):
    found = [r for r in records if all(r[k] == v for k, v in filters.items())]
    require(len(found) == 1, f"expected one row for {filters}, found {len(found)}")
    return found[0]


def verify_sources():
    files = {p.relative_to(ROOT).as_posix() for name in PACKS
             for p in (ROOT / "studies" / name / "data").iterdir()}
    manifest = rows(ROOT / "SOURCES.csv")
    listed = {r["file"] for r in manifest}
    require(files and files == listed and len(listed) == len(manifest),
            f"missing, extra or duplicate entries in SOURCES.csv: {files ^ listed}")
    for row in manifest:
        name = row["file"]
        path = ROOT / name
        original = Path(row["original_path"])
        require(not original.is_absolute() and original.name == path.name
                and path.resolve() == path, f"{name}: unexpected source path")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        require(digest == row["sha256"], f"{name}: SHA-256 mismatch")
    return files


def tip_wear(data):
    lines = [r for r in rows(data / "passive-lines.csv") if r["pitch_nm"] == "5"]
    contrasts = rows(data / "post-release.csv")
    result = {"pitch": int(lines[0]["pitch_nm"])}
    for prefix, method in (("model", "new_logfreq"), ("ratio", "new_freq12_level"),
                           ("fracture_control", "new_freq48_level")):
        by_texture = {}
        for damage in ("gradual", "fracture"):
            pair = [one(lines, method=method, damage=damage, domain=d)
                    for d in ("stationary", "change")]
            pooled = one(lines, method=method, damage=damage, domain="pooled")
            counts = {}
            for key in ("n", "valid", "clean_n", "clean_stops", "valid_within_64"):
                counts[key] = sum(int(r[key]) for r in pair)
                require(counts[key] == int(pooled[key]), f"{method} {damage} {key}")
            by_texture[damage] = pair, counts
        gradual, g = by_texture["gradual"]
        _, f = by_texture["fracture"]
        if prefix == "fracture_control":
            result[prefix] = f["valid"]
            continue
        require(gradual[0]["n"] == gradual[1]["n"], "unequal texture counts")
        result.update(gradual=g["n"], fractures=f["n"], clean=g["clean_n"],
                      per_texture=int(gradual[0]["n"]))
        result.update({
            prefix + "_gradual": g["valid"],
            prefix + "_stationary": int(gradual[0]["valid"]),
            prefix + "_change": int(gradual[1]["valid"]),
            prefix + "_fracture": f["valid"],
            prefix + "_false": g["clean_stops"],
            prefix + "_prompt": g["valid_within_64"],
        })
    for case, rival in (("gradual", "new_freq12_level"), ("fracture", "new_freq48_level")):
        pair = one(contrasts, pitch="5", threshold="alarm", target=case,
                   reference="physical", choice="new_logfreq", rival=rival)
        control, model = [one(lines, domain="pooled", method=m, damage=case)
                          for m in (rival, "new_logfreq")]
        saving = float(control["mean_penalty_rows"]) - float(model["mean_penalty_rows"])
        key = case + "_saving"
        require(abs(saving - float(pair["saved"])) < 1e-8, key + " disagrees across tables")
        result[key] = round(saving, 1)
        for side in ("low", "high"):
            result[key + "_" + side] = round(float(pair[side]), 1)
    return result


def row_gaps(data):
    methods = {"boost": {}, "pchip": {}}
    for row in rows(data / "scores.csv"):
        if row["mask"] == "block10" and row["method"] in methods:
            frames = methods[row["method"]]
            require(row["file"] not in frames, "duplicate score for " + row["file"])
            frames[row["file"]] = row
    boost, pchip = methods["boost"], methods["pchip"]
    require(boost and boost.keys() == pchip.keys(), "unpaired block10 frames")
    days = {r["day"] for r in boost.values()}
    require(all(boost[k]["day"] == pchip[k]["day"] for k in boost), "day mismatch")
    gains = {k: float(boost[k]["PSNR"]) - float(pchip[k]["PSNR"]) for k in boost}
    omitted = [fmean(v for k, v in gains.items() if boost[k]["day"] != day) for day in days]
    result = dict(frames=len(boost), dates=len(days), wins=sum(v > 0 for v in gains.values()),
                  worse=sum(float(boost[k]["spectrum_error"]) > float(pchip[k]["spectrum_error"])
                            for k in boost),
                  gain_low=round(min(omitted), 3), gain_high=round(max(omitted), 3))
    for method, frames in methods.items():
        for column, digits in (("PSNR", 3), ("spectrum_error", 4)):
            result[method + "_" + column] = round(fmean(float(r[column]) for r in frames.values()), digits)
    return result


def binomial_limit(count, total, *, upper, tail=0.05):
    """Invert the exact binomial tail for a one-sided limit, 95% by default."""
    # Lower limit solves P(X < count) = 1 - tail, upper solves P(X <= count) = tail.
    last, target = (count, tail) if upper else (count - 1, 1 - tail)
    log_choose = [math.log(math.comb(total, i)) for i in range(last + 1)]
    left, right = 0.0, 1.0
    for _ in range(50):
        p = (left + right) / 2
        log_p, log_q = math.log(p), math.log1p(-p)
        cdf = math.fsum(math.exp(c + i * log_p + (total - i) * log_q)
                        for i, c in enumerate(log_choose))
        if cdf > target:
            left = p
        else:
            right = p
    return round(100 * (left + right) / 2, 2)


def twinlitho(data):
    summary = rows(data / "summary.csv")
    groups = rows(data / "groups.csv")
    decision = read_json(data / "decision.json")
    joint = one(summary, method="joint")
    always = one(summary, method="always")
    families = ("staggered", "slots", "ellipses", "chevrons")
    result = {"passes": int(always["realized_retained"])}
    for arm in ("always", "joint", "hit_only", "cal_iou"):
        group = [one(groups, method=arm, group=f) for f in families]
        totals = {k: sum(int(r[k]) for r in group)
                  for k in ("n", "declines", "confirmed", "hidden_reference_pass")}
        waste = sum(float(r["waste"]) for r in group)
        row = one(summary, method=arm)
        require(abs(waste - float(row["wasted_charge"])) < 1e-6, arm + " waste")
        if arm == "always":
            base_waste = waste
            result["requests"] = totals["n"]
            continue
        require(totals["n"] == result["requests"] == int(row["attempts"]), arm + " requests")
        possible = totals["hidden_reference_pass"]
        unresolved = totals["declines"] - totals["confirmed"] - possible
        require((totals["declines"], totals["confirmed"], unresolved, possible) ==
                tuple(int(row[k]) for k in ("declines", "certified_all_states", "unresolved",
                                            "counterexamples")), arm + " deferral totals")
        result.update({
            arm + "_deferred": totals["declines"],
            arm + "_excluded": totals["confirmed"],
            arm + "_unresolved": unresolved,
            arm + "_possible": possible,
            arm + "_kept": int(row["realized_retained"]),
            arm + "_saving": round(100 * (1 - waste / base_waste), 2),
        })
    rival = max((r for r in summary if r["method"] != "joint" and r["qualified"] == "True"),
                key=lambda r: float(r["avoidance"]))
    contrast = decision["contrasts"]["qualified-any"]
    require(contrast["best_waste"] == rival["method"], "best eligible waste control")
    lo, hi = contrast["saving_interval"]
    result.update(
        lost=result["passes"] - result["cal_iou_kept"],
        share=round(100 * int(joint["certified_all_states"]) / int(joint["attempts"]), 2),
        share_lower=binomial_limit(int(joint["certified_all_states"]), int(joint["attempts"]), upper=False),
        unverified_upper=binomial_limit(int(joint["missing_joint_certificate"]),
                                       int(joint["declines"]), upper=True),
        difference=round(100 * (float(joint["avoidance"]) - float(rival["avoidance"])), 2),
        difference_low=round(100 * lo, 2), difference_high=round(100 * hi, 2),
        extra=int(joint["setup_charge"]) + float(joint["total_charge"]) - float(always["total_charge"]),
    )
    return result


def tip_wear_notes(data):
    lines = rows(data / "passive-lines.csv")

    def limit(method, pitch):
        # Exact one-sided limit, adjusted for two populations and every planned rule.
        # The study plan fixed 98 and 159 rules. The table omits a few of its controls.
        rules = {"1": 98, "5": 159}[pitch]
        fields = [one(lines, method=method, pitch_nm=pitch, damage="gradual", domain=d)
                  for d in ("stationary", "change")]
        return max(binomial_limit(int(r["clean_stops"]), int(r["clean_n"]), upper=True,
                                  tail=0.05 / (2 * rules)) for r in fields)

    def caught(method):
        row = one(lines, method=method, pitch_nm="1", damage="gradual", domain="pooled")
        return f"{row['valid']}/{row['n']}"

    require(limit("new_logfreq", "1") > 5 >= limit("new_freq48_level", "1"), "1 nm clean-scan criterion")
    return [f"Its limits were {limit('new_joint', '5')}% at 5 nm and {limit('new_joint', '1')}% at 1 nm",
            f"failed that criterion and caught {caught('new_logfreq')} gradual events",
            f"passed and caught {caught('new_freq48_level')}."]


def twinlitho_notes(data):
    summary = rows(data / "summary.csv")
    raw, joint = one(summary, method="uncalibrated"), one(summary, method="joint")
    return [f"deferred {raw['declines']} requests, ruled out {raw['certified_all_states']} and saved "
            f"{100 * float(raw['avoidance']):.2f}% of gross waste with all {raw['realized_retained']} "
            f"successes kept, but left {raw['unresolved']} deferrals unresolved instead of {joint['unresolved']}."]


NOTES = {"tip-wear": tip_wear_notes, "twinlitho": twinlitho_notes}
PACKS = {"tip-wear": tip_wear, "row-gaps": row_gaps, "twinlitho": twinlitho}


def check_numbers(label, text, order, values):
    # Match the visible numbers in order, including repetitions, commas and signed endpoints.
    text = text.replace("95% interval", "").replace("−", "-")
    tokens = re.findall(r"(?<![\w.])[+-]?\d+(?:,\d{3})*(?:\.\d+)?", text)
    require(len(tokens) == len(order), f"{label}: expected {len(order)} numbers, found {tokens}")
    for key, token in zip(order, tokens):
        expected = values[key]
        require(float(token.replace(",", "")) == expected,
                f"{label}: {key} printed {token}, expected {expected}")


def check_study(study, overview, files, python):
    name = study["id"]
    metrics = study["headlines"]
    values = {m["name"]: m["value"] for m in metrics}
    require(values and len(values) == len(metrics), "missing or duplicate headlines")
    for metric in metrics:
        require(all(metric[k] for k in ("unit", "source", "calculation"))
                and type(metric["value"]) in (float, int), f"invalid metric {metric['name']}")
    if name in PARKED:
        require(study["check_command"] is None, "unexpected parked check")
        print(f"SKIPPED {name}: parked, no local evidence pack")
        return
    used = set(study["overview_order"])
    if name in PACKS:
        require(study["check_command"] == "python3 check.py", "unexpected pack command")
        folder = ROOT / "studies" / name
        for metric in metrics:
            require(metric["source"] in files and Path(metric["source"]).parts[1] == name,
                    f"unlisted source for {metric['name']}")
        actual = PACKS[name](folder / "data")
        require(values.keys() == actual.keys(), f"headline mismatch: {values.keys() ^ actual.keys()}")
        for key, value in actual.items():
            require(values[key] == value, f"studies.json: {key} says {values[key]}, computed {value}")
        link = f"studies/{name}/README.md"
        # Read the result cells in table order. The left column labels the outcome.
        text = (ROOT / link).read_text(encoding="utf-8")
        for note in NOTES.get(name, lambda data: [])(folder / "data"):
            require(note in text, f"{link}: expected the sentence: {note}")
        lines = text.splitlines()
        cells = " ".join(" ".join(line.split("|")[2:-1]) for line in lines if line.startswith("|"))
        check_numbers(link, cells, study["results_order"], values)
        require(set(study["results_order"]) == actual.keys(), f"{link}: incomplete results")
        used.update(study["results_order"])
    else:
        require(study["path"] == f"studies/{name}", f"unexpected path for {name}")
        require(study["check_command"] == "python3 " + RELEASES[name], "unexpected release command")
        link = f"{study['path']}/ANALYSIS.md"
        if "followup_order" in study:
            followup = [line for line in overview if line.startswith("**What to check next.")]
            check_numbers("RESULTS.md follow-up", " ".join(followup), study["followup_order"], values)
            used.update(study["followup_order"])
    matches = [line for line in overview if line.startswith("|") and f"]({link})" in line]
    require(len(matches) == 1, f"RESULTS.md: expected one row linking to {link}")
    check_numbers("RESULTS.md", matches[0].rsplit("|", 2)[0], study["overview_order"], values)
    require(used == values.keys(), f"unaccounted metrics: {used ^ values.keys()}")
    if name in PACKS:
        print(f"PASS {name}: tables, registry, results page and README", flush=True)
    else:
        check_release(name, ROOT / study["path"], python)


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


def check_release(name, folder, python):
    before = snapshot(folder)
    lines = (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    listed = set()
    for line in lines:
        digest, path = line.split("  ", 1)
        require(path in before, f"SHA256SUMS: missing file {path}")
        require(path not in listed, f"SHA256SUMS: duplicate file {path}")
        require(before[path] == digest, f"{path}: SHA-256 mismatch")
        listed.add(path)
    require(listed, "empty SHA256SUMS")
    print(f"PASS {name}: {len(listed)} SHA-256 hashes, registry and README", flush=True)
    if python is not None:
        try:
            run_checker(name, folder, python)
        finally:
            require(snapshot(folder) == before, f"{name} checker changed study files")
        print(f"PASS {name}: {RELEASES[name]}, study files unchanged", flush=True)


def run_checker(name, folder, python):
    # Keep interpreter caches, example exports and thermal replay scratch space local.
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".check-") as scratch:
        env = dict(os.environ, TMPDIR=scratch, TEMP=scratch, TMP=scratch,
                   MPLCONFIGDIR=scratch, XDG_CACHE_HOME=scratch, PYTHONDONTWRITEBYTECODE="1")
        command = [python, *RELEASES[name].split()]
        with subprocess.Popen(command, cwd=folder, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, errors="replace",
                              start_new_session=True) as proc:
            try:
                output, _ = proc.communicate(timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                if os.name == "posix":
                    os.killpg(proc.pid, signal.SIGKILL)
                else:
                    proc.kill()
                raise ValueError(f"timeout after {TIMEOUT}s") from None
        require(proc.returncode == 0, f"{command} exited {proc.returncode}\n{output[-2000:]}")
    require("PASS" in output, "release checker produced no PASS record")
    for line in output.splitlines():
        if "SKIPPED" in line:
            print(f"{name}: {line}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="also run the four study checkers")
    parser.add_argument("--python", default=sys.executable, help="Python executable for release checks")
    args = parser.parse_args(argv)
    python = os.path.abspath(args.python) if os.path.dirname(args.python) else args.python

    try:
        records = read_json(ROOT / "studies.json")["studies"]
        studies = {s["id"]: s for s in records}
        expected = {**dict.fromkeys(RELEASES, "released"), **dict.fromkeys(PACKS, "evidence pack"),
                    **dict.fromkeys(PARKED, "parked")}
        require(len(records) == len(expected) and {k: v["status"] for k, v in studies.items()} == expected,
                "missing, duplicate or misclassified studies")
        overview = (ROOT / "RESULTS.md").read_text(encoding="utf-8").splitlines()
        files = verify_sources()
        print(f"PASS SOURCES.csv: {len(files)} SHA-256 hashes", flush=True)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        print(f"FAIL registry or manifest: {exc}")
        print("SKIPPED dependent study and release checks")
        return 1

    failed = False
    with ThreadPoolExecutor(max_workers=len(RELEASES)) as pool:
        jobs = {pool.submit(check_study, study, overview, files, python if args.full else None): name
                for name, study in studies.items()}
        for job in as_completed(jobs):
            try:
                job.result()
            except (OSError, ValueError, LookupError, TypeError, ArithmeticError,
                    csv.Error, subprocess.SubprocessError) as exc:
                print(f"FAIL {jobs[job]}: {exc}", flush=True)
                failed = True
    analysis = ROOT / "across-studies" / "analyze.py"
    try:
        subprocess.run([sys.executable, "-B", str(analysis), "--check"], cwd=ROOT,
                       check=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"FAIL cross-study analysis: {exc}", flush=True)
        failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
