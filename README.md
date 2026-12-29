# Kyle (@Krosebrook)

Operational AI architect in Chicago, IL building [Loxihart](https://loxihart.com), open-source Claude Code plugin marketplaces, plain-English Claude Duet starter skills, and stateless MCP 2025.11 servers. AI tools, checked against real work.

## Not a developer? Start here

New to Claude or redeeming a Claude Duet guest pass? Start with the [Claude Duet 7-Day Starter Runbook](https://krosebrook.github.io/duet.html). It includes a Day-1 onboarding interview prompt, a 7-day Pro usage plan, and 31 everyday starter skills with both auto-updated GitHub marketplace installs and 1-click `.zip` downloads (no terminal required).

## Choose your interface

Use the GUI guides for web, desktop, mobile, Claude Duet, and editor panels. Use the CLI guides for local, embedded, or remote terminals. Check the execution environment before assuming access to tools.

| Project | Audience | Graphical interface (Web / Duet) | Command line |
| --- | --- | --- | --- |
| Augmentor Packs | Everyone + Developers | [GUI (1-click ZIPs)](https://github.com/Krosebrook/augmentor-packs/blob/main/access/GUI.md) | [CLI](https://github.com/Krosebrook/augmentor-packs/blob/main/access/CLI.md) |
| Reality Lens | Everyone + Developers | [GUI (1-click ZIP)](https://github.com/Krosebrook/navigating-ai-reality-plugin/blob/main/access/GUI.md) | [CLI](https://github.com/Krosebrook/navigating-ai-reality-plugin/blob/main/access/CLI.md) |
| Toolchest | Business & Builders | [GUI](https://github.com/Krosebrook/loxihart-skills/blob/main/access/GUI.md) | [CLI](https://github.com/Krosebrook/loxihart-skills/blob/main/access/CLI.md) |
| Ratchet | Developers only | [GUI](https://github.com/Krosebrook/loxihart-ratchet/blob/main/access/GUI.md) | [CLI](https://github.com/Krosebrook/loxihart-ratchet/blob/main/access/CLI.md) |

## Open-source distributions

| Repository | Role | Stack and entry points |
| --- | --- | --- |
| [`Krosebrook/augmentor-packs`](https://github.com/Krosebrook/augmentor-packs) | Loxihart Ballast (Cadence Packs) | 15 human-first coaching packs (99 everyday skills with 1-click web ZIPs on [duet.html](https://krosebrook.github.io/duet.html)) plus 5 developer-only Node stdio MCP add-ons |
| [`Krosebrook/navigating-ai-reality-plugin`](https://github.com/Krosebrook/navigating-ai-reality-plugin) | Civic Compass (Reality Lens v3.0.1) | Citizen safety suite with 1-click web/Duet ZIP download, money-guard hook, and 11-tool stateless MCP 2025.11 server (`python3 reality_lens_http_app.py`) |
| [`Krosebrook/loxihart-skills`](https://github.com/Krosebrook/loxihart-skills) | Loxihart Toolchest (Skill Foundry) | 99 first-party Claude Code skills across five domain plugins plus 99 GUI-safe `portable/` mirrors (`/plugin marketplace add Krosebrook/loxihart-skills`) |
| [`Krosebrook/loxihart-ratchet`](https://github.com/Krosebrook/loxihart-ratchet) | Loxihart Ratchet (Pawl Ledger · Developers only) | Checkpoint-driven AI coding skills backed by a local git evidence ledger |

## Account infrastructure

| Surface | Repository or URL | Purpose |
| --- | --- | --- |
| Developer site & Duet guide | [krosebrook.github.io](https://krosebrook.github.io) ([Duet Runbook](https://krosebrook.github.io/duet.html), [source](https://github.com/Krosebrook/krosebrook.github.io)) | Static project index, Claude Duet starter runbook, 1-click skill downloads, `llms.txt`, and GitHub Pages bundle |
| Account defaults | [`Krosebrook/.github`](https://github.com/Krosebrook/.github) | Default `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SUPPORT.md`, YAML Issue Forms, and PR checklist |
| Codespaces dotfiles | [`Krosebrook/dotfiles`](https://github.com/Krosebrook/dotfiles) | Idempotent shell bootstrap and Git config include for GitHub Codespaces |
| Public gists | [gist.github.com/Krosebrook](https://gist.github.com/Krosebrook) | Zero-dependency parsers, WCAG 2.2 AA React primitives, MCP probes, and CI audit scripts |

## Working rules

1. Small checkpoints with local verification evidence before merge.
2. Commit-SHA pinning on third-party and GitHub Actions workflows with read-only default `GITHUB_TOKEN` permissions.
3. Explicit separation between sourced evidence and generated estimates during code and document review.
4. WCAG 2.2 AA keyboard, focus, and live-region parity on interactive UI primitives.

## Curated gist pack in this repository

The [`gists/`](gists/MANIFEST.json) directory versions self-tested single-file utilities alongside [`scripts/sync-gists.sh`](scripts/sync-gists.sh) so new and updated snippets sync cleanly to [GitHub Gist](https://gist.github.com/Krosebrook) via the `gh` CLI:

- [`gists/mcp-streamable-http-probe/mcp_probe.mjs`](gists/mcp-streamable-http-probe/mcp_probe.mjs) verifies `/health`, unauthenticated `401` rejection, and JSON-RPC `initialize` + `tools/list` on Streamable HTTP MCP endpoints.
- [`gists/gha-sha-pin-audit/pin_audit.py`](gists/gha-sha-pin-audit/pin_audit.py) scans `.github/workflows/*.yml` for mutable tag references (`@v4`, `@main`) and missing top-level `permissions:` blocks.
- [`gists/dns-ssrf-guard/ssrf_guard.mjs`](gists/dns-ssrf-guard/ssrf_guard.mjs) blocks loopback, RFC1918, link-local, cloud metadata, and IPv4-mapped IPv6 targets before outbound webhook or MCP fetches.
- [`gists/agent-context-template/AGENT_SESSION_HANDOFF.md`](gists/agent-context-template/AGENT_SESSION_HANDOFF.md) provides a compact stateful session handoff template with verified SHA and test status fields.

## Links

- Loxihart: [loxihart.com](https://loxihart.com)
- Claude Duet Starter Runbook: [krosebrook.github.io/duet.html](https://krosebrook.github.io/duet.html)
- Public Gists: [gist.github.com/Krosebrook](https://gist.github.com/Krosebrook)
