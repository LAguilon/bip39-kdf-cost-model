#!/usr/bin/env python3
"""Scale-free fan-out gate (F-3, G4).

Replaces the blanket ``k >= 4`` refusal with the budget predicate the rest of
the model already uses.  A fan-out mode is a *multiplier on work*, so the only
question it can answer is whether the multiplied work still fits the budget:

    ALLOW FULL_FANOUT  <=>  ev(FULL_FANOUT) <= 1e18  AND  T_raw <= 1e18

``T_raw`` is the un-multiplied candidate count.  The second conjunct is not
redundant: at ``b_pass`` large enough, ``T_raw`` alone can cross the space
ceiling, and a mode that multiplies work must not be licensed on a row that is
already unpriceable.

``k`` does not appear.  That is the point: the old rule was a proxy (``k >= 4``
happened to be where 12-word SINGLE_PRED crossed the budget) and a proxy is
wrong in both directions — it refused 24w k=4 INDEXED (2.64e16 ev, 38x under
budget) and would have allowed any future cell that fits at k >= 5.
"""

from __future__ import annotations

EVM_BUDGET: float = 1e18
T_BUDGET: float = 1e18


def fanout_allowed(ev_full: float, t_raw: float) -> "tuple[bool, str]":
    if ev_full <= EVM_BUDGET and t_raw <= T_BUDGET:
        return True, (f"ev(FULL_FANOUT)={ev_full:.4e} <= 1e18 and "
                      f"T_raw={t_raw:.4e} <= 1e18")
    if ev_full > EVM_BUDGET:
        return False, f"ev(FULL_FANOUT)={ev_full:.4e} > 1e18"
    return False, f"T_raw={t_raw:.4e} > 1e18"
