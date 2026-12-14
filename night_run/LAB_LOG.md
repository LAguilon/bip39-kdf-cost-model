# LAB_LOG — N-1 autonomous overnight loop

Append-only. One block per cycle. Raw exit codes, exact numbers, verdict.
Baselines (start of run, 2026-12-13 20:5x):
- `09_kdf_cost_model` tree sha256 = `1a4fd6468b1b4adb21e4629471f8dc092dcee76959305ca49c6e5c89c3ffd8f1`
- `lane_f` tree sha256           = `ed5252317fa164b2472175b19c93e43458ed42017cf7553759015199dc77e24f` (24 files)
- `python3 scripts/d_cost_model.py --check` -> `OK: determinism 4/4, tables and params byte-identical, pins match`, exit 0
  (**cwd-sensitive**: run from `research_kb/09_kdf_cost_model`, else false `DRIFT: tables.md missing`, exit 1.
  Observed and discarded as a harness artifact, not a real drift.)

---

## C1 — Q1 Smith ordering: exchange optimality + the budget claim is FALSE

Depth: 1 (no child spawned; the cycle closed with a proof, not an OPEN-CHEAP).
Spec: `night_run/spec_c1.py` (35 checks). Solver: `night_run/solver_c1.py`. Proof: `night_run/lean/Q1_exchange.lean`.

Model declared up front: disjoint hypotheses, priors p_j with Σp_j ≤ 1, one categorical
draw, full-search cost c_j, stop at first hit. Survival after a prefix = `1 - Σ p_i`
(**additive**), not `Π(1-p_i)` (**independent tests**). Both were computed; they differ.

| quantity | disjoint (declared) | independent (cross-check) |
|---|---|---|
| Smith order (desc p/c) | `[4,1,3,2,0]` | same |
| E[T] Smith | `3123/10 = 312.30` | `189117/400 = 472.79` |
| E[T] natural `[0..4]` | `25122/25 = 1004.88` | `40297591/40000 = 1007.44` |
| speedup | `16748/5205 = 3.2176x` | `2.1306x` |

- Exhaustive argmin over all 120 permutations (exact `Fraction`): unique minimiser = the
  Smith order, **1 tie**. `smith_is_argmin_disjoint = true`, `smith_is_argmin_indep = true`
  -> the ordering is **model-invariant**; only the numbers move.
- Monte-Carlo (400k trials, independent sampler): 312.77 vs 1004.92 (disjoint); both within
  0.3% of exact. `sum(c_j) = T_max = 1059` conserved on the no-hit path.

**CLOSED (proof) — the seed's second clause is false.** "Maximises hit probability per MWh
under **any** budget B" fails in the integral (whole-hypothesis) model:
B = 100, p = (0.90, 0.05), c = (100, 1). Index p/c: 0.0090 vs 0.0500 -> Smith order `[1,0]`.
  - Smith order: buy hyp 1 (cost 1), remaining 99 < 100 -> hit prob **1/20 = 0.05**
  - reversed `[0,1]`: buy hyp 0 (cost 100) -> hit prob **9/10 = 0.90**
  Ratio **18x** in favour of the order Smith forbids. Cause: a hard budget strands you
  *before* the high-prior expensive hypothesis; E[T] optimality is a statement about the
  full horizon, not about any truncated one.

**Corrected theorem (fractional relaxation).** If a hypothesis can be searched for a
fraction t ∈ [0,1] at cost t·c_j for hit probability t·p_j, the budget problem is the
fractional knapsack and the greedy p/c order is optimal with a stopping threshold:
search j iff `p_j/c_j > λ`, where λ is the dual price of budget. Verified at B = 1000:
λ = `1/18000`, value = `13801/18000`, budget saturated exactly, dual
`λB + Σ max(0, p_j - λ c_j) = 13801/18000` = primal (weak duality tight -> optimal),
partial item j=0 at t = 841/900. Reduced-cost conditions hold on all five items.

Lean 4 core (no Mathlib), compiled `LEAN_EXIT=0`:
- `smith_swap : (s*c1 + (s-p1)*c2 ≤ s*c2 + (s-p2)*c1) ↔ (p2*c1 ≤ p1*c2)`
- `smith_swap_strict` (strict form)
- `n3_sorted_strictly_optimal` : sorted order strictly beats all 5 other orders at n=3
`#print axioms` -> `[propext, Quot.sound]` only. No `sorryAx`.

`spec_c1.py` exit **0**, 35/35.

Harness incidents (both caught by the spec before any verdict, none shipped):
1. solver mutated module globals to build the counterexample and then "restored" them from
   the already-mutated binding (aliasing) -> `IndexError`.
2. spec reused the name `B` for the counterexample budget (100) inside the knapsack block
   (budget 1000) -> dual/primal mismatch of exactly p0 = 0.05.
3. my own first "disjoint recursion" `c1 + (1-p1)*E[rest]` was the *independent* model; the
   spec's F2 (recursion vs closed form) rejected all 120 orders. Corrected to
   `E(π,s) = s*c1 + E(rest, s-p1)`.
Verdict stands only because each of the three was caught by an independent recomputation,
not by inspection.

Integrity after cycle: `09` tree hash unchanged, `lane_f` tree hash unchanged, `--check` exit 0.

---

## C2 — Q2 soft-decision A* vs hard thresholding: FALSIFIER FIRES

Depth: 1. Spec: `night_run/spec_c2.py` (75 checks). Solver: `night_run/solver_c2.py`.
Model declared: 2048 4-letter tokens (BIP39's prefix-uniqueness property), graded
per-position letter evidence, Bayes posterior over the vocabulary, real SHA-256 4-bit
checksum, 128-bit entropy.

**PART A — realistic plate geometry (the decisive measurement).**
Per-slot posterior support over 24 slots in 6 trials: min 1, **median 1**, max 3.
Hard threshold m = 1 in every trial; the truth is rank 1 in 6/6. Soft and hard therefore
enumerate the *same* candidate set: `max_gain_90 = 0.0625` (i.e. soft never wins).
**FALSIFIER FIRES -> CLOSED (proof).** Soft A* does not beat hard thresholding by 2x on
realistic plate noise; it does not beat it at all.

Mechanism (exact, not statistical): a word is identified by its 4-letter prefix, so
`support ~= 2048 * prod_pos |S_pos| / 26^4`. To reach 3 words/slot the reader must admit
`(3 * 26^4 / 2048)^(1/4) = 5.09` letters per position — a reader that cannot separate more
than a fifth of the alphabet at every position. No plate OCR is that bad. The soft-decision
machinery has **no posterior spread to exploit**; the seed's premise ("real damaged plates
give soft per-slot distributions") is false for BIP39's designed geometry.

**PART B — where the 2x would live (hypothetical graded front-end).** Geometric posterior
`p_r = (1-rho) rho^r`, four iid slots; likelihood order = order of `S = sum r_i`, so
everything is closed-form: soft `N = C(K+4,4)`, hard `(m+1)^4`.

| rho | words/slot | K | n_soft | n_hard | gain@90% | kdf_soft | kdf_hard |
|---|---|---|---|---|---|---|---|
| 0.30 | 4 | 4 | 70 | 256 | 3.657 | 4.4 | 16.0 |
| 0.50 | 6 | 8 | 495 | 1 296 | 2.618 | 30.9 | 81.0 |
| 0.70 | 11 | 17 | 5 985 | 14 641 | 2.446 | 374 | 915 |
| 0.80 | 17 | 28 | 35 960 | 83 521 | 2.323 | 2 248 | 5 220 |
| 0.90 | 35 | 61 | 677 040 | 1 500 625 | 2.216 | 42 315 | 93 789 |
| 0.95 | 72 | 128 | 12 082 785 | 26 873 856 | 2.224 | 755 174 | 1 679 616 |
| 0.98 | 181 | 329 | 503 167 995 | 1 073 283 121 | 2.133 | 3.14e7 | 6.71e7 |

Gain is **bounded, not growing**: min 2.133, max 5.4 for support >= 3 words/slot, and it
tends to 2.133 as rho -> 1. At 99% recall the range is 1.89-4.96. So even in the best case
the exact-order advantage is ~2.1-3.7x, and the *absolute* saving scales with search size
(12 KDF at support 4; 3.6e7 KDF at support 181). Integer block effects make the ratio
non-monotone at trivial support (rho=0.15 gives 1.067).

Cross-checks: best-first order verified non-increasing; exact mass oracle at rho=0.7 lands
in `(C(K+3,4), C(K+4,4)] = (4845, 5985]` at 5222 — the enumerator stops inside the tie
block S=K, which is exact. The 16x checksum estimator (recall = 16*sum valid L) is unbiased
for mass but noisy in *count* when the mass curve is flat (3641 vs 5985 at rho=0.7), so the
count comparison uses the mass oracle, not the estimator.

`spec_c2.py` exit **0**, 75/75. Three defects caught by the spec before any verdict:
(1) per-slot posteriors were not normalised over the 2048-word vocabulary (sum 0.1785, not 1);
(2) my verification convolution folded the accumulated distribution into itself (8-fold
instead of 4-fold), giving P(S<=K)=0.385 at rho=0.9 where the solver's binomial form gave
~0.9 — the solver was right, the checker was wrong;
(3) `sorted(ev, key=int)` on a list of dicts.

Integrity: both tree hashes unchanged, `--check` exit 0.

---

## C3 — Q3 close R-1 A8: exact reversible count + MAXDEPTH scaling theorem

Depth: 1. Spec: `night_run/spec_c3.py` (135 checks). Solver: `night_run/solver_c3.py`.
Derived from FIPS 180-4 structure, not copied. Adder model: CDKM ripple-carry, 2n-1 = 127
Toffoli at n=64; Ch = 1, Maj = 2 Toffoli; Toffoli = 7 T, T-depth 3.

| quantity | value | note |
|---|---|---|
| 64-bit adds / round | 7 | T1 chain 4, T2 1, e 1, a 1 |
| schedule adds | 192 | 64 words x 3 |
| adds / compression | **752** | inherited A8 model said 816 (+8.5%, no breakdown) |
| Toffoli / compression | 95 744 | 752x127 + 80x3 |
| Toffoli / candidate | **392 358 912** | x 4 098 hoisted compressions |
| T / candidate | **2 746 512 384** | x 7 |
| T-depth / candidate | 627 485 760 (ripple) / 32 456 160 (lookahead) | |

**Scaling theorem.** With `S` machines and depth budget `2^MD`, the minimum machine count
that fits is `S* = N (pi D / (4 2^MD))^2`, and the work there is exactly
`work = N T pi^2 D / (16 2^MD)`. Both `work` and the classical `N W` are **Theta(N)**, so
parallel Grover under a fixed MAXDEPTH has the *same* N-scaling as exhaustive search; the
quadratic advantage collapses into the constant `pi^2 D T / (16 2^MD)`. Verified exactly
(V4), and the ratio is b-independent to 1e-3 (V5).

At MAXDEPTH 2^40: `pi^2 D T / (16 2^40) = 5.50e16` (lookahead) vs `W = 20 005` -> the
classical/quantum work ratio is **0.400** (lookahead) and **0.021** (ripple), for every
(k,b). Quantum needs **2.5x** (lookahead) or **48x** (ripple) *more* total work than
classical, because fitting the depth budget costs sqrt(S*) in work.
At k=0, b=44: 3 294 199 Grover iterations, depth 1.07e14, **9 456 machines** to fit 2^40,
work 8.80e17 T vs classical 3.52e17 ev.

Break-even MAXDEPTH (where quantum reaches as far as the classical space ceiling 59.79):
**2^54.50** (lookahead) / **2^58.77** (ripple). Work-equality break-even: **2^41.3**.
NIST 2^40 sits 14-19 bits below the width break-even. **Verdict: CLOSED.** Under
MAXDEPTH 2^40 the quantum column is strictly dominated by classical search for this KDF at
every (k, b); even at 2^64 the advantage is the b-independent constant 2^64/(pi^2 D T/16) =
335x (lookahead) / 17x (ripple), not the 2^(b/2) = 4.2e6 that Grover promises.

Parallel scaling verified exactly: depth ~ S^(-1/2), work ~ S^(+1/2) (V6).

`spec_c3.py` exit **0**, 135/135. Checker defects caught: closed form checked at the integer
S* instead of the real-valued optimum (ceiling error); minimality test vacuous when S* > 2^52
(float cannot represent S*-1) -> replaced by the exact ceil identity; break-even formula
initially mixed the width criterion with the work criterion (they differ by log2 W = 14.3).

---

## C4 — Q4 Lean core + a defect found in the read-only reference code

Depth: 1. Proofs: `night_run/lean/Q1_exchange.lean`, `night_run/lean/Q4_bip39_regimes.lean`.
Spec: `night_run/spec_c4.py` (26 checks). Lean 4.36, **core only** (no Mathlib: no
`linarith`, no `ring`, no `Real`, no `LinearOrder` class -> statements are over `Int`/`Nat`,
which is the ledger's actual decision domain).

Theorems, all with **zero `sorry`** and `#print axioms` = `[propext, Quot.sound]` only:
- `csum_dvd_12/24 : 2^csum | 2048^k` for k >= 1, csum in {4, 8}
- `csum_count_12/24 : 2048^k / 2^csum = 2^(11k - csum)` (exact completion count)
- `exactly_one` : the three regimes are pairwise disjoint **and** exhaustive
- `disj_13` carries the side condition `w <= i` — without it regions 1 and 3 overlap
- `boundaries` : b_wall in FEASIBLE, not in WALL; b_infeas in WALL, not in INFEASIBLE
- `clipped_exactly_one` : after clipping to a band, the pieces still partition it
- `budget_orders_regimes : 10^18 <= 2^60 * 20005` (so the thresholds are always ordered),
  plus `budget_probe_fails_at_ceil44` in the failing direction (threshold is 2^45.51)
- Q1: `smith_swap`, `smith_swap_strict`, `n3_sorted_strictly_optimal`

**DEFECT FOUND IN READ-ONLY CODE (proposal only, not applied).**
`lane_f/classify.py::regime_intervals` uses `a < b` for the WALL and INFEASIBLE branches
but `a <= b` for FEASIBLE. A **degenerate band** `{x}` with `x > b_wall` therefore returns
`[]`. `b_pass_lo == b_pass_hi` is explicitly permitted (`0 <= lo <= hi`), and all five
shipped fixtures use lo = hi = 0, which lands in FEASIBLE and hides the hole. Over 400
random bands, 29 were degenerate and **8 of those returned an empty interval list**.
Consequence: `Classify` emits `intervals: []`, indistinguishable from "no interior
structure", and the `band:interior(n-regimes)` flag can never fire. Decision unaffected
(the verdict is graded at `hi`); the *disclosure* silently vanishes.
One-line fix (for human review): change `if a < b:` to `if a <= b:` in both branches.
Witnesses: `probe_degenerate(10) -> 1 piece`, `probe_degenerate(50) -> []`,
`probe_degenerate(70) -> []`.

`spec_c4.py` exit **0**, 26/26. Integrity incident: importing `classify` wrote
`lane_f/__pycache__/classify.cpython-314.pyc`, changing the lane_f tree hash
(`ed52...` -> `61ea...`). Removed, `sys.dont_write_bytecode = True` added, hashes restored
to baseline and re-verified **after** the spec run. This is the one write that left
`night_run/` and it was self-inflicted by the Python import system, not by an edit.
