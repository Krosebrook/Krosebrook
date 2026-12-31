# gha-sha-pin-audit

Zero-dependency Python 3.12 scanner enforcing supply-chain pinning and least-privilege `GITHUB_TOKEN` defaults across YAML workflows under `.github/workflows/` (`*.yml` and `*.yaml`).

## Rules enforced

1. Requires a top-level `permissions:` block and fails if a workflow relies on implicit repository token defaults (commented-out `# permissions:` lines and `run: |` block-scalar scripts are ignored).
2. Rejects blanket `permissions: write-all` grants in both unquoted and quoted YAML scalar forms across workflow and job scopes.
3. Enforces full 40-character commit SHA pinning on third-party action repository `uses:` steps (`@v4` and `@main` are rejected), while allowing repository-local `./` actions and `docker://` container URI references.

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
