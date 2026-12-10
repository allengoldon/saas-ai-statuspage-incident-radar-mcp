"""Static catalog of curated Statuspage v2 vendors, compliance controls & pricing."""

from __future__ import annotations

from typing import Any, Dict, List

from src import __version__
from src.billing import get_pricing_plan_dict
from src.models import CURATED_ALLOWED_HOSTS, CURATED_VENDORS


def get_supported_sources_catalog() -> Dict[str, Any]:
    """Return metadata for curated Statuspage v2 vendors, scoring pillars, and SSRF controls."""
    vendors_list: List[Dict[str, str]] = [
        {
            "vendor_id": preset.vendor_id,
            "vendor_name": preset.vendor_name,
            "category": preset.category,
            "base_url": preset.base_url,
            "summary_url": f"{preset.base_url}/api/v2/summary.json",
            "incidents_url": f"{preset.base_url}/api/v2/incidents.json",
        }
        for preset in CURATED_VENDORS.values()
    ]
    return {
        "server": "saas-ai-statuspage-incident-radar-mcp",
        "version": __version__,
        "publisher": "DevPulse Labs",
        "repository": "https://github.com/allengoldon/saas-ai-statuspage-incident-radar-mcp",
        "catalog": "https://apify.com/devpulse_labs",
        "curated_vendors_count": len(vendors_list),
        "curated_vendors": vendors_list,
        "allowlisted_preset_hosts": sorted(CURATED_ALLOWED_HOSTS),
        "endpoint_paths": {
            "summary": "/api/v2/summary.json",
            "incidents": "/api/v2/incidents.json",
        },
        "scoring_pillars": {
            "current_status_score": "0-100 score from Statuspage status.indicator, active incident severity/count, and non-maintenance disruption (40% weight).",
            "component_availability_score": "0-100 score from non-group component health ratio with weighted penalties for major_outage, partial_outage, degraded_performance, and under_maintenance (20% weight).",
            "incident_cadence_score": "0-100 score from 30-day incident frequency weighted by impact (critical, major, minor) and 7-day burst recency (20% weight).",
            "sla_resilience_score": "0-100 score from merged 30-day outage minutes, major/critical downtime, and mean time to resolve (MTTR) (20% weight).",
        },
        "compliance_controls": {
            "authentication_required": False,
            "ssrf_protection": (
                "DNS-pinned HTTPS-only (port 443) validation supporting curated preset hosts "
                "or validated public HTTPS Statuspage v2 hosts; strictly blocks loopback, private, "
                "CGNAT, link-local, cloud IMDS, obfuscated IP literals, non-Statuspage paths, "
                "and internal/non-HTTPS redirects."
            ),
            "max_response_bytes": 32 * 1024 * 1024,
            "unavailable_endpoint_handling": "Graceful fallback emitting structured UNAVAILABLE status without bypassing 403/404/anti-bot controls.",
            "zero_pii_scrubbing": "Emails, phone numbers, SSNs, postal ZIP+4, and street addresses are scrubbed from incident titles, update bodies, and descriptions.",
        },
        "pricing": get_pricing_plan_dict(),
    }
