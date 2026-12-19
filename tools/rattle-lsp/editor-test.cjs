// SPDX-License-Identifier: Apache-2.0
// VS Code loads this file inside an isolated Extension Development Host.
const assert = require("node:assert/strict");
const path = require("node:path");
const vscode = require("vscode");

async function eventually(read, valid) {
  for (let i = 0; i < 75; i++) {
    const result = await read();
    if (valid(result)) return result;
    await new Promise(resolve => setTimeout(resolve, 200));
  }
  throw new Error("Timed out waiting for the Rattle provider");
}

exports.run = async () => {
  const uri = vscode.Uri.file(path.resolve(__dirname, "../../rattle/examples/chunks/src/lib.rt"));
  const doc = await vscode.workspace.openTextDocument(uri);
  await vscode.window.showTextDocument(doc);
  assert.equal(doc.languageId, "rattle");
  const extension = vscode.extensions.getExtension("ethaenall.rattle-source");
  assert.ok(extension);
  await extension.activate();
  const invoke = (name, ...args) => vscode.commands.executeCommand("vscode.execute" + name, uri, ...args);
  const outline = await eventually(() => invoke("DocumentSymbolProvider"), items =>
    items?.some(s => s.name === "each_chunk")
  );
  assert.equal(outline.length, 3);
  const [first] = outline;
  assert.equal(doc.getText(first.selectionRange), "each_chunk");
  const hover = await invoke("HoverProvider", first.selectionRange.start);
  const content = hover.flatMap(h => h.contents).map(value => value.value || value).join("\n");
  assert.match(content, /requires/);
  assert.match(content.replaceAll("\\", ""), /is_ready/);
  const call = doc.positionAt(doc.getText().indexOf("between("));
  const defs = await invoke("DefinitionProvider", call);
  assert.equal(defs.length, 1);
  const location = defs[0].range || defs[0].targetSelectionRange;
  assert.equal(doc.getText(location), "between");
  const completions = await invoke("CompletionItemProvider", call);
  assert.ok(completions.items.some(item => (item.label.label || item.label) === "number_rows"));
  const summary = "Rattle editor passed: .rt recognition, outline, contract hover, definition, completion.";
  console.log(summary);
  if (process.env.RATTLE_EDITOR_TEST_DIR) {
    const file = path.join(process.env.RATTLE_EDITOR_TEST_DIR, "passed.txt");
    require("node:fs").writeFileSync(file, summary + "\n", {flag: "wx"});
  }
};
