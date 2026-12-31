"""Presale rounds model: whitelist, caps, soft/hard cap, refunds, anti-whale.

Off-chain mirror of contracts/Presale.sol. Not an offer of securities;
presales are regulated in many jurisdictions - get legal advice.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
import math
def _finite(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)

logger = logging.getLogger(__name__)

@dataclass
class PresaleRound:
    name: str
    price_per_token: float          # in contribution currency, e.g. USD/ETH
    hard_cap: float                 # max total contribution accepted
    soft_cap: float = 0.0           # below this, contributors can refund
    min_contribution: float = 0.0
    max_per_wallet: float = float("inf")
    whitelist_only: bool = False
    whitelist: set = field(default_factory=set)
    contributions: dict = field(default_factory=dict)
    finalized: bool = False
    def __post_init__(self):
        self.price_per_token = _finite("price_per_token", self.price_per_token)
        self.hard_cap = _finite("hard_cap", self.hard_cap)
        self.soft_cap = _finite("soft_cap", self.soft_cap)
        self.min_contribution = _finite("min_contribution", self.min_contribution)
        if not (self.max_per_wallet > 0): raise ValueError("max_per_wallet must be positive")
        if self.price_per_token <= 0: raise ValueError("price_per_token must be positive")
        if self.hard_cap <= 0: raise ValueError("hard_cap must be positive")
        if not 0 <= self.soft_cap <= self.hard_cap: raise ValueError("soft_cap must be between 0 and hard_cap")
        if self.min_contribution < 0 or self.max_per_wallet <= 0: raise ValueError("invalid contribution limits")
        if self.min_contribution > self.max_per_wallet: raise ValueError("min exceeds max per wallet")
    @property
    def raised(self): return sum(self.contributions.values())
    @property
    def soft_cap_met(self): return self.raised >= self.soft_cap
    def contribute(self, wallet: str, amount: float) -> dict:
        if self.finalized: raise ValueError("round is finalized")
        if not str(wallet).strip(): raise ValueError("wallet is required")
        amount = _finite("amount", amount)
        if amount <= 0: raise ValueError("amount must be positive")
        if self.whitelist_only and wallet.lower() not in {w.lower() for w in self.whitelist}:
            raise ValueError("wallet is not whitelisted for this round")
        if amount < self.min_contribution: raise ValueError(f"below minimum {self.min_contribution}")
        new_total = self.contributions.get(wallet, 0.0) + amount
        if new_total > self.max_per_wallet:
            raise ValueError(f"exceeds max per wallet {self.max_per_wallet} (anti-whale cap)")
        if self.raised + amount > self.hard_cap: raise ValueError("would exceed hard cap")
        self.contributions[wallet] = new_total
        logger.info("presale %s contribution %s from %s", self.name, amount, wallet)
        return {"wallet": wallet, "contributed": new_total,
                "tokens": new_total / self.price_per_token, "raised": self.raised}
    def tokens_for(self, wallet: str) -> float:
        return self.contributions.get(wallet, 0.0) / self.price_per_token
    def finalize(self) -> dict:
        if self.finalized: raise ValueError("round already finalized")
        self.finalized = True
        success = self.soft_cap_met
        return {"round": self.name, "success": success, "raised": self.raised,
                "contributors": len(self.contributions),
                "tokens_sold": self.raised / self.price_per_token if success else 0.0,
                "refund_due": 0.0 if success else self.raised}
    def refund(self, wallet: str) -> float:
        if not self.finalized: raise ValueError("round not finalized yet")
        if self.soft_cap_met: raise ValueError("soft cap met - no refunds")
        amount = self.contributions.pop(wallet, 0.0)
        if amount == 0: raise ValueError("no contribution to refund")
        return amount
    def concentration(self) -> dict:
        if not self.contributions: return {"contributors": 0, "largest_share_pct": 0.0, "top5_share_pct": 0.0}
        shares = sorted((c / self.raised * 100 for c in self.contributions.values()), reverse=True)
        return {"contributors": len(shares), "largest_share_pct": round(shares[0], 2),
                "top5_share_pct": round(sum(shares[:5]), 2)}

def anti_whale_check(holdings: dict, total_supply: float, max_wallet_pct: float = 2.0,
                     exempt=()) -> dict:
    """Flag wallets above max % of supply (exempt: LP, vesting, treasury...)."""
    total_supply = _finite("total_supply", total_supply)
    max_wallet_pct = _finite("max_wallet_pct", max_wallet_pct)
    if total_supply <= 0: raise ValueError("total_supply must be positive")
    if not 0 < max_wallet_pct <= 100: raise ValueError("max_wallet_pct must be in (0, 100]")
    for _w, _b in holdings.items():
        if _finite(f"holding[{_w}]", _b) < 0: raise ValueError("holdings cannot be negative")
    exempt = {e.lower() for e in exempt}
    flagged = [{"wallet": w, "pct": round(b / total_supply * 100, 4)}
               for w, b in holdings.items()
               if w.lower() not in exempt and b / total_supply * 100 > max_wallet_pct]
    return {"max_wallet_pct": max_wallet_pct, "flagged": sorted(flagged, key=lambda x: -x["pct"]),
            "wallets_checked": len(holdings), "ok": not flagged}
