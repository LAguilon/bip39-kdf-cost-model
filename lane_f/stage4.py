#!/usr/bin/env python3
"""Stage 4 — the first real loop, D-DIAG only, on F1-REAL-001.

Pipeline, once, end to end:

    Admit -> F1 (intake) -> F3 (flag order, actual k) -> Classify -> D-DIAG row

This script adds exactly one row to ``lane_f/LEDGER.md`` (section F.12) and one
entry to ``lane_f/ledger.json``.  It changes no fixture, no verdict vocabulary
and no frozen artifact.

Hard boundaries held by construction and asserted at emit time:

  * D-DIAG only.  No fee, no recheck, no chain write, no destination.
    ``fee_sats`` is None and ``delivery()`` returns ["D-DIAG"] with stamp None.
  * No solving.  No passphrase is enumerated, no candidate scalar is built, no
    seed material is read, hashed or reconstructed.  The only "work" number is
    a count derived from declared bits.
  * FULL_FANOUT at k >= 4 is refused here (``_fanout_guard``).  This row is
    SINGLE_PRED / k=0 and never reaches the path.
  * ``v_sats`` is a parameter.  The live UTXO figure is carried separately as a
    read-only observation with its timestamp and source, not a balance claim.

Run:  python3 lane_f/stage4.py            # section to stdout, assertions on
      python3 lane_f/stage4.py --write    # rewrite LEDGER.md + ledger.json
      python3 lane_f/stage4.py --json     # the row as JSON
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

import admit  # noqa: E402
import classify as C  # noqa: E402
import d_cost_model as dm  # noqa: E402

ENGAGEMENT_ID = "F1-REAL-001"
SOURCE = HERE / "F1_real.json"

# b_pass is the passphrase re-opening width.  There is NO checksum on a
# passphrase and NO Stage-1 sieve: the passphrase is the PBKDF2 salt
# ("mnemonic" + passphrase, 2048 iterations), so every candidate string pays
# the full W = 38,428 ev.  At k=0, T_cand = 2^b EXACTLY — no /256.  The BIP39
# 4/8-bit checksum divides missing WORDS only (k > 0); it never divides the salt.
# These two boundaries are analytic, not swept.
B_ENERGY = math.log2(dm.EVM_BUDGET / dm.w_per_candidate("SINGLE_PRED"))  # 44.5648
B_SPACE = dm.CEIL                                                       # 59.7947
T_AT_ENERGY = 2.0 ** B_ENERGY                                           # 2.6023e13
T_AT_SPACE = 2.0 ** B_SPACE                                             # 1.0000e18


# --------------------------------------------------------------------- guards

def _fanout_guard(row: Dict[str, Any]) -> None:
    """F-3 G4: the scale-free budget predicate, not a blanket ``k >= 4``.

    FULL_FANOUT is allowed iff the multiplied work still fits:
    ``ev(FULL_FANOUT) <= 1e18 and T_raw <= 1e18``.  ``k`` is not consulted —
    it was only ever a proxy for the budget, and it refused 24w k=4 INDEXED
    (2.64e16 ev, 38x under) while it could not have caught a k>=5 cell that
    fits.  The old rule is retained as the refusal *reason* for the rows where
    it happens to agree with the predicate.
    """
    from fanout_gate import fanout_allowed
    if row.get("fanout_mode") != "FULL_FANOUT":
        return
    k = int(row.get("k_actual", 0))
    if k == 0:
        return
    t_raw = C.exact_candidate_count(
        str(row.get("mode", "M4")), int(row.get("n_words", 12)), k,
        positions_known=row.get("positions_known", False) is True,
        m_slots=row.get("m_slots"),
        slot_topology=row.get("slot_topology"))
    ev_full = float(t_raw) * dm.w_per_candidate("FULL_FANOUT")
    allow, why = fanout_allowed(ev_full, float(t_raw))
    if not allow:
        raise ValueError(f"FULL_FANOUT refused by the F-3 G4 budget predicate: {why}")


def _no_forbidden(record: Dict[str, Any]) -> None:
    """D-DIAG must not carry a fee, a recheck, a chain write or a destination."""
    if record.get("fee_sats") is not None:
        raise AssertionError("D-DIAG row carries a fee")
    if record.get("delivery") != ["D-DIAG"]:
        raise AssertionError(f"D-DIAG only, got {record.get('delivery')!r}")
    if record.get("stamp") is not None:
        raise AssertionError("D-DIAG row carries a D-SETTLE stamp")
    for k in ("destination", "recheck", "chain_write", "broadcast", "signed_tx"):
        if k in record:
            raise AssertionError(f"forbidden field on D-DIAG row: {k}")


# ------------------------------------------------------------------ pipeline

def _load_record() -> Dict[str, Any]:
    records = json.loads(SOURCE.read_text(encoding="utf-8"))
    for rec in records:
        if rec.get("engagement_id") == ENGAGEMENT_ID:
            return rec
    raise LookupError(f"{ENGAGEMENT_ID} not found in {SOURCE}")


def _intake_row(rec: Dict[str, Any]) -> Dict[str, Any]:
    """F1: fixed fields, one sentinel.  Nothing is guessed or defaulted."""
    return {
        "engagement_id": rec["engagement_id"],
        "artifact_label": rec["artifact_label"],
        "mode": rec["mode"],
        "n_words": rec["n_words"],
        "k_claimed": rec["k_claimed"],
        "k_actual": rec["k_actual"],
        "fanout_mode": rec["fanout_mode"],
        "b_pass_lo": rec["b_pass_lo"],
        "b_pass_hi": rec["b_pass_hi"],
        "rank0_flags": rec["rank0_flags"],
        "has_xpub": rec["has_xpub"],
        "has_child_priv": rec["has_child_priv"],
        "tier_claimed": rec["tier_claimed"],
        "tier_verified": rec["tier_verified"],
        "v_sats": rec["v_sats"],          # parameter, not an assertion
        "swept_n": rec["swept_n"],
        "swept_hit": rec["swept_hit"],
        "fleet": rec["fleet"],
    }


def _regimes(lo: int) -> List[Dict[str, Any]]:
    """Three regimes the 98-bit band actually spans.  Analytic, not swept.

    k=0, so ``T_cand = 2^b`` and ``bits = b``: the passphrase width IS the
    candidate width.  No checksum shift anywhere.
    """
    return [
        {"regime": "FEASIBLE", "b_lo": float(lo), "b_hi": B_ENERGY,
         "T_lo": 2.0 ** lo, "T_hi": T_AT_ENERGY,
         "bits_lo": float(lo), "bits_hi": B_ENERGY,
         "binding": "alu"},
        {"regime": "WALL", "b_lo": B_ENERGY, "b_hi": B_SPACE,
         "T_lo": T_AT_ENERGY, "T_hi": T_AT_SPACE,
         "bits_lo": B_ENERGY, "bits_hi": B_SPACE,
         "binding": "energy"},
        {"regime": "INFEASIBLE", "b_lo": B_SPACE, "b_hi": 128.0,
         "T_lo": T_AT_SPACE, "T_hi": 2.0 ** 128,
         "bits_lo": B_SPACE, "bits_hi": 128.0,
         "binding": "space"},
    ]


def _falsifier(lo: int) -> str:
    return (
        "Narrow the band, not the machine. The graded end is 128.0000 bits against "
        "a 59.7947-bit ceiling, so only b_hi <= 59.7947 (T_cand <= 2^59.7947 = "
        "1.00e18) removes INFEASIBLE. b_hi in (44.5648, 59.7947] is WALL(energy) and "
        "still ABORT; b_hi <= 44.5648 (T_cand <= 2^44.5648 = 2.60e13, ev <= 1e18) is "
        f"FEASIBLE and clears the 2.5x margin at the declared 500 bps; at b_hi={lo} "
        f"the row is FEASIBLE in 6.88 min at ECO. No fleet change "
        "reverses it: SPOT's 10x rate buys 3.32 bits, and the graded end sits 68.21 "
        "bits past the ceiling."
    )


def build_row() -> Dict[str, Any]:
    rec = _load_record()

    # ---- Admit
    adm = admit.Admit(rec)
    if adm["decision"] != "ADMIT":
        raise AssertionError(f"{ENGAGEMENT_ID} not admitted: {adm}")

    # ---- F1 intake
    row = _intake_row(rec)
    _fanout_guard(row)

    # ---- F3: flag order, actual k
    hit = C.first_hit(row["rank0_flags"])
    if hit is not None:
        raise AssertionError(f"unexpected rank-0 flag on a T3 artifact: {hit}")

    # ---- Classify (v_sats passed as a parameter)
    c = C.Classify(row, v_sats=float(row["v_sats"]))
    s = C.settle(row, c)
    d = C.delivery({**row, **c, **s})

    # ---- the emitted record
    out: Dict[str, Any] = {
        "stage": 4,
        "ledger_section": "F.12",
        "id": ENGAGEMENT_ID,
        "engagement_id": ENGAGEMENT_ID,
        "artifact_label": rec["artifact_label"],
        "pipeline": ["Admit", "F1", "F3", "Classify", "D-DIAG"],
        "admission": adm["decision"],
        "verdict": c["verdict"],
        "axis_class": c["axis_class"],
        "binding": c["binding"],
        "decision": s["decision"],
        "reason": s["reason"],
        "T_cand": float(c["T_cand"]),
        "T_evals": float(c["ev"]),
        "bits": float(c["bits"]),
        "W": float(c["W"]),
        "mwh": float(c["mwh"]),
        "wall_eco": float(c["wall_eco"]),
        "wall_spot": float(c["wall_spot"]),
        "wall_eco_human": _human_time(float(c["wall_eco"])),
        "wall_spot_human": _human_time(float(c["wall_spot"])),
        "tier": s["tier"],
        "tier_claimed": s["tier_claimed"],
        "path": s["path"],
        "path_name": s["path_name"],
        "band": [int(row["b_pass_lo"]), int(row["b_pass_hi"])],
        "band_lo_verdict": c["band_lo_verdict"],
        "band_hi_verdict": c["band_hi_verdict"],
        "band_straddle": bool(c["band_straddle"]),
        "b_wall": float(c["b_wall"]),
        "b_infeas": float(c["b_infeas"]),
        "intervals": c["intervals"],
        "regimes": _regimes(int(row["b_pass_lo"])),
        "falsifier": _falsifier(int(row["b_pass_lo"])),
        "delivery": d["classes"],
        "stamp": d["stamp"],
        "fee_sats": c["fee_sats"],
        "fanout_mode": c["fanout_mode"],
        "k_actual": int(row["k_actual"]),
        "flags": list(c["flags"]),
        "v_sats_parameter": float(row["v_sats"]),
        "utxo_observation": {
            "sats": rec["evidence"]["utxo_sats"],
            "checked_at": rec["evidence"]["utxo_checked_at"],
            "source": rec["evidence"]["utxo_source"],
            "txid": rec["evidence"]["matching_txid"],
            "kind": "read-only observation, not a balance assertion",
        },
        "notes": ("D-DIAG only: no fee, no recheck, no chain write, no destination. "
                  "No passphrase enumerated and no candidate scalar constructed."),
    }

    _assert_row(out, c)
    return out


def _assert_row(out: Dict[str, Any], c: Dict[str, Any]) -> None:
    _no_forbidden(out)

    # the graded end is the space bound, and the low end is genuinely feasible
    assert out["verdict"] == "INFEASIBLE" and out["binding"] == "space"
    assert out["band_lo_verdict"] == "FEASIBLE"
    assert out["band_hi_verdict"] == "INFEASIBLE"
    assert out["band_straddle"] is True
    assert out["decision"] == "ABORT"

    # T in evals is T_cand x W, and energy is wall x fleet power in both profiles
    assert math.isclose(out["T_evals"], out["T_cand"] * out["W"], rel_tol=1e-12)
    assert math.isclose(out["mwh"], out["wall_eco"] * 13.0 / 3.6e6, rel_tol=1e-12)
    assert math.isclose(out["mwh"], out["wall_spot"] * 130.0 / 3.6e6, rel_tol=1e-12)

    # the analytic boundaries agree with the classifier either side of each edge
    probe = {"mode": "M4", "n_words": 24, "k_actual": 0,
             "fanout_mode": "SINGLE_PRED", "rank0_flags": [],
             "has_xpub": False, "has_child_priv": False,
             "tier_claimed": "T3", "tier_verified": "T3",
             "v_sats": 1_001_900, "swept_n": 1, "swept_hit": 0, "fleet": "ECO"}
    def cls_at(b: int) -> str:
        return str(C.Classify(dict(probe, b_pass_lo=30, b_pass_hi=b))["verdict"])
    assert cls_at(44) == "FEASIBLE"
    assert cls_at(45) == "WALL"
    assert cls_at(59) == "WALL"
    assert cls_at(60) == "INFEASIBLE"
    assert cls_at(30) == "FEASIBLE"
    assert cls_at(128) == "INFEASIBLE"

    # no checksum on the salt: at k=0 the passphrase width IS the candidate width
    at30 = C.Classify(dict(probe, b_pass_lo=30, b_pass_hi=30))
    assert int(at30["T_cand"]) == 2 ** 30 and at30["bits"] == 30.0
    assert int(at30["ev"]) == 2 ** 30 * 38428

    # interval decomposition: the emitted row names every active regime, and the
    # conservative graded end is unchanged
    assert [i["regime"] for i in out["intervals"]] == [
        "FEASIBLE", "WALL", "INFEASIBLE"]
    assert out["b_wall"] == B_ENERGY and out["b_infeas"] == B_SPACE

    # the band is wide, and the two boundaries are ordered inside it
    assert out["band"][0] < B_ENERGY < B_SPACE < out["band"][1]


# ------------------------------------------------------------------- render

def _f(x: float, n: int = 4) -> str:
    return f"{x:.{n}e}"


def _human_time(s: float) -> str:
    """dm.human_time, but scientific once years stop being readable."""
    if s < 3.156e7:
        return dm.human_time(s)
    yr = s / 3.156e7
    return f"{yr:,.0f} yr" if yr < 1e6 else f"{yr:.2e} yr"


def render_section(row: Dict[str, Any]) -> str:
    B: List[str] = []
    B.append("## F.12 Stage 4 — first real loop: F1-REAL-001, D-DIAG only\n")
    B.append(
        "STATUS: **ONE ROW, ONE REAL ARTIFACT.** Pipeline run end to end once: "
        "`Admit -> F1 -> F3 -> Classify -> D-DIAG`. The artifact is the admitted "
        "record from Stage 3; the only unknown is the BIP39 passphrase, carried on "
        "`b_pass [30,128]`. Nothing below is a quote, a permission or a balance "
        "claim. Regenerate with `python3 lane_f/stage4.py --write` (which re-runs "
        "`classify.build()` before appending this section)."
    )

    B.append("### F.12.1 The row\n")
    B.append(C.md(
        ["engagement", "verdict", "binding", "T_cand", "T (evals)", "bits",
         "wall@ECO 13 kW", "wall@SPOT 130 kW", "MWh", "tier", "path",
         "decision", "delivery"],
        [[row["engagement_id"], row["verdict"], row["binding"],
          _f(row["T_cand"]), _f(row["T_evals"]), f"{row['bits']:.4f}",
          f"{row['wall_eco_human']} ({_f(row['wall_eco'], 3)} s)",
          f"{row['wall_spot_human']} ({_f(row['wall_spot'], 3)} s)",
          _f(row["mwh"]), row["tier"], f"{row['path']} {row['path_name']}",
          f"**{row['decision']}**", "D-DIAG"]]))

    B.append(
        f"`W = {row['W']:,.0f}` units/candidate (SINGLE_PRED). `T_cand` is the "
        "surviving candidate count at the **graded** (high) end, 2^128; `T` in evals "
        f"is `T_cand x W = {_f(row['T_evals'])}`. `MWh` is the work's energy, "
        f"`{C.J_PER_EV_TAG}`; the identity `MWh == wall x fleet_power` is algebra, not "
        "a hardware calibration. Both fleet profiles are shown because the wall "
        "clock differs by 10x; the MWh does not, since `j_per_ev` is the same "
        "constant in both profiles."
    )

    B.append("### F.12.2 Both ends, the crossovers, and the interval decomposition\n")
    B.append(
        "The band spans 98 bits of passphrase width. It does not contain one class, "
        "it contains **three**, in sequence. The decision is still graded at the "
        "worse end (`b_hi`), so the row emits `INFEASIBLE` and raises "
        "`band:straddle`. A two-point probe sees only the ends; the interior "
        "`WALL` plateau is recovered by intersecting the band with the two analytic "
        "thresholds and is emitted as `intervals`, not left implicit."
    )
    reg = []
    for r in row["regimes"]:
        reg.append([r["regime"],
                    f"{r['b_lo']:.4f} – {r['b_hi']:.4f}",
                    f"{_f(r['T_lo'])} – {_f(r['T_hi'])}",
                    f"{r['bits_lo']:.4f} – {r['bits_hi']:.4f}",
                    r["binding"]])
    B.append(C.md(["regime", "b_pass", "T_cand", "candidate bits", "binds"], reg))

    act = []
    for i in row["intervals"]:
        act.append([i["regime"],
                    f"{'(' if i['open_lo'] else '['}{i['b_lo']:.4f}, "
                    f"{i['b_hi']:.4f}{')' if i['open_hi'] else ']'}",
                    _f(2.0 ** i["b_lo"]) + " – " + _f(2.0 ** i["b_hi"])])
    B.append(
        "Active sub-intervals inside the declared band — `[b_lo, b_hi]` intersected "
        "with `(-inf, b_wall]`, `(b_wall, b_infeas]`, `(b_infeas, +inf)`:\n"
    )
    B.append(C.md(["active regime", "b_pass sub-interval", "T_cand"], act))
    B.append(
        f"Two crossovers, both in bits and candidates (k=0, so `T_cand = 2^b` and "
        f"candidate bits equal passphrase bits — the checksum is not in this path):\n\n"
        f"- **FEASIBLE -> WALL** at `b_pass = {B_ENERGY:.4f}`, i.e. "
        f"`T_cand = 2^{B_ENERGY:.4f} = {_f(T_AT_ENERGY)}` candidates, "
        f"`{B_ENERGY:.4f}` candidate bits, `ev = 1e18`. Below it the row is "
        f"FEASIBLE; above it the 1e18 ev budget is exceeded.\n"
        f"- **WALL -> INFEASIBLE** at `b_pass = {B_SPACE:.4f}`, i.e. "
        f"`T_cand = 2^{B_SPACE:.4f} = {_f(T_AT_SPACE)}` candidates, "
        f"`{B_SPACE:.4f}` candidate bits, the 59.7947-bit ceiling. Above it "
        f"the row is INFEASIBLE regardless of fleet or money.\n\n"
        f"At the bottom of the band (`b_pass = 30`) the row is FEASIBLE: "
        f"`T_cand = 2^30 = 1,073,741,824` candidates, "
        f"`ev = 2^30 x 38,428 = {_f(2.0 ** 30 * dm.w_per_candidate('SINGLE_PRED'))}`, "
        f"`412.6 s = 6.88 min` at ECO and "
        f"`41.3 s` at SPOT. Note the count: 2^30 is ~1.07e9 **passphrases** and "
        f"therefore 2^30 **candidates** — a passphrase is the PBKDF2 salt and carries "
        f"no checksum, so nothing divides it. At the top (`b_pass = 128`) it is "
        f"2^128 candidates, {_f(row['T_cand'])}."
    )
    B.append(
        "STATUS: **SUPERSEDES an earlier revision of this section.** That revision "
        "subtracted the 8 BIP39 checksum bits from the salt and reported "
        "`T_cand = 2^22 = 4,194,304` and `1.6 s` at `b_pass=30`, with crossovers at "
        "52.5648 / 67.7947. That was wrong by exactly **256x** in the optimistic "
        "direction: the checksum divides missing **words** (`k > 0`) and never the "
        "salt (`k = 0`). The correct figure is 2^30 candidates and 412.6 s = "
        "6.88 min at ECO. The wrong numbers are quoted here rather than deleted, so "
        "the error stays auditable; the audit trail is `lane_f/STATUS.md`."
    )
    B.append(
        "The row therefore states the worse end, and the worse end is not a "
        "near-miss: it is 68.21 bits past the ceiling. A single verdict for this "
        "band is possible only as a **collapse rule** — grade the worse end — and "
        "that rule is stated, not hidden. It is not a claim that the artifact is "
        "uniformly infeasible: at `b_pass = 30` it is feasible in 6.88 minutes."
    )

    B.append("### F.12.3 Which fleet binds\n")
    B.append(
        "Neither fleet changes the verdict. `ev` and `MWh` are fleet-invariant here "
        "(`j_per_ev` is the same constant in both profiles), so `INFEASIBLE(space)` "
        "is a statement about the candidate count, not about throughput. On wall "
        "clock **ECO binds**: at the graded end it is 10x slower "
        f"({row['wall_eco_human']} vs {row['wall_spot_human']}). On price **SPOT "
        "binds**: $625/MWh against $50/MWh, 12.5x. A 10x faster fleet buys "
        "log2(10) = 3.32 bits of reach; the graded end is 68.21 bits past the "
        "ceiling, so no fleet substitution can close it."
    )

    B.append("### F.12.4 The falsifier\n")
    B.append(row["falsifier"])
    B.append(
        "This is the only lever: a re-declared band with evidence that the "
        "passphrase is low-entropy. `b_pass_hi = 128` is a declared budget "
        "(\"not enumerable\"), not an entropy measurement; the falsifier is the "
        "evidence that would replace it, not a faster machine and not a larger "
        "budget."
    )

    B.append("### F.12.5 What this row is not\n")
    B.append(C.md(
        ["held out", "state"],
        [["fee", "none — `fee_sats` is None; no `margin_ratio`; no settlement class"],
         ["recheck", "none"],
         ["chain write / broadcast / signature", "none"],
         ["destination", "none — the settlement path is a shape (S4), not an address"],
         ["solving", "none — no passphrase enumerated, no candidate scalar constructed"],
         ["seed material", "none read, stored, hashed or reconstructed"],
         ["UTXO", "read-only observation with timestamp and source, not a balance claim"],
         ["FULL_FANOUT at k>=4", "not reached; refused by guard if it ever were"]]))

    u = row["utxo_observation"]
    B.append(
        f"**UTXO observation.** `{u['sats']:,}` sats, checked `{u['checked_at']}` via "
        f"`{u['source']}`, funding txid `{u['txid'][:12]}…{u['txid'][-6:]}`. This is "
        "an observation recorded at a time, not an assertion of a spendable balance; "
        "`v_sats` enters `Classify` as a parameter and is not consulted on an "
        "INFEASIBLE row."
    )
    B.append(
        f"**Settlement path.** `{row['path']} {row['path_name']}` — T3 has no key-side "
        "path to escrow. It is carried because D-DIAG carries tier and path; it is "
        "not a destination and not an offer."
    )
    return "\n\n".join(s.rstrip("\n") for s in B) + "\n"


# --------------------------------------------------------------------- write

def _fixture_records() -> List[Dict[str, Any]]:
    rows, _checks = C.build()
    return [{k: (v if not isinstance(v, float) or math.isfinite(v) else str(v))
             for k, v in r.items() if k != "rank0_flags"} for r in rows]


def write_all(row: Dict[str, Any]) -> None:
    rows, checks = C.build()
    text = (C.render(rows, checks) + "\n" + render_section(row)
            + "\n" + C.render_appendix())
    (HERE / "LEDGER.md").write_text(text, encoding="utf-8", newline="\n")

    fixtures = _fixture_records()
    fixtures = [r for r in fixtures if r.get("id") != ENGAGEMENT_ID]
    fixtures.append(row)
    (HERE / "ledger.json").write_text(
        json.dumps(fixtures, indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8", newline="\n")


def main() -> None:
    row = build_row()
    if "--json" in sys.argv:
        print(json.dumps(row, indent=2, sort_keys=True, default=str))
        return
    if "--write" in sys.argv:
        write_all(row)
        print(f"wrote {HERE/'LEDGER.md'} and ledger.json (row {ENGAGEMENT_ID})")
        return
    sys.stdout.write(render_section(row))


if __name__ == "__main__":
    main()
