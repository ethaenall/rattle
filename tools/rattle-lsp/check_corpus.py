#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check source ranges over tracked Rattle inputs, including error fixtures."""
from pathlib import Path
import subprocess

from server import Document

ROOT = Path(__file__).resolve().parents[2]


def check():
    files = symbols = functions = examples = 0
    paths = subprocess.check_output(["git", "ls-files", "-z", "rattle/*.rt"], cwd=ROOT)
    for filename in paths.decode().split("\0"):
        if not filename or "/third_party/" in filename:
            continue
        text = (ROOT / filename).read_bytes().decode()
        doc = Document(text)
        previous = -1
        for item in doc.symbols:
            if not (previous < item.start <= item.name_start < item.name_end <= item.end <= len(text)
                    and text[item.name_start:item.name_end] == item.name
                    and text.startswith(item.signature, item.start)):
                raise ValueError(f"bad source range in {filename} at {item.start}")
            previous = item.start
            functions += item.kind == "fn"
        files += 1
        examples += filename.startswith("rattle/examples/")
        symbols += len(doc.symbols)
    if not files:
        raise ValueError("no tracked Rattle files found")
    print(f"{files:,} files including {examples:,} examples. {symbols:,} symbol ranges checked "
          f"({functions:,} functions).")


if __name__ == "__main__":
    check()
