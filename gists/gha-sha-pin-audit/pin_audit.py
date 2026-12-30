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

USES_RE = re.compile(r"^\s*(?:-\s*)?uses:\s*([^#\s]+)", re.MULTILINE)
SHA_PIN_RE = re.compile(r"^[^@]+@[0-9a-fA-F]{40}$")
PERMISSIONS_RE = re.compile(r"^permissions\s*:", re.MULTILINE)
WRITE_ALL_RE = re.compile(r"^\s*permissions\s*:\s*write-all\b", re.MULTILINE | re.IGNORECASE)


def strip_comment_lines(text: str) -> str:
    return "\n".join(
        "" if line.lstrip().startswith("#") else line
        for line in text.splitlines()
    )


def audit_workflow_text(text: str, label: str = "<memory>") -> list[str]:
    findings: list[str] = []
    cleaned = strip_comment_lines(text)
    if not PERMISSIONS_RE.search(cleaned):
        findings.append(f"{label}: missing top-level 'permissions:' block")
    for match in WRITE_ALL_RE.finditer(cleaned):
        line = cleaned.count("\n", 0, match.start()) + 1
        findings.append(f"{label}:L{line}: overly broad 'permissions: write-all' is prohibited")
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
    )
    dirty_yml = (
        "name: ci\n"
        "# permissions: contents: read (commented out should still fail)\n"
        "on: [push]\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - uses: actions/checkout@v4\n"
    )
    write_all_yml = (
        "name: ci\n"
        "on: [push]\n"
        "permissions: write-all\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
    )
    assert audit_workflow_text(clean_yml, "clean.yml") == []
    dirty_hits = audit_workflow_text(dirty_yml, "dirty.yml")
    assert len(dirty_hits) == 2, f"Expected 2 findings, got {dirty_hits}"
    write_hits = audit_workflow_text(write_all_yml, "write_all.yml")
    assert len(write_hits) == 1 and "write-all" in write_hits[0], f"Unexpected: {write_hits}"
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "ci.yml"
        p.write_text(clean_yml, encoding="utf-8")
        assert audit_path(Path(tmp)) == []
    print("pin_audit self-test passed (clean=0, dirty=2, write-all=1)")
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
