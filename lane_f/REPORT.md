# 09C-2b — Lane F report (delta applied)

**One decision per artifact, five times. 23/23 invariants; 09C-2 untouched (`--check` exit 0).**
`Screen()` is `Classify()` over `{RANK-0 | FEASIBLE | FEASIBLE-EXPENSIVE | WALL | INFEASIBLE}`;
RANK-0 returns before arithmetic; a verdict is not a permission. Supersedes my first draft's T1+L2
'custody moment' framing.

## Five fixtures

| fx | verdict | T_cand | ev | wall ECO 13 kW / SPOT 130 kW | MWh (H) | tier | path | decision |
|---|---|---|---|---|---|---|---|---|
| FX-1 xpub + child priv | RANK-0 | 1 | 0 | 0 / 0 | 0 | T1 | S2 | **COLLAPSE** R0.1 |
| FX-2 3 of 12, 1.0 BTC | FEASIBLE | 1.18e11 | 4.54e15 | 12.6 h / 1.3 h | 0.164 | T1 | S1 | **QUOTE** 5,000,000 sats |
| FX-3 3 of 12, 0.02 BTC, T0 challenged | FEASIBLE-EXPENSIVE | 1.18e11 | 4.54e16 | 5.3 d / 12.6 h | 1.639 | T2 | S2 | **ABORT** margin 1.22x |
| FX-4 claims k=3, has k=4 | WALL | 5.44e14 | 2.09e19 | 6.63 yr / 242 d | 755 | T2 | S2 | **ABORT** energy |
| FX-5 5 of 12 | INFEASIBLE | 1.78e18 | 6.85e22 | 21,715 yr / 2,172 yr | 2.5e6 | T3 | S4 | **ABORT** space 60.63 |

`(H)` = `J_per_ev` is `[HEURISTIC-ESTIMATE, uncalibrated]`; `energy == wall x power` is a
construction identity, not a calibration — consistency, not real joules.

## F3 — flag order

Canonical order, stop at first hit. FX-1's flags arrive unordered; the resolver stops at
`xpub_plus_child`, never reaching `word_shuffled` / `one_word_typo`. A rank-2 flag winning would have
returned 1,535 candidates, not T=1. **k is counted, not accepted:** FX-4
was quoted at the claimed k=3 (FEASIBLE, 12.6 h) and carries k=4 (WALL, 755 MWh). L1 removes
750 of 38,428 units/candidate — 2.0% — leaving 20.5x the budget.

## Settlement — MUTUAL DERIVE

T1+L2 is badged **`MUTUAL DERIVE`**: client and recoverer derive from identical inputs, so the
asymmetry is education, not capability; the rule is sequencing.

- **S-R3a (primary):** a pre-signed 2-of-2 destination — one client key, one recoverer key —
  exists **before** derivation. The sweep lands in 2-of-2 and the split is co-signed:
  unilateral sweep impossible, race **removed**.
- **S-R3b:** unsophisticated client, or 2-of-2 declined → S2 default.
- **S-R3c:** sophisticated client declines both and runs the arithmetic itself → S1 + badge +
  first-mover disclosure ("both parties derive; escrow removes the race").
- **Never S3:** derivation precedes any deposit, so forward-first cannot exist there. A
  witnessed session is an optional belt, never the rule.

Elsewhere: S1/S3 need T0/T1; T2 → S2; T3/T4 → S4.

## Pricing layer

**SPOT re-derived.** 400 W × 1 h = 0.4 kWh; $0.25 / 0.4 kWh = $0.625/kWh = **$625/MWh**,
replacing $19.23/MWh. The frozen axis bills one part-hour per 1e11 units: a
13 kW part at 1.3e-7 J/ev, not 400 W (3.08e9 ev/s). Both cannot hold. Frozen files
untouched: reported, not patched (needs 09C-3). SPOT is 12.5x dearer per MWh than ECO: 10x
throughput is not 10x economy.

**F4 viability floor.** `margin >= 2.5 ⇔ v_sats >= 2.5 × fleet_cost / fee_rate`. At 500 bps that
is 50x fleet cost: k=4/12w SINGLE_PRED needs **$1,888,138 ECO** and **$23,601,721 SPOT**. Both
brief figures matched within 0.1%.

**`FULL_FANOUT` retired at k ≥ 4.** At k=4 the SINGLE_PRED cell is already 20.1x over budget;
the mode multiplies ev by 10 and cannot turn a WALL into anything else. The row is graded at
SINGLE_PRED and the request recorded as `fanout:retired(k>=4)`.

## Fee arithmetic, FX-2

fee_sats = 0.05 × 1e8 = 5,000,000, i.e. $5,000 at $100k/BTC. Cost 0.164 MWh × $50 = $8.20 →
margin **610x**, clears 2.5. Floor: btc_usd ≥ **$410**. On SPOT the same row costs $102.44 and
margins 48.8x — both axes reported, gate on the declared one.

## Refused to model

No signing, broadcast or custody operation; every path is a shape. No legal opinion, no
jurisdiction claim. No market claim: 500 bps, $100k/BTC, $0.25/part-hr are PROVISIONAL. No
prior, no reconnaissance, no template inventory. No sixth verdict: FEASIBLE-EXPENSIVE is
unreachable on compute (k=3 FEASIBLE, k=4 WALL), so it is defined on margin.
