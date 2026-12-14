#!/usr/bin/env python3
"""Stage 3 — intake admission for Lane F.

``Admit(f1_record)`` returns exactly one of three decisions:

    ADMIT            the artifact is admissible at its verified tier
    REJECT(reason)   the artifact fails a hard rule; reason is one of REASONS
    DEFER_STAGE5     k_claimed >= 5, k_claimed == 4 without evidenced slot
                     knowledge, or the admission criterion is miscalibrated

The publication basis is a FIELD, not an inference.  A source must cite an act
the owner actually published: a bounty page, a puzzle transaction, a documented
CTF, or a post-mortem the owner wrote.  A dormant wallet found in a leaked
backup has no such act, and T3 evidence cannot manufacture one.

Precedence is fixed and documented so a record with several defects always
returns the same reason:

    1. criterion miscalibrated (tracker)  -> DEFER_STAGE5
    2. published_as_puzzle resolvable     -> else REJECT(no_publication_basis)
    3. k_claimed is a non-negative int    -> else REJECT(insufficient_evidence)
       k_claimed >= 5                     -> DEFER_STAGE5
       k_claimed == 4                     -> DEFER_STAGE5 unless positions_known
                                             AND has_slot_evidence (both true)
    4. tier_verified in T0..T3            -> else REJECT(insufficient_evidence)
       tier evidence complete             -> else REJECT(insufficient_evidence)
    5. raw_seed_present is exactly False  -> else REJECT(raw_secret_present)
    6. v_sats and swept are present       -> else REJECT(insufficient_evidence)
       swept is True                      -> REJECT(swept)
    7. ADMIT

No raw secret is read, copied, hashed or stored.  Evidence is header, checksum
and fingerprint only; the record is never echoed into the decision.

Run:  python3 lane_f/admit.py            # demo fixtures, exit 0 iff expectations hold
      python3 lane_f/admit.py --status   # tracker state as JSON
      python3 lane_f/admit.py --file F1.json
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent

# ------------------------------------------------------------------ vocabulary

ADMIT = "ADMIT"
REJECT = "REJECT"
DEFER = "DEFER_STAGE5"
DECISIONS: Tuple[str, ...] = (ADMIT, REJECT, DEFER)

TIERS: Tuple[str, ...] = ("T0", "T1", "T2", "T3", "T4")
ADMISSIBLE_TIERS: Tuple[str, ...] = ("T0", "T1", "T2", "T3")

PUBLICATION_KINDS: Tuple[str, ...] = (
    "bounty_page",   # the owner's own bounty/challenge page
    "puzzle_tx",     # the owner's funding transaction is the publication act
    "ctf",           # a documented capture-the-flag run by the owner
    "post_mortem",   # a write-up the owner published after the fact
)

REASONS: Tuple[str, ...] = (
    "no_publication_basis",
    "insufficient_evidence",
    "swept",
    "raw_secret_present",
    "criterion_miscalibrated",
)

# Minimum evidence per tier.  Values are presence-checked, never interpreted.
TIER_EVIDENCE: Dict[str, Tuple[str, ...]] = {
    "T0": ("signed_challenge", "sibling_key_reachable"),
    "T1": ("xpub_or_descriptor", "rederives_target_set"),
    "T2": ("header", "checksum", "partial_seed_fingerprint"),
    "T3": ("target_address", "matching_txid", "utxo_live"),
}


def _present(value: Any) -> bool:
    """True iff a field carries usable evidence.  False/None/'' are absent."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return True


def _lookup(record: Dict[str, Any], field: str) -> Any:
    ev = record.get("evidence")
    if isinstance(ev, dict) and field in ev:
        return ev[field]
    return record.get(field)


# --------------------------------------------------------------- publication

def resolve_publication(pub: Any) -> Tuple[bool, Optional[str]]:
    """Resolve a citation to an owner-publication act.

    ``resolved`` is set by the intake operator only after the citation has been
    opened and the owner-publication act confirmed.  It is not a claim the
    artifact makes about itself, and it is not inferred from tier evidence.
    """
    if pub is None:
        return False, "absent"
    if not isinstance(pub, dict):
        return False, "not_a_citation"
    kind = pub.get("kind")
    if kind not in PUBLICATION_KINDS:
        return False, f"kind:{kind!r}"
    ref = pub.get("ref")
    if not isinstance(ref, str) or not ref.strip():
        return False, "no_ref"
    ref = ref.strip()
    if kind == "puzzle_tx":
        if len(ref) != 64 or any(c not in "0123456789abcdefABCDEF" for c in ref):
            return False, "bad_txid"
    else:
        if not ref.startswith("https://") or len(ref) <= len("https://"):
            return False, "bad_url"
    if pub.get("author_is_owner") is not True:
        return False, "author_not_owner"
    if pub.get("resolved") is not True:
        return False, "unresolved"
    return True, None


# ------------------------------------------------------------------- tracker

class AdmissionTracker:
    """Counts admitted artifacts and F3 real-k rises.

    Falsifier: two consecutive admitted artifacts whose real k rises on F3
    review mean the admission criterion is miscalibrated.  The tracker halts
    admission (DEFER_STAGE5, reason ``criterion_miscalibrated``) until it is
    reset after recalibration.
    """

    def __init__(self) -> None:
        self.rows: List[Dict[str, Any]] = []
        self.review_order: List[str] = []
        self.reviews: Dict[str, int] = {}
        self.k_rises = 0
        self.streak = 0
        self.miscalibrated = False

    def record_admission(self, record: Dict[str, Any]) -> None:
        self.rows.append({
            "artifact_id": record.get("engagement_id") or record.get("artifact_label"),
            "k_claimed": int(record["k_claimed"]),
            "positions_known": (record.get("positions_known") is True
                                and _slot_evidence(record)),
            "tier": record.get("tier_verified"),
            "publication_ref": (record.get("published_as_puzzle") or {}).get("ref"),
        })

    def f3_review(self, artifact_id: str, real_k: int) -> Dict[str, Any]:
        """Record the counted k from F3 and recompute the consecutive-rise streak."""
        row = next((r for r in reversed(self.rows)
                    if r["artifact_id"] == artifact_id), None)
        if row is None:
            raise KeyError(f"not an admitted artifact: {artifact_id!r}")
        if artifact_id not in self.reviews:
            self.review_order.append(artifact_id)
        self.reviews[artifact_id] = int(real_k)

        streak = 0
        rises = 0
        for aid in self.review_order:
            admitted = next(r for r in self.rows if r["artifact_id"] == aid)
            if self.reviews[aid] > admitted["k_claimed"]:
                streak += 1
                rises += 1
            else:
                streak = 0
        self.k_rises = rises
        self.streak = streak
        if streak >= 2:
            self.miscalibrated = True
        return {
            "artifact_id": artifact_id,
            "k_claimed": row["k_claimed"],
            "real_k": int(real_k),
            "rise": int(real_k) > row["k_claimed"],
            "consecutive_rises": streak,
            "miscalibrated": self.miscalibrated,
        }

    def status(self) -> Dict[str, Any]:
        return {
            "admitted": len(self.rows),
            "reviewed": len(self.review_order),
            "k_rises": self.k_rises,
            "consecutive_rises": self.streak,
            "miscalibrated": self.miscalibrated,
            "halted": self.miscalibrated,
            "rows": list(self.rows),
        }

    def reset(self) -> None:
        self.__init__()


TRACKER = AdmissionTracker()


def _slot_evidence(record: Dict[str, Any]) -> bool:
    """Slot knowledge is an artifact property, not a client assertion.

    Admissible only as a numbered slot grid or indexed partial representation at
    tier <= T2.  ``word_dropped`` (n-k unindexed words) is disqualifying by
    construction: there is no placement to be known.  Mirrors
    ``classify.slot_evidence_present``; kept local so admission has no import
    dependency on the classifier.
    """
    if record.get("word_dropped") is True:
        return False
    if record.get("has_slot_evidence") is not True:
        return False
    tier = record.get("tier_verified", record.get("tier_claimed"))
    return tier is None or tier in ("T0", "T1", "T2")


# ---------------------------------------------------------------------- Admit

def Admit(f1_record: Dict[str, Any], *,
          tracker: Optional[AdmissionTracker] = None) -> Dict[str, Any]:
    """Decide one F1 record.  Pure over the record; the tracker is the only state."""
    t = TRACKER if tracker is None else tracker
    checks: List[Tuple[str, bool]] = []

    def out(decision: str, reason: Optional[str] = None,
            detail: Optional[str] = None) -> Dict[str, Any]:
        if decision not in DECISIONS:
            raise ValueError(decision)
        if decision == REJECT and reason not in REASONS:
            raise ValueError(f"unknown rejection reason: {reason!r}")
        result = {
            "decision": decision,
            "reason": reason,
            "detail": detail,
            "tier": f1_record.get("tier_verified"),
            "k_claimed": f1_record.get("k_claimed"),
            "positions_known": (f1_record.get("positions_known") is True
                                and _slot_evidence(f1_record)),
            "artifact_id": (f1_record.get("engagement_id")
                            or f1_record.get("artifact_label")),
            "checks": checks,
        }
        pub = f1_record.get("published_as_puzzle")
        if isinstance(pub, dict):
            result["publication_kind"] = pub.get("kind")
            result["publication_ref"] = pub.get("ref")
        if decision == ADMIT:
            t.record_admission(f1_record)
        return result

    # 1. a miscalibrated criterion halts admission until recalibration
    if t.miscalibrated:
        checks.append(("criterion_calibrated", False))
        return out(DEFER, "criterion_miscalibrated",
                   "two consecutive admitted artifacts rose on F3 review")

    # 2. publication basis: the authorization story, checked first
    pub_ok, pub_why = resolve_publication(f1_record.get("published_as_puzzle"))
    checks.append(("publication_basis", pub_ok))
    if not pub_ok:
        return out(REJECT, "no_publication_basis", pub_why)

    # 3. k_claimed
    k = f1_record.get("k_claimed")
    if isinstance(k, bool) or not isinstance(k, int) or k < 0:
        checks.append(("k_claimed_valid", False))
        return out(REJECT, "insufficient_evidence",
                   "k_claimed missing or not a non-negative int")
    checks.append(("k_claimed<=3", k <= 3))
    # k=4 is admitted ONLY with evidenced slot knowledge: 4.89 d at 12 words and
    # 0.31 d at 24 words, both inside the 1e18 ev budget.  Without evidence the
    # placement factor stays comb(n,4) and the row is still a WALL.
    slot_ok = (f1_record.get("positions_known") is True
               and _slot_evidence(f1_record))
    checks.append(("k=4 with slot evidence", k < 4 or (k == 4 and slot_ok)))
    if k >= 4 and not (k == 4 and slot_ok):
        return out(DEFER, "k_claimed>=4", f"k_claimed={k}")

    # 4. verified tier and its minimum evidence
    tier = f1_record.get("tier_verified")
    if tier not in TIERS:
        checks.append(("tier_known", False))
        return out(REJECT, "insufficient_evidence",
                   "tier_verified missing or unknown")
    checks.append(("tier<=T3", tier in ADMISSIBLE_TIERS))
    if tier == "T4":
        return out(REJECT, "insufficient_evidence", "tier T4")
    missing = [f for f in TIER_EVIDENCE[tier] if not _present(_lookup(f1_record, f))]
    checks.append(("tier_evidence_complete", not missing))
    if missing:
        return out(REJECT, "insufficient_evidence",
                   "missing evidence: " + ",".join(missing))

    # 5. raw secret: must be explicitly absent, never merely unmentioned
    raw_ok = f1_record.get("raw_seed_present") is False
    checks.append(("raw_seed_absent", raw_ok))
    if not raw_ok:
        return out(REJECT, "raw_secret_present",
                   "raw_seed_present must be exactly False")

    # 6. pricing parameters, then the sweep screen
    absent = [f for f in ("v_sats", "swept") if f not in f1_record]
    checks.append(("parameters_present", not absent))
    if absent:
        return out(REJECT, "insufficient_evidence",
                   "missing parameter: " + ",".join(absent))
    swept = f1_record.get("swept")
    if not isinstance(swept, bool):
        checks.append(("swept_is_bool", False))
        return out(REJECT, "insufficient_evidence", "swept must be a bool")
    v = f1_record.get("v_sats")
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
        checks.append(("v_sats_valid", False))
        return out(REJECT, "insufficient_evidence",
                   "v_sats must be a non-negative number")
    checks.append(("not_swept", swept is False))
    if swept:
        return out(REJECT, "swept", "swept==True")

    return out(ADMIT)


# ------------------------------------------------------------------ demo data

def _pub(ref: str, kind: str = "bounty_page") -> Dict[str, Any]:
    return {"kind": kind, "ref": ref, "author_is_owner": True,
            "resolved": True, "owner": "demo"}


BASE: Dict[str, Any] = {
    "engagement_id": "F1-DEMO",
    "artifact_label": "demo artifact",
    "mode": "M4", "n_words": 12, "k_claimed": 2, "k_actual": 2,
    "fanout_mode": "SINGLE_PRED", "b_pass_lo": 0, "b_pass_hi": 0,
    "rank0_flags": [], "has_xpub": False, "has_child_priv": False,
    "tier_claimed": "T2", "tier_verified": "T2",
    "v_sats": 10_000_000, "swept": False, "swept_n": 1, "swept_hit": 1,
    "fleet": "ECO", "raw_seed_present": False,
    "published_as_puzzle": _pub("https://example.org/bounty"),
    "evidence": {
        "header": "BIP39-12/en; target published in the bounty page",
        "checksum": "4-bit BIP39 checksum verified on the published partial",
        "partial_seed_fingerprint": "sha256:00" + "0" * 62,
    },
}

DEMO: List[Tuple[str, Dict[str, Any], str, Optional[str]]] = [
    ("accept T2", dict(BASE), ADMIT, None),
    ("accept T1", dict(BASE, tier_verified="T1",
                       evidence={"xpub_or_descriptor": "xpub6...",
                                 "rederives_target_set": True}), ADMIT, None),
    ("reject no publication", dict(BASE, published_as_puzzle=None),
     REJECT, "no_publication_basis"),
    ("reject unresolved citation", dict(BASE, published_as_puzzle={
        "kind": "bounty_page", "ref": "https://example.org/b",
        "author_is_owner": True, "resolved": False}),
     REJECT, "no_publication_basis"),
    ("reject T4", dict(BASE, tier_verified="T4"), REJECT, "insufficient_evidence"),
    ("reject missing evidence", dict(BASE, evidence={"header": "x"}),
     REJECT, "insufficient_evidence"),
    ("reject raw secret", dict(BASE, raw_seed_present=True),
     REJECT, "raw_secret_present"),
    ("reject swept", dict(BASE, swept=True), REJECT, "swept"),
    ("defer k=4", dict(BASE, k_claimed=4), DEFER, "k_claimed>=4"),
    ("admit k=4 with slot evidence", dict(BASE, k_claimed=4, k_actual=4,
                                          positions_known=True,
                                          has_slot_evidence=True), ADMIT, None),
    ("defer k=4 claimed positions, no evidence",
     dict(BASE, k_claimed=4, k_actual=4, positions_known=True,
          has_slot_evidence=False), DEFER, "k_claimed>=4"),
]


def run_demo() -> int:
    t = AdmissionTracker()
    bad = 0
    for name, rec, want, want_reason in DEMO:
        got = Admit(rec, tracker=t)
        ok = got["decision"] == want and got["reason"] == want_reason
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {got['decision']}"
              f"({got['reason']})")
        bad += 0 if ok else 1
    # falsifier demo: two consecutive rises halt admission
    t2 = AdmissionTracker()
    a = Admit(dict(BASE, engagement_id="A", k_claimed=1), tracker=t2)
    b = Admit(dict(BASE, engagement_id="B", k_claimed=1), tracker=t2)
    t2.f3_review("A", 2)
    t2.f3_review("B", 3)
    halted = Admit(dict(BASE, engagement_id="C"), tracker=t2)
    ok = a["decision"] == b["decision"] == ADMIT and t2.miscalibrated and \
        halted["decision"] == DEFER and halted["reason"] == "criterion_miscalibrated"
    print(f"{'PASS' if ok else 'FAIL'}  falsifier: two rises -> {halted['decision']}"
          f"({halted['reason']})")
    bad += 0 if ok else 1
    print(f"\n{len(DEMO) + 1 - bad}/{len(DEMO) + 1} demo cases pass")
    return 0 if bad == 0 else 1


def _load(path: Path) -> List[Dict[str, Any]]:
    data = json.loads(path.read_text())
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise ValueError("expected an object or a list of objects")
    return data


def main() -> None:
    args = sys.argv[1:]
    if "--status" in args:
        print(json.dumps(TRACKER.status(), indent=2, sort_keys=True))
        return
    if "--file" in args:
        path = Path(args[args.index("--file") + 1])
        t = AdmissionTracker()
        results = [Admit(r, tracker=t) for r in _load(path)]
        print(json.dumps({"results": results, "tracker": t.status()},
                         indent=2, sort_keys=True))
        return
    raise SystemExit(run_demo())


if __name__ == "__main__":
    main()
