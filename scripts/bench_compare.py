#!/usr/bin/env python3
"""Compare bench.json files from scripts/bench.py runs on the same machine; the first is the baseline.

    scripts/bench_compare.py BASE/bench.json OTHER/bench.json [MORE/bench.json ...] > compare.md

Ratios are baseline time / other time, so above 1 means the other binary is faster. A summary row is
the geometric mean of the per-scene ratios, over the scenes every run has. Stdlib only.
"""
import json, statistics, sys


def gm(xs):
    return statistics.geometric_mean(xs) if xs else None


def fmt(x, d=2):
    return "-" if x is None else f"{x:.{d}f}"


def medians(r):
    """{section: {name: median ms}} of one bench.json."""
    m = lambda d: d["median"] if d else None
    s = {"cold start (`bob version`, wall)": {"bob version": m(r["cold_start"])},
         "modelling (`eval_ms`, in-process)": {t["task"]: m(t["eval"]) for t in r["tasks"]},
         "whole process (`eval --out x.glb`, wall)": {t["task"]: m(t["wall"]) for t in r["tasks"]},
         "build steps (`eval --out x.glb`, wall)": {t["step"]: m(t["wall"]) for t in r["steps"]},
         "renders (`eval --render`, wall)": {x["scene"]: m(x["wall"]) for x in r["renders"]}}
    return {k: {n: v for n, v in d.items() if v} for k, d in s.items()}


def compare(runs):
    """Markdown comparing runs (list of (label, bench.json dict)), the first as baseline."""
    base_label, base = runs[0]
    M = base["machine"]
    L = ["# Same-machine comparison", "",
         f"- Machine: {M['cpu']}, {M['cores']} cores, {M['os']}; {M['reps']} runs per timing (median), "
         f"{M['render_reps']} per render, after one warm-up; one process at a time, the binaries one after another.",
         "- Ratio = baseline time / this binary's time: **above 1 means faster than the baseline**.", ""]
    L.append("| binary | " + " | ".join(lbl for lbl, _ in runs) + " |")
    L.append("|---|" + "---|" * len(runs))
    L.append("| version | " + " | ".join(r["machine"]["bob_version"] for _, r in runs) + " |")
    L.append("| load average at start | " + " | ".join(", ".join(f"{x:.2f}" for x in r["machine"]["loadavg_start"]) for _, r in runs) + " |")
    L.append("")
    meds = [medians(r) for _, r in runs]
    L.append("## Summary (geometric mean of per-scene ratios)")
    L.append("")
    L.append("| what | scenes | " + " | ".join(lbl for lbl, _ in runs[1:]) + " |")
    L.append("|---|---|" + "---|" * (len(runs) - 1))
    for sec in meds[0]:
        names = sorted(set.intersection(*(set(m[sec]) for m in meds)))
        cells = [fmt(gm([meds[0][sec][n] / m[sec][n] for n in names])) + "x" if names else "-" for m in meds[1:]]
        L.append(f"| {sec} | {len(names)} | " + " | ".join(cells) + " |")
    for sec in meds[0]:
        names = sorted(set.intersection(*(set(m[sec]) for m in meds)))
        if not names or sec.startswith("cold"):
            continue
        L += ["", f"<details><summary>{sec}: per scene, ms</summary>", ""]
        L.append("| scene | " + " | ".join(lbl for lbl, _ in runs) + " | " + " | ".join(f"ratio {lbl}" for lbl, _ in runs[1:]) + " |")
        L.append("|---|" + "---|" * (2 * len(runs) - 1))
        for n in names:
            b = meds[0][sec][n]
            L.append(f"| {n} | " + " | ".join(fmt(m[sec][n], 3) for m in meds) + " | "
                     + " | ".join(fmt(b / m[sec][n]) + "x" for m in meds[1:]) + " |")
        L += ["", "</details>"]
    return "\n".join(L)


def selftest():
    mk = lambda ms: {"machine": {"cpu": "x", "cores": 4, "os": "Linux", "reps": 3, "render_reps": 1, "bob_version": "bob 0",
                                 "loadavg_start": [0, 0, 0]},
                     "cold_start": {"median": ms}, "tasks": [{"task": "a", "eval": {"median": ms}, "wall": {"median": 2 * ms}},
                                                            {"task": "b", "eval": None, "wall": {"median": 4 * ms}}],
                     "steps": [], "renders": [{"scene": "s.pipe", "wall": {"median": 10 * ms}}]}
    out = compare([("base", mk(2.0)), ("fast", mk(1.0))])
    assert "| modelling (`eval_ms`, in-process) | 1 | 2.00x |" in out, out
    assert "| whole process (`eval --out x.glb`, wall) | 2 | 2.00x |" in out, out
    assert "| build steps (`eval --out x.glb`, wall) | 0 | - |" in out, out


if __name__ == "__main__":
    selftest()
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    runs = []
    for p in sys.argv[1:]:
        r = json.load(open(p))
        runs.append((r["machine"].get("label") or p, r))
    print(compare(runs))
