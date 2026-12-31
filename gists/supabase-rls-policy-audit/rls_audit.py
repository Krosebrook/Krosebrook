#!/usr/bin/env python3
"""Static SQL migration scanner for PostgreSQL and Supabase Row-Level Security (RLS).

Checks:
1. Every CREATE TABLE in schema 'public' has a matching ALTER TABLE ... ENABLE ROW LEVEL SECURITY.
2. Every CREATE POLICY covering UPDATE or ALL includes an explicit WITH CHECK (...) clause.
3. Every mutating CREATE POLICY (INSERT, UPDATE, DELETE, ALL) avoids unrestricted (true) predicates
   unless explicitly scoped TO service_role.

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

CREATE_TABLE_RE = re.compile(
    r"^\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-zA-Z0-9_.\"]+)\s*\(",
    re.IGNORECASE | re.DOTALL,
)
ENABLE_RLS_RE = re.compile(
    r"^\s*ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?([a-zA-Z0-9_.\"]+)\s+ENABLE\s+ROW\s+LEVEL\s+SECURITY\b",
    re.IGNORECASE,
)
CREATE_POLICY_RE = re.compile(
    r"^\s*CREATE\s+POLICY\s+(\"[^\"]+\"|[a-zA-Z0-9_]+)\s+ON\s+([a-zA-Z0-9_.\"]+)(.*)$",
    re.IGNORECASE | re.DOTALL,
)
FOR_CMD_RE = re.compile(r"\bFOR\s+(ALL|SELECT|INSERT|UPDATE|DELETE)\b", re.IGNORECASE)
WITH_CHECK_RE = re.compile(r"\bWITH\s+CHECK\s*\(", re.IGNORECASE)
TRUE_PREDICATE_RE = re.compile(
    r"\b(?:USING|WITH\s+CHECK)\s*\(\s*true\s*\)",
    re.IGNORECASE,
)
SERVICE_ROLE_RE = re.compile(r"\bTO\s+service_role\b", re.IGNORECASE)


def split_sql_statements(sql: str) -> list[str]:
    """Split SQL text on top-level semicolons while stripping comments and respecting quotes/$$."""
    statements: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(sql)
    in_single = False
    in_dollar = False

    while i < n:
        ch = sql[i]
        nxt = sql[i : i + 2]

        if not in_single and not in_dollar:
            if nxt == "--":
                end = sql.find("\n", i + 2)
                if end == -1:
                    break
                buf.append("\n")
                i = end + 1
                continue
            if nxt == "/*":
                end = sql.find("*/", i + 2)
                if end == -1:
                    break
                i = end + 2
                continue

        if not in_dollar and ch == "'":
            buf.append(ch)
            if in_single and i + 1 < n and sql[i + 1] == "'":
                buf.append("'")
                i += 2
                continue
            in_single = not in_single
            i += 1
            continue

        if not in_single and nxt == "$$":
            buf.append("$$")
            in_dollar = not in_dollar
            i += 2
            continue

        if not in_single and not in_dollar and ch == ";":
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


def normalize_table_name(raw_ident: str) -> tuple[str, str]:
    cleaned = raw_ident.strip().replace('"', "").lower()
    if "." in cleaned:
        schema, table = cleaned.split(".", 1)
        return schema, table
    return "public", cleaned


def audit_sql_files(file_texts: list[tuple[str, str]]) -> list[str]:
    created_public_tables: dict[str, str] = {}
    rls_enabled_tables: set[str] = set()
    findings: list[str] = []

    for label, text in file_texts:
        for stmt in split_sql_statements(text):
            ct_match = CREATE_TABLE_RE.search(stmt)
            if ct_match:
                schema, table = normalize_table_name(ct_match.group(1))
                if schema == "public":
                    created_public_tables.setdefault(f"public.{table}", label)
                continue

            en_match = ENABLE_RLS_RE.search(stmt)
            if en_match:
                schema, table = normalize_table_name(en_match.group(1))
                rls_enabled_tables.add(f"{schema}.{table}")
                continue

            pol_match = CREATE_POLICY_RE.search(stmt)
            if pol_match:
                policy_name = pol_match.group(1).strip('"')
                schema, table = normalize_table_name(pol_match.group(2))
                fq_table = f"{schema}.{table}"
                rest = pol_match.group(3)

                cmd_match = FOR_CMD_RE.search(rest)
                cmd = cmd_match.group(1).upper() if cmd_match else "ALL"

                if cmd in ("UPDATE", "ALL") and not WITH_CHECK_RE.search(rest):
                    findings.append(
                        f"{label}: policy '{policy_name}' on '{fq_table}' covers {cmd} without an explicit WITH CHECK (...) clause"
                    )

                if (
                    cmd in ("INSERT", "UPDATE", "DELETE", "ALL")
                    and TRUE_PREDICATE_RE.search(rest)
                    and not SERVICE_ROLE_RE.search(rest)
                ):
                    findings.append(
                        f"{label}: policy '{policy_name}' on '{fq_table}' uses unrestricted (true) predicate on mutating command {cmd}"
                    )

    for fq_table, source_label in sorted(created_public_tables.items()):
        if fq_table not in rls_enabled_tables:
            findings.append(
                f"{source_label}: table '{fq_table}' is missing ALTER TABLE {fq_table} ENABLE ROW LEVEL SECURITY"
            )

    return findings


def audit_path(target: Path) -> list[str]:
    files = [target] if target.is_file() else sorted(target.rglob("*.sql"))
    pairs = [(str(f), f.read_text(encoding="utf-8")) for f in files]
    return audit_sql_files(pairs)


def run_self_test() -> int:
    clean_sql = """
    -- Trigger helper with embedded semicolons inside $$ block
    CREATE OR REPLACE FUNCTION public.touch_updated_at() RETURNS trigger AS $$
    BEGIN
      NEW.updated_at := now();
      RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;

    CREATE TABLE IF NOT EXISTS public.approval_queue (
      id uuid PRIMARY KEY,
      owner_id uuid NOT NULL,
      status text NOT NULL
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

    vulnerable_sql = """
    CREATE TABLE public.audit_ledger (
      id uuid PRIMARY KEY,
      actor_id uuid NOT NULL
    );

    CREATE TABLE public.chat_messages (
      id uuid PRIMARY KEY,
      user_id uuid NOT NULL
    );
    ALTER TABLE public.chat_messages ENABLE ROW LEVEL SECURITY;

    CREATE POLICY chat_messages_update_own ON public.chat_messages
      FOR UPDATE USING (auth.uid() = user_id);

    CREATE POLICY chat_messages_insert_any ON public.chat_messages
      FOR INSERT WITH CHECK (true);
    """

    assert audit_sql_files([("clean.sql", clean_sql)]) == []
    vuln_hits = audit_sql_files([("vuln.sql", vulnerable_sql)])
    assert len(vuln_hits) == 3, f"Expected 3 findings, got {vuln_hits}"
    assert any("audit_ledger" in h and "ENABLE ROW LEVEL SECURITY" in h for h in vuln_hits)
    assert any("chat_messages_update_own" in h and "WITH CHECK" in h for h in vuln_hits)
    assert any("chat_messages_insert_any" in h and "unrestricted (true)" in h for h in vuln_hits)

    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "001_init.sql"
        p.write_text(clean_sql, encoding="utf-8")
        assert audit_path(Path(tmp)) == []

    print("rls_audit self-test passed (clean=0 findings, vulnerable=3 findings)")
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
