# R-1 — ADVERSARIAL COST RESEARCH: KDF AND SIEVE AXIS

STATUS: COMPLETE. Read-only; `classify.py` unmodified; `--check` exit 0.

**Pre-flight.** `--check` exit 0; `44.5648`/`59.7947` at `LEDGER.md` §F.12.2. Anchor b=44 via `Classify()`: 1.7592186e13 / 6.760325e17 / 78.2445 d ECO / 24.4123 MWh / $1220.61 — exact, **not `[STALE]`**. No SAT solver; A4 measured by CNF construction.

| Avenue | Target | Measured / Proven Delta | Verify | Falsifier | Verdict | `Classify()` Change |
|---|---|---|---|---|---|---|
| A1 | T1 | a 8,192→**4,098** (12w), 8,194→**4,100** (24w); W→20,005; **0.9418 bit**; =H+2, all k. b k=0 **1.00049x** | 1.9 s | a 2 over H; b **FIRES** | CLOSED / CLOSED | none (a = inherited H) |
| A2 | T2 | a last-unknown **128**, interior **111** (mean 128, sd 11): ratio **1.15**, not 2,048 → 2^-11 **false**; constructive 16x/256x on **0.0026% of W**. b 495→1 (**8.951 bit**), 10,626→1 (**13.375 bit**); **3 cell flips** | 74 s | a **FIRES**; b `positions_known` absent | CLOSED / **OPEN-CHEAP** | b add `positions_known`; `/comb(n,k)` |
| A3 | T2 | substitution **1,535.25 = F3 R0.Y**; transposition 11/16; contiguous = A2b; prefix confusion **0 at ≥4 letters** (2,048 distinct, 0 collisions) | 0 s | **FIRES** (F3 Rank-2) | CLOSED | none |
| A4 | T1+T2 | **1,303,088 clauses / 374,832 vars** per compression (validated 2/8/80r); **5.337e9 clauses** per candidate = 42.7 GB; propagation from fixed output **0/128** bits | 2.0 s | parse 0.534 s/cand vs 3.84e-7 s enum = **1.39e6x → FIRES**; 42.7 GB < 1 TiB | CLOSED | none |
| A5 | T1+T2 | T_cand **0.00%**, KDF **0.00%**; derivation amortisation **0.084% of W** at m=1,000 | 0 s | **FIRES** | CLOSED | none |
| A6 | T1/T2 | 2^b·64 B vs 2^b·8 B: **8x over every b** (b=44: 1.13 PB); **0% reuse** | 0 s | both **FIRE** | CLOSED | none |
| A7 | T1 | **I(U₁..U_r ; DK) = 512 bits**, not 0; extractable **0** | 0 s | **does not fire** — mis-specified | CLOSED | none |
| A8 | T2 | **3.29e6 queries** at b=44; **1.40e15 Toffoli**, T-depth ≥1.40e15 | n/a | no query/ev mix | NEEDS-DATA | none |
| A9 | T1 | 80-round preimage **2^512**; 2^64 = complete break | 0 s | 2^512 > 2^64 → **FIRES** | CLOSED | none |
| A10 | — | **delta_T = 0**. Real: interval partition coverage+disjointness; BIP39 word↔salt factorisation. Tautologies: `_csum_bits(n,0)=0`; k=4 floor | — | no | INERT | none |

## A1

4 comps/HMAC (inner 2 + outer 2), len≤111 → 2048×4 = **8,192**; 24w is 187 B > 128, adding K′=SHA-512(mnemonic) = 2 → **8,194**. ipad/opad depend on K0 **only** (RFC 2104) → compress once: 2+2048·2 = **4,098** (24w 4,100). Exact = **2c+2**; H = 4,096 is the setup-free idealisation, optimistic by 2 comps = **7.04e-4 bit**; holds all k. KDF 36,864/38,428 = **95.93%**; hoisted → W = 20,005 = 1.921x = **0.9418 bit**; no flip (k=4 ev 2.091e19→1.089e19). k=0 sharing = **1.00049x**; k>0 impossible — distinct mnemonics, K0 differs, ipad/opad are K0-only. Counts validated vs `hashlib`.

## A2

*Last unknown*: word n−1 carries C in its low bits, so the rest plus the top 11−CS bits fix E and **force** C — a bijection, not a filter: 2048^k/2^CS exactly (128; 262,144). *Last known*: C pinned, passes iff SHA-256(E)[:CS]=C — a **filter**, binomial, mean 128 sd 10.6, range 111–149 (k=2 → 262,087).

E equal → **2^-11 false** (ratio 1.15); the real asymmetry is deterministic-vs-fluctuating, decaying 2^(−11k/2+CS/2) = 8.8%, 0.19%, **1.0e-4%** at k=1,2,4. Constructive generation cuts Stage-1 16x/256x, but Stage-1 is 1 unit of 38,428 → **1.7e-5 of T** at k=5. INERT. (b) Positions replace C(n,k) by 1; `Classify()` has no `positions_known` and multiplies by `comb(n,k)` unconditionally; injection flips **k=4/12w WALL→FEASIBLE (4.89 d)**, **k=5/12w INFEASIBLE→WALL**, **k=4/24w WALL→FEASIBLE (0.31 d)**.

## Most surprising

**A7.** The brief predicted I(U₁..U_r ; DK) = 0 and asked for CLOSED on that basis. The reverse holds: DK = U₁⊕…⊕U_c with U_j = PRF(P,U_{j−1}), so DK is a *deterministic function of U₁* and the information is **maximal, 512 bits**. Still CLOSED, but the falsifier is inverted — a correlation-sampling test would have passed it. Same failure mode as the 256x error.
