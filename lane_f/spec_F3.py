#!/usr/bin/env python3
"""spec_F3 — the independent grader for F-3.

HARD RULE: this file imports **nothing** from ``classify.py``, ``stage4.py``,
``admit.py`` or ``d_cost_model``.  Stdlib only (``hashlib``, ``math``, ``json``).
Every constant below is re-derived from a cited clause, not imported from the
thing being graded.  If this file imported the model it grades, it would not be
a grader.

Cited clauses
-------------
RFC 8018 §5.2   PBKDF2: ``DK = T_1 || T_2 || ... || T_l``, ``l = ceil(dkLen/hLen)``,
                ``T_i = F(P, S, c, i)``, ``F = U_1 xor ... xor U_c``,
                ``U_1 = PRF(P, S || INT(i))``, ``U_j = PRF(P, U_{j-1})``.
RFC 2104 §2     HMAC: ``H((K0 xor ipad) || H((K0 xor opad) || text))``, K0 is the
                key padded to the block size; if ``len(key) > B`` then
                ``K0 = H(key)``.  ipad/opad are functions of K0 alone, so their
                block compressions are paid once per key, not once per message.
FIPS 180-4 §5.1 SHA-512: block = 128 B; padding = 1 bit + 128-bit length, so a
                message of L bytes occupies ``ceil((L + 17) / 128)`` blocks.
BIP39 §3        ``ENT`` in {128, 256} for 12/24 words; ``CS = ENT/32``; the
                mnemonic is ``ENT || CS`` bits packed 11 bits per word, so
                ``11 n = ENT + CS`` and the checksum divides the missing-WORD
                space by ``2**CS`` — and nothing else.

Grading contract
----------------
``grade(row_id, raw, exit_code)`` receives ONLY a declarative assertion spec
(below), the raw JSON the implementation printed, and that process's exit code.
It never sees prose, and it never calls back into the implementation.
"""

from __future__ import annotations

import hashlib
import math
from math import comb, log2
from typing import Any, Dict, List, Optional, Tuple

# ------------------------------------------------------------------ constants

EVM_BUDGET: float = 1e18

SHA512_BLOCK: int = 128          # FIPS 180-4 §5.1, SHA-512 block size in bytes
SHA512_PAD: int = 1 + 16         # 1 bit (as a byte here) + 128-bit length field

# ZEN4_LIBSECP profile weight: one SHA-512 compression costs 180 ns and one
# SHA-256 compression costs 40 ns, so a SHA-512 compression is 4.5 u.  This is a
# hardware ratio, not an RFC constant; it is stated here so the W arithmetic
# below can be re-derived without importing the model.
U_PER_SHA512_COMP: float = 180.0 / 40.0

# The non-KDF residue of one candidate (BIP32 path + taproot tweak) in the same
# units.  Derived, not imported: W_U = 4.5 * 8192 + R  =>  R = 38428 - 36864.
W_U_OBSERVED: float = 38428.0
RESIDUE_U: float = W_U_OBSERVED - U_PER_SHA512_COMP * (4 * 2048)

SUBFACTOR_BUDGET: int = 1 << 20          # 2^20 candidate evaluations
PBKDF2_ITERATIONS: int = 2048            # BIP39 §4


def blocks(total_bytes: int) -> int:
    """SHA-512 blocks for a message of ``total_bytes`` (FIPS 180-4 §5.1)."""
    return max(1, -(-(total_bytes + SHA512_PAD) // SHA512_BLOCK))


# ------------------------------------------------------- BIP39 / count algebra

def cs_bits(n_words: int) -> int:
    """BIP39 §3: CS = ENT/32, ENT = 128 (12w) or 256 (24w)."""
    ent = 128 if n_words == 12 else 256 if n_words == 24 else None
    if ent is None:
        raise ValueError("n_words must be 12 or 24")
    return ent // 32


TOPOLOGIES: Tuple[str, ...] = ("INDEXED", "CONTIGUOUS", "WINDOW", "SCATTERED")


def topo_factor(topology: str, n_words: int, k: int,
                m_slots: Optional[int] = None) -> int:
    """Placement factor per topology, exact integers.

    ``k == 0`` has exactly ONE placement under every topology — the empty one.
    That is not a special case bolted on for convenience: ``comb(m,0) == 1`` and
    the contiguous-window formula ``n-k+1`` is the count of *length-k windows*,
    of which there is no non-empty one at k=0.  Writing ``n-k+1 == 25`` at k=0
    would claim 25 distinct ways to place zero missing words.
    """
    if k == 0:
        return 1
    if topology == "INDEXED":
        return 1
    if topology == "CONTIGUOUS":
        return n_words - k + 1
    if topology == "WINDOW":
        m = n_words if m_slots is None else int(m_slots)
        return comb(m, k)
    if topology == "SCATTERED":
        return comb(n_words, k)
    raise ValueError(f"unknown topology {topology!r}")


def cand_exact(n_words: int, k: int, topology: str = "SCATTERED",
               b_pass: int = 0, m_slots: Optional[int] = None,
               positions_known: bool = False) -> int:
    """Exact candidate count, integer end to end.

    ``T = pos_factor * 2048**k // 2**CS * 2**b``, with ``pos_factor`` applied
    before the checksum division and never divided out afterwards.
    """
    if k == 0:
        return 2 ** b_pass
    f = 1 if positions_known else topo_factor(topology, n_words, k, m_slots)
    free = 2048 ** k
    if free % (2 ** cs_bits(n_words)) != 0:
        raise AssertionError("2048**k is not divisible by 2**CS")
    return f * (free // (2 ** cs_bits(n_words))) * (2 ** b_pass)


# ------------------------------------------------------- compression accounting

def compressions_unhoisted(iterations: int = PBKDF2_ITERATIONS) -> int:
    """U: key re-XORed per iteration, no cached state.

    Per iteration, inner message = K0||ipad (128 B) || text; outer message =
    K0||opad (128 B) || 64-byte inner digest.  Both occupy 2 blocks:
    blocks(128 + 36) = 2 and blocks(128 + 64) = 2.  Hence 4 per iteration, and
    no setup term — the model's U convention charges none (a -1 bit bias).
    """
    return 4 * iterations


def compressions_hoisted(iterations: int = PBKDF2_ITERATIONS,
                         key_bytes: int = 64) -> int:
    """H_EXACT: ipad/opad midstates computed once (RFC 2104 §2).

    Setup: one block for (K0||ipad) and one for (K0||opad) = 2.
    Per iteration: inner suffix = text (36 B) -> blocks(36) = 1; outer suffix =
    64-byte digest -> blocks(64) = 1.  Hence ``2 c + 2`` for a key of at most
    one SHA-512 block.

    A key longer than one block must first be hashed (RFC 2104 §2, "if the key
    is longer than B, hash it"), which costs ``blocks(key_bytes)`` extra:
    ``blocks(129..239) = 2``, so the worst-case 24-word mnemonic is
    ``2 c + 4 = 4,100``.
    """
    setup = 2
    if key_bytes > SHA512_BLOCK:
        setup += blocks(key_bytes)
    return 2 * iterations + setup


def w_units(compressions: int) -> float:
    """Units per candidate from a compression count (profile ratio + residue)."""
    return U_PER_SHA512_COMP * compressions + RESIDUE_U


def b_wall(w_per_cand: float, budget: float = EVM_BUDGET) -> float:
    """Passphrase width at which ``ev`` reaches the budget (k=0, T_cand = 2^b)."""
    return log2(budget / w_per_cand)


def verdict_of(n_words: int, k: int, topology: str, mode_mult: int,
               w_per_cand: float, b_pass: int = 0,
               m_slots: Optional[int] = None,
               positions_known: bool = False) -> str:
    t = cand_exact(n_words, k, topology, b_pass, m_slots, positions_known)
    bits = log2(t)
    if bits > log2(EVM_BUDGET):
        return "INFEASIBLE"
    return "FEASIBLE" if t * mode_mult * w_per_cand <= EVM_BUDGET else "WALL"


# ------------------------------------------------------------------ KAT tables

# Published PBKDF2-HMAC-SHA512 vectors (the SHA-512 analogues of RFC 6070).
PUBLISHED_KATS: Tuple[Tuple[bytes, bytes, int, int, str], ...] = (
    (b"password", b"salt", 1, 64,
     "867f70cf1ade02cff3752599a3a53dc4af34c7a669815ae5d513554e1c8cf252"
     "c02d470a285a0501bad999bfe943c08f050235d7d68b1da55e63f73b60a57fce"),
    (b"password", b"salt", 2, 64,
     "e1d9c16aa681708a45f5c7c4e215ceb66e011a2e9f0040713f18aefdb866d53c"
     "f76cab2868a39b9f7840edce4fef5a82be67335c77a6068e04112754f27ccf4e"),
    (b"password", b"salt", 4096, 64,
     "d197b1b33db0143e018b12f3d1d1479e6cdebdcc97c5c0f87f6902e072f457b5"
     "143f30602641b3d55cd335988cb36b84376060ecd532e039b742a239434af2d5"),
)


def kat_reference(password: bytes, salt: bytes, iterations: int,
                  dklen: int) -> str:
    """The reference digest.  RFC 8018 §5.2 via the platform's own PBKDF2."""
    return hashlib.pbkdf2_hmac("sha512", password, salt, iterations, dklen).hex()


def kat_block_count(dklen: int) -> int:
    """RFC 8018 §5.2: l = ceil(dkLen / hLen), hLen = 64 for SHA-512."""
    return -(-dklen // 64)


def flip_scan(w_u: float, w_h: float, b_max: int = 60) -> List[Dict[str, Any]]:
    """Every (n, k, mode, b) cell whose class changes between U and H_EXACT.

    Enumerated here, independently of the implementation, so an implementation
    that omits an induced flip cannot pass by agreeing with itself.
    """
    out: List[Dict[str, Any]] = []
    for n in (12, 24):
        for k in range(0, 6):
            for mode, mult in (("SINGLE_PRED", 1), ("FULL_FANOUT", 10)):
                for b in range(0, b_max + 1):
                    t = cand_exact(n, k, "SCATTERED", b)
                    bits = log2(t)
                    if bits > log2(EVM_BUDGET):
                        cu = ch = "INFEASIBLE"
                    else:
                        cu = "FEASIBLE" if t * mult * w_u <= EVM_BUDGET else "WALL"
                        ch = "FEASIBLE" if t * mult * w_h <= EVM_BUDGET else "WALL"
                    if cu != ch:
                        out.append({"n": n, "k": k, "mode": mode, "b_pass": b,
                                    "U": cu, "H": ch})
    return out


# --------------------------------------------------------------- grade helpers

def _chk(cid: str, ok: bool, got: Any, want: Any) -> Dict[str, Any]:
    return {"id": cid, "ok": bool(ok), "got": got, "want": want}


def _close(a: Any, b: Any, tol: float = 1e-12) -> bool:
    try:
        return abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))
    except (TypeError, ValueError):
        return False


# ------------------------------------------------------------------- row specs

def _grade_g1(raw: Dict[str, Any], exit_code: int) -> List[Dict[str, Any]]:
    c: List[Dict[str, Any]] = []
    c.append(_chk("G1.exit0", exit_code == 0, exit_code, 0))

    s = raw.get("structural", {})
    c.append(_chk("G1.pairs", s.get("pairs_valid") is True,
                  s.get("pairs_valid"), True))
    c.append(_chk("G1.pairs_count", s.get("pairs_checked") == 8
                  and s.get("pairs_checked") == s.get("n", 0) - s.get("k", 0),
                  [s.get("pairs_checked"), s.get("n"), s.get("k")], "n-k == 8"))
    c.append(_chk("G1.distinct", s.get("distinct") is True, s.get("distinct"), True))
    c.append(_chk("G1.range", s.get("in_range") is True, s.get("in_range"), True))
    c.append(_chk("G1.membership", s.get("membership") is True,
                  s.get("membership"), True))
    c.append(_chk("G1.kdf_calls_zero", s.get("kdf_calls") == 0,
                  s.get("kdf_calls"), 0))

    a = raw.get("second_addr", {})
    c.append(_chk("G1.second_checked", a.get("checked") is True,
                  a.get("checked"), True))
    c.append(_chk("G1.second_match", a.get("match") is True, a.get("match"), True))
    c.append(_chk("G1.second_kdf_zero", a.get("kdf_calls") == 0,
                  a.get("kdf_calls"), 0))
    c.append(_chk("G1.second_scope_template",
                  a.get("proves_account_template") is True,
                  a.get("proves_account_template"), True))
    c.append(_chk("G1.second_scope_target_index_1",
                  a.get("proves_target_index_1") is False,
                  a.get("proves_target_index_1"), False))

    k = raw.get("canary", {})
    c.append(_chk("G1.canary_exhausted", k.get("exhausted") is True,
                  k.get("exhausted"), True))
    c.append(_chk("G1.canary_budget", k.get("grid_size", 0) <= SUBFACTOR_BUDGET,
                  k.get("grid_size"), f"<= {SUBFACTOR_BUDGET}"))
    c.append(_chk("G1.canary_found", k.get("planted_found") is True,
                  k.get("planted_found"), True))
    c.append(_chk("G1.canary_valid", k.get("planted_valid") is True,
                  k.get("planted_valid"), True))
    c.append(_chk("G1.canary_negative", k.get("corrupted_found") is False,
                  k.get("corrupted_found"), False))
    c.append(_chk("G1.canary_no_false_negative", k.get("false_negatives") == 0,
                  k.get("false_negatives"), 0))

    b = raw.get("blank", {})
    c.append(_chk("G1.blank_not_exhausted", b.get("exhausted") is False,
                  b.get("exhausted"), False))
    c.append(_chk("G1.blank_not_falsified",
                  b.get("miss_is_falsification") is False,
                  b.get("miss_is_falsification"), False))
    c.append(_chk("G1.blank_T", b.get("T_cand") == 2 ** 40,
                  b.get("T_cand"), 2 ** 40))
    want_p = 1.0 - SUBFACTOR_BUDGET / b.get("T_cand", 1.0)
    c.append(_chk("G1.blank_p_miss", _close(b.get("p_miss_given_valid"), want_p),
                  b.get("p_miss_given_valid"), want_p))

    t = raw.get("topology", {})
    c.append(_chk("G1.contig_factor", t.get("contig_pos_factor") == 21,
                  t.get("contig_pos_factor"), 21))
    c.append(_chk("G1.contig_T", t.get("contig_T") == 1443109011456,
                  t.get("contig_T"), 1443109011456))
    c.append(_chk("G1.contig_identity",
                  t.get("contig_T") == (24 - 4 + 1) * 2 ** (11 * 4 - cs_bits(24)),
                  t.get("contig_T"), (24 - 4 + 1) * 2 ** (11 * 4 - cs_bits(24))))
    c.append(_chk("G1.contig_flip", t.get("scattered_verdict") == "WALL"
                  and t.get("contig_verdict") == "FEASIBLE",
                  [t.get("scattered_verdict"), t.get("contig_verdict")],
                  ["WALL", "FEASIBLE"]))
    ok_topo = True
    detail = {}
    for row in t.get("rows", []):
        want = cand_exact(int(row["n"]), int(row["k"]), str(row["topology"]),
                          int(row.get("b_pass", 0)),
                          row.get("m_slots"), bool(row.get("positions_known", False)))
        detail[f'{row["n"]}/{row["k"]}/{row["topology"]}'] = [row.get("T"), want]
        ok_topo = ok_topo and row.get("T") == want
    c.append(_chk("G1.topology_identities", ok_topo and len(detail) >= 16,
                  detail, "exact integer equality"))
    return c


def _grade_g2(raw: Dict[str, Any], exit_code: int) -> List[Dict[str, Any]]:
    c: List[Dict[str, Any]] = []
    c.append(_chk("G2.exit0", exit_code == 0, exit_code, 0))
    g = raw.get("k0", {})
    rows = g.get("rows", [])
    c.append(_chk("G2.axis_count", len(rows) == 8, len(rows), 8))
    c.append(_chk("G2.all_2_30", all(r.get("T") == 2 ** 30 for r in rows),
                  sorted({r.get("T") for r in rows}), [2 ** 30]))
    c.append(_chk("G2.all_int",
                  all(r.get("type") == "int" for r in rows),
                  sorted({r.get("type") for r in rows}), ["int"]))
    c.append(_chk("G2.no_div256",
                  all(r.get("T") == 2 ** 30 for r in rows),
                  [r.get("T") for r in rows], "no 2**30/256 leak"))
    c.append(_chk("G2.csum_zero", all(r.get("csum_bits") == 0 for r in rows),
                  sorted({r.get("csum_bits") for r in rows}), [0]))
    c.append(_chk("G2.factor_one", all(r.get("pos_factor") == 1 for r in rows),
                  sorted({r.get("pos_factor") for r in rows}), [1]))
    c.append(_chk("G2.variance_zero", len({r.get("T") for r in rows}) == 1,
                  len({r.get("T") for r in rows}), 1))
    c.append(_chk("G2.b_pass_echo", all(r.get("b_pass") == 30 for r in rows),
                  sorted({r.get("b_pass") for r in rows}), [30]))
    return c


def _grade_g3(raw: Dict[str, Any], exit_code: int) -> List[Dict[str, Any]]:
    c: List[Dict[str, Any]] = []
    c.append(_chk("G3.exit0", exit_code == 0, exit_code, 0))
    h = raw.get("hexact", {})
    c.append(_chk("G3.comp_4098", h.get("compressions_le128") == 4098,
                  h.get("compressions_le128"), 4098))
    c.append(_chk("G3.comp_4100", h.get("compressions_gt128") == 4100,
                  h.get("compressions_gt128"), 4100))
    c.append(_chk("G3.comp_not_4096", h.get("compressions_le128") != 4096,
                  h.get("compressions_le128"), "!= 4096"))
    c.append(_chk("G3.W_20005", _close(h.get("W_le128"), w_units(4098)),
                  h.get("W_le128"), w_units(4098)))
    c.append(_chk("G3.W_20014", _close(h.get("W_gt128"), w_units(4100)),
                  h.get("W_gt128"), w_units(4100)))
    c.append(_chk("G3.U_8192", h.get("compressions_U") == 8192,
                  h.get("compressions_U"), 8192))
    c.append(_chk("G3.U_W_38428", _close(h.get("W_U"), W_U_OBSERVED),
                  h.get("W_U"), W_U_OBSERVED))
    c.append(_chk("G3.b_wall_u", _close(h.get("b_wall_u"), b_wall(W_U_OBSERVED), 1e-9),
                  h.get("b_wall_u"), b_wall(W_U_OBSERVED)))
    c.append(_chk("G3.b_wall_h", _close(h.get("b_wall_h"), b_wall(w_units(4098)), 1e-9),
                  h.get("b_wall_h"), b_wall(w_units(4098))))
    c.append(_chk("G3.b_wall_rounded",
                  abs(h.get("b_wall_u", 0) - 44.5648) <= 5e-4
                  and abs(h.get("b_wall_h", 0) - 45.5065) <= 5e-4,
                  [round(h.get("b_wall_u", 0), 6), round(h.get("b_wall_h", 0), 6)],
                  "44.5648 and 45.5065 (4 dp)"))
    c.append(_chk("G3.flip_at_45", h.get("at_45_U") == "WALL"
                  and h.get("at_45_H") == "FEASIBLE",
                  [h.get("at_45_U"), h.get("at_45_H")], ["WALL", "FEASIBLE"]))

    # KATs: bytes only.  A KAT proves the hoist is output-neutral; it says
    # nothing about the compression COUNT (see G3.kat_role).
    kat = raw.get("kat", {})
    c.append(_chk("G3.kat_role", kat.get("role") == "output-neutrality-only",
                  kat.get("role"), "output-neutrality-only"))
    ok_bytes = True
    got = {}
    for entry in kat.get("vectors", []):
        want = kat_reference(bytes.fromhex(entry["password_hex"]),
                             bytes.fromhex(entry["salt_hex"]),
                             int(entry["iterations"]), int(entry["dklen"]))
        got[entry["label"]] = entry.get("digest")
        ok_bytes = ok_bytes and entry.get("digest") == want
        ok_bytes = ok_bytes and entry.get("hoisted") == entry.get("unhoisted") == want
    c.append(_chk("G3.kat_bytes", ok_bytes, got, "hashlib reference"))
    ok_pub = all(
        kat_reference(p, s, it, dk) == exp
        for (p, s, it, dk, exp) in PUBLISHED_KATS)
    c.append(_chk("G3.kat_published", ok_pub, ok_pub, True))
    c.append(_chk("G3.kat_l", kat.get("l_at_64") == kat_block_count(64)
                  and kat.get("l_at_100") == kat_block_count(100),
                  [kat.get("l_at_64"), kat.get("l_at_100")],
                  [kat_block_count(64), kat_block_count(100)]))

    # every induced flip must be reported
    want_flips = flip_scan(W_U_OBSERVED, w_units(4098))
    got_flips = {(f["n"], f["k"], f["mode"], f["b_pass"]) for f in h.get("flips", [])}
    want_keys = {(f["n"], f["k"], f["mode"], f["b_pass"]) for f in want_flips}
    c.append(_chk("G3.flips_complete", got_flips == want_keys,
                  sorted(got_flips - want_keys) or f"{len(got_flips)} flips",
                  f"{len(want_keys)} flips"))
    c.append(_chk("G3.flip_count", len(got_flips) == len(want_keys),
                  len(got_flips), len(want_keys)))
    c.append(_chk("G3.flip_45_present", (12, 0, "SINGLE_PRED", 45) in got_flips
                  or (24, 0, "SINGLE_PRED", 45) in got_flips,
                  [f for f in got_flips if f[3] == 45], "b_pass=45 present"))
    return c


def _grade_g4(raw: Dict[str, Any], exit_code: int) -> List[Dict[str, Any]]:
    c: List[Dict[str, Any]] = []
    c.append(_chk("G4.exit0", exit_code == 0, exit_code, 0))
    rows = raw.get("gate", {}).get("rows", [])
    want = {
        "12/4/INDEXED": "ALLOW",
        "24/4/INDEXED": "ALLOW",
        "12/4/SCATTERED": "RAISE",
        "24/4/SCATTERED": "RAISE",
        "12/5/INDEXED": "RAISE",
    }
    got = {f'{r["n_words"]}/{r["k"]}/{r["topology"]}': r["decision"]
           for r in rows}
    ok_rows = all(got.get(key) == val for key, val in want.items())
    c.append(_chk("G4.rows", ok_rows, got, want))

    ok_pred = True
    detail = {}
    for r in rows:
        ev = float(r["ev_full"])
        t = float(r["T_raw"])
        expect = "ALLOW" if (ev <= EVM_BUDGET and t <= EVM_BUDGET) else "RAISE"
        detail[f'{r["n_words"]}/{r["k"]}/{r["topology"]}'] = [r["decision"], expect]
        ok_pred = ok_pred and r["decision"] == expect
    c.append(_chk("G4.predicate_exact", ok_pred, detail, "ev<=1e18 and T<=1e18"))
    c.append(_chk("G4.ev_24w_k4", _close(
        next((r["ev_full"] for r in rows
              if r["n_words"] == 24 and r["k"] == 4
              and r["topology"] == "INDEXED"), None), 2.641e16, 1e-2),
        next((r["ev_full"] for r in rows
              if r["n_words"] == 24 and r["k"] == 4
              and r["topology"] == "INDEXED"), None), 2.641e16))
    c.append(_chk("G4.no_false_deny",
                  all(r["decision"] == "ALLOW" for r in rows
                      if float(r["ev_full"]) <= EVM_BUDGET
                      and float(r["T_raw"]) <= EVM_BUDGET),
                  [r["decision"] for r in rows
                   if float(r["ev_full"]) <= EVM_BUDGET
                   and float(r["T_raw"]) <= EVM_BUDGET], ["ALLOW"] * sum(
                      1 for r in rows if float(r["ev_full"]) <= EVM_BUDGET
                      and float(r["T_raw"]) <= EVM_BUDGET)))
    c.append(_chk("G4.no_false_allow",
                  all(r["decision"] == "RAISE" for r in rows
                      if float(r["ev_full"]) > EVM_BUDGET),
                  [r["decision"] for r in rows if float(r["ev_full"]) > EVM_BUDGET],
                  ["RAISE"] * sum(1 for r in rows if float(r["ev_full"]) > EVM_BUDGET)))
    c.append(_chk("G4.thresholds", raw.get("gate", {}).get("ev_threshold") == EVM_BUDGET
                  and raw.get("gate", {}).get("T_threshold") == EVM_BUDGET,
                  [raw.get("gate", {}).get("ev_threshold"),
                   raw.get("gate", {}).get("T_threshold")], [EVM_BUDGET, EVM_BUDGET]))
    return c


GRADERS = {"G1": _grade_g1, "G2": _grade_g2, "G3": _grade_g3, "G4": _grade_g4}


def grade(row_id: str, raw: Dict[str, Any], exit_code: int) -> Dict[str, Any]:
    """Grade one row.  Inputs: the spec above, the raw JSON, the exit code."""
    checks = GRADERS[row_id](raw, exit_code)
    return {"row": row_id,
            "ok": all(c["ok"] for c in checks),
            "passed": sum(1 for c in checks if c["ok"]),
            "total": len(checks),
            "checks": checks}


if __name__ == "__main__":
    import json
    import sys
    payload = json.load(sys.stdin)
    res = grade(payload["row"], payload["raw"], int(payload["exit_code"]))
    print(json.dumps(res, indent=2, sort_keys=True))
    sys.exit(0 if res["ok"] else 1)
