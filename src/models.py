"""Data models, curated Statuspage v2 vendor catalog, Zero-PII scrubbers, and config."""

from __future__ import annotations

import math
import re
import urllib.parse
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, FrozenSet, Iterable, List, Mapping, Optional, Tuple

DEFAULT_USER_AGENT: str = (
    "DevPulseLabs saas-ai-statuspage-incident-radar-mcp/0.1.0 support@devpulselabs.org"
)

DEFAULT_VENDORS: Tuple[str, ...] = (
    "github",
    "cloudflare",
    "openai",
    "anthropic",
    "vercel",
    "supabase",
)

SUPPORTED_SORT_MODES: Tuple[str, ...] = (
    "risk_first",
    "health_desc",
    "outage_minutes_desc",
    "incidents_30d_desc",
    "vendor_asc",
)


@dataclass(frozen=True)
class VendorPreset:
    """Curated public Statuspage v2 vendor metadata."""

    vendor_id: str
    vendor_name: str
    category: str
    base_url: str
    hostname: str


CURATED_VENDORS: Dict[str, VendorPreset] = {
    "github": VendorPreset(
        vendor_id="github",
        vendor_name="GitHub",
        category="DevOps",
        base_url="https://www.githubstatus.com",
        hostname="www.githubstatus.com",
    ),
    "cloudflare": VendorPreset(
        vendor_id="cloudflare",
        vendor_name="Cloudflare",
        category="Cloud",
        base_url="https://www.cloudflarestatus.com",
        hostname="www.cloudflarestatus.com",
    ),
    "openai": VendorPreset(
        vendor_id="openai",
        vendor_name="OpenAI",
        category="AI",
        base_url="https://status.openai.com",
        hostname="status.openai.com",
    ),
    "anthropic": VendorPreset(
        vendor_id="anthropic",
        vendor_name="Anthropic (Claude)",
        category="AI",
        base_url="https://status.claude.com",
        hostname="status.claude.com",
    ),
    "vercel": VendorPreset(
        vendor_id="vercel",
        vendor_name="Vercel",
        category="Cloud",
        base_url="https://www.vercel-status.com",
        hostname="www.vercel-status.com",
    ),
    "supabase": VendorPreset(
        vendor_id="supabase",
        vendor_name="Supabase",
        category="Cloud",
        base_url="https://status.supabase.com",
        hostname="status.supabase.com",
    ),
    "sentry": VendorPreset(
        vendor_id="sentry",
        vendor_name="Sentry",
        category="DevOps",
        base_url="https://status.sentry.io",
        hostname="status.sentry.io",
    ),
    "twilio": VendorPreset(
        vendor_id="twilio",
        vendor_name="Twilio",
        category="Cloud",
        base_url="https://status.twilio.com",
        hostname="status.twilio.com",
    ),
    "atlassian": VendorPreset(
        vendor_id="atlassian",
        vendor_name="Atlassian",
        category="SaaS",
        base_url="https://status.atlassian.com",
        hostname="status.atlassian.com",
    ),
    "digitalocean": VendorPreset(
        vendor_id="digitalocean",
        vendor_name="DigitalOcean",
        category="Cloud",
        base_url="https://status.digitalocean.com",
        hostname="status.digitalocean.com",
    ),
    "render": VendorPreset(
        vendor_id="render",
        vendor_name="Render",
        category="Cloud",
        base_url="https://status.render.com",
        hostname="status.render.com",
    ),
    "netlify": VendorPreset(
        vendor_id="netlify",
        vendor_name="Netlify",
        category="Cloud",
        base_url="https://www.netlifystatus.com",
        hostname="www.netlifystatus.com",
    ),
    "mongodb": VendorPreset(
        vendor_id="mongodb",
        vendor_name="MongoDB Atlas",
        category="Cloud",
        base_url="https://status.cloud.mongodb.com",
        hostname="status.cloud.mongodb.com",
    ),
    "snowflake": VendorPreset(
        vendor_id="snowflake",
        vendor_name="Snowflake",
        category="Cloud",
        base_url="https://status.snowflake.com",
        hostname="status.snowflake.com",
    ),
    "circleci": VendorPreset(
        vendor_id="circleci",
        vendor_name="CircleCI",
        category="DevOps",
        base_url="https://status.circleci.com",
        hostname="status.circleci.com",
    ),
    "npm": VendorPreset(
        vendor_id="npm",
        vendor_name="npm Registry",
        category="DevOps",
        base_url="https://status.npmjs.org",
        hostname="status.npmjs.org",
    ),
    "pypi": VendorPreset(
        vendor_id="pypi",
        vendor_name="PyPI",
        category="DevOps",
        base_url="https://status.python.org",
        hostname="status.python.org",
    ),
    "discord": VendorPreset(
        vendor_id="discord",
        vendor_name="Discord",
        category="SaaS",
        base_url="https://discordstatus.com",
        hostname="discordstatus.com",
    ),
    "figma": VendorPreset(
        vendor_id="figma",
        vendor_name="Figma",
        category="SaaS",
        base_url="https://status.figma.com",
        hostname="status.figma.com",
    ),
    "launchdarkly": VendorPreset(
        vendor_id="launchdarkly",
        vendor_name="LaunchDarkly",
        category="DevOps",
        base_url="https://status.launchdarkly.com",
        hostname="status.launchdarkly.com",
    ),
    "coinbase": VendorPreset(
        vendor_id="coinbase",
        vendor_name="Coinbase",
        category="Payment",
        base_url="https://status.coinbase.com",
        hostname="status.coinbase.com",
    ),
}

VENDOR_ALIASES: Dict[str, str] = {
    "claude": "anthropic",
    "gh": "github",
    "githubstatus": "github",
    "cf": "cloudflare",
    "cloudflarestatus": "cloudflare",
    "do": "digitalocean",
    "mongo": "mongodb",
    "mongodb-atlas": "mongodb",
    "ld": "launchdarkly",
    "npmjs": "npm",
    "python": "pypi",
    "vercel-status": "vercel",
}

CURATED_ALLOWED_HOSTS: FrozenSet[str] = frozenset(
    {preset.hostname for preset in CURATED_VENDORS.values()}
    | {"githubstatus.com", "cloudflarestatus.com", "vercel-status.com", "netlifystatus.com", "status.anthropic.com"}
)

HOST_TO_VENDOR_ID: Dict[str, str] = {
    preset.hostname: preset.vendor_id for preset in CURATED_VENDORS.values()
}
HOST_TO_VENDOR_ID.update(
    {
        "githubstatus.com": "github",
        "cloudflarestatus.com": "cloudflare",
        "vercel-status.com": "vercel",
        "netlifystatus.com": "netlify",
        "status.anthropic.com": "anthropic",
    }
)

PII_FIELD_NAMES = frozenset(
    {
        "email",
        "author_email",
        "committer_email",
        "maintainer_email",
        "contact_email",
        "phone",
        "phone_number",
        "mobile",
        "address",
        "street_address",
        "mailing_address",
        "home_address",
        "ssn",
    }
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_ZIP_PLUS4_RE = re.compile(r"\b\d{5}-\d{4}\b")
_STREET_ADDRESS_RE = re.compile(
    r"\b\d{1,5}\s+[A-Za-z0-9.\s]{2,35}\s+(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Court|Ct|Way)\b\.?",
    re.IGNORECASE,
)


def sanitize_user_agent(raw: Optional[str]) -> str:
    """Return a clean descriptive User-Agent string with control chars stripped."""
    if not raw or not isinstance(raw, str):
        return DEFAULT_USER_AGENT
    no_ctrl = "".join(ch if ord(ch) >= 32 else " " for ch in raw)
    cleaned = " ".join(no_ctrl.split()).strip()
    if len(cleaned) < 5:
        return DEFAULT_USER_AGENT
    return cleaned


def scrub_pii_text(value: Any, max_len: int = 800) -> str:
    """Scrub emails, phone numbers, SSNs, postal ZIP+4, and street addresses."""
    if value is None:
        return ""
    text = " ".join(str(value).split()).strip()
    if not text:
        return ""
    text = _EMAIL_RE.sub("[REDACTED-EMAIL]", text)
    text = _PHONE_RE.sub("[REDACTED-PHONE]", text)
    text = _SSN_RE.sub("[REDACTED-ID]", text)
    text = _ZIP_PLUS4_RE.sub("[REDACTED-POSTAL]", text)
    text = _STREET_ADDRESS_RE.sub("[REDACTED-ADDRESS]", text)
    if len(text) > max_len:
        return text[: max_len - 3].rstrip() + "..."
    return text


def strip_pii_fields(obj: Any) -> Any:
    """Recursively drop sensitive PII keys and scrub nested string values."""
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            key_lower = str(k).strip().lower()
            if key_lower in PII_FIELD_NAMES:
                continue
            cleaned[k] = strip_pii_fields(v)
        return cleaned
    if isinstance(obj, list):
        return [strip_pii_fields(item) for item in obj]
    if isinstance(obj, str):
        return scrub_pii_text(obj)
    return obj


def _clean_string_list(value: Any) -> Tuple[str, ...]:
    if value is None:
        return ()
    items: Iterable[Any]
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, (list, tuple, set)):
        items = value
    else:
        return ()
    seen = set()
    cleaned: List[str] = []
    for raw in items:
        text = str(raw).strip()
        if not text:
            continue
        key = text.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return tuple(cleaned)


def parse_optional_budget_usd(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numeric) or numeric <= 0.0:
        return None
    return numeric


@dataclass(frozen=True)
class VendorTarget:
    """Resolved target specification (either curated preset or custom Statuspage URL)."""

    vendor_id: str
    vendor_name: str
    category: str
    base_url: str
    is_custom: bool = False


def resolve_vendor_targets(
    vendors: Iterable[str],
    custom_urls: Iterable[str] = (),
    max_vendors: int = 15,
) -> List[VendorTarget]:
    """Normalize and deduplicate curated vendor slugs and custom Statuspage URLs."""
    resolved: List[VendorTarget] = []
    seen_keys = set()

    def _add_preset(preset: VendorPreset) -> None:
        key = f"preset:{preset.vendor_id}"
        if key in seen_keys:
            return
        seen_keys.add(key)
        resolved.append(
            VendorTarget(
                vendor_id=preset.vendor_id,
                vendor_name=preset.vendor_name,
                category=preset.category,
                base_url=preset.base_url,
                is_custom=False,
            )
        )

    def _add_url(raw_url: str) -> None:
        text = raw_url.strip()
        if not text:
            return
        parsed = urllib.parse.urlparse(text)
        host = (parsed.hostname or "").strip().lower().rstrip(".")
        if host in HOST_TO_VENDOR_ID and parsed.scheme.lower() == "https":
            _add_preset(CURATED_VENDORS[HOST_TO_VENDOR_ID[host]])
            return
        # Keep raw_url intact so SSRF validator inspects and rejects bad schemes/hosts/IPs cleanly
        base = text.rstrip("/")
        for suffix in ("/api/v2/summary.json", "/api/v2/incidents.json", "/api/v2"):
            if base.lower().endswith(suffix):
                base = base[: -len(suffix)]
                break
        dedup_key = f"url:{base.lower()}"
        if dedup_key in seen_keys:
            return
        seen_keys.add(dedup_key)
        slug = re.sub(r"[^a-z0-9-]+", "-", host or "custom").strip("-") or "custom"
        resolved.append(
            VendorTarget(
                vendor_id=slug,
                vendor_name=host or text[:64],
                category="Custom",
                base_url=base,
                is_custom=True,
            )
        )

    for raw in vendors:
        text = str(raw).strip()
        if not text:
            continue
        if "://" in text:
            _add_url(text)
            continue
        slug = text.lower()
        slug = VENDOR_ALIASES.get(slug, slug)
        if slug in CURATED_VENDORS:
            _add_preset(CURATED_VENDORS[slug])
        elif "." in slug and not any(ch.isspace() for ch in slug):
            _add_url(f"https://{slug}")
        else:
            # Unknown bare slug: surface as a custom unverified target so caller receives clean feedback
            dedup_key = f"unknown:{slug}"
            if dedup_key not in seen_keys:
                seen_keys.add(dedup_key)
                resolved.append(
                    VendorTarget(
                        vendor_id=slug,
                        vendor_name=text,
                        category="Unknown",
                        base_url=f"https://{slug}",
                        is_custom=True,
                    )
                )

    for raw_url in custom_urls:
        text = str(raw_url).strip()
        if not text:
            continue
        if "://" not in text and "." in text:
            text = f"https://{text}"
        _add_url(text)

    limit = max(1, min(30, int(max_vendors)))
    return resolved[:limit]


@dataclass(frozen=True)
class RadarConfig:
    """Validated runtime configuration for a SaaS & AI Statuspage Radar run."""

    vendors: Tuple[str, ...] = DEFAULT_VENDORS
    custom_statuspage_urls: Tuple[str, ...] = ()
    allow_custom_urls: bool = True
    include_incidents_history: bool = True
    include_degraded_components: bool = True
    lookback_days: int = 30
    sort_by: str = "risk_first"
    only_degraded_or_active: bool = False
    min_health_score: int = 0
    max_vendors: int = 15
    user_agent: str = DEFAULT_USER_AGENT
    max_budget_usd: Optional[float] = None

    @classmethod
    def from_input(
        cls,
        raw: Optional[Mapping[str, Any]],
        *,
        env_max_charge_usd: Optional[str] = None,
        env_user_agent: Optional[str] = None,
    ) -> "RadarConfig":
        data = dict(raw or {})

        raw_vendors = data.get("vendors")
        raw_custom = data.get(
            "customStatuspageUrls", data.get("custom_statuspage_urls")
        )
        vendors = _clean_string_list(raw_vendors)
        custom_urls = _clean_string_list(raw_custom)
        if not vendors and not custom_urls and raw_vendors is None:
            vendors = DEFAULT_VENDORS

        allow_custom = bool(
            data.get("allowCustomUrls", data.get("allow_custom_urls", True))
        )
        include_incidents = bool(
            data.get(
                "includeIncidentsHistory",
                data.get("include_incidents_history", True),
            )
        )
        include_components = bool(
            data.get(
                "includeDegradedComponents",
                data.get("include_degraded_components", True),
            )
        )

        raw_lookback = data.get("lookbackDays", data.get("lookback_days", 30))
        try:
            lookback_days = max(1, min(90, int(raw_lookback)))
        except (TypeError, ValueError):
            lookback_days = 30

        sort_by = str(data.get("sortBy", data.get("sort_by", "risk_first"))).strip()
        if sort_by not in SUPPORTED_SORT_MODES:
            sort_by = "risk_first"

        only_degraded = bool(
            data.get(
                "onlyDegradedOrActive",
                data.get("only_degraded_or_active", False),
            )
        )

        raw_min_score = data.get("minHealthScore", data.get("min_health_score", 0))
        try:
            min_health_score = max(0, min(100, int(raw_min_score)))
        except (TypeError, ValueError):
            min_health_score = 0

        raw_max_vendors = data.get("maxVendors", data.get("max_vendors", 15))
        try:
            max_vendors = max(1, min(30, int(raw_max_vendors)))
        except (TypeError, ValueError):
            max_vendors = 15

        ua = sanitize_user_agent(
            data.get("userAgent", data.get("user_agent")) or env_user_agent
        )

        budget_usd = parse_optional_budget_usd(
            data.get("max_budget_usd", data.get("maxBudgetUsd"))
        )
        if budget_usd is None:
            raw_cents = data.get("maxBudgetCents", data.get("max_budget_cents"))
            if raw_cents not in (None, "", 0, "0"):
                try:
                    cents_val = float(raw_cents)
                    if math.isfinite(cents_val) and cents_val > 0:
                        budget_usd = round(cents_val / 100.0, 6)
                except (TypeError, ValueError):
                    pass
        if budget_usd is None and env_max_charge_usd:
            budget_usd = parse_optional_budget_usd(env_max_charge_usd)

        return cls(
            vendors=vendors,
            custom_statuspage_urls=custom_urls,
            allow_custom_urls=allow_custom,
            include_incidents_history=include_incidents,
            include_degraded_components=include_components,
            lookback_days=lookback_days,
            sort_by=sort_by,
            only_degraded_or_active=only_degraded,
            min_health_score=min_health_score,
            max_vendors=max_vendors,
            user_agent=ua,
            max_budget_usd=budget_usd,
        )


@dataclass
class VendorIncidentSignal:
    """Zero-PII operational health, degraded components & 30d outage signal for a vendor."""

    vendor_id: str
    vendor_name: str
    category: str
    is_custom_url: bool
    statuspage_url: str
    summary_endpoint: str
    incidents_endpoint: str
    endpoint_available: bool
    page_updated_at: Optional[str]
    operational_health_score: Optional[float]
    health_grade: str
    status_tier: str
    status_indicator: str
    status_description: str
    active_incident_severity: str
    active_incidents_count: int
    stale_open_incidents_count: int
    total_components: int
    operational_components_count: int
    degraded_component_count: int
    degraded_components: List[Dict[str, Any]]
    lookback_days: int
    incidents_last_7d: int
    incidents_last_30d: int
    critical_incidents_30d: int
    major_incidents_30d: int
    minor_incidents_30d: int
    maintenance_events_30d: int
    estimated_outage_minutes_30d: float
    major_critical_outage_minutes_30d: float
    mttr_minutes_30d: Optional[float]
    estimated_sla_pct_30d: Optional[float]
    score_breakdown: Dict[str, Any]
    active_incidents: List[Dict[str, Any]]
    recent_incidents: List[Dict[str, Any]]
    risk_flags: List[str]
    error_reason: Optional[str] = None
    sources_queried: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return strip_pii_fields(asdict(self))
