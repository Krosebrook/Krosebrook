# Kyle · Loxihart & Abstrekkt

Builder in Chicago, IL working on Loxihart and [Abstrekkt](https://abstrekkt.com). AI tools, checked against real work.

## Choose your interface

New to Claude or redeeming a Claude Duet pass? Start with the [Claude Duet 7-Day Starter Runbook](https://krosebrook.github.io/duet.html) (plain English, no terminal required).

Use the GUI guides for web, desktop, mobile, Claude Duet, and editor panels. Use the CLI guides for local, embedded or remote terminals. Check the execution environment before assuming access to tools.

| Project | Graphical interface (Web / Duet) | Command line |
| --- | --- | --- |
| Toolchest | [GUI](https://github.com/Krosebrook/loxihart-skills/blob/main/access/GUI.md) | [CLI](https://github.com/Krosebrook/loxihart-skills/blob/main/access/CLI.md) |
| Augmentor Packs | [GUI](https://github.com/Krosebrook/augmentor-packs/blob/main/access/GUI.md) | [CLI](https://github.com/Krosebrook/augmentor-packs/blob/main/access/CLI.md) |
| Reality Lens | [GUI](https://github.com/Krosebrook/navigating-ai-reality-plugin/blob/main/access/GUI.md) | [CLI](https://github.com/Krosebrook/navigating-ai-reality-plugin/blob/main/access/CLI.md) |
| Ratchet | [GUI](https://github.com/Krosebrook/loxihart-ratchet/blob/main/access/GUI.md) | [CLI](https://github.com/Krosebrook/loxihart-ratchet/blob/main/access/CLI.md) |

## Open-source distributions

| Repository | Role | Stack and entry points |
| --- | --- | --- |
| [Krosebrook/loxihart-skills](https://github.com/Krosebrook/loxihart-skills) | Loxihart Toolchest (Skill Foundry) | 99 first-party Claude Code skills across five domain plugins plus 99 GUI-safe `portable/` mirrors (`/plugin marketplace add Krosebrook/loxihart-skills`) |
| [Krosebrook/augmentor-packs](https://github.com/Krosebrook/augmentor-packs) | Loxihart Ballast (Cadence Packs) | 15 human-first coaching packs (99 non-developer skills buildable as standalone Claude.ai / Duet ZIPs via `scripts/build_web_zips.py`) plus 5 local stdio MCP add-ons |
| [Krosebrook/loxihart-ratchet](https://github.com/Krosebrook/loxihart-ratchet) | Loxihart Ratchet (Pawl Ledger) | Checkpoint-driven AI coding skills backed by a local git evidence ledger |
| [Civic Compass Plugin](https://github.com/Krosebrook/navigating-ai-reality-plugin) | Civic Compass (Reality Lens v3.0) | Citizen safety suite with standalone Claude.ai / Duet web ZIP builder (`scripts/build_web_zip.py`) and 11-tool stateless MCP 2025.11 server (`python3 reality_lens_http_app.py`) |

## Account infrastructure

| Surface | Repository or URL | Purpose |
| --- | --- | --- |
| Developer site & Duet guide | [krosebrook.github.io](https://krosebrook.github.io) ([Duet Runbook](https://krosebrook.github.io/duet.html), [source](https://github.com/Krosebrook/krosebrook.github.io)) | Static project index, Claude Duet starter runbook, `llms.txt`, and GitHub Pages bundle |
| Account defaults | [Krosebrook/.github](https://github.com/Krosebrook/.github) | Default `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SUPPORT.md`, YAML Issue Forms, and PR checklist |
| Org defaults | [ChaosClubCo/.github](https://github.com/ChaosClubCo/.github) | Organization profile and default governance templates for [ChaosClubCo](https://github.com/ChaosClubCo) |
| Codespaces dotfiles | [Krosebrook/dotfiles](https://github.com/Krosebrook/dotfiles) | Idempotent shell bootstrap and Git config include for GitHub Codespaces |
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

- Studio: [abstrekkt.com](https://abstrekkt.com)
- Organization: [github.com/ChaosClubCo](https://github.com/ChaosClubCo)
