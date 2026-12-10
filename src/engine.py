"""Core orchestration engine for Cloud, AI & SaaS Statuspage Outage & SLA Radar."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from src import __version__
from src.billing import (
    EVENT_ACTOR_START,
    EVENT_INCIDENT_SIGNAL_EMITTED,
    EVENT_VENDOR_STATUS_CHECKED,
    BillingLedger,
)
from src.fetcher import (
    EndpointBlockedError,
    FetchError,
    HttpNotFoundError,
    RateLimitError,
    SafeStatuspageFetcher,
    SSRFBlockedError,
)
from src.models import (
    RadarConfig,
    VendorIncidentSignal,
    VendorTarget,
    resolve_vendor_targets,
    scrub_pii_text,
    strip_pii_fields,
)
from src.scoring import (
    RESOLVED_STATUSES,
    SEVERITY_RANK,
    compute_overall_operational_health,
    max_severity,
    merge_intervals,
    normalize_severity,
    parse_iso_utc,
    score_component_availability,
    score_current_status,
    score_incident_cadence,
    score_sla_resilience,
)

MAX_DEGRADED_COMPONENT_ITEMS: int = 50
MAX_RECENT_INCIDENT_ITEMS: int = 10


def _utc_now(now_fn: Optional[Callable[[], dt.datetime]] = None) -> dt.datetime:
    if now_fn is not None:
        val = now_fn()
        return val if val.tzinfo is not None else val.replace(tzinfo=dt.timezone.utc)
    return dt.datetime.now(dt.timezone.utc)


@dataclass
class RadarRunResult:
    """Complete structured output from a SaaS & AI Statuspage Incident Radar run."""

    run_timestamp: str
    total_targets_requested: int
    total_checked: int
    total_returned: int
    lookback_days: int
    warnings: List[str]
    signals: List[VendorIncidentSignal]
    billing: Dict[str, Any]
    markdown_brief: str

    def to_summary_dict(self) -> Dict[str, Any]:
        available = [s for s in self.signals if s.endpoint_available and s.operational_health_score is not None]
        avg_health = (
            round(
                sum(float(s.operational_health_score) for s in available) / len(available),
                1,
            )
            if available
            else None
        )
        tier_counts = {
            "HEALTHY": sum(1 for s in self.signals if s.status_tier == "HEALTHY"),
            "MAINTENANCE": sum(1 for s in self.signals if s.status_tier == "MAINTENANCE"),
            "DEGRADED": sum(1 for s in self.signals if s.status_tier == "DEGRADED"),
            "OUTAGE": sum(1 for s in self.signals if s.status_tier == "OUTAGE"),
            "UNAVAILABLE": sum(1 for s in self.signals if s.status_tier == "UNAVAILABLE"),
        }
        return {
            "server": "saas-ai-statuspage-incident-radar-mcp",
            "version": __version__,
            "run_timestamp": self.run_timestamp,
            "lookback_days": self.lookback_days,
            "total_targets_requested": self.total_targets_requested,
            "total_checked": self.total_checked,
            "total_returned": self.total_returned,
            "average_operational_health_score": avg_health,
            "status_tier_counts": tier_counts,
            "total_active_incidents": sum(s.active_incidents_count for s in self.signals),
            "total_degraded_components": sum(s.degraded_component_count for s in self.signals),
            "warnings": list(self.warnings),
            "billing": self.billing,
            "signals": [s.to_dict() for s in self.signals],
        }


def _build_markdown_brief(
    *,
    run_timestamp: str,
    lookback_days: int,
    signals: List[VendorIncidentSignal],
    warnings: List[str],
    billing: Dict[str, Any],
) -> str:
    available = [s for s in signals if s.endpoint_available and s.operational_health_score is not None]
    avg_health = (
        f"{round(sum(float(s.operational_health_score) for s in available) / len(available), 1)}/100"
        if available
        else "N/A"
    )
    active_total = sum(s.active_incidents_count for s in signals)
    degraded_total = sum(s.degraded_component_count for s in signals)
    outage_min_total = round(sum(s.estimated_outage_minutes_30d for s in signals), 1)
    unavail_count = sum(1 for s in signals if not s.endpoint_available)

    lines: List[str] = [
        "# SAAS_INCIDENT_BRIEF.md — Cloud, AI & SaaS Statuspage Outage & SLA Radar",
        "",
        f"- **Generated At (UTC):** `{run_timestamp}`",
        f"- **Lookback Window:** `{lookback_days} days`",
        f"- **Vendors Returned:** `{len(signals)}` (`{len(available)}` available, `{unavail_count}` unavailable)",
        f"- **Average Operational Health:** `{avg_health}`",
        f"- **Active Incidents Across Fleet:** `{active_total}` | **Degraded Components:** `{degraded_total}` | **Combined Window Outage Minutes:** `{outage_min_total}`",
        f"- **Estimated PPE Run Cost:** `${billing.get('total_usd', 0.0):.4f} USD`",
        "",
        "## Operational Health & SLA Matrix",
        "",
        "| Vendor | Category | Tier | Health | Grade | Active Severity | Active Inc | Degraded Comp | 7d Inc | 30d Inc | Outage Min | Est. SLA |",
        "| --- | --- | --- | ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for sig in signals:
        score_str = (
            f"{sig.operational_health_score:.1f}"
            if sig.operational_health_score is not None
            else "N/A"
        )
        sla_str = (
            f"{sig.estimated_sla_pct_30d:.3f}%"
            if sig.estimated_sla_pct_30d is not None
            else "N/A"
        )
        lines.append(
            f"| [{sig.vendor_name}]({sig.statuspage_url}) | {sig.category} | {sig.status_tier} | "
            f"{score_str} | {sig.health_grade} | {sig.active_incident_severity} | "
            f"{sig.active_incidents_count} | {sig.degraded_component_count} | "
            f"{sig.incidents_last_7d} | {sig.incidents_last_30d} | "
            f"{sig.estimated_outage_minutes_30d:.1f} | {sla_str} |"
        )

    lines.append("")
    lines.append("## Active Disruptions & Degraded Components")
    lines.append("")

    has_disruptions = False
    for sig in signals:
        if sig.active_incidents or sig.degraded_components or not sig.endpoint_available:
            has_disruptions = True
            lines.append(f"### {sig.vendor_name} (`{sig.status_tier}` · `{sig.statuspage_url}`)")
            if not sig.endpoint_available:
                lines.append(f"- **Endpoint Unavailable (no bypass attempted):** {sig.error_reason or 'Unknown error'}")
            if sig.active_incidents:
                lines.append("- **Active Incidents:**")
                for inc in sig.active_incidents[:5]:
                    lines.append(
                        f"  - `[{inc['impact']}]` **{inc['name']}** (status: `{inc['status']}`, started: `{inc['started_at']}`)"
                    )
            if sig.degraded_components:
                comp_preview = ", ".join(
                    f"{c['name']} (`{c['status']}`)" for c in sig.degraded_components[:10]
                )
                extra = (
                    f" (+{sig.degraded_component_count - 10} more)"
                    if sig.degraded_component_count > 10
                    else ""
                )
                lines.append(f"- **Degraded Components ({sig.degraded_component_count}):** {comp_preview}{extra}")
            lines.append("")

    if not has_disruptions:
        lines.append("All checked vendors are currently operating normally with 0 active incidents or degraded components.")
        lines.append("")

    lines.append("## Vendor Deep-Dive Cards")
    lines.append("")
    for sig in signals:
        score_label = (
            f"{sig.operational_health_score:.1f}/100 ({sig.health_grade})"
            if sig.operational_health_score is not None
            else "UNAVAILABLE"
        )
        lines.append(f"### {sig.vendor_name} (`{sig.vendor_id}`)")
        lines.append(f"- **Operational Health:** `{score_label}` · **Tier:** `{sig.status_tier}` · **Indicator:** `{sig.status_indicator}` (`{sig.status_description}`)")
        if sig.endpoint_available:
            mttr_str = f"{sig.mttr_minutes_30d:.1f} min" if sig.mttr_minutes_30d is not None else "N/A"
            lines.append(
                f"- **Components:** `{sig.operational_components_count}/{sig.total_components}` operational (`{sig.degraded_component_count}` non-operational)"
            )
            lines.append(
                f"- **{sig.lookback_days}d Incident Cadence:** `{sig.incidents_last_30d}` total (`{sig.critical_incidents_30d}` critical, `{sig.major_incidents_30d}` major, `{sig.minor_incidents_30d}` minor, `{sig.maintenance_events_30d}` maintenance) · **7d:** `{sig.incidents_last_7d}`"
            )
            lines.append(
                f"- **SLA & Outage Estimate:** `{sig.estimated_outage_minutes_30d:.1f}` total window incident minutes (`{sig.major_critical_outage_minutes_30d:.1f}` major/critical min) · **MTTR:** `{mttr_str}` · **Est. SLA:** `{sig.estimated_sla_pct_30d:.3f}%`"
            )
        else:
            lines.append(f"- **Unavailable Reason:** {sig.error_reason or 'Endpoint unavailable'}")
        if sig.risk_flags:
            lines.append(f"- **Risk Flags:** {', '.join(f'`{f}`' for f in sig.risk_flags)}")
        lines.append("")

    if warnings:
        lines.append("## Run Warnings")
        lines.append("")
        for w in warnings:
            lines.append(f"- {w}")
        lines.append("")

    lines.append("---")
    lines.append(
        "_Generated by `saas-ai-statuspage-incident-radar-mcp` using strictly official public Statuspage v2 JSON endpoints (`/api/v2/summary.json`, `/api/v2/incidents.json`) with DNS-pinned HTTPS SSRF protection, 32 MiB bounded reads, Zero-PII scrubbing, and non-bypass error handling._"
    )
    lines.append("")
    return "\n".join(lines)


class StatuspageRadarEngine:
    """Fetches official Statuspage v2 JSON endpoints and computes 0-100 health & SLA signals."""

    def __init__(
        self,
        fetcher: Optional[SafeStatuspageFetcher] = None,
        now_fn: Optional[Callable[[], dt.datetime]] = None,
    ) -> None:
        self._fetcher = fetcher
        self._now_fn = now_fn

    def _get_fetcher(self, config: RadarConfig) -> SafeStatuspageFetcher:
        if self._fetcher is not None:
            return self._fetcher
        return SafeStatuspageFetcher(
            user_agent=config.user_agent,
            allow_custom_hosts=config.allow_custom_urls,
        )

    @staticmethod
    def _sort_signals(
        signals: List[VendorIncidentSignal], sort_by: str
    ) -> List[VendorIncidentSignal]:
        if sort_by == "health_desc":
            return sorted(
                signals,
                key=lambda s: (
                    1 if s.operational_health_score is not None else 0,
                    s.operational_health_score if s.operational_health_score is not None else -1.0,
                    -s.estimated_outage_minutes_30d,
                ),
                reverse=True,
            )
        if sort_by == "outage_minutes_desc":
            return sorted(
                signals,
                key=lambda s: (
                    s.estimated_outage_minutes_30d,
                    s.incidents_last_30d,
                    s.active_incidents_count,
                ),
                reverse=True,
            )
        if sort_by == "incidents_30d_desc":
            return sorted(
                signals,
                key=lambda s: (
                    s.incidents_last_30d,
                    s.incidents_last_7d,
                    s.estimated_outage_minutes_30d,
                ),
                reverse=True,
            )
        if sort_by == "vendor_asc":
            return sorted(signals, key=lambda s: s.vendor_name.lower())

        # Default: risk_first (active outages / degraded / lowest health first, unavailable after or flagged)
        def _risk_key(s: VendorIncidentSignal) -> Tuple[int, float, int, str]:
            tier_priority = {
                "OUTAGE": 0,
                "DEGRADED": 1,
                "UNAVAILABLE": 2,
                "MAINTENANCE": 3,
                "HEALTHY": 4,
            }.get(s.status_tier, 5)
            score_val = (
                float(s.operational_health_score)
                if s.operational_health_score is not None
                else 50.0
            )
            return (
                tier_priority,
                score_val,
                -s.active_incidents_count,
                s.vendor_name.lower(),
            )

        return sorted(signals, key=_risk_key)

    def _evaluate_vendor(
        self,
        *,
        target: VendorTarget,
        config: RadarConfig,
        fetcher: SafeStatuspageFetcher,
        now: dt.datetime,
        warnings: List[str],
    ) -> VendorIncidentSignal:
        base_url = target.base_url.rstrip("/")
        summary_url = f"{base_url}/api/v2/summary.json"
        incidents_url = f"{base_url}/api/v2/incidents.json"
        allow_custom = config.allow_custom_urls if target.is_custom else False
        sources_queried: List[str] = []

        def _unavailable(reason: str, risk_flag: str) -> VendorIncidentSignal:
            clean_reason = scrub_pii_text(reason)
            warnings.append(f"{target.vendor_name} ({base_url}): {clean_reason}")
            return VendorIncidentSignal(
                vendor_id=target.vendor_id,
                vendor_name=target.vendor_name,
                category=target.category,
                is_custom_url=target.is_custom,
                statuspage_url=base_url,
                summary_endpoint=summary_url,
                incidents_endpoint=incidents_url,
                endpoint_available=False,
                page_updated_at=None,
                operational_health_score=None,
                health_grade="UNKNOWN",
                status_tier="UNAVAILABLE",
                status_indicator="unavailable",
                status_description="Endpoint unavailable (no bypass attempted)",
                active_incident_severity="none",
                active_incidents_count=0,
                stale_open_incidents_count=0,
                total_components=0,
                operational_components_count=0,
                degraded_component_count=0,
                degraded_components=[],
                lookback_days=config.lookback_days,
                incidents_last_7d=0,
                incidents_last_30d=0,
                critical_incidents_30d=0,
                major_incidents_30d=0,
                minor_incidents_30d=0,
                maintenance_events_30d=0,
                estimated_outage_minutes_30d=0.0,
                major_critical_outage_minutes_30d=0.0,
                mttr_minutes_30d=None,
                estimated_sla_pct_30d=None,
                score_breakdown={},
                active_incidents=[],
                recent_incidents=[],
                risk_flags=[risk_flag],
                error_reason=clean_reason,
                sources_queried=sources_queried,
            )

        try:
            summary_res = fetcher.get_json_with_meta(
                summary_url, allow_custom_hosts=allow_custom
            )
            sources_queried.append(summary_url)
            summary_data = summary_res.data if isinstance(summary_res.data, dict) else {}
        except SSRFBlockedError as exc:
            return _unavailable(str(exc), "ssrf_blocked")
        except EndpointBlockedError as exc:
            return _unavailable(str(exc), "endpoint_blocked_no_bypass")
        except HttpNotFoundError as exc:
            return _unavailable(str(exc), "endpoint_not_found")
        except RateLimitError as exc:
            return _unavailable(str(exc), "rate_limited")
        except FetchError as exc:
            return _unavailable(str(exc), "endpoint_fetch_failed")

        # Validate Statuspage v2 summary structure
        page_meta = summary_data.get("page") if isinstance(summary_data.get("page"), dict) else {}
        status_meta = (
            summary_data.get("status") if isinstance(summary_data.get("status"), dict) else {}
        )
        if not page_meta and not status_meta and "components" not in summary_data:
            return _unavailable(
                "Response JSON does not match Statuspage v2 summary schema.",
                "invalid_statuspage_schema",
            )

        vendor_name = target.vendor_name
        if target.is_custom and page_meta.get("name"):
            vendor_name = scrub_pii_text(page_meta.get("name"), max_len=100) or vendor_name
        page_updated_at = scrub_pii_text(page_meta.get("updated_at"), max_len=64) or None

        raw_indicator = str(status_meta.get("indicator") or "none").strip().lower()
        status_indicator = normalize_severity(raw_indicator)
        if raw_indicator == "maintenance":
            status_indicator = "maintenance"
        status_description = (
            scrub_pii_text(status_meta.get("description"), max_len=200)
            or "Status reported"
        )

        # Fetch /api/v2/incidents.json for 30d history (graceful fallback to summary.incidents)
        raw_incidents: List[Dict[str, Any]] = []
        summary_incidents = summary_data.get("incidents")
        if isinstance(summary_incidents, list):
            raw_incidents.extend(x for x in summary_incidents if isinstance(x, dict))

        if config.include_incidents_history:
            try:
                inc_res = fetcher.get_json_with_meta(
                    incidents_url, allow_custom_hosts=allow_custom
                )
                sources_queried.append(incidents_url)
                inc_data = inc_res.data if isinstance(inc_res.data, dict) else {}
                hist_list = inc_data.get("incidents")
                if isinstance(hist_list, list):
                    raw_incidents.extend(x for x in hist_list if isinstance(x, dict))
            except FetchError as exc:
                warnings.append(
                    f"{vendor_name}: /api/v2/incidents.json unavailable ({scrub_pii_text(exc)}); using summary incidents only."
                )

        # Deduplicate incidents by id (prefer richer dict)
        dedup_incidents: Dict[str, Dict[str, Any]] = {}
        for idx, inc in enumerate(raw_incidents):
            inc_id = str(inc.get("id") or f"anon-{idx}-{inc.get('name', '')}")
            if inc_id not in dedup_incidents:
                dedup_incidents[inc_id] = inc

        # Process components
        raw_components = summary_data.get("components")
        all_comps = [c for c in raw_components if isinstance(c, dict)] if isinstance(raw_components, list) else []
        # Exclude pure group containers when leaf components exist
        leaf_comps = [c for c in all_comps if not bool(c.get("group", False))]
        eval_comps = leaf_comps if leaf_comps else all_comps

        comp_name_by_id: Dict[str, str] = {
            str(c.get("id")): scrub_pii_text(c.get("name"), max_len=120)
            for c in all_comps
            if c.get("id") and c.get("name")
        }

        degraded_components: List[Dict[str, Any]] = []
        operational_count = 0
        degraded_perf_count = 0
        partial_outage_count = 0
        major_outage_count = 0
        maintenance_comp_count = 0

        for comp in eval_comps:
            comp_status = str(comp.get("status") or "operational").strip().lower()
            if comp_status == "operational":
                operational_count += 1
                continue
            if comp_status == "degraded_performance":
                degraded_perf_count += 1
            elif comp_status == "partial_outage":
                partial_outage_count += 1
            elif comp_status == "major_outage":
                major_outage_count += 1
            elif comp_status == "under_maintenance":
                maintenance_comp_count += 1
            else:
                degraded_perf_count += 1

            if config.include_degraded_components:
                group_id = str(comp.get("group_id") or "")
                degraded_components.append(
                    {
                        "name": scrub_pii_text(comp.get("name"), max_len=120),
                        "status": comp_status,
                        "group_name": comp_name_by_id.get(group_id, "") if group_id else "",
                        "updated_at": scrub_pii_text(comp.get("updated_at"), max_len=64) or None,
                    }
                )

        if degraded_components:
            comp_sev_rank = {
                "major_outage": 0,
                "partial_outage": 1,
                "degraded_performance": 2,
                "under_maintenance": 3,
            }
            degraded_components.sort(
                key=lambda c: (comp_sev_rank.get(c["status"], 4), c["name"].lower())
            )
            degraded_components = degraded_components[:MAX_DEGRADED_COMPONENT_ITEMS]

        total_components = len(eval_comps)
        degraded_component_count = total_components - operational_count

        # Analyze incidents in lookback window + active incidents
        window_start = now - dt.timedelta(days=config.lookback_days)
        window_7d_start = now - dt.timedelta(days=7)
        now_ts = now.timestamp()
        win_start_ts = window_start.timestamp()

        active_incidents: List[Dict[str, Any]] = []
        recent_incidents: List[Dict[str, Any]] = []
        active_sev = "none"
        stale_open_count = 0

        incidents_last_7d = 0
        incidents_last_30d = 0
        critical_30d = 0
        major_30d = 0
        minor_30d = 0
        maintenance_30d = 0

        all_outage_intervals: List[Tuple[float, float]] = []
        major_crit_intervals: List[Tuple[float, float]] = []
        resolved_durations_min: List[float] = []

        # Sort incidents newest first
        def _inc_sort_ts(item: Dict[str, Any]) -> float:
            dt_obj = parse_iso_utc(item.get("started_at") or item.get("created_at") or item.get("updated_at"))
            return dt_obj.timestamp() if dt_obj else 0.0

        sorted_incidents = sorted(dedup_incidents.values(), key=_inc_sort_ts, reverse=True)

        for inc in sorted_incidents:
            inc_status = str(inc.get("status") or "investigating").strip().lower()
            inc_impact = normalize_severity(inc.get("impact"))
            started_dt = parse_iso_utc(inc.get("started_at") or inc.get("created_at"))
            resolved_dt = parse_iso_utc(inc.get("resolved_at"))
            updated_dt = parse_iso_utc(inc.get("updated_at"))

            updates = inc.get("incident_updates")
            latest_update_body = ""
            if isinstance(updates, list) and updates and isinstance(updates[0], dict):
                latest_update_body = scrub_pii_text(updates[0].get("body"), max_len=280)

            inc_summary = strip_pii_fields(
                {
                    "id": str(inc.get("id") or ""),
                    "name": scrub_pii_text(inc.get("name"), max_len=200),
                    "status": inc_status,
                    "impact": inc_impact,
                    "started_at": started_dt.isoformat() if started_dt else None,
                    "resolved_at": resolved_dt.isoformat() if resolved_dt else None,
                    "updated_at": updated_dt.isoformat() if updated_dt else None,
                    "shortlink": scrub_pii_text(inc.get("shortlink"), max_len=200) or None,
                    "latest_update": latest_update_body or None,
                }
            )

            is_active = inc_status not in RESOLVED_STATUSES and resolved_dt is None
            if is_active:
                active_incidents.append(inc_summary)
                active_sev = max_severity(active_sev, inc_impact)
                if started_dt is not None and (now - started_dt).total_seconds() > 72 * 3600:
                    stale_open_count += 1

            # Window membership check
            effective_end = resolved_dt or now
            if started_dt is None:
                continue

            if effective_end >= window_start and started_dt <= now:
                if inc_impact == "maintenance":
                    maintenance_30d += 1
                else:
                    incidents_last_30d += 1
                    if started_dt >= window_7d_start:
                        incidents_last_7d += 1
                    if inc_impact == "critical":
                        critical_30d += 1
                    elif inc_impact == "major":
                        major_30d += 1
                    elif inc_impact == "minor":
                        minor_30d += 1

                    if inc_impact in ("minor", "major", "critical"):
                        clipped_start = max(win_start_ts, started_dt.timestamp())
                        clipped_end = min(now_ts, effective_end.timestamp())
                        if clipped_end > clipped_start:
                            all_outage_intervals.append((clipped_start, clipped_end))
                            if inc_impact in ("major", "critical"):
                                major_crit_intervals.append((clipped_start, clipped_end))

                    if resolved_dt is not None and resolved_dt >= started_dt and inc_impact in ("minor", "major", "critical"):
                        resolved_durations_min.append(
                            (resolved_dt - started_dt).total_seconds() / 60.0
                        )

                if len(recent_incidents) < MAX_RECENT_INCIDENT_ITEMS:
                    recent_incidents.append(inc_summary)

        # Also check scheduled_maintenances from summary for active maintenance
        sched_maints = summary_data.get("scheduled_maintenances")
        if isinstance(sched_maints, list):
            for maint in sched_maints:
                if not isinstance(maint, dict):
                    continue
                m_status = str(maint.get("status") or "").strip().lower()
                if m_status == "in_progress":
                    active_sev = max_severity(active_sev, "maintenance")

        estimated_outage_minutes_30d = merge_intervals(all_outage_intervals)
        major_critical_outage_minutes_30d = merge_intervals(major_crit_intervals)
        minor_only_outage_minutes_30d = max(
            0.0, round(estimated_outage_minutes_30d - major_critical_outage_minutes_30d, 2)
        )
        mttr_minutes_30d = (
            round(sum(resolved_durations_min) / len(resolved_durations_min), 1)
            if resolved_durations_min
            else None
        )

        # Score the 4 pillars
        cur_score, cur_bd = score_current_status(
            status_indicator=status_indicator,
            active_incident_severity=active_sev,
            active_incidents_count=len(active_incidents),
            stale_open_incidents_count=stale_open_count,
        )
        comp_score, comp_bd = score_component_availability(
            total_components=total_components,
            degraded_performance_count=degraded_perf_count,
            partial_outage_count=partial_outage_count,
            major_outage_count=major_outage_count,
            under_maintenance_count=maintenance_comp_count,
            current_status_score=cur_score,
            status_indicator=status_indicator,
        )
        cadence_score, cadence_bd = score_incident_cadence(
            incidents_last_7d=incidents_last_7d,
            critical_incidents_30d=critical_30d,
            major_incidents_30d=major_30d,
            minor_incidents_30d=minor_30d,
        )
        sla_score, sla_bd = score_sla_resilience(
            major_critical_outage_minutes_30d=major_critical_outage_minutes_30d,
            minor_only_outage_minutes_30d=minor_only_outage_minutes_30d,
            mttr_minutes_30d=mttr_minutes_30d,
            lookback_days=config.lookback_days,
        )

        overall_score, grade, status_tier = compute_overall_operational_health(
            current_status_score=cur_score,
            component_availability_score=comp_score,
            incident_cadence_score=cadence_score,
            sla_resilience_score=sla_score,
            status_indicator=status_indicator,
            active_incident_severity=active_sev,
            degraded_component_count=degraded_component_count,
            active_incidents_count=len(active_incidents),
        )

        risk_flags: List[str] = []
        if SEVERITY_RANK.get(active_sev, 0) >= SEVERITY_RANK["major"] or status_indicator in ("major", "critical"):
            risk_flags.append("active_major_or_critical_outage")
        elif len(active_incidents) > 0 or status_indicator == "minor":
            risk_flags.append("active_minor_degradation")
        if stale_open_count > 0:
            risk_flags.append("stale_unresolved_incident_gt_72h")
        if major_outage_count > 0 or partial_outage_count > 0:
            risk_flags.append("component_outage_detected")
        elif degraded_perf_count > 0:
            risk_flags.append("component_degraded_performance")
        if incidents_last_7d >= 3:
            risk_flags.append("elevated_7d_incident_burst")
        if major_critical_outage_minutes_30d >= 60.0:
            risk_flags.append("sla_budget_pressure_30d")

        return VendorIncidentSignal(
            vendor_id=target.vendor_id,
            vendor_name=vendor_name,
            category=target.category,
            is_custom_url=target.is_custom,
            statuspage_url=base_url,
            summary_endpoint=summary_url,
            incidents_endpoint=incidents_url,
            endpoint_available=True,
            page_updated_at=page_updated_at,
            operational_health_score=overall_score,
            health_grade=grade,
            status_tier=status_tier,
            status_indicator=status_indicator,
            status_description=status_description,
            active_incident_severity=active_sev,
            active_incidents_count=len(active_incidents),
            stale_open_incidents_count=stale_open_count,
            total_components=total_components,
            operational_components_count=operational_count,
            degraded_component_count=degraded_component_count,
            degraded_components=degraded_components,
            lookback_days=config.lookback_days,
            incidents_last_7d=incidents_last_7d,
            incidents_last_30d=incidents_last_30d,
            critical_incidents_30d=critical_30d,
            major_incidents_30d=major_30d,
            minor_incidents_30d=minor_30d,
            maintenance_events_30d=maintenance_30d,
            estimated_outage_minutes_30d=estimated_outage_minutes_30d,
            major_critical_outage_minutes_30d=major_critical_outage_minutes_30d,
            mttr_minutes_30d=mttr_minutes_30d,
            estimated_sla_pct_30d=sla_bd["estimated_sla_pct_30d"],
            score_breakdown={
                "current_status_score": cur_score,
                "component_availability_score": comp_score,
                "incident_cadence_score": cadence_score,
                "sla_resilience_score": sla_score,
                "details": {
                    "current_status": cur_bd,
                    "components": comp_bd,
                    "cadence": cadence_bd,
                    "sla": sla_bd,
                },
            },
            active_incidents=active_incidents,
            recent_incidents=recent_incidents,
            risk_flags=risk_flags,
            error_reason=None,
            sources_queried=sources_queried,
        )

    def run(self, config: RadarConfig) -> RadarRunResult:
        """Execute a complete Statuspage v2 outage & SLA scan across configured vendors."""
        now = _utc_now(self._now_fn)
        fetcher = self._get_fetcher(config)
        ledger = BillingLedger(max_budget_usd=config.max_budget_usd)
        warnings: List[str] = []

        if not ledger.charge(EVENT_ACTOR_START, 1):
            warnings.append("PPE budget cap exhausted before actor-start.")
            brief = _build_markdown_brief(
                run_timestamp=now.isoformat(),
                lookback_days=config.lookback_days,
                signals=[],
                warnings=warnings,
                billing=ledger.to_dict(),
            )
            return RadarRunResult(
                run_timestamp=now.isoformat(),
                total_targets_requested=0,
                total_checked=0,
                total_returned=0,
                lookback_days=config.lookback_days,
                warnings=warnings,
                signals=[],
                billing=ledger.to_dict(),
                markdown_brief=brief,
            )

        targets = resolve_vendor_targets(
            vendors=config.vendors,
            custom_urls=config.custom_statuspage_urls,
            max_vendors=config.max_vendors,
        )
        raw_signals: List[VendorIncidentSignal] = []
        checked_count = 0

        for target in targets:
            if not ledger.can_afford(EVENT_VENDOR_STATUS_CHECKED, 1):
                warnings.append(
                    f"Soft budget cap reached (${ledger.total_usd:.4f}); stopped before checking '{target.vendor_id}'."
                )
                break

            ledger.charge(EVENT_VENDOR_STATUS_CHECKED, 1)
            checked_count += 1

            signal = self._evaluate_vendor(
                target=target,
                config=config,
                fetcher=fetcher,
                now=now,
                warnings=warnings,
            )

            # Apply filters
            if config.only_degraded_or_active:
                is_disrupted = (
                    not signal.endpoint_available
                    or signal.status_tier in ("DEGRADED", "OUTAGE", "MAINTENANCE")
                    or signal.active_incidents_count > 0
                    or signal.degraded_component_count > 0
                )
                if not is_disrupted:
                    continue

            if config.min_health_score > 0:
                if (
                    signal.operational_health_score is None
                    or signal.operational_health_score < config.min_health_score
                ):
                    continue

            if not ledger.charge(EVENT_INCIDENT_SIGNAL_EMITTED, 1):
                warnings.append(
                    f"Soft budget cap reached (${ledger.total_usd:.4f}); omitted signal emission for '{target.vendor_id}'."
                )
                break

            raw_signals.append(signal)

        sorted_signals = self._sort_signals(raw_signals, config.sort_by)
        billing_dict = ledger.to_dict()
        brief = _build_markdown_brief(
            run_timestamp=now.isoformat(),
            lookback_days=config.lookback_days,
            signals=sorted_signals,
            warnings=warnings,
            billing=billing_dict,
        )

        return RadarRunResult(
            run_timestamp=now.isoformat(),
            total_targets_requested=len(targets),
            total_checked=checked_count,
            total_returned=len(sorted_signals),
            lookback_days=config.lookback_days,
            warnings=warnings,
            signals=sorted_signals,
            billing=billing_dict,
            markdown_brief=brief,
        )

    def lookup_vendor(
        self,
        vendor: str,
        *,
        include_incidents_history: bool = True,
        lookback_days: int = 30,
        allow_custom_urls: bool = True,
        max_budget_usd: Optional[float] = None,
        user_agent: str = "",
    ) -> Dict[str, Any]:
        """Single-vendor convenience lookup for MCP tools."""
        is_url = "://" in vendor or "." in vendor
        config = RadarConfig.from_input(
            {
                "vendors": [] if is_url else [vendor],
                "custom_statuspage_urls": [vendor] if is_url else [],
                "allow_custom_urls": allow_custom_urls,
                "include_incidents_history": include_incidents_history,
                "lookback_days": lookback_days,
                "max_vendors": 1,
                "max_budget_usd": max_budget_usd,
                "user_agent": user_agent,
            }
        )
        result = self.run(config)
        return result.to_summary_dict()
