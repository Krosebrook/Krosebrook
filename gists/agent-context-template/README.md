# agent-context-template

Structured Markdown checkpoint packet (`AGENT_SESSION_HANDOFF.md`) for preserving verified Git state, test receipts, `[SOURCED]` vs `[GENERATED]` provenance, and rollback commands across multi-session AI coding runs.

Supersedes the legacy `memory.md` gist (`fc1e5ebee4d9cc37077887bb8bd75406`) by adding a deterministic handoff file with SHA, branch, exit-code, and external-mutation fields alongside the archived file.

## Usage

```bash
mkdir -p .claude && cp gists/agent-context-template/AGENT_SESSION_HANDOFF.md .claude/HANDOFF.md
```

Fill out Sections 1 through 5 before running `/compact`, switching models, or closing a working branch.
