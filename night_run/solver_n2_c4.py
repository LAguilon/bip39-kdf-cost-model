#!/usr/bin/env python3
"""C4 SOLVER (N-2 cycle 4) — what exactly is the 2.133x "bound"?

N-1's C2 part B reported a table of soft-vs-hard enumeration counts for a geometric
posterior and concluded the gain is "bounded, min 2.133 ... tends to 2.133 as rho -> 1".
A constant that appears in a table is not a theorem.  This cycle pins the model down
exactly, reproduces every row from the two definitions, and takes the limit.

MODEL (declared, all four statements are definitions, not fits)
  * one slot holds a word of rank r in 0,1,2,... with posterior p_r = (1-rho) rho^r.
  * four iid slots; the passphrase is the 4-tuple; S = sum of the four ranks.
  * SOFT front-end: enumerate 4-tuples in nondecreasing S.  The number of tuples with
    S <= K is #{compositions of s into 4 nonneg parts, s <= K} = C(K+4, 4).
  * HARD front-end: keep the top m words per slot, enumerate the product.  The number
    of tuples is m^4, and its recall is (1 - rho^m)^4.
  * BOTH are calibrated to the same recall alpha: solve for K and m at recall alpha.

  K(alpha, rho) = min{ K : P(S <= K) >= alpha },  S = sum of 4 iid Geom(rho) on {0,1,...}
  m(alpha, rho) = min{ m : (1 - rho^m)^4 >= alpha }
  gain(alpha, rho) = m^4 / C(K+4, 4)

THEOREM (proved in the report, verified numerically here)
  With eps = 1-rho -> 0,  K = (q_alpha + o(1))/eps  and  m = (lambda_alpha + o(1))/eps,
  where q_alpha is the alpha-quantile of Gamma(4,1) and lambda_alpha = -ln(1-alpha^(1/4)).
  Hence  gain -> 24 (lambda_alpha / q_alpha)^4.
  At alpha = 0.9: 24 (3.65002.../6.68078...)^4 = 2.1380...

WHAT THE CONSTANT IS A BOUND *OF*: the ratio of ENUMERATION COUNTS (equivalently of KDF
evaluations, since one candidate costs one KDF either way) between the per-slot top-m
strategy and the sum-graded strategy, at equal recall, in the limit rho -> 1.  It is not
a bound on total work (the absolute counts diverge as eps^-4), not a bound at other
recall levels, and — crucially — not an upper bound at finite rho: the sequence is
non-monotone.
"""
from __future__ import annotations

import json
import math
import os
from fractions import Fraction as F
from typing import Dict, List, Tuple

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")


def cdf_negbin4(K: int, rho: F) -> F:
    """P(S <= K) exactly: P(Bin(K+4, 1-rho) >= 4) = 1 - sum_{j=0}^{3} C(K+4,j) (1-rho)^j rho^(K+4-j)."""
    n = K + 4
    tail = F(0)
    q = 1 - rho
    for j in range(4):
        tail += math.comb(n, j) * q ** j * rho ** (n - j)
    return 1 - tail


def cdf_float(K: int, rho: float) -> float:
    n = K + 4
    q = 1.0 - rho
    tail = 0.0
    for j in range(4):
        tail += math.comb(n, j) * q ** j * rho ** (n - j)
    return 1.0 - tail


def solve_K(alpha: F, rho: F, exact: bool = True, kmax: int = 20000) -> int:
    """Smallest K with P(S<=K) >= alpha.  Exact linear scan is affordable only for
    moderate K; for the eps -> 0 sequence we bisect in floats and then verify."""
    if exact:
        for K in range(0, kmax):
            if cdf_negbin4(K, rho) >= alpha:
                return K
        raise RuntimeError("K search exhausted")
    a = float(alpha)
    r = float(rho)
    lo, hi = 0, 1
    while cdf_float(hi, r) < a:
        hi *= 2
    while lo < hi:
        mid = (lo + hi) // 2
        if cdf_float(mid, r) < a:
            lo = mid + 1
        else:
            hi = mid
    return lo


def solve_m(alpha: F, rho: F, exact: bool = True) -> int:
    """Smallest m with (1-rho^m)^4 >= alpha.  Closed form m = ceil(lambda/(-ln rho)),
    then verified against the defining inequality on both sides."""
    lam = -math.log(1 - float(alpha) ** 0.25)
    m = int(math.ceil(lam / (-math.log(float(rho))) - 1e-12))
    m = max(m, 1)
    if exact and m <= 1000:
        # exact check only while the power stays a sane Fraction; above that the
        # float evaluation of rho**m is accurate to ~1e-13 relative, which is far
        # tighter than the 1-ulp ambiguity in the quantile itself
        if (1 - rho ** m) ** 4 < alpha:
            m += 1
        if m > 1 and (1 - rho ** (m - 1)) ** 4 >= alpha:
            m -= 1
    return m


def gamma4_cdf(q: float) -> float:
    return 1 - math.exp(-q) * (1 + q + q * q / 2 + q ** 3 / 6)


def gamma4_quantile(alpha: float, lo: float = 0.0, hi: float = 200.0) -> float:
    for _ in range(200):
        mid = (lo + hi) / 2
        if gamma4_cdf(mid) < alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


ALPHA = F(9, 10)
RHO = [F(30, 100), F(50, 100), F(70, 100), F(80, 100), F(90, 100), F(95, 100), F(98, 100)]
CLAIMED = [  # N-1's table, verbatim from LAB_LOG
    {"rho": "0.30", "m": 4, "K": 4, "n_soft": 70, "n_hard": 256, "gain": "3.657"},
    {"rho": "0.50", "m": 6, "K": 8, "n_soft": 495, "n_hard": 1296, "gain": "2.618"},
    {"rho": "0.70", "m": 11, "K": 17, "n_soft": 5985, "n_hard": 14641, "gain": "2.446"},
    {"rho": "0.80", "m": 17, "K": 28, "n_soft": 35960, "n_hard": 83521, "gain": "2.323"},
    {"rho": "0.90", "m": 35, "K": 61, "n_soft": 677040, "n_hard": 1500625, "gain": "2.216"},
    {"rho": "0.95", "m": 72, "K": 128, "n_soft": 12082785, "n_hard": 26873856, "gain": "2.224"},
    {"rho": "0.98", "m": 181, "K": 329, "n_soft": 503167995, "n_hard": 1073283121, "gain": "2.133"},
]

rows = []
for rho, cl in zip(RHO, CLAIMED):
    m = solve_m(ALPHA, rho)
    K = solve_K(ALPHA, rho)
    n_soft = math.comb(K + 4, 4)
    n_hard = m ** 4
    rows.append({
        "rho": str(rho), "m": m, "K": K, "n_soft": n_soft, "n_hard": n_hard,
        "gain": str(F(n_hard, n_soft)),
        "claimed": cl,
        "matches": (m == cl["m"] and K == cl["K"] and n_soft == cl["n_soft"]
                    and n_hard == cl["n_hard"]),
    })

# ------------------------------------------------------------------ the limit
lam = -math.log(1 - 0.9 ** 0.25)
q90 = gamma4_quantile(0.9)
limit = 24 * (lam / q90) ** 4
lam99 = -math.log(1 - 0.99 ** 0.25)
q99 = gamma4_quantile(0.99)
limit99 = 24 * (lam99 / q99) ** 4

conv = []
for k in range(2, 8):
    rho_f = 1.0 - 10.0 ** (-k)
    rho = F(10 ** k - 1, 10 ** k)
    m = solve_m(ALPHA, rho, exact=(k <= 2))
    K = solve_K(ALPHA, rho, exact=(k <= 2))
    g = F(m ** 4, math.comb(K + 4, 4))
    conv.append({"eps": str(F(1, 10 ** k)), "rho": str(rho), "m": m, "K": K,
                 "gain": str(g), "gain_float": float(g),
                 "m_closed_form": lam / (1.0 - rho_f),
                 "K_over_inv_eps": K * (1.0 - rho_f)})

gains = [float(F(r["n_hard"], r["n_soft"])) for r in rows]
result: Dict = {
    "model": {
        "posterior": "p_r = (1-rho) rho^r per slot, four iid slots",
        "soft_count": "C(K+4,4) tuples with S <= K",
        "hard_count": "m^4 tuples from the top m words per slot",
        "calibration": "both at recall alpha = 9/10",
        "K_def": "min K with P(sum of 4 Geom(rho) <= K) >= alpha",
        "m_def": "min m with (1-rho^m)^4 >= alpha",
    },
    "table": rows,
    "table_all_match": all(r["matches"] for r in rows),
    "finite_rho": {
        "gains": gains,
        "min": min(gains), "max": max(gains),
        "argmax_rho": str(RHO[gains.index(max(gains))]),
        "monotone_decreasing": all(gains[i] >= gains[i + 1] for i in range(len(gains) - 1)),
        "exceeds_2_133": max(gains) > 2.133,
        "max_excess_over_2_133": max(gains) - 2.133,
    },
    "limit": {
        "lambda_alpha": lam, "q_alpha": q90, "constant": limit,
        "closed_form": "24 * (lambda_alpha / q_alpha)^4",
        "lambda_alpha_99": lam99, "q_alpha_99": q99, "constant_99": limit99,
        "convergence": conv,
        "max_abs_error_last3": max(abs(c["gain_float"] - limit) for c in conv[-3:]),
        "what_it_bounds": "enumeration-count ratio (= KDF ratio) at equal recall,"
                          " rho -> 1; not a finite-rho upper bound, not total work",
    },
    "verdict": {
        "n1_constant_reproduced": abs(gains[-1] - 2.133) < 0.001,
        "n1_called_it_a_bound": "refuted: 2.224 > 2.133 at rho=0.95, and the limit is"
                                " 2.1380, so 2.133 is neither a bound nor the limit",
        "true_limit": limit,
    },
}

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "n2_c4_result.json"), "w", encoding="utf-8") as fh:
    json.dump(result, fh, indent=1, sort_keys=True)
    fh.write("\n")
for r in rows:
    print(r["rho"], r["m"], r["K"], r["n_soft"], r["n_hard"], round(float(F(r["n_hard"], r["n_soft"])), 4), r["matches"])
print("limit", limit, "at 0.99:", limit99)
print("conv", [(c["rho"], round(c["gain_float"], 5)) for c in conv])
