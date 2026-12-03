# Snort suppressions: the rule identity, the scope, and writing one

Read from SKILL.md's Common mistakes, which gives the three-part fix for a Snort block. This page
covers the suppression part of it.

## The rule identity and the scope

- Suppressing by SID alone. A Snort rule is its generator and signature together: `snort why`
  prints `GID:SID` (`125:9` for one ftp_telnet preprocessor alert; each preprocessor has its own
  GID), and `fixsteps` and `verify` take it as `--sid 125:9`. A bare `--sid 9` means `gen_id 1`,
  a different rule, so the suppression is a no-op and the block comes back; both verbs say when
  they assumed `gen_id 1`. Given only a SID, run `snort why <ip>` for the GID before writing the
  fix. If it finds no alert, the GID is unknown: do not fill in 1 or a GID from another alert.
- Reading a scoped suppression as a full one. `suppress gen_id 125, sig_id 9` silences the rule
  for every address; adding `track by_src, ip <address or CIDR>` (or `track by_dst`) silences it
  only for alerts with that address on that side, so every other address can still be blocked.
  `snort verify` prints the scope of each matching line and counts a scoped one only for the
  addresses you name with `--ip <blocked address>` (repeatable) or `--cidr`; without them it
  answers NO. A named address (or range) outside every scoped line reads NO. One inside a line's
  address or CIDR reads yes and names the side it is covered on: a `by_dst` yes still leaves the
  alerts with that address as source blocking. An `ip` holding a variable or a `!` negation is
  not evaluated and also reads NO. With `--cidr`, `fixsteps` prints the scoped form as a pair,
  `track by_src` and `track by_dst`, because the range can be either side of the alert.

## Writing the suppression

`snort suppress --sid GID:SID [--list NAME] [--ip CIDR]` writes `suppress gen_id G, sig_id S` into a
Snort suppress list in `config.xml` (`installedpackages/snortglobal/suppress/item`, the GUI's
Services > Snort > Suppress). It refuses a bare SID. Without `--list` it takes the only list and
refuses when there are several, naming them; it refuses a list that no enabled Snort interface uses,
because a line there suppresses nothing. `--ip CIDR` writes the scoped pair, `track by_src` and
`track by_dst`. A line the list already holds is not written again (exit 0).

Like every verb that edits `config.xml` it is a dry run until `--apply`, which snapshots first.
It then resyncs Snort, reloads each enabled interface that uses the list, and checks that the
running instance's suppress file holds the rule; when it does not, it exits 2 saying the line is
already in `config.xml`. `snort verify --sid` reads the same file later.
