"""Vesting schedule generation: cliff, linear, stepped and TGE unlocks."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, timedelta
import math
def _finite(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


@dataclass
class VestingTerms:
    total_tokens: float
    start: date
    cliff_days: int = 0
    duration_days: int = 0      # linear vesting period after start (incl. cliff)
    tge_unlock_pct: float = 0.0
    def __post_init__(self):
        self.total_tokens = _finite("total_tokens", self.total_tokens)
        self.tge_unlock_pct = _finite("tge_unlock_pct", self.tge_unlock_pct)
        if self.total_tokens <= 0: raise ValueError("total_tokens must be positive")
        if self.cliff_days < 0 or self.duration_days < 0: raise ValueError("cliff/duration cannot be negative")
        if self.cliff_days > self.duration_days and self.duration_days: raise ValueError("cliff cannot exceed duration")
        if not 0 <= self.tge_unlock_pct <= 100: raise ValueError("tge_unlock_pct must be between 0 and 100")

def vested_on(terms: VestingTerms, on: date) -> float:
    if on < terms.start: return 0.0
    tge = terms.total_tokens * terms.tge_unlock_pct / 100
    elapsed = (on - terms.start).days
    if elapsed < terms.cliff_days: return tge
    if terms.duration_days == 0: return terms.total_tokens
    progress = min(elapsed / terms.duration_days, 1.0)
    return tge + (terms.total_tokens - tge) * progress

def releasable(terms: VestingTerms, on: date, already_released: float = 0.0) -> float:
    already_released = _finite("already_released", already_released)
    if already_released < 0: raise ValueError("already_released cannot be negative")
    return max(vested_on(terms, on) - already_released, 0.0)

def monthly_schedule(terms: VestingTerms, months: int) -> list[dict]:
    if not 1 <= months <= 240: raise ValueError("months must be between 1 and 240")
    rows, prev = [], 0.0
    for m in range(months + 1):
        on = terms.start + timedelta(days=round(m * 365.25 / 12))
        vested = vested_on(terms, on)
        rows.append({"month": m, "date": on.isoformat(), "vested": round(vested, 6),
                     "unlock_this_month": round(vested - prev, 6),
                     "locked": round(terms.total_tokens - vested, 6),
                     "vested_pct": round(vested / terms.total_tokens * 100, 4)})
        prev = vested
    return rows

def stepped_schedule(total_tokens: float, start: date, steps: int, interval_days: int) -> list[dict]:
    """Equal tranches every interval (e.g. quarterly unlocks)."""
    total_tokens = _finite("total_tokens", total_tokens)
    if total_tokens <= 0 or isinstance(steps, bool) or int(steps) != steps or steps <= 0 or steps > 1000 \
            or isinstance(interval_days, bool) or int(interval_days) != interval_days or interval_days <= 0:
        raise ValueError("total_tokens, steps and interval_days must be positive (steps <= 1000)")
    per = total_tokens / steps
    return [{"step": i + 1, "date": (start + timedelta(days=interval_days * (i + 1))).isoformat(),
             "amount": round(per, 6), "cumulative": round(per * (i + 1), 6)} for i in range(steps)]
