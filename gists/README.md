# Curated Gist Pack (`@Krosebrook`)

Version-controlled, zero-dependency utilities, governance gates, and WCAG 2.2 AA React primitives synchronized with [gist.github.com/Krosebrook](https://gist.github.com/Krosebrook).

Every executable pack in this directory runs automated self-tests on Node 22 and Python 3.12 via [`.github/workflows/verify.yml`](../.github/workflows/verify.yml) (which invokes `bash scripts/sync-gists.sh --dry-run`) before merge.

## Pack catalog

| Pack | Runtime | Primary files | Self-test command |
| :--- | :--- | :--- | :--- |
| [`mcp-streamable-http-probe`](mcp-streamable-http-probe/README.md) | Node 22 | `mcp_probe.mjs` | `node gists/mcp-streamable-http-probe/mcp_probe.mjs --self-test` |
| [`gha-sha-pin-audit`](gha-sha-pin-audit/README.md) | Python 3.12 | `pin_audit.py` | `python3 gists/gha-sha-pin-audit/pin_audit.py --self-test` |
| [`dns-ssrf-guard`](dns-ssrf-guard/README.md) | Node 22 | `ssrf_guard.mjs` | `node gists/dns-ssrf-guard/ssrf_guard.mjs --self-test` |
| [`supabase-rls-policy-audit`](supabase-rls-policy-audit/README.md) | Python 3.12 | `rls_audit.py` | `python3 gists/supabase-rls-policy-audit/rls_audit.py --self-test` |
| [`hitl-action-risk-gate`](hitl-action-risk-gate/README.md) | Node 22 | `hitl_risk_gate.mjs` | `node gists/hitl-action-risk-gate/hitl_risk_gate.mjs --self-test` |
| [`provenance-claim-linter`](provenance-claim-linter/README.md) | Python 3.12 | `provenance_lint.py` | `python3 gists/provenance-claim-linter/provenance_lint.py --self-test` |
| [`wcag-react-primitives`](wcag-react-primitives/README.md) | React 19 / Node 22 | `LiveStatCard.jsx`, `LabeledInput.jsx`, `AccessibleCombobox.jsx`, `AccessibleToggle.jsx` | `node gists/wcag-react-primitives/verify_primitives.mjs --self-test` |
| [`agent-context-template`](agent-context-template/README.md) | Markdown | `AGENT_SESSION_HANDOFF.md` | Checked by `MANIFEST.json` file integrity step |

## Idempotent GitHub Gist synchronization

[`scripts/sync-gists.sh`](../scripts/sync-gists.sh) runs all local self-tests first, then either previews (`--dry-run`) or applies (`--apply`) updates to [GitHub Gist](https://gist.github.com/Krosebrook) via the authenticated `gh` CLI (`gist` token scope required for `--apply`).

- Existing public gists (including the four WCAG 2.2 AA React primitives and `AGENT_SESSION_HANDOFF.md`) are updated in place by Gist ID.
- Publishable CLI packs check your existing public gists by primary filename before calling `gh gist create`, preventing duplicate gist creation on repeat syncs.

```bash
# Preview all commands and run self-tests without network writes
bash scripts/sync-gists.sh --dry-run

# Create missing public gists and update existing gists in place
bash scripts/sync-gists.sh --apply
```
