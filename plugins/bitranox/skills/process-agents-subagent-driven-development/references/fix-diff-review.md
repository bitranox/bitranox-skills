# Fix-diff review: the dispatch

The section "Fix-Diff Review" of SKILL.md says why this review runs and what happens with its
findings. This page holds its dispatch.

**Which round.** Dispatch it after the last fix round of the run has committed, retry included:
normally the failure-modes review's; when that review left nothing to fix, the last earlier round
that committed; when no round committed, skip it and say so in the final message.

**The agent.** One fresh `opus` agent at effort `medium`, read-only on the checkout, with the
read-only wording of "Constructing Reviewer Prompts" and the pasted "Severity rubric".

**Inputs, each by path:**

- a review package of that round's diff from its REAL parent, the commit the round's first fixer
  started from, to HEAD, so a retry is inside it (never `HEAD~1`, which drops all but its last
  commit);
- the confirmed findings that round answered;
- the source design and the plan at HEAD;
- the decisions of "Dedicated Skill Reviews": `USER-DECISIONS.jsonl` at the main checkout's root,
  `.bitranox/sdd/decisions.md` and `EXECUTION-USER-REVIEW.md`, each when present.

**Its instructions:**

1. Load `bitranox:coding-consistency` and follow its section "When you review the change" over
   that diff only, the code it touches included. Name its `SKILL.md` path as well, for a reviewer
   that cannot load a skill by name.
2. Check each fix against the finding it answers: an outcome dropped, a sibling path left
   unchanged, a comment, docstring or doc the fix made stale, a literal standing in for a
   configured value.
3. Rate every finding on the pasted severity rubric and write the findings to a file in a
   directory you created with `mktemp -d` outside the worktree; report its path.
