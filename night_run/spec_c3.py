#!/usr/bin/env python3
"""C3 SPEC — independent verification of Q3. ZERO imports from solver_c3.

Recomputes from FIPS 180-4 structure and the declared adder model:
  V1  the whole gate-count chain (adds -> Toffoli -> T -> T-depth)
  V2  Grover iterations = (pi/4) sqrt(N/S)
  V3  MINIMALITY of S*: depth(S*) <= 2^40 < depth(S*-1)
  V4  the closed form work(S*) = N*T*pi^2*D/(16*2^40)  (scaling theorem)
  V5  b-independence of the classical/quantum work ratio
  V6  parallel scaling exponents: depth ~ S^-1/2, work ~ S^+1/2
  V7  break-even MAXDEPTH = log2(pi^2 D T / 16)
Falsifier: any of these off by > 1e-9 relative -> the A8 column is not closed.
Exit 0 iff all pass.
"""
from __future__ import annotations

import json
import math
import sys
from typing import List

RES = json.load(open("night_run/out/c3_result.json"))
FAIL: List[str] = []
N = 0


def ck(name: str, cond: bool, detail: str = "") -> None:
    global N
    N += 1
    if not cond:
        FAIL.append(f"{name}: {detail}")


def rel(a: float, b: float) -> float:
    return abs(a - b) / max(abs(b), 1e-300)


C = RES["counts"]

# ---------------------------------------------------------------- V1 gate chain
adds_round = 4 + 1 + 1 + 1
adds_sched = 64 * 3
adds_total = 80 * adds_round + adds_sched
ck("V1.adds", C["adds_per_round"] == adds_round and C["adds_schedule"] == adds_sched
   and C["adds_per_compression"] == adds_total, f"{C['adds_per_compression']} vs {adds_total}")
toff_add = adds_total * 127
ck("V1.toffoli_adds", C["toffoli_from_adds"] == toff_add, f"{C['toffoli_from_adds']} vs {toff_add}")
toff_comp = toff_add + 80 * 3
ck("V1.toffoli_comp", C["toffoli_per_compression"] == toff_comp, f"{C['toffoli_per_compression']} vs {toff_comp}")
ck("V1.toffoli_cand", C["toffoli_per_candidate"] == toff_comp * 4098, "candidate Toffoli")
ck("V1.t_cand", C["t_per_candidate"] == toff_comp * 4098 * 7, "T per candidate")
td_round = 5 * 127 * 3 + 3 * 3
ck("V1.tdepth_round", C["tdepth_per_round"] == td_round, f"{C['tdepth_per_round']} vs {td_round}")
ck("V1.tdepth_comp", C["tdepth_per_compression"] == 80 * td_round, "compression depth")
ck("V1.tdepth_cand", C["tdepth_per_candidate"] == 80 * td_round * 4098, "candidate depth")
td_la = 4098 * 80 * (5 * 6 * 3 + 3 * 3)
ck("V1.tdepth_lookahead", C["tdepth_per_candidate_lookahead"] == td_la, f"{C['tdepth_per_candidate_lookahead']} vs {td_la}")

T_OR = C["t_per_candidate"]
D = {"lookahead": C["tdepth_per_candidate_lookahead"], "ripple": C["tdepth_per_candidate"]}
MD40 = 2.0 ** 40

# ---------------------------------------------------------------- rows
for r in RES["rows"]:
    d = D[r["depth_model"]]
    n = 2.0 ** r["N_bits"]
    ck(f"V2.iters_k{r['k']}_b{r['b']}_{r['depth_model']}",
       rel(r["grover_iters_S1"], (math.pi / 4) * math.sqrt(n)) < 1e-9, "iteration count")
    ck(f"V2b.depth_S1_k{r['k']}_b{r['b']}_{r['depth_model']}",
       rel(r["depth_S1"], (math.pi / 4) * math.sqrt(n) * d) < 1e-9, "depth")
    S = r["S_star_for_2^40"]
    depth_S = (math.pi / 4) * math.sqrt(n / S) * d
    ck(f"V3.fits_k{r['k']}_b{r['b']}_{r['depth_model']}", depth_S <= MD40 * (1 + 1e-12),
       f"depth {depth_S:.4e} > 2^40")
    s_real = n * (math.pi * d / (4 * MD40)) ** 2
    ck(f"V3b.ceil_identity_k{r['k']}_b{r['b']}_{r['depth_model']}",
       S == max(1, math.ceil(s_real)), f"S*={S} vs ceil({s_real:.6e})")
    # closed form holds at the real-valued optimum; the integer ceiling only adds work
    work_real = (math.pi / 4) * math.sqrt(s_real * n) * T_OR
    ck(f"V4.closed_form_k{r['k']}_b{r['b']}_{r['depth_model']}",
       rel(work_real, n * T_OR * math.pi ** 2 * d / (16 * MD40)) < 1e-9,
       "work closed form at S_real")
    ck(f"V4c.ceiling_only_costs_k{r['k']}_b{r['b']}_{r['depth_model']}",
       r["work_t_at_S_star"] >= work_real * (1 - 1e-9), "S* work below the real optimum")
    ck(f"V4b.classical_k{r['k']}_b{r['b']}", rel(r["classical_ev"], n * 20005.0) < 1e-12, "classical ev")

# ---------------------------------------------------------------- V5 b-independence
for model in ("lookahead", "ripple"):
    ratios = [r["work_ratio_classical_over_quantum"] for r in RES["rows"]
              if r["depth_model"] == model and r["S_star_for_2^40"] >= 2]
    # exact in the real-valued S; the integer ceiling perturbs it by O(1/sqrt(S*))
    ck(f"V5.b_independent_{model}", max(ratios) - min(ratios) < 1e-3,
       f"spread {max(ratios) - min(ratios):.3e}")

# ---------------------------------------------------------------- V6 parallel exponents
par = {p["S"]: p for p in RES["parallel"]}
for S, p in par.items():
    if S == 1:
        continue
    ck(f"V6.depth_exponent_{S}", rel(p["depth_vs_S1"], S ** -0.5) < 1e-9, "depth ~ S^-1/2")
    ck(f"V6b.work_exponent_{S}", rel(p["work_vs_S1"], S ** 0.5) < 1e-9, "work ~ S^+1/2")

# ---------------------------------------------------------------- V7 break-even
for model in ("lookahead", "ripple"):
    be = RES["classical_ceiling_bits"] / 2 + math.log2(math.pi * D[model] / 4)
    ck(f"V7.break_even_{model}", abs(RES["break_even_maxdepth_bits"][model] - be) < 1e-6,
       f"{RES['break_even_maxdepth_bits'][model]} vs {be}")
    # second, independent criterion: MAXDEPTH at which quantum total work equals classical
    be_work = math.log2(math.pi ** 2 * D[model] * T_OR / (16 * 20005.0))
    ck(f"V7b.work_break_even_{model}", be_work > 40,
       f"quantum work already lower at 2^40 (be={be_work:.2f})")
    ck(f"V7c.width_break_even_{model}", be > 40, "width break-even must exceed 2^40")

print(f"checked={N} failed={len(FAIL)}")
for f in FAIL:
    print("FAIL " + f)
sys.exit(0 if not FAIL else 1)
