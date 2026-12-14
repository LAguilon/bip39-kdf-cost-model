# STATUS — lane_f (09C-2b, Lane F)

STATUS: **DELTA APPLIED** — 09C-2b Lane F + post-run delta, 2026-12-13. Applied: (1) T1+L2
rebadged `MUTUAL DERIVE` with the pre-signed-2-of-2 primary rule, three-branch fallback, S3
forbidden, S1 disclosure replaced; (2) SPOT repriced to $625/MWh from 400 W at $0.25/part-hr;
(3) `J_per_ev` tagged `[HEURISTIC-ESTIMATE, uncalibrated]` wherever energy appears; (4) F4
viability floor `v_sats >= 2.5 x cost / fee_rate` derived for both fleets; (5) `FULL_FANOUT`
retired at k >= 4. 23/23 invariants hold. Five fixtures, five verdicts, five decisions.

STATUS: **SUPERSEDES my own F.3.1 as first written.** The 'custody moment / recoverer
absconsion' framing is withdrawn: T1+L2 is `MUTUAL DERIVE` (identical inputs, asymmetry is
education not capability) and the rule is sequencing — pre-sign the 2-of-2 destination before
derivation, so the race is removed rather than priced. Choice (b) as originally argued is gone;
the witnessed session is demoted to an optional belt.

STATUS: **NOT A FREEZE.** No pins, no hashes, no changelog gate. 09C-2 remains the only frozen
artifact set here.

STATUS: **09C-2 UNTOUCHED at the time of the Lane F pass.** `scripts/d_cost_model.py`,
`COST_MODEL.md`, `scripts/tables.md`, `scripts/params.json` and the pins were unmodified by Lane
F; `--check` returned 0 after every Lane F write. The SPOT repricing lived in the Lane F quoting
layer only. The frozen §5.5.1 $19.23/MWh and the GPU-hr dollar column it fed were **reported as
a 32.5x artifact, not patched** by Lane F. **Resolved by 09C-3** (2026-12-13): the cross-layer
mismatch is cleared — §5.5.1 and `usd(ev,'SPOT')` now bill $625/MWh (x32.5) under a 09C-3
changelog bump and re-pin, and this layer's $625 rows are now the frozen value.

| deliverable | file | state |
|---|---|---|
| `Screen()` -> `Classify()`, five verdicts | `lane_f/classify.py` | done — RANK-0 pre-pass before arithmetic |
| Five synthetic fixtures, one decision each | `lane_f/LEDGER.md` §F.4 | done — COLLAPSE / QUOTE / ABORT x3 |
| F1 intake sheet (fixed fields, MISSING, b_pass band) | `lane_f/LEDGER.md` §F.5 | done — demand-driven completeness |
| F3 flag order, actual k not claimed k | `lane_f/LEDGER.md` §F.6 | done — FX-4 quoted at 3, aborts at 4 |
| F6 sweep fingerprint with N | `lane_f/LEDGER.md` §F.7 | done — N=4, pricing only |
| MUTUAL DERIVE settlement rule | `lane_f/LEDGER.md` §F.3.1 | done — S-R3a/b/c, never S3 |
| Quoting-layer pricing (SPOT, J/ev, F4 floor, fan-out) | `lane_f/LEDGER.md` §F.8.1-F.8.4 | done |
| Machine-readable decisions | `lane_f/ledger.json` | done |
| Report | `lane_f/REPORT.md` | done — 700 words |

## Reproduce

```
python3 lane_f/classify.py            # ledger to stdout, exit 0 iff all 23 invariants pass
python3 lane_f/classify.py --write    # rewrite lane_f/LEDGER.md + lane_f/ledger.json
python3 scripts/d_cost_model.py --check   # must still exit 0 (frozen 09C-2)
```

Output is a pure function of the code: no timestamps, no randomness, byte-identical across runs.

## Out of scope, deliberately

No signing, no broadcast, no custody operation, no legal opinion, no jurisdiction claim, no
market price claim. `fee_rate` (500 bps), `btc_usd` (100,000) and the $0.25/part-hr SPOT rate
are PROVISIONAL input parameters, not observed prices. No sixth verdict was invented.

## Open item handed back — CLEARED by 09C-3

`COST_MODEL.md` §5.5.1 stated $19.23/MWh and `usd(ev,'SPOT')` billed on that basis, 32.5x
inconsistent with a 400 W part. **Resolved by 09C-3** (entry in
`09_kdf_cost_model/STATUS.md` CHANGELOG): the frozen model now derives $625/MWh from
`130 kW / 0.400 kW = 325 parts x $0.25/part-hr = $81.25/h over 0.13 MWh/h`, and the 09C-3
re-pin supersedes the 09C-2 pins. No open item remains.

## Stage 2 — verification gate (2026-12-13)

STATUS: **STAGE 2 PASSED.** `lane_f/tests_shortcircuit.py` — 14/14 checks, exit 0.
RANK-0 short-circuit proved on the *executed* path (`candidate_count`,
`dm.w_per_candidate`, `math.log2` instrumented; `classify.py` has no
`kdf_evals()`): FX-1 `kdf_calls == 0`, `T_cand == 1.0`, `ev == 0.0`; positive
control FX-2 `kdf_calls == 6` (2+2+2, one per band end); armed sentinel silent
on FX-1 and trips on a forced `b_pass=8` path. Constructed violations: FX-1 at
`b_pass=8` demoted to **T=256, FEASIBLE** (RANK-0 iff `b_hi == 0` over 0..8); a
QUOTE with `path=None` is refused by `emission_guard()` inside `build()`, so it
cannot be emitted. **Mutation test now real:** `c5_mutation_early_return_disabled`
replaces the executed `_class_at` with a mutant that removes the RANK-0 early
return; FX-1 then reaches candidate enumeration (`kdf_calls == 6`, verdict
FEASIBLE) and `c5_rank0_zero_calls` raises `AssertionError`. The original is
restored in `finally` and FX-1 returns to RANK-0 with zero calls. The earlier
unbacked claim is therefore backed, not withdrawn. Added `delivery()`,
`emission_guard()`, `Unquotable` to `classify.py`; `Classify`/`settle` output
unchanged.

STATUS: **DISCLOSED, not hidden.** The RANK-0 path is not arithmetic-free: `Classify` enters
`dm.mwh(ev)` once after the verdict, with `ev = 0.0` -> 0 MWh. No candidate is enumerated
(`candidate_count == w_per_candidate == log2 == 0`). This is the energy axis applied to a
zero count, not KDF work; the sentinel arms on KDF arithmetic only and the entry is asserted
by `c5_cost_block_observed`.

STATUS: **RESOLVED — regenerated on the 09C-3 axis (Stage 3).** `ledger.json` and
`LEDGER.md` were rewritten by `python3 lane_f/classify.py --write`. FX-4 now
shows `$472,034.43` in both `cost_usd_spot` and `cost_usd_spot_frozen`; every
row has the two columns equal because `dm.usd(ev,'SPOT')` was re-pinned to
$625/MWh by 09C-3. §F.8.1 now presents one axis with a cross-check column and
states that the $19.23 axis and the x32.5 ratio no longer describe anything.
A20 asserts both columns agree. `--check` still exits 0; the frozen files and
pins were not touched.

STATUS: `scripts/__pycache__/d_cost_model.cpython-314.pyc` (17:22:41, pre-Stage-2) removed —
a Stage 1 import leaked bytecode into frozen `scripts/`; a clean test run drops none.

## Stage 3 — intake admission (2026-12-13)

STATUS: **STAGE 3 PASSED — one real artifact admitted, one real artifact deferred.**
`lane_f/admit.py` implements `Admit(f1_record) -> {ADMIT | REJECT(reason) |
DEFER_STAGE5}` with a fixed precedence: miscalibration -> publication basis ->
k_claimed -> verified tier/evidence -> raw-secret gate -> pricing parameters ->
sweep. Rejection reasons are closed: `no_publication_basis`,
`insufficient_evidence`, `swept`, `raw_secret_present`; the tracker can also
return `DEFER_STAGE5(criterion_miscalibrated)`.

STATUS: **Publication basis is a field, checked first.** `published_as_puzzle`
must be a citation object with `kind in {bounty_page, puzzle_tx, ctf,
post_mortem}`, a resolvable `ref` (https URL or 64-hex txid), `author_is_owner`
and `resolved` both exactly true. Absent, malformed, third-party or unresolved
citations return `REJECT(no_publication_basis)`; T3 evidence cannot manufacture
one (tested).

STATUS: **Falsifier counter implemented and exposed.** `AdmissionTracker` counts
admitted artifacts and F3 real-k rises; two consecutive rises set
`miscalibrated`, and `Admit()` then returns `DEFER_STAGE5(criterion_miscalibrated)`
until `reset()` after recalibration. Repeat reviews are not double-counted; a
non-rise resets the streak. `python3 lane_f/admit.py --status` prints the state.

| real F1 record | artifact | citation | tier | k | decision |
|---|---|---|---|---|---|
| F1-REAL-001 | Corey Phillips kitten passphrase puzzle, 0.01 BTC, 2019 | [owner's Medium article](https://corey-lyle-phillips.medium.com/part-1-3-turn-your-photos-into-bitcoin-private-keys-addresses-57669771cf7a) | T3 | 0 | **ADMIT** |
| F1-REAL-002 | Alistair Milne 1 BTC 12-word giveaway, 2020 | [owner's announcement](https://x.com/alistairmilne/status/1266037520715915267) | T2 | 4 | **DEFER_STAGE5** |

STATUS: **F1-REAL-001 is read-only address evidence.** Target
`bc1qcyrndzgy036f6ax370g8zyvlw86ulawgt0246r`, funding txid
`c3a8c1ee…c663d`, live UTXO 1,001,900 sats, 0 spent, checked 2026-12-13 via
blockstream.info. The 24-word mnemonic is public and only the BIP39 passphrase
is unknown, so `k_claimed=0`; the unknown is carried on `b_pass [30,128]`
(declared budget, not an entropy claim). Stage 2 grades the same record
**INFEASIBLE(space)** -> ABORT: admission is not permission.

STATUS: **No seed material was fetched, stored, reconstructed or hashed.** The
admitted record carries address/txid/UTXO only. The deferred record carries a
header only; its checksum and fingerprint are deliberately `null` because the
artifact cannot pass k<=3. `tests_admit.py` asserts the admitted record has no
`seed_words`/`mnemonic`/`raw_seed`/`passphrase` field and that no seed string
appears in the decision.

STATUS: **34/34 admission tests pass.** Coverage: accept T0/T1/T2/T3 and k=0/3;
all five rejection reasons; absent/unresolvable/third-party citations; T3 cannot
manufacture publication; publication rejection precedes defer; T4; unknown tier;
incomplete/false evidence; malformed k; raw-secret true and unstated; swept;
missing/malformed v_sats and swept; defer k=4/5/12; defer precedence; tracker rise/reset/repeat/
unknown; status JSON; no secret echo; determinism; rejected rows not admitted;
closed vocabulary; the two real records; admission-is-not-permission.

## Reproduce — Stage 3

```
python3 lane_f/admit.py                 # 10/10 demo cases, exit 0
python3 lane_f/tests_admit.py           # 34/34, exit 0
python3 lane_f/admit.py --file lane_f/F1_real.json   # 1 ADMIT, 1 DEFER
python3 lane_f/tests_shortcircuit.py    # 14/14, exit 0
python3 scripts/d_cost_model.py --check # exit 0, pins match
```

## F-1 — mnemonic/passphrase cost asymmetry, corrected (2026-12-13)

STATUS: **A REAL BUG, FIXED AT THE FORMULA.** `classify.candidate_count` was dividing
the *passphrase* space by the BIP39 checksum. That is wrong. The 4/8-bit SHA-256
checksum is a sieve over candidate *mnemonics* and applies only to missing words
(`k > 0`). A passphrase is the PBKDF2 salt —
`PBKDF2-HMAC-SHA512(mnemonic, "mnemonic" + passphrase, 2048)` — with no checksum on
it and no Stage-1 sieve, so every candidate string pays the full `W = 38,428` ev.
The rule is now stated beside the formula: **the checksum divides words, never the
salt.** `T_cand = max(1, (W^k * C(n,k)) / 2^csum_bits) * 2^b_pass` with
`csum_bits = 0` whenever `k == 0`.

STATUS: **THE STAGE 4 REPORT WAS 256x OPTIMISTIC; THE COORDINATOR'S ORIGINAL
"MINUTES" WAS RIGHT.** Stage 4 claimed `b_pass=30 -> 1.6 s at ECO` and presented it
as a correction of the Coordinator's "minutes" figure. Both the claim and the
correction were wrong. `2^30 x 38,428 = 4.1262e13` ev, which at 1e11 ev/s is
`412.6 s = 6.88 min` at ECO (`41.3 s` at SPOT). The ratio `2^30 / 2^22 = 256` is
exact. The wrong numbers are retained above and in LEDGER F.12 as quoted superseded
figures; nothing was overwritten.

Corrected landmarks (printed by `stage4.py`, asserted by `tests_stage4.py`):

| landmark | corrected value |
|---|---|
| `b_pass=30` | `T_cand = 2^30 = 1,073,741,824`; `ev = 4.1262e13`; `412.6 s = 6.88 min` ECO |
| `b_pass=128` | `T_cand = 3.4028e38`; `ev = 1.3076e43` |
| FEASIBLE | `b_pass <= 44.5648` (`ev <= 1e18`) |
| WALL | `44.5648 < b_pass <= 59.7947` |
| INFEASIBLE | `b_pass > 59.7947` (`bits > log2(1e18)`) |

STATUS: **The 2-point probe is replaced by interval decomposition.** `Classify` now
emits `intervals`: the intersection of `[b_lo, b_hi]` with `(-inf, b_wall]`,
`(b_wall, b_infeas]` and `(b_infeas, +inf)`, active pieces only, each with
open/closed ends. The decision is still graded conservatively at `b_hi`; the
decomposition is disclosure, not relaxation. On `[30,128]` it emits three pieces
(FEASIBLE / WALL / INFEASIBLE); on `[40,50]` two (FEASIBLE, WALL).

STATUS: **The misreporting risk is asymmetric, and the intake field is a two-sided
hazard.** `Classify` grades `b_hi`:

- **Understating `b_hi`** yields a falsely cheap quote — FEASIBLE on a band whose
  real cost is higher — which aborts at runtime when the work does not fit the
  budget. A **pricing hazard**: the fee is set below cost.
- **Overstating `b_hi`** yields a false `ABORT(space)` on work that was in fact
  feasible. A **revenue hazard**: quotable work is declined.

Neither direction is safe by default, so `b_pass_hi` must be evidence-backed rather
than declared.

STATUS: **Gates after the fix.** `classify.py` 23/23, `tests_admit.py` 34/34,
`tests_shortcircuit.py` 14/14, `tests_stage4.py` 20/20, and the new
`tests_passphrase_symmetry.py` 14/14 (exact integer equality
`T_cand(k=0,n=24,b=30) == 2**30`; mirror `k=3,n=12,b=0` still divides by `2^4`;
both interval bands). `scripts/d_cost_model.py --check` exits 0; no frozen 09C-3
artifact was touched and F.1-F.11 are unchanged.

## Stage 4 — first real loop, D-DIAG only (2026-12-13)

STATUS: **STAGE 4 PASSED — one real artifact carried the full pipeline once.**
`lane_f/stage4.py` runs `Admit -> F1 -> F3 -> Classify -> D-DIAG` on
`F1-REAL-001` and emits one row into `LEDGER.md` §F.12 and one entry into
`ledger.json`. F.1-F.11 remain byte-identical; the five fixtures and the 23
invariants are untouched.

STATUS: **The row is `INFEASIBLE(space)` at the graded end, and the band spans
three classes.** `b_pass [30,128]` is not one class:

| regime | b_pass | T_cand | candidate bits |
|---|---|---|---|
| FEASIBLE | 30 – 52.5648 | 4.19e6 – 2.60e13 | 22 – 44.5648 |
| WALL (energy) | 52.5648 – 67.7947 | 2.60e13 – 1.00e18 | 44.5648 – 59.7947 |
| INFEASIBLE (space) | 67.7947 – 128 | 1.00e18 – 2^120 | 59.7947 – 120 |

The classifier probes both ends and grades the worse one, so it emits
`INFEASIBLE` with `band:straddle`; the interior `WALL` plateau is not visible to
a two-point probe and is recorded explicitly in F.12.2. The crossover from
FEASIBLE to WALL is at 52.5648 passphrase bits / 2.60e13 candidates
(ev = 1e18); WALL to INFEASIBLE at 67.7947 passphrase bits / 1.00e18 candidates
(59.7947 candidate bits). At `b_pass=30` the row is FEASIBLE in 1.6 s at ECO /
161 ms at SPOT — 2^22 candidates, not 2^30, because 8 checksum bits divide the
passphrase count.

STATUS: **SUPERSEDED — this paragraph and the regime table above are wrong by
256x.** See §F-1. There is no checksum on a passphrase: at `b_pass=30` the row is
`T_cand = 2^30`, `ev = 4.1262e13`, `412.6 s = 6.88 min` at ECO, and the crossovers
are at 44.5648 / 59.7947, not 52.5648 / 67.7947. The wrong figures are left in place
so the error stays auditable.

STATUS: **Fleet does not bind the verdict.** `ev` and `MWh` are fleet-invariant
(`j_per_ev` is shared); ECO binds wall clock (10x slower), SPOT binds $/MWh
(12.5x dearer). SPOT's 10x rate buys 3.32 bits; the graded end is 60.21 bits
past the ceiling, so no fleet substitution closes it.

STATUS: **D-DIAG only, and asserted.** `fee_sats` is None, `delivery()` returns
`["D-DIAG"]` with no stamp, and no destination/recheck/chain-write field exists.
`v_sats` enters as a parameter; the UTXO (1,001,900 sats, checked 2026-12-13,
blockstream.info, read-only) is carried as a dated observation, not a balance
assertion. No passphrase enumerated, no candidate scalar constructed, no seed
material read/hashed/reconstructed. `FULL_FANOUT` at k>=4 is refused at the
Stage 4 boundary; the row is SINGLE_PRED/k=0 and never reaches it (Classify's
F.8.4 retire rule and A22 are unchanged).

STATUS: **20/20 Stage 4 contract checks pass.** `tests_stage4.py` covers
admission, the graded verdict, both band ends, the three regimes and both
crossovers, the T/evals and MWh identities in both fleets, D-DIAG purity, tier
and path, the UTXO observation, determinism, the fan-out refusal, and the
ledger/JSON emission.

## Reproduce — Stage 4

```
python3 lane_f/stage4.py                # F.12 to stdout, assertions on, exit 0
python3 lane_f/stage4.py --write        # rewrite LEDGER.md + ledger.json
python3 lane_f/tests_stage4.py          # 20/20, exit 0
python3 lane_f/tests_passphrase_symmetry.py  # 14/14, exit 0
python3 lane_f/classify.py              # 23/23 fixtures still pass, exit 0
python3 lane_f/tests_admit.py           # 34/34, exit 0
python3 lane_f/tests_shortcircuit.py    # 14/14, exit 0
python3 scripts/d_cost_model.py --check # exit 0, pins match
```

## Lane F-2 — `positions_known` integration (2026-12-13)

STATUS: **LANE F-2 APPLIED — exact integers, evidenced slots, one Admit() rule change.**
`Classify()` and the F1 intake sheet now carry `positions_known: bool = False` and
`m_slots: int | None = None` (default `n`, requires `k <= m_slots <= n`). Construction
is `pos_factor = 1 if positions_known else comb(m_slots or n, k)` computed **first**, as
an integer, then multiplied by `2048**k // 2**csum_bits`; nothing is divided out
post-hoc and no float appears in the count chain (`float()` is applied once, at the
boundary, for `log2`/`ev`). `T_cand_exact` is emitted as an `int` beside `T_cand`.

STATUS: **Exact equality asserted, not tolerance.** `T_cand(k=4,n=12,pos,b=0) == 2**40 ==
1,099,511,627,776`; `(k=4,n=24) == 2**36 == 68,719,476,736`; `(k=5,n=12) == 2**51 ==
2,251,799,813,685,248`. These are powers of two, so any float drift is immediately
visible. The exactness comes from A2(a)'s final-word bijection: the last unknown word
contributes `2**(11-CS)` deterministic completions — **128 at n=12 (CS=4), 8 at n=24
(CS=8)** — not a binomial estimate. Documented in the `exact_candidate_count` docstring
and in LEDGER Appendix R-1.1.

STATUS: **The evidence gate closes, and was seen to close.** `positions_known=True` is
accepted only with `has_slot_evidence=True` (numbered slot grid or indexed partial, tier
`<= T2`); `word_dropped` or a missing flag forces `positions_known=False` inside
`normalize_slots()` **before** any arithmetic. FX-6 is constructed in both states:
`pos_factor` 1 -> **10,626** (`comb(24,4)`), `T_cand` 68,719,476,736 ->
730,213,159,796,736, verdict **FEASIBLE -> WALL**, decision **QUOTE -> ABORT**. A gate
that has never been seen to close is not a gate.

STATUS: **The hazard is asymmetric.** Falsely setting `positions_known=True` on
unindexed words omits **494** placements at 12 words and **10,625** at 24 words: the
engagement is quoted FEASIBLE and burns **4.89 d / 0.31 d** before missing the target
set — confident wrong work, strictly worse than a refusal. `positions_known` is an
artifact property with an evidence requirement, **not** a client assertion; that is the
same hazard class as `b_pass` with a different mitigation, because slots are inspectable
and recollection is not.

STATUS: **`Admit()` admits `k_claimed == 4` iff `positions_known` AND
`has_slot_evidence`.** 4.89 d at 12w, 0.31 d at 24w, both inside the 1e18 ev budget.
`k_claimed == 4` without both flags still returns `DEFER_STAGE5(k_claimed>=4)`, as does
every `k_claimed >= 5`; the reason string is unchanged, so F1-REAL-002 and existing
callers are unaffected. The decision record now carries `positions_known` (post-gate).

STATUS: **Three reference cells flip** (Appendix R-1.2): k=4/12w WALL -> **FEASIBLE**
(4.89 d); k=4/24w WALL -> **FEASIBLE** (0.31 d, with the restored **16x** checksum
advantage, CS=8 vs CS=4); k=5/12w INFEASIBLE(space) -> **WALL(energy)** (2**51 is 51.00
bits, inside the ceiling, but 8.65e19 ev is 86.5x budget — still an ABORT).

STATUS: **F.1-F.12 byte-identical.** The new material is an appended **Appendix R-1**
(R-1.1 bijection, R-1.2 cells, R-1.3 FX-6 pair, R-1.4 hazard, R-1.5 Admit rule, R-1.6
schema delta). Verified by prefix comparison against the pre-change file: the old
27,211 bytes are an exact prefix of the new file; nothing inside F.1-F.12 moved. F.5 is
byte-frozen, so the two new intake fields are documented in R-1.6 rather than inserted
into F.5.

STATUS: **Every gate green.** `classify.py` 23/23 (unchanged), `tests_admit.py` 34/34,
`tests_shortcircuit.py` 14/14, `tests_stage4.py` 20/20,
`tests_passphrase_symmetry.py` 14/14, new `tests_positions_known.py` 23/23;
`scripts/d_cost_model.py --check` exits 0 with pins matching. No frozen 09C-3 artifact
was touched.

## Reproduce — Lane F-2

```
python3 lane_f/tests_positions_known.py # 23/23, exit 0
python3 lane_f/stage4.py --write        # canonical LEDGER.md writer (F.1-F.12 + Appendix R-1)
python3 lane_f/classify.py              # 23/23, exit 0
python3 scripts/d_cost_model.py --check # exit 0, pins match
```

## L-1 — ledger re-emission after the G3 landmark move (2026-12-13)

STATUS: **R-1.7 + R-1.8 APPENDED; GUARD ACTIVE.** `lane_f/LEDGER.md` grew 38,908 ->
52,309 bytes; the first 38,908 bytes are byte-identical (`cmp -n 38908`).
F.1-F.12, Appendix R-1 (R-1.1-R-1.6) and Appendix F-3 are untouched. Frozen 09C-3
untouched: `python3 scripts/d_cost_model.py --check` exits 0 and all four pins match.

Landmark: `b_wall = 45.506633` (H_EXACT, key <= 128 B), superseding
44.564835. Derived from `log2(EVM_BUDGET / (A * W_H))`, `A = 1`,
`W_H = 20,005 u/cand`; compression ratio 0.5002x, total
ev/candidate ratio 0.5206x (the 1,564 u non-KDF residue does
not halve). `b = 45` is the only FEASIBLE integer above 44: `ev = 7.0386e+17`,
81.47 d at ECO, `min v_sats = 63,543,220`.

19 flips, all with numeric causes (R-1.7.5): 16 G3
boundary cells, 1 G1c topology cell (`pos_factor 10,626 -> 21`), 2 G4 gate rows
(`ev(FULL_FANOUT) 2.1996e+17` and `1.3747e+16`, both <= 1e18). The three that F-3.4 did
not attribute individually are rows 17-19 of that table.

Drift guard: `python3 lane_f/l1_landmarks.py --check` recomputes every printed number in
R-1.7 from `Classify()` / `exact_candidate_count()` / `pos_factor()` and exits non-zero on
drift; `--tag` prints the `[VERIFIED]` / `[STALE]` pre-flight tag from that exit code.
Seen in the failing direction: `45.506633 -> 45.506600` exits 1 naming `b_wall`; a one-sat
edit in `min v_sats` exits 1 naming the cell; restore exits 0. `tests_l1.py` 34/34.

Terminal state: `AWAITING_ARTIFACT (4, 0, 19)`.

```
python3 lane_f/l1_landmarks.py --check --tag   # [VERIFIED], exit 0
python3 lane_f/tests_l1.py                     # 34/34
python3 lane_f/tests_f3.py                     # 37/37
python3 lane_f/f3_grade.py                     # PASS, 11/11 mutants rejected
python3 scripts/d_cost_model.py --check        # exit 0, pins match
```

## Stage 5 — F-4 long-term hardening (2026-12-13)

STATUS: **F-4 PASSED — harness live, P1 closed on the pointwise invariant, A8 closed on
the adder census, Q1 resolved as a two-model result.** No commercial, fee or escrow term
moved. 09C-3 frozen set untouched: `--check` exit 0 before and after every write, pins
match.

| item | verdict | verified number | exit |
|---|---|---|---|
| H1 `scripts/verify_tree.py` | PASS | v2 digest, 11/11 falsifiers, planted `.pyc` -> 3 | 0 |
| P1 `regime_intervals` | PASS | 129/129 point bands, 8,385 bands partitioned | 0 |
| P2 R-1 A8 | CLOSED (proof) | 192 + 560 = 752 core, 760 per compression | 0 |
| Q1 | RESOLVED | divisible 0.941, indivisible 0.90 | 0 |

Details: `lane_f/INTEGRITY.md` (harness, baselines, delta), `lane_f/LEDGER.md` §F.13 and
§R-1.9 (P1 and A8), `night_run/q1_resolved/RESULTS.md` (Q1).

`classify.py` stdout remains a byte-prefix of `LEDGER.md` (20,421 bytes), so the P1 patch
moved no rendered cell; all seven pre-existing test suites, `l1_landmarks.py --check` and
`scripts/d_cost_model.py --check` exit 0.

Terminal state: `AWAITING_ARTIFACT (4, 0, 19)`.
