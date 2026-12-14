# INTEGRITY — the permanent tree harness (`scripts/verify_tree.py`)

STATUS: **HARNESS LIVE — 11/11 falsifiers survived, 0 `__pycache__` in either root.**
F-4 / H1. This file is the human record; the authoritative digests live **outside** the
hashed roots (a digest stored inside the tree it describes is self-referential and
therefore unverifiable — the exact failure mode N-1 hit).

## Why a second harness

`night_run/hash_tree.py` ("octomath-tree-v1") is normative but six steps long: kind bytes,
per-file sha256, a domain tag, an entry count, exclusion patterns recorded in a manifest.
Its digest is only reproducible by re-reading it. This one is five lines and has no
exclusions, so the digest can be re-derived from the docstring by anyone:

```
1. ROOT  = realpath(dir)
2. FILES = every regular file / symlink under ROOT (no symlink following)
3. KEY   = path relative to ROOT, os.sep -> '/'
4. ORDER = keys sorted by raw UTF-8 bytes
5. DIGEST= sha256( concat over ORDER of  key || 0x00 || content )
```

**The two digests are not comparable and must never be mixed.** `octomath-tree-v1` and
`octomath-tree-v2` hash different payloads; a v2 value that disagrees with a v1 value is
not drift. Only v2-vs-v2 comparisons mean anything.

## Bytecode gate

Checked *before* any hashing: any directory named `__pycache__` or any `*.pyc` under ROOT
prints the offenders and exits **3** with nothing on stdout. A digest taken over a tree
containing interpreter droppings certifies the droppings too.

Two pre-existing caches were removed by this pass (both bytecode, neither an artifact):

| path | contents | why it was there |
|---|---|---|
| `lane_r1/__pycache__/` | `a1_a2_measure`, `a4_cnf` `.pyc` | R-1's own runs |
| `night_run/__pycache__/` | `hash_tree.cpython-314.pyc` | N-1's single stray write |

`research_kb/07_btc_algebraic_audit/scripts/__pycache__/` was **not** touched: 07 is out of
scope and outside both verified roots.

## Baselines

Recorded with `--manifest`, which writes per-file sha256 and never enters the digest.

| baseline | root | digest (v2) | files | manifest |
|---|---|---|---|---|
| **A** (pre-Part-2) | `09_kdf_cost_model/` | `84742daebe3c606c2f09a24c694a40191bb77d40b5d734247fea16773df5b7a0` | 37 | `night_run/integrity/baseline_A_09.json` |
| **A** (pre-Part-2) | `09_kdf_cost_model/lane_f/` | `9dc22568b39cf63a2edfeefa03d312e1f69339ff30b53531a6fdecd40c3046bc` | 24 | `night_run/integrity/baseline_A_lane_f.json` |
| **B** (post-F-4) | both | see `night_run/integrity/FINAL.txt` | — | `baseline_B_*.json` |

Determinism, measured: two consecutive runs on `09/` and on `lane_f/` returned identical
digests, and a run from `cwd=/tmp` with absolute paths returned the same digest again.

## Delta A -> B

| change | file | note |
|---|---|---|
| added | `lane_f/spec_F4.py` | F.13 partition tests, 15/15 |
| added | `lane_f/tests_verify_tree.py` | this harness's falsifiers, 11/11 |
| added | `lane_f/rfc6234_adders.py` | R-1.9 adder census, 9/9 |
| added | `lane_f/INTEGRITY.md` | this file (documentation only) |
| changed | `lane_f/classify.py` | `regime_intervals` degenerate-band branch only |
| changed | `lane_f/LEDGER.md` | appended F.13, R-1.9, R-1.9.1; first 598 lines byte-identical |
| changed | `lane_f/STATUS.md` | Stage 5 section appended; no earlier line edited |
| unchanged | `scripts/d_cost_model.py`, `COST_MODEL.md`, `scripts/tables.md`, `scripts/params.json` | pins match, `--check` exit 0 |

File counts: `09/` 37 -> 41, `lane_f/` 24 -> 28. Nothing was deleted; the only deletions in
this pass were the two bytecode caches above, which are not files in any baseline.

`scripts/verify_tree.py` is itself inside `09/scripts/` and is **not** in the freeze pin set
(the pins cover the four generated/derived artifacts only). `--check` was re-run after it
was added and still exits 0.

## Falsifiers (`lane_f/tests_verify_tree.py`, 11/11, exit 0)

| # | falsifier | result |
|---|---|---|
| F1 | two runs on `lane_f` agree | survived |
| F2 | `cwd=/` with absolute paths gives the same digest | survived |
| F3 | a clean copy of the tree reproduces the digest | survived |
| **F4** | **planted `*.pyc` -> exit 3, no digest on stdout** | survived |
| **F5** | **planted `__pycache__/` dir -> exit 3** | survived |
| F6 | removing the plant restores the exact digest | survived |
| F7 | one flipped byte changes the digest | survived |
| F8 | restoring the byte restores the digest | survived |
| F9 | rename alone (identical bytes) changes the digest | survived |
| F10 | manifests are byte-identical across runs | survived |
| F11 | manifest `digest` field equals the printed digest | survived |

## Reproduce

```
cd research_kb/09_kdf_cost_model
PYTHONDONTWRITEBYTECODE=1 python3 scripts/verify_tree.py .            # exit 0, or 3 if bytecode
PYTHONDONTWRITEBYTECODE=1 python3 scripts/verify_tree.py lane_f
PYTHONDONTWRITEBYTECODE=1 python3 lane_f/tests_verify_tree.py         # 11/11
```
