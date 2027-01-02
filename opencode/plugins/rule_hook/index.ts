// An opencode plugin that runs agent_workflow's rule hook, script/hooks/refuse-rule-breaks, before
// every shell and subagent tool call, and after one that asks `: lane-owner`. It sends the hook the
// same event Claude Code does, with `"harness": "opencode"`, and refuses the call with the hook's
// message when the hook exits 2 (README, "The rule hook").
//
// It also reads the token-ceiling warning marker on each context event and adds the warning user
// message (README, "The token ceiling").
//
// It also gives every opencode agent its agent ID (README, "Agent IDs"). With each shell call it
// sends the session id, the session's parent session id and the session's first message, so the
// hook binds the row that message names with THE LINE, or mints a row under the agent its parent
// session names. With each `subagent` call it sends an Agent event, so the hook mints the child
// under the calling session's UUID and puts the child's line at the top of its prompt, and it sends
// the child's session id from the result so the hook binds it. Nothing here decides an ID: the
// hook and `script/agent_id` own the ledger.
//
// It also reads the time-limit warning marker on each context event and adds the warning to the
// named session's messages, counting down the minutes left from its `at` (README, "Heavy commands").
//
// Provisional name, minted 2026-12-13 (UTC) in nifeos/agent_workflow#37.
//
// BUGS. It sees only the `shell`, `bash` and `subagent` tools, and the hook's own BUGS apply. It is
// a guard against mistakes, not a sandbox: the junior may edit files anywhere (it must, to save a
// patch outside the repository), so it could edit this plugin or the hook, as a Claude Code agent
// could edit its settings. The hard limits stay the rule. The session lookups are read from
// opencode's own API, whose shapes this file reads defensively: when one changes, the hook mints a
// root row for a session whose parent it cannot name, and binds a child by its first message alone.
// The token-ceiling warning reaches only the session that the launcher named, not a subagent below
// it.
// The time-limit warning reaches only the session the launcher named, not a subagent below it.

import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const HOOK = fileURLToPath(new URL("../../../script/hooks/refuse-rule-breaks", import.meta.url));

type SessionFacts = { parent?: string; prompt: string; model?: string };

const facts = new Map<string, SessionFacts>();

function textOf(content: unknown): string {
  if (typeof content === "string") return content;
  if (!Array.isArray(content)) return "";
  return content
    .filter((block: any) => block?.type === "text" && typeof block.text === "string")
    .map((block: any) => block.text)
    .join("\n\n");
}

function firstUserText(messages: unknown): string {
  const list = Array.isArray(messages)
    ? messages
    : Array.isArray((messages as any)?.messages)
      ? (messages as any).messages
      : [];
  const first = list.find((message: any) => message?.role === "user" || message?.type === "user");
  if (first === undefined) return "";
  return textOf(first.content ?? first.text);
}

async function sessionFacts(ctx: any, sessionID: string): Promise<SessionFacts> {
  const cached = facts.get(sessionID);
  if (cached !== undefined) return cached;
  let parent: string | undefined;
  let prompt = "";
  let model: string | undefined;
  try {
    const info = await ctx.session.get({ sessionID });
    const record = info?.info ?? info;
    if (typeof record?.parentID === "string" && record.parentID !== "") parent = record.parentID;
    const selected = record?.model;
    if (typeof selected === "string" && selected !== "") model = selected;
    else if (selected !== null && typeof selected === "object" &&
             typeof selected.providerID === "string" && typeof selected.id === "string") {
      model = `${selected.providerID}/${selected.id}` +
        (typeof selected.variant === "string" && selected.variant !== "" ? `#${selected.variant}` : "");
    }
  } catch {
    // No session record: the hook will mint a root row.
  }
  try {
    prompt = firstUserText(await ctx.session.context({ sessionID }));
  } catch {
    // No first message: the hook binds by the session's parent, or mints a root row.
  }
  const entry = { parent, prompt, model };
  facts.set(sessionID, entry);
  return entry;
}

function toolName(tool: unknown): string {
  return tool === "subagent" ? "Agent" : "Bash";
}

function run(event: any) {
  const input = JSON.stringify(event);
  return spawnSync(HOOK, [], { input, encoding: "utf8", timeout: 15000 });
}

function isShell(tool: unknown): boolean {
  return tool === "shell" || tool === "bash";
}

function isSubagent(tool: unknown): boolean {
  return tool === "subagent";
}

function workdir(ctx: any, e: any): string {
  const w = e.input?.workdir;
  return typeof w === "string" && w !== "" ? w : ctx.location.directory;
}

function childSessionID(result: any): string | undefined {
  const candidates = [result?.sessionID, result?.output?.sessionID, result?.metadata?.sessionID];
  for (const value of candidates) {
    if (typeof value === "string" && value !== "") return value;
  }
  return undefined;
}

function timeLimitWarning(sessionID: string): string | undefined {
  const cache = process.env.XDG_CACHE_HOME || join(process.env.HOME || homedir(), ".cache");
  const markerPath = join(cache, "agent_workflow", "opencode", "sessions",
    `${sessionID}.limit-warning`);
  let marker: any;
  try {
    marker = JSON.parse(readFileSync(markerPath, "utf8"));
  } catch {
    return undefined;
  }
  if (marker === null || typeof marker !== "object" || Array.isArray(marker)) return undefined;
  if (marker.session !== sessionID) return undefined;
  if (!Number.isInteger(marker.minutes) || marker.minutes <= 0) return undefined;
  if (typeof marker.at !== "string" ||
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(marker.at) ||
      Number.isNaN(Date.parse(marker.at))) return undefined;
  const left = Math.max(1, marker.minutes -
    Math.floor(Math.max(0, (Date.now() - Date.parse(marker.at)) / 1000) / 60));
  const unit = left === 1 ? "minute" : "minutes";
  return `This run reaches its time limit in about ${left} ${unit}. ` +
    "Push what you have committed and report where you stand.";
}

export default {
  id: "rule_hook",
  async setup(ctx: any) {
    ctx.session.hook("context", (event: any) => {
      if (!Array.isArray(event.messages)) return;
      const warning = timeLimitWarning(event.sessionID);
      if (warning === undefined) return;
      event.messages = [
        ...event.messages,
        { role: "user", content: [{ type: "text", text: warning }] },
      ];
    });

    ctx.tool.hook("execute.before", async (e: any) => {
      if (!isShell(e.tool) && !isSubagent(e.tool)) return;
      const extras = await sessionFacts(ctx, e.sessionID);
      const event = {
        hook_event_name: "PreToolUse",
        tool_name: toolName(e.tool),
        tool_input: isShell(e.tool) ? { command: e.input?.command } : e.input,
        tool_use_id: e.id,
        cwd: workdir(ctx, e),
        session_id: e.sessionID,
        parent_session: extras.parent,
        prompt: extras.prompt,
        model: extras.model,
        agent_type: e.agent,
        harness: "opencode",
      };
      const r = run(event);
      if (r.status === 2) throw new Error(String(r.stderr ?? "").trim());
      if (r.status !== 0) {
        throw new Error(
          `rule_hook: the rule hook did not run (${r.error?.message ?? "exit " + r.status}); stop and report it`,
        );
      }
      if (isShell(e.tool)) return;
      let answer: any;
      try {
        answer = JSON.parse(r.stdout || "{}")?.hookSpecificOutput?.updatedInput;
      } catch {
        return;
      }
      if (answer !== undefined && answer !== null) e.input = answer;
    });

    ctx.tool.hook("execute.after", async (e: any) => {
      if (isSubagent(e.tool)) {
        const child = childSessionID(e.result);
        if (child === undefined) return;
        run({
          hook_event_name: "PostToolUse",
          tool_name: "Agent",
          tool_input: e.input,
          tool_use_id: e.id,
          cwd: workdir(ctx, e),
          session_id: e.sessionID,
          agent_type: e.agent,
          tool_response: { agentId: child },
          harness: "opencode",
        });
        return;
      }
      const command = e.input?.command;
      if (!isShell(e.tool) || typeof command !== "string" || !command.includes("lane-owner")) return;
      const r = run({
        hook_event_name: "PreToolUse",
        tool_name: "Bash",
        tool_input: { command },
        cwd: workdir(ctx, e),
        session_id: e.sessionID,
        prompt: facts.get(e.sessionID)?.prompt,
        parent_session: facts.get(e.sessionID)?.parent,
        model: facts.get(e.sessionID)?.model,
        agent_type: e.agent,
        harness: "opencode",
      });
      if (r.status !== 0) return;
      let text: unknown;
      try {
        text = JSON.parse(r.stdout)?.hookSpecificOutput?.additionalContext;
      } catch {
        return;
      }
      if (typeof text !== "string") return;
      e.result.content = [{ type: "text", text }];
      if (e.result.output !== null && typeof e.result.output === "object") {
        e.result.output.output = text;
      }
    });

    ctx.session.hook("context", async (event: any) => {
      try {
        const sessionID = event?.sessionID;
        if (typeof sessionID !== "string" || sessionID === "") return;
        const cache = process.env.XDG_CACHE_HOME ||
          (process.env.HOME ? `${process.env.HOME}/.cache` : "");
        if (cache === "") return;
        let marker: any;
        try {
          marker = JSON.parse(
            readFileSync(
              join(cache, "agent_workflow", "opencode", "sessions", `${sessionID}.warn`),
              "utf8",
            ),
          );
        } catch {
          return;
        }
        if (marker === null || typeof marker !== "object" ||
            !Number.isInteger(marker.total) || !Number.isInteger(marker.ceiling)) {
          return;
        }
        if (!Array.isArray(event.messages)) return;
        const warning =
          `This session has used ${marker.total} of ${marker.ceiling} weighted tokens, and the launcher ends it above that. Start no new work or gate. Commit and push now, report what is left, and end your turn, so that a fresh junior session can carry on.`;
        event.messages.push({ role: "user", content: [{ type: "text", text: warning }] });
      } catch {
        return;
      }
    });
  },
};
