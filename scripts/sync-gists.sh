#!/usr/bin/env bash
# Idempotently publish or update curated snippet packs on GitHub Gist using the authenticated `gh` CLI.
# Runs all zero-dependency self-tests and MANIFEST.json integrity checks before touching GitHub Gist.
#
# Usage:
#   bash scripts/sync-gists.sh --dry-run
#   bash scripts/sync-gists.sh --apply

set -euo pipefail

MODE="${1:---dry-run}"
GIST_INDEX_JSON=""

run_or_echo() {
  if [[ "${MODE}" == "--apply" ]]; then
    "$@"
  else
    printf '[dry-run] '
    printf '%q ' "$@"
    printf '\n'
  fi
}

load_existing_gists() {
  if [[ "${MODE}" == "--apply" && -z "${GIST_INDEX_JSON}" ]]; then
    GIST_INDEX_JSON="$(gh api '/gists?per_page=100')"
  fi
}

find_gist_id_by_filename() {
  local target_file="$1"
  if [[ "${MODE}" != "--apply" || -z "${GIST_INDEX_JSON}" ]]; then
    return 0
  fi
  GIST_INDEX_JSON="${GIST_INDEX_JSON}" python3 -c '
import json, os, sys
target = sys.argv[1]
items = json.loads(os.environ.get("GIST_INDEX_JSON", "[]"))
for gist in items:
    files = gist.get("files") or {}
    if target in files:
        print(gist["id"])
        break
' "${target_file}"
}

sync_pack() {
  local primary_name="$1"
  local description="$2"
  shift 2
  local files=("$@")

  if [[ "${MODE}" != "--apply" ]]; then
    run_or_echo gh gist create "${files[@]}" --public --desc "${description}"
    return 0
  fi

  load_existing_gists
  local existing_id
  existing_id="$(find_gist_id_by_filename "${primary_name}")"

  if [[ -n "${existing_id}" ]]; then
    echo "Updating existing gist ${existing_id} (${primary_name})..."
    gh gist edit "${existing_id}" --desc "${description}"
    for f in "${files[@]}"; do
      gh gist edit "${existing_id}" --add "${f}"
    done
  else
    echo "Creating new public gist for ${primary_name}..."
    gh gist create "${files[@]}" --public --desc "${description}"
  fi
}

echo "1. Verifying MANIFEST.json paths and local snippet self-tests..."
python3 -c '
import json, sys
from pathlib import Path
manifest = json.loads(Path("gists/MANIFEST.json").read_text(encoding="utf-8"))
missing = []
for g in manifest.get("existing_public_gists", []):
    src = g.get("local_source")
    if src and not Path(src).is_file():
        missing.append(src)
for pack in manifest.get("publishable_gist_packs", []):
    for f in pack.get("files", []):
        if not Path(f).is_file():
            missing.append(f)
if missing:
    print("Missing MANIFEST files:", missing, file=sys.stderr)
    sys.exit(1)
pack_count = len(manifest.get("publishable_gist_packs", []))
print(f"MANIFEST.json verified ({pack_count} packs, 0 missing files)")
'
node gists/mcp-streamable-http-probe/mcp_probe.mjs --self-test
python3 gists/gha-sha-pin-audit/pin_audit.py --self-test
python3 gists/gha-sha-pin-audit/pin_audit.py .github/workflows
node gists/dns-ssrf-guard/ssrf_guard.mjs --self-test
python3 gists/supabase-rls-policy-audit/rls_audit.py --self-test
node gists/hitl-action-risk-gate/hitl_risk_gate.mjs --self-test
python3 gists/provenance-claim-linter/provenance_lint.py --self-test
node gists/wcag-react-primitives/verify_primitives.mjs --self-test

echo "2. Syncing curated public CLI and governance gist packs..."
sync_pack "mcp_probe.mjs" \
  "mcp-streamable-http-probe: Zero-dependency Node 22 JSON-RPC + SSE probe for Streamable HTTP MCP servers (2025-11-25)" \
  gists/mcp-streamable-http-probe/mcp_probe.mjs \
  gists/mcp-streamable-http-probe/README.md

sync_pack "pin_audit.py" \
  "gha-sha-pin-audit: Zero-dependency Python 3 scanner for 40-char commit SHA pinning and permissions blocks in GitHub Actions" \
  gists/gha-sha-pin-audit/pin_audit.py \
  gists/gha-sha-pin-audit/README.md

sync_pack "ssrf_guard.mjs" \
  "dns-ssrf-guard: Pre-flight DNS and 128-bit IPv4/IPv6 CWE-918 SSRF guard for outbound webhook and MCP clients in Node 22+" \
  gists/dns-ssrf-guard/ssrf_guard.mjs \
  gists/dns-ssrf-guard/README.md

sync_pack "rls_audit.py" \
  "supabase-rls-policy-audit: Zero-dependency Python 3 SQL scanner verifying Supabase ENABLE ROW LEVEL SECURITY and UPDATE WITH CHECK clauses" \
  gists/supabase-rls-policy-audit/rls_audit.py \
  gists/supabase-rls-policy-audit/README.md

sync_pack "hitl_risk_gate.mjs" \
  "hitl-action-risk-gate: Deterministic pre-execution AI tool risk classifier with 5-field approval cards and SHA-256 payload digests" \
  gists/hitl-action-risk-gate/hitl_risk_gate.mjs \
  gists/hitl-action-risk-gate/README.md

sync_pack "provenance_lint.py" \
  "provenance-claim-linter: Zero-dependency Python 3 Markdown linter requiring [SOURCED] or [GENERATED] tags on quantitative audit claims" \
  gists/provenance-claim-linter/provenance_lint.py \
  gists/provenance-claim-linter/README.md

echo "3. Updating existing public WCAG 2.2 AA React primitives and Session Handoff gists..."
run_or_echo gh gist edit 5d2c0ceb9aa8f1df149217e14030414c \
  --add gists/wcag-react-primitives/LiveStatCard.jsx \
  --desc "LiveStatCard.jsx: WCAG 2.2 AA React 19 metric card with atomic polite live region and non-color trend indicators"

run_or_echo gh gist edit 258b94c144024361edc319af297376e0 \
  --add gists/wcag-react-primitives/LabeledInput.jsx \
  --desc "LabeledInput.jsx: WCAG 2.2 AA React 19 form field with useId aria-describedby merging, aria-invalid, and 44px target height"

run_or_echo gh gist edit f891b2bbee3dd16da8118c9618a73de9 \
  --add gists/wcag-react-primitives/AccessibleCombobox.jsx \
  --desc "AccessibleCombobox.jsx: WAI-ARIA 1.2 & WCAG 2.2 AA React 19 editable combobox with aria-activedescendant keyboard navigation"

run_or_echo gh gist edit 2b90f93b8b0b7b5ef386df3dff7249b1 \
  --add gists/wcag-react-primitives/AccessibleToggle.jsx \
  --desc "AccessibleToggle.jsx: WCAG 2.2 AA React 19 switch control using native button role=switch and non-color state labels"

run_or_echo gh gist edit fc1e5ebee4d9cc37077887bb8bd75406 \
  --add gists/agent-context-template/AGENT_SESSION_HANDOFF.md \
  --desc "Agent Session Handoff & Memory Template (Stateful SHA + Provenance Ledger + Rollback Checkpoint)"
