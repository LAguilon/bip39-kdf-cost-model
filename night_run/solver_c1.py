#!/usr/bin/env python3
"""C1 solver — Q1: sequential search over heterogeneous DISJOINT sub-spaces.

Model A (declared, "disjoint"): priors p_j with sum <= 1, single true hypothesis or
none.  Survival after probing a prefix P is 1 - sum_{i in P} p_i.  Hence
    E[T](pi) = sum_j (1 - sum_{i<j} p_i) * c_j .
Model B (independent tests, for robustness only): survival = prod_{i<j}(1-p_i).

Both are graded: the Smith claim must hold under both, the numbers differ.
Outputs night_run/out/c1_result.json. No imports from any spec/grader.
"""
from __future__ import annotations

import itertools
import json
import random
from fractions import Fraction as F
from typing import Dict, List, Sequence

P5: List[F] = [F(5, 100), F(30, 100), F(2, 100), F(25, 100), F(15, 100)]
C5: List[F] = [F(900), F(8), F(120), F(30), F(1)]


def et_disjoint(order: Sequence[int], p: Sequence[F], c: Sequence[F]) -> F:
    acc, pref = F(0), F(0)
    for j in order:
        acc += (1 - pref) * c[j]
        pref += p[j]
    return acc


def et_indep(order: Sequence[int], p: Sequence[F], c: Sequence[F]) -> F:
    acc, s = F(0), F(1)
    for j in order:
        acc += s * c[j]
        s *= 1 - p[j]
    return acc


def smith_order(p: Sequence[F], c: Sequence[F]) -> List[int]:
    return sorted(range(len(p)), key=lambda j: (-(p[j] / c[j]), j))


def hit_prob_full(order: Sequence[int], budget: F, p: Sequence[F], c: Sequence[F]) -> F:
    left, acc, pref = budget, F(0), F(0)
    for j in order:
        if c[j] <= left:
            left -= c[j]
            acc += (1 - pref) * p[j]
            pref += p[j]
        else:
            break
    return acc


def frac_knapsack(budget: F, p: Sequence[F], c: Sequence[F]) -> Dict[str, object]:
    order = smith_order(p, c)
    left, val, taken, lam = budget, F(0), [], F(0)
    for j in order:
        if left <= 0:
            break
        t = min(F(1), left / c[j])
        val += t * p[j]
        left -= t * c[j]
        taken.append([j, str(t)])
        if t < 1:
            lam = p[j] / c[j]
    return {"order": order, "value": str(val), "taken": taken, "lambda": str(lam)}


def mc_et(order: Sequence[int], p: Sequence[F], c: Sequence[F],
          trials: int = 400_000, seed: int = 20261213) -> float:
    """Independent sampler: one categorical draw per trial, then walk the order."""
    rng = random.Random(seed)
    bounds, cum = [], 0.0
    for x in p:
        cum += float(x)
        bounds.append(cum)
    tot = 0.0
    for _ in range(trials):
        u = rng.random()
        if u >= cum:
            tot += float(sum(c))
            continue
        k = 0
        while u >= bounds[k]:
            k += 1
        pos = order.index(k)
        tot += float(sum(c[i] for i in order[: pos + 1]))
    return tot / trials


def main() -> None:
    so = smith_order(P5, C5)
    natural = list(range(len(P5)))
    rows_a = sorted(((list(o), et_disjoint(o, P5, C5)) for o in itertools.permutations(natural)),
                    key=lambda r: (r[1], r[0]))
    rows_b = sorted(((list(o), et_indep(o, P5, C5)) for o in itertools.permutations(natural)),
                    key=lambda r: (r[1], r[0]))

    # Counterexample to "maximises hit probability per MWh under ANY budget B",
    # integral (whole-hypothesis) model, B = 100 ev.
    P2, C2 = [F(90, 100), F(5, 100)], [F(100), F(1)]
    s2 = smith_order(P2, C2)
    a2 = [0, 1] if s2 == [1, 0] else [1, 0]
    ce = {
        "B": "100",
        "priors": [str(x) for x in P2],
        "costs": [str(x) for x in C2],
        "smith_order": s2,
        "hit_smith": str(hit_prob_full(s2, F(100), P2, C2)),
        "alt_order": a2,
        "hit_alt": str(hit_prob_full(a2, F(100), P2, C2)),
    }

    out = {
        "model": "disjoint/additive survival",
        "mixture": {"p": [str(x) for x in P5], "c": [str(x) for x in C5]},
        "index_p_over_c": [str(P5[j] / C5[j]) for j in range(len(P5))],
        "smith_order": so,
        "ET_disjoint_smith": str(et_disjoint(so, P5, C5)),
        "ET_disjoint_natural": str(et_disjoint(natural, P5, C5)),
        "ratio_disjoint": str(et_disjoint(natural, P5, C5) / et_disjoint(so, P5, C5)),
        "ET_indep_smith": str(et_indep(so, P5, C5)),
        "ET_indep_natural": str(et_indep(natural, P5, C5)),
        "ratio_indep": str(et_indep(natural, P5, C5) / et_indep(so, P5, C5)),
        "best_disjoint": rows_a[0][0],
        "best_indep": rows_b[0][0],
        "smith_is_argmin_disjoint": rows_a[0][0] == so,
        "smith_is_argmin_indep": rows_b[0][0] == so,
        "argmin_ties_disjoint": sum(1 for _, v in rows_a if v == rows_a[0][1]),
        "n_permutations": len(rows_a),
        "top3_disjoint": [[o, str(v)] for o, v in rows_a[:3]],
        "conservation_T_max": str(sum(C5)),
        "mc_ET_smith": mc_et(so, P5, C5),
        "mc_ET_natural": mc_et(natural, P5, C5),
        "frac_knapsack_B1000": frac_knapsack(F(1000), P5, C5),
        "counterexample_integral_budget": ce,
    }
    with open("night_run/out/c1_result.json", "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
