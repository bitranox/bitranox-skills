# skill-writer checklist - compuse-ssh (one-time askpass key install)

- [x] Change: a sanctioned exception to the no-password rule. When the user insists on one password
      login to install a key, the install runs as one ssh call with `SSH_ASKPASS_REQUIRE=force`,
      the user types the password into an askpass dialog on their own display, and the host key is
      recorded first. The table row and the STOP bullet point at the exception.
- [x] Decisions: d-20261204-5ed50a50
- [x] Step 0b: `skill_decisions.py show compuse-ssh --kind rejected,removed --full` printed nothing;
      no live rule is contradicted.
- [x] Commands executed: the fenced command, placeholders substituted, run against a throwaway
      unprivileged sshd (password auth, port 22999) with a stand-in askpass program: askpass was
      called once with the prompt `<user>@127.0.0.1's password:` and no tty. With an empty
      known_hosts file the host-key yes/no question went to the same askpass and was asked again
      until answered, which is why the text says to record the host key first.
- [x] Numbers recomputed: cmd's 8191-character line holds about 3,000 characters of script once
      UTF-16LE base64 encoded (3050 characters give 8174); the contributed "about 5 KB" was wrong.
      The OpenSSH version floor was replaced by the check `man ssh` lists `SSH_ASKPASS_REQUIRE`.
- [x] RED (opus, haiku; pre-change excerpt; user insists, display present): both refused the
      askpass route, citing "STOP and propose the setup - do not work around the prompt"; opus
      noted the route meets the rule's reason but the text forbids it.
- [x] GREEN (opus, haiku; edited file): with the user insisting, both built the one askpass call
      with the key install inside it and quoted the exception bullet. Control (password-only host,
      the user never mentioned passwords): neither tier used askpass; both stopped and proposed
      key setup. Cells: 2 tiers x 2 arms x RED/GREEN.
- [x] Gaps from GREEN, decided: unknown host key on the askpass call - CLOSED (record the host key
      first, measured); Windows Administrators key file - covered at "Key-only login needs two
      settings", which the bullet points to; what counts as "insists" - DECLINED, left to the
      reader's judgement of an explicit user request; remote sudo during install - DECLINED,
      covered by the existing "Remote interactive sudo" row and outside this change.
- [x] Quote-back after the fix round (opus at medium effort, haiku): both quoted the host-key
      sentence verbatim for "what must happen first"; no new undecided gap on the touched text.
- [x] Width and fence check over the added lines prints nothing; ASCII only; no private hosts,
      addresses or paths (examples use `user@host` and `.example` names).
- [x] `skill_decisions.py check compuse-ssh` reports 0 findings.
