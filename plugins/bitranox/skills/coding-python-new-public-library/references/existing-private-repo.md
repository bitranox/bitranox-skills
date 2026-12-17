# Making an existing private repo a public library

Part of `coding-python-new-public-library` (see SKILL.md, "When to use"). Sections 1 to 4 of
SKILL.md scaffold a NEW library from the template. This page covers a package that grew in a
private repo and is about to get its first public push and its first PyPI release. Steps 1 to 3
lead up to the first push to the public remote (the last command of step 3), step 4 comes before
the first `v*` tag, step 5 before the first install: a pushed commit or an uploaded file cannot be
taken back.

The release path is the template's: bmk and the CI workflows. A repo that has no bmk `Makefile`
gets one from `uvx bmk install` (`bitranox:devops-bmk`). A repo with no `.github/` copies the
`.github/` directory of the `default_cicd_public` repository unchanged; its `distribute` command
then keeps every repo that holds `.github/workflows/default_cicd_public.yml` current.

## 1. What the sdist ships

The wheel holds only the package (SKILL.md, "What the wheel ships"). The sdist does not: with no
`[tool.hatch.build.targets.sdist]` table, hatchling packs every file the ROOT `.gitignore` does not
exclude, tracked or not. A nested `.gitignore` and `.git/info/exclude` keep nothing out of it. So a
backlog, a handover and plan documents with real hosts and addresses ride along to PyPI.

- Give the project the template's sdist ALLOWLIST (below, with `<pkg>` the import name). An
  allowed directory still ships whole, minus what the root `.gitignore` excludes: with `/docs` on
  the list, a tracked plan under `docs/` ships.
- The allowlist only keeps files off PyPI; the public REPO receives every tracked file. So untrack
  every private file, plans included, and ignore each in the ROOT `.gitignore`, then commit:
  `git rm --cached OPEN-WORK.md handover.md docs/<plan>.md` plus their lines in `.gitignore`.
- Verify by building and listing, never by reading the config. Build in a scratch clone: it holds
  only what is committed, like CI, while a build in the work tree (`make build`) also takes
  untracked files.

```toml
[tool.hatch.build.targets.sdist]
include = ["/src/<pkg>", "/tests/*.py", "/docs", "/README.md", "/LICENSE", "/CHANGELOG.md",
           "/pyproject.toml"]
```

```bash
git clone --no-local . ../dist-check && cd ../dist-check
uv build --out-dir dist && tar tzf dist/*.tar.gz && python -m zipfile -l dist/*.whl
```

## 2. Scan the tree and the history for private details

Scan everything the public remote could receive: every tracked file, and every commit message and
old file version in the history. The pattern below finds addresses and private paths; add your
own host names, domain and account names, which no generic pattern knows. The control file is a
known positive, so a silent run means "nothing found" and not "the pipeline is broken":

```bash
pat='([0-9]{1,3}\.){3}[0-9]{1,3}|/home/|/Users/|\.(lan|local|internal|home\.arpa)\b|<own-host>'
printf 'control 192.0.2.10\n' > ../scan-control.txt
{ git ls-files -z; printf '%s\0' ../scan-control.txt; } | xargs -0 grep -nIE "$pat"
{ git log --all -p --format='%h %B'; cat ../scan-control.txt; } | grep -nE "$pat"
```

Run the scan in the full private clone, never a shallow one, which has no history to scan. Each
command must print the control line (the second prints it last). Fix each hit in a file (reserved
values such as `192.0.2.0/24` and `example.com` for examples, which the pattern still lists and
you pass on review) and commit. Any real hit in the history, in a commit message or an old version
of a file, is the reason for step 3. Reviewing an ordinary push range is in `bitranox:compuse-git`
("Before you push / PR / publish").

## 3. Drop the private history

When the history holds private details, publish one new parentless root commit instead of the
history. Keep the old history first: push every branch and tag to a private archive remote (the
repo's existing private remote, renamed, or a new one) and prove the archive holds them all (empty
`diff`). A branch that exists only on a remote (`git branch -r`) needs a local branch first, or
`--all` skips it. The root commit carries the current `git config user.name` and `user.email`:
check they are the ones meant to be public.

```bash
git remote rename origin archive            # or: git remote add archive <private-archive-url>
git push archive --all && git push archive --tags
diff <(git show-ref --heads --tags) <(git ls-remote --refs --heads --tags archive | tr '\t' ' ')
git tag -l | xargs -r git tag -d            # old tags point into the old history

printf 'Initial public release\n' > ../root-msg.txt
root=$(git commit-tree 'HEAD^{tree}' -F ../root-msg.txt) && git reset --soft "$root"
git log -1 --format='parents=[%P]'          # parents=[] : a root commit with the old HEAD's tree
git branch -m master main                   # only when the branch is still master
make test
gh repo create <owner>/<name> --public
git remote add origin <public-url> && git push -u origin main   # main only: no --all, no tags
```

`reset --soft` keeps the index and the work tree, so the ignored private files stay on disk.
`origin` names the public repo from here on, because `make push` and `make release` push to
`origin`; the private history lives on as `archive`. Do not use the template's
`reset_git_history.sh` here: it force-pushes to the first remote it finds, which in this repo is
the private one.

## 4. Authorise the first upload: a pending Trusted Publisher

The release workflow publishes through OIDC only (it refuses a `PYPI_API_TOKEN` secret) and runs on
the `v*` tag `make release` pushes. A project that does not exist on PyPI yet has no settings page,
so the owner adds a PENDING publisher in the PyPI account's Publishing page
(`https://pypi.org/manage/account/publishing/`): project name, owner, repository, workflow
`default_release_public.yml`, environment `pypi`. A pending publisher does not reserve the name,
so check it is still free (`https://pypi.org/pypi/<name>/json` answers 404). Add it before the
first `v*` tag; a publish that ran without it uploads nothing, so once the publisher exists,
re-run that run on the same tag (`gh run rerun <run-id>`, the id from
`gh run list --workflow default_release_public.yml`).

## 5. Hosts with a uv cooldown

A host that installs with a uv `exclude-newer` cooldown sees no release younger than its window,
and a first release has no older one to fall back to: the install fails with "No solution found",
as if the package did not exist. Add the package to the exempt list of every host that installs
with a cooldown (`--exclude-newer-package <name>=false` on the install line, or
`exclude-newer-package = { <name> = false }` in its uv config). Where the flag goes and how
`uv tool` keeps it: `bitranox:coding-python-uv` (`07-tools-and-scripts.md`). A bmk project that
depends on the new package lists it in `[bmk.supply_chain] own_packages` (`bitranox:devops-bmk`,
`references/release-and-push.md`).
