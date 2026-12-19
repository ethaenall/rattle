# SPDX-License-Identifier: Apache-2.0
"""Source outlines for the editor. No macro expansion, resolution or proof checking.

Offsets count Python characters in the supplied string. A declaration spans
its full body, but its signature stops before the body or final semicolon.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Symbol:
    name: str
    kind: str
    signature: str
    start: int
    end: int
    name_start: int
    name_end: int
    doc: str = ""


# Handle both kinds of block comment iteratively, including incomplete input.
_RATTLE_COMMENT = re.compile(r"/\*|\*/")
_ANTT_COMMENT = re.compile(r"{-|-}")


def _comment_end(text, start, markers):
    opening = text[start:start + 2]
    depth = 1
    for marker in markers.finditer(text, start + 2):
        depth += 1 if marker[0] == opening else -1
        if depth == 0:
            return marker.end()
    return len(text)


# Inside a contract AnTT has different comment, literal and identifier rules.
# See compiler/syntax/src/antt_text.rt. Consume it as one opaque token so
# that nested braces cannot end the function signature.
_ANTT = re.compile(
    r'''\{-|(?<![^ \n\t(){}.;,@⦃⦄])--[^\n]*|«[^»\n]*»?|'''
    r'''"(?:[^"\\\n]|\\[^\n])*"?|b'(?:[^'\\]|\\.)'|[{}]'''
)


def _contract_end(text, start):
    depth, pos = 1, start + 1
    while match := _ANTT.search(text, pos):
        pos = match.end()
        if match[0] == "{-":
            pos = _comment_end(text, match.start(), _ANTT_COMMENT)
        elif match[0] == "{":
            depth += 1
        elif match[0] == "}":
            depth -= 1
            if depth == 0:
                return pos
    return len(text)


_CLAUSES = {"requires", "ensures", "always", "canceled", "panics_only_if", "total_if", "spec"}
_NAME = re.compile(r"(?:r#)?[a-zA-Z_]\w*", re.ASCII)


def _is_contract(words):
    # parser/signatures.rt accepts both a star and a name on a clause.
    if len(words) >= 2:
        pair = words[-2], words[-1]
        if pair in {("prove", "!"), ("for", '"'), ("<contract>", "=")}:
            return True
    if len(words) >= 3 and words[-3] == "ghost" and words[-1] in {":", "="}:
        return True
    if not words:
        return False
    if words[-1] == "ghost":
        return True
    i = len(words) - 1
    if words[i] not in _CLAUSES and _NAME.fullmatch(words[i]):
        i -= 1
    if i >= 0 and words[i] == "*":
        i -= 1
    return i >= 0 and words[i] in _CLAUSES and (i == 0 or words[i - 1] not in {"->", "::", "&"})


_TOKEN = re.compile(
    r'''\s+|//[^\r\n]*|/\*|[bc]?r(#*)"|[bc]?"(?:[^"\\]|\\.)*"?|'''
    r"""b?'(?:[^'\\\n]|\\(?:x[\da-fA-F]{2}|u\{[\da-fA-F_]+\}|.))'|"""
    r"""'\w+|(?:r#)?\w+|->|::|.""",
    re.DOTALL | re.ASCII,
)
_CLOSE = {"(": ")", "[": "]", "{": "}"}


def _tokens(text):
    words, spans, pairs = [], [], {}
    stack = []
    pos = 0
    while pos < len(text):
        token = _TOKEN.match(text, pos)
        word, start, pos = token[0], pos, token.end()
        if word.isspace():
            continue
        if word.startswith("//"):
            if not word.startswith("///") or word.startswith("////"):
                continue
            word = "<doc>"
        elif word == "/*":
            pos = _comment_end(text, start, _RATTLE_COMMENT)
            if not text.startswith("/**", start) or text.startswith("/***", start):
                continue
            word = "<doc>"
        elif token[1] is not None:
            closing = '"' + token[1]
            end = text.find(closing, pos)
            pos = len(text) if end < 0 else end + len(closing)
            word = '"'
        elif '"' in word:
            word = '"'
        elif word == "{" and _is_contract(words):
            pos = _contract_end(text, start)
            word = "<contract>"
        elif word in _CLOSE:
            stack.append(len(words))
        elif stack and word == _CLOSE[words[stack[-1]]]:
            pairs[stack.pop()] = len(words)
        words.append(word)
        spans.append((start, pos))
    return words, spans, pairs


_ITEMS = {"fn", "struct", "enum", "trait", "mod", "const", "static", "type", "union", "macro_rules"}
_MODIFIERS = {"safe", "unsafe", "async", "extern", "asm", "default", "final", "override"}


def _after_modifiers(words, pairs, i):
    n = len(words)
    if i < n and words[i] == "pub":
        i += 1
        if i < n and words[i] == "(":
            i = pairs.get(i, n) + 1
    while i < n:
        word = words[i]
        if word == "const":
            # A named constant starts a separate item.
            if i + 1 == n or words[i + 1] not in _MODIFIERS | {"fn"}:
                break
        elif word not in _MODIFIERS:
            break
        i += 1
        if word == "extern" and i < n and words[i] == '"':
            i += 1
    return i


def _header_end(words, pairs, i, kind):
    while i < len(words):
        word = words[i]
        if word in {";", "}"}:
            break
        if word == "{" and kind not in {"type", "static", "const"}:
            # A braced const argument such as Array<{ N + 1 }> is still in the header.
            close = pairs.get(i)
            if close is None or close + 1 == len(words) or words[close + 1] not in {">", ","}:
                break
        if word in _CLOSE:
            if kind == "macro":
                break
            i = pairs.get(i, len(words))
        i += 1
    return min(i, len(words))


def analyze(text: str) -> list[Symbol]:
    """Return a flat, source-ordered list, including methods and module members."""
    words, spans, pairs = _tokens(text)
    result = []
    i, n = 0, len(words)
    while i < n:
        docs = []
        while i < n and words[i] in {"<doc>", "#"}:
            if words[i] == "<doc>":
                start, end = spans[i]
                doc = text[start + 3:end]
                docs.append((doc[:-2] if text[start + 1] == "*" else doc).strip())
                i += 1
            else:
                i += 1
                if i < n and words[i] == "!":
                    i += 1
                if i < n and words[i] == "[":
                    i = pairs.get(i, n) + 1
        start = i
        i = _after_modifiers(words, pairs, i)
        if i >= n:
            break
        kind = words[i]
        if kind == "impl" or (kind == "{" and "extern" in words[start:i]):
            # Descend into impl and foreign blocks without inventing a name.
            i = _header_end(words, pairs, i, kind) + 1
            continue
        if kind not in _ITEMS:
            i = pairs.get(i, i) + 1
            continue
        i += 1
        if kind == "macro_rules":
            if i == n or words[i] != "!":
                continue
            kind = "macro"
            i += 1
        if kind == "static" and i < n and words[i] == "mut":
            i += 1
        if i >= n or not _NAME.fullmatch(words[i]):
            continue
        name = words[i]
        name_start, name_end = spans[i]
        i = _header_end(words, pairs, i + 1, kind)
        end, sig_end = len(text), len(text)
        if i < n:
            sig_end = spans[i][0]
            if words[i] in _CLOSE:
                close = pairs.get(i)
                if close is not None:
                    end = spans[close][1]
                if kind not in {"trait", "mod"}:
                    i = close if close is not None else n
            else:
                end = sig_end if words[i] == "}" else spans[i][1]
        begin = spans[start][0]
        result.append(Symbol(name, kind, text[begin:sig_end].rstrip(), begin, end,
                             name_start, name_end, "\n".join(docs)))
        i += 1
    return result
