# The two AI pages

Detail page of `docs-write-readme`. A repository carries two pages about the use of AI, and the
README's documentation list links each one that exists. "Owned by `bitranox`" on this page means
the account `bitranox` and the organisations of the same owner; when you cannot tell, ask.

| Page                 | Says                                        | In a README job                       |
|----------------------|---------------------------------------------|---------------------------------------|
| `ai-stance.md`       | the owner's general position on AI          | leave it exactly as it is             |
| `ai-transparency.md` | how AI was used in THIS project, and checks | bring it up to date, for this project |

## `ai-stance.md`: never edit it

It is one text, the same in every repository of its owner, so an edit in one repository makes the
copies differ. Do not change a word, a link or the formatting, also when the link checker calls a
link in it `broken`, a sentence reads badly or the user asked for "all pages". Put what you noticed
in the report; the owner decides about the text for all repositories at once.

When the file is missing in a repository owned by `bitranox`, copy it byte for byte:

```bash
curl -fsSL -o ai-stance.md https://raw.githubusercontent.com/bitranox/bitranox_template_py_cli/master/ai-stance.md
```

When the repository has a different version of the text, leave that version and report it. For
another owner's repository without the page, do not write one and do not copy this one: say in the
report that it is missing. The README links no page that is missing.

## `ai-transparency.md`: update it in every README job

The page is about one project, so a text taken over from another project is wrong until every
sentence is checked. When it is missing in a repository owned by `bitranox`, write it with the
sections below; for another owner, report that it is missing and offer to write it. An existing page
keeps its own structure: add what is missing from the list and correct the rest.

1. **Who answers for the project:** its owner, by name or handle.
2. **The human's work:** the problem, and the decisions a person made. Name a decision only when a
   commit, an issue, a changelog entry, the design documents or the owner says so. Add the decisions
   since the page was last touched (`git log -1 --format=%cs -- ai-transparency.md`, then the
   changelog from that date). A decision that is already on the page and that only the code supports
   stays: correct it to what the code does and ask the owner about it in the report.
3. **Where AI was used** in this project. Do not point out that the commits have no AI co-author
   line, and remove such a remark from an existing page.
4. **What has been checked:** the checks as they run now, see below.
5. **Checking it yourself:** links to the source, the tests and the documents a reader can open.
6. **License.** It agrees with the README's License section, see references/licences.md.

### Check every statement, in both directions

**Correct:** go through the page sentence by sentence, the ones you did not change included, and
compare each with its source in the repository. Fix or remove what does not match.

| Statement on the page                             | Source                                                           |
|---------------------------------------------------|------------------------------------------------------------------|
| Python versions the project supports              | the classifiers in `pyproject.toml`                              |
| what CI runs, when, on which systems and versions | every file in `.github/workflows/`, its matrix and its triggers  |
| tools of the test gate                            | the gate's own command and its configuration                     |
| test files and what they do                       | the files: open each one, read its tests, fixtures and skips     |
| "every", "all", "no", "only", "always"            | the complete list, such as `--help` of every command             |
| decisions and features                            | changelog, design documents, and the code as it is now           |
| links                                             | the files they name                                              |

A sentence about what CI runs follows the workflow, not the classifiers, where the two differ. When
a test or a check has an exception, the page names it: "restores the configuration" is wrong when
one value is left changed.

**Complete:** then go the other way. Every workflow, every check of the test gate and of CI, every
end-to-end test file with each thing it covers, and every decision in the changelog is on the page,
or you can say why it does not belong there. A dependency update or a small fix does not.

In the report, name each statement you corrected, added or removed, with its source. "Checked, all
correct" without the sources is not a result. The review by hand is the one statement with no source
in the repository, see below.

### Review by hand and end-to-end tests

Both statements belong in `ai-transparency.md`, each only when its own evidence is there:

- **Review by hand is the owner's own statement.** The repository cannot prove it. For repositories
  owned by `bitranox` the owner has made it: all code is always reviewed by hand. Write that, and do
  not make it stronger ("every line", "by two people"). For another owner, write it only when that
  owner tells you so. Until they answer, add no such sentence, leave an existing one as it is, and
  name the open question in the report.
- **End-to-end tests can be checked, so check them.** Name the test files, what they run against (a
  real device, a real server, the installed program), and when they run: in the test gate, in CI, or
  only on request. Leave out when they last ran: that is wrong after the next run. Never write that
  they run in CI or before a release unless the workflow or the release command starts them.

When a repository has no end-to-end tests, leave that statement out of the page, and remove it where
the page already makes it, also when the owner said that all code has them. Do not call other tests
end-to-end tests. Write nothing about it on
the page; tell the owner in the report, first line: "OWNER/REPO has no end-to-end tests, so the page
does not say it has."
