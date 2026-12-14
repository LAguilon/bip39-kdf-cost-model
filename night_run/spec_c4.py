#!/usr/bin/env python3
"""C4 SPEC — Lean kernel as the grader, plus a code-level cross-check. ZERO solver imports.

G1  both Lean files compile (exit 0)
G2  no `sorry` / `admit` / `axiom` in the sources
G3  `#print axioms` lists no `sorryAx`
G4  the formal statements are numerically true at concrete instances (so the
    theorem is not vacuously shaped)
G5  the READ-ONLY reference implementation `lane_f/classify.regime_intervals`
    produces pieces that are pairwise disjoint and cover [lo,hi], for random
    bands and thresholds -- i.e. the Lean theorem describes the real code.
Exit 0 iff all pass.
"""
from __future__ import annotations

import itertools
import json
import random
import re
import subprocess
import sys
from pathlib import Path
from typing import List

ROOT = Path("/home/octochurchill/.openclaw/workspace-octomath")
LEAN = str(Path.home() / ".elan/bin/lean")
FAIL: List[str] = []
N = 0


def ck(name: str, cond: bool, detail: str = "") -> None:
    global N
    N += 1
    if not cond:
        FAIL.append(f"{name}: {detail}")


# ---------------------------------------------------------------- G1 compile
srcs = ["night_run/lean/Q1_exchange.lean", "night_run/lean/Q4_bip39_regimes.lean"]
out_all = ""
for src in srcs:
    r = subprocess.run([LEAN, src], capture_output=True, text=True, cwd=ROOT)
    out_all += r.stdout + r.stderr
    ck(f"G1.compile_{Path(src).stem}", r.returncode == 0,
       (r.stdout + r.stderr)[:400])

# ---------------------------------------------------------------- G2 no sorry
for src in srcs:
    txt = (ROOT / src).read_text()
    for bad in ("sorry", "admit", "axiom "):
        ck(f"G2.no_{bad.strip()}_{Path(src).stem}", bad not in txt, f"found {bad!r}")

# ---------------------------------------------------------------- G3 axioms
ck("G3.no_sorryAx", "sorryAx" not in out_all, "a proof depends on sorryAx")
axiom_lines = [l for l in out_all.splitlines() if "depends on axioms" in l]
ck("G3b.axioms_reported", len(axiom_lines) >= 8, f"only {len(axiom_lines)} axiom lines")
bad_ax = [l for l in axiom_lines
          if re.search(r"\[(.*)\]", l) and
          set(re.search(r"\[(.*)\]", l).group(1).split(", ")) - {"propext", "Quot.sound"}]
ck("G3c.axioms_standard", not bad_ax, f"{bad_ax}")

# ---------------------------------------------------------------- G4 instances
ck("G4.count12_k4", 2048 ** 4 // 2 ** 4 == 2 ** 40, "2048^4/16 != 2^40")
ck("G4.count12_k1", 2048 // 2 ** 4 == 128, "2048/16 != 128")
ck("G4.count24_k1", 2048 // 2 ** 8 == 8, "2048/256 != 8")
ck("G4.count24_k3", 2048 ** 3 // 2 ** 8 == 2 ** (33 - 8), "2048^3/256")
ck("G4.divisibility_all_k", all((2048 ** k) % 16 == 0 and (2048 ** k) % 256 == 0
                                for k in range(1, 12)), "divisibility fails somewhere")
ck("G4.budget_orders", 10 ** 18 <= 2 ** 60 * 20005, "budget inequality")
ck("G4.budget_probe_fails", not (10 ** 18 <= 2 ** 44 * 20005), "probe should fail at 2^44")

# ---------------------------------------------------------------- G5 real code
sys.dont_write_bytecode = True          # never write __pycache__ into the read-only tree
sys.path.insert(0, str(ROOT / "research_kb/09_kdf_cost_model/lane_f"))
import classify  # read-only reference implementation  # noqa: E402

rng = random.Random(20261213)
viol_disj = 0
viol_cover = 0
viol_label = 0
cases = 0
degenerate = []
for _ in range(400):
    b_wall = rng.uniform(20, 60)
    b_infeas = b_wall + rng.uniform(1e-6, 15)
    lo = int(rng.uniform(0, 55))
    hi = lo + int(rng.uniform(0, 15))

    class Row(dict):
        pass

    row = Row(mode="M4", n_words=12, k_actual=0, fanout_mode="SINGLE_PRED")
    # drive the two thresholds directly by monkeypatching the analytic helper
    orig = classify.cost_thresholds
    classify.cost_thresholds = lambda _row, _w=b_wall, _i=b_infeas: (_w, _i)
    try:
        pieces = classify.regime_intervals(row, lo, hi)
    finally:
        classify.cost_thresholds = orig
    cases += 1
    # NOTE: open_lo/open_hi are *disclosure* flags ("this piece is cut by the band
    # edge, not by a regime boundary"), NOT topological open/closed markers.
    # Membership is therefore plain interval containment.
    if lo == hi:
        degenerate.append((lo, b_wall, b_infeas, len(pieces)))
        continue
    for x in range(lo, hi + 1):
        hits = [p for p in pieces if p["b_lo"] <= x <= p["b_hi"]]
        if len(hits) != 1:
            viol_disj += 1
            break
        want = ("FEASIBLE" if x <= b_wall else
                "WALL" if x <= b_infeas else "INFEASIBLE")
        if hits[0]["regime"] != want:
            viol_label += 1
            break
    # coverage of the endpoints
    if lo <= hi:
        covered = any(p["b_lo"] <= lo and p["b_hi"] >= hi for p in pieces) or \
                  sum(p["b_hi"] - p["b_lo"] for p in pieces) >= (hi - lo) - 1e-9
        if not covered:
            viol_cover += 1

ck("G5.exactly_one_piece", viol_disj == 0, f"{viol_disj}/{cases} bands double-counted or gapped")
ck("G5.label_matches_thresholds", viol_label == 0, f"{viol_label}/{cases} mislabelled")
ck("G5.coverage", viol_cover == 0, f"{viol_cover}/{cases} not covered")

# ---------------------------------------------------------------- G6 defect witness
# `regime_intervals` uses `a < b` for the WALL and INFEASIBLE branches, so a
# DEGENERATE band {x} with x > b_wall returns an EMPTY list.  b_pass_lo == b_pass_hi
# is explicitly permitted (validated as 0 <= lo <= hi), so this is reachable.
class Row(dict):
    pass


def probe_degenerate(x: int) -> list:
    row = Row(mode="M4", n_words=12, k_actual=0, fanout_mode="SINGLE_PRED")
    orig = classify.cost_thresholds
    classify.cost_thresholds = lambda _r: (44.564835, 59.7947)
    try:
        return classify.regime_intervals(row, x, x)
    finally:
        classify.cost_thresholds = orig


ck("G6.witness_feasible_point_ok", len(probe_degenerate(10)) == 1,
   "single-point band below b_wall should give one piece")
ck("G6.witness_wall_point_dropped", probe_degenerate(50) == [],
   "known defect: {50} in WALL yields []")
ck("G6.witness_infeasible_point_dropped", probe_degenerate(70) == [],
   "known defect: {70} in INFEASIBLE yields []")
ck("G6b.degenerate_census", len(degenerate) > 0, "no degenerate bands sampled")
bad = [d for d in degenerate if (d[0] <= d[1]) != (d[3] == 1)]
ck("G6c.degenerate_pattern", not bad,
   f"{len(bad)} degenerate bands where emptiness does not match 'x > b_wall'")

print(f"checked={N} failed={len(FAIL)} cases={cases}")
for f in FAIL:
    print("FAIL " + f)
sys.exit(0 if not FAIL else 1)
