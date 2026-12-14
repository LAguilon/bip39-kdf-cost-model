"""R-1 / A4: exact CNF size of one SHA-512 compression, by construction.

Rule 3: the circuit is taken from FIPS 180-4 §6.4 (the 80-round SHA-512 round
function and the 16->80 message schedule), NOT from any project file.  Nothing
here reads classify.py.

Method: Tseitin-encode the Boolean circuit, count clauses and auxiliary
variables exactly, then VALIDATE the encoding by unit-propagating a concrete
input and comparing every output bit to an independent integer SHA-512 round.
A clause count that has not been validated is a guess; this one is checked.
"""
from __future__ import annotations

import json
from typing import Dict, List, Tuple

Lit = int
M64 = (1 << 64) - 1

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


class CNF:
    """Tseitin builder with exact clause accounting."""

    def __init__(self) -> None:
        self.n = 0
        self.clauses: List[Tuple[Lit, ...]] = []
        self.gate_counts: Dict[str, int] = {}
        self._true: Lit | None = None

    def var(self) -> Lit:
        self.n += 1
        return self.n

    def TRUE(self) -> Lit:
        if self._true is None:
            self._true = self.const(True)
        return self._true

    def const(self, val: bool) -> Lit:
        v = self.var()
        self.clauses.append((v,) if val else (-v,))
        return v

    def _tick(self, name: str, k: int = 1) -> None:
        self.gate_counts[name] = self.gate_counts.get(name, 0) + k

    def xor2(self, a: Lit, b: Lit) -> Lit:
        z = self.var()
        self.clauses += [(-z, a, b), (-z, -a, -b), (z, -a, b), (z, a, -b)]
        self._tick("xor2")
        return z

    def and2(self, a: Lit, b: Lit) -> Lit:
        z = self.var()
        # z <-> a /\ b :  (a -> z), (b -> z), (z -> a \/ b)
        self.clauses += [(-z, a), (-z, b), (z, -a, -b)]
        self._tick("and2")
        return z

    def or2(self, a: Lit, b: Lit) -> Lit:
        z = self.var()
        # z <-> a \/ b :  (z -> a \/ b), (a -> z), (b -> z)
        self.clauses += [(z, -a), (z, -b), (-z, a, b)]
        self._tick("or2")
        return z

    def xor3(self, a: Lit, b: Lit, c: Lit) -> Lit:
        return self.xor2(self.xor2(a, b), c)

    def maj3(self, a: Lit, b: Lit, c: Lit) -> Lit:
        return self.or2(self.and2(a, b), self.and2(c, self.xor2(a, b)))

    def add64(self, a: List[Lit], b: List[Lit]) -> List[Lit]:
        """Ripple-carry, LSB first.  Exact: one full adder per bit."""
        out: List[Lit] = []
        carry = self.const(False)
        for i in range(64):
            s = self.xor3(a[i], b[i], carry)
            carry = self.maj3(a[i], b[i], carry)
            out.append(s)
        return out

    def add_many(self, terms: List[List[Lit]]) -> List[Lit]:
        acc = terms[0]
        for t in terms[1:]:
            acc = self.add64(acc, t)
        return acc


def const64(cnf: CNF, val: int) -> List[Lit]:
    return [cnf.const(bool((val >> i) & 1)) for i in range(64)]


def notw(cnf: CNF, a: List[Lit]) -> List[Lit]:
    """Bitwise NOT -- pure negation of literals, 0 clauses."""
    return [-x for x in a]


def andw(cnf: CNF, a: List[Lit], b: List[Lit]) -> List[Lit]:
    return [cnf.and2(x, y) for x, y in zip(a, b)]


def xor3w(cnf: CNF, a: List[Lit], b: List[Lit], c: List[Lit]) -> List[Lit]:
    return [cnf.xor3(x, y, z) for x, y, z in zip(a, b, c)]


def xor2w(cnf: CNF, a: List[Lit], b: List[Lit]) -> List[Lit]:
    return [cnf.xor2(x, y) for x, y in zip(a, b)]


def rotr(w: List[Lit], n: int) -> List[Lit]:
    """LSB-first rotate right: out[i] = in[(i+n) mod 64] -- wire only, 0 clauses."""
    return [w[(i + n) % 64] for i in range(64)]


def shr(w: List[Lit], n: int, cnf: CNF) -> List[Lit]:
    out = []
    for i in range(64):
        out.append(w[i + n] if i + n < 64 else cnf.const(False))
    return out


def sha512_round(cnf: CNF, st: List[List[Lit]], w: List[Lit], kt: int) -> List[List[Lit]]:
    a, b, c, d, e, f, g, h = st
    S1 = xor3w(cnf, rotr(e, 14), rotr(e, 18), rotr(e, 41))
    ch = xor2w(cnf, andw(cnf, e, f), andw(cnf, notw(cnf, e), g))
    S0 = xor3w(cnf, rotr(a, 28), rotr(a, 34), rotr(a, 39))
    maj = xor3w(cnf, andw(cnf, a, b), andw(cnf, a, c), andw(cnf, b, c))
    t1 = cnf.add_many([h, S1, ch, const64(cnf, kt), w])
    t2 = cnf.add64(S0, maj)
    enew = cnf.add64(d, t1)
    anew = cnf.add64(t1, t2)
    return [anew, a, b, c, enew, e, f, g]


def schedule(cnf: CNF, w16: List[List[Lit]]) -> List[List[Lit]]:
    w = list(w16)
    for i in range(16, 80):
        s0 = xor3w(cnf, rotr(w[i - 15], 1), rotr(w[i - 15], 8), shr(w[i - 15], 7, cnf))
        s1 = xor3w(cnf, rotr(w[i - 2], 19), rotr(w[i - 2], 61), shr(w[i - 2], 6, cnf))
        w.append(cnf.add_many([w[i - 16], s0, w[i - 7], s1]))
    return w


# ------------------------------------------------ reference (integer) round
def _rotr(x: int, n: int) -> int:
    return ((x >> n) | (x << (64 - n))) & M64


def ref_round(a, b, c, d, e, f, g, h, kt, wt):
    S1 = _rotr(e, 14) ^ _rotr(e, 18) ^ _rotr(e, 41)
    ch = (e & f) ^ ((~e & M64) & g)
    t1 = (h + S1 + ch + kt + wt) & M64
    S0 = _rotr(a, 28) ^ _rotr(a, 34) ^ _rotr(a, 39)
    maj = (a & b) ^ (a & c) ^ (b & c)
    t2 = (S0 + maj) & M64
    return [(t1 + t2) & M64, a, b, c, (d + t1) & M64, e, f, g]


def validate(n_rounds: int) -> bool:
    """Unit-propagate a concrete input through the CNF; compare all 512 bits."""
    cnf = CNF()
    init = [0x6a09e667f3bcc908, 0xbb67ae8584caa73b, 0x3c6ef372fe94f82b,
            0xa54ff53a5f1d36f1, 0x510e527fade682d1, 0x9b05688c2b3e6c1f,
            0x1f83d9abfb41bd6b, 0x5be0cd19137e2179]
    st = [const64(cnf, x) for x in init]
    wvals = [(0x1111111111111111 * (i + 1)) & M64 for i in range(n_rounds)]
    wl = [const64(cnf, x) for x in wvals]
    for i in range(n_rounds):
        st = sha512_round(cnf, st, wl[i], K512[i])
    ref = list(init)
    for i in range(n_rounds):
        ref = ref_round(*ref, K512[i], wvals[i])
    # unit propagation
    assign = {}
    for c in cnf.clauses:
        if len(c) == 1:
            assign[abs(c[0])] = c[0] > 0
    changed = True
    while changed:
        changed = False
        for c in cnf.clauses:
            sat = False
            unassigned = []
            for lit in c:
                v = assign.get(abs(lit))
                if v is None:
                    unassigned.append(lit)
                elif v == (lit > 0):
                    sat = True
                    break
            if sat:
                continue
            if len(unassigned) == 1:
                assign[abs(unassigned[0])] = unassigned[0] > 0
                changed = True
    ok = True
    for j, word in enumerate(st):
        for i in range(64):
            got = assign.get(abs(word[i]))
            want = bool((ref[j] >> i) & 1)
            if got is None or got != want:
                ok = False
    return ok


def measure(n_rounds: int = 80, with_schedule: bool = True) -> Dict[str, object]:
    cnf = CNF()
    w16 = [[cnf.var() for _ in range(64)] for _ in range(16)]
    if with_schedule:
        w = schedule(cnf, w16)
    else:
        w = w16 + [[cnf.var() for _ in range(64)] for _ in range(n_rounds - 16)]
    st = [[cnf.var() for _ in range(64)] for _ in range(8)]
    for i in range(n_rounds):
        st = sha512_round(cnf, st, w[i], K512[i])
    return {"rounds": n_rounds, "schedule": with_schedule,
            "vars": cnf.n, "clauses": len(cnf.clauses),
            "clauses_per_round": len(cnf.clauses) / n_rounds,
            "gates": cnf.gate_counts}




def propagate(cnf: "CNF", assign: Dict[int, bool]) -> Tuple[Dict[int, bool], int]:
    """Naive unit propagation to fixpoint.  Returns (assignment, conflicts)."""
    conflicts = 0
    changed = True
    while changed:
        changed = False
        for c in cnf.clauses:
            sat = False
            un: List[Lit] = []
            for lit in c:
                v = assign.get(abs(lit))
                if v is None:
                    un.append(lit)
                elif v == (lit > 0):
                    sat = True
                    break
            if sat:
                continue
            if not un:
                conflicts += 1
            elif len(un) == 1:
                assign[abs(un[0])] = un[0] > 0
                changed = True
    return assign, conflicts


def propagation_reach(n_comp: int = 2, free_bits: int = 128) -> Dict[str, object]:
    """How much of the FREE INPUT does unit propagation determine when the
    output is fully fixed?

    This decides whether CDCL has any inference path at all.  n_comp=2 is
    generous: reach can only shrink as the chain grows.
    """
    cnf = CNF()
    free: List[Lit] = [cnf.var() for _ in range(free_bits)]
    st = [const64(cnf, x) for x in (
        0x6a09e667f3bcc908, 0xbb67ae8584caa73b, 0x3c6ef372fe94f82b,
        0xa54ff53a5f1d36f1, 0x510e527fade682d1, 0x9b05688c2b3e6c1f,
        0x1f83d9abfb41bd6b, 0x5be0cd19137e2179)]
    w16 = []
    for i in range(16):
        if i == 0:
            w16.append(free[:64])
        elif i == 1:
            w16.append(free[64:128])
        else:
            w16.append(const64(cnf, (0x9E3779B97F4A7C15 * (i + 1)) & M64))
    w = schedule(cnf, w16)
    for _ in range(n_comp):
        for i in range(80):
            st = sha512_round(cnf, st, w[i], K512[i])
    assign: Dict[int, bool] = {}
    for c in cnf.clauses:
        if len(c) == 1:
            assign[abs(c[0])] = c[0] > 0
    assign, conf = propagate(cnf, assign)
    determined = sum(1 for v in free if abs(v) in assign)
    return {"compressions": n_comp, "free_bits": free_bits,
            "clauses": len(cnf.clauses), "vars": cnf.n,
            "free_bits_determined_by_propagation": determined,
            "fraction": determined / free_bits, "conflicts": conf}


if __name__ == "__main__":
    out = {"validated_2_rounds": validate(2),
           "validated_8_rounds": validate(8),
           "compression_80r": measure(80, True),
           "round_only_80r": measure(80, False),
           "propagation_reach_2comp": propagation_reach(2)}
    print(json.dumps(out, indent=1))
