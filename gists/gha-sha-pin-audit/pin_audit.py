#!/usr/bin/env python3
"""Audit GitHub Actions workflows for full 40-char commit SHA pinning and explicit permissions.

Usage:
  python3 pin_audit.py --self-test
  python3 pin_audit.py .github/workflows
  python3 pin_audit.py .github/workflows --json
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

USES_RE = re.compile(r"^[ \t]*(?:-[ \t]*)?uses:[ \t]*([^#\s]+)", re.MULTILINE)
SHA_PIN_RE = re.compile(r"^[^@]+@[0-9a-fA-F]{40}$")
PERMISSIONS_RE = re.compile(r"^permissions[ \t]*:", re.MULTILINE)
WRITE_ALL_RE = re.compile(
    r"^[ \t]*permissions[ \t]*:[ \t]*(?:write-all(?![\w-])|['\"]write-all['\"])[ \t]*(?:#.*)?$",
    re.MULTILINE | re.IGNORECASE,
)
BLOCK_SCALAR_OPEN_RE = re.compile(
    r"^([ \t]*)(?:-[ \t]*)?([A-Za-z0-9_-]+)[ \t]*:[ \t]*([|>][0-9+-]*)[ \t]*(?:#.*)?$"
)


def strip_comments_and_block_scalars(text: str) -> tuple[str, list[tuple[int, str]]]:
    """Strip full-line comments and non-permissions block scalars while capturing folded permissions."""
    out_lines: list[str] = []
    block_indent: int | None = None
    block_key: str | None = None
    block_start_line: int = 0
    block_values: list[str] = []
    folded_permissions: list[tuple[int, str]] = []

    def flush_permissions_block() -> None:
        nonlocal block_key, block_values
        if block_key and block_key.lower() == "permissions" and block_values:
            folded_permissions.append((block_start_line, " ".join(block_values).strip()))
        block_key = None
        block_values = []

    for idx, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip(" \t")
        if not stripped or stripped.startswith("#"):
            out_lines.append("")
            continue

        indent = len(line) - len(stripped)
        if block_indent is not None:
            if indent > block_indent:
                if block_key and block_key.lower() == "permissions":
                    block_values.append(stripped.strip())
                out_lines.append("")
                continue
            flush_permissions_block()
            block_indent = None

        bmatch = BLOCK_SCALAR_OPEN_RE.match(line)
        if bmatch:
            block_indent = len(bmatch.group(1))
            block_key = bmatch.group(2)
            block_start_line = idx
            block_values = []
            out_lines.append(line)
            continue

        out_lines.append(line)

    flush_permissions_block()
    return "\n".join(out_lines), folded_permissions


def audit_workflow_text(text: str, label: str = "<memory>") -> list[str]:
    findings: list[str] = []
    cleaned, folded_permissions = strip_comments_and_block_scalars(text)
    if not PERMISSIONS_RE.search(cleaned):
        findings.append(f"{label}: missing top-level 'permissions:' block")
    for match in WRITE_ALL_RE.finditer(cleaned):
        line = cleaned.count("\n", 0, match.start()) + 1
        findings.append(f"{label}:L{line}: overly broad 'permissions: write-all' is prohibited")
    for line_no, val in folded_permissions:
        norm = val.strip().strip("\"'").lower()
        if norm == "write-all":
            findings.append(f"{label}:L{line_no}: overly broad 'permissions: write-all' is prohibited")
    for match in USES_RE.finditer(cleaned):
        ref = match.group(1).strip("\"'")
        if ref.startswith("./") or ref.startswith("docker://"):
            continue
        if not SHA_PIN_RE.match(ref):
            line = cleaned.count("\n", 0, match.start()) + 1
            findings.append(f"{label}:L{line}: unpinned action reference '{ref}'")
    return findings


def audit_path(target: Path) -> list[str]:
    files = (
        [target]
        if target.is_file()
        else sorted(list(target.glob("*.yml")) + list(target.glob("*.yaml")))
    )
    all_findings: list[str] = []
    for wf in files:
        all_findings.extend(audit_workflow_text(wf.read_text(encoding="utf-8"), str(wf)))
    return all_findings


def run_self_test() -> int:
    clean_yml = (
        "name: ci\n"
        "on: [push]\n"
        "permissions:\n"
        "  contents: read\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - uses: ./local-action\n"
        "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
        "      - run: |\n"
        "          echo 'permissions: write-all inside block scalar must not trigger'\n"
    )
    dirty_yml = (
        "name: ci\n"
        "# permissions: contents: read (commented out should still fail)\n"
        "on: [push]\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      # preceding comment must preserve line 9 on uses\n"
        "      - uses: actions/checkout@v4\n"
    )
    for raw_val in ("write-all", '"write-all"', "'write-all'", ">-\n  write-all"):
        wf = (
            "name: ci\n"
            "on: [push]\n"
            f"permissions: {raw_val}\n"
            "jobs:\n"
            "  test:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
        )
        hits = audit_workflow_text(wf, "write_all.yml")
        assert len(hits) == 1 and "write-all" in hits[0], f"Expected write-all hit for {raw_val}, got {hits}"

    assert audit_workflow_text(clean_yml, "clean.yml") == []
    dirty_hits = audit_workflow_text(dirty_yml, "dirty.yml")
    assert len(dirty_hits) == 2, f"Expected 2 findings, got {dirty_hits}"
    assert any(":L9:" in h for h in dirty_hits), f"Expected exact L9 line location, got {dirty_hits}"
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "ci.yml"
        p.write_text(clean_yml, encoding="utf-8")
        assert audit_path(Path(tmp)) == []
    print("pin_audit self-test passed (clean+block-scalar=0, dirty=2 with exact line, write-all=4 forms)")
    return 0


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if a != "--json"]
    as_json = "--json" in argv[1:]
    if "--self-test" in args:
        return run_self_test()
    target = Path(args[0]) if args else Path(".github/workflows")
    if not target.exists():
        print(f"Path not found: {target}", file=sys.stderr)
        return 2
    findings = audit_path(target)
    if as_json:
        print(json.dumps({"target": str(target), "count": len(findings), "findings": findings}, indent=2))
    else:
        for item in findings:
            print(item)
        print(f"checked {target}: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
