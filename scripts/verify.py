#!/usr/bin/env python3
"""Verify a Bob binary (the native macOS port) against the references the upstream tree holds.

Stdlib only. Runs every .pipe under the upstream examples/, bench/ (tasks, cases, regress, steps,
photoreal) and docs/render_compare/, and checks:

  * `bob version` prints "bob <VERSION>" with VERSION from src/cli.rt, and `bob spec` prints the
    SPEC string from src/lang.rt byte for byte;
  * bench/tasks: watertight, components, genus, volume and bbox size against the Bob figures in
    bench/results/blender.json (written by bob 0.1.0, see --inventory);
  * bench/cases and bench/regress: the property named by each file's `# check:` line, re-implemented
    from bench/fuzz.py without Sculta (crash, wt, iu/id identities, inv_t/inv_r, clean errors,
    renders, y4m size, luma range, smooth normals, near-miss warnings). Sculta comparisons are
    reported as missing references. bench/regress repros are known upstream failures (XFAIL);
  * renders: docs/render_compare/scene.pipe against bob_raw.png (PSNR), and the white furnace
    examples/furnace_test.pipe (flat sRGB 188);
  * verify/extra/*.pipe: bit-exact against verify/extra/expected.json (x86 values from upstream issue #34);
  * `nm -u` of the binary imports no libm transcendental (_sin _cos ... _pow, ___powidf2, _exp2 ...);
    --no-libm-check turns it off, --libm-allow SYM tolerates one symbol;
  * --determinism: every scene rendered twice (--det-size, --det-spp), PNGs must be byte-identical;
  * --capture also records every part as a lossless OBJ (sha256, gzipped copy if small, else the first
    --obj-head vertex lines); --ref then checks every vertex: sha first, else the first differing
    vertex (object, index, ulp). A math_probe.json in the ref dir is checked with verify/ci/math_probe.py;
  * with --ref DIR (made by --capture on a machine that runs the official Linux binary): every
    geometry field (V, F, tris, WT, NM, B, components, g, vol, area, bbox) of every part of every
    file, and PSNR of every smoke render captured with --render-smoke.

Usage:
  scripts/verify.py --bob crate/target/release/bob              # run everything that has a reference
  scripts/verify.py --bob B --only 'bench/cases/*'              # a subset (fnmatch on the upstream path)
  scripts/verify.py --bob B --ref verify/refs/linux-0.1.3       # + compare against a captured reference
  scripts/verify.py --bob B --render-smoke                      # + small render of every scene
  scripts/verify.py --bob /path/to/linux/bob --capture verify/refs/linux-0.1.3 [--render-smoke]
  scripts/verify.py --inventory                                 # reference table, no binary needed

Output: a table on stdout, and results.json + summary.md under --out (default
verify/out/run-<time>/, scratch files in its tmp/). Bob runs with the upstream root as working
directory (scripts name assets relative to it) but never writes there.
Exit status: 0 all good, 1 any FAIL / XPASS (--strict-regress) / unexpected error, 2 setup error.
"""
import argparse, datetime, fnmatch, glob, gzip, hashlib, json, math, os, re, shutil, struct, subprocess, sys, time, zlib
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_UPSTREAM = os.path.join(REPO, ".upstream", "bob")
DEFAULT_BOB = os.path.join(REPO, "crate", "target", "release", "bob")

# bench/fuzz.py tolerances for its self-consistency checks
VOL_TOL_IDENT = 1e-5
VOL_TOL_INV = 1e-5

GROUPS = [  # (group, glob relative to upstream root)
    ("examples", "examples/*.pipe"),
    ("tasks", "bench/tasks/*.pipe"),
    ("cases", "bench/cases/*.pipe"),
    ("regress", "bench/regress/*.pipe"),
    ("steps", "bench/steps/*.pipe"),
    ("photoreal", "bench/photoreal/*.pipe"),
    ("render_compare", "docs/render_compare/*.pipe"),
    ("render_compare", "docs/render_compare/equal_time/*.pipe"),
]
EXTRA_DIR = os.path.join(REPO, "verify", "extra")  # our own cases + expected.json (bit-exact references)
# Transcendentals Bob must not take from the platform libm (Apple libm differs from Rattle's own
# software routines by an ulp, e.g. cos(2pi/3), and Bob's booleans/weld are sensitive to the last bit).
# Mach-O names: C symbol f is _f, compiler-rt __powidf2 is ___powidf2.
LIBM_BANNED = ["_sin", "_cos", "_tan", "_asin", "_acos", "_atan", "_atan2", "_exp", "_log", "_pow", "_powf",
               "__powidf2", "___powidf2",
               # beyond the requested list: other libm entry points with the same problem
               "_exp2", "_log2", "_log10", "_exp10", "_expm1", "_log1p", "_sinh", "_cosh", "_tanh", "_asinh", "_acosh",
               "_atanh", "_cbrt", "_hypot", "___sincos_stret", "___sincospi_stret", "___exp10",
               "_sinf", "_cosf", "_tanf", "_expf", "_logf", "_atan2f", "_exp2f", "_asinf", "_acosf", "_atanf"]
ASSET_RE = re.compile(r'\b(hdri|texture|\w+_tex)\s*=\s*"([^"]+)"')
GEOM_INT = ("verts", "faces", "tris", "watertight", "boundary_edges", "non_manifold_edges", "components", "genus")
GEOM_FLT = ("volume", "surface_area")
SHORT = {"verts": "V", "faces": "F", "tris": "T", "watertight": "WT", "non_manifold_edges": "NM",
         "boundary_edges": "B", "genus": "g", "components": "C", "volume": "vol", "surface_area": "area"}


# ------------------------------------------------------------------ small helpers
def close(a, b, rtol, atol):
    return abs(a - b) <= atol + rtol * abs(b)


def reldiff(a, b):
    return abs(a - b) / max(abs(b), 1e-300) if a != b else 0.0


def _limit(mem_mb):
    def f():
        try:
            import resource
            lim = mem_mb << 20
            resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
        except Exception:
            pass  # macOS often refuses RLIMIT_AS; the timeout still applies
    return f


def spec_all(R):
    """The whole language spec: from Bob 0.1.10 `bob spec` prints the overview and `bob spec all` all of it."""
    s = R.run(["spec", "all"])
    return s if s["rc"] == 0 else R.run(["spec"])


class Runner:
    def __init__(self, args):
        self.bob = args.bob
        self.cwd = args.upstream
        self.timeout = args.timeout
        self.render_timeout = args.render_timeout
        self.mem = args.mem_mb
        # Bob 0.1.10 shortened `eval --json` (plain fields left out, numbers rounded); `--full` keeps every
        # field, exact, so a binary that has it is asked for it wherever --json is.
        probe = self.run(["eval", "--full", "-"], stdin="b = box(1, 1, 1)\n")
        self.full = probe["rc"] == 0 and '"verts":' in probe["out"]

    def run(self, argv, timeout=None, stdin=None):
        if getattr(self, "full", False) and argv[:1] == ["eval"] and "--json" in argv:
            argv = [("--full" if a == "--json" else a) for a in argv]
        t = time.perf_counter()
        try:
            p = subprocess.run([self.bob] + argv, cwd=self.cwd, capture_output=True, text=True, input=stdin,
                               timeout=timeout or self.timeout, preexec_fn=_limit(self.mem))
            return {"rc": p.returncode, "out": p.stdout, "err": p.stderr, "wall_ms": (time.perf_counter() - t) * 1000}
        except subprocess.TimeoutExpired:
            return {"rc": "timeout", "out": "", "err": "", "wall_ms": (time.perf_counter() - t) * 1000}
        except OSError as e:
            return {"rc": "oserror", "out": "", "err": str(e), "wall_ms": 0.0}

    def eval_json(self, path, extra=(), timeout=None):
        r = self.run(["eval", "--json", *extra, path], timeout)
        try:
            d = json.loads(r["out"])
            if not isinstance(d, dict):
                raise ValueError
        except Exception:
            d = {"ok": False, "crash": True, "error": f"exit {r['rc']}: {(r['err'] or r['out'])[-300:]}"}
        if not d.get("ok"):
            d.setdefault("crash", r["rc"] not in (0, 1))
        d["_rc"], d["_stderr"], d["_wall_ms"] = r["rc"], r["err"], r["wall_ms"]
        return d


# ------------------------------------------------------------------ PNG / y4m / GLB
def png_decode(path):
    """Returns (w, h, channels, bytes) with 8-bit samples (16-bit is reduced, palettes expanded)."""
    d = open(path, "rb").read()
    if d[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    i, idat, plte, trns = 8, [], None, None
    while i < len(d):
        n, typ = struct.unpack(">I4s", d[i:i + 8])
        body = d[i + 8:i + 8 + n]
        if typ == b"IHDR":
            w, h, depth, ctype, _, _, inter = struct.unpack(">IIBBBBB", body)
        elif typ == b"PLTE":
            plte = body
        elif typ == b"tRNS":
            trns = body
        elif typ == b"IDAT":
            idat.append(body)
        elif typ == b"IEND":
            break
        i += 12 + n
    if inter:
        raise ValueError("interlaced PNG not supported")
    ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    bpp_bits = ch * depth
    stride = (w * bpp_bits + 7) // 8
    bpp = max(1, bpp_bits // 8)
    raw = zlib.decompress(b"".join(idat))
    out = bytearray(stride * h)
    prev = bytearray(stride)
    pos = 0
    for y in range(h):
        f = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + stride])
        pos += 1 + stride
        if f == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 255
        elif f == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 255
        elif f == 3:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((a + prev[x]) >> 1)) & 255
        elif f == 4:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 255
        elif f != 0:
            raise ValueError(f"bad PNG filter {f}")
        out[y * stride:(y + 1) * stride] = line
        prev = line
    if depth == 16:
        out = out[0::2]
    elif depth < 8:
        px = bytearray()
        for y in range(h):
            row = out[y * stride:(y + 1) * stride]
            for x in range(w * ch):
                bit = x * depth
                v = (row[bit >> 3] >> (8 - depth - (bit & 7))) & ((1 << depth) - 1)
                px.append(v if ctype == 3 else v * 255 // ((1 << depth) - 1))
        out = px
    if ctype == 3:
        rgb = bytearray()
        for v in out:
            rgb += plte[3 * v:3 * v + 3]
        return w, h, 3, bytes(rgb)
    return w, h, ch, bytes(out)


def rgb_of(img):
    w, h, ch, px = img
    if ch == 3:
        return px
    if ch == 4:
        return bytes(b for i in range(0, len(px), 4) for b in px[i:i + 3])
    if ch == 1:
        return bytes(b for v in px for b in (v, v, v))
    return bytes(b for i in range(0, len(px), 2) for b in (px[i],) * 3)


def psnr(a, b):
    if a[:2] != b[:2]:
        return None, f"size {a[0]}x{a[1]} vs reference {b[0]}x{b[1]}"
    pa, pb = rgb_of(a), rgb_of(b)
    se = sum((x - y) * (x - y) for x, y in zip(pa, pb))
    mse = se / len(pa)
    return (math.inf if mse == 0 else 10 * math.log10(255 * 255 / mse)), f"mse={mse:.4f}"


def glb_normals_worst(path):
    """bench/fuzz.py check_normals: normals of a revolve about z lie in the plane through the axis
    and agree across a shared vertex unless a 30 degree crease separates them."""
    d = open(path, "rb").read()
    jl = struct.unpack_from("<I", d, 12)[0]
    j = json.loads(d[20:20 + jl])
    b = d[28 + jl:]

    def vec3(i):
        a = j["accessors"][i]
        v = j["bufferViews"][a["bufferView"]]
        o = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return [struct.unpack_from("<3f", b, o + 12 * k) for k in range(a["count"])]
    worst = 0.0
    for m in j["meshes"]:
        for pr in m["primitives"]:
            seen = {}
            for (x, y, z), n in zip(vec3(pr["attributes"]["POSITION"]), vec3(pr["attributes"]["NORMAL"])):
                r = math.hypot(x, z)
                if r > 1e-6:
                    worst = max(worst, abs(n[2] * x - n[0] * z) / r)
                key = (round(x, 5), round(y, 5), round(z, 5))
                for q in seen.setdefault(key, []):
                    c = sum(u * w for u, w in zip(n, q))
                    if 1e-6 < 1 - c < 1 - math.cos(math.radians(30)):
                        worst = max(worst, 1 - c)
                seen[key].append(n)
    return worst


# ------------------------------------------------------------------ references
def load_upstream_refs(up):
    refs = {"version": None, "spec": None, "tasks": {}, "tasks_bob_version": None}
    cli = open(os.path.join(up, "src", "cli.rt")).read()
    m = re.search(r'const VERSION: &str = "([^"]+)"', cli)
    refs["version"] = m.group(1) if m else None
    lang = open(os.path.join(up, "src", "lang.rt")).read()
    m = re.search(r'pub const SPEC: &str = r#"(.*?)"#;', lang, re.S)
    refs["spec"] = m.group(1) if m else None
    bj = os.path.join(up, "bench", "results", "blender.json")
    if os.path.exists(bj):
        d = json.load(open(bj))
        refs["tasks_bob_version"] = d.get("machine", {}).get("bob_version")
        for t in d.get("tasks", []):
            refs["tasks"][f"bench/tasks/{t['task']}.pipe"] = {
                "part": t["part"], "self": t.get("bob_self"), "glb": t.get("check", {}).get("bob"),
                "pipe_sha256": t.get("pipe_sha256")}
    return refs


def load_captured(ref_dir):
    if not ref_dir:
        return None
    p = os.path.join(ref_dir, "reference.json")
    if not os.path.exists(p):
        sys.exit(f"verify: no reference.json in {ref_dir}")
    d = json.load(open(p))
    d["_dir"] = ref_dir
    return d


def src_path(up, rel):
    return os.path.join(REPO, rel) if rel.startswith("verify/") else os.path.join(up, rel)


def discover(up, only):
    files = []
    for p in sorted(glob.glob(os.path.join(EXTRA_DIR, "*.pipe"))):
        rel = os.path.relpath(p, REPO)
        if not only or any(fnmatch.fnmatch(rel, o) for o in only):
            files.append(("extra", rel))
    for group, pat in GROUPS:
        for p in sorted(glob.glob(os.path.join(up, pat))):
            rel = os.path.relpath(p, up)
            if only and not any(fnmatch.fnmatch(rel, o) for o in only):
                continue
            files.append((group, rel))
    return files


def check_line(src):
    m = re.search(r"^# check: (\S+) (\S+)", src, re.M)
    return (m.group(1), m.group(2)) if m else None


def missing_assets(up, src, rel=""):
    """Asset paths that resolve neither from the upstream root nor from the script's folder."""
    here = os.path.join(up, os.path.dirname(rel))
    return sorted({p for _, p in ASSET_RE.findall(src)
                   if not os.path.exists(os.path.join(up, p)) and not os.path.exists(os.path.join(here, p))})


def steps_alias(up, rel):
    """bench/steps/<part>_<k>.pipe whose body equals bench/tasks/<part>.pipe shares its reference."""
    m = re.match(r"bench/steps/(.+)_\d+\.pipe$", rel)
    if not m:
        return None
    t = f"bench/tasks/{m.group(1)}.pipe"
    tp = os.path.join(up, t)
    body = lambda p: [l for l in open(p).read().splitlines() if l.strip() and not l.startswith("#")]
    return t if os.path.exists(tp) and body(os.path.join(up, rel)) == body(tp) else None


# ------------------------------------------------------------------ checks
def C(name, status, detail="", diff=None):
    """diff: max relative float difference against a numeric reference (None: no numeric reference)."""
    d = {"check": name, "status": status, "detail": detail}
    if diff is not None:
        d["diff"] = diff
    return d


def last_name(src):
    name = None
    for line in src.splitlines():
        m = re.match(r"^([A-Za-z][A-Za-z0-9_]*)\s*=", line)
        if m:
            name = m.group(1)
    return name


def fuzz_checks(b, only=None):
    """bench/fuzz.py check() with no Sculta: crash, wt, iu, id, inv_t, inv_r."""
    fails = []

    def want(kind, part):
        return only is None or (only[0] == kind and (only[1] is None or only[1] == part))
    if not b.get("ok"):
        if want("crash", "*"):  # Sculta is assumed to succeed (tests.sh expects every case to pass)
            fails.append(("crash", "*", str(b.get("error"))[:200]))
        return fails
    bp = b.get("parts", {})
    for name, p in bp.items():
        if want("wt", name) and (not p["watertight"] or p.get("non_manifold_edges", 0) or p.get("boundary_edges", 0)):
            fails.append(("wt", name, f"watertight={p['watertight']} nm={p.get('non_manifold_edges')} b={p.get('boundary_edges')}"))
    for sfx in ("", "_t", "_r"):
        g = lambda k: bp.get(k + sfx, {}).get("volume")
        vA, vB, vU, vI, vD = g("A"), g("B"), g("U"), g("I"), g("D")
        if vA is None or vB is None:
            continue
        scale = abs(vA) + abs(vB) + 1e-300
        if vU is not None and vI is not None and want("iu", "U" + sfx) and abs(vU + vI - vA - vB) > VOL_TOL_IDENT * scale:
            fails.append(("iu", "U" + sfx, f"U+I={vU + vI:.8g} A+B={vA + vB:.8g}"))
        if vD is not None and vI is not None and want("id", "D" + sfx) and abs(vD - (vA - vI)) > VOL_TOL_IDENT * scale:
            fails.append(("id", "D" + sfx, f"D={vD:.8g} A-I={vA - vI:.8g}"))
    for name, p in bp.items():
        if "_" in name:
            continue
        for sfx, kind in (("_t", "inv_t"), ("_r", "inv_r")):
            q = bp.get(name + sfx)
            if q is None or not want(kind, name):
                continue
            dv = abs(p["volume"] - q["volume"]) / max(abs(p["volume"]), abs(q["volume"]), 1e-300)
            if (p["genus"], p["components"], p["watertight"]) != (q["genus"], q["components"], q["watertight"]) or dv > VOL_TOL_INV:
                fails.append((kind, name, f"g {p['genus']}/{q['genus']} c {p['components']}/{q['components']} "
                                          f"wt {p['watertight']}/{q['watertight']} v {p['volume']:.8g}/{q['volume']:.8g}"))
    return fails


def run_check_line(R, kind, part, src, tmp, base):
    """Returns a list of check results for a '# check:' line (bench/fuzz.py check_file)."""
    label = f"check:{kind} {part}"
    if kind == "error":
        # bad input must end in a clean error: exit 1 with a message, never a crash, hang or success
        path = os.path.join(tmp, "case.obj" if part == "inspect" else "case.pipe")
        open(path, "w").write(src)
        if part == "inspect":
            r = R.run(["inspect", path])
        elif part == "render":
            r = R.run(["eval", "--render", path + ".png", "--json", path], R.render_timeout)
        else:
            r = R.run(["eval", "--json", path])
        msg = (r["err"] + r["out"]).strip()
        ok = r["rc"] == 1 and bool(msg)
        return [C(label, "pass" if ok else "fail", f"exit {r['rc']}: {msg[-160:]}")]
    if kind == "renders":
        path = os.path.join(tmp, "case.pipe")
        open(path, "w").write(src)
        r = R.run(["eval", "--render", path + ".png", "--json", path], R.render_timeout)
        return [C(label, "pass" if r["rc"] == 0 else "fail", f"exit {r['rc']}: {(r['err'] + r['out']).strip()[-160:]}")]
    if kind in ("y4m", "luma"):
        path = os.path.join(tmp, "a.pipe")
        open(path, "w").write(src)
        r = R.run(["render", "-q", "--out", path + ".y4m", path], R.render_timeout)
        raw = open(path + ".y4m", "rb").read() if os.path.exists(path + ".y4m") else b""
        if kind == "y4m":
            ok = r["rc"] == 0 and len(raw) == int(part)
            return [C(label, "pass" if ok else "fail", f"exit {r['rc']}, {len(raw)} bytes (want {part})")]
        lo, hi = (int(x) for x in part.split(".."))
        m = re.match(rb"YUV4MPEG2 W(\d+) H(\d+) [^\n]*\nFRAME\n", raw)
        if r["rc"] != 0 or not m:
            return [C(label, "fail", f"exit {r['rc']}: {(r['err'] + r['out']).strip()[-160:]}")]
        n = int(m.group(1)) * int(m.group(2))
        ys = raw[m.end():m.end() + n]
        ok = len(ys) == n and lo <= min(ys) and max(ys) <= hi
        return [C(label, "pass" if ok else "fail", f"Y in {min(ys) if ys else -1}..{max(ys) if ys else -1}, want {lo}..{hi}")]
    if kind == "normals":
        path = os.path.join(tmp, "case.pipe")
        open(path, "w").write(src)
        r = R.run(["eval", "--out", path + ".glb", path])
        if r["rc"] != 0:
            return [C(label, "fail", f"exit {r['rc']}: {r['err'][-160:]}")]
        w = glb_normals_worst(path + ".glb")
        return [C(label, "pass" if w < 3e-3 else "fail", f"worst normal error {w:.2e} (limit 3e-3)")]
    if kind == "warns":
        # Bob 1.0 puts warnings in the JSON's "warnings" list instead of on stderr.
        n = [l for l in base.get("_stderr", "").splitlines() if "almost touch" in l] \
            or [w for w in base.get("warnings") or [] if "almost touch" in w]
        ok = base.get("_rc") == 0 and len(n) == int(part)
        return [C(label, "pass" if ok else "fail", f"exit {base.get('_rc')}, {len(n)} near-miss warning(s), want {part}")]
    # geometry kinds: all / crash / wt / sculta / iu / id / inv_t / inv_r
    out = []
    if kind == "sculta":
        out.append(C(label, "noref", "needs Sculta (reference engine, not available); Bob-only checks below"))
        fails = fuzz_checks(base, only=("crash", None)) + fuzz_checks(base, only=("wt", part))
        out.append(C("crash+wt " + part, "fail" if fails else "pass", "; ".join(f"{k} {p}: {d}" for k, p, d in fails)))
        return out
    only = None if kind == "all" else (kind, part if kind != "crash" else None)
    fails = fuzz_checks(base, only=only)
    detail = "; ".join(f"{k} {p}: {d}" for k, p, d in fails)
    if kind == "all":
        detail = (detail + "; " if detail else "") + "Sculta volume/genus comparison skipped (no Sculta)"
    out.append(C(label, "fail" if fails else "pass", detail))
    return out


def compare_parts(got, want, rtol, atol, label):
    """Every geometry field of every part, captured eval JSON vs this run."""
    res = []
    gp, wp = got.get("parts", {}), want.get("parts", {})
    if set(gp) != set(wp):
        res.append(C(label + " parts", "fail", f"parts {sorted(gp)} vs reference {sorted(wp)}"))
    for name in sorted(set(gp) & set(wp)):
        a, b = gp[name], wp[name]
        diffs = []
        for k in GEOM_INT:
            if k in b and a.get(k) != b[k]:
                diffs.append(f"{SHORT[k]} {a.get(k)}!={b[k]}")
        worst = 0.0
        for k in GEOM_FLT:
            if k in b:
                worst = max(worst, reldiff(a.get(k, math.nan), b[k]))
                if not close(a.get(k, math.nan), b[k], rtol, atol):
                    diffs.append(f"{SHORT[k]} {a.get(k)!r} vs {b[k]!r} (rel {reldiff(a.get(k, 0), b[k]):.2e})")
        scale = max([1.0] + [abs(x) for x in b.get("bbox_min", []) + b.get("bbox_max", [])])
        for k in ("bbox_min", "bbox_max"):
            for i, (x, y) in enumerate(zip(a.get(k, []), b.get(k, []))):
                worst = max(worst, abs(x - y) / scale)
                if not close(x, y, 0, atol + rtol * scale):
                    diffs.append(f"{k}[{i}] {x!r} vs {y!r}")
        res.append(C(f"{label} {name}", "fail" if diffs else "pass",
                     "; ".join(diffs) if diffs else f"all fields equal, max rel float diff {worst:.1e}", diff=worst))
    return res


def compare_task(got, ref, rtol, atol, ref_version):
    """bench/tasks vs blender.json: bob_self (Bob's own JSON) and check.bob (Bob's GLB read back in
    Blender: welded verts and triangle faces, float32 bbox size)."""
    res = []
    part = ref["part"]
    p = got.get("parts", {}).get(part)
    tag = f" [ref: {ref_version}]"
    if not p:
        return [C(f"task {part}", "fail", f"part '{part}' missing: {got.get('error', '')[:160]}")]
    s = ref.get("self") or {}
    diffs = [f"{SHORT[k]} {p.get(k)}!={s[k]}" for k in ("watertight", "components", "genus") if k in s and p.get(k) != s[k]]
    if "volume" in s and not close(p["volume"], s["volume"], rtol, atol):
        diffs.append(f"vol {p['volume']!r} vs {s['volume']!r} (rel {reldiff(p['volume'], s['volume']):.2e})")
    res.append(C("blender.json bob_self", "fail" if diffs else "pass",
                 ("; ".join(diffs) if diffs else f"wt/C/g equal, vol rel diff {reldiff(p['volume'], s.get('volume', p['volume'])):.1e}") + tag,
                 diff=reldiff(p["volume"], s["volume"]) if "volume" in s else None))
    g = ref.get("glb") or {}
    if g.get("bbox_size"):
        size = [hi - lo for lo, hi in zip(p["bbox_min"], p["bbox_max"])]
        bad = [i for i, (x, y) in enumerate(zip(size, g["bbox_size"])) if not close(x, y, max(rtol, 1e-6), 1e-6)]
        res.append(C("blender.json bbox size", "fail" if bad else "pass",
                     f"{[round(x, 7) for x in size]} vs {[round(y, 7) for y in g['bbox_size']]} (float32 ref)" + tag))
    if "verts" in g:
        same = p.get("verts") == g["verts"] and p.get("tris") == g["faces"]
        res.append(C("blender.json V/T (soft)", "pass" if same else "soft",
                     f"V {p.get('verts')} vs {g['verts']}, T {p.get('tris')} vs {g['faces']} (Blender-welded GLB; informative)" + tag))
    return res


def float_hex(x):
    return float(x).hex() if isinstance(x, (int, float)) else repr(x)


def compare_extra(got, rel):
    """verify/extra/expected.json: bit-exact, no tolerance (ints equal, floats identical doubles)."""
    exp = json.load(open(os.path.join(EXTRA_DIR, "expected.json")))
    e = exp["files"].get(os.path.basename(rel))
    if e is None:
        return [C("extra expected", "noref", "not in verify/extra/expected.json")]
    if not got.get("ok"):
        return [C("extra bit-exact", "fail", f"eval failed: {str(got.get('error'))[:160]}")]
    res = []
    for part, want in e["parts"].items():
        p = got.get("parts", {}).get(part)
        if p is None:
            res.append(C(f"extra bit-exact {part}", "fail", "part missing"))
            continue
        diffs, worst = [], 0.0
        for k, v in want.items():
            a = p.get(k)
            if isinstance(v, float) or k in GEOM_FLT:
                if not (isinstance(a, (int, float)) and float(a) == float(v)):
                    worst = max(worst, reldiff(float(a), float(v)) if isinstance(a, (int, float)) else math.inf)
                    diffs.append(f"{SHORT.get(k, k)} {a!r} ({float_hex(a)}) vs {v!r} ({float_hex(v)}), rel {worst:.2e}")
            elif a != v:
                diffs.append(f"{SHORT.get(k, k)} {a!r} vs {v!r}")
                worst = math.inf
        res.append(C(f"extra bit-exact {part}", "fail" if diffs else "pass",
                     "; ".join(diffs) if diffs else f"{len(want)} fields bit-identical [ref: {exp.get('bob_version')}, issue #34]",
                     diff=0.0 if not diffs else worst))
    return res


def libm_check(args):
    if args.no_libm_check:
        return C("libm leak (nm -u)", "skip", "disabled with --no-libm-check")
    nm = shutil.which("nm")
    if not nm:
        return C("libm leak (nm -u)", "skip", "nm not found on PATH (install Xcode command line tools)")
    p = subprocess.run([nm, "-u", args.bob], capture_output=True, text=True)
    if p.returncode != 0:
        return C("libm leak (nm -u)", "skip", f"nm -u failed: {p.stderr.strip()[:160]}")
    und = {l.strip().split()[-1] for l in p.stdout.splitlines() if l.strip()}
    allow = set(args.libm_allow or [])
    hit = [s for s in LIBM_BANNED if s in und and s not in allow]
    return C("libm leak (nm -u)", "fail" if hit else "pass",
             ("undefined libm symbols: " + " ".join(hit)) if hit else f"none of {len(LIBM_BANNED)} libm symbols imported"
             + (f" (allowed: {' '.join(sorted(allow))})" if allow else ""))


def render_checks(R, rel, src, tmp, up, args, captured):
    res = []
    if rel == "docs/render_compare/scene.pipe":
        ref = os.path.join(up, "docs", "render_compare", "bob_raw.png")
        png = os.path.join(tmp, "render.png")
        r = R.run(["eval", "--json", "--render", png, src_path(up, rel)], R.render_timeout)
        if r["rc"] != 0 or not os.path.exists(png):
            res.append(C("render vs bob_raw.png", "fail", f"exit {r['rc']}: {r['err'][-160:]}"))
        else:
            v, d = psnr(png_decode(png), png_decode(ref))
            st = "fail" if v is None or v < args.psnr_min else "pass"
            res.append(C("render vs bob_raw.png", st, f"PSNR {v if v is None else round(v, 2)} dB (min {args.psnr_min}) {d}; "
                                                     "ref made by an older upstream build"))
            keep(png, args, rel, "render")
    if rel == "examples/furnace_test.pipe":
        png = os.path.join(tmp, "furnace.png")
        r = R.run(["eval", "--json", "--render", png, src_path(up, rel)], R.render_timeout)
        if r["rc"] != 0 or not os.path.exists(png):
            res.append(C("white furnace", "fail", f"exit {r['rc']}: {r['err'][-160:]}"))
        else:
            px = rgb_of(png_decode(png))
            mean = sum(px) / len(px)
            dev = sum(1 for v in px if abs(v - 188) > args.furnace_tol * 4) / len(px)
            st = "pass" if abs(mean - 188) <= args.furnace_tol and dev < 0.01 else "fail"
            res.append(C("white furnace", st, f"mean sRGB {mean:.2f} (want 188 +-{args.furnace_tol}), min {min(px)} max {max(px)}, "
                                              f"{dev * 100:.2f}% of samples off by >{args.furnace_tol * 4}"))
            keep(png, args, rel, "furnace")
    if args.determinism and "render(" in src:
        pa, pb = os.path.join(tmp, "det_a.png"), os.path.join(tmp, "det_b.png")
        cmd = ["eval", "--json", "--size", args.det_size, "--spp", str(args.det_spp), "--frames", "1", "--render"]
        ra = R.run(cmd + [pa, src_path(up, rel)], R.render_timeout)
        rb = R.run(cmd + [pb, src_path(up, rel)], R.render_timeout)
        if ra["rc"] != 0 or rb["rc"] != 0 or not (os.path.exists(pa) and os.path.exists(pb)):
            res.append(C("determinism", "skip" if missing_assets(up, src, rel) else "fail", f"exit {ra['rc']}/{rb['rc']}: {(ra['err'] or rb['err'])[-140:]}"))
        else:
            a, b = open(pa, "rb").read(), open(pb, "rb").read()
            if a == b:
                res.append(C("determinism", "pass", f"two {args.det_size} spp={args.det_spp} renders byte-identical"))
            else:
                v, d = psnr(png_decode(pa), png_decode(pb))
                res.append(C("determinism", "fail", f"two renders differ: PSNR {v:.2f} dB {d}"))
    if args.render_smoke:
        png = os.path.join(tmp, "smoke.png")
        r = R.run(["eval", "--json", "--render", png, "--size", args.smoke_size, "--spp", str(args.smoke_spp),
                   "--frames", "1", src_path(up, rel)], R.render_timeout)
        if r["rc"] != 0 or not os.path.exists(png):
            # A picture named through a variable (`_T + "x.hdr"`) escapes ASSET_RE; Bob names it when it fails.
            unread = [p for p in re.findall(r"can't read the picture (\S+)", r["err"]) if not os.path.exists(os.path.join(up, p))]
            res.append(C("smoke render", "fail" if not (missing_assets(up, src, rel) or unread) else "skip",
                         f"exit {r['rc']}: {r['err'][-160:]}"))
        else:
            img = png_decode(png)
            refp = captured and os.path.join(captured["_dir"], "renders", rel.replace("/", "__") + ".png")
            if refp and os.path.exists(refp):
                v, d = psnr(img, png_decode(refp))
                st = "fail" if v is None or v < args.smoke_psnr_min else "pass"
                res.append(C("smoke render PSNR", st, f"PSNR {v if v is None else round(v, 2)} dB (min {args.smoke_psnr_min}) {d}"))
            else:
                px = rgb_of(img)
                res.append(C("smoke render", "noref", f"{img[0]}x{img[1]} ok, mean {sum(px) / len(px):.1f}; no reference image"))
            keep(png, args, rel, "smoke")
    return res


def keep(png, args, rel, kind):
    d = os.path.join(args.out, "renders")
    os.makedirs(d, exist_ok=True)
    shutil.copy(png, os.path.join(d, rel.replace("/", "__") + f".{kind}.png"))


def cli_checks(R, args):
    """The CLI forms release.yml and the MCP server (tools/mcp/bob-mcp.py) use: script on stdin ("-"),
    --out .glb/.stl/.obj, --scene, --render with --size/--spp/--frames, `render --out .gif`, inspect."""
    out = []
    tmp = os.path.join(args.out, "tmp", "_cli")
    os.makedirs(tmp, exist_ok=True)
    sm = R.run(["eval", "--json", "-"], stdin="b = box(1, 1, 1)\n")
    out.append(C("cli: eval --json - (stdin, release.yml)", "pass" if '"watertight":true' in sm["out"] else "fail", sm["out"].strip()[:100]))
    task = os.path.join(args.upstream, "bench", "tasks", "knob.pipe")
    f = {e: os.path.join(tmp, "knob." + e) for e in ("glb", "stl", "obj")}
    d = R.eval_json(task, ["--out", f["glb"], "--out", f["stl"], "--out", f["obj"]])
    ok = d.get("ok") and all(os.path.exists(x) and os.path.getsize(x) > 0 for x in f.values())
    out.append(C("cli: eval --json --out .glb --out .stl --out .obj", "pass" if ok else "fail",
                 f"written={d.get('written')} {str(d.get('error') or '')[:100]}"))
    if ok:
        part = d["parts"][last_name(open(task).read())]
        for e in ("stl", "obj"):
            r = R.run(["inspect", f[e]])
            m = re.search(r"WT=(\S+) .*? g=(\d+) vol=([-\d.]+)", r["out"])
            good = r["rc"] == 0 and m and m.group(1) == "ok" and abs(float(m.group(3)) - part["volume"]) <= 1.5e-3 + 1e-4 * abs(part["volume"])
            out.append(C(f"cli: inspect {e} round trip", "pass" if good else "fail",
                         f"{r['out'].strip()[:120]} (eval vol {part['volume']:.4f})"))
        cg = subprocess.run([sys.executable, "-I", os.path.join(args.upstream, "bench", "check_glb.py"), f["glb"]],
                            capture_output=True, text=True)
        out.append(C("cli: GLB structure (bench/check_glb.py)", "pass" if cg.returncode == 0 else "fail",
                     (cg.stdout.strip().splitlines() or [""])[-1][-160:]))
    sc = os.path.join(args.upstream, "examples", "threejs_scene.pipe")
    g = os.path.join(tmp, "scene.glb")
    d = R.eval_json(sc, ["--scene", "--out", g])
    ok = d.get("ok") and os.path.exists(g)
    if ok:
        cg = subprocess.run([sys.executable, "-I", os.path.join(args.upstream, "bench", "check_glb.py"), g], capture_output=True, text=True)
        ok = cg.returncode == 0
    out.append(C("cli: eval --scene --out scene.glb (+check_glb)", "pass" if ok else "fail", str(d.get("error") or "")[:120]))
    png = os.path.join(tmp, "s.png")
    r = R.run(["eval", "--json", "--render", png, "--size", "32x24", "--spp", "2", "--frames", "1", "-"],
              R.render_timeout, stdin="b = box(1, 1, 1) | mat(color=(0.8, 0.2, 0.1))\n")
    try:
        img = png_decode(png)
        good = r["rc"] == 0 and img[:2] == (32, 24)
        det = f"{img[0]}x{img[1]}, mean {sum(rgb_of(img)) / (img[0] * img[1] * 3):.1f}"
    except Exception as e:
        good, det = False, f"exit {r['rc']}: {e} {r['err'][-100:]}"
    out.append(C("cli: eval --render x.png --size --spp --frames, stdin", "pass" if good else "fail", det))
    gif = os.path.join(tmp, "a.gif")
    r = R.run(["render", "-q", "--out", gif, "--size", "24x16", "--spp", "1", "--frames", "2",
               os.path.join(args.upstream, "examples", "animation.pipe")], R.render_timeout)
    good = r["rc"] == 0 and os.path.exists(gif) and open(gif, "rb").read(6) in (b"GIF89a", b"GIF87a")
    out.append(C("cli: render --out .gif --frames 2", "pass" if good else "fail", f"exit {r['rc']} {r['err'][-100:]}"))
    return out


# ------------------------------------------------------------------ one file
def verify_file(R, args, refs, captured, group, rel):
    up = args.upstream
    path = src_path(up, rel)
    src = open(path).read()
    tmp = os.path.join(args.out, "tmp", rel.replace("/", "__"))
    os.makedirs(tmp, exist_ok=True)
    cl = check_line(src)
    assets = missing_assets(up, src, rel)
    res = {"file": rel, "group": group, "checks": [], "missing_assets": assets}
    is_obj = cl == ("error", "inspect")
    base = None if is_obj else R.eval_json(path)
    if base is not None:
        res["eval"] = {"ok": base.get("ok"), "error": base.get("error"), "wall_ms": round(base["_wall_ms"], 3),
                       "elapsed_ms": base.get("elapsed_ms"), "parts": base.get("parts")}
    ck = res["checks"]
    expects_error = cl is not None and cl[0] == "error"
    if base is not None and not base.get("ok") and not expects_error:
        if assets:
            ck.append(C("eval", "skip", f"needs missing asset(s) {', '.join(assets)}: {str(base.get('error'))[:160]}"))
        elif group not in ("cases", "regress"):
            ck.append(C("eval", "fail", str(base.get("error"))[:200]))
    if cl:
        ck += run_check_line(R, cl[0], cl[1], src, tmp, base or {})
        if rel.endswith("20_nested_comprehension.pipe") and base and base.get("ok"):
            c = base["parts"].get("p", {}).get("components")
            ck.append(C("comment: p has 7 components", "pass" if c == 7 else "fail", f"components={c}"))
    tref = refs["tasks"].get(rel) or refs["tasks"].get(steps_alias(up, rel) or "")
    if tref and base is not None:
        if group == "tasks" and hashlib.sha256(src.encode()).hexdigest() != tref.get("pipe_sha256"):
            ck.append(C("blender.json pipe_sha256", "soft", "task script changed since blender.json was written"))
        ck += compare_task(base, tref, args.rtol, args.atol, refs["tasks_bob_version"])
    if group == "extra" and base is not None:
        ck += compare_extra(base, rel)
    if captured:
        cref = captured.get("files", {}).get(rel)
        if cref is None:
            ck.append(C("captured ref", "noref", "file not in captured reference"))
        elif is_obj:
            pass
        elif cref.get("ok") != (base or {}).get("ok"):
            ck.append(C("captured ref ok", "fail", f"ok={base.get('ok')} vs reference ok={cref.get('ok')}: "
                                                   f"{str(base.get('error') or cref.get('error'))[:160]}"))
        elif cref.get("ok"):
            ck += compare_parts(base, cref, args.rtol, args.atol, "captured")
            ck += compare_obj(R, args, rel, cref, tmp)
        else:
            same = cref.get("error") == base.get("error")
            ck.append(C("captured ref error", "pass" if same else "soft", f"{base.get('error')!r} vs {cref.get('error')!r}"[:240]))
    if not args.no_render and (expects_error is False):
        ck += render_checks(R, rel, src, tmp, up, args, captured)
    if not any(c["status"] in ("pass", "fail") for c in ck if c["check"] != "determinism"):
        if base is not None and base.get("ok"):
            ck.append(C("eval", "noref", f"ran ok ({len(base.get('parts', {}))} parts); no geometry reference"))
    st = [c["status"] for c in ck if c["check"] != "determinism" or c["status"] == "fail"]
    failed = "fail" in st
    if group == "regress":
        res["status"] = "XFAIL" if failed else "XPASS"
    elif failed:
        res["status"] = "FAIL"
    elif "pass" in st:
        res["status"] = "PASS"
    elif "skip" in st:
        res["status"] = "SKIP"
    else:
        res["status"] = "NOREF"
    if not args.keep_tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    return res


# ------------------------------------------------------------------ capture / inventory
def obj_export(R, rel, path_out, up):
    """Every part (--scene) as OBJ: Bob writes f64 vertices in shortest round-trip form, so the
    file is lossless. Returns the run result."""
    return R.run(["eval", "--json", "--scene", "--out", path_out, src_path(up, rel)])


def capture_obj(R, args, rel):
    tmpd = os.path.join(args.capture, "tmp")
    os.makedirs(tmpd, exist_ok=True)
    o = os.path.join(tmpd, rel.replace("/", "__") + ".obj")
    r = obj_export(R, rel, o, args.upstream)
    if r["rc"] != 0 or not os.path.exists(o):
        return {"obj_error": f"exit {r['rc']}: {r['err'][-160:]}"}
    b = open(o, "rb").read()
    os.unlink(o)
    e = {"obj_sha256": hashlib.sha256(b).hexdigest(), "obj_bytes": len(b)}
    z = gzip.compress(b, 9, mtime=0)
    if len(z) <= args.obj_store_max_kb * 1024:
        e["obj_gz"] = os.path.join("objs", rel + ".obj.gz")
        dst = os.path.join(args.capture, e["obj_gz"])
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, "wb").write(z)
    else:
        e["obj_head"] = obj_head(b.decode(), args.obj_head)
    return e


def obj_head(text, n):
    """The object lines and the first n vertex lines (enough to locate an early difference)."""
    out, k = [], 0
    for line in text.splitlines():
        if line.startswith("o "):
            out.append(line)
        elif line.startswith("v "):
            if k < n:
                out.append(line)
            k += 1
    return out


def ord64(x):
    i = struct.unpack("<q", struct.pack("<d", x))[0]
    return i if i >= 0 else -(1 << 63) - i


def ulps(a, b):
    return abs(ord64(a) - ord64(b))


def obj_first_diff(got, want, partial=False):
    """First differing line of two OBJ texts, located by object name and vertex/face index;
    plus how many vertex lines differ and by how many ulp at most (when the layouts agree)."""
    gl, wl = got.splitlines(), want if isinstance(want, list) else want.splitlines()
    if partial:  # want holds only 'o' lines and the first vertices
        gl = obj_head("\n".join(gl), sum(1 for l in wl if l.startswith("v ")))
    obj, vi, fi, first, nv, worst = "-", 0, 0, None, 0, 0
    for n, (a, b) in enumerate(zip(gl, wl), 1):
        if a.startswith("o "):
            obj, vi, fi = a[2:], 0, 0
        if a != b:
            if a.startswith("v ") and b.startswith("v "):
                xa, xb = [float(t) for t in a.split()[1:]], [float(t) for t in b.split()[1:]]
                u = max(ulps(x, y) for x, y in zip(xa, xb))
                worst, nv = max(worst, u), nv + 1
                if first is None:
                    first = f"object '{obj}' vertex {vi} (line {n}): {a[2:]} vs {b[2:]}, {u} ulp"
            elif first is None:
                first = f"object '{obj}' line {n}: {a[:80]!r} vs {b[:80]!r}"
                break  # layouts diverge: later lines are not comparable
        if a.startswith("v "):
            vi += 1
        elif a.startswith("f "):
            fi += 1
    if first is None and len(gl) != len(wl) and not partial:
        first = f"{len(gl)} lines vs {len(wl)} in the reference"
    return first, nv, worst


def compare_obj(R, args, rel, cref, tmp):
    """Captured OBJ: sha first; on a mismatch the first differing vertex and the ulp distance."""
    if "obj_sha256" not in cref:
        return [C("captured OBJ", "noref", "reference has no OBJ (older capture or --no-obj)")]
    o = os.path.join(tmp, "got.obj")
    r = obj_export(R, rel, o, args.upstream)
    if r["rc"] != 0 or not os.path.exists(o):
        return [C("captured OBJ", "fail", f"OBJ export failed: exit {r['rc']}: {r['err'][-160:]}")]
    b = open(o, "rb").read()
    if hashlib.sha256(b).hexdigest() == cref["obj_sha256"]:
        return [C("captured OBJ", "pass", f"every vertex and face bit-identical ({len(b)} bytes, sha256 match)", diff=0.0)]
    if cref.get("obj_gz"):
        want, partial = gzip.decompress(open(os.path.join(args._ref_dir, cref["obj_gz"]), "rb").read()).decode(), False
    elif cref.get("obj_head"):
        want, partial = cref["obj_head"], True
    else:
        return [C("captured OBJ", "fail", "sha256 differs; reference keeps no OBJ text to locate the difference")]
    first, nv, worst = obj_first_diff(b.decode(), want, partial)
    return [C("captured OBJ", "fail", f"sha256 differs ({len(b)} vs {cref.get('obj_bytes')} bytes); first: {first or 'beyond the stored head'}; "
                                     f"{nv} vertex line(s) differ{' in the stored head' if partial else ''}, max {worst} ulp",
              diff=math.inf)]


def math_probe_check(args):
    probe = os.path.join(args.ref, "math_probe.json") if args.ref else None
    if not probe or not os.path.exists(probe):
        return None
    tool = os.path.join(REPO, "verify", "ci", "math_probe.py")
    if not os.path.exists(tool):
        return C("math probe", "skip", "verify/ci/math_probe.py not found")
    p = subprocess.run([sys.executable, "-I", tool, "check", "--bob", args.bob, "--ref", probe], capture_output=True, text=True)
    lines = (p.stdout + p.stderr).strip().splitlines()
    diffs = [l for l in lines if l.startswith("DIFF")]
    return C("math probe (verify/ci/math_probe.py check)", "pass" if p.returncode == 0 else "fail",
             (lines[-1] if lines else f"exit {p.returncode}") + ("; " + "; ".join(diffs[:3]) if diffs else ""))


def capture(R, args, files):
    """Record this binary's eval JSON (and optional smoke renders) as a reference directory."""
    os.makedirs(os.path.join(args.capture, "renders"), exist_ok=True)
    v = R.run(["version"])
    data = {"bob_version": v["out"].strip(), "bob_sha256": hashlib.sha256(open(args.bob, "rb").read()).hexdigest(),
            "platform": f"{os.uname().sysname} {os.uname().machine}", "date": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "upstream_ref": open(os.path.join(REPO, "UPSTREAM_REF")).read().strip() if os.path.exists(os.path.join(REPO, "UPSTREAM_REF")) else None,
            "smoke": {"size": args.smoke_size, "spp": args.smoke_spp} if args.render_smoke else None,
            "spec_sha256": hashlib.sha256(spec_all(R)["out"].encode()).hexdigest(), "files": {}}

    def one(item):
        group, rel = item
        src = open(src_path(args.upstream, rel)).read()
        if check_line(src) == ("error", "inspect"):
            return rel, None
        d = R.eval_json(src_path(args.upstream, rel))
        e = {"ok": d.get("ok"), "error": d.get("error"), "parts": d.get("parts"), "log": d.get("log")}
        if d.get("ok") and not args.no_obj:
            e.update(capture_obj(R, args, rel))
        if args.render_smoke and d.get("ok") and check_line(src) is None:
            png = os.path.join(args.capture, "renders", rel.replace("/", "__") + ".png")
            R.run(["eval", "--json", "--render", png, "--size", args.smoke_size, "--spp", str(args.smoke_spp),
                   "--frames", "1", src_path(args.upstream, rel)], R.render_timeout)
        return rel, e
    data["obj"] = None if args.no_obj else {"store_max_kb": args.obj_store_max_kb, "head_lines": args.obj_head}
    with ThreadPoolExecutor(args.jobs) as ex:
        for rel, e in ex.map(one, files):
            if e is not None:
                data["files"][rel] = e
                print(f"{'ok ' if e['ok'] else 'ERR'} {rel}")
    shutil.rmtree(os.path.join(args.capture, "tmp"), ignore_errors=True)
    json.dump(data, open(os.path.join(args.capture, "reference.json"), "w"), indent=1, sort_keys=True)
    fs = data["files"].values()
    raw = sum(e.get("obj_bytes", 0) for e in fs)
    gz = sum(os.path.getsize(os.path.join(args.capture, e["obj_gz"])) for e in fs if e.get("obj_gz"))
    print(f"wrote {args.capture}/reference.json ({len(data['files'])} files, {data['bob_version']}, {data['platform']})")
    if not args.no_obj:
        print(f"OBJ: {sum(1 for e in fs if e.get('obj_sha256'))} files, {raw / 1e6:.1f} MB raw; "
              f"{sum(1 for e in fs if e.get('obj_gz'))} stored gzipped ({gz / 1e6:.1f} MB), "
              f"{sum(1 for e in fs if e.get('obj_head'))} too big (sha + first {args.obj_head} v lines only)")
    return 0


def inventory(args, files, refs):
    up = args.upstream
    rows = []
    for group, rel in files:
        src = open(src_path(up, rel)).read()
        cl = check_line(src)
        assets = [p for _, p in ASSET_RE.findall(src)]
        geo, other = "none", []
        if rel in refs["tasks"]:
            geo = f"blender.json ({refs['tasks_bob_version']}): WT C g vol bbox-size; V/T Blender-welded (soft)"
        elif steps_alias(up, rel):
            geo = f"same script as {steps_alias(up, rel)} -> blender.json"
        if cl:
            k, p = cl
            other.append({"all": "check: all * (wt + identities/invariance; Sculta part missing)",
                          "sculta": f"check: sculta {p} (Sculta missing; wt/crash only)",
                          "error": f"check: error {p} (expected clean error)"}.get(k, f"check: {k} {p}"))
            if rel.endswith("20_nested_comprehension.pipe"):
                other.append("comment: p has 7 components")
        if group == "regress":
            other.append("known upstream bug (XFAIL)")
        if group == "extra":
            e = json.load(open(os.path.join(EXTRA_DIR, "expected.json")))["files"].get(os.path.basename(rel), {})
            geo = "verify/extra/expected.json (issue #34, bob 0.1.0 under QEMU), bit-exact: " + \
                  ", ".join(f"{pn}: {' '.join(SHORT.get(k, k) for k in pv)}" for pn, pv in e.get("parts", {}).items())
        if rel == "docs/render_compare/scene.pipe":
            other.append("render: bob_raw.png 640x480 (PSNR)")
        if rel == "examples/furnace_test.pipe":
            other.append("render: flat sRGB 188 (comment)")
        if group == "steps":
            other.append("timing: results/steps.json")
        if group == "tasks":
            other.append("timing: results/blender.json")
        rows.append((rel, geo, "; ".join(other) or "none", ", ".join(assets) or "-"))
    w = max(len(r[0]) for r in rows)
    print(f"bob version ref: {refs['version']} (src/cli.rt); bob spec ref: src/lang.rt SPEC ({len(refs['spec'] or '')} chars)")
    print(f"{'file':{w}}  geometry reference | other reference | external assets")
    for r in rows:
        print(f"{r[0]:{w}}  {r[1]} | {r[2]} | {r[3]}")
    n_geo = sum(1 for r in rows if r[1] != "none")
    n_any = sum(1 for r in rows if r[1] != "none" or r[2] != "none")
    print(f"\n{len(rows)} files: {n_geo} with numeric geometry reference, {n_any} with any reference, {len(rows) - n_any} with none")
    return 0


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bob", default=DEFAULT_BOB, help="Bob binary (default crate/target/release/bob)")
    ap.add_argument("--upstream", default=DEFAULT_UPSTREAM)
    ap.add_argument("--out", help="output dir (default verify/out/run-<time>)")
    ap.add_argument("--only", action="append", help="fnmatch on the upstream-relative path; repeatable")
    ap.add_argument("--ref", help="captured reference dir (from --capture)")
    ap.add_argument("--capture", metavar="DIR", help="write this binary's results as a reference dir and exit")
    ap.add_argument("--inventory", action="store_true", help="print the reference table and exit")
    ap.add_argument("--rtol", type=float, default=1e-6, help="relative tolerance for volume/area/bbox (default 1e-6)")
    ap.add_argument("--atol", type=float, default=1e-9, help="absolute tolerance (default 1e-9)")
    ap.add_argument("--psnr-min", type=float, default=30.0, help="min PSNR vs bob_raw.png (default 30 dB)")
    ap.add_argument("--smoke-psnr-min", type=float, default=35.0, help="min PSNR vs captured smoke renders (default 35 dB)")
    ap.add_argument("--furnace-tol", type=float, default=2.0, help="white furnace: allowed |mean - 188| (default 2)")
    ap.add_argument("--no-render", action="store_true", help="skip the render reference checks")
    ap.add_argument("--render-smoke", action="store_true", help="render every scene small and compare to the captured ref if any")
    ap.add_argument("--smoke-size", default="96x64")
    ap.add_argument("--smoke-spp", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=10.0, help="seconds per eval (default 10)")
    ap.add_argument("--render-timeout", type=float, default=600.0)
    ap.add_argument("--mem-mb", type=int, default=2000, help="RLIMIT_AS per run where the OS honours it")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--strict-regress", action="store_true", help="XPASS in bench/regress fails the run")
    ap.add_argument("--keep-tmp", action="store_true")
    ap.add_argument("--no-obj", action="store_true", help="--capture: skip the per-file OBJ (vertex-exact) record")
    ap.add_argument("--obj-store-max-kb", type=int, default=4096, help="--capture: keep an OBJ gzipped if it compresses to at most this (default 4096)")
    ap.add_argument("--obj-head", type=int, default=2000, help="--capture: vertex lines kept for an OBJ too big to store (default 2000)")
    ap.add_argument("--determinism", action="store_true", help="render every scene twice and require byte-identical PNGs")
    ap.add_argument("--det-size", default="160x120")
    ap.add_argument("--det-spp", type=int, default=8)
    ap.add_argument("--no-libm-check", action="store_true", help="skip the nm -u check for libm transcendentals")
    ap.add_argument("--libm-allow", action="append", metavar="SYM", help="Mach-O symbol to tolerate, e.g. _exp2; repeatable")
    args = ap.parse_args()
    args.upstream = os.path.abspath(args.upstream)
    if not os.path.isdir(os.path.join(args.upstream, "bench")):
        print(f"verify: upstream tree not found at {args.upstream}", file=sys.stderr)
        return 2
    refs = load_upstream_refs(args.upstream)
    files = discover(args.upstream, args.only)
    if args.inventory:
        return inventory(args, files, refs)
    args.bob = os.path.abspath(args.bob)
    if not (os.path.isfile(args.bob) and os.access(args.bob, os.X_OK)):
        print(f"verify: no executable Bob at {args.bob} (pass --bob PATH)", file=sys.stderr)
        return 2
    R = Runner(args)
    if args.capture:
        args.capture = os.path.abspath(args.capture)
        return capture(R, args, files)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    args.out = os.path.abspath(args.out or os.path.join(REPO, "verify", "out", f"run-{stamp}"))
    if os.path.commonpath([args.out, args.upstream]) == args.upstream:
        print("verify: --out must not be inside the upstream tree", file=sys.stderr)
        return 2
    os.makedirs(args.out, exist_ok=True)
    captured = load_captured(args.ref)

    top = []
    v = R.run(["version"])
    want_v = f"bob {refs['version']}"
    top.append(C("bob version", "pass" if v["rc"] == 0 and v["out"].strip() == want_v else "fail",
                 f"{v['out'].strip()!r} (want {want_v!r}, exit {v['rc']})"))
    s = spec_all(R)
    got_spec = s["out"][:-1] if s["out"].endswith("\n") else s["out"]
    if refs["spec"] is None:
        top.append(C("bob spec", "noref", "SPEC not found in src/lang.rt"))
    elif s["rc"] == 0 and got_spec == refs["spec"]:
        top.append(C("bob spec", "pass", f"{len(got_spec)} chars, identical to src/lang.rt SPEC"))
    else:
        a, b = got_spec, refs["spec"]
        i = next((k for k in range(min(len(a), len(b))) if a[k] != b[k]), min(len(a), len(b)))
        top.append(C("bob spec", "fail", f"exit {s['rc']}, {len(a)} vs {len(b)} chars, first difference at {i}: {a[i:i + 40]!r} vs {b[i:i + 40]!r}"))
    top.append(libm_check(args))
    args._ref_dir = args.ref
    mp = math_probe_check(args)
    if mp:
        top.append(mp)
    top += cli_checks(R, args)
    if captured:
        top.append(C("captured ref", "pass" if captured.get("spec_sha256") == hashlib.sha256(s["out"].encode()).hexdigest() else "soft",
                     f"{captured.get('bob_version')} on {captured.get('platform')}; spec hash "
                     f"{'matches' if captured.get('spec_sha256') == hashlib.sha256(s['out'].encode()).hexdigest() else 'differs'}"))

    t0 = time.time()
    with ThreadPoolExecutor(args.jobs) as ex:
        results = list(ex.map(lambda f: verify_file(R, args, refs, captured, *f), files))
    shutil.rmtree(os.path.join(args.out, "tmp"), ignore_errors=True) if not args.keep_tmp else None

    # ---- report
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    w = max(len(r["file"]) for r in results) if results else 10
    lines = []
    for c in top:
        lines.append(f"{c['status'].upper():6} {c['check']}: {c['detail']}")
    lines.append("")
    lines.append(f"{'STATUS':6} {'file':{w}}  checks")
    for r in results:
        bad = [c for c in r["checks"] if c["status"] in ("fail", "skip", "soft")]
        shown = bad if bad else r["checks"][:1]
        lines.append(f"{r['status']:6} {r['file']:{w}}  " + " | ".join(f"{c['check']}: {c['status']}{' - ' + c['detail'] if c['detail'] else ''}"[:220] for c in shown))
    lines.append("")
    exact, tol, bad, noref = [], [], [], []
    for r in results:
        for c in r["checks"]:
            if c["status"] == "fail" and r["group"] != "regress":
                bad.append(f"{r['file']}: {c['check']}: {c['detail']}")
            elif c["status"] == "pass" and "diff" in c:
                (exact if c["diff"] == 0 else tol).append((c["diff"], r["file"], c["check"]))
        if r["status"] == "NOREF":
            noref.append(r["file"])
    tol.sort(reverse=True)
    lines.append(f"numeric reference comparisons: {len(exact)} bit-identical, {len(tol)} within tolerance (not bit-identical)"
                 + (f" (largest rel diff {tol[0][0]:.2e}: {tol[0][1]} {tol[0][2]})" if tol else "") + f", {len(bad)} failing check(s)")
    lines += ["  FAIL " + b[:300] for b in bad]
    lines.append(f"files with no reference ({len(noref)}): " + ", ".join(noref))
    lines.append("totals: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + f"  ({time.time() - t0:.1f}s)")
    fail = any(c["status"] == "fail" for c in top) or counts.get("FAIL", 0) or (args.strict_regress and counts.get("XPASS", 0))
    lines.append(f"result: {'FAIL' if fail else 'PASS'}")
    text = "\n".join(lines)
    print(text)
    meta = {"bob": args.bob, "upstream": args.upstream, "upstream_ref": open(os.path.join(REPO, "UPSTREAM_REF")).read().strip() if os.path.exists(os.path.join(REPO, "UPSTREAM_REF")) else None,
            "platform": f"{os.uname().sysname} {os.uname().machine}", "date": stamp, "tolerances": {"rtol": args.rtol, "atol": args.atol,
            "psnr_min": args.psnr_min, "furnace_tol": args.furnace_tol, "ident": VOL_TOL_IDENT, "inv": VOL_TOL_INV},
            "ref": args.ref, "tasks_ref_bob_version": refs["tasks_bob_version"], "source_version": refs["version"]}
    json.dump({"meta": meta, "top": top, "totals": counts, "exact": [x[1:] for x in exact], "within_tolerance": tol,
               "failing": bad, "no_reference": noref, "result": "FAIL" if fail else "PASS", "files": results},
              open(os.path.join(args.out, "results.json"), "w"), indent=1)
    open(os.path.join(args.out, "summary.md"), "w").write("```\n" + text + "\n```\n")
    print(f"wrote {args.out}/results.json, summary.md")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
