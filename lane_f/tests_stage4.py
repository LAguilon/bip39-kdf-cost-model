#!/usr/bin/env python3
"""Stage 4 contract tests — the F1-REAL-001 D-DIAG row.

Run: python3 lane_f/tests_stage4.py   # exit 0 iff every check passes
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

import classify as C  # noqa: E402
import stage4 as S  # noqa: E402


def main() -> int:
    row = S.build_row()
    again = S.build_row()
    checks = []

    checks.append(("1 admission is ADMIT", row["admission"] == "ADMIT"))
    checks.append(("2 verdict INFEASIBLE on the space bound",
                   row["verdict"] == "INFEASIBLE" and row["binding"] == "space"))
    checks.append(("3 decision ABORT(space)",
                   row["decision"] == "ABORT" and "space" in row["reason"]))
    checks.append(("4 band straddles: FEASIBLE low, INFEASIBLE high",
                   row["band"] == [30, 128] and row["band_straddle"]
                   and row["band_lo_verdict"] == "FEASIBLE"
                   and row["band_hi_verdict"] == "INFEASIBLE"))
    checks.append(("5 graded end is 2^128 candidates / 128 bits",
                   row["T_cand"] == 2.0 ** 128
                   and math.isclose(row["T_cand"], 2.0 ** 128, rel_tol=1e-12)
                   and row["bits"] == 128.0))
    checks.append(("6 T in evals == T_cand x W",
                   math.isclose(row["T_evals"], row["T_cand"] * row["W"],
                                rel_tol=1e-12)))
    checks.append(("7 MWh == wall x power, ECO 13 kW and SPOT 130 kW",
                   math.isclose(row["mwh"], row["wall_eco"] * 13.0 / 3.6e6,
                                rel_tol=1e-12)
                   and math.isclose(row["mwh"], row["wall_spot"] * 130.0 / 3.6e6,
                                    rel_tol=1e-12)))
    checks.append(("8 both fleet walls carried, ECO 10x slower",
                   row["wall_eco"] > row["wall_spot"]
                   and math.isclose(row["wall_eco"] / row["wall_spot"], 10.0,
                                    rel_tol=1e-12)))

    # analytic boundaries agree with the classifier on either side
    def cls_at(b: int) -> str:
        probe = {"mode": "M4", "n_words": 24, "k_actual": 0,
                 "fanout_mode": "SINGLE_PRED", "rank0_flags": [],
                 "has_xpub": False, "has_child_priv": False,
                 "tier_claimed": "T3", "tier_verified": "T3",
                 "v_sats": 1_001_900, "swept_n": 1, "swept_hit": 0, "fleet": "ECO",
                 "b_pass_lo": 30, "b_pass_hi": b}
        return str(C.Classify(probe)["verdict"])

    checks.append(("9 three regimes, two crossovers, all three sub-intervals emitted",
                   [r["regime"] for r in row["regimes"]]
                   == ["FEASIBLE", "WALL", "INFEASIBLE"]
                   and 30 < S.B_ENERGY < S.B_SPACE < 128
                   and cls_at(44) == "FEASIBLE" and cls_at(45) == "WALL"
                   and cls_at(59) == "WALL" and cls_at(60) == "INFEASIBLE"
                   and [i["regime"] for i in row["intervals"]]
                   == ["FEASIBLE", "WALL", "INFEASIBLE"]
                   and row["b_wall"] == S.B_ENERGY
                   and row["b_infeas"] == S.B_SPACE))
    checks.append(("10 crossover 1 at 44.5648 passphrase bits / 2.60e13 candidates",
                   abs(S.B_ENERGY - 44.56483543568528) < 1e-9
                   and math.isclose(S.T_AT_ENERGY, 2.0 ** 44.56483543568528,
                                    rel_tol=1e-12)))
    checks.append(("11 crossover 2 at 59.7947 passphrase bits / 1.00e18 candidates",
                   abs(S.B_SPACE - 59.794705707972525) < 1e-9
                   and math.isclose(S.T_AT_SPACE, 1e18, rel_tol=1e-12)))

    checks.append(("12 D-DIAG only, no stamp, no fee",
                   row["delivery"] == ["D-DIAG"] and row["stamp"] is None
                   and row["fee_sats"] is None))
    checks.append(("13 no destination/recheck/chain-write field",
                   not any(k in row for k in
                           ("destination", "recheck", "chain_write",
                            "broadcast", "signed_tx"))))
    checks.append(("14 tier T3 and path S4 carried, path is not an address",
                   row["tier"] == "T3" and row["path"] == "S4"
                   and row["path_name"] == "ENGAGEMENT"))
    checks.append(("15 v_sats is a parameter, UTXO is a dated observation",
                   row["v_sats_parameter"] == 1_001_900.0
                   and row["utxo_observation"]["sats"] == 1_001_900
                   and row["utxo_observation"]["checked_at"] == "2026-12-13"
                   and "blockstream" in row["utxo_observation"]["source"]
                   and "not a balance assertion" in row["utxo_observation"]["kind"]))
    checks.append(("16 k=0, SINGLE_PRED, no rank-0 flag",
                   row["k_actual"] == 0 and row["fanout_mode"] == "SINGLE_PRED"
                   and C.first_hit(json.loads(S.SOURCE.read_text())[0]["rank0_flags"])
                   is None))
    checks.append(("17 deterministic across two builds", row == again))

    try:
        S._fanout_guard({"fanout_mode": "FULL_FANOUT", "k_actual": 4})
        refused = False
    except ValueError:
        refused = True
    checks.append(("18 FULL_FANOUT at k>=4 is refused at the Stage 4 boundary",
                   refused))

    ledger = json.loads((HERE / "ledger.json").read_text())
    text = (HERE / "LEDGER.md").read_text()
    checks.append(("19 ledger.json holds 5 fixtures + this row",
                   len(ledger) == 6
                   and [r.get("id") for r in ledger[:5]]
                   == ["FX-1", "FX-2", "FX-3", "FX-4", "FX-5"]
                   and ledger[-1]["id"] == "F1-REAL-001"))
    checks.append(("20 LEDGER.md carries section F.12 and the row",
                   "## F.12 Stage 4" in text and "F1-REAL-001" in text
                   and "D-DIAG only" in text))

    width = max(len(n) for n, _ in checks)
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name:<{width}}")
    bad = [n for n, ok in checks if not ok]
    print(f"\n{len(checks) - len(bad)}/{len(checks)} checks pass")
    if bad:
        print("FAILED: " + ", ".join(bad))
        return 1
    print("STATUS: STAGE 4 CONTRACT PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
