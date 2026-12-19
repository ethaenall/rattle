#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rattle source navigation over LSP stdio, or a JSON outline on the command line."""
from __future__ import annotations

import argparse
import bisect
import json
import re
import sys
from pathlib import Path

from outline import analyze


KINDS = {"fn": 12, "mod": 2, "struct": 23, "trait": 11, "enum": 10, "type": 5,
         "const": 14, "static": 13, "union": 23, "macro": 12}
COMPLETIONS = {"fn": 3, "mod": 9, "struct": 22, "trait": 8, "enum": 13, "type": 7,
               "const": 21, "static": 6, "union": 22, "macro": 3}
WORDS = re.compile(r"(?:r#)?[a-zA-Z_]\w*", re.ASCII)
MAX_FRAME = 16 << 20


def utf16len(text):
    return len(text.encode("utf-16-le")) // 2


class Document:
    def __init__(self, text, version=0):
        self.text, self.version = text, version
        self.starts = [0] + [m.end() for m in re.finditer(r"\r\n|[\r\n]", text)]
        self.symbols = analyze(text)

    def pos(self, offset):
        line = bisect.bisect_right(self.starts, offset) - 1
        return {"line": line, "character": utf16len(self.text[self.starts[line]:offset])}

    def span(self, start, end):
        return {"start": self.pos(start), "end": self.pos(end)}

    def name_range(self, sym):
        return self.span(sym.name_start, sym.name_end)

    def at(self, pos):
        line, col = pos["line"], pos["character"]
        if not 0 <= line < len(self.starts) or col < 0:
            return None
        start = self.starts[line]
        end = self.starts[line + 1] if line + 1 < len(self.starts) else len(self.text)
        text = self.text[start:end].rstrip("\r\n")
        prefix = text.encode("utf-16-le")[:2 * col]
        index = len(prefix.decode("utf-16-le", "ignore"))
        for match in WORDS.finditer(text):
            if match.start() <= index <= match.end():
                return match[0], self.span(start + match.start(), start + match.end())
        return None

    def describe(self, sym, uri):
        return {"name": sym.name, "kind": KINDS.get(sym.kind, 13),
                "location": {"uri": uri, "range": self.name_range(sym)}}

    def outline(self):
        return [{"name": s.name, "kind": KINDS.get(s.kind, 13),
                 "detail": s.signature.partition("\n")[0][:160],
                 "range": self.span(s.start, s.end), "selectionRange": self.name_range(s)}
                for s in self.symbols]


def preview(sym):
    value = (sym.doc + "\n\n" + sym.signature).strip()
    return value if len(value) <= 4096 else value[:4095] + "…"


class Server:
    def __init__(self):
        self.docs = {}
        self.started = self.stopped = self.hierarchical = False

    def dispatch(self, method, params):
        if method == "initialize":
            self.started = True
            support = params.get("capabilities", {}).get("textDocument", {})
            self.hierarchical = support.get("documentSymbol", {}).get("hierarchicalDocumentSymbolSupport", False)
            return {"serverInfo": {"name": "Rattle source preview"},
                    "capabilities": {"positionEncoding": "utf-16", "textDocumentSync": 1,
                                     "hoverProvider": True, "definitionProvider": True,
                                     "completionProvider": {}, "documentSymbolProvider": True,
                                     "workspaceSymbolProvider": True}}
        if method == "shutdown":
            self.stopped = True
            return None
        if method == "workspace/symbol":
            query = params["query"].casefold()
            return [doc.describe(s, uri) for uri, doc in self.docs.items()
                    for s in doc.symbols if query in s.name.casefold()]
        if not method.startswith("textDocument/"):
            raise NotImplementedError
        info = params["textDocument"]
        uri = info["uri"]
        doc = self.docs.get(uri)
        if method == "textDocument/didOpen":
            self.docs[uri] = Document(info["text"], info["version"])
        elif method == "textDocument/didClose":
            self.docs.pop(uri, None)
        elif not doc:
            return None
        elif method == "textDocument/didChange":
            changes = params["contentChanges"]
            if changes and info["version"] > doc.version and "range" not in changes[-1]:
                self.docs[uri] = Document(changes[-1]["text"], info["version"])
        elif method == "textDocument/documentSymbol":
            if self.hierarchical:
                return doc.outline()
            return [doc.describe(s, uri) for s in doc.symbols]
        elif method == "textDocument/completion":
            return [{"label": s.name, "kind": COMPLETIONS.get(s.kind, 1),
                     "detail": s.signature.partition("\n")[0][:160],
                     "documentation": {"kind": "plaintext", "value": preview(s)}}
                    for s in doc.symbols]
        elif method in ("textDocument/definition", "textDocument/hover"):
            token = doc.at(params["position"])
            if not token:
                return None
            name, span = token
            # Prefer declarations in this buffer. Return all ambiguous locations
            # and never invent a hover target for two methods of the same name.
            matches = [(uri, doc, s) for s in doc.symbols if s.name == name]
            if not matches:
                matches = [(key, other, s) for key, other in self.docs.items()
                           for s in other.symbols if s.name == name]
            if method == "textDocument/definition":
                return [{"uri": key, "range": other.name_range(s)} for key, other, s in matches]
            if len(matches) == 1:
                return {"contents": {"kind": "plaintext", "value": preview(matches[0][2])},
                        "range": span}
        else:
            raise NotImplementedError
        return None

    def reply(self, obj):
        if not isinstance(obj, dict) or not isinstance(obj.get("method"), str):
            return error(None, -32600, "Invalid request")
        method = obj["method"]
        if "id" not in obj:
            if self.started and not self.stopped and method in {
                "textDocument/didOpen", "textDocument/didChange", "textDocument/didClose"
            }:
                try:
                    self.dispatch(method, obj["params"])
                except (LookupError, TypeError, AttributeError, ValueError):
                    pass  # Notifications have no response channel.
            return None
        ident = obj["id"]
        if not self.started and method != "initialize":
            return error(ident, -32002, "Server not initialized")
        if self.stopped or (self.started and method == "initialize"):
            return error(ident, -32600, "Invalid server state")
        try:
            result = self.dispatch(method, obj.get("params") or {})
        except NotImplementedError:
            return error(ident, -32601, "Method not found")
        except (LookupError, TypeError, AttributeError, ValueError):
            return error(ident, -32602, "Invalid parameters")
        return {"jsonrpc": "2.0", "id": ident, "result": result}


def error(ident, code, message):
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}


def frame(data):
    body = json.dumps(data, separators=(",", ":")).encode()
    return b"Content-Length: %d\r\n\r\n" % len(body) + body


def read_body(stream):
    length = None
    for _ in range(64):
        line = stream.readline(8192)
        if not line:
            return None
        if line in (b"\n", b"\r\n"):
            break
        key, _, value = line.partition(b":")
        if key.lower() == b"content-length":
            if length is not None or not value.strip().isdigit():
                raise ValueError("Invalid Content-Length")
            length = int(value)
    else:
        raise ValueError("Header too long")
    if length is None or length > MAX_FRAME:
        raise ValueError("Missing or excessive Content-Length")
    data = stream.read(length)
    if len(data) != length:
        raise ValueError("Truncated message")
    return data


def serve(source, sink):
    server = Server()
    while True:
        data = read_body(source)
        if data is None:
            return 0 if server.stopped else 1
        try:
            obj = json.loads(data.decode())
        except (ValueError, RecursionError):
            response = error(None, -32700, "Parse error")
        else:
            if isinstance(obj, dict) and obj.get("method") == "exit":
                return 0 if server.stopped else 1
            response = server.reply(obj)
        if response is not None:
            sink.write(frame(response))
            sink.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outline", type=Path, help="print the file's declarations and contracts")
    args = parser.parse_args()
    try:
        if args.outline:
            doc = Document(args.outline.read_text(encoding="utf-8"))
            print(json.dumps([dict(item, signature=s.signature, doc=s.doc)
                              for item, s in zip(doc.outline(), doc.symbols)],
                             ensure_ascii=False, indent=2))
        else:
            sys.exit(serve(sys.stdin.buffer, sys.stdout.buffer))
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
