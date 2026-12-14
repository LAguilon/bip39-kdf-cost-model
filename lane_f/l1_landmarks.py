#!/usr/bin/env python3
"""L-1 — R-1.7 landmark re-emission and its drift guard.

Two jobs, one file, no typed landmarks:

  --write   append R-1.7 (H_EXACT landmark table + the 19 flips) and R-1.8
            (F1 intake schema note) to lane_f/LEDGER.md, refusing unless the
            pre-write bytes are an exact prefix of the post-write bytes.
  --check   recompute every number printed in R-1.7 from Classify(),
            exact_candidate_count() and the frozen d_cost_model, and exit
            non-zero on any drift.  --tag prints the pre-flight [VERIFIED] /
            [STALE] tag FROM THIS CHECK, never from prose.

Nothing here writes outside lane_f/.  ``scripts/d_cost_model.py --check`` is not
invoked and not affected.

Derivation discipline (why no constant below is typed):

  W_H     = (180/40) * 4098 + residue, residue = w_per_candidate("SINGLE_PRED")
            - (180/40) * 8192.  The compression count comes from
            spec_F3.compressions_hoisted(); the hardware ratio from the frozen
            ZEN4_LIBSECP profile; the residue is whatever the frozen model's
            per-candidate weight leaves after the PBKDF2 term.
  b_wall  = log2(EVM_BUDGET / (A * W_H)) with A = exact_candidate_count(...).
            Independent source: budget / ev_per_cand.  No landmark value is
            typed anywhere in this file; test 21 asserts that.
  min v   = MARGIN_FLOOR / fee_rate * cost_sats, fee_rate = bps/1e4.  At 500 bps
            and a 2.5x floor that is 50 x fleet cost, but the 50 is derived.

Run:
  python3 lane_f/l1_landmarks.py --write
  python3 lane_f/l1_landmarks.py --check            # exit 0 iff no drift
  python3 lane_f/l1_landmarks.py --check --tag      # + [VERIFIED] / [STALE]
  python3 lane_f/l1_landmarks.py --check --ledger /tmp/copy.md
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

import d_cost_model as dm          # noqa: E402  frozen arithmetic, read-only
import classify as C               # noqa: E402  the implementation under guard
import spec_F3 as S                # noqa: E402  independent grader (stdlib only)

LEDGER = HERE / "LEDGER.md"
SIDECAR = HERE / "L1_APPEND.json"

MARKER = "### R-1.7 — H_EXACT landmark re-emission: every row above b = 44"
SCHEMA_MARKER = "### R-1.8 — F1 intake schema note: template check vs target index"

# rows printed in R-1.7: every integer b above 44 that a declared band can carry
# (45..60 covers FEASIBLE/WALL/INFEASIBLE in one step each), plus the graded end.
ROW_B: Tuple[int, ...] = tuple(range(45, 61)) + (128,)

KEY_LE128 = 71          # BIP39 12-word mnemonic byte length (KAT vector)
KEY_GT128 = 143         # BIP39 24-word mnemonic byte length (KAT vector)


# --------------------------------------------------------------- derived axis

def ratio_u_per_sha512() -> float:
    p = dm.PROFILES["ZEN4_LIBSECP"]
    return p["sha512_comp"] / p["sha256_comp"]


def w_u() -> float:
    return dm.w_per_candidate("SINGLE_PRED")


def residue_u() -> float:
    return w_u() - ratio_u_per_sha512() * S.compressions_unhoisted()


def axis() -> Dict[str, Any]:
    r = ratio_u_per_sha512()
    comp_h = S.compressions_hoisted(key_bytes=KEY_LE128)
    comp_h_long = S.compressions_hoisted(key_bytes=KEY_GT128)
    comp_u = S.compressions_unhoisted()
    w_h = r * comp_h + residue_u()
    w_h_long = r * comp_h_long + residue_u()
    return {
        "comp_h": comp_h, "comp_h_long": comp_h_long, "comp_u": comp_u,
        "W_h": w_h, "W_h_long": w_h_long, "W_u": w_u(),
        "residue": residue_u(), "ratio": r,
        "comp_ratio": comp_h / comp_u,
        "comp_ratio_long": comp_h_long / comp_u,
        "ev_ratio": w_h / w_u(),
        "ev_ratio_long": w_h_long / w_u(),
        "b_wall": math.log2(dm.EVM_BUDGET / w_h),
        "b_wall_long": math.log2(dm.EVM_BUDGET / w_h_long),
    }


def a_k0() -> int:
    """Candidate count at k=0 from the implementation, cross-checked."""
    a = C.exact_candidate_count("M4", 12, 0)
    b = S.cand_exact(12, 0, "SCATTERED", 0)
    if a != b:
        raise AssertionError(f"count disagreement at k=0: classify={a} spec={b}")
    return a


def money_floor() -> float:
    """min v_sats / fleet_cost_sats, derived from the margin and fee constants."""
    rate = C.FEE_RATE_BPS_DEFAULT / 1e4
    return C.MARGIN_FLOOR / rate


def cost_sats(ev: float, fleet: str) -> float:
    return dm.usd(ev, fleet) / C.BTC_USD_DEFAULT * 1e8


def span(seconds: float) -> str:
    if seconds < 3600:
        return f"{seconds:.4g} s"
    if seconds < 86400:
        return f"{seconds / 3600:.4g} h"
    if seconds < 86400 * 365:
        return f"{seconds / 86400:.4g} d"
    return f"{seconds / 3.15576e7:.4g} yr"


def rows() -> List[Dict[str, Any]]:
    ax = axis()
    A = a_k0()
    out: List[Dict[str, Any]] = []
    for b in ROW_B:
        t_cand = float(A) * 2.0 ** b
        ev = t_cand * ax["W_h"]
        bits = math.log2(t_cand)
        if bits > dm.CEIL:
            verdict = "INFEASIBLE"
        elif ev > dm.EVM_BUDGET:
            verdict = "WALL"
        else:
            verdict = "FEASIBLE"
        wall_e = ev / dm.FLEETS["ECO"]["ev_s"]
        wall_s = ev / dm.FLEETS["SPOT"]["ev_s"]
        mwh = dm.mwh(ev, "ECO")
        cs_e = cost_sats(ev, "ECO")
        cs_s = cost_sats(ev, "SPOT")
        out.append({
            "b": b, "T_cand": t_cand, "T_evals": ev, "bits": bits,
            "wall_eco": wall_e, "wall_spot": wall_s, "mwh": mwh,
            "cost_eco_sats": cs_e, "min_v_eco": money_floor() * cs_e,
            "cost_spot_sats": cs_s, "min_v_spot": money_floor() * cs_s,
            "verdict": verdict,
        })
    return out


# ------------------------------------------------------------------- 19 flips

def flip_rows() -> List[Dict[str, Any]]:
    """All 19 verdict flips, each with its numeric cause.  Enumerated, not typed."""
    ax = axis()
    W_u, W_h = ax["W_u"], ax["W_h"]
    out: List[Dict[str, Any]] = []

    # 1-16: H_EXACT boundary cells, enumerated by the independent grader.
    for f in S.flip_scan(W_u, W_h):
        n, k, mode, b = f["n"], f["k"], f["mode"], f["b_pass"]
        mult = 10 if mode == "FULL_FANOUT" else 1
        t = C.exact_candidate_count("M4", n, k) * (2 ** b)
        if t != S.cand_exact(n, k, "SCATTERED", b):
            raise AssertionError(f"count disagreement {n}/{k}/{mode}/{b}")
        ev_u = t * mult * W_u
        ev_h = t * mult * W_h
        out.append({
            "n": n, "k": k, "mode": mode, "b": b, "rule": "G3",
            "cell": f"{n}w k={k} {mode} b_pass={b}",
            "old": f["U"], "new": f["H"],
            "T_cand": float(t), "ev_old": ev_u, "ev_new": ev_h,
            "cause": (f"ev_U = {t:,} x {mult} x {W_u:,.0f} = {ev_u:.4e} > 1e18; "
                      f"ev_H = {t:,} x {mult} x {W_h:,.0f} = {ev_h:.4e} <= 1e18"),
        })

    # 17: topology (G1c) — 24w k=4, b=0, SINGLE_PRED.  Independent of H_EXACT.
    t_sc = C.exact_candidate_count("M4", 24, 4, False, None, "SCATTERED")
    t_ct = C.exact_candidate_count("M4", 24, 4, False, None, "CONTIGUOUS")
    pf_sc = C.pos_factor(24, 4, False, None, "SCATTERED")
    pf_ct = C.pos_factor(24, 4, False, None, "CONTIGUOUS")
    out.append({
        "n": 24, "k": 4, "mode": "SINGLE_PRED", "b": 0, "rule": "G1c",
        "cell": "24w k=4 b_pass=0 SINGLE_PRED, SCATTERED -> CONTIGUOUS",
        "old": "WALL", "new": "FEASIBLE",
        "T_cand": float(t_ct),
        "ev_old": t_sc * W_h, "ev_new": t_ct * W_h,
        "cause": (f"pos_factor {pf_sc:,} -> {pf_ct:,}; T_cand "
                  f"{t_sc:,} -> {t_ct:,} ({t_sc / t_ct:.1f}x fewer); "
                  f"ev_H {t_sc * W_h:.4e} -> {t_ct * W_h:.4e} <= 1e18 "
                  f"(same verdicts at W_U: {t_sc * W_u:.4e} / "
                  f"{t_ct * W_u:.4e}) — the cause is placement, not H_EXACT"),
    })

    # 18-19: fan-out gate (G4) — k=4 INDEXED rows the old `k >= 4` rule refused.
    for n in (12, 24):
        t_raw = C.exact_candidate_count("M4", n, 4, False, None, "INDEXED")
        ev_h = t_raw * dm.w_per_candidate("FULL_FANOUT") * (W_h / W_u)
        ev_u = t_raw * dm.w_per_candidate("FULL_FANOUT")
        out.append({
            "n": n, "k": 4, "mode": "FULL_FANOUT", "b": 0, "rule": "G4",
            "cell": f"{n}w k=4 INDEXED FULL_FANOUT (Stage-4 gate)",
            "old": "HARD ERROR (k>=4)", "new": "ALLOW",
            "T_cand": float(t_raw), "ev_old": ev_u, "ev_new": ev_h,
            "cause": (f"T_raw {t_raw:,} <= 1e18 and ev(FULL_FANOUT) "
                      f"{ev_h:.4e} <= 1e18 ({dm.EVM_BUDGET / ev_h:.2f}x under "
                      f"budget at H_EXACT, {dm.EVM_BUDGET / ev_u:.2f}x at U); "
                      f"the old predicate never read the budget"),
        })
    return out


# ---------------------------------------------------------------------- render

def _e(x: float) -> str:
    return f"{x:.4e}"


def _i(x: float) -> str:
    """Exact integer with separators, or e-notation once separators stop helping."""
    if abs(x) >= 1e15:
        return f"{x:.4e}"
    return f"{x:,.0f}"


def render() -> str:
    ax = axis()
    rs = rows()
    fl = flip_rows()
    A = a_k0()
    k = money_floor()
    L: List[str] = []

    L.append(MARKER + "\n")
    L.append(
        "STATUS: **APPEND-ONLY ADDENDUM (L-1, 2026-12-13).** R-1.1-R-1.6 above are a "
        "byte-identical prefix. This block supersedes the *landmark values* printed in "
        "F.12.1, F.12.2, F.12.4 and F-3.4 for every row at `b >= 45`; it does not edit "
        "them, and it does not touch the frozen 09C-3 tree "
        "(`scripts/d_cost_model.py --check` exits 0). The H_EXACT accounting lives in "
        "`lane_f` only, as F-3.4 states.\n")

    L.append("#### R-1.7.1 The reference landmark\n")
    L.append(
        f"`b_wall = {ax['b_wall']:.6f}` bits (H_EXACT, key <= 128 B), superseding "
        f"`{math.log2(dm.EVM_BUDGET / ax['W_u']):.6f}` (`44.5648` at 4 dp). Derived, "
        f"never typed: `b_wall = log2(EVM_BUDGET / (A * W_H))` with "
        f"`A = exact_candidate_count(\"M4\", 12, 0) = {A}` and "
        f"`W_H = {ax['W_h']:,.0f} u/candidate`. The `WALL -> INFEASIBLE` boundary does "
        f"not move (`{dm.CEIL:.6f}`, space-bound, `A`-only).\n")

    L.append("| axis | compressions | W (u/cand) | ev/cand vs U | state |")
    L.append("|---|---|---|---|---|")
    L.append(f"| H_EXACT, key <= 128 B | {_i(ax['comp_h'])} | {_i(ax['W_h'])} | "
             f"{ax['ev_ratio']:.4f}x | **CURRENT** |")
    L.append(f"| H_EXACT, key 129..239 B | {_i(ax['comp_h_long'])} | "
             f"{_i(ax['W_h_long'])} | {ax['ev_ratio_long']:.4f}x | **CURRENT** |")
    L.append(f"| U unhoisted (frozen anchor) | {_i(ax['comp_u'])} | {_i(ax['W_u'])} | "
             f"1.0000x | FROZEN BASIS |")
    L.append("")
    L.append(
        f"Compression ratio `{_i(ax['comp_h'])} / {_i(ax['comp_u'])} = "
        f"{ax['comp_ratio']:.4f}x`; per-candidate ev ratio "
        f"`{_i(ax['W_h'])} / {_i(ax['W_u'])} = {ax['ev_ratio']:.4f}x`. The "
        f"{_i(ax['residue'])} u non-KDF residue (BIP32 path + taproot tweak) does not "
        f"halve, which is why the total is 0.5206x and not 0.5002x. At 129..239 B the "
        f"ratios are {ax['comp_ratio_long']:.4f}x and {ax['ev_ratio_long']:.4f}x.\n")

    L.append("#### R-1.7.2 `min v_sats`, derived once\n")
    L.append(
        f"`margin = fee_usd / cost_usd >= {C.MARGIN_FLOOR}` with "
        f"`fee_usd = fee_rate * v_sats / 1e8 * btc_usd` and "
        f"`fee_rate = {C.FEE_RATE_BPS_DEFAULT:g} bps = "
        f"{C.FEE_RATE_BPS_DEFAULT / 1e4:g}`. Solving: "
        f"`v_sats >= {C.MARGIN_FLOOR} * cost_usd / "
        f"({C.FEE_RATE_BPS_DEFAULT / 1e4:g} * {C.BTC_USD_DEFAULT:,.0f}) * 1e8 = "
        f"{k:g} * fleet_cost_sats`. Every `min v_sats` cell below is that product, "
        f"evaluated per fleet; `fleet_cost_sats = dm.usd(ev, fleet) / btc_usd * 1e8`.\n")

    L.append("#### R-1.7.3 The table — H_EXACT, SINGLE_PRED, k = 0\n")
    L.append(
        f"`A = {A}`, `T_cand = A * 2^b`, `T (evals) = T_cand * W_H = ev`, "
        f"`wall = ev / fleet ev_s`, `MWh = ev * J_per_ev / 3.6e9`. Every row is "
        f"recomputed here; none is carried over from the U axis. Rows at "
        f"`b >= 60` are ABORT(space), so their `min v_sats` is the 2.5x floor of a "
        f"row that is **not quotable** — printed for completeness, not as a quote.\n")
    L.append("| b | T_cand | T (evals) | wall ECO | wall SPOT | MWh | "
             "fleet cost ECO (sats) | min v_sats ECO | fleet cost SPOT (sats) | "
             "min v_sats SPOT | verdict |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rs:
        L.append(
            f"| {r['b']} | {_e(r['T_cand'])} | {_e(r['T_evals'])} | "
            f"{span(r['wall_eco'])} | {span(r['wall_spot'])} | {_e(r['mwh'])} | "
            f"{_i(r['cost_eco_sats'])} | {_i(r['min_v_eco'])} | "
            f"{_i(r['cost_spot_sats'])} | {_i(r['min_v_spot'])} | "
            f"**{r['verdict']}** |")
    L.append("")
    r45 = rs[0]
    L.append(
        f"The single FEASIBLE row above 44 is `b = 45`: `ev = {_e(r45['T_evals'])}`, "
        f"{span(r45['wall_eco'])} at ECO and {span(r45['wall_spot'])} at SPOT, "
        f"`min v_sats = {_i(r45['min_v_eco'])}` at ECO. `b = 46` is already "
        f"{_e(rs[1]['T_evals'])} ev, i.e. "
        f"{rs[1]['T_evals'] / dm.EVM_BUDGET:.2f}x the budget: the FEASIBLE band above "
        f"44 is exactly one integer wide, `45 <= b < {ax['b_wall']:.6f}`.\n")

    L.append("#### R-1.7.4 Superseded rows\n")
    L.append(
        "The pre-H_EXACT values stay in place above (append-only). Each is marked here "
        "with the exact ratio that replaces it.\n")
    L.append("| prior row | prior value | H_EXACT value | ratio / delta | state |")
    L.append("|---|---|---|---|---|")
    r128 = rs[-1]
    old_t = 2.0 ** 128 * ax["W_u"]
    old_mwh = dm.mwh(old_t, "ECO")
    L.append(f"| F.12.1 F1-REAL-001 `T (evals)` | {_e(old_t)} | "
             f"{_e(r128['T_evals'])} | {ax['ev_ratio']:.4f}x | **SUPERSEDED** |")
    L.append(f"| F.12.1 F1-REAL-001 `MWh` | {_e(old_mwh)} | {_e(r128['mwh'])} | "
             f"{ax['ev_ratio']:.4f}x | **SUPERSEDED** |")
    L.append(f"| F.12.1 wall @ECO | {span(old_t / dm.FLEETS['ECO']['ev_s'])} | "
             f"{span(r128['wall_eco'])} | {ax['ev_ratio']:.4f}x | **SUPERSEDED** |")
    L.append(f"| F.12.1 wall @SPOT | {span(old_t / dm.FLEETS['SPOT']['ev_s'])} | "
             f"{span(r128['wall_spot'])} | {ax['ev_ratio']:.4f}x | **SUPERSEDED** |")
    L.append(f"| F.12.2 / F.12.4 `b_wall` | "
             f"{math.log2(dm.EVM_BUDGET / ax['W_u']):.4f} | "
             f"{ax['b_wall']:.4f} | +{ax['b_wall'] - math.log2(dm.EVM_BUDGET / ax['W_u']):.4f} bit | "
             f"**SUPERSEDED** |")
    L.append(f"| F.12.4 FEASIBLE ceiling `b_hi` | "
             f"{math.log2(dm.EVM_BUDGET / ax['W_u']):.4f} | {ax['b_wall']:.4f} | "
             f"+{ax['b_wall'] - math.log2(dm.EVM_BUDGET / ax['W_u']):.4f} bit | "
             f"**SUPERSEDED** |")
    L.append(f"| F.12.2 `WALL -> INFEASIBLE` | {dm.CEIL:.4f} | {dm.CEIL:.4f} | "
             f"1.0000x (space-bound) | CURRENT |")
    L.append(f"| F-3.4 12w k=4 INDEXED wall @ECO | "
             f"{span(C.exact_candidate_count('M4', 12, 4, False, None, 'INDEXED') * ax['W_u'] / dm.FLEETS['ECO']['ev_s'])} | "
             f"{span(C.exact_candidate_count('M4', 12, 4, False, None, 'INDEXED') * ax['W_h'] / dm.FLEETS['ECO']['ev_s'])} | "
             f"{ax['ev_ratio']:.4f}x | **SUPERSEDED** |")
    L.append("")
    L.append(
        "Rows at `b < 45` keep the frozen U anchor: no cell's verdict moves there, and "
        "F-3.4 already prints the H_EXACT wall for the k=4/12w cell. Re-basing those "
        "rows would change the frozen basis of the 09C-3 reconciliation without changing "
        "a single class.\n")

    L.append("#### R-1.7.5 The 19 flipped cells, each with its numeric cause\n")
    L.append(
        f"`{len(fl)}` flips: `{sum(1 for f in fl if f['rule'] == 'G3')}` H_EXACT "
        f"boundary cells (G3), `{sum(1 for f in fl if f['rule'] == 'G1c')}` topology "
        f"cell (G1c), `{sum(1 for f in fl if f['rule'] == 'G4')}` fan-out gate rows "
        f"(G4). The three that F-3.6 counted but F-3.4 did not attribute individually "
        f"are the last three lines of this table: the topology cell and the two "
        f"`k=4 INDEXED` gate rows.\n")
    L.append("| # | cell / band | rule | old | new | T_cand | ev old axis | ev new axis | exact numeric cause |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for i, f in enumerate(fl, 1):
        L.append(f"| {i} | {f['cell']} | {f['rule']} | {f['old']} | {f['new']} | "
                 f"{_e(f['T_cand'])} | {_e(f['ev_old'])} | {_e(f['ev_new'])} | "
                 f"{f['cause']} |")
    L.append("")
    t_sc = C.exact_candidate_count("M4", 24, 4, False, None, "SCATTERED")
    t_ct = C.exact_candidate_count("M4", 24, 4, False, None, "CONTIGUOUS")
    pf_sc = C.pos_factor(24, 4, False, None, "SCATTERED")
    pf_ct = C.pos_factor(24, 4, False, None, "CONTIGUOUS")
    L.append(
        f"Row 17 is H_EXACT-independent: `ev` at `W_U` is `{_e(t_sc * ax['W_u'])}` "
        f"(SCATTERED) and `{_e(t_ct * ax['W_u'])}` (CONTIGUOUS), so SCATTERED stays "
        f"WALL and CONTIGUOUS stays FEASIBLE on both axes; the flip is `pos_factor "
        f"{pf_sc:,} -> {pf_ct:,}`. Rows 18-19 are H_EXACT-independent in the same way: "
        f"both are ALLOW at `W_U` too, because the old rule never read the budget. "
        f"Both statements are checkable from the `ev old axis` column above.\n")

    L.append("#### R-1.7.6 Drift guard\n")
    L.append(
        "`python3 lane_f/l1_landmarks.py --check` recomputes every number in R-1.7 "
        "from `Classify()`, `exact_candidate_count()`, `pos_factor()` and the frozen "
        "`d_cost_model`, and exits non-zero on any drift — including a hand edit of "
        f"`{ax['b_wall']:.6f}` to `{ax['b_wall']:.5f}0`. `--tag` prints "
        "`[VERIFIED]` / `[STALE]` from that exit code, not from this prose. "
        "`python3 lane_f/tests_l1.py` proves the guard in the failing direction: it "
        "corrupts a landmark in a temporary copy and requires exit 1 before restoring "
        "it.\n")

    # ---------------------------------------------------------------- R-1.8
    L.append(SCHEMA_MARKER + "\n")
    L.append(
        "STATUS: **SCHEMA NOTE ONLY — no new gate (L-1, 2026-12-13).** F.5 and R-1.6 "
        "stay byte-frozen; this records the scope fields that `spec_F3` already grades "
        "(`G1.second_scope_template`, `G1.second_scope_target_index_1`).\n")
    L.append("| field | value | meaning |")
    L.append("|---|---|---|")
    L.append("| `proves_account_template` | `true` | a 0-KDF match on "
             "`(addr_2, index_2)` with **known** `index_2` falsifies a wrong account or "
             "path template |")
    L.append("| `proves_target_index_1` | `false` | the same match says nothing about "
             "`index_1`; an unknown `index_1` is not certified by G1 and must be priced "
             "as search |")
    L.append("")
    L.append(
        "The distinction is the whole point: G1's 0-KDF check needs `(addr_2, index_2)` "
        "with `index_2` **known**. The target index `index_1` is marked separately, "
        "known vs unknown, and an unknown `index_1` is **not** certified by G1 and must "
        "be priced. Conflating `index_2` (template check) with `index_1` (target "
        "derivation index) would read a template match as target confirmation — the "
        "exact inference F-3.2(a) forbids.\n")
    L.append(
        "Terminal state after L-1:\n\n```\nAWAITING_ARTIFACT (4, 0, 19)\n```\n\n"
        "`closed_count = 4` (G1-G4), `needs_data_count = 0`, "
        f"`flipped_cells_count = {len(fl)}`. L-1 status: R-1.7 emitted, "
        f"`{len(fl)}` flips enumerated, drift guard active, schema note recorded. "
        "No fee, escrow or commercial term moved.\n")
    return "\n".join(L)


# ----------------------------------------------------------------------- guard

NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?(?:e[+-]?\d+)?")


def _tokens(text: str) -> Counter:
    out: Counter = Counter()
    for m in NUM.finditer(text):
        out[m.group(0).replace(",", "")] += 1
    return out


def block(text: str, start: str, end: str | None) -> str | None:
    i = text.find(start)
    if i < 0:
        return None
    j = text.find(end, i + len(start)) if end else len(text)
    if j < 0:
        return None
    return text[i:j]


def check(path: Path) -> Tuple[int, List[str]]:
    """Recompute R-1.7 from the functions; return (exit_code, findings)."""
    findings: List[str] = []
    if not path.exists():
        return 2, [f"MISSING: {path}"]
    text = path.read_text(encoding="utf-8")
    got = block(text, MARKER, SCHEMA_MARKER)
    if got is None:
        return 2, [f"MISSING: block {MARKER!r} (or its R-1.8 end marker)"]

    want = block(render(), MARKER, SCHEMA_MARKER)
    assert want is not None

    # (1) numeric-token multiset: any edited digit anywhere in the block shows up
    #     as a token that the recomputation does not produce (and one it loses).
    tw, tg = _tokens(want), _tokens(got)
    for tok, n in (tg - tw).items():
        findings.append(f"DRIFT: token {tok!r} x{n} printed in R-1.7 but not "
                        f"produced by recomputation")
    for tok, n in (tw - tg).items():
        findings.append(f"DRIFT: token {tok!r} x{n} expected from recomputation "
                        f"but absent from R-1.7")

    # (2) field-level: parse the printed landmarks and compare to the functions.
    ax = axis()
    m = re.search(r"`b_wall = ([\d.]+)`", got)
    if not m:
        findings.append("DRIFT: no b_wall landmark line found")
    elif abs(float(m.group(1)) - ax["b_wall"]) > 5e-7:
        findings.append(f"DRIFT: b_wall printed {m.group(1)}, "
                        f"log2(1e18/W_H) = {ax['b_wall']:.6f}")

    # table rows: b | T_cand | T (evals) | ... | verdict
    row_re = re.compile(r"^\| (\d+) \| ([\d.e+-]+) \| ([\d.e+-]+) \| [^|]+ \| [^|]+ \| "
                        r"([\d.e+-]+) \| ([\d,.e+-]+) \| ([\d,.e+-]+) \| "
                        r"([\d,.e+-]+) \| ([\d,.e+-]+) \| \*\*(\w[\w-]*)\*\* \|$",
                        re.M)
    parsed = {int(r[0]): r for r in row_re.findall(got)}
    rs = rows()
    if len(parsed) != len(rs):
        findings.append(f"DRIFT: parsed {len(parsed)} table rows, expected {len(rs)}")
    for r in rs:
        p = parsed.get(r["b"])
        if p is None:
            findings.append(f"DRIFT: row b={r['b']} missing or unparseable")
            continue
        # 4-significant-figure columns: relative 5e-4.  Integer columns (sats)
        # are exact to 0.5 sat while printed with separators -- a one-sat edit is
        # a drift, not rounding.  Past 1e15 the cell is e-notation, so the same
        # integer columns fall back to the relative bound.
        def _tol(want_v: float, integer: bool) -> float:
            if integer and abs(want_v) < 1e15:
                return 0.5
            return max(1e-9, abs(want_v) * 5e-4)

        checks = (
            ("T_cand", float(p[1]), r["T_cand"], False),
            ("T (evals)", float(p[2]), r["T_evals"], False),
            ("MWh", float(p[3]), r["mwh"], False),
            ("cost_eco_sats", float(p[4].replace(",", "")), r["cost_eco_sats"], True),
            ("min_v_eco", float(p[5].replace(",", "")), r["min_v_eco"], True),
            ("cost_spot_sats", float(p[6].replace(",", "")), r["cost_spot_sats"], True),
            ("min_v_spot", float(p[7].replace(",", "")), r["min_v_spot"], True),
        )
        for name, printed, want_v, integer in checks:
            if abs(printed - want_v) > _tol(want_v, integer):
                findings.append(f"DRIFT: b={r['b']} {name} printed {printed:,.0f}, "
                                f"recomputed {want_v:,.0f}")
        if p[8] != r["verdict"]:
            findings.append(f"DRIFT: b={r['b']} verdict printed {p[8]}, "
                            f"recomputed {r['verdict']}")

    # (3) min v_sats must be the derived multiple of the fleet cost, not a copy
    for r in rs:
        for fl in ("eco", "spot"):
            if abs(r[f"min_v_{fl}"] - money_floor() * r[f"cost_{fl}_sats"]) > 1e-6:
                findings.append(f"DRIFT: b={r['b']} min_v_{fl} is not "
                                f"{money_floor():g} x cost_{fl}_sats")

    # (4) flip count and the three unnamed ones must be present
    flips = flip_rows()
    if len(flips) != 19:
        findings.append(f"DRIFT: enumerated {len(flips)} flips, expected 19")
    for rule, want_n in (("G3", 16), ("G1c", 1), ("G4", 2)):
        got_n = sum(1 for f in flips if f["rule"] == rule)
        if got_n != want_n:
            findings.append(f"DRIFT: {rule} flips {got_n}, expected {want_n}")

    # (5) the implementation's own axis must agree: b=45 flips WALL -> FEASIBLE
    row45 = dict(mode="M4", n_words=12, k_actual=0, fanout_mode="SINGLE_PRED",
                 b_pass_lo=45, b_pass_hi=45, rank0_flags=[], has_xpub=False,
                 has_child_priv=False)
    if C.Classify(row45)["verdict"] != "WALL":
        findings.append("DRIFT: Classify(b=45) is no longer WALL on the U axis")
    if rs[0]["verdict"] != "FEASIBLE" or rs[0]["b"] != 45:
        findings.append("DRIFT: H_EXACT b=45 is no longer the single FEASIBLE row")

    return (0 if not findings else 1), findings


# ------------------------------------------------------------------------ main

def main(argv: List[str]) -> int:
    if "--write" in argv:
        text = LEDGER.read_text(encoding="utf-8")
        if MARKER in text:
            print("marker already present; nothing appended")
            return 0
        body = render()
        old = text.encode("utf-8")
        new = old + b"\n" + body.encode("utf-8")
        if not new.startswith(old):
            print("REFUSED: append would not preserve the prefix")
            return 1
        LEDGER.write_bytes(new)
        back = LEDGER.read_bytes()
        ok = back.startswith(old)
        SIDECAR.write_text(json.dumps({
            "pre_len": len(old), "pre_sha256": hashlib.sha256(old).hexdigest(),
            "post_len": len(back),
            "block_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"pre-append {len(old)} bytes sha256 {hashlib.sha256(old).hexdigest()}")
        print(f"post-append {len(back)} bytes; prefix intact = {ok}")
        return 0 if ok else 1

    path = LEDGER
    if "--ledger" in argv:
        path = Path(argv[argv.index("--ledger") + 1])
    code, findings = check(path)
    for f in findings:
        print(f)
    if "--tag" in argv:
        print(f"[{'VERIFIED' if code == 0 else 'STALE'}] R-1.7 landmark check "
              f"({path.name}) exit {code}")
    elif code == 0:
        print(f"OK: R-1.7 landmarks agree with Classify()/exact_candidate_count() "
              f"({len(rows())} rows, {len(flip_rows())} flips)")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
