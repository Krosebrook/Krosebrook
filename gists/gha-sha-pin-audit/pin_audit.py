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

SHA_PIN_RE = re.compile(r"^[^@]+@[0-9a-fA-F]{40}$")
BLOCK_SCALAR_OPEN_RE = re.compile(
    r"""^([ \t]*)(-[ \t]+)?("[^"\r\n]+"|'[^'\r\n]+'|[A-Za-z0-9_.-]+)[ \t]*:[ \t]*(?:(?:&[^\s#,\}\]]+|![^\s#,\}\]]+)[ \t]+)*([|>][0-9+-]*)[ \t]*$"""
)
KEY_COLON_RE = re.compile(
    r"""^("[^"\r\n]+"|'[^'\r\n]+'|[A-Za-z0-9_.-]+)[ \t]*:(?=[ \t\{\[\}\],"']|$)"""
)
NODE_PROP_RE = re.compile(r"^(?:&[^\s#,\}\]]+|![^\s#,\}\]]+)(?=[ \t]|$)")


def strip_yaml_comment(line: str) -> str:
    """Remove trailing unquoted YAML comments (`# ...` at BOL or preceded by whitespace)."""
    in_single = False
    in_double = False
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if in_single:
            if ch == "'" and i + 1 < n and line[i + 1] == "'":
                i += 2
                continue
            if ch == "'":
                in_single = False
            i += 1
            continue
        if in_double:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_double = False
            i += 1
            continue
        if ch == "'":
            in_single = True
            i += 1
            continue
        if ch == '"':
            in_double = True
            i += 1
            continue
        if ch == "#" and (i == 0 or line[i - 1] in (" ", "\t")):
            return line[:i].rstrip(" \t")
        i += 1
    return line.rstrip(" \t")


def unquote_yaml_scalar(token: str) -> str:
    t = token.strip()
    if len(t) >= 2 and t[0] == "'" and t[-1] == "'":
        return t[1:-1].replace("''", "'")
    if len(t) >= 2 and t[0] == '"' and t[-1] == '"':
        return t[1:-1]
    return t


def strip_leading_node_props(s: str) -> str:
    rest = s.lstrip(" \t")
    while rest:
        m = NODE_PROP_RE.match(rest)
        if not m:
            break
        rest = rest[m.end() :].lstrip(" \t")
    return rest


def read_yaml_scalar_token(line: str, start: int) -> tuple[str, int]:
    """Read a single quoted or plain scalar token stopping at flow indicators or whitespace."""
    n = len(line)
    i = start
    if i >= n:
        return "", i
    ch = line[i]
    if ch == "'":
        i += 1
        while i < n:
            if line[i] == "'" and i + 1 < n and line[i + 1] == "'":
                i += 2
                continue
            if line[i] == "'":
                i += 1
                break
            i += 1
        return line[start:i], i
    if ch == '"':
        i += 1
        while i < n:
            if line[i] == "\\" and i + 1 < n:
                i += 2
                continue
            if line[i] == '"':
                i += 1
                break
            i += 1
        return line[start:i], i
    while i < n and line[i] not in (" ", "\t", ",", "}", "]"):
        i += 1
    return line[start:i], i


def has_unquoted_mapping_colon(s: str) -> bool:
    """Return True if `s` has a YAML mapping `:` outside quotes (followed by space/tab or EOL)."""
    in_s = False
    in_d = False
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if in_s:
            if ch == "'" and i + 1 < n and s[i + 1] == "'":
                i += 2
                continue
            if ch == "'":
                in_s = False
            i += 1
            continue
        if in_d:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_d = False
            i += 1
            continue
        if ch == "'":
            in_s = True
        elif ch == '"':
            in_d = True
        elif ch == ":" and (i + 1 == n or s[i + 1] in (" ", "\t")):
            return True
        i += 1
    return False


def strip_comments_and_block_scalars(text: str) -> tuple[list[str], list[tuple[str, int, str]], bool]:
    """Strip comments and block scalars while capturing folded permissions/uses values."""
    out_lines: list[str] = []
    block_indent: int | None = None
    block_key: str | None = None
    block_start_line: int = 0
    block_values: list[str] = []
    folded_scalars: list[tuple[str, int, str]] = []
    saw_top_level_permissions = False

    def flush_folded_block() -> None:
        nonlocal block_key, block_values
        if block_key in ("permissions", "uses"):
            joined = strip_leading_node_props(" ".join(block_values).strip())
            folded_scalars.append((block_key, block_start_line, joined))
        block_key = None
        block_values = []

    for idx, raw_line in enumerate(text.splitlines(), start=1):
        no_comment = strip_yaml_comment(raw_line)
        stripped = no_comment.lstrip(" \t")
        if not stripped:
            out_lines.append("")
            continue

        indent = len(no_comment) - len(stripped)
        if block_indent is not None:
            if indent > block_indent:
                if block_key in ("permissions", "uses"):
                    block_values.append(stripped.strip())
                out_lines.append("")
                continue
            flush_folded_block()
            block_indent = None

        bmatch = BLOCK_SCALAR_OPEN_RE.match(no_comment)
        if bmatch:
            lead = bmatch.group(1)
            dash = bmatch.group(2) or ""
            unquoted_key = unquote_yaml_scalar(bmatch.group(3)).lower()
            # In YAML compact list-item mappings (`- run: |`), sibling keys sit at the key column after `- `.
            block_indent = len(lead) + len(dash)
            block_key = unquoted_key
            block_start_line = idx
            block_values = []
            if unquoted_key == "permissions" and block_indent == 0:
                saw_top_level_permissions = True
            out_lines.append("")
            continue

        out_lines.append(no_comment)

    if block_indent is not None:
        flush_folded_block()
    return out_lines, folded_scalars, saw_top_level_permissions


def _check_action_ref(ref_raw: str, line_no: int, label: str, out: list[tuple[int, str]]) -> None:
    cleaned_ref = unquote_yaml_scalar(strip_leading_node_props(ref_raw))
    if cleaned_ref.startswith("./") or cleaned_ref.startswith("docker://"):
        return
    if not cleaned_ref or not SHA_PIN_RE.match(cleaned_ref):
        out.append((line_no, f"{label}:L{line_no}: unpinned action reference '{cleaned_ref}'"))


def audit_workflow_text(text: str, label: str = "<memory>") -> list[str]:
    text = text.lstrip("\ufeff")
    numbered_findings: list[tuple[int, str]] = []
    cleaned_lines, folded_scalars, saw_top_level_permissions = strip_comments_and_block_scalars(text)

    for key, line_no, val in folded_scalars:
        if key == "permissions":
            if unquote_yaml_scalar(val).lower() == "write-all":
                numbered_findings.append(
                    (line_no, f"{label}:L{line_no}: overly broad 'permissions: write-all' is prohibited")
                )
        elif key == "uses":
            _check_action_ref(val, line_no, label, numbered_findings)

    pending_key: tuple[str, int, int] | None = None

    for idx, line in enumerate(cleaned_lines, start=1):
        stripped = line.lstrip(" \t")
        if not stripped:
            continue
        indent = len(line) - len(stripped)

        if pending_key is not None:
            pkey, pline, pindent = pending_key
            pending_key = None
            if indent > pindent:
                val_rest = strip_leading_node_props(stripped)
                if not val_rest:
                    if pkey == "uses":
                        _check_action_ref("", pline, label, numbered_findings)
                    continue
                if val_rest.startswith(("{", "[", "- ")):
                    if pkey == "uses":
                        _check_action_ref(val_rest, pline, label, numbered_findings)
                    # Fall through to scan flow/sequence content on this line
                elif has_unquoted_mapping_colon(val_rest):
                    if pkey == "uses":
                        _check_action_ref(val_rest, pline, label, numbered_findings)
                    # Fall through so mapping entries under `permissions:` are scanned normally
                else:
                    tok, tail_idx = read_yaml_scalar_token(val_rest, 0)
                    trailing = val_rest[tail_idx:].strip()
                    if pkey == "permissions":
                        if not trailing and unquote_yaml_scalar(tok).lower() == "write-all":
                            numbered_findings.append(
                                (pline, f"{label}:L{pline}: overly broad 'permissions: write-all' is prohibited")
                            )
                    elif pkey == "uses":
                        candidate = unquote_yaml_scalar(tok) if not trailing else val_rest
                        _check_action_ref(candidate, pline, label, numbered_findings)
                    continue
            else:
                if pkey == "uses":
                    _check_action_ref("", pline, label, numbered_findings)

        # Advance past leading indentation and any block sequence `- ` indicators
        n = len(line)
        i = indent
        while i < n and line[i] == "-" and (i + 1 == n or line[i + 1] in (" ", "\t")):
            i += 1
            while i < n and line[i] in (" ", "\t"):
                i += 1

        block_key_indent = i
        flow_depth = 0
        at_key_pos = True

        while i < n:
            while i < n and line[i] in (" ", "\t"):
                i += 1
            if i >= n:
                break

            ch = line[i]
            if ch in ("{", "["):
                flow_depth += 1
                at_key_pos = True
                i += 1
                continue
            if ch in ("}", "]"):
                flow_depth = max(0, flow_depth - 1)
                at_key_pos = False
                i += 1
                continue
            if ch == ",":
                at_key_pos = flow_depth > 0
                i += 1
                continue

            if at_key_pos:
                kmatch = KEY_COLON_RE.match(line[i:])
                if kmatch:
                    k_lower = unquote_yaml_scalar(kmatch.group(1)).lower()
                    i += kmatch.end()
                    while i < n and line[i] in (" ", "\t"):
                        i += 1
                    while i < n:
                        pm = NODE_PROP_RE.match(line[i:])
                        if not pm:
                            break
                        i += pm.end()
                        while i < n and line[i] in (" ", "\t"):
                            i += 1

                    if k_lower == "permissions":
                        if block_key_indent == 0 and flow_depth == 0:
                            saw_top_level_permissions = True
                        elif indent == 0 and flow_depth == 1:
                            saw_top_level_permissions = True
                        if i >= n:
                            if flow_depth == 0:
                                pending_key = ("permissions", idx, block_key_indent)
                            break
                        if line[i] in ("{", "["):
                            continue
                        val_tok, i = read_yaml_scalar_token(line, i)
                        if unquote_yaml_scalar(val_tok).lower() == "write-all":
                            numbered_findings.append(
                                (idx, f"{label}:L{idx}: overly broad 'permissions: write-all' is prohibited")
                            )
                        at_key_pos = False
                        continue

                    if k_lower == "uses":
                        if i >= n:
                            if flow_depth == 0:
                                pending_key = ("uses", idx, block_key_indent)
                            else:
                                _check_action_ref("", idx, label, numbered_findings)
                            break
                        if line[i] in ("{", "["):
                            _check_action_ref(line[i:], idx, label, numbered_findings)
                            continue
                        val_tok, i = read_yaml_scalar_token(line, i)
                        _check_action_ref(val_tok, idx, label, numbered_findings)
                        at_key_pos = False
                        continue

                    if k_lower == "run" and flow_depth == 0:
                        # Single-line shell script scalar; do not parse shell braces as YAML flow mappings
                        break

                    at_key_pos = False
                    continue

            # Consume non-key scalar token safely respecting single and double quotes
            if ch in ("'", '"'):
                _, i = read_yaml_scalar_token(line, i)
            else:
                while i < n and line[i] not in (" ", "\t", "{", "[", "}", "]", ",", "'", '"'):
                    i += 1
            at_key_pos = False

    if pending_key is not None and pending_key[0] == "uses":
        _check_action_ref("", pending_key[1], label, numbered_findings)

    if not saw_top_level_permissions:
        numbered_findings.append((0, f"{label}: missing top-level 'permissions:' block"))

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
        "          &checkout_pinned actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
        '      - "run": |\n'
        "          echo 'permissions: write-all inside quoted block scalar must not trigger'\n"
        "      - run: echo '{uses: actions/checkout@v4}'\n"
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
    advanced_yaml_yml = (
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
        "          &node_anchor actions/setup-node@v4\n"
        "  flow_job:\n"
        "    runs-on: ubuntu-latest\n"
        '    steps: [{uses: actions/cache@v4}, {"run": "echo {uses: ignored}", "uses": "actions/upload-artifact@v4"}]\n'
    )
    for raw_val in ("write-all", '"write-all"', "'write-all'", ">-\n  write-all", "\n  &perm write-all"):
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

    adv_hits = audit_workflow_text(advanced_yaml_yml, "adv.yml")
    assert len(adv_hits) == 4, f"Expected 4 unpinned findings (sibling, anchored next-line, 2 flow steps), got {adv_hits}"
    assert any(":L11:" in h and "actions/checkout@v4" in h for h in adv_hits), f"Unexpected: {adv_hits}"
    assert any(":L12:" in h and "actions/setup-node@v4" in h for h in adv_hits), f"Unexpected: {adv_hits}"
    assert any(":L16:" in h and "actions/cache@v4" in h for h in adv_hits), f"Unexpected: {adv_hits}"
    assert any(":L16:" in h and "actions/upload-artifact@v4" in h for h in adv_hits), f"Unexpected: {adv_hits}"

    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "ci.yml"
        p.write_text(clean_yml, encoding="utf-8")
        assert audit_path(Path(tmp)) == []
    print("pin_audit self-test passed (clean+quoted-run+anchored-sha=0, dirty=2, anchored+flow=4, write-all=5)")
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
