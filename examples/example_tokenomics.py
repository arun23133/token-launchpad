"""Demo tokenomics plan. Run: python3 examples/example_tokenomics.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from src.cli import demo_allocations  # noqa: E402
from src.tokenomics import health_check, unlock_table  # noqa: E402

if __name__ == "__main__":
    print("DEMO DATA - illustrative only.\n")
    allocs = demo_allocations()
    print("Health check:", health_check(allocs))
    for row in unlock_table(1_000_000_000, allocs, 48)[::12]:
        print(f"month {row['month']}: circulating {row['circulating']:,.0f} ({row['circulating_pct']:.1f}%)")
