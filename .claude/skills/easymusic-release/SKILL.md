---
name: easymusic-release
description: Release EasyMusic (this repository) - commit the pending work with a new version, dated CHANGELOG, regenerated schemas and API types, and an annotated vX.Y.Z tag. Use whenever the user asks for a commit with a version and/or tag ("коммит с тегом", "сделай коммит с версией и тегом", "коммит с версией+тег", "выпусти версию", "release", "bump the version"), and also for any plain "сделай коммит" in this repository, since the repo's rule is that the version changes only at commit. Not for pushing or deploying (only when asked separately).
---

# Releasing EasyMusic

In this repository the version changes **only at commit**. Until then, every change is
described under `## [Не выпущено]` in `CHANGELOG.md` and the version in the files stays
as it was. A commit is a release: number, dated changelog, version in six files,
regenerated files, commit, annotated tag. `backend/tests/test_release.py` checks that the
files and the changelog agree, and CI fails if the generated files are stale, so a step
skipped here becomes a red pipeline later.

Talk to the user in Russian; commit messages and tag messages are in English.

## 1. Look before changing anything

```bash
git status --short
git log --oneline -3
```

- Everything in the working tree goes into this commit unless the user said otherwise.
  The user has excluded things before ("/content не добавляй"); if anything looks
  unrelated to the CHANGELOG entries (stray files, a `.env.bak`, scratch files), ask
  rather than add it.
- `## [Не выпущено]` must exist and describe the changes. If the work in the tree is not
  in it, write the entries first (Russian, in the style of the earlier ones).
- Note whether the checks of CLAUDE.md ("Прежде чем сказать «готово»") were run on this
  work in the session. If not, run the ones that fit the change, or say plainly in the
  final message which were not run.

## 2. Number, changelog, versions — the script

From the repository root, with the backend's Python:

```bash
backend/.venv/Scripts/python.exe .claude/skills/easymusic-release/scripts/bump.py --dry-run
backend/.venv/Scripts/python.exe .claude/skills/easymusic-release/scripts/bump.py
```

It reads the subsections of `## [Не выпущено]` and applies the rule at the top of
`CHANGELOG.md`: while the version is `0.x`, anything new, changed, removed or
incompatible (`### Добавлено`, `### Изменено`, `### Удалено`, `### Несовместимо`) raises the
second digit; fixes alone (`### Исправлено`) raise the third. Then it renames the section to
`## [X.Y.Z] — ГГГГ-ММ-ДД` (today) and writes the version into `backend/pyproject.toml`,
`backend/uv.lock` (package `easymusic-backend`), `RELEASE` in `backend/app/main.py`,
`frontend/package.json`, `frontend/ui/package.json` and `package.json`.

It prints JSON: `old`, `new`, `kind`, `commit_type`. Use `commit_type` for the commit. If it
prints `error`, nothing was changed: fix what it says (usually files that disagree about the
current version) and run it again. `--version X.Y.Z` overrides the number when the user
names one; `--date` the date.

The script writes LF line endings. Do the same for any file you touch by hand: on this
Windows machine, Python's `write_text` writes CRLF, which breaks shell scripts in containers,
and Git Bash heredocs mangle backslashes. Use the Edit tool or `write_bytes`.

## 3. Regenerated files

```bash
(cd backend && .venv/Scripts/python.exe -m scripts.export_schemas)
(cd frontend && corepack pnpm gen:api)
```

`export_schemas` writes `backend/openapi.json` (the version is in it), the content
schemas, and test fixtures built from `content/` (`frontend/src/test/fixtures/editor.json`).
**If `content/` has changes that will not be committed, the fixture is built from them and
CI's `export_schemas --check` fails on the committed tree.** In that case stash them first:
`git stash push -- content/`, regenerate, commit, then `git stash pop`.

Then confirm the tree agrees:

```bash
(cd backend && .venv/Scripts/python.exe -m pytest tests/test_release.py -q -p no:cacheprovider)
(cd backend && .venv/Scripts/python.exe -m scripts.export_schemas --check)
(cd frontend && corepack pnpm check:api)
```

## 4. Commit and tag

Conventional Commits, in the voice of the history (`git log --format=%s -15`): a type
(`feat`, `fix`, `feat!` for incompatible; a scope when one area, as `fix(tls):`), then a
lowercase sentence that says what is now true for whoever uses it, not what files changed:

```
feat: the tunnel to the Telegram proxy comes up with the stack
fix(deploy): the tools of monitoring get a minute to be ready, and what failed is said again at the end
```

The body: a few short paragraphs, wrapped at about 72 columns, on what changed and why,
taken from the CHANGELOG entries (in English). It ends with the co-author line the harness
gives for commits (the `Co-Authored-By:` attribution in the system prompt); CLAUDE.md
requires it.

```bash
git add -A        # or only the paths agreed in step 1
git commit -q -F - <<'EOF'
<type>: <subject>

<body>

Co-Authored-By: <as given by the harness>
EOF
git tag -a vX.Y.Z -m "vX.Y.Z: <subject without the type>"
git log --oneline -1 && git tag --points-at HEAD && git status --short | wc -l
```

The tag is annotated (`-a`), named `v` + the version, its message `vX.Y.Z: <subject>`.

## 5. Stop there

Do not push unless asked. Tell the user, in Russian:

- the commit hash, the tag, and why this number (feature or fix);
- what was regenerated and which checks passed, and which were not run;
- how to send it: `git push origin master vX.Y.Z`. A push to master deploys (CI job
  `deploy`). If the release needs something on the server first (a new variable in `.env`,
  a file added to `COMPOSE_FILE`, a DNS record), say so here: a server `.env` that names a
  compose file the commit does not have stops the deployment.

## When it was already done wrong

- **A commit not yet pushed needs changes** (forgotten file, CI failed on it before push):
  `git tag -d vX.Y.Z`, `git reset --soft HEAD~1`, fix, then steps 3–4 again with the same
  number. The changelog heading and the versions stay as they are.
- **Already pushed:** redoing it needs a force push of master and the tag. Ask first; the
  default is a new fix release on top.
