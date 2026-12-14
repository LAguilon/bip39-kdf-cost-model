#!/usr/bin/env python3
"""Lane F — Stage 2 verification gate.  Tests only; no ledger content is rewritten.

Five criteria, each with a negative case *and* a positive control:

  C1  five fixtures cover the five verdicts; D-DIAG everywhere, D-SETTLE stamped
      PROVISIONAL exactly where a fee appears.
  C2  no row is RANK-0 with b_pass > 0 — proved by constructing the violation
      (FX-1 at b_pass 8 -> T=256, FEASIBLE).
  C3  no quote without a settlement path — constructed path=None is rejected at
      the emission boundary, not emitted.
  C4  MUTUAL DERIVE badge on T1+L2 with the pre-signed 2-of-2 primary rule in the
      resolver.
  C5  short-circuit: kdf_calls == 0 when FX-1 returns RANK-0, with a live counter
      (FX-2 > 0), an armed sentinel that trips on a forced non-RANK-0 path, and a
      mutation that removes the early return and shows the C5 assertion fail.

Naming note: ``classify.py`` has no function called ``kdf_evals()``.  The KDF
arithmetic actually executed on the non-RANK-0 path is ``candidate_count()``
(module-level) and ``dm.w_per_candidate()`` (frozen arithmetic), plus
``math.log2`` for the bit budget.  The counter and sentinel sit on those, i.e.
on the real executed path — not on a copy the classifier would bypass.

Run: python3 lane_f/tests_shortcircuit.py
Exit 0 iff every check passes.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import classify as C  # noqa: E402

# --------------------------------------------------------------- test plumbing

FAILS: List[Tuple[str, str]] = []
PASSES: List[str] = []


def check(name: str, fn: Callable[[], None]) -> None:
    try:
        fn()
    except AssertionError as exc:
        FAILS.append((name, str(exc)))
        print(f"FAIL  {name}\n      {exc}")
    except Exception as exc:  # noqa: BLE001 - a crash is a failed check, not a pass
        FAILS.append((name, f"{type(exc).__name__}: {exc}"))
        print(f"ERROR {name}\n      {type(exc).__name__}: {exc}")
    else:
        PASSES.append(name)
        print(f"PASS  {name}")


class SentinelTripped(RuntimeError):
    """KDF arithmetic entered while a RANK-0 verdict was in flight."""


COUNTS: Dict[str, int] = {"candidate_count": 0, "w_per_candidate": 0,
                          "log2": 0, "mwh": 0}
# The sentinel arms on KDF arithmetic only: candidate enumeration, per-candidate
# work, and the bit budget.  ``dm.mwh`` is the energy axis applied to an already
# computed ev — it is counted (COUNTS["mwh"]) but never trips, because a linear
# conversion of ev=0 is not KDF work.  Both arms are reported below.
KDF_ARM = ("candidate_count", "w_per_candidate", "log2")
ARMED: Dict[str, bool] = {"on": False}


def reset() -> None:
    for k in COUNTS:
        COUNTS[k] = 0
    ARMED["on"] = False


def kdf_calls() -> int:
    return COUNTS["candidate_count"] + COUNTS["w_per_candidate"] + COUNTS["log2"]


class _Instrumented:
    """Module/function proxy: counts named attributes, trips the sentinel if armed."""

    def __init__(self, mod: Any, name: str) -> None:
        self._mod = mod
        self._name = name

    def __getattr__(self, attr: str) -> Any:
        target = getattr(self._mod, attr)
        if attr not in COUNTS:
            return target

        def wrapper(*a: Any, **k: Any) -> Any:
            COUNTS[attr] += 1
            if ARMED["on"] and attr in KDF_ARM:
                raise SentinelTripped(
                    f"KDF arithmetic entered while RANK-0 in flight: "
                    f"{self._name}.{attr}")
            return target(*a, **k)

        return wrapper


_ORIG = {"candidate_count": C.candidate_count, "dm": C.dm, "math": C.math}


def install() -> None:
    C.candidate_count = _Instrumented(C, "candidate_count").candidate_count  # type: ignore[assignment]
    C.dm = _Instrumented(_ORIG["dm"], "dm")          # type: ignore[assignment]
    C.math = _Instrumented(_ORIG["math"], "math")    # type: ignore[assignment]


def uninstall() -> None:
    C.candidate_count = _ORIG["candidate_count"]  # type: ignore[assignment]
    C.dm = _ORIG["dm"]                            # type: ignore[assignment]
    C.math = _ORIG["math"]                        # type: ignore[assignment]
    ARMED["on"] = False


# ------------------------------------------------------------------- the checks

def c5_counter_positive_control() -> None:
    """FX-2 (FEASIBLE) must move the counter, else every zero below is vacuous."""
    reset()
    c = C.Classify(C.FX[1])
    assert c["verdict"] == "FEASIBLE", c["verdict"]
    assert COUNTS["candidate_count"] > 0, "candidate_count never entered"
    assert COUNTS["w_per_candidate"] > 0, "dm.w_per_candidate never entered"
    assert COUNTS["log2"] > 0, "math.log2 never entered"
    print(f"      positive control FX-2: candidate_count={COUNTS['candidate_count']}, "
          f"w_per_candidate={COUNTS['w_per_candidate']}, log2={COUNTS['log2']}")


def c5_rank0_zero_calls() -> None:
    """FX-1 returns RANK-0 with zero KDF arithmetic on the executed path."""
    reset()
    c = C.Classify(C.FX[0])
    assert c["verdict"] == "RANK-0", c["verdict"]
    assert c["T_cand"] == 1.0, c["T_cand"]
    assert c["ev"] == 0.0, c["ev"]
    assert kdf_calls() == 0, f"KDF arithmetic executed: {dict(COUNTS)}"
    print(f"      FX-1: verdict={c['verdict']} T={c['T_cand']} ev={c['ev']} "
          f"kdf_calls={kdf_calls()} (cost-block mwh entries={COUNTS['mwh']}, ev=0)")


def c5_cost_block_observed() -> None:
    """Disclosed, not hidden: the RANK-0 path does enter dm.mwh, on ev=0.

    Canary assertion: exactly one entry, and it prices zero.  If the cost block
    is ever skipped or fed a non-zero ev on a RANK-0 row, this fails.
    """
    reset()
    c = C.Classify(C.FX[0])
    assert c["verdict"] == "RANK-0"
    assert COUNTS["mwh"] == 1, f"mwh entries on RANK-0 path: {COUNTS['mwh']}"
    assert c["ev"] == 0.0 and c["mwh"] == 0.0, (c["ev"], c["mwh"])
    assert COUNTS["candidate_count"] == 0 and COUNTS["w_per_candidate"] == 0
    print("      disclosed: dm.mwh entered once on the RANK-0 path with ev=0 -> "
          "0 MWh; candidate enumeration still zero")


def c5_sentinel_silent_on_rank0() -> None:
    """Armed sentinel does not fire for FX-1 — and FX-1 is still RANK-0."""
    reset()
    ARMED["on"] = True
    try:
        c = C.Classify(C.FX[0])
    finally:
        ARMED["on"] = False
    assert c["verdict"] == "RANK-0", c["verdict"]
    assert kdf_calls() == 0, f"sentinel armed but arithmetic ran: {dict(COUNTS)}"


def c5_sentinel_fires_on_forced_path() -> None:
    """Force a non-RANK-0 path with the sentinel armed: it must raise, not warn."""
    reset()
    probe = dict(C.FX[0], b_pass_hi=8)
    ARMED["on"] = True
    tripped = False
    try:
        C.Classify(probe)
    except SentinelTripped as exc:
        tripped = True
        print(f"      sentinel fired as designed: {exc}")
    finally:
        ARMED["on"] = False
    assert tripped, "sentinel did NOT fire on a forced non-RANK-0 path (dead wiring)"
    assert kdf_calls() > 0, "sentinel fired but the counter stayed at zero"


def c5_mutation_early_return_disabled() -> None:
    """Mutation: remove the RANK-0 early return and the C5 zero-call claim fails.

    The mutant is a real replacement of the executed ``_class_at``, not a copy
    the classifier bypasses.  With the early return gone, FX-1 reaches candidate
    enumeration and ``c5_rank0_zero_calls`` must fail; restoring the original
    restores both RANK-0 and the zero count.
    """
    def _class_at_mutant(row: Dict[str, object], b_pass: int) -> Dict[str, object]:
        hit = C.first_hit(row["rank0_flags"])  # type: ignore[arg-type]
        cls, t0, exactness = C.rank0_T(hit, int(row["n_words"]),  # type: ignore[arg-type]
                                       bool(row["has_xpub"]),
                                       bool(row["has_child_priv"]))
        T_cand = t0 * (2.0 ** b_pass)
        # MUTATION: the RANK-0 early return is removed.  Everything below is the
        # ordinary arithmetic path, reached even when T_cand <= 1.
        C._need(row, "mode", "n_words", "k_actual", "fanout_mode",
                "b_pass_lo", "b_pass_hi")
        reduced = t0 if cls is not None else 1.0
        n_cand = C.candidate_count(str(row["mode"]), int(row["n_words"]),
                                   int(row["k_actual"])) * reduced * (2.0 ** b_pass)
        W = C.dm.w_per_candidate(str(row["fanout_mode"]))
        bits = C.math.log2(n_cand) if n_cand > 0 else 0.0
        ev = n_cand * W
        if bits > C.dm.CEIL:
            verdict, binding = "INFEASIBLE", "space"
        elif ev > C.dm.EVM_BUDGET:
            verdict, binding = "WALL", "energy"
        elif ev / C.dm.FLEETS["ECO"]["ev_s"] > C.dm.EVM_BUDGET / C.dm.FLEETS["ECO"]["ev_s"]:
            verdict, binding = "WALL", "time"
        else:
            verdict, binding = "FEASIBLE", "alu"
        return {"verdict": verdict, "class": cls, "exactness": exactness,
                "hit": hit, "T_cand": n_cand, "bits": bits, "W": W, "ev": ev,
                "binding": binding, "flags": []}

    original = C._class_at
    C._class_at = _class_at_mutant  # type: ignore[assignment]
    try:
        reset()
        mutated = C.Classify(C.FX[0])
        assert mutated["verdict"] != "RANK-0", mutated["verdict"]
        assert kdf_calls() > 0, f"mutant executed no KDF arithmetic: {dict(COUNTS)}"
        print(f"      mutant: FX-1 -> {mutated['verdict']} T={mutated['T_cand']:.0f} "
              f"kdf_calls={kdf_calls()} (early return removed)")
        try:
            c5_rank0_zero_calls()
        except AssertionError as exc:
            print(f"      C5 zero-call check fails under mutation as required: {exc}")
        else:
            raise AssertionError("C5 zero-call check PASSED with the early return removed")
    finally:
        C._class_at = original  # type: ignore[assignment]

    reset()
    restored = C.Classify(C.FX[0])
    assert restored["verdict"] == "RANK-0" and kdf_calls() == 0, (
        restored["verdict"], dict(COUNTS))


def c2_bpass_demotion() -> None:
    """FX-1 at b_pass 8 is demoted: T=256, FEASIBLE, never RANK-0."""
    reset()
    probe = dict(C.FX[0], b_pass_hi=8, v_sats=1e8, swept_n=1, swept_hit=0)
    c = C.Classify(probe)
    assert c["verdict"] != "RANK-0", f"RANK-0 survived b_pass=8: {c['verdict']}"
    assert c["T_cand"] == 256.0, c["T_cand"]
    assert c["verdict"] == "FEASIBLE", c["verdict"]
    assert c["band_lo_verdict"] == "RANK-0" and c["band_hi_verdict"] == "FEASIBLE"
    assert c["band_straddle"] is True
    # strict violation: the whole band at 8, not just the top
    c2 = C.Classify(dict(probe, b_pass_lo=8))
    assert c2["verdict"] == "FEASIBLE" and c2["T_cand"] == 256.0, (c2["verdict"], c2["T_cand"])
    # RANK-0 is reachable at exactly b_hi == 0 and nowhere else
    for hi in range(0, 9):
        v = C.Classify(dict(probe, b_pass_hi=hi))["verdict"]
        assert (v == "RANK-0") == (hi == 0), f"b_hi={hi} -> {v}"
    print(f"      FX-1 [0,8]: T={c['T_cand']:.0f} {c['verdict']} "
          f"(lo={c['band_lo_verdict']}, hi={c['band_hi_verdict']}); "
          f"FX-1 [8,8]: T={c2['T_cand']:.0f} {c2['verdict']}")


def c2_no_rank0_row_with_bpass() -> None:
    rows, _ = C.build()
    bad = [r["id"] for r in rows if r["verdict"] == "RANK-0" and int(r["band"][1]) > 0]
    assert not bad, f"RANK-0 rows with b_pass>0: {bad}"


def c3_path_none_rejected() -> None:
    """A QUOTE with path=None is refused at the emission boundary."""
    reset()
    c = C.Classify(C.FX[1])
    rec = {**C.FX[1], **c, **C.settle(C.FX[1], c)}
    assert rec["decision"] == "QUOTE"
    C.emission_guard(rec)  # positive control: the valid quote passes
    broken = dict(rec, path=None)
    try:
        C.emission_guard(broken)
    except C.Unquotable as exc:
        print(f"      rejected: {exc}")
    else:
        raise AssertionError("emission_guard accepted a QUOTE with path=None")
    # and the resolver cannot manufacture a None path: unknown tier raises
    try:
        C.settlement_path("T9", False, False, 1e8)
    except ValueError:
        pass
    else:
        raise AssertionError("settlement_path invented a path for an unknown tier")


def c3_build_refuses_to_emit() -> None:
    """Wire-level proof: if settle() yields no path, build() raises, emits nothing."""
    reset()
    orig = C.settle

    def pathless(row: Dict[str, object], c: Dict[str, object]) -> Dict[str, object]:
        s = orig(row, c)
        return dict(s, path=None) if s["decision"] == "QUOTE" else s

    C.settle = pathless  # type: ignore[assignment]
    try:
        C.build()
    except C.Unquotable as exc:
        print(f"      build() refused to emit: {exc}")
    else:
        raise AssertionError("build() emitted a quote with no settlement path")
    finally:
        C.settle = orig  # type: ignore[assignment]
    rows, _ = C.build()
    assert all(r["path"] in C.PATHS for r in rows if r["decision"] == "QUOTE")


def c1_five_verdicts() -> None:
    rows, _ = C.build()
    got = sorted(r["verdict"] for r in rows)
    assert len(rows) == 5, len(rows)
    assert got == sorted(C.VERDICT_SET), f"{got} != {sorted(C.VERDICT_SET)}"
    assert len({r["id"] for r in rows}) == 5
    print("      " + ", ".join(f"{r['id']}={r['verdict']}" for r in rows))


def c1_delivery_stamps() -> None:
    rows, _ = C.build()
    fee_rows = []
    for r in rows:
        d = C.delivery(r)
        assert "D-DIAG" in d["classes"], r["id"]
        if r["fee_sats"] is not None:
            fee_rows.append(r["id"])
            assert d["classes"] == ["D-DIAG", "D-SETTLE"], (r["id"], d["classes"])
            assert d["stamp"] == "PROVISIONAL", (r["id"], d["stamp"])
        else:
            assert d["classes"] == ["D-DIAG"], (r["id"], d["classes"])
            assert d["stamp"] is None, (r["id"], d["stamp"])
    assert sorted(fee_rows) == ["FX-2", "FX-3"], fee_rows
    # a zero fee is still a fee; an explicit rate is still PROVISIONAL
    z = dict(rows[1], fee_sats=0.0)
    assert C.delivery(z)["stamp"] == "PROVISIONAL"
    c8 = C.Classify(dict(C.FX[1]), fee_rate_bps=800.0)
    assert C.delivery({**C.FX[1], **c8})["stamp"] == "PROVISIONAL"
    print(f"      fee-bearing rows {fee_rows} -> D-DIAG + D-SETTLE (PROVISIONAL); "
          f"RANK-0/WALL/INFEASIBLE -> D-DIAG only")


def c4_mutual_derive() -> None:
    rows, _ = C.build()
    fx1 = rows[0]
    assert fx1["badge"] == C.T1_L2_BADGE == "MUTUAL DERIVE", fx1["badge"]
    assert fx1["path"] == "S2" and fx1["md_branch"] == "PRE-SIGNED-2OF2"
    assert C.MD_BRANCHES[0] == "PRE-SIGNED-2OF2", C.MD_BRANCHES
    path, why = C.settlement_path("T1", True, True, 0.0)
    assert path == "S2" and "pre-signed 2-of-2" in why.lower(), why
    assert C.settlement_path("T0", True, True, 1e9)[0] == "S2"
    # never S3 at T1+L2, on any branch or notional
    for v in (0.0, 1e5, 1e9):
        for br in C.MD_BRANCHES:
            assert C.settlement_path("T1", True, True, v, br)[0] != "S3"
    # negative control: T1 without the child priv carries no badge
    assert rows[1]["badge"] is None, rows[1]["badge"]
    print("      FX-1 badge=MUTUAL DERIVE path=S2 (S-R3a pre-signed 2-of-2); "
          "FX-2 (T1, no child priv) badge=None")


def c0_ledger_invariants() -> None:
    _, checks = C.build()
    bad = [n for n, ok in checks if not ok]
    assert not bad, f"ledger invariants failed: {bad}"
    assert len(checks) == 23, len(checks)


def main() -> None:
    install()
    try:
        # positive control first: if the counter is dead, every zero is vacuous
        check("C5 positive control — counter moves on FX-2 (FEASIBLE)", c5_counter_positive_control)
        check("C5 FX-1 RANK-0 executes zero KDF arithmetic", c5_rank0_zero_calls)
        check("C5 disclosed: cost block entered on RANK-0 with ev=0 only", c5_cost_block_observed)
        check("C5 sentinel silent on the RANK-0 path", c5_sentinel_silent_on_rank0)
        check("C5 sentinel fires on a forced non-RANK-0 path", c5_sentinel_fires_on_forced_path)
        check("C5 mutation: early return removed makes the zero-call check fail",
              c5_mutation_early_return_disabled)
        check("C2 FX-1 at b_pass=8 demoted to T=256 FEASIBLE", c2_bpass_demotion)
        check("C2 no ledger row is RANK-0 with b_pass>0", c2_no_rank0_row_with_bpass)
        check("C3 path=None quote rejected by emission_guard", c3_path_none_rejected)
        check("C3 build() refuses to emit a pathless quote", c3_build_refuses_to_emit)
        check("C1 five fixtures cover the five verdicts", c1_five_verdicts)
        check("C1 delivery classes: D-DIAG all, D-SETTLE PROVISIONAL on fee", c1_delivery_stamps)
        check("C4 MUTUAL DERIVE badge + pre-signed 2-of-2 primary rule", c4_mutual_derive)
        check("C0 the 23 frozen ledger invariants still hold", c0_ledger_invariants)
    finally:
        uninstall()

    print(f"\n{len(PASSES)}/{len(PASSES) + len(FAILS)} checks pass")
    if FAILS:
        print("STATUS: STAGE 2 FAIL")
        raise SystemExit(1)
    print("STATUS: STAGE 2 PASS — RANK-0 short-circuit proved on the executed path")


if __name__ == "__main__":
    main()
