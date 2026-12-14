#!/usr/bin/env python3
"""C2 SOLVER (N-2 cycle 2) — is the greedy p/c replacement for Smith correct?

Model (inherited from N-1 C1, but made explicit here):
  m disjoint hypotheses, prior p_j > 0 with sum p_j <= 1, full-search cost c_j > 0.
  A policy commits to a set S searched on the no-hit path; the budget binds there:
      sum_{j in S} c_j <= B.
  Because the only feedback is the terminal event "hit", adaptivity buys nothing:
  every adaptive policy is equivalent to a fixed S (stop on hit, continue on miss),
  and P(hit) = sum_{j in S} p_j.  So the quoting problem is EXACTLY 0/1 knapsack.

Everything below uses Fraction arithmetic.  No float touches a decision.
"""
from __future__ import annotations

import itertools
import json
import math
import os
from fractions import Fraction as F
from typing import Dict, List, Optional, Sequence, Tuple

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")


# ------------------------------------------------------------------ primitives
def lcm(a: int, b: int) -> int:
    return a // math.gcd(a, b) * b


def scale_costs(c: Sequence[F]) -> Tuple[List[int], int, int]:
    """Integer weights w_j = c_j * L and integer budget W = floor(B * L)."""
    L = 1
    for x in c:
        L = lcm(L, x.denominator)
    return [int(x * L) for x in c], L


def greedy(p: Sequence[F], c: Sequence[F], B: F) -> Tuple[List[int], F]:
    """Density order p_j/c_j descending, take while it fits, stop at first miss."""
    order = sorted(range(len(p)), key=lambda j: (-(p[j] / c[j]), j))
    left, S, val = B, [], F(0)
    for j in order:
        if c[j] <= left:
            left -= c[j]
            S.append(j)
            val += p[j]
        else:
            break
    return S, val


def dp_exact(p: Sequence[F], c: Sequence[F], B: F) -> Tuple[List[int], F]:
    """0/1 knapsack, cost-indexed DP.  Time O(m W), space O(m W) for traceback."""
    w, L = scale_costs(c)
    W = int(B * L)  # floor: sum w_j <= B*L with integers <=> <= floor(B*L)
    m = len(p)
    if W < 0:
        return [], F(0)
    NEG = None
    best: List[List[Optional[F]]] = [[NEG] * (W + 1) for _ in range(m + 1)]
    for cap in range(W + 1):
        best[0][cap] = F(0)
    for i in range(1, m + 1):
        wi, pi = w[i - 1], p[i - 1]
        for cap in range(W + 1):
            skip = best[i - 1][cap]
            take = best[i - 1][cap - wi] + pi if cap >= wi and best[i - 1][cap - wi] is not None else None
            cand = [x for x in (skip, take) if x is not None]
            best[i][cap] = max(cand) if cand else None
    if best[m][W] is None:
        return [], F(0)
    S, cap = [], W
    for i in range(m, 0, -1):
        if best[i][cap] != best[i - 1][cap]:
            S.append(i - 1)
            cap -= w[i - 1]
    S.reverse()
    return S, best[m][W]


def dp_value(p: Sequence[F], c: Sequence[F], B: F) -> Tuple[List[int], F]:
    """Value-indexed DP: min cost to reach each attainable value.  O(m * V), V = sum P_j.
    Because sum p_j <= 1, V <= D (the common denominator) — independent of B.

    Traceback uses an explicit 2-D take table.  A 1-D backpointer array is WRONG here:
    when cost[v-pj] is improved later in the same pass by the same item, the stored
    chain re-uses item j twice (the classic 0/1 aliasing bug).  Caught by self-check.
    """
    D = 1
    for x in p:
        D = lcm(D, x.denominator)
    P = [int(x * D) for x in p]
    V = sum(P)
    cost: List[Optional[F]] = [None] * (V + 1)
    cost[0] = F(0)
    take = [bytearray(V + 1) for _ in range(len(p))]
    for j, (pj, cj) in enumerate(zip(P, p)):
        row = take[j]
        for v in range(V, pj - 1, -1):
            if cost[v - pj] is not None:
                cand = cost[v - pj] + c[j]
                if cost[v] is None or cand < cost[v]:
                    cost[v] = cand
                    row[v] = 1
    bestv = max(v for v in range(V + 1) if cost[v] is not None and cost[v] <= B)
    S, v = [], bestv
    for j in range(len(p) - 1, -1, -1):
        if take[j][v]:
            S.append(j)
            v -= P[j]
    S.reverse()
    assert v == 0, "value-DP traceback did not reach value 0"
    return S, F(bestv, D)


def brute(p: Sequence[F], c: Sequence[F], B: F) -> Tuple[List[int], F]:
    m = len(p)
    best, bestS = F(-1), []
    for mask in range(1 << m):
        S = [j for j in range(m) if mask >> j & 1]
        if sum((c[j] for j in S), F(0)) <= B:
            v = sum((p[j] for j in S), F(0))
            if v > best:
                best, bestS = v, S
    return bestS, best


def greedy_plus_single(p: Sequence[F], c: Sequence[F], B: F) -> Tuple[List[int], F]:
    S, v = greedy(p, c, B)
    best_j, best_v = -1, F(0)
    for j in range(len(p)):
        if c[j] <= B and p[j] > best_v:
            best_j, best_v = j, p[j]
    if best_v > v:
        return [best_j], best_v
    return S, v


def fptas(p: Sequence[F], c: Sequence[F], B: F, eps: F) -> Tuple[List[int], F]:
    """Sahni-style profit scaling.  Preprocessing: drop items with c_j > B (they can
    never appear in a feasible set), which is what makes p_max <= OPT."""
    idx = [j for j in range(len(p)) if c[j] <= B]
    if not idx:
        return [], F(0)
    pp = [p[j] for j in idx]
    cc = [c[j] for j in idx]
    pmax = max(pp)
    K = eps * pmax / len(pp)
    Pq = [int(x / K) for x in pp]  # floor
    V = sum(Pq)
    cost: List[Optional[F]] = [None] * (V + 1)
    cost[0] = F(0)
    take = [bytearray(V + 1) for _ in range(len(pp))]
    for j, (pj, cj) in enumerate(zip(Pq, cc)):
        row = take[j]
        for v in range(V, pj - 1, -1):
            if cost[v - pj] is not None:
                cand = cost[v - pj] + cj
                if cost[v] is None or cand < cost[v]:
                    cost[v] = cand
                    row[v] = 1
    bestv = max(v for v in range(V + 1) if cost[v] is not None and cost[v] <= B)
    S, v = [], bestv
    for j in range(len(pp) - 1, -1, -1):
        if take[j][v]:
            S.append(idx[j])
            v -= Pq[j]
    assert v == 0, "FPTAS traceback did not reach value 0"
    return sorted(S), sum((p[j] for j in S), F(0))


def exchange_holds(costs: Sequence[int], B: int) -> bool:
    """Independence system {S : sum c_S <= B}: check the matroid exchange axiom
    exhaustively over all independent pairs."""
    m = len(costs)
    indep = []
    for mask in range(1 << m):
        S = [j for j in range(m) if mask >> j & 1]
        if sum(costs[j] for j in S) <= B:
            indep.append(frozenset(S))
    for I in indep:
        for J in indep:
            if len(I) < len(J):
                if not any((I | {x}) in set(indep) for x in J - I):
                    return False
    return True


# ------------------------------------------------------------------ 1. counterexample
P_CE = [F(55, 100), F(45, 100)]
C_CE = [F(100), F(40)]
B_CE = F(100)

gS, gV = greedy(P_CE, C_CE, B_CE)
dS, dV = dp_exact(P_CE, C_CE, B_CE)
bS, bV = brute(P_CE, C_CE, B_CE)
ratios = [P_CE[j] / C_CE[j] for j in range(2)]

counterexample = {
    "p": [str(x) for x in P_CE],
    "c": [str(x) for x in C_CE],
    "B": str(B_CE),
    "ratios": [str(x) for x in ratios],
    "greedy_set": gS, "greedy_value": str(gV),
    "dp_set": dS, "dp_value": str(dV),
    "brute_set": bS, "brute_value": str(bV),
    "gap": str(dV - gV),
    "relative_loss": str((dV - gV) / dV),
    "greedy_is_optimal": gV == dV,
    "user_claim_confirmed": (gV == F(45, 100) and dV == F(55, 100)),
}

# N-1's own counterexample, re-read under 0/1 semantics
P_N1 = [F(90, 100), F(5, 100)]
C_N1 = [F(100), F(1)]
B_N1 = F(100)
n1_dp = dp_exact(P_N1, C_N1, B_N1)
n1_frac = F(5, 100) + (F(99, 100)) * F(90, 100)  # fractional relaxation: buy hyp1 fully,
# then 99/100 of hyp0 with the remaining 99 units of budget
n1 = {
    "p": [str(x) for x in P_N1], "c": [str(x) for x in C_N1], "B": str(B_N1),
    "integer_opt_value": str(n1_dp[1]), "integer_opt_set": n1_dp[0],
    "fractional_relaxation_value": str(n1_frac),
    "relaxation_overstates_by": str(n1_frac - n1_dp[1]),
    "relaxation_is_unimplementable": True,
}

# ------------------------------------------------------------------ 2. DP validation
mismatch_dp = 0
mismatch_val = 0
n_inst = 0
for seed in range(300):
    m = 2 + seed % 7
    P = [F(1 + (seed * 7 + 3 * j) % 11, 40) for j in range(m)]
    if sum(P) > 1:
        P = [x / (2 * sum(P)) for x in P]
    C = [F(1 + (seed * 5 + 7 * j) % 17) for j in range(m)]
    B = F(1 + (seed * 11) % 40)
    n_inst += 1
    _, dv = dp_exact(P, C, B)
    _, bv = brute(P, C, B)
    _, vv = dp_value(P, C, B)
    if dv != bv:
        mismatch_dp += 1
    if vv != bv:
        mismatch_val += 1

# ------------------------------------------------------------------ 3. exactness conditions
# T1: all costs equal
eq_cost_ok = eq_cost_n = 0
for seed in range(200):
    m = 2 + seed % 8
    P = [F(1 + (seed * 3 + j) % 13, 60) for j in range(m)]
    if sum(P) > 1:
        P = [x / (2 * sum(P)) for x in P]
    c0 = F(1 + seed % 9)
    C = [c0] * m
    B = F(1 + (seed * 7) % 25)
    eq_cost_n += 1
    _, gv = greedy(P, C, B)
    _, bv = brute(P, C, B)
    eq_cost_ok += (gv == bv)

# T2: all values equal
eq_val_ok = eq_val_n = 0
for seed in range(200):
    m = 2 + seed % 8
    p0 = F(1, 5 * m)
    P = [p0] * m
    C = [F(1 + (seed * 3 + 5 * j) % 19) for j in range(m)]
    B = F(1 + (seed * 13) % 30)
    eq_val_n += 1
    _, gv = greedy(P, C, B)
    _, bv = brute(P, C, B)
    eq_val_ok += (gv == bv)

# R1: costs proportional to priors is NOT sufficient
P_R1, C_R1, B_R1 = [F(1, 10), F(9, 10)], [F(10), F(90)], F(95)
r1 = {"p": [str(x) for x in P_R1], "c": [str(x) for x in C_R1], "B": str(B_R1),
      "greedy": str(greedy(P_R1, C_R1, B_R1)[1]), "optimal": str(brute(P_R1, C_R1, B_R1)[1]),
      "greedy_set": greedy(P_R1, C_R1, B_R1)[0], "opt_set": brute(P_R1, C_R1, B_R1)[0]}

# R2: B a multiple of every c_j is NOT sufficient (B = lcm here)
P_R2, C_R2, B_R2 = [F(1, 2), F(3, 10), F(35, 100)], [F(6), F(10), F(15)], F(30)
r2 = {"p": [str(x) for x in P_R2], "c": [str(x) for x in C_R2], "B": str(B_R2),
      "lcm": 30, "B_is_multiple_of_all": all(B_R2 % x == 0 for x in C_R2),
      "greedy": str(greedy(P_R2, C_R2, B_R2)[1]), "greedy_set": greedy(P_R2, C_R2, B_R2)[0],
      "optimal": str(brute(P_R2, C_R2, B_R2)[1]), "opt_set": brute(P_R2, C_R2, B_R2)[0]}

# matroid: exhaustive characterisation over small cost vectors.
# Witness pattern for a failed exchange, smallest form: three distinct elements b,x,y with
# x <= y, x+y <= B, b <= B, b+x > B.  Then I={b} (size 1) and J={x,y} (size 2) are both
# feasible and no exchange works.  At m=3 this is the ONLY failure mode (verified on the
# whole grid, 0 disagreements).  At m=4 it is not: see matroid4_bad.
def matroid_pred(costs: Sequence[int], B: int) -> bool:
    n = len(costs)
    for i, j, k in itertools.permutations(range(n), 3):
        b, x, y = costs[i], costs[j], costs[k]
        if x <= y and x + y <= B and b <= B and b + x > B:
            return False
    return True


matroid_hold, matroid_total, matroid_pred_true, counter_ex = 0, 0, 0, None
for costs in itertools.product(range(1, 7), repeat=3):
    for B in range(1, sum(costs) + 1):
        matroid_total += 1
        h = exchange_holds(list(costs), B)
        pred = matroid_pred(list(costs), B)
        matroid_hold += h
        matroid_pred_true += pred
        if h != pred:
            counter_ex = counter_ex or (list(costs), B, f"exchange={h} pred={pred}")

# The m=3 pattern does NOT generalise: at m=4 there are failures with |I|=2 < |J|=3.
matroid4_hold, matroid4_total, matroid4_ex, matroid4_bad = 0, 0, None, 0
for costs in itertools.product(range(1, 5), repeat=4):
    for B in range(1, sum(costs) + 1):
        matroid4_total += 1
        h = exchange_holds(list(costs), B)
        p = matroid_pred(list(costs), B)
        matroid4_hold += h
        if h != p:
            matroid4_bad += 1
            matroid4_ex = matroid4_ex or (list(costs), B, f"exchange={h} pred={p}")

# ------------------------------------------------------------------ 4. approximation
unbounded = []
for k in range(1, 8):
    eps = F(1, 10 ** k)
    Cbig = int(1 / eps) + 1 if False else math.ceil(F(1 - eps) / eps) + 1
    P = [eps, 1 - eps]
    C = [F(1), F(Cbig)]
    B = F(Cbig)
    _, gv = greedy(P, C, B)
    _, ov = brute(P, C, B)
    unbounded.append({"eps": str(eps), "C_big": Cbig, "greedy": str(gv), "optimal": str(ov),
                      "opt_over_greedy": str(ov / gv)})  # gv = eps > 0 always

half_ratios = []
for seed in range(400):
    m = 2 + seed % 9
    P = [F(1 + (seed * 11 + 3 * j) % 17, 80) for j in range(m)]
    if sum(P) > 1:
        P = [x / (2 * sum(P)) for x in P]
    C = [F(1 + (seed * 7 + 5 * j) % 23) for j in range(m)]
    B = F(1 + (seed * 13) % 50)
    _, gsv = greedy_plus_single(P, C, B)
    _, ov = brute(P, C, B)
    if ov > 0:  # ov == 0: no single item fits, every policy scores 0, ratio undefined
        half_ratios.append(gsv / ov)

# FPTAS guarantee, on instances coarse enough to actually lose precision
fptas_ratios = []
fptas_by_eps: Dict[str, List[F]] = {}
for eps in (F(1, 2), F(1, 4), F(1, 10), F(1, 100)):
    rs: List[F] = []
    for seed in range(40):
        m = 8 + seed % 7
        P = [F(1000 + (seed * 7919 + 104729 * j) % 9000, 10 ** 5) for j in range(m)]
        s = sum(P)
        P = [x / (2 * s) for x in P]          # sum p = 1/2, fine-grained denominator
        C = [F(1 + (seed * 3 + 11 * j) % 37) for j in range(m)]
        B = F(1 + (seed * 17) % 45)
        _, fv = fptas(P, C, B, eps)
        _, ov = brute(P, C, B)
        if ov > 0:
            rs.append(fv / ov)
            fptas_ratios.append(fv / ov)
    fptas_by_eps[str(eps)] = [min(rs), len(rs)]

result: Dict = {
    "model": "disjoint hypotheses, hard budget on the no-hit path => 0/1 knapsack",
    "counterexample": counterexample,
    "n1_counterexample_under_01": n1,
    "dp": {
        "cost_indexed": {"time": "O(m*W), W = B*L (L = lcm of cost denominators)",
                         "space": "O(m*W) with traceback, O(W) without",
                         "pseudopolynomial": True},
        "value_indexed": {"time": "O(m*V), V = sum_j P_j <= D = common denominator of p",
                          "independent_of_B": True,
                          "why": "sum p_j <= 1 bounds the value axis by 1, not by B"},
        "instances_vs_bruteforce": n_inst,
        "cost_dp_mismatches": mismatch_dp,
        "value_dp_mismatches": mismatch_val,
    },
    "exactness": {
        "equal_costs": {"n": eq_cost_n, "greedy_optimal": eq_cost_ok},
        "equal_values": {"n": eq_val_n, "greedy_optimal": eq_val_ok},
        "proportional_costs_refuted": r1,
        "budget_multiple_refuted": r2,
        "matroid": {"m3_tested": matroid_total, "m3_holds": matroid_hold,
                    "m3_local_pattern_agrees": counter_ex is None,
                    "m3_disagreement": counter_ex,
                    "m4_tested": matroid4_total, "m4_holds": matroid4_hold,
                    "m4_local_pattern_failures": matroid4_bad,
                    "m4_witness": matroid4_ex,
                    "witness_m3": "(6,6,10) at B=12: I={10}, J={6,6}, 16 > 12",
                    "why_it_does_not_help": "Rado-Edmonds guarantees greedy by VALUE; the"
                                            " density order equals the value order only when"
                                            " costs are equal, which is Theorem T1"},
    },
    "approximation": {
        "greedy_unbounded": unbounded,
        "greedy_plus_single_min_ratio": str(min(half_ratios)),
        "greedy_plus_single_n": len(half_ratios),
        "fptas_min_ratio_eps_0.1": str(min(fptas_ratios)),
        "fptas_by_eps": {k: [str(v[0]), v[1]] for k, v in fptas_by_eps.items()},
        "fptas_guarantee_violations": sum(
            1 for k, v in fptas_by_eps.items() if v[0] < 1 - F(k)),
        "fptas_n": len(fptas_ratios),
    },
    "quoting_layer": {
        "small_m": "cost DP, exact, O(m*B) — and its backward difference V[b]-V[b-1] IS the"
                   " marginal price of budget, which is what a quote needs",
        "large_m_small_B": "cost DP still exact; W = B/gcd(c) after dividing by the gcd",
        "large_m_large_B": "branch and bound on the Dantzig (LP) bound, exact; or FPTAS"
                           " O(m^3/eps) with a certified (1-eps) guarantee; the 1/2-approx"
                           " greedy+max-single as the O(m log m) floor",
        "never": "greedy p/c alone — unbounded error, and its fractional dual lambda prices"
                 " budget that cannot actually be spent",
    },
}

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "n2_c2_result.json"), "w", encoding="utf-8") as fh:
    json.dump(result, fh, indent=1, sort_keys=True)
    fh.write("\n")
print(json.dumps({k: result[k] for k in ("counterexample",)}, indent=1))
print("dp mismatches:", mismatch_dp, mismatch_val, "matroid:", matroid_hold, "/", matroid_total)
print("greedy+single min ratio:", min(half_ratios), " fptas min ratio:", min(fptas_ratios))
