import unittest
from src.liquidity import amm_quote, lock_schedule
from src.presale import PresaleRound
from src.tokenomics import Allocation, health_check, sell_pressure
from datetime import date

class TestQARegressions(unittest.TestCase):
    def test_nan_allocation_rejected(self):
        with self.assertRaises(ValueError):
            Allocation("Team", float("nan"))
    def test_health_lp_word_boundary(self):
        allocs = [Allocation("Alpha fund", 50), Allocation("Public", 50, tge_unlock_pct=100)]
        self.assertEqual(health_check(allocs)["liquidity_pct"], 0)
    def test_sell_pressure_negative_months(self):
        with self.assertRaises(ValueError):
            sell_pressure(1000, [Allocation("Public", 100)], months=-1)
    def test_presale_double_finalize_rejected(self):
        r = PresaleRound("Demo", 1.0, hard_cap=1000, soft_cap=10)
        r.contribute("0xA", 100); r.finalize()
        with self.assertRaises(ValueError):
            r.finalize()
    def test_amm_quote_units_explicit(self):
        q = amm_quote(1500000, 150000000, 10000)
        self.assertEqual(q["spot_price_out_per_in"], 100.0)
    def test_lock_schedule_completes(self):
        rows = lock_schedule(date(2026, 1, 1), 12, unlock_pct_per_month=1)
        self.assertEqual(rows[-1]["unlocked_pct"], 100.0)
if __name__ == "__main__":
    unittest.main()
