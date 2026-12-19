# Rattle display

Align a diagnostic underline with its token in a terminal that renders wide
characters in two cells and combining marks in zero cells. Keep the original
line and character column for editors.

The compiler's [excerpt renderer](../../rattle/compiler/cli/src/render.rt)
counts characters. In this example, the token starts in character column 10,
but its first cell on screen is 12 because each of the two Han characters
takes two cells. The original marker starts two cells early.

```text
 --> case.rt:2:10
  |
2 | let 漢字 = bad;
  |            ^^^
```

Run from the repository root using Python 3.9 or later. The command form
streams standard error, leaves standard output alone and returns the child
process's exit code. The second form filters a saved report.

```sh
python3 tools/rattle-display/align.py -- rattle build --help
python3 tools/rattle-display/align.py < report.stderr
```

To try a wide-character example without building a compiler, run

```sh
python3 tools/rattle-display/align.py <<'REPORT'
 --> case.rt:2:10
  |
2 | let 漢字 = bad;
  |          ^^^
REPORT
```

The filter recognizes Rattle's four-line source excerpts, including notes.
It adjusts the padding before the carets and their count. It preserves ANSI
colors around the lines and tokens. Unrecognized layouts pass through.
Apply it once to the original report. A marker covering a wide token has
no information about whether an earlier filter already widened it.

The width model uses Python's Unicode data. Wide and fullwidth characters
take two cells, nonspacing and enclosing marks take zero and other printable
characters take one. Some terminals treat ambiguous characters, joined
emoji and complex scripts differently. Lines containing nonprintable
characters pass through. The compiler already renders a tab as a space.
This tool cannot recover original tabs from its output.

## Tests

```sh
python3 -B tools/rattle-display/test_align.py -v
```

The integration test uses a local Rust compiler with edition 2024 support.
It extracts the actual line, column and rendering routines, omits their
AnTT contracts and supplies the two data types those routines use. It tests
CRLF input, tabs, wide text and combining marks. Further tests cover existing
stderr fixtures, notes, terminal colors, malformed reports, exit status and
separate streams. This is a display aid outside the compiler. The tests do
not build the Rattle toolchain or establish any proof.
