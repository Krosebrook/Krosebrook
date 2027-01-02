<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/header-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="assets/header-light.svg" />
  <img alt="Kyle (@Krosebrook): Practical AI tools and plain-English guides" src="assets/header-light.svg" width="100%" />
</picture>

[![verify-profile-and-snippets](https://github.com/Krosebrook/Krosebrook/actions/workflows/verify.yml/badge.svg)](https://github.com/Krosebrook/Krosebrook/actions/workflows/verify.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-026BD2)](LICENSE)

Hi, I'm Kyle. I live in Lake County, Illinois, build practical AI workflows for small businesses under 200 people at [Loxihart](https://loxihart.com), and write plain-English AI guides at [Abstrekkt](https://abstrekkt.com).

Everything I publish here follows one simple rule: AI drafts the first pass inside the tools you already use, a real person approves anything touching customers or money, and you keep full ownership of the setup.

## Pick your door

Not sure where to start? Pick the lane that matches what you need today.

| If you are... | Start here |
| :--- | :--- |
| Running a small business or team (under 200 people) | Take the free 3-minute [AI checkup](https://caliper.loxihart.com) (no email needed) or visit [loxihart.com](https://loxihart.com). |
| Using AI in everyday life or work (no coding) | Open the ad-free [AI Without the Hype Guide](https://gemini.google.com/notebook/3cc35c4b-d3b7-4bd8-85ff-30208360b491) or the [7-Day Claude Duet Quick-Start](https://krosebrook.github.io/duet.html). |
| A developer or engineer | Jump to the [open-source catalog](#open-source-catalog) or [under the hood](#under-the-hood-for-developers) below. |

## Play a game

[**Play 15 browser games**](https://krosebrook.github.io/games/). Pick one and it starts in your browser, with nothing to install.

## Is this safe and up to date?

- Open and readable: every public project here is MIT licensed (the games are free to play but keep their own license), so anyone can read the instructions and code before using them.
- You stay in charge: none of these tools send emails or spend money on their own. Anything sensitive pauses for your explicit approval.
- Maintained in December 2026: automated tests check every repository on each update so links and scripts stay working.

## Open-source catalog

| Project | What it helps you do (plain English) | Who it is for | Status |
| :--- | :--- | :--- | :--- |
| [`navigating-ai-reality-plugin`](https://github.com/Krosebrook/navigating-ai-reality-plugin) | A calm reality check on what AI can and cannot do, plus practical tools to spot scams, catch yes-man answers, and protect your money and focus. | Everyday users and developers | [![CI](https://github.com/Krosebrook/navigating-ai-reality-plugin/actions/workflows/build-and-release.yml/badge.svg)](https://github.com/Krosebrook/navigating-ai-reality-plugin/actions/workflows/build-and-release.yml) |
| [`augmentor-packs`](https://github.com/Krosebrook/augmentor-packs) | Fifteen ready-made coaching packs (117 coaching skills, plus 5 optional MCP data add-ons) for students, parents, teachers, trades or founders that help you think and check your work without ghostwriting for you. | Everyday users and developers | [![CI](https://github.com/Krosebrook/augmentor-packs/actions/workflows/validate.yml/badge.svg)](https://github.com/Krosebrook/augmentor-packs/actions/workflows/validate.yml) |
| [`loxihart-skills`](https://github.com/Krosebrook/loxihart-skills) | 105 reusable instruction packs covering operations, design, engineering or small-business workflows. | Operators and developers | [![CI](https://github.com/Krosebrook/loxihart-skills/actions/workflows/validate.yml/badge.svg)](https://github.com/Krosebrook/loxihart-skills/actions/workflows/validate.yml) |
| [`loxihart-ratchet`](https://github.com/Krosebrook/loxihart-ratchet) | Step-by-step quality checkpoints for AI coding tools so code changes only move forward after real tests and independent review pass. | Software developers | [![CI](https://github.com/Krosebrook/loxihart-ratchet/actions/workflows/validate.yml/badge.svg)](https://github.com/Krosebrook/loxihart-ratchet/actions/workflows/validate.yml) |
| [`krosebrook.github.io`](https://github.com/Krosebrook/krosebrook.github.io) | Public homepage with the 7-Day Claude Duet starter runbook (`/duet.html`), 31 one-click starter `.zip` downloads (11 pre-packaged core archives plus 20 browser-built skill ZIPs), and the cloud-synced Ship Workbench (`/ship-workbench/`). | Everyone | [Live site](https://krosebrook.github.io) |

Account defaults and workspace setup live in [Krosebrook/.github](https://github.com/Krosebrook/.github) and [Krosebrook/dotfiles](https://github.com/Krosebrook/dotfiles) ([![CI](https://github.com/Krosebrook/dotfiles/actions/workflows/ci.yml/badge.svg)](https://github.com/Krosebrook/dotfiles/actions/workflows/ci.yml)).

## Under the hood (for developers)

### Self-tested utilities in this repository

Each executable pack in [`gists/`](gists/README.md) ([manifest](gists/MANIFEST.json)) runs zero-dependency self-tests inside [`.github/workflows/verify.yml`](.github/workflows/verify.yml) on Node 22 and Python 3.12, while the Markdown handoff pack is checked for manifest integrity. All packs sync idempotently via [`scripts/sync-gists.sh`](scripts/sync-gists.sh).

| Utility | Runtime | What it checks | Self-test command |
| :--- | :--- | :--- | :--- |
| [`mcp_probe.mjs`](gists/mcp-streamable-http-probe/mcp_probe.mjs) | Node 22 | JSON-RPC + mixed-newline SSE `initialize`, server `ping` reply, `notifications/initialized`, `401` auth gate, and `tools/list` probe for Streamable HTTP MCP (`2025-11-25`) | `node gists/mcp-streamable-http-probe/mcp_probe.mjs --self-test` |
| [`pin_audit.py`](gists/gha-sha-pin-audit/pin_audit.py) | Python 3.12 | Verifies 40-char commit SHA pinning, explicit `permissions` blocks, and zero `write-all` grants across inline, multiline, and folded YAML workflows | `python3 gists/gha-sha-pin-audit/pin_audit.py --self-test` |
| [`ssrf_guard.mjs`](gists/dns-ssrf-guard/ssrf_guard.mjs) | Node 22 | Pre-flight DNS and IPv4/128-bit IPv6 CWE-918 SSRF guard blocking private, loopback, Teredo, local NAT64, and private/reserved NAT64 or 6to4 targets | `node gists/dns-ssrf-guard/ssrf_guard.mjs --self-test` |
| [`rls_audit.py`](gists/supabase-rls-policy-audit/rls_audit.py) | Python 3.12 | Static SQL migration scanner verifying `ENABLE ROW LEVEL SECURITY`, `UPDATE` `WITH CHECK` clauses, and unrestricted `true` predicates | `python3 gists/supabase-rls-policy-audit/rls_audit.py --self-test` |
| [`hitl_risk_gate.mjs`](gists/hitl-action-risk-gate/hitl_risk_gate.mjs) | Node 22 | Deterministic pre-execution AI tool risk classifier with HMAC-signed approval cards, SHA-256 payload digests, and TTL-pruned in-process replay tracking | `node gists/hitl-action-risk-gate/hitl_risk_gate.mjs --self-test` |
| [`provenance_lint.py`](gists/provenance-claim-linter/provenance_lint.py) | Python 3.12 | Markdown auditor requiring `[SOURCED]` or `[GENERATED]` provenance tags on quantitative list assertions | `python3 gists/provenance-claim-linter/provenance_lint.py --self-test` |
| [`wcag-react-primitives/`](gists/wcag-react-primitives/README.md) | React 19 / Node 22 | Static WCAG/ARIA contract checks for four React 19 UI primitives (`LiveStatCard`, `LabeledInput`, `AccessibleCombobox`, `AccessibleToggle`) | `node gists/wcag-react-primitives/verify_primitives.mjs --self-test` |
| [`AGENT_SESSION_HANDOFF.md`](gists/agent-context-template/AGENT_SESSION_HANDOFF.md) | Markdown | Stateful multi-session AI engineering handoff template with verified HEAD SHA, provenance ledger, and rollback block | `bash scripts/sync-gists.sh --dry-run` |

Standalone single-file references also live at [gist.github.com/Krosebrook](https://gist.github.com/Krosebrook).

### Engineering defaults

1. Small gated checkpoints: break refactors into reversible slices backed by passing test receipts before merge.
2. Supply-chain hygiene: pin GitHub Actions to 40-character commit SHAs, default `GITHUB_TOKEN` to `contents: read`, and run secret scanning on pull requests.
3. Source separation: label verified facts separately from model-generated drafts and check primary files before shipping.
4. Accessible interfaces: enforce keyboard support and WCAG 2.2 AA contrast across public pages.

## Contact

[kyle@loxihart.com](mailto:kyle@loxihart.com) (Business) | [kyle@abstrekkt.com](mailto:kyle@abstrekkt.com) (Writing and community workshops) | [krosebrook.github.io](https://krosebrook.github.io)
