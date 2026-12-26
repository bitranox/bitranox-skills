# When you review the change

Detail page of `docs-write-readme`, for a reviewer: reviewer 10 of `bitranox:coding-full-review`, or
anybody asked to check the documentation without changing it. You judge every page a person or an
agent reads to use the project, for what is wrong AND for what is missing, over the whole repo and
not only the files the range touches: a change that edits no page leaves silent every page it should
have changed, and a silent page says nothing false, so no other reviewer reports it. A wrong or
missing item the change did not cause is reported like any other; section 1 names the exception.

**You only report.** Where SKILL.md or another page of this skill says write, fix, set, add or ask,
you write a finding or an open question instead:

- no edit in the checkout;
- no `gh repo edit`, no `gh workflow run`, no fork, pull request, comment or DeepWiki form;
- what the skill would ask the user becomes an open question in your report.

Reading over the network is allowed: the badge checker, `gh ... view`, `gh api` without a method or
fields, PyPI, the catalogue.

## 1. Settle the scope first

Run this in the checkout, before you read a page:

```bash
git remote | while read -r r; do echo "$r $(git remote get-url "$r" | sed -E 's#//[^/@]*@#//#')"; done
git symbolic-ref --short refs/remotes/origin/HEAD
gh api user --jq .login
gh api user/memberships/orgs --jq '.[] | select(.role == "admin" and .state == "active") | .organization.login'
gh repo view OWNER/REPO --json nameWithOwner,visibility,isFork,parent
```

OWNER/REPO is the repo the change goes INTO: the one in the pull request's address, otherwise the
one of the remote the base branch comes from. Always name it, because without a name `gh` can answer
for the repo a fork came from. A remote that is not on github.com is one `gh` cannot answer for: do
not ask it about a GitHub repo of the same name. "Own" means that the owner in `nameWithOwner` is
the login or one of the organisations printed.

| Scope           | When                                                                       |
|-----------------|----------------------------------------------------------------------------|
| **own public**  | own, `visibility` is `PUBLIC`, `isFork` is false                           |
| **own private** | own, any other `visibility`, `isFork` is false                             |
| **not ours**    | everything else: another owner, any fork, no remote, or `gh` cannot answer |

A fork under the user's own account is not ours, and neither is a pull request to another project.
When the user said whose repo it is, that decides. When `gh api user` or `gh repo view` failed,
write "not ours, because <command> failed" and name the failure. A failed list of organisations
matters only when the owner is not the login. The scope is the first line of your report, with the
answers it rests on.

| Check                          | own public | own private | not ours                                        |
|--------------------------------|------------|-------------|-------------------------------------------------|
| section 2, steps 1 to 6        | whole repo | whole repo  | only what THIS change makes wrong or leaves out |
| section 2, licences            | yes        | yes         | only a part this change adds                    |
| section 3, badges to catalogue | yes        | no          | no                                              |

**In a repo that is not ours** the project's own conventions count: its page names, its table form,
its installer, its changelog style. Do not run the badge checker. A pip line, an old badge, missing
topics and the README's order or length appear nowhere in your report, not as a predating defect and
not as something left out. A link the change itself adds or breaks counts as made wrong by the
change. A page that was already false before the change is at most reported, in one line, marked as
predating. Write at the end: "Not ours: the README is not edited; what the change makes false in it
is for the user to raise with the maintainers."

## 2. Pages, completeness, correctness

1. **List the pages from the repo at HEAD, never from the diff.** From `git ls-files`: README,
   CHANGELOG, everything under `docs/`, every other tracked Markdown, reST or text page outside
   the tests, man pages, example and sample configs (`*.example`, `.env.example`, configs under
   `docs/` or `examples/`), and every `SKILL.md` with the files beside it (`references/`). Add
   the `--help` output of every command and subcommand, and the docstrings of every public name
   (a name callers outside its module use), changed or not. Add the human-readable text fields
   of the packaging metadata: the description, keywords and project URL labels in
   `pyproject.toml` (or `package.json`, `Cargo.toml`), each classifier that states a feature, the
   descriptions in `plugin.json` and `marketplace.json`, and any other text a package listing
   shows. Its technical fields (versions, build configuration, dependency pins) stay out: their
   own tools check them. Read every listed page; with none found, report the patterns searched
   and the count 0.
2. **List what the change does**, from the whole range including the stage 1 fix commits: each
   added or changed option, config key, default, exit code, refusal and its message, output
   field, file it reads or writes, public name, and rule (what is kept, cached, skipped,
   retried), one line each with file and line.
3. **Completeness: place each behaviour on every page that covers its kind.** A page that lists
   its siblings (the other options, keys or exit codes) and not it misses it; so does a CHANGELOG
   with no entry for it, and a `SKILL.md` page whose commands, examples or rules it changes. Quote
   the sibling line that shows the page covers that kind.
4. **Correctness: execute, do not read.** Run every example on the listed pages (command, config
   file, code snippet, docstring example, a claim about `--help`) against the code at HEAD, in a
   `mktemp -d` copy, and compare the output and exit code with what the page says. A wrong option
   or key name can be accepted and fall back to a default without a word, so compare the RESULT,
   not only that it ran. An example that writes to the home or config directory runs with
   `HOME` (and `XDG_CONFIG_HOME`, `APPDATA`) pointed into the temporary directory. One that needs
   a remote host or credentials, changes something over the network, or still writes outside the
   temporary directory, is listed as not run, with that reason. An install command never runs
   against the user's own tools: section 3 shows how to try a uv one, and any other goes into a
   virtual environment in the temporary directory. In a repo that is not ours, run the examples
   that use what the change touches.
5. **Each finding gives** file and line, what is wrong, a concrete input or sequence that shows it,
   what happens then, a rating, and whether a run confirmed it or only reading did. For a page that
   means: the page and line, the behaviour it misses or states wrongly, and as its evidence the
   command run with its output and exit code, or the code line, and whether the range caused it or
   it predates the range. The range caused it when the page was right at the base and the range's
   code made it wrong or incomplete, a page the range never touched included; it predates the range
   when the page was already wrong or missing at the base. Rate it on the Severity rubric
   (section "Severity rubric" of `reviewer-prompts.md`, in the `references/` of the skill
   `process-agents-subagent-driven-development`) by what a reader who follows the page then does,
   not by whether the page is silent or false: a silent page that leads its reader into the new
   refusal misleads like a wrong one. Its age does not lower the rating either: a page silent since
   before the change is rated by the same question, and marked as predating.
   A defect of the PROGRAM that you meet while running an example is reported too, marked as one.
6. **End with the counts:** pages listed and read, examples run, and examples not run with their
   reasons.

**Licences:** sections 1, 3 and 4 of references/licences.md, and the licence fields of section 6. A
shipped part whose licence text is missing from the built package is a finding. Each case of its
section 5 is an open question with the facts listed there. Neither holds back a release. Build and
list in the temporary copy.

## 3. The user's own public repos only

| Check                                                             | Where it is described                |
|-------------------------------------------------------------------|--------------------------------------|
| every badge and link, with the checker, run in the checkout       | SKILL.md, references/badges.md       |
| the install line, carried out as below, and the installation page | SKILL.md, references/install-page.md |
| the form of the README: why first, short, order, uv only          | SKILL.md                             |
| `ai-stance.md` linked, `ai-transparency.md` true and complete     | references/ai-pages.md               |
| description and topics                                            | SKILL.md                             |
| section and catalogue row of a shipped skill                      | references/skill-catalogue.md        |
| "Explore the code" and the DeepWiki badge                         | references/explore-the-code.md       |

- **The README's form is no finding but part of the notice** (section 4): one short line for each rule
  it breaks, however minor. A false sentence, a dead link or a wrong install line in the same README
  is a finding.
- The checker only reads, and it needs the checkout: in a copy `origin` is another address.
- Findings are: a badge without data, a dead link, a wrong install line, a false statement on
  `ai-transparency.md`.
- **For the user** is a section of your report, not a finding: topics and description with the text
  you propose, a badge that needs their account, a dead link in `ai-stance.md`, a missing AI page,
  the catalogue row, the DeepWiki indexing.

**Try the install line without touching the user's installed tool.** Give it its own directories,
and leave `uv self update` out:

```bash
T=$(mktemp -d)
(
  export HOME="$T" XDG_CONFIG_HOME="$T/config" XDG_DATA_HOME="$T/data" UV_CACHE_DIR="$T/cache"
  export UV_TOOL_DIR="$T/tools" UV_TOOL_BIN_DIR="$T/bin"
  export UV_PYTHON_INSTALL_DIR="$T/python" UV_PYTHON_BIN_DIR="$T/bin"
  <the install line>
)
"$T/bin/NAME" --version
```

It installs the published release, not HEAD: compare its version with the latest release, and test
the pages against HEAD. A line that names a package PyPI does not have is a finding.

## 4. The report

In this order: the scope with its answers; the documentation notice; the findings; "For the user"; the
open questions; the counts of section 2, step 6, with the badges and links checked; what you could
not check and why.

**The documentation notice** is for the user's own repos, public and private. When the README or
another page needs rework, it says so in its first line, then names in one short line each what is
wrong: each rule the README's form breaks (own public only), each missing page, each defect that
predates the change. It ends with the recommendation of a job with `docs-write-readme`, which the user
starts. When nothing is wrong, it is one line: "README and documentation checked, no rework needed."
In a repo that is not ours leave it out.
