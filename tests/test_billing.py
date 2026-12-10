"""Unit tests for micro-USD Pay-Per-Event billing ledger and budget caps."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from src.billing import (
    EVENT_ACTOR_START,
    EVENT_INCIDENT_SIGNAL_EMITTED,
    EVENT_VENDOR_STATUS_CHECKED,
    BillingLedger,
    get_pricing_plan_dict,
    normalize_budget_micro_usd,
)

PACKAGE_ROOT = Path(__file__).resolve().parent.parent


class BillingLedgerTests(unittest.TestCase):
    def test_exact_micro_usd_rates_and_plan_sync(self) -> None:
        ledger = BillingLedger()
        self.assertTrue(ledger.charge(EVENT_ACTOR_START, 1))
        self.assertTrue(ledger.charge(EVENT_VENDOR_STATUS_CHECKED, 6))
        self.assertTrue(ledger.charge(EVENT_INCIDENT_SIGNAL_EMITTED, 6))
        # $0.005 + 6*$0.004 + 6*$0.002 = $0.041 = 41,000 micro-USD
        self.assertEqual(ledger.total_micro_usd, 41_000)
        self.assertAlmostEqual(ledger.total_usd, 0.041, places=6)

        plan_disk = json.loads(
            (PACKAGE_ROOT / ".actor" / "pay_per_event_plan.json").read_text(encoding="utf-8")
        )
        self.assertEqual(plan_disk, get_pricing_plan_dict())

    def test_infinite_and_nan_budget_protection(self) -> None:
        self.assertIsNone(normalize_budget_micro_usd(float("inf")))
        self.assertIsNone(normalize_budget_micro_usd(float("nan")))
        self.assertIsNone(normalize_budget_micro_usd(None))
        ledger = BillingLedger(max_budget_usd=float("inf"))
        self.assertTrue(ledger.is_unlimited)
        self.assertTrue(ledger.charge(EVENT_ACTOR_START, 1))

    def test_soft_budget_cap_stops_cleanly(self) -> None:
        ledger = BillingLedger(max_budget_usd=0.010)
        self.assertTrue(ledger.charge(EVENT_ACTOR_START, 1))           # $0.005
        self.assertTrue(ledger.charge(EVENT_VENDOR_STATUS_CHECKED, 1)) # $0.009
        self.assertFalse(ledger.charge(EVENT_INCIDENT_SIGNAL_EMITTED, 1))  # would be $0.011
        self.assertTrue(ledger.budget_stopped)
        self.assertEqual(ledger.total_micro_usd, 9_000)


if __name__ == "__main__":
    unittest.main()
