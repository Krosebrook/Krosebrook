# AGENTS.md

Public GitHub profile repo. `README.md` is shown on the profile page, and `gists/` holds small tools that are copied to public gists. There is no app, no build step and no package manager.

## Layout

- `README.md`: the public profile. Don't change it unless the owner asked for that change.
- `assets/`: the light and dark header images the README uses.
- `gists/<pack>/`: one folder per tool, each with its own README. `gists/README.md` is the catalog.
- `gists/MANIFEST.json`: the packs, their files and their gist ids.
- `scripts/sync-gists.sh`: checks the packs, then previews or publishes them.
- `.github/workflows/verify.yml`: runs the checks on pull requests and on `main`.

## Checks

```bash
bash scripts/sync-gists.sh --dry-run
```

This needs Node 22 and Python 3.12 and nothing else. It checks that the files named in the manifest exist, runs the self-test of every tool that has one, checks that the workflows pin their actions, and prints the publish commands without running them. To test one tool, run its file with `--self-test`.

## Rules

- Never run `scripts/sync-gists.sh --apply`. It publishes to public gists at once. Only the owner runs it, after the change is merged.
- Everything here is public, and so is its history. Commit no secrets, private addresses, client names or unpublished plans.
- Tools use only what Node or Python ships with. Don't add packages.
- Every tool keeps a `--self-test` that needs no network and no account. A bug fix adds a case that failed before.
- Don't claim more than the code does. If a check is partial, its README says so.
- When you add, rename or remove a pack file, change `gists/MANIFEST.json`, `gists/README.md` and `scripts/sync-gists.sh` together. The script holds its own copy of the file lists and descriptions, and publishes those.
- The gist ids belong to live gists. Don't change or remove one unless the owner asked.
- Workflows pin each action to a full commit SHA and keep `permissions: contents: read`.
- Open a pull request. Don't push to `main`.

Report security problems as `SECURITY.md` says, not in a public issue.
