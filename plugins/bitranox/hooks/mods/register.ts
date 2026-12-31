import type { EngineInterface, Register } from "claude-code";

// The tools' rules live in hooks/mod_bridge.py and the Python it calls; this module only relays.
const TIMEOUT_MS = 60_000;
// The keys tool.call carries beside the tool's own arguments (ToolCallReserved plus AgentLoop).
const RESERVED = new Set(["tool", "tool_use_id", "consent", "agentId"]);

const str = (description: string) => ({ type: "string", description });
const REPO = str("a directory inside the repository whose OPEN-WORK.md this acts on; default the session cwd");

const TOOLS = [
  {
    name: "backlog_list",
    description:
      "List the OPEN-WORK.md backlog items of the repo at `repo` (default: the session's cwd), open by default. Read it before backlog_add to choose a rank. Lines with no [rank] are not in `items`: they come back under `unranked` with a `note`, so an empty `items` alone does not mean an empty backlog. A `due` line, when there is one, names the items whose time-gated check has come due and can be done now.",
    inputSchema: {
      type: "object",
      properties: { state: { type: "string", enum: ["open", "closed", "all"] }, repo: REPO },
    },
  },
  {
    name: "backlog_add",
    description:
      "Add one item to the OPEN-WORK.md backlog at the git top level of `repo` (default: the session's cwd); when the work is in another repo than the cwd, pass that repo, or the item lands in the cwd's backlog. YOU choose the rank: USER items above FOUND ones, a USER item the user deferred below the live USER items but above every FOUND one, bigger size first within an origin. The tool refuses a rank any line already holds or cites as [N] (closed lines included) or a commit message in the repo's history cites as [N], and suggests free tens, and refuses a FOUND item ranked above an open USER item. Until a planned item is added, refer to it by position, not by the rank you mean to give it: that citation would take the rank. Omit `raised` unless you know when it was first raised: the tool then writes today's date with '?', never a guessed one. When the item is a check that cannot be done before a certain time (a cooldown, an expiry, a scheduled run), pass that time as `due`: session start and backlog_list announce the item once it has passed, while a time written only in the text is never announced. The result's `path` names the file written; in a linked worktree its `note` says the main checkout's copy lacks the line until the commit reaches it, so say where the line is before telling the user it was added. When this repo has no backlog yet the result says `created`, and the call is refused if a directory above it holds an OPEN-WORK.md (the session's cwd may have drifted into a nested repo) unless you pass create_new. A claim that the user approved, agreed or accepted something must quote the user's own words (or carry a decision-check: \"<term>\" marker that resolves in USER-DECISIONS.jsonl), or the call is refused.",
    inputSchema: {
      type: "object",
      required: ["rank", "origin", "what", "size", "open", "next"],
      properties: {
        rank: { type: "integer", minimum: 1 },
        origin: { type: "string", enum: ["USER", "FOUND"] },
        what: str("what it is, one line (the user's own words for a USER item)"),
        size: str("how much is left; 'unknown' is honest, an invented count is not"),
        open: str("why it is still open"),
        next: str("the concrete next action"),
        raised: str("YYYY-MM-DD, YYYY-MM-DD? or unknown; omit for today with '?'"),
        due: str("YYYY-MM-DD, or a UTC instant YYYY-MM-DDTHH:MMZ, before which the check cannot be done; omit when nothing is time-gated"),
        create_new: { type: "boolean", description: "start a separate backlog here even though a directory above holds one" },
        repo: REPO,
      },
    },
  },
  {
    name: "backlog_close",
    description: "Close one solved OPEN-WORK.md item by rank: its line is DELETED. Give the reason; put it in the commit message that ships the change, since the file keeps no trace of it.",
    inputSchema: {
      type: "object",
      required: ["rank", "reason"],
      properties: { rank: { type: "integer", minimum: 1 }, reason: str("why it is closed, one line"), repo: REPO },
    },
  },
  {
    name: "memory_add",
    description:
      "Capture or update one curated bitranox memory fact (the memory engine's add). `level` is the directory whose subtree the fact concerns (default: the session cwd); an update must target the level that owns the fact, or it is refused as SlugCollision. The hook is trigger-first ('When <situation>, <directive>'), at most 500 chars; warnings come back in the result.",
    inputSchema: {
      type: "object",
      required: ["title", "hook"],
      properties: {
        title: str("short title"),
        hook: str("one line, trigger-first"),
        body: str("the fact body (multi-line allowed); omit it on an update to keep the stored body, a new fact needs one"),
        level: str("directory to capture at; default the session cwd"),
        type: { type: "string", enum: ["user", "feedback", "project", "reference"] },
        slug: str("target an existing fact explicitly"),
        skill: str("the skill this fact is tied to, e.g. bitranox:compuse-git"),
      },
    },
  },
  {
    name: "contrib_add",
    description:
      "Queue one bitranox hook or skill contribution (contrib_queue add) instead of fixing the tool in place during unrelated work. A duplicate or an already closed intent is not re-queued; the result says why. For a skill:<name> that lives in this repository's .claude/skills, the result carries a note: make that edit now with bitranox:meta-skill-writer instead.",
    inputSchema: {
      type: "object",
      required: ["what", "target", "why"],
      properties: {
        what: str("the change, one line"),
        target: str("where it goes, e.g. hook or skill:<name>"),
        why: str("the evidence it is needed"),
      },
    },
  },
] as const;

function failure(tool: string, kind: string, message: string) {
  return { ok: false, tool, error: { kind, message } };
}

function envelopeFrom(tool: string, run: { exitCode: number; stdout: string; stderr: string }) {
  try {
    const parsed: unknown = JSON.parse(run.stdout);
    if (parsed !== null && typeof parsed === "object" && "ok" in parsed) return parsed;
  } catch {
    // not an envelope: report what the bridge printed instead
  }
  const said = (run.stderr || run.stdout).slice(0, 2000);
  return failure(tool, "BridgeFailed", `exit ${run.exitCode}: ${said}`);
}

// The bridge's exit codes: 0 done, 1 refused (a normal answer the model acts on), anything else
// could not run. Only a success or a refusal is a result.
const ANSWERED = new Set([0, 1]);

// A string, not the envelope object: core validates the result of a plugin-registered tool as a
// string or an array of content blocks and turns anything else into a tool_use_error. The plugin
// test kit has no engine beneath it and never runs that validation, so only a live session shows it.
function answer(envelope: unknown) {
  return { result: JSON.stringify(envelope) as never };
}

// A call that could not run reaches the model as a tool error, not as an ordinary answer: `deny`
// is "the text ... as an error result" (ToolCallResult, claude-code/index.d.ts line 12633).
function toolError(envelope: unknown) {
  return { deny: JSON.stringify(envelope) };
}

function relay(tool: string, run: { exitCode: number; stdout: string; stderr: string }) {
  const envelope = envelopeFrom(tool, run);
  const unparsed = (envelope as { error?: { kind?: string } }).error?.kind === "BridgeFailed";
  return ANSWERED.has(run.exitCode) && !unparsed ? answer(envelope) : toolError(envelope);
}

const NO_GIT_BASH =
  "no bash.exe of Git for Windows found (beside git on PATH, the Git install dirs); " +
  "install Git for Windows or set CLAUDE_CODE_GIT_BASH_PATH";

const parentOf = (dir: string) => dir.replace(/[\\/][^\\/]*$/, "");

// The bash that runs the bridge, or undefined when Windows has no Git Bash. A bare "bash" there can
// be WSL's in System32, which finds no C: path at all, so it is never used. The places searched and
// their order are those of hooks/hook-server.cmd; keep the two in step.
async function findBash($: EngineInterface): Promise<string | undefined> {
  const configured = await $.env.get("CLAUDE_CODE_GIT_BASH_PATH");
  if (configured) return configured;
  if ((await $.env.get("OS")) !== "Windows_NT") return "bash";

  // exists() rejects for a network location: such an entry is skipped, it does not end the search.
  const exists = (path: string) => $.fs.exists(path).catch(() => false);
  for (const entry of ((await $.env.get("PATH")) ?? "").split(";")) {
    const dir = entry.trim().replace(/^"|"$/g, "").replace(/[\\/]+$/, "");
    if (!dir || !(await exists(`${dir}\\git.exe`))) continue;
    const up = parentOf(dir);
    for (const base of [up, parentOf(up)]) {
      if (await exists(`${base}\\bin\\bash.exe`)) return `${base}\\bin\\bash.exe`;
    }
  }
  const local = await $.env.get("LOCALAPPDATA");
  const bases = [
    await $.env.get("ProgramFiles"),
    await $.env.get("ProgramFiles(x86)"),
    local && `${local}\\Programs`,
  ];
  for (const base of bases) {
    if (base && (await exists(`${base}\\Git\\bin\\bash.exe`))) return `${base}\\Git\\bin\\bash.exe`;
  }
  return undefined;
}

export const register: Register = (on) => {
  on("session.start", async ($, e, next) => {
    for (const spec of TOOLS) await $.tool.register(spec as never);
    return next(e);
  });

  for (const spec of TOOLS) {
    on("tool.call", { tool: `mcp__bitranox__${spec.name}` }, async ($, e) => {
      const input = Object.fromEntries(
        Object.entries(e as Record<string, unknown>).filter(([k]) => !RESERVED.has(k)),
      );
      const bash = await findBash($);
      if (bash === undefined) return toolError(failure(spec.name, "BridgeFailed", NO_GIT_BASH));
      const root = $.plugin.root;
      // The bridge inherits the claude process's environment, which carries no
      // CLAUDE_CODE_SESSION_ID (only Bash-tool children get it), so backlog_add's approval check
      // could not find the transcript. The id goes beside the input, which is the model's to fill.
      // An id that cannot be read goes as "": the bridge then judges without the transcript.
      const sessionId = await $.session.id().catch(() => "");
      try {
        const run = await $.process.run(
          [bash, `${root}/hooks/run-python.sh`, `${root}/hooks/mod_bridge.py`],
          { stdin: JSON.stringify({ tool: spec.name, input, session_id: sessionId }), timeoutMs: TIMEOUT_MS },
        );
        return relay(spec.name, run);
      } catch (err) {
        return toolError(failure(spec.name, "BridgeFailed", String(err)));
      }
    }).catch(($, e, next) =>
      next.called ? next(e) : { deny: `bitranox: the ${spec.name} tool failed before it ran.` },
    );
  }
};
