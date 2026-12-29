// An opencode plugin that runs agent_workflow's executive guard, script/executive_guard, before
// every tool call of the executive agent, and refuses the call with the guard's message when it
// exits 2 (README, "The executive's checks").
//
// Provisional name, minted 2026-12-29 (UTC) in nifeos/agent_workflow#931.

import { spawnSync } from "node:child_process";
import { isAbsolute, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const GUARD = fileURLToPath(new URL("../../../script/executive_guard", import.meta.url));

export default {
  id: "executive_guard",
  async setup(ctx: any) {
    ctx.tool.hook("execute.before", async (e: any) => {
      if (e.agent !== "executive") return;
      const workdir = e.input?.workdir;
      const directory = ctx.location?.directory;
      let cwd;
      if (typeof workdir === "string" && workdir !== "") {
        if (isAbsolute(workdir)) {
          cwd = workdir;
        } else if (typeof directory === "string" && directory !== "") {
          cwd = resolve(directory, workdir);
        } else {
          cwd = workdir;
        }
      } else {
        cwd = directory;
      }
      const r = spawnSync(GUARD, [], {
        input: JSON.stringify({ agent: e.agent, tool: e.tool, input: e.input, cwd }),
        encoding: "utf8",
        timeout: 15000,
      });
      if (r.status === 2) throw new Error(String(r.stderr ?? "").trim());
      if (r.status !== 0) {
        throw new Error(
          `executive_guard: the guard did not run (${r.error?.message ?? "exit " + r.status}); stop and report it`,
        );
      }
    });
  },
};
