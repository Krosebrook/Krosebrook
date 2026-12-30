# gha-sha-pin-audit

Zero-dependency Python 3.12 scanner enforcing supply-chain pinning and least-privilege `GITHUB_TOKEN` defaults across `.github/workflows/*.yml`.

## Rules enforced

1. **Top-level `permissions:` block required:** Fails if a workflow relies on implicit repository token defaults (commented-out `# permissions:` lines are ignored).
2. **No `permissions: write-all`:** Rejects blanket write grants across scopes.
3. **Full 40-character commit SHA pinning:** Rejects mutable tag or branch references (`@v4`, `@main`) on third-party `uses:` steps while allowing repository-local `./` actions.

## Usage

```bash
# Run built-in test assertions
python3 gists/gha-sha-pin-audit/pin_audit.py --self-test

# Audit a repository's workflows directory
python3 gists/gha-sha-pin-audit/pin_audit.py .github/workflows

# Emit machine-readable JSON for CI gates
python3 gists/gha-sha-pin-audit/pin_audit.py .github/workflows --json
```

## Exit codes

- `0`: Zero findings (all audited workflows pass).
- `1`: One or more unpinned actions or missing/overbroad permissions blocks found.
- `2`: Target workflow file or directory does not exist.
