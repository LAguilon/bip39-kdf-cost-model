#!/usr/bin/env python3
"""C3 SOLVER (N-2 cycle 3) — non-disjoint grammar unions: the objective stops being additive.

WHY THIS IS THE RIGHT C3
------------------------
C2 concluded "0/1 knapsack, exact DP, greedy is wrong".  That conclusion rests on one
modelling assumption inherited from N-1: the hypotheses are DISJOINT, so P(hit) =
sum_{j in S} p_j.  A passphrase grammar is not disjoint.  If one string can be produced
by two derivation rules (ambiguity, optional separators, case-folding, leetspeak
normalisation), then testing rule j and rule k can test the SAME string twice:

    P(hit | S) = sum_{w in UNION_{j in S} A_j} q(w)          (q = true string mass)

which is a weighted COVERAGE function.  Coverage functions are monotone submodular, so:
  * the additive objective sum_j p_j OVERCOUNTS by the inclusion-exclusion correction,
  * the exact knapsack DP of C2 maximises the wrong functional,
  * and greedy by MARGINAL gain/cost — the rule C2 rejected — becomes the right heuristic.

The two cycles therefore do not contradict: they answer different questions, and the
branch is decided by whether the hypothesis family is a partition or a cover.

Model: universe U of N strings; hypothesis j covers A_j (a pattern with wildcards),
cost c_j = |A_j| (every string in the set is one full test), mass q(w) = 1/N uniform.
All arithmetic is integer counting — no Monte Carlo, no Hoeffding needed at this scale
(exact bitsets dominate any estimator; recorded as a deliberate choice).
"""
from __future__ import annotations

import itertools
import json
import os
from fractions import Fraction as F
from typing import Dict, List, Sequence, Set, Tuple

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
ALPHA = "abcdef"
LEN = 3
U = ["".join(t) for t in itertools.product(ALPHA, repeat=LEN)]
N = len(U)  # 216
IDX = {w: i for i, w in enumerate(U)}
FULL = (1 << N) - 1


def mask_of(pattern: str) -> int:
    """pattern: one char per position, '*' = wildcard."""
    m = 0
    for i, w in enumerate(U):
        if all(pc == "*" or pc == wc for pc, wc in zip(pattern, w)):
            m |= 1 << i
    return m


def popcount(x: int) -> int:
    return bin(x).count("1")


def coverage(S: Sequence[int], masks: Sequence[int]) -> int:
    u = 0
    for j in S:
        u |= masks[j]
    return popcount(u)


def brute(masks: Sequence[int], costs: Sequence[int], B: int) -> Tuple[List[int], int]:
    best, bestS = -1, []
    for r in range(len(masks) + 1):
        for S in itertools.combinations(range(len(masks)), r):
            if sum(costs[j] for j in S) <= B:
                cov = coverage(S, masks)
                if cov > best:
                    best, bestS = cov, list(S)
    return bestS, best


def additive_dp(masks, costs, B, q: F) -> Tuple[List[int], F]:
    """C2's algorithm applied to p_j = q*|A_j| — the wrong objective under overlap."""
    m = len(masks)
    p = [q * popcount(masks[j]) for j in range(m)]
    best = [[None] * (B + 1) for _ in range(m + 1)]
    for cap in range(B + 1):
        best[0][cap] = F(0)
    for i in range(1, m + 1):
        for cap in range(B + 1):
            cand = [best[i - 1][cap]]
            if cap >= costs[i - 1] and best[i - 1][cap - costs[i - 1]] is not None:
                cand.append(best[i - 1][cap - costs[i - 1]] + p[i - 1])
            cand = [x for x in cand if x is not None]
            best[i][cap] = max(cand) if cand else None
    S, cap = [], B
    for i in range(m, 0, -1):
        if best[i][cap] != best[i - 1][cap]:
            S.append(i - 1)
            cap -= costs[i - 1]
    return sorted(S), best[m][B]


def greedy_marginal(masks, costs, B) -> Tuple[List[int], int]:
    """Density of the MARGINAL gain.  Plus the best-single augmentation."""
    m = len(masks)
    chosen: List[int] = []
    cov = 0
    left = B
    while True:
        best, best_score = None, None
        for j in range(m):
            if j in chosen or costs[j] > left:
                continue
            gain = popcount(masks[j] & ~cov)
            if gain == 0:
                continue
            score = F(gain, costs[j])
            if best_score is None or score > best_score:
                best, best_score = j, score
        if best is None:
            break
        chosen.append(best)
        cov |= masks[best]
        left -= costs[best]
    # best single set
    singles = [(popcount(masks[j]), j) for j in range(m) if costs[j] <= B]
    if singles:
        c, j = max(singles)
        if c > popcount(cov):
            return [j], c
    return chosen, popcount(cov)


def incl_excl(S: Sequence[int], masks: Sequence[int]) -> int:
    """|union| by the alternating sum — computed directly, not by OR."""
    total = 0
    for r in range(1, len(S) + 1):
        s = 0
        for T in itertools.combinations(S, r):
            inter = FULL
            for j in T:
                inter &= masks[j]
            s += popcount(inter)
        total += s if r % 2 else -s
    return total


def submodular_ok(masks, costs, B, seed: int) -> bool:
    """Diminishing returns: f(A+x)-f(A) >= f(B+x)-f(B) for A subset B."""
    import random
    rng = random.Random(seed)
    m = len(masks)
    for _ in range(200):
        A = [j for j in range(m) if rng.random() < 0.3]
        Bb = A + [j for j in range(m) if j not in A and rng.random() < 0.3]
        x = rng.randrange(m)
        if x in Bb:
            continue
        fa = popcount(masks[x] & ~coverage_mask(A, masks))
        fb = popcount(masks[x] & ~coverage_mask(Bb, masks))
        if fa < fb:
            return False
    return True


def coverage_mask(S, masks) -> int:
    u = 0
    for j in S:
        u |= masks[j]
    return u


# ------------------------------------------------------------------ constructed witness
# A1 = A2 = {a??}, A3 = {b??}.  Equal cost 108, B = 216 = two sets.
# Additive: p1 = p2 = p3 = 1/2 -> any two, including the redundant pair -> true 1/2.
# True optimum: {A1, A3} -> 1.  Greedy on marginals takes A3 second -> 1.
W_MASKS = [mask_of("a**"), mask_of("a**"), mask_of("b**")]
W_COSTS = [popcount(W_MASKS[0])] * 3
W_B = 2 * W_COSTS[0]
w_add_S, w_add_v = additive_dp(W_MASKS, W_COSTS, W_B, F(1, N))
w_br_S, w_br_v = brute(W_MASKS, W_COSTS, W_B)
w_gr_S, w_gr_v = greedy_marginal(W_MASKS, W_COSTS, W_B)
witness = {
    "patterns": ["a**", "a**", "b**"],
    "costs": W_COSTS, "B": W_B,
    "additive_dp_set": w_add_S, "additive_dp_claimed": str(w_add_v),
    "additive_dp_true_coverage": coverage(w_add_S, W_MASKS),
    "optimum_set": w_br_S, "optimum_coverage": w_br_v,
    "greedy_set": w_gr_S, "greedy_coverage": w_gr_v,
    "additive_dp_is_wrong": coverage(w_add_S, W_MASKS) < w_br_v,
    "greedy_is_optimal": w_gr_v == w_br_v,
    "additive_overcount": str(w_add_v - F(coverage(w_add_S, W_MASKS), N)),
}

# ------------------------------------------------------------------ inclusion-exclusion
ie_rows = []
for S in ([0, 1], [0, 1, 2], [0, 2], [1, 2]):
    ie_rows.append({
        "S": S,
        "sum_p_counts": sum(popcount(W_MASKS[j]) for j in S),
        "union_exact": incl_excl(S, W_MASKS),
        "union_by_or": coverage(S, W_MASKS),
        "correction": sum(popcount(W_MASKS[j]) for j in S) - incl_excl(S, W_MASKS),
    })

# ------------------------------------------------------------------ random grammar instances
import random
rng = random.Random(20261213)
rows = []
add_wrong = 0
gr_ratios: List[F] = []
sub_ok = 0
for inst in range(120):
    m = 6 + inst % 5
    pats = []
    for _ in range(m):
        p = "".join(rng.choice(ALPHA + "*" * 3) for _ in range(LEN))
        if p.count("*") == LEN:
            p = rng.choice(ALPHA) + p[1:]
        pats.append(p)
    masks = [mask_of(p) for p in pats]
    costs = [popcount(x) for x in masks]
    if min(costs) == 0:
        continue
    B = rng.randint(min(costs), max(min(sum(costs), 3 * max(costs)), min(costs)))
    add_S, add_v = additive_dp(masks, costs, B, F(1, N))
    br_S, br_v = brute(masks, costs, B)
    gr_S, gr_v = greedy_marginal(masks, costs, B)
    add_true = coverage(add_S, masks)
    add_wrong += (add_true < br_v)
    if br_v > 0:
        gr_ratios.append(F(gr_v, br_v))
    sub_ok += submodular_ok(masks, costs, B, inst)
    rows.append({"m": m, "B": B, "additive_true": add_true, "opt": br_v,
                 "greedy": gr_v, "ie_check": incl_excl(list(range(m)), masks) == coverage(list(range(m)), masks)})

n_inst = len(rows)
min_ratio = min(gr_ratios) if gr_ratios else None
# 1 - 1/e is irrational; use a rational strictly below it so the check is conservative
ONE_MINUS_INV_E = F(632120558, 10 ** 9)   # 0.632120558 < 0.6321205588285577 = 1-1/e
HALF_BOUND = ONE_MINUS_INV_E / 2          # 0.316060279

result: Dict = {
    "model": "ambiguous grammar: P(hit|S) = q(union_{j in S} A_j), a weighted coverage function",
    "universe": {"alphabet": ALPHA, "length": LEN, "N": N},
    "witness": witness,
    "inclusion_exclusion": ie_rows,
    "random_instances": {
        "n": n_inst,
        "additive_dp_strictly_suboptimal": add_wrong,
        "additive_dp_failure_rate": str(F(add_wrong, n_inst)),
        "greedy_min_ratio": str(min_ratio) if min_ratio is not None else None,
        "greedy_bound": str(HALF_BOUND),
        "greedy_bound_holds": (min_ratio is not None and min_ratio >= HALF_BOUND),
        "submodularity_verified": sub_ok,
        "ie_identity_holds": all(r["ie_check"] for r in rows),
        "max_additive_overcount": str(max(
            (F(sum(popcount(masks[j]) for j in range(r["m"])), N) for r in rows), default=F(0))),
    },
    "theory": {
        "objective": "monotone submodular (coverage)",
        "knapsack_greedy": "(1-1/e)/2 for marginal-density greedy + best single",
        "sviridenko": "(1-1/e) with partial-solution enumeration",
        "inapproximability": "1-1/e for max coverage unless P=NP (Feige 1998)",
        "why_c2_differs": "disjoint hypotheses => additive => 0/1 knapsack => DP exact;"
                          " overlapping hypotheses => submodular => greedy with marginals",
    },
}

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "n2_c3_result.json"), "w", encoding="utf-8") as fh:
    json.dump(result, fh, indent=1, sort_keys=True)
    fh.write("\n")
print(json.dumps(witness, indent=1))
print("instances", n_inst, "additive wrong", add_wrong, "greedy min", min_ratio,
      "bound", HALF_BOUND, "submod ok", sub_ok)
