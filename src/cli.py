"""CLI: python3 -m src.cli demo|plan|vesting|presale|liquidity"""
from __future__ import annotations
import argparse, json, logging, sys
from datetime import date
from src.liquidity import LiquidityPlan, amm_quote, liquidity_health, lock_schedule
from src.presale import PresaleRound, anti_whale_check
from src.tokenomics import (Allocation, health_check, sell_pressure, unlock_table,
                            valuation_scenarios)
from src.vesting import VestingTerms, monthly_schedule

def demo_allocations():
    return [Allocation("Public sale", 30, tge_unlock_pct=100),
            Allocation("Liquidity", 15, tge_unlock_pct=100),
            Allocation("Team", 15, cliff_months=12, vesting_months=36),
            Allocation("Investors", 20, cliff_months=6, vesting_months=24, tge_unlock_pct=10),
            Allocation("Ecosystem", 20, vesting_months=48)]

def main(argv=None):
    p = argparse.ArgumentParser(description="Token launchpad planner (demo data labelled).")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo"); d.add_argument("--supply", type=float, default=1_000_000_000)
    d.add_argument("--price", type=float, default=0.01); d.add_argument("--months", type=int, default=24)
    v = sub.add_parser("vesting"); v.add_argument("--tokens", type=float, default=150_000_000)
    v.add_argument("--cliff-days", type=int, default=365); v.add_argument("--duration-days", type=int, default=1095)
    v.add_argument("--months", type=int, default=36)
    sub.add_parser("presale")
    liq = sub.add_parser("liquidity"); liq.add_argument("--tokens", type=float, default=150_000_000)
    liq.add_argument("--quote", type=float, default=1_500_000); liq.add_argument("--lock-months", type=int, default=12)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)
    try:
        if args.cmd == "demo":
            allocs = demo_allocations()
            print("DEMO tokenomics - illustrative only, not a real token or offer.\n")
            print(json.dumps({"health_check": health_check(allocs),
                              "valuation": valuation_scenarios(args.supply, allocs, [args.price]),
                              "sell_pressure": sell_pressure(args.supply, allocs, 24)}, indent=2))
            for row in unlock_table(args.supply, allocs, args.months)[::6]:
                print(f"month {row['month']:>2}: circulating {row['circulating']:,.0f} "
                      f"({row['circulating_pct']:.1f}%) new unlocks {row['new_unlocks']:,.0f}")
        elif args.cmd == "vesting":
            terms = VestingTerms(args.tokens, date.today(), args.cliff_days, args.duration_days)
            for row in monthly_schedule(terms, args.months)[::6]:
                print(row)
        elif args.cmd == "presale":
            rnd = PresaleRound("Demo public round", 0.008, hard_cap=500_000, soft_cap=100_000,
                               min_contribution=50, max_per_wallet=5_000)
            for wallet, amount in [("0xDemoA", 5_000), ("0xDemoB", 2_500), ("0xDemoC", 1_000)]:
                print(rnd.contribute(wallet, amount))
            print(rnd.concentration()); print(rnd.finalize())
            print(anti_whale_check({"0xDemoA": 30_000_000, "0xLP": 150_000_000},
                                   1_000_000_000, exempt={"0xLP"}))
        else:
            plan = LiquidityPlan(args.tokens, args.quote)
            print(json.dumps(plan.summary(total_supply=1_000_000_000), indent=2))
            print("Buy quote (10k USDT in, prices in tokens-per-USDT):", amm_quote(args.quote, args.tokens, 10_000))
            print(liquidity_health(plan, daily_volume_quote=50_000))
            print("Lock schedule:", lock_schedule(date.today(), args.lock_months)[-3:])
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr); return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
