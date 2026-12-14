# Q1 — RESOLVED: two models, two theorems, one counterexample

STATUS: **RESOLVED (2026-12-13).** N-1's Smith rule is **correct in the divisible model**.
The knapsack objection is **correct in the indivisible model**. Neither rule is wrong.
They answer different physical questions, and the disagreement was a modelling gap, not a
contradiction. A theorem that is true in one model and false in another is a *result about
models*; reporting it as a refutation would have been the error.

The single sentence that dissolves Q1:

> `0.90` is attainable by taking item 0 whole. `0.941` is attainable by spending 99/100 of
> item 0's cost and all of item 1's. If effort is divisible, the second is available and
> Smith's rule finds it. If it is not, the second does not exist and no ordering rule can
> manufacture it.

---

## 1. Falsification of `greedy p/c + lambda` on its own counterexample

`B = 100`, `p = (0.90, 0.05)`, `c = (100, 1)`. Densities `p/c = (0.009, 0.050)`, so Smith
order is item 1 first.

A scalar threshold on `p/c` can only distinguish which side of each density breakpoint
`lambda` falls on, so with `m = 2` there are exactly **three** selections in the entire
rule family — not a sample, the family:

| `lambda` range | set | cost | value | feasible at B = 100 |
|---|---|---|---|---|
| `lambda > 0.05` | `{}` | 0 | 0.00 | yes |
| `0.009 < lambda <= 0.05` | `{1}` | 1 | **0.05** | yes |
| `lambda <= 0.009` | `{0,1}` | 101 | 0.95 | **no** |

Maximum over the whole family: **0.05**. Optimum: **0.90** (`{0}` alone, cost exactly
100). No `lambda` yields 0.90, and no `lambda` yields anything above 0.05 — the infeasible
set contributes nothing because the model is 0-1, not fractional. `q1_falsify.py`: 7/7,
exit 0.

**The gap is not a constant.** Fix `delta = 1/100`, let item 0 cost `B` with `p = 1` and
item 1 cost 1 with `p = (1+delta)/B`. Greedy takes item 1 (density just above `1/B`) and
then cannot fit item 0. `OPT/greedy = B/(1+delta)`:

| B | 100 | 10^3 | 10^4 | 10^5 | 10^6 | 10^8 |
|---|---|---|---|---|---|---|
| OPT/greedy | 99.0 | 990.1 | 9,901 | 99,010 | 990,099 | 9.9e7 |

Note the parameter that must move: the **budget**, not epsilon at fixed `B`. Shrinking
epsilon at `B = 100` eventually makes item 0 the higher-density item and the gap collapses
to 1 — a trap that a less careful falsifier would have walked into and reported as a
bounded gap.

---

## 2. (a) Divisible model — Smith order is globally optimal, proved

`Q1_divisible.lean`, Lean 4 core only, **zero `sorry`**, compiles exit 0. Axiom footprints
(`lean_axioms.txt`): every theorem depends only on `propext` and/or `Quot.sound`; three are
axiom-free. No `Classical.choice`, no `sorryAx`.

| theorem | statement | axioms |
|---|---|---|
| `et_swap` | swapping adjacent tranches changes `E[T]` by `p2*c1 - p1*c2`; "1 before 2" weakly better `<=> d1 >= d2` | propext, Quot.sound |
| `et_swap_strict` | strict form: a strict inversion is strictly improved | propext, Quot.sound |
| `split_density_invariant` | a proportional split yields pieces of identical density, so refinement cannot reorder | propext, Quot.sound |
| `split_lowers_et` | refinement lowers `E[T]` by exactly `p1*c2` (disclosure, §4) | propext, Quot.sound |
| `budget_move_monotone` | moving budget to a higher-density item never lowers `V` | propext |
| `budget_move_strict` | strictly raises it when densities differ and `delta > 0` | propext |
| `two_item_upper_bound` | `V <= d_max * B` for every allocation | propext, Quot.sound |
| `greedy_two_item_any_B_under/_over/_any_B` | **two items, ANY budget: greedy dominates every feasible allocation** | propext, Quot.sound |
| `instance_bound` | at `B = 100`, every feasible allocation is `<= 941` (scaled) | propext, Quot.sound |
| `instance_attained` | greedy attains 941: `50*1 + 9*99` | none |
| `instance_beats_all_in` | `900 < 941` | none |
| `instance_0941_gt_090` | `0.90 < 0.941` in cross-multiplied form | none |

`q1_divisible.py`: 13/13, exit 0. Smith spends 1 on item 1 (`0.05`) and 99 on item 0
(`0.99 x 0.90 = 0.891`) for **0.941 > 0.90**, exactly as `Fraction(941,1000)`. Exhaustive
over all integer allocations and a 101-point rational grid: nothing beats it. At `m = 3`,
the density order is the strict minimum of `E[T]` over all 6 orders.

**Scope, stated plainly.** The m > 2 induction is not mechanised. What *is* mechanised is
the local step for arbitrary `m` and arbitrary parameters (`et_swap`, `budget_move_*`) plus
the full two-item theorem for any `B`. The global m > 2 statement is checked exhaustively
at `m = 3` and on random grids at `m = 2,3`. No theorem in the file claims more.

---

## 3. (b) Indivisible model — exact optimum, and the 1/2-approximation

`q1_indivisible.py`: 11/11, exit 0.

| method | B = 100 result | set |
|---|---|---|
| exact DP (0-1 knapsack) | **0.90** | `{0}` |
| branch and bound (fractional bound) | **0.90** | `{0}` |
| greedy `p/c` | 0.05 | `{1}` |
| best `lambda` over the whole family | 0.05 | `{1}` |
| `max(greedy, best_single_fit)` | **0.90** | `{0}` |

The guaranteed 1/2-approximation is verified the way it should be — against the exact DP,
not against itself: `max(greedy, best_single) >= OPT/2` on 400 random instances (worst
observed ratio 1.42), and the proof's own lemma `OPT <= greedy + p_first_rejected` holds on
the same 400. Pure greedy has no constant factor (§1), yet the `max` is exact on that same
family: the repair is the max, not a better threshold.

---

## 4. Disclosure — what "divisible" costs in `E[T]`

In a fully divisible model, refining an item into `n` pieces lowers `E[T]` by exactly
`p*c*(n-1)/(2n)`, so the atomic formula is an **upper bound** and the infimum is a left
Riemann sum of `1 - P(t)` in density order. For `p = (0.90, 0.05)`, `c = (100, 1)`:
`E[T]` falls `96 -> 73.5 -> 55.5 -> 51.45 -> 51.0045` at `n = 1, 2, 10, 100, 10^4`, with
limit `96 - 45 = 51`. The **order** does not move (`split_density_invariant`): item 1
precedes item 0 at every `n`. Smith's rule survives divisibility; its atomic value does
not. That distinction is the honest form of the claim, and it is why the theorem list
separates the ordering result from the value.

---

## 5. Who was right, in one line each

- **N-1**: right that density order is optimal — *in the divisible model*, where the LP is
  the right object and the greedy prefix is its solution.
- **The knapsack objection**: right that `0.05 != 0.90` — *in the indivisible model*, where
  the LP is not the right object and no threshold can repair it.
- **The repair**: `max(greedy, best_single_fit)`, with a 1/2 guarantee and exactness on
  this instance — and an unbounded gap for anything weaker.

## Reproduce

```
PYTHONDONTWRITEBYTECODE=1 python3 q1_falsify.py      # 7/7,  exit 0
PYTHONDONTWRITEBYTECODE=1 python3 q1_divisible.py    # 13/13, exit 0
PYTHONDONTWRITEBYTECODE=1 python3 q1_indivisible.py  # 11/11, exit 0
lean Q1_divisible.lean                              # exit 0, no output
```
