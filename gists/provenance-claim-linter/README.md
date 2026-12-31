# provenance-claim-linter

Zero-dependency Python 3.12 Markdown auditor enforcing `[SOURCED]` vs `[GENERATED]` provenance attribution on quantitative assertions in technical audits, research memos, and PR reviews.

## What it checks

1. **Quantitative claim tagging:** Scans Markdown list assertions (ignoring fenced code blocks) for percentages (`%`), dollar amounts (`$`), latency/throughput figures (`ms`, `req/s`, `rps`, `MB`, `GB`, `tokens`), multipliers (`2.5x`), `p95`/`p99` metrics, and `CVE-YYYY-NNNN` identifiers, requiring each claim line to include `[SOURCED]` / `[SOURCED: ...]` or `[GENERATED]` / `[GENERATED: ...]`.
2. **Optional adversarial footer check (`--require-footer`):** Verifies high-stakes decision memos include `CLAIMS`, `COUNTEREXAMPLE`, and `CONTRADICTIONS` review sections.

## Usage

```bash
# Run built-in verification suite
python3 gists/provenance-claim-linter/provenance_lint.py --self-test

# Audit a review memo or handoff packet
python3 gists/provenance-claim-linter/provenance_lint.py .claude/HANDOFF.md

# Enforce CLAIMS / COUNTEREXAMPLE / CONTRADICTIONS footer on an audit
python3 gists/provenance-claim-linter/provenance_lint.py docs/audit.md --require-footer
```
