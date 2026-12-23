# Official Cloud, AI & SaaS Statuspage Outage & SLA Radar MCP

Monitor real-time **operational health (`0–100`)**, **active incident severity**, **degraded components**, **30-day incident cadence**, and **estimated outage minutes / SLA %** across major **Cloud, AI, DevOps, SaaS, and Payment** vendors using strictly official unauthenticated public **Statuspage v2 JSON endpoints** (`/api/v2/summary.json` and `/api/v2/incidents.json`) — packaged as an **Apify Store Actor (Pay-Per-Event)**, zero-dependency Python CLI, and **Hosted/Stdio Model Context Protocol (MCP) Server** (`uvx` zero-clone ready).

> **Run 24×7 Hosted or Upgrade Your Workflow:**
> - **Run Hosted on Apify Store / Cloud MCP:** [Apify Store (`devpulse_labs/saas-ai-statuspage-incident-radar-mcp`)](https://apify.com/devpulse_labs/saas-ai-statuspage-incident-radar-mcp) · [One-Click Hosted MCP (`mcp.apify.com`)](https://mcp.apify.com/?actors=devpulse_labs/saas-ai-statuspage-incident-radar-mcp) · [GitHub Source](https://github.com/allengoldon/saas-ai-statuspage-incident-radar-mcp)
> - **Deliver Executive Multi-Provider SLA & LLM FinOps CFO Dossiers?** → [**AI Engineering FinOps & Provider SLA Control Pack ($39 Solo / $79 Team)**](https://havsoul.gumroad.com/l/ai-finops-provider-sla-control-pack) · [**Live White-Label CFO Dossier Preview (`Cmd/Ctrl+P` → PDF)**](https://allengoldon.github.io/previews/ai-finops-cfo-sla-dossier.html)
> - **Get All 10+ Engineering, GEO, DevSecOps & MCP Kits (Save 60%+):** → [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle)
> - **Free Browser Companion & CI Gate:** → [SaaS SLA & Statuspage Studio](https://allengoldon.github.io/saas-sla-statuspage-studio/) · [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate)
> - **Read the 2026 Implementation Playbook:** → [**LLM API Pricing, Prompt Caching ROI & Multi-Provider SLA FinOps Guide**](https://allengoldon.github.io/guides/llm-api-pricing-finops-prompt-caching-cfo-guide.html)

Built for **SRE / platform engineering teams, AI agent reliability routers, incident response workflows, vendor SLA auditors, and DevOps dashboards** that need structured, machine-readable outage telemetry without scraping or API keys.

---

## Official Public JSON Endpoints Queried (Zero Keys, Zero Scraping)

Every vendor check queries strictly official public Statuspage v2 JSON endpoints:

- `GET https://<vendor-status-host>/api/v2/summary.json`
- `GET https://<vendor-status-host>/api/v2/incidents.json`

### Curated Vendor Catalog (21 Built-In Presets)

| Category | Curated Slugs & Official Statuspage Hosts |
| --- | --- |
| **Cloud & Database** | `cloudflare` (`www.cloudflarestatus.com`), `vercel` (`www.vercel-status.com`), `supabase` (`status.supabase.com`), `twilio` (`status.twilio.com`), `digitalocean` (`status.digitalocean.com`), `render` (`status.render.com`), `netlify` (`www.netlifystatus.com`), `mongodb` (`status.cloud.mongodb.com`), `snowflake` (`status.snowflake.com`) |
| **AI Platforms** | `openai` (`status.openai.com`), `anthropic` (`status.claude.com`) |
| **DevOps & Registries** | `github` (`www.githubstatus.com`), `sentry` (`status.sentry.io`), `circleci` (`status.circleci.com`), `npm` (`status.npmjs.org`), `pypi` (`status.python.org`), `launchdarkly` (`status.launchdarkly.com`) |
| **SaaS & Payment** | `atlassian` (`status.atlassian.com`), `discord` (`discordstatus.com`), `figma` (`status.figma.com`), `coinbase` (`status.coinbase.com`) |

Custom public HTTPS Statuspage v2 base URLs can also be passed via `customStatuspageUrls` / `--custom-urls` (or disabled via `allowCustomUrls: false` / `--strict-presets-only`).

---

## 0–100 Operational Health & SLA Scoring Pillars

1. **Current Operational Status (`0–100`, 40% weight):** Derived from Statuspage `status.indicator` (`none`, `maintenance`, `minor`, `major`, `critical`), active unresolved incident severity, and concurrent disruption count.
2. **Component Availability (`0–100`, 20% weight):** Leaf-component operational ratio with weighted penalties for `major_outage`, `partial_outage`, `degraded_performance`, and `under_maintenance`.
3. **30-Day Incident Cadence (`0–100`, 20% weight):** Rolling 30-day (configurable 1–90d) incident frequency weighted by impact (`critical`, `major`, `minor`) and 7-day burst recency.
4. **30-Day SLA & Outage Resilience (`0–100`, 20% weight):** Merged overlapping incident intervals in the lookback window (`estimated_outage_minutes_30d`, `major_critical_outage_minutes_30d`), Mean Time To Resolve (`mttr_minutes_30d`), and `estimated_sla_pct_30d`.

---

## Security & Compliance by Design

- **DNS-Pinned HTTPS SSRF Allowlist:** Strictly enforces `https://` on port `443` and restricts paths to `/api/v2/summary.json` and `/api/v2/incidents.json`. Resolves DNS prior to connection, pins public IP addresses at the TLS/socket layer, and blocks loopback, RFC 1918 private networks, CGNAT (`100.64.0.0/10`), link-local, cloud IMDS (`169.254.169.254`, `fd00:ec2::254`), obfuscated IP literals, single-label internal hostnames, and internal redirects. Supports `--strict-presets-only` to restrict strictly to curated preset vendor hostnames.
- **32 MiB Bounded Reads:** Enforces a strict `32 MiB` ceiling on both raw HTTP streams and gzip/deflate decompression.
- **Graceful Non-Bypass Error Handling:** If an endpoint returns HTTP `401`/`403`/`404`/`429`, non-JSON content, or times out, no bypass is attempted; the vendor is cleanly emitted as `UNAVAILABLE` with structured diagnostics.
- **Zero-PII Scrubbing:** Strips sensitive keys and scrubs email addresses, phone numbers, SSNs, postal ZIP+4, and street addresses from incident titles, status descriptions, and update bodies.

---

## Pay-Per-Event (PPE) Pricing

| Event Name | Description | Unit Price (USD) |
| --- | --- | ---: |
| `actor-start` | Charged once per Actor run initialization | `$0.005` |
| `vendor-status-checked` | Charged per vendor Statuspage v2 endpoint pair checked | `$0.004` |
| `incident-signal-emitted` | Charged per Zero-PII, 0–100 scored vendor signal emitted | `$0.002` |

Example default 6-vendor run (`github, cloudflare, openai, anthropic, vercel, supabase`): `$0.005 + 6 × $0.004 + 6 × $0.002 = $0.041`.

---

## Output Artifacts

1. **Apify Dataset (`items`):** Structured per-vendor JSON signals (`operational_health_score`, `health_grade`, `status_tier`, `active_incident_severity`, `degraded_components`, `incidents_last_7d`, `incidents_last_30d`, `estimated_outage_minutes_30d`, `mttr_minutes_30d`, `estimated_sla_pct_30d`, `score_breakdown`, `risk_flags`).
2. **Key-Value Store `OUTPUT`:** Full JSON summary report with `average_operational_health_score`, `status_tier_counts`, `total_active_incidents`, `total_degraded_components`, PPE `billing`, and `signals`.
3. **Key-Value Store `SAAS_INCIDENT_BRIEF.md`:** Executive Markdown status matrix, active disruption breakdown, and vendor deep-dive cards.

---

## Local CLI & Zero-Clone `uvx` Usage

No third-party dependencies are required for CLI or MCP server mode (Python 3.9+ standard library only).

```bash
# Run zero-clone via uvx directly from GitHub
uvx --from git+https://github.com/allengoldon/saas-ai-statuspage-incident-radar-mcp \
  saas-ai-statuspage-incident-radar-mcp --vendors "github,cloudflare,openai" --format markdown

# Local CLI run exporting JSON + SAAS_INCIDENT_BRIEF.md
python3 -B -m src.main \
  --vendors "github,cloudflare,openai,anthropic,vercel,supabase" \
  --output-json ./out/status_health.json \
  --output-md ./out/SAAS_INCIDENT_BRIEF.md
```

---

## MCP Server Integration (Stdio & Hosted HTTP)

Start over stdio:

```bash
python3 -B -m src.main --mcp
```

Or via zero-clone `uvx` in Claude Desktop / Cursor / Windsurf:

```json
{
  "mcpServers": {
    "saas-ai-statuspage-incident-radar": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/allengoldon/saas-ai-statuspage-incident-radar-mcp",
        "saas-ai-statuspage-incident-radar-mcp",
        "--mcp"
      ]
    }
  }
}
```

Or start Hosted JSON-RPC 2.0 HTTP mode (`/mcp` and `/health`):

```bash
python3 -B -m src.main --mcp-http --http-host 127.0.0.1 --http-port 8080
```

### Exposed MCP Tools & Resources

- **Tools:** `analyze_saas_status_health`, `lookup_vendor_status`, `check_custom_statuspage_url`, `get_saas_incident_brief`, `list_curated_statuspage_vendors`
- **Resources:** `statuspage-radar://vendors`, `statuspage-radar://pricing`

---

## Testing

```bash
python3 -B -m unittest discover -s tests -v
```
