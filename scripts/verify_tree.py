#!/usr/bin/env python3
"""octomath-tree-v2 — permanent, standalone, zero-dependency tree digest.

WHY THIS FILE EXISTS
--------------------
N-1's tree hash was *scripted* (`night_run/hash_tree.py`, "octomath-tree-v1") but its
digest is not comparable to anything a third party can rederive without reading that
file's six-step normative text.  This tool is the hardening pass: one algorithm, five
lines, no knobs, no exclusions, no manifest-dependent replay.

ALGORITHM (normative, version tag "octomath-tree-v2")
-----------------------------------------------------
 1. ROOT  = realpath(argv[1]).  Must be a directory.
 2. FILES = every regular file or symlink under ROOT, walked without following
    symlinks.  Directories are not hashed.  A symlink contributes its link TEXT
    (os.readlink), never its target's bytes.
 3. KEY   = the path relative to ROOT, with os.sep replaced by '/', no './' prefix.
 4. ORDER = keys sorted by their raw UTF-8 bytes (NOT locale, NOT casefolded).
 5. DIGEST= sha256( concat over keys in ORDER of  key_utf8 || 0x00 || content )
    where content is the file bytes (regular file) or the link text (symlink).
 6. OUTPUT= "<hex>  <n_files>  <root>" on stdout, exit 0.

  Nothing else enters the digest: no mtimes, no permissions, no inode numbers, no
  absolute paths, no counts, no version tag.  Two trees with identical (relpath,
  bytes) multisets hash identically from any cwd on any filesystem.  The version tag
  lives in this docstring, not in the payload, so that re-implementing the five lines
  above is sufficient to reproduce the digest.

OPTIONAL MANIFEST (output only — never enters the digest)
---------------------------------------------------------
  ``--manifest FILE`` additionally writes, deterministically,
      {"digest": <hex>, "files": {key: sha256hex(content)}, "n_files": n,
       "root_rel": <basename of root>, "version": VERSION}
  with keys sorted.  No timestamps, no absolute paths, so two runs are byte-identical.
  It exists so that a third party can diff two baselines file-by-file without
  re-running the tree walk, and so that a delta table can be produced mechanically.
  Write it OUTSIDE the tree being hashed, or the next run will include it.

BYTECODE GATE (checked BEFORE any hashing)
------------------------------------------
If any directory named ``__pycache__`` or any file whose name ends in ``.pyc`` exists
anywhere under ROOT, the tool prints the offenders and exits 3 immediately.  This is a
gate, not a warning: a tree digest computed over a tree that contains interpreter
droppings certifies the droppings too, and N-1's only stray write was exactly that
(``night_run/__pycache__/hash_tree.cpython-314.pyc``).

EXIT CODES
  0  digest printed
  2  usage / I/O error (missing root, root not a directory, unreadable file)
  3  bytecode present (``__pycache__`` dir or ``*.pyc`` file) — nothing hashed
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

VERSION = "octomath-tree-v2"


def _relkey(root: str, path: str) -> str:
    rel = os.path.relpath(path, root)
    return rel.replace(os.sep, "/")


def _walk(root: str):
    """Yield (key, kind, payload_bytes) for regular files and symlinks."""
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            key = _relkey(root, full)
            if os.path.islink(full):
                yield key, "l", os.readlink(full).encode("utf-8", "surrogateescape")
            elif os.path.isfile(full):
                with open(full, "rb") as fh:
                    yield key, "f", fh.read()
            # anything else (fifo, socket, device) is not a file and is not hashed


def find_bytecode(root: str):
    """Return the list of offending paths (sorted), before any hashing happens."""
    bad = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for d in dirnames:
            if d == "__pycache__":
                bad.append(_relkey(root, os.path.join(dirpath, d)) + "/")
        for f in filenames:
            if f.endswith(".pyc"):
                bad.append(_relkey(root, os.path.join(dirpath, f)))
    return sorted(bad)


def digest(root: str):
    root = os.path.realpath(root)
    if not os.path.isdir(root):
        sys.stderr.write(f"verify_tree: not a directory: {root}\n")
        raise SystemExit(2)
    bad = find_bytecode(root)
    if bad:
        sys.stderr.write("verify_tree: BYTECODE PRESENT — refusing to hash\n")
        for b in bad:
            sys.stderr.write(f"  {b}\n")
        raise SystemExit(3)
    entries = sorted(_walk(root), key=lambda e: e[0].encode("utf-8", "surrogateescape"))
    h = hashlib.sha256()
    per_file = {}
    for key, _kind, payload in entries:
        h.update(key.encode("utf-8", "surrogateescape"))
        h.update(b"\x00")
        h.update(payload)
        per_file[key] = hashlib.sha256(payload).hexdigest()
    return h.hexdigest(), len(entries), per_file


def main(argv) -> int:
    sys.dont_write_bytecode = True
    args = [a for a in argv[1:]]
    manifest = None
    if "--manifest" in args:
        i = args.index("--manifest")
        if i + 1 >= len(args):
            sys.stderr.write("verify_tree: --manifest needs a path\n")
            return 2
        manifest = args[i + 1]
        del args[i:i + 2]
    if len(args) != 1 or args[0] in ("-h", "--help"):
        sys.stderr.write(f"usage: python3 verify_tree.py DIR [--manifest FILE]  # {VERSION}\n")
        return 2
    root = os.path.realpath(args[0])
    try:
        hexd, n, per_file = digest(root)
    except OSError as exc:
        sys.stderr.write(f"verify_tree: I/O error: {exc}\n")
        return 2
    if manifest:
        doc = {"version": VERSION, "root_rel": os.path.basename(root),
               "digest": hexd, "n_files": n,
               "files": {k: per_file[k] for k in sorted(per_file)}}
        with open(manifest, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, indent=2, sort_keys=True)
            fh.write("\n")
    print(f"{hexd}  {n}  {root}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
