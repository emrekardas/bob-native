#!/usr/bin/env python3
"""Time a Bob binary on the upstream bench scenes and set the times beside upstream's own figures.

Stdlib only. Upstream's numbers come from a different machine (bench/results/blender.json:
Intel Xeon 2.10 GHz, 4 cores, Linux, bob 0.1.0), so the ratio column is a rough guide, not a
like-for-like comparison.

Measured (each the median of --reps runs after one discarded warm-up, one process at a time):
  cold start   `bob version` wall time                          vs blender.json cold_start.bob.wall_ms
  tasks        `bob eval --out x.glb TASK` whole-process wall    vs blender.json tasks[].bob_wall_ms
               `bob eval --json TASK` eval_ms (in-process model) vs blender.json tasks[].bob_model_ms
  steps        `bob eval --out x.glb STEP` wall                  vs results/steps.json parts.*.bob[k]
  render       (--render) docs/render_compare/scene.pipe at 16 spp (upstream README: ~2.4 s on a loaded
               4-core Xeon) and every example / photoreal scene whose assets are present, at the
               scene's own size and spp, --render-reps runs each
Noise: for every row the spread (p75 - p25) / median of its runs; load average before and after.

Usage:
  scripts/bench.py --bob crate/target/release/bob [--reps 21] [--only 'pipe_*'] [--render] [--out DIR] [--md FILE]
Writes bench.json and bench.md under --out (default verify/out/bench-<time>/); --md also writes the
summary (machine, top/bottom 5, geomeans, renders) to FILE.
Exit status: 0, or 1 if a run fails, 2 on a setup error.
"""
import argparse, datetime, fnmatch, glob, json, os, re, statistics, subprocess, sys, time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSET_RE = re.compile(r'\b(hdri|texture|\w+_tex)\s*=\s*"([^"]+)"')


def timed(cmd, cwd):
    t = time.perf_counter()
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return (time.perf_counter() - t) * 1000, p


def quart(v):
    if len(v) < 4:  # too few runs for quartiles: full range instead
        return (max(v) - min(v)) / max(statistics.median(v), 1e-12) if len(v) > 1 else 0.0
    q = statistics.quantiles(v, n=4)
    return (q[2] - q[0]) / max(statistics.median(v), 1e-12)


def measure(cmd, cwd, reps, key=None):
    """{'median','min','max','spread','all'} of wall ms (or of JSON field `key`); None + error on failure."""
    timed(cmd, cwd)
    vals = []
    for _ in range(reps):
        ms, p = timed(cmd, cwd)
        if p.returncode != 0:
            return None, (p.stderr or p.stdout)[-200:]
        if key:
            try:
                ms = json.loads(p.stdout)[key]
            except Exception:
                return None, "no " + key
        vals.append(ms)
    return {"median": statistics.median(vals), "min": min(vals), "max": max(vals), "spread": quart(vals), "all": vals}, None


def med(m):
    return None if m is None else m["median"]


def fmt(x, d=2):
    return "-" if x is None else f"{x:.{d}f}"


def ratio(up, ours):
    return None if not up or not ours else up / ours


def gm(xs):
    xs = [x for x in xs if x]
    return statistics.geometric_mean(xs) if xs else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bob", default=os.path.join(REPO, "crate", "target", "release", "bob"))
    ap.add_argument("--upstream", default=os.path.join(REPO, ".upstream", "bob"))
    ap.add_argument("--reps", type=int, default=21)
    ap.add_argument("--only", action="append", help="fnmatch on the scene name (e.g. 'pipe_*'); repeatable")
    ap.add_argument("--render", action="store_true", help="also time renders")
    ap.add_argument("--render-reps", type=int, default=3)
    ap.add_argument("--label", default="", help="free text recorded with the run (e.g. build flags)")
    ap.add_argument("--out")
    ap.add_argument("--md", help="write the markdown summary here as well (e.g. verify/BENCH.md)")
    args = ap.parse_args()
    up = os.path.abspath(args.upstream)
    bob = os.path.abspath(args.bob)
    if not (os.path.isfile(bob) and os.access(bob, os.X_OK)):
        print(f"bench: no executable Bob at {bob}", file=sys.stderr)
        return 2
    if args.reps < 1 or args.render_reps < 1:
        print("bench: --reps and --render-reps must be at least 1", file=sys.stderr)
        return 2
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    out = os.path.abspath(args.out or os.path.join(REPO, "verify", "out", f"bench-{stamp}"))
    os.makedirs(out, exist_ok=True)
    glb = os.path.join(out, "scratch.glb")
    bj = json.load(open(os.path.join(up, "bench", "results", "blender.json")))
    sj = json.load(open(os.path.join(up, "bench", "results", "steps.json")))
    upt = {t["task"]: t for t in bj["tasks"]}
    keep = lambda n: not args.only or any(fnmatch.fnmatch(n, o) for o in args.only)
    ver = subprocess.run([bob, "version"], capture_output=True, text=True).stdout.strip()
    try:
        cpu = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
        mem = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout.strip() or 0) >> 30
    except (OSError, ValueError):
        cpu, mem = "", 0
    load0 = os.getloadavg()
    t_start = time.time()
    res = {"machine": {"cpu": cpu or os.uname().machine, "cores": os.cpu_count(), "mem_gb": mem,
                       "os": f"{os.uname().sysname} {os.uname().release}", "bob_version": ver, "bob": bob,
                       "reps": args.reps, "render_reps": args.render_reps, "date": stamp, "label": args.label,
                       "loadavg_start": load0},
           "upstream_machine": bj.get("machine"), "cold_start": {}, "tasks": [], "steps": [], "renders": []}
    failed = 0
    m, _ = measure([bob, "version"], up, args.reps)
    res["cold_start"] = {**(m or {}), "upstream_wall_ms": bj["cold_start"]["bob"]["wall_ms"]}
    for p in sorted(glob.glob(os.path.join(up, "bench", "tasks", "*.pipe"))):
        name = os.path.basename(p)[:-5]
        if not keep(name):
            continue
        w, we = measure([bob, "eval", "--out", glb, p], up, args.reps)
        e, ee = measure([bob, "eval", "--json", p], up, args.reps, key="eval_ms")
        u = upt.get(name, {})
        row = {"task": name, "wall": w, "eval": e, "upstream_wall_ms": u.get("bob_wall_ms"), "upstream_model_ms": u.get("bob_model_ms")}
        if w is None or e is None:
            failed += 1
            row["error"] = we or ee
        row["wall_ratio"] = ratio(row["upstream_wall_ms"], med(w))
        row["eval_ratio"] = ratio(row["upstream_model_ms"], med(e))
        res["tasks"].append(row)
    for part, d in sj["parts"].items():
        for k, label in enumerate(d["steps"]):
            p = os.path.join(up, "bench", "steps", f"{part}_{k}.pipe")
            if not os.path.exists(p) or not keep(f"{part}_{k}"):
                continue
            w, we = measure([bob, "eval", "--out", glb, p], up, args.reps)
            failed += w is None
            ub = d["bob"][k] if k < len(d["bob"]) else None
            res["steps"].append({"step": f"{part}_{k}", "label": label, "wall": w, "upstream_ms": ub, "ratio": ratio(ub, med(w))})
    if args.render:
        png = os.path.join(out, "render.png")
        scenes = [("docs/render_compare/scene.pipe", ["--spp", "16"], "16 spp; upstream README ~2400 ms (loaded 4-core Xeon)")]
        for g in ("examples/*.pipe", "bench/photoreal/*.pipe"):
            for p in sorted(glob.glob(os.path.join(up, g))):
                rel = os.path.relpath(p, up)
                src = open(p).read()
                if any(not os.path.exists(os.path.join(up, a)) for _, a in ASSET_RE.findall(src)):
                    continue
                scenes.append((rel, ["--frames", "1"], "own size/spp" + (", frame 1 only" if "frames=" in src else "")))
        for rel, extra, note in scenes:
            if not keep(os.path.basename(rel)[:-5]) and args.only:
                continue
            src = open(os.path.join(up, rel)).read()
            r = re.findall(r"render\((.*)\)", src)
            w, we = measure([bob, "eval", "--render", png, *extra, os.path.join(up, rel)], up, args.render_reps)
            failed += w is None
            res["renders"].append({"scene": rel, "args": extra, "render_call": r[-1] if r else "", "wall": w, "note": note, "error": we})
    for f in (glb, os.path.join(out, "render.png")):
        if os.path.exists(f):
            os.unlink(f)
    res["machine"]["loadavg_end"] = os.getloadavg()
    res["machine"]["seconds"] = round(time.time() - t_start, 1)

    text = report(res, bj)
    print(text)
    json.dump(res, open(os.path.join(out, "bench.json"), "w"), indent=1)
    open(os.path.join(out, "bench.md"), "w").write(text + "\n")
    if args.md:
        open(args.md, "w").write(text + "\n")
    print(f"\nwrote {out}/bench.json, bench.md" + (f", {args.md}" if args.md else "") + (f"; {failed} run(s) failed" if failed else ""))
    return 1 if failed else 0


def report(res, bj):
    M, um = res["machine"], bj["machine"]
    L = [f"# Bob native benchmark", "",
         f"- Machine: {M['cpu']}, {M['cores']} cores, {M['mem_gb']} GB, {M['os']}; {M['bob_version']} ({M['bob']})"
         + (f"; {M['label']}" if M.get("label") else ""),
         f"- Date: {M['date']}; median of {M['reps']} runs after a warm-up ({M['render_reps']} for renders), one process at a time; "
         f"load average {', '.join(f'{x:.2f}' for x in M['loadavg_start'])} at start, "
         f"{', '.join(f'{x:.2f}' for x in M['loadavg_end'])} at end; {M['seconds']} s in all.",
         f"- Upstream figures: bench/results/blender.json and steps.json, {um.get('cpu')}, {um.get('cores')} cores, Linux, "
         f"{um.get('bob_version')}, shared machine (load {', '.join(f'{x:.2f}' for x in um.get('loadavg_start', []))}).",
         "- **Different hardware, OS and Bob version: the up/ours ratios are a rough guide, not a like-for-like comparison.**",
         "- spread = (p75 - p25) / median of the runs, a noise estimate per row.", ""]
    c = res["cold_start"]
    L.append(f"Cold start (`bob version`): {fmt(c.get('median'))} ms (spread {fmt(100 * c.get('spread', 0), 1)}%), upstream {fmt(c['upstream_wall_ms'])} ms.")
    L.append("")
    T = res["tasks"]
    ge, gw = gm([t["eval_ratio"] for t in T]), gm([t["wall_ratio"] for t in T])
    L.append(f"## Geometric means over {len(T)} tasks (upstream time / ours; above 1 = we are faster)")
    L.append("")
    L.append(f"- In-process modelling (`eval_ms`): **{fmt(ge)}x**")
    L.append(f"- Whole process (`eval --out x.glb`, wall): **{fmt(gw)}x**")
    sp = [t["eval"]["spread"] for t in T if t["eval"]] + [t["wall"]["spread"] for t in T if t["wall"]]
    if sp:
        L.append(f"- Noise: median spread {100 * statistics.median(sp):.1f}%, worst {100 * max(sp):.1f}%")
    L.append("")
    ranked = sorted([t for t in T if t["eval_ratio"]], key=lambda t: t["eval_ratio"])
    for title, rows in (("Smallest speed-up (eval_ms)", ranked[:5]), ("Largest speed-up (eval_ms)", ranked[::-1][:5])):
        L.append(f"### {title}")
        L.append("")
        L.append("| task | eval_ms ours | upstream | up/ours | wall ms ours | upstream | up/ours |")
        L.append("|---|---|---|---|---|---|---|")
        for t in rows:
            L.append(f"| {t['task']} | {fmt(med(t['eval']), 3)} | {fmt(t['upstream_model_ms'], 3)} | {fmt(t['eval_ratio'])}x | "
                     f"{fmt(med(t['wall']))} | {fmt(t['upstream_wall_ms'])} | {fmt(t['wall_ratio'])}x |")
        L.append("")
    L.append("<details><summary>All tasks</summary>")
    L.append("")
    L.append("| task | eval_ms | spread | upstream | up/ours | wall ms | spread | upstream | up/ours |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for t in T:
        L.append(f"| {t['task']} | {fmt(med(t['eval']), 3)} | {fmt(100 * t['eval']['spread'] if t['eval'] else None, 1)}% | "
                 f"{fmt(t['upstream_model_ms'], 3)} | {fmt(t['eval_ratio'])}x | {fmt(med(t['wall']))} | "
                 f"{fmt(100 * t['wall']['spread'] if t['wall'] else None, 1)}% | {fmt(t['upstream_wall_ms'])} | {fmt(t['wall_ratio'])}x |")
    L.append("")
    L.append("</details>")
    L.append("")
    if res["steps"]:
        L.append("## Step-by-step (eval + write GLB, whole process)")
        L.append("")
        L.append("| step | wall ms | upstream | up/ours |")
        L.append("|---|---|---|---|")
        for s in res["steps"]:
            L.append(f"| {s['step']} ({s['label']}) | {fmt(med(s['wall']))} | {fmt(s['upstream_ms'])} | {fmt(s['ratio'])}x |")
        L.append("")
    if res["renders"]:
        L.append("## Renders (whole process, PNG written)")
        L.append("")
        L.append("Upstream publishes no per-scene render times; the only figure is docs/render_compare/README.md "
                 "(~2.4 s for scene.pipe at 640x480, 16 spp, on a loaded 4-core machine).")
        L.append("")
        L.append("| scene | settings | wall ms | spread |")
        L.append("|---|---|---|---|")
        for r in res["renders"]:
            L.append(f"| {r['scene']} | {r['render_call'][:70]} ({r['note']}) | {fmt(med(r['wall']), 0)} | "
                     f"{fmt(100 * r['wall']['spread'] if r['wall'] else None, 1)}% |" if r["wall"] else
                     f"| {r['scene']} | failed: {str(r['error'])[:80]} | - | - |")
        L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    sys.exit(main())
