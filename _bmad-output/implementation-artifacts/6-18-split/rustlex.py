"""Minimal Rust lexer state: which lines begin inside a string/char literal or
block comment. Used so a dedent never touches literal contents (Story 6.18)."""
import re


def lines_starting_in_literal(lines):
    """Return the set of 0-based line indices whose first byte lies inside a
    string literal (normal, byte, raw) or a block comment."""
    text = "\n".join(lines)
    inside = []  # (start_offset, end_offset) of multi-line literal/comment spans
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if text.startswith("/*", i):
            depth, j = 1, i + 2
            while j < n and depth:
                if text.startswith("/*", j):
                    depth += 1; j += 2
                elif text.startswith("*/", j):
                    depth -= 1; j += 2
                else:
                    j += 1
            inside.append((i, j)); i = j
            continue
        m = re.compile(r'b?r(#*)"').match(text, i)
        if m and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_")):
            close = '"' + m.group(1)
            j = text.find(close, m.end())
            j = n if j < 0 else j + len(close)
            inside.append((i, j)); i = j
            continue
        if c == '"' or (c == "b" and text.startswith('b"', i) and (i == 0 or not (text[i - 1].isalnum() or text[i - 1] == "_"))):
            j = i + (2 if c == "b" else 1)
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            inside.append((i, j + 1)); i = j + 1
            continue
        if c == "'":
            # char literal ('x', '\n', '\u{..}', '{') vs lifetime ('a)
            m = re.compile(r"'(\\u\{[0-9a-fA-F]+\}|\\.|[^\\'\n])'").match(text, i)
            if m:
                i = m.end(); continue
        i += 1
    # line start offsets
    starts, off = [], 0
    for l in lines:
        starts.append(off); off += len(l) + 1
    out = set()
    k = 0
    spans = sorted(inside)
    for idx, s in enumerate(starts):
        while k < len(spans) and spans[k][1] <= s:
            k += 1
        if k < len(spans) and spans[k][0] < s < spans[k][1]:
            out.add(idx)
    return out
