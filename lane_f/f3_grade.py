#!/usr/bin/env python3
"""F-3 grade runner.

For each row the runner does exactly three things and nothing else:

  1. executes ``f3_grid.py --row X --json`` in a subprocess and keeps the raw
     stdout plus the exit code;
  2. hands ``(row_id, raw_json, exit_code)`` to ``spec_F3.grade``;
  3. repeats (1)-(2) for every declared mutant and requires the spec to reject
     each one.

No prose from the implementer reaches the grader.  A mutant that the spec
accepts is a broken falsifier, and the runner exits non-zero.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import spec_F3  # noqa: E402

MUTANTS: Dict[str, List[str]] = {
    "G1": ["blank_falsify", "contig_offbyone", "canary_accept_corrupt",
           "second_mismatch"],
    "G2": ["k0_div256", "k0_contig_25"],
    "G3": ["comp_4096", "kat_swap", "flip_omit"],
    "G4": ["blanket_allow", "blanket_deny"],
}


def run_row(row: str, mutant: str | None = None) -> Tuple[Dict[str, Any], int]:
    cmd = [sys.executable, str(HERE / "f3_grid.py"), "--row", row, "--json"]
    if mutant:
        cmd += ["--mutant", mutant]
    p = subprocess.run(cmd, capture_output=True, text=True)
    try:
        raw = json.loads(p.stdout)
    except json.JSONDecodeError:
        raw = {"_parse_error": p.stdout[-2000:], "_stderr": p.stderr[-2000:]}
    return raw, p.returncode


def main() -> int:
    report: Dict[str, Any] = {"rows": {}, "mutants": {}, "ok": True}
    print(f"{'row':4} {'verdict':8} {'checks':>8}  failing")
    print("-" * 62)
    for row in ("G1", "G2", "G3", "G4"):
        raw, code = run_row(row)
        res = spec_F3.grade(row, raw, code)
        report["rows"][row] = res
        report["ok"] = report["ok"] and res["ok"]
        bad = [c["id"] for c in res["checks"] if not c["ok"]]
        print(f"{row:4} {'PASS' if res['ok'] else 'FAIL':8} "
              f"{res['passed']:>3}/{res['total']:<4}  {', '.join(bad) or '-'}")

    print("\nfalsifiers (each mutant must be REJECTED by the spec)")
    print(f"{'row':4} {'mutant':22} {'exit':>4} {'spec':6}  first failing check")
    print("-" * 78)
    for row, names in MUTANTS.items():
        for m in names:
            raw, code = run_row(row, m)
            res = spec_F3.grade(row, raw, code)
            rejected = not res["ok"]
            report["mutants"][f"{row}:{m}"] = {
                "exit_code": code, "rejected": rejected,
                "failing": [c["id"] for c in res["checks"] if not c["ok"]],
            }
            report["ok"] = report["ok"] and rejected
            first = next((c["id"] for c in res["checks"] if not c["ok"]), "-")
            print(f"{row:4} {m:22} {code:>4} "
                  f"{'REJECT' if rejected else 'ACCEPT':6}  {first}")

    (HERE / "F3_grade.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"\noverall: {'PASS' if report['ok'] else 'FAIL'}  -> lane_f/F3_grade.json")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
