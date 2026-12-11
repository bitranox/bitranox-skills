# Checklist: infra-proxmox - contribution batch 2026-12-11

- [x] Change: CT-start row extended with the run_buffer status-as-errno reading (116 = ESTALE); new
      references/ct-start-stale-bind-mount.md (stat loop, remount, major:minor check, nosharesock,
      holder lookup); new host-networking.md section on snapshots that still name a re-roled bridge,
      with an awk sweep; two routing rows.
- [x] Entries: E003, E004, E182
- [x] Decisions: none - additions only; show listed no rule they touch
- [x] Verified:
  - Perl `die` exit status equals errno, and ESTALE is 116: run locally (perl, os.strerror(116)).
  - awk snapshot sweep: run against a scratch conf with a live and a snapshot section.
  - nosharesock superblock reuse (E004) and the snapshot-keeps-old-bridge behaviour (E182):
    inherited, not re-run (need a Proxmox node and a CIFS share).
- [x] GREEN probe (haiku, text-only): Applied: read 116 as ESTALE, remounted and compared the device
      number, looked up the holder, swept snapshot sections before re-roling vmbr0. Quote: "116 is
      ESTALE, a stale NFS/CIFS host path under an `mpN` bind mount". Gaps (no preference between
      nosharesock and stopping the holder) left as written: both are valid.
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check infra-proxmox`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
