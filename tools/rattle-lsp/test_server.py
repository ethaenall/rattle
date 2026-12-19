# SPDX-License-Identifier: Apache-2.0
"""Exercise actual stdio messages, transient editor state, and the CLI."""
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest

from server import Document, MAX_FRAME, Server, frame, read_body

HERE = Path(__file__).resolve().parent
SAMPLE = HERE.parents[1] / "rattle/examples/chunks/src/lib.rt"
A = "file:///example.rt"
B = "file:///chunks.rt"


def msg(method, ident=None, **params):
    request = {"jsonrpc": "2.0", "method": method, "params": params}
    if ident is not None:
        request["id"] = ident
    return request


def opened(uri, source):
    return msg("textDocument/didOpen", textDocument={
        "uri": uri, "version": 1, "languageId": "rattle", "text": source,
    })


class Editor(unittest.TestCase):
    def setUp(self):
        self.server = Server()
        self.server.reply(msg("initialize", 0))

    def test_process_handles_utf8_frames_and_real_source(self):
        data = SAMPLE.read_text(encoding="utf8")
        requests = [
            msg("initialize", 0, capabilities={"textDocument": {
                "documentSymbol": {"hierarchicalDocumentSymbolSupport": True}}}),
            msg("initialized"), opened(B, data),
            msg("textDocument/documentSymbol", 1, textDocument={"uri": B}),
            msg("textDocument/hover", 2, textDocument={"uri": B},
                position={"line": 9, "character": 9}),
            msg("shutdown", 3), msg("exit"),
        ]
        wires = b"".join(map(frame, requests))
        output = subprocess.run([sys.executable, "-B", str(HERE / "server.py")],
                                input=wires, capture_output=True, check=True, timeout=5)
        self.assertFalse(output.stderr)
        stream = io.BytesIO(output.stdout)
        responses = [json.loads(read_body(stream)) for _ in range(4)]
        self.assertIsNone(read_body(stream))
        self.assertEqual([m["id"] for m in responses], list(range(4)))
        self.assertEqual(responses[0]["result"]["capabilities"]["textDocumentSync"], 1)
        self.assertEqual(responses[1]["result"][0]["selectionRange"]["start"],
                         {"line": 9, "character": 7})
        hover = responses[2]["result"]["contents"]
        self.assertEqual(hover["kind"], "plaintext")
        self.assertIn("requires is_ready", hover["value"])
        self.assertIn("λ it.", hover["value"])
        self.assertIsNone(responses[3]["result"])

    def test_positions_and_definition(self):
        text = '/* 😀 */ fn x() {}\r\nfn main() { x(); }'
        self.server.reply(opened(A, text))
        doc = Document(text)
        self.assertEqual(doc.pos(text.index("x")), {"line": 0, "character": 12})
        answer = self.server.reply(msg("textDocument/definition", 1, textDocument={"uri": A},
                                      position={"line": 1, "character": 12}))
        self.assertEqual(answer["result"][0]["range"]["start"], doc.pos(text.index("x")))
        self.assertIsNone(doc.at({"line": 200, "character": 0}))

    def test_replaces_stale_buffers_and_releases_them(self):
        self.server.reply(opened(A, "fn old() {}"))
        for version, name in [(3, "current"), (2, "stale")]:
            self.server.reply(msg("textDocument/didChange", textDocument={"uri": A, "version": version},
                                  contentChanges=[{"text": "fn " + name + "() {}"}]))
        for feature, field in [("documentSymbol", "name"), ("completion", "label")]:
            result = self.server.reply(msg("textDocument/" + feature, 1, textDocument={"uri": A}))
            self.assertEqual([i[field] for i in result["result"]], ["current"])
        self.server.reply(msg("textDocument/didClose", textDocument={"uri": A}))
        self.assertFalse(self.server.docs)
        self.assertEqual(self.server.reply(msg("workspace/symbol", 2, query=""))["result"], [])

    def test_navigation_across_open_files_and_ambiguous_names(self):
        self.server.reply(opened(A, "fn caller() { work(); }"))
        self.server.reply(opened(B, "fn work() {}"))
        at = dict(textDocument={"uri": A}, position={"line": 0, "character": 15})
        locations = self.server.reply(msg("textDocument/definition", 1, **at))["result"]
        self.assertEqual([item["uri"] for item in locations], [B])
        self.server.reply(opened(B, "impl A {fn work() {}} impl B {fn work() {}}"))
        self.assertIsNone(self.server.reply(msg("textDocument/hover", 2, **at))["result"])
        self.assertEqual(len(self.server.reply(msg("textDocument/definition", 3, **at))["result"]), 2)

    def test_lifecycle_and_errors(self):
        server = Server()
        self.assertEqual(server.reply(msg("workspace/symbol", 1))["error"]["code"], -32002)
        server.reply(msg("initialize", 2))
        self.assertEqual(server.reply(msg("no/such/method", 3))["error"]["code"], -32601)
        self.assertEqual(server.reply(msg("textDocument/hover", 4))["error"]["code"], -32602)
        self.assertIsNone(server.reply(msg("shutdown", 5))["result"])
        self.assertEqual(server.reply(msg("workspace/symbol", 6, query=""))["error"]["code"], -32600)

    def test_length_and_framing(self):
        raw = '{"note":"λ"}'.encode()
        header = b"Content-Type: application/vscode-jsonrpc; charset=utf-8\r\n"
        self.assertEqual(read_body(io.BytesIO(header + b"content-length: %d\r\n\r\n" % len(raw) + raw)), raw)
        for bad in (b"2\r\nContent-Length: 2", b"99", b"-1", str(MAX_FRAME+1).encode()):
            with self.assertRaises(ValueError):
                read_body(io.BytesIO(b"Content-Length: " + bad + b"\r\n\r\n{}"))

    def test_json_cli(self):
        output = subprocess.check_output([sys.executable, "-B", str(HERE / "server.py"),
                                          "--outline", str(SAMPLE)], timeout=5)
        first, _, _ = json.loads(output)
        self.assertEqual(first["name"], "each_chunk")
        self.assertIn("requires has_size", first["signature"])


if __name__ == "__main__":
    unittest.main()
