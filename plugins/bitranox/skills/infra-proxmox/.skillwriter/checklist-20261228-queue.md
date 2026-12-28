# infra-proxmox: PBS from the CLI, one critical cluster node, read-only containers

New pages: `references/pbs-from-the-cli.md`, `references/cluster-one-critical-node.md`,
`references/lxc-readonly-rootfs.md`. New sections: bridge options through the API and trunk NICs
(`host-networking.md`), clone credentials and the network of a running container
(`restored-guest-identity.md`), shrinking a single-disk pool (`zfs-guest-disks.md`). Short rows in
SKILL.md route to them.

Executed before GREEN:
- Pool shrink on file vdevs in `/dev/shm`: remove, re-add smaller, scrub 0 errors, data hash equal.
- The `sgdisk` line on an image file: pool partition 32 GiB smaller, partition 4 of 32.0 GiB.
- `generate-token | sed`: one line of 36 characters; `user create` without a password, `cert info`.
- The hookscript with a stand-in `zfs`: off at `pre-start`, on at `post-start`, rc 0 otherwise.
- The PBS attach, traffic control, votes and join sequences on real nodes (PVE 9.3, PBS 4.2).
- `pvesh set network`: `update_network` read on pve-manager 9.3.1 and its merge replayed through
  `PVE::INotify`; omitted options stay, the method becomes `manual` without the address.
- Read in the source: `trunks` and `tag` in `PVE/Network.pm`, description and `unusedN` on rollback
  in `PVE/AbstractConfig.pm`, the cleared device rules in LXC's `userns.conf`.

Taken from recorded measurements, not repeated: the LVM recipe, the read-only root file system,
the pending nameserver, `ssh-keygen -A` in a chroot, the limits of `protection`.

Gaps declined:
- PBS mail: the test proves delivery, not that a failing job reports. Job notification settings
  are in the PBS manual.
- The size rule for the temporary vdev: two measured values exist, no formula.
- Thin and striped LVM volumes: named as not covered.
- Revoking an exposed token: general credential handling, not a Proxmox trap.
- The version line of SKILL.md against measurements on later releases: each page names its own.

- [x] Step 0b: `skill_decisions.py show` ran before the first edit; the skill has no rejected or
      removed decision, and `check` reports no finding.
- [x] RED: 17 questions on `opus` and `haiku` against the text at HEAD. Neither tier found the
      disabled attach, the bandwidth rule, the mail address, the vote count's price, the snapshot
      loss, the seed backup or the read-only pattern; `haiku` answered NONE for most.
- [x] GREEN: the same 17 questions on both tiers with the new text: all answered, no quote
      mismatch.
- [x] Every gap is closed or declined above.
- [x] The changed passages were probed again on both tiers with 8 questions, and the vote-based
      reboot check and the lost token with 2 more: 5 votes, quorum 3, own votes 3 is refused by both
      tiers. Both named the node-based quorum formulas as a contradiction; they now count votes.
- [x] Width, non-ASCII and history checks over the added lines printed nothing; addresses are
      documentation values.
- [x] Decisions: d-20261228-1e0974dd, d-20261228-e34e2183, d-20261228-822f1e95, d-20261228-25933274, d-20261228-7d226de5, d-20261228-ab5ec27b
