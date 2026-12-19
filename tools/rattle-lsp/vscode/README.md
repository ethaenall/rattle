# Rattle Source for VS Code

Open a local `.rt` file to highlight Rattle contracts and browse declarations. Use **Go to Symbol in Editor**, hover over a name to read its contract, or press **F12** to find definitions. Completions come from the current document. Workspace symbols and definitions search open Rattle files. The Python server reads in-memory buffers, including unsaved edits. It skips macro expansion, type checking and proof verification.

## Run from this checkout

Use desktop VS Code 1.82 or later with its built-in Rust grammar enabled, Node.js 20 or later and Python 3.9 or later. From the repository root, run the following in a shell with the VS Code CLI on its path.

```sh
cd tools/rattle-lsp/vscode
npm ci --ignore-scripts
npm test
code --new-window --extensionDevelopmentPath="$PWD" ../../../rattle
```

Open an example such as `tests/programs/separate/a/src/lib.rt`. The extension activates in trusted workspaces only. Open a second Rattle file and use **Go to Symbol in Workspace** to search both. The client starts `../server.py` over standard input and output in development. It needs no network service or compiler.

**Settings** are machine-scoped. Use `rattle.pythonPath` for an interpreter executable (default `python3`, or `python` on Windows) and `rattle.serverPath` for an absolute path to another copy of `server.py`. Keep `outline.py` beside the script. Reload the VS Code window after a change. To troubleshoot startup, open **View → Output → Rattle Source**.

## Tests and packaging

The tests exercise activation with a stub editor, talk to the Python server over stdio, and check TextMate tokenization. To cover precedence against your installed Rust grammar as well, set `RUST_GRAMMAR` to the absolute path of VS Code's `extensions/rust/syntaxes/rust.tmLanguage.json` before running `npm test`.

With the VS Code extension packaging CLI available, run `vsce package` here to make a local VSIX. The prepublish script copies the server sources and license into `server/`. The installed client looks there unless the machine settings override it.
