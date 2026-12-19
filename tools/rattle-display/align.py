#!/usr/bin/env python3
# Copyright 2026 Open Rattle contributors
# SPDX-License-Identifier: Apache-2.0

"""Align Rattle's diagnostic carets to terminal cells, preserving source positions."""

import argparse
import re
import subprocess
import sys
import unicodedata
from collections import deque


# See rattle/compiler/cli/src/render.rt, excerpt and underline. Rattle emits
# plain text. A build tool may wrap the lines or carets in ANSI colors.
SGR = re.compile(rb"\x1b\[[0-9;:]*m")
LOCATION = re.compile(rb"(?: +--> |note: [^:]{1,80} at ).+:([1-9][0-9]{0,9}):([1-9][0-9]{0,9})")
MARKER = re.compile(rb"( +\| )( *)(\^+)")


def cells(text):
    width = 0
    for char in text:
        if unicodedata.category(char) in ("Mn", "Me"):
            continue
        width += 2 if unicodedata.east_asian_width(char) in ("F", "W") else 1
    return width


def aligned_marker(location, gutter, source, raw):
    """Accept the four lines of an excerpt. Change only spaces and carets."""
    header = LOCATION.fullmatch(location)
    marker = MARKER.fullmatch(SGR.sub(b"", raw.rstrip(b"\r\n")))
    if not header or not marker:
        return raw
    number, column = header.groups()
    prefix = number + b" | "
    bar, spaces, carets = marker.groups()
    if (gutter != b" " * len(number) + b" |" or bar != gutter + b" "
            or not source.startswith(prefix) or len(spaces) + 1 != int(column)):
        return raw
    try:
        text = source[len(prefix):].decode("utf-8")
    except UnicodeDecodeError:
        return raw
    start = len(spaces)
    end = start + len(carets)
    if start > len(text) or end > max(len(text), start + 1) or not text.isprintable():
        return raw

    # Require contiguous padding and caret runs, including when colored.
    # Never discard escape sequences in a line we don't understand.
    if bar + spaces not in raw or carets not in raw:
        return raw
    indent = cells(text[:start])
    width = max(1, cells(text[start:end]))
    return raw.replace(bar + spaces, bar + b" " * indent, 1).replace(carets, b"^" * width, 1)


def align(lines):
    """Stream bytes and look back only as far as an excerpt's location."""
    context = deque(maxlen=3)
    for line in lines:
        if b"^" in line and len(context) == 3 and not context[-1].isascii():
            yield aligned_marker(*context, line)
        else:
            yield line
        context.append(SGR.sub(b"", line.rstrip(b"\r\n")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs=argparse.REMAINDER,
                        help="-- rattle COMMAND ... to process stderr, or omit to filter stdin")
    args = parser.parse_args().command
    if args[:1] == ["--"]:
        args = args[1:]
        if not args:
            parser.error("provide the compiler command after --")
    if not args:
        sys.stdout.buffer.writelines(align(sys.stdin.buffer))
        return 0
    try:
        child = subprocess.Popen(args, stderr=subprocess.PIPE)
    except OSError as error:
        print(error, file=sys.stderr)
        return 127 if isinstance(error, FileNotFoundError) else 126
    with child:
        for line in align(child.stderr):
            sys.stderr.buffer.write(line)
            sys.stderr.buffer.flush()
        code = child.wait()
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(main())
