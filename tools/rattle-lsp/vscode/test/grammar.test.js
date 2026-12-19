// SPDX-License-Identifier: Apache-2.0
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const { test } = require("node:test");
const tm = require("vscode-textmate");
const onig = require("vscode-oniguruma");
const rattle = require("../syntaxes/rattle.tmLanguage.json");

test("named contracts, nested AnTT comments and return to executable code", async () => {
  await onig.loadWASM(fs.readFileSync(require.resolve("vscode-oniguruma/release/onig.wasm")));
  const registry = new tm.Registry({
    onigLib: Promise.resolve(onig),
    loadGrammar: async scope => {
      if (scope === "source.rattle") return rattle;
      if (scope !== "source.rust") return null;
      if (process.env.RUST_GRAMMAR) return require(process.env.RUST_GRAMMAR);
      // A Rust function scope competes with contract keywords up to its opening brace.
      return {
        scopeName: "source.rust",
        patterns: [
          { name: "comment.line.rust", match: "//.*$" },
          { name: "meta.function.definition.rust", begin: "fn ", end: "[{]", patterns: [
            { name: "variable.other.rust", match: "[a-z_]+" },
          ] },
        ],
      };
    },
  });
  const grammar = await registry.loadGrammar("source.rattle");
  let stack = tm.INITIAL;
  function line(text, at) {
    const next = grammar.tokenizeLine(text, stack);
    stack = next.ruleStack;
    const offset = text.indexOf(at);
    return next.tokens.find(t => t.startIndex <= offset && offset < t.endIndex).scopes;
  }
  line("pub fn max(x: u8, y: u8) -> u8", "max");
  assert.ok(line("    ensures upper { result ≡ 1", "upper").includes("entity.name.function.clause.rattle"));
  assert.ok(line("      {- {- } -} } -} record { a = 3 }", "record").includes("meta.contract.rattle"));
  assert.ok(line("      result ≡ x }", "≡").includes("keyword.operator.rattle"));
  assert.ok(!line("{ x }", "x").includes("meta.contract.rattle"));
  assert.ok(line("prove! { true -- }", "--").includes("comment.line.double-dash.rattle"));
  line("}", "}");
  assert.ok(line("ghost { from Test use foo };", "from").includes("meta.contract.rattle"));
  assert.ok(!line("// ensures { result", "result").includes("meta.contract.rattle"));
  registry.dispose();
});
