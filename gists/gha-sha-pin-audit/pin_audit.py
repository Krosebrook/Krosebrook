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
NODE_PROP_RE = re.compile(r"^(?:&[^\s#,\}\]\[\{]+|![^\s#,\}\]\[\{]+)(?=[ \t\n,\}\]\[\{]|$)")
BLOCK_SCALAR_HEADER_RE = re.compile(r"^([|>][0-9+-]*)[ \t]*(?:#[^\n]*)?(?=\n|$)")
PLAIN_KEY_COLON_RE = re.compile(r"^([A-Za-z0-9_.-]+)[ \t]*:(?=[ \t\n]|$)")
FLOW_PLAIN_KEY_COLON_RE = re.compile(r"^([A-Za-z0-9_.-]+)[ \t]*:(?=[ \t\n,\}\]\[\{]|$)")


def strip_leading_node_props(s: str) -> str:
    rest = s.lstrip(" \t")
    while rest:
        m = NODE_PROP_RE.match(rest)
        if not m:
            break
        rest = rest[m.end() :].lstrip(" \t")
    return rest


class _YamlWorkflowScanner:
    def __init__(self, text: str) -> None:
        normalized = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        self.text = normalized
        self.n = len(normalized)
        self.pos = 0
        self.line = 1
        self.col = 0

    def peek(self, offset: int = 0) -> str:
        idx = self.pos + offset
        return self.text[idx] if 0 <= idx < self.n else ""

    def advance(self, count: int = 1) -> None:
        for _ in range(count):
            if self.pos < self.n:
                if self.text[self.pos] == "\n":
                    self.line += 1
                    self.col = 0
                else:
                    self.col += 1
                self.pos += 1

    def skip_hspace(self) -> None:
        while self.peek() in (" ", "\t"):
            self.advance()

    def skip_comment(self) -> None:
        if self.peek() == "#" and (self.pos == 0 or self.text[self.pos - 1] in (" ", "\t", "\n")):
            while self.pos < self.n and self.peek() != "\n":
                self.advance()

    def skip_hspace_and_comment(self) -> None:
        self.skip_hspace()
        self.skip_comment()

    def skip_ws_and_comments(self) -> None:
        while self.pos < self.n:
            ch = self.peek()
            if ch in (" ", "\t", "\n"):
                self.advance()
            elif ch == "#" and (self.pos == 0 or self.text[self.pos - 1] in (" ", "\t", "\n")):
                self.skip_comment()
            else:
                break

    def skip_inline_node_props(self) -> None:
        while self.pos < self.n:
            self.skip_hspace()
            m = NODE_PROP_RE.match(self.text[self.pos :])
            if not m:
                break
            self.advance(m.end())

    def skip_flow_node_props(self) -> None:
        while self.pos < self.n:
            self.skip_ws_and_comments()
            m = NODE_PROP_RE.match(self.text[self.pos :])
            if not m:
                break
            self.advance(m.end())

    def read_quoted_scalar(self) -> str:
        quote = self.peek()
        self.advance()
        chars: list[str] = []
        while self.pos < self.n:
            ch = self.peek()
            if quote == "'":
                if ch == "'" and self.peek(1) == "'":
                    chars.append("'")
                    self.advance(2)
                    continue
                if ch == "'":
                    self.advance()
                    break
                chars.append(ch)
                self.advance()
            else:
                if ch == "\\" and self.pos + 1 < self.n:
                    nxt = self.peek(1)
                    if nxt == "\n":
                        self.advance(2)
                        self.skip_hspace()
                    elif nxt in ("x", "u", "U"):
                        width = 2 if nxt == "x" else (4 if nxt == "u" else 8)
                        hex_part = self.text[self.pos + 2 : self.pos + 2 + width]
                        if len(hex_part) == width and all(c in "0123456789abcdefABCDEF" for c in hex_part):
                            cp = int(hex_part, 16)
                            if 0 <= cp <= 0x10FFFF and not (0xD800 <= cp <= 0xDFFF):
                                chars.append(chr(cp))
                            self.advance(2 + width)
                        else:
                            chars.append(nxt)
                            self.advance(2)
                    else:
                        esc_map = {
                            "0": "\x00",
                            "a": "\x07",
                            "b": "\x08",
                            "t": "\t",
                            "\t": "\t",
                            "n": "\n",
                            "v": "\x0b",
                            "f": "\x0c",
                            "r": "\r",
                            "e": "\x1b",
                            " ": " ",
                            '"': '"',
                            "/": "/",
                            "\\": "\\",
                            "N": "\u0085",
                            "_": "\u00a0",
                            "L": "\u2028",
                            "P": "\u2029",
                        }
                        chars.append(esc_map.get(nxt, nxt))
                        self.advance(2)
                    continue
                if ch == '"':
                    self.advance()
                    break
                chars.append(ch)
                self.advance()
        return "".join(chars)

    def read_rest_of_block_line(self) -> str:
        start = self.pos
        in_s = False
        in_d = False
        while self.pos < self.n and self.peek() != "\n":
            ch = self.peek()
            if in_s:
                if ch == "'" and self.peek(1) == "'":
                    self.advance(2)
                    continue
                if ch == "'":
                    in_s = False
                self.advance()
                continue
            if in_d:
                if ch == "\\" and self.pos + 1 < self.n and self.peek(1) != "\n":
                    self.advance(2)
                    continue
                if ch == '"':
                    in_d = False
                self.advance()
                continue
            if ch == "'":
                in_s = True
                self.advance()
                continue
            if ch == '"':
                in_d = True
                self.advance()
                continue
            if ch == "#" and (self.pos == 0 or self.text[self.pos - 1] in (" ", "\t", "\n")):
                end_val = self.pos
                self.skip_comment()
                return self.text[start:end_val].strip(" \t")
            self.advance()
        return self.text[start : self.pos].strip(" \t")

    def read_block_plain_scalar(self, parent_indent: int) -> str:
        first = self.read_rest_of_block_line()
        parts = [first] if first else []
        while self.pos < self.n:
            if self.peek() != "\n":
                break
            saved = (self.pos, self.line, self.col)
            self.advance()
            # Skip any blank lines to see if an indented plain continuation follows
            while self.pos < self.n:
                self.skip_hspace()
                if self.peek() == "\n":
                    self.advance()
                    continue
                break
            if self.pos >= self.n or self.col <= parent_indent or self.peek() == "#":
                self.pos, self.line, self.col = saved
                break
            if self.col == 0 and self.text[self.pos : self.pos + 3] in ("---", "...") and self.peek(3) in (" ", "\t", "\n", ""):
                self.pos, self.line, self.col = saved
                break
            cont = self.read_rest_of_block_line()
            if cont:
                parts.append(cont)
        return " ".join(parts).strip(" \t")

    def try_read_mapping_key(self, in_flow: bool) -> tuple[str, int] | None:
        saved = (self.pos, self.line, self.col)
        if self.peek() in ("'", '"'):
            key_line = self.line
            key_str = self.read_quoted_scalar()
            if in_flow:
                self.skip_ws_and_comments()
                colon_ok = self.peek() == ":"
            else:
                self.skip_hspace()
                colon_ok = self.peek() == ":" and self.peek(1) in (" ", "\t", "\n", "")
            if colon_ok:
                self.advance()
                return key_str, key_line
            self.pos, self.line, self.col = saved
            return None

        pat = FLOW_PLAIN_KEY_COLON_RE if in_flow else PLAIN_KEY_COLON_RE
        m = pat.match(self.text[self.pos :])
        if m:
            key_line = self.line
            key_str = m.group(1)
            self.advance(m.end())
            return key_str, key_line
        return None

    def read_block_scalar_body(self, block_indent: int) -> str:
        while self.pos < self.n and self.peek() != "\n":
            self.advance()
        if self.peek() == "\n":
            self.advance()

        lines: list[str] = []
        while self.pos < self.n:
            l_pos, l_line, l_col = self.pos, self.line, self.col
            self.skip_hspace()
            ch = self.peek()
            if ch in ("\n", ""):
                if ch == "\n":
                    self.advance()
                continue
            if self.col <= block_indent:
                self.pos, self.line, self.col = l_pos, l_line, l_col
                break
            c_start = self.pos
            while self.pos < self.n and self.peek() != "\n":
                self.advance()
            lines.append(self.text[c_start : self.pos].strip(" \t"))
            if self.peek() == "\n":
                self.advance()
        return " ".join(part for part in lines if part).strip()

    def read_flow_scalar_value(self) -> str:
        if self.peek() in ("'", '"'):
            val = self.read_quoted_scalar()
            extra: list[str] = []
            while self.pos < self.n:
                self.skip_ws_and_comments()
                if self.peek() in ("", ",", "}", "]"):
                    break
                if self.peek() in ("'", '"'):
                    extra.append(self.read_quoted_scalar())
                else:
                    t_start = self.pos
                    while self.pos < self.n and self.peek() not in (" ", "\t", "\n", ",", "}", "]", "{", "["):
                        if self.peek() == "#" and self.text[self.pos - 1] in (" ", "\t", "\n"):
                            break
                        self.advance()
                    if self.pos == t_start:
                        extra.append(self.peek())
                        break
                    extra.append(self.text[t_start : self.pos])
            return val if not extra else f"{val} {' '.join(extra)}"

        parts: list[str] = []
        while self.pos < self.n:
            self.skip_ws_and_comments()
            if self.peek() in ("", ",", "}", "]", "{", "["):
                break
            t_start = self.pos
            while self.pos < self.n and self.peek() not in (" ", "\t", "\n", ",", "}", "]", "{", "["):
                if self.peek() == "#" and self.text[self.pos - 1] in (" ", "\t", "\n"):
                    break
                self.advance()
            parts.append(self.text[t_start : self.pos])
        return " ".join(parts)


def _check_action_ref(ref_str: str, line_no: int, label: str, out: list[tuple[int, str]]) -> None:
    cleaned_ref = strip_leading_node_props(ref_str).strip(" \t")
    if cleaned_ref.startswith("./") or cleaned_ref.startswith("docker://"):
        return
    if not cleaned_ref or not SHA_PIN_RE.match(cleaned_ref):
        out.append((line_no, f"{label}:L{line_no}: unpinned action reference '{cleaned_ref}'"))


def audit_workflow_text(text: str, label: str = "<memory>") -> list[str]:
    sc = _YamlWorkflowScanner(text)
    flow_stack: list[dict[str, object]] = []
    saw_any_root_token = False
    saw_top_level_permissions = False
    pending_block_key: tuple[str, int, int] | None = None
    numbered_findings: list[tuple[int, str]] = []

    while sc.pos < sc.n:
        if flow_stack:
            sc.skip_ws_and_comments()
            if sc.pos >= sc.n:
                break
            ch = sc.peek()
            if ch == "{":
                flow_stack.append({"type": "map", "is_doc_root": False, "expect_key": True})
                sc.advance()
                continue
            if ch == "[":
                flow_stack.append({"type": "seq", "is_doc_root": False, "expect_key": False})
                sc.advance()
                continue
            if ch in ("}", "]"):
                flow_stack.pop()
                sc.advance()
                if flow_stack:
                    flow_stack[-1]["expect_key"] = False
                else:
                    sc.skip_hspace_and_comment()
                    if sc.peek() == "\n":
                        sc.advance()
                continue
            if ch == ",":
                sc.advance()
                flow_stack[-1]["expect_key"] = flow_stack[-1]["type"] == "map"
                continue

            m_np = NODE_PROP_RE.match(sc.text[sc.pos :])
            if m_np:
                sc.advance(m_np.end())
                continue

            if bool(flow_stack[-1]["expect_key"]):
                kres = sc.try_read_mapping_key(in_flow=True)
                if kres is not None:
                    raw_key, key_line = kres
                    k_lower = raw_key.lower()
                    flow_stack[-1]["expect_key"] = False

                    if k_lower == "permissions":
                        if len(flow_stack) == 1 and bool(flow_stack[0]["is_doc_root"]):
                            saw_top_level_permissions = True
                        sc.skip_flow_node_props()
                        if sc.peek() in ("{", "[", "", ",", "}", "]"):
                            continue
                        val = sc.read_flow_scalar_value()
                        if val.lower() == "write-all":
                            numbered_findings.append(
                                (key_line, f"{label}:L{key_line}: overly broad 'permissions: write-all' is prohibited")
                            )
                        continue

                    if k_lower == "uses":
                        sc.skip_flow_node_props()
                        if sc.peek() in ("{", "["):
                            _check_action_ref(sc.peek(), key_line, label, numbered_findings)
                            continue
                        if sc.peek() in ("", ",", "}", "]"):
                            _check_action_ref("", key_line, label, numbered_findings)
                            continue
                        val = sc.read_flow_scalar_value()
                        _check_action_ref(val, key_line, label, numbered_findings)
                        continue

                    continue

            if ch in ("'", '"'):
                sc.read_quoted_scalar()
            elif bool(flow_stack[-1]["expect_key"]):
                start_p = sc.pos
                while sc.pos < sc.n and sc.peek() not in ("{", "[", "}", "]", ","):
                    c = sc.peek()
                    if c == ":" and sc.peek(1) in (" ", "\t", "\n", ",", "}", "]", "{", "[", ""):
                        sc.advance()
                        break
                    if c == "#" and sc.pos > 0 and sc.text[sc.pos - 1] in (" ", "\t", "\n"):
                        break
                    sc.advance()
                if sc.pos == start_p:
                    sc.advance()
            else:
                start_p = sc.pos
                sc.read_flow_scalar_value()
                if sc.pos == start_p:
                    sc.advance()
            flow_stack[-1]["expect_key"] = False
            continue

        # Block context (start of line)
        sc.skip_hspace_and_comment()
        if sc.peek() == "\n":
            sc.advance()
            continue
        if sc.pos >= sc.n:
            break

        indent = sc.col
        if indent == 0 and sc.text[sc.pos : sc.pos + 3] == "..." and sc.peek(3) in (" ", "\t", "\n", ""):
            sc.advance(3)
            sc.read_rest_of_block_line()
            if sc.peek() == "\n":
                sc.advance()
            continue
        if indent == 0 and sc.text[sc.pos : sc.pos + 3] == "---" and sc.peek(3) in (" ", "\t", "\n", ""):
            sc.advance(3)
            sc.skip_hspace_and_comment()
            if sc.peek() in ("\n", ""):
                if sc.peek() == "\n":
                    sc.advance()
                continue

        if pending_block_key is not None:
            pkey, pline, pindent = pending_block_key
            if indent <= pindent:
                pending_block_key = None
                if pkey == "uses":
                    _check_action_ref("", pline, label, numbered_findings)
            else:
                sc.skip_inline_node_props()
                sc.skip_hspace_and_comment()
                if sc.peek() in ("\n", ""):
                    if sc.peek() == "\n":
                        sc.advance()
                    continue
                pending_block_key = None
                if sc.peek() in ("{", "["):
                    if pkey == "uses":
                        _check_action_ref(sc.peek(), pline, label, numbered_findings)
                elif sc.peek() == "-" and sc.peek(1) in (" ", "\t", "\n", ""):
                    if pkey == "uses":
                        _check_action_ref("-", pline, label, numbered_findings)
                else:
                    saved = (sc.pos, sc.line, sc.col)
                    child_key = sc.try_read_mapping_key(in_flow=False)
                    sc.pos, sc.line, sc.col = saved
                    if child_key is not None:
                        if pkey == "uses":
                            _check_action_ref("", pline, label, numbered_findings)
                    else:
                        bheader = BLOCK_SCALAR_HEADER_RE.match(sc.text[sc.pos :])
                        if bheader:
                            body_val = strip_leading_node_props(sc.read_block_scalar_body(pindent))
                            if pkey == "permissions":
                                if body_val.strip("\"'").lower() == "write-all":
                                    numbered_findings.append(
                                        (pline, f"{label}:L{pline}: overly broad 'permissions: write-all' is prohibited")
                                    )
                            elif pkey == "uses":
                                _check_action_ref(body_val, pline, label, numbered_findings)
                            continue
                        if sc.peek() in ("'", '"'):
                            qval = sc.read_quoted_scalar()
                            trailing = sc.read_rest_of_block_line()
                            val_str = qval if not trailing else f"{qval} {trailing}"
                        else:
                            val_str = sc.read_block_plain_scalar(pindent)
                        if pkey == "permissions" and val_str.lower() == "write-all":
                            numbered_findings.append(
                                (pline, f"{label}:L{pline}: overly broad 'permissions: write-all' is prohibited")
                            )
                        elif pkey == "uses":
                            _check_action_ref(val_str, pline, label, numbered_findings)
                        if sc.peek() == "\n":
                            sc.advance()
                        continue

        sc.skip_inline_node_props()
        sc.skip_hspace_and_comment()
        if sc.peek() in ("\n", ""):
            if sc.peek() == "\n":
                sc.advance()
            continue

        if sc.peek() == "{":
            is_root = not saw_any_root_token
            saw_any_root_token = True
            flow_stack.append({"type": "map", "is_doc_root": is_root, "expect_key": True})
            sc.advance()
            continue
        if sc.peek() == "[":
            saw_any_root_token = True
            flow_stack.append({"type": "seq", "is_doc_root": False, "expect_key": False})
            sc.advance()
            continue

        had_seq_dash = False
        while sc.peek() == "-" and sc.peek(1) in (" ", "\t", "\n", ""):
            saw_any_root_token = True
            had_seq_dash = True
            sc.advance()
            sc.skip_hspace_and_comment()
        if had_seq_dash:
            sc.skip_inline_node_props()
            sc.skip_hspace_and_comment()
        if sc.peek() in ("\n", ""):
            if sc.peek() == "\n":
                sc.advance()
            continue

        if sc.peek() == "{":
            flow_stack.append({"type": "map", "is_doc_root": False, "expect_key": True})
            sc.advance()
            continue
        if sc.peek() == "[":
            flow_stack.append({"type": "seq", "is_doc_root": False, "expect_key": False})
            sc.advance()
            continue

        block_key_col = sc.col
        saw_any_root_token = True
        kres = sc.try_read_mapping_key(in_flow=False)
        if kres is None:
            if sc.peek() in ("'", '"'):
                sc.read_quoted_scalar()
                sc.read_rest_of_block_line()
            else:
                sc.read_block_plain_scalar(indent)
            if sc.peek() == "\n":
                sc.advance()
            continue

        raw_key, key_line = kres
        k_lower = raw_key.lower()
        if k_lower == "permissions" and block_key_col == 0 and not had_seq_dash:
            saw_top_level_permissions = True

        sc.skip_inline_node_props()
        sc.skip_hspace_and_comment()

        bheader = BLOCK_SCALAR_HEADER_RE.match(sc.text[sc.pos :])
        if bheader:
            body_val = strip_leading_node_props(sc.read_block_scalar_body(block_key_col))
            if k_lower == "permissions":
                if body_val.strip("\"'").lower() == "write-all":
                    numbered_findings.append(
                        (key_line, f"{label}:L{key_line}: overly broad 'permissions: write-all' is prohibited")
                    )
            elif k_lower == "uses":
                _check_action_ref(body_val, key_line, label, numbered_findings)
            continue

        if sc.peek() in ("\n", ""):
            pending_block_key = (k_lower, key_line, block_key_col)
            if sc.peek() == "\n":
                sc.advance()
            continue

        if sc.peek() == "{":
            if k_lower == "uses":
                _check_action_ref("{", key_line, label, numbered_findings)
            flow_stack.append({"type": "map", "is_doc_root": False, "expect_key": True})
            sc.advance()
            continue
        if sc.peek() == "[":
            if k_lower == "uses":
                _check_action_ref("[", key_line, label, numbered_findings)
            flow_stack.append({"type": "seq", "is_doc_root": False, "expect_key": False})
            sc.advance()
            continue

        if sc.peek() in ("'", '"'):
            qval = sc.read_quoted_scalar()
            trailing = sc.read_rest_of_block_line()
            val_str = qval if not trailing else f"{qval} {trailing}"
        else:
            val_str = sc.read_block_plain_scalar(block_key_col)

        if k_lower == "permissions" and val_str.lower() == "write-all":
            numbered_findings.append(
                (key_line, f"{label}:L{key_line}: overly broad 'permissions: write-all' is prohibited")
            )
        elif k_lower == "uses":
            _check_action_ref(val_str, key_line, label, numbered_findings)

        if sc.peek() == "\n":
            sc.advance()

    if pending_block_key is not None and pending_block_key[0] == "uses":
        _check_action_ref("", pending_block_key[1], label, numbered_findings)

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
    sha = "3d3c42e5aac5ba805825da76410c181273ba90b1"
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
        f"          &checkout_pinned actions/checkout@{sha}\n"
        '      - "run": |\n'
        "          echo 'permissions: write-all inside quoted block scalar must not trigger'\n"
        "      - name: 'Example {uses: actions/checkout@v4}'\n"
        "        run: echo '{uses: actions/checkout@v4}' # {uses: actions/checkout@v4}\n"
        f"      - {{uses:\n          actions/checkout@{sha}}}\n"
        f"      - steps_inline_check: ok\n"
        "  flow_clean:\n"
        "    runs-on: ubuntu-latest\n"
        f"    steps: [{{uses: actions/checkout@{sha}}}]\n"
    )
    dirty_yml = (
        "name: ci\n"
        "# permissions: contents: read (commented out should still fail)\n"
        "env: {permissions: read}\n"
        "on: [push]\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      # preceding comment must preserve line 10 on uses\n"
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
        f"      - uses: actions/checkout@{sha},mutable\n"
        "      - {name: checkout,\n"
        "         id: checkout, uses: actions/setup-python@v5}\n"
        '      - {name: "checkout\n'
        '          step", uses: actions/download-artifact@v4}\n'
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
            f"      - uses: actions/checkout@{sha}\n"
        )
        hits = audit_workflow_text(wf, "write_all.yml")
        assert len(hits) == 1 and "write-all" in hits[0], f"Expected write-all hit for {raw_val!r}, got {hits}"

    assert audit_workflow_text(clean_yml, "clean.yml") == []
    dirty_hits = audit_workflow_text(dirty_yml, "dirty.yml")
    assert len(dirty_hits) == 2, f"Expected 2 findings (missing root permissions + L10 uses), got {dirty_hits}"
    assert any("missing top-level 'permissions:'" in h for h in dirty_hits), f"Unexpected: {dirty_hits}"
    assert any(":L10:" in h for h in dirty_hits), f"Expected exact L10 line location, got {dirty_hits}"

    adv_hits = audit_workflow_text(advanced_yaml_yml, "adv.yml")
    assert len(adv_hits) == 7, f"Expected 7 unpinned findings, got {adv_hits}"
    assert any(":L11:" in h and "actions/checkout@v4" in h for h in adv_hits), f"Unexpected: {adv_hits}"
    assert any(":L12:" in h and "actions/setup-node@v4" in h for h in adv_hits), f"Unexpected: {adv_hits}"
    assert any(":L14:" in h and f"actions/checkout@{sha},mutable" in h for h in adv_hits), f"Unexpected: {adv_hits}"
    assert any(":L16:" in h and "actions/setup-python@v5" in h for h in adv_hits), f"Unexpected: {adv_hits}"
    assert any(":L18:" in h and "actions/download-artifact@v4" in h for h in adv_hits), f"Unexpected: {adv_hits}"
    assert any(":L21:" in h and "actions/cache@v4" in h for h in adv_hits), f"Unexpected: {adv_hits}"
    assert any(":L21:" in h and "actions/upload-artifact@v4" in h for h in adv_hits), f"Unexpected: {adv_hits}"

    # Regression: double-quoted YAML escapes (\x, \u, \U) on keys and values
    escaped_yml = (
        "name: ci\n"
        "on: [push]\n"
        'permissions: "\\u0077rite-all"\n'
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        '      - "\\x75ses": "actions/checkout@v4"\n'
        '      - "\\u0075ses": "actions/setup-node@v4"\n'
    )
    esc_hits = audit_workflow_text(escaped_yml, "escaped.yml")
    assert len(esc_hits) == 3, f"Expected 3 findings for escaped YAML keys/values, got {esc_hits}"
    assert any("write-all" in h for h in esc_hits), f"Unexpected: {esc_hits}"
    assert any("actions/checkout@v4" in h for h in esc_hits), f"Unexpected: {esc_hits}"
    assert any("actions/setup-node@v4" in h for h in esc_hits), f"Unexpected: {esc_hits}"

    # Regression: inline document marker `--- { ... }`
    inline_doc_yml = "--- {permissions: {}, jobs: {build: {steps: [{uses: actions/checkout@v4}]}}}\n"
    inline_doc_hits = audit_workflow_text(inline_doc_yml, "inline_doc.yml")
    assert len(inline_doc_hits) == 1 and "actions/checkout@v4" in inline_doc_hits[0], (
        f"Expected 1 unpinned finding for inline --- doc, got {inline_doc_hits}"
    )

    # Regression: embedded quotes in plain flow scalar, multiline plain scalar with `[`, anchored/tagged flow step
    edge_yml = (
        "name: ci\n"
        "on: [push]\n"
        "permissions: {}\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - {name: Don't cache, run: echo ok}\n"
        "      - uses: actions/setup-node@v4\n"
        "      - run: echo\n"
        "          [progress\n"
        "      - uses: actions/cache@v4\n"
        "      - &checkout {uses: actions/checkout@v4}\n"
        "      - !!map {uses: actions/upload-artifact@v4}\n"
    )
    edge_hits = audit_workflow_text(edge_yml, "edge.yml")
    assert len(edge_hits) == 4, f"Expected 4 findings for flow/plain/anchor edge cases, got {edge_hits}"

    # Regression: next-line block scalar headers for permissions, uses (pinned), and run
    next_line_bs_clean = (
        "name: ci\n"
        "on: [push]\n"
        "permissions:\n"
        "  contents: read\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - uses:\n"
        "          >-\n"
        f"          actions/checkout@{sha}\n"
        "      - run:\n"
        "          |\n"
        "          uses: fake/action@v1\n"
    )
    assert audit_workflow_text(next_line_bs_clean, "next_line_bs_clean.yml") == []

    next_line_bs_dirty = (
        "name: ci\n"
        "on: [push]\n"
        "permissions:\n"
        "  >-\n"
        "  write-all\n"
        "jobs: {}\n"
    )
    nl_dirty_hits = audit_workflow_text(next_line_bs_dirty, "next_line_bs_dirty.yml")
    assert len(nl_dirty_hits) == 1 and "write-all" in nl_dirty_hits[0], (
        f"Expected write-all finding for next-line block scalar, got {nl_dirty_hits}"
    )

    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "ci.yml"
        p.write_text(clean_yml, encoding="utf-8")
        assert audit_path(Path(tmp)) == []
    print("pin_audit self-test passed (clean=0, dirty=2, advanced=7, write-all=5, regressions=9)")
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
