"""Tokenomics planner: allocations, vesting, valuation, emissions, health checks.

Stdlib only. Mirrors vesting rules in contracts/LaunchToken.sol.
Not financial advice; demo plans are illustrative.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
import math
def _finite(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)

logger = logging.getLogger(__name__)

@dataclass
class Allocation:
    name: str
    pct: float
    cliff_months: int = 0
    vesting_months: int = 0
    tge_unlock_pct: float = 0.0
    def __post_init__(self):
        if not str(self.name).strip(): raise ValueError("allocation name is required")
        self.pct = _finite("pct", self.pct); self.tge_unlock_pct = _finite("tge_unlock_pct", self.tge_unlock_pct)
        for _f in ("cliff_months", "vesting_months"):
            _v = getattr(self, _f)
            if isinstance(_v, bool) or int(_v) != _v: raise ValueError(f"{_f} must be a whole number")
            setattr(self, _f, int(_v))
        if not 0 <= self.pct <= 100: raise ValueError(f"{self.name}: pct must be between 0 and 100")
        if self.cliff_months < 0 or self.vesting_months < 0:
            raise ValueError(f"{self.name}: cliff/vesting months cannot be negative")
        if not 0 <= self.tge_unlock_pct <= 100:
            raise ValueError(f"{self.name}: tge_unlock_pct must be between 0 and 100")

def validate_allocations(allocations):
    if not allocations: raise ValueError("allocations cannot be empty")
    names = [a.name.lower() for a in allocations]
    if len(set(names)) != len(names): raise ValueError("allocation names must be unique")
    total = sum(a.pct for a in allocations)
    if abs(total - 100.0) > 1e-9: raise ValueError(f"allocations sum to {total}%, must sum to 100%")

def allocation_tokens(total_supply, a):
    total_supply = _finite("total_supply", total_supply)
    if total_supply <= 0: raise ValueError("total_supply must be positive")
    return total_supply * a.pct / 100

def unlocked_fraction(a, month):
    month = _finite("month", month)
    if month < 0: raise ValueError("month cannot be negative")
    tge = a.tge_unlock_pct / 100
    if a.vesting_months == 0:
        return 1.0 if month >= a.cliff_months else tge
    if month < a.cliff_months: return tge
    return tge + (1 - tge) * min(month / a.vesting_months, 1.0)

def circulating_supply(total_supply, allocations, month):
    validate_allocations(allocations)
    return sum(allocation_tokens(total_supply, a) * unlocked_fraction(a, month) for a in allocations)

def circulating_schedule(total_supply, allocations, months):
    if isinstance(months, bool) or int(months) != months or not 0 <= months <= 600:
        raise ValueError("months must be a whole number 0..600")
    return [(m, circulating_supply(total_supply, allocations, m)) for m in range(months + 1)]

def unlock_table(total_supply, allocations, months):
    """Per-allocation unlocked tokens by month, with monthly new unlocks."""
    validate_allocations(allocations)
    if isinstance(months, bool) or int(months) != months or not 0 <= months <= 600:
        raise ValueError("months must be a whole number 0..600")
    rows, prev = [], 0.0
    for m in range(months + 1):
        per = {a.name: round(allocation_tokens(total_supply, a) * unlocked_fraction(a, m), 6)
               for a in allocations}
        total = sum(per.values())
        rows.append({"month": m, "circulating": round(total, 6),
                     "new_unlocks": round(total - prev, 6),
                     "circulating_pct": round(total / total_supply * 100, 4), "by_allocation": per})
        prev = total
    return rows

def fully_diluted_valuation(total_supply, price):
    total_supply, price = _finite("total_supply", total_supply), _finite("price", price)
    if total_supply <= 0 or price < 0: raise ValueError("total_supply must be positive and price non-negative")
    return total_supply * price

def market_cap(circulating, price):
    circulating, price = _finite("circulating", circulating), _finite("price", price)
    if circulating < 0 or price < 0: raise ValueError("circulating and price cannot be negative")
    return circulating * price

def implied_price(valuation, total_supply):
    valuation, total_supply = _finite("valuation", valuation), _finite("total_supply", total_supply)
    if total_supply <= 0 or valuation < 0: raise ValueError("total_supply must be positive, valuation non-negative")
    return valuation / total_supply

def valuation_scenarios(total_supply, allocations, prices, month=0):
    circ = circulating_supply(total_supply, allocations, month)
    return [{"price": p, "market_cap": round(market_cap(circ, p), 2),
             "fdv": round(fully_diluted_valuation(total_supply, p), 2),
             "circulating": circ, "month": month} for p in prices]

def emission_schedule(initial_supply, annual_inflation_pct, years, burn_pct_of_emission=0.0):
    """Inflationary supply path with optional burn offset."""
    initial_supply = _finite("initial_supply", initial_supply)
    annual_inflation_pct = _finite("annual_inflation_pct", annual_inflation_pct)
    burn_pct_of_emission = _finite("burn_pct_of_emission", burn_pct_of_emission)
    if initial_supply <= 0: raise ValueError("initial_supply must be positive")
    if annual_inflation_pct <= -100: raise ValueError("annual_inflation_pct must be greater than -100")
    if isinstance(years, bool) or int(years) != years or not 0 <= years <= 100 \
            or not 0 <= burn_pct_of_emission <= 100: raise ValueError("invalid years/burn")
    rows, supply = [], float(initial_supply)
    for y in range(years + 1):
        rows.append({"year": y, "supply": round(supply, 6)})
        emission = supply * annual_inflation_pct / 100
        supply += emission * (1 - burn_pct_of_emission / 100)
    return rows

def staking_apy(reward_pool_tokens, staked_tokens, period_days=365):
    reward_pool_tokens = _finite("reward_pool_tokens", reward_pool_tokens)
    staked_tokens, period_days = _finite("staked_tokens", staked_tokens), _finite("period_days", period_days)
    if staked_tokens <= 0 or period_days <= 0: raise ValueError("staked_tokens and period_days must be positive")
    if reward_pool_tokens < 0: raise ValueError("reward_pool_tokens cannot be negative")
    return reward_pool_tokens / staked_tokens * (365 / period_days) * 100

def health_check(allocations, total_supply=None):
    """Heuristic red-flag review. Warnings, not a verdict on any project."""
    validate_allocations(allocations)
    warnings, notes = [], []
    import re as _re
    def pct_of(*keys):
        # Word-boundary match so "lp" does not match "alpha" etc.
        return sum(a.pct for a in allocations
                   if any(_re.search(r"\b" + _re.escape(x) + r"\b", a.name.lower()) for x in keys))
    team = pct_of("team", "founder")
    if team > 20: warnings.append(f"team/founder allocation {team:.1f}% is above a common 20% comfort level")
    if team and all(a.cliff_months == 0 and a.tge_unlock_pct >= 100
                    for a in allocations if "team" in a.name.lower()):
        warnings.append("team tokens fully unlocked at TGE (no cliff/vesting)")
    liquidity = pct_of("liquidity", "lp")
    if liquidity < 5: warnings.append(f"liquidity allocation {liquidity:.1f}% looks thin (<5%)")
    public = pct_of("public", "community", "airdrop")
    if public < 10: notes.append(f"public/community allocation {public:.1f}% is low; distribution may look insider-heavy")
    insider = team + pct_of("investor", "private", "seed", "advisor")
    if insider > 50: warnings.append(f"insider allocations total {insider:.1f}% (>50%)")
    tge_circ = sum(a.pct * unlocked_fraction(a, 0) for a in allocations)
    if tge_circ > 40: warnings.append(f"{tge_circ:.1f}% of supply circulating at TGE creates heavy sell pressure")
    return {"warnings": warnings, "notes": notes, "team_pct": team, "liquidity_pct": liquidity,
            "insider_pct": insider, "tge_circulating_pct": round(tge_circ, 2),
            "disclaimer": "Heuristics only - review vesting, lockups and disclosures directly."}

def sell_pressure(total_supply, allocations, months=12):
    """Largest single-month unlock as % of prior circulating supply."""
    table = unlock_table(total_supply, allocations, months)
    worst = max(table[1:], key=lambda r: r["new_unlocks"], default=None)
    return {"months": months, "worst_month": worst,
            "final_circulating_pct": table[-1]["circulating_pct"] if table else 0}
