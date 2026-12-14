"""R-1 measurements for A1 (HMAC midstate) and A2 (boundary word / positions).

Rule 3: every invariant here is derived from an EXTERNAL spec, not from
classify.py:
  * FIPS 180-4  -- SHA-512 block boundaries: blocks = ceil((L+1+16)/128).
  * RFC 2104    -- HMAC = H((K0^opad) || H((K0^ipad) || msg)); the ipad/opad
                   blocks depend on the key only, hence are constant for a
                   fixed key across every call.
  * RFC 8018    -- PBKDF2: U_1 = PRF(P, S||INT(1)), U_i = PRF(P, U_{i-1}),
                   T_1 = U_1 ^ ... ^ U_c.
  * BIP39       -- bit string = ENT || CS, CS = first ENT/32 bits of
                   SHA256(entropy), packed in 11-bit groups; the last group is
                   (11-CS) entropy bits || CS checksum bits.
"""
from __future__ import annotations

import hashlib
import json
from typing import Dict, List, Tuple

BLOCK = 128          # SHA-512 block, bytes
LENFIELD = 16        # SHA-512 length field, bytes


def blocks(nbytes: int) -> int:
    """Exact compression count for one SHA-512 call, from the padding rule."""
    return (nbytes + 1 + LENFIELD + BLOCK - 1) // BLOCK


K512 = [
    0x428a2f98d728ae22, 0x7137449123ef65cd, 0xb5c0fbcfec4d3b2f, 0xe9b5dba58189dbbc,
    0x3956c25bf348b538, 0x59f111f1b605d019, 0x923f82a4af194f9b, 0xab1c5ed5da6d8118,
    0xd807aa98a3030242, 0x12835b0145706fbe, 0x243185be4ee4b28c, 0x550c7dc3d5ffb4e2,
    0x72be5d74f27b896f, 0x80deb1fe3b1696b1, 0x9bdc06a725c71235, 0xc19bf174cf692694,
    0xe49b69c19ef14ad2, 0xefbe4786384f25e3, 0x0fc19dc68b8cd5b5, 0x240ca1cc77ac9c65,
    0x2de92c6f592b0275, 0x4a7484aa6ea6e483, 0x5cb0a9dcbd41fbd4, 0x76f988da831153b5,
    0x983e5152ee66dfab, 0xa831c66d2db43210, 0xb00327c898fb213f, 0xbf597fc7beef0ee4,
    0xc6e00bf33da88fc2, 0xd5a79147930aa725, 0x06ca6351e003826f, 0x142929670a0e6e70,
    0x27b70a8546d22ffc, 0x2e1b21385c26c926, 0x4d2c6dfc5ac42aed, 0x53380d139d95b3df,
    0x650a73548baf63de, 0x766a0abb3c77b2a8, 0x81c2c92e47edaee6, 0x92722c851482353b,
    0xa2bfe8a14cf10364, 0xa81a664bbc423001, 0xc24b8b70d0f89791, 0xc76c51a30654be30,
    0xd192e819d6ef5218, 0xd69906245565a910, 0xf40e35855771202a, 0x106aa07032bbd1b8,
    0x19a4c116b8d2d0c8, 0x1e376c085141ab53, 0x2748774cdf8eeb99, 0x34b0bcb5e19b48a8,
    0x391c0cb3c5c95a63, 0x4ed8aa4ae3418acb, 0x5b9cca4f7763e373, 0x682e6ff3d6b2b8a3,
    0x748f82ee5defb2fc, 0x78a5636f43172f60, 0x84c87814a1f0ab72, 0x8cc702081a6439ec,
    0x90befffa23631e28, 0xa4506cebde82bde9, 0xbef9a3f7b2c67915, 0xc67178f2e372532b,
    0xca273eceea26619c, 0xd186b8c721c0c207, 0xeada7dd6cde0eb1e, 0xf57d4f7fee6ed178,
    0x06f067aa72176fba, 0x0a637dc5a2c898a6, 0x113f9804bef90dae, 0x1b710b35131c471b,
    0x28db77f523047d84, 0x32caab7b40c72493, 0x3c9ebe0a15c9bebc, 0x431d67c49c100d4c,
    0x4cc5d4becb3e42b6, 0x597f299cfc657e2a, 0x5fcb6fab3ad6faec, 0x6c44198c4a475817,
]
M64 = (1 << 64) - 1


def _rotr(x: int, n: int) -> int:
    return ((x >> n) | (x << (64 - n))) & M64


class Counter:
    """SHA-512 that counts compressions.  Validated against hashlib."""

    def __init__(self) -> None:
        self.comps = 0

    def __call__(self, msg: bytes) -> bytes:
        h = [0x6a09e667f3bcc908, 0xbb67ae8584caa73b, 0x3c6ef372fe94f82b,
             0xa54ff53a5f1d36f1, 0x510e527fade682d1, 0x9b05688c2b3e6c1f,
             0x1f83d9abfb41bd6b, 0x5be0cd19137e2179]
        ml = len(msg)
        pad = b"\x80" + b"\x00" * ((BLOCK - (ml + 1 + LENFIELD) % BLOCK) % BLOCK)
        # FIPS 180-4: the length field holds the message length in BITS.
        data = msg + pad + (ml * 8).to_bytes(LENFIELD, "big")
        assert len(data) % BLOCK == 0
        for off in range(0, len(data), BLOCK):
            self.comps += 1
            w = [int.from_bytes(data[off + 8 * i: off + 8 * i + 8], "big")
                 for i in range(16)]
            for i in range(16, 80):
                s0 = _rotr(w[i - 15], 1) ^ _rotr(w[i - 15], 8) ^ (w[i - 15] >> 7)
                s1 = _rotr(w[i - 2], 19) ^ _rotr(w[i - 2], 61) ^ (w[i - 2] >> 6)
                w.append((w[i - 16] + s0 + w[i - 7] + s1) & M64)
            a, b, c, d, e, f, g, hh = h
            for i in range(80):
                S1 = _rotr(e, 14) ^ _rotr(e, 18) ^ _rotr(e, 41)
                ch = (e & f) ^ (~e & g)
                t1 = (hh + S1 + ch + K512[i] + w[i]) & M64
                S0 = _rotr(a, 28) ^ _rotr(a, 34) ^ _rotr(a, 39)
                maj = (a & b) ^ (a & c) ^ (b & c)
                t2 = (S0 + maj) & M64
                hh, g, f, e, d, c, b, a = g, f, e, (d + t1) & M64, c, b, a, (t1 + t2) & M64
            h = [(x + y) & M64 for x, y in zip(h, [a, b, c, d, e, f, g, hh])]
        return b"".join(x.to_bytes(8, "big") for x in h)


def _validate_counter() -> bool:
    ok = True
    for n in (0, 1, 111, 112, 128, 200, 300):
        m = (bytes(range(256)) * 2)[:n]
        c = Counter()
        got = c(m)
        ok &= (got == hashlib.sha512(m).digest() and c.comps == blocks(n))
    return ok


def pbkdf2_comps(key: bytes, salt_len: int, c_iters: int, hoisted: bool) -> int:
    """RFC 8018 §5.2, one output block, exact SHA-512 compression count.

    unhoisted: every HMAC call re-processes the 128-byte ipad and opad blocks.
    hoisted:   the two key-only blocks are compressed once for the whole chain;
               each iteration then pays only the message block and the digest
               block.  Valid because the key is constant across the chain
               (RFC 2104 ipad/opad depend on K0 only).
    """
    pre = 0 if len(key) <= BLOCK else blocks(len(key))   # K' = SHA512(key)
    if not hoisted:
        per = blocks(BLOCK + salt_len) + blocks(BLOCK + 64)
        return pre + c_iters * per
    total = pre + 2                                      # ipad + opad midstates
    for i in range(c_iters):
        mlen = salt_len if i == 0 else 64
        total += blocks(mlen) + blocks(64)
    return total


def a1_table() -> Dict[str, object]:
    out: Dict[str, object] = {}
    out["boundary_table_len_to_blocks"] = [(n, blocks(n)) for n in
                                          (0, 111, 112, 128, 239, 240)]
    out["counter_validates_vs_hashlib"] = _validate_counter()
    key12 = (b"abandon " * 10) + b"about"
    key24 = (b"abandon " * 23) + b"art"
    out["key12_len"], out["key24_len"] = len(key12), len(key24)
    for tag, key in (("12w", key12), ("24w", key24)):
        out[f"{tag}_prehash"] = 0 if len(key) <= BLOCK else blocks(len(key))
        out[f"{tag}_U"] = pbkdf2_comps(key, 24, 2048, hoisted=False)
        out[f"{tag}_hoisted"] = pbkdf2_comps(key, 24, 2048, hoisted=True)
    return out


# ------------------------------------------------------------------- BIP39
def _csum(entropy: bytes, cs_bits: int) -> int:
    return int.from_bytes(hashlib.sha256(entropy).digest(), "big") >> (256 - cs_bits)


def _words_of(entropy: bytes, cs_bits: int) -> List[int]:
    n = len(entropy) * 8
    b = format((int.from_bytes(entropy, "big") << cs_bits) | _csum(entropy, cs_bits),
               f"0{n + cs_bits}b")
    return [int(b[i:i + 11], 2) for i in range(0, len(b), 11)]


def _checksum_ok(ws: List[int], cs_bits: int) -> bool:
    b = "".join(format(w, "011b") for w in ws)
    e_bits, cs = b[:len(b) - cs_bits], int(b[len(b) - cs_bits:], 2)
    ent = int(e_bits, 2).to_bytes(len(e_bits) // 8, "big")
    return _csum(ent, cs_bits) == cs


def a2_counts(n_words: int, k: int) -> Dict[str, object]:
    cs = (128 if n_words == 12 else 256) // 32
    base = bytes(range(n_words * 32 // 8))[: 16 if n_words == 12 else 32]
    known = _words_of(base, cs)
    out: Dict[str, object] = {"n": n_words, "k": k, "cs": cs,
                              "base_words": known,
                              "formula_2_11k_minus_cs": 2048.0 ** k / 2.0 ** cs}

    cnt = 0
    for w in range(2048):
        if _checksum_ok(known[:n_words - 1] + [w], cs):
            cnt += 1
    out["last_unknown"] = cnt

    cnt = 0
    for w in range(2048):
        if _checksum_ok([w] + known[1:], cs):
            cnt += 1
    out["interior_unknown"] = cnt

    per_pos = []
    for p in range(n_words):
        c = 0
        for w in range(2048):
            ws = list(known)
            ws[p] = w
            if _checksum_ok(ws, cs):
                c += 1
        per_pos.append(c)
    out["per_position_k1"] = per_pos
    out["position_invariant_k1"] = len(set(per_pos)) == 1

    out["stage1_calls_constructive"] = 2 ** (11 - cs)
    out["stage1_calls_blind"] = 2048
    out["stage1_saving_x"] = 2048 / (2 ** (11 - cs))
    return out


def a2_k2(n_words: int) -> Dict[str, object]:
    """Exact k=2 brute force: last two unknown vs two interior unknown."""
    cs = (128 if n_words == 12 else 256) // 32
    base = bytes(range(16)) if n_words == 12 else bytes(range(32))
    known = _words_of(base, cs)
    last_two = 0
    for w1 in range(2048):
        for w2 in range(2048):
            if _checksum_ok(known[:n_words - 2] + [w1, w2], cs):
                last_two += 1
    interior_two = 0
    for w1 in range(2048):
        for w2 in range(2048):
            ws = [w1, w2] + known[2:]
            if _checksum_ok(ws, cs):
                interior_two += 1
    return {"n": n_words, "cs": cs, "last_two": last_two,
            "interior_two": interior_two,
            "formula": 2048.0 ** 2 / 2.0 ** cs,
            "equal": last_two == interior_two}


if __name__ == "__main__":
    res = {"A1": a1_table(),
           "A2_k1_12": a2_counts(12, 1),
           "A2_k1_24": a2_counts(24, 1),
           "A2_k2_12": a2_k2(12)}
    print(json.dumps(res, indent=1, default=str))
