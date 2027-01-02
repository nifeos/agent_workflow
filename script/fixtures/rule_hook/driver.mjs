// Runs the rule hook's opencode plugin for script/rule_hook_plugin_test, with a stand-in for the
// context opencode gives it. It holds no rule of its own: it prints what the plugin did.
//
//     driver.mjs <plugin path> <directory> <JSON list of [tool, input] pairs>
//                [<JSON list of context events {sessionID, messages}>]
//
// A pair may have a third field, the agent that makes the call; without it the agent is `lane`.
//
// For each pair it runs the plugin's `execute.before` and prints one JSON object: `tool`, `ok`, the
// input afterwards, and the message when the call was refused.
//
// After the pairs, for each context event it calls every handler registered with
// `ctx.session.hook("context", ...)` in order and prints one JSON object: `context`, `sessionID`,
// the messages afterwards, `original` (the messages before), and `error` when a handler threw.
//
// Provisional name, minted 2026-12-23 (UTC) under nifeos/agent_workflow#446.

import { pathToFileURL } from "node:url";

const [pluginPath, directory, pairs, contexts] = process.argv.slice(2);
const plugin = (await import(pathToFileURL(pluginPath).href)).default;
const hooks = {};
const contextHooks = [];
const ctx = {
  location: { directory },
  session: {
    get: async () => {
      throw new Error("no session record");
    },
    context: async () => [{ role: "user", content: "hello" }],
    hook: (name, run) => {
      if (name === "context") contextHooks.push(run);
    },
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

for (const input of JSON.parse(contexts ?? "[]")) {
  const event = { sessionID: input.sessionID, messages: input.messages };
  const original = event.messages;
  try {
    for (const handler of contextHooks) await handler(event);
    console.log(JSON.stringify({
      context: true,
      sessionID: event.sessionID,
      messages: event.messages,
      original,
    }));
  } catch (error) {
    console.log(JSON.stringify({
      context: true,
      sessionID: event.sessionID,
      error: error.message,
    }));
  }
}
