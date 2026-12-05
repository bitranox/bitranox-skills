# Tailnet ACL policy

Reference page of `net-tailscale` (see its SKILL.md, "Tailnet policy and device audit"). The
procedures below were measured on one tailnet with Tailscale 1.104.7; check `/api/v2` changes in
Tailscale's API docs before relying on a field name.

## An inbound-only node

ACLs are enforced by the RECEIVING node, so the tailnet policy is the right control for a node
others may reach but which may reach nothing. The default policy (`src: ["*"]`, `dst: ["*:*"]`)
cannot restrict a tag, because there are no deny rules: replace `"*"` in `src` by
`autogroup:member`, `autogroup:shared` (next section) and every `tagOwners` tag, give the
restricted tag only `autogroup:internet:*` if it may use exit nodes, and add policy `tests` in
both directions.

- Prove that `/acl/validate` runs the tests with one deliberately false test: it answers 200 with
  the message `test(s) failed`. A 200 alone is no proof the tests ran.
- Read the old policy first (`GET /acl` with `Accept: application/hujson`), keep its text for a
  rollback, and write with its `If-Match` ETag, so a concurrent edit is refused instead of
  overwritten.
- A tagged one-shot auth key comes from `POST /tailnet/-/keys`; its description must not contain
  `:` (400 "description had invalid characters").
- Verify with TCP probes from the node: tailnet targets time out, a LAN control connects.

## Keeping node shares working

When a policy replaces `"src": ["*"]` by `autogroup:member` plus tags, also list
`autogroup:shared`, the users of other tailnets who accepted a share of one of your devices:
`"*"` includes them and `autogroup:member` does not (Tailscale kb/1337), so without it every node
share silently stops working. The policy `tests` cannot prove it: the test engine resolves no shared
user into `autogroup:shared` (a real share recipient and a made-up address both get Drop, while
under `"*"` even a made-up address gets Accept). Devices shared INTO your tailnet are the other
direction: their owner's policy governs connections to them.

- Verify a share live: the recipient's device appears in `tailscale status` on the shared node
  only while the ACL lets it connect, so its absence is the tell.
- List a device's shares with `GET /api/v2/device/{id}/device-invites` (`accepted`,
  `acceptedBy.loginName`) before assuming which device a reported user sits on.

Roll back by writing the saved old policy text again, with the ETag of the policy now live (a
fresh `GET /acl`).

Measured: an allow-list change without `autogroup:shared` cut off four shared devices for a week.
