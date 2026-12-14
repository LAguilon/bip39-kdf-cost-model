#!/usr/bin/env python3
"""Lane F-2 — ``positions_known`` integration tests.

No network, no seed material, no ledger writes.  Every assertion is exact
integer arithmetic: the three reference counts are powers of two precisely so
that ``== 2**40`` is an equality test, not a tolerance check.

Covers:
  * exact-integer construction (pos_factor before the checksum division);
  * the three flipped reference cells;
  * FX-6 in BOTH evidence states (positive control: the gate is seen to close);
  * the F3 evidence gate (``has_slot_evidence``, ``word_dropped``, tier <= T2);
  * the ``m_slots`` window;
  * the ``Admit()`` k=4 rule.

Run: python3 lane_f/tests_positions_known.py   # exit 0 iff every check passes
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import admit as A  # noqa: E402
import classify as C  # noqa: E402

FAILS: List[Tuple[str, str]] = []
PASSES: List[str] = []


def check(name: str, fn: Callable[[], None]) -> None:
    try:
        fn()
    except AssertionError as exc:
        FAILS.append((name, str(exc)))
        print(f"FAIL  {name}\n      {exc}")
    except Exception as exc:  # noqa: BLE001
        FAILS.append((name, f"{type(exc).__name__}: {exc}"))
        print(f"ERROR {name}\n      {type(exc).__name__}: {exc}")
    else:
        PASSES.append(name)
        print(f"PASS  {name}")


def row(k: int, n: int, positions_known: bool = True,
        has_slot_evidence: bool = True, **kw: Any) -> Dict[str, Any]:
    """A complete, priceable row.  ``v_sats`` clears the 2.5x floor."""
    rec: Dict[str, Any] = {
        "mode": "M4", "n_words": n, "k_claimed": k, "k_actual": k,
        "fanout_mode": "SINGLE_PRED", "b_pass_lo": 0, "b_pass_hi": 0,
        "rank0_flags": [], "has_xpub": False, "has_child_priv": False,
        "tier_claimed": "T2", "tier_verified": "T2",
        "positions_known": positions_known,
        "has_slot_evidence": has_slot_evidence, "m_slots": n,
        "v_sats": 100_000_000, "swept_n": 1, "swept_hit": 0, "fleet": "ECO",
    }
    rec.update(kw)
    return rec


# ------------------------------------------------- 1. exact integer equality

def exact_powers_of_two() -> None:
    """The three targets, as int and as float, in exact equality."""
    t40 = C.Classify(row(4, 12))["T_cand_exact"]
    t36 = C.Classify(row(4, 24))["T_cand_exact"]
    t51 = C.Classify(row(5, 12))["T_cand_exact"]
    assert isinstance(t40, int) and isinstance(t36, int) and isinstance(t51, int)
    assert t40 == 2 ** 40 == 1_099_511_627_776, t40
    assert t36 == 2 ** 36 == 68_719_476_736, t36
    assert t51 == 2 ** 51 == 2_251_799_813_685_248, t51
    # the float view is exact too (2**40, 2**36, 2**51 are all representable)
    assert C.Classify(row(4, 12))["T_cand"] == 2 ** 40
    assert C.Classify(row(4, 24))["T_cand"] == 2 ** 36
    assert C.Classify(row(5, 12))["T_cand"] == 2 ** 51


def construction_order_is_exact() -> None:
    """pos_factor * (2048**k // 2**cs), with the division proven exact."""
    for n, cs in ((12, 4), (24, 8)):
        for k in range(1, 8):
            free = 2048 ** k
            assert free % (2 ** cs) == 0, (n, k)  # 2048 == 2**11
            want = C.pos_factor(n, k, False, None) * (free // (2 ** cs))
            got = C.exact_candidate_count("M4", n, k, False, None)
            assert isinstance(got, int) and got == want, (n, k, got, want)
            assert C.candidate_count("M4", n, k) == float(want)


def never_divided_out() -> None:
    """The binomial is a FACTOR, never a post-hoc divisor of a rounded count."""
    for n in (12, 24):
        for k in (2, 4, 5):
            c = C.exact_candidate_count("M4", n, k, False, None)
            p = C.exact_candidate_count("M4", n, k, True, None)
            assert c == math.comb(n, k) * p, (n, k)
            assert p == 2048 ** k // 2 ** C._csum_bits(n, k), (n, k)


def bijection_constants() -> None:
    """A2(a): 2**(11-CS) deterministic completions — 128 at 12w, 8 at 24w."""
    assert 2 ** (11 - 4) == 128
    assert 2 ** (11 - 8) == 8
    for n, cs in ((12, 4), (24, 8)):
        for k in (1, 2, 4):
            assert (2048 ** (k - 1) * 2 ** (11 - cs)
                    == 2048 ** k // 2 ** cs), (n, k)


# --------------------------------------------------------- 2. pos_factor / m_slots

def pos_factor_is_binomial_or_one() -> None:
    assert C.pos_factor(12, 4) == 495 == math.comb(12, 4)
    assert C.pos_factor(24, 4) == 10_626 == math.comb(24, 4)
    assert C.pos_factor(12, 4, True) == 1
    assert C.pos_factor(12, 0) == 1


def m_slots_window() -> None:
    assert C.pos_factor(12, 2, False, 6) == math.comb(6, 2) == 15
    assert C.pos_factor(12, 2, True, 6) == 1
    for bad in (1, 13):  # k=2 requires 2 <= m_slots <= 12
        try:
            C.pos_factor(12, 2, False, bad)
        except ValueError:
            continue
        raise AssertionError(f"m_slots={bad} should have raised")
    r = C.Classify(row(2, 12, positions_known=False, has_slot_evidence=False,
                      m_slots=6))
    assert r["T_cand_exact"] == 15 * (2048 ** 2 // 2 ** 4), r["T_cand_exact"]


# ------------------------------------------------------------ 3. evidence gate

def gate_closes_on_missing_evidence() -> None:
    r = C.Classify(row(4, 24, has_slot_evidence=False))
    assert r["positions_known"] is False, r["positions_known"]
    assert r["pos_factor"] == 10_626, r["pos_factor"]
    assert r["slot_evidence"] is False
    assert any("slot:positions-forced" in f for f in r["flags"]), r["flags"]


def gate_closes_on_word_dropped() -> None:
    r = C.Classify(row(4, 24, word_dropped=True))
    assert r["positions_known"] is False and r["pos_factor"] == 10_626, r
    r2 = C.Classify(row(4, 24, rank0_flags=["word_dropped"]))
    assert r2["pos_factor"] == 10_626, r2["pos_factor"]


def gate_closes_above_t2() -> None:
    r = C.Classify(row(4, 24, tier_claimed="T3", tier_verified="T3"))
    assert r["positions_known"] is False and r["pos_factor"] == 10_626, r


def gate_is_idempotent() -> None:
    r1 = C.Classify(row(4, 24))
    r2 = C.Classify(dict(row(4, 24), positions_known=True))
    assert r1["T_cand_exact"] == r2["T_cand_exact"] == 2 ** 36


# ------------------------------------------------------ 4. FX-6, both states

def fx6_positive() -> None:
    r = C.Classify(C._fx6(True))
    s = C.settle(C._fx6(True), r)
    assert r["pos_factor"] == 1, r["pos_factor"]
    assert r["T_cand_exact"] == 2 ** 36, r["T_cand_exact"]
    assert r["verdict"] == "FEASIBLE", r["verdict"]
    assert s["decision"] == "QUOTE", s["decision"]
    assert s["path"] == "S2" and s["tier"] == "T2"


def fx6_negative() -> None:
    r = C.Classify(C._fx6(False))
    s = C.settle(C._fx6(False), r)
    assert r["pos_factor"] == 10_626, r["pos_factor"]
    assert r["T_cand_exact"] == 10_626 * 2 ** 36 == 730_213_159_796_736, r["T_cand_exact"]
    assert r["verdict"] == "WALL", r["verdict"]
    assert s["decision"] == "ABORT", s["decision"]
    assert "energy" in s["reason"], s["reason"]


def fx6_pair_is_the_same_artifact() -> None:
    """One field differs; the count differs by exactly comb(24,4)."""
    p = C.Classify(C._fx6(True))
    n = C.Classify(C._fx6(False))
    assert n["T_cand_exact"] == math.comb(24, 4) * p["T_cand_exact"]
    assert p["ev"] * math.comb(24, 4) == n["ev"]
    assert p["verdict"] != n["verdict"]


# ------------------------------------------------- 5. the three flipped cells

def three_cells_flip() -> None:
    for k, n, before, after in ((4, 12, "WALL", "FEASIBLE"),
                                (4, 24, "WALL", "FEASIBLE"),
                                (5, 12, "INFEASIBLE", "WALL")):
        neg = C.Classify(row(k, n, positions_known=False, has_slot_evidence=False))
        pos = C.Classify(row(k, n))
        assert (neg["verdict"], pos["verdict"]) == (before, after), (k, n, neg, pos)


def checksum_advantage_16x() -> None:
    """k=4/24w: CS=8 vs CS=4 restores a 16x advantage at equal k."""
    t12 = C.Classify(row(4, 12))["T_cand_exact"]
    t24 = C.Classify(row(4, 24))["T_cand_exact"]
    assert t12 // t24 == 16, (t12, t24)


def hazard_counts() -> None:
    assert math.comb(12, 4) - 1 == 494
    assert math.comb(24, 4) - 1 == 10_625


def k5_wall_is_energy_not_space() -> None:
    r = C.Classify(row(5, 12))
    assert r["verdict"] == "WALL" and r["binding"] == "energy", r
    assert r["bits"] == 51.0 and r["bits"] < 59.7947, r["bits"]


# --------------------------------------------------------------- 6. Admit()

def admit_k4_with_both_flags() -> None:
    rec = dict(A.BASE, k_claimed=4, k_actual=4, positions_known=True,
               has_slot_evidence=True)
    r = A.Admit(rec, tracker=A.AdmissionTracker())
    assert r["decision"] == A.ADMIT, r
    assert r["positions_known"] is True


def admit_k4_without_evidence_defers() -> None:
    for kw in ({"positions_known": True, "has_slot_evidence": False},
               {"positions_known": False, "has_slot_evidence": True},
               {"positions_known": True},
               {}):
        rec = dict(A.BASE, k_claimed=4, k_actual=4, **kw)
        r = A.Admit(rec, tracker=A.AdmissionTracker())
        assert r["decision"] == A.DEFER, (kw, r)
        assert r["reason"] == "k_claimed>=4", r
        assert r["positions_known"] is False, r


def admit_k4_word_dropped_defers() -> None:
    rec = dict(A.BASE, k_claimed=4, k_actual=4, positions_known=True,
               has_slot_evidence=True, word_dropped=True)
    r = A.Admit(rec, tracker=A.AdmissionTracker())
    assert r["decision"] == A.DEFER and r["reason"] == "k_claimed>=4", r


def admit_k5_still_defers() -> None:
    rec = dict(A.BASE, k_claimed=5, k_actual=5, positions_known=True,
               has_slot_evidence=True)
    r = A.Admit(rec, tracker=A.AdmissionTracker())
    assert r["decision"] == A.DEFER and r["reason"] == "k_claimed>=4", r


def admit_k4_evidence_above_t2_defers() -> None:
    rec = dict(A.BASE, k_claimed=4, k_actual=4, positions_known=True,
               has_slot_evidence=True, tier_verified="T3",
               evidence={"target_address": "bc1q...", "matching_txid": "ab" * 32,
                         "utxo_live": True})
    r = A.Admit(rec, tracker=A.AdmissionTracker())
    assert r["decision"] == A.DEFER, r


def tracker_records_positions_known() -> None:
    t = A.AdmissionTracker()
    A.Admit(dict(A.BASE, engagement_id="P", k_claimed=4, k_actual=4,
                 positions_known=True, has_slot_evidence=True), tracker=t)
    assert t.status()["rows"][0]["positions_known"] is True, t.status()


def main() -> int:
    check("exact: T_cand == 2**40 / 2**36 / 2**51", exact_powers_of_two)
    check("exact: construction order, integer division", construction_order_is_exact)
    check("exact: comb is a factor, never a divisor", never_divided_out)
    check("A2(a): 2**(11-CS) = 128 (12w) / 8 (24w)", bijection_constants)
    check("pos_factor: comb(n,k) or 1", pos_factor_is_binomial_or_one)
    check("m_slots window: k <= m <= n", m_slots_window)
    check("gate closes: no slot evidence", gate_closes_on_missing_evidence)
    check("gate closes: word_dropped", gate_closes_on_word_dropped)
    check("gate closes: tier > T2", gate_closes_above_t2)
    check("gate idempotent on evidenced slots", gate_is_idempotent)
    check("FX-6 positive: QUOTE, pos_factor 1", fx6_positive)
    check("FX-6 negative: WALL, pos_factor 10626", fx6_negative)
    check("FX-6 pair: same artifact, x10626", fx6_pair_is_the_same_artifact)
    check("three reference cells flip", three_cells_flip)
    check("k=4/24w: restored 16x checksum advantage", checksum_advantage_16x)
    check("hazard: 494 / 10,625 omitted placements", hazard_counts)
    check("k=5/12w with slots: WALL(energy), 51 bits", k5_wall_is_energy_not_space)
    check("Admit: k=4 + both flags -> ADMIT", admit_k4_with_both_flags)
    check("Admit: k=4 without evidence -> DEFER", admit_k4_without_evidence_defers)
    check("Admit: k=4 word_dropped -> DEFER", admit_k4_word_dropped_defers)
    check("Admit: k=5 -> DEFER", admit_k5_still_defers)
    check("Admit: k=4 evidence above T2 -> DEFER", admit_k4_evidence_above_t2_defers)
    check("tracker records positions_known", tracker_records_positions_known)

    print(f"\n{len(PASSES)}/{len(PASSES) + len(FAILS)} checks pass")
    if FAILS:
        print("STATUS: FAIL")
        return 1
    print("STATUS: LANE F-2 PASS — positions_known exact, evidence gate closes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
