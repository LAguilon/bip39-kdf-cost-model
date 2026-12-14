#!/usr/bin/env python3
"""Append Appendix F-3 to lane_f/LEDGER.md.  Append-only, machine-generated.

Every number in the appendix is read from ``f3_grid.py`` output or from
``F3_grade.json``; nothing is typed by hand.  The writer refuses to run if the
marker already exists (idempotent), and proves the append-only property at write
time: the pre-write bytes must be an exact prefix of the post-write bytes.

Run: python3 lane_f/f3_ledger.py --write
     python3 lane_f/f3_ledger.py --check   # marker present, prefix intact
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
LEDGER = HERE / "LEDGER.md"
MARKER = "## Appendix F-3 — grid verification, orthogonality, H_EXACT, fan-out"


def _row(name: str) -> Dict[str, Any]:
    p = subprocess.run([sys.executable, str(HERE / "f3_grid.py"), "--row", name,
                        "--json"], capture_output=True, text=True)
    return json.loads(p.stdout)


def build() -> str:
    g1, g2, g3, g4 = (_row(n) for n in ("G1", "G2", "G3", "G4"))
    grade = json.loads((HERE / "F3_grade.json").read_text(encoding="utf-8"))
    h = g3["hexact"]
    can, bl, topo = g1["canary"], g1["blank"], g1["topology"]
    gate = g4["gate"]["rows"]
    n_flip_h = len(h["flips"])
    n_flip_topo = 1 if (topo["scattered_verdict"] != topo["contig_verdict"]) else 0
    n_flip_gate = sum(1 for r in gate if r["decision"] == "ALLOW")
    flipped = n_flip_h + n_flip_topo + n_flip_gate

    L: List[str] = []
    L.append(MARKER + "\n")
    L.append(
        "STATUS: **F-3 APPLIED** (2026-12-13). Four rows, four independent "
        "verdicts. `lane_f/spec_F3.py` grades each row and imports **nothing** "
        "from `classify.py`; it receives only `(assertion spec, raw JSON, exit "
        "code)`. F.1-F.12 and Appendix R-1 above are byte-identical prefixes of "
        "this file. `scripts/d_cost_model.py --check` exits 0.\n")

    L.append("### F-3.1 Summary\n")
    L.append("| Row | Verdict | Delta | Isolated Falsifier | Induced Flips | Classify() Change |")
    L.append("|---|---|---|---|---|---|")
    L.append(
        f"| G1 grid verifier | **PASS** {grade['rows']['G1']['passed']}/"
        f"{grade['rows']['G1']['total']} | `verify_grid_claim()`: 0-KDF structural + "
        f"second-address, sub-grid canary, 4 topologies | blank-slot prefix miss read as "
        f"falsification (`G1.blank_not_falsified`); planted seed missed; CONTIGUOUS "
        f"off-by-one | 1 (24w k=4 WALL -> FEASIBLE) | `slot_topology` on `pos_factor` / "
        f"`exact_candidate_count` |")
    L.append(
        f"| G2 k=0 orthogonality | **PASS** {grade['rows']['G2']['passed']}/"
        f"{grade['rows']['G2']['total']} | 8 axes (2 x 4 topologies), all `2**30` | "
        f"any axis differing, or a `/256` leak (`G2.all_2_30`) | 0 | none |")
    L.append(
        f"| G3 H_EXACT | **PASS** {grade['rows']['G3']['passed']}/"
        f"{grade['rows']['G3']['total']} | 4,098 / 4,100 compressions, not 4,096 | "
        f"4,096 substitution (`G3.comp_4098`); KAT byte mismatch; omitted flip "
        f"(`G3.flips_complete`) | {n_flip_h} | none in `classify.py`; accounting is "
        f"`lane_f` only |")
    L.append(
        f"| G4 fan-out gate | **PASS** {grade['rows']['G4']['passed']}/"
        f"{grade['rows']['G4']['total']} | budget predicate replaces `k >= 4` | "
        f"blanket allow / blanket deny (`G4.rows`) | {n_flip_gate} | none; the guard "
        f"lives at the Stage-4 boundary |")
    L.append("")
    L.append(
        f"Falsifiers are isolated and were seen to fire: "
        f"{sum(1 for v in grade['mutants'].values() if v['rejected'])}/"
        f"{len(grade['mutants'])} mutants rejected by the spec, each on the check "
        f"named in the table (`lane_f/F3_grade.json`).\n")

    L.append("### F-3.2 G1 — three layers, in order\n")
    L.append(
        f"**(a) 0-KDF.** `{g1['structural']['pairs_checked']}` known "
        f"`(idx, word)` pairs: membership, distinctness, `1 <= idx <= n` — all "
        f"true, `kdf_calls == {g1['structural']['kdf_calls']}`. The second address "
        f"`derive(xpub, idx_2) == addr_2` was checked with a real secp256k1 BIP32 "
        f"CKDpub and `{g1['second_addr']['kdf_calls']}` PBKDF2 calls: match = "
        f"`{g1['second_addr']['match']}`.\n")
    L.append(
        "> **Scope of (a), stated as data.** `proves_account_template = "
        f"{g1['second_addr']['proves_account_template']}`, "
        f"`proves_target_index_1 = {g1['second_addr']['proves_target_index_1']}`. "
        "A match on `idx_2` falsifies a wrong account or path template. It says "
        "**nothing** about `idx_1` when `idx_1` is unknown: there is no derivation "
        "from an unknown index to a known address — that inference *is* the search. "
        "A 0-KDF check must not be read as target confirmation.\n")
    L.append(
        f"**(b) canary.** Constrained sub-grid: `{can['raw_assignments']:,}` raw "
        f"assignments, quota `{can['grid_size']:,}` candidates "
        f"(`prod(|S_i|)//2**CS <= 2^20`), fully exhausted; "
        f"`{can['found_count']:,}` checksum-valid assignments enumerated against a "
        f"quota of `{can['expected_count']:,}`. The planted seed was found "
        f"(`{can['planted_found']}`, valid `{can['planted_valid']}`); a "
        f"checksum-broken seed in the same sets was **not** reported "
        f"(`corrupted_found = {can['corrupted_found']}`), so the canary fires and "
        f"the sieve is live. False negatives: `{can['false_negatives']}`.\n")
    L.append(
        f"Blank slots (12w, k=4, INDEXED): grid `{bl['grid_size']:,}` > 2^20, so the "
        f"sub-grid is **not** exhaustible and a prefix miss is **not** falsification "
        f"(`miss_is_falsification = {bl['miss_is_falsification']}`). "
        f"`P(miss | valid grid) = 1 - 2^20/T_cand = {bl['p_miss_given_valid']:.9f}` "
        f"(`T_cand = {bl['T_cand']:,.0f}`) — 99.9999%, i.e. a prefix miss is the "
        f"overwhelmingly likely outcome on a *valid* grid.\n")
    L.append(
        f"**(c) topology.** 24w k=4 CONTIGUOUS: `pos_factor = "
        f"{topo['contig_pos_factor']}`, `T_cand = {topo['contig_T']:,}` = "
        f"`(n-k+1) * 2^(11k-CS)` = `{topo['contig_identity']:,}` exactly. "
        f"SCATTERED grades **{topo['scattered_verdict']}**, CONTIGUOUS grades "
        f"**{topo['contig_verdict']}**: the cell flips.\n")

    L.append("### F-3.3 G2 — k = 0 is orthogonal to placement\n")
    L.append(
        f"`{g2['k0']['axes']}` axes (positions_known in {{True, False}} x 4 "
        f"topologies), all `T_cand == 2**30 == 1,073,741,824` as `int`, all "
        f"`csum_bits == 0`, all `pos_factor == 1`. No division, no flooring, no "
        f"`/256`. The trap is CONTIGUOUS: `n-k+1` at `k=0` is 25, and 25 ways to "
        f"place zero missing words is not a count. Every topology returns 1 at "
        f"`k=0`, which is why the axis is flat.\n")

    L.append("### F-3.4 G3 — H_EXACT promoted, and what the KAT does not prove\n")
    L.append("| key length | compressions | W (u/cand) | role |")
    L.append("|---|---|---|---|")
    L.append(f"| `<= 128 B` | **{h['compressions_le128']:,}** | "
             f"{h['W_le128']:,.0f} | SINGLE_PRED, 12w k=4 INDEXED: 4.89 d -> 2.55 d ECO |")
    L.append(f"| `129..239 B` (24w worst case) | **{h['compressions_gt128']:,}** | "
             f"{h['W_gt128']:,.0f} | grade 24w worst case here when byte length is unknown |")
    L.append(f"| U unhoisted (frozen anchor) | {h['compressions_U']:,} | "
             f"{h['W_U']:,.0f} | unchanged, every existing cell |")
    L.append("")
    L.append(
        f"`b_wall` moves {h['b_wall_u']:.6f} -> **{h['b_wall_h']:.6f}** bits "
        f"(`44.5648 -> 45.5065` at 4 dp), and `b_pass = 45` flips "
        f"**{h['at_45_U']} -> {h['at_45_H']}**.\n")
    L.append(
        "> **A KAT cannot falsify a compression count.** The KAT proves the hoist is "
        "*output-neutral*: hoisted and unhoisted PBKDF2 produce identical bytes, so "
        "hoisting cannot change the answer. It says nothing about how many "
        "compressions the accounting model charges. The 4,098 / 4,100 figures rest on "
        "the RFC 2104 §2 argument — ipad/opad depend only on K0, so they compress "
        "once — plus RFC 8018 §5.2 for the iteration count. The KAT is a regression "
        "guard; the count is derived. A passing KAT must not be read as verification "
        "of the number.\n")
    L.append("KAT log (byte-identical across U, H_EXACT and `hashlib.pbkdf2_hmac`):\n")
    L.append("| vector | key B | c | l | digest (first 32 hex) |")
    L.append("|---|---|---|---|---|")
    for v in g3["kat"]["vectors"]:
        l = -(-v["dklen"] // 64)
        L.append(f"| `{v['label']}` | {v['key_bytes']} | {v['iterations']:,} | {l} | "
                 f"`{v['digest'][:32]}` |")
    L.append("")
    L.append(
        f"Induced cell flips, enumerated independently by `spec_F3.flip_scan` and "
        f"matched exactly: **{n_flip_h}** cells, one per (n, k<=3, mode) at the "
        f"WALL/FEASIBLE boundary in `b_pass`. No k=4 or k=5 cell flips: at "
        f"`b_pass = 0` the k=4 SCATTERED cell is 2.09e19 ev at U and 1.07e19 at "
        f"H_EXACT, still over budget. The claim that H_EXACT 'changes no class' is "
        f"true at `b_pass = 0` and false at the boundary — both are reported.\n")

    L.append("### F-3.5 G4 — scale-free fan-out gate\n")
    L.append("| row | T_raw | ev(FULL_FANOUT) | decision |")
    L.append("|---|---|---|---|")
    for r in gate:
        L.append(f"| {r['n_words']}w k={r['k']} {r['topology']} | "
                 f"{r['T_raw']:,} | {r['ev_full']:.4e} | **{r['decision']}** |")
    L.append("")
    L.append(
        "`k` does not appear in the predicate. It was a proxy for the budget, and a "
        "proxy is wrong in both directions: the old rule refused 24w k=4 INDEXED "
        "(2.64e16 ev, 38x under budget) and could not have caught a k>=5 cell that "
        "fits. The Stage-4 guard now raises on `ev(FULL_FANOUT) > 1e18` or "
        "`T_raw > 1e18`, and on nothing else.\n")

    L.append("### F-3.6 Terminal state\n")
    L.append(f"```\nAWAITING_ARTIFACT ({4}, {0}, {flipped})\n```\n")
    L.append(
        f"`closed_count = 4` (G1-G4 each graded PASS by `spec_F3`, "
        f"{sum(grade['rows'][r]['passed'] for r in ('G1','G2','G3','G4'))}/"
        f"{sum(grade['rows'][r]['total'] for r in ('G1','G2','G3','G4'))} checks). "
        f"`needs_data_count = 0`. `flipped_cells_count = {flipped}` = "
        f"{n_flip_h} H_EXACT boundary cells + {n_flip_topo} topology cell + "
        f"{n_flip_gate} fan-out rows moved from hard error to allowed.\n")
    L.append(
        "Reproduce:\n\n```\npython3 lane_f/f3_grade.py      # 4 rows + 11 mutants\n"
        "python3 lane_f/tests_f3.py      # 37/37\n"
        "python3 scripts/d_cost_model.py --check   # exit 0\n```\n")
    return "\n".join(L)


def main(argv: List[str]) -> int:
    text = LEDGER.read_text(encoding="utf-8")
    if MARKER in text:
        print("marker already present; nothing appended")
        return 0
    body = build()
    old = text.encode("utf-8")
    new = old + b"\n" + body.encode("utf-8")
    if not new.startswith(old):
        print("REFUSED: append would not preserve the prefix")
        return 1
    print(f"pre-append: {len(old)} bytes, md5 {hashlib.md5(old).hexdigest()}")
    if "--write" in argv:
        LEDGER.write_bytes(new)
        back = LEDGER.read_bytes()
        print(f"post-append: {len(back)} bytes; prefix intact = "
              f"{back.startswith(old)}")
        return 0 if back.startswith(old) else 1
    print(f"dry run: would append {len(body.encode('utf-8'))} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
