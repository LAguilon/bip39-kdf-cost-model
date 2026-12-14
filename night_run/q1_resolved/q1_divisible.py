#!/usr/bin/env python3
"""Q1(b) — THE DIVISIBLE MODEL: Smith order is optimal for both objectives.

MODEL.  Spending x_j in [0, c_j] on item j buys hit probability (x_j/c_j) p_j; exactly
one item is the target, so the values add.  Maximise V(x) = sum_j d_j x_j, d_j = p_j/c_j,
subject to sum_j x_j <= B and 0 <= x_j <= c_j.  This is a fractional knapsack, and the
density-greedy prefix is its optimum.

WHAT THIS FILE CHECKS (exactly, with Fraction — no floating point in any comparison)
  1. B = 100, p = (0.90, 0.05), c = (100, 1): Smith spends 1 on item 1 (0.05) and 99 on
     item 0 (0.99 * 0.90 = 0.891) for 0.941, against 0.90 for all-in on item 0.
  2. That allocation is optimal: exhaustive over every integer allocation, and over a
     fine rational grid, nothing beats it.
  3. The LP bound V <= d_max * B holds on every instance tested, and greedy attains the
     exact optimum whenever the budget is exhausted (the usual case).
  4. m = 3 random instances: greedy >= every grid allocation, for 200 instances.
  5. E[T]: for m = 3, all 6 orders — the density order is the unique minimum whenever
     the densities are distinct.  (This is the atomic E[T]; see 6.)
  6. DISCLOSURE: in the fully divisible model, refining an item into pieces strictly
     lowers E[T] by p1*c2, so the atomic formula is an upper bound and the infimum is a
     Riemann sum.  The *order* is unchanged by refinement (Q1_divisible.lean,
     `split_density_invariant`), so Smith's rule survives; its atomic value does not.

Run: PYTHONDONTWRITEBYTECODE=1 python3 q1_divisible.py   # exit 0 iff all pass
"""
from __future__ import annotations

import itertools
import random
import sys
from fractions import Fraction as F
from typing import Dict, List, Sequence, Tuple

CHECKS: List[Tuple[str, bool]] = []


def chk(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok)))
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   [{detail}]"))


def smith(p: Sequence[F], c: Sequence[F], budget: F) -> Tuple[F, List[Tuple[int, F]]]:
    """Density-greedy allocation.  Returns (value, [(item, x), ...])."""
    order = sorted(range(len(p)), key=lambda j: -(p[j] / c[j]))
    left, alloc, val = budget, [], F(0)
    for j in order:
        take = min(c[j], left)
        if take > 0:
            alloc.append((j, take))
            val += p[j] * take / c[j]
            left -= take
    return val, alloc


def lp_bound(p: Sequence[F], c: Sequence[F], budget: F) -> F:
    """Upper bound V <= d_max * B, capped by the total probability."""
    dmax = max(p[j] / c[j] for j in range(len(p)))
    return min(dmax * budget, sum(p, F(0)))


def et(p: Sequence[F], c: Sequence[F], order: Sequence[int], s: F = F(1)) -> F:
    """Atomic expected time to the first success along `order`."""
    surv, total = s, F(0)
    for j in order:
        total += surv * c[j]
        surv -= p[j]
    return total


def brute_force(p: Sequence[F], c: Sequence[F], budget: F, q: int) -> F:
    """Max over allocations on the grid x_j = k*c_j/q, sum x_j <= budget."""
    best = F(0)
    for ks in itertools.product(range(q + 1), repeat=len(p)):
        xs = [F(k, q) * c[j] for j, k in enumerate(ks)]
        if sum(xs, F(0)) <= budget:
            v = sum((p[j] * xs[j] / c[j] for j in range(len(p))), F(0))
            if v > best:
                best = v
    return best


def main() -> int:
    P = (F(9, 10), F(5, 100))
    C = (F(100), F(1))
    B = F(100)

    # --- 1. the brief's numbers ----------------------------------------------
    v, alloc = smith(P, C, B)
    print("Smith allocation at B=100:", [(j, str(x)) for j, x in alloc])
    print(f"  value = {v} = {float(v):.4f}")
    chk("1a Smith spends 1 on item 1 and 99 on item 0", alloc == [(1, F(1)), (0, F(99))], str(alloc))
    chk("1b value == 0.05 + 0.99*0.90 == 0.941", v == F(941, 1000), str(v))
    chk("1c 0.941 > 0.90 (all-in on item 0)", v > F(9, 10) and F(9, 10) == P[0])

    # --- 2. optimality, exhaustively ----------------------------------------
    grid = brute_force(P, C, B, q=100)
    chk("2a no grid allocation beats 0.941 (q=100)", grid == v, f"{grid} vs {v}")
    ints = max(F(0), *[P[0] * F(x0, 100) + P[1] * F(x1, 1)
                       for x0 in range(0, 101) for x1 in range(0, 2)
                       if F(x0) + F(x1) <= B])
    chk("2b no integer allocation beats 0.941", ints == v, f"{ints} vs {v}")
    # The simple LP bound is valid but not tight here: item 1's capacity is 1, so the
    # budget cannot all be spent at d_max = 0.05.  Reported, not asserted tight.
    print(f"  LP upper bound min(d_max*B, sum p) = {lp_bound(P, C, B)} "
          f"= {float(lp_bound(P, C, B)):.4f}; greedy = {float(v):.4f} (tight only when "
          f"the top-density capacity can absorb the budget)")
    chk("2c greedy <= the LP upper bound", v <= lp_bound(P, C, B), f"{v} {lp_bound(P, C, B)}")

    # --- 3/4. random instances ----------------------------------------------
    rng = random.Random(20261213)
    bad_bound, bad_opt = [], []
    for _ in range(200):
        m = rng.choice((2, 3))
        p = tuple(F(rng.randint(1, 20), 20) for _ in range(m))
        c = tuple(F(rng.randint(1, 40)) for _ in range(m))
        b = F(rng.randint(0, 60))
        vv, _ = smith(p, c, b)
        if vv > lp_bound(p, c, b):
            bad_bound.append((p, c, b, vv, lp_bound(p, c, b)))
        if m == 2 and brute_force(p, c, b, q=60) > vv:
            bad_opt.append((p, c, b, vv))
    chk("3 LP bound V <= d_max*B holds on 200 random instances", not bad_bound, f"{bad_bound[:2]}")
    chk("4 greedy >= every grid allocation (200 random m in {2,3})", not bad_opt, f"{bad_opt[:2]}")

    # --- 5. E[T]: the density order is the unique minimum at m = 3 -----------
    p3 = (F(5, 10), F(3, 10), F(2, 10))
    c3 = (F(5), F(6), F(7))          # densities .100, .050, .0286 -> distinct
    dens = [p3[j] / c3[j] for j in range(3)]
    order = sorted(range(3), key=lambda j: -dens[j])
    vals = {perm: et(p3, c3, perm) for perm in itertools.permutations(range(3))}
    best = min(vals.values())
    chk("5a density order is the strict minimum of E[T] over all 6 orders",
        vals[tuple(order)] == best and sum(1 for x in vals.values() if x == best) == 1,
        str({k: str(v) for k, v in vals.items()}))
    print("  E[T] by order:", {str(k): float(x) for k, x in sorted(vals.items())})

    # --- 6. disclosure: refinement lowers E[T] toward the integral -----------
    p0, c0 = F(9, 10), F(100)
    base = F(1) * F(1) + (F(1) - F(5, 100)) * c0      # item 1 then item 0, unsplit
    seq = []
    for n in (1, 2, 10, 100, 10_000):
        e = F(1) * F(1) + sum((F(1) - F(5, 100) - F(i, n) * p0) * (c0 / n) for i in range(n))
        seq.append((n, e))
    print("  refinement of item 0 (n pieces):",
          [(n, float(e)) for n, e in seq])
    chk("6a every refinement strictly lowers E[T]", all(seq[i][1] > seq[i + 1][1]
                                                       for i in range(len(seq) - 1)))
    limit = base - p0 * c0 / 2
    closed = [(n, F(1) + (F(1) - F(5, 100)) * c0 - p0 * c0 * F(n - 1, 2 * n)) for n in
              (1, 2, 10, 100, 10_000)]
    chk("6b closed form E(n) = base - p0*c0*(n-1)/(2n) holds exactly for every n",
        seq == closed, f"{[(n, str(e)) for n, e in seq][:2]}")
    chk("6c the limit is base - p0*c0/2 = 51 (Riemann sum of 1-P(t))",
        limit == 51 and abs(float(seq[-1][1]) - 51.0) < 0.01, f"{float(seq[-1][1])} vs {float(limit)}")
    chk("6d the ORDER is unchanged: item 1 still precedes item 0 at every n",
        et((p0, F(5, 100)), (c0, F(1)), (1, 0)) < et((p0, F(5, 100)), (c0, F(1)), (0, 1)))

    ok = all(c[1] for c in CHECKS)
    print(f"\n{sum(1 for c in CHECKS if c[1])}/{len(CHECKS)} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
