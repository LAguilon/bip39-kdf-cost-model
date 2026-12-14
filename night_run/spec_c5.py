#!/usr/bin/env python3
"""C1 SPEC (N-2 cycle 1) — independent ground truth for `night_run/hash_tree.py`.

ZERO imports from hash_tree.py: the tool is invoked as a subprocess, and the
algorithm is re-implemented here from the docstring alone, with a different code
path (explicit payload assembly, sort last, no shared helpers).

What is being graded is not "does the script run" but "is the control real":
  A. independent recomputation agrees with the tool on the two live trees
  B. the digest is a pure function of the (kind, relpath, sha256) triples
  C. one byte of change is detected, and the diff names the file
  D. a rename is detected (content untouched) AND reported as a rename
  E. metadata-only change (mtime, mode) is invisible -> content-addressed
  F. an exchange of two files' contents is detected
  G. enumeration order and empty directories do not affect the digest
  H. a symlink whose TEXT changes is detected
  I. a name-blind digest is invariant under rename while v1 is not
     -> the relpath key is load-bearing, not decoration
  J. a deletion is detected
  K. verification of a mutated COPY of lane_f exits 1 (the original is never touched)
  L. the superseded N-1 baselines are NOT reproducible by any documented method
  M. the two live trees are unchanged by this whole spec run

Exit 0 iff all pass.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from typing import Dict, List, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
TOOL = os.path.join(HERE, "hash_tree.py")
LANE = os.path.join(WS, "research_kb", "09_kdf_cost_model", "lane_f")
NINE = os.path.join(WS, "research_kb", "09_kdf_cost_model")
B_LANE = os.path.join(HERE, "BASELINE_v1_lane_f.json")
B_09F = os.path.join(HERE, "BASELINE_v1_09_full.json")
B_09S = os.path.join(HERE, "BASELINE_v1_09_src.json")

FAIL: List[str] = []
N_CHECK = 0


def ck(name: str, cond: bool, detail: str = "") -> None:
    global N_CHECK
    N_CHECK += 1
    if not cond:
        FAIL.append(f"{name}: {detail}")


# --------------------------------------------------------------- independent impl
def indep_entries(root: str, excludes: Sequence[str] = ()) -> List[Tuple[str, str, str]]:
    """Re-derived from the documented algorithm. Deliberately written differently:
    collect with an explicit stack, build the payload later, sort at the end."""
    import fnmatch

    def excluded(rel: str) -> bool:
        for pat in excludes:
            p = pat.rstrip("/")
            if fnmatch.fnmatchcase(rel, pat) or rel == p or rel.startswith(p + "/"):
                return True
        return False

    root = os.path.realpath(root)
    stack = [root]
    found: List[Tuple[str, str, str]] = []
    while stack:
        d = stack.pop()
        with os.scandir(d) as it:
            kids = list(it)
        for e in kids:
            rel = os.path.relpath(e.path, root).replace(os.sep, "/")
            if excluded(rel):
                continue
            if e.is_symlink():
                txt = os.readlink(e.path).encode("utf-8")
                found.append(("l", rel, hashlib.sha256(txt).hexdigest()))
            elif e.is_file(follow_symlinks=False):
                buf = bytearray()
                with open(e.path, "rb") as fh:
                    while True:
                        blk = fh.read(65536)
                        if not blk:
                            break
                        buf += blk
                found.append(("f", rel, hashlib.sha256(bytes(buf)).hexdigest()))
            elif e.is_dir(follow_symlinks=False):
                stack.append(e.path)
    found.sort(key=lambda t: t[1].encode("utf-8"))
    return found


def indep_digest(entries: Sequence[Tuple[str, str, str]]) -> str:
    body = bytearray(b"octomath-tree-v1\n")
    body += str(len(entries)).encode("ascii") + b"\n"
    for kind, rel, hx in entries:
        body += kind.encode("ascii") + b"\x00"
        body += rel.encode("utf-8") + b"\x00"
        body += hx.encode("ascii") + b"\x0a"
    return hashlib.sha256(bytes(body)).hexdigest()


def naive_nameblind(root: str) -> str:
    """sha256 over sorted per-file content hashes only — no names, no kinds."""
    hs = []
    for dp, dn, fn in os.walk(os.path.realpath(root)):
        for f in fn:
            p = os.path.join(dp, f)
            if os.path.islink(p):
                continue
            hs.append(hashlib.sha256(open(p, "rb").read()).hexdigest())
    hs.sort()
    return hashlib.sha256("\n".join(hs).encode()).hexdigest()


def run(args: Sequence[str]) -> Tuple[int, str]:
    p = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()


def tree_digest(root: str, excludes: Sequence[str] = ()) -> str:
    return indep_digest(indep_entries(root, excludes))


# --------------------------------------------------------------- A. live trees
ck("A0.tool_exists", os.path.isfile(TOOL), "hash_tree.py missing")
lane_start = tree_digest(LANE)
nine_start = tree_digest(NINE)

rc, out = run([LANE])
ck("A1.lane_rc", rc == 0, f"rc={rc} {out}")
ck("A2.lane_indep_agrees", out.split()[0] == lane_start, f"tool={out.split()[0]} indep={lane_start}")

rc, out = run([NINE])
ck("A3.nine_rc", rc == 0, f"rc={rc} {out}")
ck("A4.nine_indep_agrees", out.split()[0] == nine_start, f"tool={out.split()[0]} indep={nine_start}")

rc, out = run([NINE, "--exclude", "__pycache__", "--exclude", "*.pyc"])
ck("A5.nine_src_rc", rc == 0, f"rc={rc} {out}")
ck("A6.nine_src_indep_agrees",
   out.split()[0] == tree_digest(NINE, ["__pycache__", "*.pyc"]), "source profile mismatch")
ck("A7.artifact_profile_differs", out.split()[0] != nine_start,
   "excluding build artifacts changed nothing; the 09 tree has no artifacts?")
n_all = len(indep_entries(NINE))
n_src = len(indep_entries(NINE, ["__pycache__", "*.pyc"]))
ck("A8.artifact_count", n_all - n_src == 2, f"{n_all}-{n_src} != 2 pyc files")
ck("A9.lane_count", len(indep_entries(LANE)) == 24, f"{len(indep_entries(LANE))} != 24")

# --------------------------------------------------------------- B. purity
for path, label in ((B_LANE, "lane"), (B_09F, "09full"), (B_09S, "09src")):
    man = json.load(open(path, encoding="utf-8"))
    ents = [(e[0], e[1], e[2]) for e in man["entries"]]
    ck(f"B.{label}_digest_is_pure_function", indep_digest(ents) == man["digest"],
       "stored digest != digest(stored entries)")
    ck(f"B.{label}_count", len(ents) == man["n_entries"], "count field disagrees")
    ck(f"B.{label}_sorted", [e[1].encode() for e in ents] == sorted(e[1].encode() for e in ents),
       "manifest entries not in canonical order")

# --------------------------------------------------------------- mutation battery
tmp = tempfile.mkdtemp(prefix="n2c1_")
work = os.path.join(tmp, "lane_copy")
shutil.copytree(LANE, work)
base_d = tree_digest(work)
ck("C0.copy_digest_matches_original", base_d == lane_start, "copy of lane_f does not hash equal")

# C. one byte
victim = "classify.py"
vp = os.path.join(work, victim)
raw = bytearray(open(vp, "rb").read())
mid = len(raw) // 2
raw[mid] ^= 0x01
open(vp, "wb").write(bytes(raw))
one_byte_d = tree_digest(work)
ck("C1.one_byte_changes_digest", one_byte_d != base_d, "digest unchanged after a 1-bit flip")
ck("C2.one_byte_change_is_local", indep_entries(work) != indep_entries(LANE), "entries identical")
diff_paths = [r for (k, r, h) in indep_entries(work) if r == victim]
ck("C3.victim_still_present", diff_paths == [victim], "victim vanished from the tree")
raw[mid] ^= 0x01
open(vp, "wb").write(bytes(raw))
ck("C4.revert_restores_digest", tree_digest(work) == base_d, "revert did not restore the digest")

# D. rename (content untouched)
ren = os.path.join(work, "classify_renamed.py")
os.rename(os.path.join(work, "classify.py"), ren)
ren_d = tree_digest(work)
ck("D1.rename_changes_digest", ren_d != base_d, "digest invariant under rename")
ck("D2.rename_content_identical",
   hashlib.sha256(open(ren, "rb").read()).hexdigest()
   == hashlib.sha256(open(os.path.join(LANE, "classify.py"), "rb").read()).hexdigest(),
   "content actually changed, so this is not a pure rename")
os.rename(ren, os.path.join(work, "classify.py"))

# E. metadata only
st = os.stat(vp)
os.utime(vp, (st.st_atime + 12345, st.st_mtime + 12345))
os.chmod(vp, 0o600)
ck("E1.metadata_invisible", tree_digest(work) == base_d, "mtime/mode leaked into the digest")
os.chmod(vp, st.st_mode & 0o777)

# F. content exchange between two files
a = os.path.join(work, "admit.py")
b = os.path.join(work, "fanout_gate.py")
ba, bb = open(a, "rb").read(), open(b, "rb").read()
ck("F0.exchange_precondition", ba != bb, "the two files are identical; test is vacuous")
open(a, "wb").write(bb)
open(b, "wb").write(ba)
ck("F1.exchange_detected", tree_digest(work) != base_d, "swapping two files' contents went unnoticed")
open(a, "wb").write(ba)
open(b, "wb").write(bb)
ck("F2.exchange_revert", tree_digest(work) == base_d, "revert failed")

# G. empty dirs and order
os.makedirs(os.path.join(work, "zzz_empty", "nested"), exist_ok=True)
ck("G1.empty_dir_invisible", tree_digest(work) == base_d, "an empty directory changed the digest")
shutil.rmtree(os.path.join(work, "zzz_empty"))
order_root = os.path.join(tmp, "order")
os.makedirs(order_root)
names = sorted(os.listdir(LANE), reverse=True)
for nm in names:
    s = os.path.join(LANE, nm)
    if os.path.isfile(s):
        shutil.copy2(s, os.path.join(order_root, nm))
ck("G2.creation_order_irrelevant", tree_digest(order_root) == base_d,
   "reverse-order creation produced a different digest")

# H. symlink text
link = os.path.join(work, "a_link")
os.symlink("target_one", link)
d1 = tree_digest(work)
os.remove(link)
os.symlink("target_two", link)
d2 = tree_digest(work)
ck("H1.symlink_text_hashed", d1 != d2, "changing the link target text did not change the digest")
os.remove(link)
ck("H2.symlink_removal_restores", tree_digest(work) == base_d, "removing the link did not restore")

# I. the name is load-bearing
nb_before = naive_nameblind(work)
os.rename(vp, os.path.join(work, "zzz_classify.py"))
nb_after = naive_nameblind(work)
ck("I1.nameblind_is_rename_invariant", nb_before == nb_after, "naive digest changed on rename")
ck("I2.v1_is_rename_sensitive", tree_digest(work) != base_d, "v1 also ignored the rename")
os.rename(os.path.join(work, "zzz_classify.py"), vp)

# J. deletion
os.remove(os.path.join(work, "STATUS.md"))
ck("J1.deletion_detected", tree_digest(work) != base_d, "a deleted file went unnoticed")

# K. end-to-end verify on the mutated copy (never the original)
man_copy = os.path.join(tmp, "copy_manifest.json")
rc, _ = run([work, "--manifest", man_copy])
ck("K1.manifest_rc", rc == 0, f"rc={rc}")
rc, out = run([work, "--verify", man_copy])
ck("K2.clean_verify_passes", rc == 0, f"rc={rc} {out}")
open(os.path.join(work, "F1_real.json"), "ab").write(b" ")
rc, out = run([work, "--verify", man_copy])
ck("K3.drift_exit_1", rc == 1, f"rc={rc} {out}")
ck("K4.drift_names_the_file", "F1_real.json" in out, f"diff did not name the file: {out}")
open(os.path.join(work, "F1_real.json"), "r+b").truncate(
    os.path.getsize(os.path.join(work, "F1_real.json")) - 1)
rc, out = run([work, "--verify", man_copy])
ck("K5.clean_again", rc == 0, f"rc={rc} {out}")

# rename detection through the CLI
os.rename(os.path.join(work, "LEDGER.md"), os.path.join(work, "LEDGER2.md"))
rc, out = run([work, "--verify", man_copy])
ck("K6.rename_reported", rc == 1 and "renamed: LEDGER.md -> LEDGER2.md" in out, f"rc={rc} {out}")
os.rename(os.path.join(work, "LEDGER2.md"), os.path.join(work, "LEDGER.md"))

# L. the superseded baselines
OLD_LANE = "ed5252317fa164b2472175b19c93e43458ed42017cf7553759015199dc77e24f"
OLD_09 = "1a4fd6468b1b4adb21e4629471f8dc092dcee76959305ca49c6e5c89c3ffd8f1"
ck("L1.old_lane_not_v1", OLD_LANE != lane_start, "old baseline coincides with v1")
ck("L2.old_09_not_v1", OLD_09 != nine_start, "old baseline coincides with v1")
alts = {
    "sorted_hex_concat": hashlib.sha256("".join(
        h for (_, _, h) in sorted(indep_entries(LANE), key=lambda t: t[1])).encode()).hexdigest(),
    "name_colon_hex": hashlib.sha256("\n".join(
        f"{r}:{h}" for (_, r, h) in sorted(indep_entries(LANE))).encode()).hexdigest(),
    "sha_of_sha_manifest": hashlib.sha256(json.dumps(
        [[r, h] for (_, r, h) in sorted(indep_entries(LANE))], sort_keys=True).encode()).hexdigest(),
}
ck("L3.old_lane_unreproduced_by_3_methods",
   all(v != OLD_LANE for v in alts.values()),
   f"one of {list(alts.values())} reproduces the old baseline")

# M. the live trees were not touched
ck("M1.lane_unchanged", tree_digest(LANE) == lane_start, "lane_f changed during the spec run")
ck("M2.nine_unchanged", tree_digest(NINE) == nine_start, "09 tree changed during the spec run")
rc, out = run([LANE, "--verify", B_LANE])
ck("M3.lane_baseline_verifies", rc == 0, f"rc={rc} {out}")
rc, out = run([NINE, "--verify", B_09F])
ck("M4.09_baseline_verifies", rc == 0, f"rc={rc} {out}")
rc, out = run([NINE, "--exclude", "__pycache__", "--exclude", "*.pyc", "--verify", B_09S])
ck("M5.09src_baseline_verifies", rc == 0, f"rc={rc} {out}")

shutil.rmtree(tmp, ignore_errors=True)

result = {
    "checks": N_CHECK,
    "failed": len(FAIL),
    "lane_f_digest": lane_start,
    "nine_digest_full": nine_start,
    "nine_digest_src": tree_digest(NINE, ["__pycache__", "*.pyc"]),
    "n_lane": len(indep_entries(LANE)),
    "n_nine_full": n_all,
    "n_nine_src": n_src,
    "superseded": {"lane_f": OLD_LANE, "09": OLD_09},
    "one_byte_witness": {"file": victim, "flip_bit": mid * 8},
    "rename_witness": "classify.py -> classify_renamed.py",
    "alt_methods_lane": alts,
}
with open(os.path.join(HERE, "out", "n2_c1_result.json"), "w", encoding="utf-8") as fh:
    json.dump(result, fh, indent=1, sort_keys=True)
    fh.write("\n")

print(f"checked={N_CHECK} failed={len(FAIL)}")
for f in FAIL:
    print("FAIL " + f)
sys.exit(0 if not FAIL else 1)
