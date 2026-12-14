/-
  Q1 — Smith's rule: exchange optimality for sequential search over disjoint sub-spaces.
  Lean 4 core only (no Mathlib). Domain: Int (exact; the model's costs/priors are
  cross-multiplied to integers, so no rounding is introduced anywhere).

  Model formalised:  E(pi) = sum_j (s - P_{<j}) * c_j   with s the initial survival
  and P_{<j} the prior mass already probed.  Only the two-tranche comparison is needed
  for the exchange argument; the global statement follows by adjacent-swap induction
  (verified exhaustively for n = 3 below, and for n = 5 by exact enumeration in
  night_run/spec_c1.py).
-/

/-- Two-tranche exchange.  Swapping adjacent hypotheses 1 and 2 changes E[T] by
    p2*c1 - p1*c2, so "1 before 2" is weakly better exactly when p1/c1 >= p2/c2
    (cross-multiplied: p2*c1 <= p1*c2).  No sign assumption on the costs is needed
    for the equivalence; positivity is only needed to read it as a ratio. -/
theorem smith_swap (s p1 p2 c1 c2 : Int) :
    (s * c1 + (s - p1) * c2 ≤ s * c2 + (s - p2) * c1) ↔ (p2 * c1 ≤ p1 * c2) := by
  rw [Int.sub_mul, Int.sub_mul]
  constructor <;> intro h <;> omega

/-- The strict form: swapping a strict inversion strictly decreases E[T]. -/
theorem smith_swap_strict (s p1 p2 c1 c2 : Int) :
    (s * c1 + (s - p1) * c2 < s * c2 + (s - p2) * c1) ↔ (p2 * c1 < p1 * c2) := by
  rw [Int.sub_mul, Int.sub_mul]
  constructor <;> intro h <;> omega

/-- n = 3, complete global optimality: if 0,1,2 are in strictly descending p/c order,
    the sorted order beats every one of the other five orders strictly.  Together with
    `smith_swap` (each adjacent inversion-fixing swap is a strict improvement) this is
    the full exchange argument at n = 3, with no sorting library. -/
theorem n3_sorted_strictly_optimal
    (p0 p1 p2 c0 c1 c2 : Int)
    (h01 : p1 * c0 < p0 * c1)    -- 0 before 1
    (h12 : p2 * c1 < p1 * c2)    -- 1 before 2
    (h02 : p2 * c0 < p0 * c2) :  -- 0 before 2
    (c0 + (1 - p0) * c1 + (1 - p0 - p1) * c2
      < c1 + (1 - p1) * c0 + (1 - p1 - p0) * c2) ∧
    (c0 + (1 - p0) * c1 + (1 - p0 - p1) * c2
      < c0 + (1 - p0) * c2 + (1 - p0 - p2) * c1) ∧
    (c0 + (1 - p0) * c1 + (1 - p0 - p1) * c2
      < c1 + (1 - p1) * c2 + (1 - p1 - p2) * c0) ∧
    (c0 + (1 - p0) * c1 + (1 - p0 - p1) * c2
      < c2 + (1 - p2) * c0 + (1 - p2 - p0) * c1) ∧
    (c0 + (1 - p0) * c1 + (1 - p0 - p1) * c2
      < c2 + (1 - p2) * c1 + (1 - p2 - p1) * c0) := by
  refine ⟨?_, ?_, ?_, ?_, ?_⟩ <;> simp only [Int.sub_mul, Int.one_mul] <;> omega

#print axioms smith_swap
#print axioms smith_swap_strict
#print axioms n3_sorted_strictly_optimal
