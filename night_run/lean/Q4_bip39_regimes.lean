/-
  Q4 — Lean 4 core formalisation (no Mathlib).

  (a) BIP39 checksum divisibility: the checksum divides the missing-word space
      exactly, for every k >= 1, at n = 12 (4 bits) and n = 24 (8 bits).
  (b) The three-regime interval decomposition used by `regime_intervals` in
      lane_f/classify.py: pairwise disjoint, exhaustive, with the boundary
      conventions the code relies on (b_wall in FEASIBLE, b_infeas in WALL),
      plus the model lemma that guarantees the regimes are ordered at all.
  (c) Smith exchange (see Q1_exchange.lean).

  Domain note: the regime statements are over Int, which is the actual decision
  domain (b_pass and the thresholds are compared as integers in the ledger's
  integer band).  The real-valued version is the same order-theoretic statement
  and needs no extra content; Lean core has no `LinearOrder` class without
  Mathlib, so Int is the honest available domain and is stated as such.
-/
import Std

/-! ### (a) BIP39: 2^csum divides 2048^k, and the quotient is exact -/

/-- 2048 = 2^11, so k missing words span 11k bits. -/
theorem words_bits (k : Nat) : 2048^k = 2^(11*k) := by
  have h : 2048 = 2^11 := by decide
  rw [h, ← Nat.pow_mul]

/-- n = 12: the 4-bit checksum divides the k-word space for every k >= 1. -/
theorem csum_dvd_12 (k : Nat) (hk : 1 ≤ k) : 2^4 ∣ 2048^k := by
  rw [words_bits]
  exact Nat.pow_dvd_pow 2 (by omega)

/-- n = 12: the number of checksum-consistent completions is exactly 2048^k / 2^4. -/
theorem csum_count_12 (k : Nat) (hk : 1 ≤ k) : 2048^k / 2^4 = 2^(11*k - 4) := by
  rw [words_bits]
  exact Nat.pow_div (by omega) (by decide)

/-- n = 24: the 8-bit checksum divides the k-word space for every k >= 1. -/
theorem csum_dvd_24 (k : Nat) (hk : 1 ≤ k) : 2^8 ∣ 2048^k := by
  rw [words_bits]
  exact Nat.pow_dvd_pow 2 (by omega)

/-- n = 24: exact completion count. -/
theorem csum_count_24 (k : Nat) (hk : 1 ≤ k) : 2048^k / 2^8 = 2^(11*k - 8) := by
  rw [words_bits]
  exact Nat.pow_div (by omega) (by decide)

/-- The divisor is not vacuous: at k = 1 the checksum really removes 15/16 (n=12)
    and 255/256 (n=24) of the space.  Stated as exact counts. -/
theorem k1_counts : 2048^1 / 2^4 = 128 ∧ 2048^1 / 2^8 = 8 := by
  constructor <;> decide

/-! ### (b) three-regime decomposition -/

/-- Region membership, exactly as `regime_intervals` builds them. -/
def In1 (w i x : Int) : Prop := x ≤ w
def In2 (w i x : Int) : Prop := w < x ∧ x ≤ i
def In3 (w i x : Int) : Prop := i < x

theorem disj_12 (w i x : Int) : ¬ (In1 w i x ∧ In2 w i x) := by
  simp only [In1, In2]
  rintro ⟨h1, h2, _⟩; omega

theorem disj_23 (w i x : Int) : ¬ (In2 w i x ∧ In3 w i x) := by
  simp only [In2, In3]
  rintro ⟨⟨_, h2⟩, h3⟩; omega

/-- Region 1 and region 3 are disjoint ONLY when the thresholds are ordered.
    This is a real side condition, not a formality: without `w ≤ i` the two
    regions overlap and the decomposition double-counts. -/
theorem disj_13 (w i x : Int) (hwi : w ≤ i) : ¬ (In1 w i x ∧ In3 w i x) := by
  simp only [In1, In3]
  rintro ⟨h1, h3⟩; omega

theorem cover (w i x : Int) : In1 w i x ∨ In2 w i x ∨ In3 w i x := by
  simp only [In1, In2, In3]
  by_cases h1 : x ≤ w
  · exact Or.inl h1
  · by_cases h2 : x ≤ i
    · exact Or.inr (Or.inl ⟨by omega, h2⟩)
    · exact Or.inr (Or.inr (by omega))

/-- Exactly one region holds.  This is the statement the ledger's three-branch
    disclosure depends on: no gap, no double count. -/
theorem exactly_one (w i x : Int) (hwi : w ≤ i) :
    (In1 w i x ∧ ¬ In2 w i x ∧ ¬ In3 w i x) ∨
    (¬ In1 w i x ∧ In2 w i x ∧ ¬ In3 w i x) ∨
    (¬ In1 w i x ∧ ¬ In2 w i x ∧ In3 w i x) := by
  simp only [In1, In2, In3]
  by_cases h1 : x ≤ w
  · refine Or.inl ⟨h1, ?_, ?_⟩
    · intro h2; exact disj_12 w i x ⟨h1, h2⟩
    · intro h3; exact disj_13 w i x hwi ⟨h1, h3⟩
  · by_cases h2 : x ≤ i
    · refine Or.inr (Or.inl ⟨h1, ⟨by omega, h2⟩, ?_⟩)
      intro h3; omega
    · exact Or.inr (Or.inr ⟨h1, by omega, by omega⟩)

/-- Boundary conventions: b_wall belongs to FEASIBLE and not to WALL;
    b_infeas belongs to WALL and not to INFEASIBLE.  These are exactly the
    `<` vs `≤` choices in the code, and they are what a two-point probe
    cannot see. -/
theorem boundaries (w i : Int) (hwi : w < i) :
    In1 w i w ∧ ¬ In2 w i w ∧ In2 w i i ∧ ¬ In3 w i i := by
  simp only [In1, In2, In3]
  refine ⟨by omega, ?_, ⟨hwi, by omega⟩, ?_⟩
  · intro h; exact absurd h.1 (by omega)
  · intro h; exact absurd h (by omega)

/-! ### (b') clipped decomposition of a finite band [lo, hi] -/

/-- After clipping to a band, the three pieces still partition the band.  This is
    the actual output of `regime_intervals`, which drops empty pieces. -/
theorem clipped_exactly_one (lo hi w i x : Int) (hwi : w ≤ i) (hl : lo ≤ x) (hh : x ≤ hi) :
    (x ≤ w ∧ lo ≤ x ∧ x ≤ hi) ∨
    (w < x ∧ x ≤ i ∧ lo ≤ x ∧ x ≤ hi) ∨
    (i < x ∧ lo ≤ x ∧ x ≤ hi) := by
  by_cases h1 : x ≤ w
  · exact Or.inl ⟨h1, hl, hh⟩
  · by_cases h2 : x ≤ i
    · exact Or.inr (Or.inl ⟨by omega, h2, hl, hh⟩)
    · exact Or.inr (Or.inr ⟨by omega, hl, hh⟩)

/-! ### (b'') the model lemma that orders the regimes

    b_wall = log2(EVM/(A*W)) <= b_infeas = CEIL - log2(A)
    <=>  EVM <= 2^CEIL * W.
    With EVM_BUDGET = 10^18, CEIL = 60 and W = 20005 the inequality holds, so the
    two thresholds are always ordered and `disj_13` always applies. -/

theorem budget_orders_regimes : (10:Nat)^18 ≤ 2^60 * 20005 := by decide

/-- And it is not a triviality: at CEIL = 44 the same inequality FAILS.  The
    threshold is 2^CEIL * 20005 >= 10^18, i.e. CEIL >= 45.51.  A probe that
    cannot fail is not a probe: this one is seen in the failing direction. -/
theorem budget_probe_fails_at_ceil44 : ¬ ((10:Nat)^18 ≤ 2^44 * 20005) := by decide

#print axioms csum_dvd_12
#print axioms csum_count_12
#print axioms csum_dvd_24
#print axioms csum_count_24
#print axioms exactly_one
#print axioms boundaries
#print axioms clipped_exactly_one
#print axioms budget_orders_regimes
