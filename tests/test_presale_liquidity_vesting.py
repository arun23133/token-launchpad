import unittest
from datetime import date, timedelta
from src.liquidity import LiquidityPlan, amm_quote, liquidity_health, lock_schedule
from src.presale import PresaleRound, anti_whale_check
from src.vesting import VestingTerms, monthly_schedule, releasable, stepped_schedule, vested_on

class TestPresale(unittest.TestCase):
    def setUp(self):
        self.r = PresaleRound("public", 0.01, hard_cap=1000, soft_cap=500,
                              min_contribution=10, max_per_wallet=400)
    def test_contribute_and_tokens(self):
        out = self.r.contribute("0xA", 400)
        self.assertAlmostEqual(out["tokens"], 40_000)
        with self.assertRaises(ValueError): self.r.contribute("0xA", 1)  # anti-whale cap
        with self.assertRaises(ValueError): self.r.contribute("0xB", 5)  # min
    def test_hard_cap_and_whitelist(self):
        self.r.contribute("0xA", 400); self.r.contribute("0xB", 400)
        with self.assertRaises(ValueError): self.r.contribute("0xC", 300)
        wl = PresaleRound("wl", 1, 100, whitelist_only=True, whitelist={"0xA"})
        with self.assertRaises(ValueError): wl.contribute("0xB", 10)
    def test_finalize_success_and_refund_path(self):
        self.r.contribute("0xA", 400); self.r.contribute("0xB", 200)
        result = self.r.finalize(); self.assertTrue(result["success"])
        with self.assertRaises(ValueError): self.r.refund("0xA")
        failed = PresaleRound("f", 1, 1000, soft_cap=500); failed.contribute("0xA", 100)
        self.assertFalse(failed.finalize()["success"])
        self.assertEqual(failed.refund("0xA"), 100)
        with self.assertRaises(ValueError): failed.refund("0xA")
    def test_concentration_and_anti_whale(self):
        self.r.contribute("0xA", 400); self.r.contribute("0xB", 100)
        self.assertAlmostEqual(self.r.concentration()["largest_share_pct"], 80.0)
        check = anti_whale_check({"0xA": 50, "0xLP": 500}, 1000, max_wallet_pct=2, exempt={"0xlp"})
        self.assertFalse(check["ok"]); self.assertEqual(check["flagged"][0]["wallet"], "0xA")

class TestLiquidity(unittest.TestCase):
    def test_plan_price_and_summary(self):
        plan = LiquidityPlan(150_000_000, 1_500_000)
        self.assertAlmostEqual(plan.initial_price, 0.01)
        self.assertAlmostEqual(plan.summary(1_000_000_000)["liquidity_pct_of_supply"], 15.0)
    def test_amm_quote_impact(self):
        small = amm_quote(1_500_000, 150_000_000, 1_000)
        big = amm_quote(1_500_000, 150_000_000, 500_000)
        self.assertGreater(big["price_impact_pct"], small["price_impact_pct"])
        self.assertGreater(small["amount_out"], 0)
        with self.assertRaises(ValueError): amm_quote(0, 1, 1)
    def test_lock_schedule(self):
        rows = lock_schedule(date(2026,1,1), 12)
        self.assertEqual(rows[-1]["unlocked_pct"], 100.0)
        gradual = lock_schedule(date(2026,1,1), 6, unlock_pct_per_month=25)
        self.assertEqual(gradual[-1]["locked_pct"], 0.0)
    def test_health(self):
        self.assertIn("label", liquidity_health(LiquidityPlan(100, 1000), 10))

class TestVesting(unittest.TestCase):
    def test_cliff_linear_tge(self):
        t = VestingTerms(1000, date(2026,1,1), cliff_days=365, duration_days=730, tge_unlock_pct=10)
        self.assertAlmostEqual(vested_on(t, date(2026,6,1)), 100)
        self.assertAlmostEqual(vested_on(t, date(2028,1,1)), 1000)
        self.assertAlmostEqual(releasable(t, date(2028,1,1), 400), 600)
    def test_schedules(self):
        t = VestingTerms(1200, date(2026,1,1), duration_days=365)
        rows = monthly_schedule(t, 12); self.assertEqual(len(rows), 13)
        self.assertAlmostEqual(rows[-1]["vested"], 1200, delta=5)
        steps = stepped_schedule(1000, date(2026,1,1), 4, 90)
        self.assertAlmostEqual(steps[-1]["cumulative"], 1000)
    def test_validation(self):
        with self.assertRaises(ValueError): VestingTerms(0, date(2026,1,1))
        with self.assertRaises(ValueError): VestingTerms(1, date(2026,1,1), cliff_days=10, duration_days=5)

if __name__ == "__main__":
    unittest.main()
