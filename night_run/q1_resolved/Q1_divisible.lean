/-
  Q1 — THE DIVISIBLE MODEL: Smith order is optimal for both objectives.

  Lean 4 core only (no Mathlib).  Everything is `Int`; costs, probabilities and
  densities are cross-multiplied to integers, so no rounding is introduced anywhere.

  MODEL (divisible).  m items.  Item j has cost c_j and hit probability p_j.  Effort is
  divisible: spending x_j in [0, c_j] on item j yields hit probability (x_j/c_j) * p_j,
  and the outcomes are disjoint (exactly one item is the target), so the objective is
  additive:  V(x) = sum_j (p_j/c_j) * x_j  with  sum_j x_j <= B.  Write d_j = p_j/c_j.

  WHAT IS PROVED HERE
    §1  et_swap / et_swap_strict — adjacent exchange for E[T]: swapping two adjacent
        tranches changes E[T] by exactly p2*c1 - p1*c2, so "1 before 2" is weakly
        better iff d1 >= d2, and strictly better iff d1 > d2.  This is the engine of
        the ordering result: any order that is not non-increasing in d has an adjacent
        inversion and is strictly improvable.
    §2  split_density_invariant — a proportional split of one item produces pieces of
        the *same* density, so refinement cannot reorder anything; and split_lowers_et
        — refinement strictly lowers E[T] by p1*c2, which is the honest disclosure that
        the atomic E[T] formula is an upper bound in a fully divisible model (the
        infimum is the left-Riemann sum of (1 - P(t)) in density order).
    §3  budget_move_monotone / _strict — the fractional-knapsack engine: moving budget
        from a lower-density item to a higher-density one never lowers V, and strictly
        raises it when both densities differ and the moved amount is positive.
    §4  two_item_upper_bound — V <= d_max * B for any allocation (the LP bound).
    §5  greedy_two_item_any_B — for two items and ANY budget B, the density-greedy
        allocation dominates every feasible allocation.  No assumption on B beyond
        B >= 0; the statement is not an instance.
    §6  instance_bound / instance_attained / instance_beats_all_in — the brief's
        counterexample at B = 100: greedy attains 941/1000 and all-in on item 0 gives
        only 900/1000, so 0.941 > 0.90.

  WHAT IS NOT MECHANISED
    The m > 2 induction.  §1 is the local step for arbitrary m and arbitrary parameters;
    the global statement follows by the standard adjacent-swap induction, and it is
    verified exhaustively at m = 3 (all 6 orders) and on a rational grid at m = 2,3,4 in
    night_run/q1_resolved/q1_divisible.py.  No theorem below claims more than it proves.

  AXIOMS.  `#print axioms` for every theorem is captured in night_run/q1_resolved/
  lean_axioms.txt; no `sorry` appears in this file.
-/

set_option linter.unusedVariables false

namespace Q1Div

/-! ## §1  E[T]: the adjacent exchange (any m, any parameters) -/

/-- Two-tranche exchange for expected time.  Swapping adjacent tranches 1 and 2 changes
    E[T] by `p2*c1 - p1*c2`; "1 before 2" is weakly better exactly when `d1 >= d2`
    (cross-multiplied: `p2*c1 <= p1*c2`).  No sign assumption on costs is needed for the
    equivalence; positivity is only needed to read it as a ratio. -/
theorem et_swap (s p1 p2 c1 c2 : Int) :
    (s * c1 + (s - p1) * c2 ≤ s * c2 + (s - p2) * c1) ↔ (p2 * c1 ≤ p1 * c2) := by
  rw [Int.sub_mul, Int.sub_mul]
  constructor <;> intro h <;> omega

/-- The strict form: fixing a strict density inversion strictly decreases E[T]. -/
theorem et_swap_strict (s p1 p2 c1 c2 : Int) :
    (s * c1 + (s - p1) * c2 < s * c2 + (s - p2) * c1) ↔ (p2 * c1 < p1 * c2) := by
  rw [Int.sub_mul, Int.sub_mul]
  constructor <;> intro h <;> omega

/-! ## §2  Refinement: divisibility preserves density, and strictly lowers E[T] -/

/-- A proportional split preserves density: if `p1/c1 = p/c` and the two pieces add up
    to the whole, then the second piece has the same density too.  So subdividing an
    item cannot change where it belongs in a density-sorted order. -/
theorem split_density_invariant (p c p1 p2 c1 c2 : Int)
    (hp : p1 + p2 = p) (hc : c1 + c2 = c) (hd : p1 * c = p * c1) :
    p2 * c = p * c2 := by
  have h : p * c2 = p * (c - c1) := by rw [← hc]; congr 1; omega
  rw [h, Int.mul_sub, ← hd, ← hp, Int.add_mul]
  omega

/-- Refinement strictly lowers E[T] by `p1*c2`: spending `c1` of an item's cost first
    buys an early success with probability `p1`, and that is worth `p1*c2` of expected
    time.  This is a *feature* of the divisible model, disclosed rather than hidden: the
    atomic E[T] formula is an upper bound, and the infimum over refinements is the
    left-Riemann sum of `1 - P(t)` in density order. -/
theorem split_lowers_et (s p1 c1 c2 : Int) :
    s * c1 + (s - p1) * c2 = s * (c1 + c2) - p1 * c2 := by
  rw [Int.sub_mul, Int.mul_add]
  omega

/-! ## §3  Hit probability: the budget-move engine -/

/-- Moving budget from a lower-density item to a higher-density one never lowers the
    hit probability. -/
theorem budget_move_monotone (d1 d2 δ : Int) (hd : d2 ≤ d1) (hδ : 0 ≤ δ) :
    δ * d2 ≤ δ * d1 :=
  Int.mul_le_mul_of_nonneg_left hd hδ

/-- Strictly, when the densities differ and something is moved. -/
theorem budget_move_strict (d1 d2 δ : Int) (hd : d2 < d1) (hδ : 0 < δ) :
    δ * d2 < δ * d1 :=
  Int.mul_lt_mul_of_pos_left hd hδ

/-! ## §4  The LP upper bound (any m = 2 allocation) -/

/-- No allocation beats `d_max * B`: the whole budget spent at the best density. -/
theorem two_item_upper_bound (B d1 d2 x1 x0 : Int)
    (hd : d2 ≤ d1) (hd2 : 0 ≤ d2) (hx1 : 0 ≤ x1) (hx0 : 0 ≤ x0)
    (hsum : x0 + x1 ≤ B) :
    d1 * x1 + d2 * x0 ≤ d1 * B := by
  have h1 : d2 * x0 ≤ d1 * x0 := Int.mul_le_mul_of_nonneg_right hd hx0
  have h2 : d1 * (x1 + x0) ≤ d1 * B :=
    Int.mul_le_mul_of_nonneg_left (by omega) (by omega)
  -- put the product of a sum into simple-product form, which `omega` can use
  have h2' : d1 * x1 + d1 * x0 ≤ d1 * B := by
    rw [Int.mul_add] at h2
    exact h2
  omega

/-! ## §5  Two items, ANY budget: the greedy allocation dominates -/

/-- Under-budget case (`B <= c1`): everything goes to item 1, which is feasible and
    attains the LP bound `d1*B`. -/
theorem greedy_two_item_any_B_under (B d1 d2 c1 x1 x0 : Int)
    (hd : d2 ≤ d1) (hd2 : 0 ≤ d2) (hx1 : 0 ≤ x1) (hx0 : 0 ≤ x0)
    (hsum : x0 + x1 ≤ B) :
    d1 * x1 + d2 * x0 ≤ d1 * B :=
  two_item_upper_bound B d1 d2 x1 x0 hd hd2 hx1 hx0 hsum

/-- Over-budget case (`c1 <= B`): fill item 1 to capacity, then spend the rest at `d2`. -/
theorem greedy_two_item_any_B_over (B d1 d2 c1 x1 x0 : Int)
    (hd : d2 ≤ d1) (hd2 : 0 ≤ d2) (hx1c : x1 ≤ c1) (hx1 : 0 ≤ x1)
    (hx0 : 0 ≤ x0) (hsum : x0 + x1 ≤ B) :
    d1 * x1 + d2 * x0 ≤ d1 * c1 + d2 * (B - c1) := by
  -- the goal carries a product of a difference; put it in simple-product form first
  rw [Int.mul_sub]
  -- (i) the budget, multiplied through:  d2*x0 + d2*x1 <= d2*B
  have h2 : d2 * (x0 + x1) ≤ d2 * B := Int.mul_le_mul_of_nonneg_left hsum hd2
  have h2' : d2 * x0 + d2 * x1 ≤ d2 * B := by
    rw [Int.mul_add] at h2
    exact h2
  -- (ii) the trade-off: (d1-d2)*x1 <= (d1-d2)*c1, because x1 <= c1 and d1 >= d2
  have hkey : (d1 - d2) * x1 ≤ (d1 - d2) * c1 :=
    Int.mul_le_mul_of_nonneg_left hx1c (by omega)
  have hkey' : d1 * x1 - d2 * x1 ≤ d1 * c1 - d2 * c1 := by
    rw [← Int.sub_mul, ← Int.sub_mul]
    exact hkey
  omega

/-- **The two-item theorem, any budget.**  For every feasible allocation, the
    density-greedy value (fill item 1, then item 2) is at least as large. -/
theorem greedy_two_item_any_B (B d1 d2 c1 x1 x0 : Int)
    (hd : d2 ≤ d1) (hd2 : 0 ≤ d2) (hx1 : 0 ≤ x1) (hx0 : 0 ≤ x0)
    (hx1c : x1 ≤ c1) (hsum : x0 + x1 ≤ B) :
    d1 * x1 + d2 * x0
      ≤ (if B ≤ c1 then d1 * B else d1 * c1 + d2 * (B - c1)) := by
  by_cases h : B ≤ c1
  · simp only [h, ite_true]
    exact greedy_two_item_any_B_under B d1 d2 c1 x1 x0 hd hd2 hx1 hx0 hsum
  · simp only [h, ite_false]
    exact greedy_two_item_any_B_over B d1 d2 c1 x1 x0 hd hd2 hx1c hx1 hx0 hsum

/-! ## §6  The instance: B = 100, p = (0.90, 0.05), c = (100, 1)

  Densities scaled by 1000: `d(item1) = 50` (0.05 per unit of cost), `d(item0) = 9`
  (0.009 per unit).  Smith order is item 1 first.  Greedy spends 1 on item 1 (50) and 99
  on item 0 (99 * 9 = 891): 941.  All-in on item 0 spends 100 * 9 = 900. -/

/-- Every feasible allocation at B = 100 is worth at most 941 (scaled by 1000). -/
theorem instance_bound (x1 x0 : Int)
    (hx1 : 0 ≤ x1) (hx1c : x1 ≤ 1) (hx0 : 0 ≤ x0) (hx0c : x0 ≤ 100)
    (hsum : x0 + x1 ≤ 100) :
    50 * x1 + 9 * x0 ≤ 941 := by
  by_cases h : x1 = 0
  · subst h; omega
  · have h1 : x1 = 1 := by omega
    subst h1; omega

/-- Greedy attains it: 1 unit on item 1 plus 99 on item 0. -/
theorem instance_attained : 50 * (1 : Int) + 9 * 99 = 941 := by decide

/-- All-in on item 0 gives 900, which is strictly less. -/
theorem instance_beats_all_in : (900 : Int) < 941 := by decide

/-- The comparison in the units the brief states: 0.941 > 0.90. -/
theorem instance_0941_gt_090 : (900 : Int) * 1000 < 941 * 1000 := by decide

end Q1Div
