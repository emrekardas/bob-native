#!/usr/bin/env python3
"""Write THIRD_PARTY_NOTICES.md: the licenses and notices of the code this build takes from Rattle.

    python3 scripts/gen_notices.py [--rattle DIR] [--out FILE] [--check]

The list of Rattle files comes from `python3 scripts/port_rattle_math.py --list-sources` (one path
per line, relative to the Rattle checkout). For each file this script works out where it comes from:
a file that Rattle itself ported from another project is a link into `library/third_party/PROJECT/`
and keeps that project's header (rattle/NOTICE, "Ported or copied"); any other file must carry
Anthropic's Apache-2.0 header. Every license, notice and header is copied verbatim from the checkout.

Anything it cannot place is an error, never a guess: a header line that names a copyright, a license
or an origin that is not in PROJECTS below, a link into an unknown third_party folder, a file with
neither, or a missing source list. Add a project to PROJECTS only after reading its license.

--check writes nothing and exits 1 if the file would change. Standard library only.
"""

import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "THIRD_PARTY_NOTICES.md")
PORTER = os.path.join(ROOT, "scripts", "port_rattle_math.py")
THIRD_PARTY = "rattle/library/third_party"


class NoticeError(Exception):
    pass


# Projects whose code Rattle's ported files contain. `lines` are patterns for the header lines that
# belong to the project (its copyright, license and origin lines); `dirs` are its folders under
# rattle/library/third_party; `licenses` are the files that hold its license text, relative to the
# Rattle checkout.
PROJECTS = {
    "llvm": {
        "name": "LLVM Project (llvm-libc)",
        "spdx": "Apache-2.0 WITH LLVM-exception",
        "dirs": ["llvm-libc"],
        "licenses": [f"{THIRD_PARTY}/llvm-libc/LICENSE.TXT"],
        "lines": [r"Part of the LLVM Project, under the Apache License v2\.0 with LLVM Exceptions\.",
                  r"See https://llvm\.org/LICENSE\.txt for license information\.",
                  r"SPDX-License-Identifier: Apache-2\.0 WITH LLVM-exception"],
    },
    "core-math": {
        "name": "CORE-MATH",
        "spdx": "MIT",
        "dirs": ["core-math"],
        "licenses": [f"{THIRD_PARTY}/core-math/LICENSE", f"{THIRD_PARTY}/core-math/COPYRIGHT"],
        "lines": [r"This file is part of the CORE-MATH project",
                  r"Copyright \(c\) [0-9-]+,? (Alexei Sibidanov|Paul Zimmermann|CERN and Inria|INRIA and CERN)\b.*",
                  r"Authors?: .*(Zimmermann|Hubrecht|Sibidanov).*",
                  r"origin: core-math/src/\S+"],
    },
    "arm": {
        "name": "Arm Optimized Routines",
        "spdx": "MIT OR Apache-2.0 WITH LLVM-exception",
        "dirs": ["arm-optimized-routines"],
        "licenses": [f"{THIRD_PARTY}/arm-optimized-routines/LICENSE"],
        "lines": [r"Copyright \(c\) [0-9-]+, Arm Limited\.", r"SPDX-License-Identifier: MIT"],
    },
    "go": {
        "name": "Go",
        "spdx": "BSD-3-Clause",
        "dirs": ["go"],
        "licenses": [f"{THIRD_PARTY}/go/LICENSE"],
        "lines": [r"Copyright [0-9]+ The Go Authors\. All rights reserved\.",
                  r"Use of this source code is governed by a BSD-style",
                  r"license that can be found in the LICENSE file\."],
    },
    "julia": {
        "name": "Julia",
        "spdx": "MIT",
        "dirs": ["julia"],
        "licenses": [f"{THIRD_PARTY}/julia/LICENSE"],
        "lines": [r"This file is a part of Julia\..*",
                  r"cody_waite_\* methods \(see below\) license is MIT: https://julialang\.org/license"],
    },
    "fdlibm": {
        "name": "FDLIBM (Sun Microsystems)",
        "spdx": "Sun's notice",
        "dirs": [],
        # Sun's notices of 1993 and 2004, which rattle/NOTICE's fdlibm entry points to.
        "licenses": ["rattle/third_party/fdlibm/LICENSE", "rattle/third_party/fdlibm/LICENSE-2004"],
        "lines": [r"rem_pio2_kernel and cody_waite_\* methods are heavily based on FDLIBM code:",
                  r"__ieee754_rem_pio2, that is made available under the following licence:",
                  r"Copyright \(C\) 1993 by Sun Microsystems, Inc\. All rights reserved\.",
                  r"Developed at Sun(Pro|Soft), a Sun Microsystems, Inc\. business\.",
                  r"Permission to use, copy, modify, and distribute this",
                  r"software is freely granted, provided that this notice",
                  r"origin: FreeBSD /usr/src/lib/msun/src/\S+"],
    },
}

# Header lines that name no project: the MIT license's own sentences (each project's copy is
# checked by its copyright line), and Anthropic's mark of a change.
NEUTRAL_LINES = [
    r"Permission is hereby granted, free of charge, to any person obtaining a copy",
    r"to use, copy, modify, merge, publish, distribute, sublicense, and/or sell",
    r"The above copyright notice and this permission notice shall be included in all",
    r"AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER",
    r"Modified by Anthropic, [0-9]{4}-[0-9]{2}-[0-9]{2}",
]

# A header line that mentions any of these must be accounted for by PROJECTS or NEUTRAL_LINES.
TELLING = re.compile(r"copyright|licen[cs]e|spdx|origin:|part of|authors?:|distributed under|permission|"
                     r"\(c\)|all rights reserved|based on", re.I)

ANTHROPIC_HEADER = re.compile(r"// Copyright [0-9]{4} Anthropic PBC\n// SPDX-License-Identifier: Apache-2\.0\n")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read().rstrip("\n")


def header(path):
    lines = []
    for ln in read(path).split("\n"):
        if not ln.startswith("//"):
            break
        lines.append(ln)
    return lines


def sources(rattle):
    if not os.path.exists(PORTER):
        raise NoticeError("scripts/port_rattle_math.py not found; it gives the list of ported Rattle files")
    r = subprocess.run([sys.executable, PORTER, "--rattle", rattle, "--list-sources"], capture_output=True, text=True)
    if r.returncode != 0:
        raise NoticeError("`scripts/port_rattle_math.py --list-sources` failed (exit %d); does it have that flag yet?\n%s"
                          % (r.returncode, (r.stderr or r.stdout).strip()))
    # Each line: the path, and for a link a second, tab-separated column with where it resolves to,
    # which must agree with this script's own resolution.
    paths = []
    for ln in r.stdout.splitlines():
        if not ln.strip():
            continue
        cols = ln.rstrip("\n").split("\t")
        if len(cols) > 2:
            raise NoticeError(f"`--list-sources` line has more than two columns: {ln!r}")
        p = cols[0].strip()
        if os.path.isabs(p) or ".." in p.split("/") or not os.path.isfile(os.path.join(rattle, p)):
            raise NoticeError(f"listed source {p!r} is not a file under the Rattle checkout {rattle}")
        full = os.path.join(rattle, p)
        mine = os.path.relpath(os.path.realpath(full), os.path.realpath(rattle)) if os.path.islink(full) else None
        theirs = cols[1].strip() if len(cols) == 2 else None
        if theirs != mine:
            raise NoticeError(f"{p}: --list-sources says it resolves to {theirs!r}, but it resolves to {mine!r}")
        paths.append(p)
    if not paths:
        raise NoticeError("`scripts/port_rattle_math.py --list-sources` listed no files")
    if len(set(paths)) != len(paths):
        raise NoticeError("`--list-sources` lists a file twice")
    return paths


def classify(rattle, rel):
    """(kind, projects, header lines) for one source: kind is 'anthropic' or the third_party folder."""
    path = os.path.join(rattle, rel)
    head = header(path)
    if not os.path.islink(path):
        text = read(path) + "\n"
        if not ANTHROPIC_HEADER.match(text):
            raise NoticeError(f"{rel}: not a link into {THIRD_PARTY}, and its header is not Anthropic's "
                              "Apache-2.0 one; cannot tell its license")
        extra = [ln for ln in head[2:] if TELLING.search(ln)]
        if extra:
            raise NoticeError(f"{rel}: Anthropic's header, but also {extra[0]!r}; check it by hand")
        return "anthropic", [], head
    target = os.path.realpath(path)
    tp = os.path.realpath(os.path.join(rattle, THIRD_PARTY))
    if not target.startswith(tp + os.sep):
        raise NoticeError(f"{rel}: a link, but not into {THIRD_PARTY}: {target}")
    folder = os.path.relpath(target, tp).split(os.sep)[0]
    owners = [k for k, p in PROJECTS.items() if folder in p["dirs"]]
    if not owners:
        raise NoticeError(f"{rel}: kept in {THIRD_PARTY}/{folder}, which PROJECTS does not know; read its license "
                          "and add it")
    found = set(owners)
    for ln in head:
        body = ln[2:].strip()
        if not TELLING.search(body):
            continue
        hits = [k for k, p in PROJECTS.items() if any(re.fullmatch(pat, body) for pat in p["lines"])]
        if hits:
            found.update(hits)
        elif not any(re.fullmatch(pat, body) for pat in NEUTRAL_LINES):
            raise NoticeError(f"{rel}: header line {body!r} names no known project; read it and add it to PROJECTS")
    if not any(re.fullmatch(r"Modified by Anthropic, [0-9-]+", ln[2:].strip()) for ln in head):
        raise NoticeError(f"{rel}: a ported file without Rattle's \"Modified by Anthropic\" line; check it by hand")
    return folder, [k for k in PROJECTS if k in found], head


def notice_paragraphs(rattle, rels):
    """The paragraphs of rattle/NOTICE that name one of these files of the elementary math."""
    text = read(os.path.join(rattle, "rattle", "NOTICE"))
    elem = "rattle/library/core/src/num/elementary/"
    names = [r[len(elem):] for r in rels if r.startswith(elem)]
    out = []
    for para in text.split("\n\n"):
        if "num/elementary" not in para:
            continue
        flat = re.sub(r"\s+", " ", para)
        if any(re.search(r"(?<![\w/.])" + re.escape(n) + r"(?![\w/])", flat) for n in names):
            out.append(para.strip("\n"))
    return out


def fence(s):
    if "````" in s:
        raise NoticeError("a verbatim text contains ````, which would break the fence")
    return "````text\n" + s + "\n````"


def render(rattle, ref):
    rels = sources(rattle)
    files = [(rel,) + classify(rattle, rel) for rel in rels]
    used = [k for k in PROJECTS if any(k in projects for _, _, projects, _ in files)]
    elem = "rattle/library/core/src/num/elementary/"
    short = lambda rel: rel[len(elem):] if rel.startswith(elem) else rel  # noqa: E731

    doc = []
    w = doc.append
    w("<!-- GENERATED by scripts/gen_notices.py from rattle " + ref + " — do not edit -->")
    w("")
    w("# Third-party notices")
    w("")
    w("This repository's own license is in [`LICENSE`](LICENSE) (MIT). This file lists the other work")
    w("that the build contains, with each project's license and notices copied verbatim.")
    w("")
    w("## Bob")
    w("")
    w("The Rust in `crate/src/` (except `rattle_compat.rs` and `rattle_math/`) and `crate/kernel/src/` is")
    w("translated from Bob, https://github.com/bndrwe/bob, at the commit in `UPSTREAM_REF`. MIT, Copyright")
    w("(c) 2026 Andrew: the first copyright line of [`LICENSE`](LICENSE). The files in `vendor/bob/` carry")
    w("Bob's license in `vendor/bob/LICENSE`.")
    w("")
    w("## Rattle's elementary math")
    w("")
    w("`crate/src/rattle_math/` is translated by `scripts/port_rattle_math.py` from Rattle,")
    w(f"https://github.com/anthropics/rattle, at commit `{ref}` (`RATTLE_REF`). Rattle is under the")
    w("Apache License 2.0 (full text below). Its NOTICE file reads:")
    w("")
    w(fence(read(os.path.join(rattle, "NOTICE"))))
    w("")
    w("Rattle's `rattle/NOTICE` says of the files it ported from other projects: \"These files stay under")
    w("their projects' licenses, and each says that we modified it.\" In Rattle they are links into")
    w(f"`{THIRD_PARTY[len('rattle/'):]}/PROJECT/`. Their headers are kept in the translation, and those")
    w("licenses apply to them as well as Apache-2.0. The other files are Anthropic's own.")
    w("")
    w("### Files translated")
    w("")
    w("| Rattle file (`library/core/src/num/elementary/`) | License | Origins named in its header |")
    w("| --- | --- | --- |")
    for rel, kind, projects, _ in files:
        if kind == "anthropic":
            w(f"| `{short(rel)}` | Apache-2.0 | Anthropic PBC |")
        else:
            w(f"| `{short(rel)}` | as its origins, kept in `library/third_party/{kind}/` | "
              f"{', '.join(PROJECTS[k]['name'] for k in projects)} |")
    w("")
    w("### Headers of the ported files, verbatim")
    w("")
    for rel, kind, _, head in files:
        if kind != "anthropic":
            w(f"#### `{short(rel)}`")
            w("")
            w(fence("\n".join(head)))
            w("")
    paras = notice_paragraphs(rattle, rels)
    if paras:
        w("### Entries of `rattle/NOTICE` that name these files, verbatim")
        w("")
        w(fence("\n\n".join(paras)))
        w("")
    w("## License texts")
    w("")
    texts = [("Rattle", "Apache-2.0", "LICENSE")]
    for k in used:
        for lic in PROJECTS[k]["licenses"]:
            texts.append((PROJECTS[k]["name"], PROJECTS[k]["spdx"], lic))
    for name, spdx, rel in texts:
        path = os.path.join(rattle, rel)
        if not os.path.isfile(path):
            raise NoticeError(f"license file {rel} is missing from the Rattle checkout")
        w(f"### {name} ({spdx}): `{rel}`")
        w("")
        w(fence(read(path)))
        w("")
    return "\n".join(doc).rstrip("\n") + "\n"


def rattle_ref(rattle):
    try:
        ref = subprocess.run(["git", "-C", rattle, "rev-parse", "HEAD"], capture_output=True, text=True,
                             check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        raise NoticeError(f"{rattle} is not a git checkout; run scripts/fetch_upstream.sh")
    pinned_file = os.path.join(ROOT, "RATTLE_REF")
    if os.path.exists(pinned_file):
        pinned = read(pinned_file).strip()
        if re.fullmatch(r"[0-9a-f]{40}", pinned) and pinned != ref:
            raise NoticeError(f"{rattle} is at {ref}, but RATTLE_REF says {pinned}; run scripts/fetch_upstream.sh")
    return ref


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rattle", default=os.path.join(ROOT, ".upstream", "rattle"))
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if the file would change")
    args = ap.parse_args()
    try:
        content = render(args.rattle, rattle_ref(args.rattle))
    except NoticeError as e:
        print(f"gen_notices.py: error: {e}", file=sys.stderr)
        return 2
    old = None
    if os.path.exists(args.out):
        with open(args.out, encoding="utf-8") as f:
            old = f.read()
    rel = os.path.relpath(args.out, ROOT)
    if old == content:
        print(f"gen_notices.py: {rel} is up to date")
        return 0
    if args.check:
        print(f"gen_notices.py: {rel} would change")
        return 1
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    print(f"gen_notices.py: wrote {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
