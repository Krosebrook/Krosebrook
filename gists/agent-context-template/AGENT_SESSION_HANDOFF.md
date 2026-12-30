# Agent session handoff template

Copy into `.claude/HANDOFF.md` (or `.agent/HANDOFF.md`) at context compaction boundaries or end-of-day stops so the next session starts from verified Git and test state rather than conversational memory.

## 1. Repository and runtime snapshot

- Repository: `owner/repo`
- Branch: `main`
- Verified HEAD SHA (40-char): `0000000000000000000000000000000000000000`
- Base branch / upstream target: `origin/main`
- Working tree clean (`git status --short` empty): `yes`
- Runtime versions verified: `Node v22.x / Python 3.12.x`
- Latest passing test or CI command: `npm test` (exit `0`)
- CI check run URL (if pushed): `https://github.com/owner/repo/actions/runs/00000000000`

## 2. Completed checkpoints in this session

| Slice | File paths modified | Behavior verified | Verification command & exit status |
| :--- | :--- | :--- | :--- |
| `1` | `src/example.ts`, `tests/example.test.ts` | Rejects unauthenticated requests with HTTP `401` | `npm test -- example.test.ts` -> `exit 0 (4 passed)` |
| `2` | `.github/workflows/ci.yml` | Pinned all third-party actions to 40-char commit SHAs | `python3 pin_audit.py .github/workflows` -> `exit 0` |

## 3. Provenance ledger (`[SOURCED]` vs `[GENERATED]`)

- `[SOURCED]` Record concrete metrics, status codes, schema columns, or API limits verified directly from tool output, test runs, or primary files (include file path + line or command).
- `[GENERATED]` Record hypotheses, unmeasured estimates, or proposed next-step designs that still require empirical verification in the next session.

## 4. Rollback and recovery receipt

- Safe rollback target SHA: `0000000000000000000000000000000000000000`
- Exact revert command if regression surfaces: `git revert --no-edit <commit-sha>`
- External state mutated outside Git (migrations, DNS, secrets, gists): `none` (or list exact IDs and reversal commands)

## 5. Open blockers and untouched scope

1. List any failing check, deferred edge case, or intentionally untouched file path.
2. List external UI, OAuth, or secret dependencies that require human approval before execution.

## 6. Next-session startup checklist

1. Run `git status --short && git rev-parse HEAD` and confirm the SHA matches Section 1.
2. Execute the baseline test command **before** editing files so pre-existing failures are isolated from new edits.
3. Keep `[SOURCED]` facts separate from `[GENERATED]` estimates in commit and PR notes.
4. Never commit `.env` files, raw bearer tokens, or mutable GitHub Actions tags (`@v4`, `@main`).
