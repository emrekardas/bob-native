#!/usr/bin/env python3
"""Check the ported Rattle math (crate/src/rattle_math) against correctly rounded references.

    python3 scripts/test_rattle_math.py [--n N] [--seed S] [--harness PATH] [--verbose]

Builds crate/mathcheck (a small harness over Bob's own rattle_math and rattle_compat files) unless
--harness names a built one, feeds it inputs and compares each result with a reference computed
here with the standard library's `decimal` at 80+ digits:

- sin cos tan asin acos atan atan2 exp ln powf: the result must be the correctly rounded value
  (CR), or within Rattle's documented bound: "the float nearest to a number within a part in 2^56
  of the value" (rattle/library/core/README.md). Anything else is a failure.
- powi: Rattle rounds at each step on purpose (core/src/num/elementary/powi.rt), so the result
  must equal that algorithm run here in Python floats, bit for bit. Its distance from CR is shown.
- IEEE 754 / C99 Annex F special values (signed zeros, infinities, NaN, domain edges) must match.

Inputs: random over the whole range and in each function's busy ranges, plus special values,
subnormals, huge arguments, neighbours of multiples of pi/2, and the edges of the domains.
Exits 1 on any failure. Standard library only.
"""

import argparse
import math
import os
import random
import struct
import subprocess
import sys
from decimal import Decimal, localcontext
from fractions import Fraction

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUNCS1 = ("sin", "cos", "tan", "asin", "acos", "atan", "exp", "ln")
FUNCS2 = ("atan2", "powf")

# ---------------------------------------------------------------------------------------------
# Bits.


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", x))[0]


def unbits(b):
    return struct.unpack("<d", struct.pack("<Q", b))[0]


def hexf(x):
    return "%016x" % bits(x)


def ordered(x):
    """An integer that orders floats as they compare, with -0 just below +0."""
    b = bits(x)
    return -(b & 0x7FFFFFFFFFFFFFFF) - 1 if b >> 63 else b


def ulps(a, b):
    return ordered(a) - ordered(b)


# ---------------------------------------------------------------------------------------------
# References, with the standard library's decimal.

_PI = {}


def pi_digits(prec):
    """pi to `prec` digits, by Machin's formula in integers."""
    if prec in _PI:
        return _PI[prec]
    scale = 10 ** (prec + 10)

    def arctan_inv(n):
        total, term, k, sign = 0, scale // n, 1, 1
        n2 = n * n
        while term:
            total += sign * (term // k)
            term //= n2
            k += 2
            sign = -sign
        return total

    value = 4 * (4 * arctan_inv(5) - arctan_inv(239))
    _PI[prec] = Decimal(value) / Decimal(scale)
    return _PI[prec]


def digits_for(x):
    """Working digits for an argument of this size: enough that reducing it by pi keeps 80."""
    e = abs(Fraction(x).numerator).bit_length() - abs(Fraction(x).denominator).bit_length() if x else 0
    return 90 + max(0, int(e * 0.302)) + 2


def d_sin_cos(x):
    """(sin x, cos x) as Decimals, x an exact float."""
    prec = digits_for(x)
    with localcontext() as ctx:
        ctx.prec = prec + 20
        pi = pi_digits(prec + 20)
        X = Decimal(x)
        k = (X / (pi / 2)).to_integral_value()
        r = X - k * (pi / 2)
        ctx.prec = prec
        s, c = _series_sin(r), _series_cos(r)
        q = int(k % 4)
        return [(s, c), (c, -s), (-s, -c), (-c, s)][q]


def _series_sin(r):
    term, total, n, r2 = r, r, 1, r * r
    while True:
        term = -term * r2 / ((n + 1) * (n + 2))
        n += 2
        nt = total + term
        if nt == total:
            return total
        total = nt


def _series_cos(r):
    term, total, n, r2 = Decimal(1), Decimal(1), 0, r * r
    while True:
        term = -term * r2 / ((n + 1) * (n + 2))
        n += 2
        nt = total + term
        if nt == total:
            return total
        total = nt


def d_atan(X):
    """atan of a Decimal, by halving the argument and a series."""
    if X < 0:
        return -d_atan(-X)
    with localcontext() as ctx:
        ctx.prec += 10
        k = 0
        while X > Decimal("0.01"):
            X = X / (1 + (1 + X * X).sqrt())
            k += 1
        total, term, n, x2 = Decimal(0), X, 1, X * X
        while True:
            nt = total + term / n
            if nt == total:
                break
            total = nt
            term = -term * x2
            n += 2
        return total * (2 ** k)


def d_atan2(Y, X):
    pi = pi_digits(110)
    if X > 0:
        return d_atan(Y / X)
    if X < 0:
        return d_atan(Y / X) + (pi if Y >= 0 else -pi)
    return pi / 2 if Y > 0 else -pi / 2


# Below this size the first two terms of a series decide the rounding, even at a tie, which 100
# digits can't see (atan2(5e-324, 2) is a hair under half the least subnormal, so it rounds to 0).
TINY_ARG = 1e-100


def tiny(name, x):
    """The value at a tiny argument, exactly as a Fraction: x plus the cubic term."""
    f = Fraction(x)
    cubic = {"sin": Fraction(-1, 6), "tan": Fraction(1, 3), "atan": Fraction(-1, 3),
             "asin": Fraction(1, 6)}[name]
    return f + cubic * f ** 3


def to_float(d):
    """The float nearest to the Decimal `d` (ties to even), overflowing to infinity."""
    f = Fraction(d)
    try:
        return float(f)
    except OverflowError:
        return math.inf if f > 0 else -math.inf


def reference(name, x, y=None):
    """(correctly rounded result, exact value as a Decimal or None) for finite, in-domain cases;
    special cases give (expected float, None)."""
    with localcontext() as ctx:
        ctx.prec = 100
        if name in ("sin", "cos", "tan"):
            if math.isinf(x) or math.isnan(x):
                return math.nan, None
            if x == 0:
                return (1.0 if name == "cos" else x), None
            if name != "cos" and abs(x) < TINY_ARG:
                return float(tiny(name, x)), Decimal(x)
            s, c = d_sin_cos(x)
            ctx.prec = 100
            v = {"sin": s, "cos": c}.get(name) if name != "tan" else s / c
            return to_float(v), v
        if name in ("asin", "acos"):
            if math.isnan(x) or abs(x) > 1:
                return math.nan, None
            if x == 0 and name == "asin":
                return x, None
            if x == 1 and name == "acos":
                return 0.0, None
            if name == "asin" and abs(x) < TINY_ARG:
                return float(tiny(name, x)), Decimal(x)
            X = Decimal(x)
            root = (1 - X * X).sqrt()
            v = d_atan2(X, root) if name == "asin" else d_atan2(root, X)
            return to_float(v), v
        if name == "atan":
            if math.isnan(x):
                return math.nan, None
            if math.isinf(x):
                return math.copysign(math.pi / 2, x), None
            if x == 0:
                return x, None
            if abs(x) < TINY_ARG:
                return float(tiny("atan", x)), Decimal(x)
            v = d_atan(Decimal(x))
            return to_float(v), v
        if name == "atan2":
            if math.isnan(x) or math.isnan(y) or math.isinf(x) or math.isinf(y) or x == 0 or y == 0:
                return math.atan2(x, y), None  # Python follows C99 Annex F here
            ratio = Fraction(x) / Fraction(y)
            if y > 0 and abs(ratio) < TINY_ARG:
                r = ratio - ratio ** 3 / 3
                try:
                    return float(r), Decimal(r.numerator) / Decimal(r.denominator)
                except OverflowError:
                    pass
            v = d_atan2(Decimal(x), Decimal(y))
            return to_float(v), v
        if name == "exp":
            if math.isnan(x):
                return math.nan, None
            if math.isinf(x):
                return (math.inf if x > 0 else 0.0), None
            if x > 710:
                return math.inf, None
            if x < -746:
                return 0.0, None
            v = Decimal(x).exp()
            return to_float(v), v
        if name == "ln":
            if math.isnan(x) or x < 0:
                return math.nan, None
            if x == 0:
                return -math.inf, None
            if math.isinf(x):
                return math.inf, None
            if x == 1:
                return 0.0, None
            v = Decimal(x).ln()
            return to_float(v), v
        if name == "powf":
            special = pow_special(x, y)
            if special is not None:
                return special, None
            X, Y = Decimal(x), Decimal(y)
            negative = x < 0  # y is then a whole number (pow_special handled the rest)
            lnx = abs(X).ln()
            t = Y * lnx
            if t > 710:
                return (-math.inf if negative and int(Fraction(y)) % 2 else math.inf), None
            if t < -746:
                return (-0.0 if negative and int(Fraction(y)) % 2 else 0.0), None
            ctx.prec = 100 + max(0, len(str(abs(int(t)))))
            v = (Y * abs(X).ln()).exp()
            if negative and int(Fraction(y)) % 2:
                v = -v
            return to_float(v), v
    raise ValueError(name)


def pow_special(x, y):
    """C99 Annex F pow for the special cases, or None if the value needs computing."""
    if y == 0:
        return 1.0
    if x == 1:
        return 1.0
    if math.isnan(x) or math.isnan(y):
        return math.nan
    yint = math.isfinite(y) and y == math.floor(y)
    yodd = yint and abs(y) < 2 ** 53 and int(y) % 2 == 1
    if x == 0:
        if y < 0:
            return math.copysign(math.inf, x) if yodd else math.inf
        return x if yodd else 0.0
    if math.isinf(y):
        if x == -1:
            return 1.0
        if (abs(x) < 1) == (y < 0):
            return math.inf
        return 0.0
    if math.isinf(x):
        if x > 0:
            return math.inf if y > 0 else 0.0
        if y < 0:
            return -0.0 if yodd else 0.0
        return -math.inf if yodd else math.inf
    if x < 0 and not yint:
        return math.nan
    return None


def powi_model(x, n):
    """Rattle's powi (core/src/num/elementary/powi.rt), in Python floats: the same operations in
    the same order, each rounded to nearest."""
    if n == 0:
        return 1.0
    r = _power_of_guarded(x, abs(n), lambda a, b: a * b)
    if n > 0:
        return r
    try:
        return 1.0 / r
    except ZeroDivisionError:  # Python raises where IEEE 754 gives an infinity
        return math.copysign(math.inf, r)


def _power_of_guarded(base, count, mul):
    first = base
    if count == 1:
        return first
    square = mul(first, first)
    if count == 2:
        return square
    if count == 4:
        return mul(square, square)
    power = first if count % 2 == 1 else 1.0
    nxt, rest = square, count // 2
    while rest > 1:
        if rest % 2 == 1:
            power = mul(power, nxt)
        nxt = mul(nxt, nxt)
        rest //= 2
    return mul(power, nxt)


# ---------------------------------------------------------------------------------------------
# Inputs.

SUBNORMAL = 5e-324
MAXF = sys.float_info.max


def neighbours(x, k=2):
    out = []
    b = bits(x)
    for d in range(-k, k + 1):
        nb = b + d
        if 0 <= nb < 0x7FF0000000000000 or 0x8000000000000000 <= nb < 0xFFF0000000000000:
            out.append(unbits(nb))
    return out


def anywhere(rng):
    """A finite float of any size and sign, about uniform in its bits."""
    while True:
        x = unbits(rng.getrandbits(64))
        if math.isfinite(x):
            return x


def inputs(name, n, rng):
    specials = [0.0, -0.0, SUBNORMAL, -SUBNORMAL, 2.2250738585072014e-308, MAXF, -MAXF,
                math.inf, -math.inf, math.nan, 1.0, -1.0, 0.5, -0.5, 2.0, 1e-300, 1e300]
    xs = list(specials)
    if name in ("sin", "cos", "tan"):
        for k in [1, 2, 3, 4, 5, 6, 7, 8, 100, 355, 1000, 10 ** 5, 10 ** 6, 2 ** 20 + 1]:
            for x in neighbours(k * math.pi / 2, 3) + neighbours(-k * math.pi / 2, 1):
                xs.append(x)
        xs += [1e8, 1e15, 1e22, 1e100, 2 ** 1023, 2.0943951023931953, 4.1887902047863905,
               0.7853981633974483, 3.665191429188092, 3.0517578125e-5, 2 ** -28, 0.25]
        xs += [rng.uniform(-10, 10) for _ in range(n // 2)]
        xs += [rng.uniform(-1e6, 1e6) for _ in range(n // 8)]
        xs += [math.ldexp(rng.random(), rng.randint(-40, 0)) for _ in range(n // 8)]
    elif name in ("asin", "acos"):
        xs += [1.0, -1.0, 1.0000000000000002, -1.0000000000000002, 0.9999999999999999,
               -0.9999999999999999, 0.5, -0.5, 1e-8, 0.99, -0.99, 0.125, 0.5625]
        xs += [rng.uniform(-1, 1) for _ in range(n // 2)]
        xs += [math.copysign(math.ldexp(rng.random(), rng.randint(-60, 0)), rng.random() - 0.5)
               for _ in range(n // 4)]
        xs += [math.copysign(1 - math.ldexp(rng.random(), rng.randint(-53, -1)), rng.random() - 0.5)
               for _ in range(n // 8)]
    elif name == "atan":
        xs += [1.0, -1.0, 1e16, -1e16, 1e-9, 1e30]
        xs += [rng.uniform(-10, 10) for _ in range(n // 2)]
        xs += [math.copysign(math.ldexp(rng.random(), rng.randint(-80, 80)), rng.random() - 0.5)
               for _ in range(n // 4)]
    elif name == "exp":
        xs += [709.782712893384, 709.7827128933841, -708.3964185322641, -745.1332191019411,
               -745.1332191019412, -744.44, 1e-17, -1e-17, 0.5 * math.log(2), 88.7, -1022 * math.log(2)]
        xs += [rng.uniform(-20, 20) for _ in range(n // 2)]
        xs += [rng.uniform(-745, 710) for _ in range(n // 4)]
        xs += [math.copysign(math.ldexp(rng.random(), rng.randint(-60, 0)), rng.random() - 0.5)
               for _ in range(n // 8)]
    elif name == "ln":
        xs += [1.0000000000000002, 0.9999999999999999, 2.0, 10.0, math.e, 1e-310, 4e-320, -1.0]
        xs += [math.ldexp(rng.random() + 0.5, rng.randint(-1074, 1023)) for _ in range(n // 2)]
        xs += [rng.uniform(0.5, 2) for _ in range(n // 4)]
        xs += [1 + math.copysign(math.ldexp(rng.random(), rng.randint(-52, -4)), rng.random() - 0.5)
               for _ in range(n // 8)]
    xs += [anywhere(rng) for _ in range(n // 8)]
    return xs


def inputs2(name, n, rng):
    edge = [0.0, -0.0, 1.0, -1.0, 2.0, -2.0, 0.5, math.inf, -math.inf, math.nan, SUBNORMAL, MAXF, 3.0, -3.0]
    pairs = [(a, b) for a in edge for b in edge]
    if name == "atan2":
        pairs += [(rng.uniform(-10, 10), rng.uniform(-10, 10)) for _ in range(n // 2)]
        pairs += [(anywhere(rng), anywhere(rng)) for _ in range(n // 4)]
        pairs += [(math.ldexp(rng.random(), rng.randint(-1074, -1000)), rng.uniform(-1, 1)) for _ in range(n // 16)]
    else:
        pairs += [(rng.uniform(0, 10), rng.uniform(-10, 10)) for _ in range(n // 2)]
        pairs += [(rng.uniform(0.9, 1.1), rng.uniform(-1000, 1000)) for _ in range(n // 8)]
        pairs += [(math.ldexp(rng.random() + 0.5, rng.randint(-1000, 1000)), rng.uniform(-2, 2))
                  for _ in range(n // 8)]
        pairs += [(-rng.uniform(0, 10), float(rng.randint(-20, 20))) for _ in range(n // 16)]
        pairs += [(2.0, rng.uniform(-1100, 1100)) for _ in range(n // 16)]  # Bob's 2^exposure
        pairs += [(rng.uniform(0, 1), y) for y in (2.2, 1 / 2.4, 0.6, 0.4) for _ in range(n // 64)]
    return pairs


def powi_inputs(n, rng):
    out = [(x, k) for x in (0.0, -0.0, 1.0, -1.0, 2.0, 0.5, math.inf, -math.inf, math.nan, MAXF, SUBNORMAL)
           for k in (0, 1, 2, 3, 4, -1, -2, 5, 1023, -1074, 2 ** 31 - 1, -2 ** 31)]
    out += [(rng.uniform(-3, 3), rng.randint(-40, 40)) for _ in range(n)]
    out += [(rng.uniform(0.99, 1.01), rng.randint(-100000, 100000)) for _ in range(n // 8)]
    return out


# ---------------------------------------------------------------------------------------------
# Checking.


def round53(d):
    """`d` rounded to 53 significant bits, ties to even, as a Fraction (no exponent limit)."""
    f = Fraction(d)
    if f == 0:
        return f
    sign, f = (-1 if f < 0 else 1), abs(f)
    e = f.numerator.bit_length() - f.denominator.bit_length()
    while f >= Fraction(2) ** (e + 1):
        e += 1
    while f < Fraction(2) ** e:
        e -= 1
    scale = Fraction(2) ** (e - 52)
    q = f / scale
    n = q.numerator // q.denominator
    rem = q - n
    if rem > Fraction(1, 2) or (rem == Fraction(1, 2) and n % 2):
        n += 1
    return sign * n * scale


def within_bound(result, exact):
    """Whether `result` is the nearest float to some value within 2^-56 of `exact`, relatively.
    A subnormal result may also be rounded to 53 digits first, as rattle/library/core/README.md
    says ("A subnormal `f64` may be rounded to 53 digits first")."""
    with localcontext() as ctx:
        ctx.prec = 120
        e = Decimal(2) ** -56
        if abs(result) < 2.2250738585072014e-308:
            for v in (exact * (1 - e), exact, exact * (1 + e)):
                if same(result, float(round53(v))):
                    return True
        lo, hi = to_float(exact * (1 - e)), to_float(exact * (1 + e))
        lo, hi = min(lo, hi, key=ordered), max(lo, hi, key=ordered)
        return ordered(lo) <= ordered(result) <= ordered(hi)


def same(a, b):
    return (math.isnan(a) and math.isnan(b)) or bits(a) == bits(b)


def build_harness():
    env = dict(os.environ)
    env["PATH"] = os.path.expanduser("~/.cargo/bin") + os.pathsep + env.get("PATH", "")
    crate = os.path.join(ROOT, "crate", "mathcheck")
    subprocess.run(["cargo", "build", "--release", "--quiet"], cwd=crate, env=env, check=True)
    target = env.get("CARGO_TARGET_DIR", os.path.join(crate, "target"))
    return os.path.join(target, "release", "mathcheck")


def run(harness, lines):
    p = subprocess.run([harness], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True)
    return [unbits(int(h, 16)) for h in p.stdout.split()]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n", type=int, default=2000, help="random inputs per function (about)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--harness", help="a built crate/mathcheck binary")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    harness = args.harness or build_harness()

    cases = []
    for name in FUNCS1:
        cases += [(name, (x,)) for x in inputs(name, args.n, rng)]
    for name in FUNCS2:
        cases += [(name, p) for p in inputs2(name, args.n, rng)]
    lines = [f"{c[0]} " + " ".join(hexf(v) for v in c[1]) for c in cases]
    pw = powi_inputs(args.n, rng)
    lines += [f"powi {hexf(x)} {k}" for x, k in pw]
    got = run(harness, lines)

    stats = {}
    failures = []
    for (name, xs), r in zip(cases, got):
        st = stats.setdefault(name, {"n": 0, "cr": 0, "bound": 0, "special": 0, "fail": 0})
        st["n"] += 1
        want, exact = reference(name, *xs)
        if exact is None:
            if same(r, want):
                st["special"] += 1
            else:
                st["fail"] += 1
                failures.append((name, xs, r, want, "special value"))
        elif same(r, want):
            st["cr"] += 1
        elif within_bound(r, exact):
            st["bound"] += 1
            if args.verbose:
                print(f"  bound: {name}{xs!r} -> {r!r}, CR {want!r}")
        else:
            st["fail"] += 1
            failures.append((name, xs, r, want, f"{ulps(r, want)} ulp from CR"))
    st = stats.setdefault("powi", {"n": 0, "model": 0, "cr": 0, "fail": 0, "max_ulps": 0})
    for (x, k), r in zip(pw, got[len(cases):]):
        st["n"] += 1
        want = powi_model(x, k)
        if same(r, want):
            st["model"] += 1
        else:
            st["fail"] += 1
            failures.append(("powi", (x, k), r, want, "differs from Rattle's algorithm"))
        if math.isfinite(r) and r != 0 and math.isfinite(x) and abs(k) < 2000:
            with localcontext() as ctx:
                ctx.prec = 80
                try:
                    cr = to_float(Decimal(x) ** k)
                except Exception:
                    continue
                if math.isfinite(cr) and cr != 0:
                    st["cr"] += same(r, cr)
                    st["max_ulps"] = max(st["max_ulps"], abs(ulps(r, cr)))

    print(f"{'function':8} {'inputs':>7} {'CR':>7} {'bound':>6} {'special':>8} {'fail':>5}")
    for name in FUNCS1 + FUNCS2:
        s = stats[name]
        print(f"{name:8} {s['n']:7} {s['cr']:7} {s['bound']:6} {s['special']:8} {s['fail']:5}")
    s = stats["powi"]
    print(f"powi     {s['n']:7}  Rattle's algorithm bit for bit: {s['model']}, failures {s['fail']}; "
          f"CR in {s['cr']}, at most {s['max_ulps']} ulp from CR")
    for f in failures[:40]:
        print("FAIL", f)
    total = sum(s["fail"] for s in stats.values())
    print("ok" if not total else f"{total} failure(s)")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
