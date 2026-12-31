#!/usr/bin/env python3
"""Audit Markdown reviews, research memos, and handoffs for [SOURCED] vs [GENERATED] provenance tags.

Flags bullet or numbered assertion lines containing quantitative metrics (%, $, latency/throughput
units, multipliers, or CVE identifiers) outside fenced code blocks when neither [SOURCED] nor
[GENERATED] is attached to the claim. Optional --require-footer checks for an adversarial
CLAIMS / COUNTEREXAMPLE / CONTRADICTIONS review block.

Usage:
  python3 provenance_lint.py --self-test
  python3 provenance_lint.py docs/audit-memo.md --require-footer
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.+)$")
PROVENANCE_TAG_RE = re.compile(r"\[(?:SOURCED|GENERATED)(?:\s*:[^\]]+)?\]")
QUANT_CLAIM_RE = re.compile(
    r"(?:"
    r"\b\d+(?:\.\d+)?%"
    r"|\$\d[\d,]*(?:\.\d+)?\b"
    r"|\b\d+(?:\.\d+)?\s*(?:ms|req/s|rps|MB|GB|TB|tokens)\b"
    r"|\b\d+(?:\.\d+)?x\b"
    r"|\bCVE-\d{4}-\d{4,}\b"
    r"|\bp9[59]\b"
    r")"
)

REQUIRED_FOOTER_TOKENS = ("CLAIMS", "COUNTEREXAMPLE", "CONTRADICTIONS")


def has_labeled_footer_token(lines: list[str], token: str) -> bool:
    heading_re = re.compile(rf"^\s*#{{1,6}}\s+.*\b{token}\b", re.IGNORECASE)
    label_re = re.compile(
        rf"^\s*(?:(?:[-*+]|\d+[.)])\s+)?\*{{0,2}}{token}\*{{0,2}}\s*[:\-]",
        re.IGNORECASE,
    )
    return any(heading_re.match(line) or label_re.match(line) for line in lines)


def lint_markdown_text(
    text: str,
    label: str = "<memory>",
    require_footer: bool = False,
) -> list[str]:
    findings: list[str] = []
    fence_marker: str | None = None
    non_fence_lines: list[str] = []

    for idx, line in enumerate(text.splitlines(), start=1):
        fmatch = FENCE_RE.match(line)
        if fmatch:
            tok = fmatch.group(1)
            if fence_marker is None:
                fence_marker = tok
                continue
            if tok[0] == fence_marker[0] and len(tok) >= len(fence_marker) and not line[fmatch.end():].strip():
                fence_marker = None
                continue
        if fence_marker is not None:
            continue

        non_fence_lines.append(line)
        item_match = LIST_ITEM_RE.match(line)
        if not item_match:
            continue

        body = item_match.group(1)
        if QUANT_CLAIM_RE.search(body) and not PROVENANCE_TAG_RE.search(body):
            snippet = body.strip()
            if len(snippet) > 72:
                snippet = snippet[:69] + "..."
            findings.append(
                f"{label}:L{idx}: untagged quantitative claim missing [SOURCED] or [GENERATED]: '{snippet}'"
            )

    if require_footer:
        missing = [tok for tok in REQUIRED_FOOTER_TOKENS if not has_labeled_footer_token(non_fence_lines, tok)]
        if missing:
            findings.append(
                f"{label}: missing required review footer section(s): {', '.join(missing)}"
            )

    return findings


def run_self_test() -> int:
    clean_md = """# Architecture Review

- `[SOURCED: wrk benchmark run #42]` Edge worker p95 latency measured 18ms at 450 req/s.
- `[GENERATED: capacity estimate]` Caching static manifests should cut cold reads by 65%.
1) `[SOURCED: NVD]` Patched dependency resolves CVE-2026-10421 before release.

````markdown
```bash
- Untagged example inside nested 3-backtick block with 100ms and $500 is ignored.
```
````

## Review Footer
- CLAIMS: 2 sourced, 1 generated estimate
- COUNTEREXAMPLE: Cache hit ratio drops if query strings carry per-request nonces.
- CONTRADICTIONS: None observed between staging logs and wrangler config.
"""

    dirty_md = """# Draft Audit

This prose paragraph mentions claims, counterexample, and contradictions casually without labeled sections.

- Edge worker latency dropped to 14ms after the patch.
1) Annual cloud spend will fall by $2,400 across staging environments.
- Upgrade mitigates CVE-2026-10421 across worker nodes.
"""

    assert lint_markdown_text(clean_md, "clean.md", require_footer=True) == []
    dirty_hits = lint_markdown_text(dirty_md, "dirty.md", require_footer=True)
    assert len(dirty_hits) == 4, f"Expected 4 findings, got {dirty_hits}"

    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "review.md"
        p.write_text(clean_md, encoding="utf-8")
        assert lint_markdown_text(p.read_text(encoding="utf-8"), str(p), require_footer=True) == []

    print("provenance_lint self-test passed (clean+nested-fence=0 findings, dirty=4 findings)")
    return 0


def main(argv: list[str]) -> int:
    require_footer = "--require-footer" in argv[1:]
    as_json = "--json" in argv[1:]
    args = [a for a in argv[1:] if a not in ("--require-footer", "--json")]

    if "--self-test" in args:
        return run_self_test()
    if not args:
        print(
            "Usage: python3 provenance_lint.py <--self-test | file.md> [--require-footer] [--json]",
            file=sys.stderr,
        )
        return 2

    target = Path(args[0])
    if not target.exists():
        print(f"Path not found: {target}", file=sys.stderr)
        return 2

    files = [target] if target.is_file() else sorted(target.rglob("*.md"))
    findings: list[str] = []
    for md_file in files:
        findings.extend(
            lint_markdown_text(
                md_file.read_text(encoding="utf-8"),
                str(md_file),
                require_footer=require_footer,
            )
        )

    if as_json:
        print(json.dumps({"target": str(target), "count": len(findings), "findings": findings}, indent=2))
    else:
        for item in findings:
            print(item)
        print(f"checked {target}: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
