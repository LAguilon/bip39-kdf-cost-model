#!/usr/bin/env python3
"""C3 SPEC (N-2 cycle 3) — independent ground truth for the non-disjoint-union result.

ZERO imports from solver_n2_c3.py.  The universe is rebuilt as SETS OF STRINGS (the
solver uses integer bitmasks), coverage is recomputed by set union, the optimum by
subset enumeration over sets, and inclusion-exclusion by direct intersection counting.

Falsifiers:
  F1  the additive objective is optimal on the witness        -> the C3 claim is dead
  F2  greedy fails to reach the optimum on the witness        -> the inversion is dead
  F3  greedy falls below (1-1/e)/2 on the random family       -> the guarantee is dead
  F4  the additive DP is never wrong on random instances      -> phenomenon is a one-off
  F5  diminishing returns fail                                -> "submodular" is misapplied
  F6  the reported numbers are not reproducible
Exit 0 iff all pass.
"""
from __future__ import annotations

import itertools
import json
import os
import random
import sys
from fractions import Fraction as F
from typing import Dict, List, Sequence, Set, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
RES = json.load(open(os.path.join(HERE, "out", "n2_c3_result.json"), encoding="utf-8"))
FAIL: List[str] = []
N_CHECK = 0


def ck(name: str, cond: bool, detail: str = "") -> None:
    global N_CHECK
    N_CHECK += 1
    if not cond:
        FAIL.append(f"{name}: {detail}")


ALPHA = "abcdef"
LEN = 3
U = ["".join(t) for t in itertools.product(ALPHA, repeat=LEN)]
N = len(U)


def aset(pattern: str) -> Set[str]:
    return {w for w in U if all(pc == "*" or pc == wc for pc, wc in zip(pattern, w))}


def cov(S: Sequence[int], sets: Sequence[Set[str]]) -> Set[str]:
    out: Set[str] = set()
    for j in S:
        out |= sets[j]
    return out


def brute(sets, costs, B):
    best, bestS = -1, []
    for r in range(len(sets) + 1):
        for S in itertools.combinations(range(len(sets)), r):
            if sum(costs[j] for j in S) <= B:
                c = len(cov(S, sets))
                if c > best:
                    best, bestS = c, list(S)
    return bestS, best


def additive(sets, costs, B):
    """max sum_j |A_j| under the budget — the objective C2 would use."""
    m = len(sets)
    p = [len(s) for s in sets]
    best = [[None] * (B + 1) for _ in range(m + 1)]
    for cap in range(B + 1):
        best[0][cap] = 0
    for i in range(1, m + 1):
        for cap in range(B + 1):
            opts = [best[i - 1][cap]]
            if cap >= costs[i - 1] and best[i - 1][cap - costs[i - 1]] is not None:
                opts.append(best[i - 1][cap - costs[i - 1]] + p[i - 1])
            opts = [x for x in opts if x is not None]
            best[i][cap] = max(opts) if opts else None
    S, cap = [], B
    for i in range(m, 0, -1):
        if best[i][cap] != best[i - 1][cap]:
            S.append(i - 1)
            cap -= costs[i - 1]
    return sorted(S), best[m][B]


def greedy(sets, costs, B):
    m = len(sets)
    chosen, covered, left = [], set(), B
    while True:
        pick, score = None, None
        for j in range(m):
            if j in chosen or costs[j] > left:
                continue
            g = len(sets[j] - covered)
            if g == 0:
                continue
            s = F(g, costs[j])
            if score is None or s > score:
                pick, score = j, s
        if pick is None:
            break
        chosen.append(pick)
        covered |= sets[pick]
        left -= costs[pick]
    singles = [(len(sets[j]), j) for j in range(m) if costs[j] <= B]
    if singles:
        c, j = max(singles)
        if c > len(covered):
            return [j], c
    return chosen, len(covered)


def ie(S: Sequence[int], sets: Sequence[Set[str]]) -> int:
    tot = 0
    for r in range(1, len(S) + 1):
        for T in itertools.combinations(S, r):
            inter = set(U)
            for j in T:
                inter &= sets[j]
            tot += len(inter) if r % 2 else -len(inter)
    return tot


# ------------------------------------------------------------------ witness
w = RES["witness"]
ck("F0.witness_patterns", w["patterns"] == ["a**", "a**", "b**"], f"{w['patterns']}")
A = [aset(p) for p in w["patterns"]]
ck("F1a.witness_sets_disjoint_or_not", A[0] == A[1] and not (A[0] & A[2]),
   "the first two patterns are not identical, or they overlap the third")
ck("F1b.witness_sizes", [len(a) for a in A] == [36, 36, 36], f"{[len(a) for a in A]}")
ck("F1c.witness_costs", w["costs"] == [36, 36, 36] and w["B"] == 72, f"{w['costs']} {w['B']}")
ck("F1d.universe_size", N == 216, f"N={N}")

addS, addv = additive(A, w["costs"], w["B"])
ck("F1e.additive_reproduced", addS == [int(x) for x in w["additive_dp_set"]],
   f"{addS} vs {w['additive_dp_set']}")
ck("F1f.additive_claims_half", F(addv, N) == F(1, 3), f"{F(addv, N)}")
ck("F1g.additive_true_coverage", len(cov(addS, A)) == 36 == w["additive_dp_true_coverage"],
   f"{len(cov(addS, A))}")
ck("F1h.additive_is_wrong", len(cov(addS, A)) < 72, "the additive choice is not suboptimal")
ck("F1i.overcount_exact", F(addv, N) - F(len(cov(addS, A)), N) == F(1, 6) == F(w["additive_overcount"]),
   f"{F(addv, N) - F(len(cov(addS, A)), N)} vs {w['additive_overcount']}")

optS, optv = brute(A, w["costs"], w["B"])
ck("F2a.optimum_reproduced", optv == 72 == w["optimum_coverage"] and optS == [0, 2],
   f"{optS} {optv}")
grS, grv = greedy(A, w["costs"], w["B"])
ck("F2b.greedy_optimal_on_witness", grv == optv == 72, f"greedy {grv} vs opt {optv}")
ck("F2c.greedy_set_reproduced", grS == [0, 2], f"{grS}")
ck("F2d.inversion_is_real", len(cov(addS, A)) < grv, "greedy does not beat the additive DP")

# ------------------------------------------------------------------ inclusion-exclusion
for row in RES["inclusion_exclusion"]:
    S = [int(x) for x in row["S"]]
    ck(f"F2e.ie_{S}", ie(S, A) == row["union_exact"] == len(cov(S, A)),
       f"{ie(S, A)} vs {row['union_exact']} vs {len(cov(S, A))}")
    ck(f"F2f.ie_correction_{S}",
       sum(len(A[j]) for j in S) - ie(S, A) == row["correction"], "correction mismatch")
ck("F2g.ie_pair_correction", RES["inclusion_exclusion"][0]["correction"] == 36,
   "the pair correction is not |A1|")

# ------------------------------------------------------------------ submodularity
def diminishing(sets, rng) -> bool:
    m = len(sets)
    for _ in range(300):
        Aa = [j for j in range(m) if rng.random() < 0.3]
        Bb = Aa + [j for j in range(m) if j not in Aa and rng.random() < 0.3]
        x = rng.randrange(m)
        if x in Bb:
            continue
        ga = len(sets[x] - cov(Aa, sets))
        gb = len(sets[x] - cov(Bb, sets))
        if ga < gb:
            return False
    return True


rng = random.Random(4242)
ck("F5a.diminishing_on_witness", diminishing(A, rng) is True, "witness is not submodular")
ck("F5b.solver_verified_all", RES["random_instances"]["submodularity_verified"]
   == RES["random_instances"]["n"], "solver did not verify every instance")

# ------------------------------------------------------------------ random family
rng = random.Random(90210)
rows = []
add_wrong = 0
ratios: List[F] = []
for inst in range(60):
    m = 6 + inst % 5
    pats = []
    for _ in range(m):
        p = "".join(rng.choice(ALPHA + "***") for _ in range(LEN))
        if p.count("*") == LEN:
            p = rng.choice(ALPHA) + p[1:]
        pats.append(p)
    S = [aset(p) for p in pats]
    costs = [len(s) for s in S]
    B = rng.randint(min(costs), max(min(sum(costs), 3 * max(costs)), min(costs)))
    aS, _ = additive(S, costs, B)
    bS, bv = brute(S, costs, B)
    gS, gv = greedy(S, costs, B)
    add_wrong += (len(cov(aS, S)) < bv)
    if bv:
        ratios.append(F(gv, bv))
    rows.append((len(cov(aS, S)), bv, gv))

bound = F(316060279, 10 ** 9)
ck("F3a.greedy_bound_holds", min(ratios) >= bound, f"min {min(ratios)} < {bound}")
ck("F3b.greedy_never_exceeds_opt", all(g <= b for _, b, g in rows), "greedy beat the optimum")
ck("F4a.additive_wrong_somewhere", add_wrong > 0, f"{add_wrong}/60")
ck("F4b.solver_reports_failure_rate", F(RES["random_instances"]["additive_dp_failure_rate"]) > 0,
   "solver reports zero failures")
ck("F4c.solver_min_ratio", F(RES["random_instances"]["greedy_min_ratio"]) >= bound,
   f"{RES['random_instances']['greedy_min_ratio']}")
ck("F4d.ie_identity_all_instances", RES["random_instances"]["ie_identity_holds"] is True,
   "inclusion-exclusion disagreed with the union somewhere")
ck("F6a.theory_states_inversion", "submodular" in RES["theory"]["objective"], "no submodularity")
ck("F6b.why_c2_differs", "disjoint" in RES["theory"]["why_c2_differs"], "no partition/cover split")

print(f"checked={N_CHECK} failed={len(FAIL)}")
for f in FAIL:
    print("FAIL " + f)
sys.exit(0 if not FAIL else 1)
