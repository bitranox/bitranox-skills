# Review: uvx floor names 0.3.11 (mirror of the tool repo's release)

Change: the five `uvx --from 'btx-skill-jev-judge>=0.3.10'` lines now read `>=0.3.11`. No other
text changes; the description is untouched.

- [x] Why the floor moves: the tool repo's `test_every_skill_floor_names_the_release_version`
      requires the skill to name the version it is released with (it failed on 0.3.10 against
      0.3.11), and this twin must match it. 0.3.11 reads `--set` values with pydantic-core
      instead of orjson.
- [x] Release order: the repo gate refuses the tool repo's push while its twin here differs, so
      this commit ships first and the tool repo releases 0.3.11 right after it; the floor
      resolves once PyPI serves 0.3.11, which the tool repo's release step waits for.
- [x] Count: `grep -c "btx-skill-jev-judge>=0.3.11" SKILL.md` is 5 on both sides, 0.3.10 is 0.
- [x] `JEV_JUDGE_FLOOR` in meta-self-improve/jev_shadow.py follows to 0.3.11; its pin test
      (`-k floor` in meta-self-improve/tests) passes with it raised.
- [x] Mirror: `repo-gate.py --mirror-of` reports the pair in sync after this change, and
      `diff -r -x .skillwriter` differs only in the `name:` line.
- [x] No behavioural probe arm: a version floor carries no instruction a reader could follow
      differently; the evidence is the count and the mirror check above.

Decisions: none - the floor follows the release mechanically, as the 0.3.8 floor did
