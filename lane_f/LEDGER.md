# LANE F — evidence tier, settlement path, one decision per artifact

STATUS: **LEDGER** — Lane F of pass 09C-2b, 2026-12-13. Read-only over 09C-2 (frozen). No pins, no freeze: this file is a ledger of decisions, not a new freeze. Every figure below is script output from `lane_f/classify.py`, which imports the frozen arithmetic and writes nothing outside `lane_f/`.

## F.1 The five verdicts, and what each one is not

`Classify()` returns a set element, never a permission. `RANK-0` is a pre-pass that returns before any arithmetic. `verdict != permission`: a FEASIBLE row is a quote-shaped object, an ABORT row abandons the *engagement*, and neither cancels or authorises a transaction.

| verdict | meaning | decision form | delivery |
|---|---|---|---|
| RANK-0 | T=1 by algebra; no compute | COLLAPSE | D-DIAG |
| FEASIBLE | inside (a); margin clears 2.5x | QUOTE(b,T,fee) | D-SETTLE |
| FEASIBLE-EXPENSIVE | inside (a); margin below 2.5x | ABORT(commercial) | D-SETTLE |
| WALL | (a) energy/time over the 1e18 ev budget | ABORT(energy) | D-DIAG |
| INFEASIBLE | (a) space over 59.7947 bits | ABORT(space) | D-DIAG |

### F.1.1 Delivery classes


| class | carries | never carries |
|---|---|---|
| D-DIAG | T (1e18 ev budget) and T_cand, wall at ECO 13 kW and SPOT 130 kW, MWh, Classify verdict, abort condition, tier, settlement path | fee, recheck, chain write |
| D-SETTLE | D-DIAG plus fee_sats, fee_rate, margin_ratio, sweep screen with N, recheck, destination | a permission; a custody operation |

## F.2 Evidence ladder

T0 is highest. A weaker tier never blocks compute; it changes quote class and settlement path. The tier is recorded, never asserted as permission. A lower tier than claimed is a **re-quote**, not a rejection (S-R5).

| tier | evidence | proves | does not prove |
|---|---|---|---|
| T0 | client signs a fixed challenge with any reachable key | control of that key, now | the target address; provenance (a stolen backup passes) |
| T1 | descriptor or xpub re-derives the target address set | the address set belongs to this xpub | that the client holds any key |
| T2 | artifact fingerprint only | the artifact is the one priced | any key control |
| T3 | public only (address + historical txid) | the address exists | anything private |
| T4 | bare claim | nothing | everything |

## F.3 Settlement paths

Shape only. We operate no custody, take no signature, broadcast nothing. S1/S3 require T0 or T1; T2-T4 default to S2 or S4. A quote with no settlement path is invalid.

| path | shape | eligible tiers | risk it prices |
|---|---|---|---|
| S1 DIRECT | recoverer sweeps, forwards after fee | T0, T1 | first-mover race; both parties derive; escrow removes the race |
| S2 ESCROW-2OF2 | 2-of-2; state the shape only | T0-T2 | either side walking; we hold no custody |
| S3 FORWARD-FIRST | fee deposited before key reveal | T0, T1 | non-payment; only for low v_sats (< 1e6 sats, provisional) |
| S4 ENGAGEMENT | identity verification + contract | T3, T4 | lost-key cases; fee is a commercial term, not margin_ratio |

### F.3.1 T1+L2 — MUTUAL DERIVE (S-R3)

T1+L2 is badged **MUTUAL DERIVE**, not a custody moment. Client and recoverer derive from identical inputs, so the asymmetry is education, not capability: neither party has a step the other cannot take. The rule is therefore about *sequencing*, not about who is trusted with a key.

**Primary rule (S-R3a):** a PRE-SIGNED 2-of-2 destination — one client key, one recoverer key — is established *before* derivation. The sweep lands in 2-of-2 and the split is co-signed, so unilateral sweep is impossible and the race is **removed**, not promised away. Two fallbacks: an unsophisticated client, or one who declines the 2-of-2, defaults to S2 (S-R3b); a sophisticated client who declines both and runs the arithmetic itself gets S1 + `MUTUAL DERIVE` + first-mover disclosure (S-R3c). **Never S3 at T1+L2:** derivation precedes any deposit, so forward-first is structurally impossible there — there is nothing to deposit against until the key already exists. A witnessed session is an optional belt, never the rule; it does not satisfy S-R3 on its own.

| branch | condition | path | what removes the race |
|---|---|---|---|
| S-R3a PRE-SIGNED-2OF2 | primary | S2 | pre-signing: the destination exists before the key does |
| S-R3b DEFAULT-S2 | unsophisticated client, or 2-of-2 declined | S2 | escrow default |
| S-R3c S1-FIRST-MOVER | sophisticated client declines both and runs the arithmetic itself | S1 | nothing — disclosed, not removed; the honest residual case |
| — | any T1+L2 branch | never S3 | derivation precedes deposit, so forward-first cannot exist |

## F.4 The five fixtures — one decision each

All five are synthetic: no real address, xpub, pubkey, seed word or txid appears. `T_budget` is the time budget expressed in evaluations (1e18 ev); `T_cand` is the candidate count. Wall is given in **both** fleet profiles on every row.

**MWh column:** `J_per_ev` is [HEURISTIC-ESTIMATE, uncalibrated]. `energy == wall x fleet_power` is a **construction identity**, not a hardware calibration — it follows algebraically from `power = rate x j_per_ev` and proves internal consistency only, nothing about real joules. Every MWh below carries that caveat.

| fx | verdict | T_cand | bits | ev | wall@ECO 13 kW | wall@SPOT 130 kW | MWh (H) | tier | path | decision |
|---|---|---|---|---|---|---|---|---|---|---|
| FX-1 | RANK-0 | 1 | 0.00 | 0 | 0 | 0 | 0 | T1 | S2 | **COLLAPSE** |
| FX-2 | FEASIBLE | 1.181e+11 | 36.78 | 4.539e+15 | 12.6 h | 1.3 h | 0.1639 H | T1 | S1 | **QUOTE** |
| FX-3 | FEASIBLE-EXPENSIVE | 1.181e+11 | 36.78 | 4.539e+16 | 5.3 d | 12.6 h | 1.639 H | T2 | S2 | **ABORT** |
| FX-4 | WALL | 5.443e+14 | 48.95 | 2.091e+19 | 6.63 yr | 242.1 d | 755.3 H | T2 | S2 | **ABORT** |
| FX-5 | INFEASIBLE | 1.783e+18 | 60.63 | 6.853e+22 | 21715.30 yr | 2171.53 yr | 2.475e+06 H | T3 | S4 | **ABORT** |

### F.4.1 Per-fixture records


**FX-1 — RANK-0 → COLLAPSE** (synthetic: xpub at account depth + one non-hardened child priv)

- `T_budget` 1e18 ev; `T_cand` 1; bits 0.0000; ev 0.0000e+00; W 0.00 u/candidate (SINGLE_PRED)
- wall 0 at ECO (13 kW) / 0 at SPOT (130 kW); 0 MWh [HEURISTIC-ESTIMATE, uncalibrated] (construction identity, not a calibration); cost $0 ECO / $0 SPOT at $625/MWh
- tier T1 (claimed T1); path S2 ESCROW-2OF2 — S-R3a MUTUAL DERIVE: pre-signed 2-of-2 destination (client key + recoverer key) before derivation; unilateral sweep impossible, race removed; badge **MUTUAL DERIVE** (PRE-SIGNED-2OF2)
- binding: algebra; flags: rank0
- decision: **COLLAPSE** — T=1 by algebra (R0.1)
- falsifier: a non-zero passphrase: at b_pass=8 the same row is T=256, FEASIBLE

**FX-2 — FEASIBLE → QUOTE** (synthetic: 3 of 12 words unknown, 1.0 BTC, descriptor known)

- `T_budget` 1e18 ev; `T_cand` 1.181e+11; bits 36.7814; ev 4.5388e+15; W 38428.00 u/candidate (SINGLE_PRED)
- wall 12.6 h at ECO (13 kW) / 1.3 h at SPOT (130 kW); 0.1639 MWh [HEURISTIC-ESTIMATE, uncalibrated] (construction identity, not a calibration); cost $8.20 ECO / $102.44 SPOT at $625/MWh
- tier T1 (claimed T1); path S1 DIRECT — S-R1: T0/T1 -> recoverer sweeps, forwards after fee; first-mover race; both parties derive; escrow removes the race
- binding: alu; flags: b:template-dominant
- decision: **QUOTE** — T=1.181e+11, margin 610x
- falsifier: T1 fails to re-derive the address set (-> T2, S2, re-quote); or btc_usd < $410; or all N=4 swept
- fee: 5,000,000 sats at 500 bps PROVISIONAL; margin 610x on the declared ECO fleet (ECO 610x, SPOT 48.8x)
- re-quote floor: margin 2.5x holds iff btc_usd >= $410 (at 500 bps, ECO fleet)

**FX-3 — FEASIBLE-EXPENSIVE → ABORT** (synthetic: 3 of 12 words unknown, 0.02 BTC, claimed T0 challenged)

- `T_budget` 1e18 ev; `T_cand` 1.181e+11; bits 36.7814; ev 4.5388e+16; W 384280.00 u/candidate (FULL_FANOUT)
- wall 5.3 d at ECO (13 kW) / 12.6 h at SPOT (130 kW); 1.639 MWh [HEURISTIC-ESTIMATE, uncalibrated] (construction identity, not a calibration); cost $81.95 ECO / $1.0k SPOT at $625/MWh
- tier T2 (claimed T0, re-quote S-R5); path S2 ESCROW-2OF2 — S-R4: T2 -> escrow; fingerprint alone prices no risk
- binding: margin; flags: b:template-dominant
- decision: **ABORT** — margin_ratio 1.22 < 2.5 at 500 bps; compute is not the constraint
- falsifier: fee_rate >= 1024 bps (commercial term) AND b_pass=0 proven
- fee: 100,000 sats at 500 bps PROVISIONAL; margin 1.22x on the declared ECO fleet (ECO 1.22x, SPOT 0.0976x)
- re-quote floor: margin 2.5x holds iff fee_rate >= 1024 bps (v_sats and btc_usd fixed)

**FX-4 — WALL → ABORT** (synthetic: intake claims 3 unknown words, artifact carries 4)

- `T_budget` 1e18 ev; `T_cand` 5.443e+14; bits 48.9513; ev 2.0915e+19; W 38428.00 u/candidate (SINGLE_PRED)
- wall 6.63 yr at ECO (13 kW) / 242.1 d at SPOT (130 kW); 755.3 MWh [HEURISTIC-ESTIMATE, uncalibrated] (construction identity, not a calibration); cost $37.8k ECO / $472.0k SPOT at $625/MWh
- tier T2 (claimed T2); path S2 ESCROW-2OF2 — S-R4: T2 -> escrow; fingerprint alone prices no risk
- binding: energy; flags: none
- decision: **ABORT** — (a) energy: 2.091e+19 ev > 1e18 budget; 755 MWh
- falsifier: k_actual=3 (the claimed k): FEASIBLE, 12.6 h at ECO. On the actual k=4 row, lever L1 (xpub) removes 750 of 38,428 units/candidate = 2.0%, leaving 2.051e+19 ev = 20.5x the budget: the KDF floor cannot be levered away

**FX-5 — INFEASIBLE → ABORT** (synthetic: 5 of 12 words unknown, public address + historical txid)

- `T_budget` 1e18 ev; `T_cand` 1.783e+18; bits 60.6294; ev 6.8533e+22; W 38428.00 u/candidate (SINGLE_PRED)
- wall 21715.30 yr at ECO (13 kW) / 2171.53 yr at SPOT (130 kW); 2.475e+06 MWh [HEURISTIC-ESTIMATE, uncalibrated] (construction identity, not a calibration); cost $123.7M ECO / $1546.8M SPOT at $625/MWh
- tier T3 (claimed T3); path S4 ENGAGEMENT — S-R4b: T3/T4 -> engagement (no key-side path to escrow)
- binding: space; flags: none
- decision: **ABORT** — (a) space: 60.6294 bits > 59.7947
- falsifier: k_actual=4: WALL, not INFEASIBLE.  Nothing else moves the sieve

## F.5 F1 — intake sheet

Fixed fields, one sentinel (`MISSING`), demand-driven completeness: a field is required **iff the binding path reads it**. `MISSING` is never guessed and never defaulted. `b_pass` is a BAND `[b_lo, b_hi]`, not a point: both ends are classified and the worse end binds, so a straddling band yields the worse class plus a `band:straddle` flag.

| field | type | required when | note |
|---|---|---|---|
| engagement_id, artifact_label | str | always | synthetic label only |
| mode | M1-M4 | verdict > RANK-0 | M4 = combinatorial sieve |
| n_words | 12 \| 24 | always | checksum bits 4 / 8 |
| k_claimed | int | never | reported, never priced |
| k_actual | int | verdict > RANK-0 | counted on the artifact (F3) |
| fanout_mode | SINGLE_PRED \| FULL_FANOUT | verdict > RANK-0 | declared per row |
| b_pass_lo, b_pass_hi | int band | always | 2^b re-opening; RANK-0 only at [0,0] |
| rank0_flags[] | flag set | always | resolved in canonical order (F3) |
| has_xpub, has_child_priv | bool | always | L1 / L2 levers |
| tier_claimed, tier_verified | T0-T4 | always | differ => re-quote |
| v_sats | int | verdict == FEASIBLE | fee basis |
| swept_n, swept_hit | int | verdict == FEASIBLE | pricing only (F6) |
| fleet | ECO \| SPOT | always | both walls are always reported |
| md_branch | PRE-SIGNED-2OF2 \| DEFAULT-S2 \| S1-FIRST-MOVER | T1+L2 only | MUTUAL DERIVE sequencing (S-R3) |
| c_kdf_ns, mem_bytes | int \| MISSING | diagnostics only | never gates |

## F.6 F3 — flag order

Fixed order, stop at the first hit: `path_mismatch`, `wrong_tool`, `xpub_plus_child`, `word_extra`, `word_shuffled`, `one_word_typo`. The first four can reach T=1; the last two are rank-2 reductions (3-7 orders) and must never short-circuit. Input order is irrelevant — FX-1 supplies its flags unordered and the resolver still stops at `xpub_plus_child`, never reaching the two rank-2 flags.

| flag | T=1? | resolver action |
|---|---|---|
| path_mismatch | yes | stop |
| wrong_tool | yes | stop |
| xpub_plus_child | T=1 given A2 | stop |
| word_extra | T=1 given ordered words | stop |
| word_shuffled | no | continue |
| one_word_typo | no | continue |

| fx | k_claimed | k_actual | bits@claimed | bits@actual | verdict@claimed | verdict@actual |
|---|---|---|---|---|---|---|
| FX-4 | 3 | 4 | 36.78 | 48.95 | FEASIBLE | WALL |

The artifact's k is counted, not accepted. FX-4 was quoted at the claimed k=3 and aborts at the actual k=4; FX-5 aborts at k=5 and would be WALL, not INFEASIBLE, at k=4. The direction of the error does not matter — only the counted k is priced.

## F.7 F6 — sweep fingerprint

N is stated explicitly and is a required field: `swept_n` addresses in the fingerprint, `swept_hit` spent. Swept iff `swept_hit == swept_n`. The screen is a **pricing** input (swept = no fee), never permission: it moves no compute class (`axis_class`), no tier and no path (A9). It moves only the quote class, because zero realisable value means no price clears the 2.5x floor.

| fx | swept_n | swept_hit | swept | fee_sats | axis_class | verdict | decision |
|---|---|---|---|---|---|---|---|
| FX-2 (as filed) | 4 | 1 | no | 5,000,000 | FEASIBLE | FEASIBLE | QUOTE |
| FX-2 (4/4 counterfactual) | 4 | 4 | yes | 0 | FEASIBLE | FEASIBLE-EXPENSIVE | ABORT |

## F.8 Fee and abort arithmetic — FX-2, the QUOTE row

| step | expression | value |
|---|---|---|
| 1 fee_sats | fee_rate x v_sats = 0.05 x 100,000,000 | 5,000,000 |
| 2 fee_usd | fee_sats/1e8 x btc_usd = 0.05 x 100,000 | $5.0k |
| 3 cost ECO | ev x 1.3e-7 J/ev / 3.6e9 x 1e3 x $0.05/kWh | $8.20 |
| 4 margin_ratio | $5.0k / $8.20 | 610.1x |
| 5 gate | margin >= 2.5 | PASS |
| 6 btc floor | 2.5 x cost / (fee_sats/1e8) | $410 |

### F.8.1 SPOT energy axis — one rate, both layers

A rented part draws 400 W and costs $0.25/part-hour. So 0.400 kW x 1 h = **0.4 kWh per part-hour**, and $0.25 / 0.4 kWh = $0.625/kWh = **$625/MWh**. The 09C-3 changelog bump and re-pin moved the frozen model onto this same rate, so both columns below are the same axis by construction: `cost_usd_spot` is `energy_mwh x $625/MWh` and `cost_usd_spot_frozen` is `dm.usd(ev,'SPOT')`, whose rate is now $625/MWh. The superseded $19.23/MWh axis is no longer computed and the old x32.5 ratio no longer describes any column in this ledger.

| quantity | 09C-3 axis | cross-check: dm.usd(ev,'SPOT') |
|---|---|---|
| SPOT cost, k=4/12w SINGLE_PRED | $472.0k | $472.0k |
| implied $/MWh | $625 | $625 |
| ratio between columns | x1.00 | x1.00 |
| energy per part-hour implied | 0.4 kWh | 0.4 kWh |
| ev/s implied at 1.3e-7 J/ev | 3.08e9 | 3.08e9 |

The frozen GPU-hr axis once billed one part-hour per 1e11 units, which at the frozen 1.3e-7 J/ev implies **13 kW**, not 400 W. That artifact was reported by Lane F, then cleared by 09C-3: the frozen §5.5.1 and `usd(ev,'SPOT')` now bill $625/MWh. Consequence for quoting is unchanged: SPOT is 12.5x dearer per MWh than ECO ($625 vs $50), so 10x the throughput is not 10x the economy — throughput is not cost.

### F.8.2 `J_per_ev` tag and the construction identity

`J_per_ev = 1.3e-7` is tagged **[HEURISTIC-ESTIMATE, uncalibrated]**. The identity `energy == wall x fleet_power` holds because `power := rate x j_per_ev` and `energy := ev x j_per_ev` — it is algebra, not measurement. It proves the two profiles are internally consistent with one constant; it proves nothing about real joules, real wall draw or real cost. Every MWh in this ledger carries the tag for that reason.

### F.8.3 F4 viability floor — break-even notional

`fee_sats = fee_rate x v_sats` is success-only, so the margin gate is a condition on the **notional**, not on the work: `margin >= 2.5  <=>  v_sats >= 2.5 x fleet_cost / fee_rate`. At 500 bps (0.05) this is 50x the fleet cost.

| k | mode | MWh (H) | cost ECO | cost SPOT @625 | v_floor ECO | v_floor SPOT |
|---|---|---|---|---|---|---|
| 3 | SINGLE_PRED | 0.1639 | $8.20 | $102.44 | $409.75 | $5.1k |
| 3 | FULL_FANOUT | 1.639 | $81.95 | $1.0k | $4.1k | $51.2k |
| 4 | SINGLE_PRED | 755.3 | $37.8k | $472.0k | $1.9M | $23.6M |
| 4 | FULL_FANOUT | retired | — | — | — | — |

At k=4/12w SINGLE_PRED the floors are **~$1.89M on ECO** (2.5 x $37.8k / 0.05) and **~$23.60M on SPOT** (2.5 x $472k / 0.05). The k=4 engagement is therefore not merely slow, it is unsellable below a nine-figure-sat notional on either fleet — and on SPOT it needs 12.5x more. This is the F4 falsifier expressed as a price: the row aborts on energy *before* the floor is consulted, so the floor is a viability statement about the engagement, not a rescue.

### F.8.4 `FULL_FANOUT` retired at k >= 4

**Rule:** `FULL_FANOUT` is forbidden at k >= 4. Reason: at k=4 the SINGLE_PRED cell is already 20.1x over the 1e18 ev budget, and the mode multiplies ev by exactly 10 — it cannot turn a WALL into anything else, so it buys nothing and prices a ten-times-exceeded budget. The row is graded at SINGLE_PRED and the request is recorded as `fanout:retired(k>=4)`, not honoured silently.

| k | requested | graded | ev | verdict | flags |
|---|---|---|---|---|---|
| 4 | FULL_FANOUT | SINGLE_PRED | 2.0915e+19 | WALL | fanout:retired(k>=4) |
| 4 | SINGLE_PRED | SINGLE_PRED | 2.0915e+19 | WALL | none |
| 3 | FULL_FANOUT | FULL_FANOUT | 4.5388e+16 | FEASIBLE-EXPENSIVE | allowed |

## F.9 Diagnostics (not fixtures)


| fx | band | at b_lo | at b_hi | T_cand | graded | straddle |
|---|---|---|---|---|---|---|
| FX-1 | [0,0] | RANK-0 | RANK-0 | 1 | RANK-0 | no |
| FX-1 | [0,8] | RANK-0 | FEASIBLE | 256 | FEASIBLE | yes |
| FX-2 | [0,0] | FEASIBLE | FEASIBLE | 1.181e+11 | FEASIBLE | no |
| FX-2 | [0,8] | FEASIBLE | WALL | 3.024e+13 | WALL | yes |

| fx | verdict | worse-end rule |
|---|---|---|
| FX-1 | RANK-0 at [0,0] | at [0,8] the same row is FEASIBLE T=256 — RANK-0 is a statement about the whole secret, passphrase included |
| FX-2 | FEASIBLE at [0,0] | at [0,8] it grades WALL: 256x re-opening exceeds 1e18 ev, so the worse end binds |

## F.10 Machine-checked invariants


| # | invariant | state |
|---|---|---|
| 1 | A1 RANK-0 decided with c_kdf and mem_bytes MISSING | PASS |
| 2 | A2 FX-1 at band [0,8] is not RANK-0 (T=256) | PASS |
| 3 | A3 all five verdicts appear, one fixture each | PASS |
| 4 | A4 FEASIBLE-EXPENSIVE absent over k=1..5, both modes | PASS |
| 5 | A5 T2-T4 never resolve to S1/S3 | PASS |
| 6 | A6 T1 with xpub+child priv resolves to S2 | PASS |
| 7 | A7 fee_sats == fee_rate/1e4 * v_sats | PASS |
| 8 | A8 swept (4/4) => fee_sats 0 => ABORT | PASS |
| 9 | A9 sweep screen moves no compute class, tier or path | PASS |
| 10 | A10 FEASIBLE-EXPENSIVE <=> margin_ratio < 2.5 | PASS |
| 11 | A11 MWh == wall x fleet power, ECO 13 kW and SPOT 130 kW | PASS |
| 12 | A12 every row carries wall@ECO and wall@SPOT | PASS |
| 13 | A13 every QUOTE names tier and settlement path | PASS |
| 14 | A14 FX-4 at claimed k=3 is FEASIBLE, at actual k=4 WALL | PASS |
| 15 | A15 first hit is input-order invariant | PASS |
| 16 | A16 no record carries a permission/approval field | PASS |
| 17 | A17 band [0,8] on FX-2 grades to the worse end (WALL) | PASS |
| 18 | A18 T1+L2 badged MUTUAL DERIVE and routed to S2 | PASS |
| 19 | A19 T1+L2 never resolves to S3 (derivation precedes deposit) | PASS |
| 20 | A20 SPOT $/MWh == 625 and both ledger columns agree | PASS |
| 21 | A21 v_floor == 2.5 x cost / fee_rate, ECO ~$1.89M / SPOT ~$23.60M | PASS |
| 22 | A22 FULL_FANOUT at k=4 graded SINGLE_PRED; at k=3 honoured | PASS |
| 23 | A23 no 'client-side stiffing' wording survives | PASS |

23/23 assertions hold.

## F.11 Refused to model

- No signing, no broadcast, no custody operation. Every path is a shape; where a step would need a real signature to be meaningful, the record stops at the description.
- No legal opinion, no jurisdiction claim, no contract terms (S4).
- No market claim: `fee_rate` 500 bps and `btc_usd` 100,000 are PROVISIONAL input parameters, not prices observed anywhere.
- No prior over the candidate, no target reconnaissance, no template inventory (COST_MODEL.md §6).
- No sixth verdict: the frozen ladder makes FEASIBLE-EXPENSIVE unreachable on compute (k=3 FEASIBLE, k=4 WALL), so the class is defined on margin. If a compute-side 'expensive but possible' band is ever wanted, it is a new class and is not invented here.

## F.12 Stage 4 — first real loop: F1-REAL-001, D-DIAG only

STATUS: **ONE ROW, ONE REAL ARTIFACT.** Pipeline run end to end once: `Admit -> F1 -> F3 -> Classify -> D-DIAG`. The artifact is the admitted record from Stage 3; the only unknown is the BIP39 passphrase, carried on `b_pass [30,128]`. Nothing below is a quote, a permission or a balance claim. Regenerate with `python3 lane_f/stage4.py --write` (which re-runs `classify.build()` before appending this section).

### F.12.1 The row

| engagement | verdict | binding | T_cand | T (evals) | bits | wall@ECO 13 kW | wall@SPOT 130 kW | MWh | tier | path | decision | delivery |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F1-REAL-001 | INFEASIBLE | space | 3.4028e+38 | 1.3076e+43 | 128.0000 | 4.14e+24 yr (1.308e+32 s) | 4.14e+23 yr (1.308e+31 s) | 4.7220e+26 | T3 | S4 ENGAGEMENT | **ABORT** | D-DIAG |

`W = 38,428` units/candidate (SINGLE_PRED). `T_cand` is the surviving candidate count at the **graded** (high) end, 2^128; `T` in evals is `T_cand x W = 1.3076e+43`. `MWh` is the work's energy, `[HEURISTIC-ESTIMATE, uncalibrated]`; the identity `MWh == wall x fleet_power` is algebra, not a hardware calibration. Both fleet profiles are shown because the wall clock differs by 10x; the MWh does not, since `j_per_ev` is the same constant in both profiles.

### F.12.2 Both ends, the crossovers, and the interval decomposition

The band spans 98 bits of passphrase width. It does not contain one class, it contains **three**, in sequence. The decision is still graded at the worse end (`b_hi`), so the row emits `INFEASIBLE` and raises `band:straddle`. A two-point probe sees only the ends; the interior `WALL` plateau is recovered by intersecting the band with the two analytic thresholds and is emitted as `intervals`, not left implicit.

| regime | b_pass | T_cand | candidate bits | binds |
|---|---|---|---|---|
| FEASIBLE | 30.0000 – 44.5648 | 1.0737e+09 – 2.6023e+13 | 30.0000 – 44.5648 | alu |
| WALL | 44.5648 – 59.7947 | 2.6023e+13 – 1.0000e+18 | 44.5648 – 59.7947 | energy |
| INFEASIBLE | 59.7947 – 128.0000 | 1.0000e+18 – 3.4028e+38 | 59.7947 – 128.0000 | space |

Active sub-intervals inside the declared band — `[b_lo, b_hi]` intersected with `(-inf, b_wall]`, `(b_wall, b_infeas]`, `(b_infeas, +inf)`:

| active regime | b_pass sub-interval | T_cand |
|---|---|---|
| FEASIBLE | [30.0000, 44.5648] | 1.0737e+09 – 2.6023e+13 |
| WALL | (44.5648, 59.7947] | 2.6023e+13 – 1.0000e+18 |
| INFEASIBLE | (59.7947, 128.0000] | 1.0000e+18 – 3.4028e+38 |

Two crossovers, both in bits and candidates (k=0, so `T_cand = 2^b` and candidate bits equal passphrase bits — the checksum is not in this path):

- **FEASIBLE -> WALL** at `b_pass = 44.5648`, i.e. `T_cand = 2^44.5648 = 2.6023e+13` candidates, `44.5648` candidate bits, `ev = 1e18`. Below it the row is FEASIBLE; above it the 1e18 ev budget is exceeded.
- **WALL -> INFEASIBLE** at `b_pass = 59.7947`, i.e. `T_cand = 2^59.7947 = 1.0000e+18` candidates, `59.7947` candidate bits, the 59.7947-bit ceiling. Above it the row is INFEASIBLE regardless of fleet or money.

At the bottom of the band (`b_pass = 30`) the row is FEASIBLE: `T_cand = 2^30 = 1,073,741,824` candidates, `ev = 2^30 x 38,428 = 4.1262e+13`, `412.6 s = 6.88 min` at ECO and `41.3 s` at SPOT. Note the count: 2^30 is ~1.07e9 **passphrases** and therefore 2^30 **candidates** — a passphrase is the PBKDF2 salt and carries no checksum, so nothing divides it. At the top (`b_pass = 128`) it is 2^128 candidates, 3.4028e+38.

STATUS: **SUPERSEDES an earlier revision of this section.** That revision subtracted the 8 BIP39 checksum bits from the salt and reported `T_cand = 2^22 = 4,194,304` and `1.6 s` at `b_pass=30`, with crossovers at 52.5648 / 67.7947. That was wrong by exactly **256x** in the optimistic direction: the checksum divides missing **words** (`k > 0`) and never the salt (`k = 0`). The correct figure is 2^30 candidates and 412.6 s = 6.88 min at ECO. The wrong numbers are quoted here rather than deleted, so the error stays auditable; the audit trail is `lane_f/STATUS.md`.

The row therefore states the worse end, and the worse end is not a near-miss: it is 68.21 bits past the ceiling. A single verdict for this band is possible only as a **collapse rule** — grade the worse end — and that rule is stated, not hidden. It is not a claim that the artifact is uniformly infeasible: at `b_pass = 30` it is feasible in 6.88 minutes.

### F.12.3 Which fleet binds

Neither fleet changes the verdict. `ev` and `MWh` are fleet-invariant here (`j_per_ev` is the same constant in both profiles), so `INFEASIBLE(space)` is a statement about the candidate count, not about throughput. On wall clock **ECO binds**: at the graded end it is 10x slower (4.14e+24 yr vs 4.14e+23 yr). On price **SPOT binds**: $625/MWh against $50/MWh, 12.5x. A 10x faster fleet buys log2(10) = 3.32 bits of reach; the graded end is 68.21 bits past the ceiling, so no fleet substitution can close it.

### F.12.4 The falsifier

Narrow the band, not the machine. The graded end is 128.0000 bits against a 59.7947-bit ceiling, so only b_hi <= 59.7947 (T_cand <= 2^59.7947 = 1.00e18) removes INFEASIBLE. b_hi in (44.5648, 59.7947] is WALL(energy) and still ABORT; b_hi <= 44.5648 (T_cand <= 2^44.5648 = 2.60e13, ev <= 1e18) is FEASIBLE and clears the 2.5x margin at the declared 500 bps; at b_hi=30 the row is FEASIBLE in 6.88 min at ECO. No fleet change reverses it: SPOT's 10x rate buys 3.32 bits, and the graded end sits 68.21 bits past the ceiling.

This is the only lever: a re-declared band with evidence that the passphrase is low-entropy. `b_pass_hi = 128` is a declared budget ("not enumerable"), not an entropy measurement; the falsifier is the evidence that would replace it, not a faster machine and not a larger budget.

### F.12.5 What this row is not

| held out | state |
|---|---|
| fee | none — `fee_sats` is None; no `margin_ratio`; no settlement class |
| recheck | none |
| chain write / broadcast / signature | none |
| destination | none — the settlement path is a shape (S4), not an address |
| solving | none — no passphrase enumerated, no candidate scalar constructed |
| seed material | none read, stored, hashed or reconstructed |
| UTXO | read-only observation with timestamp and source, not a balance claim |
| FULL_FANOUT at k>=4 | not reached; refused by guard if it ever were |

**UTXO observation.** `1,001,900` sats, checked `2026-12-13` via `blockstream.info/api/address/<address> (read-only)`, funding txid `c3a8c1eedc35…3c663d`. This is an observation recorded at a time, not an assertion of a spendable balance; `v_sats` enters `Classify` as a parameter and is not consulted on an INFEASIBLE row.

**Settlement path.** `S4 ENGAGEMENT` — T3 has no key-side path to escrow. It is carried because D-DIAG carries tier and path; it is not a destination and not an offer.

## Appendix R-1 — `positions_known`: exact integers and the slot-evidence gate

STATUS: **INTEGRATION APPLIED** (2026-12-13). Two new fields on `Classify()` and on the F1 intake sheet (schema delta in R-1.6): `positions_known: bool = False` and `m_slots: int | None = None`. F.1-F.12 above are unchanged; this appendix is additive.

### R-1.1 Why the count is exact: A2(a)'s final-word bijection

With one unknown word left, its 11 checksum-carrying low bits are fixed by the other words plus the target checksum, so exactly `2**(11 - CS)` completions survive: **128 at n=12** (CS=4) and **8 at n=24** (CS=8). The other `k-1` unknown words are free (2048 each), so `T_cand = 2048**(k-1) * 2**(11-CS) = 2048**k // 2**CS` **exactly** — an integer identity, not a binomial estimate. That is why `pos_factor` is multiplied in *before* the checksum division and never divided out afterwards.

### R-1.2 The three flipped reference cells

`positions_known=True` with slot evidence. The last two columns are the same artifact graded without slot knowledge.

| cell | pos_factor | T_cand (exact int) | as power of two | ev | wall @ECO | without slots | with slots |
|---|---|---|---|---|---|---|---|
| k=4/12w | 1 | 1,099,511,627,776 | 2**40 | 4.225e+16 | 4.89 d | WALL | FEASIBLE |
| k=4/24w | 1 | 68,719,476,736 | 2**36 | 2.641e+15 | 0.31 d | WALL | FEASIBLE |
| k=5/12w | 1 | 2,251,799,813,685,248 | 2**51 | 8.653e+19 | 27.42 yr | INFEASIBLE | WALL |

Asserted as integer equality, not a tolerance: `T_cand(k=4,n=12,positions_known=True,b=0) == 2**40 == 1,099,511,627,776`, `T_cand(k=4,n=24,...) == 2**36 == 68,719,476,736`, `T_cand(k=5,n=12,...) == 2**51 == 2,251,799,813,685,248`. These are exact powers of two, so any float drift would be immediately visible.

The k=4/24w cell carries a **restored 16x checksum advantage**: at 24 words CS=8 divides by 2**8 rather than 2**4, so the same k costs 16x fewer candidates than at 12 words. 0.31 d, not 4.89 d. k=5/12w moves INFEASIBLE(space) -> **WALL(energy)**: 2**51 candidates are 60.63 -> 51.00 bits, inside the space ceiling, but 8.65e19 ev is 86.5x the 1e18 budget. It is still an ABORT.

### R-1.3 FX-6, constructed in both evidence states (the gate closes)

Same artifact, same k, same tier. The only difference is `has_slot_evidence`. A gate that has never been seen to close is not a gate.

| state | has_slot_evidence | positions_known (after F3) | pos_factor | T_cand | ev | verdict | decision |
|---|---|---|---|---|---|---|---|
| FX-6 positive | True | True | 1 | 68,719,476,736 | 2.641e+15 | FEASIBLE | QUOTE |
| FX-6 negative | False | False (forced) | 10,626 | 730,213,159,796,736 | 2.806e+19 | WALL | ABORT |

`pos_factor` goes **1 -> 10,626** (`comb(24,4)`) and the verdict flips **FEASIBLE -> WALL** (QUOTE -> ABORT). The negative is not a rejection of the artifact; it is the same artifact priced honestly, and it aborts on energy.

### R-1.4 The hazard is asymmetric — and worse than overstating

`positions_known=True` on unindexed words omits **494** placements at 12 words (`comb(12,4) - 1`) and **10,625** at 24 words (`comb(24,4) - 1`). The engagement is then quoted FEASIBLE and burns **4.89 d / 0.31 d** of compute before missing the true target set: a confident wrong result, not a refusal. That is strictly worse than overstating k, which aborts up front. `positions_known` is therefore an **artifact property with an evidence requirement**, not a client assertion — the same hazard class as `b_pass`, with a different mitigation, because slot knowledge is inspectable and recollection is not.

### R-1.5 `Admit()` rule change

`k_claimed == 4` is admitted iff `positions_known is True` **and** `has_slot_evidence is True` (4.89 d at 12w, 0.31 d at 24w, both inside the 1e18 ev budget). `k_claimed == 4` without both flags stays `DEFER_STAGE5(k_claimed>=4)`, as does every `k_claimed >= 5`. The deferral is unchanged in reason string so existing callers and the F1-REAL-002 record are unaffected.

### R-1.6 F1 intake schema delta

F.5 is byte-frozen, so the two new fields are recorded here:

| field | type | required when | note |
|---|---|---|---|
| positions_known | bool (default False) | always read; priced only at k >= 1 | artifact property, NOT a client assertion |
| m_slots | int \| None (default n) | optional; requires k <= m_slots <= n | narrows the placement universe; pos_factor = comb(m_slots, k) |
| has_slot_evidence | bool (default False) | required for positions_known=True | numbered slot grid or indexed partial at tier <= T2 |
| word_dropped | bool | intake-only signal | n-k unindexed words => forces positions_known=False |
## Appendix F-3 — grid verification, orthogonality, H_EXACT, fan-out

STATUS: **F-3 APPLIED** (2026-12-13). Four rows, four independent verdicts. `lane_f/spec_F3.py` grades each row and imports **nothing** from `classify.py`; it receives only `(assertion spec, raw JSON, exit code)`. F.1-F.12 and Appendix R-1 above are byte-identical prefixes of this file. `scripts/d_cost_model.py --check` exits 0.

### F-3.1 Summary

| Row | Verdict | Delta | Isolated Falsifier | Induced Flips | Classify() Change |
|---|---|---|---|---|---|
| G1 grid verifier | **PASS** 27/27 | `verify_grid_claim()`: 0-KDF structural + second-address, sub-grid canary, 4 topologies | blank-slot prefix miss read as falsification (`G1.blank_not_falsified`); planted seed missed; CONTIGUOUS off-by-one | 1 (24w k=4 WALL -> FEASIBLE) | `slot_topology` on `pos_factor` / `exact_candidate_count` |
| G2 k=0 orthogonality | **PASS** 9/9 | 8 axes (2 x 4 topologies), all `2**30` | any axis differing, or a `/256` leak (`G2.all_2_30`) | 0 | none |
| G3 H_EXACT | **PASS** 19/19 | 4,098 / 4,100 compressions, not 4,096 | 4,096 substitution (`G3.comp_4098`); KAT byte mismatch; omitted flip (`G3.flips_complete`) | 16 | none in `classify.py`; accounting is `lane_f` only |
| G4 fan-out gate | **PASS** 7/7 | budget predicate replaces `k >= 4` | blanket allow / blanket deny (`G4.rows`) | 2 | none; the guard lives at the Stage-4 boundary |

Falsifiers are isolated and were seen to fire: 11/11 mutants rejected by the spec, each on the check named in the table (`lane_f/F3_grade.json`).

### F-3.2 G1 — three layers, in order

**(a) 0-KDF.** `8` known `(idx, word)` pairs: membership, distinctness, `1 <= idx <= n` — all true, `kdf_calls == 0`. The second address `derive(xpub, idx_2) == addr_2` was checked with a real secp256k1 BIP32 CKDpub and `0` PBKDF2 calls: match = `True`.

> **Scope of (a), stated as data.** `proves_account_template = True`, `proves_target_index_1 = False`. A match on `idx_2` falsifies a wrong account or path template. It says **nothing** about `idx_1` when `idx_1` is unknown: there is no derivation from an unknown index to a known address — that inference *is* the search. A 0-KDF check must not be read as target confirmation.

**(b) canary.** Constrained sub-grid: `1,048,576` raw assignments, quota `65,536` candidates (`prod(|S_i|)//2**CS <= 2^20`), fully exhausted; `65,882` checksum-valid assignments enumerated against a quota of `65,536`. The planted seed was found (`True`, valid `True`); a checksum-broken seed in the same sets was **not** reported (`corrupted_found = False`), so the canary fires and the sieve is live. False negatives: `0`.

Blank slots (12w, k=4, INDEXED): grid `1,099,511,627,776` > 2^20, so the sub-grid is **not** exhaustible and a prefix miss is **not** falsification (`miss_is_falsification = False`). `P(miss | valid grid) = 1 - 2^20/T_cand = 0.999999046` (`T_cand = 1,099,511,627,776`) — 99.9999%, i.e. a prefix miss is the overwhelmingly likely outcome on a *valid* grid.

**(c) topology.** 24w k=4 CONTIGUOUS: `pos_factor = 21`, `T_cand = 1,443,109,011,456` = `(n-k+1) * 2^(11k-CS)` = `1,443,109,011,456` exactly. SCATTERED grades **WALL**, CONTIGUOUS grades **FEASIBLE**: the cell flips.

### F-3.3 G2 — k = 0 is orthogonal to placement

`8` axes (positions_known in {True, False} x 4 topologies), all `T_cand == 2**30 == 1,073,741,824` as `int`, all `csum_bits == 0`, all `pos_factor == 1`. No division, no flooring, no `/256`. The trap is CONTIGUOUS: `n-k+1` at `k=0` is 25, and 25 ways to place zero missing words is not a count. Every topology returns 1 at `k=0`, which is why the axis is flat.

### F-3.4 G3 — H_EXACT promoted, and what the KAT does not prove

| key length | compressions | W (u/cand) | role |
|---|---|---|---|
| `<= 128 B` | **4,098** | 20,005 | SINGLE_PRED, 12w k=4 INDEXED: 4.89 d -> 2.55 d ECO |
| `129..239 B` (24w worst case) | **4,100** | 20,014 | grade 24w worst case here when byte length is unknown |
| U unhoisted (frozen anchor) | 8,192 | 38,428 | unchanged, every existing cell |

`b_wall` moves 44.564835 -> **45.506633** bits (`44.5648 -> 45.5065` at 4 dp), and `b_pass = 45` flips **WALL -> FEASIBLE**.

> **A KAT cannot falsify a compression count.** The KAT proves the hoist is *output-neutral*: hoisted and unhoisted PBKDF2 produce identical bytes, so hoisting cannot change the answer. It says nothing about how many compressions the accounting model charges. The 4,098 / 4,100 figures rest on the RFC 2104 §2 argument — ipad/opad depend only on K0, so they compress once — plus RFC 8018 §5.2 for the iteration count. The KAT is a regression guard; the count is derived. A passing KAT must not be read as verification of the number.

KAT log (byte-identical across U, H_EXACT and `hashlib.pbkdf2_hmac`):

| vector | key B | c | l | digest (first 32 hex) |
|---|---|---|---|---|
| `bip39_12w_le128` | 71 | 2,048 | 1 | `113104ffccc37297fd4dbf2ac13e4d2a` |
| `bip39_24w_gt128` | 143 | 2,048 | 1 | `a67e9686e55198e910a87af8451726e9` |
| `rfc_c1` | 8 | 1 | 1 | `867f70cf1ade02cff3752599a3a53dc4` |
| `rfc_c2` | 8 | 2 | 1 | `e1d9c16aa681708a45f5c7c4e215ceb6` |
| `rfc_c4096` | 8 | 4,096 | 1 | `d197b1b33db0143e018b12f3d1d1479e` |
| `multiblock_l2` | 8 | 1 | 2 | `867f70cf1ade02cff3752599a3a53dc4` |

Induced cell flips, enumerated independently by `spec_F3.flip_scan` and matched exactly: **16** cells, one per (n, k<=3, mode) at the WALL/FEASIBLE boundary in `b_pass`. No k=4 or k=5 cell flips: at `b_pass = 0` the k=4 SCATTERED cell is 2.09e19 ev at U and 1.07e19 at H_EXACT, still over budget. The claim that H_EXACT 'changes no class' is true at `b_pass = 0` and false at the boundary — both are reported.

### F-3.5 G4 — scale-free fan-out gate

| row | T_raw | ev(FULL_FANOUT) | decision |
|---|---|---|---|
| 12w k=4 INDEXED | 1,099,511,627,776 | 4.2252e+17 | **ALLOW** |
| 24w k=4 INDEXED | 68,719,476,736 | 2.6408e+16 | **ALLOW** |
| 12w k=4 SCATTERED | 544,258,255,749,120 | 2.0915e+20 | **RAISE** |
| 24w k=4 SCATTERED | 730,213,159,796,736 | 2.8061e+20 | **RAISE** |
| 12w k=5 INDEXED | 2,251,799,813,685,248 | 8.6532e+20 | **RAISE** |

`k` does not appear in the predicate. It was a proxy for the budget, and a proxy is wrong in both directions: the old rule refused 24w k=4 INDEXED (2.64e16 ev, 38x under budget) and could not have caught a k>=5 cell that fits. The Stage-4 guard now raises on `ev(FULL_FANOUT) > 1e18` or `T_raw > 1e18`, and on nothing else.

### F-3.6 Terminal state

```
AWAITING_ARTIFACT (4, 0, 19)
```

`closed_count = 4` (G1-G4 each graded PASS by `spec_F3`, 62/62 checks). `needs_data_count = 0`. `flipped_cells_count = 19` = 16 H_EXACT boundary cells + 1 topology cell + 2 fan-out rows moved from hard error to allowed.

Reproduce:

```
python3 lane_f/f3_grade.py      # 4 rows + 11 mutants
python3 lane_f/tests_f3.py      # 37/37
python3 scripts/d_cost_model.py --check   # exit 0
```

### R-1.7 — H_EXACT landmark re-emission: every row above b = 44

STATUS: **APPEND-ONLY ADDENDUM (L-1, 2026-12-13).** R-1.1-R-1.6 above are a byte-identical prefix. This block supersedes the *landmark values* printed in F.12.1, F.12.2, F.12.4 and F-3.4 for every row at `b >= 45`; it does not edit them, and it does not touch the frozen 09C-3 tree (`scripts/d_cost_model.py --check` exits 0). The H_EXACT accounting lives in `lane_f` only, as F-3.4 states.

#### R-1.7.1 The reference landmark

`b_wall = 45.506633` bits (H_EXACT, key <= 128 B), superseding `44.564835` (`44.5648` at 4 dp). Derived, never typed: `b_wall = log2(EVM_BUDGET / (A * W_H))` with `A = exact_candidate_count("M4", 12, 0) = 1` and `W_H = 20,005 u/candidate`. The `WALL -> INFEASIBLE` boundary does not move (`59.794706`, space-bound, `A`-only).

| axis | compressions | W (u/cand) | ev/cand vs U | state |
|---|---|---|---|---|
| H_EXACT, key <= 128 B | 4,098 | 20,005 | 0.5206x | **CURRENT** |
| H_EXACT, key 129..239 B | 4,100 | 20,014 | 0.5208x | **CURRENT** |
| U unhoisted (frozen anchor) | 8,192 | 38,428 | 1.0000x | FROZEN BASIS |

Compression ratio `4,098 / 8,192 = 0.5002x`; per-candidate ev ratio `20,005 / 38,428 = 0.5206x`. The 1,564 u non-KDF residue (BIP32 path + taproot tweak) does not halve, which is why the total is 0.5206x and not 0.5002x. At 129..239 B the ratios are 0.5005x and 0.5208x.

#### R-1.7.2 `min v_sats`, derived once

`margin = fee_usd / cost_usd >= 2.5` with `fee_usd = fee_rate * v_sats / 1e8 * btc_usd` and `fee_rate = 500 bps = 0.05`. Solving: `v_sats >= 2.5 * cost_usd / (0.05 * 100,000) * 1e8 = 50 * fleet_cost_sats`. Every `min v_sats` cell below is that product, evaluated per fleet; `fleet_cost_sats = dm.usd(ev, fleet) / btc_usd * 1e8`.

#### R-1.7.3 The table — H_EXACT, SINGLE_PRED, k = 0

`A = 1`, `T_cand = A * 2^b`, `T (evals) = T_cand * W_H = ev`, `wall = ev / fleet ev_s`, `MWh = ev * J_per_ev / 3.6e9`. Every row is recomputed here; none is carried over from the U axis. Rows at `b >= 60` are ABORT(space), so their `min v_sats` is the 2.5x floor of a row that is **not quotable** — printed for completeness, not as a quote.

| b | T_cand | T (evals) | wall ECO | wall SPOT | MWh | fleet cost ECO (sats) | min v_sats ECO | fleet cost SPOT (sats) | min v_sats SPOT | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| 45 | 3.5184e+13 | 7.0386e+17 | 81.47 d | 8.147 d | 2.5417e+01 | 1,270,864 | 63,543,220 | 15,885,805 | 794,290,254 | **FEASIBLE** |
| 46 | 7.0369e+13 | 1.4077e+18 | 162.9 d | 16.29 d | 5.0835e+01 | 2,541,729 | 127,086,441 | 31,771,610 | 1,588,580,508 | **WALL** |
| 47 | 1.4074e+14 | 2.8155e+18 | 325.9 d | 32.59 d | 1.0167e+02 | 5,083,458 | 254,172,881 | 63,543,220 | 3,177,161,016 | **WALL** |
| 48 | 2.8147e+14 | 5.6309e+18 | 1.784 yr | 65.17 d | 2.0334e+02 | 10,166,915 | 508,345,763 | 127,086,441 | 6,354,322,033 | **WALL** |
| 49 | 5.6295e+14 | 1.1262e+19 | 3.569 yr | 130.3 d | 4.0668e+02 | 20,333,831 | 1,016,691,525 | 254,172,881 | 12,708,644,066 | **WALL** |
| 50 | 1.1259e+15 | 2.2524e+19 | 7.137 yr | 260.7 d | 8.1335e+02 | 40,667,661 | 2,033,383,051 | 508,345,763 | 25,417,288,131 | **WALL** |
| 51 | 2.2518e+15 | 4.5047e+19 | 14.27 yr | 1.427 yr | 1.6267e+03 | 81,335,322 | 4,066,766,101 | 1,016,691,525 | 50,834,576,263 | **WALL** |
| 52 | 4.5036e+15 | 9.0095e+19 | 28.55 yr | 2.855 yr | 3.2534e+03 | 162,670,644 | 8,133,532,202 | 2,033,383,051 | 101,669,152,525 | **WALL** |
| 53 | 9.0072e+15 | 1.8019e+20 | 57.1 yr | 5.71 yr | 6.5068e+03 | 325,341,288 | 16,267,064,404 | 4,066,766,101 | 203,338,305,051 | **WALL** |
| 54 | 1.8014e+16 | 3.6038e+20 | 114.2 yr | 11.42 yr | 1.3014e+04 | 650,682,576 | 32,534,128,808 | 8,133,532,202 | 406,676,610,101 | **WALL** |
| 55 | 3.6029e+16 | 7.2076e+20 | 228.4 yr | 22.84 yr | 2.6027e+04 | 1,301,365,152 | 65,068,257,616 | 16,267,064,404 | 813,353,220,203 | **WALL** |
| 56 | 7.2058e+16 | 1.4415e+21 | 456.8 yr | 45.68 yr | 5.2055e+04 | 2,602,730,305 | 130,136,515,232 | 32,534,128,808 | 1,626,706,440,406 | **WALL** |
| 57 | 1.4412e+17 | 2.8830e+21 | 913.6 yr | 91.36 yr | 1.0411e+05 | 5,205,460,609 | 260,273,030,465 | 65,068,257,616 | 3,253,412,880,811 | **WALL** |
| 58 | 2.8823e+17 | 5.7660e+21 | 1827 yr | 182.7 yr | 2.0822e+05 | 10,410,921,219 | 520,546,060,930 | 130,136,515,232 | 6,506,825,761,623 | **WALL** |
| 59 | 5.7646e+17 | 1.1532e+22 | 3654 yr | 365.4 yr | 4.1644e+05 | 20,821,842,437 | 1,041,092,121,860 | 260,273,030,465 | 13,013,651,523,246 | **WALL** |
| 60 | 1.1529e+18 | 2.3064e+22 | 7309 yr | 730.9 yr | 8.3287e+05 | 41,643,684,874 | 2,082,184,243,719 | 520,546,060,930 | 26,027,303,046,491 | **INFEASIBLE** |
| 128 | 3.4028e+38 | 6.8073e+42 | 2.157e+24 yr | 2.157e+23 yr | 2.4582e+26 | 1.2291e+31 | 6.1455e+32 | 1.5364e+32 | 7.6819e+33 | **INFEASIBLE** |

The single FEASIBLE row above 44 is `b = 45`: `ev = 7.0386e+17`, 81.47 d at ECO and 8.147 d at SPOT, `min v_sats = 63,543,220` at ECO. `b = 46` is already 1.4077e+18 ev, i.e. 1.41x the budget: the FEASIBLE band above 44 is exactly one integer wide, `45 <= b < 45.506633`.

#### R-1.7.4 Superseded rows

The pre-H_EXACT values stay in place above (append-only). Each is marked here with the exact ratio that replaces it.

| prior row | prior value | H_EXACT value | ratio / delta | state |
|---|---|---|---|---|
| F.12.1 F1-REAL-001 `T (evals)` | 1.3076e+43 | 6.8073e+42 | 0.5206x | **SUPERSEDED** |
| F.12.1 F1-REAL-001 `MWh` | 4.7220e+26 | 2.4582e+26 | 0.5206x | **SUPERSEDED** |
| F.12.1 wall @ECO | 4.144e+24 yr | 2.157e+24 yr | 0.5206x | **SUPERSEDED** |
| F.12.1 wall @SPOT | 4.144e+23 yr | 2.157e+23 yr | 0.5206x | **SUPERSEDED** |
| F.12.2 / F.12.4 `b_wall` | 44.5648 | 45.5066 | +0.9418 bit | **SUPERSEDED** |
| F.12.4 FEASIBLE ceiling `b_hi` | 44.5648 | 45.5066 | +0.9418 bit | **SUPERSEDED** |
| F.12.2 `WALL -> INFEASIBLE` | 59.7947 | 59.7947 | 1.0000x (space-bound) | CURRENT |
| F-3.4 12w k=4 INDEXED wall @ECO | 4.89 d | 2.546 d | 0.5206x | **SUPERSEDED** |

Rows at `b < 45` keep the frozen U anchor: no cell's verdict moves there, and F-3.4 already prints the H_EXACT wall for the k=4/12w cell. Re-basing those rows would change the frozen basis of the 09C-3 reconciliation without changing a single class.

#### R-1.7.5 The 19 flipped cells, each with its numeric cause

`19` flips: `16` H_EXACT boundary cells (G3), `1` topology cell (G1c), `2` fan-out gate rows (G4). The three that F-3.6 counted but F-3.4 did not attribute individually are the last three lines of this table: the topology cell and the two `k=4 INDEXED` gate rows.

| # | cell / band | rule | old | new | T_cand | ev old axis | ev new axis | exact numeric cause |
|---|---|---|---|---|---|---|---|---|
| 1 | 12w k=0 SINGLE_PRED b_pass=45 | G3 | WALL | FEASIBLE | 3.5184e+13 | 1.3521e+18 | 7.0386e+17 | ev_U = 35,184,372,088,832 x 1 x 38,428 = 1.3521e+18 > 1e18; ev_H = 35,184,372,088,832 x 1 x 20,005 = 7.0386e+17 <= 1e18 |
| 2 | 12w k=0 FULL_FANOUT b_pass=42 | G3 | WALL | FEASIBLE | 4.3980e+12 | 1.6901e+18 | 8.7983e+17 | ev_U = 4,398,046,511,104 x 10 x 38,428 = 1.6901e+18 > 1e18; ev_H = 4,398,046,511,104 x 10 x 20,005 = 8.7983e+17 <= 1e18 |
| 3 | 12w k=1 SINGLE_PRED b_pass=34 | G3 | WALL | FEASIBLE | 2.6388e+13 | 1.0140e+18 | 5.2790e+17 | ev_U = 26,388,279,066,624 x 1 x 38,428 = 1.0140e+18 > 1e18; ev_H = 26,388,279,066,624 x 1 x 20,005 = 5.2790e+17 <= 1e18 |
| 4 | 12w k=1 FULL_FANOUT b_pass=31 | G3 | WALL | FEASIBLE | 3.2985e+12 | 1.2676e+18 | 6.5987e+17 | ev_U = 3,298,534,883,328 x 10 x 38,428 = 1.2676e+18 > 1e18; ev_H = 3,298,534,883,328 x 10 x 20,005 = 6.5987e+17 <= 1e18 |
| 5 | 12w k=2 SINGLE_PRED b_pass=21 | G3 | WALL | FEASIBLE | 3.6284e+13 | 1.3943e+18 | 7.2586e+17 | ev_U = 36,283,883,716,608 x 1 x 38,428 = 1.3943e+18 > 1e18; ev_H = 36,283,883,716,608 x 1 x 20,005 = 7.2586e+17 <= 1e18 |
| 6 | 12w k=2 FULL_FANOUT b_pass=18 | G3 | WALL | FEASIBLE | 4.5355e+12 | 1.7429e+18 | 9.0732e+17 | ev_U = 4,535,485,464,576 x 10 x 38,428 = 1.7429e+18 > 1e18; ev_H = 4,535,485,464,576 x 10 x 20,005 = 9.0732e+17 <= 1e18 |
| 7 | 12w k=3 SINGLE_PRED b_pass=8 | G3 | WALL | FEASIBLE | 3.0237e+13 | 1.1619e+18 | 6.0488e+17 | ev_U = 30,236,569,763,840 x 1 x 38,428 = 1.1619e+18 > 1e18; ev_H = 30,236,569,763,840 x 1 x 20,005 = 6.0488e+17 <= 1e18 |
| 8 | 12w k=3 FULL_FANOUT b_pass=5 | G3 | WALL | FEASIBLE | 3.7796e+12 | 1.4524e+18 | 7.5610e+17 | ev_U = 3,779,571,220,480 x 10 x 38,428 = 1.4524e+18 > 1e18; ev_H = 3,779,571,220,480 x 10 x 20,005 = 7.5610e+17 <= 1e18 |
| 9 | 24w k=0 SINGLE_PRED b_pass=45 | G3 | WALL | FEASIBLE | 3.5184e+13 | 1.3521e+18 | 7.0386e+17 | ev_U = 35,184,372,088,832 x 1 x 38,428 = 1.3521e+18 > 1e18; ev_H = 35,184,372,088,832 x 1 x 20,005 = 7.0386e+17 <= 1e18 |
| 10 | 24w k=0 FULL_FANOUT b_pass=42 | G3 | WALL | FEASIBLE | 4.3980e+12 | 1.6901e+18 | 8.7983e+17 | ev_U = 4,398,046,511,104 x 10 x 38,428 = 1.6901e+18 > 1e18; ev_H = 4,398,046,511,104 x 10 x 20,005 = 8.7983e+17 <= 1e18 |
| 11 | 24w k=1 SINGLE_PRED b_pass=37 | G3 | WALL | FEASIBLE | 2.6388e+13 | 1.0140e+18 | 5.2790e+17 | ev_U = 26,388,279,066,624 x 1 x 38,428 = 1.0140e+18 > 1e18; ev_H = 26,388,279,066,624 x 1 x 20,005 = 5.2790e+17 <= 1e18 |
| 12 | 24w k=1 FULL_FANOUT b_pass=34 | G3 | WALL | FEASIBLE | 3.2985e+12 | 1.2676e+18 | 6.5987e+17 | ev_U = 3,298,534,883,328 x 10 x 38,428 = 1.2676e+18 > 1e18; ev_H = 3,298,534,883,328 x 10 x 20,005 = 6.5987e+17 <= 1e18 |
| 13 | 24w k=2 SINGLE_PRED b_pass=23 | G3 | WALL | FEASIBLE | 3.7933e+13 | 1.4577e+18 | 7.5885e+17 | ev_U = 37,933,151,158,272 x 1 x 38,428 = 1.4577e+18 > 1e18; ev_H = 37,933,151,158,272 x 1 x 20,005 = 7.5885e+17 <= 1e18 |
| 14 | 24w k=2 FULL_FANOUT b_pass=20 | G3 | WALL | FEASIBLE | 4.7416e+12 | 1.8221e+18 | 9.4857e+17 | ev_U = 4,741,643,894,784 x 10 x 38,428 = 1.8221e+18 > 1e18; ev_H = 4,741,643,894,784 x 10 x 20,005 = 9.4857e+17 <= 1e18 |
| 15 | 24w k=3 SINGLE_PRED b_pass=9 | G3 | WALL | FEASIBLE | 3.4772e+13 | 1.3362e+18 | 6.9561e+17 | ev_U = 34,772,055,228,416 x 1 x 38,428 = 1.3362e+18 > 1e18; ev_H = 34,772,055,228,416 x 1 x 20,005 = 6.9561e+17 <= 1e18 |
| 16 | 24w k=3 FULL_FANOUT b_pass=6 | G3 | WALL | FEASIBLE | 4.3465e+12 | 1.6703e+18 | 8.6952e+17 | ev_U = 4,346,506,903,552 x 10 x 38,428 = 1.6703e+18 > 1e18; ev_H = 4,346,506,903,552 x 10 x 20,005 = 8.6952e+17 <= 1e18 |
| 17 | 24w k=4 b_pass=0 SINGLE_PRED, SCATTERED -> CONTIGUOUS | G1c | WALL | FEASIBLE | 1.4431e+12 | 1.4608e+19 | 2.8869e+16 | pos_factor 10,626 -> 21; T_cand 730,213,159,796,736 -> 1,443,109,011,456 (506.0x fewer); ev_H 1.4608e+19 -> 2.8869e+16 <= 1e18 (same verdicts at W_U: 2.8061e+19 / 5.5456e+16) — the cause is placement, not H_EXACT |
| 18 | 12w k=4 INDEXED FULL_FANOUT (Stage-4 gate) | G4 | HARD ERROR (k>=4) | ALLOW | 1.0995e+12 | 4.2252e+17 | 2.1996e+17 | T_raw 1,099,511,627,776 <= 1e18 and ev(FULL_FANOUT) 2.1996e+17 <= 1e18 (4.55x under budget at H_EXACT, 2.37x at U); the old predicate never read the budget |
| 19 | 24w k=4 INDEXED FULL_FANOUT (Stage-4 gate) | G4 | HARD ERROR (k>=4) | ALLOW | 6.8719e+10 | 2.6408e+16 | 1.3747e+16 | T_raw 68,719,476,736 <= 1e18 and ev(FULL_FANOUT) 1.3747e+16 <= 1e18 (72.74x under budget at H_EXACT, 37.87x at U); the old predicate never read the budget |

Row 17 is H_EXACT-independent: `ev` at `W_U` is `2.8061e+19` (SCATTERED) and `5.5456e+16` (CONTIGUOUS), so SCATTERED stays WALL and CONTIGUOUS stays FEASIBLE on both axes; the flip is `pos_factor 10,626 -> 21`. Rows 18-19 are H_EXACT-independent in the same way: both are ALLOW at `W_U` too, because the old rule never read the budget. Both statements are checkable from the `ev old axis` column above.

#### R-1.7.6 Drift guard

`python3 lane_f/l1_landmarks.py --check` recomputes every number in R-1.7 from `Classify()`, `exact_candidate_count()`, `pos_factor()` and the frozen `d_cost_model`, and exits non-zero on any drift — including a hand edit of `45.506633` to `45.506630`. `--tag` prints `[VERIFIED]` / `[STALE]` from that exit code, not from this prose. `python3 lane_f/tests_l1.py` proves the guard in the failing direction: it corrupts a landmark in a temporary copy and requires exit 1 before restoring it.

### R-1.8 — F1 intake schema note: template check vs target index

STATUS: **SCHEMA NOTE ONLY — no new gate (L-1, 2026-12-13).** F.5 and R-1.6 stay byte-frozen; this records the scope fields that `spec_F3` already grades (`G1.second_scope_template`, `G1.second_scope_target_index_1`).

| field | value | meaning |
|---|---|---|
| `proves_account_template` | `true` | a 0-KDF match on `(addr_2, index_2)` with **known** `index_2` falsifies a wrong account or path template |
| `proves_target_index_1` | `false` | the same match says nothing about `index_1`; an unknown `index_1` is not certified by G1 and must be priced as search |

The distinction is the whole point: G1's 0-KDF check needs `(addr_2, index_2)` with `index_2` **known**. The target index `index_1` is marked separately, known vs unknown, and an unknown `index_1` is **not** certified by G1 and must be priced. Conflating `index_2` (template check) with `index_1` (target derivation index) would read a template match as target confirmation — the exact inference F-3.2(a) forbids.

Terminal state after L-1:

```
AWAITING_ARTIFACT (4, 0, 19)
```

`closed_count = 4` (G1-G4), `needs_data_count = 0`, `flipped_cells_count = 19`. L-1 status: R-1.7 emitted, `19` flips enumerated, drift guard active, schema note recorded. No fee, escrow or commercial term moved.

## F.13 — `regime_intervals`: the pointwise partition (F-4 / P1)

STATUS: **DEFECT CLOSED — 129/129 point bands return exactly one regime (2026-12-13).**
N-1 found the hole and proposed a one-line fix; the one-line fix is wrong, and this
section records why, because the wrong fix passes all three cases in the brief.

**The defect.** `regime_intervals` used `a <= b` for the FEASIBLE branch and `a < b` for
WALL and INFEASIBLE. A degenerate band `{x}` with `x > b_wall` intersects none of the
three under the strict tests and returns `[]`. All five shipped fixtures use
`lo = hi = 0`, which lands in FEASIBLE through the `<=` branch, so the hole was invisible
in the ledger and the `band:interior(n-regimes)` flag could never fire on a point band.

**Why `a <= b` everywhere is not the fix.** The three sets are
`(-inf, b_wall]`, `(b_wall, b_infeas]`, `(b_infeas, +inf)`. The boundary point is closed
in the lower set and open in the upper one. With `<=` in all three branches, `{b_wall}`
emits a FEASIBLE piece *and* a WALL piece, and `{b_infeas}` emits WALL *and* INFEASIBLE.
`len != 1` at exactly the two points the invariant is written to protect. The invariant is
not "non-empty"; it is **exactly one**.

**The fix (applied).** A degenerate band is answered first, by the convention the sets
already use at their own boundaries — `b <= b_wall` FEASIBLE, `b <= b_infeas` WALL, else
INFEASIBLE — and returns one closed piece. The interval algebra below is untouched and
remains strictly positive-length: with `lo < hi` a single-point intersection can only be
a boundary point, and a boundary point belongs to the regime that closes there, which is
the branch that already emitted it. `a < b` is therefore *correct* for `lo < hi` and is
left alone.

**Verification — `python3 lane_f/spec_F4.py`, 15/15, exit 0.**

| test | assertion | result |
|---|---|---|
| 0a/0b | `b_wall = 44.56483543568528`, `b_infeas = 59.794705707972525` | exact to 1e-12 |
| 1 | `(44,44) -> [FEASIBLE]`, `(46,46) -> [WALL]`, `(60,60) -> [INFEASIBLE]` | 3/3 |
| 2a/2b | `{b_wall} -> [FEASIBLE]`, `{b_infeas} -> [WALL]`, one piece each | 2/2 |
| 2c/2d | `{b_wall+1e-9} -> [WALL]`, `{b_infeas+1e-9} -> [INFEASIBLE]` | 2/2 |
| **3a** | **every `b` in `[0,128]`: `len(...) == 1`** | **129/129** |
| 3b | the piece names the regime that owns `b` (independent reference) | 129/129 |
| 3c | the piece contains `b` under its own open flags | 129/129 |
| 3d | `open_hi` never excludes a point; no zero-length piece is marked open | 8,385 bands |
| 4 | all 8,385 bands `[lo<hi]` partition `[lo,hi]`: ordered, disjoint, measure-exact | 8,385/8,385 |
| 5 | `{0}` keeps the pre-fix record `{FEASIBLE, open_hi: True}` | byte-identical |

**Disclosed, not hidden: `open_hi` is a truncation flag, not an exclusion flag.** In the
original code `open_hi` is set when `b_hi <` the regime's own upper boundary — that is,
when the *band* cut the piece short — and the band's `hi` is by construction inside the
band. `open_lo` is a genuine exclusion (`a == b_wall` for WALL, `a == b_infeas` for
INFEASIBLE). The two flags are therefore asymmetric, and reading `open_hi` as "excludes
`b_hi`" makes every all-FEASIBLE band fail to cover its own upper end. The flags are
**not** renamed: doing so would change every truncated FEASIBLE record and rewrite
`ledger.json`, and this lane is append-only. F.13 records the semantics; `spec_F4.py`
test 3d proves the flags are consistent with it on all 8,385 bands.

**Non-invasiveness, measured.** `python3 lane_f/classify.py` exits 0 with 23/23 invariants
and its stdout (20,421 bytes) is a **byte-prefix** of this file, so the patch moved no
rendered cell: the five fixtures all use `lo = hi = 0`, and `{0}` is byte-identical before
and after. `tests_passphrase_symmetry.py`, `tests_shortcircuit.py`, `tests_f3.py`,
`tests_l1.py`, `tests_stage4.py`, `tests_admit.py`, `tests_positions_known.py`,
`l1_landmarks.py --check` and `scripts/d_cost_model.py --check` all exit 0 after the patch.

## R-1.9 — A8 closed: the SHA-512 adder census (752 core / 760 per compression)

STATUS: **A8 `NEEDS-DATA -> CLOSED (proof)`.** Supersedes the 816 figure. Numbered R-1.9
because R-1.8 is already occupied by the L-1 intake-schema note (above); nothing is
renumbered and nothing above this line is edited.

**Why A8 was `NEEDS-DATA`.** R-1 could price a candidate in queries and in Toffoli gates
but had no bridge to `ev`: "no query/ev mix". The bridge is arithmetic. RFC 6234 §6.4
*defines* the round and the message schedule as fixed sums, so additions per compression
is not a modelling choice — it is a constant of the standard.

| block | term list (RFC 6234 §6.4) | additions |
|---|---|---|
| message schedule, `t = 16..79` | `W[t] = s1(W[t-2]) + W[t-7] + s0(W[t-15]) + W[t-16]` — 4 terms | 64 x 3 = **192** |
| round, 80x | `T1 = h + S1(e) + Ch + K[t] + W[t]` (5 terms) | 4 |
| | `T2 = S0(a) + Maj(a,b,c)` (2 terms) | 1 |
| | `e = d + T1` | 1 |
| | `a = T1 + T2` | 1 |
| | per round | 7, x80 = **560** |
| feedforward, once per compression | `H_i += a..h` | **8** |
| **core** (schedule + rounds) | 192 + 560 | **752** |
| **per compression** | 752 + 8 | **760** |

**The 816 is exactly attributable.** `816 = 64*4 + 80*7 + 0`: the four-term schedule sum
was charged four additions instead of three (+64) and the feedforward was omitted (-8),
for a net +56. `816 - 56 = 760`, with no residue.

**MAXDEPTH scaling law.** Work per candidate is `W(N) = 760 * N` additions in `N` message
blocks — `Theta(N)`, verified linear (`8192 * 760 = 6,225,920` per PBKDF2-HMAC-SHA512
invocation at A1's 2,048 x 4 blocks). A reversible/Clifford+T adder costs `kappa` times a
classical adder, `kappa` in `[2.5, 48]`, so `W_q(N) = kappa * 760 * N` under a
`MAXDEPTH = 2^40` cap: **the quantum circuit is also `Theta(N)` and 2.5x-48x more
expensive per unit of arithmetic than the classical one.** The Grover root applies to the
number of *distinct* candidates, not to the per-candidate arithmetic, and the depth cap
removes the parallelism that would otherwise amortise it. The exponent does not move;
A8's "mix" is a constant, not a free parameter.

**What is *not* derived here.** `kappa` in `[2.5, 48]` is circuit synthesis, not RFC 6234;
it is recorded as an assumption bracket. The 752/760 count itself is derived from the
standard's term lists and does not depend on it.

Reproduce: `PYTHONDONTWRITEBYTECODE=1 python3 lane_f/rfc6234_adders.py` -> 9/9, exit 0.

Terminal state after F-4:

```
AWAITING_ARTIFACT (4, 0, 19)   # closed 4 (G1-G4), needs_data 0, flips 19; A8 now CLOSED
```

### R-1.9.1 — avenue tally after A8 (R-1's own list, not the G1-G4 count)

| verdict | before F-4 | after F-4 | avenues |
|---|---|---|---|
| CLOSED (proof) | 9 | **10** | A1a, A1b, A2a, A3, A4, A5, A6, A7, A9, **A8** |
| OPEN-CHEAP | 1 | 1 | A2b (`positions_known`, the only adopted lever) |
| NEEDS-DATA | 1 | **0** | — |
| INERT | 1 | 1 | A10 |
| OPEN-EXPENSIVE | 0 | 0 | — |

The `(4, 0, 19)` tuple above is the G1-G4 stage axis and is unchanged by this pass;
A8 lives on R-1's avenue axis, where `NEEDS-DATA` is now empty.
