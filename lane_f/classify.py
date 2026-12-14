#!/usr/bin/env python3
"""Lane F — classification, evidence tier, settlement path, one decision per artifact.

Read-only over 09C-2.  Imports ``scripts/d_cost_model.py`` for the frozen
arithmetic (Layer 1 counts, Layer 2 profiles, fleet powers, energy identity)
and never writes to it.  No pins, no freeze: Lane F is a ledger.

The key is the authority.  No third party approves a spend.  Whoever holds the
key spends it, so everything here is commercial, not cryptographic.  There is
no authorisation gate: there is an EVIDENCE TIER (which prices risk) and a
SETTLEMENT PATH (which is about payment).  ``Classify()`` classifies work and
never decides to spend; a verdict is not a permission.

Run:  python3 lane_f/classify.py            # ledger to stdout
      python3 lane_f/classify.py --write    # write lane_f/LEDGER.md + ledger.json
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # never drop a .pyc into the frozen scripts/

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import d_cost_model as dm  # noqa: E402  (frozen 09C-2 arithmetic, read-only)

# ------------------------------------------------------------------ vocabulary

TIERS: Tuple[str, ...] = ("T0", "T1", "T2", "T3", "T4")
PATHS: Dict[str, str] = {
    "S1": "DIRECT",
    "S2": "ESCROW-2OF2",
    "S3": "FORWARD-FIRST",
    "S4": "ENGAGEMENT",
}
VERDICT_SET: Tuple[str, ...] = (
    "RANK-0", "FEASIBLE", "FEASIBLE-EXPENSIVE", "WALL", "INFEASIBLE",
)
# severity: a band is graded at its worse end
SEVERITY: Dict[str, int] = {
    "RANK-0": 0, "FEASIBLE": 1, "FEASIBLE-EXPENSIVE": 2, "WALL": 3, "INFEASIBLE": 4,
}
DECISION_FORMS: Tuple[str, ...] = ("COLLAPSE", "QUOTE", "ABORT")
DELIVERY: Tuple[str, ...] = ("D-DIAG", "D-SETTLE")

# §5.1 flag order.  Stop at the first hit.  Strongest-first: an exact collapse
# must never be pre-empted by a rank-2 reduction.
FLAG_ORDER: Tuple[str, ...] = (
    "path_mismatch", "wrong_tool", "xpub_plus_child",
    "word_extra", "word_shuffled", "one_word_typo",
)
EXACT_FLAGS = ("path_mismatch", "wrong_tool")

MISSING = None  # one sentinel.  MISSING is never guessed, never defaulted.

# declared parameters.  PROVISIONAL: placeholders, no market claim.
FEE_RATE_BPS_DEFAULT = 500.0     # 5.00 %, provisional
BTC_USD_DEFAULT = 100_000.0      # provisional, never hard-coded into a table
MARGIN_FLOOR = 2.5               # fee_usd / cost_usd, over fleet cost
S3_V_SATS_MAX = 1_000_000.0      # forward-first band, provisional (0.01 BTC)

# --- post-run delta: quoting-layer pricing (Lane F only; 09C-2 stays frozen) ---
SPOT_GPU_W = 400.0                       # one rented part
SPOT_USD_PER_GPU_HR = 0.25               # the rate actually paid
SPOT_KWH_PER_GPU_HR = SPOT_GPU_W / 1e3   # 0.4 kWh per part-hour
SPOT_USD_PER_KWH = SPOT_USD_PER_GPU_HR / SPOT_KWH_PER_GPU_HR   # $0.625/kWh
SPOT_USD_PER_MWH = SPOT_USD_PER_KWH * 1e3                     # $625/MWh
T1_L2_BADGE = "MUTUAL DERIVE"
FANOUT_K_MAX = 3                         # FULL_FANOUT retired at k >= 4

J_PER_EV_TAG = "[HEURISTIC-ESTIMATE, uncalibrated]"


class Incomplete(Exception):
    """A field the binding path actually reads is MISSING."""

    def __init__(self, field: str) -> None:
        super().__init__(f"MISSING: {field}")
        self.field = field
# ------------------------------------------------------------------ arithmetic

def _ck_bits(n_words: int) -> int:
    return (128 if n_words == 12 else 256) // 32


def _csum_bits(n_words: int, k: int) -> int:
    """BIP39 checksum bits — they divide the MISSING-WORD space, and only that.

    RULE: **the checksum divides words, never the salt.**

    The 4/8-bit SHA-256 checksum of BIP39 is a sieve over candidate *mnemonics*:
    it applies only when at least one word is missing (``k > 0``).  A passphrase
    is not a word and carries no checksum: it enters as the PBKDF2 salt,
    ``PBKDF2-HMAC-SHA512(mnemonic, "mnemonic" + passphrase, 2048)``.  There is no
    Stage-1 sieve on the salt, so every candidate string pays the full
    ``W`` units/candidate and at ``k == 0``, ``T_cand = 2^b_pass`` exactly.
    Hence ``csum_bits = 0`` whenever ``k == 0`` — no /256, no rounding.
    """
    return 0 if k == 0 else _ck_bits(n_words)


SLOT_TIERS: Tuple[str, ...] = ("T0", "T1", "T2")

# F-3 G1(c).  The placement universe is not one number, it is a topology.
#   INDEXED     1              the k damaged slots are numbered
#   CONTIGUOUS  n-k+1          the k damaged slots are one adjacent run
#   WINDOW      C(m_slots, k)  the k damaged slots lie inside m_slots slots
#   SCATTERED   C(n, k)        nothing is known about placement
# Every topology collapses to 1 at k == 0: there is exactly one way to place
# zero missing words.  ``n-k+1`` at k=0 would be 25, which is the count of
# length-1 windows, not of placements of nothing.
SLOT_TOPOLOGIES: Tuple[str, ...] = ("INDEXED", "CONTIGUOUS", "WINDOW", "SCATTERED")


def slot_evidence_present(row: Dict[str, object]) -> bool:
    """Is slot knowledge an EVIDENCED artifact property, or a client assertion?

    ``positions_known`` is **not** a client assertion (unlike ``b_pass``, which is
    mental recollection and can only be evidenced indirectly).  Slot knowledge is
    a property of the *artifact*: either the intake holds a numbered slot grid or
    an indexed partial representation (``has_slot_evidence is True`` at tier
    ``<= T2``), or it holds ``n - k`` unindexed words and no placement at all.
    The distinction matters because the hazard is one-sided: see
    ``pos_factor`` and LEDGER Appendix R-1.
    """
    if row.get("word_dropped") is True:
        return False
    if "word_dropped" in (row.get("rank0_flags") or ()):
        return False
    if row.get("has_slot_evidence") is not True:
        return False
    tier = row.get("tier_verified", row.get("tier_claimed", MISSING))
    if tier is not MISSING and tier is not None and tier not in SLOT_TIERS:
        return False
    return True


def normalize_slots(row: Dict[str, object]) -> Dict[str, object]:
    """F3 evidence gate, applied BEFORE any arithmetic.

    If ``positions_known`` is claimed without slot evidence, it is forced to
    False so ``pos_factor == comb(n, k)``.  A gate that is never seen to close is
    not a gate: tests_positions_known.py constructs FX-6 in both states and shows
    ``pos_factor`` 1 -> 10,626 with the verdict flipping QUOTE -> WALL.
    """
    if row.get("positions_known", False) is not True:
        return row
    if slot_evidence_present(row):
        return row
    out = dict(row)
    out["positions_known"] = False
    out["slot_demoted"] = True
    return out


def pos_factor(n_words: int, k: int, positions_known: bool = False,
               m_slots: Optional[int] = None,
               slot_topology: Optional[str] = None) -> int:
    """The placement factor, in EXACT integer arithmetic.  Never divided out.

    ``positions_known=False`` -> ``comb(n, k)``: the k unknown words may sit in
    any k of the n slots.  ``positions_known=True`` -> 1: the slots are fixed by
    the artifact, so there is nothing to choose.  ``m_slots`` (default ``n``)
    narrows the placement universe when the intake knows which ``m_slots`` slots
    the artifact could have come from; it requires ``k <= m_slots <= n``.

    ``slot_topology`` (F-3) states the placement universe directly and, when
    given, overrides ``positions_known``: INDEXED 1, CONTIGUOUS n-k+1, WINDOW
    C(m_slots,k), SCATTERED C(n,k).  At ``k == 0`` every topology is 1 — the
    empty placement is unique — so no topology can leak a factor into the
    passphrase-only axis.
    """
    m = n_words if m_slots is None else int(m_slots)
    if not (0 <= k <= m <= n_words):
        raise ValueError(
            f"slot window requires 0 <= k <= m_slots <= n_words, got "
            f"k={k}, m_slots={m}, n_words={n_words}")
    if slot_topology is not None:
        if slot_topology not in SLOT_TOPOLOGIES:
            raise ValueError(f"unknown slot_topology {slot_topology!r}")
        # A numbered grid fixes placement absolutely, so positions_known wins
        # over a weaker topology statement; at k == 0 every topology is 1.
        if positions_known or k == 0:
            return 1
        if slot_topology == "INDEXED":
            return 1
        if slot_topology == "CONTIGUOUS":
            return n_words - k + 1
        if slot_topology == "WINDOW":
            return math.comb(m, k)
        return math.comb(n_words, k)
    return 1 if positions_known else math.comb(m, k)


def exact_candidate_count(mode: str, n_words: int, k: int,
                          positions_known: bool = False,
                          m_slots: Optional[int] = None,
                          slot_topology: Optional[str] = None) -> int:
    """Stage-1 post-checksum count as an **int**.  M4 only; else exactly 1.

    Construction order is fixed: ``pos_factor`` is computed first, as an integer,
    and only then multiplied by ``2048**k // 2**csum_bits``.  ``2048 == 2**11``,
    so the division is exact for every k >= 1 (``csum_bits`` is 4 at 12 words and
    8 at 24 words); no float appears anywhere in the chain.

    Why the count is exact and not binomial: A2(a)'s final-word bijection.  With
    one unknown word left, its 11 checksum-carrying low bits are fixed by the
    other words plus the target checksum, so exactly ``2**(11 - CS)`` completions
    of that word survive — **128 at n=12 (CS=4)** and **8 at n=24 (CS=8)**.  The
    other ``k-1`` unknown words are free (2048 each), hence
    ``2048**(k-1) * 2**(11-CS) == 2048**k // 2**CS`` exactly.
    """
    if mode != "M4":
        return 1
    cs = _csum_bits(n_words, k)
    if k == 0:
        return 1
    free = 2048 ** k
    if cs and free % (2 ** cs) != 0:  # unreachable: 2048 == 2**11
        raise AssertionError("checksum division is not exact")
    return pos_factor(n_words, k, positions_known, m_slots, slot_topology) * (
        free // (2 ** cs))


def candidate_count(mode: str, n_words: int, k: int,
                    positions_known: bool = False,
                    m_slots: Optional[int] = None,
                    slot_topology: Optional[str] = None) -> float:
    """Float view of ``exact_candidate_count``.  The int is built first."""
    return float(exact_candidate_count(mode, n_words, k, positions_known,
                                       m_slots, slot_topology))


def cost_thresholds(row: Dict[str, object]) -> Tuple[float, float]:
    """The two analytic passphrase-width boundaries, in bits of ``b_pass``.

    With ``A = candidate_count(mode, n, k)`` (``T_cand = A * 2^b``):

      * ``b_wall   = log2(EVM_BUDGET / (A * W))``  — above it ``ev > 1e18``;
      * ``b_infeas = CEIL - log2(A)``              — above it ``bits > CEIL``.

    At k=0, SINGLE_PRED: ``A = 1``, ``W = 38,428``, so ``b_wall = 44.5648`` and
    ``b_infeas = 59.7947``.
    """
    A = candidate_count(
        str(row["mode"]), int(row["n_words"]),  # type: ignore[arg-type]
        int(row["k_actual"]),  # type: ignore[arg-type]
        positions_known=row.get("positions_known", False) is True,
        m_slots=row.get("m_slots", None),  # type: ignore[arg-type]
        slot_topology=row.get("slot_topology", None))  # type: ignore[arg-type]
    W = dm.w_per_candidate(str(row["fanout_mode"]))
    b_wall = math.log2(dm.EVM_BUDGET / (A * W))
    b_infeas = dm.CEIL - math.log2(A)
    return b_wall, b_infeas


def regime_intervals(row: Dict[str, object], lo: int, hi: int) -> List[Dict[str, object]]:
    """Decompose the band [lo, hi] against the three regimes, analytically.

    A two-point probe sees only the ends and can miss an interior plateau.  This
    intersects ``[lo, hi]`` with ``(-inf, b_wall]``, ``(b_wall, b_infeas]`` and
    ``(b_infeas, +inf)`` and returns only the non-empty pieces, in order.  The
    decision is still graded conservatively at ``hi``; this is disclosure, not a
    relaxation of the collapse rule.

    Degenerate bands are handled first, by the *same* convention the three sets use
    at their own boundaries (``b_wall`` in FEASIBLE, ``b_infeas`` in WALL), so that
    ``len(regime_intervals(row, b, b)) == 1`` for every ``b``.  The interval algebra
    below is strictly positive-length only: with ``lo < hi`` a single-point
    intersection can only be a boundary point, and a boundary point belongs to the
    regime that *closes* there, which is the branch that already emitted it.  F4.1
    (P1) is the test that this holds for all 129 integer points of [0, 128].
    """
    b_wall, b_infeas = cost_thresholds(row)
    out: List[Dict[str, object]] = []

    # Degenerate band {b}: exactly one regime, because the three sets partition R.
    if float(lo) == float(hi):
        b = float(lo)
        if b <= b_wall:
            return [{"regime": "FEASIBLE", "b_lo": b, "b_hi": b,
                     "open_lo": False, "open_hi": b < b_wall}]
        if b <= b_infeas:
            return [{"regime": "WALL", "b_lo": b, "b_hi": b,
                     "open_lo": b == b_wall, "open_hi": False}]
        return [{"regime": "INFEASIBLE", "b_lo": b, "b_hi": b,
                 "open_lo": b == b_infeas, "open_hi": False}]

    # FEASIBLE: (-inf, b_wall]
    a, b = float(lo), min(float(hi), b_wall)
    if a <= b:
        out.append({"regime": "FEASIBLE", "b_lo": a, "b_hi": b,
                    "open_lo": False, "open_hi": b < b_wall})

    # WALL: (b_wall, b_infeas]
    a, b = max(float(lo), b_wall), min(float(hi), b_infeas)
    if a < b:
        out.append({"regime": "WALL", "b_lo": a, "b_hi": b,
                    "open_lo": a == b_wall, "open_hi": b < b_infeas})

    # INFEASIBLE: (b_infeas, +inf)
    a, b = max(float(lo), b_infeas), float(hi)
    if a < b:
        out.append({"regime": "INFEASIBLE", "b_lo": a, "b_hi": b,
                    "open_lo": a == b_infeas, "open_hi": False})
    return out


def first_hit(flags: Sequence[str]) -> Optional[str]:
    """Canonical order, stop at the first hit.  Input order is irrelevant."""
    present = set(flags)
    for f in FLAG_ORDER:
        if f in present:
            return f
    return None


def rank0_T(hit: Optional[str], n_words: int, has_xpub: bool,
            has_child_priv: bool) -> Tuple[Optional[str], float, str]:
    """Strongest applicable collapse, from the first hit only."""
    if hit in EXACT_FLAGS:
        return (("R0.P" if hit == "path_mismatch" else "R0.T"), 1.0, "exact")
    if has_xpub and has_child_priv:
        return ("R0.1", 1.0, "exact given A2 (non-hardened child)")
    if hit == "word_extra":
        return ("R0.E", 1.0, "exact given ordered words")
    if hit == "word_shuffled":
        return ("R0.S", math.factorial(n_words) / (2.0 ** _ck_bits(n_words)),
                "not T=1")
    if hit == "one_word_typo":
        return ("R0.Y", n_words * 2047.0 / (2.0 ** _ck_bits(n_words)), "not T=1")
    return (None, 1.0, "none")


def _need(row: Dict[str, object], *fields: str) -> None:
    for f in fields:
        if row.get(f) is MISSING:
            raise Incomplete(f)


def _class_at(row: Dict[str, object], b_pass: int) -> Dict[str, object]:
    """One verdict at one passphrase width.  RANK-0 returns before arithmetic."""
    hit = first_hit(row["rank0_flags"])  # type: ignore[arg-type]
    cls, t0, exactness = rank0_T(hit, int(row["n_words"]),  # type: ignore[arg-type]
                                 bool(row["has_xpub"]), bool(row["has_child_priv"]))
    T_cand = t0 * (2.0 ** b_pass)
    if cls is not None and T_cand <= 1.0:
        return {"verdict": "RANK-0", "class": cls, "exactness": exactness,
                "hit": hit, "T_cand": 1.0, "T_cand_exact": None, "pos_factor": None,
                "positions_known": row.get("positions_known", False) is True,
                "bits": 0.0, "W": 0.0, "ev": 0.0,
                "binding": "algebra", "flags": ["rank0"]}

    # past RANK-0 the cost block is read, and only now can it be MISSING
    _need(row, "mode", "n_words", "k_actual", "fanout_mode", "b_pass_lo", "b_pass_hi")

    n_w = int(row["n_words"])  # type: ignore[arg-type]
    k_a = int(row["k_actual"])  # type: ignore[arg-type]
    pk = row.get("positions_known", False) is True
    topo = row.get("slot_topology", None)
    pf = pos_factor(n_w, k_a, pk, row.get("m_slots", None),  # type: ignore[arg-type]
                    topo)  # type: ignore[arg-type]
    base_count = exact_candidate_count(str(row["mode"]), n_w, k_a, pk,  # type: ignore[arg-type]
                                      row.get("m_slots", None),  # type: ignore[arg-type]
                                      topo)  # type: ignore[arg-type]
    if cls is None:
        # exact integer chain: pos_factor * (2048**k // 2**cs), then a power-of-two
        # shift for b_pass.  float() is applied once, at the boundary, and is
        # exact for every count this model can emit at b_pass=0.
        T_exact: Optional[int] = base_count * (2 ** b_pass)
        n_cand = float(T_exact)
    else:
        # RANK-0 reduction: t0 is 1.0 or a non-integer rational, so no exactness
        # claim is made here (and none is needed: T=1 short-circuits above).
        T_exact = None
        n_cand = float(base_count) * t0 * (2.0 ** b_pass)
    W = dm.w_per_candidate(str(row["fanout_mode"]))
    bits = math.log2(n_cand) if n_cand > 0 else 0.0
    ev = n_cand * W

    flags: List[str] = []
    if bits > dm.CEIL:
        verdict, binding = "INFEASIBLE", "space"
    elif ev > dm.EVM_BUDGET:
        verdict, binding = "WALL", "energy"
    elif ev / dm.FLEETS["ECO"]["ev_s"] > dm.EVM_BUDGET / dm.FLEETS["ECO"]["ev_s"]:
        verdict, binding = "WALL", "time"
    else:
        verdict, binding = "FEASIBLE", "alu"

    # (b)-(e): diagnostics, never gates.  Emitted only when their input is declared.
    if row.get("c_kdf_ns") is not MISSING and row["c_kdf_ns"]:
        prof = dm.PROFILES["ZEN4_LIBSECP"]
        d_tpl = dm.ns(dm.v4_taptweak(), prof) - dm.ns(dm.v1_p2pk(), prof)
        if float(row["c_kdf_ns"]) < d_tpl * 0.99 / 0.01:  # type: ignore[arg-type]
            flags.append("b:template-dominant")
    if row.get("mem_bytes") is not MISSING and row["mem_bytes"]:
        m_star = dm.RAM / (dm.FLEETS["ECO"]["ev_s"] * 40e-9)
        if float(row["mem_bytes"]) > m_star:  # type: ignore[arg-type]
            flags.append("d:capacity-bound")
    return {"verdict": verdict, "class": cls, "exactness": exactness, "hit": hit,
            "T_cand": n_cand, "T_cand_exact": T_exact, "pos_factor": pf,
            "positions_known": pk, "bits": bits, "W": W, "ev": ev,
            "binding": binding, "flags": flags}


def Classify(row: Dict[str, object], *, fee_rate_bps: Optional[float] = None,
             btc_usd: Optional[float] = None,
             v_sats: Optional[float] = None) -> Dict[str, object]:
    """Classify one artifact.  Returns one of the five verdicts.  Not a permission.

    ``b_pass`` is a BAND [b_lo, b_hi], never a point: both ends are classified
    and the worse end binds.  RANK-0 therefore survives only at b_hi == 0.
    """
    _need(row, "n_words", "b_pass_lo", "b_pass_hi", "rank0_flags",
          "has_xpub", "has_child_priv")
    lo = int(row["b_pass_lo"])  # type: ignore[arg-type]
    hi = int(row["b_pass_hi"])  # type: ignore[arg-type]
    if lo < 0 or hi < lo:
        raise ValueError("b_pass band must satisfy 0 <= lo <= hi")

    # F3 slot-evidence gate: positions_known is an artifact property, not a
    # client assertion.  Without a numbered slot grid (tier <= T2) it is forced
    # False BEFORE the count is built, so pos_factor == comb(n, k).
    row = normalize_slots(row)
    demoted = row.get("slot_demoted") is True

    # F4 guard: FULL_FANOUT is retired at k >= 4.  It multiplies an already
    # exceeded budget by ten and cannot turn a WALL into anything else, so the
    # row is graded at SINGLE_PRED and the request is recorded, not honoured.
    retired = (row.get("fanout_mode") == "FULL_FANOUT"
               and int(row.get("k_actual", 0)) >= 4)  # type: ignore[arg-type]
    work = dict(row, fanout_mode="SINGLE_PRED") if retired else row

    a = _class_at(work, lo)
    b = _class_at(work, hi)
    worse = a if SEVERITY[a["verdict"]] >= SEVERITY[b["verdict"]] else b
    out = dict(worse)
    out["axis_class"] = out["verdict"]   # pre-margin: the (a)-axis class
    out["fanout_mode_requested"] = row.get("fanout_mode")
    out["fanout_mode"] = work["fanout_mode"]
    if retired:
        out["flags"] = list(out["flags"]) + ["fanout:retired(k>=4)"]
    if demoted:
        out["flags"] = list(out["flags"]) + [
            "slot:positions-forced(no slot evidence)"]
    out["slot_evidence"] = slot_evidence_present(row)
    out["band"] = [lo, hi]
    out["band_lo_verdict"] = a["verdict"]
    out["band_hi_verdict"] = b["verdict"]
    out["band_straddle"] = a["verdict"] != b["verdict"]
    if out["band_straddle"]:
        out["flags"] = list(out["flags"]) + ["band:straddle"]

    # interval decomposition: the interior plateaus a two-point probe misses.
    # Disclosure only — the graded end above is still what binds the decision.
    if out["verdict"] != "RANK-0":
        out["b_wall"], out["b_infeas"] = cost_thresholds(work)
        out["intervals"] = regime_intervals(work, lo, hi)
        if len(out["intervals"]) > 1:
            out["flags"] = list(out["flags"]) + [
                f"band:interior({len(out['intervals'])}-regimes)"]

    # ---- settlement arithmetic: prices risk, never grants anything
    ev = float(out["ev"])
    cost_eco = dm.usd(ev, "ECO") if ev > 0 else 0.0
    energy_mwh = dm.mwh(ev, "ECO")
    # SPOT is repriced on the energy axis: 400 W/part at $0.25/part-hr is
    # 0.4 kWh/part-hr, i.e. $0.625/kWh = $625/MWh.  09C-3 moved the frozen model
    # onto the same rate, so ``cost_usd_spot_frozen`` is now a cross-check on the
    # same axis, not a second axis.
    cost_spot = energy_mwh * SPOT_USD_PER_MWH
    cost_spot_frozen = dm.usd(ev, "SPOT") if ev > 0 else 0.0
    out["cost_usd_eco"] = cost_eco
    out["cost_usd_spot"] = cost_spot
    out["cost_usd_spot_frozen"] = cost_spot_frozen
    out["wall_eco"] = ev / dm.FLEETS["ECO"]["ev_s"]
    out["wall_spot"] = ev / dm.FLEETS["SPOT"]["ev_s"]
    out["mwh"] = energy_mwh
    fleet = str(row.get("fleet", "ECO"))
    out["fleet"] = fleet
    cost = cost_eco if fleet == "ECO" else cost_spot
    out["cost_usd"] = cost

    rate = FEE_RATE_BPS_DEFAULT if fee_rate_bps is None else fee_rate_bps
    btc = BTC_USD_DEFAULT if btc_usd is None else btc_usd
    v = row.get("v_sats") if v_sats is None else v_sats
    out["fee_rate_bps"] = rate
    out["btc_usd"] = btc
    out["v_sats"] = v
    out["fee_sats"] = None
    out["margin_ratio"] = None
    out["swept"] = None

    if out["verdict"] == "FEASIBLE":
        n = row.get("swept_n")
        hit_n = row.get("swept_hit")
        unpriced = (v is MISSING or v is None or n is MISSING or n is None
                    or hit_n is MISSING or hit_n is None)
        if unpriced:
            # never guessed: a FEASIBLE row with no fee basis is carried as
            # unpriced and cannot be quoted.  settle() turns it into ABORT(intake).
            out["flags"] = list(out["flags"]) + ["price:unpriced"]
        else:
            if int(hit_n) > int(n) or int(n) < 1:  # type: ignore[arg-type]
                raise ValueError("sweep fingerprint: need 1 <= swept_hit <= swept_n")
            swept = int(hit_n) == int(n)  # type: ignore[arg-type]
            fee = 0.0 if swept else rate / 1e4 * float(v)
            out["swept"] = swept
            out["fee_sats"] = fee
            fee_usd = fee / 1e8 * btc
            # margin is graded on the DECLARED executing fleet's energy axis.
            # Both are energy-inclusive now; SPOT is 12.5x dearer per MWh, so an
            # ECO-declared quote cannot be silently executed on SPOT.
            out["margin_ratio"] = (fee_usd / cost) if cost > 0 else math.inf
            out["margin_eco"] = (fee_usd / cost_eco) if cost_eco > 0 else math.inf
            out["margin_spot"] = (fee_usd / cost_spot) if cost_spot > 0 else math.inf
            if out["margin_ratio"] < MARGIN_FLOOR:
                out["verdict"] = "FEASIBLE-EXPENSIVE"
                out["binding"] = "margin"
    return out


# ------------------------------------------------------- settlement path rule

MD_BRANCHES: Tuple[str, ...] = ("PRE-SIGNED-2OF2", "DEFAULT-S2", "S1-FIRST-MOVER")


def mutual_derive(tier: str, has_xpub: bool, has_child_priv: bool) -> bool:
    """T1+L2: client and recoverer derive from identical inputs."""
    return tier in ("T0", "T1") and has_xpub and has_child_priv


def settlement_path(tier: str, has_xpub: bool, has_child_priv: bool,
                    v_sats: Optional[float],
                    md_branch: str = "PRE-SIGNED-2OF2") -> Tuple[str, str]:
    """S-R1..S-R4.  A quote with no path is invalid; a path is not a permission."""
    if mutual_derive(tier, has_xpub, has_child_priv):
        # MUTUAL DERIVE.  Both parties derive from the same inputs, so the
        # asymmetry is education, not capability.  The primary rule removes the
        # race by construction rather than promising it away.
        if md_branch == "S1-FIRST-MOVER":
            return "S1", ("S-R3c MUTUAL DERIVE: sophisticated client declines both "
                          "and runs the arithmetic itself -> direct; first-mover race "
                          "disclosed")
        if md_branch == "DEFAULT-S2":
            return "S2", ("S-R3b MUTUAL DERIVE: unsophisticated client, or 2-of-2 "
                          "declined -> escrow default")
        return "S2", ("S-R3a MUTUAL DERIVE: pre-signed 2-of-2 destination (client key "
                      "+ recoverer key) before derivation; unilateral sweep "
                      "impossible, race removed")
    if tier in ("T0", "T1"):
        v = float(v_sats) if v_sats not in (None, MISSING) else math.inf
        if v < S3_V_SATS_MAX:
            return "S3", "S-R2: T0/T1 with low v_sats -> fee deposited first"
        return "S1", ("S-R1: T0/T1 -> recoverer sweeps, forwards after fee; "
                      "first-mover race; both parties derive; escrow removes the race")
    if tier == "T2":
        return "S2", "S-R4: T2 -> escrow; fingerprint alone prices no risk"
    if tier in ("T3", "T4"):
        # nothing on the key side can be escrowed: no spendable path exists, so
        # the commercial form is identity + contract, not a 2-of-2.
        return "S4", "S-R4b: T3/T4 -> engagement (no key-side path to escrow)"
    raise ValueError(f"unknown tier {tier!r}")


def settle(row: Dict[str, object], c: Dict[str, object]) -> Dict[str, object]:
    """Attach tier + path, enforce S1/S3 eligibility, emit one decision."""
    tier_claimed = str(row.get("tier_claimed", "T4"))
    tier = str(row.get("tier_verified", tier_claimed))
    md_branch = str(row.get("md_branch", "PRE-SIGNED-2OF2"))
    path, why = settlement_path(tier, bool(row["has_xpub"]),
                                bool(row["has_child_priv"]), c.get("v_sats"),
                                md_branch)
    badge = T1_L2_BADGE if mutual_derive(tier, bool(row["has_xpub"]),
                                        bool(row["has_child_priv"])) else None
    # S-R5: a lower tier than claimed is a re-quote, never a rejection
    requote = tier != tier_claimed

    v = c["verdict"]
    if v == "RANK-0":
        decision, reason = "COLLAPSE", f"T=1 by algebra ({c['class']})"
    elif v == "FEASIBLE" and c.get("margin_ratio") is None:
        decision = "ABORT"
        reason = ("intake: no fee basis (v_sats or swept_n MISSING); not priced, "
                  "not entered, re-fileable")
    elif v == "FEASIBLE":
        decision, reason = "QUOTE", f"T={c['T_cand']:.4g}, margin {c['margin_ratio']:.3g}x"
    elif v == "FEASIBLE-EXPENSIVE":
        decision = "ABORT"
        reason = (f"margin_ratio {c['margin_ratio']:.3g} < {MARGIN_FLOOR} at "
                  f"{c['fee_rate_bps']:.0f} bps; compute is not the constraint")
    elif v == "WALL":
        decision = "ABORT"
        reason = (f"(a) energy: {c['ev']:.3e} ev > 1e18 budget; "
                  f"{c['mwh']:.3g} MWh")
    else:
        decision = "ABORT"
        reason = f"(a) space: {c['bits']:.4f} bits > {dm.CEIL:.4f}"
    return {"decision": decision, "reason": reason, "tier": tier,
            "tier_claimed": tier_claimed, "requote": requote,
            "path": path, "path_name": PATHS[path], "path_why": why,
            "badge": badge, "md_branch": md_branch}


# ------------------------------------------------- delivery class and emission

class Unquotable(ValueError):
    """A record that must not leave the ledger: a quote with no settlement path."""


def delivery(record: Dict[str, object]) -> Dict[str, object]:
    """F.1.1 delivery classes for one record.

    D-DIAG is carried by every record.  D-SETTLE is added only when a fee
    appears (``fee_sats`` is not MISSING/None), and it is stamped PROVISIONAL
    because ``fee_rate_bps`` is a declared placeholder, not an observed price.
    """
    fee = record.get("fee_sats", MISSING)
    fee_bearing = fee is not MISSING and fee is not None
    classes = ["D-DIAG"] + (["D-SETTLE"] if fee_bearing else [])
    return {"classes": classes,
            "stamp": "PROVISIONAL" if fee_bearing else None,
            "fee_bearing": fee_bearing}


def emission_guard(record: Dict[str, object]) -> None:
    """Reject, never emit, a quote with no settlement path (or a fee with no rate)."""
    if record.get("decision") == "QUOTE":
        p = record.get("path", MISSING)
        if p is MISSING or p is None or p not in PATHS:
            raise Unquotable(f"quote without a settlement path: path={p!r}")
    fee = record.get("fee_sats", MISSING)
    if fee is not MISSING and fee is not None and record.get("fee_rate_bps") is None:
        raise Unquotable("fee_sats present with no fee_rate_bps: unpriced")


# --------------------------------------------------------------------- ledger

def commas(x: float) -> str:
    if x == 0:
        return "0"
    if abs(x) >= 1e9:
        return f"{x:,.4g}"
    if float(x).is_integer():
        return f"{int(x):,}"
    return f"{x:,.4f}"


def md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    def cell(x: object) -> str:
        return str(x).replace("|", "\\|")
    out = ["| " + " | ".join(cell(h) for h in header) + " |",
           "|" + "|".join("---" for _ in header) + "|"]
    for r in rows:
        out.append("| " + " | ".join(cell(c) for c in r) + " |")
    return "\n".join(out)


FX: List[Dict[str, object]] = [
    {"id": "FX-1", "label": "synthetic: xpub at account depth + one non-hardened child priv",
     "mode": "M1", "n_words": 12, "k_claimed": 0, "k_actual": 0,
     "fanout_mode": "SINGLE_PRED", "b_pass_lo": 0, "b_pass_hi": 0,
     "rank0_flags": ["one_word_typo", "xpub_plus_child", "word_shuffled"],
     "has_xpub": True, "has_child_priv": True,
     "tier_claimed": "T1", "tier_verified": "T1",
     "md_branch": "PRE-SIGNED-2OF2",
     "v_sats": 0.0, "swept_n": MISSING, "swept_hit": MISSING, "fleet": "ECO",
     "c_kdf_ns": MISSING, "mem_bytes": MISSING,
     "falsifier": "a non-zero passphrase: at b_pass=8 the same row is T=256, FEASIBLE"},
    {"id": "FX-2", "label": "synthetic: 3 of 12 words unknown, 1.0 BTC, descriptor known",
     "mode": "M4", "n_words": 12, "k_claimed": 3, "k_actual": 3,
     "fanout_mode": "SINGLE_PRED", "b_pass_lo": 0, "b_pass_hi": 0,
     "rank0_flags": [], "has_xpub": True, "has_child_priv": False,
     "tier_claimed": "T1", "tier_verified": "T1",
     "v_sats": 1e8, "swept_n": 4, "swept_hit": 1, "fleet": "ECO",
     "c_kdf_ns": 2048 * 4 * 180.0, "mem_bytes": 16 * 2 ** 20,
     "falsifier": "T1 fails to re-derive the address set (-> T2, S2, re-quote); "
                  "or btc_usd < $410; or all N=4 swept"},
    {"id": "FX-3", "label": "synthetic: 3 of 12 words unknown, 0.02 BTC, claimed T0 challenged",
     "mode": "M4", "n_words": 12, "k_claimed": 3, "k_actual": 3,
     "fanout_mode": "FULL_FANOUT", "b_pass_lo": 0, "b_pass_hi": 0,
     "rank0_flags": [], "has_xpub": False, "has_child_priv": False,
     "tier_claimed": "T0", "tier_verified": "T2",
     "v_sats": 2e6, "swept_n": 2, "swept_hit": 0, "fleet": "ECO",
     "c_kdf_ns": 2048 * 4 * 180.0, "mem_bytes": 16 * 2 ** 20,
     "falsifier": "fee_rate >= 1024 bps (commercial term) AND b_pass=0 proven"},
    {"id": "FX-4", "label": "synthetic: intake claims 3 unknown words, artifact carries 4",
     "mode": "M4", "n_words": 12, "k_claimed": 3, "k_actual": 4,
     "fanout_mode": "SINGLE_PRED", "b_pass_lo": 0, "b_pass_hi": 4,
     "rank0_flags": [], "has_xpub": False, "has_child_priv": False,
     "tier_claimed": "T2", "tier_verified": "T2",
     "v_sats": 5e7, "swept_n": 3, "swept_hit": 1, "fleet": "ECO",
     "c_kdf_ns": MISSING, "mem_bytes": MISSING,
     "falsifier": "k_actual=3 (the claimed k): FEASIBLE, 12.6 h at ECO.  The xpub "
                  "lever L1 saves 4.1% of W and cannot rescue it"},
    {"id": "FX-5", "label": "synthetic: 5 of 12 words unknown, public address + historical txid",
     "mode": "M4", "n_words": 12, "k_claimed": 5, "k_actual": 5,
     "fanout_mode": "SINGLE_PRED", "b_pass_lo": 0, "b_pass_hi": 8,
     "rank0_flags": [], "has_xpub": False, "has_child_priv": False,
     "tier_claimed": "T3", "tier_verified": "T3",
     "v_sats": 5e7, "swept_n": 1, "swept_hit": 0, "fleet": "ECO",
     "c_kdf_ns": MISSING, "mem_bytes": MISSING,
     "falsifier": "k_actual=4: WALL, not INFEASIBLE.  Nothing else moves the sieve"},
]


def build() -> Tuple[List[Dict[str, object]], List[Tuple[str, bool]]]:
    rows: List[Dict[str, object]] = []
    for f in FX:
        c = Classify(f)
        s = settle(f, c)
        rec = {**{k: v for k, v in f.items()}, **c, **s}
        emission_guard(rec)  # a quote with no path is rejected at the boundary
        rows.append(rec)

    # FX-4's falsifier carries computed L1 arithmetic, not prose
    g_ns = dm.PROFILES["ZEN4_LIBSECP"]["ecmult_gen"]
    w0 = dm.w_per_candidate("SINGLE_PRED")
    w_l1 = w0 - 2.0 * g_ns / 40.0          # lever L1 drops 2 child ecmult_gen
    ev_l1 = float(rows[3]["ev"]) * w_l1 / w0
    ev_k3 = candidate_count("M4", 12, 3) * w0
    rows[3]["falsifier"] = (
        f"k_actual=3 (the claimed k): FEASIBLE, {dm.human_time(ev_k3 / 1e11)} at ECO. "
        f"On the actual k=4 row, lever L1 (xpub) removes {2.0 * g_ns / 40.0:,.0f} of "
        f"{w0:,.0f} units/candidate = {(1 - w_l1 / w0) * 100:.1f}%, leaving "
        f"{ev_l1:.3e} ev = {ev_l1 / dm.EVM_BUDGET:.1f}x the budget: the KDF floor "
        f"cannot be levered away")

    checks: List[Tuple[str, bool]] = []

    # A1 RANK-0 returns before arithmetic: FX-1 decides with the cost block MISSING
    checks.append(("A1 RANK-0 decided with c_kdf and mem_bytes MISSING", 
                   rows[0]["verdict"] == "RANK-0" and rows[0]["ev"] == 0.0))
    # A2 b_pass > 0 can never be RANK-0
    probe = dict(FX[0], b_pass_hi=8, v_sats=1e8, swept_n=1, swept_hit=0)
    checks.append(("A2 FX-1 at band [0,8] is not RANK-0 (T=256)",
                   Classify(probe)["verdict"] == "FEASIBLE"
                   and Classify(probe)["T_cand"] == 256.0))
    # A3 exactly five verdicts exist and all five appear
    checks.append(("A3 all five verdicts appear, one fixture each",
                   sorted(r["verdict"] for r in rows) == sorted(VERDICT_SET)))
    # A4 FEASIBLE-EXPENSIVE is unreachable on compute alone
    comp = set()
    for k in (1, 2, 3, 4, 5):
        for fm in dm.FANOUT_MODES:
            p = {"mode": "M4", "n_words": 12, "k_actual": k, "fanout_mode": fm,
                 "b_pass_lo": 0, "b_pass_hi": 0, "rank0_flags": [],
                 "has_xpub": False, "has_child_priv": False,
                 "v_sats": 1e12, "swept_n": 1, "swept_hit": 0}
            comp.add(Classify(p)["verdict"])
    checks.append(("A4 FEASIBLE-EXPENSIVE absent over k=1..5, both modes",
                   "FEASIBLE-EXPENSIVE" not in comp and len(comp) == 3))
    # A5 S1/S3 only ever on T0/T1
    ok5 = all(settlement_path(t, False, False, 1e8)[0] in ("S1", "S3", "S2", "S4")
              and (t in ("T0", "T1") or settlement_path(t, False, False, 1e8)[0]
                   in ("S2", "S4"))
              for t in TIERS)
    checks.append(("A5 T2-T4 never resolve to S1/S3", ok5))
    # A6 T1+L2 -> S2, never S1
    checks.append(("A6 T1 with xpub+child priv resolves to S2",
                   settlement_path("T1", True, True, 1e8)[0] == "S2"
                   and settlement_path("T0", True, True, 1e8)[0] == "S2"))
    # A7 fee identity
    checks.append(("A7 fee_sats == fee_rate/1e4 * v_sats",
                   abs(rows[1]["fee_sats"] - 0.05 * 1e8) < 1e-6))
    # A8 swept -> fee 0
    sw = dict(FX[1], swept_hit=4)
    checks.append(("A8 swept (4/4) => fee_sats 0 => ABORT",
                   Classify(sw)["fee_sats"] == 0.0
                   and settle(sw, Classify(sw))["decision"] == "ABORT"))
    # A9 sweep screen changes no compute class, no tier, no path
    sw_c, base_c = Classify(sw), Classify(FX[1])
    checks.append(("A9 sweep screen moves no compute class, tier or path",
                   sw_c["axis_class"] == base_c["axis_class"] == "FEASIBLE"
                   and settle(sw, sw_c)["path"] == settle(FX[1], base_c)["path"]
                   and sw_c["verdict"] == "FEASIBLE-EXPENSIVE"))
    # A10 margin gate is an equivalence
    ok10 = True
    for v in (1e5, 1e6, 2e6, 1e7, 1e8):
        cc = Classify(dict(FX[1], v_sats=v))
        ok10 = ok10 and ((cc["margin_ratio"] < MARGIN_FLOOR)
                         == (cc["verdict"] == "FEASIBLE-EXPENSIVE"))
    checks.append(("A10 FEASIBLE-EXPENSIVE <=> margin_ratio < 2.5", ok10))
    # A11 energy identity, both fleets
    ok11 = all(abs(r["mwh"] - r["wall_eco"] * dm.fleet_power_kw("ECO") / 3.6e6) < 1e-12 * max(1.0, r["mwh"])
               and abs(r["mwh"] - r["wall_spot"] * dm.fleet_power_kw("SPOT") / 3.6e6) < 1e-12 * max(1.0, r["mwh"])
               for r in rows)
    checks.append(("A11 MWh == wall x fleet power, ECO 13 kW and SPOT 130 kW", ok11))
    # A12 both fleets named on every row
    checks.append(("A12 every row carries wall@ECO and wall@SPOT",
                   all("wall_eco" in r and "wall_spot" in r for r in rows)))
    # A13 every QUOTE carries tier and path
    checks.append(("A13 every QUOTE names tier and settlement path",
                   all(r["tier"] in TIERS and r["path"] in PATHS
                       for r in rows if r["decision"] == "QUOTE")))
    # A14 actual k overrides claimed k
    claimed = dict(FX[3], k_actual=3)
    checks.append(("A14 FX-4 at claimed k=3 is FEASIBLE, at actual k=4 WALL",
                   Classify(claimed)["verdict"] == "FEASIBLE"
                   and rows[3]["verdict"] == "WALL"))
    # A15 flag order is input-order invariant
    checks.append(("A15 first hit is input-order invariant",
                   first_hit(["one_word_typo", "xpub_plus_child", "word_shuffled"])
                   == first_hit(["xpub_plus_child", "word_shuffled", "one_word_typo"])
                   == "xpub_plus_child"))
    # A16 no permission field anywhere
    checks.append(("A16 no record carries a permission/approval field",
                   not any(k in r for r in rows
                           for k in ("approved", "permission", "authorized"))))
    # A17 band grading is the worse end
    checks.append(("A17 band [0,8] on FX-2 grades to the worse end (WALL)",
                   Classify(dict(FX[1], b_pass_hi=8))["verdict"] == "WALL"
                   and Classify(dict(FX[1], b_pass_hi=8))["band_straddle"]))
    # ---- post-run delta guards
    rq = Classify(dict(FX[3], fanout_mode="FULL_FANOUT"))
    # A18 MUTUAL DERIVE badge on T1+L2, and the path is S2
    checks.append(("A18 T1+L2 badged MUTUAL DERIVE and routed to S2",
                   rows[0]["badge"] == T1_L2_BADGE and rows[0]["path"] == "S2"
                   and rows[0]["md_branch"] == "PRE-SIGNED-2OF2"))
    # A19 never S3 at T1+L2, on any branch
    checks.append(("A19 T1+L2 never resolves to S3 (derivation precedes deposit)",
                   all(settlement_path("T1", True, True, v, br)[0] != "S3"
                       for v in (0.0, 1e5, 1e9)
                       for br in MD_BRANCHES)))
    # A20 SPOT $/MWh re-derived from the part, and both ledger columns agree
    checks.append(("A20 SPOT $/MWh == 625 and both ledger columns agree",
                   abs(SPOT_USD_PER_MWH - 625.0) < 1e-9
                   and abs(SPOT_USD_PER_KWH - 0.625) < 1e-12
                   and math.isclose(float(rows[3]["cost_usd_spot"]),
                                    float(rows[3]["cost_usd_spot_frozen"]),
                                    rel_tol=1e-12)))
    # A21 F4 viability floor is 2.5 x cost / fee_rate on both fleets
    _m = float(rows[3]["mwh"])
    _fl = {"ECO": MARGIN_FLOOR * (_m * 1e3 * 0.05) / 0.05,
           "SPOT": MARGIN_FLOOR * (_m * SPOT_USD_PER_MWH) / 0.05}
    checks.append(("A21 v_floor == 2.5 x cost / fee_rate, ECO ~$1.89M / SPOT ~$23.60M",
                   abs(_fl["ECO"] / 1.888e6 - 1) < 0.01
                   and abs(_fl["SPOT"] / 23.60e6 - 1) < 0.01))
    # A22 FULL_FANOUT retired at k>=4, allowed at k=3
    checks.append(("A22 FULL_FANOUT at k=4 graded SINGLE_PRED; at k=3 honoured",
                   rq["fanout_mode"] == "SINGLE_PRED"
                   and "fanout:retired(k>=4)" in rq["flags"]
                   and rows[2]["fanout_mode"] == "FULL_FANOUT"
                   and "fanout:retired(k>=4)" not in rows[2]["flags"]))
    # A23 the old S1 disclosure is gone
    _texts = [settlement_path(t, False, False, 1e8)[1] for t in TIERS]
    checks.append(("A23 no 'client-side stiffing' wording survives",
                   not any("stiff" in t for t in _texts)
                   and any("first-mover race" in t for t in _texts)))
    return rows, checks


def render(rows: List[Dict[str, object]], checks: List[Tuple[str, bool]]) -> str:
    B: List[str] = []
    B.append("# LANE F — evidence tier, settlement path, one decision per artifact\n\n"
             "STATUS: **LEDGER** — Lane F of pass 09C-2b, 2026-12-13. Read-only over "
             "09C-2 (frozen). No pins, no freeze: this file is a ledger of decisions, "
             "not a new freeze. Every figure below is script output from "
             "`lane_f/classify.py`, which imports the frozen arithmetic and writes "
             "nothing outside `lane_f/`.")

    B.append("## F.1 The five verdicts, and what each one is not\n\n"
             "`Classify()` returns a set element, never a permission. `RANK-0` is a "
             "pre-pass that returns before any arithmetic. `verdict != permission`: a "
             "FEASIBLE row is a quote-shaped object, an ABORT row abandons the "
             "*engagement*, and neither cancels or authorises a transaction.")
    B.append(md(["verdict", "meaning", "decision form", "delivery"],
                [["RANK-0", "T=1 by algebra; no compute", "COLLAPSE", "D-DIAG"],
                 ["FEASIBLE", "inside (a); margin clears 2.5x", "QUOTE(b,T,fee)", "D-SETTLE"],
                 ["FEASIBLE-EXPENSIVE", "inside (a); margin below 2.5x", "ABORT(commercial)", "D-SETTLE"],
                 ["WALL", "(a) energy/time over the 1e18 ev budget", "ABORT(energy)", "D-DIAG"],
                 ["INFEASIBLE", "(a) space over 59.7947 bits", "ABORT(space)", "D-DIAG"]]))

    B.append("### F.1.1 Delivery classes\n")
    B.append(md(["class", "carries", "never carries"],
                [["D-DIAG", "T (1e18 ev budget) and T_cand, wall at ECO 13 kW and "
                  "SPOT 130 kW, MWh, Classify verdict, abort condition, tier, "
                  "settlement path", "fee, recheck, chain write"],
                 ["D-SETTLE", "D-DIAG plus fee_sats, fee_rate, margin_ratio, sweep "
                  "screen with N, recheck, destination",
                  "a permission; a custody operation"]]) )

    B.append("## F.2 Evidence ladder\n\n"
             "T0 is highest. A weaker tier never blocks compute; it changes quote class "
             "and settlement path. The tier is recorded, never asserted as permission. "
             "A lower tier than claimed is a **re-quote**, not a rejection (S-R5).")
    B.append(md(["tier", "evidence", "proves", "does not prove"],
                [["T0", "client signs a fixed challenge with any reachable key",
                  "control of that key, now", "the target address; provenance (a stolen backup passes)"],
                 ["T1", "descriptor or xpub re-derives the target address set",
                  "the address set belongs to this xpub", "that the client holds any key"],
                 ["T2", "artifact fingerprint only", "the artifact is the one priced", "any key control"],
                 ["T3", "public only (address + historical txid)", "the address exists", "anything private"],
                 ["T4", "bare claim", "nothing", "everything"]]))

    B.append("## F.3 Settlement paths\n\n"
             "Shape only. We operate no custody, take no signature, broadcast nothing. "
             "S1/S3 require T0 or T1; T2-T4 default to S2 or S4. A quote with no "
             "settlement path is invalid.")
    B.append(md(["path", "shape", "eligible tiers", "risk it prices"],
                [["S1 DIRECT", "recoverer sweeps, forwards after fee", "T0, T1",
                  "first-mover race; both parties derive; escrow removes the race"],
                 ["S2 ESCROW-2OF2", "2-of-2; state the shape only", "T0-T2",
                  "either side walking; we hold no custody"],
                 ["S3 FORWARD-FIRST", "fee deposited before key reveal", "T0, T1",
                  "non-payment; only for low v_sats (< 1e6 sats, provisional)"],
                 ["S4 ENGAGEMENT", "identity verification + contract", "T3, T4",
                  "lost-key cases; fee is a commercial term, not margin_ratio"]]))

    B.append("### F.3.1 T1+L2 — MUTUAL DERIVE (S-R3)\n\n"
             "T1+L2 is badged **MUTUAL DERIVE**, not a custody moment. Client and "
             "recoverer derive from identical inputs, so the asymmetry is education, "
             "not capability: neither party has a step the other cannot take. The rule "
             "is therefore about *sequencing*, not about who is trusted with a key.\n\n"
             "**Primary rule (S-R3a):** a PRE-SIGNED 2-of-2 destination — one client key, "
             "one recoverer key — is established *before* derivation. The sweep lands in "
             "2-of-2 and the split is co-signed, so unilateral sweep is impossible and "
             "the race is **removed**, not promised away. Two fallbacks: an "
             "unsophisticated client, or one who declines the 2-of-2, defaults to S2 "
             "(S-R3b); a sophisticated client who declines both and runs the arithmetic "
             "itself gets S1 + `MUTUAL DERIVE` + first-mover disclosure (S-R3c). "
             "**Never S3 at T1+L2:** derivation precedes any deposit, so forward-first is "
             "structurally impossible there — there is nothing to deposit against until "
             "the key already exists. A witnessed session is an optional belt, never the "
             "rule; it does not satisfy S-R3 on its own.")
    B.append(md(["branch", "condition", "path", "what removes the race"],
                [["S-R3a PRE-SIGNED-2OF2", "primary", "S2",
                  "pre-signing: the destination exists before the key does"],
                 ["S-R3b DEFAULT-S2", "unsophisticated client, or 2-of-2 declined", "S2",
                  "escrow default"],
                 ["S-R3c S1-FIRST-MOVER", "sophisticated client declines both and runs "
                  "the arithmetic itself", "S1",
                  "nothing — disclosed, not removed; the honest residual case"],
                 ["—", "any T1+L2 branch", "never S3",
                  "derivation precedes deposit, so forward-first cannot exist"]]))

    B.append("## F.4 The five fixtures — one decision each\n\n"
             "All five are synthetic: no real address, xpub, pubkey, seed word or txid "
             "appears. `T_budget` is the time budget expressed in evaluations "
             "(1e18 ev); `T_cand` is the candidate count. Wall is given in **both** "
             "fleet profiles on every row.\n\n"
             "**MWh column:** `J_per_ev` is " + J_PER_EV_TAG + ". `energy == wall x "
             "fleet_power` is a **construction identity**, not a hardware calibration — "
             "it follows algebraically from `power = rate x j_per_ev` and proves internal "
             "consistency only, nothing about real joules. Every MWh below carries that "
             "caveat.")
    trows = []
    for r in rows:
        trows.append([r["id"], r["verdict"], commas(float(r["T_cand"])),
                      f"{r['bits']:.2f}" if r["bits"] else "0.00",
                      f"{r['ev']:.3e}" if r["ev"] else "0",
                      dm.human_time(r["wall_eco"]) if r["ev"] else "0",
                      dm.human_time(r["wall_spot"]) if r["ev"] else "0",
                      f"{r['mwh']:.4g} H" if r["mwh"] else "0",
                      r["tier"], r["path"], f"**{r['decision']}**"])
    B.append(md(["fx", "verdict", "T_cand", "bits", "ev", "wall@ECO 13 kW",
                 "wall@SPOT 130 kW", "MWh (H)", "tier", "path", "decision"], trows))

    B.append("### F.4.1 Per-fixture records\n")
    for r in rows:
        ev = float(r["ev"])
        lines = [f"**{r['id']} — {r['verdict']} → {r['decision']}** ({r['label']})",
                 "",
                 f"- `T_budget` 1e18 ev; `T_cand` {commas(float(r['T_cand']))}; "
                 f"bits {r['bits']:.4f}; ev {ev:.4e}; W {r['W']:.2f} u/candidate "
                 f"({r['fanout_mode']})",
                 f"- wall {dm.human_time(r['wall_eco']) if r['ev'] else '0'} at ECO (13 kW) / "
                 f"{dm.human_time(r['wall_spot']) if r['ev'] else '0'} at SPOT (130 kW); "
                 f"{r['mwh']:.4g} MWh {J_PER_EV_TAG} (construction identity, not a "
                 f"calibration); cost {dm.money(r['cost_usd_eco'])} ECO / "
                 f"{dm.money(r['cost_usd_spot'])} SPOT at ${SPOT_USD_PER_MWH:.0f}/MWh",
                 f"- tier {r['tier']} (claimed {r['tier_claimed']}"
                 + (", re-quote S-R5" if r["requote"] else "") + f"); path {r['path']} "
                 f"{r['path_name']} — {r['path_why']}"
                 + (f"; badge **{r['badge']}** ({r['md_branch']})" if r["badge"] else ""),
                 f"- binding: {r['binding']}; flags: {', '.join(r['flags']) or 'none'}",
                 f"- decision: **{r['decision']}** — {r['reason']}",
                 f"- falsifier: {r['falsifier']}"]
        if r["decision"] == "QUOTE":
            btc_floor = MARGIN_FLOOR * float(r["cost_usd"]) / (float(r["fee_sats"]) / 1e8)
            lines.append(f"- fee: {commas(float(r['fee_sats']))} sats at "
                         f"{r['fee_rate_bps']:.0f} bps PROVISIONAL; margin "
                         f"{r['margin_ratio']:.3g}x on the declared {r['fleet']} fleet "
                         f"(ECO {r['margin_eco']:.3g}x, SPOT {r['margin_spot']:.3g}x)")
            lines.append(f"- re-quote floor: margin 2.5x holds iff btc_usd >= ${btc_floor:,.0f}"
                         f" (at {r['fee_rate_bps']:.0f} bps, {r['fleet']} fleet)")
        if r["verdict"] == "FEASIBLE-EXPENSIVE":
            rate_floor = (MARGIN_FLOOR * float(r["cost_usd"]) * 1e8
                          / (float(r["v_sats"]) * float(r["btc_usd"])) * 1e4)
            lines.append(f"- fee: {commas(float(r['fee_sats']))} sats at "
                         f"{r['fee_rate_bps']:.0f} bps PROVISIONAL; margin "
                         f"{r['margin_ratio']:.3g}x on the declared {r['fleet']} fleet "
                         f"(ECO {r['margin_eco']:.3g}x, SPOT {r['margin_spot']:.3g}x)")
            lines.append(f"- re-quote floor: margin 2.5x holds iff fee_rate >= "
                         f"{rate_floor:.0f} bps (v_sats and btc_usd fixed)")
        B.append("\n".join(lines))

    B.append("## F.5 F1 — intake sheet\n\n"
             "Fixed fields, one sentinel (`MISSING`), demand-driven completeness: a "
             "field is required **iff the binding path reads it**. `MISSING` is never "
             "guessed and never defaulted. `b_pass` is a BAND `[b_lo, b_hi]`, not a "
             "point: both ends are classified and the worse end binds, so a straddling "
             "band yields the worse class plus a `band:straddle` flag.")
    B.append(md(["field", "type", "required when", "note"],
                [["engagement_id, artifact_label", "str", "always", "synthetic label only"],
                 ["mode", "M1-M4", "verdict > RANK-0", "M4 = combinatorial sieve"],
                 ["n_words", "12 | 24", "always", "checksum bits 4 / 8"],
                 ["k_claimed", "int", "never", "reported, never priced"],
                 ["k_actual", "int", "verdict > RANK-0", "counted on the artifact (F3)"],
                 ["fanout_mode", "SINGLE_PRED | FULL_FANOUT", "verdict > RANK-0", "declared per row"],
                 ["b_pass_lo, b_pass_hi", "int band", "always", "2^b re-opening; RANK-0 only at [0,0]"],
                 ["rank0_flags[]", "flag set", "always", "resolved in canonical order (F3)"],
                 ["has_xpub, has_child_priv", "bool", "always", "L1 / L2 levers"],
                 ["tier_claimed, tier_verified", "T0-T4", "always", "differ => re-quote"],
                 ["v_sats", "int", "verdict == FEASIBLE", "fee basis"],
                 ["swept_n, swept_hit", "int", "verdict == FEASIBLE", "pricing only (F6)"],
                 ["fleet", "ECO | SPOT", "always", "both walls are always reported"],
                 ["md_branch", "PRE-SIGNED-2OF2 | DEFAULT-S2 | S1-FIRST-MOVER",
                  "T1+L2 only", "MUTUAL DERIVE sequencing (S-R3)"],
                 ["c_kdf_ns, mem_bytes", "int | MISSING", "diagnostics only", "never gates"]]))

    B.append("## F.6 F3 — flag order\n\n"
             "Fixed order, stop at the first hit: `path_mismatch`, `wrong_tool`, "
             "`xpub_plus_child`, `word_extra`, `word_shuffled`, `one_word_typo`. The "
             "first four can reach T=1; the last two are rank-2 reductions (3-7 orders) "
             "and must never short-circuit. Input order is irrelevant — FX-1 supplies "
             "its flags unordered and the resolver still stops at `xpub_plus_child`, "
             "never reaching the two rank-2 flags.")
    f3 = []
    for f in FLAG_ORDER:
        f3.append([f, "yes" if f in EXACT_FLAGS else ("T=1 given A2" if f == "xpub_plus_child"
                  else ("T=1 given ordered words" if f == "word_extra" else "no")),
                   "stop" if f in EXACT_FLAGS or f in ("xpub_plus_child", "word_extra") else "continue"])
    B.append(md(["flag", "T=1?", "resolver action"], f3))
    B.append(md(["fx", "k_claimed", "k_actual", "bits@claimed", "bits@actual",
                 "verdict@claimed", "verdict@actual"],
                [["FX-4", 3, 4, f"{math.log2(candidate_count('M4', 12, 3)):.2f}",
                  f"{math.log2(candidate_count('M4', 12, 4)):.2f}",
                  Classify(dict(FX[3], k_actual=3))["verdict"], rows[3]["verdict"]]]))
    B.append("The artifact's k is counted, not accepted. FX-4 was quoted at the "
             "claimed k=3 and aborts at the actual k=4; FX-5 aborts at k=5 and would "
             "be WALL, not INFEASIBLE, at k=4. The direction of the error does not "
             "matter — only the counted k is priced.")

    B.append("## F.7 F6 — sweep fingerprint\n\n"
             "N is stated explicitly and is a required field: `swept_n` addresses in "
             "the fingerprint, `swept_hit` spent. Swept iff `swept_hit == swept_n`. "
             "The screen is a **pricing** input (swept = no fee), never permission: "
             "it moves no compute class (`axis_class`), no tier and no path (A9). It "
             "moves only the quote class, because zero realisable value means no "
             "price clears the 2.5x floor.")
    B.append(md(["fx", "swept_n", "swept_hit", "swept", "fee_sats", "axis_class",
                 "verdict", "decision"],
                [["FX-2 (as filed)", 4, 1, "no", commas(float(rows[1]["fee_sats"])),
                  rows[1]["axis_class"], rows[1]["verdict"], rows[1]["decision"]],
                 ["FX-2 (4/4 counterfactual)", 4, 4, "yes", "0",
                  Classify(dict(FX[1], swept_hit=4))["axis_class"],
                  Classify(dict(FX[1], swept_hit=4))["verdict"],
                  settle(dict(FX[1], swept_hit=4), Classify(dict(FX[1], swept_hit=4)))["decision"]]]))

    B.append("## F.8 Fee and abort arithmetic — FX-2, the QUOTE row")
    q = rows[1]
    fee_usd = float(q["fee_sats"]) / 1e8 * float(q["btc_usd"])
    B.append(md(["step", "expression", "value"],
                [["1 fee_sats", "fee_rate x v_sats = 0.05 x 100,000,000", commas(float(q["fee_sats"]))],
                 ["2 fee_usd", "fee_sats/1e8 x btc_usd = 0.05 x 100,000", dm.money(fee_usd)],
                 ["3 cost ECO", f"ev x 1.3e-7 J/ev / 3.6e9 x 1e3 x $0.05/kWh", dm.money(q["cost_usd_eco"])],
                 ["4 margin_ratio", f"{dm.money(fee_usd)} / {dm.money(q['cost_usd_eco'])}", f"{q['margin_ratio']:.1f}x"],
                 ["5 gate", f"margin >= {MARGIN_FLOOR}", "PASS"],
                 ["6 btc floor", f"2.5 x cost / (fee_sats/1e8)", f"${2.5*float(q['cost_usd_eco'])/(float(q['fee_sats'])/1e8):,.0f}"]]))

    B.append("### F.8.1 SPOT energy axis — one rate, both layers\n\n"
             "A rented part draws 400 W and costs $0.25/part-hour. So 0.400 kW x 1 h = "
             "**0.4 kWh per part-hour**, and $0.25 / 0.4 kWh = $0.625/kWh = "
             f"**${SPOT_USD_PER_MWH:.0f}/MWh**. The 09C-3 changelog bump and re-pin "
             "moved the frozen model onto this same rate, so both columns below are "
             "the same axis by construction: `cost_usd_spot` is `energy_mwh x $625/MWh` "
             "and `cost_usd_spot_frozen` is `dm.usd(ev,'SPOT')`, whose rate is now "
             "$625/MWh. The superseded $19.23/MWh axis is no longer computed and the "
             "old x32.5 ratio no longer describes any column in this ledger.")
    k4 = next(r for r in rows if r["id"] == "FX-4")
    B.append(md(["quantity", "09C-3 axis", "cross-check: dm.usd(ev,'SPOT')"],
                [["SPOT cost, k=4/12w SINGLE_PRED",
                  dm.money(float(k4["cost_usd_spot"])),
                  dm.money(float(k4["cost_usd_spot_frozen"]))],
                 ["implied $/MWh", f"${SPOT_USD_PER_MWH:.0f}", f"${SPOT_USD_PER_MWH:.0f}"],
                 ["ratio between columns", "x1.00", "x1.00"],
                 ["energy per part-hour implied", "0.4 kWh", "0.4 kWh"],
                 ["ev/s implied at 1.3e-7 J/ev", "3.08e9", "3.08e9"]]))
    B.append("The frozen GPU-hr axis once billed one part-hour per 1e11 units, which at "
             "the frozen 1.3e-7 J/ev implies **13 kW**, not 400 W. That artifact was "
             "reported by Lane F, then cleared by 09C-3: the frozen §5.5.1 and "
             "`usd(ev,'SPOT')` now bill $625/MWh. Consequence for quoting is unchanged: "
             "SPOT is 12.5x dearer per MWh than ECO ($625 vs $50), so 10x the "
             "throughput is not 10x the economy — throughput is not cost.")

    B.append("### F.8.2 `J_per_ev` tag and the construction identity\n\n"
             f"`J_per_ev = 1.3e-7` is tagged **{J_PER_EV_TAG}**. The identity "
             "`energy == wall x fleet_power` holds because `power := rate x j_per_ev` and "
             "`energy := ev x j_per_ev` — it is algebra, not measurement. It proves the "
             "two profiles are internally consistent with one constant; it proves "
             "nothing about real joules, real wall draw or real cost. Every MWh in this "
             "ledger carries the tag for that reason.")

    B.append("### F.8.3 F4 viability floor — break-even notional\n\n"
             "`fee_sats = fee_rate x v_sats` is success-only, so the margin gate is a "
             "condition on the **notional**, not on the work: "
             "`margin >= 2.5  <=>  v_sats >= 2.5 x fleet_cost / fee_rate`. At 500 bps "
             "(0.05) this is 50x the fleet cost.")
    fl = []
    for kk in (3, 4):
        for fm in ("SINGLE_PRED", "FULL_FANOUT"):
            if fm == "FULL_FANOUT" and kk >= 4:
                fl.append([kk, fm, "retired", "—", "—", "—", "—"])
                continue
            cc = candidate_count("M4", 12, kk) * dm.w_per_candidate(fm)
            m = dm.mwh(cc, "ECO")
            ce, cs = m * 1e3 * 0.05, m * SPOT_USD_PER_MWH
            fl.append([kk, fm, f"{m:.4g}", dm.money(ce), dm.money(cs),
                       dm.money(2.5 * ce / 0.05), dm.money(2.5 * cs / 0.05)])
    B.append(md(["k", "mode", "MWh (H)", "cost ECO", "cost SPOT @625",
                 "v_floor ECO", "v_floor SPOT"], fl))
    B.append("At k=4/12w SINGLE_PRED the floors are **~$1.89M on ECO** (2.5 x $37.8k / "
             "0.05) and **~$23.60M on SPOT** (2.5 x $472k / 0.05). The k=4 engagement is "
             "therefore not merely slow, it is unsellable below a nine-figure-sat "
             "notional on either fleet — and on SPOT it needs 12.5x more. This is the "
             "F4 falsifier expressed as a price: the row aborts on energy *before* the "
             "floor is consulted, so the floor is a viability statement about the "
             "engagement, not a rescue.")

    B.append("### F.8.4 `FULL_FANOUT` retired at k >= 4\n\n"
             "**Rule:** `FULL_FANOUT` is forbidden at k >= 4. Reason: at k=4 the "
             "SINGLE_PRED cell is already 20.1x over the 1e18 ev budget, and the mode "
             "multiplies ev by exactly 10 — it cannot turn a WALL into anything else, "
             "so it buys nothing and prices a ten-times-exceeded budget. The row is "
             "graded at SINGLE_PRED and the request is recorded as "
             "`fanout:retired(k>=4)`, not honoured silently.")
    rq = Classify(dict(FX[3], fanout_mode="FULL_FANOUT"))
    B.append(md(["k", "requested", "graded", "ev", "verdict", "flags"],
                [[4, "FULL_FANOUT", rq["fanout_mode"], f"{rq['ev']:.4e}",
                  rq["verdict"], ", ".join(rq["flags"])],
                 [4, "SINGLE_PRED", "SINGLE_PRED", f"{rows[3]['ev']:.4e}",
                  rows[3]["verdict"], ", ".join(rows[3]["flags"]) or "none"],
                 [3, "FULL_FANOUT", "FULL_FANOUT", f"{rows[2]['ev']:.4e}",
                  rows[2]["verdict"], "allowed"]]))

    B.append("## F.9 Diagnostics (not fixtures)\n")
    band = []
    for f in (FX[0], FX[1]):
        for hi in (0, 8):
            c = Classify(dict(f, b_pass_hi=hi))
            band.append([f["id"], f"[0,{hi}]", c["band_lo_verdict"], c["band_hi_verdict"],
                         f"{commas(float(c['T_cand']))}", c["verdict"],
                         "yes" if c["band_straddle"] else "no"])
    B.append(md(["fx", "band", "at b_lo", "at b_hi", "T_cand", "graded", "straddle"], band))
    B.append(md(["fx", "verdict", "worse-end rule"],
                [["FX-1", "RANK-0 at [0,0]", "at [0,8] the same row is FEASIBLE T=256 — "
                  "RANK-0 is a statement about the whole secret, passphrase included"],
                 ["FX-2", "FEASIBLE at [0,0]", "at [0,8] it grades WALL: 256x re-opening "
                  "exceeds 1e18 ev, so the worse end binds"]]))

    B.append("## F.10 Machine-checked invariants\n")
    B.append(md(["#", "invariant", "state"],
                [[i + 1, n, "PASS" if ok else "FAIL"] for i, (n, ok) in enumerate(checks)]))
    B.append(f"{sum(1 for _, ok in checks if ok)}/{len(checks)} assertions hold.")

    B.append("## F.11 Refused to model\n\n"
             "- No signing, no broadcast, no custody operation. Every path is a shape; "
             "where a step would need a real signature to be meaningful, the record "
             "stops at the description.\n"
             "- No legal opinion, no jurisdiction claim, no contract terms (S4).\n"
             "- No market claim: `fee_rate` 500 bps and `btc_usd` 100,000 are "
             "PROVISIONAL input parameters, not prices observed anywhere.\n"
             "- No prior over the candidate, no target reconnaissance, no template "
             "inventory (COST_MODEL.md §6).\n"
             "- No sixth verdict: the frozen ladder makes FEASIBLE-EXPENSIVE "
             "unreachable on compute (k=3 FEASIBLE, k=4 WALL), so the class is defined "
             "on margin. If a compute-side 'expensive but possible' band is ever "
             "wanted, it is a new class and is not invented here.")
    return "\n\n".join(B) + "\n"


def _fx6(evidence: bool) -> Dict[str, object]:
    """FX-6 in both evidence states.  Same row, one field differs."""
    return {"id": "FX-6", "label": "synthetic: 4 of 24 words unknown, slots numbered",
            "mode": "M4", "n_words": 24, "k_claimed": 4, "k_actual": 4,
            "fanout_mode": "SINGLE_PRED", "b_pass_lo": 0, "b_pass_hi": 0,
            "rank0_flags": [], "has_xpub": False, "has_child_priv": False,
            "tier_claimed": "T2", "tier_verified": "T2",
            "positions_known": True, "has_slot_evidence": evidence,
            "m_slots": 24, "v_sats": 1_000_000, "swept_n": 1, "swept_hit": 0,
            "fleet": "ECO", "c_kdf_ns": MISSING, "mem_bytes": MISSING}


def render_appendix() -> str:
    """Appendix R-1 — ``positions_known``, exact integers, and the evidence gate.

    Appended AFTER F.12 so that F.1-F.12 stay byte-identical.
    """
    A: List[str] = []
    A.append("## Appendix R-1 — `positions_known`: exact integers and the "
             "slot-evidence gate\n\n"
             "STATUS: **INTEGRATION APPLIED** (2026-12-13). Two new fields on "
             "`Classify()` and on the F1 intake sheet (schema delta in R-1.6): "
             "`positions_known: bool = False` and `m_slots: int | None = None`. "
             "F.1-F.12 above are unchanged; this appendix is additive.")

    A.append("### R-1.1 Why the count is exact: A2(a)'s final-word bijection\n\n"
             "With one unknown word left, its 11 checksum-carrying low bits are "
             "fixed by the other words plus the target checksum, so exactly "
             "`2**(11 - CS)` completions survive: **128 at n=12** (CS=4) and "
             "**8 at n=24** (CS=8). The other `k-1` unknown words are free (2048 "
             "each), so `T_cand = 2048**(k-1) * 2**(11-CS) = 2048**k // 2**CS` "
             "**exactly** — an integer identity, not a binomial estimate. That is "
             "why `pos_factor` is multiplied in *before* the checksum division and "
             "never divided out afterwards.")

    cells = [(4, 12), (4, 24), (5, 12)]
    trows = []
    for k, n in cells:
        pos = Classify(_cell_row(k, n, True))
        neg = Classify(_cell_row(k, n, False))
        days = pos["ev"] / 1e11 / 86400.0
        trows.append([f"k={k}/{n}w", pos["pos_factor"], f"{pos['T_cand_exact']:,}",
                      f"2**{pos['T_cand_exact'].bit_length() - 1}",
                      f"{pos['ev']:.3e}",
                      (f"{days:.2f} d" if days < 400 else dm.human_time(days * 86400)),
                      neg["verdict"], pos["verdict"]])
    A.append("### R-1.2 The three flipped reference cells\n\n"
             "`positions_known=True` with slot evidence. The last two columns are "
             "the same artifact graded without slot knowledge.")
    A.append(md(["cell", "pos_factor", "T_cand (exact int)", "as power of two",
                 "ev", "wall @ECO", "without slots", "with slots"], trows))
    A.append("Asserted as integer equality, not a tolerance: "
             "`T_cand(k=4,n=12,positions_known=True,b=0) == 2**40 == "
             "1,099,511,627,776`, `T_cand(k=4,n=24,...) == 2**36 == "
             "68,719,476,736`, `T_cand(k=5,n=12,...) == 2**51 == "
             "2,251,799,813,685,248`. These are exact powers of two, so any float "
             "drift would be immediately visible.")
    A.append("The k=4/24w cell carries a **restored 16x checksum advantage**: at 24 "
             "words CS=8 divides by 2**8 rather than 2**4, so the same k costs 16x "
             "fewer candidates than at 12 words. 0.31 d, not 4.89 d. k=5/12w moves "
             "INFEASIBLE(space) -> **WALL(energy)**: 2**51 candidates are 60.63 -> "
             "51.00 bits, inside the space ceiling, but 8.65e19 ev is 86.5x the "
             "1e18 budget. It is still an ABORT.")

    posr = _fx6(True)
    negr = _fx6(False)
    cp, cn = Classify(posr), Classify(negr)
    sp, sn = settle(posr, cp), settle(negr, cn)
    A.append("### R-1.3 FX-6, constructed in both evidence states (the gate closes)\n\n"
             "Same artifact, same k, same tier. The only difference is "
             "`has_slot_evidence`. A gate that has never been seen to close is not "
             "a gate.")
    A.append(md(["state", "has_slot_evidence", "positions_known (after F3)",
                 "pos_factor", "T_cand", "ev", "verdict", "decision"],
                [["FX-6 positive", "True", "True", f"{cp['pos_factor']:,}",
                  f"{int(cp['T_cand']):,}", f"{cp['ev']:.3e}", cp["verdict"],
                  sp["decision"]],
                 ["FX-6 negative", "False", "False (forced)", f"{cn['pos_factor']:,}",
                  f"{int(cn['T_cand']):,}", f"{cn['ev']:.3e}", cn["verdict"],
                  sn["decision"]]]))
    A.append(f"`pos_factor` goes **1 -> {cn['pos_factor']:,}** (`comb(24,4)`) and the "
             f"verdict flips **{cp['verdict']} -> {cn['verdict']}** "
             f"({sp['decision']} -> {sn['decision']}). The negative is not a "
             "rejection of the artifact; it is the same artifact priced honestly, "
             "and it aborts on energy.")

    A.append("### R-1.4 The hazard is asymmetric — and worse than overstating\n\n"
             "`positions_known=True` on unindexed words omits **494** placements at "
             "12 words (`comb(12,4) - 1`) and **10,625** at 24 words "
             "(`comb(24,4) - 1`). The engagement is then quoted FEASIBLE and burns "
             "**4.89 d / 0.31 d** of compute before missing the true target set: a "
             "confident wrong result, not a refusal. That is strictly worse than "
             "overstating k, which aborts up front. `positions_known` is therefore "
             "an **artifact property with an evidence requirement**, not a client "
             "assertion — the same hazard class as `b_pass`, with a different "
             "mitigation, because slot knowledge is inspectable and recollection "
             "is not.")

    A.append("### R-1.5 `Admit()` rule change\n\n"
             "`k_claimed == 4` is admitted iff `positions_known is True` **and** "
             "`has_slot_evidence is True` (4.89 d at 12w, 0.31 d at 24w, both "
             "inside the 1e18 ev budget). `k_claimed == 4` without both flags stays "
             "`DEFER_STAGE5(k_claimed>=4)`, as does every `k_claimed >= 5`. The "
             "deferral is unchanged in reason string so existing callers and the "
             "F1-REAL-002 record are unaffected.")

    A.append("### R-1.6 F1 intake schema delta\n\n"
             "F.5 is byte-frozen, so the two new fields are recorded here:")
    A.append(md(["field", "type", "required when", "note"],
                [["positions_known", "bool (default False)",
                  "always read; priced only at k >= 1",
                  "artifact property, NOT a client assertion"],
                 ["m_slots", "int | None (default n)",
                  "optional; requires k <= m_slots <= n",
                  "narrows the placement universe; pos_factor = comb(m_slots, k)"],
                 ["has_slot_evidence", "bool (default False)",
                  "required for positions_known=True",
                  "numbered slot grid or indexed partial at tier <= T2"],
                 ["word_dropped", "bool",
                  "intake-only signal",
                  "n-k unindexed words => forces positions_known=False"]]))
    return "\n\n".join(A)


def _cell_row(k: int, n: int, positions_known: bool) -> Dict[str, object]:
    """A reference cell: enough v_sats to clear the 2.5x margin floor."""
    return {"mode": "M4", "n_words": n, "k_claimed": k, "k_actual": k,
            "fanout_mode": "SINGLE_PRED", "b_pass_lo": 0, "b_pass_hi": 0,
            "rank0_flags": [], "has_xpub": False, "has_child_priv": False,
            "tier_claimed": "T2", "tier_verified": "T2",
            "positions_known": positions_known,
            "has_slot_evidence": positions_known, "m_slots": n,
            "v_sats": 100_000_000, "swept_n": 1, "swept_hit": 0,
            "fleet": "ECO", "c_kdf_ns": MISSING, "mem_bytes": MISSING}


def main() -> None:
    rows, checks = build()
    text = render(rows, checks)
    if "--write" in sys.argv:
        text = text + "\n" + render_appendix()
        (HERE / "LEDGER.md").write_text(text, encoding="utf-8", newline="\n")
        out = [{k: (v if not isinstance(v, float) or math.isfinite(v) else str(v))
                for k, v in r.items() if k != "rank0_flags"} for r in rows]
        (HERE / "ledger.json").write_text(
            json.dumps(out, indent=2, sort_keys=True, default=str) + "\n",
            encoding="utf-8", newline="\n")
        print(f"wrote {HERE/'LEDGER.md'} and ledger.json")
    else:
        sys.stdout.write(text)
    if not all(ok for _, ok in checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
