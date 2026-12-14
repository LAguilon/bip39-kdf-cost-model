#!/usr/bin/env bash
# Q1 + F-4 — one command, every exit code.  No writes outside q1_resolved/.
#   bash run_all.sh            # run everything, print the table
#   bash run_all.sh --quiet    # exit code only
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KDF="$(cd "$HERE/../../research_kb/09_kdf_cost_model" && pwd)"
LEAN="${LEAN:-$HOME/.elan/bin/lean}"
QUIET=0
[[ "${1:-}" == "--quiet" ]] && QUIET=1

rows=()
fail=0
run() {  # run <label> <workdir> <cmd...>
  local label="$1" dir="$2"; shift 2
  local out rc
  set +e
  out="$( cd "$dir" && "$@" 2>&1 )"
  rc=$?
  set -e
  local tail1
  tail1="$(printf '%s\n' "$out" | tail -1)"
  rows+=("$(printf '%-38s %-5s %s' "$label" "$rc" "$tail1")")
  [[ $rc -ne 0 ]] && fail=1
  [[ $QUIET -eq 0 ]] && printf '%-38s exit=%s\n' "$label" "$rc"
  return 0
}

run "Q1 falsify greedy+lambda"      "$HERE" python3 q1_falsify.py
run "Q1 divisible (Smith 0.941)"    "$HERE" python3 q1_divisible.py
run "Q1 indivisible (exact 0.90)"   "$HERE" python3 q1_indivisible.py
run "Lean Q1_divisible (0 sorry)"   "$HERE" "$LEAN" Q1_divisible.lean
run "F4.1 partition (129 bands)"    "$KDF" python3 lane_f/spec_F4.py
run "F4 harness falsifiers"         "$KDF" python3 lane_f/tests_verify_tree.py
run "R-1.9 adder census (760)"      "$KDF" python3 lane_f/rfc6234_adders.py
run "lane_f invariants (23/23)"     "$KDF" python3 lane_f/classify.py
run "passphrase symmetry"           "$KDF" python3 lane_f/tests_passphrase_symmetry.py
run "shortcircuit"                  "$KDF" python3 lane_f/tests_shortcircuit.py
run "F-3 grid"                      "$KDF" python3 lane_f/tests_f3.py
run "L-1 landmarks"                 "$KDF" python3 lane_f/tests_l1.py
run "stage4"                        "$KDF" python3 lane_f/tests_stage4.py
run "admit"                         "$KDF" python3 lane_f/tests_admit.py
run "positions_known"               "$KDF" python3 lane_f/tests_positions_known.py
run "l1_landmarks --check"          "$KDF" python3 lane_f/l1_landmarks.py --check
run "09C-3 frozen --check"          "$KDF" python3 scripts/d_cost_model.py --check
run "verify_tree 09_kdf_cost_model" "$KDF" python3 scripts/verify_tree.py "$KDF"
run "verify_tree lane_f"            "$KDF" python3 scripts/verify_tree.py "$KDF/lane_f"

if [[ $QUIET -eq 0 ]]; then
  printf '\n%-38s %-5s %s\n' "check" "exit" "last line"
  printf '%s\n' "${rows[@]}"
  echo
fi
[[ $fail -eq 0 ]] && echo "ALL GREEN" || echo "FAILURES PRESENT"
exit $fail
