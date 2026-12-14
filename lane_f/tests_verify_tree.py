#!/usr/bin/env python3
"""Falsifiers for scripts/verify_tree.py (octomath-tree-v2).  Stdlib only.

Each check is an attempt to break the harness.  A check passes only if the harness
behaves as the docstring claims; the planted-bytecode checks are the ones that would
have caught N-1's stray `.pyc` if the harness had existed then.

Run:  PYTHONDONTWRITEBYTECODE=1 python3 lane_f/tests_verify_tree.py
Exit: 0 iff every falsifier was survived.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOL = os.path.join(ROOT, "scripts", "verify_tree.py")
LANE_F = HERE

CHECKS = []


def run(args, cwd):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, TOOL] + args, cwd=cwd, env=env,
                       capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + name + (f"   [{detail}]" if detail and not ok else ""))


def digest_of(path, cwd):
    rc, out, err = run([path], cwd)
    assert rc == 0, (rc, out, err)
    return out.split()[0]


def main() -> int:
    # 1. two runs agree
    d1, d2 = digest_of(LANE_F, HERE), digest_of(LANE_F, HERE)
    check("F1 two runs on lane_f agree", d1 == d2, f"{d1} vs {d2}")

    # 2. cwd independence (absolute path, cwd = /)
    d3 = digest_of(LANE_F, "/")
    check("F2 cwd-independence (cwd=/ matches cwd=lane_f)", d1 == d3, f"{d1} vs {d3}")

    # 3. planted .pyc -> exit 3, and nothing is hashed
    with tempfile.TemporaryDirectory() as tmp:
        tree = os.path.join(tmp, "t")
        shutil.copytree(LANE_F, tree)
        base = digest_of(tree, tmp)
        check("F3 clean copy reproduces the same digest", base == d1, f"{base} vs {d1}")
        open(os.path.join(tree, "planted.pyc"), "wb").write(b"\x00" * 8)
        rc, out, err = run([tree], tmp)
        check("F4 planted *.pyc -> exit 3 and no digest on stdout",
              rc == 3 and out.strip() == "" and "planted.pyc" in err, f"rc={rc} out={out!r}")
        os.remove(os.path.join(tree, "planted.pyc"))
        os.makedirs(os.path.join(tree, "__pycache__"))
        open(os.path.join(tree, "__pycache__", "x.pyc"), "wb").write(b"\x00")
        rc, out, err = run([tree], tmp)
        check("F5 planted __pycache__/ dir -> exit 3", rc == 3 and out.strip() == "", f"rc={rc}")
        shutil.rmtree(os.path.join(tree, "__pycache__"))
        check("F6 removal restores the exact digest", digest_of(tree, tmp) == base)

        # 4. single-byte sensitivity
        victim = os.path.join(tree, "LEDGER.md")
        original = open(victim, "rb").read()
        open(victim, "wb").write(original[:-1] + bytes([original[-1] ^ 0x01]))
        check("F7 one flipped byte changes the digest", digest_of(tree, tmp) != base)
        open(victim, "wb").write(original)
        check("F8 restore returns the digest", digest_of(tree, tmp) == base)

        # 5. name-addressed: rename with identical bytes changes the digest
        os.rename(os.path.join(tree, "REPORT.md"), os.path.join(tree, "REPORT_renamed.md"))
        check("F9 rename alone changes the digest", digest_of(tree, tmp) != base)

        # 6. manifest is deterministic and excludes itself from the digest
        m1 = os.path.join(tmp, "m1.json")
        m2 = os.path.join(tmp, "m2.json")
        run([tree, "--manifest", m1], tmp)
        run([tree, "--manifest", m2], tmp)
        check("F10 manifest byte-identical across runs",
              open(m1, "rb").read() == open(m2, "rb").read())
        check("F11 manifest digest field == printed digest",
              '"digest": "' + digest_of(tree, tmp) in open(m1).read())

    ok = all(c[1] for c in CHECKS)
    print(f"\n{sum(1 for c in CHECKS if c[1])}/{len(CHECKS)} falsifiers survived")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
