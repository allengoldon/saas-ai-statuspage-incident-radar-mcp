"""Unit tests for MCP stdio/HTTP server, CLI, and Apify schema contracts."""

from __future__ import annotations

import io
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from src.engine import StatuspageRadarEngine
from src.main import run_cli
from src.mcp_server import StatuspageRadarMcpServer, make_mcp_http_server
from tests.test_engine_and_scoring import _StubFetcher, _fixed_now

PACKAGE_ROOT = Path(__file__).resolve().parent.parent


class McpCliAndSchemaTests(unittest.TestCase):
    def _stub_engine(self) -> StatuspageRadarEngine:
        routes = {
            "https://www.githubstatus.com/api/v2/summary.json": {
                "page": {
                    "id": "kctbh9vrtdwd",
                    "name": "GitHub",
                    "url": "https://www.githubstatus.com",
                    "updated_at": "2026-12-10T11:55:00Z",
                },
                "status": {"indicator": "none", "description": "All Systems Operational"},
                "components": [
                    {"id": "c1", "name": "Git Operations", "status": "operational", "group": False}
                ],
                "incidents": [],
            },
            "https://www.githubstatus.com/api/v2/incidents.json": {"incidents": []},
        }
        return StatuspageRadarEngine(fetcher=_StubFetcher(routes), now_fn=_fixed_now)  # type: ignore[arg-type]

    def test_mcp_stdio_protocol_and_tools(self) -> None:
        server = StatuspageRadarMcpServer(engine=self._stub_engine())
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "resources/read",
                "params": {"uri": "statuspage-radar://pricing"},
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "lookup_vendor_status",
                    "arguments": {"vendor": "github"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "get_saas_incident_brief",
                    "arguments": {"vendors": ["github"]},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "list_curated_statuspage_vendors",
                    "arguments": {},
                },
            },
        ]
        stdin = io.StringIO("\n".join(json.dumps(r) for r in requests) + "\n")
        stdout = io.StringIO()
        server.serve_stdio(stdin=stdin, stdout=stdout)

        responses = [json.loads(line) for line in stdout.getvalue().strip().splitlines()]
        self.assertEqual(len(responses), 7)
        self.assertEqual(
            responses[0]["result"]["serverInfo"]["name"],
            "saas-ai-statuspage-incident-radar-mcp",
        )
        tool_names = [t["name"] for t in responses[1]["result"]["tools"]]
        self.assertIn("analyze_saas_status_health", tool_names)
        self.assertIn("check_custom_statuspage_url", tool_names)

        pricing = json.loads(responses[3]["result"]["contents"][0]["text"])
        self.assertEqual(pricing["pricingModel"], "PAY_PER_EVENT")

        lookup = responses[4]["result"]["structuredContent"]
        self.assertEqual(lookup["total_returned"], 1)
        self.assertEqual(lookup["signals"][0]["vendor_id"], "github")
        self.assertEqual(lookup["signals"][0]["status_tier"], "HEALTHY")

        brief_text = responses[5]["result"]["content"][0]["text"]
        self.assertIn("SAAS_INCIDENT_BRIEF.md", brief_text)

        catalog = responses[6]["result"]["structuredContent"]
        self.assertGreaterEqual(catalog["curated_vendors_count"], 20)

    def test_mcp_http_server_health_and_rpc(self) -> None:
        httpd = make_mcp_http_server(host="127.0.0.1", port=0, engine=self._stub_engine())
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as resp:
                health = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(health["status"], "ok")
                self.assertEqual(health["server"], "saas-ai-statuspage-incident-radar-mcp")

            payload = json.dumps(
                {"jsonrpc": "2.0", "id": 11, "method": "tools/list", "params": {}}
            ).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                rpc = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(rpc["result"]["tools"]), 5)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_cli_exports_json_and_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_json = Path(tmpdir) / "status.json"
            out_md = Path(tmpdir) / "SAAS_INCIDENT_BRIEF.md"
            rc = run_cli(
                [
                    "--vendors",
                    "github",
                    "--output-json",
                    str(out_json),
                    "--output-md",
                    str(out_md),
                    "--format",
                    "markdown",
                ],
                engine=self._stub_engine(),
            )
            self.assertEqual(rc, 0)
            self.assertTrue(out_json.is_file())
            self.assertTrue(out_md.is_file())
            parsed = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(parsed["total_returned"], 1)
            self.assertIn("GitHub", out_md.read_text(encoding="utf-8"))

    def test_apify_schemas_and_packaging_contracts(self) -> None:
        dataset_schema = json.loads(
            (PACKAGE_ROOT / ".actor" / "dataset_schema.json").read_text(encoding="utf-8")
        )
        # Critical for Apify Cloud Build validation
        self.assertEqual(dataset_schema["fields"], {})

        actor_json = json.loads(
            (PACKAGE_ROOT / ".actor" / "actor.json").read_text(encoding="utf-8")
        )
        self.assertEqual(actor_json["name"], "saas-ai-statuspage-incident-radar-mcp")

        ppe_plan = json.loads(
            (PACKAGE_ROOT / ".actor" / "pay_per_event_plan.json").read_text(encoding="utf-8")
        )
        names = [e["eventName"] for e in ppe_plan["events"]]
        self.assertEqual(
            names,
            ["actor-start", "vendor-status-checked", "incident-signal-emitted"],
        )

        glama = json.loads((PACKAGE_ROOT / "glama.json").read_text(encoding="utf-8"))
        self.assertIn("allengoldon", glama["maintainers"])

        pyproject_text = (PACKAGE_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("[project.scripts]", pyproject_text)
        self.assertIn("saas-ai-statuspage-incident-radar-mcp", pyproject_text)


if __name__ == "__main__":
    unittest.main()
