# infra-proxmox: batch of node, container and snapshot traps

Rules added: two `qm set` calls for a new CD-ROM plus boot order, ACPI fallback of a silent guest
agent, hookscript mounts under a stop-mode vzdump, PBS namespace and snapshot naming, empty
`pve-ssl.key`, iSCSI initiator name and root key pair on clones, `lxc-monitord` as the cause of a
false `pct start` failure, host load average inside a CT, a damaged LACP port, docker environments
on a restored CT, `AccuracySec=1s` on rollback timers, a leftover vmstate volume, the `pct exec`
PATH, and the one-line task status (a correction).

Executed before GREEN:
- Upstream source read for the claims it can settle: qemu-server (option loop and CD-ROM append,
  `guest-ping` fallback, config lock, `qm rescan` skipping `-state-` volumes), pve-container (vzdump
  namespace, monitor socket, cgroup layout), pve-cluster `gen_pve_ssl_key`, pve-common (task status,
  PATH), lxcfs (loadavg is opt-in), Proxmox Backup (32 characters, path parser, `--delete-groups`).
- `systemd-run --user` with and without the property: `AccuracyUSec` reads 1s and 1min.
- `systemctl is-system-running` on a degraded host exits 1; `date -u -d @<epoch> +%FT%TZ` prints the
  Z form.

Claims that rest on a single recorded measurement and say so in the text: the timer firing at
120 s, the bad port's loss and dBm figures, pve-container 6.1.18, `bash -lc` keeping the PATH. The
boot order loss and the `pve-ssl.key` repair are marked as read in the code only.

Gaps declined:
- A task that never ends, a `zfs destroy` that refuses, recovery of the stopped CT: general
  operation, not part of these traps.
- Thresholds for `cpu.pressure` and an interval for `nr_throttled`: no measured value exists.
- An old non-zero CRC count: the text already compares with a healthy port.
- `systemd-run` cancel step, the namespace list, the volume search: excerpt artifacts, present on
  the pages.

- [x] Step 0b: `skill_decisions.py show` run for the skill before the first edit; no rejected or
      removed decision is reversed and `check` reports no finding.
- [x] RED: coverage check of the pre-edit text (`git grep ... HEAD`): every added rule's key term
      has zero hits in the skill. A behavioural RED was replaced by this text check because the
      memory cascade on the authoring machine already teaches these lessons.
- [x] GREEN: application questions on `opus` (effort medium) with the edited text pasted inline, the
      dispatch ending in a `Skill gaps` section; every answer matched the text.
- [x] Every gap is closed or declined above.
- [x] The sentences changed for a gap were probed again on `opus` in two further rounds; after the
      last one only line breaks changed.
- [x] Width, fence, backtick, table cell and non-ASCII checks over the added lines printed nothing.
- [x] Every mechanism claim added was checked against the code, or is marked as measured or
      unproven.
- [x] No session narrative, private path or history line was added.

- [x] Decisions: none - reference facts and one correction, no recorded rule changed
- [x] Weak tier: the same text on `haiku`, text only, 8 questions over the changed text of this
      group, 8 answered as the text says, each with a quote found in the text. Gaps it named are
      limits the text states or choices left to the reader; none asked for a change.
