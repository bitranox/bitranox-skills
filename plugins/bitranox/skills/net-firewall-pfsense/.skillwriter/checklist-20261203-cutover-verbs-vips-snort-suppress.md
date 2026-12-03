# skill-writer checklist - net-firewall-pfsense (cutover verbs, VIPs, snort suppress, option order, reference split)

- [x] Type: technique and reference. Tested with retrieval and application scenarios.
- [x] Step 0b: `skill_decisions.py show --kind rejected,removed --full` printed one rejected entry
      (fixed shaper-rate percentage), unrelated to this change; no live rule's anchor is removed
      (`skill_decisions.py check net-firewall-pfsense`: 0 findings after the move).
- [x] Ground truth read on a pfSense 2.8.1 box, read-only: `deleteVIP()` in
      `firewall_virtual_ip.inc` (refusals for port forwards, disabled ones included, outbound NAT,
      OpenVPN, IPsec phase 1, gateways; then `interface_proxyarp_configure()` and
      `filter_configure()`); choparp's argument list per interface; `snort_reload_config()` and
      `sync_snort_package_config()` in `snort.inc`; the stored shape of `unbound/hosts/*/aliases`,
      `nat/rule`, `virtualip/vip` and `installedpackages/snortglobal/suppress/item`.
- [x] Every new PHP body (11) parsed with `php -l` on the box: "No syntax errors detected". The
      detached proxyarp shell command parsed with `sh -n` there.
- [x] Read verbs run against a real box: `--json dns list` (60 overrides, 85 aliases, each
      override carrying `aliases`), `--json nat list` (39 forwards), `--json vip list` (9 VIPs),
      text form of each. `pfsense.py --fw <t> dns list --json` exits 2 "unrecognized arguments:
      --json", on the shipped version too.
- [x] The php argument trap executed on the box with an empty script: `php -f /dev/null --apply`
      exits 1 printing the php usage; `php /dev/null --apply` and `php -f /dev/null -- --apply`
      exit 0.
- [x] Tests written before the code (RED observed for every new verb and for the two doc tests),
      348 pass; new and changed CLI digests re-pinned only for the new scenarios and the `dns-*`
      scenarios whose listing body gained aliases; no other pinned digest changed.
- [x] SKILL.md was 23,981 characters, over the 20,000 compaction budget, before this change; it is
      18,805 now. Moved verbatim to references: the remote-change guard and the gateway alarm
      (`remote-changes.md`), Tailscale Accept DNS and the pfSense-upgrade lock (`box-dns.md`), the
      Snort identity and scope bullets (`snort.md`), the retiring inventory (`retiring-a-host.md`).
      Loss check: every non-blank pre-edit line is in SKILL.md or a page except 19 expected
      misses (bold leads turned into headings, table rows reworded, the retiring and verb
      paragraphs rewritten).
- [x] RED (opus, pre-edit text, 9 questions): option order guessed wrong for `--snapshot-dir` and
      `--json` (both placed after the verb, which the tool refuses); script arguments NONE;
      virtual IPs NONE; alias removal NONE; durable Snort suppression NONE; moving forwards only
      by analogy with removal; whether `dns list` shows alias-only names NONE.
- [x] GREEN (opus and haiku, edited text, same 9 questions, 2 cells): every question answered
      with a verbatim quote of the new text, the exact command lines correct on both tiers.
- [x] Diff GREEN against RED both ways: RED's correct answers (forward removal by content, the
      reload commands, the verification reads) are still given in GREEN from the moved text.
- [x] Gaps closed from GREEN: the detach advice now shows a script with arguments; `--dest`
      states it is the listen address, not the target, and how selectors combine; the
      `dns alias rm` form shows `--name`; the suppress-list refusal names the lists; a disabled
      forward blocks `vip rm`; names registered from DHCP are not in `dns list`; `snapshot` is
      named as a read verb.
- [x] Gaps declined: a playback script that deletes forwards or rules (task-specific; the text
      gives the GUI and by-content route); selecting forwards by current target (the tool selects
      by what a forward listens on, recorded in the script docstring); how pfsense.py is
      installed or invoked and the ssh command to read a file (unchanged text, general knowledge);
      whether a site-wide or scoped suppression suits a case (judgement; `snort.md` states what
      each scope covers); a log path for `daemon -o` (operator choice).
- [x] Re-probe on the final text (opus at medium effort and haiku, 7 questions on the touched text,
      2 cells): all answered by verbatim quote; only declined gaps reported.
- [x] Width and fence check over added lines prints nothing; paragraph after each insertion read;
      every added line ASCII; history-word finder over added lines: one hit, a sentence about
      the tool's behaviour ("no longer answers for the address"), not history.
- [x] Description unchanged. Routing not retested.
- [x] Cases decided beyond the entries: none beyond what the sources and the GUI's own refusals
      state.
- [x] ASCII only, present tense, no private host, repo or path in the added text.
- Decisions: d-20261203-73d4f29f, d-20261203-49c0778a, d-20261203-53b17046, d-20261203-29e33d2b, d-20261203-1692b6c9, d-20261203-4ce3e57b
