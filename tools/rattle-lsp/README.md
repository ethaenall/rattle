# Rattle source navigation

With Python 3.9 or later, get an outline of a real Rattle file without building the compiler. From the repository root, run the following.

```sh
./rattle-dev outline rattle/examples/chunks/src/lib.rt
```

Look for `each_chunk`. Its signature includes the named `has_size` and `is_ready` preconditions, the postcondition and the condition under which it can panic. Its documentation and exact selection range are available separately.

## Editor support

Use the [VS Code client](vscode/README.md) or configure a Language Server Protocol client to start the absolute path to `rattle-dev` with the argument `lsp`. The server uses standard input and output. It receives full document updates, reports positions in UTF-16 and only keeps open buffers in memory. No file watcher, build or network service is required.

| Action | Result |
| --- | --- |
| Hover over a unique declaration or use | Read documentation and the source header, including contracts. Long previews stop at 4,096 characters. |
| Go to definition | Find a declaration by spelling in the current file, falling back to other open files. If several match, see all candidate locations. |
| Open the outline | Browse a flat list of declarations, including methods. |
| Request completion | See the names declared in this file with their headers. |
| Search workspace symbols | Search names across open buffers, including unsaved edits. |

These are source-based matches. There is no name resolution, scope analysis, macro expansion, type checking or proof checking. A matching word in a comment or string can also trigger lookup. Function-local declarations and generated items are omitted. Syntax errors can hide items while editing. The server limits each input message to 16 MiB.

## Review a signature change

```sh
./rattle-dev compare before.rt after.rt
```

This prints a unified diff of the function headers the indexer found, including their contracts. Exact header matches cancel out even if bodies, documentation or declaration order changed. A rename appears as a removal and an addition. Duplicate names are grouped rather than matched to specific impls. Whitespace inside a header counts. This cannot determine semantic equivalence or whether a change is safe.

The exit code is 0 for matching extracted headers, 1 for differences and 2 if a file or argument cannot be read. Review the full diff as well, especially for attributes, types and macros.

## Verify

```sh
python3 -B -m unittest discover -s tools/rattle-lsp
python3 -B tools/rattle-lsp/check_corpus.py
```

The second command checks that the reported source ranges are in bounds and match their identifiers throughout tracked `.rt` files under `rattle/`, excluding third-party code. This includes negative compiler fixtures. It checks the ranges of returned results and cannot detect every missed declaration.

With the [client dependencies](vscode/README.md) installed, run a real editor test from the root in an isolated VS Code profile.

```sh
profile=$(mktemp -d)
RATTLE_EDITOR_TEST_DIR="$profile" code --user-data-dir "$profile/data" \
  --extensions-dir "$profile/extensions" --disable-extensions \
  --extensionDevelopmentPath="$PWD/tools/rattle-lsp/vscode" \
  --extensionTestsPath="$PWD/tools/rattle-lsp/editor-test.cjs"
cat "$profile/passed.txt"
```

The editor test opens the chunks example and checks file recognition, outlines, contract hover, definition lookup and completion. The result file is written only after the assertions pass.
