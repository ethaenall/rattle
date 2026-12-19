# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0

"""Exercise the renderer's actual column and excerpt functions with rustc."""

from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

import align

HERE = Path(__file__).resolve().parent


def render_examples():
    # The CLI is self-hosted. These routines are in the common Rust subset
    # once the source file contracts are omitted. Stand in for the two data
    # types, without reimplementing the column or rendering algorithm.
    compiler = HERE.parents[1] / "rattle/compiler"
    base = (compiler / "base/src/source.rt").read_text(encoding="utf-8")
    methods = base[base.index("    pub fn line("):base.index("impl PartialEq for SourceFile")]
    methods = re.sub(r"^ +ensures .*\n", "", methods, flags=re.MULTILINE)
    cli = (compiler / "cli/src/render.rt").read_text(encoding="utf-8")
    program = """
        #[derive(Clone, Copy)]
        struct Span(u32, u32);
        impl Span {
            fn start(self) -> u32 { self.0 }
            fn len(self) -> u32 { self.1 }
        }
        struct SourceFile { text: String }
        impl SourceFile {
            fn as_str(&self) -> &str { &self.text }
    """ + methods + cli[cli.index("fn excerpt("):] + r"""
        fn main() {
            for (line, token) in [
                ("let 漢字 = bad;", "bad"),
                ("let answer = 漢字;", "漢字"),
                ("let e\u{301} = bad;", "bad"),
                ("let arg = e\u{301};", "e\u{301}"),
                ("\tlet x = bad;", "bad"),
            ] {
                let text = format!("// first\r\n{line}\r\n");
                let span = Span(text.find(token).unwrap() as u32, token.len() as u32);
                print!("{}", excerpt("case.rt", &SourceFile {text}, span, None));
            }
        }
    """
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        binary = Path(tmp) / "excerpt"
        subprocess.run(["rustc", "--edition=2024", "-Dwarnings", "-", "-o", binary],
                       encoding="utf-8", input=program, check=True)
        return subprocess.check_output([binary])


class Alignment(unittest.TestCase):
    def test_renderer(self):
        original = render_examples()
        lines = list(align.align(original.splitlines(keepends=True)))
        # Each marker starts below its token in terminal cells. Position
        # headers still use the source column that an editor needs.
        self.assertEqual(lines[3::4], [
            b"  |            ^^^\n",
            b"  |              ^^^^\n",
            b"  |         ^^^\n",
            b"  |           ^\n",
            b"  |          ^^^\n",
        ])
        self.assertEqual(lines[0], b" --> case.rt:2:10\n")
        for i, line in enumerate(original.splitlines(keepends=True)):
            if i % 4 != 3:
                self.assertEqual(lines[i], line)

    def test_existing_error_snapshots(self):
        snapshots = sorted((HERE.parents[1] / "rattle/tests").rglob("*.stderr"))
        self.assertTrue(snapshots)
        for snapshot in snapshots:
            with self.subTest(snapshot=snapshot):
                raw = snapshot.read_bytes()
                self.assertEqual(b"".join(align.align(raw.splitlines(keepends=True))), raw)

    def test_notes_colors_and_crlf(self):
        raw = ("\x1b[1mnote: the borrow is at C:/main.rt:12:3\x1b[0m\r\n"
               "   |\r\n12 | \x1b[34m値\x1b[0m б\r\n"
               "   |   \x1b[31m^\x1b[0m\r\n").encode()
        self.assertEqual(b"".join(align.align(raw.splitlines(keepends=True))),
                         raw.replace(b"|   \x1b[31m", b"|    \x1b[31m"))

    def test_zero_length_at_line_end(self):
        lines = [" --> f.rt:3:2\n", "  |\n", "3 | 語\n", "  |  ^"]
        result = list(align.align(line.encode() for line in lines))
        self.assertEqual(result[-1], b"  |   ^")

    def test_preserve_unrecognized_input(self):
        raw = " --> f.rt:3:2\n  |\n3 | 語a\n  |  ^\n".encode()
        for other in [
            raw.replace(b"3:2", b"3:1"),
            raw.replace(b"3 |", b"2 |"),
            raw.replace(b"  |\n", b"\n"),
            raw.replace(b"^", b"^ label"),
            raw.replace(b"^", b"^^^"),
            raw.replace(b"a\n", b"\xff\n"),
            raw.replace(b"a\n", b"\t\n"),
            raw.replace(b" -->", b"log:"),
            raw.replace(b"^", b"\x1b[K^"),
            raw.replace(b"  |  ^", b"  | \x1b[1m ^"),
            raw.replace("語".encode(), b"f"),
            raw.split(b"  |  ^")[0],
        ]:
            with self.subTest(data=other):
                self.assertEqual(b"".join(align.align(other.splitlines(keepends=True))), other)

    def test_filter_preserves_non_utf8_and_non_diagnostics(self):
        data = b"\xfe\xff\n  | ^\r\nno trailing newline"
        result = subprocess.run([sys.executable, HERE / "align.py"], input=data,
                                capture_output=True, check=True)
        self.assertEqual(result.stdout, data)
        self.assertEqual(result.stderr, b"")

    def test_command_exit_status_and_streams(self):
        sample = " --> x.rt:1:2\n  |\n1 | 水x\n  |  ^\n".encode()
        cmd = [sys.executable, HERE / "align.py", "--", sys.executable, "-c",
               f"import sys; print('ok'); sys.stderr.buffer.write({sample!r}); sys.exit(7)"]
        result = subprocess.run(cmd, capture_output=True)
        self.assertEqual(result.returncode, 7)
        self.assertEqual(result.stdout, b"ok\n")
        self.assertEqual(result.stderr, sample.replace(b"|  ^", b"|   ^"))


if __name__ == "__main__":
    unittest.main()
