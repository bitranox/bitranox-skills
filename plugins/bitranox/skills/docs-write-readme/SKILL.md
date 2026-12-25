---
name: docs-write-readme
description: Use when a README (README.md), an INSTALL.md or installation guide, GitHub topics or badges need writing, shortening or repair - a badge or Codecov coverage page that shows "unknown", "no status", "not found" or an old figure, a README that opens with installation instead of why the program exists, a README grown long with option tables or API listings, a missing page for command-line parameters or the Python API, a repo description that is missing or wrong, a dead link in the docs, user documentation and a shipped skill that no longer match the program, or an ai-stance.md or ai-transparency.md page that is not linked or out of date.
---

# Write a README and check the documentation behind it

## Overview

A README answers one question fast: why would I want this? It says why the program exists, what it
does and what you can do with it, shows one quick start, and links to subpages for everything
else. The job ends only when the WHOLE documentation, the repo's shipped skill included, matches
the program.

Use the Read tool to load referenced files identified as relevant for full details.

| Topic                                                                                                                | File                           |
|----------------------------------------------------------------------------------------------------------------------|--------------------------------|
| Installation page: uv first, cooldown, Python, library use, binaries, packages, checksum, update, uninstall, Windows | references/install-page.md     |
| Badges: repair table, Codecov "unknown" or old figure, what the link checker cannot judge                            | references/badges.md           |
| AI pages: `ai-stance.md` never edited, `ai-transparency.md` per project, review by hand, end-to-end tests            | references/ai-pages.md         |
| Licences: third-party parts we ship, licences of dependencies, GPL, no licence, notices in a binary                  | references/licences.md         |
| Explore the code: GitDiagram, DeepWiki link and badge, first indexing, "Not Indexed", a wrong arrow                  | references/explore-the-code.md |
| The repo ships a Claude Code skill: is it in the public catalogue, new row, wrong row, pull request                  | references/skill-catalogue.md  |

## Must-hold rules

1. **Why comes first.** Directly under the badges, before any install line.
2. **Short.** A README holds the most important facts only. Option tables, exit codes, API
   listings, configuration keys and installation variants go to subpages. When you shorten an
   existing README, map each old section to its new page first, so nothing is lost.
3. **The Python package is installed with uv only**, with a cooldown and uv's own Python in the
   highest version `pyproject.toml` declares, after installing or updating uv (which version
   that is, and when to ask: "Quick start install line"). No pip, no pipx, no Poetry, also where the
   old page had them.
4. **Programs shipped as files get their own instructions:** every binary, compiled or packed
   program a release carries is described on the installation page.
5. **Badges stay.** Repair a broken badge; never remove it, and never hide it until it works.
   A badge that works keeps its URL.
6. **Look at what a badge shows, not at its HTTP status.** A broken badge answers 200 with the
   text "unknown". Each badge's link target must show the data too.
7. **Never write a claim you did not check** against the program: run it, read the code, or leave
   the claim out and say so in your report.
8. **`ai-stance.md` is never edited**, not even to repair a link the checker calls `broken`: it is
   one text for all repositories of its owner. Report what is wrong with it.
9. **`ai-transparency.md` is updated in every README job** and describes this project, with
   the review by hand and the end-to-end tests. Check every statement on it for correctness and
   the page for completeness: Python versions, tests, CI, decisions. Read references/ai-pages.md
   first: it names the source for each statement and says when one stays out.
10. **Nothing we ship lacks its licence.** The License section names our own licence and every
    third-party part in the repo, the package or a release file, and each part's licence text
    travels with it. In every README job, also check the licences of the modules the program uses.
    Copyleft, a limit on use, or no licence: the user decides. Read references/licences.md first.
11. **A shipped Claude Code skill can be found.** The README gets the "Claude Code skill" section
    when it lacks it, the repo has its topics, and every README job of a public repo looks it up in
    the public catalogue. Read references/skill-catalogue.md first. Fork, push or post nothing there
    before the user said yes to the shown text, also after "register it".

## Steps

1. **Read the program.** Its `--help` and that of every subcommand, its public exports,
   `pyproject.toml` (name, scripts, declared Python versions), the latest release and its assets
   (`gh release view --json tagName,assets`), the shipped skill, and the existing docs.
2. **Write the README** in the order below.
3. **Write the subpages.** Keep the file names a repo already has; for a new page use these:

   | Page                    | File                 | Write it when                                                     |
   |-------------------------|----------------------|-------------------------------------------------------------------|
   | Installation            | `INSTALL.md`         | always, when there is something to install                        |
   | Command-line parameters | `docs/usage.md`      | the program has a command line                                    |
   | Python API              | `docs/library.md`    | the package has a public API meant to be imported                 |
   | Configuration           | `CONFIG.md`          | the program reads a configuration file                            |
   | AI transparency         | `ai-transparency.md` | see references/ai-pages.md                                        |
   | AI stance               | `ai-stance.md`       | never written or edited; when missing, see references/ai-pages.md |

   The command-line page covers every command, option, default, environment variable and exit
   code. The API page covers every public name with signature, return value, exceptions and one
   example that runs.
4. **Set the description and the topics** on GitHub (section below), and look a shipped skill up in
   the catalogue (rule 11).
5. **Check every badge and link** with the bundled checker (section below) and repair what it
   finds.
6. **Check the whole documentation** (section below).
7. **Report** what you changed, what you checked and how, and what is still open.

## README order

````markdown
# <name>

<badges, and in a public repo with a DeepWiki wiki as the last one:>
[![Ask DeepWiki](https://img.shields.io/badge/Ask-DeepWiki-blue.svg)](https://deepwiki.com/OWNER/REPO)

<Why: 1-2 short paragraphs. The problem the reader has, then what the program does about it.>

## What you can use it for

- <one concrete use per bullet, with a link to the subpage that shows it>

## What it does

<the main abilities and the limits a reader must know before trying it>

## Quick start

<the install line, one command, and the output it prints>

## Claude Code skill

<only when the repo ships one: what the skill is for, and the two lines
/plugin marketplace add OWNER/REPO
/plugin install PLUGIN@MARKETPLACE>

## Documentation

- [Installation](https://github.com/OWNER/REPO/blob/main/INSTALL.md)
- [Command line](https://github.com/OWNER/REPO/blob/main/docs/usage.md)
- [Python API](https://github.com/OWNER/REPO/blob/main/docs/library.md)
- [Configuration](https://github.com/OWNER/REPO/blob/main/CONFIG.md)
- [AI stance](https://github.com/OWNER/REPO/blob/main/ai-stance.md)
- [AI transparency](https://github.com/OWNER/REPO/blob/main/ai-transparency.md)

Explore the code: [architecture diagram](https://gitdiagram.com/OWNER/REPO) (GitDiagram),
[ask questions about it](https://deepwiki.com/OWNER/REPO) (DeepWiki). Both are made by AI of third
parties and may contain errors.

## License

<our own licence in one sentence, with a link to LICENSE; then one sentence for each third-party part
we ship: name, author, licence, unmodified or what changed, link to its licence text>
````

- **Start with the reader's problem**, not with "X is a Python library that ...".

  Bad: "`disk-report` is a modern, powerful CLI built on rich-click."

  Good: "A disk fills up over months, and when it is full nobody knows what grew. `disk-report`
  records the size of every folder once a day and shows which ones grew since last week."
- **Absolute GitHub links everywhere** in the README, the LICENSE badge included. PyPI shows the
  same README and does not resolve relative links. Put the repo's own default branch in them.
  Links from one subpage to another may stay relative.
- **Run the quick start as written** in an empty directory and paste the real output. When you
  cannot run it, show the command without output and say so in the report; never invent output.
  Prefer a command that needs no input file. When every useful one needs one, let the quick start
  create a small sample first, so the reader can paste the whole block.
- A skill is shipped when it is in `skills/*/SKILL.md`. One in `.claude/skills/` serves the repo's
  own developers: no section, no topic, no catalogue.
- PLUGIN and MARKETPLACE are the `name` fields of `.claude-plugin/plugin.json` and
  `.claude-plugin/marketplace.json`. A repo with a `SKILL.md` but without those files cannot be
  installed that way: leave the section out and report it.
- The documentation list names the pages the repo has, in this order: the user pages, further
  pages such as the changelog, the two AI pages, and the contributor pages (`CONTRIBUTING.md`,
  `DEVELOPMENT.md`) last. Never leave out an AI page the repo has; what to do when one is missing
  is in references/ai-pages.md. Link no page that does not exist.
- **"Explore the code" and the DeepWiki badge are for a public repo only.** Name a service only when
  you saw its page showing this repo's content in a browser; without a browser, add neither. Keep a
  DeepWiki badge that is already there while its wiki is missing. Read
  references/explore-the-code.md before you write either.
- A repo without a Python package (a skill, a browser add-on, a snippet collection) keeps the same
  order; its quick start is its own real install step instead of uv.
- Never write the current version number into prose, commands or file names; it is wrong after the
  next release. Read it at run time.

## Quick start install line

```bash
uv tool install --managed-python --python PYVER --exclude-newer "7 days" --exclude-newer-package "NAME=false" NAME
```

One line, because a line break with `\` does not work in PowerShell.

`--exclude-newer "7 days"` is the cooldown: releases younger than a week are skipped, so a
hijacked dependency that is pulled within that time never arrives.
`--exclude-newer-package "NAME=false"` exempts the project's own package. Repeat the option for
every dependency from the same owner, also one that comes in through another dependency: NAME's
version floors can name a release younger than a week, and uv then installs an OLDER NAME without
an error. Explain the cooldown in one sentence in the README and link the installation page for the
rest. README and installation page carry exactly the same install line.

**Python versions come from `pyproject.toml`, never from memory.** The declared versions are its
`Programming Language :: Python :: X.Y` classifiers. The docs name exactly these, so a sentence
such as "Python 3.8 or newer" is replaced by them, and PYVER is the highest of them (3.13 is higher
than 3.9): `--managed-python --python PYVER` makes uv bring that Python itself. When there is no
such classifier, or `requires-python` excludes one of them, do not pick a version: tell the user
and ask.

Run the line yourself before you publish it, or name it in the report as not executed. Compare the
installed `--version` with the latest release: an older one means an exemption is missing. If the
line does not resolve or build on PYVER, stop and do not write another version on your own: tell the
user which package blocks it (uv's error names it) and ask.

## Description and topics

Derive both from what the program does for its user, not from how it is built.

- Description: one sentence, what it does, no marketing words.
- Topics: 8 to 20, lowercase with hyphens. The task, the thing it works on (device, protocol, file
  format), the platforms, `cli` or `python-library`, the language. Remove topics that are not true.
- **A repo that ships a skill has the topic `claude-code`**, and with a `.claude-plugin/plugin.json`
  also `claude-code-plugin`.
- Read the topics in every README job; `null` means none. GitHub takes 20 at most: in a full repo
  take one out for each one you add, in the same command. First an untrue one, then a repetition
  (`claude` beside `claude-code`), then the most general, never the task or the thing it works on.

```bash
gh repo edit OWNER/REPO --description "..." --add-topic TOPIC --remove-topic OLD
gh repo view OWNER/REPO --json description,repositoryTopics
```

Setting them changes the public page at once. When the user asked for the repo page, its
description or its topics, set them; otherwise show the text and ask first. Read both back
afterwards.

## Badge and link check

`<skill dir>` is this skill's base directory, printed when the skill loads.

```bash
uv run --script <skill dir>/scripts/check_links.py
```

Run it in the repo root: it reads every Markdown page below the folder it starts in, new files that
git does not track yet included. To check only some pages, name them as arguments.

It fetches every badge and every link a reader can click (not those inside code or HTML comments),
checks each `#section` in this repo's pages, reads the text a badge shows, asks Codecov which
branch it reports and how old the figure is, and prints one line per problem. Exit 0: no problem
found. Exit 1: at least one line to handle. Exit 2: it could not run, or found no link at all.

| Result      | Meaning                                    | Do                                   |
|-------------|--------------------------------------------|--------------------------------------|
| `broken`    | dead target, or a badge without data       | badge: badges.md; link: see below    |
| `relative`  | works on GitHub, dead on the PyPI page     | make it absolute                     |
| `failing`   | the badge works and reports a red build    | the badge is right: report the build |
| `stale`     | the coverage figure is older than the code | find the refused upload: badges.md   |
| `unchecked` | not proven either way, reason printed      | act on the reason, see below         |

A `broken` link that is no badge: point it at the page's new address. If the page is gone for good,
take the link out and keep the sentence only if it is still true without it.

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

An absolute link to a page you have just created is `broken` until that page is on the default
branch. Check that the file exists under that path in your working tree, and run the checker again
after the merge; until then name these links in the report.

Then open the coverage page itself in a browser: it is built by JavaScript, so no script sees
whether it shows a chart or "No coverage reports found". Without a browser, say in the report that
it was not looked at.

PyPI shows the README of the latest RELEASE, so a repaired README appears there only after the
next one: say so in the report. Before that release, build the package and check that PyPI can
render it, in an empty temporary folder DIR:
`uv build --out-dir DIR && uvx twine check --strict DIR/*`.

## Check the whole documentation

Do this after every README job, a small repair included. Check in both directions: everything the
program has is documented, and everything documented exists.

| Compare                                              | With                                                                |
|------------------------------------------------------|---------------------------------------------------------------------|
| every command and option in `--help`, all levels     | the command-line page                                               |
| defaults, environment variables, exit codes          | the code; provoke each exit code you can                            |
| the public names (`__all__`) and their signatures    | the API page                                                        |
| every example in every page                          | its real output: run it                                             |
| the shipped skill (`skills/*/SKILL.md`)              | `--help`, the exports, and the pages                                |
| installation page                                    | Python classifiers, release assets, a real install                  |
| configuration page                                   | the default config file                                             |
| links between pages, text naming a page or a section | the files as they are now                                           |
| `ai-transparency.md`                                 | test files, test gate, CI workflow, Python classifiers, git history |
| the License section and the licence texts            | the files in the repo, the built package and the release files      |
| licences of the modules the program uses             | `uv.lock`, see references/licences.md                               |
| section, topics and catalogue row of a shipped skill | `skills/`, `.claude-plugin/`, references/skill-catalogue.md         |

Fix what is wrong in the same job, not as a follow-up. That includes the shipped skill: correct
every command, option and default in it that the program does not have. Load
`bitranox:meta-skill-writer` BEFORE you edit it: a skill has its own test and version rules. Two
things are only reported: `ai-stance.md` (rule 8), and the licence fields and build settings of
`pyproject.toml` (references/licences.md). When the program itself is wrong, do not bend the docs
around it: report the defect. A command you cannot run (it needs hardware, an account, another
operating system) is compared with the code and named in the report as not executed.

## Common mistakes

| Mistake                                                         | Instead                                               |
|-----------------------------------------------------------------|-------------------------------------------------------|
| Finding a percentage by searching the raw SVG for `%`           | Strip the tags first: colour gradients contain `100%` |
| "Has end-to-end tests" without naming a test file               | Name the files and when they run, or leave it out     |
| An HTML comment or TODO left in the README for the user to fill | Leave it out, and name it in the report               |

For prose, `bitranox:write-humanize-en` or `bitranox:write-humanize-de`; for architecture pages
`bitranox:docs-write-architecture`.
