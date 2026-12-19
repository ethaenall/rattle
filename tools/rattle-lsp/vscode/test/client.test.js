// SPDX-License-Identifier: Apache-2.0
"use strict";

const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const path = require("node:path");
const { test } = require("node:test");
const rpc = require("vscode-jsonrpc/node");
const extension = require("../extension");
const manifest = require("../package.json");

const source = path.resolve(__dirname, "../../server.py");

// Exercise the extension lifecycle without opening an editor or touching a profile.
async function launch(settings = {}, trusted = true, mode = "dev") {
  const state = {};
  const host = {
    ExtensionMode: { Production: "production" },
    workspace: {
      isTrusted: trusted,
      getConfiguration(name) {
        assert.equal(name, "rattle");
        return { get: key => settings[key] };
      },
    },
    window: { showErrorMessage(message) { state.error = message; } },
  };
  class Client {
    constructor(id, name, executable, options) {
      state.command = executable;
      state.selector = options.documentSelector;
    }
    async start() { state.started = true; }
    async stop() { state.stopped = true; }
  }
  await extension.activate({ extensionMode: mode }, host, Client);
  await extension.deactivate();
  return state;
}

test("only .rt files can activate the client in a trusted workspace", async () => {
  assert.deepEqual(manifest.contributes.languages[0].extensions, [".rt"]);
  assert.equal(manifest.capabilities.untrustedWorkspaces.supported, false);
  assert.deepEqual(await launch({}, false), {});
  const state = await launch();
  assert.deepEqual(state.selector, [{ scheme: "file", language: "rattle" }]);
  assert.equal(state.command.args.at(-1), source);
  assert.equal(state.command.transport, undefined);
  assert.ok(state.started && state.stopped);
});

test("settings are separate arguments and reject relative or missing scripts", async () => {
  const state = await launch({ pythonPath: "/with spaces/python3", serverPath: source }, true, "production");
  assert.equal(state.command.command, "/with spaces/python3");
  assert.equal(state.command.args.at(-1), source);
  assert.equal(state.command.options.shell, undefined);
  assert.match((await launch({ serverPath: "../server.py" })).error, /absolute/);
  assert.match((await launch({ serverPath: source + ".absent" })).error, /Cannot find/);
});

test("the selected executable speaks LSP over stdio", { timeout: 8000 }, async t => {
  const { command: spec } = await launch();
  const child = spawn(spec.command, spec.args, spec.options);
  t.after(() => { if (child.exitCode == null) child.kill(); });
  const exited = once(child, "exit");
  const connection = rpc.createMessageConnection(
    new rpc.StreamMessageReader(child.stdout), new rpc.StreamMessageWriter(child.stdin)
  );
  t.after(() => connection.dispose());
  connection.listen();
  const info = await connection.sendRequest("initialize", { processId: null, rootUri: null, capabilities: {} });
  assert.equal(info.capabilities.hoverProvider, true);
  await connection.sendNotification("initialized", {});
  const uri = "file:///example.rt";
  const text = "fn double(x: u8) -> u8 ensures { result ≡ x + x } { x + x }";
  await connection.sendNotification("textDocument/didOpen", {
    textDocument: { uri, languageId: "rattle", version: 1, text },
  });
  const [symbol] = await connection.sendRequest("textDocument/documentSymbol", { textDocument: { uri } });
  assert.equal(symbol.name, "double");
  const hover = await connection.sendRequest("textDocument/hover", {
    textDocument: { uri }, position: { line: 0, character: 4 },
  });
  assert.match(hover.contents.value, /result ≡ x \+ x/);
  // The server takes full document changes and searches only open buffers.
  await connection.sendNotification("textDocument/didChange", {
    textDocument: { uri, version: 2 },
    contentChanges: [{ text: "fn renamed() {}" }],
  });
  const items = await connection.sendRequest("textDocument/completion", { textDocument: { uri } });
  assert.deepEqual(items.map(item => item.label), ["renamed"]);
  const other = "file:///caller.rt";
  await connection.sendNotification("textDocument/didOpen", {
    textDocument: { uri: other, languageId: "rattle", version: 1, text: "fn call() { renamed(); }" },
  });
  const target = { textDocument: { uri: other }, position: { line: 0, character: 13 } };
  const locations = await connection.sendRequest("textDocument/definition", target);
  assert.deepEqual(locations.map(loc => loc.uri), [uri]);
  await connection.sendNotification("textDocument/didClose", { textDocument: { uri } });
  assert.deepEqual(await connection.sendRequest("workspace/symbol", { query: "renamed" }), []);
  await connection.sendRequest("shutdown");
  await connection.sendNotification("exit");
  assert.deepEqual(await exited, [0, null]);
});
