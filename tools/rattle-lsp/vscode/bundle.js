// SPDX-License-Identifier: Apache-2.0
// Copy only the server sources and license into the extension for a local VSIX.
const fs = require("node:fs");
const path = require("node:path");
const output = path.join(__dirname, "server");
fs.mkdirSync(output, { recursive: true });
for (const name of ["server.py", "outline.py"]) {
  fs.copyFileSync(path.join(__dirname, "..", name), path.join(output, name));
}
fs.copyFileSync(path.join(__dirname, "../../../LICENSE"), path.join(output, "LICENSE"));
