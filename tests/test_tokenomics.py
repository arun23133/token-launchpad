import unittest
from src.cli import demo_allocations, main as cli_main
from src.tokenomics import *

class TestTokenomics(unittest.TestCase):
    def setUp(self):
        self.allocs = demo_allocations(); self.supply = 1_000_000_000
    def test_validate(self):
        validate_allocations(self.allocs)
        with self.assertRaises(ValueError): validate_allocations([Allocation("a", 50)])
        with self.assertRaises(ValueError): validate_allocations([Allocation("a",50), Allocation("A",50)])
    def test_unlocked_fraction(self):
        team = [a for a in self.allocs if a.name == "Team"][0]
        self.assertEqual(unlocked_fraction(team, 0), 0)
        self.assertEqual(unlocked_fraction(team, 11), 0)
        self.assertAlmostEqual(unlocked_fraction(team, 36), 1.0)
        pub = self.allocs[0]; self.assertEqual(unlocked_fraction(pub, 0), 1.0)
    def test_circulating(self):
        # TGE: public 30 + liquidity 15 + investors 2 = 47%
        self.assertAlmostEqual(circulating_supply(self.supply, self.allocs, 0), 470_000_000)
        self.assertAlmostEqual(circulating_supply(self.supply, self.allocs, 48), self.supply)
        sched = circulating_schedule(self.supply, self.allocs, 12)
        self.assertEqual(len(sched), 13)
        self.assertTrue(all(b >= a for (_, a), (_, b) in zip(sched, sched[1:])))
    def test_unlock_table(self):
        rows = unlock_table(self.supply, self.allocs, 24)
        self.assertAlmostEqual(rows[0]["circulating_pct"], 47.0)
        self.assertIn("Team", rows[0]["by_allocation"])
    def test_valuation(self):
        self.assertAlmostEqual(fully_diluted_valuation(self.supply, 0.01), 10_000_000)
        self.assertAlmostEqual(market_cap(470_000_000, 0.01), 4_700_000)
        self.assertAlmostEqual(implied_price(10_000_000, self.supply), 0.01)
        scen = valuation_scenarios(self.supply, self.allocs, [0.01, 0.02])
        self.assertEqual(len(scen), 2)
    def test_emissions_and_staking(self):
        rows = emission_schedule(1000, 10, 2, burn_pct_of_emission=50)
        self.assertAlmostEqual(rows[1]["supply"], 1050)
        self.assertAlmostEqual(staking_apy(100, 1000), 10.0)
    def test_health_check_flags(self):
        bad = [Allocation("Team", 40, tge_unlock_pct=100), Allocation("Public", 60, tge_unlock_pct=100)]
        result = health_check(bad)
        self.assertTrue(result["warnings"])
        good = health_check(self.allocs)
        self.assertAlmostEqual(good["tge_circulating_pct"], 47.0)
    def test_sell_pressure(self):
        result = sell_pressure(self.supply, self.allocs, 24)
        self.assertIn("worst_month", result)
    def test_allocation_validation(self):
        with self.assertRaises(ValueError): Allocation("x", 101)
        with self.assertRaises(ValueError): Allocation("", 10)
    def test_cli(self):
        self.assertEqual(cli_main(["demo"]), 0)
        self.assertEqual(cli_main(["presale"]), 0)
        self.assertEqual(cli_main(["liquidity"]), 0)
        self.assertEqual(cli_main(["vesting"]), 0)

if __name__ == "__main__":
    unittest.main()
