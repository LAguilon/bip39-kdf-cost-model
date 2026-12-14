import Std

example (k : Nat) (hk : 1 ≤ k) : 2^4 ∣ 2048^k := by
  have h : 2048 = 2^11 := by norm_num
  rw [h, ← pow_mul]
  refine ⟨2^(11*k - 4), ?_⟩
  rw [← pow_add]
  congr 1
  omega

example (p1 c1 p2 c2 : Rat) (h1 : 0 < c1) (h2 : 0 < c2) :
    (c1 + (1-p1)*c2 ≤ c2 + (1-p2)*c1) ↔ (p2*c1 ≤ p1*c2) := by
  constructor <;> intro h <;> linarith
