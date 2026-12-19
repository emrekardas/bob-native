#!/usr/bin/env python3
"""Probe a Bob binary's elementary math through its own script language, bit for bit.

    verify/ci/math_probe.py run   --bob BOB --out probe.json        # record (on x86 Linux, official binary)
    verify/ci/math_probe.py check --bob BOB --ref probe.json         # compare another binary to a record
    verify/ci/math_probe.py compare A.json B.json                    # compare two records

Bob's `print(...)` writes numbers in the shortest form that reads back as the same f64 (Rattle's
and Rust's `{}`), into the `log` of `bob eval --json`. So `print(sin(x))` for an exactly written x
shows the binary's sin(x) to the last bit. This checks the ported math (crate/src/rattle_math)
against the official x86 build directly: sin cos tan asin acos atan atan2 exp log pow, on the
inputs of scripts/test_rattle_math.py (same seed, so the same inputs everywhere) kept to finite
arguments in each function's domain.

What it can't see: the sign of a zero result (Bob prints -0.0 as "0"), NaN bits, and powi, which
Bob's language doesn't expose. Standard library only.
"""

import argparse
import json
import math
import os
import random
import struct
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "scripts"))
import test_rattle_math as T  # noqa: E402  (the same input sets as the CR test)

# Bob's name for each function (lang.rt: `log` is the natural logarithm, `pow` is powf).
BOB_NAME = {"sin": "sin", "cos": "cos", "tan": "tan", "asin": "asin", "acos": "acos", "atan": "atan",
            "exp": "exp", "ln": "log", "atan2": "atan2", "powf": "pow"}
PER_SCRIPT = 500  # prints per script, so one failing line costs little


def lit(x):
    """x as a Bob literal that parses back to the same float."""
    r = repr(x)
    return f"({r})" if x < 0 else r


def in_domain(name, args):
    if not all(math.isfinite(a) for a in args):
        return False
    x = args[0]
    if name in ("asin", "acos"):
        return -1 <= x <= 1
    if name == "ln":
        return x > 0
    if name == "exp":
        return -745 < x < 709
    if name == "powf":
        y = args[1]
        if x <= 0:
            return False
        try:
            v = math.pow(x, y)
        except (OverflowError, ValueError):
            return False
        return 0 < v < math.inf
    if name == "atan2":
        return not (args[0] == 0 and args[1] == 0)
    return True


def cases(n, seed):
    rng = random.Random(seed)
    out = []
    for name in T.FUNCS1:
        out += [(name, (x,)) for x in T.inputs(name, n, rng)]
    for name in T.FUNCS2:
        out += [(name, p) for p in T.inputs2(name, n, rng)]
    seen, kept = set(), []
    for name, args in out:
        key = (name, tuple(struct.pack("<d", a) for a in args))
        if key not in seen and in_domain(name, args):
            seen.add(key)
            kept.append((name, args))
    return kept


def run_probe(bob, n, seed, upstream=None):
    todo = cases(n, seed)
    results = {}
    errors = []
    for start in range(0, len(todo), PER_SCRIPT):
        chunk = todo[start:start + PER_SCRIPT]
        script = "".join(f"print({BOB_NAME[name]}({', '.join(lit(a) for a in args)}))\n" for name, args in chunk)
        p = subprocess.run([bob, "eval", "--json", "-"], input=script, capture_output=True, text=True, timeout=300)
        try:
            d = json.loads(p.stdout)
        except ValueError:
            raise SystemExit(f"math_probe: bob gave no JSON (exit {p.returncode}): {p.stderr[-300:]}")
        log = d.get("log") or []
        if not d.get("ok") or len(log) != len(chunk):
            errors.append(f"chunk at {start}: ok={d.get('ok')} error={d.get('error')!r} lines={len(log)}/{len(chunk)}")
            continue
        for (name, args), line in zip(chunk, log):
            key = name + " " + " ".join(T.hexf(a) for a in args)
            results[key] = T.hexf(float(line.strip()))
    version = subprocess.run([bob, "version"], capture_output=True, text=True).stdout.strip()
    return {"bob_version": version, "platform": f"{os.uname().sysname} {os.uname().machine}",
            "inputs": {"n": n, "seed": seed}, "errors": errors, "results": results}


def compare(a, b, label_a, label_b, show=20):
    keys = sorted(set(a["results"]) & set(b["results"]))
    only = len(set(a["results"]) ^ set(b["results"]))
    per = {}
    diffs = []
    for k in keys:
        name = k.split()[0]
        st = per.setdefault(name, [0, 0])
        st[0] += 1
        if a["results"][k] != b["results"][k]:
            st[1] += 1
            x, y = T.unbits(int(a["results"][k], 16)), T.unbits(int(b["results"][k], 16))
            diffs.append((k, x, y, T.ulps(x, y)))
    print(f"{label_a}: {a['bob_version']} on {a['platform']}; {label_b}: {b['bob_version']} on {b['platform']}")
    print(f"{'function':8} {'compared':>9} {'differ':>7}")
    for name in sorted(per):
        print(f"{name:8} {per[name][0]:9} {per[name][1]:7}")
    for k, x, y, u in diffs[:show]:
        print(f"DIFF {k}: {x!r} vs {y!r} ({u} ulp)")
    if only:
        print(f"{only} input(s) in only one record (see each record's errors)")
    for side in (a, b):
        for e in side["errors"]:
            print("probe error:", e)
    ok = not diffs and keys
    print("bit-identical" if ok else f"{len(diffs)} difference(s)")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--bob", required=True)
    r.add_argument("--out", required=True)
    c = sub.add_parser("check")
    c.add_argument("--bob", required=True)
    c.add_argument("--ref", required=True)
    for p in (r,):
        p.add_argument("--n", type=int, default=2000)
        p.add_argument("--seed", type=int, default=1)
    m = sub.add_parser("compare")
    m.add_argument("a")
    m.add_argument("b")
    args = ap.parse_args()
    if args.cmd == "run":
        rec = run_probe(os.path.abspath(args.bob), args.n, args.seed)
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w") as f:
            json.dump(rec, f, indent=0, sort_keys=True)
        print(f"wrote {args.out}: {len(rec['results'])} results, {len(rec['errors'])} error(s)")
        return 1 if rec["errors"] else 0
    if args.cmd == "check":
        ref = json.load(open(args.ref))
        rec = run_probe(os.path.abspath(args.bob), ref["inputs"]["n"], ref["inputs"]["seed"])
        return compare(ref, rec, "reference", "this binary")
    return compare(json.load(open(args.a)), json.load(open(args.b)), args.a, args.b)


if __name__ == "__main__":
    sys.exit(main())
