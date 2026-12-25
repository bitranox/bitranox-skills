# The installation page

Part of `docs-write-readme`; the must-hold rules are in its SKILL.md. Replace NAME, OWNER and
REPO, keep only the sections that apply, and run every command you publish. PYVER is the highest
Python version the project's `pyproject.toml` declares (SKILL.md, "Quick start install line"), and
VERSIONS are all the versions it declares: "3.10 to 3.13", or "3.10, 3.12 and 3.13" when one
between them is missing.

The page texts below state how uv behaves; keep those sentences. Everything about the program
itself you check before you write it.

Order of the page: uv, the program, as a library, binaries and packages, update, uninstall.

## 1. Install or update uv

This section always comes first, because an old uv does not know the cooldown options. Name only
the systems the program runs on. When a release also carries a program as a file, say in one
sentence above this section that the file needs no uv, and link its section.

````markdown
## Install or update uv

Linux and macOS:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

You already have uv? Update it:

```bash
uv self update
```

If that answers "Self-update is only available for uv binaries installed via the standalone
installation scripts", a package manager installed uv: update it there, for example with
`brew upgrade uv` or `winget upgrade astral-sh.uv`.
````

## 2. The program

````markdown
## Install NAME

NAME runs on Python VERSIONS. You do not need to install Python yourself, uv brings PYVER along:

```bash
uv tool install --managed-python --python PYVER --exclude-newer "7 days" --exclude-newer-package "NAME=false" NAME
```

- `--managed-python --python PYVER`: uv downloads its own Python PYVER. The Python of your system is
  not used or changed.
- `--exclude-newer "7 days"`: a cooldown. Packages released in the last seven days are skipped, so a
  hijacked release that is pulled within that time never reaches you.
- `--exclude-newer-package "NAME=false"`: the cooldown applies to the dependencies, not to NAME itself.
  The other packages named this way come from the same author.

If the shell does not find the command afterwards, run `uv tool update-shell` and open a new shell.

Try it without installing:

```bash
uvx --managed-python --python PYVER --exclude-newer "7 days" --exclude-newer-package "NAME=false" NAME --help
```
````

- When the PyPI package and the command have different names, `uv tool install` takes the PACKAGE
  name and `uvx` needs `--from PACKAGE COMMAND`.
- Add `--compile-bytecode` when readers run the tool, or even one of its subcommands, with `sudo`:
  without it root leaves files in the tool's folder that the user cannot update or delete. Say why
  on the page. Leave it out when nothing needs `sudo`. Plain `sudo NAME` often does not find a tool
  uv installed: write `sudo "$(command -v NAME)" ...`.
- Repeat `--exclude-newer-package` for every dependency from the same owner, in the `uvx` line too.
  Without that, uv installs an older NAME and reports no error. Drop the sentence about the other
  packages when NAME is the only one.
- Write every uv command on one line, also when it is long: a line break with `\` does not work in
  PowerShell.
- Test it in throwaway folders:
  `UV_TOOL_DIR=$(mktemp -d) UV_TOOL_BIN_DIR=$(mktemp -d) uv tool install ...`, then run the
  program and compare its `--version` with the latest release.

## 3. As a library

A library is a dependency of the reader's project, so the cooldown belongs in that project's
`pyproject.toml`; given only to `uv add`, the next plain `uv add` drops it.

````markdown
## Use NAME as a library

NAME supports Python VERSIONS. A new project with uv's own Python PYVER:

```bash
uv init --managed-python --python PYVER myproject
```

Add the cooldown to its `pyproject.toml`:

```toml
[tool.uv]
exclude-newer = "7 days"
exclude-newer-package = { NAME = false }
python-preference = "only-managed"
```

Then, in the project folder:

```bash
uv add NAME
```

Update it with `uv lock --upgrade-package NAME` and `uv sync`, remove it with `uv remove NAME`.
````

List every dependency from the same owner in `exclude-newer-package` too, as in section 2:
`{ NAME = false, OTHER = false }`.

## 4. Binaries and packages

Write this section when the latest release carries a program as a file: a binary, an `.exe`, a
`.deb`, an installer, a packed script, an add-on `.zip`. Read the list from the release, never
from memory:

```bash
gh release view --repo OWNER/REPO --json tagName,assets --jq '.tagName, .assets[].name'
```

For EVERY such file say who it is for (operating system, processor, and on Linux the oldest
glibc), what must already be installed (often nothing, not even Python; test it on a machine
without it, or say nothing), how to verify it, how to install, update and remove it.

A compiled or packed program contains its modules, so their licence notices travel with the
download: check that with references/licences.md, section 4.

The oldest glibc a Linux binary runs on is in its file name, in the release workflow's build
image, or in the highest version this prints:
`objdump -T FILE | grep -o 'GLIBC_[0-9.]*' | sort -uV | tail -1`. For a self-extracting binary
that prints only the starter's need, so trust the build image. The reader finds their own with
`ldd --version`. When none of the three tells you, leave the line out and report it.

Linux binary. The tag is looked up, so the text does not age. The parentheses keep a failed step
from closing the reader's terminal:

```bash
(
set -e
repo=OWNER/REPO
tag=$(curl -fsSLo /dev/null -w '%{url_effective}' "https://github.com/$repo/releases/latest")
tag=${tag##*/}
file="NAME-${tag#v}-linux-x86_64-glibc2.28"
curl -fLO --no-progress-meter "https://github.com/$repo/releases/download/$tag/$file"
curl -fLO --no-progress-meter "https://github.com/$repo/releases/download/$tag/SHA256SUMS"
awk -v f="$file" '$2 == f || $2 == "*" f' SHA256SUMS | sha256sum --check - || exit 1
mkdir -p ~/.local/bin
install -m 755 "$file" ~/.local/bin/NAME
)
```

Windows program:

```powershell
& {
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$release = Invoke-RestMethod "https://api.github.com/repos/OWNER/REPO/releases/latest"
$exe = $release.assets | Where-Object name -Like "*-windows-x86_64.exe"
$sums = $release.assets | Where-Object name -EQ "SHA256SUMS"
Invoke-WebRequest $exe.browser_download_url -OutFile $exe.name -UseBasicParsing
Invoke-WebRequest $sums.browser_download_url -OutFile SHA256SUMS -UseBasicParsing
$line = Get-Content SHA256SUMS | Where-Object { ($_ -split "\s+\*?", 2)[1] -eq $exe.name }
$expected = ($line -split "\s+")[0]
if ((Get-FileHash $exe.name -Algorithm SHA256).Hash -ne $expected) { throw "Checksum mismatch: delete $($exe.name)" }
New-Item -ItemType Directory -Force "$HOME\.local\bin" | Out-Null
Move-Item -Force $exe.name "$HOME\.local\bin\NAME.exe"
}
```

- Keep `& { }` in PowerShell: pasted without it, the lines after a failed check still run. Keep the
  `$ProgressPreference` line too: Windows PowerShell 5.1 can take minutes for the same download
  while it draws its progress bar.
- Both blocks stop before installing when the checksum differs or the list does not hold the file.
  Do not shorten the check to `sha256sum --check --ignore-missing`: it reports success for a file
  the list does not hold, as soon as another file from the list lies in the folder.
- Both put the program where uv puts its own. When the shell does not find it:
  `uv tool update-shell`, or without uv, add the folder to `PATH` by hand.
- Tell the reader to pick one way, uv or the binary: with the binary in that folder,
  `uv tool install` stops with "Executable already exists". Delete the binary first to change over.
- Adapt the file names (`-linux-x86_64-glibc2.28`, `*-windows-x86_64.exe`) to the real asset
  names, and run the block against the real release with `HOME` set to an empty temporary folder.
- A checksum proves the download is complete and equals the released file. It does not prove who
  made it. Say so, and mention a signature or attestation only when the release has one.
- An unsigned `.exe` started from the Explorer can trigger a SmartScreen warning ("Windows
  protected your PC"): name it, and say that "More info" shows the button to run it anyway.
- Debian package: `sudo apt install ./FILE.deb` (the `./` is required), or the project's apt
  repository when it has one, since that also brings updates.
- Browser or mail add-on: the store page first, then "install from file" with the `.zip` or
  `.xpi`.
- A release without checksums: leave the check out and report it as a gap in the release.

## 5. Update and uninstall

````markdown
## Update

```bash
uv tool upgrade NAME
```

The Python version and the cooldown you installed with are kept.

## Uninstall

```bash
uv tool uninstall NAME
```
````

For binaries: download again and replace the file; delete it to remove. Name the configuration and
data folders the program leaves behind.
