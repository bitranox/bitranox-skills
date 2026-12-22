#!/usr/bin/env python3
"""PreToolUse(Bash|PowerShell|Edit|Write|MultiEdit|NotebookEdit|Monitor) nudge: when a tool call looks like a hand-rolled chore
that the local toolbox already has a tested tool for, inject a non-blocking additionalContext
pointer ("use the jig") - once per tool per session. Silent if the toolbox (or the specific tool)
is not installed.

Why: the local toolbox only helps if the model remembers it BEFORE hand-rolling. A chore hides in
one of two places - a Bash one-liner (the command line) or a script authored via Write/Edit (the
file CONTENT). Scanning only Bash left a blind spot: writing the same logic into a .py file and
running it slipped past. So we scan the new text of Write/Edit/MultiEdit too, against the same
signatures. This catches the hand-roll at the moment it reaches for the raw materials and points at
the tool - the closest thing Claude Code offers to "a supervisor noticing and saying: we have a
tool for that". additionalContext reaches the model as a system-reminder (probe-verified), never
blocks.
"""
import ast
import json
import os
import re
import sys
from pathlib import Path

# Shared with the other command-scanning guards: a heredoc body is DATA, and scanning it makes a
# guard fire on prose that merely mentions the chore it watches for. Re-exported so callers and
# tests can keep reaching it as `toolbox_nudge.strip_heredoc_bodies`.
from hook_event import parse_pre_tool_use
from shell_text import (  # noqa: F401
    blank_unexpanded_text, heredoc_bodies, is_shell_tool, strip_heredoc_bodies,
)

import claude_paths
import splice_span

# How far apart the two halves of a two-part rule may sit. These rules also scan AUTHORED text (a
# Write body, an Edit), so an unbounded `.*` under re.S joined a `cargo build` on line 1 to a
# `| grep` 200 lines later. A PIPELINE lives on one logical line - a backslash continuation joins
# lines, nothing else does. A hand-rolled JSONL READER is a few lines of script, so it gets a window
# of about twenty lines: replayed over the recorded Write/Edit bodies, 800 characters kept 185 of
# 220 firings, and the ones it dropped were mostly a `.jsonl` mention kilobytes away from a
# `json.loads` of some other file.
_ONE_LOGICAL_LINE = r"(?:[^\n\\]|\\.|\\\n)*"

# The one reason both hand-rolled-arm rules (an authored script, an inline `sed -i` command) give.
# It carries the two usages a reader would otherwise have to find: `--battery` for many labelled
# arms, and a SCRATCH COPY for an arm that must run the whole suite - the jig takes its paths
# relative to the directory it is run from, so running it inside a copy of the tree (`git archive
# HEAD | tar -x -C DIR`, then cd there, with `--python PATH`) leaves the real tree untouched.
_HAND_ROLLED_ARM_WHY = (
    "hand-rolling a mutate-then-pytest arm (edit a source, run the test, put the file back): it "
    "applies exact anchors, restores from a copy it took first and names the failing assertion; "
    "`--battery arms.json` runs many labelled arms, and for an arm that must run the full suite, "
    "run it from inside a scratch copy of the tree with `--python PATH`")
_SCRIPT_WINDOW = r".{0,800}"


def _names_referenced(text, names):
    """True when `text` expands any of `names` as `$name` or `${name}`."""
    return bool(names) and re.search(
        r"\$\{?(?:" + "|".join(map(re.escape, sorted(names))) + r")\b", text) is not None


# Named because `_RepoSweep` defers to them as well as listing them as rules. A push is a
# STATEMENT, so it is anchored to where a statement starts: a line start (multi-line, since a
# command is often several lines) or a separator, then any run of the words that open a statement
# without being one - `if`, `then`, `elif`, `else`, `do`, `while`, `until`, `!`, a subshell `(` or
# a group `{`. Each keyword must itself follow the anchor, so `echo if git push` stays prose; a
# push under `if` (a loop pushing each repo only when its check passes) was un-nudged while the
# anchor took `do` alone. Environment prefixes (`LC_ALL=C`, `env -u X`) and git's own global
# options (`git -C <repo> -c k=v`) may sit between that anchor and `push`. Measured over 79,213
# recorded calls: a push on a later line or behind one of those prefixes was about 30 un-nudged
# pushes. Quoted option values reach this pattern blanked to spaces, hence the quoted alternatives.
# The blanks between the anchor and `git` never cross a newline: a newline there is itself a line
# start the anchor matches, so the verdict is the same, while `\s` let every line start of a run
# of blank lines (a blanked heredoc) rescan the whole run - quadratic in the command's length.
_PUSHCHECK_RX = re.compile(r"(?m)(?:^|[;&|])[^\S\n]*"
                           r"(?:(?:if|then|elif|else|do|while|until|!)[^\S\n]+|[({][^\S\n]*)*"
                           r"(?:(?:[A-Za-z_]\w*=\S*|env(?:\s+-u\s+\w+)*)[^\S\n]+)*"
                           r"git(?:\s+-[Cc]\s+(?:[^\s'\"]|'[^']*'|\"[^\"]*\")+)*\s+push\b"
                           r"|\bmake\s+push\b|\bgh\s+pr\s+create\b")
_CI_WAIT_RX = re.compile(r"\bgh\s+run\s+(?:watch|list|view)\b|\bgh\s+pr\s+checks\b")


class _PollBody:
    """A shell loop that sleeps and whose body matches `inner` - a hand-rolled wait.

    The body runs from `do` to the first `done`. Scanned forward once, each search starting where
    the last body ended, because a single regex over header, body and content backtracks for
    minutes on a long command, and this hook runs before every call.

    Regex-shaped on purpose, like `_RepoSweep`: `match_tool` needs nothing but `.search(text)`.
    """

    _DO = re.compile(r"(?m)(?:^|[;\n])[^\S\n]*do\b")
    _DONE = re.compile(r"\bdone\b")
    _SLEEP = re.compile(r"\bsleep\s")
    _BODY_CAP = 4000

    def __init__(self, inner):
        self._inner = re.compile(inner)

    def search(self, text):
        start = self._DO.search(text)
        while start:
            limit = min(len(text), start.end() + self._BODY_CAP)
            done = self._DONE.search(text, start.end(), limit)
            end = done.start() if done else limit
            body = text[start.end():end]
            found = self._inner.search(body) if self._SLEEP.search(body) else None
            if found:
                return found
            start = self._DO.search(text, end)
        return None


class _RepoSweep:
    """A loop over REPOS asking each one for its state - git_state's chore.

    Recognised by the loop variable being the `git -C` target, not by the subcommand: the same
    sweep asks for the branch or the ahead/behind count as often as for `status`, while a loop
    over commits or files inside ONE repo uses `git -C` too and is not the chore. The target is
    usually DERIVED first (`d=/srv/$r; git -C $d status`), so a variable assigned from a loop
    variable counts as one. Only the questions git_state answers count - branch, sync, dirty -
    which leaves out history (`log -p`), remotes and "which repo is this" (`rev-parse
    --show-toplevel`); `log` counts only over an upstream range.

    A sweep that also pushes or waits on CI is left to that rule: the push or the CI result is
    the question it has to answer. That is decided here rather than by list order because this
    rule must still outrank `claim_check`, which sits in the same list - replayed, real sweeps
    carrying an incidental `grep -c` were otherwise handed to it.

    Known wrong shape: the same sweep run on REMOTE hosts inside an ssh command string reads
    identically from here, and git_state cannot reach those repos. Replayed over the recorded
    Bash calls it was 3 of the firings; telling it apart needs the quoting, not a pattern.

    Regex-shaped on purpose: `match_tool` needs nothing but `.search(text)`.
    """

    _LOOP = re.compile(r"\bfor\s+([A-Za-z_]\w*)\s+in\b"
                       r"|\bwhile\s+(?:IFS=\S*\s+)?read\s+(?:-r\s+)?([A-Za-z_]\w*(?:[ \t]+[A-Za-z_]\w*)*)")
    _ASSIGN = re.compile(r"(?<![\w$-])([A-Za-z_]\w*)=(\"[^\"]*\"|'[^']*'|[^\s;&|]*)")
    _GIT_C = re.compile(r"\bgit\s+-C\s+(\"[^\"]*\"|'[^']*'|[^\s;&|]+)\s+(?:-c\s+\S+\s+)*"
                        r"([a-z][a-z-]*)([^\n;&|]*)")
    _STATE = frozenset({"status", "rev-parse", "rev-list", "branch", "symbolic-ref"})
    # A range joins two revisions with no space, so a prose ellipsis (" ...") is not one.
    _UPSTREAM_RANGE = re.compile(r"@\{u(?:pstream)?\}|[\w}~^]\.{2,3}[\w@]")
    _REPO_IDENTITY = re.compile(r"--(?:show-toplevel|git-dir|absolute-git-dir|git-common-dir"
                                r"|is-inside-\w+|show-prefix|show-cdup)\b")

    def __init__(self, defer_to=()):
        self._defer_to = tuple(defer_to)

    def _loop_names(self, text):
        names = set()
        for single, many in self._LOOP.findall(text):
            names.update((single or many).split())
        grew = bool(names)
        while grew:
            before = len(names)
            names.update(name for name, value in self._ASSIGN.findall(text)
                         if _names_referenced(value, names))
            grew = len(names) > before
        return names

    def _asks_state(self, sub, rest):
        if sub == "log":
            return self._UPSTREAM_RANGE.search(rest) is not None
        if sub == "rev-parse":
            return self._REPO_IDENTITY.search(rest) is None
        return sub in self._STATE

    def search(self, text):
        if any(rx.search(text) for rx in self._defer_to):
            return None
        names = self._loop_names(text)
        if not names:
            return None
        for hit in self._GIT_C.finditer(text):
            target, sub, rest = hit.groups()
            if _names_referenced(target, names) and self._asks_state(sub, rest):
                return hit
        return None


# A test-runner name as a whole word, optionally with its first letter bracketed so the grep cannot
# match its own command line (`[p]ytest`, `[b]mk`).
_SUITE_NAME = r"(?<![\w-])\[?(?:p\]?ytest|p\]?y\.test|b\]?mk)\b"


class _ListGrep:
    """A `grep` reading FIXED-STRING patterns from a FILE (`-F` and `-f`), next to a diff or a
    file named as a private list - a hand-rolled "does this change add a listed name?".

    That grep reads every line of the list as a pattern, so a bare `#` comment matches every
    `#` and a `name==>replacement` rule is searched whole and never matches the name. `-v` and
    `-x` are left out: with those the same flags are a set difference between two file lists,
    which is a different chore. Priced through this hook over the transcript corpus: 4 of
    131,982 Bash calls, three of them hand-rolled redaction scans and one prose describing exactly
    that trap (before `-v`/`-x` were left out it was 7, the other three set differences); 5 of
    7,383 Write bodies, all text spelling out the same grep; 0 of 11,072 Edit fragments.

    Regex-shaped on purpose: `match_tool` needs nothing but `.search(text)`.
    """

    _GREP = re.compile(r"\bgrep\b([^\n|;&]*)")
    _CONTEXT = re.compile(r"redact|denylist|deny-list"
                          r"|\bgit\s+(?:-C\s+\S+\s+)?(?:diff|log\s+-p|show)\b")

    @staticmethod
    def _flags(args):
        flags = set()
        for tok in args.split():
            if tok == "--fixed-strings":
                flags.add("F")
            elif tok == "--file" or tok.startswith("--file="):
                flags.add("f")
            elif tok.startswith("-") and not tok.startswith("--"):
                flags.update(tok[1:])
        return flags

    def search(self, text):
        if not self._CONTEXT.search(text):
            return None
        for hit in self._GREP.finditer(text):
            flags = self._flags(hit.group(1))
            if {"F", "f"} <= flags and not flags & {"v", "x"}:
                return hit
        return None


# A hand-rolled conflict RESOLVER: all three markers inside one line - the regex or the split a
# resolver is built around - and a write-back. A marker scan names the three markers on one line
# too (`grep -n '^<<<<<<< \|^=======$\|^>>>>>>> '`) but writes nothing, so the write is what
# separates the two. Listed ahead of conflict_scan's broad `<{7}` and again in the authored rules,
# because a resolver is usually authored in a heredoc body, which only those rules read.
_CONFLICT_RESOLVER_RX = re.compile(
    r"(?s)\A(?=.*<{7}[^\n]{0,160}?={7}[^\n]{0,160}?>{7})"
    r"(?=.*(?:write_text\(|\.write\(|open\([^)\n]*[\"']w|os\.replace\())"
    r"(?!.*conflict_resolve)")
_CONFLICT_RESOLVER_WHY = (
    "resolving merge-conflict hunks with a hand-written regex and write-back, where a pattern "
    "spanning two hunks, a diff3 base section or CRLF lines go wrong silently - it applies a rule "
    "per hunk (ours/theirs/both/both-theirs-first/base/file:), refuses what it cannot place and "
    "re-scans the result")

# (regex over the command, tool name, one-line "why"). First match wins. STRONG signatures only, to
# keep false positives + noise low; the per-session dedup then nudges each tool at most once.
_RULES = [
    (_CONFLICT_RESOLVER_RX, "conflict_resolve", _CONFLICT_RESOLVER_WHY),
    (re.compile(r"<{7}|>{7}"), "conflict_scan", "scanning for git conflict markers"),
    (re.compile(r"\.jsonl\b" + _SCRIPT_WINDOW + r"(?:json\.loads|json\.load|for line in)"
                r"|(?:json\.loads|json\.load)" + _SCRIPT_WINDOW + r"\.jsonl", re.S), "jsonl_grep",
     "parsing a JSONL transcript by hand"),
    # Timing a plugin's hooks by hand: text that sets CLAUDE_PLUGIN_ROOT (the variable a hook
    # command needs to run outside Claude Code) and reads a clock. Priced with guard_replay over
    # the transcript corpus: 2 of 13,281 Write bodies, both hand-rolled hook benches; 2 of 252,208
    # Bash commands, both per-hook timing loops in a heredoc, which this hook strips before
    # matching, so in practice it fires on authored scripts. CLAUDE_PLUGIN_ROOT= alone fired 9
    # Bash commands, mostly router and recall probes that time nothing.
    (re.compile(r"(?s:\A(?=.*CLAUDE_PLUGIN_ROOT\s*=)"
                r"(?=.*(?:perf_counter|\btime\s|hyperfine|\bdate\s\+%s%N|\$EPOCHREALTIME|timeit)))"),
     "hookbench",
     "timing a plugin's hooks by hand: it starts each event's hooks the way Claude Code does, "
     "interleaves the arms, and runs them in a throwaway home (HOME, USERPROFILE, APPDATA, XDG_*) "
     "so a hook cannot act on the real machine"),
    # Shipping a tree to a WINDOWS host and running pytest there: an scp to a drive path in a
    # command that also runs pytest, or an ssh into cmd.exe's `cd /d` that runs pytest. Before
    # `fleet_ssh`, which claims any `ssh ... BatchMode=` line: the cmd.exe traps (an `if ... &`
    # that swallows the mkdir, a forward-slash scp destination) are what this one-liner gets
    # wrong. pytest is required: priced over the transcript corpus, an scp to a drive path alone
    # fired 791 times, mostly a .ps1 copied over to run or a log copied back.
    (re.compile(r"(?s:\A(?=.*\bscp\b[^\n]*[\w.-]:['\"]?[A-Za-z]:[\\/])(?=.*\bpytest\b))"
                r"|\bssh\b[^\n]*\bcd\s+/d\b[^\n]*\bpytest\b"), "winpytest",
     "copying a repo to a Windows host and running its tests there over ssh"),
    # A poll whose body reads a REMOTE log over ssh. Before `fleet_ssh`, which claims every ssh
    # one-liner: that jig fixes the connection, while the question here is whether the remote job
    # finished, died or only became unreachable. A loop that waits for a host to answer or for a
    # VM state is not claimed, so a log name or an `RC=` line must be visible. Priced over 321,240
    # Bash calls: ssh in any polling loop fired 208 times and 72 of those read a log; asking for
    # the visible log leaves 10, in 6 sessions. Most single-quoted remote commands are blanked
    # before matching, so this misses more waits than it claims.
    (_PollBody(r"(?s)\bssh\s.{0,600}?(?:\.log\b|\bRC=)"),
     "remote_wait", "polling a remote log over ssh until the job there finishes"),
    # Names the SHIPPED tool, not the local `sshf.py` twin it was contributed from: the gate
    # below sweeps shipped scripts, so a rule naming only the local name left `fleet_ssh`
    # reading as unrouted forever, and anyone without that local file got silence. Shell-only
    # (see `_SHELL_SCOPED_IN_RULES`): a test file whose string literals hold `ssh -o BatchMode=yes
    # host ...` is data, not a one-liner being built (it fired on exactly that Write, 2026-10-19).
    (re.compile(r"\bssh\b[^|]*(?:StrictHostKeyChecking|anyhost_nopass|BatchMode=)"), "fleet_ssh",
     "building an ssh fleet one-liner"),
    (re.compile(r"(?:cargo (?:build|test|clippy)|gh run (?:view|watch))\b" + _ONE_LOGICAL_LINE
                + r"(?:\|\s*(?:grep|sed|awk)|2>&1)"), "ci_triage",
     "hand-piping a build/CI log for errors"),
    (_RepoSweep(defer_to=(_PUSHCHECK_RX, _CI_WAIT_RX)), "git_state",
     "checking git branch/status across repo(s)"),
    (re.compile(r"git rev-parse --abbrev-ref HEAD"), "git_state",
     "checking git branch/status across repo(s)"),
    # Before procsig and claim_check, which would otherwise take a `pgrep` or `ps | grep -c`
    # for pytest: the question asked there is "is a suite already running in this checkout?",
    # which suite_busy answers per checkout and worktree without matching its own shell. Only
    # `pgrep` and `ps | grep` - a `pkill` is killing, which stays procsig's. Priced through this
    # hook over the transcript corpus: 260 of 131,968 Bash calls (0.20%), every one read and every
    # one a check for a running pytest or bmk; 10 of 7,383 Write bodies and 1 of 11,071 Edit
    # fragments, plans and handovers spelling out that same hand-rolled check.
    # The names may carry the bracket trick (`[p]ytest`, `[b]mk`). A `ps | grep` that reads an
    # empty table as FINISHED is the backstop chore (absence is not success) and is left to it.
    (re.compile(r"(?!.*\|\|\s*\{?\s*echo\s+[\"']?(?:FINISHED|DONE|finished|done)\b)"
                r"(?:\bpgrep\b[^\n|;&]*" + _SUITE_NAME
                + r"|\bps\b[^\n|;&]*\|\s*grep\b[^\n|;&]*" + _SUITE_NAME + r")"), "suite_busy",
     "checking by hand whether a test suite is already running in this checkout"),
    (re.compile(r"\b(?:pkill|pgrep)\s+[^\n]*-f\b"), "procsig",
     "hand-rolling pgrep/pkill -f (self-match risk)"),
    (re.compile(r"\bip\s+neigh\b|getent\s+hosts\s+OVM-|tcpdump[^\n]*\btap"), "guestip",
     "resolving a guest IP by hand"),
    (re.compile(r"/var/log/openvmm/"), "ovmlog", "reading an openvmm per-VM log by hand"),
    # Before claim_check, which takes any `grep -c`: the hand-rolled redaction scans in the
    # record were all `grep -icFf <list>`, and claim_check cannot parse the list's comments and
    # `==>` rules either.
    (_ListGrep(), "redaction_scan",
     "grepping a diff against a private name list with -Ff, where a `#` comment matches every `#` "
     "and a `name==>replacement` rule never matches the name"),
    # LAST, so a more specific rule above keeps its own shape. A `grep` carrying -c/-l/-L is being
    # asked "is this THERE?", and its NEGATIVE answer is the one that cannot be trusted: `grep -c`
    # exits 1 on zero and prints file:count under -r, `-l` prints nothing for both "absent" and
    # "never looked". Each of those produced a confident false ABSENT in one session. The pipe and
    # semicolon exclusions keep the flag search inside this command, so `... | wc -l` is not read as
    # grep's own flag.
    (re.compile(r"\bgrep\b[^\n|;&]*?\s-[A-Za-z]*[clL]"), "claim_check",
     "deciding whether text is PRESENT from a raw grep count/list, whose negative cannot be trusted"),
]

# Rules for the tools that shipped without one. Kept in a second list so the measured, long-lived
# rules above are not reshuffled by an addition, and appended AFTER them so none of those loses its
# own shape. Every pattern here was priced over a frozen corpus of 79,052 authored calls from 493
# sessions and adjudicated against the calls it fires on - a match count cannot say whether a rule
# is right, because every hit matches by construction. The bar is the shipped `claim_check` rule,
# which already speaks in 57.6% of sessions: what disqualifies a rule is PRECISION, not volume
# (`newest` fired 2,591 times and none of the sampled firings was a which-is-latest question, so
# it ships narrowed to the sort-by-name shape that actually goes wrong).
#
# ORDER IS BEHAVIOUR: first match wins. `pushcheck` precedes `gate` because publishing something
# private outranks a masked exit status, and `ci_wait` precedes `backstop` because a CI poll loop
# carries both shapes and only one of them answers the question being asked.
#
# SHELL-ONLY is this LIST, not a field on the rule: every entry here describes a command being
# RUN, so the same words inside an authored file are a script being written rather than the chore
# itself. Unscoped, `git push` sitting in a Write body was the dominant firing of the pushcheck
# rule. A chore that is equally real when authored belongs in `_ANY_TOOL_RULES` below.
# Two spellings of one wait: a follow piped into grep, and a loop polling the file with `grep -q`
# (`until grep -q M F` / `while ! grep -q M F`). The loop needs `grep` as the loop condition's own
# command, so a readiness probe piped into grep (`until curl ... | grep -q ok`) is not claimed.
_MARKERWATCH_RULE = (
    re.compile(r"\btail\s+(?:-n\s*\S+\s+)?-[a-zA-Z]*[fF]\b[^\n|]*\|\s*grep\b"
               r"|\b(?:until|while\s+!)\s+grep\b[^\n;|&]*?\s-[a-zA-Z]*q"),
    "markerwatch", "waiting for a log line that says the run finished")

# A Monitor command IS a wait, so the shell rules (`backstop` above all) would fire on every one;
# only the marker it waits for can be wrong there. Measured over the transcript corpus: 45 of 399
# Monitor calls followed a log through grep, most matching a substring or ignoring case.
# Both spellings of one wait: a loop asking a pull request for its reviews or comments. Priced over
# 321,240 Bash calls: 13 firings, each one a wait for a reviewer that backstop or ci_wait drew.
_PRWATCH_RULE = (
    _PollBody(r"(?:\bgh\s+pr\s+view\b[^\n]*\b(?:comments|reviews)\b"
              r"|\bgh\s+api\b[^\n]*\b(?:pulls|issues)/[^\s/]+/(?:comments|reviews)\b)"),
    "prwatch", "waiting for a new review or comment on a pull request")
_MONITOR_RULES = [_PRWATCH_RULE, _MARKERWATCH_RULE]

_SHELL_ONLY_RULES = [
    (_PUSHCHECK_RX, "pushcheck",
     "about to push - whether this repo is public, and what the push would publish"),
    # Before ci_wait and backstop: such a loop often reads the checks too, and always sleeps.
    _PRWATCH_RULE,
    (_CI_WAIT_RX, "ci_wait", "waiting on CI for the commit you just pushed"),
    # The history search that asks whether later commits already did a backlog item: a date floor
    # and a pickaxe in one `git log`. Priced over 321,240 Bash calls: 18 firings in 14 sessions.
    (re.compile(r"\bgit\b[^\n;|&]{0,120}\slog\b(?=[^\n;|&]{0,300}\s--since)(?=[^\n;|&]{0,300}\s-[SG])"),
     "backlogcheck",
     "searching the history since a date for whether an item was already done"),
    # A follow that greps a log for a marker: `tail -f LOG | grep`, the shape a Monitor stream
    # takes, or an `until grep -q` poll loop. grep matches a substring anywhere in the line, so a
    # start banner, an echo of the waiter's own command or a case-folded neighbour answers early,
    # and anchoring the pattern (`grep -q '^RC='`) does not save an APPEND-ONLY log: on 2026-11-13
    # it matched an earlier run's RC line and returned in 10 s while the paid run went on. The
    # loop carries `backstop`'s sleep too, and is placed here, before it, because only markerwatch
    # (`--from end`) answers which run's marker counts. Priced over the transcript corpus: 417 of
    # 215,093 Bash calls in 59 sessions change answer (410 from backstop, 7 that drew no nudge as
    # their loop body waits with `timeout 3 tail -f /dev/null` instead of a sleep); a sample of
    # 25 read back was 25 marker waits on a log or task output.
    _MARKERWATCH_RULE,
    # Three shapes of one chore. A long `sleep`, a detached job, and the two measured as missing:
    # a polling loop whose `sleep` sits inside its body however short (a poll sleeps 3-6 seconds a
    # turn - about 38 recorded calls), and a process-table check that reads "gone" as "finished"
    # (28 calls), which a crash satisfies just as well. The loop body stops at `done`, so a sleep
    # after the loop ended does not make it a poll.
    (re.compile(r"\bsleep\s+\d{2,}\b|\bnohup\b|\bsetsid\b"
                r"|(?s:\b(?:until|while)\b[^\n]*?(?:;|\n)\s*do\b(?:(?!\bdone\b).){0,400}?"
                r"\bsleep\s+\d)"
                r"|\bps\b[^\n|]*\|\s*grep\b[^\n]*\|\|\s*\{?\s*echo\s+[\"']?(?:FINISHED|DONE|finished|done)\b"),
     "backstop", "a long job with a hand-rolled wait loop that cannot tell hung from finished"),
    # The INLINE spelling of the same arm: `sed -i` the source, run pytest, put the backup back,
    # all in one command. Before `renamescope` and `anchor_edit`, which claim every `sed -i`; every
    # part is required, so an edit followed by a test run, or a bare backup copy, is not an arm.
    # Priced over the same corpus: 52 Bash calls in 27 sessions, every one a real arm, none of
    # them from a heredoc (that body is the rule above's). 21 of the 52 also carry a `grep -c` that
    # proves the sed landed, which `claim_check` (in the first list) keeps.
    (re.compile(r"(?s)\A(?=.*\bsed\s+-i\b)(?=.*\bpytest\b)"
                r"(?=.*(?:\bcp\s+\S+\s+\S+(?:\.bak|\.orig|\.saved|\.bk)\b"
                r"|\bcp\s+\S+(?:\.bak|\.orig|\.saved|\.bk)\s+\S+"
                r"|\bmv\s+\S+(?:\.bak|\.orig|\.saved)\s+\S+|\bgit\s+(?:checkout\s+--|restore\b)))"),
     "mutation_arm", _HAND_ROLLED_ARM_WHY),
    # Before anchor_edit, which claims every `sed -i`: measured, all 23 firings of this shape were
    # swallowed by that broader rule, so listed after it this one would be dead on arrival.
    (re.compile(r"\bsed\s+-i[^\n]*s/[A-Za-z_][A-Za-z0-9_]{3,}/"), "renamescope",
     "renaming an identifier across a file, without knowing which functions the hits land in"),
    (re.compile(r"\bsed\s+-i\b"), "anchor_edit",
     "editing a file in place, where a computed span or a double-apply goes wrong silently"),
    (re.compile(r"\bfind\b[^|\n]*-name[^|\n]*\|\s*wc\s+-l"), "srccount",
     "counting a codebase's source files, where the exclusion list is what goes wrong"),
    (re.compile(r"\bls\b[^|\n]*\|\s*sort\b[^|\n]*\|\s*(?:tail|head)\b"
                r"|\bls\b[^|\n]*\|\s*(?:tail|head)\s+-n?\s*1\b"), "newest",
     "picking the latest by NAME, where a longer name sharing the prefix sorts after a newer one"),
    (re.compile(r"\biconv\b|\bstrings\s+-e\b"), "winlog",
     "reading a Windows log whose encoding grep cannot search"),
    (re.compile(r"--limit-rate\b|--bwlimit\b"), "transfer",
     "a rate-capped transfer whose unit means something different per tool"),
    (re.compile(r"\bgit\s+worktree\s+(?:remove|prune)\b|\bdu\b[^|\n]*\|\s*sort\s+-[a-z]*h"),
     "wtclean", "reclaiming the disk a deleted worktree never gave back"),
    # `git show REV:f > f`, the target being the shown path itself: the work-tree file overwritten
    # with its committed text by hand. Replayed over 113,665 recorded Bash calls: the pattern fires
    # 125 times in 75 sessions (87 with pytest in the same command), 112 through this hook once
    # heredoc bodies are stripped and earlier rules have taken theirs. Any other target is a read into scratch
    # for a diff; without the same-path condition the shape fired 447 times, mostly for that.
    (re.compile(r"\bgit\s+(?:-C\s+\S+\s+)?show\s+[\"']?[^\s:\"'|;&]+:([^\s\"'>|;&]+)[\"']?"
                r"\s*>\s*[\"']?(?:\./)?\1[\"']?(?![^\s;&|)])"),
     "mutation_arm", "running a test against a file's committed text by overwriting it with "
     "`git show REV:f > f` - `--revert FILE REV` does it and restores the uncommitted work"),
    (re.compile(r"\bgit\s+stash\b[^\n]*&&[^\n]*pytest|pytest[^\n]*&&[^\n]*git\s+checkout\s+--"),
     "mutation_arm", "proving a test is not vacuous by breaking the code under it"),
    # LAST of the shell-only rules: its shape is broad (5.2% of calls), so every more specific
    # rule above keeps its own. Adjudicated 8 of 8 - each firing really did read a filter's exit
    # status instead of the gate's.
    (re.compile(r"(?:make\s+(?:test|push|release)|pytest|ruff\s+check|pyright)\b[^\n;]*"
                r"(?:\|\s*(?:grep|tail|head)|&&)"), "gate",
     "running a gate then acting on the result, where the pipe's exit status is not the gate's"),
]

# Chores that are just as real when AUTHORED into a file as when typed, so these are not
# shell-only: a script walking the transcript corpus or the memory levels by hand is exactly the
# hand-roll the tool replaces.
_ANY_TOOL_RULES = [
    # First: a resolver also reads, replaces and writes text, which the anchor_edit rules below
    # would otherwise claim.
    (_CONFLICT_RESOLVER_RX, "conflict_resolve", _CONFLICT_RESOLVER_WHY),
    (re.compile(r"\.claude/projects\b"), "transcript_index",
     "walking past Claude Code transcripts by hand"),
    (re.compile(r"(?:grep|find|glob|rglob)[^\n]*CLAUDE\.local\.md"
                r"|CLAUDE\.local\.md[^\n]*\bmem:"), "mem_levels",
     "walking the curated memory levels with a hand-rolled mem: regex"),
    # LOCAL tools. Their rules ship here like `guestip` and `ovmlog` already do: the resolver
    # falls back to silence for anyone without the file, and the alternative - keeping the rule
    # only on the machine that has the tool - is a rule nobody can review. statusrot in
    # particular was hand-rolled twice in sessions where it existed and nothing named it.
    (re.compile(r"\.claude-memory[^\n]*(?:shipped|deployed|TODO|not started)"
                r"|(?:shipped|deployed)[^\n]*\.claude-memory"), "statusrot",
     "sweeping the fact store for status claims that shipped and were never updated"),
    (re.compile(r"\.claude-memory/facts/[^\n]*\.md"), "factedit",
     "editing a memory fact by hand - which level owns the slug, and is the hook under the cap"),
    # `wintask` (LOCAL): a one-shot SYSTEM scheduled task registered and started by hand, the
    # launcher shape wintask generates (triggerless task, start, unregister, marker-log verdict).
    # A SYSTEM principal and a Start-ScheduledTask are both required, so a script that lists or
    # reads tasks is not claimed; a task with a trigger is a scheduled or recurring job, not a
    # one-shot run, and a text naming wintask is the answer. Replayed over the transcript corpus:
    # 8 of 46 Bash, Write and Edit texts naming ScheduledTask, each a hand-written one-shot
    # SYSTEM launcher; without the trigger exclusion 2 installs of a recurring task fired too.
    (re.compile(r"(?s)\A(?!.*\bwintask\b)(?!.*(?i:New-ScheduledTaskTrigger))"
                r"(?=.*(?i:New-ScheduledTaskPrincipal)[^\n]*(?:S-1-5-18|(?i:SYSTEM)))"
                r"(?=.*(?i:Start-ScheduledTask))"),
     "wintask",
     "launching a .ps1 on a Windows host as a one-shot SYSTEM scheduled task by hand - it copies "
     "the script, registers a triggerless task, unregisters it once started and waits on a "
     "marker log for the verdict"),
    # The second half catches a rejoin-to-width loop written from scratch (no textwrap, no
    # fold): a re-wrap/reflow word, a width set to a column count, and a `len(...) > WIDTH`
    # test, all in one text. Any one alone is too common - prose saying a paragraph was
    # rewrapped, a table-cell edit checking `len(new) > width` against the cell it replaces -
    # and a replay over the transcript corpus found that cell edit firing until the column-count
    # assignment was required.
    (re.compile(r"\bfold\s+-[sw]|textwrap\.(?:fill|wrap)"
                r"|\A(?s:(?=.*\b(?i:re-?wrap|reflow))"
                r"(?=.*\b(?:[A-Z_]*WIDTH|width)\s*=\s*\d{2,3}\b)"
                r"(?=.*\blen\([^)\n]*\)\s*>=?\s*(?:[A-Z_]*WIDTH|width)\b))"),
     "mdwrap",
     "reflowing one markdown paragraph without touching the rest of the file"),
    # A walk over EVERY CLAUDE.md in a tree (find -name, grep --include), the first step of a
    # hand-rolled section comparison. A recursive grep that merely names CLAUDE.md as one of its
    # paths is a content search in a few files, not a walk, and the tool has nothing to offer it.
    (re.compile(r"\bfind\b[^\n]*-i?name\s+CLAUDE(?:\.md\b|\*)"
                r"|\bgrep\b[^\n]*--include=CLAUDE(?:\.md\b|\*)"),
     "claudemd_variance",
     "finding duplicated CLAUDE.md sections by hand"),
    # A hand-rolled MUTATE-THEN-PYTEST ARM: a throwaway `arms.py` / `mutate.py` holding a table of
    # exact-text mutations that writes each into a source, runs pytest and puts the file back from
    # a copy. It recurred three times as a prose rule and failed each time, because a rule read
    # before the work is not in view while the script is being typed. Every part is required: an
    # invoked pytest, a write, a copy or restore, and a mutation word - and a text that already
    # names the jig is the answer, not the problem. A document opening on a heading is a plan or a
    # report ABOUT arms and is skipped (the five noisy firings were all such documents). Priced
    # over the transcript corpus (151,271 distinct Bash, Write and Edit calls, a heredoc body
    # counted as authored): 106 firings in 55 sessions, 93 of which an earlier rule - nearly always
    # `anchor_edit`, since an arm also reads, replaces and writes text - had been claiming. Read
    # whole, the firings were hand-rolled arms apart from two documents. Listed before the
    # `anchor_edit` rules for that reason.
    (re.compile(r"(?s)\A(?!\s*#{1,6}\s)"
                r"(?=.*(?:-m[ ,\"']+pytest\b|[\"']pytest[\"']|\bpytest\s+(?:-|tests?/|\$|\"\$)))"
                r"(?=.*(?:write_text\(|\.write\(|open\([^)\n]*[\"']w|\bsed\s+-i\b))"
                r"(?=.*(?:shutil\.copy|copyfile|read_bytes\(|\bcp\s+[\"$]|\bmv\s+[\"$]|\.saved\b"
                r"|\.orig\b|\bgit\s+show\b|\bgit\s+archive\b|\bcopytree\b))"
                r"(?=.*(?:\b(?:ARMS|MUTATIONS|MUTANTS?|SURVIVED|KILLED)\b"
                r"|\b[Mm]utat(?:e|es|ed|ion|ions|or)\b|\b[Mm]utants?\b))"
                r"(?!.*mutation_arm)"), "mutation_arm", _HAND_ROLLED_ARM_WHY),
    # A hand-rolled plan DRY-RUN: a driver that pulls a plan's python fences out with a regex or an
    # index() and then writes and checks them. The extraction call on a literal python fence is
    # the shape; a plan that merely CONTAINS python blocks is not. Priced over the transcript
    # corpus: 21 of 106,395 Bash calls (0.02%), 7 of 6,676 Write bodies and 1 of 10,267 Edit
    # fragments, and every firing read pulled python blocks out of a plan, a brief, a README or
    # a SKILL.md to run or check them. The broader candidate "a python fence, a check tool and a
    # .md in one text" was mostly plan documents being WRITTEN, which is not the chore. Listed
    # before the span rule, because such a driver usually also splices its blocks into a file.
    (re.compile(r"\b(?:findall|finditer|search|match|split|index|find|compile)\(\s*(?:rb?|f)?"
                r"[\"']{1,3}(?:`{3}|~{3})(?:python|py)\b"), "plan_codecheck",
     "extracting a plan's python blocks to prove them, where each hand-written driver carries the "
     "last one's quirks"),
    # The COMPUTED-SPAN spelling of anchor_edit's chore: two `.index()`/`.find()` anchors, then
    # `s[:a] + new + s[b:]` written back. It carries no `.replace(`, so the exact-text rule below
    # never saw it, and it is the costlier mistake - a wrong end anchor, or a `.find` that returned
    # -1, deletes a region silently and the file still parses. Every part of the shape is required
    # (two finds, a head slice glued with `+`, a tail slice, a write), so reading a span or prose
    # describing one is not a firing. Priced over the transcript corpus: the shape is in 471 of
    # 106,293 Bash calls (0.44%), this rule's reason is the one given on 262 (0.25%), and 122 of
    # those (0.11%) are calls the hook said nothing about before; 22 of 6,668 Write bodies (7 new)
    # and 1 of 10,258 Edit fragments. The new firings read, bucketed, were hand-rolled splices. Listed before the
    # exact-text rule so a script doing both gets the span reason. The pattern lives in
    # `splice_span`, shared with block-index-splice.py, which REFUSES the same splice when a Bash
    # heredoc runs it (`main` stays silent on those calls). This rule keeps everything the guard
    # does not refuse: a script authored with Write, Edit or `cat > f.py`, an insert at one
    # anchor, a program that does not parse, and a run splice that asserts every anchor unique.
    (splice_span.SPAN_SHAPE, "anchor_edit",
     "splicing a file region between two found anchors (s[:a] + new + s[b:]), where a wrong end "
     "anchor or a find() of -1 deletes text silently - use its replace-span"),
    # The Python spelling of anchor_edit's chore. Its other rule is `sed -i`, and measured over 60
    # recorded calls this is how the chore is actually written - a read, an exact-text replace and
    # a write-back - usually inside a heredoc, where NO command rule can see it. Both CALL shapes
    # are required so that prose naming the trap ("read_text then write_text with a replace") is
    # not an instance of it.
    (re.compile(r"(?s)\A(?=.*\.replace\()(?=.*write_text\()"), "anchor_edit",
     "replacing a file region by exact text, where a computed span or a double-apply goes wrong "
     "silently"),
]


# Rules for AUTHORED text only (Write, Edit, MultiEdit, NotebookEdit), checked BEFORE every other
# list: the shape they describe is a program being written, and a broader rule of the first list
# (`jsonl_grep` claims any `.jsonl` near a `json.loads`) would otherwise answer first.
#
# `transcript_tail`: a script that reads ONE transcript named on its command line, json-loads
# each record and walks `message.content` down to its text blocks - a hand-rolled condenser, which
# flattens the string-or-block-list content shapes by hand. A corpus walk (`rglob`, `glob`,
# `.claude/projects`) is transcript_index's chore and a hook reading its event's
# `transcript_path` is production code, so both are excluded. Replayed over the transcript corpus:
# the shape without the single-file and text-block conditions fired on 39 of 8,418 Write bodies,
# nearly all corpus walks; with them, 1 of 8,424 - the condenser hand-rolled while this tool
# existed - and 0 of 14,089 Edit fragments.
_AUTHORED_ONLY_RULES = [
    (re.compile(r"""(?s)\A(?=.*\.jsonl\b)(?=.*\b(?:json|orjson)\.loads?\()(?=.*["']text["'])"""
                r"""(?=.*(?:\[\s*["']message["']\s*\]|\.get\(\s*["']message["']).{0,800}?"""
                r"""(?:\[\s*["']content["']\s*\]|\.get\(\s*["']content["']))"""
                r"""(?!.*(?:\brglob\(|\bglob\(|\bos\.walk\(|\biterdir\(|\blistdir\("""
                r"""|\.claude/projects|["']projects["']|transcript_path))"""),
     "transcript_tail",
     "condensing one transcript to its text turns by hand, where a record's content is a string "
     "OR a list of blocks and a hand flattener drops one shape silently - `--all --role both "
     "<transcript>` lists every text turn with its JSONL line number (`--prompts-only` for typed "
     "prompts, `--tool NAME` for one tool's calls)"),
    # `template_sweep` (a LOCAL toolbox jig, silent where it is not installed): a script that says
    # it distributes a default_cicd CI template and runs commands, i.e. a hand-rolled sweep of the
    # template's consumers. Prose naming the same chore (a handover, a commit message, a plan) runs
    # nothing, hence the subprocess or shell-shebang condition; the jig's own source and tests name
    # it and are excluded. Replayed over the transcript corpus: 5 of 8,673 Write bodies, each a
    # hand-written distribution script, against 45 for the template name near "distribute" alone;
    # 0 of 14,665 Edit fragments.
    (re.compile(r"(?s)\A(?!.*\btemplate_sweep\b)(?=.*(?:\bsubprocess\b|\A#![^\n]*\b(?:ba)?sh\b))"
                r"(?=.*\b[Dd]istribut\w*\s+(?:the\s+|a\s+)?default_cicd(?:_public|_private)?\b)"),
     "template_sweep",
     "hand-writing a script that distributes a CI template to its consumer repos: the jig "
     "preflights every repo against its LIVE remote before touching any, never hands a worktree "
     "or the template itself to `distribute`, names the gate's churn files in the commit, and "
     "only believes a push once origin holds the sha (`survey`, `distribute`, `commit`, `gate`, "
     "`ci-wait`)"),
]


#: Shipped tools that deliberately carry NO rule, mapped to (reason, evidence). The repo gate
#: reads this map, so an omission cannot pass as a decision: adding a tool with neither a rule nor
#: an entry here FAILS the gate. That is the whole point - five tools shipped unrouted while every
#: gate stayed green, because the description lint beside it only ever looked at CHANGED files.
#:
#: BOTH fields are required, and the gate rejects an entry missing either. An exemption is the
#: lazy path out of writing a rule, so it has to cost something: `evidence` states what was
#: actually TRIED - the candidate pattern and what it measured, or that no shape exists and why
#: the chore cannot appear on a command line. A reason alone is an opinion, and a gate satisfied
#: by an opinion is advice.
#:
#: Two kinds of reason appear below and they are different. "No command shape" means the chore is
#: a QUESTION someone asks, not a command they type. "Costs more than the channel carries" means a
#: shape exists and was measured too broad to ship.
NO_COMMAND_SHAPE = {
    "backlogview": (
        "the chore is 'what is still open, and what of it can be worked on?', asked in words, and "
        "its hand-rolled form is a grep over OPEN-WORK.md whose quoted pattern is blanked before "
        "matching, so listing every item reads like looking one item up. Its channel is the "
        "reading procedure of meta-context-watcher.",
        "measured over 321,240 recorded Bash calls: candidate `grep ... OPEN-WORK.md | cut|sed|awk` "
        "fires 2,030 times in 278 sessions, and 211 of those list the items."),
    "quotecheck": (
        "the chore is 'did this subagent's quote really come from the text it cites?', which "
        "arises when a probe's result comes back - an Agent result, not a command - so nothing on "
        "a command line says one is being checked.",
        "measured over 203,427 recorded Bash calls: candidate `quote.?back` fires 205 times "
        "(0.10%, 79 sessions), and of six sampled firings five are checklist or changelog edits "
        "that mention the word and one is a hand-rolled tally, so the intent is not on the "
        "command line."),
    "raisesmatch": (
        "the chore is 'would any refusal satisfy this match pattern?', a question asked while "
        "reading a test, and it is answered by reading rather than by a command with a shape.",
        "measured over 203,427 recorded Bash calls: candidate grep or rg of `pytest.raises|warns` "
        "with `match` fires 67 times (0.033%, 42 sessions), and the six sampled firings are "
        "scripted test edits and import checks, none of them an audit of a pattern."),
    "fanout_crosscheck": (
        "the chore is 'did an agent of this fan-out write into a sibling's target?', which arises "
        "when a fan-out FINISHES - an Agent result, not a command - so its channel is the "
        "Verification step of process-agents-dispatching-parallel.",
        "measured over 113,472 recorded Bash calls: candidate two-or-more `git -C <path> diff` in "
        "one command fires 8 times (0.007%), and the sampled firings are multi-repo status and "
        "--stat reviews, not a search for one target's name in another's added lines; the intent "
        "is not on the command line."),
    "grep_all": (
        "an ordinary `grep -r` is most of a session's searching, and no part of the command says "
        "whether THIS one must be complete. `claim_check` already claims the -c/-l variant, where "
        "the negative answer is the untrustworthy one.",
        "candidate `grep -[A-Za-z]*r` measured 5,592 matches in 342 of 493 sessions (69%), above "
        "what any shipped rule costs - the highest being claim_check at 57.6%."),
    "enforced": (
        "the chore is 'does any code DECIDE on this setting, or is it only parsed?' - a question "
        "asked while reading.",
        "no shape exists: the chore is triggered by reading a config field, which produces no "
        "command of its own, and the grep that follows is indistinguishable from any other."),
    "confound": (
        "the chore is 'can this A/B table attribute the difference at all?' - asked of a results "
        "table, not typed as a command.",
        "no shape exists: the trigger is a results table already in context, and nothing is run "
        "at the moment the question arises."),
    "diffbehave": (
        "the chore is 'do old and new BEHAVE the same?'",
        "the hand-rolled form is an ad-hoc loop with no stable shape - candidates keyed on a "
        "for-loop plus a diff matched ordinary scripted work, and the deliberate form is already "
        "this tool being run."),
    "adjudicate": (
        "the chore is confirming a claim ABOUT a guard, which is reasoning over a result.",
        "no shape exists: the input is a firing already observed, so the person is reading output "
        "rather than authoring a command."),
    "corpus_prompts": (
        "the chore is pricing a PROMPT-side rule over real history - a decision taken while "
        "reading, and the walk it produces is the one `guard_replay` and `transcript_index` "
        "already make over the same corpus. What separates them is which records you want, "
        "which is intent and is not on the command line.",
        "measured over 84,968 recorded Bash calls: candidate `\\.claude/projects.*'user'` fires "
        "30 times (0.035%) and overlaps `jsonl_grep --type user`, which already claims that "
        "shape; candidate `rglob\\('\\*\\.jsonl` fires 56 times (0.066%) and is the shared corpus "
        "WALK, so it names guard_replay's chore as readily as this one; the path alone fires 824 "
        "times (0.970%) for every purpose at once."),
    "instrument_share": (
        "the chore is re-measuring how much session time the instrumentation takes - a question "
        "asked about the corpus, and the walk it produces is the one `transcript_index` already "
        "claims through `.claude/projects`, so the intent is not on the command line.",
        "measured over the transcript corpus: candidate `\\.claude/projects` plus an ISO-week "
        "computation (`isocalendar`, `%V`) fires 0 times in 106,324 Bash calls and once in 6,670 "
        "Write bodies, that one being this jig's own source; the path alone is transcript_index's "
        "rule and names every corpus walk at once."),
    "guard_replay": (
        "the chore is shipping a hook on the strength of its unit tests - a decision, not a "
        "command.",
        "the nearest shape, editing a file under hooks/, is invisible here: the nudge scans a "
        "Write's CONTENT and never its file_path, so the path carrying the signal never reaches "
        "the matcher."),
}


# Rules of the FIRST list that apply to a command only. Not moved into `_SHELL_ONLY_RULES`,
# because order is behaviour: listed there, after every rule of the first list, fleet_ssh lost 139
# real ssh commands of the transcript corpus to claim_check, ci_triage and guestip (replayed
# 2026-10-29). Filtering it out of authored text keeps its place for commands.
_SHELL_SCOPED_IN_RULES = frozenset({"fleet_ssh", "remote_wait"})


def ruled_tools():
    """Every tool name any rule can name. The gate's source of truth, so it cannot drift."""
    return {tool for _rx, tool, _why in
            _AUTHORED_ONLY_RULES + _RULES + _SHELL_ONLY_RULES + _ANY_TOOL_RULES}


def match_tool(command, tool_name=None):
    """(tool, why) for the first rule matching `command`, else None. PURE - unit-testable.

    `tool_name` decides whether the shell-only rules apply. It defaults to None meaning "treat
    this as a command", which is what every caller before the scope existed meant - so a rule
    that must not fire on authored text has to be listed as shell-only AND be given the real
    tool name by its caller. The authored-only rules are the mirror image: they run first, and
    only when `tool_name` names an authoring tool.
    """
    if tool_name == "Monitor":
        ordered = _MONITOR_RULES
        return next(((tool, why) for rx, tool, why in ordered if rx.search(command or "")), None)
    scanning_a_command = tool_name is None or is_shell_tool(tool_name)
    first = _RULES if scanning_a_command else _AUTHORED_ONLY_RULES + [
        rule for rule in _RULES if rule[1] not in _SHELL_SCOPED_IN_RULES]
    ordered = first + (_SHELL_ONLY_RULES if scanning_a_command else []) + _ANY_TOOL_RULES
    for rx, tool, why in ordered:
        if rx.search(command or ""):
            return tool, why
    return None


def match_authored(text):
    """(tool, why) for the first ANY-TOOL rule matching authored `text`, else None. PURE.

    Authored text is a program being written rather than a command being run, so only the rules
    marked real-when-authored apply - the same split that lets Write and Edit content be scanned
    without a shell-only rule firing on a document that merely quotes a command.
    """
    for rx, tool, why in _ANY_TOOL_RULES:
        if rx.search(text or ""):
            return tool, why
    return None


# Tools whose call we scan, and WHERE each hides the chore. Bash puts it on the command line;
# Write/Edit/MultiEdit put it in the NEW text being written (never old_string - that is what is
# being removed, not authored), and NotebookEdit in the new cell source. Anything else (Read,
# Grep, ...) is not a place a chore is authored. This list must cover every tool hooks.json
# registers the hook for, or a registered call is dropped before it is read.
_SCANNED_TOOLS = ("Bash", "PowerShell", "Write", "Edit", "MultiEdit", "NotebookEdit", "Monitor")


def extract_text(tool_name, tool_input):
    """The text to scan for a hand-rolled chore, per tool. PURE - unit-testable.

    Returns None for a tool we do not scan, so `match_tool(None)` short-circuits to no nudge.
    """
    ti = tool_input or {}
    if is_shell_tool(tool_name):
        # Only the command LINES are a chore being hand-rolled. A heredoc body is content being
        # written, so scanning it nudges about prose that merely names the tool - which is how
        # documenting a footgun trips the guard that watches for it.
        # blank_unexpanded_text too: a single-quoted commit message DESCRIBING a trap is not
        # an instance of it, and nudging there blocks the writing of the guidance itself.
        # Under the event's own shell: PowerShell escapes with a backtick, not a backslash.
        return blank_unexpanded_text(strip_heredoc_bodies(ti.get("command", "")),
                                     tool_name=tool_name)
    if tool_name == "Monitor":
        return strip_heredoc_bodies(ti.get("command", ""))
    if tool_name == "Write":
        return ti.get("content", "")
    if tool_name == "Edit":
        return ti.get("new_string", "")
    if tool_name == "MultiEdit":
        return "\n".join(e.get("new_string", "") for e in ti.get("edits", []) if isinstance(e, dict))
    if tool_name == "NotebookEdit":
        return ti.get("new_source", "")       # absent for a cell delete: nothing authored
    return None


def _toolbox_dir():
    """The local toolbox tools dir in Claude's config dir (CLAUDE_CONFIG_DIR, else ~/.claude),
    resolved at call time so HOME and CLAUDE_CONFIG_DIR can be overridden in tests."""
    return claude_paths.config_dir() / "skills" / "toolbox" / "tools"


def _shown(path):
    """`path` as a person would type it: `~/...` under HOME, else in full. The config dir can sit
    outside HOME (CLAUDE_CONFIG_DIR), so a hard-coded `~/.claude/...` would name the wrong file."""
    try:
        return "~/" + path.relative_to(Path.home()).as_posix()
    except ValueError:
        return str(path)


def _shipped_dir():
    """The compuse-toolbox scripts dir INSIDE THIS PLUGIN, resolved relative to this hook.

    Relative, so it names whichever plugin version is actually running - a path with a version in
    it would rot at the next update, and the installed cache dir for the old version is pruned."""
    return Path(__file__).resolve().parent.parent / "skills" / "compuse-toolbox" / "scripts"


def _sibling_skill_script(tool):
    """The tool's path under ANY shipped skill's `scripts/`, or None. Owner-agnostic on purpose.

    compuse-toolbox's own table documents tools that live in a sibling skill - `wtclean` under
    git-worktrees, `claudemd_variance` under meta-consolidate-claude-md, `redcheck` under
    process-test-driven-development. Resolving only against compuse-toolbox made a rule naming
    any of them silent, which is indistinguishable from having no rule at all; and a tool that
    MOVES between skills would go quiet the same way, with nothing reporting it."""
    skills = _shipped_dir().parent.parent
    # BOTH layouts, because the catalogue uses both: compuse-toolbox keeps its tools in `scripts/`
    # while meta-dream-tree keeps them at the skill root beside SKILL.md. Globbing only the first
    # made a rule for a root-level tool resolve nowhere, which is silence - and silence is exactly
    # what having no rule looks like, so nothing would have reported it.
    try:
        matches = sorted(skills.glob("*/scripts/%s.py" % tool)) or sorted(
            skills.glob("*/%s.py" % tool))
    except OSError:
        return None
    return matches[0] if matches else None


def _tool_invocation(tool):
    """(where it lives, its path, the path as shown) for `tool`: the local copy if there is one,
    else the shipped one, else None.

    A tool broadly useful enough to be contributed upstream gets DELETED locally (one source of
    truth), and those are precisely the ones most worth nudging about - so keying the nudge on the
    local file alone would turn every successful contribution into a silently lost guard."""
    local = _toolbox_dir() / (tool + ".py")
    if local.is_file():
        return "the local `toolbox` skill", local, _shown(local)
    shipped = _shipped_dir() / (tool + ".py")
    if shipped.is_file():
        return "the shipped `bitranox:compuse-toolbox` skill", shipped, "%s/%s.py" % (
            _shipped_dir(), tool)
    sibling = _sibling_skill_script(tool)
    if sibling is not None:
        # Name the skill that actually owns it: pointing a reader at compuse-toolbox for a tool
        # that lives elsewhere sends them to a directory the file is not in. The owner is the
        # component directly under `skills/`, never `parent.parent` - that is the skill only for
        # the scripts/ layout and resolves to `skills` itself for a tool kept at the skill root.
        owner = sibling.relative_to(_shipped_dir().parent.parent).parts[0]
        return "the shipped `bitranox:%s` skill" % owner, sibling, str(sibling)
    return None


#: How a tool asks to be LAUNCHED: a top-level `LAUNCH_WITH = "<key>"` in its own source, else
#: the launch its own docstring shows being used on the tool itself (see `documented_launch`),
#: both read here without importing it. Neither means "uv".
#:
#: The launch belongs to the tool, not to this hook: `uv run` gives a script an isolated
#: interpreter, which is right for almost every tool and wrong for two kinds. One whose work is
#: the project's pytest (mutation_arm): it falls back to ./.venv's python by itself, but run from
#: anywhere else, or in a project with no .venv, under `uv run` it has neither pytest nor the
#: project and every arm reads INCONCLUSIVE. One that runs a command the CALLER supplies (gate): `uv run` puts its build env
#: first on the PATH that command inherits, so a `python3 -m pytest` gate dies with `No module
#: named pytest` and reads RED - gate.py's docstring says so, and this hook suggested `uv run`
#: anyway because it read declarations only. A special case here would be forgotten by the next
#: such tool; a declaration, or a documented launch, travels with it.
#:
#: Each entry is (command template, note appended after the command).
LAUNCHERS = {
    "uv": ("uv run %s --help", ""),
    # `python` on Windows: there `python3` is usually the Microsoft Store stub, which exits
    # non-zero without running anything.
    "python3": (
        ("python" if os.name == "nt" else "python3") + " %s --help",
        (" - launch it with a plain interpreter, NOT `uv run`: it runs YOUR commands, and `uv run` "
         "puts its own isolated interpreter first on the PATH they inherit, so a child "
         "`python3 -m pytest` dies with `No module named pytest` and reads as a false RED")),
    "project-python": (
        (".venv\\Scripts\\python.exe" if os.name == "nt" else ".venv/bin/python") + " %s --help",
        (" - launch it with the PROJECT's own interpreter (or pass `--python PATH`): its work "
         "runs the project's pytest, and only an interpreter with pytest and the project "
         "installed gives a verdict; launched through uv it finds one only in ./.venv")),
}

#: Resolved key for a docstring that shows the tool launched two different non-uv ways.
AMBIGUOUS = "ambiguous"

#: A launch written in a docstring, as (LAUNCHERS key, pattern for the words before the path).
#: The plugin's run-python.sh shim is a plain interpreter too, so it counts as "python3".
_DOCUMENTED_LAUNCHERS = (
    ("project-python", r"\S*\.venv[\\/](?:bin[\\/]python3?|Scripts[\\/]python(?:\.exe)?)"),
    ("python3", r"(?:bash\s+\S*run-python\.sh|python3?|py\s+-3)"),
    ("uv", r"uv\s+run"),
)


def _parse_source(path):
    """The tool's module AST, or None when it cannot be read or parsed."""
    try:
        return ast.parse(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, SyntaxError, ValueError):
        return None


def _launch_declaration(tree):
    """The string assigned to a top-level `LAUNCH_WITH`, or None."""
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else (
            [node.target] if isinstance(node, ast.AnnAssign) else [])
        value = getattr(node, "value", None)
        if (any(isinstance(t, ast.Name) and t.id == "LAUNCH_WITH" for t in targets)
                and isinstance(value, ast.Constant) and isinstance(value.value, str)):
            return value.value
    return None


def declared_launch(path):
    """The tool's `LAUNCH_WITH` value, read by parsing its source (never executing it); "uv" when
    it declares none or cannot be read. A hook must not run arbitrary module-level code."""
    tree = _parse_source(path)
    declared = _launch_declaration(tree) if tree is not None else None
    return declared if declared is not None else "uv"


def documented_launch(tree, filename):
    """The LAUNCHERS key the module docstring shows running `filename` itself, or None. PURE.

    Only a launcher immediately followed by a path ENDING in this file counts, so an example that
    runs some other file (`--a "python3 old.py"`) says nothing about this one. A non-uv launch
    wins over `uv run`, because a docstring that names a non-default launch for itself does so on
    purpose, while a `uv run` beside it is usually the counter-example ("NOT uv run"). Two
    different non-uv launches are AMBIGUOUS: guessing one is the wrong-interpreter suggestion."""
    doc = ast.get_docstring(tree) or ""
    path_tail = r"\s+(?:\S*[\\/])?" + re.escape(filename) + r"(?![\w.])"
    said = {key for key, launcher in _DOCUMENTED_LAUNCHERS
            if re.search(r"(?:^|(?<=[\s`(\"']))" + launcher + path_tail, doc, re.M)}
    non_uv = said - {"uv"}
    if len(non_uv) > 1:
        return AMBIGUOUS
    return next(iter(non_uv), "uv" if said else None)


def resolve_launch(path):
    """The LAUNCHERS key (or an unknown declared value, or AMBIGUOUS) for the tool at `path`: its
    `LAUNCH_WITH`, else the launch its docstring documents for itself, else "uv"."""
    tree = _parse_source(path)
    if tree is None:
        return "uv"
    return (_launch_declaration(tree) or documented_launch(tree, Path(path).name) or "uv")


def launch_command(path, shown=None):
    """(command, note) to suggest for the tool at `path`, shown as `shown` (default: the path).

    A declaration this hook does not know, or a docstring showing two different launches, is a
    requirement it cannot honour, so it never falls back to `uv run` - that would be the
    wrong-interpreter suggestion this exists to prevent."""
    shown = shown or str(path)
    launch = resolve_launch(path)
    if launch == AMBIGUOUS:
        return f"{shown} --help", (" - launch it as its docstring says: it documents more than "
                                   "one launch for itself, so read which one applies")
    if launch not in LAUNCHERS:
        note = (f" - launch it as its docstring says: it declares LAUNCH_WITH={launch!r}, "
                f"which this hook does not know")
        return f"{shown} --help", note
    template, note = LAUNCHERS[launch]
    return template % shown, note


def _nudge_flag(session):
    """Where this session's already-nudged tool list lives - a named helper so the path is testable
    rather than built inline, and so the id passes through the shared confinement on the way."""
    from self_improve_signals import session_state_path   # noqa: PLC0415 - shared, confines the id
    return session_state_path(session, ".toolbox-nudged")


def _was_nudged(session, tool):
    """True if `tool` was already nudged this session; records nothing. Best-effort.

    Asked before the tool is resolved and its source parsed for the launch line: a repeat match
    is the common case, and that work exists only for a message the dedup then withholds."""
    if not session:
        return False
    try:
        f = _nudge_flag(session)
        return f.exists() and tool in f.read_text(encoding="utf-8").split()
    except Exception:                                    # noqa: BLE001 - dedup must never break the hook
        return False


def _already_nudged(session, tool):
    """Per-session dedup: True if `tool` was already nudged this session; else record it. Best-effort.

    With no session id there is nothing to dedup within, so every matching call nudges. Claude Code
    always sends one; a fallback key would be shared by every sessionless caller for as long as
    the state file lives, turning a missing field into permanent silence, and a repeated nudge is
    the safer failure (pinned by test_without_a_session_id_every_matching_call_nudges)."""
    if not session:
        return False
    try:
        f = _nudge_flag(session)
        seen = set(f.read_text(encoding="utf-8").split()) if f.exists() else set()
        if tool in seen:
            return True
        seen.add(tool)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(" ".join(sorted(seen)) + "\n", encoding="utf-8")
        return False
    except Exception:                                    # noqa: BLE001 - dedup must never break the hook
        return False


def main():
    try:
        event = parse_pre_tool_use(json.load(sys.stdin))
    except Exception:                                    # noqa: BLE001 - no/invalid stdin: do nothing
        return 0
    if event is None or event.get("tool_name") not in _SCANNED_TOOLS:
        return 0
    tool_input = event.get("tool_input") or {}
    if event.get("tool_name") == "Bash" and splice_span.runs_an_unchecked_splice(
            tool_input.get("command", "")):
        # block-index-splice refuses this whole call and names anchor_edit itself; a nudge here
        # would spend the session's one anchor_edit pointer on a call that never runs.
        return 0
    text = extract_text(event.get("tool_name"), tool_input)
    hit = match_tool(text, event.get("tool_name"))
    if not hit and is_shell_tool(event.get("tool_name")):
        # Second reading of the SAME call: a heredoc body is stripped from the command because it
        # is data, and it is also where a program gets authored. The command reading keeps
        # precedence - it is the shipped, measured one - so this only reaches text nothing saw.
        hit = match_authored(heredoc_bodies(tool_input.get("command", "")))
    if not hit:
        return 0
    tool, why = hit
    session = event.get("session_id") or ""
    if _was_nudged(session, tool):
        return 0
    found = _tool_invocation(tool)
    if not found:                                        # nowhere local, nowhere shipped -> silent
        return 0
    home, path, shown = found
    invoke, note = launch_command(path, shown)
    if _already_nudged(session, tool):                  # records it; True only on a race
        return 0
    msg = ("%s has a tested tool for this (%s): `%s`%s. Prefer it over hand-rolling; if it "
           "falls short, ENHANCE it (propose-first, per bitranox:meta-self-improve) rather than "
           "working around it." % (home.capitalize() if home.startswith("the") else home, why,
                                   invoke, note))
    sys.stdout.write(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "additionalContext": msg}}) + "\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:                                    # noqa: BLE001 - a broken hook must never wedge a turn
        sys.exit(0)
