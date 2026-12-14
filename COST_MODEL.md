# 09 — DETERMINISTIC COST MODEL FOR CANDIDATE-SECRET EVALUATION

STATUS: **FROZEN** at pass 09C-2, 2026-12-13. D1 method and D3 shape accepted; all figures
re-derived from a two-layer script. R1–R8 landed at 09C; 09C-2 lands the model corrections
R9–R10: the energy constant (43.3x low, so every dollar figure in 09 was wrong by that factor),
per-row `fanout_mode`, a mandatory `b_pass` field, and order-invariance as the determinism test.
Three numbers moved materially at 09C; at 09C-2 every energy and dollar figure moved by 43.3x
and no class changed. See §8. Edit rule: §9.

**Scope discipline.** An operations-and-bytes cost model over a *synthetic* candidate string
`p*` and *synthetic* parameters. No target material is used, generated, or accepted: no
addresses, xpubs, public keys, hashes, or seed words appear below, and no component ingests a
target's template set. Where a claim would only become meaningful with a real target, §6 says
so and stops.

**Regenerability.** Every table in §1–§5 is the literal stdout of `scripts/d_cost_model.py`.
No figure in this document is hand-edited. If a number cannot be reproduced by running the
script, it does not belong here.

---

## §0 Two layers, and four modes

The earlier version conflated three different kinds of quantity in one constant table:
dimensionless operation counts, per-operation nanosecond costs, and derived composites. That
is what produced the `c_mul`/`c_mulg` mix (R1) and the `H`/`U` ambiguity (R2). The model is now
split.

| Layer | Content | Units | Code |
|---|---|---|---|
| **L1** | exact primitive-operation counts | integers / `Fraction` | `OPS`, `C()`, `plus()`, `times()`, builders |
| **L2** | pluggable hardware timing profiles | ns per operation | `PROFILES` |

Layer 1 knows nothing about time. A Layer-1 object is a map over nine primitive counters:

```
sha256_comp, sha512_comp, ripemd_comp, hmac512,
ecmult_gen, ecmult_var, padd, scalar_add, mem_bytes
```

`hmac512` is a *composite* counter — one invocation is 2 `sha512_comp` plus one key-XOR/call
overhead. It is kept separate so that PBKDF2 iteration counts (pure `sha512_comp`) never get
confused with discrete HMAC invocations. `mem_bytes` is a count of bytes, not a time; it feeds
the capacity constraint only.

Layer 2 is a profile: a map from the same nine names to nanoseconds. Two are defined.

| op | `ZEN4_LIBSECP` | `GENERIC_REF` | basis |
|---|---|---|---|
| `sha256_comp` | 40 ns | 40 ns | SHA-NI, ~140 cyc @ 3.5 GHz |
| `sha512_comp` | 180 ns | 180 ns | no x86 SHA-512 ext, ~630 cyc |
| `ripemd_comp` | 90 ns | 90 ns | ~315 cyc |
| `hmac512` | 380 ns | 380 ns | $2c_{512}+20$ |
| `ecmult_gen` (fixed base) | **15 000 ns** | **234 000 ns** | libsecp comb / 1300 SHA-512 equiv |
| `ecmult_var` (arbitrary $P$) | 45 000 ns | 45 000 ns | ~$2.2\times10^4$/s/core |
| `padd` | 200 ns | 200 ns | group addition |
| `scalar_add` | 50 ns | 50 ns | add mod $n$ |
| `mem_bytes` | 0 ns | 0 ns | not a time |

Global stipulations, unchanged: $\Phi = 10^{12}$ units/s, $T = 10^{6}$ s, `RAM` $=1$ TiB,
`BW` $=10^{14}$ B/s, $u := c_{256} = 40$ ns.

### 0.1 Mode tags

Every table row carries one. Unlabelled rows are unscorable, so the tag is now mandatory.

| Tag | Meaning | Cost structure |
|---|---|---|
| **M1** | one candidate `p*`, one predicate, one scalar | $c_{kdf} + c_{derive} + c_{verify}$ |
| **M2** | one scalar, $K$ address *formats* | $c_{kdf} + c_{verify} + K\cdot\Delta_{fmt}$ |
| **M3** | one candidate seed, $K$ distinct BIP32 *leaves* | $c_{kdf} + K\cdot(c_{derive}+\Delta_{leaf})$ |
| **M4** | the candidate *space* is combinatorial (missing / permuted mnemonic words) | $B_{max}$ over $W^k\binom{n}{k}$ or $P(n,k)$ |

M1 is the atom. M2 and M3 are the two fan-outs, and they behave completely differently (R5):
M2 shares one `ecmult_gen`, M3 pays one per leaf. M4 is not a fan-out at all — it changes the
size of the space being enumerated, so it acts on `B_max`, not on `c`.

### 0.2 Boundary check

log2(1e18) = 59.794705707973
2^59.79 = 9.967436e+17 (-0.3256%)
2^59.7947 = 9.999960e+17

`log2(10^18) = 59.794705707972525`. Quoting 59.79 understates the budget by 0.326 %
(0.0047 bits). Use 59.7947 for arithmetic, 59.79 for prose.

---

## §1 D1 — Precomputation-sharing structure

### 1.1 Sharing graph

Rooted DAG, root `p*`, sinks `V_j`.

```
p* ──┬─ [f1] SHA256 ─────────────────────────────┐
     ├─ [f2] SHA256∘SHA256 ──────────────────────┤
     ├─ [f3] SHA256(salt‖·)  ← salt-block midstate (template-level, shared ∀p*)
     ├─ [f4] PBKDF2-2048 ─► seed ─► HMAC("Bitcoin seed") ─► node m
     │                              └─► derivation chain: node_{l+1} = f(node_l, i_l)
     │                                    (prefix tree: node at depth d shared by all siblings > d)
     ├─ [f5] PBKDF2-HMAC-SHA512,c:  ipad/opad midstates (candidate-level, 2 compressions, once)
     │                              └─► c iterations × 2 compressions
     └─ [f6] scrypt/Argon2id: H0 = H(p*,salt,params) ─► memory fill (no shareable prefix)
                                        │
                                        ▼
                                   scalar k ∈ [1,n−1]
                                        │
                    ┌───────────────────┼───────────────────┬──────────────────┐
                  V1 P2PK            V2 hash160          V3 BIP84         V4 TapTweak
                  k·G                +SHA256+RMD160     +d·HMAC512      +taggedhash+t·G+add
```

Four sharing mechanisms, four owners:

* **(S1) Midstate reuse, candidate-level.** `K⊕ipad`, `K⊕opad` depend only on `p*`.
  Precompute once: **2 compressions**. Each iteration then costs **2 compressions**. Without
  (S1) an iteration costs 4 — factor 2 exactly. This is the `H`/`U` split of §3.2.
* **(S2) Midstate reuse, template-level.** A fixed 64-byte salt block contributes a constant
  first compression for every candidate ⇒ amortised to zero, but only if `salt` occupies a
  whole leading block. Straddling the boundary: **no sharing**.
* **(S3) Scalar reuse, predicate-level.** `k` is computed once per `(p*, f_i)` and reused by
  every `V_j`. The KDF term is a *max*, not a sum, over predicates — this is M2.
* **(S4) Prefix-tree reuse, branch-level.** Siblings share every ancestor node. Deriving $K$
  leaves at common prefix depth `d_pre` costs one setup plus $K$ leaves — this is M3.

Hardened derivation has **no public-side sharing**: the chain needs the private scalar. Sharing
is across *branches of one candidate*, never across candidates.

### 1.2 Cost decomposition

| family | mode | S(p*) ns | delta per branch ns | shareable? |
|---|---|---|---|---|
| f1 SHA256 | M2 | 40.0 | 0 | scalar reused |
| f2 SHA256^2 | M2 | 80.0 | 0 | scalar reused |
| f3 salted SHA256 | M2 | 40.0 | 0 | template-level salt block |
| f4 BIP39+BIP32 | M3 | 740,170 | 15,430 | prefix tree, per-candidate |
| f5 PBKDF2-c (c=1e5) | M1 | 36,000,360 | 0 | none across predicates |
| f6 scrypt 2^14 | M1 | 20,971,520 | 0 | none (memory fill) |

Two entries need comment. `f4`'s $S$ is quoted at `d_pre = 5`, i.e. the full seed plus five
hardened levels. Its $\delta$ is **15 430 ns** $= c_{hmac512} + c_{scalar\_add} + c_{ecmult\_gen}
= 380 + 50 + 15\,000$: a distinct leaf costs one HMAC, one scalar add, **and one fixed-base
scalar mult** for the leaf's own public key. That last term is the whole of R5.

`f6`'s $S$ at $N=2^{14}$ is 524 288 compressions ≈ 21 ms — a memory fill with no shareable
prefix at all, so $S$ does not amortise with $K$ in the way (S4) does.

### 1.3 Worked amortisation

| d_pre | S (ns) | K=1 | K=10 | K=1000 | + delta | per leaf at K=1000 |
|---|---|---|---|---|---|---|
| 1 | 738,450 | 738.5 us | 73.84 us | 0.738 us | 15.430 us | 16.17 us |
| 3 | 739,310 | 739.3 us | 73.93 us | 0.739 us | 15.430 us | 16.17 us |
| 4 | 739,740 | 739.7 us | 73.97 us | 0.740 us | 15.430 us | 16.17 us |
| 5 | 740,170 | 740.2 us | 74.02 us | 0.740 us | 15.430 us | 16.17 us |

D1 falsifier threshold: K* = C_setup / Delta_loaded = 739,310 / 16,169.31 = 45.72  -> fan-out overtakes the seed at K >= 46

Amortisation still works — 739 µs → 0.739 µs per leaf at $K=1000$, a factor $10^3$ — but the
leaf is not free: adding $\delta$ gives **16.17 µs per leaf**, not 0.74 µs. The tree structure
is cheap; the per-leaf scalar mult is not.

The falsifier threshold falls out of the same arithmetic, but it must be graded on the
**loaded** per-leaf cost, not the bare marginal: fan-out overtakes the seed when
$K\Delta_{loaded} > C_{setup}$ with $\Delta_{loaded} = C_{setup}/K + \Delta_{marg}$ at
$K=1000$, i.e. 16 169.31 ns. Hence $K^* = 739.31/16.169 = 45.72$, and at $K \ge 46$ distinct
leaves the BIP32 tree costs more than the BIP39 seed that produced it. Below that, "the seed
is the cost lever" holds. The two figures $C_{setup}/\Delta_{marg} = 47.91$ and
$C_{setup}/\Delta_{loaded} = 45.72$ answer different questions; only the second is the anchor,
and neither is the $\varepsilon$-gate (§1.5).

### 1.4 Two fan-outs, one algebra

M2 and M3 differ only in $\bar\Delta$, and that difference is decisive. Same-scalar format
fan-out (`P2PK`/`hash160`/`P2WPKH` off one `kG`) costs $\bar\Delta_{fmt} = c_{256}+c_{rmd} =
130$ ns per extra format: the scalar mult is shared, only hashing repeats. Distinct BIP32 leaf
fan-out costs $\bar\Delta_{leaf} = c_{hmac512}+c_{scalar\_add}+c_{ecmult\_gen} = 15\,430$ ns,
because each leaf needs its own fixed-base mult.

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

General per-candidate crossover, replacing the old synthesis:

$$c_{kdf} > K\,\bar\Delta\,\frac{1-\varepsilon}{\varepsilon}$$

Two regimes, both read off the table: **free above** $K\bar\Delta(1-\varepsilon)/\varepsilon$
and **dominant below** $\bar\Delta$. At $K=1$, $\varepsilon=1\%$, M3 gives 1.528 ms and
15.43 µs; M2 gives 12.9 µs and 130 ns. Same formula, 119× separation — that is the whole
content of the M2/M3 split.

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

### 1.5 The $\varepsilon$-gate, pinned at three points

The inequality above is the operative test, and it is *slack* above its own threshold: at
$c_{kdf} = K\Delta(1-\varepsilon)/\varepsilon$ the fan-out consumes exactly $\varepsilon$ of
the total, so any $c_{kdf}$ above that line leaves the branch term strictly under
$\varepsilon$. The bound $K\Delta/\varepsilon$ is a **conservative upper bound only** — it
overshoots by $1/(1-\varepsilon)$, i.e. 5.3 % at $\varepsilon=5\%$ and 1.0 % at
$\varepsilon=1\%$ — and is never the operative test. Three pinned points, $\Delta = 15\,430$ ns:

| K | eps | c_kdf > K*Delta*(1-eps)/eps | conservative K*Delta/eps | overshoot | iters (U) | iters (H) | fan-out share at threshold |
|---|---|---|---|---|---|---|---|
| 10 | 5% | 2.932 ms | 3.086 ms | x1.0526 | 4,072 | 8,144 | 5% / 4.76% (cons.) |
| 100 | 5% | 29.317 ms | 30.860 ms | x1.0526 | 40,718 | 81,436 | 5% / 4.76% (cons.) |
| 100 | 1% | 152.757 ms | 154.300 ms | x1.0101 | 212,162 | 424,325 | 1% / 0.99% (cons.) |

Read the last column as the sanity check: at the pinned threshold the branch term is
exactly $\varepsilon$ of the candidate cost; at the conservative bound it is
$\varepsilon/(1+\varepsilon)$, strictly less. Moving from $\varepsilon=5\%$ to
$\varepsilon=1\%$ at $K=100$ costs 5.2× more KDF, which is the real price of insisting the
fan-out be invisible.

---

## §2 D2 — Monotonicity of verification cost (R1 re-emission)

The ladder is cumulative; each tier includes its predecessors, which is the only reading under
which "BIP84-style" is a predicate on a *derived* key.

$$c(p^*) = c_{kdf} + c_{derive} + c_{verify},\qquad
c_{derive} = \sum_i \big[c_{hmac512} + c_{scalar\_add} + \mathbf{1}_{\text{non-hardened}}\cdot c_{ecmult\_gen}\big]$$

| tier | ops (exact, Layer 1) | ZEN4 ns | xP2PK | GENERIC ns | xP2PK |
|---|---|---|---|---|---|
| V1 P2PK | ecmult_gen=1 | 15,000 | 1.0000 | 234,000 | 1.0000 |
| V2 hash160 | sha256_comp=1, ripemd_comp=1, ecmult_gen=1 | 15,130 | 1.0087 | 234,130 | 1.0006 |
| V3 BIP84 d=5 | sha256_comp=1, ripemd_comp=1, hmac512=5, ecmult_gen=3, scalar_add=5 | 47,280 | 3.1520 | 704,280 | 3.0097 |
| V4 TapTweak | sha256_comp=3, ripemd_comp=1, hmac512=5, ecmult_gen=4, padd=1, scalar_add=5 | 62,560 | 4.1707 | 938,560 | 4.0109 |

**What changed and why.** `V1` is `k·G`, a **fixed-base** operation. The previous model priced
it at 45 000 ns, which is the *variable-base* cost — a `c_mul`/`c_mulg` mix. Both `P2PK` (`kG`)
and `TapTweak` (`tG`) are fixed-base, so one consistent `c_mulg` is pinned for both: 15 000 ns
on `ZEN4_LIBSECP`, 234 000 ns on `GENERIC_REF`. The 45 000 figure is retained only where it
belongs, on `ecmult_var`, which this ladder does not use.

`V3` is unchanged at 47 280 ns — but only by coincidence, and the coincidence is worth stating
so nobody reads it as confirmation. Previously $45\,000 + 2\,280$ (base + five 456 ns levels).
Now $15\,130 + 2\,150 + 30\,000$ (base + hash160 + five hardened levels + two non-hardened
`ecmult_gen`). Same total, entirely different composition.

**Verdict, revised.** Previously: "strict but weak — 32.4 % span". Now: **strict and strong**.
At `ZEN4_LIBSECP` the span is 47 560 ns $= \mathbf{317.1\%}$ of `V1`; at `GENERIC_REF`,
704 560 ns $= \mathbf{301.1\%}$. The prior that "the template ladder is negligible" is false at
the verification layer and true only after a KDF is prepended. Tier ratios:

| transition | ZEN4 | GENERIC |
|---|---|---|
| V1 → V2 | ×1.0087 | ×1.0006 |
| V2 → V3 | ×3.1249 | ×3.0080 |
| V3 → V4 | ×1.3232 | ×1.3327 |

The marginal ratio now **increases** at the derivation step (two fixed-base mults arrive at
once, taking the count from 1 to 3) and decreases at the tweak step. The old text had this
backwards, because the old `V1` was inflated by the variable-base cost.

### 2.1 Epsilon crossover

| profile | Delta (ns) | eps | c_kdf threshold | PBKDF2 iters (H) | PBKDF2 iters (U) |
|---|---|---|---|---|---|
| ZEN4_LIBSECP | 47,560 | 0.01 | 4.708 ms | 13,079 | 6,540 |
| ZEN4_LIBSECP | 47,560 | 0.001 | 47.512 ms | 131,979 | 65,990 |
| GENERIC_REF | 704,560 | 0.01 | 69.751 ms | 193,754 | 96,877 |
| GENERIC_REF | 704,560 | 0.001 | 703.855 ms | 1,955,154 | 977,577 |

Template penalty $< \varepsilon$ of total $\iff c_{kdf} > \Delta(1-\varepsilon)/\varepsilon$.
At $\varepsilon = 1\%$ and `ZEN4_LIBSECP`, $\Delta = 47\,560$ ns $\Rightarrow c_{kdf} >
4.708$ ms $\Rightarrow$ PBKDF2-HMAC-SHA512 $c > 13\,079$ iterations ($H$ convention). Under
`GENERIC_REF` the threshold is 69.751 ms $\Rightarrow c > 193\,754$.

So the honest statement is: from $c \approx 1.3\times10^4$ upward the P2PK-vs-TapTweak choice is
worth under 1 %. Below that it is worth up to 4.17×. The earlier "4 004 iterations" was the
threshold for $\Delta = 14\,560$ ns, a span that no longer exists.

---

## §3 D3 — Parameter census and bit-width boundary

$B_{max} = \log_2 N_{max}$,
$N_{max} = \min\!\big(\Phi T/W,\; (RAM/M)(T/c),\; BW\cdot T/\text{bytes}\big)$,
$W = c/u$.

| tier | mode | W (units) | c | M | B_alu | B_cap | B_bw | B_max H | B_max U | binds |
|---|---|---|---|---|---|---|---|---|---|---|
| SHA256 bare | M1 | 1 | 0.00 ms | — | 59.79 | — | — | **59.79** | n/a | alu |
| double SHA256 | M1 | 2 | 0.00 ms | — | 58.79 | — | — | **58.79** | n/a | alu |
| salted SHA256 | M1 | 1 | 0.00 ms | — | 59.79 | — | — | **59.79** | n/a | alu |
| BIP39(2048)+BIP32 d=5 | M1 | 19,620 | 0.78 ms | — | 45.53 | — | — | **45.53** | **44.53** | alu |
| PBKDF2-SHA512 c=1e5 | M1 | 900,009 | 36.00 ms | — | 40.02 | — | — | **40.02** | **39.02** | alu |
| PBKDF2-SHA512 c=1e6 | M1 | 9,000,009 | 360.00 ms | — | 36.69 | — | — | **36.69** | **35.69** | alu |
| PBKDF2-SHA512 c=1e7 | M1 | 90,000,009 | 3.60 s | — | 33.37 | — | — | **33.37** | **32.37** | alu |
| scrypt 2^14,8,1 | M1 | 524,288 | 20.97 ms | 16 MiB | 40.79 | 41.51 | 40.44 | **40.44** | n/a | bw |
| scrypt 2^15,8,1 | M1 | 1,048,576 | 41.94 ms | 32 MiB | 39.79 | 39.51 | 39.44 | **39.44** | n/a | bw |
| scrypt 2^20,8,1 | M1 | 33,554,432 | 1.34 s | 1024 MiB | 34.79 | 29.51 | 34.44 | **29.51** | n/a | cap |
| Argon2id 64 MiB, t=3 | M1 | 6,291,456 | 251.66 ms | 64 MiB | 37.21 | 35.92 | 37.85 | **35.92** | n/a | cap |
| Argon2id 1024 MiB, t=3 | M1 | 100,663,296 | 4.03 s | 1024 MiB | 33.21 | 27.92 | 33.85 | **27.92** | n/a | cap |

Capacity/ALU crossover M* = 26.2 MiB

### 3.1 The two crossovers

**(C1) Capacity before ALU.** Capacity binds iff $\Phi c M > RAM\cdot W$, i.e. iff the workers
needed to saturate $\Phi$, $\Phi c/W = \Phi/(1/u) = 40\,000$, exceed the instances that fit in
RAM:

$$M^* = \frac{RAM}{\Phi u} = \frac{1\ \text{TiB}}{40\,000} = 26.2\ \text{MiB}$$

Independent of the KDF. Every memory-hard KDF above ~26 MiB is capacity-bound on this fleet, and
$B_{cap}$ is linear in $\log_2(RAM/M)$ — the only term a defender moves by *adding memory*
rather than by adding work.

**(C2) Bandwidth before ALU.** Bandwidth binds iff $\text{bytes}/W > BW/\Phi = 1$ byte/unit.
scrypt at $r=8$ touches $4\cdot128rN$ bytes for $4Nr$ compressions ⇒ **128 B/unit** ⇒
bandwidth-bound until capacity takes over at $2^{20}$. Argon2id touches $2mt$ bytes for
$mt/1\text{KiB}$ block ops, and at 64 MiB the block op is ALU-heavy enough that capacity binds
first. The (C2)/(C1) crossover for scrypt sits between $N=2^{15}$ and $N=2^{20}$, i.e. at the
same ~26 MiB, which is why the two constraints are nearly degenerate there.

**Baseline ceiling** 59.79 bits (59.7947 exact). **Tightest tier** Argon2id 1 GiB at
**27.92 bits**, a 31.9-bit collapse. Ordering by defender-favourable (lowest) $B_{max}$:
Argon2id 1 GiB (27.92) < scrypt $2^{20}$ (29.51) < Argon2id 64 MiB (35.92) < PBKDF2 $c=10^6$
(36.69) < scrypt $2^{15}$ (39.44) < PBKDF2 $c=10^5$ (40.02) < scrypt $2^{14}$ (40.44) <
BIP84 (45.53) < bare (59.79). **The D2 ladder is a rounding error on this axis**; the KDF and
memory choice moves ~32 bits.

### 3.2 `H` versus `U` — the compression-count convention

D1 assumes 2 SHA-512 compressions per PBKDF2 iteration with hoisted `ipad`/`opad` midstates.
That is convention **`H`**. A census of third-party tooling must assume **`U`**: the key is
re-XORed per iteration, so 4 compressions. The two differ by exactly one bit of `B_max`.

The reported "~8.91 units/iteration" was **not** evidence of `U`. It is a clock-rounding
artefact: $8.91 \times 40 = 356.4$ ns $= 2 \times 178.2$ ns, i.e. $c_{512}$ quoted as 630 cycles
at 3.535 GHz instead of 180 ns flat.

| convention | sha512_comp/iter | units/iter (c_512=180 ns) | W at c=1e5 | B_max |
|---|---|---|---|---|
| H hoisted | 2 | 9.000 | 900,000 | 40.015 |
| U unhoisted | 4 | 18.000 | 1,800,000 | 39.015 |
| H, c_512 = 178.2 ns (630 cyc @ 3.535 GHz) | 2 | 8.910 | 891,000 | 40.030 |

Resolution: `H` is the model default (it is what a competent attacker does). `U` is reported as
a sensitivity column in the D3 table above, and it is a **pure 1.000-bit shift** on every
HMAC-PBKDF2 row, with no effect on scrypt or Argon2id. No row is allowed to mix
conventions: the D3 table states both columns explicitly rather than leaving one implied.

### 3.3 M4 block — mnemonic word uncertainty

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

$B_{max} = \log_2\!\big(W^k\binom{n}{k}\big) - ENT/32$, $W = 2048$, $ENT/32$ = 4 bits at
$n=12$ and 8 bits at $n=24$ (the checksum is fixed once the entropy is fixed, so it is
subtracted, not added).

**Crossover: $k = 5$ for both $n=12$ and $n=24$.** At $k=4$ the residual is 48.95 bits (12
words) / 49.38 bits (24 words) — comfortably inside the $10^{18}$ budget. At $k=5$ it is 60.63 /
62.38 bits, over the ceiling by 0.83 / 2.58 bits. There is no $k$ between: the jump is
$11 + \log_2\frac{n-4}{5}$ bits, which is 11.68 at $n=12$ and 13.00 at $n=24$.

**The known-multiset row is a different event space and is not a rescaling of the first.** If
the word *set* is known and only the order is unknown, the word choices contribute no entropy at
all — $W^k$ must not appear. The count is the number of injective placements,
$P(n,k) = \binom{n}{k}k!$, and the row is computed that way. Multiplying $W^k\binom{n}{k}$ by
$k!$ would double-count: it would model an adversary who knows neither the words nor their
positions, while claiming to know the multiset. The gap is large — 12.54 vs 60.63 bits at
$n=12$, $k=5$ — and it is the difference between a search that fits the budget and one that does
not. Stated plainly: **the M4 block models "words unknown, positions known" (first row) and
"words known, positions unknown" (second row). It does not model both unknown, which is
$W^k\binom{n}{k}k!$ and is a third, larger space.**

---

## §4 D4 — Quantitative falsifiers

Each claim with the exact inequality that kills it, and the regime where it inverts. F1–F10 are
retained; F1 and F3 are re-derived, F11 is new.

**F1 (template negligibility).** Claim: tier choice contributes $<\varepsilon$ to total cost.
Falsified iff $\Delta_j/(c_{kdf}+c_V) > \varepsilon \iff \boxed{c_{kdf} < \Delta_j(1-\varepsilon)/\varepsilon}$.
$\Delta = 47\,560$ ns, $\varepsilon = 0.01$ ⇒ fails for all $c_{kdf} < 4.708$ ms
($c < 13\,079$, `H`). At $c_{kdf}\to0$ the relative penalty is 317 %.

**F2 (V2 > V1).** Falsified iff $c_{256}+c_{rmd} \le 0$: impossible, strict for all real
parameters. Uninteresting iff $c_{256}+c_{rmd} < \varepsilon c_{ecmult\_gen}$, i.e. iff
$130 < 15\,000\varepsilon$; true for $\varepsilon > 0.0087$.

**F3 (V4 > V3) — the one that actually inverts, now derived rather than asserted.**
The inversion is not a property of depth alone; it is a property of depth *and* the hardened
fraction. Hardened levels cost $c_{hmac512}+c_{scalar\_add} = 430$ ns and **no** `ecmult_gen`.
Non-hardened levels cost the same 430 ns **plus one fixed-base mult**, because non-hardened
derivation is exactly the mode that admits public-side derivation. With $m = d-h$ non-hardened
levels:

$$V_3(d,h) > V_4 \iff V_2 + 430d + 15\,000\,m > V_4
\iff d > \frac{V_4 - V_2 - m\,c_{ecmult\_gen}}{430}$$

| profile | m=0 (all hardened) | m=2 (BIP84-like) | m=d (all non-hardened) |
|---|---|---|---|
| ZEN4_LIBSECP | d >= 111 | d >= 41 | d >= 4 |
| GENERIC_REF | d >= 1639 | d >= 550 | d >= 4 |

So the answer is a *family*, not a number: $d \ge 111$ if the path is fully hardened, $d \ge 41$
at the BIP84 shape ($m=2$), $d \ge 4$ if fully non-hardened. The previously quoted
"$d \ge 29$" came from $(80 + 12\,000 + 200)/430 = 28.56$ with a `c_mulg` of 12 000 and a
per-level rate of 430 — arithmetically consistent, physically wrong on the `c_mulg`.

**F4 (HMAC precomputation saves 2×).** Falsified iff the key is re-derived per iteration, or the
message exceeds one block. Exact saving factor $4/(2+\lceil m/128\rceil)$; $=2$ only for
$m \le 128$ B. This is precisely the `H`/`U` boundary of §3.2, so F4 is the falsifier that
governs the D3 sensitivity column.

**F5 (salt-block sharing).** Falsified iff `salt` does not occupy a whole leading 64-byte block,
or varies per candidate. Then cost is $1 + \lceil(\text{len}(salt)+\text{len}(p^*))/64\rceil$
compressions, not 1.

**F6 (BIP32 prefix sharing helps).** Benefit $= d_{pre}\cdot 430$ ns per extra leaf. Falsified
iff branches diverge at depth 0: then $d_{pre}=0$ and no sharing exists. The amortised claim
$S/K+\delta < S$ holds iff $K>1$.

**F7 (scalar reuse).** Falsified iff two predicates consume *different* scalars from one $f_i$.
Then cost is $K c_{kdf}$, not $c_{kdf}$.

**F8 (bit-width boundary).** Claim $B = 59.79$. Falsified by $W>1$: $B = 59.7947 - \log_2 W$,
so at $W=2$ the error is 1.00 bit.

**F9 (capacity claim).** $B_{cap} = \log_2\big((RAM/M)(T/c)\big)$. Falsified iff
$M \le RAM/(\Phi u) = 26.2$ MiB. Sensitivity $\partial B_{cap}/\partial\log_2 RAM = +1$,
$\partial B_{cap}/\partial\log_2 M = -1$.

**F10 (bandwidth claim).** $B_{bw} = \log_2(BW\cdot T/\text{bytes})$. Falsified iff
$\text{bytes}/W < BW/\Phi$ (1 B/unit at the stipulated values). For scrypt $r=8$,
$\text{bytes}/W = 128$, so the claim holds by 128×. Note the stipulation coupling: $BW/\Phi$ is
one byte per unit only because $BW=10^{14}$ B/s and $\Phi=10^{12}$ u/s; change either and the
threshold moves linearly.

**F11 (D1 amortisation) — new.** Claim: the BIP39 seed, not the tree, is the cost lever.
Falsified iff

$$\boxed{K < \frac{C_{setup}}{\Delta_c}}$$

With $C_{setup} = 739\,310$ ns and $\Delta_{loaded} = 16\,169.31$ ns, the ratio is 45.72:
at $K \ge 46$ distinct leaves the tree costs more than the seed, and the claim reverses. This
is a per-candidate, single-seed statement — it says nothing about $K$ *candidates*. (Grading
the same quotient on the bare marginal $\Delta_{marg} = 15\,430$ ns gives 47.91; that is a
different threshold — fan-out equals the *marginal* cost — and is not the anchor. See §1.3.)

### 4.1 Falsifiers for the D5 screens

Each screen in §5 has one inequality that flips its verdict.

| Screen | Claim | Falsified iff | Magnitude |
|---|---|---|---|
| (a) budget | $B_{max} < 59.7947$ | $W=1$ and no memory/bw constraint binds | $B_{max}$ returns to 59.7947 exactly |
| (b) template | tier span $<\varepsilon$ | $c_{kdf} < \Delta(1-\varepsilon)/\varepsilon$ | 4.708 ms at $\varepsilon=1\%$ |
| (c) fan-out | $K\bar\Delta$ negligible | $c_{kdf} < K\bar\Delta(1-\varepsilon)/\varepsilon$ | 2.932 ms at $K=10$, $\varepsilon=5\%$ |
| (d) memory | tier is capacity-bound | $M \le 26.2$ MiB | ALU binds; $B_{cap}$ vacuous |
| (e) convention | adversary is `H` | toolchain is unhoisted (`U`) | exactly $-1.000$ bit, every PBKDF2 row |

Screen (e) is the sharpest of the five because its falsifier is *quantised*: there is no
parameter regime in which `U` costs 0.3 bits or 2 bits. It costs 1.000 bit, always, on
HMAC-PBKDF2 and nothing anywhere else.

---

## §5 D5 — Screening ladder

### 5.1 Rank-0: the flags, and which of them are actually $T=1$

Rank 0 is decided before any cost work. The flag list is closed; each flag is a predicate over
*declared inputs*, never over target material.

| flag | predicate over declared inputs | algebra | T | exactness |
|---|---|---|---|---|
| path_mismatch | declared derivation path cannot produce the observed script type / account | the configuration is identified, not searched | 1 | **exact** — no artifact, no KDF |
| wrong_tool | the named tool is known not to implement the claimed KDF or derivation | the candidate set is empty or the single declared config | 1 | **exact** — no artifact, no KDF |
| xpub_plus_child | xpub at depth d AND one non-hardened child private key k_i (A2) | k_par = (k_i - I_L) mod n | 1 | **exact given A2** — conditional on the leaked child key |
| word_extra | one word beyond the declared length, every word known and in order | the mnemonic string is determined; the extra word is not entropy | 1 | **exact** given the ordered list; T = n+1 if its position is unknown |
| word_shuffled | the word multiset is known, the order is not | T = n! / prod(m_i!) then / 2^ck | 12!/16 = 29,937,600 | **not T=1** — rank 2, a reduction only |
| one_word_typo | exactly one word is wrong, position and replacement unknown | T = n * 2047 / 2^ck | 1,535 (12w) / 191 (24w) | **not T=1** — rank 2, a reduction only |

Two flags in that list are not collapses and must never short-circuit: `word_shuffled` and
`one_word_typo` reduce $T$ by 3–7 orders of magnitude and stop there. A screen returning RANK-0
on either is wrong by construction — the residual is a real search, merely a small one.

`xpub_plus_child` collapses a subtree, not one key: from $k_i$ the parent follows by
subtraction, and every non-hardened descendant of that parent follows by addition,
$k_j = k_{par} + I_L(j)$, up to the last hardened boundary. The cost is one HMAC plus one
scalar subtraction (430 ns) and is independent of $c_{kdf}$, $K$ and memory — the KDF is never
executed.

An xpub **alone** is not in the bucket. It removes the private derivation chain and lets the
evaluation stop at $d=3$, but the seed space stays at $2^{128}$: $T$ is unchanged. That is a
cost collapse (lever L1), not a rank-0 class.

A passphrase destroys every exact collapse unless it is itself known: each flag above yields
$T = 2^{b_{pass}} \times (\text{collapse } T)$, so RANK-0 survives only at $b_{pass} = 0$.
The D5b table shows `path_mismatch` at $b_{pass}=8$ returning $T = 256$, not 1.

With $T=1$ there is no distribution over classes, so $\bar\Delta$ is not an average and $K$ is
not a fan-out count — both collapse to their single realised value. Rank 0 is the only bucket
where the model produces a *point* answer rather than a bound; every rank $\ge 1$ answer is a
bound over a class distribution and must be labelled as such.

| rank | $T$ (candidate classes) | answer type | dominant mode |
|---|---|---|---|
| 0 | 1 | point value | M1 |
| 1 | $2 \le T \le 10^{3}$ | exact enumeration | M1, M2 |
| 2 | $10^{3} < T \le 2^{40}$ | bound, ALU-limited | M3 |
| 3 | $2^{40} < T \le 2^{59.7947}$ | bound, at or near ceiling | M4 |
| 4 | $T > 2^{59.7947}$ | veto: out of budget | M4 |

### 5.2 Two-stage anchor — stage 1 = checksum sieve, stage 2 = PBKDF2-2048

| convention | comp/iter | c | sha512_comp | of which setup | W (units) | B_max | delta vs U (bits) |
|---|---|---|---|---|---|---|---|
| U unhoisted (primary) | 4 | 2048 | 8,192 | 0 | 36,864 | 44.6248 | +0.0000 |
| H hoisted (delta column) | 2 | 2048 | 4,098 | 2 | 18,441 | 45.6241 | +0.9993 |

Anchor, both conventions: stage 2 is $4c = 8{,}192$ SHA-512 compressions per candidate at `U` (primary, every ladder cell graded here) and $2c = 4{,}096$ at `H` (hoisted; delta column only, exactly $+1.000$ bit). The H row carries 2 one-time setup compressions on top (108.5 ppm of $W$), which is why the exact Layer-1 count is 4 098 and the anchor is quoted as 4 096.

Stage 1 is the checksum sieve and it is *not* a compression: 12 words carry 4 checksum bits, 24 words carry 8, so stage 1 divides the raw candidate count by 16 or 256 respectively. Stage 2 runs only on survivors, which is why the ladder below applies $W$ to the post-checksum count and never to the raw one.

### 5.3 Levers — both require the artifact; neither is A1

| lever | artifact | what changes | T | Delta_marg | K* | class |
|---|---|---|---|---|---|---|
| A1 baseline (no artifact) | none | full seed->leaf pipeline | sieve | 15,430 ns | 45.72 | — |
| L1 xpub known | xpub at depth d | compare at d=3 against the xpub point; drops 2 child ecmult_gen per leaf | unchanged | 430 ns | 632.26 | cost only |
| L2 xpub + 1 child priv (A2) | xpub and one non-hardened k_i | k_par = k_i - I_L mod n; ladder bypassed entirely | 1 | 0 ns | n/a | RANK-0 |

L1 removes $2 \times 15{,}000$ ns of child `ecmult_gen` per leaf and leaves the candidate count $T$ **unchanged** — the space is the same, each evaluation is cheaper, so the marginal $\Delta$ falls from 15,430 ns to 430 ns and $K^*$ rises to 632. L2 does not price anything: it flags $T=1$ before the ladder is consulted. Both are artifact-conditional (class A2); neither is available under A1, the no-artifact baseline this document prices.

Both require the artifact; neither is A1, the no-artifact baseline this document prices.
Every number in §5.5 is an A1 number.

### 5.4 `Screen()`, and the verdict order

The screen is a pure function, called before any arithmetic:

```
Screen(mode in {M1..M4}, n_words, k_unknown, passphrase_bits,
       c_kdf, K, d_hard, d_nonhard, mem_bytes,
       has_xpub, has_child_priv, rank0_flags[], v_sats, swept,
       fleet in {ECO, SPOT}) -> {RANK-0 | FEASIBLE | WALL | INFEASIBLE}
```

`rank0_flags` ranges over the six flags of §5.1. `v_sats`, `swept` and the `$/profile` table are
the only fiat-adjacent inputs and all stay parameters; no price is hard-coded, so `value_usd` is
`None` unless the caller supplies one.

Verdict order is fixed and not negotiable:

1. **RANK-0**, from the flags, before any cost work.
2. **(a) budget**, split three ways: `bits > 59.7947` ⇒ INFEASIBLE (space); `ev > 1e18` ⇒
   WALL (energy); `wall` past the budget's own clock ⇒ WALL (time — the same inequality as
   energy at fixed fleet).
3. **(e) convention**, **(d) memory**, **(b) template**, **(c) fan-out** — diagnostics attached
   as flags, never gates.

`k >= 5` with `passphrase_bits = 0` returns INFEASIBLE on space alone, which is why L2 — and
only L2 — can rescue it.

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

### 5.5 The feasibility ladder, both fleets, both fan-out modes

The ladder is graded at `U` throughout, with `H` as a delta column only. Three things are
declared per row and never inferred: the fleet, the `fanout_mode`, and `b_pass`. Energy is
priced from the corrected constant of §5.5.1, not from the 09 value.

#### 5.5.1 Energy constant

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

#### 5.5.2 Invariance test, per profile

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

#### 5.5.3 Fan-out decomposition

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

#### 5.5.4 The ladder, both modes side by side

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

#### 5.5.5 The passphrase field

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

## §6 What this model cannot answer without a target

Nothing in D1–D5 needs one. Three questions would, and are **out of scope by instruction**:
(i) the *prior* over `p*` — this model prices an evaluation, not a search distribution;
(ii) whether a specific template set is in use — target reconnaissance, not arithmetic;
(iii) the true $f_i$ for a deployed wallet. Answers require target material and are excluded.

---

## §7 Reproduce, and the freeze check

```
python3 scripts/d_cost_model.py               # every table in §0.2–§5
python3 scripts/d_cost_model.py --md          # (re)generate scripts/tables.md
python3 scripts/d_cost_model.py --params      # (re)generate scripts/params.json
python3 scripts/d_cost_model.py --determinism # T1-T3 positive, N1 negative control
python3 scripts/d_cost_model.py --check       # determinism + tables + params + pins
python3 scripts/d_cost_model.py --json        # sorted params to stdout
```

Stdlib only, offline, no randomness. Layer 1 is exact (`Fraction`); Layer 2 is the only place a
float appears. `--md` writes sorted keys, LF endings, no timestamps and exactly one trailing
newline, so the file is a pure function of the code.

`--check` is the freeze. It returns 0 on a clean tree and 1 on any drift, including a
one-byte edit; `tables.md` and `params.json` are generated only and must never be edited by
hand. Demonstrated both ways in §9. `assertions()` runs before rendering, so a broken invariant
exits non-zero *before* a single table is produced — the document cannot silently disagree with
the code.

Determinism is **order-invariance**, not repetition. `--determinism` runs four tests: T1
regenerate twice; T2 permute input key order (`PROFILES`, `FLEETS`, `FALSIFIERS`, `OPS`) under
two deterministic permutations; T3 permute row/source order (`D2_TIERS`, `LADDER_CELLS`,
`M4_NS`, `M4_KS`, `R5_KS`, `RANK0_ROWS`) the same way. T1–T3 must be byte-identical; N1, a
one-byte flip, is the negative control and must differ. `--check` fails if any of the four
regresses, so a dict iteration order or an unsorted sort key cannot reach a shipped table.

---

## §8 Reconciliation log

Old → new, with the reason. **Moved** = the number changed. **Relabelled** = the number was
right and only its description or attribution was wrong. Both are real fixes.

### R1 — `c_mulg` calibration

| item | old | new (`ZEN4_LIBSECP`) | new (`GENERIC_REF`) | kind |
|---|---|---|---|---|
| `V1 P2PK` | 45 000 ns | 15 000 ns | 234 000 ns | **moved** |
| `V4 TapTweak` | 59 560 ns | 62 560 ns | 938 560 ns | **moved** |
| span | 14 560 ns (32.4 %) | 47 560 ns (317.1 %) | 704 560 ns (301.1 %) | **moved** |
| $\varepsilon=1\%$ threshold | 1.441 ms / 4 004 iters | 4.708 ms / 13 079 | 69.751 ms / 193 754 | **moved** |
| `V3 BIP84 d=5` | 47 280 ns | 47 280 ns | 704 280 ns | **unchanged at ZEN4 only, by coincidence** |
| verdict | "strict but weak" | "strict and strong" | "strict and strong" | **reversed** |

The 45 000 ns figure was an inconsistent mix: the **variable-base** cost was used for a
**fixed-base** operation. `k·G` and `t·G` are both fixed-base, so a single `c_mulg` now prices
both. `ecmult_var` remains 45 000 ns and is no longer used in any ladder row.

### R2 — compression counts

| item | old | new | kind |
|---|---|---|---|
| units/iter at $c=10^5$ | ~8.91 | 9.000 (`H`) / 18.000 (`U`) | **relabelled + resolved** |
| D3 columns | single | `B_max H` and `B_max U` | added |

"~8.91" was $c_{512} = 178.2$ ns (630 cyc @ 3.535 GHz) instead of 180 ns — a clock-rounding
artefact, not a convention difference. `H` = 2 comp/iter (hoisted, model default), `U` = 4
comp/iter (unhoisted, census default for third-party tooling). The choice is now explicit and
applied uniformly to D1 and D3; `U` costs exactly 1.000 bit.

### R3 — F3 inversion

| item | old | new | kind |
|---|---|---|---|
| per-level rate (hardened) | 456 ns | 430 ns | **relabelled** |
| $V_4-V_3$ (tweak increment) | 12 280 ns | 15 280 ns | **moved** |
| $V_4-V_1$ (full span) | 14 560 ns | 47 560 ns | **moved** |
| inversion depth | $d \ge 29$ | $d \ge 111$ / 41 / 4 | **moved** |

456 ns was never a physical rate. $5 \times 456 = 2\,280 = 130 + 5\times430$: the fixed 130 ns
hash160 cost of `V2` had been averaged over the five derivation levels. The true hardened rate
is $c_{hmac512}+c_{scalar\_add} = 430$ ns, and that is a pure relabel — no physics changed, only
the attribution.

The two old totals were never in conflict; they measured different intervals. $12\,280 = 80 +
12\,000 + 200$ is taggedhash + `ecmult_gen` + `padd` at the old `c_mulg`, i.e. $V_4-V_3$; at
15 000 it becomes 15 280. $14\,560 = 12\,280 + 5\times456$ is $V_4-V_1$, the span including
the five mispriced levels; it is now 47 560, because `V1` fell by 30 000 and the two
non-hardened levels added 30 000.

The inversion depth is now **derived** from the hardened/non-hardened split (§4, F3) and comes
out as a family: $d\ge111$ fully hardened, $d\ge41$ at the BIP84 shape, $d\ge4$ fully
non-hardened.

### R4 — BIP39+BIP32 `d=5` row

| item | old | new | kind |
|---|---|---|---|
| $W$ | 18 495.2 u | 19 620.3 u | **moved 1.061×** |
| $B_{max}$ | 45.62 | 45.53 | **moved −0.085 bit** |

The row is **essentially correct**; the suspected ~2.4× gap is not reproducible from any single
consistent convention. The bracketing values:

| convention | profile | W (units) | B_max | vs 18 495.2 u | delta bits vs 45.62 |
|---|---|---|---|---|---|
| H (2 comp/iter) | ZEN4_LIBSECP | 19,620 | 45.535 | 1.061x | -0.085 |
| H (2 comp/iter) | GENERIC_REF | 36,045 | 44.657 | 1.949x | -0.963 |
| U (4 comp/iter) | ZEN4_LIBSECP | 38,043 | 44.579 | 2.057x | -1.041 |
| U (4 comp/iter) | GENERIC_REF | 54,468 | 44.062 | 2.945x | -1.558 |

2.4× sits between two of them, which is the signature of a mixture, not of an error: the old
row counted 2 compressions/iteration (`H`) but priced no `ecmult_gen` at all, while the 2.4×
suspicion assumed `U` *and* a reference-profile fixed-base mult. Row corrected to 45.53 by
adding the three fixed-base mults the old row omitted (two non-hardened parents, one leaf).
The move is 0.085 bit — this row was never the problem.

### R5 — K-branch (corrected in 09C)

| item | old | new | kind |
|---|---|---|---|
| $\delta$ per leaf (M3) | 430 ns | 15 430 ns | **moved 35.9×** |
| per-leaf at $K=1000$ | 0.74 µs | 16.17 µs | **moved 21.8×** |
| K=1 free-above | ~1.4 ms | 1.528 ms | **moved** |
| K=1 dominant-below | ~10 µs | 15.43 µs | **moved + now derived** |
| $K^*$ | 47.97 ($K \ge 48$) | **45.72 ($K \ge 46$)** | **moved — graded on $\Delta_{loaded}$** |

The 0.74 µs/leaf claim counted only derivation amortisation ($739/1000$) and omitted the
per-leaf scalar mult. Each distinct leaf needs its own `ecmult_gen`, so $\delta$ is 15 430 ns,
not 430 ns.

The 09C correction is about *which* $\Delta$ the $K^*$ quotient uses. $C_{setup}/\Delta_{marg}
= 739.31/15.43 = 47.91$ is the point at which fan-out equals the **marginal** per-leaf cost;
the anchor that matters — fan-out equals what the seed actually costs per leaf — is
$C_{setup}/\Delta_{loaded} = 739.31/16.169 = 45.72$. Only the second is quoted, and $K \ge 46$
is the crossover. The $\varepsilon$-gate is a third, separate inequality (§1.5) and is
*slack* above its threshold; $K\Delta/\varepsilon$ is retained only as a conservative upper
bound, overshooting by $1/(1-\varepsilon)$.

Machine-checked, not asserted in prose: A1–A3 (`c_mulg` is fixed-base `ecmult_gen` only, 15 000
ns, and no ladder row prices `ecmult_var`), A4–A8 (the 16.17 µs floor implies at least one
`ecmult_gen` per distinct leaf; removing it drops the floor to 1.17 µs). See the invariants
block in `tables.md`.

### R6 — mode tags

Every row of every table now carries M1–M4. Previously unlabelled, hence unscorable. This is a
**relabel** with no numeric effect.

### R7 — two-stage anchor, levers, ladder (rebuilt in 09C)

| item | old | new | kind |
|---|---|---|---|
| anchor convention | `H` implicit | **`U` = 8,192 comp/cand primary; `H` = 4,096 in the delta column** | **relabelled + regraded** |
| ladder verdict for $k=4$ | WALL (time only) | **WALL (energy: 755 MWh at `SINGLE_PRED`, 7.55 GWh at `FULL_FANOUT`)** | **re-grounded** |
| ladder coverage | $n=12$ only | **both $n$, both fleets** | **extended** |
| stage-1 / stage-2 split | implicit | **explicit: sieve bits then PBKDF2 on survivors** | **new** |
| L1 / L2 levers | absent | **priced (L1) and flagged (L2)** | **new** |

The two-stage footnote is the substance of R7. Stage 1 divides by 16 (12w) or 256 (24w) and
costs nothing; stage 2 is the anchor and runs only on survivors. Every ladder cell is graded at
`U`; `H` appears only as the delta column, $+0.955$ bit on `ev` and exactly $+1.000$ bit on the
anchor alone. The $k \ge 5$ INFEASIBLE band is a *stage-1* statement: 64.63 / 70.38 raw bits is
already past 59.7947, so no stage-2 discount can rescue it.

### R8 — D4/D5

F11 added (D1 fan-out falsifier; $K < C_{setup}/\Delta_{loaded} = 45.72$ after the 09C
correction). F1 and F3 re-derived. §4.1 added: one falsifier per D5 screen, co-located with the
screen it falsifies. §5 rebuilt in 09C around the closed six-flag set of §5.1, with the
exact-vs-conditional column — the previous version described the bucket without saying which
flags were actually $T=1$.

### Other corrections found in passing

| item | old | new | kind |
|---|---|---|---|
| Argon2id 1 GiB, $t=3$ | 4.70 s / 1.18e8 u / 27.70 bits | 4.03 s / 1.0066e8 u / 27.92 bits | **moved** |
| Argon2id 64 MiB, $t=3$ | 250 ms / 6.25e6 u / 35.93 bits | 251.66 ms / 6.2915e6 u / 35.92 bits | **moved** |
| scrypt $2^{14}$ | 21.0 ms | 20.97 ms | **moved** |
| scrypt $2^{15}$ | 42.0 ms | 41.94 ms | **moved** |
| `c_hmac512` | global 380 ns | per-profile 380 ns | **relabelled** |
| tightest tier collapse | 32.1 bits | 31.9 bits | **moved** |

The Argon2id rows were internally inconsistent: 31.8 u per 1 KiB block at 64 MiB, but 37.5 u at
1 GiB, in the same table. Normalised to a single constant `ARGON_BLOCK_U = 32`, so the two rows
are now the same physical model at different $m$.

---

### R9 — energy constant (09C-2, headline)

| item | 09/09C | 09C-2 | factor |
|---|---|---|---|
| `J_per_ev` | $3.0\times10^{-9}$ | **$1.3\times10^{-7}$**, band $[1.0,1.6]\times10^{-7}$ | 43.33x |
| W per core at 40 ns/unit | 0.075 W | **3.25 W** | 43.33x |
| ECO fleet power (1e11 ev/s) | 300 W | **13 kW**, band [10, 16] | 43.33x |
| SPOT fleet power (1e12 ev/s) | 3.0 kW | **130 kW**, band [100, 160] | 43.33x |
| $k=4$, $n=12$, `SINGLE_PRED` | 17.3 MWh / $862.71 | **755 MWh / $37.8k** | 43.33x |

The shipped value priced a 1e12 ev/s fleet at 3 kW — one card — so it was not a modelling
choice but a unit error, and it propagated into every dollar figure in 09. The corrected value
is anchored twice: from the core (2.5e7 units/s at 40 ns, so 1.3e-7 J/unit = 3.25 W/core) and
from the fleet (rate x J/ev = 13 kW / 130 kW, both inside the declared bands). `j_per_ev` is
declared **per profile**, so a heterogeneous fleet changes the power and never breaks the
identity `energy == wall x fleet_power`; that identity is tested per profile over all 20
cells and both modes (max relative error 2.1e-16, tolerance 5%).

### R10 — fan-out modes and the passphrase field (09C-2)

`fanout_mode` is declared **per row**, never averaged. `SINGLE_PRED` (one predicate, one
template, one depth, first hit) costs 38,428.00 units/candidate; `FULL_FANOUT` (10 declared
hypotheses per candidate) costs 384,280.00, exactly 10.0x. The shipped 38,042.75 row was
KDF-dominated and carried **no template term**, so the shipped number was a `SINGLE_PRED`
figure — 1.0% *below* the corrected single-predicate cost, not an inflated fan-out figure.

The expected reclassification did not survive arithmetic: $k=4$ does **not** return to days
under `SINGLE_PRED`. PBKDF2-2048 alone is 36,864 units/candidate, i.e. 2.006e19 ev = 20.1x the
$10^{18}$ budget = 725 MWh, with zero derivation and zero verification. `FEASIBLE-EXPENSIVE`
is arithmetically excluded for $k=4$ in both modes. The two columns disagree by a factor of 10
in ev, MWh and dollars and by nothing in class; that disagreement is reported, not smoothed.

`b_pass` is mandatory in every row. Every collapse is re-opened by exactly $2^{b_{pass}}$:
`path_mismatch` at $b_{pass}=8$ returns $T=256$, not 1, so no row with $b_{pass}>0$ can be
classed RANK-0 (A21, A22). The `word_shuffled` (29,937,600) and `one_word_typo` (1,535/191)
reductions remain rank 2 and are never re-promoted.

### R11 — determinism and the self-referential pin (09C-2)

The previous freeze proved repeatability (run twice, same output) and a byte flip. Neither
tests a dict iteration order or a sort key. 09C-2 replaces the test with order-invariance:
T2 permutes input key order, T3 permutes row/source order, two deterministic permutations each,
and both must be byte-identical; N1 (one-byte flip) remains the negative control and must
fail. All emissions are now canonically sorted (`sorted(OPS)`, `PROFILE_ORDER`, explicit
ordinals for the rank-0 set), so no unsorted source can reach a table.

`STATUS.md` is removed from its own hash set. The PINS block pins `scripts/d_cost_model.py`,
`COST_MODEL.md`, `scripts/tables.md` and `scripts/params.json`, plus a `STATUS-PIN` marker
equal to the sha256 of those four `(path, hash)` pairs. The 09C-2 CHANGELOG entry precedes the
re-pinned block. Full cycle verified: edit -> `--check` exit 1 -> bump -> re-pin -> exit 0.

## §9 Freeze

`STATUS.md := FROZEN`. 09 is closed after pass 09C-2. The freeze is mechanical, not editorial:

| mechanism | file | rule |
|---|---|---|
| generation | `scripts/d_cost_model.py --md --params` | `scripts/tables.md` and `scripts/params.json` are **generated only**; never hand-edited |
| verification | `scripts/d_cost_model.py --check` | exit 0 iff tables, params, determinism and pins all agree; exit 1 on any drift, including one byte |
| determinism | `--determinism` | T1 repeat, T2 key-order, T3 row-order byte-identical; N1 byte flip must fail |
| invariants | `assertions()` | 39 machine-checked assertions, run before any table is emitted |
| pinning | `STATUS.md` PINS block | sha256 of the four artifacts plus a `STATUS-PIN` marker; `STATUS.md` is **not** in its own hash set |
| provenance | this document | every table is the literal stdout of the script |

### Invariants — machine-checked by `assertions()`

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

Demonstrated in this pass (09C-2), full cycle: edit `COST_MODEL.md` -> `--check` exits 1
(`DRIFT: P1 pin COST_MODEL.md`); prepend the 09C-2 CHANGELOG entry; re-pin; `--check`
returns 0. Determinism is order-invariance, not repetition: `--determinism` permutes input
key order and row order (two permutations each) and demands byte equality, with the
one-byte flip retained as the negative control that must fail.
### CHANGELOG rule

`STATUS.md` carries a `CHANGELOG` section. **Bump before edit**, never after: prepend an entry
(`09D — <date> — <one-line reason>`) and only then touch any file under this directory. An edit
without a prior bump is out of policy; a bump without an edit is a no-op and must be reverted.
Any edit must leave `--check` at 0 and `assertions()` passing, otherwise it does not land.

Frozen scope: `COST_MODEL.md`, `scripts/d_cost_model.py`, `scripts/tables.md`, `STATUS.md`.
Explicitly not consolidated and not touched: `05`, `06`, `07`, `08`, `lean_statement/`,
`experiments/`.
