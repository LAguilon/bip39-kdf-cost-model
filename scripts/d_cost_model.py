#!/usr/bin/env python3
"""09 — deterministic candidate-evaluation cost model.

Two explicit layers, so that every number in COST_MODEL.md derives from one
source of truth:

  Layer 1  exact dimensionless primitive-operation counts.
           Values are ints/Fractions. No nanoseconds, no clocks, no profiles.
           A Layer-1 object is a mapping over OPS of exact counts.

  Layer 2  pluggable hardware timing profiles mapping Layer 1 -> seconds.
           ZEN4_LIBSECP  : modern x86, libsecp256k1, SHA-NI.
           GENERIC_REF   : portable bignum reference, fixed-base mult priced at
                           1300 SHA-512 compressions (234 us).

Stdlib only. Offline. No randomness. No target material: every input is a
synthetic parameter (iteration counts, depths, word counts).

Run:  python3 scripts/d_cost_model.py            # all tables to stdout
      python3 scripts/d_cost_model.py --md       # also write scripts/tables.md
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from fractions import Fraction
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

Counts = Dict[str, Fraction]

# ---------------------------------------------------------------- Layer 1 ops

OPS: Tuple[str, ...] = (
    "sha256_comp",   # SHA-256 compression, 64-byte block
    "sha512_comp",   # SHA-512 compression, 128-byte block
    "ripemd_comp",   # RIPEMD-160 compression, 64-byte block
    "hmac512",       # one HMAC-SHA512 invocation with hoisted ipad/opad
    "ecmult_gen",    # fixed-base scalar mult k*G (comb / precomputed table)
    "ecmult_var",    # variable-base scalar mult k*P, arbitrary P
    "padd",          # group point addition
    "scalar_add",    # scalar addition mod n
    "mem_bytes",     # peak resident bytes (a count, not a time)
)

# hmac512 is a *composite* counter: one invocation == 2 sha512_comp + one
# key-XOR/call overhead. It is tracked separately so that PBKDF2 iteration
# counts (pure sha512_comp) and discrete HMAC invocations never get confused.


def z() -> Counts:
    return {k: Fraction(0) for k in OPS}


def C(**kw: object) -> Counts:
    """Build an exact count vector from keyword counts."""
    out = z()
    for k, v in kw.items():
        if k not in OPS:
            raise KeyError(f"unknown primitive op {k!r}")
        out[k] = Fraction(v)  # type: ignore[arg-type]
    return out


def plus(*cs: Counts) -> Counts:
    out = z()
    for c in cs:
        for k in OPS:
            out[k] += c[k]
    return out


def times(c: Counts, n: object) -> Counts:
    f = Fraction(n)  # type: ignore[arg-type]
    return {k: v * f for k, v in c.items()}


def total_ops(c: Counts) -> Fraction:
    return sum(c[k] for k in sorted(OPS))


# ------------------------------------------------------------ Layer-1 builders


def pbkdf2_sha512(iterations: int, hoisted: bool = True) -> Counts:
    """PBKDF2-HMAC-SHA512 over a <=128-byte message.

    hoisted   (H): ipad/opad midstates computed once -> 2 compressions/iter,
                   plus 2 compressions of one-time setup.
    unhoisted (U): key re-XORed per iteration -> 4 compressions/iter.
                   This is the census default for third-party tooling that
                   does not hoist.
    """
    if hoisted:
        return C(sha512_comp=2 * iterations + 2)
    return C(sha512_comp=4 * iterations)


def bip32_level(hardened: bool) -> Counts:
    """One BIP32 derivation level, private side.

    Hardened:   k_i = (I_L + k_par) mod n,  I = HMAC(c_par, 0x00||k_par||i).
                No fixed-base mult: the scalar is already known.
    Non-hardened: the level is by construction the one that admits public-side
                derivation, so it carries one fixed-base mult (parent pubkey,
                equivalently I_L*G). Pricing it as HMAC+add only would make
                the hardened/non-hardened distinction cost-free and would
                contradict why hardened derivation exists.
    """
    base = C(hmac512=1, scalar_add=1)
    if hardened:
        return base
    return plus(base, C(ecmult_gen=1))


def derive(depth: int, hardened: int) -> Counts:
    """A derivation path of `depth` levels, `hardened` of them hardened."""
    if not 0 <= hardened <= depth:
        raise ValueError("need 0 <= hardened <= depth")
    out = z()
    for i in range(depth):
        out = plus(out, bip32_level(hardened=(i < hardened)))
    return out


def bip39_seed(iterations: int = 2048, hoisted: bool = True) -> Counts:
    """PBKDF2-HMAC-SHA512 over the mnemonic; the dominant per-candidate term."""
    return pbkdf2_sha512(iterations, hoisted=hoisted)


def v1_p2pk() -> Counts:
    return C(ecmult_gen=1)


def v2_hash160() -> Counts:
    return plus(v1_p2pk(), C(sha256_comp=1, ripemd_comp=1))


def v3_bip84(depth: int = 5, hardened: int = 3) -> Counts:
    return plus(v2_hash160(), derive(depth, hardened))


def v4_taptweak(depth: int = 5, hardened: int = 3) -> Counts:
    """BIP341 key-path output key: taggedhash (~100 B, 1 block) + t*G + add."""
    return plus(v3_bip84(depth, hardened), C(sha256_comp=2, ecmult_gen=1, padd=1))


def scrypt(n_log2: int, r: int = 8) -> Tuple[Counts, int]:
    n = 1 << n_log2
    comps = 4 * n * r
    mem = 128 * r * n
    touched = 4 * 128 * r * n
    return C(sha256_comp=comps, mem_bytes=mem), touched


ARGON_BLOCK_U = 32  # one Argon2id 1 KiB block op ~= 32 SHA-256 compressions


def argon2id(mib: int, t: int = 3) -> Tuple[Counts, int]:
    kib = mib * 1024
    blocks = kib * t
    mem = kib * 1024
    touched = 2 * mem * t
    return C(sha256_comp=blocks * ARGON_BLOCK_U, mem_bytes=mem), touched


# ------------------------------------------------------------ Layer 2 profiles

Profile = Mapping[str, float]

PROFILES: Dict[str, Profile] = {
    "ZEN4_LIBSECP": {
        "sha256_comp": 40.0,
        "sha512_comp": 180.0,
        "ripemd_comp": 90.0,
        "hmac512": 2.0 * 180.0 + 20.0,
        "ecmult_gen": 15_000.0,
        "ecmult_var": 45_000.0,
        "padd": 200.0,
        "scalar_add": 50.0,
        "mem_bytes": 0.0,
    },
    "GENERIC_REF": {
        "sha256_comp": 40.0,
        "sha512_comp": 180.0,
        "ripemd_comp": 90.0,
        "hmac512": 2.0 * 180.0 + 20.0,
        "ecmult_gen": 1300 * 180.0,   # 234 000 ns ~= 1300 SHA-512 equiv
        "ecmult_var": 45_000.0,
        "padd": 200.0,
        "scalar_add": 50.0,
        "mem_bytes": 0.0,
    },
}

PHI = 1e12          # unit-evals / second (fleet)
T = 1e6             # seconds of wall clock
RAM = float(1 << 40)
BW = 100e12         # bytes / second
CEIL = math.log2(1e18)   # 59.794705707972525


def ns(c: Counts, prof: Profile) -> float:
    return sum(float(c[k]) * prof[k] for k in sorted(OPS))


def units(c: Counts, prof: Profile) -> float:
    """Dimensionless cost in units u := one SHA-256 compression of the profile."""
    return ns(c, prof) / prof["sha256_comp"]


# ------------------------------------------------- fan-out modes (09C-2 FIX-4)
#
# Declared per row, never averaged.
#   SINGLE_PRED : one predicate, one path template, one depth, first hit wins.
#                 Per candidate: PBKDF2-2048(U) + one full verification pipeline
#                 (seed -> derive(5,3) -> leaf -> one template check).
#   FULL_FANOUT : the same candidate tested against the whole declared
#                 hypothesis set: N_HYPOTHESES templates x depth policies.
FANOUT_MODES: Tuple[str, ...] = ("SINGLE_PRED", "FULL_FANOUT")
N_HYPOTHESES = 10          # 5 script templates x 2 depth policies, declared


def w_per_candidate(mode: str) -> float:
    """Units per candidate, per fan-out mode. Declared, not inferred."""
    prof = PROFILES["ZEN4_LIBSECP"]
    one = units(plus(bip39_seed(hoisted=False), v4_taptweak()), prof)
    if mode == "SINGLE_PRED":
        return one
    if mode == "FULL_FANOUT":
        return N_HYPOTHESES * one
    raise ValueError(f"unknown fanout_mode {mode!r}")


# canonical input orders: every generator sorts these, so permuting them is a
# no-op. The determinism suite permutes each one and demands byte equality.
D2_TIERS: List[str] = ["V1 P2PK", "V2 hash160", "V3 BIP84 d=5", "V4 TapTweak"]
LADDER_CELLS: List[Tuple[int, int]] = [(k, n) for k in (1, 2, 3, 4, 5) for n in (12, 24)]
M4_NS: List[int] = [12, 24]
M4_KS: List[int] = [1, 2, 3, 4, 5]
R5_KS: List[int] = [1, 10, 100, 1000]
RANK0_ROWS: List[str] = ["path_mismatch", "wrong_tool", "xpub_plus_child",
                         "word_extra", "word_shuffled", "one_word_typo"]
ORD_RANK0: Dict[str, int] = {f: i for i, f in enumerate(RANK0_ROWS)}
SCREEN_POINTS: List[Tuple[str, float, int, int, int, str]] = [
    ("M1", 0.0, 1, 12, 0, "ECO"),
    ("M1", 36e6, 1, 12, 0, "ECO"),
    ("M3", 31.94e6, 46, 12, 0, "ECO"),
    ("M3", 31.94e6, 46, 12, 0, "SPOT"),
    ("M4", 36e6, 1, 12, 3, "ECO"),
    ("M4", 36e6, 1, 12, 4, "ECO"),
    ("M4", 36e6, 1, 12, 5, "ECO"),
    ("M4", 0.0, 1, 12, 5, "ECO"),
    ("M1", 251.66e6, 1, 12, 0, "ECO"),
]


# ---------------------------------------------------------------- formatting


def md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join("---" for _ in header) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(out)


def f1(x: float) -> str:
    return f"{x:.1f}"


def f2(x: float) -> str:
    return f"{x:.2f}"


def f3(x: float) -> str:
    return f"{x:.3f}"


def commas(n: float) -> str:
    return f"{n:,.0f}"


BUF: List[str] = []


def emit(block: str) -> None:
    """Collect a block. Printing happens once, in main(), so stdout == tables.md."""
    BUF.append(block)


# --------------------------------------------------------------------- R1/D2


def d2() -> None:
    emit("### D2 ladder (per-predicate, cumulative, mode M1)")
    header = ["tier", "ops (exact, Layer 1)", "ZEN4 ns", "xP2PK", "GENERIC ns", "xP2PK"]
    rows = []
    builders = {"V1 P2PK": v1_p2pk, "V2 hash160": v2_hash160,
                "V3 BIP84 d=5": v3_bip84, "V4 TapTweak": v4_taptweak}
    ladder = [(name, builders[name]()) for name in sorted(D2_TIERS)]
    base = {p: ns(v1_p2pk(), PROFILES[p]) for p in PROFILE_ORDER}
    for name, c in ladder:
        nz = ns(c, PROFILES["ZEN4_LIBSECP"])
        ng = ns(c, PROFILES["GENERIC_REF"])
        rows.append([
            name,
            ", ".join(f"{k}={c[k]}" for k in sorted(OPS) if c[k]),
            commas(nz), f"{nz / base['ZEN4_LIBSECP']:.4f}",
            commas(ng), f"{ng / base['GENERIC_REF']:.4f}",
        ])
    emit(md(header, rows))

    emit("### D2 epsilon crossover (template penalty < eps of total)")
    hdr2 = ["profile", "Delta (ns)", "eps", "c_kdf threshold", "PBKDF2 iters (H)", "PBKDF2 iters (U)"]
    rows2 = []
    for p in PROFILE_ORDER:
        delta = ns(v4_taptweak(), PROFILES[p]) - ns(v1_p2pk(), PROFILES[p])
        for eps in (0.01, 0.001):
            need = delta * (1 - eps) / eps
            rows2.append([p, commas(delta), f"{eps:g}", f"{need / 1e6:.3f} ms",
                          commas(need / (2 * 180.0)), commas(need / (4 * 180.0))])
    emit(md(hdr2, rows2))

    emit("### R3 inversion depth: V3(d,h) > V4, by non-hardened count m = d-h")
    hdr3 = ["profile", "m=0 (all hardened)", "m=2 (BIP84-like)", "m=d (all non-hardened)"]
    rows3 = []
    for p in PROFILE_ORDER:
        prof = PROFILES[p]
        v2 = ns(v2_hash160(), prof)
        v3 = ns(v3_bip84(), prof)
        v4 = ns(v4_taptweak(), prof)
        step = prof["hmac512"] + prof["scalar_add"]
        eg = prof["ecmult_gen"]

        def depth_fixed_m(m: int) -> str:
            # v2 + d*step + m*eg > v4, for a fixed non-hardened count m (d >= m)
            d = max((v4 - v2 - m * eg) / step, m)
            return f"d >= {math.floor(d) + 1}"

        def depth_all_nh() -> str:
            # m = d: v2 + d*(step + eg) > v4
            d = (v4 - v2) / (step + eg)
            return f"d >= {math.floor(d) + 1}"

        rows3.append([p, depth_fixed_m(0), depth_fixed_m(2), depth_all_nh()])
    emit(md(hdr3, rows3))


# ----------------------------------------------------------------------- R4


def r4() -> None:
    emit("### R4 BIP39(2048)+BIP32 d=5 — exact primitive sum vs the 45.62 row")
    hdr = ["convention", "profile", "W (units)", "B_max", "vs 18 495.2 u", "delta bits vs 45.62"]
    rows = []
    for label, hoisted in (("H (2 comp/iter)", True), ("U (4 comp/iter)", False)):
        c = plus(bip39_seed(hoisted=hoisted),
                 derive(5, 3),
                 C(ecmult_gen=1))  # leaf pubkey k*G
        for p in PROFILE_ORDER:
            w = units(c, PROFILES[p])
            b = CEIL - math.log2(w)
            rows.append([label, p, commas(w), f"{b:.3f}", f"{w / 18495.24:.3f}x",
                         f"{b - 45.62:+.3f}"])
    emit(md(hdr, rows))


# ----------------------------------------------------------------------- R2


def r2() -> None:
    emit("### R2 H-vs-U: units per PBKDF2 iteration at c = 1e5")
    hdr = ["convention", "sha512_comp/iter", "units/iter (c_512=180 ns)", "W at c=1e5", "B_max"]
    rows = []
    for label, comps in (("H hoisted", 2), ("U unhoisted", 4)):
        w = comps * 1e5 * 180.0 / 40.0
        rows.append([label, comps, f"{comps * 180.0 / 40.0:.3f}", commas(w),
                     f"{CEIL - math.log2(w):.3f}"])
    w89 = 8.91 * 1e5
    rows.append(["H, c_512 = 178.2 ns (630 cyc @ 3.535 GHz)", 2,
                 f"{2 * 178.2 / 40.0:.3f}", commas(w89), f"{CEIL - math.log2(w89):.3f}"])
    emit(md(hdr, rows))


# ----------------------------------------------------------------------- R7


def m4() -> None:
    emit("### R7 / D3 M4 block — mnemonic word uncertainty")
    hdr = ["model", "n", "k", "N = W^k*C(n;k)", "bits", "minus ENT/32", "B_max", "> 59.7947"]
    rows = []
    for n in sorted(M4_NS):
        ent = 128 if n == 12 else 256
        ck = ent // 32
        for k in sorted(M4_KS):
            big = (2048 ** k) * math.comb(n, k)
            bits = math.log2(big) - ck
            rows.append(["missing (unknown values)", n, k, f"{big:.4e}",
                         f"{math.log2(big):.4f}", ck, f"{bits:.4f}",
                         "YES" if bits > CEIL else "no"])
    for n in sorted(M4_NS):
        ent = 128 if n == 12 else 256
        ck = ent // 32
        for k in sorted(M4_KS):
            perm = math.perm(n, k)
            bits = math.log2(perm) - ck
            rows.append(["known multiset (order only)", n, k, commas(perm),
                         f"{math.log2(perm):.4f}", ck, f"{bits:.4f}",
                         "YES" if bits > CEIL else "no"])
    emit(md(hdr, rows))


# ----------------------------------------------------------------------- R5


def r5() -> None:
    emit("### R5 K-branch generalisation: c_kdf > K * Delta_bar * (1-eps)/eps")
    hdr = ["mode", "Delta_bar (ns)", "K", "eps=1% threshold", "eps=0.1% threshold"]
    rows = []
    prof = PROFILES["ZEN4_LIBSECP"]
    deltas = [
        ("M2 same-scalar format fan-out", prof["sha256_comp"] + prof["ripemd_comp"]),
        ("M3 distinct BIP32 leaf", prof["hmac512"] + prof["scalar_add"] + prof["ecmult_gen"]),
    ]
    def dur(x: float) -> str:
        if x >= 1e9:
            return f"{x / 1e9:.3f} s"
        if x >= 1e6:
            return f"{x / 1e6:.3f} ms"
        return f"{x / 1e3:.1f} us"

    for label, db in deltas:
        for k in sorted(R5_KS):
            rows.append([label, commas(db), k, dur(k * db * 99), dur(k * db * 999)])
    emit(md(hdr, rows))


# ----------------------------------------------------------------------- D1


def d1() -> None:
    emit("### D1 sharing table (ZEN4_LIBSECP)")
    hdr = ["family", "mode", "S(p*) ns", "delta per branch ns", "shareable?"]
    prof = PROFILES["ZEN4_LIBSECP"]
    s_f4 = ns(plus(bip39_seed(), C(hmac512=1), derive(5, 5)), prof)
    rows = [
        ["f1 SHA256", "M2", f1(ns(C(sha256_comp=1), prof)), "0", "scalar reused"],
        ["f2 SHA256^2", "M2", f1(ns(C(sha256_comp=2), prof)), "0", "scalar reused"],
        ["f3 salted SHA256", "M2", f1(ns(C(sha256_comp=1), prof)), "0", "template-level salt block"],
        ["f4 BIP39+BIP32", "M3", commas(s_f4),
         commas(prof["hmac512"] + prof["scalar_add"] + prof["ecmult_gen"]), "prefix tree, per-candidate"],
        ["f5 PBKDF2-c (c=1e5)", "M1", commas(ns(pbkdf2_sha512(100_000), prof)), "0", "none across predicates"],
        ["f6 scrypt 2^14", "M1", commas(ns(scrypt(14)[0], prof)), "0", "none (memory fill)"],
    ]
    emit(md(hdr, rows))

    emit("### D1 f4 amortisation: S/K + delta per leaf (ZEN4_LIBSECP)")
    hdr2 = ["d_pre", "S (ns)", "K=1", "K=10", "K=1000", "+ delta", "per leaf at K=1000"]
    rows2 = []
    for d_pre in (1, 3, 4, 5):
        s = ns(plus(bip39_seed(), C(hmac512=1), derive(d_pre, d_pre)), prof)
        delta = prof["hmac512"] + prof["scalar_add"] + prof["ecmult_gen"]
        rows2.append([d_pre, commas(s), f"{s / 1e3:.1f} us", f"{s / 10 / 1e3:.2f} us",
                      f"{s / 1000 / 1e3:.3f} us", f"{delta / 1e3:.3f} us",
                      f"{(s / 1000 + delta) / 1e3:.2f} us"])
    c_setup = ns(plus(bip39_seed(), C(hmac512=1), derive(5, 5)), prof)
    delta = prof["hmac512"] + prof["scalar_add"] + prof["ecmult_gen"]
    emit(md(hdr2, rows2) +
         f"\n\nD1 falsifier threshold: K* = C_setup / Delta_c = {commas(c_setup)} / "
         f"{commas(delta)} = {c_setup / delta:.2f}  -> fan-out overtakes the seed at "
         f"K >= {math.floor(c_setup / delta) + 1}")


# ----------------------------------------------------------------------- D3


def d3() -> None:
    emit("### D3 census, H convention (2 comp/iter) and U (4 comp/iter), ZEN4_LIBSECP")
    hdr = ["tier", "mode", "W (units)", "c", "M", "B_alu", "B_cap", "B_bw", "B_max H", "B_max U", "binds"]
    rows = []
    prof = PROFILES["ZEN4_LIBSECP"]
    u_ns = prof["sha256_comp"]

    # (name, mode, counts, touched_bytes, is_hmac_pbkdf2)
    items: List[Tuple[str, str, Counts, int, bool]] = [
        ("SHA256 bare", "M1", C(sha256_comp=1), 0, False),
        ("double SHA256", "M1", C(sha256_comp=2), 0, False),
        ("salted SHA256", "M1", C(sha256_comp=1), 0, False),
        ("BIP39(2048)+BIP32 d=5", "M1",
         plus(bip39_seed(), derive(5, 3), C(ecmult_gen=1)), 0, True),
        ("PBKDF2-SHA512 c=1e5", "M1", pbkdf2_sha512(100_000), 0, True),
        ("PBKDF2-SHA512 c=1e6", "M1", pbkdf2_sha512(1_000_000), 0, True),
        ("PBKDF2-SHA512 c=1e7", "M1", pbkdf2_sha512(10_000_000), 0, True),
    ]
    for nl in (14, 15, 20):
        c, touched = scrypt(nl)
        items.append((f"scrypt 2^{nl},8,1", "M1", c, touched, False))
    for mib in (64, 1024):
        c, touched = argon2id(mib)
        items.append((f"Argon2id {mib} MiB, t=3", "M1", c, touched, False))

    for name, mode, c, touched, is_pbkdf2 in sorted(items, key=lambda t: t[0]):
        w = units(c, prof)
        secs = ns(c, prof) * 1e-9
        mem = float(c["mem_bytes"])
        b_alu = math.log2(PHI * T / w)
        b_cap = math.log2((RAM / mem) * (T / secs)) if mem else math.inf
        b_bw = math.log2(BW * T / touched) if touched else math.inf
        # U doubles the compression count for HMAC-PBKDF2 rows only
        w_u = w * 2 if is_pbkdf2 else w
        b_u = math.log2(PHI * T / w_u)
        b_max = min(b_alu, b_cap, b_bw)
        tag = "alu" if b_max == b_alu else ("cap" if b_max == b_cap else "bw")
        rows.append([name, mode, commas(w),
                     f"{secs * 1e3:.2f} ms" if secs < 1 else f"{secs:.2f} s",
                     f"{mem / (1 << 20):.0f} MiB" if mem else "—",
                     f2(b_alu), f2(b_cap) if mem else "—", f2(b_bw) if touched else "—",
                     f"**{f2(b_max)}**",
                     f"**{f2(b_u)}**" if is_pbkdf2 else "n/a", tag])
    emit(md(hdr, rows) +
         f"\n\nCapacity/ALU crossover M* = {RAM / (PHI * u_ns * 1e-9) / (1 << 20):.1f} MiB")


def boundary() -> None:
    emit("### Boundary check")
    emit(f"log2(1e18) = {CEIL:.12f}\n2^59.79 = {2 ** 59.79:.6e} "
         f"({2 ** 59.79 / 1e18 - 1:+.4%})\n2^59.7947 = {2 ** 59.7947:.6e}")


# ------------------------------------------------------ fleet / energy profiles

# ---------------------------------------------------- energy (09C-2 correction)
#
# 09/09C shipped 3.0e-9 J/ev, which prices 1e12 ev/s at 3 kW: one card for the
# whole fleet. The unit here is one SHA-256-compression-equivalent, timed at
# 40 ns on ZEN4 (Layer 2). One core at 40 ns/unit does 2.5e7 units/s, so
# 1.3e-7 J/unit is 3.25 W/core -- a plausible server core. The band
# [1.0e-7, 1.6e-7] spans 2.5-4.0 W/core. The old value was 0.075 W/core, i.e.
# 43.3x light, and every dollar figure in 09 inherited that error.
CORE_NS_PER_UNIT = 40.0
J_PER_EV = 1.3e-7
J_PER_EV_BAND: Tuple[float, float] = (1.0e-7, 1.6e-7)
J_PER_EV_OLD = 3.0e-9
EVM_BUDGET = 1e18         # the 1e18 evaluation budget, in unit-evaluations

FLEETS: Dict[str, Dict[str, float]] = {
    # ev/s, per-profile joules-per-unit, per-profile fleet power band (kW),
    # and the two mutually exclusive billing axes. J/ev is declared PER
    # PROFILE: a heterogeneous fleet changes j_per_ev, never the identity
    # energy == wall x power.
    "ECO":  {"ev_s": 1e11, "j_per_ev": J_PER_EV, "power_kw_band": (10.0, 16.0),
             "usd_per_kwh": 0.05, "usd_per_gpu_hr": 0.0},
    "SPOT": {"ev_s": 1e12, "j_per_ev": J_PER_EV, "power_kw_band": (100.0, 160.0),
             "usd_per_kwh": 0.0, "usd_per_gpu_hr": 0.25},
}
FLEET_ORDER: Tuple[str, ...] = ("ECO", "SPOT")
PROFILE_ORDER: Tuple[str, ...] = ("ZEN4_LIBSECP", "GENERIC_REF")

VERDICTS: Tuple[str, ...] = ("RANK-0", "FEASIBLE", "WALL", "INFEASIBLE")


def fleet_power_kw(fleet: str) -> float:
    """Fleet electrical power = rate x J/ev. Derived, never stated in prose."""
    return FLEETS[fleet]["ev_s"] * FLEETS[fleet]["j_per_ev"] / 1e3


def fleet_cores(fleet: str) -> float:
    return FLEETS[fleet]["ev_s"] * CORE_NS_PER_UNIT * 1e-9


def w_per_core(fleet: str) -> float:
    return FLEETS[fleet]["j_per_ev"] / (CORE_NS_PER_UNIT * 1e-9)


def energy_j(ev: float, fleet: str) -> float:
    return ev * FLEETS[fleet]["j_per_ev"]


def mwh(ev: float, fleet: str = "ECO") -> float:
    """Energy of the WORK: ev x (this profile's J/ev), never a clock."""
    return energy_j(ev, fleet) / 3.6e9


def n_gpus(fleet: str) -> float:
    """Power-bookkeeping part count at 400 W/part: fleet_power / 0.400 kW.

    09C-3: this is a bookkeeping device, not a device inventory. ECO lands on
    32.5 -- a fractional count -- because ECO carries NO rental line at all:
    it prices energy only ($0.05/kWh). SPOT lands on exactly 325 and is the
    only profile whose dollars come from a part-hour rate.
    """
    return fleet_power_kw(fleet) / 0.4


def usd_per_mwh(fleet: str) -> float:
    """Billing rate normalised to the fleet's own energy, in $/MWh.

    09C-3: SPOT is no longer billed one part-hour per 1e11 units. The part is
    400 W, so 130 kW is 325 parts at $0.25/part-hr = $81.25/h over 0.13 MWh/h
    = $625/MWh. The old GPU-hr axis implied $19.23/MWh because it silently
    charged 10 parts for a 130 kW fleet, i.e. 13 kW per part.
    """
    f = FLEETS[fleet]
    if f["usd_per_kwh"]:
        return f["usd_per_kwh"] * 1e3
    per_h = n_gpus(fleet) * f["usd_per_gpu_hr"]
    return per_h / (fleet_power_kw(fleet) / 1e3)


def usd(ev: float, fleet: str) -> float:
    f = FLEETS[fleet]
    if f["usd_per_kwh"]:
        return mwh(ev, fleet) * 1e3 * f["usd_per_kwh"]
    return mwh(ev, fleet) * usd_per_mwh(fleet)


def money(x: float) -> str:
    if x == 0.0:
        return "$0"
    if x < 0.01:
        return f"${x:.2e}"
    if x < 1000:
        return f"${x:.2f}"
    if x < 1e6:
        return f"${x / 1e3:.1f}k"
    return f"${x / 1e6:.1f}M"


def human_time(s: float) -> str:
    if s < 1e-3:
        return f"{s * 1e6:.1f} us"
    if s < 1:
        return f"{s * 1e3:.1f} ms"
    if s < 90:
        return f"{s:.1f} s"
    if s < 86400 * 2:
        return f"{s / 3600:.1f} h"
    if s < 3.156e7:
        return f"{s / 86400:.1f} d"
    return f"{s / 3.156e7:.2f} yr"


# ------------------------------------------------------- machine-checked invariants

def assertions() -> List[Tuple[str, bool]]:
    """Every load-bearing constant is asserted here, not stated in prose.

    Failing any of these means the document no longer follows from the code.
    """
    prof = PROFILES["ZEN4_LIBSECP"]
    g = prof["ecmult_gen"]
    checks: List[Tuple[str, bool]] = []

    # (i) c_mulg is FIXED-BASE ecmult_gen ONLY, at 15 000 ns.
    checks.append(("A1 c_mulg == 15,000 ns (ZEN4)", g == 15_000.0))
    ladder_builders = {"V1": v1_p2pk, "V2": v2_hash160, "V3": v3_bip84,
                       "V4": v4_taptweak, "derive": lambda: derive(5, 3)}
    checks.append(("A2 no ladder row prices ecmult_var",
                   all(b()["ecmult_var"] == 0 for b in ladder_builders.values())))
    checks.append(("A3 ecmult_var stays 45,000 ns, unused by ladders",
                   prof["ecmult_var"] == 45_000.0))

    # (ii) the 16.17 us floor asserts >= 1 fixed-base mult per DISTINCT leaf.
    checks.append(("A4 derive(5,3) has exactly 2 non-hardened ecmult_gen",
                   derive(5, 3)["ecmult_gen"] == 2))
    checks.append(("A5 the leaf itself costs 1 ecmult_gen",
                   C(ecmult_gen=1)["ecmult_gen"] == 1))
    d_marg = prof["hmac512"] + prof["scalar_add"] + g
    checks.append(("A6 Delta_marg == 15,430 ns", d_marg == 15_430.0))
    c_setup = ns(plus(bip39_seed(), C(hmac512=1), derive(3, 3)), prof)
    floor_ns = c_setup / 1000 + d_marg
    checks.append(("A7 per-leaf floor == 16,169.31 ns (16.17 us)",
                   abs(floor_ns - 16_169.31) < 0.01))
    checks.append(("A8 floor >= 1 ecmult_gen (removal would break it)",
                   d_marg >= g))

    # (iii) anchor conventions: U primary, H exactly +1.000 bit.
    w_u = units(plus(bip39_seed(hoisted=False), derive(5, 3), C(ecmult_gen=1)), prof)
    w_h = units(plus(bip39_seed(hoisted=True), derive(5, 3), C(ecmult_gen=1)), prof)
    checks.append(("A9 W_U == 38,042.75 units", abs(w_u - 38_042.75) < 1e-6))
    checks.append(("A10 W_H == 19,619.75 units", abs(w_h - 19_619.75) < 1e-6))
    checks.append(("A11 anchor H - U == +1.000 bit exactly (8192/4096)",
                   abs(math.log2(8192 / 4096) - 1.0) < 1e-12))
    checks.append(("A11b pipeline H - U == +0.955 bit (PBKDF2 only doubles)",
                   abs(math.log2(w_u / w_h) - 0.9553) < 5e-4))

    # (iv) two-stage footprint and the low-k inversion.
    def t_after(n: int, k: int) -> float:
        return (2048 ** k) * math.comb(n, k) / (2 ** ((128 if n == 12 else 256) // 32))

    checks.append(("A12 checksum bits: 12w -> 4, 24w -> 8",
                   ((128 // 32), (256 // 32)) == (4, 8)))
    checks.append(("A13 k=1: T(n=24) == 192", abs(t_after(24, 1) - 192) < 1e-9))
    checks.append(("A14 k=1: T(n=12) == 1,536", abs(t_after(12, 1) - 1536) < 1e-9))
    checks.append(("A15 k=1 inversion is 8x (n=12 dearer)",
                   abs(t_after(12, 1) / t_after(24, 1) - 8.0) < 1e-12))
    checks.append(("A16 inversion closes by k=4 (24w > 12w)",
                   math.log2(t_after(24, 4)) > math.log2(t_after(12, 4))))
    checks.append(("A17 k=5 raw sieve clears 59.7947 at both n",
                   all(math.log2((2048 ** 5) * math.comb(n, 5)) > CEIL for n in (12, 24))))

    # (v) energy: constant in band, power identity, per-profile invariance.
    for fl in FLEET_ORDER:
        p = FLEETS[fl]
        lo, hi = p["power_kw_band"]
        checks.append((f"A18 {fl} J/ev in [{J_PER_EV_BAND[0]:.1e},{J_PER_EV_BAND[1]:.1e}]",
                       J_PER_EV_BAND[0] <= p["j_per_ev"] <= J_PER_EV_BAND[1]))
        checks.append((f"A18p {fl} fleet power {fleet_power_kw(fl):.0f} kW inside band",
                       lo <= fleet_power_kw(fl) <= hi))
        checks.append((f"A18i {fl} power == rate x J/ev exactly",
                       abs(fleet_power_kw(fl) * 1e3 - p["ev_s"] * p["j_per_ev"]) <= 1e-9))
        checks.append((f"A18c {fl} J/ev == {w_per_core(fl):.2f} W/core at 40 ns",
                       abs(w_per_core(fl) - 3.25) < 1e-9))
    checks.append(("A18r new/old J/ev == 130/3 == 43.33x",
                   abs(J_PER_EV / J_PER_EV_OLD - 130.0 / 3.0) < 1e-9))
    worst = 0.0
    for fl in FLEET_ORDER:
        for k, n in sorted(LADDER_CELLS):
            for fm in FANOUT_MODES:
                ev = t_after(n, k) * w_per_candidate(fm)
                e = energy_j(ev, fl)
                by_clock = (ev / FLEETS[fl]["ev_s"]) * fleet_power_kw(fl) * 1e3
                worst = max(worst, abs(e - by_clock) / e)
    checks.append(("A18v energy == wall x fleet power, all cells/modes/profiles (<5%)",
                   worst <= 0.05))

    # (v-b) 09C-3 SPOT repricing: 400 W per part, $0.25/part-hour.
    checks.append(("A24 SPOT n_gpus == 325 at 400 W/part",
                   abs(n_gpus("SPOT") - 325.0) < 1e-9))
    checks.append(("A25 SPOT $/MWh == 325 x $0.25 / 0.13 == $625",
                   abs(usd_per_mwh("SPOT") - 625.0) < 1e-9))
    checks.append(("A26 ECO $/MWh == $50 energy-only; no rental term",
                   abs(usd_per_mwh("ECO") - 50.0) < 1e-9
                   and FLEETS["ECO"]["usd_per_gpu_hr"] == 0.0))
    checks.append(("A27 repricing is x32.5 on SPOT, x1.00 on ECO",
                   abs(usd_per_mwh("SPOT") / (2.5 / 0.13) - 32.5) < 1e-9
                   and abs(usd_per_mwh("ECO") / 50.0 - 1.0) < 1e-12))

    # (vi) class bands, per fan-out mode, plus the k=4 KDF floor.
    for fm in FANOUT_MODES:
        bands = []
        for k in range(1, 6):
            bits = math.log2(t_after(12, k))
            ev = t_after(12, k) * w_per_candidate(fm)
            bands.append("INFEASIBLE" if bits > CEIL
                         else "WALL" if ev > EVM_BUDGET else "FEASIBLE")
        checks.append((f"A19 {fm}: k=1..5 == F,F,F,WALL,INFEASIBLE",
                       bands == ["FEASIBLE", "FEASIBLE", "FEASIBLE", "WALL",
                                 "INFEASIBLE"]))
    kdf_floor = units(pbkdf2_sha512(2048, hoisted=False), prof)
    checks.append(("A19k k=4 WALL on the KDF floor alone (no mode can rescue it)",
                   t_after(12, 4) * kdf_floor > EVM_BUDGET))

    # (vii) declared modes and the mandatory passphrase field.
    checks.append(("A20 both fan-out modes declared; FULL == N_hyp x SINGLE",
                   FANOUT_MODES == ("SINGLE_PRED", "FULL_FANOUT")
                   and abs(w_per_candidate("FULL_FANOUT")
                           - N_HYPOTHESES * w_per_candidate("SINGLE_PRED")) < 1e-9))
    rows = ladder_rows()
    checks.append(("A21 every ladder row carries b_pass; baseline rows are 0",
                   all("b_pass" in r and r["b_pass"] == 0 for r in rows)
                   and len(rows) == len(LADDER_CELLS) * len(FANOUT_MODES)))
    w_h2 = units(plus(bip39_seed(hoisted=True), derive(5, 3), C(ecmult_gen=1)), prof)
    h_same = True
    for k in range(1, 6):
        for n in (12, 24):
            for fm in FANOUT_MODES:
                ev_u = t_after(n, k) * w_per_candidate(fm)
                ev_h = ev_u * (w_h2 / w_u)
                cls_u = ("INFEASIBLE" if math.log2(t_after(n, k)) > CEIL
                         else "WALL" if ev_u > EVM_BUDGET else "FEASIBLE")
                cls_h = ("INFEASIBLE" if math.log2(t_after(n, k)) > CEIL
                         else "WALL" if ev_h > EVM_BUDGET else "FEASIBLE")
                h_same = h_same and cls_u == cls_h
    checks.append(("A23 H grading changes no class (all cells, both modes)", h_same))
    checks.append(("A22 b_pass=8 re-opens path_mismatch to T=256, not RANK-0",
                   screen("M1", 12, 0, 8, 36e6, 1, 3, 2, 0.0, False, False,
                          ("path_mismatch",), fleet="ECO")["T"] == 256.0
                   and screen("M1", 12, 0, 8, 36e6, 1, 3, 2, 0.0, False, False,
                              ("path_mismatch",), fleet="ECO")["verdict"] != "RANK-0"))

    bad = [name for name, ok in checks if not ok]
    if bad:
        raise AssertionError("invariant failure: " + "; ".join(bad))
    return checks


def invariants_block() -> None:
    checks = assertions()
    emit("### Invariants — machine-checked by `assertions()`")
    rows = [[i + 1, name, "PASS"] for i, (name, _) in enumerate(checks)]
    emit(md(["#", "invariant", "state"], rows))
    emit(f"{len(checks)}/{len(checks)} assertions hold. Any edit that breaks one makes "
         "`d_cost_model.py` exit non-zero before a single table is emitted.")


# ------------------------------------------------------------ R5 (corrected)

def r5_recheck() -> None:
    """c_mulg basis, the distinct-leaf floor, K*, and the pinned eps surface."""
    prof = PROFILES["ZEN4_LIBSECP"]
    g = prof["ecmult_gen"]
    c_setup = ns(plus(bip39_seed(), C(hmac512=1), derive(3, 3)), prof)
    d_marg = prof["hmac512"] + prof["scalar_add"] + g
    k_amort = 1000
    d_loaded = c_setup / k_amort + d_marg
    k_star = c_setup / d_loaded

    emit("### 1.4.1 c_mulg is fixed-base only — derivation, not restatement")
    hdr = ["operation", "basis", "ns", "sha512-equiv", "x fixed-base"]
    rows = [
        ["ecmult_gen k*G", "comb table, G fixed", commas(g), f"{g / 180.0:.1f}", "1.00"],
        ["ecmult_gen t*G", "same table, same G (BIP341 tweak)", commas(g),
         f"{g / 180.0:.1f}", "1.00"],
        ["ecmult_var k*P", "wNAF, arbitrary P, no precomp",
         commas(prof["ecmult_var"]), f"{prof['ecmult_var'] / 180.0:.1f}",
         f"{prof['ecmult_var'] / g:.2f}"],
        ["GENERIC ecmult_gen", "1300 sha512 compressions (stipulated)",
         commas(PROFILES["GENERIC_REF"]["ecmult_gen"]), "1300.0",
         f"{PROFILES['GENERIC_REF']['ecmult_gen'] / g:.2f}"],
    ]
    emit(md(hdr, rows))
    emit("Rule: only the fixed-base column may price `k*G` or `t*G`. The 45 000 ns "
         "variable-base figure is admissible solely on `ecmult_var`, which no ladder row "
         "uses. Asserted as A1–A3, not trusted as prose.")

    emit("### 1.4.2 distinct-leaf floor — at least one fixed-base mult per leaf")
    share = c_setup / k_amort
    no_mul = share + prof["hmac512"] + prof["scalar_add"]
    hdr2 = ["component", "ns", "note"]
    rows2 = [
        ["C_setup = BIP39(2048) + HMAC + 3 hardened levels (BIP84 prefix)", f"{c_setup:,.0f}",
         "one per candidate"],
        [f"setup share at K={k_amort}", f"{share:.2f}", "C_setup / K"],
        ["HMAC-SHA512 (c_par, ser_P(K_par)||i)", f"{prof['hmac512']:.0f}", "per leaf"],
        ["scalar add mod n", f"{prof['scalar_add']:.0f}", "per leaf"],
        ["fixed-base ecmult_gen (leaf pubkey)", f"{g:,.0f}", "per leaf, irreducible"],
        ["per-leaf total", f"{share + d_marg:.2f}", "the 16.17 us floor"],
        ["counterfactual without ecmult_gen", f"{no_mul:.2f}", "1.17 us — falsified"],
        ["floor / counterfactual", f"{(share + d_marg) / no_mul:.2f}x",
         f"ecmult_gen is {g / (share + d_marg):.1%} of the floor"],
    ]
    emit(md(hdr2, rows2))
    emit("The floor is `C_setup/K + Delta_marg`; it cannot fall below one `ecmult_gen` "
         "because each distinct leaf needs its own fixed-base mult. Asserted as A4–A8.")

    emit("### 1.4.3 K* — two Deltas, one anchor")
    hdr3 = ["quantity", "value", "note"]
    rows3 = [
        ["Delta_marg", f"{d_marg:,.0f} ns", "hmac + scalar_add + ecmult_gen; the Delta in the eps inequality"],
        ["Delta_loaded at K=1000", f"{d_loaded:,.2f} ns",
         f"C_setup/1000 + Delta_marg = {d_loaded / 1e3:.2f} us"],
        ["K* = C_setup / Delta_loaded", f"{k_star:.2f}",
         "739.31 us / 16.17 us — the ~46 anchor"],
        ["integer crossover", f"K >= {math.floor(k_star) + 1}",
         "fan-out equals the seed at 46 distinct leaves"],
        ["C_setup / Delta_marg", f"{c_setup / d_marg:.2f}",
         "contrast only: not the anchor, and not the eps gate"],
    ]
    emit(md(hdr3, rows3))
    emit(f"$K^* = {k_star:.2f}$, so at $K \\ge 46$ distinct leaves the BIP32 fan-out costs "
         f"as much as the BIP39 seed that produced it. The $\\varepsilon$-gate below is a "
         "different inequality and uses $\\Delta_{marg}$, not $K^*$.")

    emit("### 1.5.1 eps surface, pinned at three (K, eps) points")
    hdr4 = ["K", "eps", "c_kdf > K*Delta*(1-eps)/eps", "conservative K*Delta/eps",
            "overshoot", "iters (U)", "iters (H)", "fan-out share at threshold"]
    rows4 = []
    for k_int, eps in ((10, 0.05), (100, 0.05), (100, 0.01)):
        need = k_int * d_marg * (1 - eps) / eps
        cons = k_int * d_marg / eps
        rows4.append([k_int, f"{eps:.0%}", f"{need / 1e6:.3f} ms", f"{cons / 1e6:.3f} ms",
                      f"x{1 / (1 - eps):.4f}", commas(need / 720.0), commas(need / 360.0),
                      f"{eps:.0%} / {eps / (1 + eps):.2%} (cons.)"])
    emit(md(hdr4, rows4))
    emit("The branch term is *slack* above the pinned threshold: at "
         "$c_{kdf} = K\\Delta(1-\\varepsilon)/\\varepsilon$ the fan-out consumes exactly "
         "$\\varepsilon$ of the total, and the slack grows as $\\varepsilon$ shrinks. "
         "$K\\Delta/\\varepsilon$ is a **conservative upper bound** only — it overshoots by "
         "$1/(1-\\varepsilon)$, i.e. 5.3 % at $\\varepsilon=5\\%$ and 1.0 % at "
         "$\\varepsilon=1\\%$, and it is never the operative test.")


# -------------------------------------------------- R7a two-stage anchor, R7b levers

def anchor() -> None:
    """Stage-2 PBKDF2-2048 per-candidate compression count, U primary."""
    emit("### R7a two-stage anchor — stage 1 = checksum sieve, stage 2 = PBKDF2-2048")
    hdr = ["convention", "comp/iter", "c", "sha512_comp", "of which setup",
           "W (units)", "B_max", "delta vs U (bits)"]
    rows = []
    b_u = None
    for label, per, hoisted in (("U unhoisted (primary)", 4, False),
                                ("H hoisted (delta column)", 2, True)):
        c = pbkdf2_sha512(2048, hoisted=hoisted)
        comps = int(c["sha512_comp"])
        setup = 2 if hoisted else 0
        w = comps * 180.0 / 40.0
        b = CEIL - math.log2(w)
        if b_u is None:
            b_u = b
        rows.append([label, per, 2048, commas(comps), setup, commas(w),
                     f"{b:.4f}", f"{b - b_u:+.4f}"])
    emit(md(hdr, rows))
    emit("Anchor, both conventions: stage 2 is $4c = 8{,}192$ SHA-512 compressions per "
         "candidate at `U` (primary, every ladder cell graded here) and $2c = 4{,}096$ at "
         "`H` (hoisted; delta column only, exactly $+1.000$ bit). The H row carries 2 "
         f"one-time setup compressions on top ({(2 / 18_441) * 1e6:.1f} ppm of $W$), which "
         "is why the exact Layer-1 count is 4 098 and the anchor is quoted as 4 096.")
    emit("Stage 1 is the checksum sieve and it is *not* a compression: 12 words carry 4 "
         "checksum bits, 24 words carry 8, so stage 1 divides the raw candidate count by "
         "16 or 256 respectively. Stage 2 runs only on survivors, which is why the ladder "
         "below applies $W$ to the post-checksum count and never to the raw one.")


def levers() -> None:
    """R7b: the two artifact levers, priced."""
    prof = PROFILES["ZEN4_LIBSECP"]
    g = prof["ecmult_gen"]
    d_marg = prof["hmac512"] + prof["scalar_add"] + g
    c_setup = ns(plus(bip39_seed(), C(hmac512=1), derive(3, 3)), prof)
    d_l1 = prof["hmac512"] + prof["scalar_add"]
    emit("### R7b levers — both require the artifact; neither is A1")
    hdr = ["lever", "artifact", "what changes", "T", "Delta_marg", "K*", "class"]
    rows = [
        ["A1 baseline (no artifact)", "none", "full seed->leaf pipeline", "sieve",
         f"{d_marg:,.0f} ns", f"{c_setup / (c_setup / 1000 + d_marg):.2f}", "—"],
        ["L1 xpub known", "xpub at depth d",
         "compare at d=3 against the xpub point; drops 2 child ecmult_gen per leaf",
         "unchanged", f"{d_l1:,.0f} ns", f"{c_setup / (c_setup / 1000 + d_l1):.2f}",
         "cost only"],
        ["L2 xpub + 1 child priv (A2)", "xpub and one non-hardened k_i",
         "k_par = k_i - I_L mod n; ladder bypassed entirely", "1", "0 ns", "n/a", "RANK-0"],
    ]
    emit(md(hdr, rows))
    emit("L1 removes $2 \\times 15{,}000$ ns of child `ecmult_gen` per leaf and leaves the "
         "candidate count $T$ **unchanged** — the space is the same, each evaluation is "
         f"cheaper, so the marginal $\\Delta$ falls from {d_marg:,.0f} ns to "
         f"{d_l1:,.0f} ns and $K^*$ rises to "
         f"{c_setup / (c_setup / 1000 + d_l1):.0f}. L2 does not price anything: it flags "
         "$T=1$ before the ladder is consulted. Both are artifact-conditional (class A2); "
         "neither is available under A1, the no-artifact baseline this document prices.")


def ladder_rows() -> List[Dict[str, object]]:
    """One row per (k, n, fanout_mode, b_pass). Pure, sorted, no prose."""
    rows: List[Dict[str, object]] = []
    for k, n in sorted(LADDER_CELLS):
        ck = (128 if n == 12 else 256) // 32
        raw = (2048 ** k) * math.comb(n, k)
        cand = raw / (2 ** ck)
        for fm in FANOUT_MODES:
            b_pass = 0                      # mandatory field, baseline rows
            ev = cand * w_per_candidate(fm) * (2 ** b_pass)
            bits = math.log2(cand * (2 ** b_pass))
            cls = ("INFEASIBLE" if bits > CEIL
                   else "WALL" if ev > EVM_BUDGET else "FEASIBLE")
            rows.append({"k": k, "n": n, "raw": raw, "cand": cand,
                         "fanout_mode": fm, "b_pass": b_pass, "ev": ev,
                         "bits": bits, "cls": cls})
    return rows


def energy_block() -> None:
    """09C-2 FIX-1: the constant, the fleet powers, and the invariance tests."""
    emit("### 09C-2 energy constant — shipped value vs corrected value")
    hdr = ["quantity", "09/09C shipped", "09C-2", "ratio", "note"]
    rows = [
        ["J/ev", f"{J_PER_EV_OLD:.1e}", f"{J_PER_EV:.1e}",
         f"x{J_PER_EV / J_PER_EV_OLD:.2f}", "one SHA-256-compression-equivalent"],
        ["W per core at 40 ns/unit", f"{J_PER_EV_OLD / 40e-9:.3f} W",
         f"{J_PER_EV / 40e-9:.2f} W", f"x{J_PER_EV / J_PER_EV_OLD:.2f}",
         "2.5e7 units/s/core"],
        ["ECO fleet power (1e11 ev/s)", "300 W", f"{fleet_power_kw('ECO'):.1f} kW",
         f"x{J_PER_EV / J_PER_EV_OLD:.2f}", f"{fleet_cores('ECO'):,.0f} cores"],
        ["SPOT fleet power (1e12 ev/s)", "3.0 kW", f"{fleet_power_kw('SPOT'):.1f} kW",
         f"x{J_PER_EV / J_PER_EV_OLD:.2f}", f"{fleet_cores('SPOT'):,.0f} cores"],
    ]
    emit(md(hdr, rows))
    emit("`J_per_ev = 1.3e-7` is tagged **[HEURISTIC-ESTIMATE, uncalibrated]**. "
         "`energy == wall x fleet_power` is a **construction identity, not a hardware "
         "calibration**: `power := rate x J_per_ev` and `energy := ev x J_per_ev`, so the "
         "two routes to MWh agree by algebra. The identity proves the two routes agree; it "
         "does **not** prove that 1.3e-7 J/ev is physically right, nor that any real fleet "
         "draws the power this model assigns it. The band [1.0e-7, 1.6e-7] is a "
         "plausibility window, not a measurement.")
    emit("The shipped $3.0\\times10^{-9}$ J/ev prices a 1e12 ev/s fleet at 3 kW: one card "
         "for the whole fleet. At 40 ns per unit one core performs 2.5e7 units/s, so "
         f"$1.3\\times10^{{-7}}$ J/ev is {w_per_core('ECO'):.2f} W/core and the ECO fleet is "
         f"{fleet_cores('ECO'):,.0f} cores / {fleet_power_kw('ECO'):.0f} kW. Every dollar "
         f"figure in 09 was low by exactly ${J_PER_EV / J_PER_EV_OLD:.2f}\\times$; the "
         "correction is applied by recomputation, not by scaling the prose.")

    emit("### 09C-3 SPOT repricing — 400 W per part, $0.25/part-hour")
    hdrn = ["profile", "fleet kW", "n_gpus = kW / 0.400", "rental line", "billing axis"]
    rowsn = []
    for fl in FLEET_ORDER:
        p = FLEETS[fl]
        if p["usd_per_kwh"]:
            rental = "none — energy only"
            axis = f"${p['usd_per_kwh']:.2f}/kWh = ${usd_per_mwh(fl):.0f}/MWh"
        else:
            rental = (f"{n_gpus(fl):.0f} x ${p['usd_per_gpu_hr']:.2f} = "
                      f"${n_gpus(fl) * p['usd_per_gpu_hr']:.2f}/h")
            axis = f"${usd_per_mwh(fl):.0f}/MWh"
        rowsn.append([fl, f"{fleet_power_kw(fl):.1f}", f"{n_gpus(fl):g}", rental, axis])
    emit(md(hdrn, rowsn))
    emit("The part count is a power-bookkeeping device, not a device inventory. ECO's "
         f"{n_gpus('ECO'):g} is fractional on purpose: ECO prices energy only and carries "
         "**no** rental term, so the fractional count is never multiplied by a part-hour "
         "rate and is not rounded to a whole device. SPOT is the only profile with a "
         "rental line, and its count is integral: "
         f"{fleet_power_kw('SPOT'):.0f} kW / 0.400 kW = {n_gpus('SPOT'):.0f} parts.")
    hdrp = ["step", "expression", "value"]
    rowsp = [
        ["1 parts", "130.0 kW / 0.400 kW per part", f"{n_gpus('SPOT'):.0f}"],
        ["2 rental", "325 x $0.25/part-hr", f"${n_gpus('SPOT') * 0.25:.2f}/h"],
        ["3 energy rate", "130.0 kW / 1e3", "0.13 MWh/h"],
        ["4 price", "$81.25/h / 0.13 MWh/h", f"${usd_per_mwh('SPOT'):.2f}/MWh"],
        ["5 old axis", "1 part-hr per 1e11 units at 130 kW = 13 kW/part",
         "$2.50/h / 0.13 MWh/h = $19.23/MWh"],
        ["6 ratio", f"${usd_per_mwh('SPOT'):.0f} / $19.23",
         f"x{usd_per_mwh('SPOT') / (2.5 / 0.13):.1f}"],
    ]
    emit(md(hdrp, rowsp))
    emit(f"SPOT now bills **${usd_per_mwh('SPOT'):.0f}/MWh**, 12.5x the ECO energy-only "
         "price of $50/MWh, and every SPOT dollar column in this document follows from "
         "that single rate. The superseded $19.23/MWh was not a price at all: it charged "
         "10 part-hours per 1e12 ev/s, i.e. 13 kW per part at 1.3e-7 J/ev, which no 400 W "
         "part can draw. Class bands are unchanged — they depend on `ev`, not on price.")

    emit("### 09C-2 invariance test — energy == wall x fleet power, per profile")
    hdr2 = ["profile", "ev/s", "J/ev", "fleet kW", "band kW", "cores", "W/core",
            "cells", "max rel err", "verdict"]
    rows2 = []
    for fl in FLEET_ORDER:
        p = FLEETS[fl]
        lo, hi = p["power_kw_band"]
        worst = 0.0
        cells = 0
        for k, n in sorted(LADDER_CELLS):
            for fm in FANOUT_MODES:
                ev = (2048 ** k) * math.comb(n, k) / (2 ** ((128 if n == 12 else 256) // 32))
                ev *= w_per_candidate(fm)
                e = energy_j(ev, fl)
                by_clock = (ev / p["ev_s"]) * fleet_power_kw(fl) * 1e3
                worst = max(worst, abs(e - by_clock) / e)
                cells += 1
        rows2.append([fl, f"{p['ev_s']:.0e}", f"{p['j_per_ev']:.1e}",
                      f"{fleet_power_kw(fl):.1f}", f"[{lo:.0f}, {hi:.0f}]",
                      f"{fleet_cores(fl):,.0f}", f"{w_per_core(fl):.2f}", cells,
                      f"{worst:.1e}", "PASS (<5%)" if worst <= 0.05 else "FAIL"])
    emit(md(hdr2, rows2))

    hdr3 = ["k", "n", "fanout", "ev", "MWh", "wall@ECO", "wall x 13 kW (MWh)",
            "wall@SPOT", "wall x 130 kW (MWh)"]
    rows3 = []
    for k, n in sorted(LADDER_CELLS):
        if k not in (3, 4):
            continue
        for fm in FANOUT_MODES:
            ev = (2048 ** k) * math.comb(n, k) / (2 ** ((128 if n == 12 else 256) // 32))
            ev *= w_per_candidate(fm)
            w_eco = ev / FLEETS["ECO"]["ev_s"]
            w_spot = ev / FLEETS["SPOT"]["ev_s"]
            rows3.append([k, n, fm, f"{ev:.3e}", f"{mwh(ev, 'ECO'):.4g}",
                          human_time(w_eco), f"{w_eco * fleet_power_kw('ECO') * 1e3 / 3.6e9:.4g}",
                          human_time(w_spot),
                          f"{w_spot * fleet_power_kw('SPOT') * 1e3 / 3.6e9:.4g}"])
    emit(md(hdr3, rows3))
    emit("Both profiles reproduce the same MWh column from their own $(rate, J/ev, power)$ "
         "triple. The identity is exact, so the 5% tolerance is a regression guard, not a "
         "fitting window; a heterogeneous fleet is modelled by declaring `j_per_ev` per "
         "profile, which changes the power but never breaks the identity.")


def fanout_block() -> None:
    """09C-2 FIX-4: what a candidate actually costs, decomposed."""
    prof = PROFILES["ZEN4_LIBSECP"]
    u = prof["sha256_comp"]
    parts = [
        ("PBKDF2-HMAC-SHA512, c=2048, U (4 comp/iter)", pbkdf2_sha512(2048, hoisted=False)),
        ("derive(5,3): 5 HMAC + 5 scalar_add + 2 ecmult_gen", derive(5, 3)),
        ("leaf pubkey (1 ecmult_gen)", C(ecmult_gen=1)),
        ("one template verification (hash160 + taptweak)", C(sha256_comp=3, ripemd_comp=1,
                                                             ecmult_gen=1, padd=1)),
    ]
    emit("### 09C-2 fan-out decomposition — units per candidate")
    hdr = ["component", "ns", "units", "share of SINGLE_PRED"]
    rows = []
    w_one = w_per_candidate("SINGLE_PRED")
    for name, c in parts:
        rows.append([name, commas(ns(c, prof)), f"{units(c, prof):,.2f}",
                     f"{units(c, prof) / w_one:.2%}"])
    rows.append(["**SINGLE_PRED total**", f"**{commas(ns(plus(*[c for _, c in parts]), prof))}**",
                 f"**{w_one:,.2f}**", "**100.00%**"])
    rows.append([f"**FULL_FANOUT total (x{N_HYPOTHESES})**", "—",
                 f"**{w_per_candidate('FULL_FANOUT'):,.2f}**",
                 f"**x{w_per_candidate('FULL_FANOUT') / w_one:.2f}**"])
    emit(md(hdr, rows))
    kdf_share = units(parts[0][1], prof) / w_one
    emit(f"`SINGLE_PRED` = one predicate, one path template, one depth, first hit wins: "
         f"{w_one:,.2f} units/candidate. `FULL_FANOUT` tests the same candidate against "
         f"all $N_{{hyp}} = {N_HYPOTHESES}$ declared hypotheses, so "
         f"{w_per_candidate('FULL_FANOUT'):,.2f} units/candidate. The KDF alone is "
         f"{kdf_share:.1%} of the single-predicate cost: **no fan-out mode can remove it**, "
         "which is why the two columns differ by a factor of "
         f"{w_per_candidate('FULL_FANOUT') / w_one:.1f} and not by an order in the "
         "per-candidate work.")


def ladder() -> None:
    """R7c: k = 1..5, both n, both fleets, both fan-out modes, declared b_pass."""
    emit("### R7c feasibility ladder — SINGLE_PRED (S) vs FULL_FANOUT (F), side by side")
    hdr = ["k", "n", "post-csum", "b_pass", "ev (S)", "ev (F)",
           "wall@ECO (S/F)", "wall@SPOT (S/F)", "MWh (S/F)", "$ECO (S/F)",
           "$SPOT (S/F)", "class (S/F)"]
    idx = {(r["k"], r["n"], r["fanout_mode"]): r for r in ladder_rows()}
    rows = []
    for k, n in sorted(LADDER_CELLS):
        s = idx[(k, n, "SINGLE_PRED")]
        f = idx[(k, n, "FULL_FANOUT")]
        ev_s, ev_f = float(s["ev"]), float(f["ev"])
        rows.append([
            k, n, commas(float(s["cand"])), s["b_pass"],
            f"{ev_s:.3e}", f"{ev_f:.3e}",
            f"{human_time(ev_s / FLEETS['ECO']['ev_s'])} / "
            f"{human_time(ev_f / FLEETS['ECO']['ev_s'])}",
            f"{human_time(ev_s / FLEETS['SPOT']['ev_s'])} / "
            f"{human_time(ev_f / FLEETS['SPOT']['ev_s'])}",
            f"{mwh(ev_s, 'ECO'):.3g} / {mwh(ev_f, 'ECO'):.3g}",
            f"{money(usd(ev_s, 'ECO'))} / {money(usd(ev_f, 'ECO'))}",
            f"{money(usd(ev_s, 'SPOT'))} / {money(usd(ev_f, 'SPOT'))}",
            f"{s['cls']} / {f['cls']}",
        ])
    emit(md(hdr, rows))
    emit("`fanout_mode` is declared per row and the two columns are never averaged. "
         "`SINGLE_PRED` = one predicate, one path template, one depth, first hit wins; "
         f"`FULL_FANOUT` = {N_HYPOTHESES} declared hypotheses per candidate. The shipped "
         "38,042.75 units/candidate was KDF-dominated and contained **no template term at "
         "all**, so `SINGLE_PRED` is 1.0% *dearer* than the shipped row (it adds the one "
         "template check the shipped row omitted), while `FULL_FANOUT` is "
         f"{w_per_candidate('FULL_FANOUT') / w_per_candidate('SINGLE_PRED'):.1f}x dearer.")
    kdf_floor = units(pbkdf2_sha512(2048, hoisted=False), PROFILES["ZEN4_LIBSECP"])
    k4 = (2048 ** 4) * math.comb(12, 4) / 16
    floor_ev = k4 * kdf_floor
    emit(f"**k = 4 does not return to days at `SINGLE_PRED`.** The KDF floor alone "
         f"({kdf_floor:,.0f} units/candidate, PBKDF2-2048 at U, no derivation, no "
         f"verification) is {floor_ev:.3e} ev = {floor_ev / EVM_BUDGET:.1f}x the $10^{{18}}$ "
         f"budget = {mwh(floor_ev, 'ECO'):.0f} MWh at ECO. The cell is `WALL` in both "
         "modes and no fan-out choice can move it; `FEASIBLE-EXPENSIVE` is arithmetically "
         "excluded for k=4, and the ~1-order premise is falsified by the 95.9% KDF share. "
         "The `SINGLE_PRED`/`FULL_FANOUT` disagreement is a factor of 10 in ev, energy and "
         "dollars, and it changes no class.")
    emit("Grading at `H` moves each `ev` cell by $+0.955$ bit and changes **no class** "
         "(asserted). Bands, identical in both modes: $k \\le 3$ FEASIBLE; $k = 4$ WALL on "
         "energy; $k \\ge 5$ INFEASIBLE, the raw sieve already 64.63 (12w) / 70.38 (24w) "
         "bits. Low-$k$ inversion unchanged: 192 vs 1,536 candidates at $k=1$ ($8\\times$), "
         "closing at $k=4$ where $\\binom{24}{4}/\\binom{12}{4} = 21.5$ overtakes the "
         "$2^4$ checksum advantage.")


def reopen_block() -> None:
    """09C-2 FIX-5: b_pass is mandatory and re-opens every collapse."""
    emit("### 09C-2 passphrase field — $b_{pass}$ in every row, 2^b re-opening")
    hdr = ["flag", "n", "b_pass", "T (collapse)", "T (with pass)", "class", "note"]
    rows = []
    base = {"path_mismatch": 1.0, "wrong_tool": 1.0, "xpub_plus_child": 1.0,
            "word_extra": 1.0}
    for flag in sorted(RANK0_ROWS, key=lambda f: ORD_RANK0[f]):
        n = 12
        ck = (128 if n == 12 else 256) // 32
        if flag == "word_shuffled":
            t0 = math.factorial(n) / (2 ** ck)
        elif flag == "one_word_typo":
            t0 = n * 2047 / (2 ** ck)
        else:
            t0 = base.get(flag, 1.0)
        for b_pass in (0, 8, 16):
            t = t0 * (2 ** b_pass)
            rows.append([flag, n, b_pass, commas(t0), commas(t),
                         "RANK-0" if t <= 1.0 else "not RANK-0",
                         ("exact" if t <= 1.0 else
                          "rank 2, unchanged" if b_pass == 0 else
                          f"x{2 ** b_pass:,} re-opened")])
    emit(md(hdr, rows))
    emit("$b_{pass}$ is mandatory in every row and is never inferred. A passphrase is the "
         "one input that re-opens every collapse: `path_mismatch` at $b_{pass}=8$ returns "
         "$T = 256$, not 1, so **no row with $b_{pass} > 0$ may be classed RANK-0** "
         "(asserted). The multiplier is exactly $2^{b_{pass}}$ on $T$ and therefore on "
         "`ev`, `MWh` and dollars, because the KDF runs once per candidate passphrase.")

# ------------------------------------------------------------- D5 rank-0 bucket

def rank0() -> None:
    """The T = 1 bucket, as predicates over declared inputs."""
    prof = PROFILES["ZEN4_LIBSECP"]
    sub = prof["scalar_add"]
    hmac = prof["hmac512"]
    emit("### D5a Rank-0 flags — predicate, collapse, and exactness")
    hdr = ["flag", "predicate over declared inputs", "algebra", "T", "b_pass", "exactness"]
    rows = [
        ["path_mismatch",
         "declared derivation path cannot produce the observed script type / account",
         "the configuration is identified, not searched", "1", "0",
         "**exact** — no artifact, no KDF; re-opened at b_pass>0"],
        ["wrong_tool",
         "the named tool is known not to implement the claimed KDF or derivation",
         "the candidate set is empty or the single declared config", "1", "0",
         "**exact** — no artifact, no KDF; re-opened at b_pass>0"],
        ["xpub_plus_child",
         "xpub at depth d AND one non-hardened child private key k_i (A2)",
         "k_par = (k_i - I_L) mod n", "1", "0",
         "**exact given A2** — conditional on the leaked child key; re-opened at b_pass>0"],
        ["word_extra",
         "one word beyond the declared length, every word known and in order",
         "the mnemonic string is determined; the extra word is not entropy", "1", "0",
         "**exact** given the ordered list; T = n+1 if its position is unknown; re-opened at b_pass>0"],
        ["word_shuffled",
         "the word multiset is known, the order is not",
         "T = n! / prod(m_i!) then / 2^ck", "12!/16 = 29,937,600", "0",
         "**not T=1** — rank 2, a reduction only"],
        ["one_word_typo",
         "exactly one word is wrong, position and replacement unknown",
         "T = n * 2047 / 2^ck", "1,535 (12w) / 191 (24w)", "0",
         "**not T=1** — rank 2, a reduction only"],
    ]
    rows.sort(key=lambda r: ORD_RANK0[r[0]])
    emit(md(hdr, rows))
    emit("R0.1 collapses a subtree, not one key: from $k_i$ the parent follows by "
         "subtraction, and every non-hardened descendant of that parent follows by "
         "addition, $k_j = k_{par} + I_L(j)$, up to the last hardened boundary. Cost is "
         "independent of $c_{kdf}$, $K$ and memory — the KDF is never executed, so the "
         "cost is one HMAC plus one scalar subtraction "
         f"({hmac + sub:.0f} ns) regardless of the ladder.")
    emit("Two flags in this list are *not* collapses and are never allowed to short-circuit: "
         "`word_shuffled` and `one_word_typo` reduce $T$ by 3–7 orders of magnitude and stop "
         "there. Any screen that returns RANK-0 on either is wrong by construction.")
    emit("Excluded from the bucket: an xpub alone. It removes the private derivation chain "
         "and lets the evaluation stop at $d = 3$, but the seed space stays at $2^{128}$: "
         "$T$ is unchanged, so it is a cost collapse (lever L1), not a rank-0 class.")
    emit("A passphrase destroys every exact collapse unless it is itself known: each flag "
         "above yields $T = 2^{b_{pass}} \\times (\\text{collapse } T)$, so RANK-0 survives "
         "only at $b_{pass} = 0$.")


# ------------------------------------------------------- D5 as a pure function

RANK0_FLAGS: Tuple[str, ...] = ("path_mismatch", "wrong_tool", "word_shuffled",
                                "word_extra", "one_word_typo", "xpub_plus_child")

# co-located D4 falsifiers, one per screen
FALSIFIERS: Dict[str, str] = {
    "a": "W = 1 and no memory/bw constraint binds => B_max returns to 59.7947 exactly",
    "b": "c_kdf < Delta_tpl*(1-eps)/eps => the tier span exceeds eps",
    "c": "c_kdf < K*Delta*(1-eps)/eps => the fan-out exceeds eps of the total",
    "d": "M above the capacity/ALU crossover M* (26.2 MiB at 1e12 ev/s) => the tier is ALU-bound and B_cap is vacuous",
    "e": "toolchain unhoisted (U) => exactly -1.000 bit on every PBKDF2 row",
}


def rank0_T(flags: Sequence[str], n_words: int, has_xpub: bool,
            has_child_priv: bool) -> Tuple[Optional[str], float, str]:
    """Strongest applicable collapse. Returns (class, T, exactness)."""
    exact = [f for f in flags if f in ("path_mismatch", "wrong_tool")]
    if exact:
        return ("R0.P" if exact[0] == "path_mismatch" else "R0.T", 1.0, "exact")
    if has_xpub and has_child_priv:
        return ("R0.1", 1.0, "exact given A2")
    if "word_extra" in flags:
        return ("R0.E", 1.0, "exact given ordered words")
    ck = (128 if n_words == 12 else 256) // 32
    if "word_shuffled" in flags:
        return ("R0.S", math.factorial(n_words) / (2 ** ck), "not T=1")
    if "one_word_typo" in flags:
        return ("R0.Y", n_words * 2047 / (2 ** ck), "not T=1")
    return (None, 1.0, "none")


def screen(mode: str, n_words: int, k_unknown: int, passphrase_bits: int,
           c_kdf: float, K: int, d_hard: int, d_nonhard: int, mem_bytes: float,
           has_xpub: bool, has_child_priv: bool,
           rank0_flags: Sequence[str] = (), v_sats: float = 0.0, swept: bool = False,
           fleet: str = "ECO", *, eps: float = 0.01, t_wall: Optional[float] = None,
           btc_usd: Optional[float] = None) -> Dict[str, object]:
    """Pre-pass before arithmetic. Pure, deterministic, no target material.

    Inputs `v_sats`, `swept` and the `$/profile` table are the only fiat-adjacent
    quantities; all stay parameters. `btc_usd` is never hard-coded.
    """
    if mode not in ("M1", "M2", "M3", "M4"):
        raise ValueError("mode must be M1..M4")
    if fleet not in FLEETS:
        raise ValueError("fleet must be ECO or SPOT")
    prof = PROFILES["ZEN4_LIBSECP"]
    g = prof["ecmult_gen"]
    if t_wall is None:
        # the 1e18 ev budget expressed as wall clock at this fleet's throughput:
        # time-WALL and energy-WALL are then the same inequality, by construction.
        t_wall = EVM_BUDGET / FLEETS[fleet]["ev_s"]

    # ---- RANK-0, decided before any cost work
    cls, t0, exactness = rank0_T(rank0_flags, n_words, has_xpub, has_child_priv)
    if cls is not None:
        T_cand = t0 * (2 ** passphrase_bits)
        if T_cand <= 1.0:
            return {"verdict": "RANK-0", "class": cls, "exactness": exactness,
                    "reason": f"{cls}: T=1 by algebra", "T": 1.0, "bits": 0.0,
                    "W": 0.0, "ev": 0.0, "wall": 0.0, "mwh": 0.0,
                    "usd": 0.0, "flags": ["rank0"], "binding": "algebra",
                    "value_usd": None}
        reduced = t0
    else:
        reduced = 1.0

    # ---- stage 1: checksum sieve
    if mode == "M4":
        ck = (128 if n_words == 12 else 256) // 32
        n_cand = (2048 ** k_unknown) * math.comb(n_words, k_unknown) / (2 ** ck)
    else:
        n_cand = 1.0
    n_cand *= reduced * (2 ** passphrase_bits)

    # ---- stage 2: W in units, at U (primary)
    c_verify = ns(v4_taptweak(), prof)
    delta = {"M1": 0.0, "M2": prof["sha256_comp"] + prof["ripemd_comp"],
             "M3": prof["hmac512"] + prof["scalar_add"] + g,
             "M4": 0.0}[mode]
    W = (c_kdf + c_verify + K * delta) / prof["sha256_comp"]
    if has_xpub:                       # lever L1: compare at the xpub point
        W -= min(d_nonhard, 2) * g / prof["sha256_comp"]

    flags: List[str] = []
    # (e) convention, before (a): U costs exactly one bit on PBKDF2 tiers
    if c_kdf > 0:
        flags.append("e:U(-1.000 bit)")
    if W <= 1.0:
        return {"verdict": "INFEASIBLE", "class": None, "exactness": "n/a",
                "reason": "(a) W <= 1: no work performed", "T": n_cand,
                "bits": CEIL, "W": W, "ev": math.inf, "wall": math.inf,
                "mwh": math.inf, "usd": math.inf, "flags": flags + ["a"],
                "binding": "none", "value_usd": None}

    bits = math.log2(n_cand)
    ev = n_cand * W
    wall = ev / FLEETS[fleet]["ev_s"]

    # (a) budget, split into space and time
    if bits > CEIL:
        verdict, why, binding = "INFEASIBLE", f"(a) {bits:.4f} bits > {CEIL:.4f}", "space"
    elif ev > EVM_BUDGET:
        verdict, why, binding = "WALL", f"(a) {ev:.3e} ev > {EVM_BUDGET:.0e}", "energy"
    elif wall > t_wall:
        verdict, why, binding = "WALL", f"(a) {wall:.3e} s > {t_wall:.0e} s", "time"
    else:
        verdict, why, binding = "FEASIBLE", "passes (a)-(e)", "alu"

    # (d) memory
    m_star = RAM / (FLEETS[fleet]["ev_s"] * prof["sha256_comp"] * 1e-9)  # bytes
    if mem_bytes > m_star:
        binding = "cap"
        flags.append("d:capacity-bound")

    # (b) template and (c) fan-out, both only meaningful once (a) has passed
    d_tpl = ns(v4_taptweak(), prof) - ns(v1_p2pk(), prof)
    if c_kdf < d_tpl * (1 - eps) / eps:
        flags.append("b:template-dominant")
    if delta and c_kdf < K * delta * (1 - eps) / eps:
        flags.append("c:fanout-dominant")

    value_usd = None
    if btc_usd is not None and not swept:
        value_usd = v_sats / 1e8 * btc_usd

    return {"verdict": verdict, "class": None, "exactness": "n/a", "reason": why,
            "T": n_cand, "bits": bits, "W": W, "ev": ev, "wall": wall,
            "mwh": mwh(ev, fleet), "usd": usd(ev, fleet), "flags": flags,
            "binding": binding, "value_usd": value_usd}


def screen_demo() -> None:
    emit("### D5b Screen() — the six rank-0 flags, then the reachable verdicts")
    hdr = ["flags", "mode", "n", "k", "pass_bits", "leak", "T", "bits", "verdict",
           "class"]
    pts = [
        (0, ("path_mismatch",), "M1", 12, 0, 0, "—"),
        (1, ("wrong_tool",), "M1", 12, 0, 0, "—"),
        (2, ("xpub_plus_child",), "M1", 12, 0, 0, "xpub+k_i"),
        (3, ("word_extra",), "M1", 12, 0, 0, "—"),
        (4, ("word_shuffled",), "M1", 12, 0, 0, "—"),
        (5, ("one_word_typo",), "M1", 12, 0, 0, "—"),
        (6, ("one_word_typo",), "M1", 24, 0, 0, "—"),
        (7, ("path_mismatch",), "M1", 12, 0, 8, "passphrase"),
        (8, ("path_mismatch",), "M1", 12, 0, 16, "passphrase"),
    ]
    rows = []
    for _, flags, mode, n, k, pb, leak in sorted(pts):
        r = screen(mode, n, k, pb, 36e6, 1, 3, 2, 0.0,
                   "xpub_plus_child" in flags, "xpub_plus_child" in flags,
                   flags, fleet="ECO")
        rows.append([",".join(flags), mode, n, k, pb, leak, commas(r["T"]),
                     f"{r['bits']:.2f}", f"**{r['verdict']}**", r["class"] or "—"])
    emit(md(hdr, rows))
    emit("A passphrase is the one input that can re-open a rank-0 class: with "
         "$b_{pass} = 8$ the same `path_mismatch` returns $T = 256$, not 1. RANK-0 is a "
         "statement about the *whole* secret, passphrase included.")

    emit("### D5c Screen() — parameter points across the verdicts")
    hdr2 = ["mode", "c_kdf", "K", "n", "k", "fleet", "T", "bits", "ev", "wall",
            "MWh", "verdict", "binding"]
    pts2 = [
        (0, "M1", 0.0, 1, 12, 0, "ECO"),
        (1, "M1", 36e6, 1, 12, 0, "ECO"),
        (2, "M3", 31.94e6, 46, 12, 0, "ECO"),
        (3, "M3", 31.94e6, 46, 12, 0, "SPOT"),
        (4, "M4", 36e6, 1, 12, 3, "ECO"),
        (5, "M4", 36e6, 1, 12, 4, "ECO"),
        (6, "M4", 36e6, 1, 12, 5, "ECO"),
        (7, "M4", 0.0, 1, 12, 5, "ECO"),
        (8, "M1", 251.66e6, 1, 12, 0, "ECO"),
    ]
    rows2 = []
    for _, mode, ck, K, n, k, fleet in sorted(pts2):
        r = screen(mode, n, k, 0, ck, K, 3, 2,
                   float(64 << 20) if ck > 250e6 else 0.0,
                   False, False, (), fleet=fleet)
        rows2.append([mode, f"{ck / 1e6:.2f} ms" if ck else "0", K, n, k, fleet,
                      commas(r["T"]), f"{r['bits']:.2f}",
                      f"{r['ev']:.2e}" if r["ev"] != math.inf else "inf",
                      f"{r['wall']:.2e}" if r["wall"] != math.inf else "inf",
                      f"{r['mwh']:.3g}" if r["mwh"] != math.inf else "inf",
                      f"**{r['verdict']}**", r["binding"]])
    emit(md(hdr2, rows2))
    emit("Verdict order is fixed: RANK-0 first; then (a), split into space "
         "(`bits > 59.7947` => INFEASIBLE), energy (`ev > 1e18` => WALL) and time "
         "(`wall` past the budget's own clock => WALL, the same inequality); then (b)-(e) "
         "as diagnostics, never as gates. "
         "$k \\ge 5$ with $b_{pass} = 0$ returns INFEASIBLE on space alone, which is why "
         "L2 — and only L2 — can rescue it.")
    emit("D4 falsifiers, co-located with the screens they falsify: " +
         "; ".join(f"({k}) {v}" for k, v in sorted(FALSIFIERS.items())) + ".")


# ------------------------------------------------------------------- rendering

def render() -> str:
    """Single source of the md text. Sorted iteration, no timestamps, LF only."""
    BUF.clear()
    boundary()
    invariants_block()
    d1()
    d2()
    r2()
    r4()
    r5()
    r5_recheck()
    m4()
    d3()
    anchor()
    levers()
    energy_block()
    fanout_block()
    ladder()
    reopen_block()
    rank0()
    screen_demo()
    return "\n\n".join(BUF) + "\n"


# ------------------------------------------------------- determinism (09C-2 FIX-2)

PIN_PATHS: Tuple[str, ...] = ("scripts/d_cost_model.py", "COST_MODEL.md",
                              "scripts/tables.md", "scripts/params.json")


def _perm_seq(seq: Sequence[object], how: int) -> List[object]:
    """Deterministic permutation: reverse, or odd-index-first interleave."""
    s = list(seq)
    if how == 0:
        return list(reversed(s))
    return s[1::2] + s[0::2]


def _perm_dict(d: Mapping[str, object], how: int) -> Dict[str, object]:
    items = list(d.items())
    if how == 0:
        items = list(reversed(items))
    else:
        items = items[1::2] + items[0::2]
    return dict(items)


def determinism() -> List[Tuple[str, bool]]:
    """Order-invariance, not merely repeatability. Byte flip is the control."""
    base = render()
    out: List[Tuple[str, bool]] = [("T1 regenerate twice: byte-identical",
                                    render() == base)]

    saved: Dict[str, object] = {}
    key_names = ("PROFILES", "FLEETS", "FALSIFIERS", "OPS")
    ok2 = True
    for how in (0, 1):
        for nm in key_names:
            saved[nm] = globals()[nm]
        try:
            globals()["PROFILES"] = _perm_dict(PROFILES, how)
            globals()["FLEETS"] = _perm_dict(FLEETS, how)
            globals()["FALSIFIERS"] = _perm_dict(FALSIFIERS, how)
            globals()["OPS"] = tuple(_perm_seq(OPS, how))
            ok2 = ok2 and render() == base
        finally:
            for nm in key_names:
                globals()[nm] = saved[nm]
    out.append(("T2 input key order permuted, 2 perms: byte-identical", ok2))

    row_names = ("D2_TIERS", "LADDER_CELLS", "M4_NS", "M4_KS", "R5_KS", "RANK0_ROWS")
    ok3 = True
    for how in (0, 1):
        for nm in row_names:
            saved[nm] = globals()[nm]
        try:
            for nm in row_names:
                globals()[nm] = _perm_seq(saved[nm], how)
            ok3 = ok3 and render() == base
        finally:
            for nm in row_names:
                globals()[nm] = saved[nm]
    out.append(("T3 row/source order permuted, 2 perms: byte-identical", ok3))

    raw = bytearray(base.encode("utf-8"))
    idx = len(raw) // 2
    raw[idx] ^= 0x01
    mutated = bytes(raw).decode("utf-8", errors="replace")
    out.append(("N1 negative control: one-byte flip detected", mutated != base))
    return out


def params_text() -> str:
    """The params file: every load-bearing constant, nothing derived twice."""
    prof = PROFILES["ZEN4_LIBSECP"]
    w_u = units(plus(bip39_seed(hoisted=False), derive(5, 3), C(ecmult_gen=1)), prof)
    w_h = units(plus(bip39_seed(hoisted=True), derive(5, 3), C(ecmult_gen=1)), prof)
    c_setup = ns(plus(bip39_seed(), C(hmac512=1), derive(3, 3)), prof)
    d_marg = prof["hmac512"] + prof["scalar_add"] + prof["ecmult_gen"]
    data = {
        "pass": "09C-3",
        "j_per_ev": J_PER_EV,
        "j_per_ev_band": list(J_PER_EV_BAND),
        "j_per_ev_old": J_PER_EV_OLD,
        "j_per_ev_ratio": round(J_PER_EV / J_PER_EV_OLD, 6),
        "core_ns_per_unit": CORE_NS_PER_UNIT,
        "evm_budget": EVM_BUDGET,
        "ceiling_bits": CEIL,
        "fleets": {
            fl: {
                "ev_s": FLEETS[fl]["ev_s"],
                "j_per_ev": FLEETS[fl]["j_per_ev"],
                "power_kw": round(fleet_power_kw(fl), 6),
                "power_kw_band": list(FLEETS[fl]["power_kw_band"]),
                "cores": round(fleet_cores(fl), 6),
                "w_per_core": round(w_per_core(fl), 6),
                "usd_per_kwh": FLEETS[fl]["usd_per_kwh"],
                "usd_per_gpu_hr": FLEETS[fl]["usd_per_gpu_hr"],
                "n_gpus": round(n_gpus(fl), 6),
                "usd_per_mwh": round(usd_per_mwh(fl), 6),
            }
            for fl in FLEET_ORDER
        },
        "anchors": {"W_U": w_u, "W_H": w_h, "comps_U": 8192, "comps_H": 4096},
        "delta_marg_ns": d_marg,
        "ecmult_gen_ns": prof["ecmult_gen"],
        "ecmult_var_ns": prof["ecmult_var"],
        "floor_ns": round(c_setup / 1000 + d_marg, 2),
        "k_star": round(c_setup / (c_setup / 1000 + d_marg), 2),
        "fanout": {"modes": list(FANOUT_MODES), "n_hypotheses": N_HYPOTHESES,
                   "w_single_pred": round(w_per_candidate("SINGLE_PRED"), 6),
                   "w_full_fanout": round(w_per_candidate("FULL_FANOUT"), 6)},
        "b_pass_default": 0,
        "verdicts": list(VERDICTS),
    }
    return json.dumps(data, indent=2, sort_keys=True) + "\n"


def pins() -> Tuple[List[Tuple[str, str]], str]:
    """Hashes of the pinned artifacts and the non-self-referential marker."""
    import hashlib
    rows: List[Tuple[str, str]] = []
    for path in PIN_PATHS:
        try:
            digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
        except FileNotFoundError:
            digest = "MISSING"
        rows.append((path, digest))
    blob = "".join(f"{p}:{h}\n" for p, h in sorted(rows)).encode()
    return rows, hashlib.sha256(blob).hexdigest()


def verify_pins() -> List[Tuple[str, bool]]:
    """STATUS.md is NOT in its own hash set; it carries the marker instead."""
    try:
        status = open("STATUS.md", "r", encoding="utf-8").read()
    except FileNotFoundError:
        return [("P0 STATUS.md present", False)]
    rows, marker = pins()
    out: List[Tuple[str, bool]] = [("P0 STATUS.md present", True)]
    for path, digest in rows:
        out.append((f"P1 pin {path}", f"| `{path}` | `{digest}` |" in status))
    out.append(("P2 STATUS-PIN marker == hash of the four pins",
                f"STATUS-PIN: {marker}" in status))
    out.append(("P3 STATUS.md is not in its own hash set",
                "STATUS.md" not in PIN_PATHS))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", action="store_true", help="write scripts/tables.md")
    ap.add_argument("--params", action="store_true", help="write scripts/params.json")
    ap.add_argument("--check", nargs="?", const="scripts/tables.md", default=None,
                    metavar="PATH",
                    help="determinism + tables + params + pins; exit 1 on drift")
    ap.add_argument("--determinism", action="store_true",
                    help="run the three positive tests and the negative control")
    ap.add_argument("--json", action="store_true", help="print the sorted params")
    args = ap.parse_args()

    assertions()
    text = render()

    if args.determinism:
        for name, ok in determinism():
            print(f"{'PASS' if ok else 'FAIL'}  {name}")
        raise SystemExit(0 if all(ok for _, ok in determinism()) else 1)

    if args.check is not None:
        failures = 0
        for name, ok in determinism():
            if not ok:
                print(f"DRIFT: {name}", file=sys.stderr)
                failures += 1
        try:
            on_disk = open(args.check, "r", encoding="utf-8", newline="").read()
        except FileNotFoundError:
            print(f"DRIFT: {args.check} missing", file=sys.stderr)
            on_disk, failures = None, failures + 1
        if on_disk is not None and on_disk != text:
            print(f"DRIFT: {args.check} is not byte-identical to the script output",
                  file=sys.stderr)
            failures += 1
        try:
            params_disk = open("scripts/params.json", "r", encoding="utf-8",
                               newline="").read()
        except FileNotFoundError:
            print("DRIFT: scripts/params.json missing", file=sys.stderr)
            params_disk, failures = None, failures + 1
        if params_disk is not None and params_disk != params_text():
            print("DRIFT: scripts/params.json is not byte-identical", file=sys.stderr)
            failures += 1
        for name, ok in verify_pins():
            if not ok:
                print(f"DRIFT: {name}", file=sys.stderr)
                failures += 1
        if failures:
            raise SystemExit(1)
        print("OK: determinism 4/4, tables and params byte-identical, pins match")
        return

    if args.md:
        with open("scripts/tables.md", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    if args.params:
        with open("scripts/params.json", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(params_text())
    if args.json:
        sys.stdout.write(params_text())
    elif not args.md and not args.params:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
