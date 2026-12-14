#!/usr/bin/env python3
"""C2 SPEC — independent verification of Q2. ZERO imports from solver_c2.

Recomputes, by different algorithms:
  V1  BIP39 bit-packing from raw entropy (bit-string method, not integer shifts)
  V2  the channel posterior P_i(w) from the evidence, for all 2048 words
  V3  normalisation sum_w P_i(w) = 1 per slot
  V4  the negative-binomial tail P(S <= K) by direct 4-fold pmf convolution
      (not the binomial-complement closed form the solver used)
  V5  stars-and-bars counts by direct nested enumeration for K <= 21
  V6  the hard-threshold m by direct evaluation of (1-rho^(m+1))^4
Falsifiers:
  F1  probe indices != independently packed indices            -> packing wrong
  F2  probe posterior != recomputed posterior (>1e-12)         -> channel wrong
  F3  sum P_i != 1                                             -> posterior unnormalised
  F4  K not the minimal k with P(S<=k) >= 0.9                  -> quantile wrong
  F5  gain arithmetic inconsistent                             -> table wrong
  F6  realistic-geometry gain > 1.0 (soft claims a win)        -> seed falsifier fires
Exit 0 iff all pass.
"""
from __future__ import annotations

import json
import math
import sys
from typing import Dict, List

RES = json.load(open("night_run/out/c2_result.json"))
FAIL: List[str] = []
N = 0


def ck(name: str, cond: bool, detail: str = "") -> None:
    global N
    N += 1
    if not cond:
        FAIL.append(f"{name}: {detail}")


ALPHA = "abcdefghijklmnopqrstuvwxyz"
CONF = {
    "a": "os", "b": "dpq", "c": "eo", "d": "bpq", "e": "co", "f": "t", "g": "qy",
    "h": "bn", "i": "lj", "j": "il", "k": "lx", "l": "ij", "m": "nw", "n": "mhu",
    "o": "ce", "p": "bdq", "q": "bdp", "r": "nm", "s": "az", "t": "fl",
    "u": "nv", "v": "uw", "w": "vm", "x": "ky", "y": "gx", "z": "s",
}


def wordlist(seed: int = 7) -> List[str]:
    import random
    rng = random.Random(seed)
    seen, out = set(), []
    while len(out) < 2048:
        w = "".join(rng.choice(ALPHA) for _ in range(4))
        if w not in seen:
            seen.add(w)
            out.append(w)
    return out


# ---------------------------------------------------------------- V1 packing
def pack_bits(ent: bytes) -> List[int]:
    """Independent BIP39 packing: explicit bit string, not integer shifts."""
    import hashlib
    bits = "".join(f"{b:08b}" for b in ent)
    cs = f"{hashlib.sha256(ent).digest()[0]:08b}"[:4]
    total = bits + cs
    assert len(total) == 132
    return [int(total[11 * i:11 * (i + 1)], 2) for i in range(12)]


probe = RES["part_a_realistic"]["probe"]
ent = bytes.fromhex(probe["entropy_hex"])
own = pack_bits(ent)
ck("F1.packing_matches", own == probe["truth"], f"{own[:3]}... vs {probe['truth'][:3]}...")
# and the packed tuple must pass an independently written checksum test
import hashlib
bits = 0
for i in probe["truth"]:
    bits = (bits << 11) | i
ck("F1b.checksum_selfconsistent",
   hashlib.sha256((bits >> 4).to_bytes(16, "big")).digest()[0] >> 4 == bits & 0xF,
   "packed truth fails its own checksum")

# ---------------------------------------------------------------- V2/V3 posterior
W = wordlist()
for slot, ev in probe["evidence"].items():
    evl = ev if isinstance(ev, list) else [ev[str(pos)] for pos in range(4)]
    post = {}
    for idx, w in enumerate(W):
        p = 1.0
        for pos in range(4):
            p *= evl[pos].get(w[pos], 0.0)
            if p == 0.0:
                break
        if p > 0.0:
            post[idx] = p
    z = sum(post.values())
    post = {i: v / z for i, v in post.items()}    # Bayes over the 2048-word vocabulary
    dumped = {int(i): p for p, i in probe["posteriors"][slot]}
    ck(f"F2.posterior_support_{slot}", set(post) == set(dumped),
       f"{len(post)} vs {len(dumped)}")
    worst = max((abs(post[i] - dumped[i]) for i in post if i in dumped), default=0.0)
    ck(f"F2b.posterior_values_{slot}", worst < 1e-12, f"max dev {worst:.2e}")
    ck(f"F3.normalised_{slot}", abs(sum(post.values()) - 1.0) < 1e-12,
       f"sum {sum(post.values()):.15f}")

# ---------------------------------------------------------------- V4/V5/V6 part B
B = RES["part_b_geometric"]


def pmf_conv_tail(rho: float, K: int) -> float:
    """P(sum of 4 geom(rho) <= K) by direct convolution of the pmf."""
    base = [(1 - rho) * rho ** r for r in range(K + 1)]
    acc = list(base)                     # 1-fold
    for _ in range(3):
        q = [0.0] * (K + 1)
        for i, a in enumerate(acc):
            if a:
                for j in range(K + 1 - i):
                    q[i + j] += a * base[j]
        acc = q
    return sum(acc)


def count_sum_le(K: int) -> int:
    c = 0
    for a in range(K + 1):
        for b in range(K + 1 - a):
            for d in range(K + 1 - a - b):
                c += (K + 1 - a - b - d)
    return c


for row in B["rows_90"]:
    rho, K = row["rho"], row["K"]
    ck(f"F4.minimal_K_{rho}", pmf_conv_tail(rho, K) >= 0.90 >
       (pmf_conv_tail(rho, K - 1) if K > 0 else 0.0),
       f"P(S<={K})={pmf_conv_tail(rho, K):.6f}")
    if K <= 21:
        ck(f"F5.stars_bars_{rho}", count_sum_le(K) == row["n_soft_tuples"],
           f"{count_sum_le(K)} vs {row['n_soft_tuples']}")
    m = row["hard_words_per_slot"] - 1
    ck(f"F6.hard_m_minimal_{rho}",
       (1 - rho ** (m + 1)) ** 4 >= 0.90 > (1 - rho ** m) ** 4,
       f"m={m}")
    ck(f"F5b.gain_arithmetic_{rho}",
       abs(row["gain"] - row["n_hard_tuples"] / row["n_soft_tuples"]) < 1e-12,
       "gain mismatch")
    ck(f"F5c.kdf_arithmetic_{rho}",
       abs(row["kdf_hard"] - row["n_hard_tuples"] / 16) < 1e-9, "kdf mismatch")

chk = B["check_rho0.7"]
ck("V7.mass_bracket", chk["mass_bracket_ok"], "enumerator rank outside (C(K+3,4), C(K+4,4)]")
ck("V7b.mass_monotone", chk["mass_nonincreasing"], "enumeration not non-increasing")

# ---------------------------------------------------------------- F6 falsifier
A = RES["part_a_realistic"]
ck("F6.realistic_gain_is_one", A["max_gain_90"] <= 1.0,
   f"soft claims {A['max_gain_90']}x on realistic geometry")
ck("F6b.realistic_support_tiny", A["support_max"] <= 3,
   f"support up to {A['support_max']} words/slot")
ck("F6c.truth_rank_one", all(r["hard_m90"] == 1 or r["hard_m90"] is None for r in A["rows"]),
   "a realistic trial needed m > 1")

print(f"checked={N} failed={len(FAIL)}")
for f in FAIL:
    print("FAIL " + f)
sys.exit(0 if not FAIL else 1)
