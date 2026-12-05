# skill-writer checklist - net-tailscale (Windows client, tailnet ACL policy, device audit)

- [x] Change: scope widened from Linux/container to also a Windows client, tailnet ACL policy and
      device audit. New "On Windows" section, new "Tailnet policy and device audit" section, three
      Common-mistakes rows, a new reference page `references/acl-policy.md`, and a description
      and When-to-use list naming the new triggers.
- [x] Decisions: d-20261204-7633a577
- [x] Step 0b: `skill_decisions.py show net-tailscale` printed nothing (no ledger before this).
- [x] Description measured with `len()`: 858 characters (cap 1024); frontmatter parses with a
      YAML loader (`['description', 'name']`).
- [x] Facts checked: Tailscale kb/1337 (policy syntax) read: `autogroup:shared` is "any user who
      accepted a sharing invitation to your network", and the `"*"` src row includes it. The
      Windows behaviour, the policy-test behaviour and the API details rest on the contributing
      sessions' measurements with Tailscale 1.104.7 (inherited); they could not be re-run here
      without a tailnet.
- [x] RED (opus, haiku; old text): Windows 401 - opus diagnosed ownership from general knowledge,
      haiku guessed `tailscale set --operator`, neither knew `--unattended` from the skill, and
      opus warned the skill's only identity fix (the de-clone wipe) would harm the node. ACL - both
      tiers wrote the policy WITHOUT `autogroup:shared`. Audit - both cautious, neither had the
      lastSeen meaning.
- [x] GREEN (opus, haiku; edited files): Windows - run as the owning user, `--unattended`,
      `--auto-update=false`, no wipe. ACL - both listed `autogroup:shared`, proved validate with a
      false test, wrote with `If-Match`. Audit - both listed devices and asked the owner, deleted
      nothing. Cells: 2 tiers x 3 tasks x RED/GREEN.
- [x] Gaps from GREEN, decided: share DIRECTION was worded backwards ("devices shared INTO") -
      CLOSED, now "users of other tailnets who accepted a share of one of your devices", with
      the INTO direction named as governed by the owner's policy; rollback - CLOSED (write the
      saved text with the ETag of the policy now live); `autogroup:shared` defined only through
      `"*"` - CLOSED (defined directly); how to run a command as the desktop user from SSH -
      DECLINED, owned by compuse-ssh's interactive-session row; device-list and delete endpoints,
      exact test syntax, API base URL - DECLINED, the page points to Tailscale's API docs rather
      than freezing a field list; which `dst` share recipients get - DECLINED, the owner's policy
      choice.
- [x] Quote-back after the fix round (opus at medium effort, haiku): both quoted the direction,
      INTO-direction and rollback sentences verbatim; the remaining gaps were the ones closed or
      declined above.
- [x] Width and fence check over the added lines prints nothing but the one-line description
      field; ASCII only; examples use placeholders, no private hosts or addresses.
- [x] `skill_decisions.py check net-tailscale` reports 0 findings.
