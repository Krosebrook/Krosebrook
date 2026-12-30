<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/header-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="assets/header-light.svg" />
  <img alt="Kyle (@Krosebrook): Operational AI systems, deterministic verification, and plain-English tooling" src="assets/header-light.svg" width="100%" />
</picture>

[![verify-profile-and-snippets](https://github.com/Krosebrook/Krosebrook/actions/workflows/verify.yml/badge.svg)](https://github.com/Krosebrook/Krosebrook/actions/workflows/verify.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-026BD2)](LICENSE)

I build operational AI workflows for companies under 200 people at [Loxihart](https://loxihart.com) and write plain-English AI guides under [Abstrekkt](https://abstrekkt.com) in Lake County, Illinois.

Every production system follows one operating boundary: models generate first drafts inside the tools your team already runs, a named person approves every customer email, invoice, or record mutation before execution, and an internal owner takes over maintenance without recurring agency lock-in.

## Pick your door

| Audience | Starting point |
| :--- | :--- |
| Business owners and team leads (under 200 staff) | Run the free 3-minute [AI checkup](https://caliper.loxihart.com) (no email required) or visit [loxihart.com](https://loxihart.com) |
| Everyday, non-technical readers | Open the ad-free [AI Without the Hype Guide](https://gemini.google.com/notebook/3cc35c4b-d3b7-4bd8-85ff-30208360b491) or the [7-Day Claude Duet Quick-Start](https://krosebrook.github.io/duet.html) |
| Engineers and maintainers | Browse the [curated systems index](#curated-systems-index) and [CI-tested utilities](#self-tested-utilities-in-this-repo) below |

## Curated systems index

All repositories below are MIT licensed, actively maintained, and verified on every push.

| Repository | Architecture and scope | CI | Entry point |
| :--- | :--- | :--- | :--- |
| [`loxihart-ratchet`](https://github.com/Krosebrook/loxihart-ratchet) | Hash-chained Pawl Ledger (`schema: 2`), executable `run-gate` test verifier, and stdlib `stdio` MCP server for AI coding agents. | [![CI](https://github.com/Krosebrook/loxihart-ratchet/actions/workflows/validate.yml/badge.svg)](https://github.com/Krosebrook/loxihart-ratchet/actions/workflows/validate.yml) | `/plugin marketplace add Krosebrook/loxihart-ratchet` |
| [`navigating-ai-reality-plugin`](https://github.com/Krosebrook/navigating-ai-reality-plugin) | Claude Code plugin, 11-tool stateless MCP 2025.11 server (`stdio` and Streamable HTTP), and deterministic money-approval hooks. | [![CI](https://github.com/Krosebrook/navigating-ai-reality-plugin/actions/workflows/build-and-release.yml/badge.svg)](https://github.com/Krosebrook/navigating-ai-reality-plugin/actions/workflows/build-and-release.yml) | `/plugin marketplace add Krosebrook/navigating-ai-reality-plugin` |
| [`loxihart-skills`](https://github.com/Krosebrook/loxihart-skills) | 105 portable domain skills across 6 plugins covering operations, engineering, UI review, and small-business delivery. | [![CI](https://github.com/Krosebrook/loxihart-skills/actions/workflows/validate.yml/badge.svg)](https://github.com/Krosebrook/loxihart-skills/actions/workflows/validate.yml) | `/plugin marketplace add Krosebrook/loxihart-skills` |
| [`augmentor-packs`](https://github.com/Krosebrook/augmentor-packs) | 15 role-based coaching and verification packs for everyday professions with strict non-ghostwriting boundaries. | [![CI](https://github.com/Krosebrook/augmentor-packs/actions/workflows/validate.yml/badge.svg)](https://github.com/Krosebrook/augmentor-packs/actions/workflows/validate.yml) | `/plugin marketplace add Krosebrook/augmentor-packs` |
| [`krosebrook.github.io`](https://github.com/Krosebrook/krosebrook.github.io) | Static developer site, 31-skill Duet catalog (`/duet.html`), cloud-synced Ship Workbench (`/ship-workbench/`), and `llms.txt` index. | Pages | [krosebrook.github.io](https://krosebrook.github.io) |

Supporting infrastructure: [Krosebrook/.github](https://github.com/Krosebrook/.github) (account-wide `SECURITY.md`, YAML issue forms, and PR checklist) and [Krosebrook/dotfiles](https://github.com/Krosebrook/dotfiles) (idempotent Codespaces and POSIX bootstrap, [![CI](https://github.com/Krosebrook/dotfiles/actions/workflows/ci.yml/badge.svg)](https://github.com/Krosebrook/dotfiles/actions/workflows/ci.yml)).

## Self-tested utilities in this repo

Each utility in [`gists/`](gists/MANIFEST.json) runs zero-dependency self-tests inside [`.github/workflows/verify.yml`](.github/workflows/verify.yml) on Node 22 and Python 3.12.

| Utility | Runtime | What it enforces | Self-test command |
| :--- | :--- | :--- | :--- |
| [`mcp_probe.mjs`](gists/mcp-streamable-http-probe/mcp_probe.mjs) | Node 22 | JSON-RPC `initialize` and `tools/list` probe for Streamable HTTP MCP servers (`2025-11-25`) | `node gists/mcp-streamable-http-probe/mcp_probe.mjs --self-test` |
| [`pin_audit.py`](gists/gha-sha-pin-audit/pin_audit.py) | Python 3.12 | Verifies 40-char commit SHA pinning and explicit `permissions` blocks in GitHub Actions | `python3 gists/gha-sha-pin-audit/pin_audit.py --self-test` |
| [`ssrf_guard.mjs`](gists/dns-ssrf-guard/ssrf_guard.mjs) | Node 22 | Pre-flight DNS and IPv4/IPv6 CWE-918 SSRF guard blocking RFC1918, loopback, and metadata IPs | `node gists/dns-ssrf-guard/ssrf_guard.mjs --self-test` |
| [`AGENT_SESSION_HANDOFF.md`](gists/agent-context-template/AGENT_SESSION_HANDOFF.md) | Markdown | Structured context handoff template for multi-session AI engineering work | [`scripts/sync-gists.sh`](scripts/sync-gists.sh) |

Standalone single-file references also live at [gist.github.com/Krosebrook](https://gist.github.com/Krosebrook).

## Engineering defaults

1. **Small gated checkpoints:** Break refactors into reversible slices backed by passing test receipts before merge.
2. **Supply-chain hygiene:** Pin GitHub Actions to 40-character commit SHAs, default `GITHUB_TOKEN` to `contents: read`, and run secret scanning on pull requests.
3. **Source separation:** Label verified facts separately from model-generated drafts and verify against primary files before shipping.
4. **Accessible interfaces:** Enforce keyboard navigation, visible focus states, and WCAG 2.2 AA contrast across public pages.

## Contact

[kyle@loxihart.com](mailto:kyle@loxihart.com) (Business) | [kyle@abstrekkt.com](mailto:kyle@abstrekkt.com) (Writing and community workshops) | [krosebrook.github.io](https://krosebrook.github.io)
