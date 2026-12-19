# SPDX-License-Identifier: Apache-2.0
"""Review function header edits, including preconditions and postconditions."""
from __future__ import annotations

import argparse
import difflib
import sys
from collections import Counter, defaultdict
from pathlib import Path

from outline import analyze


def headers(text):
    # A multiset keeps duplicate method names visible without inventing a
    # one-to-one mapping between declarations from different impl blocks.
    return Counter((s.name, s.signature) for s in analyze(text) if s.kind == "fn")


def differences(before, after):
    """Discard exact matches, including reordered declarations and body edits."""
    old, new = headers(before), headers(after)
    def group(difference):
        groups = defaultdict(list)
        for name, signature in sorted(difference.elements()):
            groups[name].extend(signature.splitlines())
            groups[name].append("")
        return groups

    removed, added = group(old - new), group(new - old)
    for name in sorted(removed.keys() | added.keys()):
        yield from difflib.unified_diff(removed[name], added[name],
                                       "before/" + name, "after/" + name, lineterm="")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        old, new = (p.read_text(encoding="utf-8") for p in (args.before, args.after))
    except (OSError, UnicodeError) as exc:
        parser.error(str(exc))
    changed = False
    for line in differences(old, new):
        print(line)
        changed = True
    return int(changed)


if __name__ == "__main__":
    sys.exit(main())
