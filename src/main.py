"""Apify Actor and local CLI / MCP entrypoint for SaaS & AI Statuspage Incident Radar."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from src.engine import StatuspageRadarEngine
from src.mcp_server import run_mcp_http, run_mcp_stdio
from src.models import DEFAULT_VENDORS, SUPPORTED_SORT_MODES, RadarConfig


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="saas-ai-statuspage-incident-radar-mcp",
        description=(
            "Query official public JSON Statuspage v2 endpoints (/api/v2/summary.json, "
            "/api/v2/incidents.json) across curated Cloud/AI/DevOps/Payment vendors or "
            "validated custom HTTPS Statuspage URLs to compute 0-100 operational health, "
            "active incident severity, degraded components, and 30d outage minutes."
        ),
    )
    parser.add_argument(
        "--vendors",
        type=str,
        default="",
        help=(
            "Comma-separated curated vendor slugs (e.g., github,cloudflare,openai,anthropic,"
            "vercel,supabase,sentry,twilio,atlassian,coinbase). Defaults to flagship 6 vendors."
        ),
    )
    parser.add_argument(
        "--custom-urls",
        type=str,
        default="",
        help="Comma-separated custom public HTTPS Statuspage v2 base URLs.",
    )
    parser.add_argument(
        "--strict-presets-only",
        action="store_true",
        help="Disallow custom Statuspage hostnames and enforce curated preset allowlist only.",
    )
    parser.add_argument(
        "--no-incidents-history",
        action="store_true",
        help="Skip /api/v2/incidents.json and use summary incidents only.",
    )
    parser.add_argument(
        "--no-degraded-components",
        action="store_true",
        help="Omit detailed degraded component list from output items.",
    )
    parser.add_argument(
        "--lookback-days",
        type=int,
        default=30,
        help="Lookback window in days (1-90) for incident cadence and outage minutes.",
    )
    parser.add_argument(
        "--sort-by",
        choices=SUPPORTED_SORT_MODES,
        default="risk_first",
        help="Sort order for vendor health signals.",
    )
    parser.add_argument(
        "--only-degraded",
        action="store_true",
        help="Emit only vendors with active incidents, degraded components, or non-healthy status.",
    )
    parser.add_argument(
        "--min-health-score",
        type=int,
        default=0,
        help="Minimum operational health score filter (0-100).",
    )
    parser.add_argument(
        "--max-vendors",
        type=int,
        default=15,
        help="Maximum vendors checked per run (1-30).",
    )
    parser.add_argument(
        "--user-agent",
        type=str,
        default="",
        help="Optional descriptive User-Agent header.",
    )
    parser.add_argument(
        "--max-budget-usd",
        type=float,
        default=None,
        help="Optional finite PPE budget cap in USD.",
    )
    parser.add_argument(
        "--format",
        choices=("json", "markdown"),
        default="json",
        help="Stdout format for local CLI execution.",
    )
    parser.add_argument(
        "--output-json",
        type=str,
        default=None,
        help="Optional file path to write the full JSON report.",
    )
    parser.add_argument(
        "--output-md",
        type=str,
        default=None,
        help="Optional file path to write SAAS_INCIDENT_BRIEF.md.",
    )
    parser.add_argument(
        "--mcp",
        action="store_true",
        help="Run as a JSON-RPC 2.0 stdio Model Context Protocol (MCP) server.",
    )
    parser.add_argument(
        "--mcp-http",
        action="store_true",
        help="Run as a Hosted JSON-RPC 2.0 HTTP MCP server (default 127.0.0.1:8080).",
    )
    parser.add_argument(
        "--http-host",
        type=str,
        default="127.0.0.1",
        help="Bind host for --mcp-http mode.",
    )
    parser.add_argument(
        "--http-port",
        type=int,
        default=8080,
        help="Bind port for --mcp-http mode.",
    )
    return parser


def _config_from_cli_args(args: argparse.Namespace) -> RadarConfig:
    vendors_val: Any = args.vendors if args.vendors else list(DEFAULT_VENDORS)
    if not args.vendors and args.custom_urls:
        vendors_val = ""
    raw: Dict[str, Any] = {
        "vendors": vendors_val,
        "custom_statuspage_urls": args.custom_urls,
        "allow_custom_urls": not args.strict_presets_only,
        "include_incidents_history": not args.no_incidents_history,
        "include_degraded_components": not args.no_degraded_components,
        "lookback_days": args.lookback_days,
        "sort_by": args.sort_by,
        "only_degraded_or_active": args.only_degraded,
        "min_health_score": args.min_health_score,
        "max_vendors": args.max_vendors,
        "user_agent": args.user_agent,
    }
    if args.max_budget_usd is not None:
        raw["max_budget_usd"] = args.max_budget_usd

    return RadarConfig.from_input(
        raw,
        env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
        env_user_agent=os.environ.get("STATUSPAGE_RADAR_USER_AGENT"),
    )


def run_cli(
    argv: Optional[Sequence[str]] = None,
    engine: Optional[StatuspageRadarEngine] = None,
) -> int:
    """Execute the standalone CLI, stdio MCP server, or HTTP MCP server."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.mcp:
        return run_mcp_stdio(engine=engine)
    if args.mcp_http:
        return run_mcp_http(host=args.http_host, port=args.http_port, engine=engine)

    config = _config_from_cli_args(args)
    active_engine = engine or StatuspageRadarEngine()
    result = active_engine.run(config)
    summary = result.to_summary_dict()

    if args.output_json:
        out_json = Path(args.output_json)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(
            json.dumps(summary, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )

    if args.output_md:
        out_md = Path(args.output_md)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(result.markdown_brief, encoding="utf-8")

    if args.format == "markdown":
        sys.stdout.write(result.markdown_brief)
    else:
        sys.stdout.write(json.dumps(summary, indent=2, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0


async def run_apify_actor() -> None:
    """Run inside the Apify platform runtime (Batch Actor or Standby Hosted MCP)."""
    from apify import Actor  # type: ignore[import-not-found]

    async with Actor:
        if os.environ.get("APIFY_META_ORIGIN", "").strip().upper() == "STANDBY":
            standby_port = int(os.environ.get("ACTOR_STANDBY_PORT", "8080"))
            Actor.log.info(
                f"Starting SaaS Statuspage Incident Radar Hosted MCP HTTP server on 0.0.0.0:{standby_port}"
            )
            await asyncio.to_thread(
                run_mcp_http, "0.0.0.0", standby_port, StatuspageRadarEngine()
            )
            return

        raw_input = await Actor.get_input() or {}
        config = RadarConfig.from_input(
            raw_input,
            env_max_charge_usd=os.environ.get("ACTOR_MAX_TOTAL_CHARGE_USD"),
            env_user_agent=os.environ.get("STATUSPAGE_RADAR_USER_AGENT"),
        )
        engine = StatuspageRadarEngine()
        result = await asyncio.to_thread(engine.run, config)

        charge_fn = getattr(Actor, "charge", None)
        if callable(charge_fn):
            for event_name, count in result.billing.get("events", {}).items():
                if count > 0:
                    try:
                        await charge_fn(event_name=event_name, count=int(count))
                    except Exception as exc:  # pragma: no cover - platform SDK fallback
                        Actor.log.warning(
                            f"PPE charge warning for {event_name} x{count}: {exc}"
                        )

        if result.signals:
            await Actor.push_data([item.to_dict() for item in result.signals])

        await Actor.set_value("OUTPUT", result.to_summary_dict())
        await Actor.set_value(
            "SAAS_INCIDENT_BRIEF.md",
            result.markdown_brief,
            content_type="text/markdown",
        )
        Actor.log.info(
            f"Completed SaaS Statuspage Incident Radar run: checked={result.total_checked}, "
            f"returned={result.total_returned}, total_usd={result.billing.get('total_usd')}"
        )


def _should_use_apify_runtime(argv: Sequence[str]) -> bool:
    if argv:
        return False
    if os.environ.get("APIFY_IS_AT_HOME", "").strip().lower() in ("1", "true", "yes"):
        return True
    try:
        import apify  # noqa: F401  # type: ignore[import-not-found]
    except ImportError:
        return False
    return bool(os.environ.get("APIFY_DEFAULT_KEY_VALUE_STORE_ID"))


def main(argv: Optional[Sequence[str]] = None) -> int:
    effective_argv = list(sys.argv[1:] if argv is None else argv)
    if _should_use_apify_runtime(effective_argv):
        asyncio.run(run_apify_actor())
        return 0
    return run_cli(effective_argv)


if __name__ == "__main__":
    raise SystemExit(main())
