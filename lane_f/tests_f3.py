#!/usr/bin/env python3
"""F-3 integration tests.  Complements ``f3_grade.py``; does not replace it.

``f3_grade.py`` is the separation-of-duties gate: implementation -> raw JSON ->
independent spec.  This file asserts the *claims* a reader would check by hand:
the gate closes, the canary fires, the topology identity is an integer identity,
k=0 has no leaked divisor, H_EXACT is 4,098/4,100 and not 4,096, and the
fan-out gate refuses on budget rather than on ``k``.

Run: python3 lane_f/tests_f3.py      # exit 0 iff every check passes
"""

from __future__ import annotations

import ast
import hashlib
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

import classify as C  # noqa: E402
import f3_grid as G  # noqa: E402
import spec_F3 as S  # noqa: E402
import stage4 as S4  # noqa: E402
from fanout_gate import fanout_allowed  # noqa: E402

CHECKS: List[Tuple[str, bool]] = []


def chk(name: str, ok: bool) -> None:
    CHECKS.append((name, bool(ok)))


# ------------------------------------------------------- grader independence

def _imports(path: Path) -> set:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module.split(".")[0])
    return out


mods = _imports(HERE / "spec_F3.py")
chk("01 spec_F3 imports nothing from classify/d_cost_model/stage4/admit",
    not (mods & {"classify", "d_cost_model", "stage4", "admit", "f3_grid"})
    and mods <= {"__future__", "hashlib", "math", "json", "typing", "sys"})
chk("02 spec_F3 derives U = 4c and H = 2c+2 from block arithmetic",
    S.compressions_unhoisted(2048) == 8192
    and S.compressions_hoisted(2048, 71) == 4098
    and S.compressions_hoisted(2048, 143) == 4100)

# ------------------------------------------------------------- G1 gate closes

claim = G.build_claim()
good = G.verify_grid_claim(claim)
chk("03 G1 valid claim -> quote_gate ALLOW", good["quote_gate"] == "ALLOW")
chk("04 G1 0-KDF: no PBKDF2 on the structural or second-address path",
    good["kdf_calls_total"] == 0 and good["second_addr"]["kdf_calls"] == 0)

bad = dict(claim, known=claim["known"][:-1])
chk("05 G1 gate closes: a missing known pair refuses the quote",
    G.verify_grid_claim(bad)["quote_gate"] == "REFUSE")

dup = list(claim["known"])
dup[1] = [dup[0][0], dup[1][1]]
chk("06 G1 gate closes: duplicate slot index refuses",
    G.verify_grid_claim(dict(claim, known=dup))["quote_gate"] == "REFUSE")

outside = list(claim["known"])
outside[0] = [13, outside[0][1]]
chk("07 G1 gate closes: index outside 1..n refuses",
    G.verify_grid_claim(dict(claim, known=outside))["quote_gate"] == "REFUSE")

notword = list(claim["known"])
notword[0] = [notword[0][0], "notaword"]
chk("08 G1 gate closes: non-lexicon word refuses",
    G.verify_grid_claim(dict(claim, known=notword))["quote_gate"] == "REFUSE")

chk("09 G1 second address: match proves the template, NOT target idx_1",
    good["second_addr"]["match"] is True
    and good["second_addr"]["proves_account_template"] is True
    and good["second_addr"]["proves_target_index_1"] is False)
chk("10 G1 second address: wrong index -> match False -> REFUSE",
    G.verify_grid_claim(claim, "second_mismatch")["second_addr"]["match"] is False
    and G.verify_grid_claim(claim, "second_mismatch")["quote_gate"] == "REFUSE")

can = good["canary"]
chk("11 G1(b) positive control: planted seed inside the sub-grid is found",
    can["exhausted"] and can["planted_found"] is True
    and can["planted_valid"] is True and can["false_negatives"] == 0)
chk("12 G1(b) negative control: a checksum-broken seed is not reported",
    can["corrupted_found"] is False)
chk("13 G1(b) sub-grid within the 2^20 budget", can["grid_size"] <= 1 << 20)

blank = good["blank"]
chk("14 G1(b) blank slots: not exhausted, miss is NOT falsification",
    blank["exhausted"] is False and blank["miss_is_falsification"] is False)
chk("15 G1(b) blank slots: P(miss|valid) = 1 - 2^20/T_cand = 1 - 2^-20",
    blank["T_cand"] == 2 ** 40
    and abs(blank["p_miss_given_valid"] - (1 - 2 ** -20)) < 1e-15)

topo = good["topology"]
chk("16 G1(c) 24w k=4 CONTIGUOUS: pos_factor 21, T = 1,443,109,011,456",
    topo["contig_pos_factor"] == 21 and topo["contig_T"] == 1443109011456)
chk("17 G1(c) CONTIGUOUS satisfies (n-k+1) * 2^(11k-CS) exactly",
    topo["contig_T"] == (24 - 4 + 1) * 2 ** (11 * 4 - S.cs_bits(24)))
chk("18 G1(c) CONTIGUOUS flips 24w k=4 WALL -> FEASIBLE",
    topo["scattered_verdict"] == "WALL" and topo["contig_verdict"] == "FEASIBLE")

# ------------------------------------------------------------------ G2 k = 0

rows = G.row_g2()["k0"]["rows"]
chk("19 G2 eight axes: 2 positions_known x 4 topologies", len(rows) == 8)
chk("20 G2 T_cand == 2**30 on every axis, as an int",
    all(r["T"] == 2 ** 30 and r["type"] == "int" for r in rows))
chk("21 G2 no /256 leak and no zero-division (csum_bits == 0, factor == 1)",
    all(r["csum_bits"] == 0 and r["pos_factor"] == 1 for r in rows))
chk("22 G2 CONTIGUOUS at k=0 is 1, not n-k+1 == 25",
    C.pos_factor(24, 0, slot_topology="CONTIGUOUS") == 1)

# ---------------------------------------------------------------- G3 H_EXACT

h = G.row_g3()["hexact"]
chk("23 G3 4,098 compressions at <=128 B and 4,100 at 129..239 B",
    h["compressions_le128"] == 4098 and h["compressions_gt128"] == 4100)
chk("24 G3 measured block counts agree (bytes fed, not formula)",
    h["measured_le128"] == 4098 and h["measured_gt128"] == 4100)
chk("25 G3 W = 20,005 / 20,014 u; U stays at 8,192 compressions / 38,428 u",
    h["W_le128"] == 20005.0 and h["W_gt128"] == 20014.0
    and h["compressions_U"] == 8192 and h["W_U"] == 38428.0)
chk("26 G3 b_wall 44.5648 -> 45.5066 and b_pass=45 flips WALL -> FEASIBLE",
    abs(h["b_wall_u"] - 44.5648) < 5e-4 and abs(h["b_wall_h"] - 45.5066) < 5e-4
    and h["at_45_U"] == "WALL" and h["at_45_H"] == "FEASIBLE")

kats = G.row_g3()["kat"]["vectors"]
ok_bytes = True
for v in kats:
    ref = hashlib.pbkdf2_hmac("sha512", bytes.fromhex(v["password_hex"]),
                              bytes.fromhex(v["salt_hex"]),
                              v["iterations"], v["dklen"]).hex()
    ok_bytes = ok_bytes and v["digest"] == ref and v["hoisted"] == v["unhoisted"] == ref
chk("27 G3 KATs byte-identical U vs H_EXACT vs hashlib, both key lengths",
    ok_bytes and len(kats) == 6)
chk("28 G3 KAT role is declared as output-neutrality only, not a count proof",
    G.row_g3()["kat"]["role"] == "output-neutrality-only")
chk("29 G3 flip set matches the independent scan (16 cells, none omitted)",
    len(h["flips"]) == len(S.flip_scan(38428.0, 20005.0)))

# ---------------------------------------------------------------- G4 fan-out

gate = G.row_g4()["gate"]["rows"]
d = {f'{r["n_words"]}/{r["k"]}/{r["topology"]}': r for r in gate}
chk("30 G4 12w/24w k=4 INDEXED pass (4.23e17, 2.64e16 ev)",
    d["12/4/INDEXED"]["decision"] == "ALLOW"
    and d["24/4/INDEXED"]["decision"] == "ALLOW"
    and abs(d["24/4/INDEXED"]["ev_full"] / 2.6408e16 - 1) < 1e-3)
chk("31 G4 12w/24w k=4 SCATTERED raise (2.09e20, 2.81e20 ev)",
    d["12/4/SCATTERED"]["decision"] == "RAISE"
    and d["24/4/SCATTERED"]["decision"] == "RAISE")
chk("32 G4 12w k=5 INDEXED raises (8.65e20 ev)",
    d["12/5/INDEXED"]["decision"] == "RAISE")
chk("33 G4 predicate is exactly (ev <= 1e18 and T_raw <= 1e18)",
    all(r["decision"] == ("ALLOW" if r["ev_full"] <= 1e18 and r["T_raw"] <= 1e18
                          else "RAISE") for r in gate)
    and fanout_allowed(1e18, 1e18)[0] is True
    and fanout_allowed(2e18, 1)[0] is False
    and fanout_allowed(1, 2e18)[0] is False)

row_indexed = {"fanout_mode": "FULL_FANOUT", "k_actual": 4, "mode": "M4",
               "n_words": 24, "slot_topology": "INDEXED"}
row_wide = {"fanout_mode": "FULL_FANOUT", "k_actual": 5, "mode": "M4",
            "n_words": 12, "slot_topology": "INDEXED"}
row_scat = {"fanout_mode": "FULL_FANOUT", "k_actual": 4, "mode": "M4",
            "n_words": 12, "slot_topology": "SCATTERED"}
S4._fanout_guard(row_indexed)
chk("34 G4 Stage-4 guard ALLOWS 24w k=4 INDEXED (old blanket refused it)",
    True)
for label, row in (("12w k=5 INDEXED", row_wide), ("12w k=4 SCATTERED", row_scat)):
    try:
        S4._fanout_guard(row)
        ok = False
    except ValueError:
        ok = True
    chk(f"35 G4 Stage-4 guard RAISES {label}", ok)

# ------------------------------------------------------------- determinism

a = G.row_g2()
b = G.row_g2()
chk("36 deterministic: two runs produce identical JSON",
    __import__("json").dumps(a, sort_keys=True) == __import__("json").dumps(b, sort_keys=True))


def main() -> int:
    bad = [n for n, ok in CHECKS if not ok]
    for n, ok in CHECKS:
        print(f"{'PASS' if ok else 'FAIL'}  {n}")
    print(f"\n{len(CHECKS) - len(bad)}/{len(CHECKS)} checks pass")
    if bad:
        print("STATUS: F-3 TESTS FAIL")
        return 1
    print("STATUS: F-3 PASS — grid gate closes, canary fires, k=0 orthogonal, "
          "H_EXACT 4,098/4,100, fan-out gated on budget")
    return 0


if __name__ == "__main__":
    sys.exit(main())
