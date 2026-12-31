# Agent session handoff template

Copy into `.claude/HANDOFF.md` (or `.agent/HANDOFF.md`) at context compaction boundaries or end-of-day stops so the next session starts from verified Git and test state rather than conversational memory.

## 1. Repository and runtime snapshot

- Repository: `<owner/repo>`
- Branch: `<branch-name>`
- Verified HEAD SHA (40-char): `<40-char-commit-sha>`
- Base branch / upstream target: `origin/main`
- Working tree clean (`git status --short` empty): `<yes|no>`
- Runtime versions verified: `<Node v22.x / Python 3.12.x>`
- Latest passing test or CI command: `<command>` (exit `<0|nonzero>`)
- CI check run URL (if pushed): `<actions-run-url>`

## 2. Completed checkpoints in this session

| Slice | File paths modified | Behavior verified | Verification command & exit status |
| :--- | :--- | :--- | :--- |
| `<slice-1>` | `<path/to/file, path/to/test>` | `<concrete behavior verified>` | `<test command>` -> `exit <code (count)>` |
| `<slice-2>` | `<path/to/workflow>` | `<invariant verified>` | `<audit command>` -> `exit <code>` |

## 3. Provenance ledger (`[SOURCED]` vs `[GENERATED]`)

- `[SOURCED]` Record concrete metrics, status codes, schema columns, or API limits verified directly from tool output, test runs, or primary files (include file path + line or command).
- `[GENERATED]` Record hypotheses, unmeasured estimates, or proposed next-step designs that still require empirical verification in the next session.

## 4. Rollback and recovery receipt

- Safe rollback target SHA: `<40-char-rollback-sha>`
- Exact revert command if regression surfaces: `git revert --no-edit <commit-sha>`
- External state mutated outside Git (migrations, DNS, secrets, gists): `none` (or list exact IDs and reversal commands)

## 5. Open blockers and untouched scope

1. List any failing check, deferred edge case, or intentionally untouched file path.
2. List external UI, OAuth, or secret dependencies that require human approval before execution.

## 6. Next-session startup checklist

1. Run `git status --short`, `git branch --show-current`, and `git rev-parse HEAD`; confirm the working tree is clean and both branch and SHA match Section 1 before editing.
2. Execute the baseline test command before editing files so pre-existing failures stay isolated from new edits.
3. Keep `[SOURCED]` facts separate from `[GENERATED]` estimates in commit and PR notes.
4. Never commit `.env` files, raw bearer tokens, or mutable GitHub Actions tags (`@v4`, `@main`).
