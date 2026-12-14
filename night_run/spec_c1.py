#!/usr/bin/env python3
"""C1 SPEC — independent ground truth for Q1. ZERO imports from solver_c1.

Ground truth built without using the p/c rule:
  G1  E[T] from the recursion E = c_first + (1-p_first)*E[rest]  (disjoint model:
      the recursion is over the residual prior mass, so it is renormalisation-free)
  G2  exhaustive argmin over all 5! = 120 orders
  G3  Monte-Carlo with its own sampler and its own cumulative array
Falsifiers (each must be able to fail):
  F1  an order exists with E[T] strictly below the claimed order  -> theorem dead
  F2  recursion and closed form disagree                          -> harness error
  F3  conservation sum(c_j) != no-hit path cost                   -> model error
  F4  integral-budget counterexample does not reproduce           -> finding dead
  F5  fractional-knapsack reduced costs not all <= 0              -> threshold wrong
Exit 0 iff all pass.
"""
from __future__ import annotations

import itertools
import json
import sys
from fractions import Fraction as F
from typing import List, Sequence

RES = json.load(open("night_run/out/c1_result.json"))
FAIL: List[str] = []
N_CHECK = 0


def ck(name: str, cond: bool, detail: str = "") -> None:
    global N_CHECK
    N_CHECK += 1
    if not cond:
        FAIL.append(f"{name}: {detail}")


P = [F(5, 100), F(30, 100), F(2, 100), F(25, 100), F(15, 100)]
C = [F(900), F(8), F(120), F(30), F(1)]
N = 5


def et_rec(order: Sequence[int], s: F = F(1)) -> F:
    """Disjoint-model recursion with the running survival threaded as state.

    E(pi, s) = s*c_first + E(rest, s - p_first),  s = P(not yet hit).
    The naive form c_first + (1-p_first)*E(rest) is the INDEPENDENT-tests model and
    is numerically different; that confusion is exactly what F1k tests.
    """
    if not order:
        return F(0)
    j, rest = order[0], list(order[1:])
    return s * C[j] + et_rec(rest, s - P[j])


def et_closed(order: Sequence[int]) -> F:
    acc, pref = F(0), F(0)
    for j in order:
        acc += (1 - pref) * C[j]
        pref += P[j]
    return acc


orders = [list(o) for o in itertools.permutations(range(N))]
tab = {tuple(o): et_rec(o) for o in orders}
mism = [o for o in orders if et_rec(o) != et_closed(o)]
ck("F2.recursion_eq_closed_form", not mism, f"{len(mism)} mismatches")
ck("F2b.recursion_identity_spotcheck",
   et_rec([4, 1, 3, 2, 0]) ==
   C[4] + (1 - P[4]) * C[1] + (1 - P[4] - P[1]) * C[3]
   + (1 - P[4] - P[1] - P[3]) * C[2]
   + (1 - P[4] - P[1] - P[3] - P[2]) * C[0],
   "hand-expanded identity fails")

best = min(tab.values())
argmins = [o for o, v in tab.items() if v == best]
claimed = tuple(RES["smith_order"])
ck("F1.claimed_attains_min", claimed in argmins, f"claimed={claimed} ET={tab.get(claimed)} min={best}")
ck("F1b.no_order_beats_claim", not any(v < tab[claimed] for v in tab.values()), "a better order exists")
ck("F1c.value_reproduced", F(RES["ET_disjoint_smith"]) == tab[claimed],
   f"{RES['ET_disjoint_smith']} vs {tab[claimed]}")
ck("F1d.natural_reproduced", F(RES["ET_disjoint_natural"]) == et_rec(list(range(N))), "natural mismatch")
ck("F1e.ratio", F(RES["ratio_disjoint"]) == et_rec(list(range(N))) / tab[claimed], "ratio mismatch")
ck("F1f.census", RES["n_permutations"] == 120 and len(tab) == 120, "not 5!=120")
ck("F1g.tie_count", RES["argmin_ties_disjoint"] == len(argmins), "tie count mismatch")
ck("F1h.argmin_equals_claim_flag", RES["smith_is_argmin_disjoint"] == (argmins[0] == claimed), "flag mismatch")

# robustness: the same order must win under the independent-tests model
def et_indep(order: Sequence[int]) -> F:
    acc, s = F(0), F(1)
    for j in order:
        acc += s * C[j]
        s *= 1 - P[j]
    return acc


tab_b = {tuple(o): et_indep(o) for o in orders}
best_b = min(tab_b.values())
arg_b = [o for o, v in tab_b.items() if v == best_b]
ck("F1i.model_invariant_argmin", claimed in arg_b, f"indep argmin {arg_b[0]}")
ck("F1j.indep_value", F(RES["ET_indep_smith"]) == tab_b[claimed], "indep value mismatch")
ck("F1k.models_differ_numerically", tab[claimed] != tab_b[claimed],
   "the two models coincide; the distinction would be untested")

# ---------------------------------------------------------------- G3 Monte-Carlo
def mc(order: Sequence[int], trials: int = 200_000, seed: int = 999) -> float:
    import random
    rng = random.Random(seed)
    cum, acc = [], 0.0
    for x in P:
        acc += float(x); cum.append(acc)
    tot = 0.0
    for _ in range(trials):
        u = rng.random()
        if u >= acc:
            tot += float(sum(C)); continue
        k = 0
        while u >= cum[k]:
            k += 1
        pos = order.index(k)
        tot += float(sum(C[i] for i in order[: pos + 1]))
    return tot / trials


mc_s, mc_n = mc(list(claimed)), mc(list(range(N)))
ex_s, ex_n = float(tab[claimed]), float(et_rec(list(range(N))))
ck("G3.mc_smith_1pct", abs(mc_s - ex_s) / ex_s < 0.01, f"{mc_s:.3f} vs {ex_s:.3f}")
ck("G3b.mc_natural_1pct", abs(mc_n - ex_n) / ex_n < 0.01, f"{mc_n:.3f} vs {ex_n:.3f}")
ck("G3c.mc_order_preserved", mc_s < mc_n, f"{mc_s:.1f} !< {mc_n:.1f}")
ck("G3d.solver_mc_reproduces", abs(RES["mc_ET_smith"] - mc_s) / mc_s < 0.02,
   f"{RES['mc_ET_smith']:.2f} vs spec {mc_s:.2f}")

# ---------------------------------------------------------------- F3 conservation
no_hit = sum(C[j] for j in claimed)
ck("F3.conservation", no_hit == sum(C), f"{no_hit} vs {sum(C)}")
ck("F3b.T_max", F(RES["conservation_T_max"]) == sum(C), "T_max mismatch")
ck("F3c.survival_nonneg", all(1 - sum(P[i] for i in claimed[:m]) >= 0 for m in range(N + 1)),
   "prior mass exceeded 1 somewhere")

# ---------------------------------------------------------------- F4 counterexample
ce = RES["counterexample_integral_budget"]
p2 = [F(x) for x in ce["priors"]]
c2 = [F(x) for x in ce["costs"]]
B = F(ce["B"])


def hit_full(order, budget, p, c):
    left, acc, pref = budget, F(0), F(0)
    for j in order:
        if c[j] <= left:
            left -= c[j]; acc += (1 - pref) * p[j]; pref += p[j]
        else:
            break
    return acc


hs = hit_full(ce["smith_order"], B, p2, c2)
ha = hit_full(ce["alt_order"], B, p2, c2)
ck("F4.repro_smith", hs == F(ce["hit_smith"]), f"{hs} vs {ce['hit_smith']}")
ck("F4b.repro_alt", ha == F(ce["hit_alt"]), f"{ha} vs {ce['hit_alt']}")
ck("F4c.counterexample_real", ha > hs, f"alt {ha} not > smith {hs}")
ck("F4d.index_rule_prefers_cheap", p2[1] / c2[1] > p2[0] / c2[0], "index rule broken")

# ---------------------------------------------------------------- F5 fractional knapsack
fk = RES["frac_knapsack_B1000"]
lam = F(fk["lambda"])
B_K = F(1000)   # knapsack budget; NOT the counterexample budget B

tvec = {j: F(t) for j, t in fk["taken"]}
for j in range(N):
    t = tvec.get(j, F(0))
    ratio = P[j] / C[j]
    if t == 0:
        ck(f"F5.untaken_{j}_below_lambda", ratio <= lam, f"ratio {ratio} > lambda {lam}")
    elif t == 1:
        ck(f"F5.taken_{j}_above_lambda", ratio >= lam, f"ratio {ratio} < lambda {lam}")
    else:
        ck(f"F5.partial_{j}_equals_lambda", ratio == lam, f"ratio {ratio} != lambda {lam}")
ck("F5c.value_consistent", F(fk["value"]) == sum(F(t) * P[j] for j, t in fk["taken"]), "value mismatch")
ck("F5d.budget_saturated", sum(F(t) * C[j] for j, t in fk["taken"]) == B_K, "budget not saturated")
# independent optimality certificate: Lagrangian dual at lambda is an UPPER bound
# (weak duality); equality with the primal proves optimality. No greedy logic used.
dual = lam * B_K + sum(max(F(0), P[j] - lam * C[j]) for j in range(N))
ck("F5e.dual_equals_primal", dual == F(fk["value"]), f"dual {dual} != primal {fk['value']}")
# and the dual must dominate a random feasible point (weak-duality sanity)
for seed in range(3):
    import random as _r
    rr = _r.Random(seed)
    ts = [F(rr.randint(0, 100), 100) for _ in range(N)]
    cost = sum(ts[j] * C[j] for j in range(N))
    if cost <= B_K:
        ck(f"F5f.dual_dominates_feasible_{seed}",
           dual >= sum(ts[j] * P[j] for j in range(N)), "dual below a feasible point")


print(f"checked={N_CHECK} failed={len(FAIL)}")
for f in FAIL:
    print("FAIL " + f)
sys.exit(0 if not FAIL else 1)
