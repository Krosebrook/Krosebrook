# supabase-rls-policy-audit

Zero-dependency Python 3.12 static SQL migration scanner verifying PostgreSQL and Supabase Row-Level Security (RLS) invariants across `.sql` files and migration directories.

## Checks enforced

1. **RLS enabled on every `public` table:** Flags any `CREATE TABLE public.<name>` that lacks a matching `ALTER TABLE ... ENABLE ROW LEVEL SECURITY` statement across the scanned migration set.
2. **Explicit `WITH CHECK` on `UPDATE` and `ALL` policies:** Flags `CREATE POLICY ... FOR UPDATE` (or implicit `FOR ALL`) statements that specify `USING (...)` without `WITH CHECK (...)`, preventing ownership or restricted column tampering on row updates.
3. **No unrestricted `(true)` predicates on mutating policies:** Flags `USING (true)` or `WITH CHECK (true)` on `INSERT`, `UPDATE`, `DELETE`, or `ALL` policies unless explicitly scoped `TO service_role`.
4. **Dollar-quote (`$$`) safe splitting:** Ignores semicolons inside PL/pgSQL trigger and RPC function bodies.

## Usage

```bash
# Run built-in clean vs vulnerable SQL migration assertions
python3 gists/supabase-rls-policy-audit/rls_audit.py --self-test

# Audit a Supabase migrations folder
python3 gists/supabase-rls-policy-audit/rls_audit.py supabase/migrations

# Output JSON for CI pipelines
python3 gists/supabase-rls-policy-audit/rls_audit.py supabase/migrations --json
```
