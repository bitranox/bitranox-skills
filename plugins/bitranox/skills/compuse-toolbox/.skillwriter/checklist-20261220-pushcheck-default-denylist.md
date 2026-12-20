# skill-writer checklist - compuse-toolbox (2026-12-20, pushcheck row: the default denylist)

Decisions: d-20261220-3ab06e1b

- [x] Step 0b: `show --kind rejected,removed --full` printed the rejected entries (a code
      decisions ledger, ci_wait's CI_RC= line, gate's --name help text); none is touched here.
- [x] RED, retrieval scenario (a private-name list at ~/.config/bitranox/security-denylist.txt,
      a bare `pushcheck --range origin/main..HEAD`): on the old row, opus and haiku both
      answered NONE to "are the names checked" and to "how would the report show it" ("A clean
      exit 0 therefore cannot show that your names were checked", haiku).
- [x] GREEN, same scenario, new row, opus and haiku: both answered yes when the repo has no
      `.security-denylist.local`, and quoted "the report names the list". 2 tiers x 2 arms.
- [x] Skill gaps from GREEN, each decided:
      - whether the two lists are merged: closed, the row says "one list, never merged".
      - what the report shows with no list: closed, the row says it "says none was read and
        private names went unchecked".
- [x] Re-probe on the final row, opus and haiku, three questions (both files, neither file,
      home file only): both answered all three by direct quote. Gaps from it, each decided:
      - which repo's local file a bare `--range` run reads: declined, `--repo` defaults to the
        cwd, stated by `pushcheck.py --help` ("the repository to check (default: cwd)").
      - an empty or unreadable repo file: declined, covered in `references/tools.md`, section
        `pushcheck`: "a file that is not UTF-8 text, or that yields zero terms, is refused with
        exit 2 rather than read as clean".
      - exit 0 with no list read: declined, the row's "says none was read and private names
        went unchecked" is the signal by design; a run with no list is not a refusal.
      - the same lookup under `--json`: declined, the lookup does not depend on the output
        mode (`main()` resolves the list before `_emit`), and `data.denylist` names it.
- [x] The row's claim was run with a scratch HOME on a public-visibility range adding
      "deploy to acme-db01": no list gave rc 0 and "denylist    none (pass --denylist-file, or
      create ~/.config/bitranox/security-denylist.txt): private names are not checked"; with
      the home list holding `acme-db01` it gave rc 1, "denylist    <home list> (1 term)" and a
      `denylist` finding on a.md:1.
- [x] The added text is inside one existing table row, in the row's own one-line form.
