// Runs the rule hook's opencode plugin for script/rule_hook_plugin_test, with a stand-in for the
// context opencode gives it. It holds no rule of its own: it prints what the plugin did.
//
//     driver.mjs <plugin path> <directory> <JSON list of [tool, input] pairs>
//
// A pair may have a third field, the agent that makes the call; without it the agent is `lane`.
//
// For each pair it runs the plugin's `execute.before` and prints one JSON object: `tool`, `ok`, the
// input afterwards, and the message when the call was refused.
//
// Provisional name, minted 2026-12-23 (UTC) under nifeos/agent_workflow#446.

import { pathToFileURL } from "node:url";

const [pluginPath, directory, pairs] = process.argv.slice(2);
const plugin = (await import(pathToFileURL(pluginPath).href)).default;
const hooks = {};
const ctx = {
  location: { directory },
  session: {
    get: async () => {
      throw new Error("no session record");
    },
    context: async () => [{ role: "user", content: "hello" }],
  },
  tool: {
    hook: (name, run) => {
      hooks[name] = run;
    },
  },
};
await plugin.setup(ctx);

for (const [index, [tool, input, agent = "lane"]] of JSON.parse(pairs).entries()) {
  const event = { tool, input, sessionID: "ses_test", id: `call_${index}`, agent };
  try {
    await hooks["execute.before"](event);
    console.log(JSON.stringify({ tool, ok: true, input: event.input }));
  } catch (error) {
    console.log(JSON.stringify({ tool, ok: false, input: event.input, message: error.message }));
  }
}
