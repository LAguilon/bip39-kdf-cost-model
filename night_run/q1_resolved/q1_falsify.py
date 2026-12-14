#!/usr/bin/env python3
"""Q1(a) — FALSIFICATION: no scalar threshold on p/c recovers the optimum.

THE CLAIM UNDER TEST (N-1, carried into the brief): "sort by p/c and take greedily,
with a scalar threshold lambda, is optimal".  The claim is true in the *divisible*
model (q1_divisible.py) and false in the *indivisible* one.  This file kills it in the
indivisible model on its own counterexample, exactly:

    B = 100,  p = (0.90, 0.05),  c = (100, 1)

Enumerate the *entire* rule family, not one guess.  A threshold rule can only see which
side of each density breakpoint lambda falls on, so for m items there are at most
m + 1 distinct selected sets.  Here m = 2, so exactly three:

    lambda > 0.05          -> {}          cost 0     value 0.00   feasible
    0.009 < lambda <= 0.05 -> {item 1}    cost 1     value 0.05   feasible
    lambda <= 0.009        -> {0, 1}      cost 101   value 0.95   INFEASIBLE (B = 100)

No lambda yields 0.90.  The maximum over the whole family is 0.05, i.e. 18x below the
optimum, and the gap is not bounded: see `gap_family()`.

Run: PYTHONDONTWRITEBYTECODE=1 python3 q1_falsify.py   # exit 0 iff the claim is dead
"""
from __future__ import annotations

import itertools
import sys
from fractions import Fraction as F
from typing import Dict, List, Sequence, Tuple

CHECKS: List[Tuple[str, bool]] = []


def chk(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok)))
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   [{detail}]"))


P = (F(90, 100), F(5, 100))
C = (F(100), F(1))
B = F(100)


def value(selected: Sequence[int]) -> F:
    """Disjoint-target model: exactly one item is the target, so values add."""
    return sum((P[j] for j in selected), F(0))


def cost(selected: Sequence[int]) -> F:
    return sum((C[j] for j in selected), F(0))


def feasible(selected: Sequence[int], budget: F) -> bool:
    return cost(selected) <= budget


def optimum(budget: F) -> Tuple[F, Tuple[int, ...]]:
    best, arg = F(-1), ()
    for r in range(len(P) + 1):
        for s in itertools.combinations(range(len(P)), r):
            if feasible(s, budget) and value(s) > best:
                best, arg = value(s), s
    return best, arg


def threshold_sets() -> List[Tuple[str, Tuple[int, ...]]]:
    """Every set a scalar lambda on p/c can select, over all lambda in R."""
    dens = [P[j] / C[j] for j in range(len(P))]
    breaks = sorted(set(dens), reverse=True)
    out: List[Tuple[str, Tuple[int, ...]]] = []
    # lambda strictly above the largest density
    out.append((f"lambda > {breaks[0]}", ()))
    for i, b in enumerate(breaks):
        # lambda in (next_break, b]  -- includes equality at b
        sel = tuple(j for j in range(len(P)) if dens[j] >= b)
        lo = breaks[i + 1] if i + 1 < len(breaks) else None
        label = f"{lo} < lambda <= {b}" if lo is not None else f"lambda <= {b}"
        out.append((label, sel))
    # deduplicate identical selections (different lambda, same set)
    seen: Dict[Tuple[int, ...], str] = {}
    uniq: List[Tuple[str, Tuple[int, ...]]] = []
    for label, sel in out:
        if sel not in seen:
            seen[sel] = label
            uniq.append((label, sel))
    return uniq


def greedy_p_over_c(budget: F) -> Tuple[F, Tuple[int, ...]]:
    order = sorted(range(len(P)), key=lambda j: -(P[j] / C[j]))
    left, taken = budget, []
    for j in order:
        if C[j] <= left:
            left -= C[j]
            taken.append(j)
    return value(taken), tuple(taken)


def gap_family(budget: int, delta: F = F(1, 100)) -> Tuple[F, F]:
    """The gap grows with the BUDGET, not with epsilon at fixed B.

    item 0: cost B, prob 1        (density 1/B)
    item 1: cost 1, prob (1+delta)/B  (density (1+delta)/B, just above item 0's)

    Greedy takes item 1 first (higher density), then cannot fit item 0 (needs B, has
    B-1).  Greedy = (1+delta)/B, OPT = 1, so OPT/greedy = B/(1+delta) -> infinity.
    Fixing B = 100 and shrinking epsilon instead makes item 0 the higher-density item
    and the gap collapses to 1 — which is why the family must scale B.
    """
    p = (F(1), (1 + delta) / budget)
    c = (F(budget), F(1))
    dens = [p[j] / c[j] for j in range(2)]
    order = sorted(range(2), key=lambda j: -dens[j])
    left, taken = F(budget), []
    for j in order:
        if c[j] <= left:
            left -= c[j]
            taken.append(j)
    g = sum((p[j] for j in taken), F(0))
    opt = max(F(1), p[1])         # item 0 alone is feasible; {0,1} is not
    return g, opt


def main() -> int:
    dens = [P[j] / C[j] for j in range(len(P))]
    print("densities p/c:", [f"{float(d):.6f}" for d in dens])
    print("Smith order  :", sorted(range(len(P)), key=lambda j: -dens[j]), "(item 1 first)")
    print()

    # --- 1. the whole threshold family, exhaustively --------------------------
    fam = threshold_sets()
    print(f"{'lambda range':<26}{'set':<10}{'cost':>7}{'value':>9}  feasible")
    rows = []
    for label, sel in fam:
        f = feasible(sel, B)
        rows.append((label, sel, f))
        print(f"{label:<26}{str(sel):<10}{float(cost(sel)):>7.1f}"
              f"{float(value(sel)):>9.4f}  {f}")
    chk("1 the family has exactly 3 distinct selections (m=2 -> m+1)", len(fam) == 3, str(len(fam)))
    chk("2 every FEASIBLE lambda yields 0.05 or 0.00 — never 0.90",
        all(value(sel) in (F(0), F(5, 100)) for _, sel, f in rows if f),
        str([str(value(sel)) for _, sel, f in rows if f]))
    chk("2b the one remaining selection is infeasible (101 > 100), so it yields nothing",
        [(sel, f) for _, sel, f in rows if not f] == [((0, 1), False)],
        str([(sel, f) for _, sel, f in rows if not f]))
    chk("3 the only non-empty feasible set is {1} at 0.05",
        [sel for _, sel, f in rows if f and sel] == [(1,)],
        str([sel for _, sel, f in rows if f and sel]))

    # --- 4. the optimum, by exhaustive enumeration ----------------------------
    opt, arg = optimum(B)
    chk("4 optimum at B=100 is 0.90 by taking item 0 alone", opt == F(9, 10), str(opt))
    print(f"\noptimum: value {float(opt):.4f} from set {arg} "
          f"(cost {float(cost(arg)):.1f})")

    # --- 5. greedy p/c (no threshold) is equally dead -------------------------
    g, gset = greedy_p_over_c(B)
    chk("5 greedy p/c returns 0.05 at B=100 (takes item 1, cannot fit item 0)",
        g == F(5, 100) and gset == (1,), f"{g} {gset}")

    # --- 6. the gap is unbounded, not merely 18x ------------------------------
    print(f"\n{'B':>12}{'greedy':>14}{'optimum':>10}{'opt/greedy':>14}")
    ratios = []
    for b in (100, 10**3, 10**4, 10**5, 10**6, 10**8):
        gg, oo = gap_family(b)
        ratios.append(float(oo / gg))
        print(f"{b:>12}{float(gg):>14.6f}{float(oo):>10.1f}{float(oo / gg):>14.1f}")
    chk("6 opt/greedy grows without bound as the BUDGET grows (not as eps -> 0)",
        all(ratios[i] < ratios[i + 1] for i in range(len(ratios) - 1)) and ratios[-1] > 1e7,
        str(ratios))

    ok = all(c[1] for c in CHECKS)
    print(f"\n{sum(1 for c in CHECKS if c[1])}/{len(CHECKS)} checks passed")
    print("VERDICT: no scalar threshold on p/c recovers 0.90 — the claim is FALSE "
          "in the indivisible model.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
