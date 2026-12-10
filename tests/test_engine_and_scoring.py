"""Unit tests for scoring, incident cadence, merged outage minutes, Zero-PII & graceful errors."""

from __future__ import annotations

import datetime as dt
import unittest
from typing import Any, Dict

from src.engine import StatuspageRadarEngine
from src.fetcher import EndpointBlockedError, JsonFetchResult, SSRFBlockedError
from src.models import RadarConfig
from src.scoring import merge_intervals


def _fixed_now() -> dt.datetime:
    return dt.datetime(2026, 12, 10, 12, 0, 0, tzinfo=dt.timezone.utc)


class _StubFetcher:
    def __init__(self, routes: Dict[str, Any]) -> None:
        self._routes = routes

    def get_json_with_meta(
        self, url: str, *, allow_custom_hosts: bool | None = None
    ) -> JsonFetchResult:
        if not allow_custom_hosts and "evil-custom.example.com" in url:
            raise SSRFBlockedError("Blocked custom host in strict preset mode")
        val = self._routes.get(url)
        if isinstance(val, Exception):
            raise val
        if val is None:
            raise AssertionError(f"Unexpected stub URL: {url}")
        return JsonFetchResult(status=200, data=val, final_url=url)


class EngineAndScoringTests(unittest.TestCase):
    def test_merge_intervals_avoids_double_counting(self) -> None:
        base = dt.datetime(2026, 12, 10, 10, 0, 0, tzinfo=dt.timezone.utc).timestamp()
        # [0, 60m] overlapping [30m, 90m] + separate [120m, 150m] => 90 + 30 = 120 min
        minutes = merge_intervals(
            [
                (base, base + 3600),
                (base + 1800, base + 5400),
                (base + 7200, base + 9000),
            ]
        )
        self.assertEqual(minutes, 120.0)

    def test_healthy_vs_degraded_and_zero_pii_and_unavailable_fallback(self) -> None:
        routes: Dict[str, Any] = {
            "https://www.githubstatus.com/api/v2/summary.json": {
                "page": {
                    "id": "kctbh9vrtdwd",
                    "name": "GitHub",
                    "url": "https://www.githubstatus.com",
                    "updated_at": "2026-12-10T11:55:00Z",
                },
                "status": {"indicator": "none", "description": "All Systems Operational"},
                "components": [
                    {"id": "c1", "name": "Git Operations", "status": "operational", "group": False},
                    {"id": "c2", "name": "Actions", "status": "operational", "group": False},
                ],
                "incidents": [],
            },
            "https://www.githubstatus.com/api/v2/incidents.json": {
                "incidents": [
                    {
                        "id": "inc-gh-1",
                        "name": "Brief Actions delay resolved",
                        "status": "resolved",
                        "impact": "minor",
                        "started_at": "2026-12-08T10:00:00Z",
                        "resolved_at": "2026-12-08T10:30:00Z",
                        "updated_at": "2026-12-08T10:30:00Z",
                        "incident_updates": [
                            {"body": "Contact ops@example.com or 555-123-4567 for follow-up."}
                        ],
                    }
                ]
            },
            "https://www.cloudflarestatus.com/api/v2/summary.json": {
                "page": {
                    "id": "yh6f0r4529hb",
                    "name": "Cloudflare",
                    "url": "https://www.cloudflarestatus.com",
                    "updated_at": "2026-12-10T11:58:00Z",
                },
                "status": {"indicator": "major", "description": "Major Service Outage"},
                "components": [
                    {"id": "grp1", "name": "Core", "status": "major_outage", "group": True},
                    {"id": "cf1", "name": "Workers", "status": "major_outage", "group": False, "group_id": "grp1"},
                    {"id": "cf2", "name": "DNS", "status": "degraded_performance", "group": False, "group_id": "grp1"},
                    {"id": "cf3", "name": "CDN", "status": "operational", "group": False, "group_id": "grp1"},
                ],
                "incidents": [
                    {
                        "id": "inc-cf-active",
                        "name": "Workers elevated 5xx errors",
                        "status": "investigating",
                        "impact": "major",
                        "started_at": "2026-12-10T11:00:00Z",
                        "resolved_at": None,
                        "updated_at": "2026-12-10T11:50:00Z",
                        "incident_updates": [
                            {"body": "Mitigating Workers edge routing."}
                        ],
                    }
                ],
            },
            "https://www.cloudflarestatus.com/api/v2/incidents.json": {
                "incidents": [
                    {
                        "id": "inc-cf-active",
                        "name": "Workers elevated 5xx errors",
                        "status": "investigating",
                        "impact": "major",
                        "started_at": "2026-12-10T11:00:00Z",
                        "resolved_at": None,
                        "updated_at": "2026-12-10T11:50:00Z",
                    },
                    {
                        "id": "inc-cf-old",
                        "name": "API latency spike",
                        "status": "resolved",
                        "impact": "minor",
                        "started_at": "2026-11-25T09:00:00Z",
                        "resolved_at": "2026-11-25T09:45:00Z",
                        "updated_at": "2026-11-25T09:45:00Z",
                    },
                ]
            },
            "https://status.blocked-vendor.example/api/v2/summary.json": EndpointBlockedError(
                "HTTP 403 from https://status.blocked-vendor.example/api/v2/summary.json (no bypass attempted)"
            ),
        }

        engine = StatuspageRadarEngine(fetcher=_StubFetcher(routes), now_fn=_fixed_now)  # type: ignore[arg-type]
        cfg = RadarConfig.from_input(
            {
                "vendors": ["github", "cloudflare"],
                "customStatuspageUrls": ["https://status.blocked-vendor.example"],
                "sortBy": "risk_first",
            }
        )
        res = engine.run(cfg)

        self.assertEqual(res.total_checked, 3)
        self.assertEqual(res.total_returned, 3)
        # risk_first sorts OUTAGE (cloudflare) -> UNAVAILABLE -> HEALTHY (github)
        self.assertEqual(res.signals[0].vendor_id, "cloudflare")
        self.assertEqual(res.signals[0].status_tier, "OUTAGE")
        self.assertEqual(res.signals[0].active_incident_severity, "major")
        self.assertEqual(res.signals[0].degraded_component_count, 2)
        self.assertEqual(res.signals[0].incidents_last_30d, 2)
        self.assertEqual(res.signals[0].incidents_last_7d, 1)
        # 60 min active major + 45 min resolved minor = 105.0 min
        self.assertEqual(res.signals[0].estimated_outage_minutes_30d, 105.0)
        self.assertEqual(res.signals[0].major_critical_outage_minutes_30d, 60.0)
        self.assertLess(float(res.signals[0].operational_health_score or 0.0), 65.0)

        self.assertEqual(res.signals[1].status_tier, "UNAVAILABLE")
        self.assertFalse(res.signals[1].endpoint_available)
        self.assertIsNone(res.signals[1].operational_health_score)

        gh = res.signals[2]
        self.assertEqual(gh.vendor_id, "github")
        self.assertEqual(gh.status_tier, "HEALTHY")
        self.assertEqual(gh.estimated_outage_minutes_30d, 30.0)
        self.assertEqual(gh.mttr_minutes_30d, 30.0)
        self.assertGreater(float(gh.operational_health_score or 0.0), 90.0)
        # Zero-PII scrubbing verified on incident updates
        gh_update = gh.recent_incidents[0]["latest_update"]
        self.assertNotIn("ops@example.com", gh_update)
        self.assertNotIn("555-123-4567", gh_update)
        self.assertIn("[REDACTED-EMAIL]", gh_update)
        self.assertIn("[REDACTED-PHONE]", gh_update)

        # Brief generated properly
        self.assertIn("SAAS_INCIDENT_BRIEF.md", res.markdown_brief)
        self.assertIn("Cloudflare", res.markdown_brief)
        self.assertIn("GitHub", res.markdown_brief)

        # Billing verification: 1 start ($0.005) + 3 checked ($0.012) + 3 emitted ($0.006) = $0.023
        self.assertAlmostEqual(res.billing["total_usd"], 0.023, places=6)


if __name__ == "__main__":
    unittest.main()
