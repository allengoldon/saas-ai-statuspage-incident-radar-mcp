"""Hosted HTTP and JSON-RPC 2.0 stdio MCP Server for SaaS & AI Statuspage Incident Radar."""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, IO, List, Mapping, Optional

from src import __version__
from src.billing import get_pricing_plan_dict
from src.engine import StatuspageRadarEngine
from src.models import RadarConfig, parse_optional_budget_usd
from src.sources import get_supported_sources_catalog

MCP_PROTOCOL_VERSION: str = "2024-11-05"
PACKAGE_ROOT: Path = Path(__file__).resolve().parent.parent


def _load_pricing_plan() -> Dict[str, Any]:
    plan_path = PACKAGE_ROOT / ".actor" / "pay_per_event_plan.json"
    if plan_path.is_file():
        return json.loads(plan_path.read_text(encoding="utf-8"))
    return get_pricing_plan_dict()


TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "analyze_saas_status_health",
        "description": (
            "Query official public Statuspage v2 JSON endpoints (/api/v2/summary.json and "
            "/api/v2/incidents.json) across curated Cloud/AI/DevOps/Payment vendors or validated "
            "custom HTTPS Statuspage URLs, returning 0-100 operational health scores, active "
            "incident severity, degraded components, 30d incident cadence, and estimated outage minutes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "vendors": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Curated vendor slugs (e.g., github, cloudflare, openai, anthropic, vercel, supabase, sentry, twilio, atlassian, coinbase).",
                },
                "custom_statuspage_urls": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional custom public HTTPS Statuspage v2 base URLs validated by DNS-pinned SSRF checks.",
                },
                "allow_custom_urls": {"type": "boolean", "default": True},
                "include_incidents_history": {"type": "boolean", "default": True},
                "include_degraded_components": {"type": "boolean", "default": True},
                "lookback_days": {"type": "integer", "default": 30},
                "sort_by": {
                    "type": "string",
                    "description": "Sort mode: risk_first, health_desc, outage_minutes_desc, incidents_30d_desc, vendor_asc.",
                    "default": "risk_first",
                },
                "only_degraded_or_active": {"type": "boolean", "default": False},
                "min_health_score": {"type": "integer", "default": 0},
                "max_vendors": {"type": "integer", "default": 15},
                "max_budget_usd": {"type": "number"},
            },
        },
    },
    {
        "name": "lookup_vendor_status",
        "description": (
            "Check real-time operational status, active incidents, degraded components, 30d incident "
            "cadence, and SLA resilience for a single curated vendor slug (e.g., 'github', 'cloudflare', 'openai')."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "vendor": {
                    "type": "string",
                    "description": "Curated vendor slug or alias (e.g., 'github', 'cloudflare', 'openai', 'anthropic').",
                },
                "lookback_days": {"type": "integer", "default": 30},
                "include_incidents_history": {"type": "boolean", "default": True},
                "max_budget_usd": {"type": "number"},
            },
            "required": ["vendor"],
        },
    },
    {
        "name": "check_custom_statuspage_url",
        "description": (
            "Inspect a validated custom public HTTPS Statuspage v2 base URL (e.g., 'https://status.render.com') "
            "under strict DNS-pinned SSRF protection blocking private, loopback, link-local, IMDS, and internal redirects."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Public HTTPS Statuspage v2 base URL.",
                },
                "lookback_days": {"type": "integer", "default": 30},
                "max_budget_usd": {"type": "number"},
            },
            "required": ["url"],
        },
    },
    {
        "name": "get_saas_incident_brief",
        "description": (
            "Generate SAAS_INCIDENT_BRIEF.md executive Markdown summary ranking operational health, "
            "active incidents, degraded components, and 30d outage minutes across Cloud/AI/SaaS vendors."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "vendors": {"type": "array", "items": {"type": "string"}},
                "custom_statuspage_urls": {"type": "array", "items": {"type": "string"}},
                "lookback_days": {"type": "integer", "default": 30},
                "sort_by": {"type": "string", "default": "risk_first"},
                "max_vendors": {"type": "integer", "default": 10},
            },
        },
    },
    {
        "name": "list_curated_statuspage_vendors",
        "description": (
            "List curated Cloud, AI, DevOps, SaaS & Payment Statuspage v2 vendors, 0-100 scoring "
            "pillars, DNS-pinned SSRF/Zero-PII compliance controls, and PPE pricing."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


RESOURCE_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "uri": "statuspage-radar://vendors",
        "name": "Curated Statuspage v2 Vendors & Compliance Controls",
        "description": "Curated Cloud, AI, DevOps & Payment Statuspage v2 endpoints and SSRF/Zero-PII controls.",
        "mimeType": "application/json",
    },
    {
        "uri": "statuspage-radar://pricing",
        "name": "Pay-Per-Event Pricing Plan",
        "description": "Apify Pay-Per-Event (PPE) event definitions and USD rates.",
        "mimeType": "application/json",
    },
]


class StatuspageRadarMcpServer:
    """Stateless JSON-RPC 2.0 MCP Server wrapping StatuspageRadarEngine (stdio + HTTP)."""

    def __init__(self, engine: Optional[StatuspageRadarEngine] = None) -> None:
        self._engine = engine or StatuspageRadarEngine()

    def handle_request(self, request: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
        if not isinstance(request, Mapping):
            return self._error(None, -32600, "Invalid Request: expected JSON object.")

        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params") if isinstance(request.get("params"), Mapping) else {}

        if not isinstance(method, str) or not method:
            return self._error(req_id, -32600, "Invalid Request: missing method.")

        if method.startswith("notifications/"):
            return None

        if method == "initialize":
            return self._result(
                req_id,
                {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": {
                        "name": "saas-ai-statuspage-incident-radar-mcp",
                        "version": __version__,
                    },
                },
            )

        if method == "ping":
            return self._result(req_id, {})

        if method == "tools/list":
            return self._result(req_id, {"tools": TOOL_DEFINITIONS})

        if method == "tools/call":
            return self._handle_tool_call(req_id, params)

        if method == "resources/list":
            return self._result(req_id, {"resources": RESOURCE_DEFINITIONS})

        if method == "resources/read":
            return self._handle_resource_read(req_id, params)

        return self._error(req_id, -32601, f"Method not found: {method}")

    def _handle_tool_call(
        self, req_id: Any, params: Mapping[str, Any]
    ) -> Dict[str, Any]:
        tool_name = str(params.get("name") or "").strip()
        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, Mapping):
            return self._error(req_id, -32602, "Tool arguments must be a JSON object.")

        env_ua = os.environ.get("STATUSPAGE_RADAR_USER_AGENT")

        if tool_name == "list_curated_statuspage_vendors":
            return self._tool_ok(req_id, get_supported_sources_catalog())

        if tool_name == "analyze_saas_status_health":
            config = RadarConfig.from_input(arguments, env_user_agent=env_ua)
            result = self._engine.run(config)
            return self._tool_ok(req_id, result.to_summary_dict())

        if tool_name == "lookup_vendor_status":
            vendor = str(arguments.get("vendor") or "").strip()
            if not vendor:
                return self._error(req_id, -32602, "Missing required argument: vendor.")
            lookback = int(arguments.get("lookback_days", 30))
            include_hist = bool(arguments.get("include_incidents_history", True))
            budget_usd = parse_optional_budget_usd(
                arguments.get("max_budget_usd", arguments.get("maxBudgetUsd"))
            )
            payload = self._engine.lookup_vendor(
                vendor=vendor,
                include_incidents_history=include_hist,
                lookback_days=lookback,
                allow_custom_urls=True,
                max_budget_usd=budget_usd,
                user_agent=env_ua or "",
            )
            return self._tool_ok(req_id, payload)

        if tool_name == "check_custom_statuspage_url":
            url = str(arguments.get("url") or "").strip()
            if not url:
                return self._error(req_id, -32602, "Missing required argument: url.")
            lookback = int(arguments.get("lookback_days", 30))
            budget_usd = parse_optional_budget_usd(
                arguments.get("max_budget_usd", arguments.get("maxBudgetUsd"))
            )
            payload = self._engine.lookup_vendor(
                vendor=url,
                include_incidents_history=True,
                lookback_days=lookback,
                allow_custom_urls=True,
                max_budget_usd=budget_usd,
                user_agent=env_ua or "",
            )
            return self._tool_ok(req_id, payload)

        if tool_name == "get_saas_incident_brief":
            config = RadarConfig.from_input(arguments, env_user_agent=env_ua)
            result = self._engine.run(config)
            return self._result(
                req_id,
                {
                    "content": [{"type": "text", "text": result.markdown_brief}],
                    "structuredContent": {
                        "run_timestamp": result.run_timestamp,
                        "total_returned": result.total_returned,
                        "billing": result.billing,
                        "markdown_brief": result.markdown_brief,
                    },
                    "isError": False,
                },
            )

        return self._error(req_id, -32602, f"Unknown tool: {tool_name}")

    def _tool_ok(self, req_id: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._result(
            req_id,
            {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(payload, indent=2, ensure_ascii=True),
                    }
                ],
                "structuredContent": payload,
                "isError": False,
            },
        )

    def _handle_resource_read(
        self, req_id: Any, params: Mapping[str, Any]
    ) -> Dict[str, Any]:
        uri = str(params.get("uri") or "").strip()
        if uri == "statuspage-radar://vendors":
            text = json.dumps(
                get_supported_sources_catalog(), indent=2, ensure_ascii=True
            )
            return self._result(
                req_id,
                {"contents": [{"uri": uri, "mimeType": "application/json", "text": text}]},
            )
        if uri == "statuspage-radar://pricing":
            text = json.dumps(_load_pricing_plan(), indent=2, ensure_ascii=True)
            return self._result(
                req_id,
                {"contents": [{"uri": uri, "mimeType": "application/json", "text": text}]},
            )
        return self._error(req_id, -32602, f"Unknown resource URI: {uri}")

    def serve_stdio(
        self,
        stdin: Optional[IO[str]] = None,
        stdout: Optional[IO[str]] = None,
    ) -> None:
        in_stream = stdin or sys.stdin
        out_stream = stdout or sys.stdout

        for raw_line in in_stream:
            line = raw_line.strip()
            if not line:
                continue
            try:
                request = json.loads(line)
            except json.JSONDecodeError as exc:
                resp = self._error(None, -32700, f"Parse error: {exc}")
                out_stream.write(json.dumps(resp, ensure_ascii=True) + "\n")
                out_stream.flush()
                continue

            response = self.handle_request(request)
            if response is not None:
                out_stream.write(json.dumps(response, ensure_ascii=True) + "\n")
                out_stream.flush()

    @staticmethod
    def _result(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _error(req_id: Any, code: int, message: str) -> Dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": code, "message": message},
        }


def make_mcp_http_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    engine: Optional[StatuspageRadarEngine] = None,
) -> ThreadingHTTPServer:
    """Create a Hosted/Streamable JSON-RPC 2.0 HTTP server wrapping StatuspageRadarMcpServer."""
    mcp = StatuspageRadarMcpServer(engine=engine)

    class _McpHttpHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/", "/health", "/healthz"):
                self._send_json(
                    200,
                    {
                        "status": "ok",
                        "server": "saas-ai-statuspage-incident-radar-mcp",
                        "version": __version__,
                        "mcp_endpoint": "/mcp",
                    },
                )
                return
            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            if self.path not in ("/mcp", "/"):
                self._send_json(404, {"error": "Not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"error": "Invalid Content-Length"})
                return
            if length <= 0 or length > 1_048_576:
                self._send_json(400, {"error": "Invalid request body size"})
                return
            raw = self.rfile.read(length)
            try:
                req_obj = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(
                    400,
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": f"Parse error: {exc}"},
                    },
                )
                return
            resp = mcp.handle_request(req_obj)
            if resp is None:
                self.send_response(204)
                self.end_headers()
                return
            self._send_json(200, resp)

    return ThreadingHTTPServer((host, port), _McpHttpHandler)


def run_mcp_stdio(engine: Optional[StatuspageRadarEngine] = None) -> int:
    server = StatuspageRadarMcpServer(engine=engine)
    server.serve_stdio()
    return 0


def run_mcp_http(
    host: str = "127.0.0.1",
    port: int = 8080,
    engine: Optional[StatuspageRadarEngine] = None,
) -> int:
    httpd = make_mcp_http_server(host=host, port=port, engine=engine)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0
