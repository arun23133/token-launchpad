"""Liquidity planning: initial pool, AMM price impact, LP lock schedule."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date, timedelta
import math
def _finite(name, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


@dataclass
class LiquidityPlan:
    token_amount: float
    quote_amount: float        # e.g. ETH/USDT paired with tokens
    quote_symbol: str = "USDT"
    def __post_init__(self):
        self.token_amount = _finite("token_amount", self.token_amount)
        self.quote_amount = _finite("quote_amount", self.quote_amount)
        if self.token_amount <= 0 or self.quote_amount <= 0:
            raise ValueError("token and quote amounts must be positive")
    @property
    def initial_price(self): return self.quote_amount / self.token_amount
    def summary(self, total_supply=None, fdv_price=None):
        out = {"token_amount": self.token_amount, "quote_amount": self.quote_amount,
               "quote_symbol": self.quote_symbol, "initial_price": self.initial_price}
        if total_supply is not None:
            total_supply = _finite("total_supply", total_supply)
            if total_supply <= 0: raise ValueError("total_supply must be positive")
            out["liquidity_pct_of_supply"] = round(self.token_amount / total_supply * 100, 4)
        if fdv_price is not None:
            fdv_price = _finite("fdv_price", fdv_price)
            if fdv_price <= 0: raise ValueError("fdv_price must be positive")
            out["price_vs_fdv_pct"] = round(self.initial_price / fdv_price * 100, 2)
        return out

def amm_quote(reserve_in: float, reserve_out: float, amount_in: float, fee_bps: int = 30) -> dict:
    """Constant-product (x*y=k) swap quote with price impact."""
    reserve_in, reserve_out, amount_in = (_finite("reserve_in", reserve_in),
        _finite("reserve_out", reserve_out), _finite("amount_in", amount_in))
    if min(reserve_in, reserve_out, amount_in) <= 0: raise ValueError("reserves and amount must be positive")
    if isinstance(fee_bps, bool) or int(fee_bps) != fee_bps or not 0 <= fee_bps <= 1000:
        raise ValueError("fee_bps must be a whole number between 0 and 1000")
    effective = amount_in * (1 - fee_bps / 10_000)
    amount_out = reserve_out * effective / (reserve_in + effective)
    spot = reserve_out / reserve_in
    execution = amount_out / amount_in
    # Prices are in OUT-per-IN units (e.g. tokens per USDT when buying);
    # the explicit keys state the units so they are not confused with the
    # quote-per-token initial_price in LiquidityPlan.summary().
    return {"amount_out": amount_out, "spot_price": spot, "execution_price": execution,
            "spot_price_out_per_in": spot, "execution_price_out_per_in": execution,
            "price_impact_pct": round((1 - execution / spot) * 100, 4)}

def lock_schedule(start: date, lock_months: int, unlock_pct_per_month: float = 0.0) -> list[dict]:
    """LP lock plan: fully locked through lock_months, then released either
    all at once (unlock_pct_per_month=0) or linearly."""
    if isinstance(lock_months, bool) or int(lock_months) != lock_months or not 0 <= lock_months <= 600:
        raise ValueError("lock_months must be a whole number 0..600")
    unlock_pct_per_month = _finite("unlock_pct_per_month", unlock_pct_per_month)
    if not 0 <= unlock_pct_per_month <= 100: raise ValueError("unlock_pct_per_month must be 0-100")
    rows, unlocked, month = [], 0.0, 0
    while True:
        if month > lock_months:
            unlocked = min(100.0, unlocked + (unlock_pct_per_month or 100.0))
        rows.append({"month": month,
                     "date": (start + timedelta(days=round(month*365.25/12))).isoformat(),
                     "locked_pct": round(100 - unlocked, 2),
                     "unlocked_pct": round(unlocked, 2)})
        if unlocked >= 100.0:
            break
        month += 1
    return rows

def liquidity_health(plan: LiquidityPlan, daily_volume_quote: float) -> dict:
    daily_volume_quote = _finite("daily_volume_quote", daily_volume_quote)
    if daily_volume_quote < 0: raise ValueError("daily_volume_quote cannot be negative")
    ratio = daily_volume_quote / plan.quote_amount if plan.quote_amount else 0
    label = "deep" if ratio < 0.1 else "adequate" if ratio < 0.5 else "thin - high slippage risk"
    return {"volume_to_liquidity_ratio": round(ratio, 4), "label": label,
            "note": "Heuristic only; check actual pool depth and holder distribution."}
