#!/usr/bin/env python3
"""C3 solver — Q3: close R-1 A8 with an exact reversible gate count and a MAXDEPTH analysis.

Everything here is DERIVED from FIPS 180-4 + a declared adder model.  No literature
numbers are copied.  The quantum column is kept in its own units (Toffoli / T / depth);
it is never added to classical ev.

Gate model (declared):
  * 64-bit addition: Cuccaro/CDKM ripple-carry, 2n-1 Toffoli for n = 64 -> 127.
  * Ch = 1 Toffoli, Maj = 2 Toffoli per round; Sigma/sigma are XOR+rotate -> 0 Toffoli.
  * Toffoli = 7 T gates (no-ancilla decomposition), T-depth 3.
  * T-depth of an addition: 127 * 3 if ripple (carry chain serial).
    Critical path per round: T1 chain is 4 additions deep, then a_new is 1 more -> 5.

Outputs night_run/out/c3_result.json.
"""
from __future__ import annotations

import json
import math
from fractions import Fraction as F
from typing import Dict, List

N_BITS = 64
ROUNDS = 80
SCHED_WORDS = 64          # W_16..W_79
SCHED_ADDS_PER_WORD = 3
ADDS_T1 = 4               # h + Sigma1 + Ch + K + W
ADDS_T2 = 1               # Sigma0 + Maj
ADDS_E = 1                # d + T1
ADDS_A = 1                # T1 + T2
TOFF_ADDER = 2 * N_BITS - 1        # 127
TOFF_ROUND_FUNCS = 1 + 2           # Ch + Maj
T_PER_TOFFOLI = 7
TDEPTH_PER_TOFFOLI = 3
CRITICAL_ADDS_PER_ROUND = 5        # 4 in the T1 chain, then a_new


def gate_counts() -> Dict[str, object]:
    adds_round = ADDS_T1 + ADDS_T2 + ADDS_E + ADDS_A
    adds_sched = SCHED_WORDS * SCHED_ADDS_PER_WORD
    adds_total = ROUNDS * adds_round + adds_sched
    toff_add = adds_total * TOFF_ADDER
    toff_func = ROUNDS * TOFF_ROUND_FUNCS
    toff_comp = toff_add + toff_func
    tdepth_round = CRITICAL_ADDS_PER_ROUND * TOFF_ADDER * TDEPTH_PER_TOFFOLI \
        + TOFF_ROUND_FUNCS * TDEPTH_PER_TOFFOLI
    tdepth_comp = ROUNDS * tdepth_round
    comps = 4098                     # hoisted: 2c+2 with c = 2048
    return {
        "adds_per_round": adds_round, "adds_schedule": adds_sched,
        "adds_per_compression": adds_total,
        "toffoli_from_adds": toff_add, "toffoli_from_funcs": toff_func,
        "toffoli_per_compression": toff_comp,
        "toffoli_per_candidate": toff_comp * comps,
        "t_per_candidate": toff_comp * comps * T_PER_TOFFOLI,
        "tdepth_per_round": tdepth_round, "tdepth_per_compression": tdepth_comp,
        "tdepth_per_candidate": tdepth_comp * comps,
        "tdepth_per_candidate_lookahead": comps * ROUNDS * (
            CRITICAL_ADDS_PER_ROUND * 6 * TDEPTH_PER_TOFFOLI + TOFF_ROUND_FUNCS * TDEPTH_PER_TOFFOLI),
        "compressions": comps,
    }


def grover(N: float, t_oracle: float, d_oracle: float, machines: int = 1) -> Dict[str, float]:
    iters = (math.pi / 4) * math.sqrt(N / machines)
    return {"N": N, "machines": machines, "iterations": iters,
            "depth": iters * d_oracle, "work_t": iters * t_oracle * machines}


def machines_to_fit(N: float, d_oracle: float, maxdepth_bits: int) -> int:
    md = 2.0 ** maxdepth_bits
    need = N * (math.pi * d_oracle / (4 * md)) ** 2
    return max(1, math.ceil(need))


def main() -> None:
    g = gate_counts()
    T_OR = g["t_per_candidate"]
    D_LOOK = g["tdepth_per_candidate_lookahead"]
    D_RIP = g["tdepth_per_candidate"]

    # classical reference (frozen model 09C-3): W per candidate, A = candidate count
    W = 20005.0
    rows: List[Dict[str, object]] = []
    for k, A_bits in ((0, 0), (4, 40)):
        for b in (0, 44, 50, 60):
            N = 2.0 ** (A_bits + b)
            for label, D in (("lookahead", D_LOOK), ("ripple", D_RIP)):
                s1 = grover(N, T_OR, D, 1)
                s_star = machines_to_fit(N, D, 40)
                s40 = grover(N, T_OR, D, s_star)
                rows.append({
                    "k": k, "b": b, "depth_model": label, "N_bits": A_bits + b,
                    "N": N, "grover_iters_S1": s1["iterations"],
                    "depth_S1": s1["depth"], "fits_MAXDEPTH_2^40_S1": s1["depth"] <= 2.0 ** 40,
                    "S_star_for_2^40": s_star,
                    "depth_at_S_star": s40["depth"],
                    "work_t_at_S_star": s40["work_t"],
                    "classical_ev": N * W,
                    "work_ratio_classical_over_quantum": (N * W) / s40["work_t"],
                })

    # break-even MAXDEPTH at which quantum overtakes the classical space ceiling
    CEIL = 59.7947
    be = {}
    for label, D in (("lookahead", D_LOOK), ("ripple", D_RIP)):
        # b_quantum_max = 2*(MD - log2(pi D/4)); set equal to CEIL
        be[label] = CEIL / 2 + math.log2(math.pi * D / 4)

    # parallel-Grover algebra: depth ~ S^-1/2, work ~ S^+1/2 (exact)
    par = []
    for S in (1, 16, 225, 4096):
        s = grover(2.0 ** 44, T_OR, D_LOOK, S)
        par.append({"S": S, "depth": s["depth"], "work_t": s["work_t"],
                    "depth_vs_S1": s["depth"] / grover(2.0 ** 44, T_OR, D_LOOK, 1)["depth"],
                    "work_vs_S1": s["work_t"] / grover(2.0 ** 44, T_OR, D_LOOK, 1)["work_t"]})

    out = {"gate_model": {"toffoli_per_add": TOFF_ADDER, "t_per_toffoli": T_PER_TOFFOLI,
                          "tdepth_per_toffoli": TDEPTH_PER_TOFFOLI,
                          "critical_adds_per_round": CRITICAL_ADDS_PER_ROUND},
           "counts": g, "rows": rows, "break_even_maxdepth_bits": be,
           "classical_ceiling_bits": CEIL, "parallel": par,
           "note": "quantum units (Toffoli/T/depth) are never mixed with classical ev"}
    with open("night_run/out/c3_result.json", "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))
    print("ROWS")
    for r in rows:
        print(f"  k={r['k']} b={r['b']:2d} {r['depth_model']:9s} N=2^{r['N_bits']:3.0f} "
              f"iters={r['grover_iters_S1']:.3e} D_S1={r['depth_S1']:.3e} "
              f"fits40={r['fits_MAXDEPTH_2^40_S1']} S*={r['S_star_for_2^40']:6d} "
              f"work*={r['work_t_at_S_star']:.3e} cls={r['classical_ev']:.3e} "
              f"ratio={r['work_ratio_classical_over_quantum']:.3f}")


if __name__ == "__main__":
    main()
