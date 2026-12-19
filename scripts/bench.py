#!/usr/bin/env python3
"""Time a Bob binary on the upstream bench scenes and set the times beside upstream's own figures.

Stdlib only. Upstream's numbers come from a different machine (bench/results/blender.json:
Intel Xeon 2.10 GHz, 4 cores, Linux, bob 0.1.0), so the ratio column is a rough guide, not a
like-for-like comparison.

Measured (each the median of --reps runs after one discarded warm-up, run one at a time):
  cold start   `bob version` wall time                          vs blender.json cold_start.bob.wall_ms
  tasks        `bob eval --out x.glb TASK` whole-process wall    vs blender.json tasks[].bob_wall_ms
               `bob eval --json TASK` eval_ms (in-process model) vs blender.json tasks[].bob_model_ms
  steps        `bob eval --out x.glb STEP` wall                  vs results/steps.json parts.*.bob[k]
  render       (--render) docs/render_compare/scene.pipe 640x480, --render-spp (default 16) wall;
               upstream's docs/render_compare/README.md quotes 2.4 s at 16 spp on a loaded machine

Usage:
  scripts/bench.py --bob crate/target/release/bob [--reps 5] [--only 'pipe_*'] [--render] [--out DIR]
Writes bench.json and bench.md under --out (default verify/out/bench-<time>/).
Exit status: 0, or 1 if a run fails, 2 on a setup error.
"""
import argparse, datetime, fnmatch, glob, json, math, os, statistics, subprocess, sys, time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def timed(cmd, cwd):
    t = time.perf_counter()
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return (time.perf_counter() - t) * 1000, p


def measure(cmd, cwd, reps, key=None):
    """Median wall ms (or of JSON field `key`) over reps runs after a warm-up; None on failure."""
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
    return statistics.median(vals), vals


def fmt(x, d=2):
    return "-" if x is None else f"{x:.{d}f}"


def ratio(up, ours):
    return None if not up or not ours else up / ours


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bob", default=os.path.join(REPO, "crate", "target", "release", "bob"))
    ap.add_argument("--upstream", default=os.path.join(REPO, ".upstream", "bob"))
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--only", action="append", help="fnmatch on the scene name (e.g. 'pipe_*'); repeatable")
    ap.add_argument("--render", action="store_true", help="also time the render_compare scene")
    ap.add_argument("--render-spp", type=int, default=16)
    ap.add_argument("--out")
    args = ap.parse_args()
    up = os.path.abspath(args.upstream)
    bob = os.path.abspath(args.bob)
    if not (os.path.isfile(bob) and os.access(bob, os.X_OK)):
        print(f"bench: no executable Bob at {bob}", file=sys.stderr)
        return 2
    if args.reps < 1:
        print("bench: --reps must be at least 1", file=sys.stderr)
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
    except OSError:
        cpu = ""
    res = {"machine": {"cpu": cpu or os.uname().machine, "cores": os.cpu_count(), "os": f"{os.uname().sysname} {os.uname().release}",
                       "bob_version": ver, "bob": bob, "reps": args.reps, "date": stamp},
           "upstream_machine": bj.get("machine"), "cold_start": {}, "tasks": [], "steps": [], "render": None}
    failed = 0
    L = []
    m, v = measure([bob, "version"], up, args.reps)
    res["cold_start"] = {"wall_ms": m, "all": v, "upstream_wall_ms": bj["cold_start"]["bob"]["wall_ms"]}
    L.append(f"Machine: {res['machine']['cpu']}, {res['machine']['cores']} cores, {res['machine']['os']}, {ver}; median of {args.reps} after a warm-up.")
    L.append(f"Upstream: {bj['machine']['cpu']}, {bj['machine']['cores']} cores, Linux, {bj['machine']['bob_version']} (different hardware: ratios are rough).")
    L.append("")
    L.append(f"cold start (`bob version`): {fmt(m)} ms, upstream {fmt(res['cold_start']['upstream_wall_ms'])} ms")
    L.append("")
    L.append(f"| task | wall ms | upstream | up/ours | eval_ms | upstream model_ms | up/ours |")
    L.append("|---|---|---|---|---|---|---|")
    rw, rm = [], []
    for p in sorted(glob.glob(os.path.join(up, "bench", "tasks", "*.pipe"))):
        name = os.path.basename(p)[:-5]
        if not keep(name):
            continue
        w, wv = measure([bob, "eval", "--out", glb, p], up, args.reps)
        e, ev = measure([bob, "eval", "--json", p], up, args.reps, key="eval_ms")
        u = upt.get(name, {})
        row = {"task": name, "wall_ms": w, "eval_ms": e, "upstream_wall_ms": u.get("bob_wall_ms"), "upstream_model_ms": u.get("bob_model_ms")}
        if w is None or e is None:
            failed += 1
            row["error"] = wv if w is None else ev
        res["tasks"].append(row)
        a, b = ratio(row["upstream_wall_ms"], w), ratio(row["upstream_model_ms"], e)
        rw += [a] if a else []
        rm += [b] if b else []
        L.append(f"| {name} | {fmt(w)} | {fmt(row['upstream_wall_ms'])} | {fmt(a)}x | {fmt(e, 3)} | {fmt(row['upstream_model_ms'], 3)} | {fmt(b)}x |")
    if rw:
        L.append(f"\ngeomean upstream/ours: wall {statistics.geometric_mean(rw):.2f}x, model {statistics.geometric_mean(rm):.2f}x"
                 if rm else f"\ngeomean upstream/ours: wall {statistics.geometric_mean(rw):.2f}x")
    L.append("")
    L.append("| step | wall ms (eval + GLB) | upstream | up/ours |")
    L.append("|---|---|---|---|")
    for part, d in sj["parts"].items():
        for k, label in enumerate(d["steps"]):
            p = os.path.join(up, "bench", "steps", f"{part}_{k}.pipe")
            if not os.path.exists(p) or not keep(f"{part}_{k}"):
                continue
            w, wv = measure([bob, "eval", "--out", glb, p], up, args.reps)
            if w is None:
                failed += 1
            ub = d["bob"][k] if k < len(d["bob"]) else None
            res["steps"].append({"step": f"{part}_{k}", "label": label, "wall_ms": w, "upstream_ms": ub})
            L.append(f"| {part}_{k} ({label}) | {fmt(w)} | {fmt(ub)} | {fmt(ratio(ub, w))}x |")
    if args.render:
        scene = os.path.join(up, "docs", "render_compare", "scene.pipe")
        png = os.path.join(out, "render.png")
        w, wv = measure([bob, "eval", "--render", png, "--spp", str(args.render_spp), scene], up, max(1, min(args.reps, 3)))
        if w is None:
            failed += 1
        res["render"] = {"scene": "docs/render_compare/scene.pipe", "spp": args.render_spp, "wall_ms": w,
                         "upstream_note": "README: 2.4 s whole process at 640x480, 16 spp, shared machine (load 7-9 on 4 cores)"}
        L.append("")
        L.append(f"render docs/render_compare/scene.pipe 640x480 spp={args.render_spp}: {fmt(w, 0)} ms (upstream README: ~2400 ms at 16 spp, loaded machine)")
    for f in (glb,):
        if os.path.exists(f):
            os.unlink(f)
    text = "\n".join(L)
    print(text)
    json.dump(res, open(os.path.join(out, "bench.json"), "w"), indent=1)
    open(os.path.join(out, "bench.md"), "w").write(text + "\n")
    print(f"\nwrote {out}/bench.json, bench.md" + (f"; {failed} run(s) failed" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
