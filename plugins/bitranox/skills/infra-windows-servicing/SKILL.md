---
name: infra-windows-servicing
description: Use when a Windows machine will not install a cumulative update, its component store is damaged, DISM or setup.exe fails with an opaque code (0x800F0915, 0xC1900200, 0xC190010E, 0xC1420127, 0x80070020), an in-place upgrade reverts itself on the apply reboot ("undoing changes", "Vorgenommene Aenderungen werden rueckgaengig gemacht"), a delete of Windows.old refuses with "Access is denied" / "Zugriff verweigert" despite takeown and icacls succeeding, a CBS log search returns nothing for an update that provably failed, a long servicing job looks hung, drive C will not extend after the disk was enlarged, reagentc /enable fails 1614, or an in-place repair upgrade is being planned or run.
---

# Windows servicing and repair: the traps

Repairing a Windows component store is not hard to execute - the commands are well known. It
is hard because several distinct failures all surface as **"Access is denied"**, a **quiet log**,
or a **clean health report**, so a competent operator confidently fixes the wrong thing. This
skill is the set of those false signals, each with the measurement behind it.

Assume you already know `DISM`, `takeown`, `icacls` and `setup.exe`. Read this for what they
do not tell you.

## The false signals

| Symptom                                         | The obvious reading               | What it usually is                                                                                          |
|-------------------------------------------------|-----------------------------------|-------------------------------------------------------------------------------------------------------------|
| Update fails, `ScanHealth` clean                | not corruption, so look elsewhere | **disk headroom** - a cumulative update needs far more free space than its own size                         |
| `CheckHealth` reads "repairable"                | the store is damaged              | **a stored flag, not a scan** - run `ScanHealth` first; it can find 0 corruption and clear it               |
| "Access is denied" on a delete                  | ACL or ownership                  | the **read-only attribute** - not a permission, so `takeown`/`icacls` cannot fix it                         |
| Permission command says success, op still fails | need a bigger permission pass     | the **diagnosis is wrong** - inspect the object                                                             |
| Access denied under a SYSTEM task               | not privileged enough             | **SYSTEM is a different principal** and often has less access than an admin                                 |
| `Install-WindowsUpdate` over ssh: `0x80070005`  | elevate the ssh session further   | **the update agent refuses the ssh session** - run the same script from a one-shot SYSTEM task              |
| Log silent for 40 minutes                       | hung, kill it                     | a **phase handover** - the next step writes to a different log                                              |
| Delete stopped with N dirs left                 | N separate failures               | **one blocker** - the walk abandoned at the first                                                           |
| Windows.old is 25 GB, deleting frees 11         | the delete was incomplete         | **hard links counted once each** - the byte total was never the reclaimable size                            |
| Upgrade reverts on reboot, down-level was `0x0` | the upgrade failed, retry it      | **the apply was cut off** - `0x0` says the down-level was fine, so check the reboot                         |
| Monitor reports an unknown build for hours      | the upgrade is stuck              | **the monitor was deleted** - it was staged under a path the upgrade replaces                               |
| `wmic` prints nothing at all                    | the machine has no such objects   | **`wmic` is removed in 25H2** - the error is on STDERR with exit 9009, so a stdout-only capture looks empty |
| A wrapper says the job wrote no verdict         | the job failed                    | **a failed READ of the log** - ask the guest, whose log may say success                                     |
| Strip pass "completed", 48 of 51 links removed  | 3 benign leftovers                | **the 3 the encoding mangled** - and those are the ones pointing out of the tree                            |
| Week-old failure, `CBS.log` grep finds nothing  | no evidence, so not the store     | **the live logs cover days** - the history is in `CbsPersist_*.cab`, unreadable by a grep                   |
| `0xC1900200` survives the MoSetup waiver        | the key did not take effect       | **several blocks at once** - and the key does not waive an ABSENT TPM                                       |
| KB "cannot install" via WU, WU logs clean       | the update service is broken      | **not offered** - a preview CU is never applied automatically, so nothing was attempted                     |
| DISM `0x80070228` blames an Unattend.xml ACL    | a permission fault                | **a second .msu beside the target** - `dism.log` holds the real error, a ModelCompDB.xml parse failure      |
| Live `/Capture-Image` fails `0x80070020`        | exclude that file and retry       | **a live volume** - each exclusion surfaces the next locked file; capture from a VSS shadow                 |
| Inventory after an upgrade finds tasks gone     | the upgrade lost them             | **the box has not settled** - minutes after the apply reboot the task API can return 0; require a control   |
| CU sweep on one error code calls a guest fine   | that guest is healthy             | **one defect, several codes** - an orphaned language pack fails `0x800736B3` or `0x80071A2D` by phase       |
| Repair upgrade finished cleanly                 | the machine is as it was          | **activation can be lost silently** - read `LicenseStatus` and `PartialProductKey` before and after         |
| Setup log: `KB<n>` changed to `Staged`          | that CU is installed, or pending  | **Staged is neither**, and the KB can be the servicing stack update - read its CBS identity                 |
| `DISM /Add-Package` hit the driver's ceiling    | the install failed                | **a slow guest class** - VBS+HVCI took 2.8x as long; read the exit code file and `UBR` first                |
| Guest still up 10 min after `shutdown /r`       | the reboot hung, stop the guest   | **the restart is HELD** while TiWorker finishes a staged package - time out from its CPU, not the request   |
| Remote cleanup script times out with no output  | the script crashed                | **an unbounded `Start-Service`** - BITS sat in StartPending 20 min after a CU; bound it, log each phase     |
| WUA install: `ResultCode 0`, hr 0, `0x80240016` | the install is broken, repair it  | **USO was installing at the same time** - `WU_E_INSTALL_NOT_ALLOWED`; retry the pass unchanged              |

## A clean health check does not mean an update will install

`ScanHealth` measures component-store INTEGRITY. Whether a given update can install is a
different question, and the two diverge in both directions. Check free space first: a
cumulative update needs room for the download, the expanded payload and the rollback copy, so
20-25 GB free is a reasonable floor.

**Order for "the update fails and rolls back", cheapest discriminator first:**

```powershell
Get-PSDrive C | Select-Object @{n='FreeGB';e={[math]::Round($_.Free/1GB,1)}}   # 1. headroom
Get-WinEvent -FilterHashtable @{LogName='Setup'} -MaxEvents 40                  # 2. the real code
Select-String 'C:\Windows\Logs\CBS\CBS.log' -Pattern 'Error|0x8' | Select-Object -Last 40
#    ^ live logs only: for anything older than a couple of days, expand the cabs first
DISM /Online /Cleanup-Image /ScanHealth /LogPath:C:\Temp\scan.log               # 3. ruling-OUT only
```

`0x80070070` / `ERROR_DISK_FULL` in those logs is the headroom fault. `ScanHealth` comes third
and only weakens or strengthens the corruption hypothesis - running it first is what leads to
treating a clean result as "not corruption, so look elsewhere" and missing the space.

This order is for an update that FAILED. An in-place upgrade whose down-level phase logged
`[Setup360Result]=[0x0]` and which then reverted on the reboot did not fail here, and none of
these three reads will show anything: see "An interrupted apply reverts the WHOLE upgrade".

Two distinct faults present identically as "the update fails and rolls back". Measured across a
17-machine fleet: two machines had a corrupt store, the rest simply had no room. A survey that
found the two corrupt ones was reported as the answer to "why won't the update install", and it
was true and off-target - the update had failed on healthy machines too.

Survey before repairing, though: it is the highest-value step on a fleet. It cut that job from
16 in-place upgrades to 2.

### The CBS log you can grep covers only a few days

`C:\Windows\Logs\CBS` keeps a couple of live `.log` files spanning a few days. Everything older is
rolled into `CbsPersist_<timestamp>.cab`, and a `.cab` is an ARCHIVE - `Select-String` cannot read
it. So on a machine whose update provably failed last week, a grep of the `.log` files returns
ZERO hits, which reads exactly like a clean store. Expand the cabs FIRST, then search:

```powershell
New-Item -ItemType Directory C:\cbs-extract -Force | Out-Null
Get-ChildItem C:\Windows\Logs\CBS -Filter *.cab | ForEach-Object {
    expand.exe -F:* $_.FullName C:\cbs-extract          # never into Out-Null - see below
}
Select-String C:\cbs-extract\* -Pattern 'failure source:|ERROR_'
```

**Never pipe `expand.exe` into `Out-Null`.** It then reports "extracted: 0 logs" and gives no reason
at all. Show its output and `$LASTEXITCODE`, and list a cab's contents with `expand -D <cab>` when it
extracts nothing - discarding the output of the very tool you are diagnosing is what makes the
failure unreadable.

The size gap is the tell that a zero-hit grep is a missed search rather than a clean store: a 138 MB
`CBS.log` inside a 1.4 GB `CBS` directory means the other 1.2 GB is history you have not read. How
far back the live logs reach is not a fixed number of days - it follows how much servicing traffic
the machine has generated - which is why the gap, and not a date arithmetic, is what tells you.

The broader pattern is deliberate: `failure source:|ERROR_` catches the SYMBOLIC names across the
whole expanded set, where `Error|0x8` on the live log is a numeric-code scan. If the expanded search
is also empty, the retained cabs do not reach back to the failure - CBS history for that date is
gone, and the `Setup` event log entry plus the Panther logs are all that is left of it.

Take the SYMBOLIC error name CBS prints beside the HRESULT rather than looking the number up: the
line reads `[HRESULT = 0x80071a2d - ERROR_TRANSACTION_NOT_ACTIVE]`, and the name is the part that
tells you what happened.

### A cumulative update Windows Update will not offer

A "cannot install KB<n>" report with a CLEAN `Microsoft-Windows-WindowsUpdateClient/Operational`
and `Setup` log means nothing was ATTEMPTED, not that the update service is broken, so resetting
`SoftwareDistribution` fixes nothing. Check the update's class first: an optional (preview)
cumulative update is never applied automatically, and a scan that does not surface it reports
nothing to do. Read the build from the registry `UBR` (hex, see "Monitoring"), never from
`Get-HotFix`: it reads `Win32_QuickFixEngineering`, which misses most CBS-installed cumulative
updates, and it has listed a KB as installed while the build had not moved.

**Fetching the .msu.** The Update Catalog has no plain download link: the file URL comes back only
from a POST to `DownloadDialog.aspx` with the row's updateID,
`updateIDs=[{"size":0,"languages":"","uidInfo":"<guid>","updateID":"<guid>"}]`. Two scraper traps
both return ZERO rows, which reads as "this KB is not in the catalog": the row anchor is
SINGLE-quoted (`<a id='<guid>_link'`), so an `id="..."` pattern matches nothing, and result titles
have come back in a different language per request, so match Latin tokens such as `25H2` and
`x64`, never an English word like "Cumulative". Stage the file off `C:`.

**A second, smaller .msu is a CHECKPOINT cumulative update, not a prerequisite.** From 24H2 on, a
catalog download can list an earlier checkpoint CU beside the target (for 24H2 and 25H2,
KB5043080, about 509 MB - far too big for a servicing stack update, which is the tell). What to do
depends on the build (Microsoft Learn, "Checkpoint cumulative updates and the Microsoft Update
Catalog"):

- At or past the checkpoint (compare the build with the checkpoint's OS build in its KB article):
  install the TARGET alone, as the only .msu in its folder.
- Not yet on it: install each .msu in order, checkpoint first; or put the target and its
  checkpoints, and no other .msu, in one folder and give DISM the target as the sole package.

Measured on a 25H2 guest already past KB5043080: adding the checkpoint explicitly, with both .msu
in one folder, failed after about 8 minutes with exit 552 / `0x80070228`, "An error occurred
applying the Unattend.xml file from the .msu package" / "The passed ACL did not contain the minimum
required information". The ACL wording is a red herring: `C:\Windows\Logs\DISM\dism.log` showed an
XML parse error in `metadata\SessionCompDBs\ModelCompDB.xml`, then "Failed to install UUP
package". Read `dism.log` before believing any DISM exit message.

Install with `dism /Online /Add-Package /PackagePath:<msu> /NoRestart /Quiet` (exit 3010 is
success with a reboot pending), from a one-shot scheduled task so the run outlives an SSH
disconnect. Log it with ONE writer and an explicit encoding (`Add-Content -Encoding utf8`): Windows
PowerShell 5.1's `Tee-Object` appends UTF-16, and the mixed file defeats a completion-marker match
on a run that succeeded (the `winlog` jig in `bitranox:compuse-toolbox` reads such a file). Done
means the `UBR` reached the target build.

**Record DISM's exit code with the redirect FIRST.** In the `.cmd` the task runs, put
`>C:\temp\rc.txt echo RC=%ERRORLEVEL%` on its own line after the DISM call. The natural
`echo RC=%ERRORLEVEL%> C:\temp\rc.txt` expands to `echo RC=2> C:\temp\rc.txt` for exit 2, cmd reads
`2>` as a stderr redirect, and the file is created EMPTY, for any exit code 1-9. Measured: a DISM
failure with exit 2 left `rc.txt` empty, and a driver polling it for `RC=` waited out its whole
ceiling. The redirect-first form has no digit before `>`, so it holds for every exit code. The
separate line matters too: inside one `cmd /c "dism ... & echo %ERRORLEVEL%"` the variable expands
before DISM runs.

### A KB the Setup log calls Staged is not installed, and may not be the cumulative update

The `Setup` event log reports each package transition as
`Package KB<n> was successfully changed to the <state> state`. Read the TARGET state on every such
line before reporting what a KB did: `Staged` is not `Installed`. Measured: a servicing stack
update logged `Staged`, and `Installed` only six hours later, inside the next Windows Update install
run. Nor is the KB on such a line necessarily the cumulative update: a `Staged` line from the update
agent's `UpdateAgentLCU` client named the servicing stack update, while the pending cumulative
update was a different KB. Before calling a KB the pending cumulative update, read its package
identity:

```powershell
Select-String C:\Windows\Logs\CBS\CBS.log -Pattern 'Identifier: KB<n>'   # live log; older: the cabs
```

A `Package_for_ServicingStack_<rev>` there is the servicing stack update; the update's title in a
Windows Update search tells you the same. Whether the cumulative update itself is in is answered by
the `UBR`, as above.

### One defect, several codes: an orphaned language pack blocks every cumulative update

A machine whose install language differs from a language pack it inherited (a clone of a German
install that carries an en-US pack, for example) can fail EVERY cumulative update at the same
step. Each update must move the inherited pack from `Resolved` to `Absent`, and it cannot once that
pack's servicing track has stopped at an older revision than the install language's, because no
update carries it forward. The `Setup` event log (step 2 of the order above) names the operation,
and that pair of lines is the identifier:

```
Initiating changes for package Language Pack. Current state is Resolved. Target state is Absent.
Package Language Pack failed to be changed to the Absent state. Status: <code>
```

**Triage a fleet on that operation, never on the status code.** The same defect fails at different
phases with different codes: at `Execute` with `0x800736B3` (`ERROR_SXS_ASSEMBLY_NOT_FOUND`, a
payload genuinely missing) and at `Resolve` with `0x80071A2D` (`ERROR_TRANSACTION_NOT_ACTIVE`, a
stuck servicing transaction, nothing missing). A sweep filtered on one code calls every machine
showing the other one healthy. Match a language-pack event that names `Absent`, whatever its code.
Per machine, as an elevated admin:

```powershell
$ev = @(Get-WinEvent -FilterHashtable @{LogName='Setup'} -MaxEvents 600 -ErrorAction SilentlyContinue)
$hits = $ev | Where-Object { $_.Message -match 'Language Pack' -and $_.Message -match 'Absent' }
$unrendered = @($ev | Where-Object { [string]::IsNullOrWhiteSpace($_.Message) }).Count
"read=$($ev.Count) unrendered=$unrendered hits=$(@($hits).Count)"
```

A read of 0 is an empty log, not a clean machine, and an unrendered event hides whether it was a
hit.

The remedy is the in-place repair upgrade, for both variants: it replaces the store and resolves
nothing, so the phase that failed does not matter to it (see "Choosing the remedy").
`RestoreHealth` cannot fix the `Execute` variant even with `/Source:`, because the superseded
revisions it must resolve are published nowhere. Whether `RestoreHealth` or a lighter fix clears
the `Resolve` variant (a stuck transaction, nothing missing) is not measured. Right after the
upgrade the `Setup` log starts fresh and empty, so a missing line proves nothing either way: the
proof of the repair is the next cumulative update installing.

## "Access is denied" is usually the read-only attribute

The attribute is not a permission. It sits beside the DACL and is checked separately, so
`takeown` and `icacls` cannot clear it and every escalation is wasted.

It bites hardest because the error names permissions, so the fix that comes to mind is
permissions - and then `takeown` reports success and `icacls` reports 0 errors while the
operation keeps failing. That reads as a stubborn ACL rather than a wrong diagnosis, and invites
a bigger pass.

**A permission command that succeeds while the operation still fails means the diagnosis is
wrong.** Inspect the object:

```powershell
(Get-Item $path).Attributes      # ReadOnly? that is your answer
Remove-Item $path -Force         # -Force clears it; rd /s /q does not
```

Files inherit it from any read-only source. Copy off an ISO or a mounted image and the copy
looks fine, then `DISM /Mount-Wim` fails `0xC1420127` claiming you only have read permissions -
about a file you own. Clear it after any such copy. Key a script on that code, not the message,
which is localized; read as a signed 32-bit exit code (`$LASTEXITCODE`) it is `-1052638937`.

## Batch tools abandon the whole walk at the first bad entry

`rd /s /q` and `attrib /S` both stop at the first entry they cannot handle. So a partial result
is ONE blocker, not N failures, and re-running reproduces the same stop in the same place.

Work per entry with error continuation, and the run reports every blocker instead of the first:

```powershell
foreach ($f in Get-ChildItem $root -Recurse -File -Force) {
    try { Set-ItemProperty $f.FullName IsReadOnly $false -EA Stop } catch { }
    try { Remove-Item $f.FullName -Force -EA Stop } catch { <# record, continue #> }
}
```

Order matters when both faults are present: `attrib` itself needs access, so ownership and
rights come first, then the attribute, then the delete. In PowerShell (the SID makes `icacls`
locale-independent; `takeown`'s `/d` letter is not, so match it to the target's language):

```powershell
takeown /f <root> /r /a /d J            # /d takes the LOCALISED yes letter: J in German, Y in English
icacls <root> /grant '*S-1-5-32-544:(OI)(CI)F' /t /c /q   # a SID: a group NAME does not resolve across locales
attrib -R -S -H "<root>\*.*" /S /D      # still a batch walk: if it errors, use the per-entry loop above
```

When the delete itself is `rd /s /q` or `Remove-Item -Recurse`, run it per TOP-LEVEL entry rather
than once on the root, so one blocker cannot strand the rest and the log names which entry it was.
Never start a second recursive enumeration of a big tree just to check progress - that hung three
times in one day; watch the worker's CPU instead.

## Never `icacls /reset` a Windows.old

An in-place upgrade builds `Windows.old` largely from **hard links** to the live installation,
and an ACL belongs to the file, not the directory entry. `/reset` strips explicit ACEs through
every link, so it rewrites what the RUNNING system sees.

Measured: `icacls C:\Windows.old /reset /t` stripped the explicit ACEs from the SSH host keys and
a user profile. sshd then refused every host key ("Permissions are too open",
`no hostkeys available -- exiting`) and the machine dropped off the network, needing console
recovery. `/grant` is additive and cannot remove an ACE a service depends on. Use it.

Deleting a hard link is safe - it only decrements the link count. Rewriting permissions through
one is not. That is the whole distinction.

## Deleting a Windows.old: the fast path, and what it really reclaims

**Discard a mounted image inside the tree before deleting anything.** An interrupted servicing
run can leave a WIM mounted at `C:\Windows.old\$WinREAgent\Scratch\Mount`, and deleting a tree
around a live mount corrupts the mount state. It survives reboots and reports `Status : Invalid`,
so nothing draws attention to it:

```powershell
dism /English /Get-MountedImageInfo          # any Mount Dir under the target?
dism /English /Cleanup-Mountpoints           # discards stale/invalid mounts
```

Abort rather than delete if a mount is still listed afterwards.

**A `Windows.old` contains links that point OUT of the tree.** Measured on a 25H2 guest:

```
C:\Windows.old\Users\All Users      <SYMLINKD>  ->  C:\ProgramData
C:\Windows.old\Users\Default User   <JUNCTION>  ->  C:\Users\Default
C:\Windows.old\ProgramData\Desktop  <reparse>   ->  C:\Users\Public\Desktop
```

Anything that RECURSES through one reaches the live OS - the same failure family as
`icacls /reset`. `robocopy /MIR` does, and **`/XJ` does NOT stop it.** Measured on a scratch
fixture (a tree holding one JUNCTION and one SYMLINKD to a victim directory of 5 files):

| Method                                         | Victim files left | Verdict     |
|------------------------------------------------|-------------------|-------------|
| `robocopy $empty tree /MIR /XJ`                | 0 of 5            | DESTRUCTIVE |
| `rd /s /q tree`                                | 5 of 5            | safe        |
| `Remove-Item tree -Recurse -Force`             | 5 of 5            | safe        |
| strip reparse points, then `robocopy /MIR /XJ` | 5 of 5            | safe        |

`/MIR` is `/E` plus `/PURGE`. `/XJ` governs the SOURCE traversal; the purge walks the DESTINATION
to find extras to delete and follows reparse points there regardless. So `/XJ` reads like
protection and provides none - do not reach for it as the fix.

On a real guest the mirror walks `All Users` into the live `C:\ProgramData` and empties it while
reporting success. The first symptom is not a file error: SSH starts refusing the key, because
`C:\ProgramData\ssh` holds the host keys and `administrators_authorized_keys`. Then the console
goes black and the guest is recoverable only from a snapshot. **Snapshot before any of this.**

**The safe fast path: strip the link ENTRIES first, then mirror.** `rd /q` on a junction or
directory symlink removes the link, never its target:

```powershell
# 1. remove every reparse point in the tree - THIS is what makes the mirror safe, not /XJ
$rp = @(Get-ChildItem C:\Windows.old -Recurse -Directory -Force -Attributes ReparsePoint -EA SilentlyContinue)
foreach ($d in $rp) {
    # recurse:$false removes the link ENTRY and never descends into the target, same as rd /q
    try { [System.IO.Directory]::Delete($d.FullName, $false) }
    catch { Write-Warning "LEFT: $($d.FullName) - $($_.Exception.Message)" }
}

# 1b. GATE: re-enumerate and abort if any survived. Do not trust the loop's own tally.
$left = @(Get-ChildItem C:\Windows.old -Recurse -Directory -Force -Attributes ReparsePoint -EA SilentlyContinue)
if ($left.Count) { $left.FullName; throw "$($left.Count) reparse point(s) remain - the mirror is NOT safe" }

# 2. now the purge cannot leave the tree
$empty = Join-Path $env:TEMP ([guid]::NewGuid())
New-Item -ItemType Directory $empty | Out-Null
robocopy $empty C:\Windows.old /MIR /XJ /R:0 /W:0 /MT:16 /NFL /NDL /NJH /NP
cmd /c rd /s /q C:\Windows.old               # removes the emptied shell
```

**Do the removals in-process. Never write those paths through an ASCII layer.** Emitting one
removal line per link into a `.cmd` batch mangles every non-ASCII name, and on a localised install
the interesting names are exactly the non-ASCII ones. Measured on a German guest: of 51 reparse
points 48 were removed and 3 SURVIVED - `Zubehoer` and two `Startmenue`, whose real names carry
umlauts - and all three pointed INTO the live OS:

```
Windows.old\Program Files\Windows NT\<Accessories, localised>  ->  C:\Program Files\Windows NT\Accessories
Windows.old\Users\<user>\<Start Menu, localised>               ->  C:\Users\<user>\AppData\Roaming\Microsoft\Windows\Start Menu
```

A strip pass that silently skips exactly the dangerous links is WORSE than no strip pass, because
the mirror that follows assumes it worked. That is what step 1b is for: it re-counts rather than
believing the pass, and it names each survivor instead of reporting a bare number.

**Prove it did not escape, every time.** Count the link TARGETS before and after. Equal counts are
the evidence; "the delete finished" and "robocopy exited 0-7" are not, because this failure reports
success. Run this before step 1 and again after step 2:

```powershell
@{ PD    = @(Get-ChildItem 'C:\ProgramData' -Directory -Force -EA SilentlyContinue).Count
   PDf   = @(Get-ChildItem 'C:\ProgramData' -Recurse -File -Force -EA SilentlyContinue).Count
   Ssh   = @(Get-ChildItem 'C:\ProgramData\ssh' -File -Force -EA SilentlyContinue).Count
   Deflt = @(Get-ChildItem 'C:\Users\Default' -Force -EA SilentlyContinue).Count
   Pub   = @(Get-ChildItem 'C:\Users\Public\Desktop' -Force -EA SilentlyContinue).Count }
```

**Four of the five are STRICT; one CHURNS on its own and needs a tolerance.** A live `C:\ProgramData`
gains and loses files with nothing touching it: measured 147707 to 147709 over 60 IDLE seconds. Compare
that counter with strict inequality and you manufacture an ESCAPED verdict on a clean delete, and the
remedy for ESCAPED is destroying a good machine.

| Counter                 | Comparison                     | Why                                           |
|-------------------------|--------------------------------|-----------------------------------------------|
| `PD` ProgramData dirs   | STRICT - any drop is an escape | install points; runtime never adds or removes |
| `Ssh` ssh key files     | STRICT                         | host keys; never churns                       |
| `Deflt` Users\Default   | STRICT                         | template profile; Windows does not write it   |
| `Pub` Public\Desktop    | STRICT                         | changes only on an explicit admin action      |
| `PDf` ProgramData files | TOLERANT - allow `max(50, 1%)` | drifts unprompted on a live machine           |

The tolerance costs no detection, because **an escape is never subtle**. In the real one, `PD` went
21 dirs to 18 and `Users\Default` went 29 entries to 0. Nothing about that needs a fine threshold.

Each row returns a VERDICT, not just a number. A `PDf` move inside the tolerance is NOT an escape
and is not a reason to hesitate: say so and move on. Treating it as an amber signal to weigh is how
a clean delete still ends up restored from a snapshot.

Read a STRICT drop as escaped: restore the guest from the snapshot taken above (hypervisor
snapshot, VSS, whatever the platform provides - take it while the guest is stopped or
filesystem-frozen). Do not try to repair `C:\ProgramData` in place.

Two cheap corroborations before you act on a verdict that expensive. Compare against a
BUILD-MATCHED healthy peer rather than against the counter alone, so you can tell this machine's
normal from a loss. And check the machine still serves SSH: `C:\ProgramData\ssh` is inside the
blast radius, so sshd is the canary and it dies within seconds of a real escape. A delete whose
structure matches a healthy peer, whose sshd is still answering, and which had zero reparse points
before the mirror, did not escape - an escape was structurally impossible.

`rd /s /q` and `Remove-Item -Recurse -Force` are safe on their own for the same reason (they
delete a link entry without descending) and need no strip pass - use them when speed does not
matter. `rd /s /q` abandons the whole walk at the first entry it cannot handle, and a measured
`Remove-Item` pass took ~73 min on a tree the two-step above clears far faster.

Then run the per-file pass only if anything survived. **Expect residue above `MAX_PATH`**:
measured, 16 files remained whose longest path was 262 characters, attributes plain `Archive` -
no permission work was warranted and none would have helped. robocopy cleared them in about a
second, because it handles long paths natively and `Remove-Item` does not.

**The byte total overstates the reclaim by two to three times.** `robocopy /L ... /BYTES` sums
FILE SIZES, and a Windows.old is full of hard links, so the same physical blocks are counted once
per link. Measured:

| Files   | Reported | Actually freed | Inflation |
|---------|----------|----------------|-----------|
| 163,835 | 22.82 GB | 7.48 GB        | 3.05x     |
| 569,731 | 25.12 GB | 11.30 GB       | 2.22x     |

Sampling 60 files under `Windows.old\Windows\System32` found 60 of 60 carrying multiple links,
every one pointing at another path INSIDE `Windows.old` (the System32-to-WinSxS pair), not into
the live install. So the space does come back - the figure was inflated, not shared. Size the
expectation from unique data, and never promise the byte total as free space.

**Time scales with FILE COUNT, not size.** Those two runs differed by 1.1x in bytes, 3.5x in file
count, and 6.2x in elapsed time (13.3 min against 83.0 min), with no permission work in either.
Count the files before estimating; a tree of comparable size can take six times longer.

A third measured run lands between them: the mirror of an emptied tree ran 58.7 min and took free
space from 33.98 GB to 54.13 GB, so 20.15 GB came back. `robocopy` exited `rc=2`. That is a normal
exit in the 0-7 band and it says nothing about whether the run stayed inside the tree - read the
counters, not the code.

## A SYSTEM task can have LESS access than an admin session

SYSTEM is a different principal from Administrators, not a superset. Servicing files commonly
grant `SYSTEM: ReadAndExecute` while Administrators and TrustedInstaller hold more, so a
scheduled task running as SYSTEM is weaker than an ordinary elevated session.

Measured on one set of 49 files, same script, same minute:

```
as SYSTEM (schtasks /ru SYSTEM /rl HIGHEST):  0 of 49 deleted
as an admin over SSH:                        49 of 49 deleted
```

The failure is an access-denied, which argues for MORE elevation - and SYSTEM looks like the
ceiling. The fix is sideways, not up: **re-run the identical command from an elevated
administrator session** (Windows OpenSSH hands an admin an unfiltered token, so
`ssh admin@host powershell -File x.ps1` is enough). Read the file's ACL first - if
Administrators or TrustedInstaller hold rights SYSTEM does not, that is your answer. Test it on
one file; it takes seconds and settles the question.

### The exception: Windows Update refuses the ssh session, so run it as SYSTEM

The rule above is about FILE access. Installing updates is the case that goes the other way. Run
inline over ssh, `Install-WindowsUpdate` (PSWindowsUpdate, which drives the Windows Update Agent
COM API) has failed with `E_ACCESSDENIED (0x80070005)` for a local administrator, while
`winget upgrade --all` and `docker pull` ran inline in the same session. Why the agent refuses
that session is not established here, so do not answer it with more elevation in the same
session. The same script in a one-shot SYSTEM task was accepted: it reported running as
`nt authority\system` and listed the pending updates with no access-denied. Copy the `.ps1` to
the guest, then over ssh:

```
schtasks /Create /TN wu-once /TR "powershell -NoProfile -ExecutionPolicy Bypass -File C:\path\to\wu.ps1" /SC ONCE /ST 23:59 /RU SYSTEM /RL HIGHEST /F
schtasks /Run /TN wu-once
rem poll the script's result file until its last line is DONE, then:
schtasks /Delete /TN wu-once /F
```

A task's output never comes back over ssh, and `schtasks /Run` returns once the task has started,
so the script writes its own result file (one writer, explicit encoding, as for the DISM install
above) ending in a `DONE` sentinel line; poll that file and read the outcome from it. Repeat
install plus reboot until a scan reports nothing pending. Choose by what refused: a FILE operation
denied to SYSTEM goes to an admin session, the update agent refusing the ssh session goes to
SYSTEM.

### Simulating a Windows Update outage for a negative test

Point the policy at a dead address and restart the service; the WUA search then throws `0x80240438`
and keeps throwing it. Disabling `wuauserv` does not hold: Windows flips it back to Manual during
the search (event 7040), so a negative arm built that way reads a real count and proves nothing.

```powershell
$wu = 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate'
New-Item "$wu\AU" -Force | Out-Null
Set-ItemProperty $wu WUServer 'http://127.0.0.1:1'
Set-ItemProperty $wu WUStatusServer 'http://127.0.0.1:1'
Set-ItemProperty "$wu\AU" UseWUServer 1
Restart-Service wuauserv
```

Remove the three values and restart `wuauserv` again when the test is done.

## Growing C: when the Recovery partition is in the way, and re-enabling WinRE

**The disk got bigger but C: cannot grow.** The standard layout puts a small Recovery (WinRE)
partition directly AFTER C:, and a partition extends only into free space that FOLLOWS it, so the
space a hypervisor added at the end of the disk is out of reach. The tell is not an error:
`Get-PartitionSupportedSize -DriveLetter C` returns a `SizeMax` equal to C:'s current size. Run a
rescan first (`Update-HostStorageCache`, or diskpart `rescan`) so Windows sees the new size at all.

Then, elevated. An administrator's ssh session already is: `whoami /groups` lists `S-1-16-12288`
(high integrity). A local console that was not started as administrator is not:

1. `reagentc /disable`. This is the step that copies `Winre.wim` OUT of the recovery partition to
   `C:\Windows\System32\Recovery`; skip it and deleting the partition deletes the only copy.
2. Identify the partition POSITIVELY: type Recovery AND an offset immediately after C: (allow a
   small alignment gap). Refuse anything else - deleting the wrong partition destroys the machine.
3. Delete it: `Remove-Partition`, or diskpart `delete partition override` when the protected
   partition refuses the managed API.
4. `Resize-Partition -DriveLetter C -Size <SizeMax>`, leaving about 1 GB unallocated at the end
   for a new recovery partition. WinRE cannot live on a BitLocker-encrypted OS volume, so filling
   the disk strands it, and undoing that means shrinking an encrypted volume.
5. Recreate the recovery partition in the reserved space and `reagentc /enable`; confirm with
   `reagentc /info`.

This rewrites the partition table and grows C:'s extent without moving its data; extending the
system volume is a supported online operation (it has been done with a DISM `/RestoreHealth`
running, which completed, and `fsutil dirty query C:` stayed clean). A script must not read that
command's exit code, which is 0 whenever the volume exists and the query ran, nor its sentence,
which is localized: read `(Get-CimInstance Win32_Volume -Filter "DriveLetter='C:'").DirtyBitSet`.

**`reagentc /enable` fails 1614 ("The Windows RE image was not found").** The machine has no staged
`C:\Windows\System32\Recovery\Winre.wim` - the usual state after a recovery partition was deleted
WITHOUT `reagentc /disable`. A fresh partition does not help; seed the image from installation
media of the same release (see "Finding the right installation media" below). `wimlib-imagex`
extracts it on Linux, no Windows box needed:

```bash
wimlib-imagex extract <install.wim> <index> /Windows/System32/Recovery/Winre.wim \
    --dest-dir=<out> --no-acls
```

In the guest: copy it to `C:\Windows\System32\Recovery\Winre.wim`, clear its read-only attribute
(`attrib -r`), `reagentc /setreimage /path C:\Windows\System32\Recovery`, then `reagentc /enable`,
and confirm `reagentc /info` reports Enabled.

## Choosing the remedy

`RestoreHealth` PATCHES individual payloads and must resolve each at its exact revision, so it
fails `0x800F0915` when no source holds them (returned signed as `-2146498283`). An in-place
repair upgrade REPLACES the store wholesale and resolves nothing.

Light damage: repair. Widespread payload corruption: upgrade. There is no numeric threshold -
judge it by whether `RestoreHealth` can actually resolve what it wants, which is one run, so
try the repair first and let `0x800F0915` make the decision for you. On a fleet, run it on ONE
machine as a cheap probe before committing to the expensive path everywhere.

`0x800F0915` does not mean nothing was repaired: `RestoreHealth` can exit with it having repaired
nearly every payload. Before choosing a remedy on it, read Setup events 1014 and 1015 (the repaired
count) and the CBS `CSI Payload Corrupt` lines of the next `ScanHealth`; a handful of
language-resource payloads left is a small problem, not a case for a rebuild.

**`ScanHealth` is clean before a cumulative update and reports corruption after it, every time, and
`RestoreHealth` ends `0x800F0915`: look for a 0-byte payload.** In one observed case a SUPERSEDED
component version held a 0-byte file. `ScanHealth` did not report it there; the update then
hard-linked its own new component to that file, and the current component was corrupt. Find the file
in the `CSI Payload Corrupt` lines of the scan after the update. Take the right bytes from a healthy
machine that holds the component version named there (check the `Get-FileHash` against a second
one) and write them INTO the existing file instead of replacing it, so that every hard link
(`fsutil hardlink list <file>`) gets them. Prove it by the file's hash and by a clean `ScanHealth`
AFTER the next update; a clean scan before it says nothing here. A template or snapshot that still
holds the 0-byte file needs the same repair, or every machine made from it fails again.

The upgrade is the stronger end state even when the repair succeeds: `RestoreHealth` leaves a
patched store, with any damage DISM did not detect still in it, so after hundreds of
`CorruptPayloadFile` events "ScanHealth passes now" is a weak statement. Its costs, so the trade is
honest: hours per machine (see "Durations"), a `Windows.old` holding 7-20 GB of unique data
(measured under "Deleting a Windows.old"), the loss of other languages' components with a
single-language image, and Setup must READ the damaged install to plan the migration, so a bad
enough store fails the upgrade outright - the risk to test on ONE machine first. The image must be a
build >= the target's, UBR included, which for a target with recent updates usually means
slipstreaming the current CU into the media (see "Finding the right installation media" below).

A real installed peer beats an ISO as a repair source - it carries the actual language variants
and revisions, which a single-language ISO cannot - provided its WinSxS still holds the
superseded revisions you need, which `StartComponentCleanup` may have pruned. Point `/Source:`
at a mounted image or a peer's live store, and add `/LimitAccess` only if you want to forbid the
fallback to Windows Update (usually leave it off - WU covers post-RTM payloads no local source has):

```
DISM /Online /Cleanup-Image /RestoreHealth /Source:wim:D:\sources\install.wim:<index>
DISM /Online /Cleanup-Image /RestoreHealth /Source:\\PEER\C$\Windows\WinSxS
```

`<index>` is the image INDEX of the target's edition: pick it by matching the edition in
`dism /Get-WimInfo`, never by position - index 1 is Home on a retail ISO and will not repair a Pro
install.

**Before a repair run with an image as `/Source:`, choose it by the revisions it holds.** A newer
ISO of the same family is not a superset: superseded revisions live only in the media of the
release that shipped them, so a newer image can lack them and fail `0x800F0915`, and Windows
Update may serve none of them (`RestoreHealth` then "succeeds" having repaired 0). Read the
VERSIONS of the corrupt payloads from the `CSI Payload Corrupt` lines of the CBS log, then check
each candidate image's `WinSxS` for folders of exactly those versions offline, on Linux, with the
ISO loop-mounted read-only:

```bash
wimlib-imagex dir <install.wim> <index> --path=/Windows/WinSxS > winsxs.txt
grep -c '_10.0.<build>.<rev>_' winsxs.txt          # anything of that revision at all
grep -F '<folder from a CSI Payload Corrupt line>' winsxs.txt   # the exact payload
```

Measured on one guest: 3724 corrupt payloads, all of one older revision. Windows Update repaired
0, the current release's ISO failed `0x800F0915`, and the previous release's ISO held exactly
those folders and repaired 3724 of 3724. The offline check takes a minute; each wrong repair run
took an hour.

### Finding the right installation media for a repair upgrade

An in-place upgrade keeps applications only when the media match the install, so read the target
first. These are registry values, identical on every display language, and `reg query` works over
an ssh session whose shell is `cmd.exe`:

```bat
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v EditionID
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v CurrentBuild
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v UBR
reg query HKLM\SYSTEM\CurrentControlSet\Control\Nls\Language /v InstallLanguage
echo %PROCESSOR_ARCHITECTURE%
```

| Must match   | Read from                                                                                         | Trap                                                                                                                                                                     |
|--------------|---------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Edition      | `EditionID` (`Core` Home, `Professional` Pro; an `N` suffix is the N edition, without media apps) | `CoreSingleLanguage` and Enterprise are not in the consumer ISO                                                                                                          |
| Language     | `InstallLanguage` (hex LCID: `0407` de-DE)                                                        | a display language added later does not count; "English International" is en-GB                                                                                          |
| Architecture | `PROCESSOR_ARCHITECTURE` (`AMD64` is x64)                                                         | x64 and Arm64 ISOs are separate downloads                                                                                                                                |
| Build        | `CurrentBuild`.`UBR` (`reg` prints UBR in hex: `0x25ef` is 9711)                                  | the pair (image build, `ServicePack Build`) >= (`CurrentBuild`, `UBR`): build first, then `ServicePack Build` against `UBR`; `Version` `10.0.26200` reads as build 26200 |

Where Microsoft publishes each:

- Windows 11 Home/Pro/Education/Pro Education/Pro for Workstations (+N):
  `https://www.microsoft.com/software-download/windows11`, section "Download Windows 11 Disk Image
  (ISO) for x64 devices" (Arm64 has its own). One multi-edition ISO per language: pick the language
  whose LCID matches `InstallLanguage`. Measured on a 25H2 ISO: `sources\install.wim`, ten images,
  all of one build, index 1 `Core`.
- Windows 10 22H2 Home/Pro (+N): `https://www.microsoft.com/software-download/windows10ISO`. A
  browser running on Windows is steered to the Media Creation Tool; open the page from Linux or
  macOS to get the ISO.
- Enterprise, LTSC, IoT Enterprise: only the licensing portal (Microsoft 365 admin center volume
  licensing downloads, Visual Studio subscriptions). Evaluation Center media install evaluation
  editions (the Server 2025 evaluation WIM lists `ServerStandardEval`/`ServerDatacenterEval`), which
  never match a licensed install.

Take the direct ISO, not the Media Creation Tool: its ISO carries `install.esd`, which
`/Mount-Image` and anything expecting `install.wim` cannot use. The download link lives 24 hours,
and the page lists a SHA-256 per language - check it. On Linux, unpack with
`mount -o loop,ro X.iso /mnt/x && cp -a /mnt/x/. DEST/` (no 7-Zip needed; `chmod -R u+w DEST`
afterwards, the files arrive read-only) and inspect with `wiminfo` from wimtools; on Windows with
`dism /Get-WimInfo /WimFile:...\install.wim /Index:<index>`.

The public ISO is refreshed only now and then, so a target with recent updates is often NEWER than
it. Then slipstream the newest cumulative update for the target's version, on any healthy Windows
machine with DISM in an elevated prompt (not the damaged target), and export first so the target's
edition becomes a WIM of its own: a tool that reads index 1 (pve-winrepair's WIM gate does) would
otherwise still see the unserviced Home image.

```bat
dism /Export-Image /SourceImageFile:D:\sources\install.wim /SourceIndex:5 /DestinationImageFile:C:\work\install.wim
dism /Mount-Image /ImageFile:C:\work\install.wim /Index:1 /MountDir:C:\work\mount
dism /Image:C:\work\mount /Add-Package /PackagePath:C:\work\cu\<lcu>.msu
dism /Unmount-Image /MountDir:C:\work\mount /Commit
dism /Get-WimInfo /WimFile:C:\work\install.wim /Index:1
```

`/SourceIndex` is the target's edition as `dism /Get-WimInfo /WimFile:D:\sources\install.wim` lists
it (5 is `Professional` on the measured ISO; never assume it). Fetch the `.msu` as in "A cumulative
update Windows Update will not offer"; for 24H2 (build 26100) and later (25H2 is 26200) put the
checkpoint CU the catalog lists beside it in the same folder. Believe the result only when the last
command shows the target's build in `Version` and a `ServicePack Build` (decimal, unlike `reg`'s
UBR) >= the target's UBR, then replace `sources\install.wim` in the unpacked media with
`C:\work\install.wim`. For Proxmox guests, pve-winrepair's [installation media
guide](https://github.com/bitranox/pve-winrepair/blob/HEAD/docs/installation-media.md)
walks the same steps onto the node.

### Capturing a live install as a repair source: snapshot it first

`DISM /Capture-Image` of a LIVE volume fails `0x80070020` (ERROR_SHARING_VIOLATION, error 32)
naming ONE file a service holds open. Excluding it only surfaces the next one after another full
run: measured, the first attempt died in 4 seconds on `C:\DumpStack.log.tmp` (DISM's built-in
exclusions skip `pagefile.sys` and `hiberfil.sys`, not this), and the retry ran 9.5 minutes before
dying on the BITS `edb.log`. Capture from a VSS shadow copy instead: it has no open handles, so the
whole failure class disappears.

```powershell
$c = Invoke-CimMethod -ClassName Win32_ShadowCopy -MethodName Create `
         -Arguments @{ Volume = 'C:\'; Context = 'ClientAccessible' }
$s = Get-CimInstance Win32_ShadowCopy | Where-Object { $_.ID -eq $c.ShadowID }
try {
    cmd /c "mklink /d C:\shadowroot `"$($s.DeviceObject)\`""   # the trailing backslash is required
    dism /Capture-Image /ImageFile:D:\out.wim /CaptureDir:C:\shadowroot /Compress:fast /Name:src
} finally {
    cmd /c rmdir C:\shadowroot          # removes the link only
    Remove-CimInstance $s               # the shadow pins space on C: until it is removed
}
Get-WindowsImage -ImagePath D:\out.wim  # a zero exit is not proof of a readable image
```

Write the WIM to a different volume than the one captured, and use `/Compress:fast`: `max` costs
hours of CPU for space a repair source rarely needs. `vssadmin create shadow` is Server-only; the
WMI method works on client Windows.

Running the upgrade unattended:

```
setup.exe /auto upgrade /quiet /eula accept /noreboot /compat ignorewarning /dynamicupdate disable
```

`/eula accept` is REQUIRED with `/quiet`. Without it setup runs about 30 seconds and exits
`0xC190010E`; the code points nowhere, while the log says "User did not accept EULA at downlevel
OS". `/dynamicupdate disable` keeps the run reproducible.

### Activation: read it before and after a repair upgrade

An in-place repair upgrade can leave the machine NOT ACTIVATED, and nothing in the upgrade's own
result says so. Measured on two volume-licensed (MAK) guests: both came back `LicenseStatus = 5`,
and the loss surfaced only after both had been re-baked. Read the state before `setup.exe` and
again after the apply reboot, and treat a loss as a finding of the repair:

```powershell
Get-CimInstance SoftwareLicensingProduct -Filter "Name LIKE 'Windows%'" |
    Where-Object PartialProductKey |
    Select-Object Name, LicenseStatus, PartialProductKey, ProductKeyChannel
```

`LicenseStatus` 1 is Licensed and 5 is Notification (not activated). Compare `PartialProductKey`,
the last five characters of the INSTALLED key, before and after. Never take the key from the
registry value `SoftwareProtectionPlatform\BackupProductKeyDefault`: it can hold a different key
from the installed one (measured on an activated guest), so a before-and-after check of that slot
compares the leftover with itself, and re-installing "the key it had" from it can install the wrong
key. An unchanged `PartialProductKey` means the key is still installed and only needs `/ato`; a
changed one is re-installed from wherever the organisation keeps its keys, matched by those last
five characters.

To reactivate, run `cscript //nologo C:\Windows\System32\slmgr.vbs /ato` for the error: the CIM
method `SoftwareLicensingProduct.Activate` surfaces only a generic `-2146233088` (`0x80131500`)
whatever went wrong, while `slmgr /ato` prints the real HRESULT, which the Application log also
records (`Security-SPP` event 8198). `0x803F7001` on a MAK is not proof the key is bad: measured, a
key that failed `/ato` twice ten minutes apart showed `LicenseStatus = 1` after a later boot 35
minutes on. Retry later before swapping keys or spending another MAK activation.

**`slmgr /ipk` prints the FULL product key in its success line**, in the display language ("Der
Product Key ... wurde erfolgreich installiert"). A script that captures its output must mask the
key before printing or saving anything; reading the key inside the guest keeps it off the ssh
command line, not out of that output. Mask case-insensitively, since slmgr prints the key in upper
case and `String.Replace` misses a key held in lower case (PowerShell's `-replace` ignores case):

```powershell
$out = & cscript //nologo "$env:SystemRoot\System32\slmgr.vbs" /ipk $key 2>&1 | Out-String
$out -replace [regex]::Escape($key), '<product key>'      # print or save only this
```

### `0xC1900200` is a LIST of blocks, and the waiver does not cover an ABSENT TPM

When `0xC1900200` survives the waiver, the order is: read CompatData for the blocks that are
ACTUALLY set, fix each on its own terms, then re-read CompatData to confirm the scan re-ran. Do not
re-run `setup.exe` between those steps hoping the key took this time.

The documented `AllowUpgradesWithUnsupportedTPMOrCPU = 1` (DWORD) under `HKLM\SYSTEM\Setup\MoSetup`
waives an unsupported CPU and an unsupported TPM **version**. It is NOT the LabConfig `Bypass*Check`
family, and it leaves TPM and Secure Boot enforcement in the running OS alone. It is also not the
whole answer, because `0xC1900200` is a compat hard block that can be SEVERAL blocks at once. Read
which ones instead of assuming the one you have a fix for:

```powershell
[xml]$x = Get-Content (Get-ChildItem 'C:\$WINDOWS.~BT\Sources\Panther' -Filter 'CompatData*.xml' |
                       Sort-Object LastWriteTime -Descending)[0].FullName
$x.SelectNodes('//*[local-name()="HardwareItem"]') | ForEach-Object {
    $bt = ($_.SelectSingleNode('*[local-name()="CompatibilityInfo"]')).BlockingType
    if ($bt -and $bt -ne 'None') { "$($_.HardwareType) = $bt" }
}
```

Measured on a PVE guest with `cpu: host` and no `tpmstate0`: two hard blocks, `CpuFms` and
`TpmVersion`, everything else `None`. The key cleared `CpuFms` only. `TpmVersion` survived because
the guest had **no TPM at all** (`TpmPresent = False`), and the key waives an UNSUPPORTED version,
never an ABSENT device. Setup logs the tell:

```
UnrecognizedCompatBlockEncountered = [TpmVersion]
```

That one takes real hardware, not a registry value - on Proxmox VE, `qm set <vmid> -tpmstate0
<storage>:1,version=v2.0`, which needs a clean shutdown first. Verify with `(Get-Tpm).TpmPresent`
before relaunching.

**A faster second failure is not a cached verdict.** The obvious reading of "same code, 43 s instead
of 79 s" is that setup never re-ran the appraisal, or tripped an earlier gate - both send you to
clear `$WINDOWS.~BT` and retry, which changes nothing. Compare the CompatData file's timestamp
instead, which answers it either way: measured here it was FRESH, so the scan had genuinely re-run
and was faster because one of the two blocks was genuinely gone. A timestamp still matching the
PREVIOUS run is the case where setup never re-appraised, and only then is clearing `$WINDOWS.~BT`
the right move.

### An interrupted apply reverts the WHOLE upgrade

`/noreboot` arms a ONE-SHOT BCD `bootsequence` pointing at
`\$WINDOWS.~BT\NewOS\...\winload.efi`. The second stage runs only if the machine boots that entry,
and it is interruptible: cut it off partway and Windows reverts the entire upgrade, not just the
interrupted step.

**Read the down-level result before concluding the upgrade failed.** Measured on a reverted guest:

```
Overall progress: [100%]
Finalize: Reporting result value: [0x0]
[Setup360Result] = [0x0]                 # and registry RollbackCount = 1, InstallAttempts = 1
```

`Setup360Result = 0x0` means the down-level SUCCEEDED. A revert carrying `0x0` therefore says the
APPLY was cut off, so investigate how the machine rebooted rather than re-diagnosing the upgrade -
which is exactly where the obvious reading sends you. The whole point of the grep is that nothing
else announces this as a reboot problem: on a VM the machine is running afterwards, so every
host-side check reads normal, and only the console shows the revert, as "undoing changes made"
("Vorgenommene Aenderungen werden rueckgaengig gemacht").

On a VM, check ONE THING about your platform before the apply: does a guest-initiated reboot
genuinely restart the guest, or does it tear the VM down? Read the VM PROCESS identity across an
ordinary in-guest reboot - a genuine restart keeps the same hypervisor process, a teardown returns
a NEW one (on Proxmox VE, the PID column of `qm list`). Do it once, on any guest, well before you
need it; it costs a reboot and it is the only signal that separates the two, since the VM is
running afterwards either way. Where it tears the VM down, an in-guest
`shutdown /r` cuts the apply off mid-write and produces exactly the revert above; use the
hypervisor's clean stop plus start instead, since the boot entry lives in BCD ON DISK and survives
that. This is a property of the platform to verify once, NOT a general rule that in-guest reboots
are unsafe - it was one host's temporary behaviour and it was later fixed there. On Proxmox VE the
hypervisor form is:

```
qm shutdown <vmid>      # ACPI - the OS closes cleanly and flushes
qm status <vmid>        # wait for: stopped
qm start <vmid>         # fresh boot, honours the one-shot bootsequence
```

What no platform survives is being cut off mid-write - so **never a hard stop** (`qm stop` and its
equivalents), unconditionally. That is the documented way component stores get damaged, and the
store is the thing under repair.

**A rollback DELETES the staged NewOS, so re-arming the boot entry boots into nothing.** Measured
on a reverted guest: `$WINDOWS.~BT` still present (10.3 GB, 1567 files) but `$WINDOWS.~BT\NewOS`
ABSENT, the one-shot entry consumed, build back at its original value. Re-arming with `bcdedit` is
the tempting two-minute fix and it is a dead end. **This check is the decision, not a formality:**

```
if exist "C:\$WINDOWS.~BT\NewOS\Windows\System32\winload.efi" (echo REARMABLE) else (echo RERUN)
```

Present: re-arm and boot it. Absent: re-run the entire down-level from `setup.exe`. After a
rollback it is always the latter.

Before spending those hours again, settle WHY it reverted, because the re-run only helps if the
reboot was the cause. If the apply reboot was guest-initiated AND you have confirmed that route
tears the VM down on this platform, that is the cause and rebooting the other way fixes it. If the
reboot was already a clean stop/start, or the in-guest route restarts the guest properly here, do
not re-run blind - the revert has some other cause, and the down-level's own Panther log is where
it is recorded, not in the reads under "A clean health check".

## Monitoring: what a quiet log means

DISM's log path is **per-invocation**. A step that omits `/LogPath` falls back to the default
log, so a monitor pinned to one file watches something nothing writes any more - and a phase
handover looks exactly like a freeze. Pass `/LogPath` to EVERY invocation.

A quiet log is not a stall. Read its last lines: a clean
`DISM.EXE: <----- Ending Dism.exe session ----->` means that phase SUCCEEDED.

Watch phase markers plus worker CPU, never disk delta or log size - both go flat for long
stretches during real work. Choose a log by `LastWriteTime`, never by size: size correlates with
age, so "biggest" actively selects the stalest file. Print the chosen path with its age.

For an in-place upgrade the markers are in the live
`C:\$WINDOWS.~BT\Sources\Panther\setupact.log`, in order: `MOUPG  Action progress: [NN%]` (a real
percentage of the down-level phase; match it with a regex such as `MOUPG\s+Action progress`, since
the log pads it with more than one space), `SPWIMCallback: Image unmount. Progress: NN` and
`Operation completed successfully: <step>` (per step, monotonic), then `C:\$WINDOWS.~BT\NewOS\`
appearing (the reboot is near). `SetupHost` CPU is the rate signal that keeps moving through every
phase. Measured mid down-level: disk moved by tens of MB and the log sat unwritten for 27 minutes
while `SetupHost` CPU climbed from 5669 to 9738 s - image mount/unmount and registry work, not a
hang. Done is `C:\Windows.old` plus a changed build/`UBR` after the apply reboot, never elapsed
time.

Keep one non-log signal. When comparing a counter across samples for STALL detection use a
tolerance, never exact equality - a value that jitters resets an exact-match stall counter every
sample, so the stall branch can never fire. (The blast-radius counters above are a different job
with a different rule: four of those are strict.)

**An in-place upgrade REPLACES `C:\Windows`, so it deletes whatever you staged under
`C:\Windows\Temp`.** A monitor left there is destroyed by the exact event it exists to observe,
and it fails silently: `powershell -File <deleted path>` prints a banner and exits 0. Measured:
two guests both reached the target build while the monitor reported an unknown build for 90
minutes. Stage monitoring outside `C:\Windows` entirely, or do not stage anything at all and read
the state cmd-natively:

```
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v CurrentBuild
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion" /v UBR
bcdedit /enum "{bootmgr}" | findstr /i bootsequence
if exist "C:\$WINDOWS.~BT\NewOS\Windows\System32\winload.efi" (echo STAGED) else (echo NOSTAGE)
```

`UBR` comes back HEX: `0x230d` is 8973, `0x21cf` is 8655. Convert it, or you will compare a build
against a number it can never equal.

**Report "cannot read" separately from "not armed".** The two look identical in a boolean and only
one of them is a result. A reboot check that collapses them makes an unreachable guest read as a
clean negative, and then you act on a state you never observed.

**A tool's verdict is not the guest's verdict.** An orchestrating script reported its upgrade
worker "exited without writing a verdict" while the guest's own log had recorded success two
minutes earlier: the script's read of that log came back empty and it could not tell a failed READ
from an absent marker. When a wrapper reports failure, ask the GUEST before believing it - its own
state log, the registry build, the boot state.

**`wmic` is GONE in 25H2, and a harness that captures only stdout sees EMPTY.**
`wmic logicaldisk get DeviceID,VolumeName,Size` writes `'wmic' is not recognized as an internal
or external command` to STDERR and exits 9009 (PowerShell raises `CommandNotFoundException`).
UNVERIFIED ON 25H2: the stderr-and-exit-code behaviour is the documented behaviour of any
missing command under cmd.exe, not something measured on a 25H2 box here. Settle it with one
run capturing both streams and `ERRORLEVEL`, on a machine that is genuinely 25H2.
Redirect stdout only - the usual `> out.txt` in a scheduled task or over SSH - and `out.txt` is
empty with nothing raised, which reads as "no drives" rather than "the tool is missing", so an
inventory step reports a machine with no disks. Capture `2>&1` and check the exit code before
parsing; better, do not call it at all - use `fsutil fsinfo drives` (cmd-native), or
`Get-Volume` / `Get-Partition` / `Get-Disk`.

### Bound every service stop and start in a servicing script

`Stop-Service` and `Start-Service` wait with NO time limit. Clearing
`SoftwareDistribution\Download` needs `wuauserv` and `BITS` stopped and started again, and right
after a cumulative update `BITS` sat in `StartPending` for 20.5 minutes (Win11 25H2 VBS guest,
the console printing "Warten auf Start des Diensts bits" the whole time). A cleanup run over ssh,
whose output was collected only at the end, hit its 30-minute limit with no output at all, and
finding the phase took a second instrumented run. Bound each transition and log each phase to a
file on the guest, so a caller's timeout still leaves the phase it stopped in:

```powershell
$progress = 'C:\ProgramData\cleanup-progress.log'
function Set-ServiceState($name, $want) {
    $svc = Get-Service $name
    if ($svc.Status -eq $want) { return $true }  # .Stop() on a stopped service throws
    try {
        if ($want -eq 'Stopped') { $svc.Stop() } else { $svc.Start() }
        $svc.WaitForStatus($want, [TimeSpan]::FromSeconds(120))
        return $true
    } catch {
        "$(Get-Date -f s) $name not $want, status $((Get-Service $name).Status)" |
            Add-Content $progress
        return $false
    }
}
"$(Get-Date -f s) phase: stop services" | Add-Content $progress
$wu = Set-ServiceState wuauserv 'Stopped'
$bits = Set-ServiceState bits 'Stopped'
if ($wu -and $bits) {
    "$(Get-Date -f s) phase: delete" | Add-Content $progress
    # delete SoftwareDistribution\Download here; a service that did not stop still holds it
}
"$(Get-Date -f s) phase: start services" | Add-Content $progress
$null = Set-ServiceState wuauserv 'Running'   # start both whether or not the delete ran
$null = Set-ServiceState bits 'Running'
"$(Get-Date -f s) phase: done" | Add-Content $progress
```

The 120 s bound is not a verdict on the service. A start that runs past it keeps starting on its
own, as the 20-minute `BITS` start did; the log records it and the script finishes instead of
holding the caller. A stop that runs past it means the folder is still in use, so the delete is
skipped, never forced.

### After the apply reboot: inventory only a settled box

The first boot after an in-place upgrade is not a settled system, and an inventory run against it
reports present things as GONE. Measured once, minutes after the apply reboot: `Get-ScheduledTask`
returned 0 tasks at 5.1 minutes uptime and 264 at 5.9 minutes, with the `Schedule` service
`Running` in both samples, so the service state is not the gate. Both kinds of misreading below
point at destructive remedies (reinstall, re-register the tasks, roll the machine back) on a
machine where nothing is wrong. Before believing any absence:

- **Wait until servicing is idle.** Idle is not "no `TiWorker` process": it can stay loaded for
  hours doing nothing (measured: 0 s of CPU over 30 s, `CBS.log` unwritten for 3 hours). Read
  `(Get-Process TiWorker -ErrorAction SilentlyContinue).CPU` and the size of `CBS.log` twice, 30 s
  apart: servicing is busy while either grows, or while a `dism` or setup process runs. There is
  no measured wait time, so re-sample rather than sleep a fixed time. While the on-disk task count
  below is in the dozens, an API total of 0 is the instrument, not the machine.
- **Require a plausibility control.** A healthy Windows install has dozens of built-in scheduled
  tasks, so a TOTAL of 0 indicts the instrument, not the machine: ask for the total, not only for
  your own task. Cross-check on disk with `Get-ChildItem C:\Windows\System32\Tasks -Recurse -File`,
  an independent instrument that counted the task files while the API returned none.
- **Read a program's location from its registration, never from a guessed install directory:**
  `(Get-CimInstance Win32_Service -Filter "Name='<svc>'").PathName`, or `Get-Command <exe>`. A
  `Test-Path` on the usual `Program Files` directory returned False for a service binary that was
  registered, and running, from `System32`.
- **Read a boot task's own state before intervening.** `LastResult` 267009 is `0x41301`
  (`SCHED_S_TASK_RUNNING`): the task is still running, not failed, and re-running its action on
  top of it collides with a sequence that is working.

## Durations: measure, do not quote

Servicing is storage-bound and varies enormously. The same in-place upgrade measured **1 hour on
one machine and 5h18m on another on the same host**. A `Windows.old` teardown ran ~3h45m of
permission work that reclaimed nothing, then deleted in 11 minutes.

A delete with NO permission work at all still ranged 13.3 min to 83.0 min across two guests whose
trees differed by only 1.1x in bytes - file count drove it, not size. A third measured 58.7 min
and reclaimed 20.15 GB, landing between them; three runs of the same procedure spread over a 6x
range with nothing wrong in any of them.

Quote a reference figure and you will understate the expensive path and make the cheap
preparatory step (survey first, repair only what is broken) look not worth running. Calibrate
against one measured run on the target before sizing a fleet plan, or say the estimate is
unmeasured.

`DISM /ScanHealth` belongs on the same list: measured 27 and 44 minutes on two nested
virtualisation guests with VBS and HVCI on. A probe that kills ScanHealth at a timeout has NO
verdict: it must report "could not run (timeout)", never "health unknown" or "corrupt", or it
refuses healthy machines (measured: a 1800 s timeout refused two healthy bases that a hand run
then found clean). The tell is in `dism.log`: the session's start is logged with no
`Image session has been closed` line after it.

`DISM /Add-Package` of a cumulative update too: the same 4.7 GB `.msu` took 47 minutes on a plain
QEMU guest and 2 h 11 min on one with VBS and HVCI on. Size a driver's ceiling from the SLOWEST
guest class it will meet, and when the ceiling hits, read the completion marker (the task's exit
code file, then the `UBR`) before calling the install failed: a driver with a 2 h ceiling declared
the VBS+HVCI guest not fixed while DISM went on to write exit 3010. A ceiling is not a verdict:
while no exit code file exists, the install may still be running, so keep reading the marker and
never stop the guest under it (see "Common mistakes"). A file that exists but is EMPTY is the
other case: the redirect sits on the echo line AFTER the DISM call, so the file appears only once
DISM has ended, and an empty one is the broken redirect described under the cumulative update
install; read the `UBR` and `dism.log` instead. Delete the file before each run, so a leftover from
an earlier one is never read as this run's result.

**Size every ceiling per guest class, the restart included.** A .NET cumulative update (Win11 25H2)
on two VBS+HVCI guests took 3 h 45 min and 3 h 53 min for its first install round (CBS deployment
items at about 4 per minute, past item 1090): a 2 h ceiling would have failed both, and 4 h fit
with 6 to 15 minutes to spare. The restart after it was held for about another 1.5 h. Windows
holds a requested restart while `TiWorker` finishes a staged package: `shutdown /r` logs event
1074 and the guest stays up, with `TiWorker` on a full core and CBS `RebootPending` true (measured:
still up 11 minutes after the request, and a fixed 600 s wait for ssh to drop called the working
guest dead and stopped a 17-guest sweep). Time a reboot wait out from the last `TiWorker` CPU
progress, never from the restart request. Sample both every minute and restart the timer whenever
the CPU figure grew:

```powershell
(Get-Process TiWorker -ErrorAction SilentlyContinue).CPU     # seconds of CPU, $null when gone
Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending'
```

The key says a restart is still owed; the CPU figure says whether servicing is still working toward
it. Only when `TiWorker` is gone or flat for the whole window is the restart no longer held, and
only then is a guest that did not go down a finding. After that reboot Windows Update offered the SAME KB
again, and both rounds reported result code 2 (succeeded): a second package of the update, not a
failed first install. Read each round's result code before calling the first one failed; a .NET
update does not move the OS `UBR`, so the `UBR` cannot answer this one.

**A cumulative update can restart the guest a SECOND time.** After the first reboot,
TrustedInstaller can request another restart on its own (event 1074 naming TrustedInstaller), so a
waiter polling a SYSTEM task's result file over ssh meets a run of failed connections
(`No route to host`, refused, timeout) well after the first reboot was over. Count CONSECUTIVE ssh
failures, treat a short run as a reboot in progress, and stop waiting after a stated number of them
(6 at a one-minute poll) to re-check the guest and re-run the pass, never only at the overall
deadline: a waiter that retried every failure sat out its whole 5400 s ceiling with nothing but its
start line in the log, while the re-run with a cap of 6 finished.

## Red flags - stop and re-diagnose

- A permission command reported success and the operation still fails
- You are about to run `icacls /reset` on a `Windows.old`
- You are about to run `robocopy /MIR` against a `Windows.old` whose reparse points are still there
- You are treating `/XJ` as the thing that makes that mirror safe - it is measured not to be
- You deleted a `Windows.old` and did not count `C:\ProgramData` before and after
- SSH stopped accepting the key right after a `Windows.old` delete - you emptied `C:\ProgramData`
- You are about to escalate to SYSTEM because admin was denied a FILE operation (Windows Update
  refusing an ssh session is the one case that does go to a SYSTEM task)
- You concluded "hung" from a quiet log or flat disk without checking worker CPU
- You are quoting a duration you did not measure on this machine
- You are treating a clean `ScanHealth` as proof an update should install
- A `CBS.log` grep came back empty for a failure older than a couple of days and you read that
  as no evidence, without expanding `CbsPersist_*.cab`
- You are re-running `setup.exe` after the MoSetup waiver without reading CompatData for which
  blocks are ACTUALLY set, or treating a faster second failure as a cached verdict
- You are quoting a `robocopy` byte total as the space a delete will free
- You are about to delete a tree without checking for a mounted image inside it
- An upgrade reverted and you are re-diagnosing it without grepping Panther for `Setup360Result`
- You are applying a staged upgrade on a VM whose in-guest reboot you have not confirmed actually
  restarts the guest rather than tearing it down
- You are re-arming `bootsequence` after a rollback without checking `NewOS` still exists
- Your strip pass wrote link paths through a `.cmd` file, or you did not re-count after it
- You are calling a delete ESCAPED on a live machine's recursive `ProgramData` FILE count
- You staged a monitor under `C:\Windows\Temp` and are waiting on it across an upgrade
- A check reports "not armed" and you cannot tell that from "could not read the guest"
- You are believing a wrapper's failure verdict without asking the guest
- A `wmic` query came back empty and you read it as the machine having none, without checking
  stderr or the exit code
- You are resetting `SoftwareDistribution` for a KB whose WU logs show no error, or confirming
  an install with `Get-HotFix` instead of the `UBR`
- You are putting a checkpoint CU in the target's folder on a build already past the checkpoint
- You are adding an exclusion for a file a live `/Capture-Image` could not open
- You are reading a task or program as lost on the first boot after an upgrade, without servicing
  idle and a total-count control
- You are sorting a fleet's failed cumulative updates by status code instead of by the failing
  operation in the `Setup` log
- You finished a repair upgrade without comparing `LicenseStatus` and `PartialProductKey` with
  the values read before it, or are re-installing a key read from `BackupProductKeyDefault`
- You are swapping a MAK after `0x803F7001` without retrying the activation later
- You are reporting a KB's state from a `Setup` log line without reading its target state and
  its package identity
- A driver's ceiling cut off its wait on `DISM /Add-Package` and you called the install failed
  without reading the exit code file and the `UBR`
- A reboot wait times out from the `shutdown /r` request rather than from the last `TiWorker`
  CPU progress
- A remote servicing script stops or starts a service with no time limit, or reports its phases
  only at the end

## Common mistakes

- Adding an exclusion for each locked file during a live capture. Snapshot instead - a VSS
  shadow copy has no open handles, so the whole failure class disappears (recipe under "Capturing
  a live install as a repair source").
- Reading `cleanmgr`'s exit code. It returns 0 while silently declining the "Previous
  Installations" handler under a non-interactive session. Check the directory.
- Hard-stopping a guest mid-update. That is how component stores get damaged in the first place.
  A clean ACPI stop is not this: the prohibition is on cutting the guest off mid-write, not on
  stopping it at all.
- Resetting, killing or rebooting a guest twice in a row soon after boot. Windows starts WinRE
  instead of itself after two consecutive unexpected shutdowns, or two consecutive reboots, within
  two minutes of boot completion (Microsoft, WinRE technical reference), and a test loop then reads
  that as "the guest did not come back". Let the guest run past about 4 minutes of uptime before
  each reset or reboot, or power it off cleanly in between.
