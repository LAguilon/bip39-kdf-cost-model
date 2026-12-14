#!/usr/bin/env python3
"""Q1(c) — THE INDIVISIBLE MODEL: exact optimum, and the 1/2-approximation.

MODEL.  0-1 knapsack.  Each item is taken whole or not at all; the value is the sum of
the taken probabilities (exactly one item is the target).  This is NOT the divisible
model, and the difference is the whole of Q1.

WHAT IS PROVED / MEASURED HERE
  1. At B = 100, p = (0.90, 0.05), c = (100, 1): OPT = 0.90 (item 0 alone).  Exact DP and
     branch-and-bound both return 0.90 and both name {0}.
  2. Greedy by p/c returns 0.05 (takes item 1, then item 0 no longer fits) — the same
     0.05 as every lambda threshold can produce, so the rule family cannot recover 0.90.
  3. `max(greedy, best_single_fit)` returns 0.90 = OPT.  This is the guaranteed
     1/2-approximation, and it is verified against the exact DP on 400 random instances:
     `max(greedy, best_single) >= OPT/2` everywhere, with the proof's own lemma
     `OPT <= greedy + p_first_rejected` checked on the same instances.
  4. Pure greedy (without the max) has no constant factor: scaling the budget makes
     OPT/greedy arbitrarily large.  Both statements are true at once, which is why the
     repair is the max, not a better threshold.

Run: PYTHONDONTWRITEBYTECODE=1 python3 q1_indivisible.py   # exit 0 iff all pass
"""
from __future__ import annotations

import random
import sys
from fractions import Fraction as F
from typing import List, Sequence, Tuple

CHECKS: List[Tuple[str, bool]] = []


def chk(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok)))
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   [{detail}]"))


# --------------------------------------------------------------------- exact solvers
def exact_dp(p: Sequence[F], c: Sequence[int], B: int) -> Tuple[F, Tuple[int, ...]]:
    """0-1 knapsack over integer capacity.  Returns (value, chosen set)."""
    n = len(p)
    dp = [[F(0)] * (B + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for b in range(B + 1):
            dp[i][b] = dp[i - 1][b]
            if c[i - 1] <= b and dp[i - 1][b - c[i - 1]] + p[i - 1] > dp[i][b]:
                dp[i][b] = dp[i - 1][b - c[i - 1]] + p[i - 1]
    chosen, b = [], B
    for i in range(n, 0, -1):
        if dp[i][b] != dp[i - 1][b]:
            chosen.append(i - 1)
            b -= c[i - 1]
    return dp[n][B], tuple(sorted(chosen))


def exact_bnb(p: Sequence[F], c: Sequence[int], B: int) -> Tuple[F, Tuple[int, ...]]:
    """Depth-first branch and bound with the fractional (LP) bound."""
    order = sorted(range(len(p)), key=lambda j: -(p[j] / c[j]))
    best: List[object] = [F(0), ()]

    def bound(i: int, cap: int, val: F) -> F:
        tot, rem = val, cap
        for k in range(i, len(order)):
            j = order[k]
            if c[j] <= rem:
                rem -= c[j]
                tot += p[j]
            else:
                tot += p[j] * F(rem, c[j])
                break
        return tot

    def dfs(i: int, cap: int, val: F, taken: Tuple[int, ...]) -> None:
        if val > best[0]:
            best[0], best[1] = val, tuple(sorted(taken))
        if i == len(order) or bound(i, cap, val) <= best[0]:
            return
        j = order[i]
        if c[j] <= cap:
            dfs(i + 1, cap - c[j], val + p[j], taken + (j,))
        dfs(i + 1, cap, val, taken)

    dfs(0, B, F(0), ())
    return best[0], best[1]  # type: ignore[return-value]


# --------------------------------------------------------------------- heuristics
def greedy_p_over_c(p: Sequence[F], c: Sequence[int], B: int) -> Tuple[F, Tuple[int, ...]]:
    order = sorted(range(len(p)), key=lambda j: -(p[j] / c[j]))
    cap, taken, val = B, [], F(0)
    for j in order:
        if c[j] <= cap:
            cap -= c[j]
            taken.append(j)
            val += p[j]
    return val, tuple(sorted(taken))


def first_rejected(p: Sequence[F], c: Sequence[int], B: int) -> int | None:
    order = sorted(range(len(p)), key=lambda j: -(p[j] / c[j]))
    cap = B
    for j in order:
        if c[j] <= cap:
            cap -= c[j]
        else:
            return j
    return None


def best_single_fit(p: Sequence[F], c: Sequence[int], B: int) -> Tuple[F, Tuple[int, ...]]:
    cands = [(p[j], (j,)) for j in range(len(p)) if c[j] <= B]
    return max(cands, default=(F(0), ()))


def best_lambda(p: Sequence[F], c: Sequence[int], B: int) -> Tuple[F, Tuple[int, ...]]:
    """Best value over every scalar threshold on p/c: the feasible density prefixes."""
    order = sorted(range(len(p)), key=lambda j: -(p[j] / c[j]))
    best: Tuple[F, Tuple[int, ...]] = (F(0), ())
    for k in range(1, len(order) + 1):
        sel = order[:k]
        if sum(c[j] for j in sel) <= B:
            v = sum((p[j] for j in sel), F(0))
            if v > best[0]:
                best = (v, tuple(sorted(sel)))
    return best


def main() -> int:
    P = (F(9, 10), F(5, 100))
    C = (100, 1)
    B = 100

    # --- 1. the exact optimum -------------------------------------------------
    v_dp, s_dp = exact_dp(P, C, B)
    v_bb, s_bb = exact_bnb(P, C, B)
    print(f"DP:  {v_dp} from {s_dp}      B&B: {v_bb} from {s_bb}")
    chk("1a exact DP returns 0.90 from {0}", v_dp == F(9, 10) and s_dp == (0,), f"{v_dp} {s_dp}")
    chk("1b branch-and-bound agrees exactly", v_bb == v_dp and s_bb == s_dp, f"{v_bb} {s_bb}")

    # --- 2. greedy, and greedy with every lambda ------------------------------
    g, gs = greedy_p_over_c(P, C, B)
    lam, ls = best_lambda(P, C, B)
    chk("2a greedy p/c returns 0.05", g == F(5, 100) and gs == (1,), f"{g} {gs}")
    chk("2b the best lambda also returns 0.05", lam == F(5, 100), f"{lam} {ls}")
    chk("2c neither recovers 0.90 (greedy 18x below OPT)", g < v_dp and v_dp / g == 18, f"{v_dp / g}")

    # --- 3. the guaranteed 1/2-approximation ----------------------------------
    bs, bss = best_single_fit(P, C, B)
    approx = max(g, bs)
    chk("3a best_single_fit returns 0.90 (item 0 alone)", bs == F(9, 10) and bss == (0,), f"{bs}")
    chk("3b max(greedy, best_single) == 0.90 == OPT", approx == v_dp, f"{approx} vs {v_dp}")

    # --- 3c. the bound on random instances, against the exact DP --------------
    rng = random.Random(20261213)
    bad_ratio, bad_lemma, n_inst = [], [], 400
    worst = F(0)
    for _ in range(n_inst):
        m = rng.randint(3, 8)
        p = tuple(F(rng.randint(1, 20), 20) for _ in range(m))
        c = tuple(rng.randint(1, 30) for _ in range(m))
        b = rng.randint(10, 80)
        opt, _ = exact_dp(p, c, b)
        gg, _ = greedy_p_over_c(p, c, b)
        bb, _ = best_single_fit(p, c, b)
        if max(gg, bb) * 2 < opt:
            bad_ratio.append((p, c, b, opt, gg, bb))
        if opt > 0:
            worst = max(worst, opt / max(gg, bb, F(1, 10**9)))
        j = first_rejected(p, c, b)
        if j is not None and opt > gg + p[j]:
            bad_lemma.append((p, c, b, opt, gg, p[j]))
    chk(f"3c max(greedy, best_single) >= OPT/2 on {n_inst} random instances",
        not bad_ratio, f"{bad_ratio[:2]}")
    chk("3d the proof's lemma OPT <= greedy + p_first_rejected holds on the same set",
        not bad_lemma, f"{bad_lemma[:2]}")
    print(f"  worst observed OPT/max(greedy,best_single) = {float(worst):.4f} "
          f"(<= 2 is what the proof guarantees)")

    # --- 4. pure greedy has no constant factor -------------------------------
    print(f"\n{'B':>10}{'greedy':>14}{'OPT':>6}{'OPT/greedy':>14}")
    ratios = []
    for b in (100, 10**3, 10**4, 10**5, 10**6):
        pp = (F(1), (1 + F(1, 100)) / b)
        cc = (b, 1)
        gg, _ = greedy_p_over_c(pp, cc, b)
        oo, _ = exact_dp(pp, cc, b)
        ratios.append(float(oo / gg))
        print(f"{b:>10}{float(gg):>14.6f}{float(oo):>6.1f}{float(oo / gg):>14.1f}")
    chk("4a OPT/greedy grows without bound with the budget",
        all(ratios[i] < ratios[i + 1] for i in range(len(ratios) - 1)) and ratios[-1] > 1e5,
        str(ratios))
    chk("4b yet max(greedy, best_single) == OPT on the same family (the max is the repair)",
        all(max(greedy_p_over_c((F(1), (1 + F(1, 100)) / b), (b, 1), b)[0],
                best_single_fit((F(1), (1 + F(1, 100)) / b), (b, 1), b)[0])
            == exact_dp((F(1), (1 + F(1, 100)) / b), (b, 1), b)[0]
            for b in (100, 10**3, 10**4)))

    ok = all(c[1] for c in CHECKS)
    print(f"\n{sum(1 for c in CHECKS if c[1])}/{len(CHECKS)} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
