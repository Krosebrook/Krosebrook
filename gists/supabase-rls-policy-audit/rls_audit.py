#!/usr/bin/env python3
"""Static SQL migration scanner for PostgreSQL and Supabase Row-Level Security (RLS).

Checks:
1. Every persistent CREATE TABLE in schema 'public' ends the migration sequence with
   ALTER TABLE ... ENABLE ROW LEVEL SECURITY active (tracking DISABLE and DROP/recreate).
2. Every CREATE POLICY covering UPDATE or ALL includes an explicit WITH CHECK (...) clause.
3. Every mutating CREATE POLICY (INSERT, UPDATE, DELETE, ALL) avoids unrestricted true predicates
   (including nested ((true)) and top-level OR true) unless scoped solely TO service_role.

Usage:
  python3 rls_audit.py --self-test
  python3 rls_audit.py supabase/migrations
  python3 rls_audit.py schema.sql --json
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

IDENT_PART = r'(?:"(?:[^"]|"")+"|[a-zA-Z_][a-zA-Z0-9_$]*)'
QUAL_IDENT = rf"({IDENT_PART}(?:\s*\.\s*{IDENT_PART})?)"
QUAL_IDENT_ITEM_RE = re.compile(rf"^\s*{QUAL_IDENT}\s*$")

CREATE_TABLE_RE = re.compile(
    rf"^\s*CREATE\s+(?:UNLOGGED\s+)?TABLE\s+(IF\s+NOT\s+EXISTS\s+)?{QUAL_IDENT}(?=\s|\(|$)",
    re.IGNORECASE | re.DOTALL,
)
DROP_TABLE_RE = re.compile(
    r"^\s*DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?(.+)$",
    re.IGNORECASE | re.DOTALL,
)
ALTER_RLS_RE = re.compile(
    rf"^\s*ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?{QUAL_IDENT}\s+(ENABLE|DISABLE)\s+ROW\s+LEVEL\s+SECURITY\b",
    re.IGNORECASE,
)
CREATE_POLICY_RE = re.compile(
    rf"^\s*CREATE\s+POLICY\s+{IDENT_PART}\s+ON\s+{QUAL_IDENT}(.*)$",
    re.IGNORECASE | re.DOTALL,
)
POLICY_NAME_RE = re.compile(rf"^\s*CREATE\s+POLICY\s+({IDENT_PART})", re.IGNORECASE)
FOR_CMD_RE = re.compile(r"\bFOR\s+(ALL|SELECT|INSERT|UPDATE|DELETE)\b", re.IGNORECASE)
TO_ROLES_RE = re.compile(
    r"\bTO\s+(.+?)(?=\s+\b(?:AS|FOR|USING|WITH\s+CHECK)\b|\s*$)",
    re.IGNORECASE | re.DOTALL,
)
WITH_CHECK_RE = re.compile(r"\bWITH\s+CHECK\s*\(", re.IGNORECASE)
DOLLAR_TAG_RE = re.compile(r"^\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$")
SQL_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*")


def split_sql_statements(sql: str) -> list[str]:
    """Split SQL text on top-level semicolons while stripping nested comments and respecting quotes/$tag$."""
    sql = sql.lstrip("\ufeff")
    statements: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(sql)
    in_single = False
    in_double = False
    dollar_delim: str | None = None

    while i < n:
        ch = sql[i]
        nxt = sql[i : i + 2]

        if not in_single and not in_double and dollar_delim is None:
            if nxt == "--":
                nl_positions = [pos for pos in (sql.find("\n", i + 2), sql.find("\r", i + 2)) if pos != -1]
                if not nl_positions:
                    break
                end = min(nl_positions)
                buf.append("\n")
                i = end + 1
                continue
            if nxt == "/*":
                depth = 1
                j = i + 2
                while j < n and depth > 0:
                    pair = sql[j : j + 2]
                    if pair == "/*":
                        depth += 1
                        j += 2
                    elif pair == "*/":
                        depth -= 1
                        j += 2
                    else:
                        j += 1
                buf.append(" ")
                i = j
                continue

        if dollar_delim is not None:
            if sql.startswith(dollar_delim, i):
                buf.append(dollar_delim)
                i += len(dollar_delim)
                dollar_delim = None
                continue
            buf.append(ch)
            i += 1
            continue

        if not in_double and ch == "'":
            buf.append(ch)
            if in_single and i + 1 < n and sql[i + 1] == "'":
                buf.append("'")
                i += 2
                continue
            in_single = not in_single
            i += 1
            continue

        if not in_single and ch == '"':
            buf.append(ch)
            if in_double and i + 1 < n and sql[i + 1] == '"':
                buf.append('"')
                i += 2
                continue
            in_double = not in_double
            i += 1
            continue

        if not in_single and not in_double:
            if ch == "$":
                dmatch = DOLLAR_TAG_RE.match(sql[i:])
                if dmatch:
                    delim = dmatch.group(0)
                    buf.append(delim)
                    dollar_delim = delim
                    i += len(delim)
                    continue
            elif ch.isalpha() or ch == "_":
                imatch = SQL_IDENT_RE.match(sql[i:])
                if imatch:
                    tok = imatch.group(0)
                    buf.append(tok)
                    i += len(tok)
                    continue

            if ch == ";":
                stmt = "".join(buf).strip()
                if stmt:
                    statements.append(stmt)
                buf = []
                i += 1
                continue

        buf.append(ch)
        i += 1

    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def _canonical_ident_part(part: str) -> str:
    p = part.strip()
    if p.startswith('"') and p.endswith('"') and len(p) >= 2:
        inner = p[1:-1].replace('""', '"')
        return f'"{inner}"'
    return f'"{p.lower()}"'


def _display_ident_part(part: str) -> str:
    p = part.strip()
    if p.startswith('"') and p.endswith('"') and len(p) >= 2:
        inner = p[1:-1].replace('""', '"')
        if inner != inner.lower() or not re.fullmatch(r"[a-z_][a-z0-9_]*", inner):
            escaped = inner.replace('"', '""')
            return f'"{escaped}"'
        return inner
    return p.lower()


def split_top_level_commas(text: str) -> list[str]:
    items: list[str] = []
    cur: list[str] = []
    in_q = False
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == '"':
            cur.append(ch)
            if in_q and i + 1 < len(text) and text[i + 1] == '"':
                cur.append('"')
                i += 2
                continue
            in_q = not in_q
            i += 1
            continue
        if ch == "," and not in_q:
            items.append("".join(cur).strip())
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    if cur:
        items.append("".join(cur).strip())
    return [it for it in items if it]


def split_qualified_ident(raw_ident: str) -> tuple[str, str]:
    parts: list[str] = []
    cur: list[str] = []
    in_q = False
    i = 0
    s = raw_ident.strip()
    while i < len(s):
        ch = s[i]
        if ch == '"':
            cur.append(ch)
            if in_q and i + 1 < len(s) and s[i + 1] == '"':
                cur.append('"')
                i += 2
                continue
            in_q = not in_q
            i += 1
            continue
        if ch == "." and not in_q:
            parts.append("".join(cur).strip())
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    if cur:
        parts.append("".join(cur).strip())
    if len(parts) == 2:
        return parts[0], parts[1]
    return "public", parts[0]


def normalize_table_key(raw_ident: str) -> tuple[str, str, bool]:
    raw_schema, raw_table = split_qualified_ident(raw_ident)
    c_schema = _canonical_ident_part(raw_schema)
    c_table = _canonical_ident_part(raw_table)
    d_schema = _display_ident_part(raw_schema)
    d_table = _display_ident_part(raw_table)
    return f"{c_schema}.{c_table}", f"{d_schema}.{d_table}", c_schema == '"public"'


def _strip_drop_options(fragment: str) -> str:
    s = re.sub(r"^\s*ONLY\s+", "", fragment.strip(), count=1, flags=re.IGNORECASE).strip()
    # Only strip trailing CASCADE/RESTRICT when it follows a complete identifier, never after `.` or `,`.
    if not QUAL_IDENT_ITEM_RE.match(s):
        s = re.sub(r"(?<=[^\s.,])\s+\b(?:CASCADE|RESTRICT)\b\s*$", "", s, flags=re.IGNORECASE).strip()
    return s


def parse_drop_table_targets(raw_tail: str) -> list[str]:
    targets: list[str] = []
    for chunk in split_top_level_commas(raw_tail.strip()):
        stripped_chunk = _strip_drop_options(chunk)
        m = QUAL_IDENT_ITEM_RE.match(stripped_chunk)
        if m:
            targets.append(m.group(1))
    return targets


def mask_single_quoted_literals(sql_fragment: str) -> str:
    out: list[str] = []
    i = 0
    n = len(sql_fragment)
    in_s = False
    while i < n:
        ch = sql_fragment[i]
        if ch == "'":
            if in_s and i + 1 < n and sql_fragment[i + 1] == "'":
                i += 2
                continue
            in_s = not in_s
            out.append("'")
            i += 1
            continue
        out.append(" " if in_s else ch)
        i += 1
    return "".join(out)


def extract_balanced_parens(text: str, start_open_idx: int) -> str:
    depth = 0
    chars: list[str] = []
    for idx in range(start_open_idx, len(text)):
        ch = text[idx]
        if ch == "(":
            depth += 1
            if depth == 1:
                continue
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return "".join(chars)
        if depth >= 1:
            chars.append(ch)
    return "".join(chars)


def strip_outer_parens(expr: str) -> str:
    s = expr.strip()
    while s.startswith("(") and s.endswith(")"):
        depth = 0
        wraps_all = True
        for idx, ch in enumerate(s):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and idx < len(s) - 1:
                    wraps_all = False
                    break
        if wraps_all and depth == 0:
            s = s[1:-1].strip()
        else:
            break
    return s


def is_tautological_true(expr: str) -> bool:
    s = strip_outer_parens(expr)
    if re.fullmatch(r"true", s, flags=re.IGNORECASE):
        return True
    depth = 0
    tokens: list[str] = []
    cur: list[str] = []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "(":
            depth += 1
            cur.append(ch)
            i += 1
            continue
        if ch == ")":
            depth = max(0, depth - 1)
            cur.append(ch)
            i += 1
            continue
        if depth == 0 and re.match(r"\bOR\b", s[i:], flags=re.IGNORECASE):
            prev_ok = i == 0 or not (s[i - 1].isalnum() or s[i - 1] == "_")
            if prev_ok:
                tokens.append("".join(cur))
                cur = []
                i += 2
                continue
        cur.append(ch)
        i += 1
    tokens.append("".join(cur))
    if len(tokens) > 1:
        return any(is_tautological_true(branch) for branch in tokens)
    return False


def policy_has_unrestricted_true(masked_rest: str) -> bool:
    for kw_match in re.finditer(r"\b(?:USING|WITH\s+CHECK)\s*\(", masked_rest, flags=re.IGNORECASE):
        open_idx = masked_rest.find("(", kw_match.start())
        if open_idx != -1:
            pred = extract_balanced_parens(masked_rest, open_idx)
            if is_tautological_true(pred):
                return True
    return False


def is_sole_service_role(masked_rest: str) -> bool:
    tmatch = TO_ROLES_RE.search(masked_rest)
    if not tmatch:
        return False
    roles = [_canonical_ident_part(r) for r in split_top_level_commas(tmatch.group(1))]
    return roles == ['"service_role"']


def audit_sql_files(file_texts: list[tuple[str, str]]) -> list[str]:
    created_public_tables: dict[str, tuple[str, str]] = {}
    rls_enabled_tables: set[str] = set()
    findings: list[str] = []

    for label, text in file_texts:
        for stmt in split_sql_statements(text):
            ct_match = CREATE_TABLE_RE.search(stmt)
            if ct_match:
                if_not_exists = bool(ct_match.group(1))
                key, display, is_pub = normalize_table_key(ct_match.group(2))
                if is_pub:
                    if not if_not_exists or key not in created_public_tables:
                        created_public_tables[key] = (display, label)
                    if not if_not_exists:
                        rls_enabled_tables.discard(key)
                continue

            dt_match = DROP_TABLE_RE.search(stmt)
            if dt_match:
                for raw_target in parse_drop_table_targets(dt_match.group(1)):
                    key, _, _ = normalize_table_key(raw_target)
                    created_public_tables.pop(key, None)
                    rls_enabled_tables.discard(key)
                continue

            alt_match = ALTER_RLS_RE.search(stmt)
            if alt_match:
                key, _, _ = normalize_table_key(alt_match.group(1))
                action = alt_match.group(2).upper()
                if action == "ENABLE":
                    rls_enabled_tables.add(key)
                else:
                    rls_enabled_tables.discard(key)
                continue

            pol_match = CREATE_POLICY_RE.search(stmt)
            if pol_match:
                pname_match = POLICY_NAME_RE.search(stmt)
                policy_name = _display_ident_part(pname_match.group(1)) if pname_match else "unnamed"
                _, display_table, _ = normalize_table_key(pol_match.group(1))
                masked_rest = mask_single_quoted_literals(pol_match.group(2))

                cmd_match = FOR_CMD_RE.search(masked_rest)
                cmd = cmd_match.group(1).upper() if cmd_match else "ALL"

                if cmd in ("UPDATE", "ALL") and not WITH_CHECK_RE.search(masked_rest):
                    findings.append(
                        f"{label}: policy '{policy_name}' on '{display_table}' covers {cmd} without an explicit WITH CHECK (...) clause"
                    )

                if (
                    cmd in ("INSERT", "UPDATE", "DELETE", "ALL")
                    and policy_has_unrestricted_true(masked_rest)
                    and not is_sole_service_role(masked_rest)
                ):
                    findings.append(
                        f"{label}: policy '{policy_name}' on '{display_table}' uses unrestricted (true) predicate on mutating command {cmd}"
                    )

    for key in sorted(created_public_tables):
        display_table, source_label = created_public_tables[key]
        if key not in rls_enabled_tables:
            findings.append(
                f"{source_label}: table '{display_table}' is missing ALTER TABLE {display_table} ENABLE ROW LEVEL SECURITY"
            )

    return findings


def audit_path(target: Path) -> list[str]:
    files = [target] if target.is_file() else sorted(target.rglob("*.sql"))
    pairs = [(str(f), f.read_text(encoding="utf-8-sig")) for f in files]
    return audit_sql_files(pairs)


def run_self_test() -> int:
    assert parse_drop_table_targets("ONLY public.recreated_only CASCADE") == ["public.recreated_only"]
    assert parse_drop_table_targets("public. cascade") == ["public. cascade"]

    clean_sql = """
    /* outer comment /* nested comment */ still outer */
    CREATE OR REPLACE FUNCTION public.touch_updated_at() RETURNS trigger AS $fn$
    BEGIN
      PERFORM 1;
      ALTER TABLE public.never_called ENABLE ROW LEVEL SECURITY;
      NEW.updated_at := now();
      RETURN NEW;
    END;
    $fn$ LANGUAGE plpgsql;

    CREATE TABLE public.temp_stage_a (id int);
    CREATE TABLE public.temp_stage_b (id int);
    DROP TABLE IF EXISTS public.temp_stage_a, public.temp_stage_b CASCADE;

    CREATE TABLE public.cascade (id int);
    DROP TABLE public. cascade;

    CREATE TABLE IF NOT EXISTS public.approval_queue (
      id uuid PRIMARY KEY,
      owner_id uuid NOT NULL,
      note text DEFAULT 'WITH CHECK (true)'
    );

    ALTER TABLE public.approval_queue ENABLE ROW LEVEL SECURITY;

    CREATE POLICY approval_queue_select_own ON public.approval_queue
      FOR SELECT USING (auth.uid() = owner_id);

    CREATE POLICY approval_queue_update_own ON public.approval_queue
      FOR UPDATE USING (auth.uid() = owner_id)
      WITH CHECK (auth.uid() = owner_id);

    CREATE POLICY approval_queue_service_all ON public.approval_queue
      FOR ALL TO service_role USING (true) WITH CHECK (true);
    """

    vulnerable_sql = (
        "\ufeff-- Leading BOM and CR-only comment\r"
        "/* outer /* nested */ end */ CREATE UNLOGGED TABLE public.audit_ledger (id uuid PRIMARY KEY);\n"
        "CREATE TABLE public.export_snapshot AS SELECT 1 AS id;\n"
        'CREATE TABLE public."Notes" (id uuid PRIMARY KEY);\n'
        'CREATE TABLE public."a""b" (id uuid PRIMARY KEY);\n'
        "CREATE TABLE public.notes (id uuid PRIMARY KEY);\n"
        "ALTER TABLE public.notes ENABLE ROW LEVEL SECURITY;\n"
        "CREATE TABLE public.toggled (id uuid PRIMARY KEY);\n"
        "ALTER TABLE public.toggled ENABLE ROW LEVEL SECURITY;\n"
        "ALTER TABLE public.toggled DISABLE ROW LEVEL SECURITY;\n"
        "CREATE TABLE public.recreated_only (id uuid PRIMARY KEY);\n"
        "ALTER TABLE public.recreated_only ENABLE ROW LEVEL SECURITY;\n"
        "DROP TABLE ONLY public.recreated_only;\n"
        "CREATE TABLE IF NOT EXISTS public.recreated_only (id uuid PRIMARY KEY);\n"
        "CREATE POLICY notes_update_own ON public.notes FOR UPDATE USING (note <> 'WITH CHECK (false)');\n"
        "CREATE POLICY notes_insert_nested ON public.notes FOR INSERT TO authenticated WITH CHECK ((true));\n"
        "CREATE POLICY notes_insert_multi_role ON public.notes FOR INSERT TO service_role, authenticated WITH CHECK (true);\n"
        'CREATE POLICY notes_insert_upper_quoted_role ON public.notes FOR INSERT TO "SERVICE_ROLE" WITH CHECK (true);\n'
        "CREATE POLICY notes_delete_or_true ON public.notes FOR DELETE USING (id IS NOT NULL OR true);\n"
    )

    assert audit_sql_files([("clean.sql", clean_sql)]) == []
    vuln_hits = audit_sql_files([("vuln.sql", vulnerable_sql)])
    assert len(vuln_hits) == 11, f"Expected 11 findings, got {len(vuln_hits)}: {vuln_hits}"
    assert any("public.recreated_only" in h for h in vuln_hits)
    assert any("audit_ledger" in h for h in vuln_hits)
    assert any("export_snapshot" in h for h in vuln_hits)
    assert any('public."Notes"' in h for h in vuln_hits)
    assert any('public."a""b"' in h for h in vuln_hits)
    assert any("public.toggled" in h for h in vuln_hits)
    assert any("notes_update_own" in h for h in vuln_hits)
    assert any("notes_insert_nested" in h for h in vuln_hits)
    assert any("notes_insert_multi_role" in h for h in vuln_hits)
    assert any("notes_insert_upper_quoted_role" in h for h in vuln_hits)
    assert any("notes_delete_or_true" in h for h in vuln_hits)

    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "001_init.sql"
        p.write_bytes(b"\xef\xbb\xbf" + clean_sql.encode("utf-8"))
        assert audit_path(Path(tmp)) == []

    print("rls_audit self-test passed (clean=0 findings, vulnerable=11 findings)")
    return 0


def main(argv: list[str]) -> int:
    as_json = "--json" in argv[1:]
    args = [a for a in argv[1:] if a != "--json"]
    if "--self-test" in args:
        return run_self_test()
    if not args:
        print("Usage: python3 rls_audit.py <--self-test | path/to/migrations> [--json]", file=sys.stderr)
        return 2
    target = Path(args[0])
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
