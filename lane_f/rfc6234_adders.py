#!/usr/bin/env python3
"""R-1 A8 — the SHA-512 adder census, derived from RFC 6234's own definitions.

WHY: R-1 graded A8 `NEEDS-DATA` because it had "no query/ev mix": the quantum cost of a
candidate was quoted in queries and Toffoli gates with no bridge to the `ev` axis.  The
bridge is arithmetic, not a paper: RFC 6234 §6.4 *defines* the round and the message
schedule as fixed sums, so the number of additions per compression is not a modelling
choice.  With it, every query has a fixed arithmetic price and the mix is closed.

THE COUNT, from the standard's own term lists (RFC 6234 §6.4.2 / §6.4.3):

  message schedule, t = 16..79  (64 words)
      W[t] = s1(W[t-2]) + W[t-7] + s0(W[t-15]) + W[t-16]    4 terms -> 3 adds
      64 * 3                                            = 192

  round, 80 times
      T1 = h + S1(e) + Ch(e,f,g) + K[t] + W[t]               5 terms -> 4 adds
      T2 = S0(a) + Maj(a,b,c)                                2 terms -> 1 add
      e  = d + T1                                            1 add
      a  = T1 + T2                                           1 add
      7 per round * 80                                  = 560

  feedforward, once per compression
      H_i += a..h                                            8 adds
                                                          =   8

  core (schedule + rounds)        192 + 560             = 752
  per compression (core + feedforward)                  = 760

  The superseded figure 816 = 64*4 + 80*7 + 0 decomposes exactly as
      +64  message schedule counted as four additions for a four-term sum
       -8  feedforward omitted
      ---
      +56  net, and 816 - 56 = 760.

WHAT IS NOT DERIVED HERE: a reversible/Clifford+T adder costs a multiple of a classical
adder's gates (the 2.5x-48x bracket).  That bracket is circuit synthesis, not RFC 6234;
it multiplies the 760 and does not change the exponent.  See LEDGER.md R-1.9.

Run: PYTHONDONTWRITEBYTECODE=1 python3 lane_f/rfc6234_adders.py   # exit 0 iff exact
"""
from __future__ import annotations

import sys
from typing import List, Tuple

CHECKS: List[Tuple[str, bool]] = []


def chk(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok)))
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   [{detail}]"))


# --- the standard's term lists, written out as sums -------------------------
def adds_for_sum(terms: int) -> int:
    """Additions needed to sum `terms` operands: exactly terms - 1, never terms."""
    return max(terms - 1, 0)


SCHEDULE_WORDS = 80 - 16          # t = 16..79
SCHEDULE_TERMS = 4                # W[t-2] + W[t-7] + W[t-15] + W[t-16]
ROUNDS = 80
T1_TERMS = 5                      # h + S1(e) + Ch + K[t] + W[t]
T2_TERMS = 2                      # S0(a) + Maj(a,b,c)
E_TERMS = 2                       # d + T1
A_TERMS = 2                       # T1 + T2
STATE_WORDS = 8                   # H_0..H_7 feedforward


def main() -> int:
    sched = SCHEDULE_WORDS * adds_for_sum(SCHEDULE_TERMS)
    per_round = (adds_for_sum(T1_TERMS) + adds_for_sum(T2_TERMS)
                 + adds_for_sum(E_TERMS) + adds_for_sum(A_TERMS))
    rounds = ROUNDS * per_round
    ff = STATE_WORDS
    core = sched + rounds
    total = core + ff

    chk("1 message schedule W[16..79]: 64 words x 3 = 192", sched == 192, str(sched))
    chk("2 rounds: 80 x 7 = 560 (4+1+1+1)", rounds == 560, str(rounds))
    chk("3 feedforward: 8 adds (H_0..H_7)", ff == 8, str(ff))
    chk("4 core = 192 + 560 = 752", core == 752, str(core))
    chk("5 per compression = 752 + 8 = 760", total == 760, str(total))

    # the superseded 816, decomposed exactly
    old = SCHEDULE_WORDS * SCHEDULE_TERMS + ROUNDS * 7 + 0
    chk("6 superseded 816 = 64*4 + 80*7 + 0", old == 816, str(old))
    delta_sched = SCHEDULE_WORDS * (SCHEDULE_TERMS - adds_for_sum(SCHEDULE_TERMS))  # +64
    delta_ff = ff                                                                   # -8
    chk("7 816 - 760 == (+64 schedule) - (8 feedforward)",
        old - total == delta_sched - delta_ff == 56,
        f"{old - total} vs {delta_sched - delta_ff}")

    # per-compression linearity: the whole A8 point
    blocks_per_hmac = 2048 * 4            # A1: 2048 iterations x (inner 2 + outer 2) blocks
    adds_per_hmac = blocks_per_hmac * total
    chk("8 work is Theta(N) in compressions: 8192 blocks x 760 = 6,225,920 adds",
        adds_per_hmac == 6_225_920, str(adds_per_hmac))
    chk("9 linear: doubling blocks doubles adds",
        (2 * blocks_per_hmac) * total == 2 * adds_per_hmac)

    print(f"\nschedule={sched}  rounds={rounds}  feedforward={ff}  "
          f"core={core}  per_compression={total}")
    print(f"per HMAC (8192 blocks) = {adds_per_hmac:,} additions")
    ok = all(c[1] for c in CHECKS)
    print(f"{sum(1 for c in CHECKS if c[1])}/{len(CHECKS)} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
