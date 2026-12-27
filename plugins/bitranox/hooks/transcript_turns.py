"""Read the last turn out of a Claude Code transcript: the typed prompt, the reply, and the reply
the prompt answered.

Shared by the Stop gate (which judges the turn) and the classifier sites (which need the message a
short prompt like "yes" or "check it again" is answering). Pure standard library; every failure
reads as empty text, so a caller never wedges a turn on a missing or odd transcript.
"""

import json
import os
import re
from collections.abc import Iterator, Mapping, Sequence
from typing import IO, NamedTuple, TypeIs

from lazy_load import lazy_re

#: A path argument: a str or anything os.fspath turns into one.
type StrPath = str | os.PathLike[str]
#: A decoded transcript record or content block: its fields are checked where they are read.
type JsonObject = dict[str, object]


def _is_object(value: object) -> TypeIs[JsonObject]:
    """True for a dict: a decoded JSON object, whose keys are str by JSON's own grammar."""
    return isinstance(value, dict)


def _is_list(value: object) -> TypeIs[list[object]]:
    """True for a list: a decoded JSON array, whose items are checked where they are read."""
    return isinstance(value, list)

# Transcripts grow to many MB, so only the tail is read: 64 KiB first, widened 4x at a time until
# the window holds the human prompt AND the reply it answered (or the prompt before it, past which
# there is nothing to find). A single tool output can be larger than the first window, and it can
# sit on either side of the prompt. The cap bounds a pathological file; a miss only costs recall,
# never a wedged turn.
TAIL_BYTES = 65536
MAX_TAIL_BYTES = 16 * 1024 * 1024

# Records that carry `type: user` and text but were not typed by the person, for transcripts
# old enough to lack the `origin` field: slash-command echoes and their output, background-task
# notifications and teammate messages. (A command WITH arguments is read before this check, by
# `slash_command`, so only the bare ones and the output reach this prefix.) Hook feedback and skill bodies are marked `isMeta`
# instead, and tool results carry no text block at all.
#
# `<bash-input` and `<bash-stdout` are the `!` shell escape and its output: the person typed the
# COMMAND, but not prose any of these readers should score. `<pasted_content` is deliberately
# absent and must stay absent - a person pasting a question wraps it in exactly that, so no
# blanket "opens with a tag" rule may be written here.
#
# `<agent-message` is a subagent's hand-back as the UserPromptSubmit hook receives it: bare. The
# transcript stores the same turn behind "Another Claude session sent a message", so a reader of
# the file was covered while every prompt-time hook scored the envelope as a typed request.
# `<cross-session-message` is the same gap for a message from another session: the hook receives
# the bare envelope, the transcript the "Another Claude session" form.
#
# The plain-prose harness turns: the auto-continuation after a usage-limit reset, the summary
# that opens a compacted session, a /goal Stop-hook notice and its check-in. The transcript marks
# each (origin auto-continuation, isCompactSummary, isMeta), but a prompt-time hook receives only
# the text, so the text is the one test every reader shares. Each is matched as the turn's
# OPENING, which no person's question about it starts with.
HARNESS_PROSE_PREFIXES = ("Your claude.ai usage limit has reset",
                          "This session is being continued from a previous conversation",
                          "A session-scoped Stop hook is ", "Goal check-in:")

# A blocking Stop hook's message is written as an `isMeta` user record with this prefix, and the
# assistant then answers the HOOK, often in one line. That answer is not what the person reads and
# replies to, so it must not displace the reply before it. Skill bodies are `isMeta` too, and the
# text after one IS the reply, so this matches the prefix, never `isMeta` alone. It is also not
# typed, so it joins the registry below; `is_hook_feedback` keeps its own, narrower meaning.
HOOK_FEEDBACK_PREFIXES = ("Stop hook feedback:",)

NOT_TYPED_PREFIXES = ("<command-", "<local-command", "<task-notification",
                      "Another Claude session sent a message", "<agent-message",
                      "<cross-session-message",
                      "<teammate-message", "[Request interrupted", "<bash-input", "<bash-stdout",
                      ) + HARNESS_PROSE_PREFIXES + HOOK_FEEDBACK_PREFIXES

# The shapes a prefix structurally cannot reach. This one opens with a COUNT, so there is no
# literal to list. Measured over the corpus: 112 of 1,409 turns these readers called typed were
# the harness talking, 14 of them this shape, and each one costs a keyword match, a classifier
# request and a skill's once-per-session nudge.
NOT_TYPED_PATTERNS = (lazy_re(r"^\d+\s+background\s+agents?\s+(?:were|was)\s+stopped\b"),)


def looks_typed(text: str | None) -> bool:
    """False for a turn the harness produced rather than the person.

    One registry, two mechanisms: the cheap prefix tuple, then the patterns for shapes no prefix
    can match. Callers ask this rather than reading either collection, so a shape added for one
    reader is never missing from another.
    """
    head = (text or "").lstrip()
    if head.startswith(NOT_TYPED_PREFIXES):
        return False
    return not any(pattern.match(head) for pattern in NOT_TYPED_PATTERNS)

EXCERPT_MARK = " [...] "


class Turn(NamedTuple):
    prompt: str               # the last message the person typed
    reply: str                # the newest assistant text
    reply_before_prompt: str  # the assistant text the prompt answered


def _content(obj: object) -> object:
    """The `message.content` of a record, or None - whatever shape the line turned out to have."""
    message = obj.get("message") if _is_object(obj) else None
    return message.get("content") if _is_object(message) else None


def text_of(content: object) -> str:
    """Flatten a transcript message's content (string, or list of blocks) to text."""
    if isinstance(content, str):
        return content
    if _is_list(content):
        return " ".join(text for b in content
                        if _is_object(b) and isinstance(text := b.get("text"), str))
    return ""


def human_text(obj: object) -> str:
    """The text of a `user` record the person actually typed, else "".

    A turn's last `user` record is almost never the prompt: every tool call is answered by a
    `user` record holding a tool_result, and hooks, skills and task notifications inject more.
    Claude Code writes `origin.kind == "human"` on a typed prompt and `origin: null` on the prompt
    of a headless `claude -p` / SDK run and on a teammate message - measured over the corpus,
    those were 244 of the 268 prompts a looser rule added, and blocking a headless run on its own
    task brief is damage, not a learning signal. Headless runs that write no `origin` key at all
    are told apart by `entrypoint: sdk-*`. A transcript old enough to have neither falls back to
    excluding the known injected shapes.

    A prompt typed while the assistant is busy is written only as an `attachment` record of type
    `queued_command`, never as a `user` record; its `origin` tells it apart from the task
    notifications, subagent hand-backs and coordinator messages the same queue carries. Measured
    over the corpus: 368 such prompts, each recorded once (every one `absorbed_mid_turn`).

    A slash command with arguments is returned as `/name args` (see `slash_command`); a bare one
    and every other `<command-` record stay out. Replayed over the corpus before shipping (564
    sessions, 4,382 turn ends): the Stop gate's keyword verdict changed on 2 turns, both a
    `/goal` whose pasted backlog text says "instead of", and 33 of the 41 shadow rows that could
    not be placed for being a command now locate (the other 8 are bare skill commands).
    """
    if not _is_object(obj):
        return ""
    # A headless SDK run writes no `origin` key; its records name the entrypoint instead.
    if str(obj.get("entrypoint") or "").startswith("sdk"):
        return ""
    if obj.get("type") == "attachment":
        return _queued_human_text(obj.get("attachment"))
    if obj.get("type") != "user" or obj.get("isMeta") or obj.get("isCompactSummary"):
        return ""
    if "origin" in obj:
        origin = obj.get("origin")
        if not (_is_object(origin) and origin.get("kind") == "human"):
            return ""
    return _typed_text(text_of(_content(obj)))


def _queued_human_text(attachment: object) -> str:
    """The prompt of a `queued_command` attachment the person typed, else ""."""
    if not _is_object(attachment) or attachment.get("type") != "queued_command":
        return ""
    origin = attachment.get("origin")
    if not (_is_object(origin) and origin.get("kind") == "human"):
        return ""
    text = attachment.get("prompt")
    return _typed_text(text) if isinstance(text, str) else ""


def _typed_text(text: str) -> str:
    """`text` when the person typed it, a slash command with arguments as `/name args`, else ""."""
    if not text.strip():
        return ""
    command = slash_command(text)
    if command:
        return command
    return text if looks_typed(text) else ""


# A slash command's transcript record: exactly these three tags (in either order, CLI 2.1.260 and
# 2.1.283 differ), the arguments tag optional. Anything else in the record is some other shape.
_COMMAND_TAG = lazy_re(r"\s*<(command-name|command-message|command-args)>(.*?)</\1>\s*",
                       re.DOTALL)


def slash_command(text: str | None) -> str:
    """A slash command with arguments as the prompt-time hooks receive it (`/goal do 3-7`), else "".

    The person typed the command and its arguments, so the arguments are a prompt like any other
    (measured over the corpus: `/goal <task>` and `/plugin marketplace update ...`). A bare
    command (`/clear`, empty arguments) carries no prose to judge and stays out, as does every
    other `<command-`/`<local-command` record: the command's output, a caveat, a skill echo.
    """
    tags: dict[str, str] = {}
    pos, head = 0, (text or "").lstrip()
    if not head.startswith("<command-"):
        return ""
    while pos < len(head):
        match = _COMMAND_TAG.match(head, pos)
        if not match or match.group(1) in tags:
            return ""
        tags[match.group(1)] = match.group(2)
        pos = match.end()
    name, args = tags.get("command-name", "").strip(), tags.get("command-args", "").strip()
    if not name.startswith("/") or not args:
        return ""
    return "%s %s" % (name, args)


def is_hook_feedback(obj: object) -> bool:
    """True for the record a blocking Stop hook writes into the transcript."""
    if not _is_object(obj) or obj.get("type") != "user":
        return False
    return text_of(_content(obj)).lstrip().startswith(HOOK_FEEDBACK_PREFIXES)


def _records(data: bytes) -> Iterator[JsonObject]:
    """The JSON objects among the complete lines of `data` (bytes); any other line is skipped."""
    for raw in data.splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line.decode("utf-8", "replace"))
        except ValueError:
            continue
        if _is_object(obj):
            yield obj


def _scan(data: bytes) -> tuple[Turn, int]:
    """(Turn, number of typed prompts seen) for the complete JSONL lines of `data` (bytes)."""
    prompt = reply = before = ""
    prompts = 0
    answering_hook = False
    for obj in _records(data):
        if obj.get("type") == "assistant":
            # Each content block is its own record (thinking, text, tool_use), so skip the ones
            # with no text rather than letting a trailing tool_use blank the reply.
            if not answering_hook:
                reply = text_of(_content(obj)) or reply
            continue
        if is_hook_feedback(obj):
            answering_hook = True
            continue
        typed = human_text(obj)
        if typed:
            # A slash command often gets no assistant reply at all (`/plugin ...` runs locally),
            # so it keeps the newest reply standing: the prompt after it answers that reply, not
            # an empty one. Replayed over the corpus, resetting it blanked the reply before 57
            # later prompts.
            keep = typed.startswith("/") and bool(slash_command(text_of(_content(obj))))
            prompt, before, answering_hook = typed, reply, False
            reply = reply if keep else ""
            prompts += 1
    return Turn(prompt, reply or "", before), prompts


def scan(data: bytes) -> Turn:
    """The Turn among the complete JSONL lines of `data` (bytes)."""
    return _scan(data)[0]


def _tail(path: StrPath, window: int) -> tuple[bytes, int]:
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        if size > window:
            fh.seek(size - window)
            fh.readline()  # drop the partial first line after the seek
        return fh.read(), size


def read_turn(transcript_path: StrPath, tail_bytes: int = TAIL_BYTES,
              max_bytes: int = MAX_TAIL_BYTES) -> Turn:
    """The last Turn of the transcript, widening the tail until the turn is complete in it.

    Complete means the prompt is in the window and so is what it answered: an assistant text
    before it (the newest one is then necessarily inside the window, which is a suffix), or the
    PREVIOUS prompt, which proves the turn before had no text to find.
    """
    window = tail_bytes
    while True:
        try:
            data, size = _tail(transcript_path, window)
        except (OSError, TypeError, ValueError):
            return Turn("", "", "")
        turn, prompts = _scan(data)
        complete = bool(turn.prompt) and (bool(turn.reply_before_prompt) or prompts >= 2)
        if complete or window >= size or window >= max_bytes:
            return turn
        window *= 4


def last_reply(transcript_path: StrPath, tail_bytes: int = TAIL_BYTES,
               max_bytes: int = MAX_TAIL_BYTES) -> str:
    """The newest assistant text in the transcript, whether or not a prompt follows it.

    At UserPromptSubmit the new prompt may not be on disk yet, so "the reply before the last
    prompt" could name the reply before the PREVIOUS one. The newest assistant text is the one
    being answered either way."""
    turn = read_turn(transcript_path, tail_bytes, max_bytes)
    return turn.reply or turn.reply_before_prompt


# Skills are looked up over a wider tail than a turn: one invoked early in a long session is still
# loaded, and the only record of it is the Skill call itself.
SKILLS_TAIL_BYTES = 1024 * 1024
_FILE_TOOLS = ("Read", "Edit", "Write", "NotebookEdit")


def _tool_calls(transcript_path: StrPath, window: int) -> list[tuple[str, JsonObject]]:
    """(name, input) of every tool_use block in the transcript tail, oldest first."""
    try:
        data, _size = _tail(transcript_path, window)
    except (OSError, TypeError, ValueError):
        return []
    calls: list[tuple[str, JsonObject]] = []
    for obj in _records(data):
        if obj.get("type") != "assistant":
            continue
        content = _content(obj)
        for block in content if _is_list(content) else []:
            if _is_object(block) and block.get("type") == "tool_use":
                raw = block.get("input")
                inp: JsonObject = raw if _is_object(raw) else {}
                calls.append((str(block.get("name") or ""), inp))
    return calls


def _label(name: str, inp: Mapping[str, object]) -> str:
    """A short, safe label for one tool call. A Bash call is named by the description the model
    wrote for it, never by its command line, which can carry hostnames, paths and arguments."""
    if name == "Bash" or name in ("Agent", "Task"):
        desc = str(inp.get("description") or "").strip()
        return "%s: %s" % (name, desc) if desc else name
    if name in _FILE_TOOLS:
        path = str(inp.get("file_path") or inp.get("notebook_path") or "")
        base = path.replace("\\", "/").rsplit("/", 1)[-1]
        return "%s: %s" % (name, base) if base else name
    if name == "Skill":
        skill = str(inp.get("skill") or "").rsplit(":", 1)[-1]
        return "Skill: %s" % skill if skill else name
    return name


def recent_activity(transcript_path: StrPath, n: int = 6, cap: int = 300,
                    tail_bytes: int = TAIL_BYTES) -> str:
    """The last `n` tool calls as short labels, oldest first, trimmed to about `cap` characters:
    what "it" in a prompt like "check it again" refers to."""
    labels = [_label(name, inp) for name, inp in _tool_calls(transcript_path, tail_bytes)[-n:]]
    return excerpt("; ".join(label for label in labels if label), cap)


def skills_used(transcript_path: StrPath, tail_bytes: int = SKILLS_TAIL_BYTES) -> list[str]:
    """The skills invoked in the transcript tail, without their plugin prefix, sorted."""
    names = {str(inp.get("skill") or "").rsplit(":", 1)[-1]
             for name, inp in _tool_calls(transcript_path, tail_bytes) if name == "Skill"}
    return sorted(n for n in names if n)


# A CronCreate or ScheduleWakeup fire reaches UserPromptSubmit as bare text, and on CLI 2.1.283
# its payload carries the same keys as a typed prompt while its transcript record (isMeta,
# promptSource "system") is written only AFTER the hook ran. The scheduling call is the one thing
# already on disk: its `prompt` argument is the text that later arrives. Measured over the corpus,
# that call sits in the receiving transcript for 46 of 51 fires; the rest were scheduled by an
# earlier session and are not reachable from here.
SCHEDULING_TOOLS = ("CronCreate", "ScheduleWakeup")
# A cron fires long after it was created, so the WHOLE transcript is searched, not a turn tail.
# This runs on every typed prompt, twice (skill-router and recall-memory), and transcripts here
# reach 154 MB, so the file is STREAMED in fixed pieces rather than read as one bytes object
# (which cost ~140 MB of RSS per process, and a cap on it missed a cron created earlier in the
# file). Each piece is searched for the tool names as bytes and only the lines naming one are
# parsed, which keeps a prompt with no scheduling call in its session at one byte search per piece.
SCHEDULE_CHUNK_BYTES = 1024 * 1024
# A scheduling call is one small tool_use record; a line longer than this is a tool output that
# merely mentions the tool's name, and holding it whole would make memory follow the file again.
SCHEDULE_LINE_CAP = 4 * 1024 * 1024


def _lines_naming(data: bytes, needle: bytes) -> Iterator[bytes]:
    """Every complete line of `data` (bytes) that contains `needle`, each once."""
    seen: set[int] = set()
    start = data.find(needle)
    while start != -1:
        begin = data.rfind(b"\n", 0, start) + 1
        end = data.find(b"\n", start)
        end = len(data) if end == -1 else end
        if begin not in seen:
            seen.add(begin)
            yield data[begin:end]
        start = data.find(needle, end)


def _streamed_lines_naming(fh: IO[bytes], needles: Sequence[bytes]) -> Iterator[bytes]:
    """Every line of the binary file `fh` that contains one of `needles`, read in fixed pieces.

    Holds one piece plus the unfinished line it ends in; a line growing past SCHEDULE_LINE_CAP is
    dropped up to its newline. The last line counts even without a trailing newline.
    """
    carry, dropping = b"", False
    while True:
        piece = fh.read(SCHEDULE_CHUNK_BYTES)
        if not piece:
            break
        if dropping:
            cut = piece.find(b"\n")
            if cut == -1:
                continue
            piece, dropping = piece[cut + 1:], False
        data = carry + piece
        last = data.rfind(b"\n")
        complete, carry = data[:last + 1], data[last + 1:]
        if len(carry) > SCHEDULE_LINE_CAP:
            carry, dropping = b"", True
        yield from _lines_in(complete, needles)
    if carry and not dropping:
        yield from _lines_in(carry, needles)


def _lines_in(data: bytes, needles: Sequence[bytes]) -> Iterator[bytes]:
    for needle in needles:
        yield from _lines_naming(data, needle)


def scheduled_prompts(transcript_path: StrPath) -> set[str]:
    """The `prompt` argument of every CronCreate / ScheduleWakeup call in the transcript,
    stripped. Empty when the file is missing or unreadable."""
    # The name as a JSON string value, quotes included: a tool_use block's `"name":"CronCreate"`
    # carries them, while prose mentioning the tool (a Read of this module, an escaped \"name\"
    # inside a tool output) does not, so those long lines are never decoded.
    names = tuple(('"%s"' % tool).encode("ascii") for tool in SCHEDULING_TOOLS)
    found: set[str] = set()
    try:
        with open(transcript_path, "rb") as fh:
            for line in _streamed_lines_naming(fh, names):
                found |= _scheduled_in_line(line)
    except (OSError, TypeError, ValueError):
        return set()
    return found


def _scheduled_in_line(line: bytes) -> set[str]:
    """The scheduled prompts one transcript line's CronCreate / ScheduleWakeup calls carry."""
    found: set[str] = set()
    for obj in _records(line):
        content = _content(obj) if obj.get("type") == "assistant" else None
        for block in content if _is_list(content) else []:
            if (_is_object(block) and block.get("type") == "tool_use"
                    and block.get("name") in SCHEDULING_TOOLS
                    and _is_object(inp := block.get("input"))):
                prompt = str(inp.get("prompt") or "").strip()
                if prompt:
                    found.add(prompt)
    return found


def scheduled_by_the_session(prompt: str | None, transcript_path: StrPath | None) -> bool:
    """True when `prompt` is exactly the text a CronCreate / ScheduleWakeup call in this session
    scheduled: the harness is talking, not the person. A prompt that merely QUOTES that text is
    typed, so the comparison is whole-text, not a substring."""
    text = (prompt or "").strip()
    return bool(text) and bool(transcript_path) and text in scheduled_prompts(transcript_path)


def is_scheduled_record(obj: object) -> bool:
    """True for the record the harness writes for a scheduled fire, AFTER the prompt-time hooks
    ran: a `user` record with promptSource "system" and a scheduledTaskId. For reading a
    transcript afterwards; a prompt-time hook cannot see it yet (use scheduled_by_the_session)."""
    return (_is_object(obj) and obj.get("type") == "user"
            and obj.get("promptSource") == "system" and bool(obj.get("scheduledTaskId")))


def scheduled_text(obj: object) -> str:
    """The prompt text of a scheduled-fire record (see is_scheduled_record), else ""."""
    return text_of(_content(obj)) if is_scheduled_record(obj) else ""


def excerpt(text: str | None, cap: int) -> str:
    """`text` trimmed to about `cap` characters, keeping both ends: a reply's opening says what
    it is about and its end usually holds the question a short answer like "yes" refers to."""
    text = (text or "").strip()
    if len(text) <= cap:
        return text
    half = cap // 2
    if half == 0:  # text[-0:] would be the whole text
        return text[:max(0, cap)]
    return text[:half].rstrip() + EXCERPT_MARK + text[-half:].lstrip()
