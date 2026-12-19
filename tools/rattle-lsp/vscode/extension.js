// SPDX-License-Identifier: Apache-2.0
"use strict";

const fs = require("node:fs");
const path = require("node:path");

let client;

function launchOptions(config, development) {
  const python = config.get("pythonPath") || (process.platform === "win32" ? "python" : "python3");
  const override = config.get("serverPath");
  if (override && !path.isAbsolute(override)) {
    throw new Error("Set rattle.serverPath to an absolute path.");
  }
  const source = path.join(__dirname, "..", "server.py");
  const bundled = path.join(__dirname, "server", "server.py");
  const script = override || (development ? source : bundled);
  if (!fs.statSync(script, { throwIfNoEntry: false })?.isFile()) {
    throw new Error("Cannot find server.py. Set rattle.serverPath or reinstall Rattle Source.");
  }
  // The default executable transport is stdio. Selecting it explicitly would
  // append a --stdio argument, which the Python server does not take.
  return {
    command: python,
    args: ["-E", "-s", "-B", "-u", script],
    options: { cwd: path.dirname(script) },
  };
}

async function activate(
  context,
  vscode = require("vscode"),
  LanguageClient = require("vscode-languageclient/node").LanguageClient
) {
  if (!vscode.workspace.isTrusted) return;
  try {
    const server = launchOptions(
      vscode.workspace.getConfiguration("rattle"),
      context.extensionMode !== vscode.ExtensionMode.Production
    );
    client = new LanguageClient("rattle", "Rattle Source", server, {
      documentSelector: [{ scheme: "file", language: "rattle" }],
    });
    await client.start();
  } catch (error) {
    vscode.window.showErrorMessage(
      "Rattle Source could not start. Check Python 3.9+ and the Rattle settings, then reload the window. " + error.message
    );
  }
}

async function deactivate() {
  const running = client;
  client = undefined;
  if (running) await running.stop();
}

module.exports = { activate, deactivate };
