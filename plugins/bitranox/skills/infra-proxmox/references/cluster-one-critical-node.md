# Clusters: one node that must start alone, and joining a node that holds a container

Back to the index: `../SKILL.md`. Commands and requirements: `../ch05-cluster-manager/_index.md`.
Measured on PVE 9.3 with three nodes.

## The node with the only firewall gets the majority alone

A node without quorum starts no guest, and `/etc/pve` is read-only there. With equal votes, the node
that runs the only firewall or router VM cannot start it while the other nodes are off, and after a
power cut nobody can reach the site to help. Give it more votes than all others together:

```bash
pvecm create <cluster> --votes 3 --link0 <LAN address>              # on the firewall's node
pvecm add <its address> --use_ssh 1 --votes 1 --link0 <LAN address> # on each other node
```

- Prove it: stop corosync on ALL other nodes (with a timer that starts it again), then
  `pvecm status` on the firewall's node must say `Quorate: Yes` and a file must be
  writable in `/etc/pve`.
- The price: while that node is off, the others have no quorum. Running guests go on, none
  starts. `pvecm expected 1`, run on one of those others, lifts that by hand.
- Use no HA then: a node with HA guests that loses the quorum resets itself.
- Keep Corosync on the local network, never on a VPN that needs the firewall VM.
- When a node is added, raise the votes so that the rule still holds. In an existing cluster the
  number is `quorum_votes` in the node's entry of `/etc/pve/corosync.conf`; edit that file as
  `../ch05-cluster-manager/_index.md` describes (a copy, `config_version` raised, then moved).
- Quorum counts VOTES, not nodes: more than half of `Total votes` in `pvecm status`.

## Join a node that already holds a container, without backup and restore

`pvecm add` refuses a node that has guests, because `/etc/pve` is replaced and guest IDs could
collide. The disks are not touched. The ID must be free in the cluster
(`pvesh get /cluster/nextid --vmid <id>` there fails when it is taken). Then:

1. Save `/var/lib/pve-cluster/config.db` and a tar of `/etc/pve` outside `/etc/pve`.
2. Add the node's own storages to the CLUSTER, limited to it: `pvesm add ... --nodes <node>`. Its
   own `storage.cfg` is lost. The same goes for users, tokens and backup jobs. Copy the password
   file of a PBS or CIFS storage to the cluster's `/etc/pve/priv/storage/`.
3. `pct shutdown <id>`, then `mv /etc/pve/lxc/<id>.conf /root/`.
4. `pvecm add ...` (above), and wait for `Quorate: Yes`.
5. `cp /root/<id>.conf /etc/pve/nodes/<node>/lxc/`, put `/etc/pve/firewall/<id>.fw` back from the
   tar if there was one, then `pct start <id>`.

The container was down for 26 seconds. Its snapshots stay, since they are sections of the same file.
A second factor configured for `root@pam` in the cluster applies to the web login of the new
node too.
