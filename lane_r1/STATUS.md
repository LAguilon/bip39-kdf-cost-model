# R-1 STATUS

STATUS: COMPLETE — 2026-12-13. Read-only. `lane_f/classify.py` and `lane_f/LEDGER.md`
unmodified (mtimes 18:49 / 18:52, before session start). `--check` exit 0 at end.

## Baseline
- `--check` exit 0; `44.5648` / `59.7947` at `lane_f/LEDGER.md` §F.12.2.
- Anchor b=44 recomputed through `Classify()`: T_cand 1.7592186e13, ev 6.760325e17,
  78.2445 d ECO, 24.4123 MWh, $1220.61. Matches briefing exactly → **not `[STALE]`**.

## Artifacts
| file | what | state |
|---|---|---|
| `a1_a2_measure.py` | A1 compression counts (FIPS 180-4 + RFC 2104/8018), A2 BIP39 enumeration | run, 74 s |
| `a4_cnf.py` | exact CNF gate/clause count + unit-propagation validation | run, 2.0 s |
| `a5_a10_analysis.py` | A1/A2 lever injection through `Classify()`, A3/A5/A6/A7/A8 | run |
| `REPORT.md` | master table + A1/A2 derivations + most surprising verdict | final |

## Verdict summary
- CLOSED (proof): A1a, A1b, A2a, A3, A4, A5, A6, A7, A9 — 9
- OPEN-CHEAP: A2b — 1 (the only adopted lever)
- NEEDS-DATA: A8 — 1
- INERT: A10 — 1
- OPEN-EXPENSIVE: 0

## Two corrections to the brief's own premises
1. **A1(a) does not equal H.** Exact hoisted count is 2c+2 = 4,098 (12w) / 4,100 (24w),
   not 4,096. H is optimistic by 2 compressions = 7.04e-4 bit. Immaterial to the
   verdict but it is a wrong invariant in the inherited delta.
2. **A7's falsifier is inverted.** `I(U_1..U_r ; DK) = H(DK) = 512 bits`, not 0:
   `DK = U_1 ^ ... ^ U_c` and `U_j = PRF(P, U_{j-1})`, so DK is a deterministic
   function of U_1. A7 is still CLOSED, but for a computational reason (one-way
   chain), not an information-theoretic one.

## Only adopted change
`Classify()`: add `positions_known: bool`; divide `candidate_count` by `comb(n,k)`
when true. Three cell flips (k=4/12w WALL→FEASIBLE, k=5/12w INFEASIBLE→WALL,
k=4/24w WALL→FEASIBLE). Not applied — this lane is read-only.
