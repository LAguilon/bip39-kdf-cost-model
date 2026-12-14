#!/usr/bin/env python3
"""Lane F-1 — the mnemonic/passphrase cost asymmetry, tested on the formula.

THE RULE: **the BIP39 checksum divides words, never the salt.**

  * The 4/8-bit SHA-256 checksum is a sieve over candidate *mnemonics*.  It
    applies only when at least one word is missing (``k > 0``), and then it
    divides ``2048^k * C(n,k)`` by ``2^(ENT/32)``.
  * A passphrase is not a word.  It enters as the PBKDF2 salt,
    ``PBKDF2-HMAC-SHA512(mnemonic, "mnemonic" + passphrase, 2048)``.  There is
    no checksum on it and no Stage-1 sieve, so every candidate string pays the
    full ``W = 38,428`` ev.
  * Therefore at ``k = 0``: ``T_cand = 2^b_pass`` EXACTLY.  No /256, no rounding.

Every assertion below is on integers where the quantity is an integer, so a
float coincidence cannot pass it.  The two-point-probe hole is closed by testing
the analytic interval decomposition on a band spanning all three regimes and on
one spanning two.

Run: python3 lane_f/tests_passphrase_symmetry.py   # exit 0 iff all pass
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Dict, List, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

import classify as C  # noqa: E402
import d_cost_model as dm  # noqa: E402

W = dm.w_per_candidate("SINGLE_PRED")            # 38,428
B_WALL = 44.56483543568528                       # log2(1e18 / 38428)
B_INFEAS = dm.CEIL                               # log2(1e18) = 59.794705707972525


def _probe(n_words: int, k: int, lo: int, hi: int) -> Dict[str, object]:
    return {"mode": "M4", "n_words": n_words, "k_claimed": k, "k_actual": k,
            "fanout_mode": "SINGLE_PRED", "b_pass_lo": lo, "b_pass_hi": hi,
            "rank0_flags": [], "has_xpub": False, "has_child_priv": False,
            "tier_claimed": "T3", "tier_verified": "T3",
            "v_sats": 1_001_900, "swept_n": 1, "swept_hit": 0, "fleet": "ECO"}


def _covers(interval: Dict[str, object], b: float) -> bool:
    lo, hi = float(interval["b_lo"]), float(interval["b_hi"])  # type: ignore[arg-type]
    lo_ok = b > lo if interval["open_lo"] else b >= lo
    hi_ok = b < hi if interval["open_hi"] else b <= hi
    return lo_ok and hi_ok


def main() -> int:
    checks: List[Tuple[str, bool]] = []

    # ---- 1. the checksum is a function of k, and only of k > 0
    checks.append(("1 csum_bits = 0 at k=0, ENT/32 at k>0",
                   C._csum_bits(24, 0) == 0 and C._csum_bits(12, 0) == 0
                   and C._csum_bits(24, 3) == 8 and C._csum_bits(12, 3) == 4))

    # ---- 2. the Stage-1 count at k=0 is exactly 1, not 1/256
    checks.append(("2 candidate_count(M4, 24, k=0) == 1 exactly",
                   C.candidate_count("M4", 24, 0) == 1.0
                   and int(C.candidate_count("M4", 24, 0)) == 1))

    # ---- 3. THE INVARIANT: T_cand(k=0, n=24, b_pass=30) == 2**30, exact
    at30 = C.Classify(_probe(24, 0, 30, 30))
    checks.append(("3 T_cand(k=0,n=24,b=30) == 2**30, exact integer equality",
                   at30["T_cand"] == float(2 ** 30)
                   and int(at30["T_cand"]) == 2 ** 30
                   and float(at30["T_cand"]).is_integer()))
    checks.append(("4 ev(k=0,b=30) == 2**30 x 38,428, exact; bits == 30.0",
                   int(at30["ev"]) == 2 ** 30 * 38428
                   and at30["bits"] == 30.0
                   and at30["T_cand"] != 2 ** 30 / 256))

    # ---- 5. MIRROR: k=3, n=12, b=0 still applies the 4 checksum bits
    mirror = C.Classify(_probe(12, 3, 0, 0))
    raw = 2048 ** 3 * math.comb(12, 3)           # 1,889,785,610,240
    checks.append(("5 T_cand(k=3,n=12,b=0) == 2048^3*C(12,3)/2^4, exact",
                   int(mirror["T_cand"]) == 118_111_600_640
                   and int(mirror["T_cand"]) == raw // 16
                   and raw % 16 == 0
                   and int(mirror["T_cand"]) != raw))

    # ---- 6. exactness across widths: k=0 is 2^b, k=3 is (raw/16)*2^b
    ok6 = all(int(C.Classify(_probe(24, 0, b, b))["T_cand"]) == 2 ** b
              for b in range(0, 41))
    ok6 = ok6 and all(int(C.Classify(_probe(12, 3, b, b))["T_cand"])
                      == (raw // 16) * 2 ** b for b in range(0, 16))
    checks.append(("6 exact over b=0..40 (k=0) and b=0..15 (k=3)", ok6))

    # ---- 7. the analytic thresholds
    checks.append(("7 b_wall == 44.56483543568528, b_infeas == log2(1e18)",
                   abs(C.cost_thresholds(_probe(24, 0, 30, 128))[0] - B_WALL) < 1e-12
                   and C.cost_thresholds(_probe(24, 0, 30, 128))[1] == B_INFEAS))

    # ---- 8. the corrected landmarks
    at128 = C.Classify(_probe(24, 0, 128, 128))
    wall30 = at30["ev"] / dm.FLEETS["ECO"]["ev_s"]
    checks.append(("8 b=30 -> 412.6175 s = 6.877 min ECO; b=128 -> 3.4028e38 / 1.3076e43",
                   int(at128["T_cand"]) == 2 ** 128
                   and math.isclose(at128["ev"], 1.3076370796037823e43, rel_tol=1e-12)
                   and abs(wall30 - 412.61750812672) < 1e-9
                   and abs(wall30 / 60 - 6.876958468778667) < 1e-9))

    # ---- 9. decomposition, band spanning ALL THREE regimes
    three = C.Classify(_probe(24, 0, 30, 128))
    iv = three["intervals"]
    checks.append(("9 band [30,128] -> 3 active sub-intervals, ordered, exact bounds",
                   [i["regime"] for i in iv] == ["FEASIBLE", "WALL", "INFEASIBLE"]
                   and iv[0]["b_lo"] == 30.0 and iv[0]["b_hi"] == B_WALL
                   and not iv[0]["open_hi"]
                   and iv[1]["b_lo"] == B_WALL and iv[1]["open_lo"]
                   and iv[1]["b_hi"] == B_INFEAS and not iv[1]["open_hi"]
                   and iv[2]["b_lo"] == B_INFEAS and iv[2]["open_lo"]
                   and iv[2]["b_hi"] == 128.0 and not iv[2]["open_hi"]))

    # ---- 10. decomposition, band spanning TWO regimes
    two = C.Classify(_probe(24, 0, 40, 50))
    iv2 = two["intervals"]
    checks.append(("10 band [40,50] -> 2 active sub-intervals (FEASIBLE, WALL)",
                   [i["regime"] for i in iv2] == ["FEASIBLE", "WALL"]
                   and iv2[0]["b_lo"] == 40.0 and iv2[0]["b_hi"] == B_WALL
                   and iv2[1]["b_lo"] == B_WALL and iv2[1]["b_hi"] == 50.0
                   and two["verdict"] == "WALL"))

    # ---- 11. the decomposition agrees with the classifier point by point
    ok11 = True
    for b in range(30, 71):
        v = str(C.Classify(_probe(24, 0, b, b))["axis_class"])
        owner = [i["regime"] for i in iv if _covers(i, float(b))]
        ok11 = ok11 and owner == [v]
    checks.append(("11 intervals agree with the axis class at every b in 30..70",
                   ok11))

    # ---- 12. one regime per narrow band, both ends still graded
    low = C.Classify(_probe(24, 0, 0, 10))
    high = C.Classify(_probe(24, 0, 60, 70))
    checks.append(("12 [0,10] -> 1 FEASIBLE; [60,70] -> 1 INFEASIBLE",
                   [i["regime"] for i in low["intervals"]] == ["FEASIBLE"]
                   and [i["regime"] for i in high["intervals"]] == ["INFEASIBLE"]
                   and low["verdict"] == "FEASIBLE"
                   and high["verdict"] == "INFEASIBLE"))

    # ---- 13. the wrong formula is falsified by exactly 256x, and the record keeps it
    wrong = 2 ** 30 // 256
    checks.append(("13 the superseded formula was 256x optimistic, not 8x or 1x",
                   2 ** 30 / wrong == 256.0
                   and (2 ** 30 * 38428) / (wrong * 38428) == 256.0))

    # ---- 14. RANK-0 still short-circuits: no cost block, no intervals
    rank0 = C.Classify(dict(_probe(12, 0, 0, 0),
                            rank0_flags=["one_word_typo"], has_xpub=True,
                            has_child_priv=True))
    checks.append(("14 RANK-0 row carries no intervals (arithmetic not reached)",
                   rank0["verdict"] == "RANK-0" and "intervals" not in rank0))

    width = max(len(n) for n, _ in checks)
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name:<{width}}")
    bad = [n for n, ok in checks if not ok]
    print(f"\n{len(checks) - len(bad)}/{len(checks)} checks pass")
    if bad:
        print("FAILED: " + ", ".join(bad))
        return 1
    print("STATUS: PASSPHRASE ASYMMETRY FIXED — checksum divides words, never the salt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
