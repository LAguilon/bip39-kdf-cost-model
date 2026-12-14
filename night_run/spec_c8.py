#!/usr/bin/env python3
"""C4 SPEC (N-2 cycle 4) — independent ground truth for the 2.133x question.

ZERO imports from solver_n2_c4.py.  Everything is recomputed from the two definitions,
with a DIFFERENT formula for the soft count:

  solver : P(S <= K) = 1 - P(Bin(K+4, 1-rho) <= 3)          (binomial tail identity)
  spec   : P(S <= K) = sum_{s=0}^{K} C(s+3,3) (1-rho)^4 rho^s  (direct composition count)

Both must agree exactly, which pins the model rather than the implementation.

Falsifiers:
  F1  any row of N-1's table fails to reproduce        -> the model is not pinned
  F2  the finite-rho gain never exceeds 2.133          -> "not a bound" is wrong
  F3  the sequence is monotone                         -> the ceiling story is wrong
  F4  the limit differs from 24(lambda/q)^4 by >1e-6   -> the theorem is wrong
  F5  m*eps and K*eps do not converge to lambda and q   -> asymptotics wrong
  F6  reported numbers not reproducible
Exit 0 iff all pass.
"""
from __future__ import annotations

import json
import math
import os
import sys
from fractions import Fraction as F
from typing import List, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
RES = json.load(open(os.path.join(HERE, "out", "n2_c4_result.json"), encoding="utf-8"))
FAIL: List[str] = []
N_CHECK = 0


def ck(name: str, cond: bool, detail: str = "") -> None:
    global N_CHECK
    N_CHECK += 1
    if not cond:
        FAIL.append(f"{name}: {detail}")


def cdf_compositions(K: int, rho: F) -> F:
    """P(S <= K) for S = sum of 4 iid Geom(rho) on {0,1,...}, by counting compositions:
    P(S=s) = C(s+3,3) (1-rho)^4 rho^s."""
    q4 = (1 - rho) ** 4
    tot = F(0)
    for s in range(K + 1):
        tot += math.comb(s + 3, 3) * q4 * rho ** s
    return tot


def solve_K(alpha: F, rho: F, kmax: int = 400) -> int:
    for K in range(kmax):
        if cdf_compositions(K, rho) >= alpha:
            return K
    raise RuntimeError("K out of range")


def solve_m(alpha: F, rho: F) -> int:
    m = 1
    while (1 - rho ** m) ** 4 < alpha:
        m += 1
    return m


def gamma4_cdf_series(q: float) -> float:
    """P(Gamma(4,1) <= q) = 1 - e^-q sum_{j=0}^{3} q^j / j!"""
    return 1 - math.exp(-q) * sum(q ** j / math.factorial(j) for j in range(4))


def quantile(alpha: float, lo: float = 0.0, hi: float = 100.0) -> float:
    for _ in range(300):
        mid = (lo + hi) / 2
        if gamma4_cdf_series(mid) < alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


ALPHA = F(9, 10)

# ------------------------------------------------------------------ F1 table
rows = RES["table"]
ck("F1a.row_count", len(rows) == 7, f"{len(rows)}")
for row in rows:
    rho = F(row["rho"])
    m = solve_m(ALPHA, rho)
    K = solve_K(ALPHA, rho)
    n_soft = math.comb(K + 4, 4)
    n_hard = m ** 4
    ck(f"F1b.m_{row['rho']}", m == row["m"] == row["claimed"]["m"], f"{m} vs {row['m']}")
    ck(f"F1c.K_{row['rho']}", K == row["K"] == row["claimed"]["K"], f"{K} vs {row['K']}")
    ck(f"F1d.nsoft_{row['rho']}", n_soft == row["n_soft"] == row["claimed"]["n_soft"],
       f"{n_soft}")
    ck(f"F1e.nhard_{row['rho']}", n_hard == row["n_hard"] == row["claimed"]["n_hard"],
       f"{n_hard}")
    ck(f"F1f.gain_{row['rho']}", abs(float(F(n_hard, n_soft)) - float(row["claimed"]["gain"])) < 5e-4,
       f"{float(F(n_hard, n_soft)):.4f} vs {row['claimed']['gain']}")
    # the two formulas for the CDF must agree exactly
    ck(f"F1g.formula_agreement_{row['rho']}",
       cdf_compositions(K, rho) >= ALPHA and (K == 0 or cdf_compositions(K - 1, rho) < ALPHA),
       "K is not the minimal threshold under the composition formula")
ck("F1h.table_all_match_flag", RES["table_all_match"] is True, "solver says a row fails")

# ------------------------------------------------------------------ F2/F3 the "bound"
gains = [float(F(r["n_hard"], r["n_soft"])) for r in rows]
ck("F2a.max_exceeds_2_133", max(gains) > 2.133, f"max {max(gains):.4f}")
ck("F2b.excess_value", abs((max(gains) - 2.133) - RES["finite_rho"]["max_excess_over_2_133"]) < 1e-9,
   "excess mismatch")
ck("F2c.argmax_is_rho_095", abs(max(gains) - gains[5]) < 1e-12 and rows[5]["rho"] == "19/20",
   f"argmax at {rows[gains.index(max(gains))]['rho']}")
ck("F3a.not_monotone", not all(gains[i] >= gains[i + 1] for i in range(len(gains) - 1)),
   "the sequence is monotone; the ceiling explanation is unnecessary")
ck("F3b.solver_agrees_not_monotone", RES["finite_rho"]["monotone_decreasing"] is False,
   "solver claims monotone")

# ------------------------------------------------------------------ F4 the limit
lam = -math.log(1 - 0.9 ** 0.25)
q = quantile(0.9)
limit = 24 * (lam / q) ** 4
ck("F4a.q_is_gamma4_quantile", abs(gamma4_cdf_series(q) - 0.9) < 1e-12,
   f"CDF(q)={gamma4_cdf_series(q)}")
ck("F4b.q_value", abs(q - 6.6808) < 5e-4, f"q={q}")
ck("F4c.lambda_value", abs(lam - 3.65002) < 5e-5, f"lambda={lam}")
ck("F4d.limit_reproduced", abs(limit - RES["limit"]["constant"]) < 1e-9,
   f"{limit} vs {RES['limit']['constant']}")
ck("F4e.limit_is_2_1379", abs(limit - 2.13786) < 1e-4, f"{limit}")
ck("F4f.limit_above_2_133", limit > 2.133, "the limit is below the claimed bound")
ck("F4g.closed_form_string", "24" in RES["limit"]["closed_form"], "no closed form")

# ------------------------------------------------------------------ F5 asymptotics
conv = RES["limit"]["convergence"]
ck("F5a.convergence_len", len(conv) == 6, f"{len(conv)}")
last = conv[-1]
ck("F5b.limit_reached", abs(last["gain_float"] - limit) < 2e-3,
   f"gain {last['gain_float']} vs limit {limit}")
ck("F5c.m_times_eps_to_lambda", abs(last["m"] * (1 - float(F(last["rho"]))) - lam) < 0.02,
   f"{last['m'] * (1 - float(F(last['rho'])))} vs {lam}")
ck("F5d.K_times_eps_to_q", abs(last["K"] * (1 - float(F(last["rho"]))) - q) < 0.02,
   f"{last['K'] * (1 - float(F(last['rho'])))} vs {q}")
ck("F5e.error_shrinks", abs(conv[-1]["gain_float"] - limit) < abs(conv[0]["gain_float"] - limit),
   "the sequence does not approach the limit")
ck("F5f.max_abs_error", RES["limit"]["max_abs_error_last3"] < 5e-3,
   f"{RES['limit']['max_abs_error_last3']}")
# a second alpha, to show the constant is alpha-dependent and not a universal 2.13
lam99 = -math.log(1 - 0.99 ** 0.25)
q99 = quantile(0.99)
lim99 = 24 * (lam99 / q99) ** 4
ck("F5g.alpha_dependence", abs(lim99 - RES["limit"]["constant_99"]) < 1e-9 and abs(lim99 - limit) > 0.5,
   f"{lim99} vs {RES['limit']['constant_99']}")

# ------------------------------------------------------------------ F6 verdict text
v = RES["verdict"]
ck("F6a.reproduced_2_133", v["n1_constant_reproduced"] is True, "2.133 not reproduced")
ck("F6b.verdict_says_refuted", "refuted" in v["n1_called_it_a_bound"], "verdict hedges")
ck("F6c.true_limit_stored", abs(v["true_limit"] - limit) < 1e-9, "true limit mismatch")

print(f"checked={N_CHECK} failed={len(FAIL)}")
for f in FAIL:
    print("FAIL " + f)
sys.exit(0 if not FAIL else 1)
