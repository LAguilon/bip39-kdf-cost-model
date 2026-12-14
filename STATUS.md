# STATUS — 09_kdf_cost_model

STATUS: **FROZEN** — pass 09C-3 (SPOT repricing), 2026-12-13

09 is closed. The freeze is mechanical: `scripts/tables.md` and `scripts/params.json` are
generated only, and `python3 scripts/d_cost_model.py --check` must exit 0. See `COST_MODEL.md` §9.

| Deliverable | File | State |
|---|---|---|
| Layer 1 / Layer 2 refactor | `scripts/d_cost_model.py` | frozen — exact `Fraction` counts + 2 hardware profiles |
| D1 sharing graph + amortisation | `COST_MODEL.md` §1 | frozen — K* = 45.72, K >= 46; eps surface pinned at 3 points (§1.5) |
| D2 verification monotonicity | `COST_MODEL.md` §2 | frozen — "strict and strong" for both profiles |
| D3 parameter census + bit boundary | `COST_MODEL.md` §3 | frozen — `H`/`U` columns, M4 block at §3.3 |
| D4 quantitative falsifiers | `COST_MODEL.md` §4 | frozen — F1–F11, one per D5 screen, co-located in code |
| D5 screening function | `COST_MODEL.md` §5 | frozen — six-flag rank-0 set, `Screen()`, both-fleet ladder |
| Energy constant + fleet power | `COST_MODEL.md` §5.5, `scripts/params.json` | frozen — 1.3e-7 J/ev `[HEURISTIC-ESTIMATE, uncalibrated]`, ECO 13 kW @ $50/MWh, SPOT 130 kW @ $625/MWh |
| Fan-out modes | `COST_MODEL.md` §5.5 | frozen — `fanout_mode` declared per row, SINGLE_PRED / FULL_FANOUT |
| Passphrase field | `COST_MODEL.md` §5.5 | frozen — `b_pass` mandatory, 2^b re-opening, never RANK-0 |
| Determinism + pins | `scripts/d_cost_model.py --determinism` | frozen — T1–T3 byte-identical, N1 must fail |
| Reconciliation log | `COST_MODEL.md` §8 | frozen — R1–R8 + R9 energy + R10 fan-out + R11 determinism |
| Freeze / changelog rule | `COST_MODEL.md` §9 | frozen |
| Generated tables | `scripts/tables.md` | frozen — generated only, `--check` enforced |

## Reproduce / verify

```
python3 scripts/d_cost_model.py               # all tables to stdout
python3 scripts/d_cost_model.py --md          # regenerate scripts/tables.md
python3 scripts/d_cost_model.py --params      # regenerate scripts/params.json
python3 scripts/d_cost_model.py --determinism # T1-T3 + N1
python3 scripts/d_cost_model.py --check       # exit 0 iff everything agrees
```

Last verified: `--check` exit 0 on the clean tree; one-byte edit in `tables.md` -> exit 1
(`DRIFT`); restore -> exit 0. Determinism: 4/4 (T1 repeat, T2 key order, T3 row order,
N1 negative control). `assertions()`: 39/39.

## CHANGELOG

Rule: **bump before edit.** Prepend an entry here, then edit. No edit without a prior bump;
no bump without an edit. Every landing edit must leave `--check` at 0 and `assertions()` green.

| pass | date | change |
|---|---|---|
| 09C-3 | 2026-12-13 | SPOT repricing only: **$19.23 -> $625/MWh (x32.5)**. Derivation: `n_gpus = 130.0 kW / 0.400 kW = 325`; `325 x $0.25/part-hr = $81.25/h`; `130 kW = 0.13 MWh/h`; `$81.25 / 0.13 = $625/MWh`. The old axis billed one part-hour per `1e11` units (10 parts for a 1e12 ev/s fleet = 13 kW/part), which no 400 W part can draw. **No other axis moved:** ECO stays energy-only at `$0.05/kWh = $50/MWh` (`n_gpus = 32.5` is a power-bookkeeping count, never multiplied by a part-hour rate; ECO has no rental line), `J_per_ev` unchanged at 1.3e-7, all class bands unchanged, every ECO dollar cell byte-identical. `J_per_ev` tagged `[HEURISTIC-ESTIMATE, uncalibrated]` with the construction-identity note in §5.5.1. `params.json` pass -> `09C-3`, adds derived `n_gpus` / `usd_per_mwh` per fleet; unused `GPU_UNITS` removed. |
| 09C-2 | 2026-12-13 | model corrections: energy constant 3.0e-9 -> 1.3e-7 J/ev (43.3x, all $ recomputed), per-profile fleet power (ECO 13 kW / SPOT 130 kW), `fanout_mode` per row (SINGLE_PRED vs FULL_FANOUT), mandatory `b_pass`, order-invariance determinism (T1–T3 + N1), STATUS removed from its own hash set |
| 09C-1 | 2026-12-13 | freeze pins recorded (tables.md, COST_MODEL.md); no content change |
| 09C | 2026-12-13 | final closure: two-stage anchor (U primary / H delta), levers L1/L2, both-fleet ladder, R5 K* correction, six-flag rank-0 set, `--check` freeze |
| 09B | 2026-12-13 | reconciliation pass R1–R8; two-layer refactor; `c_mulg` fixed-base correction |
| 09A | 2026-12-13 | initial model |

## Open items

None. No target material used or required: `v_sats`, `swept`, `has_xpub`, `has_child_priv` are
parameters/booleans only. Out of scope for 09C-2 and not built: intake sheets, possession tiers,
quoting, fee/margin logic, sweep screen.

Untouched as instructed: 05, 06, 07, 08, `lean_statement/`, `experiments/`.

## Freeze pins (09C-3)

`STATUS.md` is deliberately **not** in its own hash set. The marker is the sha256 of the four
`(path, sha256)` pairs above, so any artifact edit invalidates the block without a
self-reference.

<!-- PINS:BEGIN -->
| artifact | sha256 |
|---|---|
| `scripts/d_cost_model.py` | `a2e451e0ae624b7ab34073def5abf340b4ace211582e0adb6721ef50128beef6` |
| `COST_MODEL.md` | `2017737c77d5bbf03054f46e393ddbb8a8e90840e8c785f3c9e7c58423458a97` |
| `scripts/tables.md` | `dd53e9531cefb806aa9b6f8094428ed1c80bb6134e2059c06167417ae86af1e8` |
| `scripts/params.json` | `d1e03cddfd4185d672dad5a1dc5bd708e171005dd5e9fdb0ee9add4911f8967c` |
<!-- STATUS-PIN: aef05ed9a4c3b12e4ad48d196bb2569d8092d6efeec4ee4f92c6d3346e1b8b2c -->
<!-- PINS:END -->

Re-verify: `sha256sum scripts/d_cost_model.py COST_MODEL.md scripts/tables.md scripts/params.json`
must match the table above, and `python3 scripts/d_cost_model.py --check` must exit 0.
