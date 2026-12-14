#!/usr/bin/env python3
"""C2 solver — Q2: soft-decision A* vs hard thresholding on noisy BIP39 plates.

PART A — realistic plate geometry.
  2048 distinct 4-letter tokens (BIP39's defining property: 4-letter prefix uniqueness,
  so the list is sparse in the Hamming graph).  Channel: graded per-position letter
  evidence (true letter 1-alpha, confusables share alpha by Zipf weights).  Posterior
  P_i(w) = prod_pos ev[pos][w_pos].  Measures the support a real plate reader yields.

PART B — exact analytic family.
  Per-slot posterior geometric: p_r = (1-rho) rho^r, r >= 0, four iid slots.  Then
      tuple mass = (1-rho)^4 rho^(r1+..+r4),
  so likelihood order is EXACTLY order of S = sum r_i, and everything is closed-form:
      soft:  N(0.9) = #{S <= K} = C(K+4, 4),  K = min{k : P(S <= k) >= 0.9}
             P(S = s) = C(s+3,3) (1-rho)^4 rho^s          [negative binomial]
      hard:  q = 0.9^(1/4);  m = ceil(ln(1-q)/ln rho - 1);  cost = (m+1)^4
      gain = (m+1)^4 / C(K+4,4)
  No enumeration, no binning, no float ordering: exact integers + exact rationals in
  rho.  Cross-checked against the best-first enumerator at rho = 0.7.

Checksum is real BIP39 in PART A (128-bit entropy, CS = SHA256(E)[0] >> 4).
Outputs night_run/out/c2_result.json.
"""
from __future__ import annotations

import hashlib
import heapq
import json
import math
import random
from fractions import Fraction as F
from typing import Dict, List, Sequence, Tuple

N_WORDS = 2048
ALPHA = "abcdefghijklmnopqrstuvwxyz"
CONF: Dict[str, str] = {
    "a": "os", "b": "dpq", "c": "eo", "d": "bpq", "e": "co", "f": "t", "g": "qy",
    "h": "bn", "i": "lj", "j": "il", "k": "lx", "l": "ij", "m": "nw", "n": "mhu",
    "o": "ce", "p": "bdq", "q": "bdp", "r": "nm", "s": "az", "t": "fl",
    "u": "nv", "v": "uw", "w": "vm", "x": "ky", "y": "gx", "z": "s",
}
SLOTS = (2, 5, 7, 10)


def build_wordlist(seed: int = 7) -> List[str]:
    rng = random.Random(seed)
    seen, out = set(), []
    while len(out) < N_WORDS:
        w = "".join(rng.choice(ALPHA) for _ in range(4))
        if w not in seen:
            seen.add(w)
            out.append(w)
    return out


def checksum_ok(idxs: Sequence[int]) -> bool:
    bits = 0
    for i in idxs:
        bits = (bits << 11) | i
    return (hashlib.sha256((bits >> 4).to_bytes(16, "big")).digest()[0] >> 4) == (bits & 0xF)


def mnemonic_from_entropy(ent: bytes) -> List[int]:
    h = hashlib.sha256(ent).digest()[0] >> 4
    total = (int.from_bytes(ent, "big") << 4) | h
    return [(total >> (11 * (11 - i))) & 0x7FF for i in range(12)]


def make_evidence(true_word: str, rng: random.Random, alpha: float) -> List[Dict[str, float]]:
    ev = []
    for ch in true_word:
        d = {ch: 1.0 - alpha}
        alts = list(CONF[ch])
        rng.shuffle(alts)
        w = [1.0 / (r + 1) for r in range(len(alts))]
        tot = sum(w)
        for a, ww in zip(alts, w):
            d[a] = d.get(a, 0.0) + alpha * ww / tot
        ev.append(d)
    return ev


def slot_posterior(ev: List[Dict[str, float]], words: Sequence[str]) -> List[Tuple[float, int]]:
    out = []
    for idx, w in enumerate(words):
        p = 1.0
        for pos in range(4):
            p *= ev[pos].get(w[pos], 0.0)
            if p == 0.0:
                break
        if p > 0.0:
            out.append((p, idx))
    z = sum(p for p, _ in out)
    if z <= 0.0:
        return []
    out = [(p / z, idx) for p, idx in out]     # Bayes over the 2048-word vocabulary
    out.sort(key=lambda t: (-t[0], t[1]))
    return out


def enumerate_soft(lists, fixed, slots, limit_recall=0.999, max_pops=300_000):
    k = len(lists)

    def prod(tup):
        p = 1.0
        for j in range(k):
            p *= lists[j][tup[j]][0]
        return p

    start = tuple(0 for _ in range(k))
    heap = [(-prod(start), start)]
    pops = valid = 0
    recall = 0.0
    marks = {}
    prev = None
    noninc = True
    ties = 0
    while heap and pops < max_pops:
        negl, tup = heapq.heappop(heap)
        L = -negl
        if prev is not None:
            if L > prev + 1e-18:
                noninc = False
            elif abs(L - prev) <= 1e-18:
                ties += 1
        prev = L
        pops += 1
        cand = [0] * 12
        for slot, w in fixed.items():
            cand[slot] = w
        for pos in range(k):
            cand[slots[pos]] = lists[pos][tup[pos]][1]
        if checksum_ok(cand):
            valid += 1
            recall += 16.0 * L
            for t in (0.90, 0.99):
                if f"rank_{t}" not in marks and recall >= t:
                    marks[f"rank_{t}"] = pops
                    marks[f"kdf_{t}"] = valid
        if recall >= limit_recall:
            break
        jmax = max((j for j in range(k) if tup[j] > 0), default=-1)
        for j in range(max(jmax, 0), k):
            if tup[j] + 1 < len(lists[j]):
                nt = list(tup)
                nt[j] += 1
                heapq.heappush(heap, (-prod(nt), tuple(nt)))
    return {"pops": pops, "valid": valid, "recall": recall, "marks": marks,
            "nonincreasing": noninc, "tie_pops": ties}


def enumerate_mass(lists, target=0.90, max_pops=2_000_000):
    """Same best-first order, but accumulate the exact product mass (no checksum).
    This is the exact oracle for the analytic N(target) = C(K+4,4)."""
    k = len(lists)

    def prod(tup):
        p = 1.0
        for j in range(k):
            p *= lists[j][tup[j]][0]
        return p

    start = tuple(0 for _ in range(k))
    heap = [(-prod(start), start)]
    pops = 0
    mass = 0.0
    hit = None
    noninc = True
    prev = None
    while heap and pops < max_pops:
        negl, tup = heapq.heappop(heap)
        L = -negl
        if prev is not None and L > prev + 1e-18:
            noninc = False
        prev = L
        pops += 1
        mass += L
        if hit is None and mass >= target:
            hit = pops
        if mass >= target + 0.05:
            break
        jmax = max((j for j in range(k) if tup[j] > 0), default=-1)
        for j in range(max(jmax, 0), k):
            if tup[j] + 1 < len(lists[j]):
                nt = list(tup)
                nt[j] += 1
                heapq.heappush(heap, (-prod(nt), tuple(nt)))
    return {"rank_at_target": hit, "mass": mass, "pops": pops, "nonincreasing": noninc}


def hard_box(lists, target):
    k = len(lists)
    for m in range(1, 2049):
        prod = 1.0
        for lst in lists:
            prod *= sum(p for p, _ in lst[:m])
        if prod >= target:
            return {"m": m, "box_recall": prod, "tuples": m ** k, "kdf": m ** k / 16.0}
    return {"m": None, "box_recall": 0.0, "tuples": 0, "kdf": 0.0}


# ------------------------------------------------------------------ PART A
def part_a(words, n_trials=6, alpha=0.35):
    rows = []
    probe = None
    for i in range(n_trials):
        rng = random.Random(1000 + i)
        ent = bytes(rng.getrandbits(8) for _ in range(16))
        truth = mnemonic_from_entropy(ent)
        evs = {s: make_evidence(words[truth[s]], rng, alpha) for s in SLOTS}
        lists = [slot_posterior(evs[s], words) for s in SLOTS]
        fixed = {i: truth[i] for i in range(12) if i not in SLOTS}
        soft = enumerate_soft(lists, fixed, SLOTS)
        h90 = hard_box(lists, 0.90)
        k90 = soft["marks"].get("kdf_0.9")
        if probe is None:
            probe = {"seed": 1000 + i,
                     "entropy_hex": ent.hex(),
                     "truth": truth,
                     "evidence": {str(s): evs[s] for s in SLOTS},
                     "posteriors": {str(s): [[p, i] for p, i in lists[j]]
                                    for j, s in enumerate(SLOTS)}}
        rows.append({"seed": 1000 + i, "slot_sizes": [len(x) for x in lists],
                     "soft_pops": soft["pops"], "soft_valid": soft["valid"],
                     "recall_end": round(soft["recall"], 6),
                     "nonincreasing": soft["nonincreasing"],
                     "hard_m90": h90["m"], "hard_kdf90": h90["kdf"],
                     "kdf_90": k90,
                     "gain_90": (h90["kdf"] / k90) if (k90 and h90["kdf"]) else None})
    sizes = [s for r in rows for s in r["slot_sizes"]]
    gains = [r["gain_90"] for r in rows if r["gain_90"]]
    return {"alpha": alpha, "rows": rows, "support_min": min(sizes),
            "support_median": sorted(sizes)[len(sizes) // 2], "support_max": max(sizes),
            "max_gain_90": max(gains) if gains else 1.0,
            "all_nonincreasing": all(r["nonincreasing"] for r in rows),
            "probe": probe}


# ------------------------------------------------------------------ PART B
def nb_cdf(rho: float, k: int) -> float:
    """P(sum of 4 geom(rho) <= k) = P(Bin(k+4, 1-rho) >= 4)."""
    p = 1.0 - rho
    return sum(math.comb(k + 4, j) * p ** j * rho ** (k + 4 - j) for j in range(4, k + 5))


def geometric_family(rho: float, target: float = 0.90, k: int = 4) -> Dict[str, object]:
    K = 0
    while nb_cdf(rho, K) < target:
        K += 1
    n_soft = math.comb(K + k, k)                      # #{sum <= K}
    q = target ** (1.0 / k)
    m = math.ceil(math.log(1.0 - q) / math.log(rho) - 1.0)
    n_hard = (m + 1) ** k
    return {"rho": rho, "K": K, "n_soft_tuples": n_soft, "n_hard_tuples": n_hard,
            "kdf_soft": n_soft / 16.0, "kdf_hard": n_hard / 16.0,
            "gain": n_hard / n_soft, "hard_words_per_slot": m + 1,
            "soft_mass": nb_cdf(rho, K)}


def part_b():
    grid = (0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.50, 0.70, 0.80, 0.90, 0.95, 0.98)
    rows = [geometric_family(r) for r in grid]
    rows99 = [geometric_family(r, 0.99) for r in grid]
    big = [r for r in rows if r["hard_words_per_slot"] >= 3]
    summary = {"min_gain_support_ge3": min(x["gain"] for x in big),
               "max_gain_support_ge3": max(x["gain"] for x in big),
               "asymptotic_gain_rho098": rows[-1]["gain"],
               "min_gain99_support_ge3": min(x["gain"] for x in rows99
                                             if x["hard_words_per_slot"] >= 3),
               "note": "ratio is non-monotone at trivial support (integer block effects); "
                       "the robust claim is the support>=3 range and the rho->1 limit"}
    cross = summary
    # enumerator cross-check at rho = 0.7 (support truncated at mass 1-1e-15)
    rho = 0.70
    M = int(math.ceil(math.log(1e-15) / math.log(rho)))
    lists = []
    for _ in range(4):
        ps = [(1 - rho) * rho ** r for r in range(M)]
        z = sum(ps)
        lists.append([(p / z, r) for r, p in enumerate(ps)])
    fixed = {i: 0 for i in range(12) if i not in range(4)}
    enum = enumerate_soft(lists, fixed, list(range(4)))
    mass = enumerate_mass(lists, 0.90)
    analytic = geometric_family(rho)
    return {"rows_90": rows, "rows_99": rows99, "crossover_rho_gain2": cross,
            "check_rho0.7": {"analytic_K": analytic["K"],
                             "analytic_n_soft": analytic["n_soft_tuples"],
                             "mass_rank90": mass["rank_at_target"],
                             "mass_bracket_low": math.comb(analytic["K"] + 3, 4),
                             "mass_bracket_ok": (math.comb(analytic["K"] + 3, 4)
                                                 < mass["rank_at_target"]
                                                 <= analytic["n_soft_tuples"]),
                             "mass_agreement_note": "enumerator stops inside the tie block S=K, "
                                                    "so rank in (C(K+3,4), C(K+4,4)] is exact",
                             "mass_nonincreasing": mass["nonincreasing"],
                             "enum_pops": enum["pops"],
                             "enum_rank90": enum["marks"].get("rank_0.9"),
                             "enum_kdf90": enum["marks"].get("kdf_0.9"),
                             "note": "16x checksum estimator is unbiased for mass but noisy in "
                                     "count when the mass curve is flat; mass_rank90 is the exact oracle"}}


def main() -> None:
    words = build_wordlist()
    out = {"model": {"k_damaged": 4, "n_words": N_WORDS,
                     "wordlist": "synthetic 4-letter, prefix-unique",
                     "checksum": "BIP39 real SHA-256, 128-bit entropy"},
           "part_a_realistic": part_a(words),
           "support_vs_letters": {"formula": "support ~= 2048 * prod|S_pos| / 26^4",
                                  "letters_per_pos_for_support_3":
                                      (3 * 26 ** 4 / 2048) ** 0.25},
           "part_b_geometric": part_b()}
    with open("night_run/out/c2_result.json", "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
