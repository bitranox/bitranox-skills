# A shipped Claude Code skill: the public catalogue

Detail page of `docs-write-readme`, for rule 11 of its SKILL.md. The README section and the topics
of a shipped skill are in SKILL.md; this page lists the repo in the catalogue
`rohitg00/awesome-claude-code-toolkit`, a README.md with one table row per project.

Looking up is part of every README job of a public repo whose skill installs as a plugin. A private
repo, and a skill that cannot be installed as a plugin, are not listed: say so in the report.
Everything that others can see there, the fork included, waits for the user's yes (section 4).

## 1. Look the repo up

```bash
CAT=rohitg00/awesome-claude-code-toolkit
gh repo view OWNER/REPO --json isPrivate,nameWithOwner,licenseInfo
gh api repos/$CAT/contents/README.md -H "Accept: application/vnd.github.raw" | grep -niE 'github\.com/OWNER/|PLUGIN@MARKETPLACE'
gh pr list -R $CAT --state all --limit 200 --author @me --json number,state,title,url
gh pr list -R $CAT --state all --limit 200 --search 'OWNER/REPO' --json number,state,title,author,url
```

- **Listed means a row of its own:** the link in the row's FIRST cell leads to this repo. A hit in
  the description of another project's row, or a longer name that begins with REPO, is no listing.
- The first `grep` shows every row of OWNER, so it also finds one under a former name. Resolve the
  names you do not know: `gh api repos/OWNER/NAME --jq .full_name` prints the present name of a
  renamed repo. A repo that had another owner before: search for that one too.
- A pull request found by search can merely mention the repo: read its title and its diff. One that
  somebody else opened for this repo counts as well.

## 2. What to do

- **A pull request for this repo is open, for a new row or a correction:** open no second one. Read
  its comments and tell the user what it waits for.
- **Its row is right:** do nothing; the report says "listed".
- **Its row is wrong** (old name, dead link, wrong install lines, untrue description or licence):
  propose a pull request that corrects this row. Never add a second row, and leave the count as it
  is.
- **No row, and the last pull request was closed without a merge:** tell the user the reason given
  there. When it can be cured, propose the cure and then a new pull request that names the old one.
- **No row and no pull request:** say so in the report and propose a row, also when nobody asked for
  one: sections 3 and 4.

A row that only lacks the author's name, or stands among projects with more or fewer stars than it
has now, is right: mention it in the report, open nothing.

## 3. Before you propose a row

All of this must be true on the repo's default branch, because the reviewers read it there:

- the README has its "Claude Code skill" section, and README and installation page are in order. A
  repair that is not merged yet comes first: propose the row after the merge;
- both install lines work. Try them away from your own setup, in an empty temporary folder DIR:

  ```bash
  (export CLAUDE_CONFIG_DIR=DIR
   claude plugin marketplace add OWNER/REPO &&
   claude plugin install PLUGIN@MARKETPLACE &&
   claude plugin details PLUGIN@MARKETPLACE)
  ```

  The last command must name the skill. Your own access can hide that a repo is private, so
  `isPrivate` from section 1 has to be `false`;
- the description claims nothing you did not check, and says what has not been tested.

Then read the catalogue's CONTRIBUTING.md and the reasons in its pull requests closed last. They
decide over this page. **Its reviewers refuse projects whose files pipe a download into a shell**,
and have named uv's own installer line for it, though they also merged projects that have it. Our
installation page needs that line, so it stays: tell the user about the risk when you ask. When
CONTRIBUTING.md forbids such a line outright, say that the row will be refused, and let the user
decide whether to propose it.

## 4. Propose it, one repo per pull request

**Several repos in one pull request are refused.** For each repo prepare one row and one pull
request.

- Take section, columns and order from the file as it is today. A skill goes into "Community
  Skills":

  ```markdown
  | [SKILL](https://github.com/OWNER/REPO) | `/plugin marketplace add OWNER/REPO` then `/plugin install PLUGIN@MARKETPLACE` | <what it does for its user, what it needs, what is untested>. By [AUTHOR](https://github.com/OWNER). LICENCE |
  ```

  SKILL is the `name` in its SKILL.md, AUTHOR the owner's GitHub login.
- The rows are ordered by stars: put yours below the last one that has as many stars as your repo or
  more, and above the entries without a GitHub repo.
- The table of contents has the number of rows behind the section's name. Count them and write the
  number that is right with yours in it. When the old number was wrong, say so in the text.
- The title is "Add SKILL to Community Skills". The text says: one row added and the count raised,
  what the skill does, the two install lines, what is untested, the licence, and that the user is
  the author (only when that is true). Name the user's other open pull requests there: they change
  the same number, so the later one needs a rebase.
- Add no footer or remark about the tool that wrote the row, the commit or the text: the catalogue
  wants no generated attribution.

**Show the user the row, its place, the title and the text, and ask. This holds also when they said
"register it", because they have not seen the words that will stand under their name.** Fork, push
and open only after the yes; every later comment or change there is shown first as well.

Change the file with a small script, never with an editor or a hook that formats tables. `git diff`
must show the new row and the changed count, nothing else. Report the address of the pull request as
"proposed"; the repo is listed when the row is on the catalogue's default branch. Read the comments
of the review programs after some minutes and tell the user what they ask for.
