"""R-1: A1/A2 lever injection through Classify(), plus A3/A5/A6/A7/A8 arithmetic.

Rule 4: every verdict below is produced by calling classify.Classify().  The
levers are injected at the exact point where the proposed change would live
(dm.w_per_candidate for A1, classify.candidate_count for A2b), never by
re-implementing the classifier.
"""
from __future__ import annotations

import json
import math
import sys
from typing import Dict, List

sys.path.insert(0, "../lane_f")
sys.path.insert(0, "../scripts")

import classify as C            # noqa: E402
import d_cost_model as dm       # noqa: E402

PROF = dm.PROFILES["ZEN4_LIBSECP"]
W_U = dm.units(dm.plus(dm.bip39_seed(hoisted=False), dm.v4_taptweak()), PROF)
W_H = dm.units(dm.plus(dm.bip39_seed(hoisted=True), dm.v4_taptweak()), PROF)
W_24_U = dm.units(dm.plus(dm.pbkdf2_sha512(2048, hoisted=False), dm.v4_taptweak()), PROF)


def row(k: int, n: int, b: int = 0, mode: str = "M4") -> Dict[str, object]:
    return dict(engagement_id=f"R1-k{k}-n{n}", mode=mode, n_words=n,
                k_actual=k, k_claimed=k, fanout_mode="SINGLE_PRED",
                b_pass_lo=b, b_pass_hi=b, rank0_flags=[],
                has_xpub=False, has_child_priv=False,
                tier_claimed="T2", tier_verified="T2",
                v_sats=100_000_000, swept_n=4, swept_hit=1, fleet="ECO",
                c_kdf_ns=None, mem_bytes=None)


ORIG_W = dm.w_per_candidate
ORIG_CC = C.candidate_count


def with_w(w_val: float):
    dm.w_per_candidate = lambda mode: w_val if mode == "SINGLE_PRED" else 10 * w_val


def with_positions_known(on: bool):
    def cc(mode, n, k):
        v = ORIG_CC(mode, n, k)
        return v / math.comb(n, k) if (on and k > 0) else v
    C.candidate_count = cc


def restore():
    dm.w_per_candidate = ORIG_W
    C.candidate_count = ORIG_CC


def sweep() -> List[Dict[str, object]]:
    out = []
    combos = [("baseline", False, W_U), ("A1", False, W_H),
              ("A2b", True, W_U), ("A1+A2b", True, W_H)]
    for tag, pk, w in combos:
        with_w(w)
        with_positions_known(pk)
        for k, n in ((3, 12), (4, 12), (5, 12), (4, 24)):
            r = C.Classify(row(k, n))
            out.append({"arm": tag, "k": k, "n": n, "W": w,
                        "T_cand": r["T_cand"], "bits": r["bits"], "ev": r["ev"],
                        "verdict": r["verdict"], "binding": r["binding"],
                        "days_eco": r["wall_eco"] / 86400,
                        "mwh": r["mwh"]})
    restore()
    return out


def a1_bits() -> Dict[str, object]:
    return {"W_baseline": W_U, "W_hoisted": W_H,
            "ratio": W_U / W_H, "bits_gained": math.log2(W_U / W_H),
            "kdf_share_of_W": (W_U - 1564.0) / W_U,
            "derivation_units": 1564.0}


def a3_priors() -> List[Dict[str, object]]:
    n, cs = 12, 4
    return [
        {"prior": "1-word substitution (position known)",
         "rank": n * 2047 / 2 ** cs, "note": "== F3 R0.Y one_word_typo (1535.25)"},
        {"prior": "adjacent transposition (1 pair)",
         "rank": (n - 1) / 2 ** cs, "note": "subset of F3 R0.S word_shuffled"},
        {"prior": "contiguous k-word drop, k=4",
         "rank": 1.0 * 2048 ** 4 / 2 ** cs,
         "note": "9 position sets vs C(12,4)=495 -> 55x; subsumed by A2b"},
        {"prior": "repeated-word slip (one word doubled)",
         "rank": (n - 1) / 2 ** cs, "note": "rank 11, no F3 flag"},
        {"prior": "prefix confusion (first 4 letters)",
         "rank": 0.0, "note": "BIP39 wordlists are 4-letter prefix unique"},
    ]


def a5_fanin(m: int) -> Dict[str, object]:
    ns_hard = 3 * (380 + 50)
    ns_nonhard = 2 * (380 + 50 + 15000)
    ns_tail = 15000 + 130 + 2 * 40 + 15000 + 200
    full = m * (ns_hard + ns_nonhard + ns_tail)
    amort = ns_hard + m * (ns_nonhard + ns_tail)
    return {"m": m, "T_cand_delta_pct": 0.0, "kdf_delta_pct": 0.0,
            "derivation_full_ns": full, "derivation_amortised_ns": amort,
            "derivation_saving_pct": 100 * (1 - amort / full),
            "W_saving_pct": 100 * (1 - amort / full) * 1564.0 / W_U}


def a6_tmto() -> Dict[str, object]:
    out = {}
    for b in (30, 40, 44, 50):
        out[b] = {"seed_table_bytes": 2.0 ** b * 64,
                  "breakeven_bytes": 2.0 ** b * 8,
                  "over_by_x": 8.0}
    return out


def a7_info() -> Dict[str, object]:
    return {"H_DK_bits": 512,
            "I_U1_to_Ur__DK_bits": 512,
            "reason": "DK = U_1 ^ ... ^ U_c and U_j = PRF(P,U_{j-1}), so DK is a "
                      "deterministic function of U_1; I(U_1..U_r;DK)=H(DK).",
            "extractable_speedup": 0.0,
            "why": "recovering DK from U_r still costs c-r one-way iterations"}


def a8_grover() -> Dict[str, object]:
    toff_per_add = 127          # 2n-1 ripple-carry Toffoli per 64-bit add
    adds_per_comp = 7 * 80 + 4 * 64   # 7 adds/round x 80 + 4 adds x 64 schedule words
    toff_per_comp = adds_per_comp * toff_per_add
    comps = 4096                # hoisted PBKDF2, 2 per iteration
    toff_per_oracle = toff_per_comp * comps
    out = {}
    for bits in (44, 50):
        q = math.pi / 4 * 2 ** (bits / 2)
        out[bits] = {"grover_queries": q,
                     "toffoli_per_oracle": toff_per_oracle,
                     "total_toffoli": q * toff_per_oracle,
                     "t_depth_at_1_per_layer": q * toff_per_oracle}
    out["model"] = {"toffoli_per_64bit_add": toff_per_add,
                    "adds_per_compression": adds_per_comp,
                    "comps_per_candidate": comps}
    return out


if __name__ == "__main__":
    res = {"A1": a1_bits(), "verdict_sweep": sweep(),
           "A3": a3_priors(), "A5_m1000": a5_fanin(1000),
           "A6": a6_tmto(), "A7": a7_info(), "A8": a8_grover()}
    print(json.dumps(res, indent=1, default=str))
    open("a5_a10_result.json", "w").write(json.dumps(res, indent=1, default=str))
