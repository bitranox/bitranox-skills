# Scrubbing an unpushed history before the first public push

A repository about to be pushed to a public remote for the first time can carry private data in
commits that the current tree no longer shows: internal paths, host and user names, a private
project name, in tracked notes, test fixtures or commit messages. Fixing HEAD leaves every earlier
commit as it was, and the push sends them all. While nothing is pushed yet, rewrite the history.
Once anything is pushed, this is a force-push that breaks every existing clone; on a published
marketplace or any shared branch, do not do it.

## 1. Back up everything first

```bash
git bundle create /path/outside/the/repo/backup.bundle --all
git bundle verify /path/outside/the/repo/backup.bundle
```

The bundle holds every ref; `git clone <bundle>` restores it.

## 2. Rewrite with git-filter-repo

git-filter-repo is a separate tool; run it with `uvx` when it is not installed. Write a map file,
one replacement per line in the form `old==>new`, then:

```bash
uvx git-filter-repo --force \
  --invert-paths --path <file to drop> --path <another> \
  --replace-text map.txt --replace-message map.txt
```

`--invert-paths --path` removes those files from every commit, `--replace-text` rewrites file
contents and `--replace-message` rewrites commit messages, both from the same map. `--force` is
needed because the repository is not a fresh clone. filter-repo removes the `origin` remote as a
safety measure: add it back before pushing.

## 3. Prove it, do not trust the exit code

```bash
git rev-parse --verify -q 'HEAD^{tree}'                     # compare with the value from before
git log --all -p --format= | grep -c -E '<pattern>'          # must print 0
git log --all --format=%B | grep -c -E '<pattern>'           # messages: must print 0
git log --all --name-only --format= | grep -c '^<dropped path>$'   # must print 0
```

The HEAD tree id is unchanged when HEAD already held none of the replaced strings and none of the
dropped paths: a changed id means the rewrite touched current content too, so diff it before
going on. A grep count of 0 exits 1, so read the printed number rather than chaining the next step
with `&&`.

## 4. Linked worktrees show the OLD text as staged changes

filter-repo rewrites every ref, including a branch checked out in a linked worktree, but not that
worktree's index or files. `git -C <worktree> status` then lists the pre-rewrite content as staged
changes (`M`, `A` of the dropped paths), which reads like real work. Do not commit them: that puts
the scrubbed text back. Check that the branch's work is merged, then remove the worktree.
