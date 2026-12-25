# Repairing badges

Part of `docs-write-readme`; the must-hold rules are in its SKILL.md. A badge is repaired, never
removed. Do not write a repaired badge from memory: fetch it afterwards and read what it shows.

| The badge shows                    | Likely cause                                      | Repair                                                                                   |
|------------------------------------|---------------------------------------------------|------------------------------------------------------------------------------------------|
| Codecov `unknown`                  | Codecov's default branch is not the repo's        | name the branch in badge AND link, see below                                             |
| Codecov, an old figure             | uploads are refused while the CI step stays green | read the upload step's log, see below                                                    |
| CI badge 404                       | the workflow file was renamed or deleted          | `gh api repos/OWNER/REPO/actions/workflows --jq '.workflows[].path'`, fix badge and link |
| CI `no status`                     | that workflow never ran on the badge's branch     | name the right branch, or start it once with `gh workflow run`                           |
| CI `failing`                       | the build is red                                  | nothing on the badge; report the build                                                   |
| PyPI `not found`                   | wrong package name, or never published            | take the name from `pyproject.toml`                                                      |
| `rate limited by upstream service` | the badge service, not you                        | look again later; leave the badge                                                        |
| any other badge without a value    | wrong owner, package or repo name in its URL      | correct the name, then fetch it again                                                    |
| DeepWiki badge, no picture         | GitHub cannot load DeepWiki's own picture         | put another picture in, see below                                                        |
| LICENSE badge dead on PyPI         | relative link                                     | `https://github.com/OWNER/REPO/blob/BRANCH/LICENSE`                                      |

When the cause cannot be repaired in the repo (an account setting, a red build), keep the badge
and tell the user what they have to do and where.

## Codecov

Use this form, for both parts, when the badge is new, broken or stale. It names the branch, so it
works whatever default branch Codecov holds:

```markdown
[![codecov](https://codecov.io/gh/OWNER/REPO/branch/BRANCH/graph/badge.svg)](https://app.codecov.io/gh/OWNER/REPO/tree/BRANCH)
```

Without a branch, Codecov answers for the default branch IT has stored. That is often `master` for
a repo whose branch is `main`; the badge then reads "unknown" and the page says "No coverage
reports found", although every upload arrived. Compare the two:

```bash
curl -fsS https://codecov.io/api/v2/github/OWNER/repos/REPO/ | jq -r .branch
gh repo view OWNER/REPO --json defaultBranchRef --jq .defaultBranchRef.name
```

The user can also correct the default branch in the repository's settings on the Codecov website.
Keep the branch in badge and link all the same.

**A figure that is old.** The newest coverage Codecov holds for the branch:

```bash
curl -fsS "https://codecov.io/api/v2/github/OWNER/repos/REPO/commits/?branch=BRANCH&page_size=1" \
  | jq -r '.results[0] | .timestamp, .totals.coverage'
```

When it is older than the last CI runs, open the log of the newest run and read the Codecov step.
With `fail_ci_if_error: false` a refused upload ("Token required - not valid tokenless upload")
leaves the step green. The repair is in the CI workflow or the repo's `CODECOV_TOKEN` secret, not
in the README. In a repo whose `.github/` comes from a template, change the template, never the
copy.

## DeepWiki

The badge line DeepWiki offers takes its picture from `https://deepwiki.com/badge.svg`. The picture
loads on DeepWiki's own site, but GitHub fetches it through a proxy that DeepWiki refuses, so the
README shows a broken picture. Keep the link and take the picture from shields.io:

```markdown
[![Ask DeepWiki](https://img.shields.io/badge/Ask-DeepWiki-blue.svg)](https://deepwiki.com/OWNER/REPO)
```

DeepWiki refuses scripts too, so the checker reports the link as `unchecked`: open the page in a
browser.

## Finish the check

For `unchecked`, act on the reason:

- refused, limited or no answer: run it again after a minute, then open the link yourself. Dead
  there too: treat it as `broken`;
- `not a public address`: open the link yourself first, because a proxy or VPN on your machine can
  cause this for a good public page. If your readers cannot reach it, link a public page, show it as
  code when it is an example, or take the link out and name the page in words;
- links of another kind (`htps:`, `ftp:`): correct a typo, open a real one yourself.

You may finish on exit 1 when only these lines remain, each named in the report with its reason:

- a link to a page that is not merged yet;
- a `failing` build;
- a `broken` link in `ai-stance.md`, which you do not edit;
- an `unchecked` link that you opened yourself and that your readers can open too;
- a repair that needs something only the user has, such as access to an account.

Repair every other line first, on pages you did not touch as well.

## What the checker cannot judge

- Whether the coverage PAGE shows data. It is built in the browser, and the server answers 200 for
  a page without data. Open it.
- Whether a link leads to the RIGHT page. It proves only that the target exists.
- Whether a `#section` exists on another site. Sections of this repo's own pages are checked.
- Links inside code (a block or inline), since they are usually examples, links inside HTML
  comments, and addresses written without `https://`: they are skipped. Open those that a reader is
  meant to follow.
