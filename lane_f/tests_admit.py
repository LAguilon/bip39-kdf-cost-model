#!/usr/bin/env python3
"""Stage 3 — admission tests.  No network, no seed material, no ledger writes.

Run: python3 lane_f/tests_admit.py
Exit 0 iff every check passes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import admit as A  # noqa: E402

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


def base(**kw: Any) -> Dict[str, Any]:
    rec = {
        "engagement_id": "T-1",
        "artifact_label": "test artifact",
        "mode": "M4", "n_words": 12, "k_claimed": 2, "k_actual": 2,
        "fanout_mode": "SINGLE_PRED", "b_pass_lo": 0, "b_pass_hi": 0,
        "rank0_flags": [], "has_xpub": False, "has_child_priv": False,
        "tier_claimed": "T2", "tier_verified": "T2",
        "v_sats": 10_000_000, "swept": False, "swept_n": 1, "swept_hit": 1,
        "fleet": "ECO", "raw_seed_present": False,
        "published_as_puzzle": {
            "kind": "bounty_page", "ref": "https://example.org/bounty",
            "author_is_owner": True, "resolved": True, "owner": "test",
        },
        "evidence": {
            "header": "BIP39-12/en; target published",
            "checksum": "4-bit checksum verified",
            "partial_seed_fingerprint": "sha256:" + "ab" * 32,
        },
    }
    rec.update(kw)
    return rec


def fresh() -> A.AdmissionTracker:
    return A.AdmissionTracker()


# --------------------------------------------------------------- accept cases

def accept_t2() -> None:
    r = A.Admit(base(), tracker=fresh())
    assert r["decision"] == A.ADMIT, r
    assert r["reason"] is None
    assert all(ok for _, ok in r["checks"]), r["checks"]


def accept_t0() -> None:
    r = A.Admit(base(tier_verified="T0", evidence={
        "signed_challenge": "sig over challenge 0x...",
        "sibling_key_reachable": True,
    }), tracker=fresh())
    assert r["decision"] == A.ADMIT, r


def accept_t1() -> None:
    r = A.Admit(base(tier_verified="T1", evidence={
        "xpub_or_descriptor": "xpub6C...",
        "rederives_target_set": True,
    }), tracker=fresh())
    assert r["decision"] == A.ADMIT, r


def accept_t3() -> None:
    r = A.Admit(base(tier_verified="T3", evidence={
        "target_address": "bc1q...",
        "matching_txid": "ab" * 32,
        "utxo_live": True,
    }), tracker=fresh())
    assert r["decision"] == A.ADMIT, r


def accept_k0_and_k3() -> None:
    for k in (0, 3):
        r = A.Admit(base(k_claimed=k), tracker=fresh())
        assert r["decision"] == A.ADMIT, (k, r)


def accept_puzzle_tx_publication() -> None:
    r = A.Admit(base(published_as_puzzle={
        "kind": "puzzle_tx", "ref": "cd" * 32,
        "author_is_owner": True, "resolved": True,
    }), tracker=fresh())
    assert r["decision"] == A.ADMIT, r


# ------------------------------------------------------- publication rejections

def reject_publication_absent() -> None:
    for val in (None, "https://example.org/b", {}, []):
        r = A.Admit(base(published_as_puzzle=val), tracker=fresh())
        assert r["decision"] == A.REJECT, (val, r)
        assert r["reason"] == "no_publication_basis", (val, r)


def reject_publication_unresolvable() -> None:
    bad = [
        {"kind": "leaked_backup", "ref": "https://x.test/a",
         "author_is_owner": True, "resolved": True},
        {"kind": "bounty_page", "ref": "",
         "author_is_owner": True, "resolved": True},
        {"kind": "bounty_page", "ref": "http://insecure.test/a",
         "author_is_owner": True, "resolved": True},
        {"kind": "bounty_page", "ref": "https://example.org/a",
         "author_is_owner": False, "resolved": True},
        {"kind": "bounty_page", "ref": "https://example.org/a",
         "author_is_owner": True, "resolved": False},
        {"kind": "puzzle_tx", "ref": "not-a-txid",
         "author_is_owner": True, "resolved": True},
    ]
    for pub in bad:
        r = A.Admit(base(published_as_puzzle=pub), tracker=fresh())
        assert r["reason"] == "no_publication_basis", (pub, r)


def t3_cannot_manufacture_publication() -> None:
    """Full T3 evidence, no owner-publication act: still rejected."""
    r = A.Admit(base(tier_verified="T3", published_as_puzzle=None, evidence={
        "target_address": "bc1q...",
        "matching_txid": "ab" * 32,
        "utxo_live": True,
    }), tracker=fresh())
    assert r["decision"] == A.REJECT, r
    assert r["reason"] == "no_publication_basis", r


def publication_beats_k() -> None:
    """Precedence: no publication is a rejection even when k would defer."""
    r = A.Admit(base(k_claimed=9, published_as_puzzle=None), tracker=fresh())
    assert r["decision"] == A.REJECT and r["reason"] == "no_publication_basis", r


# ---------------------------------------------------- evidence rejections

def reject_t4() -> None:
    r = A.Admit(base(tier_verified="T4"), tracker=fresh())
    assert r["decision"] == A.REJECT, r
    assert r["reason"] == "insufficient_evidence", r


def reject_tier_unknown() -> None:
    for t in (None, "T9", "t1"):
        r = A.Admit(base(tier_verified=t), tracker=fresh())
        assert r["reason"] == "insufficient_evidence", (t, r)


def reject_missing_tier_evidence() -> None:
    cases = {
        "T0": {"signed_challenge": "x"},
        "T1": {"xpub_or_descriptor": "x"},
        "T2": {"header": "x", "checksum": "y"},
        "T3": {"target_address": "x", "matching_txid": "y"},
    }
    for tier, ev in cases.items():
        r = A.Admit(base(tier_verified=tier, evidence=ev), tracker=fresh())
        assert r["reason"] == "insufficient_evidence", (tier, r)
        assert "missing evidence" in (r["detail"] or ""), r


def reject_false_evidence() -> None:
    r = A.Admit(base(tier_verified="T1", evidence={
        "xpub_or_descriptor": "xpub6...", "rederives_target_set": False,
    }), tracker=fresh())
    assert r["reason"] == "insufficient_evidence", r


def reject_k_malformed() -> None:
    for k in (None, -1, "2", 2.0, True):
        r = A.Admit(base(k_claimed=k), tracker=fresh())
        assert r["reason"] == "insufficient_evidence", (k, r)


# --------------------------------------------------- raw secret / sweep

def reject_raw_secret_true() -> None:
    r = A.Admit(base(raw_seed_present=True), tracker=fresh())
    assert r["decision"] == A.REJECT and r["reason"] == "raw_secret_present", r


def reject_raw_secret_unstated() -> None:
    rec = base()
    rec.pop("raw_seed_present")
    r = A.Admit(rec, tracker=fresh())
    assert r["reason"] == "raw_secret_present", r


def reject_swept() -> None:
    r = A.Admit(base(swept=True), tracker=fresh())
    assert r["decision"] == A.REJECT and r["reason"] == "swept", r


def reject_missing_parameters() -> None:
    for field in ("v_sats", "swept"):
        rec = base()
        rec.pop(field)
        r = A.Admit(rec, tracker=fresh())
        assert r["reason"] == "insufficient_evidence", (field, r)
        assert field in (r["detail"] or ""), r


def reject_malformed_parameters() -> None:
    for rec in (base(swept=1), base(swept="yes"), base(v_sats="100"),
                base(v_sats=True), base(v_sats=-1)):
        r = A.Admit(rec, tracker=fresh())
        assert r["reason"] == "insufficient_evidence", r


# ------------------------------------------------------------------ defer

def defer_k4_k5() -> None:
    for k in (4, 5, 12):
        r = A.Admit(base(k_claimed=k), tracker=fresh())
        assert r["decision"] == A.DEFER, (k, r)
        assert r["reason"] == "k_claimed>=4", r


def defer_beats_tier_and_sweep() -> None:
    r = A.Admit(base(k_claimed=4, tier_verified="T4", swept=True),
                tracker=fresh())
    assert r["decision"] == A.DEFER, r


# --------------------------------------------------------------- falsifier

def tracker_two_consecutive_rises() -> None:
    t = fresh()
    A.Admit(base(engagement_id="A", k_claimed=1), tracker=t)
    A.Admit(base(engagement_id="B", k_claimed=2), tracker=t)
    first = t.f3_review("A", 2)
    assert first["consecutive_rises"] == 1 and not t.miscalibrated
    second = t.f3_review("B", 3)
    assert second["consecutive_rises"] == 2 and t.miscalibrated
    blocked = A.Admit(base(engagement_id="C"), tracker=t)
    assert blocked["decision"] == A.DEFER, blocked
    assert blocked["reason"] == "criterion_miscalibrated", blocked


def tracker_non_rise_resets() -> None:
    t = fresh()
    A.Admit(base(engagement_id="A", k_claimed=2), tracker=t)
    A.Admit(base(engagement_id="B", k_claimed=2), tracker=t)
    A.Admit(base(engagement_id="C", k_claimed=2), tracker=t)
    t.f3_review("A", 3)          # rise
    t.f3_review("B", 2)          # no rise -> reset
    t.f3_review("C", 3)          # rise, but not consecutive
    assert not t.miscalibrated, t.status()
    assert t.k_rises == 2 and t.streak == 1, t.status()
    ok = A.Admit(base(engagement_id="D"), tracker=t)
    assert ok["decision"] == A.ADMIT, ok


def tracker_repeat_review_not_double_counted() -> None:
    t = fresh()
    A.Admit(base(engagement_id="A", k_claimed=1), tracker=t)
    A.Admit(base(engagement_id="B", k_claimed=1), tracker=t)
    t.f3_review("A", 2)
    t.f3_review("A", 2)
    assert not t.miscalibrated, t.status()
    t.f3_review("B", 2)
    assert t.miscalibrated, t.status()


def tracker_unknown_artifact() -> None:
    t = fresh()
    try:
        t.f3_review("nope", 1)
    except KeyError:
        pass
    else:
        raise AssertionError("tracker accepted an unreviewable artifact")


def tracker_status_exposed() -> None:
    t = fresh()
    A.Admit(base(), tracker=t)
    s = t.status()
    assert s["admitted"] == 1 and s["reviewed"] == 0, s
    assert s["miscalibrated"] is False and s["halted"] is False, s
    assert isinstance(json.dumps(s), str)


# ------------------------------------------------------------- hygiene

def no_secret_echo() -> None:
    """The decision never carries seed material, even if the record does."""
    rec = base()
    rec["seed_words"] = ["legal", "winner", "thank"]
    rec["raw_seed"] = "abandon " * 11 + "about"
    out = A.Admit(rec, tracker=fresh())
    blob = json.dumps(out).lower()
    for needle in ("abandon", "legal", "winner", '"seed_words"', '"raw_seed"'):
        assert needle not in blob, needle
    assert '"raw_seed_present"' not in blob


def decision_is_deterministic() -> None:
    a = A.Admit(base(), tracker=fresh())
    b = A.Admit(base(), tracker=fresh())
    assert a == b


def rejected_artifacts_are_not_admitted() -> None:
    t = fresh()
    A.Admit(base(published_as_puzzle=None), tracker=t)
    A.Admit(base(k_claimed=4), tracker=t)
    assert t.status()["admitted"] == 0, t.status()


def reason_vocabulary_is_closed() -> None:
    for r in A.REASONS:
        assert r in A.REASONS
    assert set(A.DECISIONS) == {"ADMIT", "REJECT", "DEFER_STAGE5"}
    assert set(A.REASONS) == {
        "no_publication_basis", "insufficient_evidence", "swept",
        "raw_secret_present", "criterion_miscalibrated"}


def real_f1_records() -> None:
    """The two real, cited records: one ADMIT (T3), one DEFER (k=4)."""
    recs = json.loads((HERE / "F1_real.json").read_text())
    t = fresh()
    out = [A.Admit(r, tracker=t) for r in recs]
    assert out[0]["decision"] == A.ADMIT, out[0]
    assert out[0]["tier"] == "T3" and out[0]["publication_kind"] == "bounty_page"
    assert out[1]["decision"] == A.DEFER, out[1]
    assert out[1]["reason"] == "k_claimed>=4", out[1]
    assert t.status()["admitted"] == 1, t.status()


def real_record_is_read_only() -> None:
    """The admitted real record carries address/txid/UTXO only — no seed field."""
    rec = json.loads((HERE / "F1_real.json").read_text())[0]
    assert rec["raw_seed_present"] is False
    for forbidden in ("seed_words", "mnemonic", "raw_seed", "passphrase"):
        assert forbidden not in rec, forbidden
    ev = rec["evidence"]
    assert ev["utxo_live"] is True and ev["utxo_sats"] == 1001900, ev
    assert len(ev["matching_txid"]) == 64, ev


def admission_is_not_permission() -> None:
    """ADMIT at intake, INFEASIBLE on the Stage 2 cost axis."""
    import classify as C
    rec = json.loads((HERE / "F1_real.json").read_text())[0]
    assert A.Admit(rec, tracker=fresh())["decision"] == A.ADMIT
    assert C.Classify(rec)["verdict"] == "INFEASIBLE", C.Classify(rec)["verdict"]


def main() -> None:
    check("accept T2 with complete evidence", accept_t2)
    check("accept T0 signed challenge + reachable sibling", accept_t0)
    check("accept T1 xpub/descriptor re-derives target set", accept_t1)
    check("accept T3 address + txid + live UTXO", accept_t3)
    check("accept k=0 and k=3", accept_k0_and_k3)
    check("accept puzzle_tx publication", accept_puzzle_tx_publication)

    check("reject no_publication_basis (absent forms)", reject_publication_absent)
    check("reject no_publication_basis (unresolvable forms)",
          reject_publication_unresolvable)
    check("T3 evidence cannot manufacture publication", t3_cannot_manufacture_publication)
    check("publication rejection precedes defer", publication_beats_k)

    check("reject T4 insufficient_evidence", reject_t4)
    check("reject unknown tier", reject_tier_unknown)
    check("reject incomplete tier evidence", reject_missing_tier_evidence)
    check("reject false evidence flag", reject_false_evidence)
    check("reject malformed k_claimed", reject_k_malformed)

    check("reject raw_seed_present=True", reject_raw_secret_true)
    check("reject raw_seed_present unstated", reject_raw_secret_unstated)
    check("reject swept", reject_swept)
    check("reject missing v_sats/swept parameters", reject_missing_parameters)
    check("reject malformed v_sats/swept parameters", reject_malformed_parameters)

    check("defer k=4,5,12", defer_k4_k5)
    check("defer precedes tier and sweep checks", defer_beats_tier_and_sweep)

    check("falsifier: two consecutive rises halt admission",
          tracker_two_consecutive_rises)
    check("falsifier: non-rise resets the streak", tracker_non_rise_resets)
    check("falsifier: repeat review is not double counted",
          tracker_repeat_review_not_double_counted)
    check("tracker refuses an unknown artifact", tracker_unknown_artifact)
    check("tracker status is exposed as JSON", tracker_status_exposed)

    check("no seed material in the decision", no_secret_echo)
    check("decision is deterministic", decision_is_deterministic)
    check("rejected/deferred artifacts are not admitted",
          rejected_artifacts_are_not_admitted)
    check("reason vocabulary is closed", reason_vocabulary_is_closed)
    check("real F1 records: one ADMIT, one DEFER", real_f1_records)
    check("real admitted record is read-only", real_record_is_read_only)
    check("admission is not permission (Stage 2 says INFEASIBLE)",
          admission_is_not_permission)

    print(f"\n{len(PASSES)}/{len(PASSES) + len(FAILS)} checks pass")
    if FAILS:
        print("STATUS: STAGE 3 TESTS FAIL")
        raise SystemExit(1)
    print("STATUS: STAGE 3 TESTS PASS")


if __name__ == "__main__":
    main()
