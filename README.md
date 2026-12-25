# Cloud, AI & SaaS Statuspage Outage & SLA Radar MCP

**Track real-time operational health (`0–100`), active incident severity, degraded components, 30-day incident cadence, MTTR, and SLA % across 21 Cloud/AI/SaaS Statuspage v2 presets or custom HTTPS feeds — zero scraping, zero API keys.**

| ☁️ Try Hosted Cloud MCP (24×7) | ⚡ Run Zero-Install via `uvx` | 📄 White-Label CFO Dossier & Kit |
| --- | --- | --- |
| [**Launch on Apify Cloud MCP →**](https://mcp.apify.com/?actors=devpulse_labs/saas-ai-statuspage-incident-radar-mcp)<br>[Apify Store (`devpulse_labs`)](https://apify.com/devpulse_labs/saas-ai-statuspage-incident-radar-mcp) | [**Copy `.vscode/mcp.json` & `uvx` →**](#quick-start-zero-install-uvx--ide-mcp-setup)<br>[GitHub Source](https://github.com/allengoldon/saas-ai-statuspage-incident-radar-mcp) | [**Preview White-Label CFO PDF (`Cmd/Ctrl+P`) →**](https://allengoldon.github.io/previews/ai-finops-cfo-sla-dossier.html)<br>[**Buy AI FinOps Pack ($39/$79)**](https://havsoul.gumroad.com/l/ai-finops-provider-sla-control-pack) · [**All-Access ($99/$149)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) |

> **Free Browser Studios, Playbook & CI Gate:** [**Free SaaS SLA & Statuspage Studio**](https://allengoldon.github.io/saas-sla-statuspage-studio/) · [**LLM Pricing & FinOps Calculator**](https://allengoldon.github.io/llm-pricing-finops-calculator/) · [**LLM API Pricing, Prompt Caching & Provider SLA FinOps Guide**](https://allengoldon.github.io/guides/llm-api-pricing-finops-prompt-caching-cfo-guide.html) · [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate)

---

## Live Sample Output (Real Engine JSON + `SAAS_INCIDENT_BRIEF.md`)

Running `saas-ai-statuspage-incident-radar-mcp` normalizes Statuspage v2 `/api/v2/summary.json` and `/api/v2/incidents.json` into merged outage minutes, MTTR, and `0–100` SLA health grades:

```json
{
  "vendor_id": "openai",
  "vendor_name": "OpenAI",
  "category": "ai",
  "status_indicator": "minor",
  "status_tier": "DEGRADED_MINOR",
  "operational_health_score": 78.5,
  "health_grade": "B-",
  "active_incidents_count": 1,
  "degraded_components_count": 1,
  "incidents_last_7d": 2,
  "incidents_last_30d": 6,
  "estimated_outage_minutes_30d": 114.0,
  "mttr_minutes_30d": 19.0,
  "estimated_sla_pct_30d": 99.736,
  "risk_flags": ["ACTIVE_MINOR_INCIDENT", "DEGRADED_COMPONENT"]
}
```

Sample `SAAS_INCIDENT_BRIEF.md` Operational SLA Matrix:

| Vendor | Category | Health Score | Grade | Tier | Active Incidents | 30d Incidents | 30d Outage (min) | MTTR (min) | Est. 30d SLA |
| --- | --- | ---: | :---: | --- | ---: | ---: | ---: | ---: | ---: |
| `OpenAI` | `ai` | **78.5** | `B-` | `DEGRADED_MINOR` | 1 | 6 | 114.0 | 19.0 | 99.736% |

---

## Quick Start: Zero-Install `uvx` & IDE MCP Setup

No third-party dependencies required for CLI or MCP server mode (Python 3.9+ standard library only).

### 1. Run Immediately via `uvx` (Zero Clone)

```bash
# Check live operational health and 30-day SLA across GitHub, Cloudflare, OpenAI & Anthropic
uvx --from git+https://github.com/allengoldon/saas-ai-statuspage-incident-radar-mcp \
  saas-ai-statuspage-incident-radar-mcp \
  --vendors "github,cloudflare,openai,anthropic" \
  --format markdown

# Local CLI run exporting JSON + SAAS_INCIDENT_BRIEF.md
python3 -B -m src.main \
  --vendors "github,cloudflare,openai,anthropic,vercel,supabase" \
  --output-json ./out/status_health.json \
  --output-md ./out/SAAS_INCIDENT_BRIEF.md
```

### 2. VS Code (`.vscode/mcp.json`)

```json
{
  "servers": {
    "saas-ai-statuspage-incident-radar": {
      "type": "stdio",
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

### 3. Claude Desktop / Cursor / Windsurf (`mcp.json`)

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

### 4. Hosted Streamable JSON-RPC 2.0 HTTP Mode (`/mcp` & `/health`)

- **One-Click Cloud MCP:** [`https://mcp.apify.com/?actors=devpulse_labs/saas-ai-statuspage-incident-radar-mcp`](https://mcp.apify.com/?actors=devpulse_labs/saas-ai-statuspage-incident-radar-mcp)
- **Local HTTP Server:** `python3 -B -m src.main --mcp-http --http-host 127.0.0.1 --http-port 8080`

---

## Free CLI/MCP vs. Commercial White-Label Kit ($39–$79 / $99–$149 Bundle)

| Capability | Free Open-Source CLI & MCP (MIT) | [AI FinOps & Provider SLA Pack ($39 Solo / $79 Team)](https://havsoul.gumroad.com/l/ai-finops-provider-sla-control-pack) | [DevPulse All-Access Bundle ($99 Solo / $149 Team)](https://havsoul.gumroad.com/l/devpulse-all-access-bundle) |
| --- | :---: | :---: | :---: |
| Live 21-vendor + custom Statuspage v2 outage & 30d SLA JSON + MD | ✅ | ✅ | ✅ |
| `uvx` Stdio MCP + Hosted HTTP `/mcp` Server | ✅ | ✅ | ✅ |
| **White-label print/PDF CFO FinOps & Provider SLA Dossier** ([Live Preview](https://allengoldon.github.io/previews/ai-finops-cfo-sla-dossier.html)) | — | ✅ | ✅ |
| **Multi-Provider Failover Routing Policies + Prompt Caching & Batch API ROI Models** | — | ✅ | ✅ |
| **CI Budget/SLA Exit-Code Gates + LLM Pricing Radar Bridge Scripts** | — | ✅ | ✅ |
| **All 10+ AI FinOps, DevSecOps, GEO/SEO, OpsGuard & MCP Starter Kits (Save 60%+)** | — | — | ✅ |
| **Pricing Model** | Free (MIT) / Pay-Per-Event on Apify | **One-time purchase (Zero SaaS lock-in)** | **One-time purchase (All future v1.x updates)** |

---

## Official Public JSON Endpoints & Curated Vendor Catalog (21 Built-In Presets)

Every vendor check queries strictly official public Statuspage v2 JSON endpoints: `GET https://<vendor-status-host>/api/v2/summary.json` and `GET https://<vendor-status-host>/api/v2/incidents.json`.

| Category | Curated Slugs & Official Statuspage Hosts |
| --- | --- |
| **Cloud & Database** | `cloudflare`, `vercel`, `supabase`, `twilio`, `digitalocean`, `render`, `netlify`, `mongodb`, `snowflake` |
| **AI Platforms** | `openai` (`status.openai.com`), `anthropic` (`status.claude.com`) |
| **DevOps & Registries** | `github`, `sentry`, `circleci`, `npm`, `pypi`, `launchdarkly` |
| **SaaS & Payment** | `atlassian`, `discord`, `figma`, `coinbase` |

Custom public HTTPS Statuspage v2 base URLs can also be passed via `customStatuspageUrls` / `--custom-urls` (or disabled via `--strict-presets-only`).

### 0–100 Operational Health Pillars & Security

1. **Current Operational Status (40%):** Status indicator (`none`, `maintenance`, `minor`, `major`, `critical`) and active incidents.
2. **Component Availability (20%):** Leaf-component operational ratio with outage severity penalties.
3. **30-Day Incident Cadence (20%):** Rolling lookback frequency weighted by impact and 7-day burst recency.
4. **30-Day SLA & Outage Resilience (20%):** Merged overlapping incident intervals, MTTR, and `estimated_sla_pct_30d`.
- **DNS-Pinned HTTPS SSRF Allowlist & Graceful Non-Bypass Handling:** Enforces HTTPS port `443` strictly on `/api/v2/summary.json` and `/api/v2/incidents.json`, blocks private/loopback/CGNAT/link-local/IMDS IPs and internal redirects, enforces `32 MiB` bounded reads, scrubs PII, and cleanly marks HTTP `401`/`403`/`404`/`429` endpoints as `UNAVAILABLE` without bypasses.

---

## Pay-Per-Event (PPE) Pricing & MCP Interface

| Event Name | Description | Unit Price (USD) |
| --- | --- | ---: |
| `actor-start` | Charged once per Actor run initialization | `$0.005` |
| `vendor-status-checked` | Charged per vendor Statuspage v2 endpoint pair checked | `$0.004` |
| `incident-signal-emitted` | Charged per Zero-PII, 0–100 scored vendor signal emitted | `$0.002` |

Example default 6-vendor run: `$0.005 + 6 × $0.004 + 6 × $0.002 = $0.041`.

- **Tools:** `analyze_saas_status_health`, `lookup_vendor_status`, `check_custom_statuspage_url`, `get_saas_incident_brief`, `list_curated_statuspage_vendors`
- **Resources:** `statuspage-radar://vendors`, `statuspage-radar://pricing`
- **Output Artifacts:** Apify Dataset (`items`), Key-Value Store `OUTPUT`, Key-Value Store `SAAS_INCIDENT_BRIEF.md`.

### Companion AI FinOps & Reliability Tools

- [**LLM API Pricing, Context Window & FinOps Cost Radar MCP**](https://github.com/allengoldon/llm-api-pricing-context-radar-mcp) ([Hosted MCP](https://mcp.apify.com/?actors=devpulse_labs/llm-api-pricing-context-radar-mcp)) — Pair live outage telemetry with normalized OpenRouter & LiteLLM token pricing.
- [**Free SaaS SLA & Statuspage Studio**](https://allengoldon.github.io/saas-sla-statuspage-studio/) — Zero-upload browser SLA error-budget calculator & MTTR postmortem generator.

---

## Testing

```bash
python3 -B -m unittest discover -s tests -v
```

---

## Upgrade to Executive SLA Reports, AI FinOps Packs & 24×7 Hosted MCP

- **Vertical Toolkit:** [**AI Engineering FinOps & Provider SLA Control Pack ($39 Solo / $79 Team)**](https://havsoul.gumroad.com/l/ai-finops-provider-sla-control-pack) — Printable CFO HTML/PDF dossier ([**Live Preview**](https://allengoldon.github.io/previews/ai-finops-cfo-sla-dossier.html) — press `Cmd/Ctrl+P` to test PDF export), failover routing policies, and Apify MCP integration scripts.
- **Full 10-in-1 Engineering, FinOps, GEO & DevSecOps Suite (Save 60%+):** Unlock [**DevPulse All-Access Bundle ($99 Solo / $149 Team)**](https://havsoul.gumroad.com/l/devpulse-all-access-bundle).
- **Automated GitHub CI/CD PR Blocking Gate:** Install [**DevPulse AI-Ready PR Gate (GitHub Marketplace)**](https://github.com/marketplace/actions/devpulse-ai-ready-pr-gate) ([Source](https://github.com/allengoldon/devpulse-ai-ready-pr-gate)).
- **24×7 Hosted Cloud MCP & Apify Store:** Schedule recurring SLA monitors on [Apify Store (`devpulse_labs/saas-ai-statuspage-incident-radar-mcp`)](https://apify.com/devpulse_labs/saas-ai-statuspage-incident-radar-mcp) or wire Claude Desktop, Cursor, and Windsurf directly to [`https://mcp.apify.com/?actors=devpulse_labs/saas-ai-statuspage-incident-radar-mcp`](https://mcp.apify.com/?actors=devpulse_labs/saas-ai-statuspage-incident-radar-mcp) · [GitHub Source](https://github.com/allengoldon/saas-ai-statuspage-incident-radar-mcp).
