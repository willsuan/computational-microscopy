#!/usr/bin/env python3
"""Rebuild the descriptive comparisons from saved tables, or check them offline."""
import argparse
import csv
import io
import re
import sys
from html import escape

if __package__:
    from .catalog import METHODS, REJECTED, STUDIES as GROUPS, MODEL, LEARN, MIX
    from .evidence import H, HERE, MAIN, OTHER, SITE, STUDIES, WEAK, collect, one, read
else:
    from catalog import METHODS, REJECTED, STUDIES as GROUPS, MODEL, LEARN, MIX
    from evidence import H, HERE, MAIN, OTHER, SITE, STUDIES, WEAK, collect, one, read


def summarize(rows, code):
    sub = [r for r in rows if r["contrast"] == code]
    main = one(sub, role=MAIN)
    weak = next((r for r in sub if r["role"] == WEAK), None)
    share = ""
    if weak and main["outcome"] == weak["outcome"] == "gain":
        if any(weak[k] != main[k] for k in ("measure", "unit", "panel")):
            raise ValueError(f"{code}: incompatible reference")
        field = "frames_saved" if code == "H1" else "difference"
        share = f"{100 * main[field] / weak[field]:.2f}%"
    return main, weak, share, [r for r in sub if r["role"] == OTHER]


def selection():
    def entry(key, doc, line, name, why, code=""):
        study = GROUPS[key][0] if key else ""
        path = STUDIES / study / doc
        quote = path.read_text(encoding="utf-8").splitlines()[line-1].strip()
        if not quote:
            raise ValueError(f"Empty report line for {name}")
        return dict(study=study or "parked", candidate=name, document=path.relative_to(HERE.parent).as_posix(),
                    line=line, included="yes" if code else "no", contrast=code, reason=why, excerpt=quote)

    for code, m in METHODS.items():
        yield entry(code[0], m.report, m.line, m.name+" vs "+m.rival, m.reason, code)
    for rejected in REJECTED:
        yield entry(*rejected)


PANELS = {
    "regular1": "1 mK", "regular3": "3 mK", "up1": "+1 mK", "down1": "−1 mK",
    "up3": "+3 mK", "down3": "−3 mK", "shift1": "irregular 1 mK", "shift3": "irregular 3 mK",
    "novel1": "irregular heating", "novel_high": "irregular +1 mK", "novel_low": "irregular −1 mK",
    "shift exact": "shifted, exact", "shift 1 mK": "shifted, 1 mK", "exact": "exact readings",
    "first32/natural": "32 unmasked", "support16/natural": "16 unmasked", "support16/masked": "16 masked",
    "assessment": "full optics", "nominal": "nominal optics", "disturbed": "disturbed vs prior center",
    "eight": "eight conditions", "step": "late brightening", "phase all": "initial mixture",
    "repeat main": "repeat mixture", "repeat dipole": "reversing pulse", "display repeat": "display mixture",
    "display starter": "display starter", "native_changing": "native motion", "shift_changing": "shifted motion",
    "pulse": "native pulse", "wave_pulse": "shifted pulse", "low_order_static": "simple static",
    "varied_static": "varied static", "wave_static": "shifted static", "B local": "new camera, local cutoff",
    "A local": "original camera", "block10": "ten-row gaps", "regular0": "regular mask A", "regular1-mask": "regular mask B",
    "random": "random gaps", "1 nm pooled": "1 nm, longer-lag ratio", "all": "all requests",
}
MEASURES = {"wait saved":"wait saved", "faults by5":"more faults found by 5 s", "frame_saving":"frames saved",
            "wrong_reduction_per_attempt":"wrong reports avoided per attempt", "F1":"detection F1",
            "correct sites":"correct inspections", "PSNR":"pixel score", "gradual penalty saved":"gradual wear penalty saved"}
REFERENCE = {"protected":"Strict physics", "before":"Earlier signed lag, cooling only", "four":"Earlier probe bound",
             "original":"Original solver", "mlp_32":"Same network on 32 examples", "quadratic":"Quadratic forecast",
             "linear":"Linear interpolation", "old":"Earlier screen"}
CATEGORIES = ("gain", "loss", "no clear difference", "same result", "better*", "worse*")


def panel_name(row):
    panel = row["panel"]
    if row["contrast"].startswith("R") and panel == "regular1":
        panel += "-mask"
    if row["contrast"] == "H4":
        return PANELS[panel] + " vs " + {"raw_elliptic5":"timing profiles", "aligned_multiscale4":"multiscale fit"}.get(row["rival"], "pooling")
    if panel.startswith("transfer"):
        return "new camera " + panel.split()[1]
    return PANELS.get(panel, panel.replace(" pooled",""))


def precision(row):
    return {"s":4 if row["contrast"]=="T2" else 3, "mm":4, "nm":4, "dB":3,
            "repeats/h":5, "rows":1, "px":3, "score":6}.get(row["unit"], 2)


def printed(row, places=None):
    places = precision(row) if places is None else places

    def fmt(x, sign=""):
        return format(x, f"{sign}.{places}f").replace("-", "−") if x else "0"

    unit = row["unit"]
    value = fmt(row["difference"], "+") + (unit if unit == "%" else " "+unit)
    if row["low"] == "":
        return value + r"\*"
    return value + f" [{fmt(row['low'])}, {fmt(row['high'])}]"


def tally(panels):
    states = [p["outcome"] for p in panels]
    plural = {"gain":"gains","loss":"losses","same result":"same results","no clear difference":"no clear differences"}
    return ", ".join(f"{n} {plural.get(state,state) if n>1 else state}"
                     for state in CATEGORIES if (n := states.count(state))) or "—"


def sure(ok, claim):
    """Stop when saved rows no longer support a claim written in words."""
    if not ok:
        raise ValueError(f"Saved rows no longer support: {claim}")


def held(main, panels):
    return (main["outcome"] == "gain" and any(p["outcome"] == "gain" for p in panels)
            and all(p["outcome"] in ("gain", "same result") for p in panels))


def details(rows, code, m, others):
    """Short trade-off and supporting evidence, always method first."""
    sub = [r for r in rows if r["contrast"] == code]

    def get(measure, panel=None, rival=None, **keys):
        return one(sub, measure=measure, panel=panel or m["panel"], rival=rival or m["rival"], **keys)

    def pair(*args):
        r = get(*args)
        return f"{r['c_value']:,} vs {r['rival_value']:,}"

    def show(*args):
        return printed(get(*args))

    if code == "H1":
        eight = [r for r in read(H + "/summary.csv") if r["scope"] not in ("step", "eight", "seven_no_startup")]
        sure(all(r["empirical_law_screen"] == "True" for r in eight if r["arm"] in ("compact", "quadratic", "wait")),
             "three rules met the missed-report limit in all eight main conditions")
    if code == "T5":
        sure(all(get("valid repeats", r["panel"])["difference"] > 0 for r in others)
             and get("wait saved", "regular3")["difference"] < 2, "throughput rose and the 3 mK saving stayed below 2 s")
    if code == "S1":
        p = "transfer 25% pooled original"
        sure(max(get("precision", p)["c_value"], get("precision", p)["rival_value"]) < .9
             and max(get("recall", p)["c_value"], get("recall", p)["rival_value"]) < .75, "both missed the detection goals")
    if code == "T1":
        panels = [m, *others]
        rates = [get("valid repeats", r["panel"]) for r in panels]
        lines = [f"{panel_name(r)} · {printed(v)} ({pair('early starts avoided',r['panel'])} early)"
                 for r,v in zip(panels,rates)]
        return ("More early starts at −1 mK. Other panels on valid repeats/h · "+tally(rates[1:]),
                "Missed the 2 s target. The strict bound never started early. Valid repeats/h and early starts<br>"+"<br>".join(lines))
    if code == "T2":
        return ("Slower without fallback",
                f"Earlier on {m['wins']}/{m['n']}. Missed the 2 s target. Valid repeats {printed(get('valid repeats'),6)}. "
                f"Wait saved using joint fit alone {show('standalone joint saving')}. "
                f"Heating bounds vs earlier signed lag {show('heating record saving','regular1','before')}. "
                "That advantage held in all panels but used more readings.")
    if code in ("T3","T5","T6","T9"):
        rate = "Valid repeats "+show("valid repeats")+"."
        if code == "T3":
            r = get("early starts avoided", "exact", "raw_decay_history")
            return ("No benefit with noisy readings", rate + " The full observer passed its 5 s target. Refinement alone saved less. Both arms used the same fallback." +
                    f" Calibrated decay waited {-get('wait saved','exact','raw_decay_history')['difference']:.2f} s less "
                    f"but started early {r['rival_value']} times and produced fewer valid repeats.")
        if code == "T5":
            return ("Missed 3 mK time target", rate + " Throughput rose in every other panel. The 3 mK saving fell below 2 s.")
        if code == "T6":
            return ("Fewer valid repeats", rate+f" Early starts {pair('early starts avoided')}, shifted {pair('early starts avoided','shift exact')}.")
        return ("—", rate+" Both used the earlier bound with noisy readings.")
    if code in ("T4","T8"):
        healthy = get("false alerts avoided","3 mK, 0% loss")
        return ("—", f"Alarms by 5 s {m['c_value']} vs {m['rival_value']} of {int(m['n'])*4:,} faults. "
                f"False alarms {healthy['c_value']} vs {healthy['rival_value']} on {healthy['n']} healthy holders.")
    if code == "T7":
        return ("—", f"Lower error on {m['wins']} approaches, higher on {m['losses']}. The interval reverses setup minus the best alternative, reselected in each draw.")
    if code == "G1":
        claims = get("false claims avoided")
        return ("Fewer positions covered", f"Matched test passed. Stricter preference failed. The first repeat shared one identifier with earlier design work. True positions covered {pair('positions covered')}. "
                f"False precision claims removed {claims['wins']}, added {claims['losses']}. "
                f"Score vs best of seven {show('total','assessment','best_7')}. The earlier 40-instrument panel failed reliability "
                f"with {get('correction_fallbacks','joint40/natural','zero events')['c_value']} fallbacks and "
                f"{get('over_five_mm_nonfallback','joint40/natural','zero events')['c_value']} errors above 5 mm. It lacked a displacement rival.")
    if code == "G2":
        return ("—", f"True positions covered {pair('positions covered')}. Score {show('total')}.")
    if code == "G3":
        ridge = get("axial error saved","disturbed","full_256")
        return ("More errors over 2 mm", f"Errors over 2 mm {pair('above2')}. Reports {pair('issued')} against a 50% target. "
                f"Disturbed vs same ridge {printed(ridge)}. Nominal vs prior {show('axial error saved','nominal','prior')}, "
                f"vs uncorrected fit {show('axial error saved','nominal','chief')}. "
                "The study chose the best of 18 arms on these instruments and repeated that choice in each draw. At 2,048 examples the network beat constant and displacement fits. "
                "Intervals vs the other equal-size fits included zero. Individual intervals lack multiplicity adjustment.")
    if code == "G4":
        radial = get("radial_um_mean")
        tail = get("height_mm_p95")
        return ("Larger axial errors despite lower detector error", f"Detector error {radial['c_value']:.1f} vs {radial['rival_value']:.1f} µm. "
                f"Axial 95th percentile {tail['c_value']:.3f} vs {tail['rival_value']:.3f} mm.")
    if code == "G5":
        return ("—", "The fit also changed the residual scale. No interval for the difference.")
    if code == "H1":
        arms = read(H + "/summary.csv")
        failures = [sum(r["empirical_law_screen"]=="False" and r["scope"]!="step" and r["arm"]==name
                        for r in arms) for name in ("projection","generous")]
        seven = "seven_no_startup"
        def missed(panel):
            r = get("misses avoided",panel)
            g = get("misses avoided",panel,"generous")
            return f"{r['c_value']} forecast, {r['rival_value']} projection, {g['rival_value']} generous"
        return ("More specimen counts. Late misses vs generous projection",
                f"Projection cost the fewest frames. Missed opportunities {pair('misses avoided')}. Generous projection comparison {show('frame_saving','eight','generous')}. "
                f"Without startup {-get('frame_saving',seven)['frames_saved']:,} extra frames, {show('frame_saving',seven)} vs projection, {show('frame_saving',seven,'generous')} vs generous. "
                f"Misses without startup · {missed(seven)}. "
                f"Late misses · {missed('step')}. "
                f"Extra frames vs generous {-get('frame_saving','step','generous')['frames_saved']:,}. "
                f"Against quadratic the forecast issued {-get('misses avoided','eight','quadratic')['difference']} fewer reports. "
                f"Projection and generous projection missed the 2% limit in {failures[0]} and {failures[1]} conditions. "
                "The forecast, the quadratic rule and waiting met it in all eight main conditions. Six conditions trained the trees and eight set cutoffs on separate histories. The 10% learning target used quadratic.")
    if code == "H2":
        return ("—", f"Wrong reports {m['c_value']} vs {m['rival_value']} at {get('issue_delta')['c_value']:,} shared stops. "
                f"Startup accounted for {get(m['measure'],'startup')['wins']} avoided errors. Without startup {show(m['measure'],'seven_no_startup')}.")
    if code == "H3":
        changing = [get("complete maps","repeat "+law) for law in ("fast","sharp")]
        c, s = [sum(x[k] for x in changing) for k in ("c_value","rival_value")]
        static = get("normalized error saved","phase static","weighted")
        transfer = get("complete maps","native_changing","raw_template5")
        return ("Higher stationary error vs weighting",
                f"Stationary error rose {-static['difference']:.2f}% vs weighting. Repeat changing maps {c} vs {s} with linear. Stationary maps "
                f"{pair('complete maps','repeat static','weighted')} with weighting. "
                f"Native motion {transfer['c_value']} vs {transfer['rival_value']} with free amplitudes. "
                f"Display, changing fields only {show('complete maps','display changing')}.")
    if code == "H4":
        return ("Fewer complete maps", f"Complete maps against the timing search {pair('complete maps')}. The interval reselects from 51 non-neural fits. "
                f"The shifted camera used aligned inputs. Against its fixed multiscale fit {show('complete maps, fixed rival','shift_changing','aligned_multiscale4')}. "
                f"Shifted mean error reduction {show('relative error saved','shift_changing','aligned_multiscale4')}. "
                f"Against shared weights {show('complete maps','native_changing','raw_global')} and "
                f"{show('complete maps','shift_changing','aligned_global')}. Both reverse on pulses.")
    if code == "H5":
        static = get("complete maps","repeat static")
        return ("Fewer changing maps", f"Recovered {static['c_value']-static['rival_value']} stationary maps but lost "
                f"{static['c_value']-static['rival_value']-m['c_value']+m['rival_value']} changing maps.")
    if code == "H6":
        return ("Missed reversing pulses", f"Native pulse against pooling {pair('complete maps','pulse','raw_pool')}. "
                "The search assumes a known library of possible time courses.")
    if code in ("H7","H8"):
        return ("More frames" if code=="H7" else "More missed reports",
                f"Missed reports {pair('misses avoided')}, late brightening {pair('misses avoided','step')}.")
    if code in ("S1","S2"):
        extra = ""
        if code == "S1":
            p = "transfer 25% pooled original"
            extra = (f" New camera at 25% · false calls {pair('false calls avoided',p)}, intact fields flagged {pair('intact alerts avoided',p)}. "
                     f"Both missed 90% precision and 75% recall. Returning all candidates flagged {pair('intact alerts avoided','transfer 25% pooled top150')} intact fields.")
        return ("Slower, more false calls" if code=="S1" else "Slower, but smaller position errors", f"F1 combines precision and recall. Time saved {show('median time saved')}. Position error saved on own matches "
                f"{show('position error saved')}. False calls {pair('false')}."+extra)
    if code == "S3":
        confirmation = get("F1","confirmation 20%")
        transfer = get("F1","transfer 20% pooled original")
        return ("Slower, fewer detections", f"Independent confirmation {printed(confirmation)}. Dense transfer {printed(transfer)}. Time saved {show('time saved')}. With 40 inspections per view {show('F1','20% pooled top40')}.")
    if code in ("S4","S5"):
        return ("More alerts on original camera" if code=="S4" else "More intact fields flagged",
                f"Correct {m['c_value']} vs {m['rival_value']}. Both met the 5% local alert limit. Intact alerts {pair('intact alerts avoided')}. "
                f"Same fields, inherited cutoff {show('correct sites','B source_only')}. " +
                ("Interval reverses direct vs best of five, reselected per draw." if code=="S4" else "Direct failed the original comparison with the best of five controls."))
    if code in ("R1","R2"):
        r = get("spectrum_error")
        s = get("PSNR","regular0")
        return ("Higher spectrum error" if code=="R1" else "Pixel score on regular mask A",
                f"Spectrum error rose on {r['losses']}/{r['n']}. " +
                (f"Linear was slightly stronger on regular mask A and on June 5 with ten-row gaps. Mask A gain vs linear {show('PSNR','regular0','linear')}. "
                 f"On regular mask B, {get('PSNR','regular1')['losses']} frames got worse."
                 if code=="R1" else f"Linear led by {-s['difference']:.3f} dB on mask A. Cubic interpolation assumes local monotonicity."))
    if code.startswith("P"):
        return ("Fewer prompt alerts and fractures" if code=="P1" else "Failed clean-scan limit",
                f"Ratios compare lags 1 and 2 pixels at 5 nm, 4 and 8 at 1 nm. Gradual alerts {pair('gradual valid')}, within 64 rows {pair('gradual valid_within_64')}. "
                f"Clean stops {pair('gradual clean_stops')} of {get('gradual clean_stops')['n']}. Both classifiers failed the 5% clean-scan limit at 1 nm. Fractures vs longer-lag ratio {pair('fracture valid','5 nm pooled','new_freq48_level')}, "
                f"penalty saved {show('fracture penalty saved','5 nm pooled','new_freq48_level')}.")
    if code == "L1":
        plan = get(m["measure"], "all","cal_iou")
        return (f"Lost {-plan['difference']:.2f} pp to current-plan forecast",
                f"Equal totals in every group. Pairs not saved. Intervals reselect the rival. "
                f"Vs current-plan forecast {printed(plan)}. Successes kept {pair('successes retained','all','cal_iou')}. "
                f"Feasible plans deferred {pair('counterexamples','all','cal_iou')}. Setup cost exceeded savings by {get('setup_minus_saved','all','cal_iou')['c_value']:,} charge units.")
    raise KeyError(code)


def links(code, ref):
    base = "../studies/" + GROUPS[code[0]][0]
    return " + ".join(f"[source {i}]({base}/{part.split(':')[0]}#L{part.split(':')[1].split('-')[0]})"
                      for i,part in enumerate(ref.split(" + "),1))


def tables(rows):
    brief = ["| Method | Simple rival | Main result | Other tests | Main cost or caveat |",
             "|---|---|---|---|---|"]
    evidence = ["| Method and main cases | Main difference vs simple rival | Other tests in figure order | Second measures and checks | Reference difference | Share | How it was built | Cannot lose | Met its own target | Chosen after results |",
                "|---|---|---|---|---|---|---|---|---|---|"]
    for code, method in METHODS.items():
        m, w, share, panels = summarize(rows, code)
        cost, checks = details(rows, code, m, panels)
        title = f"[{method.name}](../studies/{m['study']}/{method.report}#L{method.line})"
        outcome = "**" + m["outcome"].rstrip("*") + "**" + (r"\*" if m["outcome"].endswith("*") else "")
        measure = MEASURES.get(m["measure"], m["measure"])
        short = {"wait saved":"wait", "faults by5":"alerts", "frame_saving":"frames",
                 "axial error saved":"position", "wrong_reduction_per_attempt":"wrong reports",
                 "gradual penalty saved":"wear delay", "gross waste saved":"waste"}.get(m["measure"],measure)
        estimate = printed(m).split(" [")[0].removesuffix(r"\*")
        counts = tally(panels).replace("*", r"\*")
        if code == "G3":
            counts += " vs prior center"
        brief.append(f"| {title} | {method.rival} | {outcome} · {short} {estimate} | {counts} | {cost} |")
        main = f"{method.rival}<br>{measure} {printed(m)}"
        if code == "G3":
            main += " (network trained on 2,048 examples)"
        if code == "H4":
            main += " vs timing profiles"
        if code == "P1":
            main += " (chosen after results, clean-scan target only)"
        if code == "L1":
            main += " (totals only, exclusion screen qualified but spill increment failed)"
        other = "<br>".join(f"{r['kind'].capitalize()} · {panel_name(r)} {printed(r)}"
                            + (" (same totals, no pairs)" if "pairs not saved" in r["note"] else "")
                            for r in panels)
        ref = f"{REFERENCE[w['rival']]} {printed(w)}" if w else "—"
        construction = "yes " + links(code, method.guarantee) if method.guarantee else "no"
        evidence.append(f"| {title}<br>{panel_name(m)}, {int(m['n']):,} {m['n_unit']} | {main} | {other or '—'} | "
                        f"{checks} | {ref} | {share or '—'} | {method.built} | {construction} | {method.target} | {method.after} |")
    return {"summary":"\n".join(brief), "evidence":"\n".join(evidence)}


def figure(rows):
    height = 96 + 28*len(METHODS) + 26*len(GROUPS)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="700" height="{height}" viewBox="0 0 700 {height}" role="img" aria-labelledby="title desc">',
           '<title id="title">Main and other results by method</title>',
           '<desc id="desc">Markers follow the evidence table. Hollow symbols lack an interval. Parts of a main panel are excluded.</desc>',
           f'<rect width="700" height="{height}" fill="white"/>',
           '<g font-family="Arial, Helvetica, sans-serif" fill="#112e45">']

    def label(x, y, name, size=14, bold=False):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}">{escape(name)}</text>')

    def mark(x, y, state, hollow, title):
        shape = {"better*":"gain","worse*":"loss"}.get(state,state)
        color, path = {
            "gain":("#007365", '<path d="M0 -7 L7 6 H-7 Z"/>'),
            "loss":("#bb4817", '<path d="M0 7 L7 -6 H-7 Z"/>'),
            "no clear difference":("#6f7791", '<circle r="5.7"/>'),
            "same result":("#255995", '<rect x="-5.5" y="-5.5" width="11" height="11"/>'),
        }[shape]
        svg.append(f'<g transform="translate({x} {y})" stroke="{color}" stroke-linejoin="round" '
                   f'stroke-width="2" fill="{"white" if hollow else color}"><title>{escape(title)}</title>{path}</g>')

    label(12,25,"Where did the extra step help?",20,True)
    for x,state in zip((19,100,175,354),CATEGORIES[:4]):
        mark(x,49,state,False,state)
        label(x+15,54,state.capitalize(),13)
    mark(490,49,"gain",True,"No interval")
    label(506,54,"Hollow = no interval",13)
    label(12,81,"Method",14,True)
    label(253,81,"Main",14,True)
    label(322,81,"Other tests",14,True)
    y = 90
    for group, (_, name) in GROUPS.items():
        svg.append(f'<rect x="6" y="{y}" width="688" height="26" fill="#e4eff2"/>')
        label(13,y+18,name,14,True)
        y += 26
        for code, method in METHODS.items():
            if code[0] != group:
                continue
            m,_,_,others = summarize(rows,code)
            svg.append(f'<g id="method-{code}"><path d="M6 {y+27}H694 M301 {y}v27" stroke="#dce5e9"/>')
            label(14,y+19,method.name)
            for j,r in enumerate([m, *others]):
                x = 269 if not j else 332+(j-1)*25
                name = panel_name(r) if j else panel_name(m)+" vs "+method.rival
                value = printed(r).replace(r"\*", "*")
                title = f"{method.name}, {r['kind'] or 'main'}, {name} · {r['outcome']} {value}"
                mark(x,y+14,r["outcome"],r["low"]=="",title)
            svg.append("</g>")
            y += 28
    return "\n".join(svg+["</g></svg>",""])


def led(main, panels):
    """Ahead on the main measure and never behind elsewhere, with or without intervals."""
    return (main["outcome"] in ("gain", "better*") and bool(panels)
            and all(p["outcome"] in ("gain", "better*", "same result") for p in panels))


GEOMETRY = "electron-microscope-calibration/study/evidence/recovery/assessment/summary.csv"
STEM = "sparse-stem-defect-detection/study/science/data"


def facts(rows):
    """Short, order-independent claims in the free text."""
    main = {r["contrast"]: r for r in rows if r["role"] == MAIN}
    others = {k: summarize(rows, k)[3] for k in main}

    def get(code, panel, measure=None, rival=None):
        return one(rows, contrast=code, panel=panel, measure=measure or main[code]["measure"],
                   rival=rival or main[code]["rival"])

    def word(n):
        return "zero one two three four five six seven eight nine ten eleven twelve".split()[n]

    def count(code, *states):
        return word(sum(r["outcome"] in states for r in others[code]))

    lasting = {k for k, r in main.items() if held(r, others[k])}
    ahead = {k for k, r in main.items() if led(r, others[k])}
    safe = {k for k, r in main.items() if r["cannot_lose"] == "yes"}
    built = {kind: {k for k, r in main.items() if r["how_built"] == kind} for kind in (MODEL, LEARN, MIX)}

    def share(kind, drop=()):
        group = built[kind] - set(drop)
        return f"{len(ahead & group)} of {len(group)}"

    thin = ahead - lasting
    sure(all(p["low"] == "" for k in thin for p in others[k])
         and 2*sum(main[k]["low"] == "" for k in thin) > len(thin), "thin methods lack intervals")
    rest = [r["method"][0].lower() + r["method"][1:] for k, r in main.items() if k in thin - {"T3", "T9"}]
    whole = get("H1", "seven_no_startup", "frame_saving")["difference"] <= 0 and "whole"
    masked = get("G1", "support16/masked")["outcome"] == "no clear difference" and "uncertain"
    closer = (get("S2", "20% pooled", "position error saved")["difference"] > 0
              and get("S2", "20% pooled", "hits")["difference"] < 0 and "smaller")
    offsets = [r for r in others["T1"] if r["panel"].startswith(("up", "down"))]
    reversals = sum(get("T1",r["panel"],"valid repeats")["outcome"] == {"gain":"loss","loss":"gain"}[r["outcome"]]
                    for r in offsets)
    early = get("T1","up1","early starts avoided")
    records = [get("T2", r["panel"], "heating record saving", "before") for r in [main["T2"], *others["T2"]]]
    if any(r["difference"] <= 0 for r in records):
        raise ValueError("Heating record did not help in every test")
    sure(get("H1","eight","frame_saving","generous")["difference"] > 0, "larger power allowance used more frames on the main test")
    start = get("H2", "startup")
    slight = get("T4", "3 mK, 10% loss")
    down = get("T1","down1","early starts avoided")
    generous = get("H1","step","misses avoided","generous")
    ratio = get("P1","5 nm pooled","gradual valid")
    false = get("S5","B local","intact alerts avoided")
    intact = int(one(read(SITE + "/summary.csv"), law="B", calibration="local", arm="direct")["intact"])
    contact, wave, gaps, site = (main[k] for k in ("T4", "H2", "R1", "S5"))
    step = get("H1","step","misses avoided")
    fine = get("P1","1 nm pooled","gradual valid","new_freq48_level")
    alert = get("S1","transfer 25% pooled original","intact alerts avoided")
    precision = get("S1",alert["panel"],"precision")
    if f"{get('S1',alert['panel'],'precision')['rival_value']:.0%}" != f"{precision['c_value']:.0%}":
        raise ValueError("Transfer precision differs")
    plan = get("L1","all",rival="cal_iou")
    error, loss = contact["panel"].removesuffix(" loss").split(", ")
    peak = get("H1", "step", "misses avoided")
    learned = get("H7", "step", "misses avoided")
    sure(learned["c_value"] == 0 and peak["rival_value"] > 0, "the projection missed late reports and the quadratic forecast did not")
    late = {m: int(one(read("adaptive-electron-holography/study/science/data/matched/summary.csv"), scope="step", arm=m)["missed_opportunities"])
            for m in ("generous", "compact")}
    sure(late["generous"] == 0 and late["compact"] > 0, "the wider projection kept late reports and the boosted forecast did not")
    return [
        f"{word(len({r['study'] for r in main.values()})).capitalize()} studies compare {len(main)} more complicated methods",
        f"{word(sum(r['outcome']=='gain' for r in main.values())).capitalize()} methods showed a clear gain",
        f"Only {word(len(lasting))} of those gains held up",
        f"saved {main['T5']['difference']:.3f} s per restart and gained in all {count('T5','gain')} other tests",
        f"On {records[0]['n']} new histories, adding simple bounds that read the full heating record saved a further {records[0]['difference']:.3f} s",
        f"With {loss} contact loss and {error} of sensor uncertainty, it caught {contact['c_value']} of {contact['n']*4:,} simulated faults within {contact['measure'][-1]} s, against {contact['rival_value']}",
        f"With {slight['panel'].split(', ')[1].split()[0]} loss it caught only {slight['c_value']}, against {slight['rival_value']}",
        f"gained in {count('T4','gain')} other tests and tied in {count('T4','same result')}",
        f"{word(len(ahead-lasting)).capitalize()} more methods led",
        f"{word(sum(any(p['outcome']=='same result' and '1 mK'==p['panel'][-4:] for p in others[k]) for k in ahead-lasting)).capitalize()} of them, {main['T3']['method'].lower()} and the {main['T9']['method'].lower()}, only tied",
        f"cut wrong readings from {wave['rival_value']} to {wave['c_value']}",
        f"supplied {start['wins']} of the {wave['wins']} avoided errors",
        f"improved the pixel score on all {gaps['wins']} frames with {word(int(gaps['panel'][5:]))}-row gaps",
        f"raised spectrum error on {get('R1','block10','spectrum_error')['losses']} of them",
        f"chose correctly on {site['c_value']} of {site['n']:,} fields, against {site['rival_value']}",
        f"flagged {false['c_value']} of {intact:,} intact fields, against {false['rival_value']}",
        f"did slightly better, with {main['S4']['c_value']} correct",
        f"saved {main['T1']['difference']:.3f} s, then waited longer in {count('T1','loss')} of {word(len(others['T1']))} other tests",
        f"With a {panel_name(early)} sensor offset, the simple score started too early on {early['rival_value']} of {early['n']} holders and ridge on {word(early['c_value']) if early['c_value'] else 'none'}",
        f"With a {panel_name(down)} offset, ridge started too early on {down['c_value']} and the simple score on {down['rival_value']}",
        f"reversed the verdict under all {word(reversals)} sensor offsets",
        f"saved {main['T3']['difference']:.3f} s with exact readings",
        f"New conditions alone kept a saving of {get('T3','shift exact')['difference']:.3f} s",
        f"adding {panel_name(get('T3','shift 1 mK')).split(', ')[1]} of sensor error made both rules restart at the same time on all {get('T3','shift 1 mK')['ties']} histories",
        f"cut position error by {main['G1']['difference']*1000:.0f} µm",
        f"saved {main['H1']['difference']:.2f}% of frames",
        f"used {-get('H1','step')['difference']:.2f}% more frames than projection and missed {step['c_value']} of {step['n']:,} chances to report, against {step['rival_value']}",
        f"missed {'none' if not generous['rival_value'] else generous['rival_value']} and used {-get('H1','step','frame_saving','generous')['frames_saved']} fewer frames than the forecast",
        f"caught {ratio['c_value']} of {ratio['n']} cases of gradual wear at 5 nm per pixel, against {ratio['rival_value']} for a contrast ratio",
        f"At {fine['panel'].split(' pooled')[0]} per pixel it caught {fine['c_value']} and failed the false-alarm limit, while a different ratio with longer lags passed and caught {fine['rival_value']}",
        f"lost in all {count('S2','loss')} other tests",
        f"Filling flagged {alert['c_value']} of {alert['n']} intact fields and direct detection flagged {alert['rival_value']}",
        f"only about {precision['c_value']:.0%} of the calls from either method were correct",
        f"saved {-plan['difference']:.2f} percentage points more waste",
        f"{share(MODEL)} physics-based methods led throughout, against {share(LEARN)} learned methods",
        f"{word(len(ahead & safe)).capitalize()} of the {word(len(ahead & built[MODEL]))} could not lose",
        f"{share(MODEL, safe)} physics-based, {share(LEARN, safe)} learned and {share(MIX, safe)} mixed methods led",
        f"could not lose and saved {main['T2']['difference']:.4f} s",
        f"The others are the {', '.join(rest[:-1])} and {rest[-1]}",
        f"startup condition supplied the {whole} saving",
        f"The gain became {masked} when views were masked",
        f"average position error was {closer}, but it matched fewer defects",
        f"missed {get('H8','eight','misses avoided')['c_value']} reports",
    ]


def front(rows):
    """Claims and chart values for the project's front page, in reading order."""
    main = {r["contrast"]: r for r in rows if r["role"] == MAIN}
    word = "zero one two three four five six seven eight nine ten".split()

    def get(code, panel, measure=None, rival=None):
        return one(rows, contrast=code, panel=panel, measure=measure or main[code]["measure"],
                   rival=rival or main[code]["rival"])

    thermal = "afm-thermal-drift/cooling/study/"
    old, new = (one(read(thermal+"test-outcomes.csv"), method=m) for m in ("HF", "observer"))
    pair = [one(read(thermal+"shift-outcomes.csv"), method="noise_"+m) for m in ("HF", "observer")]
    sure(old["fail"] == new["fail"] == "0", "no early starts")
    sure(pair[0]["mean_wait_s"] == pair[1]["mean_wait_s"], "sensor error erased the thermal gain")
    wait = [float(x["mean_wait_s"]) for x in (old, new)]
    wave, start = main["H2"], get("H2", "startup")
    shared = get("H2", "eight", "issue_delta")["c_value"]
    height = [1000*float(one(read(GEOMETRY), arm=a)["height_mae_mm"]) for a in ("distance", "full")]
    fit, inside = main["G1"], get("G1", "assessment", "positions covered")
    time = [float(one(read(STEM+"/cnn/emseek.csv"), percent="20.0", stress="pooled", model=m)["warm_median_ms"])
            for m in ("local_marked", "direct")]
    sure(main["S1"]["outcome"] == "no clear difference", "no clear change in detection")
    camera = one(read(STEM+"/transfer/summary.csv"), percent="20.0", method="cnn_direct", rule="original", condition="noisy")
    screen, simple = (one(read("twinlitho/data/summary.csv"), method=m) for m in ("joint", "hit_only"))
    sure(all(screen[k] == simple[k] for k in ("declines", "realized_retained", "expected_retention"))
         and float(screen["setup_minus_saved"]) > 0 and screen["realized_retained"] == screen["realized_denominator"],
         "the simpler lithography rule tied and calibration cost more than it saved")
    filled = one(read(STEM+"/transfer/summary.csv"), percent="20.0", method="cnn_completed", rule="original", condition="noisy")
    sure(filled["blank"] == camera["blank"] and int(filled["incidents"]) > int(camera["incidents"]), "filling gaps flagged more intact fields")
    plan = one(read("twinlitho/data/summary.csv"), method="cal_iou")
    sure(float(plan["avoided_failed_charge"]) > float(screen["avoided_failed_charge"])
         and int(plan["realized_retained"]) == int(plan["realized_denominator"]) - 1, "the plan forecast avoided more waste and lost one write")
    sure(all(r["study"] == "afm-thermal-drift" for k, r in main.items()
             if held(r, summarize(rows, k)[3])), "both lasting gains are thermal")
    wear, fine = get("P1", "5 nm pooled", "gradual valid"), get("P1", "1 nm pooled", "gradual valid", "new_freq48_level")
    gaps = main["R1"]
    gains = sum(r["outcome"] == "gain" for r in main.values())
    lasting = sum(held(r, summarize(rows, k)[3]) for k, r in main.items())
    claims = [
        f"the results of {word[len({r['study'] for r in main.values()})]} studies",
        f"cut the mean wait from {wait[0]:.1f} to {wait[1]:.1f} s. Neither rule started early in {int(new['n']):,} cases",
        f"With 1 mK of sensor error on {pair[0]['n']} new cases, the gain fell to zero",
        f"cut wrong reports from {wave['rival_value']} to {wave['c_value']} of {shared:,}",
        f"supplied {start['wins']} of the {wave['wins']} avoided errors",
        f"cut the mean position error from {height[0]:.0f} to {height[1]:.0f} µm on {fit['n']} instruments",
        f"Error rose on {fit['losses']} instruments. The reported range held the true position on {inside['c_value']} of {fit['n']}",
        f"cut processing from {time[0]:.1f} to {time[1]:.1f} ms per field",
        f"flagged {camera['incidents']} of {camera['blank']} intact fields",
        f"let a screen stop {screen['declines']} of {int(screen['attempts']):,} writes and keep all {screen['realized_retained']}",
        f"caught {wear['c_value']} of {wear['n']} cases of gradual wear at 5 nm per pixel, against {wear['rival_value']} for a simple ratio. At 1 nm per pixel it caught {fine['c_value']}",
        f"improved the pixel score on all {gaps['wins']} frames and made the texture spectrum worse on {get('R1','block10','spectrum_error')['losses']}",
        f"compares {len(main)} more complicated methods with simpler rules. {word[gains].capitalize()} showed a clear gain on the main measure, and only {word[lasting]} of those held up",
        "for the same four thermometers", "Three studies use something", "covers three projects",
        "for four studies", "fix one method",
    ]
    chart = [("AFM thermal drift", "Mean wait, exact readings", wait, "{:.1f} s"),
             ("Electron holography", "Wrong reports", [wave["rival_value"], wave["c_value"]], "{:.0f}"),
             ("Microscope geometry", "Mean position error", height, "{:.0f} µm"),
             ("Sparse STEM", "Processing time per field", time, "{:.1f} ms")]
    return claims, chart


def check_front(claims, text):
    """Tie every number on the front page above the checking instructions to saved tables."""
    text = re.sub(r"\]\([^)]*\)", "]", text.split("## Verify the records")[0])
    text = " ".join(text.split())
    for claim in claims:
        if text.count(claim) != 1:
            raise ValueError(f"README.md: missing or repeated {claim!r}")
        text = text.replace(claim, " ")
    if match := NUMBER.search(text):
        raise ValueError(f"README.md: unchecked number near {text[max(0,match.start()-24):match.end()+24]!r}")


def thesis(chart):
    """What remains of each cost when the comparison method is set to 100%."""
    ink, soft, blue, x0, width = "#0b0b0b", "#52514e", "#2a78d6", 210, 300
    bottom = 84 + 52*len(chart)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="700" height="{bottom+34}" viewBox="0 0 700 {bottom+34}" role="img" aria-labelledby="title desc">',
           '<title id="title">Same readings, better software</title>',
           '<desc id="desc">' + " ".join(f"{n}, {m.lower()}, {f.format(v[0])} before and {f.format(v[1])} after." for n,m,v,f in chart) + '</desc>',
           f'<rect width="700" height="{bottom+34}" fill="#fcfcfb"/><g font-family="Arial, Helvetica, sans-serif" fill="{ink}">',
           '<text x="16" y="28" font-size="18" font-weight="700">Same readings, better software</text>',
           f'<text x="16" y="50" font-size="13" fill="{soft}">Share left, with the comparison method at 100%. Rows measure different things, so do not rank them.</text>']
    for pct in (0, 50, 100):
        x = x0 + width*pct/100
        svg.append(f'<path d="M{x:g} 68V{bottom}" stroke="{"#8a8984" if pct==100 else "#e4e3df"}"/>'
                   f'<text x="{x:g}" y="{bottom+18}" font-size="12" text-anchor="middle" fill="{soft}">{pct}%</text>')
    for i, (name, measure, (before, after), form) in enumerate(chart):
        y, w = 76 + 52*i, max(2, width*after/before)
        r = min(4, w/2)
        svg.append(f'<text x="16" y="{y+14}" font-size="14" font-weight="700">{escape(name)}</text>'
                   f'<text x="16" y="{y+31}" font-size="12" fill="{soft}">{escape(measure)}</text>'
                   f'<path d="M{x0} {y+8}h{w-r:.1f}q{r:g} 0 {r:g} {r:g}v{18-2*r:g}q0 {r:g} -{r:g} {r:g}h-{w-r:.1f}z" fill="{blue}"/>'
                   f'<text x="{x0+width+14}" y="{y+22}" font-size="13">{escape(form.format(before))} → {escape(form.format(after))}</text>')
    return "\n".join(svg+["</g></svg>", ""])


DEFINITIONS = ("saved 95% interval lies above zero", "below zero", "contains zero")
NUMBER = re.compile(r"\d|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
                    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|"
                    r"forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion)\b", re.I)


def marked(name, table):
    return f"<!-- {name} -->\n{table}\n<!-- /{name} -->"


def generate(text, blocks):
    for name, table in blocks.items():
        start, end = f"<!-- {name} -->", f"<!-- /{name} -->"
        if text.count(start)!=1 or text.count(end)!=1 or text.index(start)>text.index(end):
            raise ValueError(f"ANALYSIS.md: invalid {name} markers")
        text = text.split(start)[0] + marked(name, table) + text.split(end)[1]
    return text


def check_text(rows, text):
    blocks = tables(rows)
    if generate(text, blocks) != text:
        raise ValueError("ANALYSIS.md: stale generated tables")
    for name, table in blocks.items():
        text = text.replace(marked(name, table), "")
    text = " ".join(text.split())
    for fact in facts(rows):
        if text.count(fact) != 1:
            raise ValueError(f"ANALYSIS.md: missing or repeated {fact!r}")
        text = text.replace(fact, " ", 1)
    for definition in DEFINITIONS:
        text = text.replace(definition, " ", 1)
    if match := NUMBER.search(text):
        raise ValueError(f"ANALYSIS.md: unchecked number near {text[max(0,match.start()-24):match.end()+24]!r}")


def csv_text(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without writing files")
    args = parser.parse_args()
    rows = collect()
    log = list(selection())
    text = (HERE / "ANALYSIS.md").read_text(encoding="utf-8")
    if not args.check:
        text = generate(text, tables(rows))
    check_text(rows, text)
    claims, chart = front(rows)
    check_front(claims, (HERE.parent / "README.md").read_text(encoding="utf-8"))
    for name, content in [("thesis.svg", thesis(chart)), ("contrasts.csv", csv_text(rows)), ("selection.csv", csv_text(log)),
                          ("figure.svg", figure(rows)), ("ANALYSIS.md", text)]:
        path = HERE / name
        if args.check:
            if path.read_bytes() != content.encode():
                raise ValueError(f"{name} differs from saved evidence")
        else:
            path.write_bytes(content.encode())
    print(f"{'PASS' if args.check else 'Wrote'} cross-study analysis: {len(METHODS)} comparisons, "
          f"{len(log)} candidates, {len(rows)} evidence rows")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, csv.Error) as exc:
        sys.exit(f"FAIL cross-study analysis: {exc}")
