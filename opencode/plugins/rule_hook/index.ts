// An opencode plugin that runs agent_workflow's rule hook, script/hooks/refuse-rule-breaks, before
// every shell tool call, and after one that asks `: lane-owner`. It sends the hook the same event
// Claude Code does, with `"harness": "opencode"`, and refuses the call with the hook's message when
// the hook exits 2 (README, "The rule hook").
//
// Provisional name, minted 2026-12-13 (UTC) in nifeos/agent_workflow#37.
//
// BUGS. It sees only the `shell` and `bash` tools, and the hook's own BUGS apply. It is a guard
// against mistakes, not a sandbox: the junior may edit files anywhere (it must, to save a patch
// outside the repository), so it could edit this plugin or the hook, as a Claude Code agent could
// edit its settings. The hard limits stay the rule.

import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const HOOK = fileURLToPath(new URL("../../../script/hooks/refuse-rule-breaks", import.meta.url));

function run(command: string, sessionID: string, agent: string, cwd: string) {
  const input = JSON.stringify({
    hook_event_name: "PreToolUse",
    tool_name: "Bash",
    tool_input: { command },
    cwd,
    session_id: sessionID,
    agent_type: agent,
    harness: "opencode",
  });
  return spawnSync(HOOK, [], { input, encoding: "utf8", timeout: 15000 });
}

function isShell(tool: unknown): boolean {
  return tool === "shell" || tool === "bash";
}

function workdir(ctx: any, e: any): string {
  const w = e.input?.workdir;
  return typeof w === "string" && w !== "" ? w : ctx.location.directory;
}

export default {
  id: "rule_hook",
  async setup(ctx: any) {
    ctx.tool.hook("execute.before", async (e: any) => {
      const command = e.input?.command;
      if (!isShell(e.tool) || typeof command !== "string" || command === "") return;
      const r = run(command, e.sessionID, e.agent, workdir(ctx, e));
      if (r.status === 2) throw new Error(String(r.stderr ?? "").trim());
      if (r.status === 0) return;
      throw new Error(
        `rule_hook: the rule hook did not run (${r.error?.message ?? "exit " + r.status}); stop and report it`,
      );
    });

    ctx.tool.hook("execute.after", async (e: any) => {
      const command = e.input?.command;
      if (!isShell(e.tool) || typeof command !== "string" || !command.includes("lane-owner")) return;
      const r = run(command, e.sessionID, e.agent, workdir(ctx, e));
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
  },
};
