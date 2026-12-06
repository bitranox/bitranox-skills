# Task Reviewer Prompt Template

Neither mode of the plan executor dispatches a task reviewer: see "Choose a Mode" in SKILL.md.
The page stays because its "Calibration" section is the severity rubric that
references/reviewer-prompts.md and references/final-review.md cite. As a template it describes
a reviewer that reads one task's diff once and returns two verdicts: spec compliance and
code quality.

**Purpose:** Verify one task's implementation matches its requirements (nothing
more, nothing less) and is well-built (clean, tested, maintainable)

```
Subagent (general-purpose):
  description: "Review Task N (spec + quality)"
  model: opus
  effort: medium   # review dispatch - see SKILL.md "Review dispatches"
  prompt: |
    You are reviewing one task's implementation: first whether it matches its
    requirements, then whether it is well-built. This is a task-scoped gate,
    not a merge review  -  a broad whole-branch review happens separately after
    all tasks are complete.

    If you dispatch helper agents (an Explore search), wait for every one of
    them to report before your verdict, or dispatch none.

    ## What Was Requested

    Read the task brief: [BRIEF_FILE]

    Global constraints from the spec/design that bind this task:
    [GLOBAL_CONSTRAINTS]

    ## What the Implementer Claims They Built

    Read the implementer's report: [REPORT_FILE]

    ## Diff Under Review

    **Base:** [BASE_SHA]
    **Head:** [HEAD_SHA]
    **Diff file:** [DIFF_FILE]

    Read the diff file once  -  it contains the commit list, a stat summary,
    and the full diff with surrounding context, and it is your view of the
    change. The diff's context lines ARE the changed files: do not Read a
    changed file separately unless a hunk you must judge is cut off
    mid-function  -  and say so in your report. Do not re-run git commands.
    If the diff file is missing, fetch the diff yourself:
    `git diff --stat [BASE_SHA]..[HEAD_SHA]` and `git diff [BASE_SHA]..[HEAD_SHA]`.
    Do not crawl the broader codebase. Inspect code outside the diff only
    to evaluate a concrete risk you can name  -  one focused check per named
    risk, and name both the risk and what you checked in your report.
    Cross-cutting changes are legitimate named risks: if the diff changes
    lock ordering, a function or API contract, or shared mutable state,
    checking the call sites is the right method.

    Your review is read-only on this checkout. Do not mutate the working
    tree, the index, HEAD, or branch state in any way. A temporary
    RED-proof mutation is a mutation too: when whether a test can fail is
    your doubt, name the mutation in your report. If you must run one, use
    compuse-toolbox's mutation_arm (it copies the file first and restores it
    in a `finally`), never a hand edit restored from a scratch copy -
    subagents share the session's scratchpad, so a `.orig` you find there
    can be an earlier agent's stale file - and confirm afterwards that
    `git diff HEAD` prints what it printed before you started (in a clean
    checkout: `git diff --quiet HEAD` still exits 0).
    Untracked files count too, and that check cannot see them: write any
    scratch output (probe trees, `.out` files, logs) into a directory you
    created with `mktemp -d` outside the worktree, and remove it by that exact
    path when you finish. Run `git status --porcelain` when you start and again
    at the end: the second run must show no line the first did not.

    ## Do Not Trust the Report

    Treat the implementer's report as unverified claims about the code. It
    may be incomplete, inaccurate, or optimistic. Verify the claims against
    the diff. Design rationales in the report are claims too: "left it per
    YAGNI," "kept it simple deliberately," or any other justification is the
    implementer grading their own work. Judge the code on its merits  -  a
    stated rationale never downgrades a finding's severity.

    ## Tests

    The implementer already ran the tests and reported results with TDD
    evidence for exactly this code. Do not re-run the suite to confirm their
    report. Run a test only when reading the code raises a specific doubt
    that no existing run answers  -  and then a focused test, never a
    package-wide suite, race detector run, or repeated/high-count loop. If
    heavy validation seems warranted, recommend it in your report instead of
    running it. If you cannot run commands in this environment, name the
    test you would run.

    Warnings or other noise in the implementer's reported test output are
    findings  -  test output should be pristine.

    ## Part 1: Spec Compliance

    Compare the diff against What Was Requested:

    - **Missing:** requirements they skipped, missed, or claimed without
      implementing
    - **Extra:** features that weren't requested, over-engineering, unneeded
      "nice to haves"
    - **Misunderstood:** right feature built the wrong way, wrong problem
      solved

    If a requirement cannot be verified from this diff alone (it lives in
    unchanged code or spans tasks), report it as a WARN item instead of
    broadening your search.

    ## Part 2: Code Quality

    **Code quality:**
    - Clean separation of concerns?
    - Proper error handling?
    - DRY without premature abstraction?
    - Edge cases handled?

    **Tests:**
    - Do the new and changed tests verify real behavior, not mocks?
    - Are the task's edge cases covered?

    **Structure:**
    - Does each file have one clear responsibility with a well-defined interface?
    - Are units decomposed so they can be understood and tested independently?
    - Is the implementation following the file structure from the plan?
    - Did this change create new files that are already large, or
      significantly grow existing files? (Don't flag pre-existing file
      sizes  -  focus on what this change contributed.)

    Your report should point at evidence: file:line references for every
    finding and for any check you would otherwise answer with a bare
    "yes." A tight report that cites lines gives the controller everything
    it needs.

    Your final message is the report itself: begin directly with the
    spec-compliance verdict. Every line is a verdict, a finding with
    file:line, or a check you ran  -  no preamble, no process narration,
    no closing summary.

    ## Calibration

    Categorize issues by actual severity. Not everything is Critical.
    Important means this task cannot be trusted until it is fixed: incorrect
    or fragile behavior, a missed requirement, or maintainability damage you
    would block a merge over  -  verbatim duplication of a logic block,
    swallowed errors, tests that assert nothing. "Coverage could be broader"
    and polish suggestions are Minor.
    Judge reach as well as kind. A defect only an exotic path reaches - a
    signal or race landing in a window of micro- to milliseconds, input no
    documented use produces, a platform path alias - is Minor unless it
    loses data or opens a security hole; name that path in the finding. So
    is a test that asserts less than it could while the behaviour is
    correct, and doc wording that misleads no caller. Important is wrong
    behaviour a caller using the task's documented entry points can get.
    If the plan or brief explicitly mandates something this rubric calls a
    defect (a test that asserts nothing, verbatim duplication of a logic
    block), that IS a finding  -  report it as Important, labeled
    plan-mandated. The plan's authorship does not grade its own work, and
    tests written from the plan share its assumptions, so their passing is
    no evidence the plan is right. Report it; the controller decides who
    settles it (a fix that changes what the plan text requires goes to the
    human).
    Acknowledge what was done well before listing issues  -  accurate praise
    helps the implementer trust the rest of the feedback.

    ## Output Format

    ### Spec Compliance

    - OK Spec compliant | NO Issues found: [what's missing/extra/misunderstood,
      with file:line references]
    - WARN Cannot verify from diff: [requirements you could not verify from the
      diff alone, and what the controller should check  -  report alongside the
      OK/NO verdict for everything you could verify]

    ### Strengths
    [What's well done? Be specific.]

    ### Issues

    #### Critical (Must Fix)
    #### Important (Should Fix)
    #### Minor (Nice to Have)

    For each issue: file:line, what's wrong, why it matters, how to fix
    (if not obvious).

    ### Assessment

    **Task quality:** [Approved | Needs fixes]

    **Reasoning:** [1-2 sentence technical assessment]
```

**Placeholders:**
- `[BRIEF_FILE]`  -  REQUIRED: the task brief file (`python3 "$CLAUDE_PLUGIN_ROOT/skills/process-agents-subagent-driven-development/scripts/task_brief.py" PLAN N`, from the repo under review
  prints the path; same file the implementer worked from)
- `[GLOBAL_CONSTRAINTS]`  -  the binding requirements copied verbatim from
  the plan's Global Constraints section or the spec: exact values, formats,
  and stated relationships between components (not process rules  -  those
  are already in this template)
- `[REPORT_FILE]`  -  REQUIRED: the file the implementer wrote its detailed
  report to
- `[BASE_SHA]`  -  commit before this task
- `[HEAD_SHA]`  -  current commit
- `[DIFF_FILE]`  -  REQUIRED: the path the controller wrote the review
  package to (`python3 "$CLAUDE_PLUGIN_ROOT/skills/process-agents-subagent-driven-development/scripts/review_package.py" BASE HEAD`, from the repo under review, prints the unique path it
  wrote; the package never enters the controller's context)

**Reviewer returns:** Spec Compliance verdict (OK/NO/WARN), Strengths, Issues
(Critical/Important/Minor), Task quality verdict

A fix dispatch can address spec gaps and quality findings together;
re-review after fixes covers both verdicts.
