#!/usr/bin/env python3
"""L-1 tests — the drift guard, exercised in the failing direction.

A guard that has only ever been observed passing is not a guard.  This file
copies LEDGER.md to a temporary file, corrupts one landmark at a time, and
REQUIRES a non-zero exit from ``l1_landmarks.check()`` before restoring the
copy and requiring 0 again.  It also proves the append-only property from the
sidecar written at --write time, and that the threshold is derived rather than
typed.

Run: python3 lane_f/tests_l1.py      # exit 0 iff every check passes
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

import l1_landmarks as L  # noqa: E402

CHECKS: List[Tuple[str, bool]] = []


def chk(name: str, ok: bool) -> None:
    CHECKS.append((name, bool(ok)))


LEDGER = L.LEDGER
TEXT = LEDGER.read_text(encoding="utf-8")

# ------------------------------------------------------------------ structure

chk("01 R-1.7 marker present", L.MARKER in TEXT)
chk("02 R-1.8 marker present", L.SCHEMA_MARKER in TEXT)
chk("03 R-1.7 precedes R-1.8",
    TEXT.find(L.MARKER) < TEXT.find(L.SCHEMA_MARKER))

BLK = L.block(TEXT, L.MARKER, L.SCHEMA_MARKER) or ""
chk("04 R-1.1-R-1.6 preserved above R-1.7",
    all(f"### R-1.{i} " in TEXT[:TEXT.find(L.MARKER)] for i in range(1, 7)))
chk("05 F.1-F.12 and F-3 still above R-1.7",
    "## Appendix F-3" in TEXT[:TEXT.find(L.MARKER)])

# ------------------------------------------------------- append-only sidecar

side = json.loads((HERE / "L1_APPEND.json").read_text(encoding="utf-8"))
prefix = LEDGER.read_bytes()[: side["pre_len"]]
chk("06 pre-append bytes are an exact prefix",
    hashlib.sha256(prefix).hexdigest() == side["pre_sha256"])
chk("07 pre-append length is the recorded length",
    len(prefix) == side["pre_len"] == 38908)

# ------------------------------------------------------------ the guard: pass

code, findings = L.check(LEDGER)
chk("08 guard exits 0 on the live ledger", code == 0)
chk("09 guard reports no findings on the live ledger", not findings)

out = subprocess.run([sys.executable, str(HERE / "l1_landmarks.py"), "--check", "--tag"],
                     capture_output=True, text=True)
chk("10 --tag prints [VERIFIED] on the live ledger",
    out.returncode == 0 and "[VERIFIED]" in out.stdout)

# ------------------------------------------------ the guard: failing direction

tmp = Path(tempfile.mkdtemp(prefix="l1_")) / "LEDGER.md"
shutil.copy(LEDGER, tmp)


def corrupt(old: str, new: str) -> Tuple[int, str]:
    s = TEXT.replace(old, new, 1)
    tmp.write_text(s, encoding="utf-8")
    c, f = L.check(tmp)
    return c, "\n".join(f)


c1, f1 = corrupt("`b_wall = 45.506633`", "`b_wall = 45.506600`")
chk("11 hand-editing 45.506633 -> 45.506600 exits non-zero", c1 != 0)
chk("12 the failure names b_wall", "b_wall" in f1)

row45 = ("| 45 | 3.5184e+13 | 7.0386e+17 | 81.47 d | 8.147 d | 2.5417e+01 | "
         "1,270,864 | 63,543,220 |")
chk("13 the b=45 row is present verbatim", row45 in TEXT)
c2, f2 = corrupt(row45, row45.replace("63,543,220", "63,543,221"))
chk("14 a one-sat edit in min v_sats exits non-zero", c2 != 0)
chk("15 the failure names the cell and both values",
    "min_v_eco" in f2 and "63,543,221" in f2 and "63,543,220" in f2)

c3, f3 = corrupt("| 46 | 7.0369e+13 | 1.4077e+18 |", "| 46 | 7.0369e+13 | 1.4078e+18 |")
chk("16 editing a T (evals) cell exits non-zero", c3 != 0)

c4, f4 = corrupt("| 17 | 24w k=4 b_pass=0", "| 17 | 24w k=4 b_pass=1")
chk("17 editing a flip band exits non-zero", c4 != 0)

c5, f5 = corrupt("`19` flips: `16` H_EXACT", "`19` flips: `15` H_EXACT")
chk("18 editing the flip-count breakdown exits non-zero", c5 != 0)

c6, f6 = corrupt("`v_sats >= 2.5 * cost_usd / (0.05 * 100,000) * 1e8 = 50 * fleet_cost_sats`",
                 "`v_sats >= 2.5 * cost_usd / (0.05 * 100,000) * 1e8 = 51 * fleet_cost_sats`")
chk("19 editing the min-v derivation constant exits non-zero", c6 != 0)

# restore: the untouched copy must pass again
shutil.copy(LEDGER, tmp)
c7, _ = L.check(tmp)
chk("20 restored copy exits 0 again", c7 == 0)

# ---------------------------------------------- the threshold is not a literal

src = (HERE / "l1_landmarks.py").read_text(encoding="utf-8")
chk("21 the file never types 45.506633 or 45.5066",
    "45.506633" not in src and "45.5066" not in src)
chk("22 b_wall is computed from budget / ev_per_cand",
    "log2(dm.EVM_BUDGET / w_h)" in src or "log2(dm.EVM_BUDGET / ax['W_h'])" in src
    or "log2(dm.EVM_BUDGET / (ax[\"W_h\"]" in src)
chk("23 the compression count comes from spec_F3, not a literal",
    "S.compressions_hoisted" in src)
chk("24 min v_sats is MARGIN_FLOOR / fee_rate, not a typed 50",
    "C.MARGIN_FLOOR / rate" in src)

# ------------------------------------------------------------ the enumerated 19

fl = L.flip_rows()
chk("25 exactly 19 flips enumerated", len(fl) == 19)
chk("26 16 H_EXACT (G3) flips", sum(1 for f in fl if f["rule"] == "G3") == 16)
chk("27 1 topology (G1c) flip", sum(1 for f in fl if f["rule"] == "G1c") == 1)
chk("28 2 fan-out gate (G4) flips", sum(1 for f in fl if f["rule"] == "G4") == 2)
chk("29 every flip carries a numeric cause with an ev or a count",
    all(re.search(r"\d", f["cause"]) and ("ev" in f["cause"] or "pos_factor" in f["cause"])
        for f in fl))
chk("30 every flip names old and new verdict", all(f["old"] and f["new"] for f in fl))
chk("31 the 3 previously unattributed flips are present",
    {(f["rule"], f["n"]) for f in fl} >= {("G1c", 24), ("G4", 12), ("G4", 24)})

# ------------------------------------------------------------- model untouched

r = subprocess.run([sys.executable, str(HERE.parent / "scripts" / "d_cost_model.py"),
                    "--check"], capture_output=True, text=True)
chk("32 scripts/d_cost_model.py --check exits 0", r.returncode == 0)

# --------------------------------------------------------------- terminal state

chk("33 terminal state line present", "AWAITING_ARTIFACT (4, 0, 19)" in TEXT)
chk("34 no commercial term moved in R-1.7",
    not re.search(r"(fee_rate|escrow|margin_ratio)\s*[:=]\s*[\d.]+\s*->", BLK))


def main() -> int:
    bad = [n for n, ok in CHECKS if not ok]
    for n, ok in CHECKS:
        print(f"{'PASS' if ok else 'FAIL'}  {n}")
    print(f"\n{len(CHECKS) - len(bad)}/{len(CHECKS)} checks pass")
    if bad:
        print("STATUS: L-1 TESTS FAIL")
        return 1
    print("STATUS: L-1 PASS — R-1.7 recomputed, 19 flips enumerated, drift guard "
          "fails on a hand edit and passes on restore, 09C-3 --check 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
