#!/usr/bin/env bash
# Idempotently publish or update curated snippet packs on GitHub Gist using the authenticated `gh` CLI.
# Runs all zero-dependency self-tests and MANIFEST.json integrity checks before touching GitHub Gist.
#
# Usage:
#   bash scripts/sync-gists.sh --dry-run
#   bash scripts/sync-gists.sh --apply

set -euo pipefail

MODE="${1:---dry-run}"
GIST_INDEX_FILE=""

cleanup() {
  if [[ -n "${GIST_INDEX_FILE}" && -f "${GIST_INDEX_FILE}" ]]; then
    rm -f "${GIST_INDEX_FILE}"
  fi
}
trap cleanup EXIT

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
  if [[ "${MODE}" == "--apply" && -z "${GIST_INDEX_FILE}" ]]; then
    GIST_INDEX_FILE="$(mktemp)"
    gh api '/gists?per_page=100' --paginate | python3 -c '
import json, sys
raw = sys.stdin.read()
dec = json.JSONDecoder()
idx, n = 0, len(raw)
merged = []
while idx < n:
    while idx < n and raw[idx].isspace():
        idx += 1
    if idx >= n:
        break
    page, idx = dec.raw_decode(raw, idx)
    if isinstance(page, list):
        merged.extend(page)
print(json.dumps(merged))
' > "${GIST_INDEX_FILE}"
  fi
}

find_gist_id_for_pack() {
  local pack_slug="$1"
  local target_file="$2"
  if [[ "${MODE}" != "--apply" || -z "${GIST_INDEX_FILE}" ]]; then
    return 0
  fi
  python3 -c '
import json, sys
from pathlib import Path

slug, target, index_path = sys.argv[1], sys.argv[2], sys.argv[3]
manifest = json.loads(Path("gists/MANIFEST.json").read_text(encoding="utf-8"))
for pack in manifest.get("publishable_gist_packs", []):
    if pack.get("slug") == slug and pack.get("gist_id"):
        print(pack["gist_id"])
        sys.exit(0)

items = json.loads(Path(index_path).read_text(encoding="utf-8"))
matches = []
for gist in items:
    if not gist.get("public", False):
        continue
    files = gist.get("files") or {}
    desc = (gist.get("description") or "").strip()
    if target in files and desc.startswith(f"{slug}:"):
        matches.append(gist["id"])

if len(matches) > 1:
    print(f"Ambiguous public gists matching {slug} ({target}): {matches}", file=sys.stderr)
    sys.exit(1)
if len(matches) == 1:
    print(matches[0])
' "${pack_slug}" "${target_file}" "${GIST_INDEX_FILE}"
}

sync_pack() {
  local pack_slug="$1"
  local primary_name="$2"
  local description="$3"
  shift 3
  local files=("$@")

  if [[ "${MODE}" != "--apply" ]]; then
    run_or_echo gh gist create "${files[@]}" --public --desc "${description}"
    return 0
  fi

  load_existing_gists
  local existing_id
  existing_id="$(find_gist_id_for_pack "${pack_slug}" "${primary_name}")"

  if [[ -n "${existing_id}" ]]; then
    echo "Updating existing gist ${existing_id} (${pack_slug})..."
    for f in "${files[@]}"; do
      gh gist edit "${existing_id}" --add "${f}" --desc "${description}"
    done
  else
    echo "Creating new public gist for ${pack_slug} (${primary_name})..."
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
sync_pack "mcp-streamable-http-probe" "mcp_probe.mjs" \
  "mcp-streamable-http-probe: Zero-dependency Node 22 JSON-RPC + SSE probe for Streamable HTTP MCP servers (2025-11-25)" \
  gists/mcp-streamable-http-probe/mcp_probe.mjs \
  gists/mcp-streamable-http-probe/README.md

sync_pack "gha-sha-pin-audit" "pin_audit.py" \
  "gha-sha-pin-audit: Zero-dependency Python 3 scanner for 40-char commit SHA pinning and permissions blocks in GitHub Actions" \
  gists/gha-sha-pin-audit/pin_audit.py \
  gists/gha-sha-pin-audit/README.md

sync_pack "dns-ssrf-guard" "ssrf_guard.mjs" \
  "dns-ssrf-guard: Pre-flight DNS and IPv4/128-bit IPv6 CWE-918 SSRF guard for outbound webhook and MCP clients in Node 22+" \
  gists/dns-ssrf-guard/ssrf_guard.mjs \
  gists/dns-ssrf-guard/README.md

sync_pack "supabase-rls-policy-audit" "rls_audit.py" \
  "supabase-rls-policy-audit: Zero-dependency Python 3 SQL scanner verifying Supabase ENABLE ROW LEVEL SECURITY and UPDATE WITH CHECK clauses" \
  gists/supabase-rls-policy-audit/rls_audit.py \
  gists/supabase-rls-policy-audit/README.md

sync_pack "hitl-action-risk-gate" "hitl_risk_gate.mjs" \
  "hitl-action-risk-gate: Deterministic pre-execution AI tool risk classifier with signed single-use approval cards and SHA-256 payload digests" \
  gists/hitl-action-risk-gate/hitl_risk_gate.mjs \
  gists/hitl-action-risk-gate/README.md

sync_pack "provenance-claim-linter" "provenance_lint.py" \
  "provenance-claim-linter: Zero-dependency Python 3 Markdown linter requiring [SOURCED] or [GENERATED] tags on quantitative list assertions" \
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
