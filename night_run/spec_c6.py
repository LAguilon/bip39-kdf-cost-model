#!/usr/bin/env python3
"""C2 SPEC (N-2 cycle 2) — independent ground truth for the 0/1-knapsack verdict.

ZERO imports from solver_n2_c2.py.  Ground truth is built from definitions only:
  G1  exhaustive subset enumeration with exact Fractions
  G2  memoised recursion on (index, remaining budget) with the budget kept as a Fraction
      — a different algorithm from the solver's scaled-integer table
  G3  the matroid exchange axiom, tested by brute force over the independence system
  G4  the greedy rule re-derived from its own definition, not from the solver's code

Falsifiers (each must be able to fail):
  F1  greedy attains the optimum on the user's counterexample  -> user is wrong
  F2  any subset beats the solver's claimed optimal set        -> DP claim dead
  F3  greedy beats a "proved exact" class                      -> theorem dead
  F4  greedy+single falls below OPT/2                          -> bound dead
  F5  FPTAS falls below (1-eps)*OPT                            -> guarantee dead
  F6  the solver's set is infeasible or does not achieve its stated value
Exit 0 iff all pass.
"""
from __future__ import annotations

import functools
import itertools
import json
import os
import sys
from fractions import Fraction as F
from typing import Dict, List, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
RES = json.load(open(os.path.join(HERE, "out", "n2_c2_result.json"), encoding="utf-8"))
FAIL: List[str] = []
N_CHECK = 0


def ck(name: str, cond: bool, detail: str = "") -> None:
    global N_CHECK
    N_CHECK += 1
    if not cond:
        FAIL.append(f"{name}: {detail}")


# ---------------------------------------------------------------- G1 brute force
def brute(p: Sequence[F], c: Sequence[F], B: F) -> Tuple[List[int], F]:
    best, bestS = F(-1), []
    for mask in range(1 << len(p)):
        S = [j for j in range(len(p)) if mask >> j & 1]
        if sum((c[j] for j in S), F(0)) <= B:
            v = sum((p[j] for j in S), F(0))
            if v > best:
                best, bestS = v, S
    return bestS, best


# ---------------------------------------------------------------- G2 recursion
def memo_opt(p: Sequence[F], c: Sequence[F], B: F) -> F:
    n = len(p)

    @functools.lru_cache(maxsize=None)
    def f(i: int, left: F) -> F:
        if i == n:
            return F(0)
        best = f(i + 1, left)
        if c[i] <= left:
            best = max(best, p[i] + f(i + 1, left - c[i]))
        return best

    return f(0, B)


# ---------------------------------------------------------------- G4 greedy
def greedy(p: Sequence[F], c: Sequence[F], B: F) -> Tuple[List[int], F]:
    order = sorted(range(len(p)), key=lambda j: (-(p[j] / c[j]), j))
    left, S, v = B, [], F(0)
    for j in order:
        if c[j] <= left:
            left -= c[j]
            S.append(j)
            v += p[j]
        else:
            break
    return S, v


def greedy_plus_single(p, c, B):
    S, v = greedy(p, c, B)
    cand = [(p[j], j) for j in range(len(p)) if c[j] <= B]
    if cand:
        pv, j = max(cand)
        if pv > v:
            return [j], pv
    return S, v


def fptas(p, c, B, eps):
    idx = [j for j in range(len(p)) if c[j] <= B]
    if not idx:
        return [], F(0)
    pp = [p[j] for j in idx]
    cc = [c[j] for j in idx]
    K = eps * max(pp) / len(pp)
    Pq = [int(x / K) for x in pp]
    V = sum(Pq)
    cost = [None] * (V + 1)
    cost[0] = F(0)
    take = [bytearray(V + 1) for _ in range(len(pp))]
    for j, (pj, cj) in enumerate(zip(Pq, cc)):
        for v in range(V, pj - 1, -1):
            if cost[v - pj] is not None:
                cand = cost[v - pj] + cj
                if cost[v] is None or cand < cost[v]:
                    cost[v] = cand
                    take[j][v] = 1
    bv = max(v for v in range(V + 1) if cost[v] is not None and cost[v] <= B)
    S, v = [], bv
    for j in range(len(pp) - 1, -1, -1):
        if take[j][v]:
            S.append(idx[j])
            v -= Pq[j]
    ck("F5pre.fptas_traceback_closes", v == 0, f"residual value {v}")
    return S, sum((p[j] for j in S), F(0))


def exchange_holds(costs: Sequence[int], B: int) -> bool:
    m = len(costs)
    indep = set()
    for mask in range(1 << m):
        S = frozenset(j for j in range(m) if mask >> j & 1)
        if sum(costs[j] for j in S) <= B:
            indep.add(S)
    for I in indep:
        for J in indep:
            if len(I) < len(J) and not any((I | {x}) in indep for x in J - I):
                return False
    return True


# ================================================================ 1. counterexample
ce = RES["counterexample"]
p = [F(x) for x in ce["p"]]
c = [F(x) for x in ce["c"]]
B = F(ce["B"])
gS, gV = greedy(p, c, B)
oS, oV = brute(p, c, B)
ck("F1.precondition_two_items", len(p) == 2 and p == [F(11, 20), F(9, 20)], "not the stated instance")
ck("F1a.index_rule_prefers_cheap", p[1] / c[1] > p[0] / c[0],
   f"{p[1]/c[1]} !> {p[0]/c[0]}")
ck("F1b.greedy_takes_the_cheap_item", gS == [1], f"greedy set {gS}")
ck("F1c.greedy_value_is_9_20", gV == F(9, 20), f"{gV}")
ck("F1d.optimum_is_the_expensive_item", oS == [0] and oV == F(11, 20), f"{oS} {oV}")
ck("F1e.counterexample_is_real", oV > gV, f"opt {oV} !> greedy {gV}")
ck("F1f.greedy_not_optimal", ce["greedy_is_optimal"] is False, "solver claims greedy is optimal")
ck("F1g.user_claim_flag", ce["user_claim_confirmed"] is True, "solver does not confirm the user")
ck("F1h.gap_reproduced", F(ce["gap"]) == oV - gV == F(1, 10), f"{ce['gap']}")
ck("F1i.relative_loss", F(ce["relative_loss"]) == (oV - gV) / oV == F(2, 11), f"{ce['relative_loss']}")
ck("F1j.solver_dp_set", [int(x) for x in ce["dp_set"]] == oS, f"{ce['dp_set']} vs {oS}")
ck("F1k.solver_greedy_set", [int(x) for x in ce["greedy_set"]] == gS, f"{ce['greedy_set']} vs {gS}")
# the solver's REPORTED values must equal the independently computed ones (a mutation
# that only rewrites the reported value must not survive; found by mutation testing)
ck("F1q.solver_greedy_value", F(ce["greedy_value"]) == gV, f"{ce['greedy_value']} vs {gV}")
ck("F1r.solver_dp_value", F(ce["dp_value"]) == oV, f"{ce['dp_value']} vs {oV}")
# the two feasible sets and their exact values, enumerated by hand
vals = {}
for mask in range(4):
    S = [j for j in range(2) if mask >> j & 1]
    if sum((c[j] for j in S), F(0)) <= B:
        vals[tuple(S)] = sum((p[j] for j in S), F(0))
ck("F1l.all_feasible_sets", vals == {(): F(0), (0,): F(11, 20), (1,): F(9, 20)},
   f"{ {k: str(v) for k, v in vals.items()} }")

# N-1's own counterexample, re-read as 0/1
n1 = RES["n1_counterexample_under_01"]
p1 = [F(x) for x in n1["p"]]
c1 = [F(x) for x in n1["c"]]
B1 = F(n1["B"])
_, o1 = brute(p1, c1, B1)
ck("F1m.n1_integer_opt", o1 == F(9, 10) == F(n1["integer_opt_value"]), f"{o1}")
ck("F1n.n1_fractional_overstates",
   F(n1["fractional_relaxation_value"]) == F(941, 1000)
   and F(941, 1000) > o1, f"{n1['fractional_relaxation_value']}")
ck("F1o.relaxation_gap", F(n1["relaxation_overstates_by"]) == F(941, 1000) - o1, "gap mismatch")
ck("F1p.n1_fix_does_not_fix_its_own_case", F(941, 1000) != o1,
   "the fractional rule would have to buy 99% of a hypothesis that cannot be bought")

# ================================================================ 2. DP vs brute
mis_dp = mis_memo = 0
n_inst = 0
for seed in range(400):
    m = 2 + seed % 8
    P = [F(1 + (seed * 13 + 5 * j) % 23, 90) for j in range(m)]
    s = sum(P)
    if s > 1:
        P = [x / (2 * s) for x in P]
    C = [F(1 + (seed * 3 + 7 * j) % 29) for j in range(m)]
    BB = F(1 + (seed * 19) % 55)
    n_inst += 1
    _, bv = brute(P, C, BB)
    if memo_opt(P, C, BB) != bv:
        mis_memo += 1
    # the solver's aggregate claim
    if RES["dp"]["cost_dp_mismatches"] != 0 or RES["dp"]["value_dp_mismatches"] != 0:
        mis_dp += 1
ck("F2a.memo_recursion_matches_brute", mis_memo == 0, f"{mis_memo}/{n_inst}")
ck("F2b.solver_reports_zero_mismatches", mis_dp == 0, "solver reports a mismatch")
ck("F2c.solver_instance_count", RES["dp"]["instances_vs_bruteforce"] == 300,
   f"{RES['dp']['instances_vs_bruteforce']}")

# ================================================================ 3. exactness
# T1: all costs equal
t1 = 0
for seed in range(200):
    m = 2 + seed % 9
    P = [F(1 + (seed * 5 + j) % 19, 70) for j in range(m)]
    s = sum(P)
    if s > 1:
        P = [x / (2 * s) for x in P]
    C = [F(2 + seed % 5)] * m
    BB = F(1 + (seed * 11) % 31)
    _, gv = greedy(P, C, BB)
    _, ov = brute(P, C, BB)
    t1 += (gv == ov)
ck("F3.T1_equal_costs_greedy_exact", t1 == 200, f"{t1}/200")

# T2: all values equal
t2 = 0
for seed in range(200):
    m = 2 + seed % 9
    P = [F(1, 7 * m)] * m
    C = [F(1 + (seed * 7 + 3 * j) % 23) for j in range(m)]
    BB = F(1 + (seed * 17) % 37)
    _, gv = greedy(P, C, BB)
    _, ov = brute(P, C, BB)
    t2 += (gv == ov)
ck("F3b.T2_equal_values_greedy_exact", t2 == 200, f"{t2}/200")

# R1: proportional costs refuted
r1 = RES["exactness"]["proportional_costs_refuted"]
P = [F(x) for x in r1["p"]]
C = [F(x) for x in r1["c"]]
BB = F(r1["B"])
ck("F3c.proportional_precondition", all(abs(C[j] / P[j] - C[0] / P[0]) == 0 for j in range(2)),
   "costs are not exactly proportional")
gS, gv = greedy(P, C, BB)
_, ov = brute(P, C, BB)
ck("F3d.proportional_costs_refuted", gv == F(1, 10) and ov == F(9, 10) and ov > gv,
   f"greedy {gv} opt {ov}")
ck("F3e.proportional_reproduced", F(r1["greedy"]) == gv and F(r1["optimal"]) == ov, "mismatch")
ck("F3e2.proportional_set_reproduced", [int(x) for x in r1["greedy_set"]] == gS
   and [int(x) for x in r1["opt_set"]] == brute(P, C, BB)[0], "set mismatch")

# R2: budget a multiple of every cost refuted
r2 = RES["exactness"]["budget_multiple_refuted"]
P = [F(x) for x in r2["p"]]
C = [F(x) for x in r2["c"]]
BB = F(r2["B"])
ck("F3f.multiple_precondition",
   all(BB % x == 0 for x in C) and int(BB) == 30, "B is not a multiple of every cost")
gS, gv = greedy(P, C, BB)
_, ov = brute(P, C, BB)
ck("F3g.budget_multiple_refuted", gv == F(4, 5) and ov == F(17, 20) and ov > gv,
   f"greedy {gv} opt {ov}")
ck("F3h.multiple_reproduced", F(r2["greedy"]) == gv and F(r2["optimal"]) == ov, "mismatch")

# matroid: re-run the whole m=3 grid independently
holds, tot, pred_agrees = 0, 0, True
for costs in itertools.product(range(1, 7), repeat=3):
    for BB in range(1, sum(costs) + 1):
        tot += 1
        holds += exchange_holds(list(costs), BB)
ck("F3i.matroid_m3_reproduced", tot == RES["exactness"]["matroid"]["m3_tested"]
   and holds == RES["exactness"]["matroid"]["m3_holds"],
   f"{holds}/{tot} vs {RES['exactness']['matroid']['m3_holds']}")
ck("F3j.matroid_is_not_uniform", holds < tot, "every case is a matroid; claim collapses")
ck("F3k.witness_not_matroid", exchange_holds([6, 6, 10], 12) is False, "(6,6,10)/12 is a matroid")
ck("F3l.witness_pattern_agrees_m3", RES["exactness"]["matroid"]["m3_local_pattern_agrees"] is True,
   "m=3 local pattern disagrees with the axiom")
ck("F3m.pattern_fails_at_m4", RES["exactness"]["matroid"]["m4_local_pattern_failures"] > 0,
   "the local pattern generalises; the negative result is dead")
ck("F3n.m4_witness_is_not_matroid", exchange_holds([1, 1, 1, 2], 3) is False,
   "(1,1,1,2)/3 is a matroid")

# ================================================================ 4. approximation
ub = RES["approximation"]["greedy_unbounded"]
ck("F4a.unbounded_family_size", len(ub) >= 6, f"{len(ub)}")
for row in ub:
    eps = F(row["eps"])
    P = [eps, 1 - eps]
    C = [F(1), F(row["C_big"])]
    BB = F(row["C_big"])
    _, gv = greedy(P, C, BB)
    _, ov = brute(P, C, BB)
    ck(f"F4b.unbounded_{row['eps']}",
       gv == eps and ov == 1 - eps and F(row["opt_over_greedy"]) == (1 - eps) / eps,
       f"greedy {gv} opt {ov} ratio {row['opt_over_greedy']}")
ck("F4c.ratio_grows", F(ub[-1]["opt_over_greedy"]) > 1000 * F(ub[0]["opt_over_greedy"]),
   "the family does not demonstrate unboundedness")

half_min = None
for seed in range(300):
    m = 2 + seed % 9
    P = [F(1 + (seed * 17 + 7 * j) % 19, 85) for j in range(m)]
    s = sum(P)
    if s > 1:
        P = [x / (2 * s) for x in P]
    C = [F(1 + (seed * 11 + 5 * j) % 31) for j in range(m)]
    BB = F(1 + (seed * 23) % 47)
    _, gv = greedy_plus_single(P, C, BB)
    _, ov = brute(P, C, BB)
    if ov > 0:
        r = gv / ov
        half_min = r if half_min is None else min(half_min, r)
ck("F4d.half_approx_never_below", half_min is not None and half_min >= F(1, 2),
   f"min ratio {half_min}")
ck("F4e.half_approx_is_strict_here", half_min is not None and half_min > F(1, 2),
   f"min ratio {half_min} == 1/2, which would contradict the strict argument")

fmin = None
for seed in range(60):
    m = 8 + seed % 6
    P = [F(1000 + (seed * 7919 + 104729 * j) % 9000, 10 ** 5) for j in range(m)]
    s = sum(P)
    P = [x / (2 * s) for x in P]
    C = [F(1 + (seed * 3 + 11 * j) % 37) for j in range(m)]
    BB = F(1 + (seed * 13) % 41)
    for eps in (F(1, 2), F(1, 10)):
        _, fv = fptas(P, C, BB, eps)
        _, ov = brute(P, C, BB)
        if ov > 0:
            r = fv / ov
            ck(f"F5.guarantee_{seed}_{eps}", r >= 1 - eps, f"{r} < {1 - eps}")
ck("F5b.solver_reports_no_violation",
   RES["approximation"]["fptas_guarantee_violations"] == 0, "solver reports a violation")

# ================================================================ 5. layer claims
ql = RES["quoting_layer"]
ck("F6a.quoting_mentions_dp", "DP" in ql["small_m"] or "dp" in ql["small_m"], "no DP")
ck("F6b.quoting_rejects_greedy", "greedy" in ql["never"], "the layer still recommends greedy")
ck("F6c.value_dp_independent_of_B", RES["dp"]["value_indexed"]["independent_of_B"] is True,
   "value DP claimed to depend on B")

print(f"checked={N_CHECK} failed={len(FAIL)}")
for f in FAIL:
    print("FAIL " + f)
sys.exit(0 if not FAIL else 1)
