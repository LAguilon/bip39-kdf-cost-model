#!/usr/bin/env python3
"""F4.1 — the pointwise partition invariant for ``regime_intervals``.

THE DEFECT (found by N-1, confirmed here): ``regime_intervals`` used ``a < b`` for the
WALL and INFEASIBLE branches and ``a <= b`` for FEASIBLE.  A degenerate band ``{x}``
with ``x > b_wall`` therefore returned ``[]`` — the disclosure vanished while the
verdict (graded at ``hi``) was unaffected.  All five shipped fixtures use ``lo = hi = 0``,
which lands in FEASIBLE and hid the hole.

THE FIX IS NOT ``a <= b`` EVERYWHERE.  With ``<=`` in all three branches, ``{b_wall}``
would emit *two* pieces (FEASIBLE and WALL) and ``{b_infeas}`` two more (WALL and
INFEASIBLE), because the boundary point is closed in the lower set and open in the
upper one.  The invariant is not "non-empty", it is **exactly one**:

    for every b, len(regime_intervals(row, b, b)) == 1

and the piece that comes back must be the regime that owns ``b``, read with the same
closed/open convention the three sets use at their own boundaries:
``b_wall`` in FEASIBLE, ``b_infeas`` in WALL.

Zero third-party imports; the only imports are stdlib plus the module under test.
Run: PYTHONDONTWRITEBYTECODE=1 python3 lane_f/spec_F4.py   # exit 0 iff all pass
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

CHECKS: List[Tuple[str, bool]] = []


def chk(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok)))
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"   [{detail}]"))


def _row(n_words: int = 24, k: int = 0) -> Dict[str, object]:
    return {"mode": "M4", "n_words": n_words, "k_claimed": k, "k_actual": k,
            "fanout_mode": "SINGLE_PRED", "b_pass_lo": 0, "b_pass_hi": 0,
            "rank0_flags": [], "has_xpub": False, "has_child_priv": False,
            "tier_claimed": "T3", "tier_verified": "T3",
            "v_sats": 1_001_900, "swept_n": 1, "swept_hit": 0, "fleet": "ECO"}


def _contains(piece: Dict[str, object], b: float) -> bool:
    """Membership, read with the *actual* meaning of the two flags.

    ``open_lo`` is a genuine exclusion: it is set exactly when the piece begins at a
    regime boundary that the lower regime already owns (``a == b_wall`` for WALL,
    ``a == b_infeas`` for INFEASIBLE), so ``b == b_lo`` is *not* in the piece.

    ``open_hi`` is NOT an exclusion.  It is set exactly when ``b_hi <`` the regime's
    own upper boundary, i.e. when the *band* truncated the piece — and the band's
    ``hi`` is by construction inside the band.  Reading ``open_hi`` as "excludes
    b_hi" is the bug this docstring exists to prevent; it would make every
    all-FEASIBLE band `[lo, hi]` fail to cover its own ``hi``.
    """
    lo, hi = float(piece["b_lo"]), float(piece["b_hi"])  # type: ignore[arg-type]
    lo_ok = b > lo if piece["open_lo"] else b >= lo
    return lo_ok and b <= hi


def reference(b: float, b_wall: float, b_infeas: float) -> str:
    """The three sets as *defined*: (-inf, b_wall], (b_wall, b_infeas], (b_infeas, inf)."""
    if b <= b_wall:
        return "FEASIBLE"
    if b <= b_infeas:
        return "WALL"
    return "INFEASIBLE"


def main() -> int:
    row = _row()
    b_wall, b_infeas = C.cost_thresholds(row)

    # --- 0. the axes this test is written against -----------------------------
    chk("0a b_wall == 44.56483543568528 (k=0, SINGLE_PRED)",
        abs(b_wall - 44.56483543568528) < 1e-12, f"{b_wall!r}")
    chk("0b b_infeas == log2(1e18) == 59.794705707972525",
        abs(b_infeas - 59.794705707972525) < 1e-12, f"{b_infeas!r}")

    # --- 1. the three named cases from the brief ------------------------------
    for b, want in ((44, "FEASIBLE"), (46, "WALL"), (60, "INFEASIBLE")):
        got = C.regime_intervals(row, b, b)
        chk(f"1 {b} -> [{want}] (len 1)",
            len(got) == 1 and got[0]["regime"] == want,
            f"{[g['regime'] for g in got]}")

    # --- 2. the boundary points, as degenerate bands --------------------------
    got = C.regime_intervals(row, b_wall, b_wall)
    chk("2a {b_wall} -> [FEASIBLE], exactly one piece",
        len(got) == 1 and got[0]["regime"] == "FEASIBLE", f"{[g['regime'] for g in got]}")
    got = C.regime_intervals(row, b_infeas, b_infeas)
    chk("2b {b_infeas} -> [WALL], exactly one piece",
        len(got) == 1 and got[0]["regime"] == "WALL", f"{[g['regime'] for g in got]}")
    got = C.regime_intervals(row, b_wall + 1e-9, b_wall + 1e-9)
    chk("2c {b_wall + 1e-9} -> [WALL]", len(got) == 1 and got[0]["regime"] == "WALL",
        f"{[g['regime'] for g in got]}")
    got = C.regime_intervals(row, b_infeas + 1e-9, b_infeas + 1e-9)
    chk("2d {b_infeas + 1e-9} -> [INFEASIBLE]",
        len(got) == 1 and got[0]["regime"] == "INFEASIBLE", f"{[g['regime'] for g in got]}")

    # --- 3. THE INVARIANT: every b in [0, 128], exactly one piece, correct ----
    bad_len, bad_regime, bad_cover = [], [], []
    for b in range(0, 129):
        got = C.regime_intervals(row, b, b)
        if len(got) != 1:
            bad_len.append((b, [g["regime"] for g in got]))
            continue
        want = reference(float(b), b_wall, b_infeas)
        if got[0]["regime"] != want:
            bad_regime.append((b, got[0]["regime"], want))
        if not _contains(got[0], float(b)):
            bad_cover.append((b, got[0]))
    chk("3a 129/129 point bands return exactly one piece", not bad_len, f"{bad_len[:6]}")
    chk("3b 129/129 pieces name the regime that owns b", not bad_regime, f"{bad_regime[:6]}")
    chk("3c 129/129 pieces actually contain b under their flags",
        not bad_cover, f"{bad_cover[:6]}")

    # --- 3d. open_hi never excludes: it marks truncation by the band ----------
    bad_flag = []
    for lo in range(0, 129):
        for hi in range(lo, 129):
            for p in C.regime_intervals(row, lo, hi):
                if p["open_hi"] and reference(float(p["b_hi"]), b_wall, b_infeas) != p["regime"]:
                    bad_flag.append((lo, hi, p))
                if p["open_lo"] and p["b_lo"] == p["b_hi"]:
                    bad_flag.append((lo, hi, p))
    chk("3d open_hi marks truncation, never exclusion; no open point piece",
        not bad_flag, f"{bad_flag[:3]}")

    # --- 4. non-degenerate bands: measure-exact, ordered, disjoint, labelled ---
    errs = []
    for lo in range(0, 129):
        for hi in range(lo + 1, 129):
            pieces = C.regime_intervals(row, lo, hi)
            if not pieces:
                errs.append((lo, hi, "empty"))
                continue
            total = sum(float(p["b_hi"]) - float(p["b_lo"]) for p in pieces)
            if abs(total - (hi - lo)) > 1e-9:
                errs.append((lo, hi, f"length {total} != {hi - lo}"))
            order = [p["regime"] for p in pieces]
            rank = {"FEASIBLE": 0, "WALL": 1, "INFEASIBLE": 2}
            if order != sorted(order, key=rank.get):
                errs.append((lo, hi, f"order {order}"))
            for a, b2 in zip(pieces, pieces[1:]):
                if float(a["b_hi"]) != float(b2["b_lo"]):
                    errs.append((lo, hi, "gap/overlap"))
            # every interior integer point is covered by exactly one piece
            for b in range(lo, hi + 1):
                hits = [p for p in pieces if _contains(p, float(b))]
                if len(hits) != 1 or hits[0]["regime"] != reference(float(b), b_wall, b_infeas):
                    errs.append((lo, hi, f"point {b} covered {len(hits)}x"))
                    break
    chk("4 all 8,385 bands [lo<hi] partition [lo,hi] exactly", not errs, f"{errs[:4]}")

    # --- 5. the shipped fixture band {0} is unchanged by the fix --------------
    got = C.regime_intervals(row, 0, 0)
    chk("5 {0} keeps the pre-fix record (FEASIBLE, open_hi=True)",
        got == [{"regime": "FEASIBLE", "b_lo": 0.0, "b_hi": 0.0,
                 "open_lo": False, "open_hi": True}], f"{got}")

    ok = all(c[1] for c in CHECKS)
    print(f"\n{sum(1 for c in CHECKS if c[1])}/{len(CHECKS)} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
