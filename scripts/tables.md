### Boundary check

log2(1e18) = 59.794705707973
2^59.79 = 9.967436e+17 (-0.3256%)
2^59.7947 = 9.999960e+17

### Invariants — machine-checked by `assertions()`

| # | invariant | state |
|---|---|---|
| 1 | A1 c_mulg == 15,000 ns (ZEN4) | PASS |
| 2 | A2 no ladder row prices ecmult_var | PASS |
| 3 | A3 ecmult_var stays 45,000 ns, unused by ladders | PASS |
| 4 | A4 derive(5,3) has exactly 2 non-hardened ecmult_gen | PASS |
| 5 | A5 the leaf itself costs 1 ecmult_gen | PASS |
| 6 | A6 Delta_marg == 15,430 ns | PASS |
| 7 | A7 per-leaf floor == 16,169.31 ns (16.17 us) | PASS |
| 8 | A8 floor >= 1 ecmult_gen (removal would break it) | PASS |
| 9 | A9 W_U == 38,042.75 units | PASS |
| 10 | A10 W_H == 19,619.75 units | PASS |
| 11 | A11 anchor H - U == +1.000 bit exactly (8192/4096) | PASS |
| 12 | A11b pipeline H - U == +0.955 bit (PBKDF2 only doubles) | PASS |
| 13 | A12 checksum bits: 12w -> 4, 24w -> 8 | PASS |
| 14 | A13 k=1: T(n=24) == 192 | PASS |
| 15 | A14 k=1: T(n=12) == 1,536 | PASS |
| 16 | A15 k=1 inversion is 8x (n=12 dearer) | PASS |
| 17 | A16 inversion closes by k=4 (24w > 12w) | PASS |
| 18 | A17 k=5 raw sieve clears 59.7947 at both n | PASS |
| 19 | A18 ECO J/ev in [1.0e-07,1.6e-07] | PASS |
| 20 | A18p ECO fleet power 13 kW inside band | PASS |
| 21 | A18i ECO power == rate x J/ev exactly | PASS |
| 22 | A18c ECO J/ev == 3.25 W/core at 40 ns | PASS |
| 23 | A18 SPOT J/ev in [1.0e-07,1.6e-07] | PASS |
| 24 | A18p SPOT fleet power 130 kW inside band | PASS |
| 25 | A18i SPOT power == rate x J/ev exactly | PASS |
| 26 | A18c SPOT J/ev == 3.25 W/core at 40 ns | PASS |
| 27 | A18r new/old J/ev == 130/3 == 43.33x | PASS |
| 28 | A18v energy == wall x fleet power, all cells/modes/profiles (<5%) | PASS |
| 29 | A24 SPOT n_gpus == 325 at 400 W/part | PASS |
| 30 | A25 SPOT $/MWh == 325 x $0.25 / 0.13 == $625 | PASS |
| 31 | A26 ECO $/MWh == $50 energy-only; no rental term | PASS |
| 32 | A27 repricing is x32.5 on SPOT, x1.00 on ECO | PASS |
| 33 | A19 SINGLE_PRED: k=1..5 == F,F,F,WALL,INFEASIBLE | PASS |
| 34 | A19 FULL_FANOUT: k=1..5 == F,F,F,WALL,INFEASIBLE | PASS |
| 35 | A19k k=4 WALL on the KDF floor alone (no mode can rescue it) | PASS |
| 36 | A20 both fan-out modes declared; FULL == N_hyp x SINGLE | PASS |
| 37 | A21 every ladder row carries b_pass; baseline rows are 0 | PASS |
| 38 | A23 H grading changes no class (all cells, both modes) | PASS |
| 39 | A22 b_pass=8 re-opens path_mismatch to T=256, not RANK-0 | PASS |

39/39 assertions hold. Any edit that breaks one makes `d_cost_model.py` exit non-zero before a single table is emitted.

### D1 sharing table (ZEN4_LIBSECP)

| family | mode | S(p*) ns | delta per branch ns | shareable? |
|---|---|---|---|---|
| f1 SHA256 | M2 | 40.0 | 0 | scalar reused |
| f2 SHA256^2 | M2 | 80.0 | 0 | scalar reused |
| f3 salted SHA256 | M2 | 40.0 | 0 | template-level salt block |
| f4 BIP39+BIP32 | M3 | 740,170 | 15,430 | prefix tree, per-candidate |
| f5 PBKDF2-c (c=1e5) | M1 | 36,000,360 | 0 | none across predicates |
| f6 scrypt 2^14 | M1 | 20,971,520 | 0 | none (memory fill) |

### D1 f4 amortisation: S/K + delta per leaf (ZEN4_LIBSECP)

| d_pre | S (ns) | K=1 | K=10 | K=1000 | + delta | per leaf at K=1000 |
|---|---|---|---|---|---|---|
| 1 | 738,450 | 738.5 us | 73.84 us | 0.738 us | 15.430 us | 16.17 us |
| 3 | 739,310 | 739.3 us | 73.93 us | 0.739 us | 15.430 us | 16.17 us |
| 4 | 739,740 | 739.7 us | 73.97 us | 0.740 us | 15.430 us | 16.17 us |
| 5 | 740,170 | 740.2 us | 74.02 us | 0.740 us | 15.430 us | 16.17 us |

D1 falsifier threshold: K* = C_setup / Delta_c = 740,170 / 15,430 = 47.97  -> fan-out overtakes the seed at K >= 48

### D2 ladder (per-predicate, cumulative, mode M1)

| tier | ops (exact, Layer 1) | ZEN4 ns | xP2PK | GENERIC ns | xP2PK |
|---|---|---|---|---|---|
| V1 P2PK | ecmult_gen=1 | 15,000 | 1.0000 | 234,000 | 1.0000 |
| V2 hash160 | ecmult_gen=1, ripemd_comp=1, sha256_comp=1 | 15,130 | 1.0087 | 234,130 | 1.0006 |
| V3 BIP84 d=5 | ecmult_gen=3, hmac512=5, ripemd_comp=1, scalar_add=5, sha256_comp=1 | 47,280 | 3.1520 | 704,280 | 3.0097 |
| V4 TapTweak | ecmult_gen=4, hmac512=5, padd=1, ripemd_comp=1, scalar_add=5, sha256_comp=3 | 62,560 | 4.1707 | 938,560 | 4.0109 |

### D2 epsilon crossover (template penalty < eps of total)

| profile | Delta (ns) | eps | c_kdf threshold | PBKDF2 iters (H) | PBKDF2 iters (U) |
|---|---|---|---|---|---|
| ZEN4_LIBSECP | 47,560 | 0.01 | 4.708 ms | 13,079 | 6,540 |
| ZEN4_LIBSECP | 47,560 | 0.001 | 47.512 ms | 131,979 | 65,990 |
| GENERIC_REF | 704,560 | 0.01 | 69.751 ms | 193,754 | 96,877 |
| GENERIC_REF | 704,560 | 0.001 | 703.855 ms | 1,955,154 | 977,577 |

### R3 inversion depth: V3(d,h) > V4, by non-hardened count m = d-h

| profile | m=0 (all hardened) | m=2 (BIP84-like) | m=d (all non-hardened) |
|---|---|---|---|
| ZEN4_LIBSECP | d >= 111 | d >= 41 | d >= 4 |
| GENERIC_REF | d >= 1639 | d >= 550 | d >= 4 |

### R2 H-vs-U: units per PBKDF2 iteration at c = 1e5

| convention | sha512_comp/iter | units/iter (c_512=180 ns) | W at c=1e5 | B_max |
|---|---|---|---|---|
| H hoisted | 2 | 9.000 | 900,000 | 40.015 |
| U unhoisted | 4 | 18.000 | 1,800,000 | 39.015 |
| H, c_512 = 178.2 ns (630 cyc @ 3.535 GHz) | 2 | 8.910 | 891,000 | 40.030 |

### R4 BIP39(2048)+BIP32 d=5 — exact primitive sum vs the 45.62 row

| convention | profile | W (units) | B_max | vs 18 495.2 u | delta bits vs 45.62 |
|---|---|---|---|---|---|
| H (2 comp/iter) | ZEN4_LIBSECP | 19,620 | 45.535 | 1.061x | -0.085 |
| H (2 comp/iter) | GENERIC_REF | 36,045 | 44.657 | 1.949x | -0.963 |
| U (4 comp/iter) | ZEN4_LIBSECP | 38,043 | 44.579 | 2.057x | -1.041 |
| U (4 comp/iter) | GENERIC_REF | 54,468 | 44.062 | 2.945x | -1.558 |

### R5 K-branch generalisation: c_kdf > K * Delta_bar * (1-eps)/eps

| mode | Delta_bar (ns) | K | eps=1% threshold | eps=0.1% threshold |
|---|---|---|---|---|
| M2 same-scalar format fan-out | 130 | 1 | 12.9 us | 129.9 us |
| M2 same-scalar format fan-out | 130 | 10 | 128.7 us | 1.299 ms |
| M2 same-scalar format fan-out | 130 | 100 | 1.287 ms | 12.987 ms |
| M2 same-scalar format fan-out | 130 | 1000 | 12.870 ms | 129.870 ms |
| M3 distinct BIP32 leaf | 15,430 | 1 | 1.528 ms | 15.415 ms |
| M3 distinct BIP32 leaf | 15,430 | 10 | 15.276 ms | 154.146 ms |
| M3 distinct BIP32 leaf | 15,430 | 100 | 152.757 ms | 1.541 s |
| M3 distinct BIP32 leaf | 15,430 | 1000 | 1.528 s | 15.415 s |

### 1.4.1 c_mulg is fixed-base only — derivation, not restatement

| operation | basis | ns | sha512-equiv | x fixed-base |
|---|---|---|---|---|
| ecmult_gen k*G | comb table, G fixed | 15,000 | 83.3 | 1.00 |
| ecmult_gen t*G | same table, same G (BIP341 tweak) | 15,000 | 83.3 | 1.00 |
| ecmult_var k*P | wNAF, arbitrary P, no precomp | 45,000 | 250.0 | 3.00 |
| GENERIC ecmult_gen | 1300 sha512 compressions (stipulated) | 234,000 | 1300.0 | 15.60 |

Rule: only the fixed-base column may price `k*G` or `t*G`. The 45 000 ns variable-base figure is admissible solely on `ecmult_var`, which no ladder row uses. Asserted as A1–A3, not trusted as prose.

### 1.4.2 distinct-leaf floor — at least one fixed-base mult per leaf

| component | ns | note |
|---|---|---|
| C_setup = BIP39(2048) + HMAC + 3 hardened levels (BIP84 prefix) | 739,310 | one per candidate |
| setup share at K=1000 | 739.31 | C_setup / K |
| HMAC-SHA512 (c_par, ser_P(K_par)||i) | 380 | per leaf |
| scalar add mod n | 50 | per leaf |
| fixed-base ecmult_gen (leaf pubkey) | 15,000 | per leaf, irreducible |
| per-leaf total | 16169.31 | the 16.17 us floor |
| counterfactual without ecmult_gen | 1169.31 | 1.17 us — falsified |
| floor / counterfactual | 13.83x | ecmult_gen is 92.8% of the floor |

The floor is `C_setup/K + Delta_marg`; it cannot fall below one `ecmult_gen` because each distinct leaf needs its own fixed-base mult. Asserted as A4–A8.

### 1.4.3 K* — two Deltas, one anchor

| quantity | value | note |
|---|---|---|
| Delta_marg | 15,430 ns | hmac + scalar_add + ecmult_gen; the Delta in the eps inequality |
| Delta_loaded at K=1000 | 16,169.31 ns | C_setup/1000 + Delta_marg = 16.17 us |
| K* = C_setup / Delta_loaded | 45.72 | 739.31 us / 16.17 us — the ~46 anchor |
| integer crossover | K >= 46 | fan-out equals the seed at 46 distinct leaves |
| C_setup / Delta_marg | 47.91 | contrast only: not the anchor, and not the eps gate |

$K^* = 45.72$, so at $K \ge 46$ distinct leaves the BIP32 fan-out costs as much as the BIP39 seed that produced it. The $\varepsilon$-gate below is a different inequality and uses $\Delta_{marg}$, not $K^*$.

### 1.5.1 eps surface, pinned at three (K, eps) points

| K | eps | c_kdf > K*Delta*(1-eps)/eps | conservative K*Delta/eps | overshoot | iters (U) | iters (H) | fan-out share at threshold |
|---|---|---|---|---|---|---|---|
| 10 | 5% | 2.932 ms | 3.086 ms | x1.0526 | 4,072 | 8,144 | 5% / 4.76% (cons.) |
| 100 | 5% | 29.317 ms | 30.860 ms | x1.0526 | 40,718 | 81,436 | 5% / 4.76% (cons.) |
| 100 | 1% | 152.757 ms | 154.300 ms | x1.0101 | 212,162 | 424,325 | 1% / 0.99% (cons.) |

The branch term is *slack* above the pinned threshold: at $c_{kdf} = K\Delta(1-\varepsilon)/\varepsilon$ the fan-out consumes exactly $\varepsilon$ of the total, and the slack grows as $\varepsilon$ shrinks. $K\Delta/\varepsilon$ is a **conservative upper bound** only — it overshoots by $1/(1-\varepsilon)$, i.e. 5.3 % at $\varepsilon=5\%$ and 1.0 % at $\varepsilon=1\%$, and it is never the operative test.

### R7 / D3 M4 block — mnemonic word uncertainty

| model | n | k | N = W^k*C(n;k) | bits | minus ENT/32 | B_max | > 59.7947 |
|---|---|---|---|---|---|---|---|
| missing (unknown values) | 12 | 1 | 2.4576e+04 | 14.5850 | 4 | 10.5850 | no |
| missing (unknown values) | 12 | 2 | 2.7682e+08 | 28.0444 | 4 | 24.0444 | no |
| missing (unknown values) | 12 | 3 | 1.8898e+12 | 40.7814 | 4 | 36.7814 | no |
| missing (unknown values) | 12 | 4 | 8.7081e+15 | 52.9513 | 4 | 48.9513 | no |
| missing (unknown values) | 12 | 5 | 2.8535e+19 | 64.6294 | 4 | 60.6294 | YES |
| missing (unknown values) | 24 | 1 | 4.9152e+04 | 15.5850 | 8 | 7.5850 | no |
| missing (unknown values) | 24 | 2 | 1.1576e+09 | 30.1085 | 8 | 22.1085 | no |
| missing (unknown values) | 24 | 3 | 1.7386e+13 | 43.9830 | 8 | 35.9830 | no |
| missing (unknown values) | 24 | 4 | 1.8693e+17 | 57.3753 | 8 | 49.3753 | no |
| missing (unknown values) | 24 | 5 | 1.5314e+21 | 70.3753 | 8 | 62.3753 | YES |
| known multiset (order only) | 12 | 1 | 12 | 3.5850 | 4 | -0.4150 | no |
| known multiset (order only) | 12 | 2 | 132 | 7.0444 | 4 | 3.0444 | no |
| known multiset (order only) | 12 | 3 | 1,320 | 10.3663 | 4 | 6.3663 | no |
| known multiset (order only) | 12 | 4 | 11,880 | 13.5362 | 4 | 9.5362 | no |
| known multiset (order only) | 12 | 5 | 95,040 | 16.5362 | 4 | 12.5362 | no |
| known multiset (order only) | 24 | 1 | 24 | 4.5850 | 8 | -3.4150 | no |
| known multiset (order only) | 24 | 2 | 552 | 9.1085 | 8 | 1.1085 | no |
| known multiset (order only) | 24 | 3 | 12,144 | 13.5680 | 8 | 5.5680 | no |
| known multiset (order only) | 24 | 4 | 255,024 | 17.9603 | 8 | 9.9603 | no |
| known multiset (order only) | 24 | 5 | 5,100,480 | 22.2822 | 8 | 14.2822 | no |

### D3 census, H convention (2 comp/iter) and U (4 comp/iter), ZEN4_LIBSECP

| tier | mode | W (units) | c | M | B_alu | B_cap | B_bw | B_max H | B_max U | binds |
|---|---|---|---|---|---|---|---|---|---|---|
| Argon2id 1024 MiB, t=3 | M1 | 100,663,296 | 4.03 s | 1024 MiB | 33.21 | 27.92 | 33.85 | **27.92** | n/a | cap |
| Argon2id 64 MiB, t=3 | M1 | 6,291,456 | 251.66 ms | 64 MiB | 37.21 | 35.92 | 37.85 | **35.92** | n/a | cap |
| BIP39(2048)+BIP32 d=5 | M1 | 19,620 | 0.78 ms | — | 45.53 | — | — | **45.53** | **44.53** | alu |
| PBKDF2-SHA512 c=1e5 | M1 | 900,009 | 36.00 ms | — | 40.02 | — | — | **40.02** | **39.02** | alu |
| PBKDF2-SHA512 c=1e6 | M1 | 9,000,009 | 360.00 ms | — | 36.69 | — | — | **36.69** | **35.69** | alu |
| PBKDF2-SHA512 c=1e7 | M1 | 90,000,009 | 3.60 s | — | 33.37 | — | — | **33.37** | **32.37** | alu |
| SHA256 bare | M1 | 1 | 0.00 ms | — | 59.79 | — | — | **59.79** | n/a | alu |
| double SHA256 | M1 | 2 | 0.00 ms | — | 58.79 | — | — | **58.79** | n/a | alu |
| salted SHA256 | M1 | 1 | 0.00 ms | — | 59.79 | — | — | **59.79** | n/a | alu |
| scrypt 2^14,8,1 | M1 | 524,288 | 20.97 ms | 16 MiB | 40.79 | 41.51 | 40.44 | **40.44** | n/a | bw |
| scrypt 2^15,8,1 | M1 | 1,048,576 | 41.94 ms | 32 MiB | 39.79 | 39.51 | 39.44 | **39.44** | n/a | bw |
| scrypt 2^20,8,1 | M1 | 33,554,432 | 1.34 s | 1024 MiB | 34.79 | 29.51 | 34.44 | **29.51** | n/a | cap |

Capacity/ALU crossover M* = 26.2 MiB

### R7a two-stage anchor — stage 1 = checksum sieve, stage 2 = PBKDF2-2048

| convention | comp/iter | c | sha512_comp | of which setup | W (units) | B_max | delta vs U (bits) |
|---|---|---|---|---|---|---|---|
| U unhoisted (primary) | 4 | 2048 | 8,192 | 0 | 36,864 | 44.6248 | +0.0000 |
| H hoisted (delta column) | 2 | 2048 | 4,098 | 2 | 18,441 | 45.6241 | +0.9993 |

Anchor, both conventions: stage 2 is $4c = 8{,}192$ SHA-512 compressions per candidate at `U` (primary, every ladder cell graded here) and $2c = 4{,}096$ at `H` (hoisted; delta column only, exactly $+1.000$ bit). The H row carries 2 one-time setup compressions on top (108.5 ppm of $W$), which is why the exact Layer-1 count is 4 098 and the anchor is quoted as 4 096.

Stage 1 is the checksum sieve and it is *not* a compression: 12 words carry 4 checksum bits, 24 words carry 8, so stage 1 divides the raw candidate count by 16 or 256 respectively. Stage 2 runs only on survivors, which is why the ladder below applies $W$ to the post-checksum count and never to the raw one.

### R7b levers — both require the artifact; neither is A1

| lever | artifact | what changes | T | Delta_marg | K* | class |
|---|---|---|---|---|---|---|
| A1 baseline (no artifact) | none | full seed->leaf pipeline | sieve | 15,430 ns | 45.72 | — |
| L1 xpub known | xpub at depth d | compare at d=3 against the xpub point; drops 2 child ecmult_gen per leaf | unchanged | 430 ns | 632.26 | cost only |
| L2 xpub + 1 child priv (A2) | xpub and one non-hardened k_i | k_par = k_i - I_L mod n; ladder bypassed entirely | 1 | 0 ns | n/a | RANK-0 |

L1 removes $2 \times 15{,}000$ ns of child `ecmult_gen` per leaf and leaves the candidate count $T$ **unchanged** — the space is the same, each evaluation is cheaper, so the marginal $\Delta$ falls from 15,430 ns to 430 ns and $K^*$ rises to 632. L2 does not price anything: it flags $T=1$ before the ladder is consulted. Both are artifact-conditional (class A2); neither is available under A1, the no-artifact baseline this document prices.

### 09C-2 energy constant — shipped value vs corrected value

| quantity | 09/09C shipped | 09C-2 | ratio | note |
|---|---|---|---|---|
| J/ev | 3.0e-09 | 1.3e-07 | x43.33 | one SHA-256-compression-equivalent |
| W per core at 40 ns/unit | 0.075 W | 3.25 W | x43.33 | 2.5e7 units/s/core |
| ECO fleet power (1e11 ev/s) | 300 W | 13.0 kW | x43.33 | 4,000 cores |
| SPOT fleet power (1e12 ev/s) | 3.0 kW | 130.0 kW | x43.33 | 40,000 cores |

`J_per_ev = 1.3e-7` is tagged **[HEURISTIC-ESTIMATE, uncalibrated]**. `energy == wall x fleet_power` is a **construction identity, not a hardware calibration**: `power := rate x J_per_ev` and `energy := ev x J_per_ev`, so the two routes to MWh agree by algebra. The identity proves the two routes agree; it does **not** prove that 1.3e-7 J/ev is physically right, nor that any real fleet draws the power this model assigns it. The band [1.0e-7, 1.6e-7] is a plausibility window, not a measurement.

The shipped $3.0\times10^{-9}$ J/ev prices a 1e12 ev/s fleet at 3 kW: one card for the whole fleet. At 40 ns per unit one core performs 2.5e7 units/s, so $1.3\times10^{-7}$ J/ev is 3.25 W/core and the ECO fleet is 4,000 cores / 13 kW. Every dollar figure in 09 was low by exactly $43.33\times$; the correction is applied by recomputation, not by scaling the prose.

### 09C-3 SPOT repricing — 400 W per part, $0.25/part-hour

| profile | fleet kW | n_gpus = kW / 0.400 | rental line | billing axis |
|---|---|---|---|---|
| ECO | 13.0 | 32.5 | none — energy only | $0.05/kWh = $50/MWh |
| SPOT | 130.0 | 325 | 325 x $0.25 = $81.25/h | $625/MWh |

The part count is a power-bookkeeping device, not a device inventory. ECO's 32.5 is fractional on purpose: ECO prices energy only and carries **no** rental term, so the fractional count is never multiplied by a part-hour rate and is not rounded to a whole device. SPOT is the only profile with a rental line, and its count is integral: 130 kW / 0.400 kW = 325 parts.

| step | expression | value |
|---|---|---|
| 1 parts | 130.0 kW / 0.400 kW per part | 325 |
| 2 rental | 325 x $0.25/part-hr | $81.25/h |
| 3 energy rate | 130.0 kW / 1e3 | 0.13 MWh/h |
| 4 price | $81.25/h / 0.13 MWh/h | $625.00/MWh |
| 5 old axis | 1 part-hr per 1e11 units at 130 kW = 13 kW/part | $2.50/h / 0.13 MWh/h = $19.23/MWh |
| 6 ratio | $625 / $19.23 | x32.5 |

SPOT now bills **$625/MWh**, 12.5x the ECO energy-only price of $50/MWh, and every SPOT dollar column in this document follows from that single rate. The superseded $19.23/MWh was not a price at all: it charged 10 part-hours per 1e12 ev/s, i.e. 13 kW per part at 1.3e-7 J/ev, which no 400 W part can draw. Class bands are unchanged — they depend on `ev`, not on price.

### 09C-2 invariance test — energy == wall x fleet power, per profile

| profile | ev/s | J/ev | fleet kW | band kW | cores | W/core | cells | max rel err | verdict |
|---|---|---|---|---|---|---|---|---|---|
| ECO | 1e+11 | 1.3e-07 | 13.0 | [10, 16] | 4,000 | 3.25 | 20 | 1.4e-16 | PASS (<5%) |
| SPOT | 1e+12 | 1.3e-07 | 130.0 | [100, 160] | 40,000 | 3.25 | 20 | 2.1e-16 | PASS (<5%) |

| k | n | fanout | ev | MWh | wall@ECO | wall x 13 kW (MWh) | wall@SPOT | wall x 130 kW (MWh) |
|---|---|---|---|---|---|---|---|---|
| 3 | 12 | SINGLE_PRED | 4.539e+15 | 0.1639 | 12.6 h | 0.1639 | 1.3 h | 0.1639 |
| 3 | 12 | FULL_FANOUT | 4.539e+16 | 1.639 | 5.3 d | 1.639 | 12.6 h | 1.639 |
| 3 | 24 | SINGLE_PRED | 2.610e+15 | 0.09424 | 7.2 h | 0.09424 | 0.7 h | 0.09424 |
| 3 | 24 | FULL_FANOUT | 2.610e+16 | 0.9424 | 3.0 d | 0.9424 | 7.2 h | 0.9424 |
| 4 | 12 | SINGLE_PRED | 2.091e+19 | 755.3 | 6.63 yr | 755.3 | 242.1 d | 755.3 |
| 4 | 12 | FULL_FANOUT | 2.091e+20 | 7553 | 66.27 yr | 7553 | 6.63 yr | 7553 |
| 4 | 24 | SINGLE_PRED | 2.806e+19 | 1013 | 8.89 yr | 1013 | 324.8 d | 1013 |
| 4 | 24 | FULL_FANOUT | 2.806e+20 | 1.013e+04 | 88.91 yr | 1.013e+04 | 8.89 yr | 1.013e+04 |

Both profiles reproduce the same MWh column from their own $(rate, J/ev, power)$ triple. The identity is exact, so the 5% tolerance is a regression guard, not a fitting window; a heterogeneous fleet is modelled by declaring `j_per_ev` per profile, which changes the power but never breaks the identity.

### 09C-2 fan-out decomposition — units per candidate

| component | ns | units | share of SINGLE_PRED |
|---|---|---|---|
| PBKDF2-HMAC-SHA512, c=2048, U (4 comp/iter) | 1,474,560 | 36,864.00 | 95.93% |
| derive(5,3): 5 HMAC + 5 scalar_add + 2 ecmult_gen | 32,150 | 803.75 | 2.09% |
| leaf pubkey (1 ecmult_gen) | 15,000 | 375.00 | 0.98% |
| one template verification (hash160 + taptweak) | 15,410 | 385.25 | 1.00% |
| **SINGLE_PRED total** | **1,537,120** | **38,428.00** | **100.00%** |
| **FULL_FANOUT total (x10)** | — | **384,280.00** | **x10.00** |

`SINGLE_PRED` = one predicate, one path template, one depth, first hit wins: 38,428.00 units/candidate. `FULL_FANOUT` tests the same candidate against all $N_{hyp} = 10$ declared hypotheses, so 384,280.00 units/candidate. The KDF alone is 95.9% of the single-predicate cost: **no fan-out mode can remove it**, which is why the two columns differ by a factor of 10.0 and not by an order in the per-candidate work.

### R7c feasibility ladder — SINGLE_PRED (S) vs FULL_FANOUT (F), side by side

| k | n | post-csum | b_pass | ev (S) | ev (F) | wall@ECO (S/F) | wall@SPOT (S/F) | MWh (S/F) | $ECO (S/F) | $SPOT (S/F) | class (S/F) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 12 | 1,536 | 0 | 5.903e+07 | 5.903e+08 | 590.3 us / 5.9 ms | 59.0 us / 590.3 us | 2.13e-09 / 2.13e-08 | $1.07e-07 / $1.07e-06 | $1.33e-06 / $1.33e-05 | FEASIBLE / FEASIBLE |
| 1 | 24 | 192 | 0 | 7.378e+06 | 7.378e+07 | 73.8 us / 737.8 us | 7.4 us / 73.8 us | 2.66e-10 / 2.66e-09 | $1.33e-08 / $1.33e-07 | $1.67e-07 / $1.67e-06 | FEASIBLE / FEASIBLE |
| 2 | 12 | 17,301,504 | 0 | 6.649e+11 | 6.649e+12 | 6.6 s / 66.5 s | 664.9 ms / 6.6 s | 2.4e-05 / 0.00024 | $1.20e-03 / $0.01 | $0.02 / $0.15 | FEASIBLE / FEASIBLE |
| 2 | 24 | 4,521,984 | 0 | 1.738e+11 | 1.738e+12 | 1.7 s / 17.4 s | 173.8 ms / 1.7 s | 6.28e-06 / 6.28e-05 | $3.14e-04 / $3.14e-03 | $3.92e-03 / $0.04 | FEASIBLE / FEASIBLE |
| 3 | 12 | 118,111,600,640 | 0 | 4.539e+15 | 4.539e+16 | 12.6 h / 5.3 d | 1.3 h / 12.6 h | 0.164 / 1.64 | $8.20 / $81.95 | $102.44 / $1.0k | FEASIBLE / FEASIBLE |
| 3 | 24 | 67,914,170,368 | 0 | 2.610e+15 | 2.610e+16 | 7.2 h / 3.0 d | 0.7 h / 7.2 h | 0.0942 / 0.942 | $4.71 / $47.12 | $58.90 / $589.02 | FEASIBLE / FEASIBLE |
| 4 | 12 | 544,258,255,749,120 | 0 | 2.091e+19 | 2.091e+20 | 6.63 yr / 66.27 yr | 242.1 d / 6.63 yr | 755 / 7.55e+03 | $37.8k / $377.6k | $472.0k / $4.7M | WALL / WALL |
| 4 | 24 | 730,213,159,796,736 | 0 | 2.806e+19 | 2.806e+20 | 8.89 yr / 88.91 yr | 324.8 d / 8.89 yr | 1.01e+03 / 1.01e+04 | $50.7k / $506.7k | $633.3k / $6.3M | WALL / WALL |
| 5 | 12 | 1,783,425,452,438,716,416 | 0 | 6.853e+22 | 6.853e+23 | 21715.30 yr / 217152.96 yr | 2171.53 yr / 21715.30 yr | 2.47e+06 / 2.47e+07 | $123.7M / $1237.4M | $1546.8M / $15467.6M | INFEASIBLE / INFEASIBLE |
| 5 | 24 | 5,981,906,205,054,861,312 | 0 | 2.299e+23 | 2.299e+24 | 72836.72 yr / 728367.21 yr | 7283.67 yr / 72836.72 yr | 8.3e+06 / 8.3e+07 | $415.0M / $4150.5M | $5188.1M / $51881.0M | INFEASIBLE / INFEASIBLE |

`fanout_mode` is declared per row and the two columns are never averaged. `SINGLE_PRED` = one predicate, one path template, one depth, first hit wins; `FULL_FANOUT` = 10 declared hypotheses per candidate. The shipped 38,042.75 units/candidate was KDF-dominated and contained **no template term at all**, so `SINGLE_PRED` is 1.0% *dearer* than the shipped row (it adds the one template check the shipped row omitted), while `FULL_FANOUT` is 10.0x dearer.

**k = 4 does not return to days at `SINGLE_PRED`.** The KDF floor alone (36,864 units/candidate, PBKDF2-2048 at U, no derivation, no verification) is 2.006e+19 ev = 20.1x the $10^{18}$ budget = 725 MWh at ECO. The cell is `WALL` in both modes and no fan-out choice can move it; `FEASIBLE-EXPENSIVE` is arithmetically excluded for k=4, and the ~1-order premise is falsified by the 95.9% KDF share. The `SINGLE_PRED`/`FULL_FANOUT` disagreement is a factor of 10 in ev, energy and dollars, and it changes no class.

Grading at `H` moves each `ev` cell by $+0.955$ bit and changes **no class** (asserted). Bands, identical in both modes: $k \le 3$ FEASIBLE; $k = 4$ WALL on energy; $k \ge 5$ INFEASIBLE, the raw sieve already 64.63 (12w) / 70.38 (24w) bits. Low-$k$ inversion unchanged: 192 vs 1,536 candidates at $k=1$ ($8\times$), closing at $k=4$ where $\binom{24}{4}/\binom{12}{4} = 21.5$ overtakes the $2^4$ checksum advantage.

### 09C-2 passphrase field — $b_{pass}$ in every row, 2^b re-opening

| flag | n | b_pass | T (collapse) | T (with pass) | class | note |
|---|---|---|---|---|---|---|
| path_mismatch | 12 | 0 | 1 | 1 | RANK-0 | exact |
| path_mismatch | 12 | 8 | 1 | 256 | not RANK-0 | x256 re-opened |
| path_mismatch | 12 | 16 | 1 | 65,536 | not RANK-0 | x65,536 re-opened |
| wrong_tool | 12 | 0 | 1 | 1 | RANK-0 | exact |
| wrong_tool | 12 | 8 | 1 | 256 | not RANK-0 | x256 re-opened |
| wrong_tool | 12 | 16 | 1 | 65,536 | not RANK-0 | x65,536 re-opened |
| xpub_plus_child | 12 | 0 | 1 | 1 | RANK-0 | exact |
| xpub_plus_child | 12 | 8 | 1 | 256 | not RANK-0 | x256 re-opened |
| xpub_plus_child | 12 | 16 | 1 | 65,536 | not RANK-0 | x65,536 re-opened |
| word_extra | 12 | 0 | 1 | 1 | RANK-0 | exact |
| word_extra | 12 | 8 | 1 | 256 | not RANK-0 | x256 re-opened |
| word_extra | 12 | 16 | 1 | 65,536 | not RANK-0 | x65,536 re-opened |
| word_shuffled | 12 | 0 | 29,937,600 | 29,937,600 | not RANK-0 | rank 2, unchanged |
| word_shuffled | 12 | 8 | 29,937,600 | 7,664,025,600 | not RANK-0 | x256 re-opened |
| word_shuffled | 12 | 16 | 29,937,600 | 1,961,990,553,600 | not RANK-0 | x65,536 re-opened |
| one_word_typo | 12 | 0 | 1,535 | 1,535 | not RANK-0 | rank 2, unchanged |
| one_word_typo | 12 | 8 | 1,535 | 393,024 | not RANK-0 | x256 re-opened |
| one_word_typo | 12 | 16 | 1,535 | 100,614,144 | not RANK-0 | x65,536 re-opened |

$b_{pass}$ is mandatory in every row and is never inferred. A passphrase is the one input that re-opens every collapse: `path_mismatch` at $b_{pass}=8$ returns $T = 256$, not 1, so **no row with $b_{pass} > 0$ may be classed RANK-0** (asserted). The multiplier is exactly $2^{b_{pass}}$ on $T$ and therefore on `ev`, `MWh` and dollars, because the KDF runs once per candidate passphrase.

### D5a Rank-0 flags — predicate, collapse, and exactness

| flag | predicate over declared inputs | algebra | T | b_pass | exactness |
|---|---|---|---|---|---|
| path_mismatch | declared derivation path cannot produce the observed script type / account | the configuration is identified, not searched | 1 | 0 | **exact** — no artifact, no KDF; re-opened at b_pass>0 |
| wrong_tool | the named tool is known not to implement the claimed KDF or derivation | the candidate set is empty or the single declared config | 1 | 0 | **exact** — no artifact, no KDF; re-opened at b_pass>0 |
| xpub_plus_child | xpub at depth d AND one non-hardened child private key k_i (A2) | k_par = (k_i - I_L) mod n | 1 | 0 | **exact given A2** — conditional on the leaked child key; re-opened at b_pass>0 |
| word_extra | one word beyond the declared length, every word known and in order | the mnemonic string is determined; the extra word is not entropy | 1 | 0 | **exact** given the ordered list; T = n+1 if its position is unknown; re-opened at b_pass>0 |
| word_shuffled | the word multiset is known, the order is not | T = n! / prod(m_i!) then / 2^ck | 12!/16 = 29,937,600 | 0 | **not T=1** — rank 2, a reduction only |
| one_word_typo | exactly one word is wrong, position and replacement unknown | T = n * 2047 / 2^ck | 1,535 (12w) / 191 (24w) | 0 | **not T=1** — rank 2, a reduction only |

R0.1 collapses a subtree, not one key: from $k_i$ the parent follows by subtraction, and every non-hardened descendant of that parent follows by addition, $k_j = k_{par} + I_L(j)$, up to the last hardened boundary. Cost is independent of $c_{kdf}$, $K$ and memory — the KDF is never executed, so the cost is one HMAC plus one scalar subtraction (430 ns) regardless of the ladder.

Two flags in this list are *not* collapses and are never allowed to short-circuit: `word_shuffled` and `one_word_typo` reduce $T$ by 3–7 orders of magnitude and stop there. Any screen that returns RANK-0 on either is wrong by construction.

Excluded from the bucket: an xpub alone. It removes the private derivation chain and lets the evaluation stop at $d = 3$, but the seed space stays at $2^{128}$: $T$ is unchanged, so it is a cost collapse (lever L1), not a rank-0 class.

A passphrase destroys every exact collapse unless it is itself known: each flag above yields $T = 2^{b_{pass}} \times (\text{collapse } T)$, so RANK-0 survives only at $b_{pass} = 0$.

### D5b Screen() — the six rank-0 flags, then the reachable verdicts

| flags | mode | n | k | pass_bits | leak | T | bits | verdict | class |
|---|---|---|---|---|---|---|---|---|---|
| path_mismatch | M1 | 12 | 0 | 0 | — | 1 | 0.00 | **RANK-0** | R0.P |
| wrong_tool | M1 | 12 | 0 | 0 | — | 1 | 0.00 | **RANK-0** | R0.T |
| xpub_plus_child | M1 | 12 | 0 | 0 | xpub+k_i | 1 | 0.00 | **RANK-0** | R0.1 |
| word_extra | M1 | 12 | 0 | 0 | — | 1 | 0.00 | **RANK-0** | R0.E |
| word_shuffled | M1 | 12 | 0 | 0 | — | 29,937,600 | 24.84 | **FEASIBLE** | — |
| one_word_typo | M1 | 12 | 0 | 0 | — | 1,535 | 10.58 | **FEASIBLE** | — |
| one_word_typo | M1 | 24 | 0 | 0 | — | 192 | 7.58 | **FEASIBLE** | — |
| path_mismatch | M1 | 12 | 0 | 8 | passphrase | 256 | 8.00 | **FEASIBLE** | — |
| path_mismatch | M1 | 12 | 0 | 16 | passphrase | 65,536 | 16.00 | **FEASIBLE** | — |

A passphrase is the one input that can re-open a rank-0 class: with $b_{pass} = 8$ the same `path_mismatch` returns $T = 256$, not 1. RANK-0 is a statement about the *whole* secret, passphrase included.

### D5c Screen() — parameter points across the verdicts

| mode | c_kdf | K | n | k | fleet | T | bits | ev | wall | MWh | verdict | binding |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M1 | 0 | 1 | 12 | 0 | ECO | 1 | 0.00 | 1.56e+03 | 1.56e-08 | 5.65e-14 | **FEASIBLE** | alu |
| M1 | 36.00 ms | 1 | 12 | 0 | ECO | 1 | 0.00 | 9.02e+05 | 9.02e-06 | 3.26e-11 | **FEASIBLE** | alu |
| M3 | 31.94 ms | 46 | 12 | 0 | ECO | 1 | 0.00 | 8.18e+05 | 8.18e-06 | 2.95e-11 | **FEASIBLE** | alu |
| M3 | 31.94 ms | 46 | 12 | 0 | SPOT | 1 | 0.00 | 8.18e+05 | 8.18e-07 | 2.95e-11 | **FEASIBLE** | alu |
| M4 | 36.00 ms | 1 | 12 | 3 | ECO | 118,111,600,640 | 36.78 | 1.06e+17 | 1.06e+06 | 3.85 | **FEASIBLE** | alu |
| M4 | 36.00 ms | 1 | 12 | 4 | ECO | 544,258,255,749,120 | 48.95 | 4.91e+20 | 4.91e+09 | 1.77e+04 | **WALL** | energy |
| M4 | 36.00 ms | 1 | 12 | 5 | ECO | 1,783,425,452,438,716,416 | 60.63 | 1.61e+24 | 1.61e+13 | 5.81e+07 | **INFEASIBLE** | space |
| M4 | 0 | 1 | 12 | 5 | ECO | 1,783,425,452,438,716,416 | 60.63 | 2.79e+21 | 2.79e+10 | 1.01e+05 | **INFEASIBLE** | space |
| M1 | 251.66 ms | 1 | 12 | 0 | ECO | 1 | 0.00 | 6.29e+06 | 6.29e-05 | 2.27e-10 | **FEASIBLE** | alu |

Verdict order is fixed: RANK-0 first; then (a), split into space (`bits > 59.7947` => INFEASIBLE), energy (`ev > 1e18` => WALL) and time (`wall` past the budget's own clock => WALL, the same inequality); then (b)-(e) as diagnostics, never as gates. $k \ge 5$ with $b_{pass} = 0$ returns INFEASIBLE on space alone, which is why L2 — and only L2 — can rescue it.

D4 falsifiers, co-located with the screens they falsify: (a) W = 1 and no memory/bw constraint binds => B_max returns to 59.7947 exactly; (b) c_kdf < Delta_tpl*(1-eps)/eps => the tier span exceeds eps; (c) c_kdf < K*Delta*(1-eps)/eps => the fan-out exceeds eps of the total; (d) M above the capacity/ALU crossover M* (26.2 MiB at 1e12 ev/s) => the tier is ALU-bound and B_cap is vacuous; (e) toolchain unhoisted (U) => exactly -1.000 bit on every PBKDF2 row.
