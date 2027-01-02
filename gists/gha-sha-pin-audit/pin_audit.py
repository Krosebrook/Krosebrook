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

USES_SAME_LINE_RE = re.compile(
    r"""^[ \t]*(?:-[ \t]*)?(?:uses|"uses"|'uses')[ \t]*:[ \t]*(?:(?:&[^\s#]+|![^\s#]+)[ \t]+)*("[^"\r\n]*"|'[^'\r\n]*'|[^#\r\n\s]+)"""
)
FLOW_USES_KEY_RE = re.compile(
    r"""^(?:uses|"uses"|'uses')[ \t]*:[ \t]*(?:(?:&[^\s#,}\]]+|![^\s#,}\]]+)[ \t]+)*"""
)
RUN_LINE_RE = re.compile(r"""^[ \t]*(?:-[ \t]*)?(?:run|"run"|'run')[ \t]*:""")
USES_NEXT_LINE_RE = re.compile(
    r"""^([ \t]*)(-[ \t]*)?(?:uses|"uses"|'uses')[ \t]*:[ \t]*(?:#[^\n]*)?\n(?:[ \t]*\n)*([ \t]+)(?:(?:&[^\s#]+|![^\s#]+)[ \t]+)*("[^"\r\n]*"|'[^'\r\n]*'|(?:docker://[^\s#]+|[^\s#:]+))[ \t]*(?:#[^\n]*)?$""",
    re.MULTILINE,
)
SHA_PIN_RE = re.compile(r"^[^@]+@[0-9a-fA-F]{40}$")
PERMISSIONS_RE = re.compile(r"^permissions[ \t]*:", re.MULTILINE)
WRITE_ALL_SAME_LINE_RE = re.compile(
    r"^[ \t]*permissions[ \t]*:[ \t]*(?:write-all(?![\w-])|['\"]write-all['\"])[ \t]*(?:#[^\n]*)?$",
    re.MULTILINE | re.IGNORECASE,
)
WRITE_ALL_NEXT_LINE_RE = re.compile(
    r"^([ \t]*)(-[ \t]*)?permissions[ \t]*:[ \t]*(?:#[^\n]*)?\n(?:[ \t]*\n)*([ \t]+)(?:write-all(?![\w-])|['\"]write-all['\"])[ \t]*(?:#[^\n]*)?$",
    re.MULTILINE | re.IGNORECASE,
)
BLOCK_SCALAR_OPEN_RE = re.compile(
    r"""^([ \t]*)(-[ \t]*)?(?:"([^"\r\n]+)"|'([^'\r\n]+)'|([A-Za-z0-9_-]+))[ \t]*:[ \t]*([|>][0-9+-]*)[ \t]*(?:#.*)?$"""
)


def strip_comments_and_block_scalars(text: str) -> tuple[str, list[tuple[str, int, str]]]:
    """Strip full-line comments and block scalars while capturing folded permissions/uses values."""
    out_lines: list[str] = []
    block_indent: int | None = None
    block_key: str | None = None
    block_start_line: int = 0
    block_values: list[str] = []
    folded_scalars: list[tuple[str, int, str]] = []

    def flush_folded_block() -> None:
        nonlocal block_key, block_values
        if block_key and block_key.lower() in ("permissions", "uses") and block_values:
            folded_scalars.append((block_key.lower(), block_start_line, " ".join(block_values).strip()))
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
                if block_key and block_key.lower() in ("permissions", "uses"):
                    block_values.append(stripped.strip())
                out_lines.append("")
                continue
            flush_folded_block()
            block_indent = None

        bmatch = BLOCK_SCALAR_OPEN_RE.match(line)
        if bmatch:
            lead = bmatch.group(1)
            dash = bmatch.group(2) or ""
            key = bmatch.group(3) or bmatch.group(4) or bmatch.group(5)
            # In YAML compact list-item mappings (`- run: |`), sibling keys sit at the key column after `- `.
            block_indent = len(lead) + len(dash)
            block_key = key
            block_start_line = idx
            block_values = []
            if key.lower() == "uses":
                out_lines.append("")
            else:
                out_lines.append(f"{lead}{dash}{key}: __block_scalar__")
            continue

        out_lines.append(line)

    flush_folded_block()
    return "\n".join(out_lines), folded_scalars


def _extract_flow_uses(line: str, start_depth: int) -> tuple[list[str], int]:
    """Extract `uses` values inside YAML flow mappings on a single line while tracking flow depth."""
    refs: list[str] = []
    depth = start_depth
    at_entry_start = start_depth > 0
    i = 0
    n = len(line)

    while i < n:
        ch = line[i]
        if ch in (" ", "\t"):
            i += 1
            continue

        # YAML inline comment starts at '#' when at line start or preceded by whitespace
        if ch == "#" and (i == 0 or line[i - 1] in (" ", "\t")):
            break

        if depth > 0 and at_entry_start:
            kmatch = FLOW_USES_KEY_RE.match(line[i:])
            if kmatch:
                i += kmatch.end()
                if i < n and line[i] == '"':
                    j = i + 1
                    while j < n:
                        if line[j] == "\\" and j + 1 < n:
                            j += 2
                            continue
                        if line[j] == '"':
                            j += 1
                            break
                        j += 1
                    refs.append(line[i:j])
                    i = j
                elif i < n and line[i] == "'":
                    j = i + 1
                    while j < n:
                        if line[j] == "'" and j + 1 < n and line[j + 1] == "'":
                            j += 2
                            continue
                        if line[j] == "'":
                            j += 1
                            break
                        j += 1
                    refs.append(line[i:j])
                    i = j
                else:
                    j = i
                    while j < n and line[j] not in (" ", "\t", ",", "}", "]", "#"):
                        j += 1
                    if j > i:
                        refs.append(line[i:j])
                        i = j
                at_entry_start = False
                continue

        if ch == '"':
            j = i + 1
            while j < n:
                if line[j] == "\\" and j + 1 < n:
                    j += 2
                    continue
                if line[j] == '"':
                    j += 1
                    break
                j += 1
            i = j
            at_entry_start = False
            continue

        if ch == "'":
            j = i + 1
            while j < n:
                if line[j] == "'" and j + 1 < n and line[j + 1] == "'":
                    j += 2
                    continue
                if line[j] == "'":
                    j += 1
                    break
                j += 1
            i = j
            at_entry_start = False
            continue

        if ch in ("{", "["):
            depth += 1
            at_entry_start = ch == "{"
            i += 1
            continue

        if ch in ("}", "]"):
            depth = max(0, depth - 1)
            at_entry_start = False
            i += 1
            continue

        if ch == "," and depth > 0:
            at_entry_start = True
            i += 1
            continue

        at_entry_start = False
        i += 1

    return refs, depth


def _check_action_ref(ref_raw: str, line_no: int, label: str, out: list[tuple[int, str]]) -> None:
    ref = ref_raw.strip("\"'")
    if ref == "__block_scalar__" or ref.startswith("./") or ref.startswith("docker://"):
        return
    if not SHA_PIN_RE.match(ref):
        out.append((line_no, f"{label}:L{line_no}: unpinned action reference '{ref}'"))


def audit_workflow_text(text: str, label: str = "<memory>") -> list[str]:
    text = text.lstrip("\ufeff")
    numbered_findings: list[tuple[int, str]] = []
    cleaned, folded_scalars = strip_comments_and_block_scalars(text)

    if not PERMISSIONS_RE.search(cleaned):
        numbered_findings.append((0, f"{label}: missing top-level 'permissions:' block"))

    for match in WRITE_ALL_SAME_LINE_RE.finditer(cleaned):
        line = cleaned.count("\n", 0, match.start()) + 1
        numbered_findings.append((line, f"{label}:L{line}: overly broad 'permissions: write-all' is prohibited"))

    for match in WRITE_ALL_NEXT_LINE_RE.finditer(cleaned):
        key_indent = len(match.group(1)) + len(match.group(2) or "")
        val_indent = len(match.group(3))
        if val_indent > key_indent:
            line = cleaned.count("\n", 0, match.start()) + 1
            numbered_findings.append((line, f"{label}:L{line}: overly broad 'permissions: write-all' is prohibited"))

    for key, line_no, val in folded_scalars:
        if key == "permissions":
            norm = val.strip().strip("\"'").lower()
            if norm == "write-all":
                numbered_findings.append(
                    (line_no, f"{label}:L{line_no}: overly broad 'permissions: write-all' is prohibited")
                )
        elif key == "uses":
            _check_action_ref(val, line_no, label, numbered_findings)

    flow_depth = 0
    for line_no, raw_line in enumerate(cleaned.splitlines(), start=1):
        if flow_depth == 0:
            same_line_match = USES_SAME_LINE_RE.match(raw_line)
            if same_line_match:
                _check_action_ref(same_line_match.group(1), line_no, label, numbered_findings)
                continue
            if RUN_LINE_RE.match(raw_line):
                continue
        flow_refs, flow_depth = _extract_flow_uses(raw_line, flow_depth)
        for ref_raw in flow_refs:
            _check_action_ref(ref_raw, line_no, label, numbered_findings)

    for match in USES_NEXT_LINE_RE.finditer(cleaned):
        key_indent = len(match.group(1)) + len(match.group(2) or "")
        val_indent = len(match.group(3))
        if val_indent > key_indent:
            line = cleaned.count("\n", 0, match.start()) + 1
            _check_action_ref(match.group(4), line, label, numbered_findings)

    numbered_findings.sort(key=lambda item: item[0])
    return [msg for _, msg in numbered_findings]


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
        "      - uses:\n"
        "          &pinned_checkout actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
        "      - {uses: actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020}\n"
        "      - {\n"
        "          name: multiline-flow-pinned,\n"
        "          uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1}\n"
        "      - name: 'Example {uses: actions/checkout@v4}'\n"
        "        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # {uses: actions/checkout@v4}\n"
        '      - "run": |\n'
        "          echo 'permissions: write-all inside quoted-key block scalar must not trigger'\n"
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
    step_sibling_after_run_yml = (
        "name: ci\n"
        "on: [push]\n"
        "permissions:\n"
        "  contents: read\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - run: |\n"
        "          echo 'step starts with list-item run block'\n"
        "        uses: actions/checkout@v4\n"
        "      - uses:\n"
        "          &unpinned_node actions/setup-node@v4\n"
        '      - {name: flow, "uses": actions/cache@v4}\n'
    )
    mutable_suffix_yml = (
        "name: ci\n"
        "on: [push]\n"
        "permissions:\n"
        "  contents: read\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1,mutable\n"
        '      - uses: "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1,mutable"\n'
    )
    for raw_val in ("write-all", '"write-all"', "'write-all'", ">-\n  write-all", "\n  write-all"):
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
        assert len(hits) == 1 and "write-all" in hits[0], f"Expected write-all hit for {raw_val!r}, got {hits}"

    assert audit_workflow_text(clean_yml, "clean.yml") == []
    dirty_hits = audit_workflow_text(dirty_yml, "dirty.yml")
    assert len(dirty_hits) == 2, f"Expected 2 findings, got {dirty_hits}"
    assert any(":L9:" in h for h in dirty_hits), f"Expected exact L9 line location, got {dirty_hits}"

    sibling_hits = audit_workflow_text(step_sibling_after_run_yml, "sibling.yml")
    assert len(sibling_hits) == 3, f"Expected 3 unpinned findings (post-run sibling + anchored next-line + flow), got {sibling_hits}"
    assert any(":L11:" in h and "actions/checkout@v4" in h for h in sibling_hits), f"Unexpected: {sibling_hits}"
    assert any(":L12:" in h and "actions/setup-node@v4" in h for h in sibling_hits), f"Unexpected: {sibling_hits}"
    assert any(":L14:" in h and "actions/cache@v4" in h for h in sibling_hits), f"Unexpected: {sibling_hits}"

    mutable_hits = audit_workflow_text(mutable_suffix_yml, "mutable.yml")
    assert len(mutable_hits) == 2, f"Expected 2 findings for comma-suffixed mutable refs, got {mutable_hits}"

    flow_inline_yml = (
        "name: ci\n"
        "on: [push]\n"
        "permissions:\n"
        "  contents: read\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps: [{uses: actions/foo@v4}]\n"
    )
    flow_hits = audit_workflow_text(flow_inline_yml, "flow.yml")
    assert len(flow_hits) == 1 and ":L8:" in flow_hits[0] and "actions/foo@v4" in flow_hits[0], f"Unexpected: {flow_hits}"

    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "ci.yml"
        p.write_text(clean_yml, encoding="utf-8")
        assert audit_path(Path(tmp)) == []
    print("pin_audit self-test passed (clean=0, dirty=2 exact line, sibling+anchored+flow+mutable=6, write-all=5 forms)")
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
