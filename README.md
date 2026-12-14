# BIP39 / PBKDF2 Deterministic Cost Model & Verification Harness

Hash-pinned, reproducible cryptanalytic cost modelling for BIP39 mnemonic and passphrase recovery spaces. Separates **Layer 1** dimensionless primitive operation counts from **Layer 2** pluggable hardware/energy profiles, verified by zero-import isolated specification graders and Lean 4 formal proofs.

> **Scope & Safety Boundary:** Read-only diagnostic and cost-classification toolkit (`D-DIAG`). Contains zero key-sweeping workers, zero network/RPC dependencies, zero live third-party target data, and zero transaction-signing or broadcast logic.

---

## Key Verified Findings

1. **Mnemonic vs. passphrase checksum asymmetry (256× trap).** BIP39's `ENT/32`-bit SHA-256 checksum (`4` bits at 12w, `8` at 24w) sieves missing mnemonic words (`k > 0`) before PBKDF2, but **never** divides passphrase candidates (`k = 0`), which enter `PBKDF2-HMAC-SHA512` directly as salt: `_csum_bits(n, 0) == 0`, `T_cand(k=0, n=24, b=30) == 2**30` exactly.

2. **Slot topology breaks the `k = 4` wall (495× to 10,626×).** Unindexed `k = 4` missing words sit in `WALL` (`2.007e19 ev`, `755.1 MWh`, `6.63 yr` ECO at `U`). With physical slot-index evidence (`INDEXED`), `C(n,k) -> 1`:
   - **12-word `k = 4` indexed:** `2^40` post-checksum candidates -> **`2.55 d` ECO** (`6.11 h` SPOT) under `H_EXACT`.
   - **24-word `k = 4` indexed:** `2^36` post-checksum candidates -> **`3.82 h` ECO** (`22.9 min` SPOT) under `H_EXACT`. The 24-word `8`-bit checksum yields a `16×` advantage over 12-word once `C(24,4) = 10,626` is eliminated; `CONTIGUOUS` tears reduce `10,626 -> 21` (`506×`).

3. **Byte-instrumented HMAC midstate hoisting (`H_EXACT`).** Hoisting inner/outer `HMAC-SHA512` key blocks across `c = 2,048` iterations reduces SHA-512 compressions per candidate from `8,192` (`U`) to **`4,098`** (`<= 128 B` UTF-8 mnemonic; all 12w) or **`4,100`** (`129..215 B`; worst-case 24w, requiring `K' = SHA512(mnemonic)`). This shifts the `1e18 ev` passphrase feasibility boundary `b_wall` from `44.564835` to **`45.506633`** bits.

4. **Budgeted sequential search split (Lean 4 verified).**
   - **Divisible candidate tranches:** Smith's rule (`p_j / c_j` descending) is globally optimal for both expected work `E[T]` and hit probability under any hard budget `B` (`14` Lean 4 theorems, zero `sorry`, axioms ⊆ `{propext, Quot.sound}`).
   - **Indivisible all-or-nothing jobs (0-1 knapsack):** greedy `p/c`, with or without a scalar dual threshold `λ`, has an integrality gap scaling as `OPT / greedy = B / 1.01`; requires exact 0-1 DP / branch-and-bound or `max(greedy, best_single)` (½-approximation).

5. **Reversible quantum / Grover ceiling (`R-1 A8` closed).** Pinning 64-bit SHA-512 to RFC 6234 gives `752` core modular additions (`192` schedule + `560` round) + `8` feedforward = `760` adds per compression (`95,744` Toffoli/compression; `3.9236e8` Toffoli/candidate at `H_EXACT`). Under NIST `MAXDEPTH` caps, parallel Grover scales as `Θ(N)` — remaining `2.5×–48×` worse than classical enumeration at `2^40`.

---

## Repository Layout

`night_run/` is **not** inside this directory; it lives one level up, beside `research_kb/`.

```text
research_kb/09_kdf_cost_model/
├── COST_MODEL.md            # Canonical model document (662 lines, frozen)
├── STATUS.md                # Changelog + freeze pins (09C-3) + superseded-defect log
├── README.md                # this file
├── scripts/
│   ├── d_cost_model.py      # Layer 1 counts, Layer 2 profiles, --check / --md gates
│   ├── tables.md            # Generated only — never hand-edited
│   ├── params.json          # Pinned parameters (pass 09C-3)
│   └── verify_tree.py       # Deterministic POSIX tree hash + __pycache__ guard
├── lane_f/                  # Intake admission, exact classifier, append-only ledger
│   ├── admit.py             # Admission + slot-evidence gates
│   ├── classify.py          # Exact integer T_cand, H_EXACT, 3-regime interval algebra
│   ├── spec_F3.py           # Zero-import grader (G1-G4, RFC 8018 block instrumentation)
│   ├── spec_F4.py           # Zero-import grader (129 point bands, 8,385 interval pairs)
│   ├── LEDGER.md            # Append-only, prefix-verified ledger + R-1 appendices
│   ├── ledger.json          # Machine-readable diagnostic rows
│   └── STATUS.md            # Lane status + superseded-defect audit
└── lane_r1/                 # Adversarial cost research (A1-A10), REPORT.md

research_kb/../night_run/     # beside research_kb/, NOT inside it
    ├── lean/
    │   ├── Q1_exchange.lean         # Unconstrained E[T] optimality (Smith's rule)
    │   └── Q4_bip39_regimes.lean    # Checksum divisibility + disjoint 3-regime partition
    └── q1_resolved/
        ├── Q1_divisible.lean        # Budgeted divisible optimality (zero sorry)
        └── RESULTS.md               # Divisible vs 0-1 knapsack DP / B&B benchmarks
```

**Freeze pin (`09C-3`, 2026-12-13).** `scripts/d_cost_model.py` `a2e451e0…beef6`, `COST_MODEL.md` `2017737c…8a97`, `scripts/tables.md` `dd53e953…1e8`, `scripts/params.json` `d1e03cdd…8967c`. The earlier `6b1f5120` pin refers to the superseded 09C closure and must not be used.

---

## Architecture & Cost Equations

### Layer 1 (dimensionless work) vs Layer 2 (hardware profiles)

All classifications grade dimensionless work `T` (`ev`) before projecting onto hardware. `energy == wall × fleet_power` holds to machine precision (`< 2e-16` relative error) by construction — it is an internal consistency identity, **not** a hardware calibration.

```
T_cand(n, k, b_pass, τ) = pos_factor(n, k, τ) · (2048^k / 2^csum(n,k)) · 2^b_pass
```

with `csum(n, 0) = 0` and `csum(n, k>0) = ENT/32 ∈ {4, 8}`, computed in exact Python `int` arithmetic (`11k >= CS` guarantees exact power-of-two division for all `k >= 1`).

| Profile | Throughput (`ev/s`) | Power (`kW`) | `J/ev` | Energy rate | Role |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **ECO** | `1.0e11` | `13.0` | `1.3e-7` | `$50 / MWh` | Baseline sustained capacity |
| **SPOT** | `1.0e12` | `130.0` | `1.3e-7` | `$625 / MWh` | `10×` burst (`325` GPUs @ `400 W`, `$0.25/GPU-hr`) |

`J_per_ev = 1.3e-7` is tagged `[HEURISTIC-ESTIMATE, uncalibrated]` until measured against hardware benchmarks.

### Methodology: zero-import isolated graders

Tests that import and re-evaluate the implementation's own helper formulas cannot catch a specification error (`[TAUTOLOGY]`). Every `spec_*.py` grader:

1. **Imports zero symbols from `classify.py` or `admit.py`** — standard library only (`hashlib`, `math`, `typing`).
2. Computes SHA-512 block counts by **instrumenting exact byte lengths** fed into compression blocks (`16`-byte length trailer, `128`-byte block boundary).
3. Enforces **append-only byte-prefix invariance** on `LEDGER.md` and recomputes derived landmarks (`45.506633`) from scratch, blocking silent documentation drift.

---

## Quickstart & Verification

Requires **Python 3.11+** (zero third-party `pip` packages) and optionally **Lean 4** to replay the formal proofs.

```bash
export PYTHONDONTWRITEBYTECODE=1
set -euo pipefail

# 1. Verify the frozen base model (order-invariant determinism + hash pins)
python3 scripts/d_cost_model.py --check

# 2. Zero-import graders and the landmark drift guard
python3 lane_f/f3_grade.py        # runs spec_F3.py against raw solver output
python3 lane_f/spec_F4.py         # standalone (129 point bands, 8,385 interval pairs)
python3 lane_f/l1_landmarks.py --check

# 3. Replay Lean 4 formalisations (zero sorry; standard axioms only)
#    night_run/ is inside the repo root
lean night_run/lean/Q1_exchange.lean
lean night_run/lean/Q4_bip39_regimes.lean
lean night_run/q1_resolved/Q1_divisible.lean

# 4. Deterministic directory digest and .pyc contamination guard
python3 scripts/verify_tree.py lane_f
```

---

## Audit Trail of Caught & Superseded Defects

`lane_f/STATUS.md` and `STATUS.md` preserve superseded figures explicitly rather than rewriting history:

- **256× passphrase checksum bug (`F-1`).** An early classifier applied the `8`-bit 24-word mnemonic checksum to `k = 0` passphrase searches (`2^30 -> 2^22`), quoting `1.6 s` instead of `6.88 min` ECO. Fixed via `_csum_bits(n, 0) == 0`.
- **Two-point probe blindness (`F-1` / `F-4`).** Probing only the `[b_lo, b_hi]` endpoints missed interior `WALL` plateaus on wide bands (`[30, 128]`), and naive half-open intervals dropped degenerate point bands (`(46, 46) -> []`). Replaced with exact analytical 3-regime partitioning (`129/129` point bands and `8,385/8,385` `lo < hi` pairs verified).
- **Blanket `k >= 4` fanout ban (`F-3 G4`).** Replaced a proxy rule (`k >= 4`) with a direct scale-free budget check (`ev(FULL_FANOUT) <= 1e18`).
- **SHA-512 adder overcount (`F-4 P2`).** Reconciled the inherited `816` figure (`64×4 + 80×7 + 0`) against RFC 6234 (`64×3 + 80×7 + 8 = 760`).

## License

Declared **MIT** (code) / **CC-BY-4.0** (documentation and mathematical appendices).

*No `LICENSE` file is present in the tree yet; the declaration above is intent, not an executed grant. Add `LICENSE` and `LICENSE-docs` before publishing.*
