"""Deterministic 0-100 operational health, outage cadence & SLA scoring."""

from __future__ import annotations

import datetime as dt
import math
from typing import Any, Dict, Iterable, List, Optional, Tuple

SEVERITY_RANK: Dict[str, int] = {
    "none": 0,
    "maintenance": 1,
    "minor": 2,
    "major": 3,
    "critical": 4,
}

RESOLVED_STATUSES = frozenset({"resolved", "postmortem", "completed"})


def _clamp_100(value: float) -> float:
    return round(max(0.0, min(100.0, float(value))), 1)


def normalize_severity(raw: Any) -> str:
    val = str(raw or "").strip().lower()
    if val in SEVERITY_RANK:
        return val
    if val in ("degraded_performance", "partial_outage"):
        return "minor"
    if val in ("major_outage",):
        return "major"
    return "none"


def max_severity(left: str, right: str) -> str:
    l_norm = normalize_severity(left)
    r_norm = normalize_severity(right)
    return l_norm if SEVERITY_RANK[l_norm] >= SEVERITY_RANK[r_norm] else r_norm


def merge_intervals(intervals: Iterable[Tuple[float, float]]) -> float:
    """Merge overlapping (start_epoch, end_epoch) intervals and return total minutes."""
    valid: List[Tuple[float, float]] = [
        (s, e) for s, e in intervals if e > s
    ]
    if not valid:
        return 0.0
    valid.sort(key=lambda pair: pair[0])
    merged: List[Tuple[float, float]] = [valid[0]]
    for start, end in valid[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    total_seconds = sum(end - start for start, end in merged)
    return round(total_seconds / 60.0, 2)


def score_current_status(
    *,
    status_indicator: str,
    active_incident_severity: str,
    active_incidents_count: int,
    stale_open_incidents_count: int,
) -> Tuple[float, Dict[str, Any]]:
    """Compute 0-100 Current Operational Status score."""
    effective_sev = max_severity(status_indicator, active_incident_severity)
    base_map = {
        "none": 100.0,
        "maintenance": 88.0,
        "minor": 62.0,
        "major": 25.0,
        "critical": 0.0,
    }
    base = base_map.get(effective_sev, 100.0)
    fresh_active = max(0, active_incidents_count - stale_open_incidents_count)
    extra_active_penalty = min(15.0, max(0, fresh_active - 1) * 5.0)
    stale_penalty = min(8.0, stale_open_incidents_count * 2.0) if effective_sev != "none" else 0.0
    score = _clamp_100(base - extra_active_penalty - stale_penalty)
    return score, {
        "effective_severity": effective_sev,
        "base_pts": base,
        "extra_active_penalty": extra_active_penalty,
        "stale_penalty": stale_penalty,
    }


def score_component_availability(
    *,
    total_components: int,
    degraded_performance_count: int,
    partial_outage_count: int,
    major_outage_count: int,
    under_maintenance_count: int,
    current_status_score: float,
    status_indicator: str,
) -> Tuple[float, Dict[str, Any]]:
    """Compute 0-100 Component Availability score."""
    if total_components <= 0:
        fallback = 100.0 if status_indicator == "none" else current_status_score
        return _clamp_100(fallback), {
            "total_components": 0,
            "weighted_disruption_units": 0.0,
            "fallback_used": True,
        }

    weighted_units = (
        major_outage_count * 1.0
        + partial_outage_count * 0.6
        + degraded_performance_count * 0.35
        + under_maintenance_count * 0.1
    )
    # Apply both proportional impact and a small absolute floor penalty so huge 400-component pages still surface degraded services
    ratio_penalty = (weighted_units / max(1, total_components)) * 100.0
    absolute_penalty = min(
        35.0,
        major_outage_count * 14.0
        + partial_outage_count * 8.0
        + degraded_performance_count * 3.5
        + under_maintenance_count * 0.5,
    )
    score = _clamp_100(100.0 - max(ratio_penalty, absolute_penalty))
    return score, {
        "total_components": total_components,
        "weighted_disruption_units": round(weighted_units, 2),
        "ratio_penalty": round(ratio_penalty, 2),
        "absolute_penalty": round(absolute_penalty, 2),
        "fallback_used": False,
    }


def score_incident_cadence(
    *,
    incidents_last_7d: int,
    critical_incidents_30d: int,
    major_incidents_30d: int,
    minor_incidents_30d: int,
) -> Tuple[float, Dict[str, Any]]:
    """Compute 0-100 Incident Cadence & Stability score over the lookback window."""
    severity_penalty = (
        critical_incidents_30d * 25.0
        + major_incidents_30d * 12.0
        + minor_incidents_30d * 4.0
    )
    burst_penalty = min(15.0, max(0, incidents_last_7d - 1) * 3.0)
    score = _clamp_100(100.0 - severity_penalty - burst_penalty)
    return score, {
        "severity_penalty": round(severity_penalty, 1),
        "burst_7d_penalty": round(burst_penalty, 1),
    }


def score_sla_resilience(
    *,
    major_critical_outage_minutes_30d: float,
    minor_only_outage_minutes_30d: float,
    mttr_minutes_30d: Optional[float],
    lookback_days: int,
) -> Tuple[float, Dict[str, Any]]:
    """Compute 0-100 SLA Resilience score from merged outage minutes and MTTR."""
    # Major/critical downtime hits SLA hard; minor degradation is weighted at 15% and capped at 25 pts if long-running
    effective_downtime = major_critical_outage_minutes_30d + min(
        360.0, minor_only_outage_minutes_30d * 0.15
    )

    if effective_downtime <= 0:
        downtime_penalty = 0.0
    else:
        # 15m -> ~14 pts, 60m -> ~26 pts, 240m -> ~46 pts, 1440m -> ~76 pts
        downtime_penalty = min(85.0, 14.0 * math.log2(1.0 + effective_downtime / 15.0))

    mttr_penalty = 0.0
    if mttr_minutes_30d is not None and mttr_minutes_30d > 30.0:
        mttr_penalty = min(15.0, (mttr_minutes_30d - 30.0) / 30.0 * 3.0)

    total_window_minutes = max(1, lookback_days) * 1440.0
    sla_weighted_downtime = major_critical_outage_minutes_30d + (
        minor_only_outage_minutes_30d * 0.15
    )
    estimated_sla_pct = round(
        max(0.0, min(100.0, 100.0 * (1.0 - sla_weighted_downtime / total_window_minutes))),
        3,
    )

    score = _clamp_100(100.0 - downtime_penalty - mttr_penalty)
    return score, {
        "effective_downtime_minutes": round(effective_downtime, 2),
        "sla_weighted_downtime_minutes": round(sla_weighted_downtime, 2),
        "downtime_penalty": round(downtime_penalty, 1),
        "mttr_penalty": round(mttr_penalty, 1),
        "estimated_sla_pct_30d": estimated_sla_pct,
    }


def compute_overall_operational_health(
    *,
    current_status_score: float,
    component_availability_score: float,
    incident_cadence_score: float,
    sla_resilience_score: float,
    status_indicator: str,
    active_incident_severity: str,
    degraded_component_count: int,
    active_incidents_count: int,
) -> Tuple[float, str, str]:
    """Combine 4 operational health pillars into (overall_score, grade, status_tier)."""
    overall = _clamp_100(
        0.40 * current_status_score
        + 0.20 * component_availability_score
        + 0.20 * incident_cadence_score
        + 0.20 * sla_resilience_score
    )

    if overall >= 90.0:
        grade = "A"
    elif overall >= 75.0:
        grade = "B"
    elif overall >= 60.0:
        grade = "C"
    elif overall >= 40.0:
        grade = "D"
    else:
        grade = "F"

    eff_sev = max_severity(status_indicator, active_incident_severity)
    if eff_sev in ("major", "critical"):
        tier = "OUTAGE"
    elif eff_sev == "minor" or degraded_component_count > 0 or active_incidents_count > 0:
        tier = "DEGRADED"
    elif eff_sev == "maintenance":
        tier = "MAINTENANCE"
    else:
        tier = "HEALTHY"

    return overall, grade, tier


def parse_iso_utc(raw: Any) -> Optional[dt.datetime]:
    text = str(raw or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)
