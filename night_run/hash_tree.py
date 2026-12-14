#!/usr/bin/env python3
"""octomath-tree-v1 — canonical directory digest with a verifiable baseline.

WHY THIS FILE EXISTS
--------------------
N-1 asserted that two read-only trees were "byte-identical" using a tree hash that
was never scripted.  Three standard methods reproduced `941abf26...` for lane_f,
while the log recorded `ed525231...`.  An integrity invariant that nobody can
recompute is a claim, not a control.  This file is the control: one algorithm,
normative, written down, and independently re-implemented by `spec_c5.py`.

ALGORITHM (normative, version tag "octomath-tree-v1")
----------------------------------------------------
 1. ROOT.  R = os.path.realpath(dir).  R must be a directory.
 2. ENUMERATION.  Walk R recursively (os.scandir, no symlink following).  Every
    entry that is a regular file (kind b'f') or a symbolic link (kind b'l') is
    recorded.  Directories are NOT hashed.  A symlink is hashed by the UTF-8
    bytes of its link TEXT (os.readlink), never by the target's content.
 3. KEY.  relpath = path relative to R, os.sep replaced by '/', no './' prefix,
    no leading '/'.  The key is relpath.encode('utf-8').
 4. EXCLUSION (optional, part of the invocation, recorded in the manifest).
    A pattern matches if fnmatch(relpath, pat) or relpath == pat or
    relpath.startswith(pat.rstrip('/') + '/').  Excluded entries are absent from
    the payload, and the pattern list is written into the manifest so that a
    verification always replays the same invocation.
 5. PAYLOAD.  Entries sorted ascending by key (raw byte order).  For each entry:
        kind_byte || 0x00 || key || 0x00 || sha256_hex_ascii(content) || 0x0a
    where content is the file bytes (kind f) or the link text bytes (kind l).
 6. DIGEST.  sha256( b'octomath-tree-v1' || 0x0a
                     || ascii(decimal number of entries) || 0x0a
                     || concatenation of all payload records )   -> lowercase hex.

PROPERTIES (each one is tested by spec_c5.py, not asserted here)
  * content-addressed: mtime, atime, permissions and inode numbers are invisible.
  * name-addressed: renaming a file changes the digest even though every byte of
    content is unchanged, because the key is inside the payload.
  * single-byte sensitive: flipping one byte changes one sha256 and therefore the
    root digest (probability of collision 2^-256).
  * order-canonical: filesystem enumeration order is irrelevant (we sort).
  * swap-sensitive: exchanging the contents of two files changes two records.

USAGE
  python3 hash_tree.py DIR                        # print digest
  python3 hash_tree.py DIR --manifest M.json      # write manifest + digest
  python3 hash_tree.py DIR --verify M.json        # recompute, diff, exit 0/1
  python3 hash_tree.py DIR --exclude '__pycache__' --exclude '*.pyc'
  python3 hash_tree.py DIR --verify M.json --quiet  # exit code only

EXIT CODES
  0  digest printed / verification matched
  1  verification mismatch (drift) — a diff is printed
  2  usage or I/O error
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import sys
from typing import Dict, Iterable, List, Sequence, Tuple

VERSION = "octomath-tree-v1"
DOMAIN = VERSION.encode("ascii") + b"\n"

Entry = Tuple[str, str, str]  # (kind, relpath, sha256hex)


def _excluded(relpath: str, patterns: Sequence[str]) -> bool:
    for pat in patterns:
        p = pat.rstrip("/")
        if fnmatch.fnmatchcase(relpath, pat) or relpath == p or relpath.startswith(p + "/"):
            return True
    return False


def enumerate_tree(root: str, excludes: Sequence[str] = ()) -> List[Entry]:
    root = os.path.realpath(root)
    out: List[Entry] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for name in sorted(filenames) + sorted(dirnames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            if _excluded(rel, excludes):
                continue
            if os.path.islink(full):
                out.append(("l", rel, hashlib.sha256(os.readlink(full).encode("utf-8")).hexdigest()))
            elif os.path.isfile(full):
                h = hashlib.sha256()
                with open(full, "rb") as fh:
                    for chunk in iter(lambda: fh.read(1 << 20), b""):
                        h.update(chunk)
                out.append(("f", rel, h.hexdigest()))
    out.sort(key=lambda e: e[1].encode("utf-8"))
    return out


def payload(entries: Iterable[Entry]) -> bytes:
    parts: List[bytes] = []
    for kind, rel, hx in entries:
        parts.append(kind.encode("ascii") + b"\x00" + rel.encode("utf-8") + b"\x00"
                     + hx.encode("ascii") + b"\x0a")
    return b"".join(parts)


def digest(entries: Sequence[Entry]) -> str:
    h = hashlib.sha256()
    h.update(DOMAIN)
    h.update(str(len(entries)).encode("ascii") + b"\x0a")
    h.update(payload(entries))
    return h.hexdigest()


def manifest_dict(root: str, entries: Sequence[Entry], excludes: Sequence[str]) -> Dict:
    return {
        "tool": VERSION,
        "root_basename": os.path.basename(os.path.realpath(root)),
        "n_entries": len(entries),
        "excludes": list(excludes),
        "digest": digest(entries),
        "entries": [[k, r, h] for (k, r, h) in entries],
    }


def diff(old: Sequence[Entry], new: Sequence[Entry]) -> Dict[str, List[str]]:
    o: Dict[str, Entry] = {r: (k, r, h) for (k, r, h) in old}
    n: Dict[str, Entry] = {r: (k, r, h) for (k, r, h) in new}
    added = sorted(set(n) - set(o))
    removed = sorted(set(o) - set(n))
    changed = sorted(r for r in set(o) & set(n) if o[r][2] != n[r][2])
    kindchg = sorted(r for r in set(o) & set(n) if o[r][0] != n[r][0])
    # pair pure renames: same kind and same content hash, one removal + one addition
    renames: List[str] = []
    used: set[str] = set()
    for r in list(removed):
        for a in added:
            if a in used:
                continue
            if o[r][0] == n[a][0] and o[r][2] == n[a][2]:
                renames.append(f"{r} -> {a}")
                used.add(a)
                removed.remove(r)
                added.remove(a)
                break
    return {"added": added, "removed": removed, "modified": changed,
            "kind_changed": kindchg, "renamed": renames}


def main(argv: List[str]) -> int:
    args = list(argv[1:])
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    root = args.pop(0)
    excludes: List[str] = []
    manifest_path = None
    verify_path = None
    quiet = False
    while args:
        a = args.pop(0)
        if a == "--exclude":
            excludes.append(args.pop(0))
        elif a == "--manifest":
            manifest_path = args.pop(0)
        elif a == "--verify":
            verify_path = args.pop(0)
        elif a == "--quiet":
            quiet = True
        else:
            print(f"unknown argument: {a}", file=sys.stderr)
            return 2
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    if verify_path:
        with open(verify_path, "r", encoding="utf-8") as fh:
            man = json.load(fh)
        if man.get("tool") != VERSION:
            print(f"manifest tool mismatch: {man.get('tool')} != {VERSION}", file=sys.stderr)
            return 2
        # the manifest's excludes are authoritative: verification replays the invocation
        cur = enumerate_tree(root, man.get("excludes", []))
        old = [(e[0], e[1], e[2]) for e in man["entries"]]
        d = digest(cur)
        if d == man["digest"]:
            if not quiet:
                print(f"OK {d} n={len(cur)}")
            return 0
        if not quiet:
            print(f"DRIFT {d} != {man['digest']} n={len(cur)} (baseline n={man['n_entries']})")
            df = diff(old, cur)
            for key in ("renamed", "added", "removed", "modified", "kind_changed"):
                for item in df[key]:
                    print(f"  {key}: {item}")
        return 1

    entries = enumerate_tree(root, excludes)
    d = digest(entries)
    if manifest_path:
        with open(manifest_path, "w", encoding="utf-8") as fh:
            json.dump(manifest_dict(root, entries, excludes), fh, indent=1, sort_keys=True)
            fh.write("\n")
    if not quiet:
        print(f"{d}  n={len(entries)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
