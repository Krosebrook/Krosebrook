# supabase-rls-policy-audit

Zero-dependency Python 3.12 static SQL migration scanner verifying PostgreSQL and Supabase Row-Level Security (RLS) invariants across `.sql` files and migration directories.

## Checks enforced

1. Tracks ordered `CREATE TABLE` (including `UNLOGGED` and `CREATE TABLE ... AS`), `DROP TABLE`, `ENABLE ROW LEVEL SECURITY`, and `DISABLE ROW LEVEL SECURITY` statements across migrations (preserving case on quoted identifiers) and flags any `public` table left without active RLS.
2. Flags `CREATE POLICY ... FOR UPDATE` (or implicit `FOR ALL`) statements without an explicit `WITH CHECK (...)` clause, whether or not `USING (...)` is present.
3. Flags unrestricted `true` predicates (including parenthesized `((true))` and top-level `OR true`) on `INSERT`, `UPDATE`, `DELETE`, or `ALL` policies unless the `TO` role list is restricted solely to `service_role`.
4. Handles UTF-8 BOMs, CR/LF comments, masked string literals, and tagged dollar-quoted (`$$` and `$tag$`) PL/pgSQL function bodies.

## Usage

```bash
# Run built-in clean vs vulnerable SQL migration assertions
python3 gists/supabase-rls-policy-audit/rls_audit.py --self-test

# Audit a Supabase migrations folder
python3 gists/supabase-rls-policy-audit/rls_audit.py supabase/migrations

# Output JSON for CI pipelines
python3 gists/supabase-rls-policy-audit/rls_audit.py supabase/migrations --json
```
