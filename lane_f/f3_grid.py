#!/usr/bin/env python3
"""F-3 grid verification — the implementation side.

This module is the thing being graded.  It may import ``classify`` (it prices
the rows the classifier would quote); ``spec_F3`` may not, and does not.

Contents
--------
G1  ``verify_grid_claim()`` — three layers, in order:
      (a) structural / 0-KDF: BIP39 membership, distinct slots, range, and a
          real secp256k1 BIP32 public derivation of a *second* address.
      (b) sub-grid canary: exhaust a constrained sub-grid (<= 2^20 candidates)
          before quoting; on blank slots, a prefix miss is NOT falsification.
      (c) slot topology: INDEXED / CONTIGUOUS / WINDOW / SCATTERED.
G2  k = 0 orthogonality: ``T_cand == 2**30`` on every axis.
G3  H_EXACT promotion: 4,098 / 4,100 compressions, not 4,096.
G4  scale-free fan-out gate.

Run:  python3 lane_f/f3_grid.py --row G1 [--mutant NAME] --json
"""

from __future__ import annotations

import hashlib
import hmac as _hmac
import json
import math
import sys
from math import comb, log2
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))

import classify as C  # noqa: E402  (the implementation under test)

EVM_BUDGET: float = 1e18
SUBFACTOR_BUDGET: int = 1 << 20
N_ITER: int = 2048

KDF_CALLS = 0          # incremented ONLY by the PBKDF2 used for KATs


# ------------------------------------------------------------------ secp256k1

P = 2 ** 256 - 2 ** 32 - 977
ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
GX = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
GY = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8
G: Tuple[int, int] = (GX, GY)
Point = Optional[Tuple[int, int]]


def _inv(a: int) -> int:
    return pow(a, P - 2, P)


def _padd(p1: Point, p2: Point) -> Point:
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2 and (y1 + y2) % P == 0:
        return None
    if p1 == p2:
        lam = 3 * x1 * x1 % P * _inv(2 * y1) % P
    else:
        lam = (y2 - y1) * _inv(x2 - x1) % P
    x3 = (lam * lam - x1 - x2) % P
    return (x3, (lam * (x1 - x3) - y1) % P)


def _pmul(k: int, pt: Point) -> Point:
    r: Point = None
    while k:
        if k & 1:
            r = _padd(r, pt)
        pt = _padd(pt, pt)
        k >>= 1
    return r


def ser_p(pt: Tuple[int, int]) -> bytes:
    x, y = pt
    return bytes([2 + (y & 1)]) + x.to_bytes(32, "big")


def parse_p(b: bytes) -> Point:
    x = int.from_bytes(b[1:33], "big")
    y2 = (pow(x, 3, P) + 7) % P
    y = pow(y2, (P + 1) // 4, P)
    if (y & 1) != (b[0] & 1):
        y = P - y
    return (x, y)


def ckd_pub(xpub: Tuple[Point, bytes], idx: int) -> Tuple[Point, bytes]:
    """BIP32 CKDpub: I = HMAC-SHA512(c_par, serP(K_par) || ser32(i))."""
    key, chain = xpub
    if key is None:
        raise ValueError("bad xpub")
    i = _hmac.new(chain, ser_p(key) + idx.to_bytes(4, "big"), hashlib.sha512).digest()
    il = int.from_bytes(i[:32], "big")
    if il >= ORDER:
        raise ValueError("invalid child")
    return (_padd(_pmul(il, G), key), i[32:])


def hash160(pt: Tuple[int, int]) -> str:
    h = hashlib.sha256(ser_p(pt)).digest()
    return hashlib.new("ripemd160", h).hexdigest()


# --------------------------------------------------------------- BIP39 model
#
# SURROGATE LEXICON.  The official 2048-word English list is not vendored here
# and is not fetched.  Membership is checked against a surrogate alphabet of the
# SAME cardinality (2^11) and the same 11-bit index semantics; the checksum is
# the real BIP39 checksum over those indices.  What is graded is the structure
# (cardinality, distinctness, range, checksum sieve), not the lexicon.

ALPHABET: Tuple[str, ...] = tuple(f"w{i:04d}" for i in range(2048))
INDEX_OF: Dict[str, int] = {w: i for i, w in enumerate(ALPHABET)}


def bip39_checksum_ok(words: Sequence[str]) -> bool:
    n = len(words)
    cs = 4 if n == 12 else 8
    try:
        idx = [INDEX_OF[w] for w in words]
    except KeyError:
        return False                 # not a word: the grid cannot be valid
    bits = "".join(f"{i:011b}" for i in idx)
    ent_bits = 11 * n - cs
    entropy = int(bits[:ent_bits], 2).to_bytes(ent_bits // 8, "big")
    h = hashlib.sha256(entropy).digest()
    want = bin(h[0])[2:].zfill(8)[:cs]
    return bits[ent_bits:] == want


# ------------------------------------------------------- G1: verify_grid_claim

def _structural(claim: Dict[str, Any]) -> Dict[str, Any]:
    n, k = int(claim["n"]), int(claim["k"])
    known = claim.get("known", [])
    idxs = [int(i) for i, _ in known]
    words = [str(w) for _, w in known]
    return {
        "n": n, "k": k,
        "pairs_checked": len(known),
        "pairs_valid": len(known) == n - k,
        "distinct": len(set(idxs)) == len(idxs),
        "in_range": all(1 <= i <= n for i in idxs),
        "membership": all(w in INDEX_OF for w in words),
        "kdf_calls": 0,
    }


def _second_addr(claim: Dict[str, Any], mutate: Optional[str]) -> Dict[str, Any]:
    """0-KDF second-address check.

    Scope, stated as data and not as prose: a match on ``idx_2`` confirms the
    account/path TEMPLATE (the xpub and the derivation rule), and it says
    nothing whatever about ``idx_1`` when ``idx_1`` is unknown.  There is no
    derivation from an unknown index to a known address; that is the search.
    """
    second = claim.get("second")
    if not second or not claim.get("has_xpub"):
        return {"checked": False, "match": None, "kdf_calls": 0,
                "proves_account_template": False, "proves_target_index_1": False}
    parent = (parse_p(bytes.fromhex(claim["xpub"]["pubkey"])),
              bytes.fromhex(claim["xpub"]["chain_code"]))
    idx = int(second["idx"])
    if mutate == "second_mismatch":
        idx += 1                      # derive the wrong index, then compare
    got = hash160(ckd_pub(parent, idx)[0])
    return {"checked": True, "match": got == second["addr"], "kdf_calls": 0,
            "proves_account_template": got == second["addr"],
            "proves_target_index_1": False}


def _canary(claim: Dict[str, Any], mutate: Optional[str]) -> Dict[str, Any]:
    """Exhaust a constrained sub-grid and prove a seed inside it is found."""
    n = int(claim["n"])
    cs = 4 if n == 12 else 8
    known = {int(i): str(w) for i, w in claim["known"]
             if 1 <= int(i) <= n}
    damaged = claim["damaged"]              # [(slot, [words...]), ...]
    slots = [int(s) for s, _ in damaged]
    sets = [list(ws) for _, ws in damaged]
    prod = 1
    for s in sets:
        prod *= len(s)
    grid = prod // (2 ** cs)

    found: List[Tuple[str, ...]] = []
    if grid <= SUBFACTOR_BUDGET:
        if len(sets) == 4 and len(sets[0]) == 32:
            # 4 x 32 = 1,048,576 raw assignments; a straight product loop.
            for a in sets[0]:
                for b in sets[1]:
                    for c3 in sets[2]:
                        for d in sets[3]:
                            words = [""] * n
                            for i, w in known.items():
                                words[i - 1] = w
                            words[slots[0] - 1] = a
                            words[slots[1] - 1] = b
                            words[slots[2] - 1] = c3
                            words[slots[3] - 1] = d
                            if bip39_checksum_ok(words):
                                found.append(tuple(words))
        else:                                # generic small grid
            def rec(j: int, acc: List[str]) -> None:
                if j == len(sets):
                    words = [""] * n
                    for i, w in known.items():
                        words[i - 1] = w
                    for pos, slot in enumerate(slots):
                        words[slot - 1] = acc[pos]
                    if bip39_checksum_ok(words):
                        found.append(tuple(words))
                    return
                for w in sets[j]:
                    acc.append(w)
                    rec(j + 1, acc)
                    acc.pop()
            rec(0, [])
    exhausted = grid <= SUBFACTOR_BUDGET

    planted = tuple(claim["planted"]) if claim.get("planted") else None
    corrupted = tuple(claim["corrupted"]) if claim.get("corrupted") else None
    planted_found = planted in found if (planted and exhausted) else None
    if mutate == "canary_accept_corrupt":
        planted_found = True                 # claim a hit that was never seen
        corrupted_found = True
    else:
        corrupted_found = (corrupted in found) if (corrupted and exhausted) else None
    planted_valid = (bip39_checksum_ok(list(planted))
                     if planted else None)

    # false negatives: the canary seed is missed, or it is not.  The analytic
    # quota prod/2**CS is reported beside the enumerated count as information;
    # it is not an equality, because the number of checksum-valid assignments
    # fluctuates around the quota (it is a sum of indicators, not a division).
    expected = prod // (2 ** cs)
    return {"grid_size": grid, "exhausted": exhausted,
            "raw_assignments": prod,
            "planted_found": planted_found, "planted_valid": planted_valid,
            "corrupted_found": corrupted_found,
            "false_negatives": (0 if planted_found else 1) if exhausted else None,
            "found_count": len(found), "expected_count": expected}


def _blank(claim: Dict[str, Any], mutate: Optional[str]) -> Dict[str, Any]:
    """Blank slots: the sub-grid cannot be exhausted, so a miss proves nothing."""
    n = int(claim["n"])
    cs = 4 if n == 12 else 8
    k = int(claim["k"])
    topology = str(claim.get("slot_topology", "INDEXED"))
    t = C.exact_candidate_count("M4", n, k, positions_known=(topology == "INDEXED"),
                                m_slots=claim.get("m_slots"),
                                slot_topology=topology)
    grid = (2048 ** k) // (2 ** cs) * (1 if topology == "INDEXED" else comb(n, k))
    p_miss = 1.0 - SUBFACTOR_BUDGET / float(t)
    falsify = bool(grid <= SUBFACTOR_BUDGET)
    if mutate == "blank_falsify":
        falsify = True                       # treat an unexhausted miss as proof
    return {"exhausted": bool(grid <= SUBFACTOR_BUDGET), "grid_size": grid,
            "T_cand": float(t), "p_miss_given_valid": p_miss,
            "miss_is_falsification": falsify}


def _topology(mutate: Optional[str]) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    for n in (12, 24):
        for k in (4, 5):
            for topo in C.SLOT_TOPOLOGIES:
                for pk in (False, True):
                    m = n if topo != "WINDOW" else (21 if n == 24 else 11)
                    if topo == "WINDOW" and m < k:
                        continue
                    pf = C.pos_factor(n, k, positions_known=pk, m_slots=m,
                                      slot_topology=topo)
                    t = C.exact_candidate_count("M4", n, k, positions_known=pk,
                                                m_slots=m, slot_topology=topo)
                    rows.append({"n": n, "k": k, "topology": topo,
                                 "positions_known": pk, "pos_factor": pf,
                                 "T": t, "b_pass": 0, "m_slots": m})
    # the 24w/k=4 CONTIGUOUS cell, exactly as the spec states it
    pf = C.pos_factor(24, 4, slot_topology="CONTIGUOUS")
    t_contig = C.exact_candidate_count("M4", 24, 4, slot_topology="CONTIGUOUS")
    t_scat = C.exact_candidate_count("M4", 24, 4, slot_topology="SCATTERED")
    if mutate == "contig_offbyone":
        pf += 1
        t_contig = pf * (2048 ** 4 // 2 ** 8)
    w = C.dm.w_per_candidate("SINGLE_PRED")

    def cls(t: int) -> str:
        return ("INFEASIBLE" if log2(t) > C.dm.CEIL
                else "WALL" if t * w > EVM_BUDGET else "FEASIBLE")

    return {"rows": rows, "contig_pos_factor": pf, "contig_T": t_contig,
            "contig_identity": (24 - 4 + 1) * 2 ** (11 * 4 - 8),
            "scattered_T": t_scat, "scattered_verdict": cls(t_scat),
            "contig_verdict": cls(t_contig)}


def verify_grid_claim(claim: Dict[str, Any],
                      mutate: Optional[str] = None) -> Dict[str, Any]:
    """Verify a grid claim BEFORE any QUOTE that uses pos_factor < C(n, k).

    Returns machine facts only.  ``quote_gate`` is ALLOW only when every layer
    that can be decided has been decided, and no layer is left ambiguous in the
    direction that would licence a quote.
    """
    global KDF_CALLS
    KDF_CALLS = 0
    out: Dict[str, Any] = {}
    out["structural"] = _structural(claim)
    out["second_addr"] = _second_addr(claim, mutate)
    out["canary"] = _canary(claim, mutate)
    out["blank"] = _blank(claim, mutate)
    out["topology"] = _topology(mutate)
    out["kdf_calls_total"] = KDF_CALLS

    ok = (out["structural"]["pairs_valid"] and out["structural"]["distinct"]
          and out["structural"]["in_range"] and out["structural"]["membership"])
    if out["second_addr"]["checked"]:
        ok = ok and out["second_addr"]["match"] is True
    can, bl = out["canary"], out["blank"]
    if can["exhausted"]:
        ok = ok and can["planted_found"] is True and can["false_negatives"] == 0
    elif not bl["exhausted"]:
        ok = ok and bl["miss_is_falsification"] is False
    out["quote_gate"] = "ALLOW" if ok else "REFUSE"
    return out


def build_claim() -> Dict[str, Any]:
    """A synthetic 12-word grid claim.  No real seed material anywhere."""
    n, k = 12, 4
    damaged_slots = [3, 6, 9, 11]
    sets = [list(ALPHABET[i * 32:(i + 1) * 32]) for i in range(4)]
    known = []
    for i in range(1, n + 1):
        if i not in damaged_slots:
            known.append([i, ALPHABET[100 + i]])

    # plant a valid seed inside the sub-grid
    planted: Optional[Tuple[str, ...]] = None
    corrupted: Optional[Tuple[str, ...]] = None
    for a in sets[0]:
        for b in sets[1]:
            for c3 in sets[2]:
                for d in sets[3]:
                    words = [""] * n
                    for i, w in known:
                        words[i - 1] = w
                    words[2], words[5], words[8], words[10] = a, b, c3, d
                    if bip39_checksum_ok(words):
                        if planted is None:
                            planted = tuple(words)
                        elif corrupted is None and d != planted[10]:
                            bad = list(words)
                            # same slot, same set, checksum broken by construction
                            alt = sets[3][(sets[3].index(d) + 1) % 32]
                            bad[10] = alt
                            if not bip39_checksum_ok(bad):
                                corrupted = tuple(bad)
                    if planted and corrupted:
                        break
                if planted and corrupted:
                    break
            if planted and corrupted:
                break
        if planted and corrupted:
            break

    sk = 0x5EC12E7  # synthetic, fixed
    parent = (_pmul(sk, G), hashlib.sha256(b"f3-synthetic-chain").digest())
    idx2 = 7
    child = ckd_pub(parent, idx2)[0]

    return {"n": n, "k": k, "known": known, "has_xpub": True,
            "xpub": {"pubkey": ser_p(parent[0]).hex(),
                     "chain_code": parent[1].hex()},
            "second": {"idx": idx2, "addr": hash160(child)},
            "damaged": [[s, ws] for s, ws in zip(damaged_slots, sets)],
            "planted": list(planted) if planted else None,
            "corrupted": list(corrupted) if corrupted else None,
            "slot_topology": "INDEXED", "m_slots": n}


def build_blank_claim() -> Dict[str, Any]:
    """12w, k=4, numbered slots, all four damaged slots blank (2048 each)."""
    n, k = 12, 4
    damaged_slots = [3, 6, 9, 11]
    known = [[i, ALPHABET[100 + i]] for i in range(1, n + 1)
             if i not in damaged_slots]
    return {"n": n, "k": k, "known": known, "has_xpub": False,
            "damaged": [[s, list(ALPHABET)] for s in damaged_slots],
            "slot_topology": "INDEXED", "m_slots": n}


def row_g1(mutate: Optional[str] = None) -> Dict[str, Any]:
    raw = verify_grid_claim(build_claim(), mutate)
    raw["blank"] = _blank(build_blank_claim(), mutate)
    return raw


# ---------------------------------------------------------------- G2: k = 0

def row_g2(mutate: Optional[str] = None) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    for topo in C.SLOT_TOPOLOGIES:
        for pk in (True, False):
            m = 21
            pf = C.pos_factor(24, 0, positions_known=pk, m_slots=m,
                              slot_topology=topo)
            base = C.exact_candidate_count("M4", 24, 0, positions_known=pk,
                                           m_slots=m, slot_topology=topo)
            t = base * (2 ** 30)
            if mutate == "k0_div256":
                t //= 256
            if mutate == "k0_contig_25" and topo == "CONTIGUOUS":
                t = (24 - 0 + 1) * (2 ** 30)
                pf = 25
            rows.append({"n": 24, "k": 0, "topology": topo,
                         "positions_known": pk, "pos_factor": pf,
                         "T": t, "type": type(t).__name__, "b_pass": 30,
                         "csum_bits": 0 if 0 else C._csum_bits(24, 0)})
    return {"k0": {"rows": rows, "axes": len(rows)}}


# -------------------------------------------------------------- G3: H_EXACT

def blocks(total_bytes: int) -> int:
    return max(1, -(-(total_bytes + 17) // 128))


class _Counted:
    """SHA-512 whose block count is measured from the bytes actually fed."""

    __slots__ = ("h", "blocks")

    def __init__(self) -> None:
        self.h = hashlib.sha512()
        self.blocks = 0

    def update(self, data: bytes) -> None:
        # chunk blocks, no padding: a 128-byte chunk is exactly one block and
        # must not be charged a second one for padding it does not need.
        self.blocks += max(1, -(-len(data) // 128))
        self.h.update(data)

    def copy(self) -> "_Counted":
        c = _Counted()
        c.h = self.h.copy()
        c.blocks = self.blocks
        return c

    def digest(self) -> bytes:
        return self.h.digest()


def _hmac_hoisted_setup(key: bytes) -> Tuple[_Counted, _Counted]:
    """ipad/opad midstates.  RFC 2104 §2: a key longer than B is hashed first."""
    if len(key) > 128:
        key = hashlib.sha512(key).digest()
    key = key + b"\x00" * (128 - len(key))
    hi, ho = _Counted(), _Counted()
    hi.update(bytes(b ^ 0x36 for b in key))
    ho.update(bytes(b ^ 0x5C for b in key))
    return hi, ho


def setup_blocks(key: bytes) -> int:
    """Compressions paid once per key: 2 midstates, plus the pre-hash if any."""
    return 2 + (blocks(len(key)) if len(key) > 128 else 0)


_BLOCKS = 0


def _hmac_hoisted(inner: _Counted, outer: _Counted, msg: bytes) -> bytes:
    global _BLOCKS
    i = inner.copy()
    i.update(msg)
    d = i.digest()
    o = outer.copy()
    o.update(d)
    _BLOCKS += blocks(len(msg)) + 1     # inner suffix blocks + one outer digest block
    return o.digest()


def pbkdf2_hoisted(password: bytes, salt: bytes, iterations: int,
                   dklen: int = 64) -> Tuple[bytes, int]:
    """PBKDF2-HMAC-SHA512 with hoisted midstates.  Returns (dk, compressions)."""
    global KDF_CALLS
    KDF_CALLS += 1
    inner, outer = _hmac_hoisted_setup(password)
    out = b""
    for i in range(1, -(-dklen // 64) + 1):
        u = _hmac_hoisted(inner, outer, salt + i.to_bytes(4, "big"))
        acc = u
        for _ in range(iterations - 1):
            u = _hmac_hoisted(inner, outer, u)
            acc = bytes(a ^ b for a, b in zip(acc, u))
        out += acc
    return out[:dklen], setup_blocks(password) + 2 * iterations


def pbkdf2_unhoisted(password: bytes, salt: bytes, iterations: int,
                     dklen: int = 64) -> bytes:
    """RFC 2104 with the key re-XORed per call: 4 compressions per iteration."""
    return hashlib.pbkdf2_hmac("sha512", password, salt, iterations, dklen)


def measure_blocks(key: bytes, salt: bytes, iterations: int,
                   dklen: int = 64) -> int:
    """Run the hoisted PBKDF2 and count the blocks actually fed to SHA-512."""
    global _BLOCKS
    pre = blocks(len(key)) if len(key) > 128 else 0
    inner, outer = _hmac_hoisted_setup(key)
    setup = inner.blocks + outer.blocks
    _BLOCKS = 0
    for i in range(1, -(-dklen // 64) + 1):
        u = _hmac_hoisted(inner, outer, salt + i.to_bytes(4, "big"))
        acc = u
        for _ in range(iterations - 1):
            u = _hmac_hoisted(inner, outer, u)
            acc = bytes(a ^ b for a, b in zip(acc, u))
    return pre + setup + _BLOCKS


def row_g3(mutate: Optional[str] = None) -> Dict[str, Any]:
    w_u = C.dm.w_per_candidate("SINGLE_PRED")
    comp_u = 4 * N_ITER
    comp_h = 2 * N_ITER + 2
    comp_h_long = 2 * N_ITER + 4
    if mutate == "comp_4096":
        comp_h, comp_h_long = 4096, 4098

    residue = w_u - 4.5 * comp_u
    w_h = 4.5 * comp_h + residue
    w_h_long = 4.5 * comp_h_long + residue

    mnemonic12 = " ".join(ALPHABET[i] for i in range(12))
    mnemonic24 = " ".join(ALPHABET[i] for i in range(24))
    salt = b"mnemonic" + b"correct horse"
    vectors = [
        ("bip39_12w_le128", mnemonic12.encode(), salt, N_ITER, 64),
        ("bip39_24w_gt128", mnemonic24.encode(), salt, N_ITER, 64),
        ("rfc_c1", b"password", b"salt", 1, 64),
        ("rfc_c2", b"password", b"salt", 2, 64),
        ("rfc_c4096", b"password", b"salt", 4096, 64),
        ("multiblock_l2", b"password", b"salt", 1, 100),
    ]
    kat: List[Dict[str, Any]] = []
    for label, pw, sa, it, dk in vectors:
        digest, _ = pbkdf2_hoisted(pw, sa, it, dk)
        un = pbkdf2_unhoisted(pw, sa, it, dk)
        if mutate == "kat_swap" and label == "bip39_12w_le128":
            digest = bytes(64)
        kat.append({"label": label, "password_hex": pw.hex(), "salt_hex": sa.hex(),
                    "iterations": it, "dklen": dk, "digest": digest.hex(),
                    "hoisted": digest.hex(), "unhoisted": un.hex(),
                    "key_bytes": len(pw)})

    # measured block counts: the bytes actually fed to each hash object
    measured_le = measure_blocks(mnemonic12.encode(), salt, N_ITER)
    measured_gt = measure_blocks(mnemonic24.encode(), salt, N_ITER)

    def cls(t: int, w: float) -> str:
        return ("INFEASIBLE" if log2(t) > C.dm.CEIL
                else "WALL" if t * w > EVM_BUDGET else "FEASIBLE")

    flips = []
    for n in (12, 24):
        for k in range(0, 6):
            for mode, mult in (("SINGLE_PRED", 1), ("FULL_FANOUT", 10)):
                for b in range(0, 61):
                    t = C.exact_candidate_count("M4", n, k, slot_topology="SCATTERED") * 2 ** b
                    cu = cls(t, w_u * mult)
                    ch = cls(t, w_h * mult)
                    if cu != ch:
                        flips.append({"n": n, "k": k, "mode": mode, "b_pass": b,
                                      "U": cu, "H": ch})
    if mutate == "flip_omit":
        flips = [f for f in flips if f["b_pass"] != 45]

    return {"hexact": {
        "compressions_U": comp_u, "W_U": w_u,
        "compressions_le128": comp_h, "W_le128": w_h,
        "compressions_gt128": comp_h_long, "W_gt128": w_h_long,
        "b_wall_u": log2(EVM_BUDGET / w_u),
        "b_wall_h": log2(EVM_BUDGET / w_h),
        "at_45_U": cls(2 ** 45, w_u), "at_45_H": cls(2 ** 45, w_h),
        "flips": flips, "measured_le128": measured_le,
        "measured_gt128": measured_gt},
        "kat": {"role": "output-neutrality-only", "vectors": kat,
                "l_at_64": -(-64 // 64), "l_at_100": -(-100 // 64)}}


# --------------------------------------------------------------- G4: fan-out

def gate_row(n: int, k: int, topology: str, mutate: Optional[str] = None) -> Dict[str, Any]:
    from fanout_gate import fanout_allowed
    t = C.exact_candidate_count("M4", n, k, slot_topology=topology)
    ev = t * C.dm.w_per_candidate("FULL_FANOUT")
    allow, why = fanout_allowed(ev, t)
    if mutate == "blanket_allow":
        allow, why = True, "blanket"
    if mutate == "blanket_deny":
        allow, why = (k < 4), "blanket k>=4"
    return {"n_words": n, "k": k, "topology": topology, "T_raw": t,
            "ev_full": ev, "decision": "ALLOW" if allow else "RAISE",
            "why": why}


def row_g4(mutate: Optional[str] = None) -> Dict[str, Any]:
    rows = [gate_row(12, 4, "INDEXED", mutate),
            gate_row(24, 4, "INDEXED", mutate),
            gate_row(12, 4, "SCATTERED", mutate),
            gate_row(24, 4, "SCATTERED", mutate),
            gate_row(12, 5, "INDEXED", mutate)]
    return {"gate": {"rows": rows, "ev_threshold": EVM_BUDGET,
                     "T_threshold": EVM_BUDGET}}


# ----------------------------------------------------------------------- main

ROWS = {"G1": row_g1, "G2": row_g2, "G3": row_g3, "G4": row_g4}


def main(argv: List[str]) -> int:
    row = "G1"
    mutate = None
    if "--row" in argv:
        row = argv[argv.index("--row") + 1]
    if "--mutant" in argv:
        mutate = argv[argv.index("--mutant") + 1]
    out = ROWS[row](mutate)
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
