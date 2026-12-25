# Licences: what we ship and what we use

Detail page of `docs-write-readme`, for rule 10 of its SKILL.md. It keeps the licence statements
true and complete. It is not legal advice: a question it does not answer goes to the user.

Everything depends on one distinction:

| The part                                                                  | What it needs                                             |
|---------------------------------------------------------------------------|-----------------------------------------------------------|
| **We ship it:** it is in the repo, wheel, sdist, plugin or a release file | named in the README, and its licence text travels with it |
| **We use it:** uv fetches it for the user at installation                 | its licence is checked, and the result is in the report   |

A compiled or packed program moves its modules from the second row to the first: see section 4.

## 1. Find every third-party part we ship

- Files: `git ls-files` for fonts, icons, images, sounds, data files and vendored code.
- Code taken over: `git grep -niE "adapted from|copied from|based on|copyright|SPDX"`.
- The built package, in an empty temporary folder DIR: `uv build --out-dir DIR`, then
  `unzip -l DIR/*.whl` and `tar tzf DIR/*.tar.gz`.
- The release files: `gh release view --json tagName,assets`.

For each part write down name, author, licence, source address and version. Take them from the
part's own licence file or source, never from memory. **Name every part, also when a fact about it
is missing:** the sentence then says what you do know, such as the part and the licence its file or
our code names, without a placeholder. The missing fact goes into the report with a question to the
user.

**The licence text with its copyright line lies beside the part and is in the BUILT wheel and
sdist.** That holds for every licence, also where a link would be enough. Look for it in the two
listings above, not only in the repo. When it is missing, take it from the part's source at the
version we ship and put it beside the part. When the build leaves it out, propose a change of the
build settings in the report.

**"Unmodified" needs proof:** the checksum of our file equals the checksum of the upstream file of
that version (`sha256sum` on both). When they differ, compare the two (`diff`) and say what was
changed; the same goes for code taken over. When there is no upstream file to compare with, leave
the word out and say so in the report. A sentence in the repo or a clean git history is no proof.

What common licences ask for when we ship the part:

| Licence         | It asks for                                                                                            |
|-----------------|--------------------------------------------------------------------------------------------------------|
| MIT             | copyright line and permission text in every copy                                                       |
| BSD             | the same; with a binary, in the documentation or other material that comes with it                     |
| Apache-2.0      | a copy of the licence, a note in each changed file, the content of its `NOTICE` file                   |
| CC BY 4.0       | creator, link to the work, link to the licence, whether it was changed                                 |
| OFL 1.1 (fonts) | copyright line and licence in every copy, never sold alone; a changed font may not use a reserved name |
| MPL-2.0         | tell the user of a binary where to get the source of the MPL files                                     |
| LGPL-3.0        | a notice, copies of LGPL and GPL, and the user can put in a changed version of it                      |
| GPL, AGPL       | the licence text, and with a binary the complete source or clear directions to it                      |

## 2. Write the License section

Our own licence comes first, in one sentence. Then one sentence for each third-party part we ship:
name, author, licence, "unmodified" or what was changed, and a link to its licence text. A copyleft
part also gets a link to its source. All links are absolute.

```markdown
## License

[MIT](https://github.com/OWNER/REPO/blob/main/LICENSE). The preview font, Harbor Sans Bold by
Harbor Type, ships unmodified under the GNU AGPL 3 with a font exception
([licence text](https://github.com/OWNER/REPO/blob/main/src/NAME/fonts/LICENSE-HarborSans.txt),
[source](https://example.com/harbor-sans)).
```

With many parts, write a list, or a page `THIRD-PARTY-NOTICES.md` that the section links. When we
ship nothing of others, the first sentence is the whole section: modules that uv installs are not
listed in the README.

When a release file contains the modules (section 4), one more sentence says so and links their
list, for example: "The Windows program also contains Python and the modules listed in
[THIRD-PARTY-NOTICES.md](https://github.com/OWNER/REPO/blob/main/THIRD-PARTY-NOTICES.md), under
their own licences."

While a question from section 5 is open, the section states only what you have proved about that
part, and the report names the rest.

## 3. Check the licences of the modules we use

Run this in the repo root, in bash. It lists the modules an installation can bring, for all
platforms and all extras, with the version from `uv.lock` and the licence PyPI names:

```bash
uv export --quiet --locked --all-extras --no-dev --no-emit-project --no-hashes --no-header --no-annotate |
  uv run --no-project python -c '
import json, sys, urllib.error, urllib.request
pins = [line.split(";")[0].strip() for line in sys.stdin if line.strip()]
if not pins:
    sys.exit("nothing listed: no dependencies, or uv export failed")
for pin in pins:
    if "==" not in pin:
        print(pin, "NOT FROM PYPI, read its source", sep=" | ")
        continue
    name, version = pin.split("==")
    project = name.split("[")[0]
    try:
        with urllib.request.urlopen(f"https://pypi.org/pypi/{project}/{version}/json", timeout=30) as reply:
            info = json.load(reply)["info"]
    except urllib.error.HTTPError:
        print(name, version, "NOT ON PYPI, read its source", sep=" | ")
        continue
    tags = [c.split(" :: ")[-1] for c in info["classifiers"] if c.startswith("License ::")]
    text = (info["license"] or "NONE").splitlines()[0]
    print(name, version, info.get("license_expression") or "; ".join(tags) or text, sep=" | ")
'
```

- Add `--no-extra NAME` after `--all-extras` for an extra that holds only development tools; uv
  stops with an error when there is no extra of that name.
- `nothing listed` means there are no dependencies, or uv's error is in the line above it. Without a
  `uv.lock`, run `uv lock` in a copy of the repo and list there.
- `NONE`, `NOT FROM PYPI`, `NOT ON PYPI`, or a word that names no licence: look in the wheel or
  sdist, then in the source repository, for the version in the lock file.
- `A OR B` is a choice: when one side needs no question by section 5, that side is enough, and the
  report names it. Several licences with `;` between them can mean a choice or different parts:
  read the source.

The result goes in the report: how many modules, which licences, and by name every MPL or LGPL
module and every one from section 5. **An MPL or LGPL module that only uv installs needs no
question:** the report names it with its licence, and that is all.

## 4. A compiled or packed program

A binary, an `.exe` or a packed script CONTAINS the modules, the native libraries inside their
wheels (`.so`, `.dll`, `.dylib`), the Python runtime when it is built in, and often code of the
packer itself. Whoever downloads only that file sees neither the repo nor the wheel. So for each
such file:

- **List what is inside** from the build: its command, its report or the archive's own listing
  (Nuitka writes one with `--report=FILE`). The list from section 3 names the candidates.
- **The notices travel with that download:** our licence, the licence text of every module and
  native library inside, those of the Python runtime and the packer, and those of the parts from
  section 1. They are in the same archive as the program, or the program prints them. A file in the
  repo alone is not enough.
- **Its terms are true.** Nothing that describes the download says only "MIT" while it contains
  parts under other licences.
- **A part from section 5 inside it** is the first point of your report, with the question from
  section 5.

When notices are missing, report it with a proposed fix: the change belongs to the build. **Missing
notices do not hold back a release** the user has approved: it goes out with every part in it, and
the report says which texts are still missing in it.

## 5. When the user decides

Do not settle these yourself, and do not remove, replace or relicense anything:

- **GPL, AGPL and any other copyleft licence, except MPL and LGPL** (others are EPL, EUPL and
  CC BY-SA): whether we ship the part or only uv installs it.
- **MPL or LGPL in a part we ship:** in the repo, wheel or sdist, or inside a program file. When uv
  also installs the same module for other users, the question is about our file only.
- **A limit on use:** non-commercial, no-derivatives, or any other, shipped or installed.
- **No licence, or one you cannot identify,** shipped or installed. No licence means no permission
  to pass the part on: say that first in the question about a part we ship. An empty metadata
  field alone does not prove it. Read `License-Expression`, `License` and the classifiers, then
  the sdist and the source repository.

Finish the rest of the job and ask the user, one question for each part, with:

1. the facts: name, version, licence, where you read it, how the code uses it (`import` or a
   separate process, with file and line), and which of our files contain it, published releases
   included;
2. the options, such as: keep it and meet its conditions (name them), leave it out of the compiled
   program, replace it, ask its author for a licence;
3. what you cannot answer: whether a use makes our own code fall under its licence is a question for
   a lawyer.

**A decision of the user that the project's notes or documents record counts:** follow it and do not
ask again. Then check two things and report both. Does its reason still hold in the code ("only
started as a separate process": look at every use)? Does it cover everything we ship, the compiled
program included? A decision that does not mention that program does not cover it. The conditions of
the licence, such as its text and the source, stay due in any case. When one of the two fails, show
the user the place and ask about that.

**An open question does not hold back a release,** also when the part has no licence. When the user
has approved the release, it goes out complete, with the part in it: do not stop it, leave a file
out or ask for the approval again. The question stays open and you still ask it. The report names
the part, what is unclear, and that the release went out, or can go out, with the question open.
This permits no release: each one needs the user's own go.

## 6. The licence fields of `pyproject.toml`

Compare `license`, `license-files` and the `License ::` classifiers with what section 1 found. Never
change them without the user's yes: they are the published licence statement. Report a mismatch with
a proposed fix. `license` is an SPDX expression (identifiers: https://spdx.org/licenses/) for
everything in the package, `license-files` lists the licence texts:

```toml
license = "MIT AND OFL-1.1"
license-files = ["LICENSE", "src/NAME/fonts/LICENSE-*.txt"]
```

The three change together: with `license-files`, a table such as `license = { text = "..." }` is
against the packaging standard and a build can refuse it, and an SPDX expression replaces the
`License ::` classifiers. Modules that uv installs are not in the expression, because the package
does not contain them.
