#!/usr/bin/env python3
"""Story 6.7 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`: per-file,
per-method change cards rendered as whole-method git diffs against the story's
base, with hover tooltips, the two essence figures worked through on a real test
fixture (true numbers, printed by a temporary test that was removed again), the
footprint measured by the tool, an AC/test traceability table, both code-review
chunks and a reviewer checklist. Output is a pure-ASCII local file; it is never
uploaded.

Three repositories change, each on `story-6-7-evidence-validation` against its
`main` (the Story 6.6 merges). Both sides of every file are read with
`git show <ref>:<path>`, never from a working tree.

Footprint inputs (all written by `tools/footprint/footprint.py`):

    story-6-7-review.base.footprint.json  --json --base <three repos>=<main> (schnorr before / after)
    story-6-7-review.footprint.json       --json --scheme bls-min-sig / bls-min-pk (after; review chunk 1)
    story-6-6-review.footprint.json       the BLS "before" (the 6.6 page's measurement)

    python3 story-6-7-review.gen.py   ->   story-6-7-review.html
"""
import difflib
import json
import html
import os
import re
import subprocess

ROOT = __file__.rsplit("/", 1)[0]
BRANCH = "story-6-7-evidence-validation"
REPOS = {
    "ct": ("moonblokz-chain-types", "ef679f5", "08c8f11"),
    "cfg": ("moonblokz-configuration", "a9d793e", "ae62bc5"),
    "bc": ("moonblokz-blockchain", "22b1a7e", "a16b37e"),
}
PRS = {"ct": 9, "cfg": 10, "bc": 38}
# Whole files of test code (no `mod tests` line to cut at).
TEST_FILES = {("cfg", "src/tests.rs")}
LOCAL = {}


def git(repo, *args):
    return subprocess.run(["git"] + list(args), cwd=os.path.join(ROOT, REPOS[repo][0]),
                          capture_output=True, text=True, check=True).stdout


HEADS = {k: v[1] for k, v in REPOS.items()}
BASES = {k: v[2] for k, v in REPOS.items()}
for _k in REPOS:
    # The stated head is the pushed story branch; the base is its fork point.
    assert git(_k, "rev-parse", "origin/" + BRANCH).strip().startswith(HEADS[_k]), _k
    assert git(_k, "merge-base", "origin/main", HEADS[_k]).strip().startswith(BASES[_k]), _k
OUT = os.path.join(ROOT, "story-6-7-review.html")
FOOTPRINT_JSON = os.path.join(ROOT, "story-6-7-review.footprint.json")
BASE_FOOTPRINT_JSON = os.path.join(ROOT, "story-6-7-review.base.footprint.json")
PREV_FOOTPRINT_JSON = os.path.join(ROOT, "story-6-6-review.footprint.json")

# ---------------------------------------------------------------------------
# Source access (git objects only)
# ---------------------------------------------------------------------------

_cache = {}


def lines_at(repo, ref, path):
    key = (repo, ref, path)
    if key not in _cache:
        _cache[key] = git(repo, "show", "%s:%s" % (ref, path)).split("\n")
    return _cache[key]


def esc(s):
    """HTML-escape, then force every non-ASCII glyph to a numeric entity."""
    s = html.escape(s, quote=True)
    return "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in s)


DOC_PREFIXES = ("///", "//!")


def grab(lines, spec):
    """Cut one span out of `lines`.

    spec keys: `start` (substring of the first line), optional `after` (the
    search for `start` begins after the first line containing it), and either
    `end` (an exact, rstripped line closing the span; `nth` occurrence; `extra`
    lines added or, if negative, dropped) or nothing, in which case the span is
    the whole item starting at `start`: doc/attr lines, then the signature, up
    to the first line that is exactly `}` at the signature's indent.
    Returns (first_line_number, [lines]).
    """
    if spec.get("whole"):
        body = lines[:-1] if lines and lines[-1] == "" else lines
        return 1, body
    begin = 0
    if spec.get("after"):
        begin = next(n for n, ln in enumerate(lines) if spec["after"] in ln) + 1
    if spec.get("item"):
        # `item`: the signature line; the span starts at its doc / attribute /
        # comment lines and ends at the `}` at the signature's indent.
        try:
            s = next(n for n in range(begin, len(lines)) if spec["item"] in lines[n])
        except StopIteration:
            raise SystemExit("item not found: %r" % spec["item"])
        i = s
        while i > 0 and lines[i - 1].lstrip().startswith(DOC_PREFIXES + ("//", "#[")):
            i -= 1
        close = " " * (len(lines[s]) - len(lines[s].lstrip())) + "}"
        for k in range(s, len(lines)):
            if lines[k].rstrip() == close:
                return i + 1, lines[i:k + 1]
        raise SystemExit("closing brace not found for %r" % spec["item"])
    try:
        i = next(n for n in range(begin, len(lines)) if spec["start"] in lines[n])
    except StopIteration:
        raise SystemExit("start not found: %r" % spec["start"])
    end = spec.get("end")
    if end is None:
        j = i
        while lines[j].lstrip().startswith(DOC_PREFIXES + ("//", "#[")):
            j += 1
        indent = " " * (len(lines[j]) - len(lines[j].lstrip()))
        close = indent + "}"
        for k in range(j, len(lines)):
            if lines[k].rstrip() == close:
                return i + 1, lines[i:k + 1]
        raise SystemExit("closing brace not found for %r" % spec["start"])
    seen = 0
    for k in range(i, len(lines)):
        if lines[k].rstrip() == end:
            seen += 1
            if seen == spec.get("nth", 1):
                return i + 1, lines[i:k + 1 + spec.get("extra", 0)]
    raise SystemExit("end %r (#%d) not found for %r" % (end, spec.get("nth", 1), spec["start"]))


# ---------------------------------------------------------------------------
# Diff rendering
# ---------------------------------------------------------------------------

def classify(old, new):
    """[(kind, text)] with kind in ctx / add / del, in git-diff order."""
    rows = []
    sm = difflib.SequenceMatcher(None, old, new, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            rows += [("ctx", t) for t in new[j1:j2]]
        else:
            rows += [("del", t) for t in old[i1:i2]]
            rows += [("add", t) for t in new[j1:j2]]
    return rows


def elide_docs(rows, keep):
    """Collapse runs of >= 4 doc-comment lines into one visible marker line."""
    if keep:
        return rows
    out, run = [], []

    def flush():
        if not run:
            return
        if len(run) >= 4:
            out.append(("el", "%d doc-comment lines" % len(run)))
        else:
            out.extend(run)
        run.clear()

    for kind, text in rows:
        if kind != "el" and text.lstrip().startswith(DOC_PREFIXES):
            run.append((kind, text))
            continue
        flush()
        out.append((kind, text))
    flush()
    return out


def elide_ctx(rows, keep=3):
    """Replace long unchanged stretches (> 2*keep+2 context lines) by a marker.

    Only context lines are ever dropped; every changed line stays.
    """
    out, run = [], []

    def flush(tail):
        if len(run) > 2 * keep + 2:
            head = run[:keep]
            rest = run[-keep:] if not tail else []
            out.extend(head)
            out.append(("el", "%d unchanged lines" % (len(run) - len(head) - len(rest))))
            out.extend(rest)
        else:
            out.extend(run)
        run.clear()

    for kind, text in rows:
        if kind == "ctx":
            run.append((kind, text))
            continue
        flush(False)
        out.append((kind, text))
    flush(True)
    return out


TIPS_USED = set()


def render_rows(rows, tips):
    out = []
    for kind, text in rows:
        if kind == "el":
            out.append('<div class="cl el">%s</div>' % esc(text))
            continue
        tip = ""
        if kind in ("add", "del"):
            for needle, t in tips.items():
                if needle in text:
                    tip = ' data-tip="%s"' % esc(t)
                    TIPS_USED.add(needle)
                    break
        out.append('<div class="cl %s"%s>%s</div>' % (kind, tip, esc(text) or " "))
    return "\n".join(out)


def seg_rows(repo, path, seg, keep_docs, squeeze):
    """One segment of a card. `new: None` is an item removed by the story: its
    base lines are all shown as deletions, numbered at the base."""
    keep_docs = seg.get("keep_docs", keep_docs)
    if seg.get("new") is None:
        first, old_body = grab(lines_at(repo, BASES[repo], path), seg["old"])
        new_body, at_base = [], True
    else:
        first, new_body = grab(lines_at(repo, HEADS[repo], path), seg["new"])
        old_body = grab(lines_at(repo, BASES[repo], path), seg["old"])[1] if seg.get("old") else []
        at_base = False
    rows = elide_docs(classify(old_body, new_body), keep_docs)
    if squeeze:
        rows = elide_ctx(rows)
    if seg.get("pre"):
        rows = [("el", seg["pre"])] + rows
    return first, at_base, rows


def card_segments(c):
    return c.get("segs") or [{k: c[k] for k in ("new", "old", "pre") if k in c}]


def card(c):
    repo, path = c["repo"], c["file"]
    rows, first, at_base = [], None, False
    if c.get("local"):
        c = dict(c, rows=local_rows(repo, path, c.get("squeeze", False)), first=1)
    if "rows" in c:
        rows, first = c["rows"], c["first"]
    for seg in ([] if "rows" in c else card_segments(c)):
        f, b, r = seg_rows(repo, path, seg, c.get("keep_docs", False), c.get("squeeze", False))
        if first is None:
            first, at_base = f, b
        rows += r

    def tag(t):
        kind, text = t[0], t[1]
        tip = (' data-tip="%s"' % esc(t[2])) if len(t) > 2 else ""
        return '<span class="tag %s"%s>%s</span>' % (kind, tip, esc(text))
    tags = "".join(tag(t) for t in c.get("tags", []))
    notes = ""
    if c.get("notes"):
        notes = '<ul class="notes">%s</ul>' % "".join("<li>%s</li>" % n for n in c["notes"])
    scrutiny = ""
    if c.get("scrutiny"):
        level, text = c["scrutiny"]
        glyph = {"warn": "&#x25B2;", "risk": "&#x26A0;", "info": "i"}[level]
        scrutiny = ('<p class="scrutiny %s"><span class="glyph">%s</span>'
                    '<span><b>Verify:</b> %s</span></p>' % (level, glyph, text))
    TIPS_USED.clear()
    code_html = render_rows(rows, c.get("tips", {}))
    missing = [n for n in c.get("tips", {}) if n not in TIPS_USED]
    if missing:
        raise SystemExit("tooltip needle on no changed line of %s: %r" % (c["id"], missing))
    owner = REPOS[repo][0] if repo in REPOS else LOCAL[repo][0]
    caption = "%s/%s:%d%s" % (owner, path, first, " (line at the base; removed)" if at_base else "")
    return """<article class="card" id="%s">
  <header><p class="kicker">%s</p><h4>%s</h4><div class="tags">%s</div></header>
  <div class="expl">
    <p><span class="lab">What</span>%s</p>
    <p><span class="lab">Why it matters</span>%s</p>
    %s%s
  </div>
  <div class="codewrap"><div class="cap">%s</div><div class="code">%s</div></div>
</article>""" % (c["id"], esc(c["kind"]), c["title"], tags, c["what"], c["why"], notes, scrutiny,
                 esc(caption), code_html)


# ---------------------------------------------------------------------------
# Coverage: every changed production line is on some card
# ---------------------------------------------------------------------------

def is_comment(text):
    """Blank, a Rust comment, or a TOML comment (`# ...`; never a `#[` attribute)."""
    s = text.strip()
    return s == "" or s.startswith("//") or s == "#" or s.startswith("# ")


def test_module_line(repo, path):
    """1-based line of the file's `mod tests` at the head, or None."""
    lines = lines_at(repo, HEADS[repo], path)
    for n, ln in enumerate(lines, 1):
        if ln.startswith("mod tests") or ln.startswith("pub mod tests"):
            # the `#[cfg(test)]` attribute above it belongs to the test module
            return n - 1 if n > 1 and lines[n - 2].strip() == "#[cfg(test)]" else n
    return None


def diff_hunks(repo, path):
    """The production hunks of `git diff -U1 BASE..HEAD -- path`: (new start, context text, rows).

    Rows at or below the file's `mod tests` are dropped line by line, so a new file
    (one hunk from line 1) keeps only its production part."""
    out, cur, new_no = [], None, 0
    if (repo, path) in TEST_FILES:
        return out
    limit = test_module_line(repo, path) if path.endswith(".rs") else None
    for ln in git(repo, "diff", "-U1", "%s..%s" % (BASES[repo], HEADS[repo]), "--", path).split("\n"):
        if ln.startswith("@@"):
            head, _, ctx = ln[2:].partition("@@")
            new_no = int(head.split("+")[1].split(",")[0])
            cur = None if (limit and new_no >= limit) else {"new": new_no, "ctx": ctx.strip(), "rows": []}
            if cur:
                out.append(cur)
            continue
        if cur is None or ln.startswith(("+++", "---", "\\")):
            continue
        kind = {"+": "add", "-": "del", " ": "ctx"}.get(ln[:1])
        if not kind:
            continue
        if kind != "del":
            if limit and new_no >= limit:
                new_no += 1
                continue
            new_no += 1
        cur["rows"].append((kind, ln[1:]))
    return out


def covered_lines():
    """Multiset of (kind, text) changed lines shown by the hand-written cards, per file."""
    cov = {}
    for c in CARDS:
        if c.get("local"):
            continue
        bucket = cov.setdefault((c["repo"], c["file"]), {})
        for seg in card_segments(c):
            repo, path = c["repo"], c["file"]
            if seg.get("new") is None:
                old, new = grab(lines_at(repo, BASES[repo], path), seg["old"])[1], []
            else:
                new = grab(lines_at(repo, HEADS[repo], path), seg["new"])[1]
                old = grab(lines_at(repo, BASES[repo], path), seg["old"])[1] if seg.get("old") else []
            for kind, text in classify(old, new):
                if kind != "ctx":
                    bucket[(kind, text)] = bucket.get((kind, text), 0) + 1
    return cov


def leftover_doc_cards():
    """One card per file for the doc/comment-only hunks no hand-written card shows.

    A hunk qualifies when every changed line is a comment or blank and at least one
    non-blank changed line is not on any card. Any uncovered *code* line is a
    generator defect and stops the build (git and difflib may pair a moved line
    differently; those few are listed in ALIGNMENT_ONLY).
    """
    cov = covered_lines()
    cards, problems = [], []
    for (repo, path), (cid, what, why) in LEFTOVER_DOCS.items():
        bucket = dict(cov.get((repo, path), {}))
        moved = dict(MOVED.get((repo, path), {}))
        rows, first = [], None
        for h in diff_hunks(repo, path):
            changed = [(k, t) for k, t in h["rows"] if k != "ctx"]
            unmatched = []
            for key in changed:
                if bucket.get(key, 0) > 0:
                    bucket[key] -= 1
                elif moved.get(key, 0) > 0:
                    moved[key] -= 1
                else:
                    unmatched.append(key)
            code = [t for _, t in unmatched if not is_comment(t) and t.strip() not in ALIGNMENT_ONLY]
            if code:
                problems.append((path, h["new"], code))
            if any(t.strip() for _, t in unmatched) and all(is_comment(t) for _, t in changed):
                first = h["new"] if first is None else first
                rows.append(("el", "near line %d: %s" % (h["new"], h["ctx"] or "module")))
                rows += h["rows"]
        if rows:
            cards.append(dict(id=cid, repo=repo, file=path, kind="modified", title="Remaining doc and comment updates",
                              rows=rows, first=first, tags=[("mod", "docs only")], what=what, why=why))
    if problems:
        raise SystemExit("changed code lines on no card: %r" % problems)
    return cards


CSS = '<style>\n:root{\n  --bg:#eaeef4;--surface:#ffffff;--surface2:#f4f6fa;--ink:#1a2130;--muted:#5b6676;\n  --border:#d9dfe9;--accent:#4a5fd6;--accent-soft:#e7eafb;--faint:#9aa5b5;\n  --add-bg:#e4f5ea;--add-edge:#1f9350;--add-ink:#137a40;\n  --del-bg:#fdeaea;--del-edge:#d64545;--del-ink:#b33636;\n  --warn:#b7791f;--risk:#c23b3b;--ok:#1f9350;\n  --ui:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;\n  --mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;\n}\n@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){\n  --bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;\n  --border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;--faint:#6b7889;\n  --add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;\n  --del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;\n  --warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;\n}}\n:root[data-theme="dark"]{\n  --bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;\n  --border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;--faint:#6b7889;\n  --add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;\n  --del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;\n  --warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;\n}\n*{box-sizing:border-box}\nbody{margin:0;background:var(--bg);color:var(--ink);font-family:var(--ui);line-height:1.55;font-size:15px}\nh1,h2,h3,h4{margin:0;text-wrap:balance}\nh1{font-size:1.75rem;letter-spacing:-.02em}\nh2{font-size:1.2rem}h3{font-size:1.02rem}h4{font-size:.98rem}\np{margin:0 0 10px}\na{color:var(--accent)}\ncode{font-family:var(--mono);font-size:.87em}\n.mono{font-family:var(--mono);font-size:.84rem}\n.dim{color:var(--muted)}\n.layout{display:grid;grid-template-columns:250px minmax(0,1fr);gap:28px;\n  max-width:1360px;margin:0 auto;padding-inline:20px;padding-block:0 80px}\naside{position:sticky;top:env(safe-area-inset-top,0px);align-self:start;max-height:100vh;overflow-y:auto;\n  padding-block:22px;font-size:.84rem}\naside .side-h{font-size:.7rem;letter-spacing:.1em;text-transform:uppercase;color:var(--faint);\n  margin:16px 0 6px;font-weight:600}\naside ul{list-style:none;margin:0;padding:0;border-left:1px solid var(--border)}\naside li{margin:0}\naside a{display:block;padding:3px 10px;color:var(--muted);text-decoration:none;border-left:2px solid transparent;margin-left:-1px;overflow-wrap:anywhere}\naside a:hover{color:var(--ink)}\naside a.active{color:var(--accent);border-left-color:var(--accent);background:var(--accent-soft)}\nmain{min-width:0;padding-block:22px}\nsection.b{margin-top:38px}\nsection.b>h2{padding-bottom:6px;border-bottom:2px solid var(--accent);display:inline-block;margin-bottom:12px}\n.prose{max-width:74ch}\n.stats{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0 6px}\n.stat{background:var(--surface);border:1px solid var(--border);border-radius:5px;padding:8px 12px;min-width:120px;max-width:260px}\n.stat .k{display:block;font-size:.68rem;letter-spacing:.09em;text-transform:uppercase;color:var(--faint)}\n.stat .v{display:block;font-family:var(--mono);font-size:1.02rem;font-weight:600;font-variant-numeric:tabular-nums}\n.stat .n{display:block;font-size:.75rem;color:var(--muted)}\n.budget{margin-top:14px;max-width:74ch}\n.budget .bar{display:flex;height:12px;border-radius:3px;overflow:hidden;border:1px solid var(--border)}\n.seg.add{background:var(--add-edge)}.seg.doc{background:var(--accent)}\n.seg.test{background:var(--muted)}.seg.misc{background:var(--border)}\n.legend{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:7px;font-size:.78rem;color:var(--muted)}\n.lg i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px}\n.lg i.add{background:var(--add-edge)}.lg i.doc{background:var(--accent)}\n.lg i.test{background:var(--muted)}.lg i.misc{background:var(--border)}\n.budget .note{font-size:.8rem;color:var(--muted);margin-top:7px}\n.callout{background:var(--accent-soft);border:1px solid var(--border);border-left:3px solid var(--accent);\n  border-radius:4px;padding:10px 14px;margin-top:14px;max-width:74ch;font-size:.9rem}\ntable{border-collapse:collapse;width:100%;font-size:.88rem;margin-top:10px}\n.scroll{overflow-x:auto}\n#acs table,#tests table{min-width:1020px}\n#acs td:nth-child(2){min-width:230px}\n#acs td:last-child code,#tests td:first-child,#api td:first-child code{overflow-wrap:anywhere}\nth,td{text-align:left;vertical-align:top;padding:8px 11px;border-bottom:1px solid var(--border)}\nthead th{position:sticky;top:0;background:var(--bg);font-size:.7rem;letter-spacing:.09em;\n  text-transform:uppercase;color:var(--muted);z-index:2}\ntbody th{font-family:var(--mono);color:var(--accent);white-space:nowrap}\n.pill{white-space:nowrap;font-family:var(--mono);font-size:.72rem;border-radius:999px;padding:1px 8px;border:1px solid var(--border);color:var(--muted)}\n.pill.added{color:var(--ok);border-color:var(--add-edge)}\n.pill.modified{color:var(--warn);border-color:var(--warn)}\n.ruling{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--warn);\n  border-radius:4px;padding:12px 16px;margin-top:12px;max-width:80ch}\n.ruling header{display:flex;gap:9px;align-items:baseline;margin-bottom:5px;flex-wrap:wrap}\n.rid{font-family:var(--mono);font-size:.74rem;font-weight:700;color:var(--warn)}\n.ruling p{margin:0}\n.finding{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--muted);\n  border-radius:4px;padding:12px 16px;margin-top:12px;max-width:80ch}\n.finding.risk{border-left-color:var(--risk)}.finding.warn{border-left-color:var(--warn)}\n.finding.info{border-left-color:var(--accent)}\n.finding header{display:flex;gap:9px;align-items:baseline;flex-wrap:wrap;margin-bottom:6px}\n.fid{font-family:var(--mono);font-size:.74rem;font-weight:700;color:var(--muted)}\n.state{margin-left:auto;font-family:var(--mono);font-size:.72rem;border:1px solid var(--border);\n  border-radius:999px;padding:1px 9px;color:var(--ok)}\n.state.deferred{color:var(--warn)}.state.decided{color:var(--accent)}\n.res{margin-bottom:0}\n.lab{display:inline-block;font-size:.68rem;letter-spacing:.09em;text-transform:uppercase;color:var(--faint);\n  font-weight:600;margin-right:8px}\n.filesec{margin-top:34px}\n.fh{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:baseline;border-bottom:1px solid var(--border);\n  padding-bottom:7px;margin-bottom:6px}\n.fh h3{font-family:var(--mono)}\n.fh p{margin:0;color:var(--muted);font-size:.85rem;flex-basis:100%}\n.badge{font-family:var(--mono);font-size:.74rem;color:var(--muted);border:1px solid var(--border);\n  border-radius:999px;padding:1px 9px}\n.card{background:var(--surface);border:1px solid var(--border);border-radius:5px;margin-top:16px;overflow:hidden;\n  box-shadow:0 1px 2px rgba(0,0,0,.04)}\n.card>header{padding:12px 16px 0}\n.kicker{font-size:.68rem;letter-spacing:.1em;text-transform:uppercase;color:var(--faint);margin:0 0 2px;font-weight:600}\n.card h4{font-family:var(--mono);font-weight:600}\n.tags{display:flex;gap:6px;margin-top:7px;flex-wrap:wrap}\n.tag{font-family:var(--mono);font-size:.7rem;border-radius:3px;padding:1px 7px;border:1px solid var(--border);color:var(--muted)}\n.tag.add{color:var(--ok);border-color:var(--add-edge)}\n.tag.mod{color:var(--warn);border-color:var(--warn)}\n.tag.fr{color:var(--accent);border-color:var(--accent)}\n.expl{padding:10px 16px 12px;max-width:82ch}\n.expl p{margin:0 0 7px}\n.notes{margin:6px 0 0;padding-left:18px;font-size:.88rem;color:var(--muted)}\n.notes li{margin-bottom:4px}\n.scrutiny{display:flex;gap:9px;align-items:flex-start;margin-top:10px;padding:8px 11px;border-radius:4px;\n  font-size:.87rem;background:var(--surface2);border:1px solid var(--border)}\n.scrutiny .glyph{font-weight:700}\n.scrutiny.warn{border-color:var(--warn)}.scrutiny.warn .glyph{color:var(--warn)}\n.scrutiny.risk{border-color:var(--risk)}.scrutiny.risk .glyph{color:var(--risk)}\n.scrutiny.info{border-color:var(--accent)}.scrutiny.info .glyph{color:var(--accent)}\n.codewrap{border-top:1px solid var(--border);background:var(--surface2)}\n.cap{font-family:var(--mono);font-size:.74rem;color:var(--muted);padding:6px 16px;border-bottom:1px solid var(--border)}\n.code{overflow-x:auto;padding:8px 0;background:var(--surface)}\n.cl{font-family:var(--mono);font-size:12.5px;line-height:1.62;white-space:pre;\n  padding:0 16px 0 34px;position:relative;border-left:3px solid transparent}\n.cl::before{position:absolute;left:12px;color:var(--faint)}\n.cl.ctx::before{content:" "}\n.cl.add{background:var(--add-bg);border-left-color:var(--add-edge)}\n.cl.add::before{content:"+";color:var(--add-ink);font-weight:700}\n.cl.del{background:var(--del-bg);border-left-color:var(--del-edge)}\n.cl.del::before{content:"\\2212";color:var(--del-ink);font-weight:700}\n.cl.el{color:var(--faint);font-style:italic}\n.cl.el::before{content:"\\22EF"}\n.cl[data-tip]{cursor:help}\n.cl[data-tip]::after{content:"\\25CF";position:absolute;right:12px;color:var(--accent);font-size:8px;opacity:.6}\n.dia{margin:16px 0 0;background:var(--surface);border:1px solid var(--border);border-radius:5px;padding:14px 16px}\n.dia-h{font-size:.92rem;font-weight:600;margin-bottom:8px}\n.dia-c{font-size:.82rem;color:var(--muted);margin-top:8px;max-width:90ch}\n.strip-wrap{overflow-x:auto}\n.strip-legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:.78rem;color:var(--muted);margin:2px 0 12px}\n.strip-legend i{display:inline-block;width:12px;height:12px;border-radius:2px;margin-right:6px;vertical-align:-1px;border:1px solid var(--border)}\n.strip-legend i.z-rel{background:var(--surface2);border-style:dashed}\n.strip-legend i.z-hor{background:var(--surface);border:2px solid var(--warn)}\n.strip-legend i.z-win{background:var(--accent-soft);border-color:var(--accent)}\n.strip-legend i.z-new{background:var(--add-bg);border-color:var(--add-edge)}\n.strip-legend i.z-bnd{background:none;border:none;border-left:2px dashed var(--accent);border-radius:0}\n.strip-h{font-size:.84rem;font-weight:600;margin:12px 0 6px}\n.strip{display:grid;grid-template-columns:repeat(8,minmax(58px,1fr));gap:6px;min-width:520px}\n.strip.forks{margin-top:6px}\n.sc{position:relative;font-family:var(--mono);font-size:.9rem;font-weight:600;text-align:center;padding:7px 2px 5px;border-radius:4px;border:1px solid var(--border);background:var(--surface);font-variant-numeric:tabular-nums;line-height:1.25}\n.sc small{display:block;font-family:var(--ui);font-weight:500;font-size:.66rem;letter-spacing:.04em;color:var(--muted);text-transform:uppercase}\n.sc.z-rel{background:var(--surface2);border-style:dashed;color:var(--faint)}\n.sc.z-hor{border:2px solid var(--warn)}\n.sc.z-win{background:var(--accent-soft);border-color:var(--accent)}\n.sc.z-new{background:var(--add-bg);border-color:var(--add-edge)}\n.sc.z-empty{border:none;background:none}\n.sc.bnd::before{content:\"\";position:absolute;left:-5px;top:-6px;bottom:-6px;border-left:2px dashed var(--accent)}\n.sc.fork{font-size:.84rem;border-style:solid}\n.sc.fork.keep{background:var(--surface);border-color:var(--add-edge)}\n.sc.fork.gone{background:var(--del-bg);border-color:var(--del-edge);color:var(--del-ink);text-decoration:line-through}\n.sc.fork.gone small{text-decoration:none;color:var(--del-ink)}\n.sc.fork.undone{background:var(--surface2);border:1px dashed var(--muted);color:var(--muted)}\n.strip-legend i.z-und{background:var(--surface2);border:1px dashed var(--muted)}\n.strip-legend i.z-del{background:var(--del-bg);border-color:var(--del-edge)}\n.sc[data-tip]{cursor:help}\nol.steps{margin:14px 0 0;padding-left:20px;max-width:90ch;font-size:.9rem}\nol.steps li{margin-bottom:6px}\ntable.sites{margin-top:12px;font-size:.84rem}\n.mermaid{margin:0;overflow-x:auto;font-family:var(--mono);font-size:.78rem;color:var(--muted)}\n.dia-svg{overflow-x:auto;text-align:center}\n.dia-svg svg{max-width:100%;height:auto}\n#tip{position:fixed;z-index:60;max-width:340px;background:var(--surface);color:var(--ink);\n  border:1px solid var(--border);border-radius:4px;padding:7px 10px;font-size:.82rem;\n  box-shadow:0 6px 18px rgba(0,0,0,.18);pointer-events:none;display:none;line-height:1.45}\nol.checklist{list-style:none;padding:0;margin:0;max-width:80ch}\nol.checklist li{margin-bottom:8px}\nol.checklist label{display:flex;gap:10px;align-items:flex-start;cursor:pointer}\nol.checklist input{margin-top:5px}\nol.checklist .done{text-decoration:line-through;color:var(--muted)}\nfooter{margin-top:52px;padding-top:16px;border-top:1px solid var(--border);color:var(--muted);\n  font-size:.82rem;max-width:74ch}\n@media (max-width:900px){\n  .layout{grid-template-columns:1fr;padding-inline:16px}\n  aside{position:static;max-height:none;border-bottom:1px solid var(--border)}\n}\n@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}\n</style>'

SCRIPTS = '<script type="module">\nimport mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";\nconst root = document.documentElement;\nconst v = n => getComputedStyle(root).getPropertyValue(n).trim();\nlet gen = 0;\nfunction renderDiagrams(){\n  const my = ++gen;\n  mermaid.initialize({startOnLoad:false, theme:"base", securityLevel:"loose",\n    flowchart:{htmlLabels:true, useMaxWidth:true},\n    themeVariables:{\n      background:v("--surface"), mainBkg:v("--surface2"), primaryColor:v("--surface2"),\n      primaryTextColor:v("--ink"), primaryBorderColor:v("--border"), nodeBorder:v("--border"),\n      lineColor:v("--muted"), textColor:v("--ink"), edgeLabelBackground:v("--surface"),\n      fontFamily:"ui-monospace, SF Mono, Menlo, Consolas, monospace", fontSize:"13px"\n    },\n    themeCSS:".arrowheadPath{fill:"+v("--muted")+";stroke:"+v("--muted")+"} .edgeLabel{color:"+v("--ink")+"}"\n  });\n  document.querySelectorAll("pre.mermaid").forEach(async (pre, i) => {\n    const src = pre.dataset.src || pre.textContent;\n    pre.dataset.src = src;\n    const holder = pre.nextElementSibling && pre.nextElementSibling.classList.contains("dia-svg")\n      ? pre.nextElementSibling\n      : pre.insertAdjacentElement("afterend", Object.assign(document.createElement("div"), {className:"dia-svg"}));\n    try {\n      const {svg} = await mermaid.render("m"+i+"-"+my, src);\n      if (my !== gen) return;\n      holder.innerHTML = svg;\n      pre.style.display = "none";\n    } catch (e) {\n      holder.innerHTML = "";\n      pre.style.display = "";   /* leave the source visible rather than an empty box */\n    }\n  });\n}\nrenderDiagrams();\nmatchMedia("(prefers-color-scheme:dark)").addEventListener("change", renderDiagrams);\nnew MutationObserver(renderDiagrams).observe(root, {attributes:true, attributeFilter:["data-theme"]});\n</script>\n<script>\n/* scrollspy */\nconst links = [...document.querySelectorAll("aside a")];\nconst byId = new Map(links.map(a => [a.getAttribute("href").slice(1), a]));\nconst spy = new IntersectionObserver(es => {\n  es.forEach(e => {\n    const a = byId.get(e.target.id);\n    if (!a) return;\n    if (e.isIntersecting) { links.forEach(x => x.classList.remove("active")); a.classList.add("active"); }\n  });\n}, {rootMargin:"-10% 0px -75% 0px"});\ndocument.querySelectorAll("section[id], article.card[id]").forEach(s => spy.observe(s));\n\n/* tooltip */\nconst tip = document.getElementById("tip");\ndocument.addEventListener("mouseover", e => {\n  const el = e.target.closest("[data-tip]");\n  if (!el) return;\n  tip.textContent = el.getAttribute("data-tip");\n  tip.style.display = "block";\n  const r = tip.getBoundingClientRect();\n  let x = e.clientX + 14, y = e.clientY + 16;\n  if (x + r.width > innerWidth - 12) x = innerWidth - r.width - 12;\n  if (y + r.height > innerHeight - 12) y = e.clientY - r.height - 12;\n  tip.style.left = x + "px"; tip.style.top = y + "px";\n});\ndocument.addEventListener("mouseout", e => {\n  if (e.target.closest("[data-tip]")) tip.style.display = "none";\n});\n\n/* checklist */\ndocument.querySelectorAll("ol.checklist input").forEach(cb => {\n  cb.addEventListener("change", () => cb.nextElementSibling.classList.toggle("done", cb.checked));\n});\n</script>\n'


# ---------------------------------------------------------------------------
# Change cards
#
# Rule (skill, "Say what an identifier means"): every invariant, decision,
# risk or requirement number is preceded by its short content; the number is
# only a secondary reference in parentheses or a tooltip.
# ---------------------------------------------------------------------------
# only a secondary reference in parentheses or a tooltip.
# ---------------------------------------------------------------------------

CT_B = "src/block.rs"
CT_L = "src/lib.rs"
CF = "src/lib.rs"
API = "src/api.rs"
APR = "src/approval.rs"
BLK = "src/blocks.rs"
BV = "src/branch_value.rs"
SV = "src/staged_validation.rs"
W = {"whole": True}


def it(sig, after=None):
    """A whole item: its doc/attribute lines, the signature line containing
    `sig`, up to the closing brace at the signature's indent."""
    d = {"item": sig}
    if after:
        d["after"] = after
    return d


def both(sig, after=None):
    return dict(new=it(sig, after), old=it(sig, after))


def line(text):
    """A one-line span."""
    return {"start": text, "end": text}


CARDS = [
    # ---- moonblokz-chain-types ------------------------------------------------------------
    dict(id="ct-lib", repo="ct", file=CT_L, kind="modified", title="Re-export of the value-sum offset",
         new=dict(start="pub use block::{", end="};"), old=dict(start="pub use block::{", end="};"),
         tags=[("add", "one evidence layout")],
         what="<code>APPROVAL_SUPPORTER_VOTE_SUM_OFFSET</code> joins the public layout constants (rustfmt re-wrapped the list).",
         why="The blockchain&#x2019;s evidence writer used a literal offset for the claimed value; the code review moved it onto "
             "the exported constant, so writer and reader share one layout statement."),
    dict(id="ct-const", repo="ct", file=CT_B, kind="added", title="<code>APPROVAL_SUPPORTER_VOTE_SUM_OFFSET</code>",
         new=dict(start="/// Offset of the approval evidence's `supporter_vote_sum u64`",
                  end="pub const APPROVAL_SUPPORTER_VOTE_SUM_OFFSET: usize = 0;"), keep_docs=True,
         tags=[("add", "claimed value at byte 0", "DEC-195 layout, DEC-216 value")],
         what="The offset of the claimed FR21 value (<code>supporter_vote_sum</code>, a little-endian <code>u64</code>) in the "
              "evidence payload.",
         why="Read by <code>ApprovalView::supporter_vote_sum</code> and written by the builder; nothing else hard-codes it."),
    dict(id="ct-content", repo="ct", file=CT_B, kind="modified", title="<code>content_length</code>&#x2019;s evidence arm",
         new=line("            PAYLOAD_TYPE_APPROVAL => approval_frame(payload)?.len,"),
         old=line("            PAYLOAD_TYPE_APPROVAL => approval_content_len(payload)?,"),
         tags=[("mod", "one framing")],
         what="The framed length now comes from <code>approval_frame</code>, which also returns the fixed part and the signer count.",
         why="Tier&#xA0;1&#x2019;s exact-framing rule (no byte after the payload) and the view frame with the same function: a "
             "view can never read a layout the framing did not accept."),
    dict(id="ct-frame", repo="ct", file=CT_B, kind="modified", title="<code>approval_frame</code> and <code>ApprovalFrame</code>",
         segs=[dict(new=it("fn approval_frame("), old=it("fn approval_content_len(")),
               dict(new=it("struct ApprovalFrame {"))],
         tags=[("mod", "framing returns its measures")],
         what="Renamed from <code>approval_content_len</code>; on success it returns <code>{len, fixed, n}</code> instead of the "
              "length alone. The checks are unchanged: <code>m</code> at most 99, <code>1 &#x2264; n &#x2264; "
              "MAX_AGGREGATED_SIGNATURES</code>, Schnorr&#x2019;s aggregate count equal to <code>n</code>, the late count "
              "within the payload.",
         why="The view needs the fixed part to find the aggregate and the late list; recomputing it in the view would be a "
             "second copy of the layout arithmetic.",
         tips={"fn approval_frame(payload: &[u8]) -> Option<ApprovalFrame> {": "Same checks as before; only the result widens.",
               "    (len <= payload.len()).then_some(ApprovalFrame { len, fixed, n })": "Padding after the frame is tolerated (restart reads padded slots)."}),
    dict(id="ct-view", repo="ct", file=CT_B, kind="modified", title="<code>ApprovalView</code>: every field readable",
         segs=[both("pub struct ApprovalView<'a> {"), both("impl<'a> ApprovalView<'a> {")],
         tags=[("add", "evidence readers", "AC2; DEC-195, DEC-241 bitmap LSB-first, DEC-242 u16 late count")],
         what="Six readers: the claimed value, <code>m</code>, the <code>&#x2308;m/8&#x2309;</code>-byte bitmap (rank "
              "<code>j</code> = bit <code>j % 8</code> of byte <code>j / 8</code>), the signer count, the aggregate bytes, the "
              "late count and late entry <code>i</code> (<code>None</code> past the count).",
         why="Tier&#xA0;1 (no bit at a rank &#x2265; <code>m</code>), Tier&#xA0;3 (the whole check) and the FR21 value read "
             "the payload only through this view, framed once.",
         tips={"    pub fn late_entry(&self, i: usize) -> Option<(u32, u32)> {": "None at or past late_count: callers never index blindly.",
               "    pub fn bitmap(&self) -> &'a [u8] {": "Bits at ranks >= m are counted by the framing but judged by Tier 1."}),
    # ---- moonblokz-configuration ----------------------------------------------------------------
    dict(id="cfg-imports", repo="cfg", file=CF, kind="modified", title="<code>approval_fixed_size</code> imported",
         new=dict(start="use moonblokz_chain_types::{", end="};"), old=dict(start="use moonblokz_chain_types::{", end="};"),
         tags=[("mod", "one layout")],
         what="The evidence&#x2019;s fixed-size formula from chain-types.",
         why="Check 20 measures the same bytes the framing accepts, per signature scheme."),
    dict(id="cfg-accept", repo="cfg", file=CF, kind="modified", title="<code>accept_content</code>: resolve two values, run check 20",
         new=it("pub fn accept_content("), old=it("pub fn accept_content("), squeeze=True,
         tags=[("add", "evidence fits a block", "configuration spec section 6 check 20, DEC-257")],
         what="The pass keeps the declared <code>required_support</code> and <code>block_size_limit</code> (not just a "
              "&#x201C;declared&#x201D; flag) and calls <code>check_evidence_room</code> on the declared-or-default values, "
              "after pass 2 has bounded <code>required_support</code> to <code>1..=MAX_AGGREGATED_SIGNATURES</code>.",
         why="A chain whose block cannot hold an evidence for a full subgroup could never approve a deviation; it is refused "
             "at acceptance, so a locked node never meets one.",
         tips={"    check_evidence_room(": "Placed after pass 2: 2*r - 1 cannot underflow (r >= 1 by check 2)."}),
    dict(id="cfg-window", repo="cfg", file=CF, kind="modified", title="<code>check_window_horizon</code>: check 21",
         new=it("fn check_window_horizon("), old=it("fn check_window_horizon("), keep_docs=True,
         tags=[("add", "clean slots need H | W, H &#x2265; 3", "check 21, D8, DEC-265")],
         what="<code>h &#x2265; 3</code> and <code>w mod h == 0</code> join checks 15 (<code>h &lt; w</code>) and 16 "
              "(<code>w + 2h &#x2264; max_blocks</code>).",
         why="The clean-slot rule needs the block a slot drops (<code>s &#x2212; W</code>) to be a slot itself, and genesis "
             "off the slots: at <code>H = 2</code> block #1, the chain-config block, would be a slot; it can never be clean. "
             "Ratified as <code>H &#x2265; 2</code>, raised to 3 at build time and confirmed by the Project Lead.",
         tips={"    if h < w && h >= 3 && w.is_multiple_of(h) && w + 2 * h <= limits.max_blocks as u64 {":
               "Check 14 (h >= 1) already ran, so the modulus is never by zero."},
         scrutiny=("info", "<code>H &#x2265; 3</code> (not the ratified 2) is the build-time correction the Project Lead "
                           "confirmed; the KB (configuration spec, DEC-265) says the same.")),
    dict(id="cfg-room", repo="cfg", file=CF, kind="added", title="<code>check_evidence_room</code>: check 20",
         new=it("fn check_evidence_room("), keep_docs=True,
         tags=[("add", "evidence fits a block", "DEC-257")],
         what="<code>block_size_limit &#x2265; HEADER_SIZE + approval_fixed_size(2r &#x2212; 1, r)</code>: a full subgroup "
              "with <code>r</code> signers and no late entry.",
         why="The defaults (2&#xA0;016&#xA0;B, <code>r = 40</code>) pass under every scheme; Schnorr&#x2019;s aggregate grows "
             "32&#xA0;B per signer, so a large <code>r</code> with a small limit is refused."),
    # ---- moonblokz-blockchain: approval.rs, blocks.rs, branch_value.rs ---------------------------
    dict(id="apr-signers", repo="bc", file=APR, kind="added", title="<code>required_signers</code>, and the accumulator uses it",
         segs=[dict(new=it("pub(crate) fn required_signers(")),
               dict(new=it("    pub(crate) fn open("), old=it("    pub(crate) fn open("))],
         tags=[("add", "one r_eff", "ADR-015; code-review patch")],
         what="<code>r_eff = &#x230A;m/2&#x230B; + 1</code>, stated once for the proposer&#x2019;s accumulator and the "
              "evidence check.",
         why="The code review found the formula computed in two places; a drift between them would make a node refuse "
             "evidence it builds itself."),
    dict(id="apr-seams", repo="bc", file=APR, kind="added", title="Test seams: verification counters",
         new=dict(start="        /// Aggregate verifications of approval evidence on this test thread",
                  end="        pub(crate) static TX_SIGNATURE_VERIFICATIONS: Cell<u32> = const { Cell::new(0) };"), keep_docs=True,
         tags=[("add", "test only")],
         what="Two thread-local counters inside the <code>#[cfg(test)]</code> seam module.",
         why="They let the tests prove &#x201C;verified exactly once&#x201D; and &#x201C;a restore verifies nothing "
             "again&#x201D;; the increment sites in <code>api.rs</code> are <code>#[cfg(test)]</code>, so no production "
             "code exists for them."),
    dict(id="blk-flag", repo="bc", file=BLK, kind="added", title="Bit 6: &#x201C;signatures accepted&#x201D;",
         segs=[dict(new=dict(start="/// Bit 6 of `flags` (Story 6.7 D2)", end="const FLAG_SIGNATURES_ACCEPTED: u8 = 0b0100_0000;"),
                    keep_docs=True),
               dict(new=it("    pub(crate) fn is_signatures_accepted("))],
         tags=[("add", "Tier-3 signatures final", "D2, DEC-259")],
         what="A RAM-only flag bit: every Tier-3 signature check of the block is final for this node (its transaction "
              "signatures and, for an evidence block, the aggregate).",
         why="A chain-switch restore or a later walk re-applies blocks it has already judged; with the bit it does not verify "
             "their signatures again (an aggregate costs seconds on the RP2040). Every FR3 pass clears it first, because a "
             "block trusted under one anchor may be exactly checkable under the next."),
    dict(id="blk-mark", repo="bc", file=BLK, kind="added", title="<code>mark_signatures_accepted</code> / <code>clear_signatures_accepted</code>",
         segs=[dict(new=it("    pub(crate) fn mark_signatures_accepted(")),
               dict(new=it("    pub(crate) fn clear_signatures_accepted("))],
         tags=[("add", "one marker, bits 5 and 6")],
         what="The one marker sets bit 6 together with bit 5 (creator signature verified); the clear removes bit 6 only.",
         why="Bit 5 stays separate because Tier&#xA0;1 and the switch prepass verify a creator signature before any Tier-3 "
             "check is possible; bit 6 implies it, so one write keeps them consistent.",
         tips={"                entry.flags |= FLAG_SIGNATURES_ACCEPTED | FLAG_SIGNATURE_VERIFIED;": "Bit 6 implies bit 5: set together."}),
    dict(id="bv-value", repo="bc", file=BV, kind="modified", title="<code>block_value</code>: the evidence counts its claim, clamped",
         segs=[dict(new=dict(start="use moonblokz_chain_types::{ApprovalView", end="use moonblokz_crypto::MAX_AGGREGATED_SIGNATURES;"),
                    old=line("use moonblokz_chain_types::BlockView;")),
               dict(new=it("pub(crate) const fn value_cap<")),
               dict(new=it("pub(crate) fn block_value<"), old=it("pub(crate) fn block_value("))],
         keep_docs=True,
         tags=[("add", "claimed value counts", "D2, DEC-259"), ("add", "clamp at VALUE_CAP", "D7, DEC-264")],
         what="An evidence block&#x2019;s FR21 value is its claimed <code>supporter_vote_sum</code>, clamped at "
              "<code>value_cap = MAX_AGGREGATED_SIGNATURES &#xB7; MAX_NODES &#xB7; (u32::MAX + u16::MAX)</code>; every other "
              "block counts its header <code>consumed_votes</code>. The function becomes generic over <code>MAX_NODES</code>.",
         why="The value ranks branches before Tier&#xA0;3 has judged the evidence (a side branch is ranked unjudged). The "
             "clamp is a pure function of the bytes, so FR21&#x2019;s incremental <code>+=</code> / <code>&#x2212;=</code> "
             "stays exact, and no honest value reaches it.",
         tips={"            evidence.supporter_vote_sum().min(value_cap::<MAX_NODES>())": "D7: a junk claim is bounded, never trusted further."},
         scrutiny=("warn", "A junk claim counts up to <code>value_cap</code> until its Tier&#xA0;3 refuses it at the switch "
                           "walk (ratified D2 / D7, residual AR-026). The walk refuses it before any aggregate verification "
                           "(<a href=\"#d-junk\">worked example</a>).")),
    # ---- moonblokz-blockchain: staged_validation.rs ----------------------------------------------
    dict(id="sv-imports", repo="bc", file=SV, kind="modified", title="<code>ApprovalView</code> imported",
         new=dict(start="use moonblokz_chain_types::{", end="};"), old=dict(start="use moonblokz_chain_types::{", end="};"),
         tags=[("mod", "imports")], what="For the evidence&#x2019;s Tier-1 bit rule.", why="&#x2014;"),
    dict(id="sv-failure", repo="bc", file=SV, kind="added", title="<code>Tier1Failure::DeviationRun</code>",
         new=it("pub(crate) enum Tier1Failure {"), old=it("pub(crate) enum Tier1Failure {"), squeeze=True,
         tags=[("add", "run rules at intake", "AC4, D4")],
         what="The refusal of a block that breaks the open run&#x2019;s rules (or a clean slot) at intake, judged from the "
              "block and its ancestry before it is written.",
         why="It maps to <code>Rejected(InvalidEvidence)</code>: exact evidence, never stored."),
    dict(id="sv-tier1", repo="bc", file=SV, kind="added", title="<code>tier1_approval_block</code>: no signer bit at a rank &#x2265; m",
         segs=[dict(new=it("pub(crate) fn tier1_gate<"), old=it("pub(crate) fn tier1_gate<")),
               dict(new=it("fn tier1_approval_block("))],
         squeeze=True,
         tags=[("add", "evidence Tier 1", "AC3, FR27")],
         what="The only evidence field Tier&#xA0;1 adds: the last bitmap byte has no bit above <code>m</code>. Everything "
              "else (<code>m</code> range, signer count, Schnorr count, late count, no trailing byte) is the shared exact "
              "framing every payload type passes.",
         why="The bit rule lives here and not in the framing, so a restart (which does not re-run Tier&#xA0;1) stays "
             "tolerant of padded storage slots.",
         tips={"        PAYLOAD_TYPE_APPROVAL => tier1_approval_block(block)?,": "Replaces the empty 6.6 arm.",
               "        Some(last) if used != 0 && last >> used != 0 => Err(Tier1Failure::MalformedPayload),": "m % 8 == 0 has no partial byte to check."}),
    # ---- moonblokz-blockchain: api.rs ------------------------------------------------------------
    dict(id="api-imports", repo="bc", file=API, kind="modified", title="Imports",
         segs=[dict(new=dict(start="use moonblokz_chain_types::{", end="};"), old=dict(start="use moonblokz_chain_types::{", end="};")),
               dict(new=dict(start="use moonblokz_crypto::{", end="};"), old=dict(start="use moonblokz_crypto::{", end="};")),
               dict(new=dict(start="use crate::approval::{", end="};"), old=dict(start="use crate::approval::{", end="};")),
               dict(new=line("use crate::branch_value::{Rank, block_value, value_cap};"),
                    old=line("use crate::branch_value::{Rank, block_value};"))],
         tags=[("mod", "imports")],
         what="The value-sum offset, <code>AggregatedSignature</code>, <code>required_signers</code> and <code>value_cap</code>.",
         why="&#x2014;"),
    dict(id="api-reasons", repo="bc", file=API, kind="added", title="Nine new <code>ValidationReason</code>s",
         new=it("pub(crate) enum ValidationReason {"), old=it("pub(crate) enum ValidationReason {"), squeeze=True, keep_docs=True,
         tags=[("add", "run rules 1-5"), ("add", "evidence Tier 3")],
         what="Five run-rule refusals (another creator, a non-override header, a misplaced evidence, the run bound, an "
              "unclean slot) and four evidence refusals (subgroup, value sum, late list, aggregate).",
         why="Each is exact evidence: the block and its descendants are deleted (FR16). Local faults never use them."),
    dict(id="api-projection", repo="bc", file=API, kind="modified", title="<code>Projection</code>: three fields for the run and the evidence",
         segs=[both("struct Projection {"), both("impl Projection {")], keep_docs=True,
         tags=[("add", "unknown run state", "D4"), ("add", "counter tail", "AC8"), ("add", "pass anchor", "D5")],
         what="<code>run_unknown_below</code> (a window-anchored pass trusts rules 1&#x2013;4 below <code>a + H</code> until "
              "a deviation or an evidence settles the run state), <code>counter_tail</code> (the bottom of the "
              "<code>A</code>-at-<code>p &#x2212; 1</code> correction; <code>u32::MAX</code> marks the FR3 pass) and "
              "<code>anchor</code> (the pass&#x2019;s earliest block <code>a</code>).",
         why="The same per-block step serves Ready, the switch walk and the pass; these fields are what differs.",
         tips={"    run_unknown_below: u32,": "Cleared by the first deviation-form or evidence block of the pass.",
               "    counter_tail: u32,": "u32::MAX = the FR3 pass (no counter kept); the evidence check builds one then."}),
    dict(id="api-noopen", repo="bc", file=API, kind="added", title="<code>NO_OPEN_RUN</code>",
         new=dict(start="/// [`Blockchain`]'s `active_open_run` when", end="const NO_OPEN_RUN: u32 = u32::MAX;"), keep_docs=True,
         tags=[("add", "run state sentinel")], what="No block has sequence <code>u32::MAX</code> (FR53), so it marks &#x201C;no open run&#x201D;.",
         why="&#x2014;"),
    dict(id="api-runafter", repo="bc", file=API, kind="added", title="<code>run_after</code> / <code>run_before</code>: the run state moves with the head",
         segs=[dict(new=it("fn run_after(")), dict(new=it("fn run_before("))], keep_docs=True,
         tags=[("add", "exact inverse", "D4, DEC-261")],
         what="Forward: a deviation-form block opens a run at its sequence, an evidence closes it, anything else keeps it. "
              "Backward (a committed block undone): undoing a deviation leaves no run, undoing an evidence reopens the "
              "<code>p</code> it names.",
         why="<code>active_open_run</code> is kept at event time from each committed or undone block&#x2019;s own bytes, so "
             "the hot path reads no storage. The inverse is exact only because the rules forbid a deviation inside a run and "
             "the evidence names its <code>p</code>.",
         scrutiny=("warn", "The inverse relies on the run rules having refused every other shape; check <code>run_before</code> "
                           "against <code>run_after</code> case by case (<a href=\"#api-runrules\">run_rules</a>).")),
    dict(id="api-sum", repo="bc", file=API, kind="added", title="Shared with the builder: <code>Projected</code>, <code>deviation_sum</code>, <code>late_room</code>, <code>is_late</code>",
         segs=[dict(new=it("enum Projected {")), dict(new=it("fn deviation_sum<")), dict(new=it("fn late_room(")),
               dict(new=it("fn is_late<"))], keep_docs=True,
         tags=[("add", "one value formula", "AC8, DEC-216"), ("add", "one late-list rule", "DEC-184")],
         what="<code>deviation_sum</code>: <code>B_k = r_eff &#xB7; &#x3A3;(grown(av) + vote_scale)</code> over the proposer "
              "and every node ranked above it at <code>p &#x2212; 1</code>, minus <code>cv(d)</code>, checked; "
              "<code>Ok(None)</code> on overflow (evidence), <code>Err</code> on an engine refusal (local). "
              "<code>late_room</code>: how many late entries fit. <code>is_late</code>: ranked above the proposer, not "
              "<code>u</code>. <code>Projected</code>: the rewind&#x2019;s three outcomes.",
         why="The proposer builds with these and every receiver checks with them, so the two cannot disagree on the claimed "
             "value or the list (the code review merged the last two duplicates).",
         tips={"fn deviation_sum<const MAX_NODES: usize>(": "Builder and validator call this one function.",
               "            .map_err(|_| ())?;": "Engine refusal: a local fault, never evidence (review patch)."}),
    dict(id="api-runrules", repo="bc", file=API, kind="added", title="<code>run_rules</code> and <code>slot_rule</code>: FR27 rules 1-5",
         segs=[dict(new=it("fn run_rules(")), dict(new=it("fn slot_rule("))], keep_docs=True,
         tags=[("add", "one creator, override header, placement, bound", "AC4, FR27, I-11"), ("add", "clean slot", "AC4 rule 5, D8")],
         what="Above an open run (<code>p</code>, creator of <code>d</code>): only <code>d</code>&#x2019;s creator (rule 1), in "
              "override form <code>first_voted == creator, cv == 0</code> (rule 2); an evidence must name <code>p</code> and "
              "may only close an open run (rule 3); replays end by <code>p + H &#x2212; 1</code>, the evidence by "
              "<code>p + H</code> (rule 4, needs the locked <code>H</code>). Rule 5: a block at <code>s &#x2261; H &#x2212; 1 "
              "(mod H)</code> is an evidence or carries no registration and no UTXO output.",
         why="Pure functions of the block and the run state, so intake, connect, every forward step and the pass apply "
             "the same rules.",
         tips={"                let last = u64::from(p) + u64::from(h) - u64::from(!is_evidence);": "D1: replays to p + H - 1, the evidence to p + H.",
               "    if block.sequence() % h != h - 1 {": "Only slot positions are constrained."},
         scrutiny=("risk", "Rule 4 and the slot rule are skipped when <code>h</code> is <code>None</code> (no locked "
                           "configuration). Confirm every Ready caller passes the locked <code>H</code> and that "
                           "the tentative intake only judges rules 1&#x2013;3 (<code>a_tentative_intake_judges_only_rules_one_to_three</code>).")),
    dict(id="api-fields", repo="bc", file=API, kind="added", title="Two fields: <code>active_open_run</code> and <code>reentry_due</code>",
         new=dict(start="    // FR27 open deviation run at the applied head", end="    reentry_due: bool,"),
         tags=[("add", "4 B run state", "D4, DEC-261"), ("add", "1 B escalation flag", "AC8; review decision")],
         what="<code>active_open_run</code>: the <code>p</code> of the run open at the applied head. <code>reentry_due</code>: "
              "a vote projection inside the per-block step could not restore the engine.",
         why="Together +8&#xA0;B of static RAM with padding (AC12 recorded). The flag was kept over threading "
             "<code>RestoreFailed</code> through four result types (the chunk-1 review decision)."),
    dict(id="api-init", repo="bc", file=API, kind="modified", title="Both constructors initialize the fields",
         segs=[dict(new=dict(start="            ApprovalAccumulator::init(field_slot(&raw mut (*p).approval));",
                             end="            (&raw mut (*p).reentry_due).write(false);"),
                    old=line("            ApprovalAccumulator::init(field_slot(&raw mut (*p).approval));")),
               dict(new=dict(start="            approval: ApprovalAccumulator::new(),", end="            reentry_due: false,"),
                    old=line("            approval: ApprovalAccumulator::new(),"))],
         tags=[("mod", "in-place init")],
         what="<code>init</code> (in place, raw writes) and <code>new</code> both start with no open run and no re-entry due.",
         why="The two constructors are pinned equal by <code>init_is_equivalent_to_new</code>; Miri runs the in-place one."),
    dict(id="api-intake", repo="bc", file=API, kind="modified", title="<code>tier1_admit</code>: the run rules before the write",
         new=it("    pub(crate) fn tier1_admit("), old=it("    pub(crate) fn tier1_admit("), squeeze=True,
         tags=[("add", "run rules at intake", "AC4, D4")],
         what="A block whose parent is held is judged unless this call judges it later anyway (the direct extension of the "
              "head, or a side block on a Connected / Active parent in Ready): outside Ready and on a Stored parent in Ready "
              "the header walk finds the run state. Rules 4 and 5 wait for the durable lock. A walk fault still judges the "
              "slot rule, which reads the block alone.",
         why="A rule-breaking block is refused before it is written, so it can neither occupy a slot nor be relayed.",
         tips={"        let judged_later = self.lifecycle_phase == LifecyclePhase::Ready": "The two paths that judge in this same call.",
               "                Err(()) => slot_rule(block, h),": "Review: a walk fault still judges what the block alone can show.",
               "                block_value::<MAX_NODES>(block),": "block_value is generic now (the clamp)."}),
    dict(id="api-receive", repo="bc", file=API, kind="modified", title="<code>receive_block</code>: the root escalates a failed restore",
         new=it("    pub fn receive_block("), old=it("    pub fn receive_block("), squeeze=True,
         tags=[("add", "re-entry at the root", "AC8, DEC-205")],
         what="While <code>reentry_due</code> is set the continuation, the side-branch driver and the FR22 comparison are "
              "skipped; at the end of the call the root clears it and re-enters collecting.",
         why="A failed restore leaves the vote engine not at the head; nothing may judge another block on it, and the "
             "re-entry must not run from inside a step or a switch.",
         tips={"        if self.reentry_due {": "The one place a Ready-call re-entry runs.",
               "        if outcome == ReceiveBlockOutcome::AcceptedSilently && was_ready && !self.reentry_due {": "No step on a stale engine."},
         scrutiny=("risk", "Follow the flag: set by <code>judge_evidence</code> outside the pass only; consumed here, in "
                           "<a href=\"#api-switch\">compare_and_switch</a> and in <code>reenter_collecting</code>; "
                           "<a href=\"#d-reentry\">flow</a>.")),
    dict(id="api-live", repo="bc", file=API, kind="modified", title="The proposer&#x2019;s liveness: the bound holds complete or not",
         segs=[both("    fn approval_live_ram("), both("    fn approval_live_reads_with(")],
         tags=[("mod", "no lift past p + H", "D1, DEC-258")],
         what="<code>p &gt; F</code> and <code>p + H &gt; S_head</code> now apply whether the package is complete or not; the "
              "proposer&#x2019;s own evidence above <code>d</code> releases the accumulator.",
         why="The run bound withdrew 6.6&#x2019;s lift (a complete package carried past the bound): no evidence can land "
             "above <code>p + H</code> any more.",
         tips={"        !self.holds_own_evidence(d_idx, p)": "AC10: the release by the proposer's own evidence."}),
    dict(id="api-own", repo="bc", file=API, kind="added", title="<code>holds_own_evidence</code>; <code>holds_evidence_at</code> active only",
         segs=[dict(new=it("    fn holds_own_evidence(")), both("    fn holds_evidence_at(")],
         tags=[("add", "release by own evidence", "AC10, D3"), ("mod", "only active evidence stops", "D3, DEC-260")],
         what="The release: a held evidence descending from the local <code>d</code> and created by the local node (also as "
              "a side block). The stop: only an evidence on the active chain names <code>p</code>; a signature-verified side "
              "block no longer counts.",
         why="Before 6.7 any signature-verified type-4 block stopped support (AR-025); now only Tier-3-validated evidence on "
             "the active chain does.",
         tips={"                        .is_some_and(|(creator, _)| creator == self.local_node_id)": "Review: a block stored unjudged by another creator does not release.",
               "                || !entry.is_on_active_chain()": "AR-025 closed: no more signature-verified side blocks."}),
    dict(id="api-correction", repo="bc", file=API, kind="modified", title="<code>parent_set_correction</code> from the counter&#x2019;s real tail",
         segs=[both("    fn in_subgroup_at("), both("    fn parent_set_correction(")],
         tags=[("mod", "A at p - 1 on the walk", "AC8, checklist B2")],
         what="The correction takes the tip and the counter&#x2019;s actual tail instead of assuming the head and "
              "<code>S_head &#x2212; W</code>: the physical tail in Ready, a chain switch&#x2019;s virtual one on the walk.",
         why="The evidence check runs on the switch walk too, where the counter&#x2019;s window is not the head&#x2019;s.",
         tips={"        if let Some(last) = counter_tail.checked_sub(1) {": "Returning blocks: [p - W, counter_tail - 1]."}),
    dict(id="api-rank", repo="bc", file=API, kind="modified", title="<code>rank_subgroup</code> extracted; <code>physical_counter_tail</code>",
         segs=[dict(new=dict(start="    fn ranked_subgroup(", end="    }", nth=2),
                    old=dict(start="    fn ranked_subgroup(", end="    }")),
               dict(new=it("    fn physical_counter_tail("))],
         squeeze=True,
         tags=[("mod", "one subgroup ranking", "AC8, ADR-015")],
         what="The ranking core (the <code>m</code> smallest node values under the seed of <code>(p, currency, "
              "proposer)</code>) moves out of the proposer&#x2019;s open into a shared function.",
         why="The evidence check ranks the same subgroup the proposer opened with; one function makes them agree."),
    dict(id="api-build", repo="bc", file=API, kind="modified", title="<code>build_evidence_block</code> on the shared functions",
         segs=[both("    pub(crate) fn build_evidence_block("), dict(old=it("    fn deviation_votes("), new=None)],
         squeeze=True,
         tags=[("mod", "builder = validator", "AC8"), ("add", "evidence by p + H", "AC11, D1")],
         what="The builder refuses a tip beyond <code>p + H &#x2212; 1</code> (its evidence must fit the bound), reads "
              "<code>d</code>&#x2019;s header with <code>header_votes_at</code>, and computes the value and the late list "
              "with <code>deviation_sum</code> / <code>is_late</code> / <code>late_room</code>. <code>deviation_votes</code> "
              "is gone (merged into <code>header_votes_at</code>).",
         why="An evidence this node builds must pass every other node&#x2019;s check bit for bit.",
         tips={"        if u64::from(tip_seq) + 1 > u64::from(p) + u64::from(self.verification_horizon()?) {": "AC11: never build past p + H.",
               "            Projected::RestoreFailed => {": "The builder runs from on_tick, a root: it re-enters itself."}),
    dict(id="api-vproj", repo="bc", file=API, kind="modified", title="<code>vote_projection</code> generalized",
         new=it("    fn vote_projection("), old=it("    fn vote_projection("), squeeze=True,
         tags=[("mod", "any creator, caller states the case", "D1, DEC-258")],
         what="The rewind now takes the run&#x2019;s creator and the direct/sibling case from the caller and returns "
              "<code>Projected</code> instead of re-entering collecting itself.",
         why="The validator rewinds on a Ready head, a switch&#x2019;s replayed head or the pass&#x2019;s current block, where "
             "the creator is not the local node and the engine stands at the tip.",
         tips={"                    return Projected::RestoreFailed;": "Returned, not escalated here: the caller's root decides."}),
    dict(id="api-judge", repo="bc", file=API, kind="added", title="<code>judge_evidence</code>: the Tier-3 check",
         new=it("    fn judge_evidence("), keep_docs=False,
         tags=[("add", "Tier 3 of the evidence", "AC5; FR6, FR12, FR27; DEC-172, DEC-184, DEC-216"), ("add", "exact or trusted zone", "D5")],
         what="In order, cheap first: (D5) in a window-anchored pass, trust the content unless the window at <code>p &#x2212; "
              "1</code> lies in the segment and every node&#x2019;s vote was seeded below <code>p</code>; (1&#x2013;2) "
              "<code>A&#x2032;</code> at <code>p &#x2212; 1</code>, <code>m</code>, at least <code>r_eff</code> signers, "
              "signers in rank order; (3) the rewind: the claimed value equals <code>B_k &#x2212; cv(d)</code>, the late list "
              "is the prefix that fits in creator order, and its votes are the values at the tip; (4) the aggregate.",
         why="This is what turns the evidence&#x2019;s claimed value into a validated one. Local faults (a read, a refused "
             "rewind, the <code>u</code>-heads guard) are never evidence; outside the pass a failed restore marks the "
             "re-entry due.",
         tips={"        let in_pass = projection.counter_tail == u32::MAX;": "The FR3 pass has no counter: it builds one at p - 1.",
               "                || !(0..=last_node).all(|n| self.vote_seeded_below(n, p, projection)))": "Review: a vote seeded at p or above is not known exact at p - 1.",
               "        if usize::from(evidence.m()) != m || n < r_eff {": "Step 2: the subgroup size and the threshold.",
               "            if sum != claimed {": "Step 3: DEC-216's value.",
               "                self.reentry_due |= !in_pass;": "Review: the pass's own failure handles itself.",
               "        match self.verify_evidence_aggregate(": "Step 4, last: the expensive one (D6)."},
         scrutiny=("risk", "The trusted zone is consensus-relevant: an exact check on an inexact vote would refuse a valid "
                           "evidence that other nodes accept. Confirm the review&#x2019;s rule (a node whose latest seed source "
                           "lies at or above <code>p</code> is not known exact) and the ordering (window condition before "
                           "<code>d</code> is resolved). <a href=\"#d-zones\">Worked example</a>.")),
    dict(id="api-members", repo="bc", file=API, kind="added", title="<code>evidence_members</code>: <code>A&#x2032;</code> and its ranking at p - 1",
         new=it("    fn evidence_members("),
         tags=[("add", "A at p - 1", "AC5 steps 1-2")],
         what="Outside the pass: the live counter (it must be valid) corrected from its real tail. In the pass: a counter "
              "built over the window at <code>p &#x2212; 1</code> (at most <code>W</code> reads) and invalidated again.",
         why="Its own frame holds the correction&#x2019;s <code>[bool; MAX_NODES]</code> and the ranking buffer, off the "
             "caller&#x2019;s stack.",
         tips={"            if !self.active_set.is_valid() {": "Both arms: an invalid counter is a local fault (review patch)."}),
    dict(id="api-aggregate", repo="bc", file=API, kind="added", title="<code>verify_evidence_aggregate</code>",
         new=it("    fn verify_evidence_aggregate("),
         tags=[("add", "aggregate, keys in rank order", "AC5 step 4, D6")],
         what="Parses the aggregate and each signer&#x2019;s registered key, then one <code>verify_aggregated_signature</code> "
              "over the support content <code>(proposer, p, hash(d))</code>.",
         why="Its own <code>#[inline(never)]</code> frame: the parsed keys and the crypto call never overlap a read buffer. "
             "This frame is what moved the <code>bls-min-sig</code> peak (Core&#xA0;1 49 &#x2192; 57&#xA0;KiB).",
         tips={"        crate::approval::test_seams::count(&crate::approval::test_seams::AGGREGATE_VERIFICATIONS);": "Test-only counter (cfg(test))."}),
    dict(id="api-step", repo="bc", file=API, kind="modified", title="<code>approval_step</code>: the replay cap complete or not",
         new=it("    pub(crate) fn approval_step("), old=it("    pub(crate) fn approval_step("), squeeze=True,
         tags=[("mod", "hold at the bound", "D1, amends DEC-240")],
         what="A replay that would leave the evidence no position by <code>p + H</code> is held, whether or not the package "
              "is complete.",
         why="The run bound replaced 6.6&#x2019;s lift; the proposer and the validators now agree on where the evidence may land.",
         tips={"        if u64::from(p) + u64::from(h) <= u64::from(tip_seq) + 1 {": "No `!complete &&` any more."}),
    dict(id="api-header", repo="bc", file=API, kind="added", title="<code>header_votes_at</code>; <code>header_at</code> wraps it",
         segs=[both("    fn header_at("), dict(new=it("    fn header_votes_at("))],
         tags=[("add", "one header reader")],
         what="One header read gives creator, <code>first_voted_node</code> and <code>consumed_votes</code>; "
              "<code>header_at</code> keeps its two-field shape for its callers.",
         why="The run walk and the evidence check need <code>cv</code> as well; one reader, one read buffer."),
    dict(id="api-pass", repo="bc", file=API, kind="modified", title="The FR3 pass: run state, accepted bits, anchor, evidence step",
         segs=[both("    pub(crate) fn recover_from_failed_pass("), both("    pub(crate) fn run_processing_pass(")],
         squeeze=True,
         tags=[("add", "evidence judged in the pass", "AC7, D5"), ("mod", "bits cleared per pass", "D2")],
         what="The pass starts with no open run and every bit 6 cleared, computes the anchor and <code>a + H</code> once, "
              "and runs <code>judge_evidence_step</code> between the derivation and the commit. The FR5 recovery resets "
              "the run state.",
         why="A restart (and a re-entry) must reach exactly the state a node that judged the blocks live has.",
         tips={"        self.blocks.clear_signatures_accepted();": "D2: a pass judges each block's signatures itself.",
               "                    self.judge_evidence_step(&view, idx, &projection)": "The pass is one of the two Tier-3 drivers."}),
    dict(id="api-seeded", repo="bc", file=API, kind="added", title="<code>vote_seeded_below</code>",
         new=it("    fn vote_seeded_below("), keep_docs=True,
         tags=[("add", "seeded before p", "D5; review patch")],
         what="A node&#x2019;s vote at <code>p &#x2212; 1</code> is known exact when the projection is complete, the node "
              "registered inside the segment, or its latest seed source lies in <code>[a + H, p)</code>.",
         why="A source at or above <code>p</code> means the pass no longer knows the earlier one; an exact check there could "
             "refuse a valid evidence, so the evidence is trusted instead.",
         tips={"                .is_some_and(|source| (projection.vote_seed_from..p).contains(&source.sequence()))": "The review tightened >= vote_seed_from to [vote_seed_from, p)."}),
    dict(id="api-walk", repo="bc", file=API, kind="added", title="<code>deviation_run_at</code>: the header walk",
         new=it("    fn deviation_run_at("), keep_docs=True,
         tags=[("add", "run state of a side block", "D4")],
         what="From a held block down its own ancestry: stops on an evidence (closed run), a normal-form block with "
              "<code>cv &#x2260; 0</code> or another creator (no run), genesis #0 (no run), or a deviation-form block (the "
              "run&#x2019;s <code>d</code>). <code>Err</code> on a failed read or the lowest held block inside a possible run.",
         why="One header read in the normal case, at most <code>H + 1</code> inside a run. Only side blocks and non-head "
             "intake use it; the active head reads <code>active_open_run</code>.",
         tips={"            if sequence == 0 {": "Review: genesis answers 'no run', not 'unknown'."}),
    dict(id="api-checkrules", repo="bc", file=API, kind="added", title="<code>check_run_rules</code>: rules in the per-block step",
         new=it("    fn check_run_rules("), keep_docs=True,
         tags=[("add", "rules on the head path", "AC4")],
         what="Reads the run state from <code>active_open_run</code> (one header read of <code>d</code> if a run is open). "
              "Below <code>run_unknown_below</code> rules 1&#x2013;4 are trusted, the slot rule still applies, and a "
              "deviation-form or evidence block settles the state.",
         why="An unreadable <code>d</code> header is a local fault: the block is neither refused nor applied.",
         tips={"                    return Err(ProcessingError::StorageRead);": "Review: never fall through to acceptance."}),
    dict(id="api-derive", repo="bc", file=API, kind="modified", title="<code>derive_block</code> runs the rules first",
         segs=[both("    fn validate_and_derive_block("), both("    fn derive_block(")],
         squeeze=True,
         tags=[("add", "rules in every forward step", "AC4")],
         what="<code>check_run_rules</code> joins the block-level checks; the approval arm&#x2019;s comment now points at "
              "<code>judge_evidence_step</code>.",
         why="The evidence&#x2019;s Tier&#xA0;3 is not inside <code>derive_block</code>: that keeps the aggregate "
             "verification off <code>process_genesis</code>&#x2019;s static path, the Schnorr peak (D6).",
         tips={"        self.check_run_rules(view, idx, projection)?;": "Before any transaction effect: nothing to invert on a refusal."}),
    dict(id="api-evstep", repo="bc", file=API, kind="added", title="<code>judge_evidence_step</code>; the commit marks and moves the run",
         segs=[dict(new=it("    fn judge_evidence_step(")), both("    fn commit_block(")],
         tags=[("add", "Tier-3 drivers", "AC6"), ("add", "mark at commit", "D2")],
         what="The evidence is judged unless bit 6 says its signatures are final. The commit sets bits 5 + 6 and moves "
              "<code>active_open_run</code> with <code>run_after</code>.",
         why="Called by the head extension (Ready intake, stored child, switch replay) and by the pass.",
         tips={"        self.blocks.mark_signatures_accepted(idx);": "Also after a trusted acceptance in the pass (D2, kept by the Project Lead).",
               "        self.active_open_run = run_after(self.active_open_run, view);": "The event-time update (D4)."}),
    dict(id="api-sigs", repo="bc", file=API, kind="modified", title="Transaction signatures skipped once accepted",
         segs=[both("    fn apply_transaction("), dict(new=it("    fn signatures_accepted(")), both("    fn verify_tx_signature(")],
         squeeze=True,
         tags=[("mod", "no re-verification", "D2")],
         what="Node-transfer and registration signatures are verified only while bit 6 is clear.",
         why="A switch restore re-applies blocks it judged minutes ago; at about 13&#xA0;s per Schnorr verify on the RP2040 "
             "the saving is the point of bit 6.",
         tips={"                if !self.signatures_accepted(idx) && !self.verify_tx_signature(tx.as_bytes(), init)": "Skipped only on a block already committed once."}),
    dict(id="api-tier2", repo="bc", file=API, kind="modified", title="<code>tier2_check</code>: rules for side blocks",
         new=it("    fn tier2_check("), old=it("    fn tier2_check("), squeeze=True,
         tags=[("add", "rules at connect and side intake", "AC4, D4")],
         what="The header walk gives the run state; a walk fault judges the slot rule and is then local (the block stays "
              "Stored and the driver retries).",
         why="Side blocks never pass through <code>active_open_run</code>.",
         tips={"                return Err(ProcessingError::StorageRead);": "Review: a failed walk no longer connects the block."},
         scrutiny=("warn", "A walk fault now leaves the side block Stored (local) instead of connecting it; "
                           "<code>fr23_local_failures_keep_the_candidate</code> was updated for it. Check the driver retries.")),
    dict(id="api-headext", repo="bc", file=API, kind="modified", title="<code>judge_head_extension</code>: the evidence step and the counter tail",
         new=it("    fn judge_head_extension("), old=it("    fn judge_head_extension("), squeeze=True,
         tags=[("add", "Tier-3 driver", "AC6")],
         what="Builds the projection with the counter&#x2019;s tail (a missing tail entry is local) and runs "
              "<code>judge_evidence_step</code> after the derivation.",
         why="The same function serves the Ready direct extension, the stored child and the FR23 replay.",
         tips={"        let Some(counter_tail) = self.blocks.get(tail).map(|e| e.sequence()) else {": "Review: a missing tail is local, never the pass marker u32::MAX."}),
    dict(id="api-switch", repo="bc", file=API, kind="modified", title="The switch path: re-entry, run inverse, value bound",
         segs=[both("    fn drive_forward_extension("), both("    fn compare_and_switch("), both("    fn reenter_collecting("),
               both("    fn undo_committed_block("), both("    fn walk_side_branch(")],
         squeeze=True,
         tags=[("add", "re-entry consumed", "AC8"), ("add", "run inverse on undo", "D4"), ("mod", "sum bound with the clamp", "D7")],
         what="The continuation stops while a re-entry is due; <code>compare_and_switch</code> treats a due re-entry like "
              "6.3&#x2019;s <code>RestoreFailed</code> (at most two switches); <code>reenter_collecting</code> clears the "
              "run and the flag; the committed-block undo applies <code>run_before</code>; the compile-time overflow proof "
              "now uses <code>value_cap</code>.",
         why="Every path out of a failed restore ends in exactly one re-entry, and every undo restores the run state.",
         tips={"                && !self.reentry_due": "Review: a re-entry the walk asked for is consumed here (init and nested cases).",
               "        self.active_open_run = run_before(self.active_open_run, &view);": "D4's exact inverse.",
               "        const { assert!((MAX_BLOCKS as u128) * (value_cap::<MAX_NODES>() as u128) <= u64::MAX as u128) };": "Bounds the build: MAX_BLOCKS * MAX_NODES below about 8.6e7."},
         scrutiny=("warn", "The compile-time bound now ties <code>MAX_BLOCKS &#xB7; MAX_NODES</code> to about 8.6&#xB7;10<sup>7</sup>; "
                           "every shipped profile is far below it.")),
    dict(id="api-valuecalls", repo="bc", file=API, kind="modified", title="<code>block_value</code> callers made generic",
         segs=[both("    fn tail_step_at("), both("    fn switch_signature_prepass("), both("    fn child_rank("),
               both("    fn apply_stored_child(")],
         squeeze=True, tags=[("mod", "mechanical")],
         what="<code>block_value(&amp;view)</code> becomes <code>block_value::&lt;MAX_NODES&gt;(&amp;view)</code>.",
         why="The clamp depends on the build&#x2019;s <code>MAX_NODES</code>."),
    dict(id="api-activeset", repo="bc", file=API, kind="modified", title="<code>build_active_set_over</code>: any window",
         segs=[dict(new=dict(start="    fn build_active_set(", end="    }", nth=2),
                    old=dict(start="    fn build_active_set(", end="    }"))],
         squeeze=True,
         tags=[("add", "counter at p - 1 in the pass", "AC7")],
         what="The ready-entry walk is parameterized by its top and bottom, so the pass can build the counter over the "
              "window at an evidence&#x2019;s <code>p &#x2212; 1</code>.",
         why="The FR3 pass keeps no counter; it builds one per evidence block (rare) and invalidates it after."),
]

MOVED_METHODS = ["reenter_after_failed_restore", "vote_step"]


# ---------------------------------------------------------------------------
# Line counts and footprint
# ---------------------------------------------------------------------------

def numstat(repo, rel):
    out = git(repo, "diff", "--numstat", "%s..%s" % (BASES[repo], HEADS[repo]), "--", rel).split()
    return int(out[0]), int(out[1])


def changed_files(repo):
    return git(repo, "diff", "--name-only", "%s..%s" % (BASES[repo], HEADS[repo])).split()


def badge(repo, rel):
    a, d = numstat(repo, rel)
    return "+%d / &#x2212;%d" % (a, d) if d else "+%d" % a


def line_budget(repos=None):
    """Split every added line, as the skill's awk pass does (test code: at or
    below the file's `mod tests`, or a whole test file)."""
    cats = {"logic": 0, "doc": 0, "test": 0, "misc": 0}
    for repo in (repos or REPOS):
        for rel in changed_files(repo):
            whole_test = (repo, rel) in TEST_FILES
            limit = test_module_line(repo, rel) if rel.endswith(".rs") else None
            new_no = 0
            for ln in git(repo, "diff", "-U0", "%s..%s" % (BASES[repo], HEADS[repo]), "--", rel).split("\n"):
                if ln.startswith("@@"):
                    new_no = int(ln.split("+")[1].split(",")[0].split(" ")[0])
                    continue
                if not ln.startswith("+") or ln.startswith("+++"):
                    continue
                text, n = ln[1:], new_no
                new_no += 1
                s = text.strip()
                if whole_test or (limit and n >= limit):
                    cats["test"] += 1
                elif s.startswith(("///", "//!")):
                    cats["doc"] += 1
                elif s == "" or s.startswith("//") or s.startswith("#["):
                    cats["misc"] += 1
                else:
                    cats["logic"] += 1
    return cats


def totals(repos=None):
    a = d = 0
    for repo in (repos or REPOS):
        for ln in git(repo, "diff", "--numstat", "%s..%s" % (BASES[repo], HEADS[repo])).strip().split("\n"):
            x, y, _ = ln.split("\t")
            a, d = a + int(x), d + int(y)
    return a, d


_ADD, _DEL = totals()
_B = line_budget()
assert sum(_B.values()) == _ADD, (_B, _ADD)
_PER_REPO = {k: (totals([k]), line_budget([k])) for k in REPOS}


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


FP = _load(FOOTPRINT_JSON)            # all three schemes after (review chunk 1; chunk 2 changed tests only)
FPB = _load(BASE_FOOTPRINT_JSON)      # schnorr before / after (this page's --base run)
FP66 = _load(PREV_FOOTPRINT_JSON)     # the 6.6 page's BLS measurement: the BLS "before"
BLS = ("bls-min-sig", "bls-min-pk")
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
ENTRIES = ("process_genesis", "initialize_from_storage", "receive_block", "receive_support", "on_tick")
# The --base run's "after" must be the same build the per-scheme run measured.
assert FPB["after"]["blockchain"] == FP["schnorr"]["blockchain"], "schnorr after differs between the two runs"
PROFILE_BEFORE = {"bls-min-sig": 330, "bls-min-pk": 211}
PROFILE_AFTER = {"bls-min-sig": 258, "bls-min-pk": 211}
CORE1_KIB = {"bls-min-sig": (49, 57), "bls-min-pk": (70, 70)}
_probe_src = open(os.path.join(ROOT, "tools/footprint/probe/src/main.rs"), encoding="utf-8").read()
for _s, _n in PROFILE_AFTER.items():
    assert ('#[cfg(feature = "%s")]\nconst PROFILE_MAX_NODES: usize = %d;' % (_s, _n)) in _probe_src, _s
    assert FP[_s]["budget"]["max_nodes_fit"] == _n and FP[_s]["budget"]["core1_ok"], _s
    assert FP[_s]["estimate"]["stack_reserved"] == CORE1_KIB[_s][1] * 1024, _s
for _s, _n in PROFILE_BEFORE.items():
    assert FP66[_s]["budget"]["max_nodes_fit"] == _n, _s
    assert FP66[_s]["estimate"]["stack_reserved"] == CORE1_KIB[_s][0] * 1024, _s
_node_src = open(os.path.join(ROOT, "moonblokz-node/src/main.rs"), encoding="utf-8").read()
assert "const CORE1_STACK_SIZE: usize = 57 * 1024;" in _node_src
_RAM_GROWTH = FPB["after"]["blockchain"]["ram"] - FPB["before"]["blockchain"]["ram"]
assert _RAM_GROWTH == 8, _RAM_GROWTH


def nb(n):
    return "{:,}".format(n).replace(",", "&#xA0;")


def _delta(d):
    cls = "grow" if d > 0 else ("shrink" if d < 0 else "flat")
    change = ("%+d B" % d) if abs(d) < 4096 else ("%+.1f KiB" % (d / 1024.0))
    return cls, (change if d else "0")


# ---------------------------------------------------------------------------
# Figure 2's numbers: printed on 2026-11-19 by a temporary test that rebuilt the
# fixture of `evidence_observer(2)` (moonblokz-blockchain 22b1a7e, schnorr,
# debug) and called the crate's own functions (subgroup_seed, node_value,
# evidence_members, vote_projection with VoteEngine::grown / ranks_above,
# deviation_sum, judge_evidence through judge_on, block_value, value_cap). The
# test was removed and src/api.rs byte-compared with its backup. The generator
# re-checks the arithmetic below.
# ---------------------------------------------------------------------------

CHAIN = [  # seq, creator, note, first_voted_node, consumed_votes, cvf
    (0, 0, "genesis", 0, 0, 0), (1, 0, "chain config", 0, 0, 0), (2, 0, "registers 1..5", 0, 0, 0),
    (3, 1, "credits node 4", 1, 0, 0), (4, 4, "credits node 1", 4, 1005, 0), (5, 3, "credits node 5", 3, 0, 0),
    (6, 2, "d: deviation", 1, 0, 3030),
]
VS, WIN, HOR, REQ = 1000, 16, 8, 40
U, PROPOSER, P = 1, 2, 6
SEED = "5e01910a"
NODE_VALUE = {0: "71d9b729", 1: "f541275b", 2: "1dd88fde", 3: "c0151fbd", 4: "a8b0b8fb", 5: "9ff0f915"}
COUNT_HEAD = {0: 3, 1: 1, 2: 1, 3: 1, 4: 1, 5: 0}     # the counter at the head #6 (window [0, 6])
MEMBERS = [0, 4, 3]
AV = {0: 0, 1: 3015, 2: 0, 3: 0, 4: 0, 5: 1000}       # at p - 1 (#5)
GROWN = {0: 0, 1: 3030, 2: 0, 3: 0, 4: 0, 5: 1005}
ORDER = [1, 5, 0, 2, 3, 4]
AV_TIP = {0: 1000, 1: 0, 2: 0, 3: 0, 4: 0, 5: 1005}   # at the tip #6 = d
GROWN_TIP = {0: 1005, 1: 0, 2: 0, 3: 0, 4: 0, 5: 1010}
CV_D = 0
SVS = 16070
LATE = [(5, 1010), (0, 1005)]
BITMAP = 0b011
E_LEN, E_PAYLOAD = 252, 130
CAP16 = 3436026264000

# Checks: A at p - 1, A', the ranking, m and r_eff, the order, DEC-216, the late list, the layout, the cap.
_a_at_parent = {n: COUNT_HEAD[n] - (1 if n == PROPOSER else 0) for n in COUNT_HEAD}   # d leaves again
_a_prime = [n for n in range(6) if _a_at_parent[n] > 0 and n not in (U, PROPOSER)]
assert _a_prime == [0, 3, 4], _a_prime
assert sorted(_a_prime, key=lambda n: NODE_VALUE[n]) == MEMBERS
_r = min(REQ, len(_a_prime) // 2 + 1)
_m = min(2 * _r - 1, len(_a_prime))
_r_eff = _m // 2 + 1
assert (_m, _r_eff) == (3, 2)
assert sorted(ORDER, key=lambda n: (-AV[n], n)) == ORDER and ORDER[0] == U
_k = ORDER.index(PROPOSER)
_terms = [GROWN[n] + VS for n in ORDER[:_k + 1]]
assert (_k, sum(_terms), _r_eff * sum(_terms) - CV_D) == (3, 8035, SVS)
assert [(n, GROWN_TIP[n]) for n in ORDER[:_k] if n != U] == LATE
assert bin(BITMAP).count("1") == _r_eff and [MEMBERS[r] for r in range(_m) if BITMAP >> r & 1] == [0, 4]
_fixed = 13 + 1 + (34 + 32 * 2) + 2
assert _fixed + 8 * len(LATE) == E_PAYLOAD and 122 + E_PAYLOAD == E_LEN
assert CAP16 == 50 * 16 * (2 ** 32 - 1 + 2 ** 16 - 1)
assert GROWN[1] == CHAIN[6][5]      # cvf(d) = I(av_u)

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

STATS = [
    ("story", "6.7", "incoming approval-evidence validation: Tier 1 / Tier 3, the deviation run rules, the clean slots"),
    ("repos", "3 + KB", "chain-types, configuration, blockchain; moonblokz-info #82 (ratification) and #83 (built status)"),
    ("lines", "+%d / &#x2212;%d" % (_ADD, _DEL), "%d of the additions are test code, %d doc-comments" % (_B["test"], _B["doc"])),
    ("tests", "471 &#x2192; 523", "blockchain <code>cargo test --lib</code>, under each of schnorr / bls-min-sig / "
                                  "bls-min-pk; configuration 68 &#x2192; 70; chain-types 92 &#x2192; 93"),
    ("clippy", "0 new", "<code>-D warnings</code>, all targets, every scheme; <code>cargo fmt --check</code> clean"),
    ("new unsafe", "0", "two raw writes in the existing in-place <code>init</code>; Miri <code>init_</code> green"),
    ("static RAM", "+%d&#xA0;B" % _RAM_GROWTH, "<code>active_open_run</code> (4&#xA0;B) and <code>reentry_due</code> (1&#xA0;B), padded"),
    ("Core 1, min-sig", "49 &#x2192; 57&#xA0;KiB", "the evidence check on <code>receive_block</code> / the pass is the new "
                                               "peak; <code>MAX_NODES</code> 330 &#x2192; 258 (Project Lead)"),
    ("code review", "33 fixed", "chunk 1: 1 decision, 15 patches; chunk 2: 18 patches; 8 + 2 deferred, 29 dismissed"),
]

BUDGET = [
    ("production logic", _B["logic"], "add"),
    ("doc-comments", _B["doc"], "doc"),
    ("test code", _B["test"], "test"),
    ("comments / blank / attrs", _B["misc"], "misc"),
]

# ---------------------------------------------------------------------------
# Figure 1: one deviation run, end to end
# ---------------------------------------------------------------------------


def _ev(kind, story, text, tip):
    return '<div class="ev %s" data-tip="%s"><span class="evs">%s</span>%s</div>' % (kind, tip, story, text)


_S = "6.7"
_LANES = [
    ("prop", "<b>proposer</b><small>node 2: <code>d@6</code>, its replays, its evidence</small>"),
    ("tier1", "<b>receiver: intake</b><small>Tier&#xA0;1, the run rules before the write</small>"),
    ("step", "<b>receiver: per-block step</b><small>Ready head, stored child, switch walk, FR3 pass</small>"),
    ("state", "<b>receiver: state</b><small><code>active_open_run</code>, bits 5 / 6, FR21 value</small>"),
]
_STEPS = ["1 &#xB7; deviate", "2 &#xB7; replays", "3 &#xB7; build", "4 &#xB7; Tier 1", "5 &#xB7; run rules",
          "6 &#xB7; Tier 3", "7 &#xB7; commit", "8 &#xB7; restart / pass"]
_HERE = (2, 4, 5, 6, 7, 8)
_CELLS = {
    ("prop", 1): [_ev("later", "Story 8.3", "creates <code>d@6</code>: creator 2, <code>first_voted_node = 1</code> (u), deviation form",
                      "Block creation is Epic 8's; the tests build d with deviation_after.")],
    ("prop", 2): [_ev("later", "Story 8.4", "replays (only node 2, override form) up to <code>p + H &#x2212; 1 = 13</code>",
                      "On this fixture there is none: the evidence follows d directly. The 6.6 pacing holds a replay at the bound.")],
    ("state", 1): [_ev("here", _S, "<code>active_open_run = 6</code>", "run_after: a deviation-form block opens a run at its own sequence.")],
    ("prop", 3): [_ev("later", "Story 6.6 &#xB7; seam", "<code>build_evidence_block</code> &#x2192; <code>e@7</code>, 252&#xA0;B, value 16&#xA0;070",
                      "Now on the shared deviation_sum / is_late / late_room; refuses a tip past p + H - 1.")],
    ("tier1", 4): [_ev("here", _S, "framing exact; no signer bit at a rank &#x2265; <code>m = 3</code>",
                       "tier1_approval_block; the rest is the shared exact framing.")],
    ("tier1", 5): [_ev("here", _S, "parent held but judged later (head extension) &#x2192; skip; else the header walk",
                       "tier1_admit: outside Ready or on a Stored parent the walk finds the run and refuses with DeviationRun.")],
    ("step", 5): [_ev("here", _S, "<code>check_run_rules</code>: creator 2 &#x2713;, override &#x2713;, names <code>p = 6</code> &#x2713;, "
                                  "<code>7 &#x2264; p + H = 14</code> &#x2713;, slot #7 clean &#x2713;",
                      "Run state from active_open_run; one header read of d (the run is open).")],
    ("step", 6): [_ev("here", _S, "<code>A&#x2032; = {0, 3, 4}</code> &#x2192; <code>[0, 4, 3]</code>, <code>m = 3</code>, "
                                  "<code>r_eff = 2</code>; <code>B_k &#x2212; cv = 16&#xA0;070</code> &#x2713;; late &#x2713;; aggregate &#x2713;",
                      "judge_evidence; figure 2 has every number. The aggregate is verified last, once.")],
    ("state", 7): [_ev("here", _S, "bits 5 + 6 set; <code>active_open_run</code> = none; value 16&#xA0;070 (clamped at the cap)",
                       "commit_block: mark_signatures_accepted and run_after. block_value counts the claim from intake on (D2).")],
    ("step", 8): [_ev("here", _S, "restart: bits cleared, genesis-anchored &#x2192; exact again; window-anchored &#x2192; "
                                  "exact or trusted (D5)", "run_processing_pass with judge_evidence_step; the trusted zone in figure 6.")],
    ("prop", 8): [_ev("later", "Story 6.6 / 6.7", "own evidence held &#x2192; accumulator released",
                      "holds_own_evidence (AC10).")],
}


def _swimlane():
    head = '<div class="sl-h"></div>' + "".join(
        '<div class="sl-h%s">%s</div>' % (" here" if i + 1 in _HERE else "", s) for i, s in enumerate(_STEPS))
    rows = []
    for key, label in _LANES:
        rows.append('<div class="sl-l">%s</div>' % label)
        for step in range(1, len(_STEPS) + 1):
            rows.append('<div class="sl-c">%s</div>' % "".join(_CELLS.get((key, step), [])))
    return '<div class="sl">%s%s</div>' % (head, "".join(rows))


E_FLOW = "HTML:" + '<div class="strip-wrap">' + (
    '<div class="strip-legend"><span class="lg"><i class="ev-here"></i>built in Story 6.7</span>'
    '<span class="lg"><i class="ev-later"></i>another story (number on the box)</span></div>'
) + _swimlane() + "</div>" + (
    '<p class="prodnote"><b>Live today.</b> Every receiver-side box runs in production: a node that receives an evidence '
    'block judges it. The proposer side is still a seam until Epic 8 (8.3 creates deviations, 8.4 emits replays and the '
    'evidence, 8.5 turns on support emission), so outside the tests no evidence exists yet. Story 8.3 (with 9.4) also owns '
    'the creator&#x2019;s wait at a slot without clean content (D8).</p>')

# ---------------------------------------------------------------------------
# Figure 2: the check on evidence_observer(2)
# ---------------------------------------------------------------------------


def _cell(seq, creator, note, cls, tip):
    return ('<div class="sc %s" data-tip="%s">#%d<small>node %d</small><small class="nt">%s</small></div>'
            % (cls, tip, seq, creator, note))


def _chain_strip():
    cells = []
    for seq, creator, note, fvn, cv, cvf in CHAIN:
        cls = "z-win par" if seq == P - 1 else ("z-dev" if seq == P else "z-win")
        tip = "creator %d, first_voted_node %d, consumed_votes %d, cvf %d" % (creator, fvn, cv, cvf)
        cells.append(_cell(seq, creator, note, cls, tip))
    cells.append('<div class="sc z-new" data-tip="the evidence node 2 built: creator 2 in override form (first_voted_node 2, '
                 'consumed_votes 0), payload 130 B, block 252 B; judged as the direct extension of #6">#7<small>node 2'
                 '</small><small class="nt">evidence</small></div>')
    return '<div class="strip8">%s</div>' % "".join(cells)


def _rank_table():
    rows = []
    rank = {n: i for i, n in enumerate(MEMBERS)}
    for n in range(6):
        in_a = _a_at_parent[n] > 0
        why = ("u (tops the order at #5)" if n == U else "the proposer" if n == PROPOSER
               else "created no block in the window" if not in_a else "")
        in_ap = n in MEMBERS
        rows.append('<tr%s><th scope="row">node %d</th><td class="num">%d</td><td class="%s">%s</td>'
                    '<td class="num mono">%s&#x2026;</td><td class="num">%s</td></tr>'
                    % (' class="hl"' if in_ap else "", n, _a_at_parent[n], "ok" if in_ap else "dim",
                       "yes" if in_ap else "no &#x2014; " + why, NODE_VALUE[n],
                       "<b>%d</b>" % rank[n] if in_ap else "&#x2014;"))
    return ('<table class="sites mini"><thead><tr><th>Node</th><th class="num">blocks in the window at #5</th>'
            '<th>in <code>A&#x2032;</code></th><th class="num">node value (high word)</th><th class="num">rank</th></tr>'
            '</thead><tbody>%s</tbody></table>' % "".join(rows))


def _value_table():
    rows = []
    for rank, n in enumerate(ORDER):
        in_sum = rank <= _k
        role = "u" if n == U else ("proposer (k = %d)" % _k if n == PROPOSER else ("late" if in_sum else ""))
        late = next((v for i, v in LATE if i == n), None)
        rows.append('<tr%s><td class="num">%d</td><th scope="row">node %d</th><td>%s</td><td class="num">%s</td>'
                    '<td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td></tr>'
                    % (' class="hl"' if in_sum else "", rank, n, role, nb(AV[n]), nb(GROWN[n]),
                       nb(GROWN[n] + VS) if in_sum else "&#x2014;", nb(AV_TIP[n]),
                       ("<b>%s</b>" % nb(late)) if late is not None else "&#x2014;"))
    return ('<div class="scroll"><table class="sites mini"><thead><tr><th class="num">order at #5</th><th>Node</th>'
            '<th>role</th><th class="num"><code>av</code> at #5</th><th class="num"><code>grown(av)</code></th>'
            '<th class="num"><code>+ vs</code> (in <code>B_k</code>)</th><th class="num"><code>av</code> at #6</th>'
            '<th class="num">late value <code>grown(av_tip)</code></th></tr></thead><tbody>%s</tbody></table></div>'
            % "".join(rows))


def _check_pipe():
    steps = [
        ("D5 zone", "Ready: exact", "a Ready projection is complete; only a window-anchored pass may trust", ""),
        ("1 &#xB7; A&#x2032; at p &#x2212; 1", "{0, 3, 4} &#x2192; [0, 4, 3]", "evidence_members: the live counter "
         "corrected from its tail (#0): d leaves the window again", "pbnew"),
        ("2 &#xB7; subgroup", "m = 3, r_eff = 2", "m equals the evidence's m; 2 signers >= r_eff; bitmap 0b011 = ranks 0, 1 "
         "= nodes 0, 4", "pbnew"),
        ("3 &#xB7; value", "2 &#xB7; 8&#xA0;035 &#x2212; 0 = 16&#xA0;070", "vote_projection rewinds d, deviation_sum at #5 "
         "equals the claim", "pbnew"),
        ("3 &#xB7; late list", "[(5, 1010), (0, 1005)]", "the ranks above the proposer except u, in creator order; values "
         "read at the tip after the restore", "pbnew"),
        ("4 &#xB7; aggregate", "verified: 1", "verify_evidence_aggregate, keys of nodes 0, 4 in rank order; the one "
         "expensive step, last", "pbnew"),
        ("commit", "bits 5 + 6; run closed", "the per-block step's commit tail", "pbnew"),
    ]
    out = ['<div class="pb %s" data-tip="%s"><b>%s</b><span>%s</span></div>' % (c, t, a, b) for a, b, t, c in steps]
    return '<div class="pipe-row">%s</div>' % '<span class="pa">&#x2192;</span>'.join(out)


_SEGS = [  # label, start, end, class, tip
    ("supporter_vote_sum", 0, 8, "pk", "u64 LE: 16 070, the claimed FR21 value"),
    ("deviation_sequence", 8, 12, "fx", "u32 LE: 6 (names d)"),
    ("m", 12, 13, "fx", "u8: 3"),
    ("bitmap", 13, 14, "pop", "0x03: ranks 0 and 1"),
    ("aggregate: count, s, r(node 0), r(node 4)", 14, 112, "sg", "98 B = 34 + 32 x 2, Schnorr, keys in rank order"),
    ("late_count", 112, 114, "fx", "u16 LE: 2"),
    ("late 1", 114, 122, "pop", "node 5, 1010"),
    ("late 2", 122, 130, "pop", "node 0, 1005"),
]


def _payload_bar():
    segs = "".join('<span class="rf %s" style="flex:%d 1 0" data-tip="%s: bytes %d..%d; %s">%s<small>%d..%d</small></span>'
                   % (c, max(e - b, 6), lab, b, e, tip, lab, b, e) for lab, b, e, c, tip in _SEGS)
    return '<div class="regbar">%s</div>' % segs


D_MECH = "HTML:" + (
    '<p class="bytes-h">The chain (Story 6.4&#x2019;s <code>support_chain</code>, node 2&#x2019;s deviation <code>d@6</code>; '
    'window <code>W = 16</code>, horizon <code>H = 8</code>, <code>vote_scale = 1000</code>, <code>required_support = 40</code>)</p>'
    '<div class="strip-wrap"><div class="strip-legend"><span class="lg"><i class="z-win"></i>active chain</span>'
    '<span class="lg"><i class="z-par"></i><code>p &#x2212; 1</code>: where the subgroup and the order are taken</span>'
    '<span class="lg"><i class="z-dev"></i>the deviation <code>d@6</code></span>'
    '<span class="lg"><i class="z-new"></i>the evidence being judged</span></div>' + _chain_strip() + '</div>'
    '<p class="bytes-h">The check, cheap first</p><div class="strip-wrap">' + _check_pipe() + '</div>'
    '<div><p class="bytes-h">&#x2460; <code>A&#x2032; = A(p &#x2212; 1) \\ {proposer, u}</code>, ranked by node value</p>'
    '<div class="scroll">' + _rank_table() + '</div>' +
    '<p class="dia-c">Seed <code>H(p = 6 &#x2016; currency &#x2016; proposer 2) = 5e01910a&#x2026;</code>. '
    '<code>|A&#x2032;| = 3</code>: <code>r = min(40, &#x230A;3/2&#x230B; + 1) = 2</code>, <code>m = min(2r &#x2212; 1, 3) = 3</code>, '
    '<code>r_eff = &#x230A;m/2&#x230B; + 1 = 2</code>. The counter stands at the head #6; the correction removes '
    '<code>d</code> (node 2&#x2019;s one block) to get <code>A</code> at #5.</p></div>'
    '<div><p class="bytes-h">&#x2461; The value at <code>p &#x2212; 1</code> (DEC-216) and the late list (DEC-184)</p>'
    + _value_table() +
    '<p class="dia-c">Node 0 ranks above the proposer on the tie at 0 by its lower id, so <code>k = 3</code>. '
    '<code>B_k = r_eff &#xB7; &#x3A3;<sub>j&#x2264;k</sub>(grown(av) + vs) = 2 &#xB7; (4&#xA0;030 + 2&#xA0;005 + 1&#xA0;000 + '
    '1&#xA0;000) = 16&#xA0;070</code>; <code>cv(d) = 0</code>, so the claim must be <b>16&#xA0;070</b>, and it is. A claim one '
    'higher is <code>EvidenceVoteSum</code> before any aggregate is verified (<code>a_wrong_vote_sum_is_refused</code>).</p></div>'
    '<p class="bytes-h">&#x2462; The payload the check reads: 130&#xA0;B (fixed part 114 + two late entries), block 252&#xA0;B</p>'
    '<div class="strip-wrap"><div class="regs">' + _payload_bar() + '</div></div>'
)

DIAGRAMS_TOP = [
    ("d-flow", "One deviation run, end to end: what Story 6.7 judges on the receiving side", E_FLOW,
     "The numbers are figure 2&#x2019;s fixture (the evidence follows <code>d</code> directly; a real run may have replays "
     "up to <code>p + H &#x2212; 1</code>). Accent boxes are 6.7 code; dashed boxes are other stories with their number. "
     "Hover a box for the function."),
    ("d-mech", "The Tier-3 check on a real fixture: node 0 judges node 2&#x2019;s evidence (<code>evidence_observer(2)</code>)", D_MECH,
     "Every number was printed by a temporary test that rebuilt this fixture on the Schnorr build and called the crate&#x2019;s "
     "own functions (<code>subgroup_seed</code>, <code>node_value</code>, <code>evidence_members</code>, "
     "<code>vote_projection</code> with <code>VoteEngine::grown</code> / <code>ranks_above</code>, <code>deviation_sum</code>, "
     "<code>judge_evidence</code>); it was removed and <code>api.rs</code> byte-compared with its backup. The generator "
     "re-checks <code>A&#x2032;</code>, the ranking, <code>m</code> / <code>r_eff</code>, the order, the DEC-216 arithmetic, "
     "the late list and the payload layout."),
]

# ---------------------------------------------------------------------------
# Worked examples (lower)
# ---------------------------------------------------------------------------

_RULES = [
    ("node 3, normal form", "#7", "another creator above the run", "<code>RunCreator</code>", "rule 1",
     "the_run_rules_refuse_a_direct_extension"),
    ("node 4, deviation form", "#7", "a second deviation inside the run", "<code>RunHeader</code>", "rule 2",
     "run_violations"),
    ("node 4 voting node 3, <code>cv = 0</code>", "#7", "<code>first_voted &#x2260; creator</code> alone", "<code>RunHeader</code>",
     "rule 2", "run_violations (review)"),
    ("node 4, <code>cv = 7</code>", "#7", "<code>cv &#x2260; 0</code> alone", "<code>RunHeader</code>", "rule 2", "run_violations"),
    ("node 4, override form", "#7 .. #13", "a replay", "accepted; run stays open", "&#x2014;",
     "the_run_bound_admits_replays_to_p_plus_h_minus_one"),
    ("node 4, override form", "#14", "a replay at <code>p + H</code>", "<code>RunBound</code>", "rule 4",
     "a_run_ends_by_the_bound_complete_or_not"),
    ("node 4 evidence naming 6", "&#x2264; #14", "closes the run", "accepted; run closed", "rule 3 / 4",
     "an_evidence_must_close_an_open_run"),
    ("evidence naming 7, or by node 3", "#7", "names another run or creator", "<code>EvidencePlacement</code> / "
     "<code>RunCreator</code>", "rule 3", "an_evidence_must_close_an_open_run"),
    ("an evidence after the run closed", "#8", "no open run", "<code>EvidencePlacement</code>", "rule 3",
     "an_evidence_must_close_an_open_run"),
    ("a registration (any creator)", "#7 (slot)", "not clean at <code>s &#x2261; H &#x2212; 1</code>", "<code>SlotNotClean</code>",
     "rule 5", "a_ready_node_refuses_unclean_content_at_a_slot"),
]

D_RULES = "HTML:" + '<div class="scroll"><table class="sites"><thead><tr><th>Block above <code>d@6</code> (node 4)</th>' \
    '<th>at</th><th>what it is</th><th>verdict</th><th>rule</th><th>pinned by</th></tr></thead><tbody>' + "".join(
        '<tr><td>%s</td><td class="mono">%s</td><td>%s</td><td>%s</td><td class="dim">%s</td><td class="mono dim">%s</td></tr>' % r
        for r in _RULES) + '</tbody></table></div>'


def _slots():
    cells = []
    for s in range(0, 32):
        slot = s % HOR == HOR - 1
        cls = "z-new" if slot else ("z-rel" if s < 2 else "z-win")
        note = "slot" if slot else ("genesis" if s < 2 else "")
        drop = s - WIN
        tip = ("slot: clean only; its drop #%d is a slot too" % drop if slot and drop >= 0 else
               "slot: clean only (drops nothing yet)" if slot else "any content")
        cells.append('<div class="sc %s" data-tip="%s">#%d<small class="nt">%s</small></div>' % (cls, tip, s, note))
    return '<div class="strip16">%s</div>' % "".join(cells)


D_SLOTS = "HTML:" + '<div class="strip-wrap"><div class="strip-legend"><span class="lg"><i class="z-new"></i>a clean slot ' \
    '(<code>s &#x2261; H &#x2212; 1 mod H</code>)</span><span class="lg"><i class="z-rel"></i>genesis #0 / #1</span>' \
    '</div>' + _slots() + '</div>'


_ZONES = [
    ("base: nodes &#x2265; 2 registered in the segment; node 0 seeded at #0, node 1 at #2", "0", "yes", "yes", "<b>exact</b>",
     "junk refused <code>EvidenceVoteSum</code>; the real one verifies once"),
    ("anchor <code>a = 1</code>", "1", "no (<code>p &#x2212; W = 0 &lt; 1</code>)", "&#x2014;", "trusted", "the window at p - 1 is not in the segment"),
    ("roster unknown (no balance block yet)", "0", "yes", "no", "trusted", "node ids cannot be bounded"),
    ("seeding from #1 (<code>vote_seed_from = 1</code>)", "0", "yes", "node 0: source #0 &lt; 1", "trusted", "node 0&#x2019;s vote not known exact"),
    ("node 2 judged by its source", "0", "yes", "node 2: source #8 = <code>p</code>", "trusted",
     "<code>d</code> itself lists node 2: its earlier source is unknown (review)"),
    ("<code>d</code> unresolvable (p = 100)", "200", "no", "&#x2014;", "trusted", "judged before <code>d</code> is resolved (review)"),
]

D_ZONES = "HTML:" + '<div class="scroll"><table class="sites"><thead><tr><th>Window-anchored pass projection</th>' \
    '<th class="num">anchor</th><th>window at <code>p &#x2212; 1</code> in the segment</th><th>every vote seeded below ' \
    '<code>p</code></th><th>verdict</th><th>why</th></tr></thead><tbody>' + "".join(
        '<tr><td>%s</td><td class="num">%s</td><td>%s</td><td>%s</td><td>%s</td><td class="dim">%s</td></tr>' % r
        for r in _ZONES) + '</tbody></table></div>'

D_JUNK = "HTML:" + '<div class="scroll"><table class="sites"><thead><tr><th>Claimed <code>supporter_vote_sum</code></th>' \
    '<th class="num">FR21 value (<code>MAX_NODES = 16</code>, Schnorr)</th><th>after its Tier 3</th></tr></thead><tbody>' + "".join(
        '<tr><td class="mono">%s</td><td class="num">%s</td><td>%s</td></tr>' % r for r in [
            ("16&#xA0;070 (figure 2)", nb(16070), "verified: the value stays"),
            ("<code>u64::MAX</code>", nb(CAP16) + " (the cap)", "refused at the walk&#x2019;s Tier&#xA0;3 (vote sum), deleted with its branch"),
            ("<code>value_cap</code>", nb(CAP16), "&#x2014;"),
            ("<code>value_cap &#x2212; 1</code>", nb(CAP16 - 1), "&#x2014;"),
        ]) + '</tbody></table></div>'

D_REENTRY = """flowchart TD
  ST["judge_evidence: vote_projection returns RestoreFailed"] --&gt;|"in the FR3 pass"| PL["StorageRead: the pass's own local failure"]
  ST --&gt;|"Ready step or switch walk"| FL["reentry_due = true, StorageRead"]
  FL --&gt; WK["on the walk: switch_toward returns"]
  WK --&gt; CS["compare_and_switch: flag set, so re-enter like RestoreFailed, at most two switches"]
  FL --&gt; RB["receive_block: skip continuation, driver, comparison"]
  RB --&gt; RT["root: clear the flag, reenter_collecting, one FR22 comparison"]
  CS --&gt; RC["reenter_collecting clears the flag"]
  RT --&gt; RC
"""

DIAGRAMS_LOW = [
    ("d-rules", "The run rules on <code>d@6</code> by node 4 (<code>p = 6</code>, <code>H = 8</code>)", D_RULES,
     "Story 6.4&#x2019;s chain with node 4&#x2019;s deviation; each row is a case of the named test. Rules 4 and 5 read the "
     "durably locked <code>H</code>; a tentative configuration judges rules 1&#x2013;3 only."),
    ("d-slots", "Clean slots on <code>W = 16</code>, <code>H = 8</code>", D_SLOTS,
     "Configuration check 21 (<code>H &#x2265; 3</code>, <code>H | W</code>) makes a slot&#x2019;s drop <code>s &#x2212; W</code> "
     "a slot too, so a tail drop at a slot never owes a replay; genesis #0 / #1 are never slots. Creating clean content "
     "for a slot (or waiting) is Story 8.3&#x2019;s."),
    ("d-zones", "The FR3 pass&#x2019;s exact and trusted zones (<code>w8_evidence</code>: <code>p = 8</code>, <code>W = 8</code>)", D_ZONES,
     "Rows are <code>a_window_anchored_pass_checks_its_exact_zone</code> and <code>the_window_condition_is_judged_before_d</code>. "
     "Seed sources printed during the review: node 0 at #0, node 1 at #2, node 2 at #8 (<code>d</code> is a balance "
     "deviation listing node 2). A genesis-anchored pass is always exact."),
    ("d-junk", "The FR21 value of an evidence block before and after its Tier 3", D_JUNK,
     "<code>value_cap::&lt;16&gt;() = 50 &#xB7; 16 &#xB7; (u32::MAX + u16::MAX)</code> (Schnorr: 50 aggregated signatures). "
     "Pinned by <code>an_evidence_counts_its_claim_clamped_at_the_cap</code> and the junk switch cases."),
    ("d-reentry", "A failed restore inside the evidence check ends in exactly one re-entry", D_REENTRY,
     "6.3&#x2019;s rule (DEC-205): a node whose engine could not be restored re-enters collecting, from a root, never from "
     "inside a step or a switch. The review added the pass exclusion and the <code>compare_and_switch</code> arm."),
]

# ---------------------------------------------------------------------------
# Decisions, API, ACs, findings
# ---------------------------------------------------------------------------

RULINGS = [
    ("check 21", "<code>H &#x2265; 3</code>, not the ratified 2",
     "Found at build time: at <code>H = 2</code> block #1 (the chain-config genesis block) is a slot and can never be "
     "clean. Configuration, KB (DEC-265) and epics say 3; the Project Lead confirmed it."),
    ("Core 1", "<code>bls-min-sig</code> Core&#xA0;1 49 &#x2192; 57&#xA0;KiB, <code>MAX_NODES</code> 330 &#x2192; 258",
     "The aggregate verification under <code>receive_block</code> and the pass is the new <code>bls-min-sig</code> peak "
     "(46&#xA0;584&#xA0;B); the Project Lead chose to raise Core&#xA0;1 (D6). <code>bls-min-pk</code> is unchanged at "
     "70&#xA0;KiB (its peak stays <code>process_genesis</code>); margins 101&#xA0;B and 21&#xA0;B."),
    ("review decision", "<code>reentry_due</code> kept as a 1&#xA0;B flag",
     "Instead of a <code>RestoreFailed</code> variant through <code>Extension</code>, <code>ChildStep</code>, "
     "<code>AdmitError</code> and the pass; AC12 records +8&#xA0;B of static RAM."),
    ("restart", "The restart-projection finding needed no production change",
     "Only an unseeded node&#x2019;s inexact vote depended on the anchor; FR50 keeps every registered node seeded in the "
     "window. Pinned by <code>a_restart_equals_a_fresh_node_once_every_vote_is_seeded</code>."),
]

DECISIONS = [
    ("D1", "DEC-258", "The <code>p &#x2212; 1</code> state comes from the generalized rewind; replays end by "
                      "<code>p + H &#x2212; 1</code>, the evidence by <code>p + H</code>; the proposer holds at the bound."),
    ("D2", "DEC-259", "The claimed value counts before Tier 3; bit 6 marks every Tier-3 signature check final, set with bit 5."),
    ("D3", "DEC-260", "Only active-chain evidence stops support; the proposer&#x2019;s own evidence releases its accumulator."),
    ("D4", "DEC-261", "The run rules at intake, connect and every forward step; <code>active_open_run</code> plus a header walk."),
    ("D5", "DEC-262", "The pass is exact where the window at <code>p &#x2212; 1</code> lies in the segment and every vote "
                      "and key is seeded there; otherwise trusted."),
    ("D6", "DEC-263", "Inline verification in its own frame, measured per scheme."),
    ("D7", "DEC-264", "Each evidence value is clamped at <code>value_cap</code>."),
    ("D8", "DEC-265", "<code>W</code>-aligned clean slots with <code>K = H</code> (check 21); the creator side is 8.3 / 9.4 / 8.5."),
]

API_ROWS = [
    ("<code>ApprovalView</code>: <code>supporter_vote_sum</code>, <code>m</code>, <code>bitmap</code>, <code>signer_count</code>, "
     "<code>aggregate</code>, <code>late_count</code>, <code>late_entry(i)</code>", "pub fn", "added pub",
     "The evidence readers; Tier 1, Tier 3 and the FR21 value.", "chain-types block.rs"),
    ("<code>APPROVAL_SUPPORTER_VOTE_SUM_OFFSET</code>", "pub const usize = 0", "added pub", "Writer and reader share it.",
     "chain-types block.rs"),
    ("<code>accept_content</code>", "checks 20 and 21", "modified pub",
     "Refuses a chain whose block cannot hold an evidence, or whose <code>H</code> has no clean slots.", "configuration lib.rs"),
    ("<code>Blockchain::receive_block</code>", "behaviour", "modified pub",
     "Judges incoming evidence and the run rules; escalates a failed restore at its end. Signature unchanged.", "blockchain api.rs"),
    ("<code>ValidationReason</code>", "+9 variants", "modified internal", "Five run-rule and four evidence refusals.", "blockchain api.rs"),
    ("<code>Tier1Failure::DeviationRun</code>", "variant", "modified internal", "Intake refusal from the header walk.",
     "blockchain staged_validation.rs"),
    ("<code>block_value::&lt;MAX_NODES&gt;</code>, <code>value_cap</code>", "pub(crate) fn", "modified internal",
     "The evidence counts its claim, clamped.", "blockchain branch_value.rs"),
]

AC_ROWS = [
    ("AC1", "Configuration check 20: the evidence&#x2019;s fixed part fits a block; check 21: <code>H &#x2265; 3</code>, <code>H | W</code>.",
     "<a href=\"#cfg-room\"><code>check_evidence_room</code></a>, <a href=\"#cfg-window\"><code>check_window_horizon</code></a>, "
     "<a href=\"#cfg-accept\"><code>accept_content</code></a>",
     "<code>the_block_size_limit_holds_an_evidence_fixed_part</code>, <code>the_horizon_divides_the_window_and_is_at_least_three</code>, "
     "<code>snake_genesis_at_w_two_is_refused</code>"),
    ("AC2", "chain-types readers for every evidence field.", "<a href=\"#ct-view\"><code>ApprovalView</code></a>, "
     "<a href=\"#ct-frame\"><code>approval_frame</code></a>", "<code>approval_view_reads_every_field</code>"),
    ("AC3", "Tier 1 from the bytes: no signer bit at a rank &#x2265; <code>m</code>, the rest by exact framing.",
     "<a href=\"#sv-tier1\"><code>tier1_approval_block</code></a>",
     "<code>tier1_admits_a_well_formed_evidence</code>, <code>tier1_refuses_a_signer_bit_beyond_m</code>, "
     "<code>tier1_refuses_each_evidence_framing_fault</code>, <code>the_aggregate_count_is_tier1_under_schnorr_only</code>"),
    ("AC4", "The run rules (creator, override header, placement, bound, clean slot) at intake, connect, every forward step and "
            "the pass; <code>active_open_run</code>; the header walk.",
     "<a href=\"#api-runrules\">run_rules</a>, <a href=\"#api-checkrules\">check_run_rules</a>, <a href=\"#api-walk\">deviation_run_at</a>, "
     "<a href=\"#api-intake\">tier1_admit</a>, <a href=\"#api-tier2\">tier2_check</a>, <a href=\"#api-runafter\">run_after / run_before</a>",
     "<code>the_run_rules_refuse_a_direct_extension</code>, <code>&#x2026;_a_side_block</code>, <code>&#x2026;_judge_a_stored_child_at_connect</code>, "
     "<code>&#x2026;_hold_in_the_pass</code>, <code>an_evidence_must_close_an_open_run</code>, <code>the_run_bound_&#x2026;</code>, "
     "<code>a_slot_holds_only_clean_blocks</code>, <code>the_open_run_follows_the_head</code>, <code>an_unknown_run_state_&#x2026;</code>, "
     "the walk and intake fault tests"),
    ("AC5", "Tier 3: <code>A&#x2032;</code> at <code>p &#x2212; 1</code>, <code>m</code> and <code>r_eff</code>, the value, the late "
            "list, the aggregate last; local faults never evidence.",
     "<a href=\"#api-judge\">judge_evidence</a>, <a href=\"#api-members\">evidence_members</a>, <a href=\"#api-aggregate\">"
     "verify_evidence_aggregate</a>",
     "<code>a_wrong_subgroup_is_refused</code>, <code>a_wrong_vote_sum_is_refused</code>, <code>a_wrong_late_list_is_refused</code>, "
     "<code>a_wrong_aggregate_is_refused</code>, <code>a_rebuilt_evidence_is_the_built_one</code>, the local-fault tests"),
    ("AC6", "The Tier-3 sites (head extension, stored child, switch walk, pass) and the accepted mark.",
     "<a href=\"#api-evstep\">judge_evidence_step</a>, <a href=\"#api-headext\">judge_head_extension</a>, "
     "<a href=\"#blk-mark\">mark_signatures_accepted</a>, <a href=\"#api-sigs\">signatures_accepted</a>",
     "<code>a_valid_evidence_is_verified_once_and_marked</code>, <code>a_switch_judges_the_evidence_of_the_new_branch</code>, "
     "<code>a_restart_judges_the_evidence_again</code>, <code>an_aborted_switch_&#x2026;</code>, "
     "<code>a_restore_verifies_no_registration_again</code>, <code>the_accepted_mark_sets_both_bits</code>"),
    ("AC7", "The FR3 pass: exact on a genesis anchor; on a window anchor exact or trusted (D5).",
     "<a href=\"#api-pass\">run_processing_pass</a>, <a href=\"#api-seeded\">vote_seeded_below</a>, <a href=\"#api-judge\">judge_evidence</a>",
     "<code>a_genesis_anchored_pass_refuses_an_invalid_evidence</code>, <code>a_window_anchored_pass_checks_its_exact_zone</code>, "
     "<code>&#x2026;_trusts_an_evidence_without_its_window</code>, <code>the_window_condition_is_judged_before_d</code>; "
     "a real window-anchored pass with an evidence is deferred"),
    ("AC8", "One copy of every shared rule with 6.6: value, late list, subgroup, rewind.",
     "<a href=\"#api-sum\">deviation_sum / late_room / is_late</a>, <a href=\"#api-rank\">rank_subgroup</a>, "
     "<a href=\"#api-vproj\">vote_projection</a>, <a href=\"#apr-signers\">required_signers</a>",
     "the 6.6 suite (builder) and the 6.7 suite (validator) on the same fixtures; <code>a_rebuilt_evidence_is_the_built_one</code>"),
    ("AC9", "FR21: the evidence counts its claim, clamped.", "<a href=\"#bv-value\">block_value / value_cap</a>",
     "<code>an_evidence_counts_its_claim_clamped_at_the_cap</code>, the junk switch cases"),
    ("AC10", "Only active evidence stops support; the proposer&#x2019;s own evidence releases.",
     "<a href=\"#api-own\">holds_own_evidence / holds_evidence_at</a>",
     "<code>only_an_active_evidence_stops_the_accumulator</code>, <code>the_own_side_evidence_releases_the_accumulator</code>, "
     "<code>an_evidence_on_another_fork_stops_nothing</code>, <code>a_foreign_evidence_above_d_does_not_release</code>"),
    ("AC11", "The proposer follows the bound: no lift, no evidence past <code>p + H</code>.",
     "<a href=\"#api-live\">approval_live_ram</a>, <a href=\"#api-step\">approval_step</a>, <a href=\"#api-build\">build_evidence_block</a>",
     "<code>a_run_ends_by_the_bound_complete_or_not</code>; the obligated-drop slot test is deferred"),
    ("AC12", "Stack, CPU and footprint measured per scheme.", "<a href=\"#footprint\">footprint</a>",
     "<code>footprint.py</code>: Schnorr and <code>bls-min-pk</code> Core&#xA0;1 unchanged; <code>bls-min-sig</code> 57&#xA0;KiB"),
    ("AC13", "Tests, gates and negative checks.", "&#x2014;",
     "523 per scheme; clippy, fmt, Miri <code>init_</code>; mutation runs (dev-story) and the review&#x2019;s mutation checks"),
]

FINDINGS = [
    ("chunk 1 &#xB7; decision", "info", "decided", "Keep the 1&#xA0;B <code>reentry_due</code> flag",
     "AC5 / AC8 said the verdict &#x201C;surfaces to the root&#x201D;; the code used an event-time flag (+8&#xA0;B static RAM "
     "with padding against AC12&#x2019;s +4&#xA0;B).",
     "Option (a), kept; AC12 records +8&#xA0;B. Commit <code>77edcca</code>."),
    ("chunk 1 &#xB7; P1, P7", "risk", "fixed", "D5: the window condition before <code>d</code>; seeding below <code>p</code>",
     "A <code>d</code> below the anchor was a local fault on every retry; a node whose latest seed source lies at or above "
     "<code>p</code> was judged on an inexact vote.",
     "Reordered; <code>vote_seeded_below</code>. <a href=\"#api-judge\">Card</a>, <a href=\"#d-zones\">example</a>."),
    ("chunk 1 &#xB7; P2, P3", "risk", "fixed", "Counter tail and validity",
     "A missing tail passed <code>u32::MAX</code>, the pass marker; outside the pass the counter&#x2019;s validity was unchecked.",
     "Both local faults now; pinned by <code>an_invalid_counter_is_a_local_fault</code>."),
    ("chunk 1 &#xB7; P4", "risk", "fixed", "<code>reentry_due</code> set in the pass, unconsumed at init, re-set by a nested switch",
     "A spurious second re-entry, or a flag left set after <code>initialize_from_storage</code>.",
     "Set outside the pass only; <code>compare_and_switch</code> consumes it. <a href=\"#d-reentry\">Flow</a>."),
    ("chunk 1 &#xB7; P5", "warn", "fixed", "<code>holds_own_evidence</code> counted any type-4 descendant",
     "A block stored unjudged after a walk fault could release the accumulator.",
     "The creator must be the local node; pinned by <code>a_foreign_evidence_above_d_does_not_release</code>."),
    ("chunk 1 &#xB7; P11", "warn", "fixed", "Header-walk faults skipped every rule",
     "Genesis read as &#x201C;unknown&#x201D;; a side block whose walk failed was connected; intake skipped the slot rule.",
     "Genesis is no run; the side block stays Stored; intake judges the slot rule. Three tests."),
    ("chunk 1 &#xB7; P6, P8&#x2013;P10, P12&#x2013;P15", "info", "fixed", "Duplicates, stale docs, small cleanups",
     "<code>late_room</code> / <code>r_eff</code> computed twice; an engine refusal reported as evidence; late entries read "
     "after a verdict; stale comments; a literal offset; unused derives.",
     "One copy each; <code>deviation_sum</code> returns <code>Result&lt;Option&gt;</code>; the at-tip step short-circuits."),
    ("chunk 1 &#xB7; defer", "info", "deferred", "<code>last_node</code> read at different chain positions",
     "Builder (the active head) and validator (the tip) may differ by a registration inside <code>d</code>; only zero-vote "
     "ties can change <code>k</code>.", "Needs the watermark at <code>p &#x2212; 1</code> (Story 7.2&#x2019;s inverse)."),
    ("chunk 2 &#xB7; 18 patches", "warn", "fixed", "Tests that did not measure what they claimed",
     "The D5 seed-source arm never true in a test; seven test names asserting the opposite; the evidence check&#x2019;s own "
     "<code>d</code> read fault never reached; late-list predicates never deciding alone; <code>slot_rule</code>&#x2019;s "
     "<code>all()</code> on one-element lists; rule 2 not isolated; AC10&#x2019;s ancestry condition vacuous; no Schnorr "
     "swapped-order pin; docs and records out of date.",
     "Blockchain <code>22b1a7e</code> (523 per scheme, each new case mutation-checked), configuration <code>a9d793e</code>."),
    ("chunk 2 &#xB7; 7 + 2 defers", "info", "deferred", "Fixtures the 16-node test chain cannot build",
     "A real window-anchored pass judging an evidence; the full AC6 / AC4 site matrices; <code>reentry_due</code> on the "
     "continuation and the switch walk; AC11&#x2019;s obligated-drop slot test; the Tier-2 walk-fault slot refusal; a gapped "
     "late prefix (three late nodes); review patch 2&#x2019;s missing tail.",
     "Recorded in <code>deferred-work.md</code>, owner none."),
]

FILE_SECTIONS = [
    ("ct", CT_L, "Re-exports.", ["ct-lib"]),
    ("ct", CT_B, "The evidence framing and its readers.", ["ct-const", "ct-content", "ct-frame", "ct-view"]),
    ("cfg", CF, "Acceptance checks 20 and 21 (tests in <code>src/tests.rs</code>, tabulated below).",
     ["cfg-imports", "cfg-accept", "cfg-window", "cfg-room"]),
    ("bc", APR, "The shared <code>r_eff</code> and two test counters.", ["apr-signers", "apr-seams"]),
    ("bc", BLK, "Bit 6.", ["blk-flag", "blk-mark"]),
    ("bc", BV, "The evidence&#x2019;s FR21 value.", ["bv-value"]),
    ("bc", SV, "Tier 1 of the evidence; the intake refusal.", ["sv-imports", "sv-failure", "sv-tier1"]),
    ("bc", API, "The run rules, the Tier-3 check, the sites, the re-entry. Tests: about 2&#xA0;600 added lines, tabulated "
                "below. <code>reenter_after_failed_restore</code> and <code>vote_step</code> only moved (byte-identical; "
                "checked by the generator).",
     ["api-imports", "api-reasons", "api-projection", "api-noopen", "api-runafter", "api-sum", "api-runrules", "api-fields",
      "api-init", "api-intake", "api-receive", "api-live", "api-own", "api-correction", "api-rank", "api-build", "api-vproj",
      "api-judge", "api-members", "api-aggregate", "api-step", "api-header", "api-pass", "api-seeded", "api-walk",
      "api-checkrules", "api-derive", "api-evstep", "api-sigs", "api-tier2", "api-headext", "api-switch", "api-valuecalls",
      "api-activeset"]),
]

LEFTOVER_WHAT = {}

_BC = "blockchain api.rs"
TEST_ROWS = [
    ("approval_view_reads_every_field", "chain-types block.rs", "the readers (AC2)",
     "Every field of a real evidence with a rank-8 signer (bitmap byte 2) reads back; padding is not read."),
    ("the_block_size_limit_holds_an_evidence_fixed_part", "configuration tests.rs", "check 20 (AC1)",
     "At the boundary and one byte under for <code>r</code> = 1, 40, max; absent values by their defaults; the largest "
     "<code>r</code> against the default limit (review)."),
    ("the_horizon_divides_the_window_and_is_at_least_three", "configuration tests.rs", "check 21 (AC1)",
     "Defaults divide; a non-divisor is refused declared or by default; <code>H</code> = 1, 2 refused, 3 accepted. Renamed in review."),
    ("tier1_admits_a_well_formed_evidence", "blockchain staged_validation.rs", "Tier 1 (AC3)", "<code>m = 9</code>, ranks 0, 3, 8, two late entries."),
    ("tier1_refuses_a_signer_bit_beyond_m", "blockchain staged_validation.rs", "the bit rule (AC3)",
     "Rank 6 at <code>m = 5</code> refused; <code>m &#x2212; 1</code> and a full byte pass."),
    ("tier1_refuses_each_evidence_framing_fault", "blockchain staged_validation.rs", "framing (AC3)",
     "<code>m</code> above 99, no signer, late count &#xB1;1, a trailing byte."),
    ("the_aggregate_count_is_tier1_under_schnorr_only", "blockchain staged_validation.rs", "scheme split (AC3)",
     "An extra bitmap bit: Tier 1 under Schnorr, Tier 3 under BLS."),
    ("a_rebuilt_evidence_is_the_built_one", _BC, "fixture pin", "Re-assembled field by field it carries the builder&#x2019;s payload and passes."),
    ("the_run_rules_refuse_a_direct_extension", _BC, "rules 1-2 at direct intake (AC4)", "Four violations refused and not stored; the override replay passes."),
    ("the_run_rules_refuse_a_side_block", _BC, "rules 1-2 on a side block (AC4)", "Each violation beside the replay head is refused by the walk."),
    ("a_block_on_a_stored_deviation_is_judged_at_intake", _BC, "Ready intake on a Stored parent (AC4)", "A foreign block above a Stored <code>d</code> is refused before the write."),
    ("the_run_rules_judge_a_stored_child_at_connect", _BC, "at connect (AC4)", "A foreign child arriving before <code>d</code> is deleted when <code>d</code> connects it."),
    ("the_run_rules_hold_in_the_pass", _BC, "in the FR3 pass (AC4)", "A restart refuses the foreign block (FR5) and goes Ready on <code>d</code>."),
    ("an_evidence_must_close_an_open_run", _BC, "rule 3 (AC4)", "Another <code>p</code>, another creator, no open run: refused; the real one passes."),
    ("the_run_bound_admits_replays_to_p_plus_h_minus_one", _BC, "rule 4 (AC4, D1)", "Replay to 13, evidence to 14 (<code>p = 6, H = 8</code>); no bound without <code>H</code>."),
    ("a_slot_holds_only_clean_blocks", _BC, "rule 5 (AC4, D8)", "Nine block shapes at slot and off-slot positions; review added two multi-element cases."),
    ("a_ready_node_refuses_unclean_content_at_a_slot", _BC, "rule 5 end to end", "A registration at slot #7 refused; a transfer admitted."),
    ("a_tentative_intake_judges_only_rules_one_to_three", _BC, "tentative configuration (AC4)", "Rule 5 waits for the lock; a foreign creator is <code>DeviationRun</code>."),
    ("the_open_run_follows_the_head", _BC, "<code>active_open_run</code> (D4)", "Opened by <code>d</code>, kept by a replay, closed by the evidence, reset by FR5."),
    ("an_unknown_run_state_trusts_rules_one_to_four", _BC, "the pass anchor (D4)", "Foreign block trusted while unknown; slot rule applies; a deviation or an evidence settles it (review)."),
    ("the_run_rules_read_only_inside_a_run", _BC, "read cost (AC4)", "No read outside a run, one inside; the walk stops at the RAM evidence flag."),
    ("a_read_fault_in_the_walk_is_not_evidence", _BC, "local fault (AC4)", "An unreadable header admits the block (no verdict); readable, it is refused."),
    ("an_unreadable_deviation_header_neither_refuses_nor_applies", _BC, "local fault (AC4)", "Held Stored, not applied, not marked; the run state stays."),
    ("a_valid_evidence_is_verified_once_and_marked", _BC, "Tier 3 + mark (AC5, AC6)", "One aggregate verification, bits 5 and 6, the run closed."),
    ("a_wrong_subgroup_is_refused", _BC, "step 2 (AC5)", "A wrong <code>m</code>; one signer below <code>r_eff</code>."),
    ("a_wrong_vote_sum_is_refused", _BC, "step 3 (AC5)", "Claim &#xB1;1: <code>EvidenceVoteSum</code>, no aggregate verified."),
    ("a_wrong_late_list_is_refused", _BC, "step 3 (AC5)", "Dropped, extended, reordered, wrong value; review: wrong ids with the right count, <code>u</code> in front."),
    ("a_wrong_aggregate_is_refused", _BC, "step 4 (AC5, AC13.4)", "A flipped byte; BLS count; Schnorr Tier 1; swapped signer order under Schnorr (review)."),
    ("a_local_fault_leaves_the_evidence_unjudged", _BC, "local fault (AC6)", "The run rules&#x2019; read fails: Stored, unmarked; accepted later as a stored child."),
    ("an_unreadable_deviation_header_in_the_evidence_check_is_local", _BC, "local fault (AC5)", "Review: the check&#x2019;s own read of <code>d</code> fails; nothing verified."),
    ("an_unreadable_rewind_leaves_the_evidence_stored", _BC, "local fault (AC6)", "A refused rewind is no verdict."),
    ("a_failed_restore_in_the_evidence_check_reenters_at_the_root", _BC, "re-entry (AC8)", "The root re-enters, reaches Ready at the evidence, engine equals a clean node."),
    ("a_failed_restore_in_the_pass_marks_no_reentry", _BC, "re-entry (review)", "In the pass no flag; under Ready&#x2019;s projection the flag (control)."),
    ("a_window_read_fault_in_the_pass_is_local", _BC, "pass counter (review)", "A window read fault leaves the built counter invalid: <code>Err(None)</code>."),
    ("an_invalid_counter_is_a_local_fault", _BC, "counter validity (review)", "Outside the pass an invalid counter is local, not <code>EvidenceSubgroup</code>."),
    ("a_switch_judges_the_evidence_of_the_new_branch", _BC, "switch walk (AC6, AC9)", "Undo <code>e</code> (run reopens), apply <code>e&#x2032;</code> (verified once), exact values."),
    ("a_switch_to_an_evidence_below_the_old_head", _BC, "switch walk (AC6)", "Judged with the engine at <code>d</code> below the old head."),
    ("an_aborted_switch_restores_without_judging_again", _BC, "restore (AC6)", "Junk refused at the walk; the restore verifies nothing again."),
    ("an_aborted_switch_restores_an_open_run", _BC, "restore (AC6, D4)", "The same with the run left open: <code>active_open_run</code> restored."),
    ("a_restore_verifies_no_registration_again", _BC, "bit 6 (AC6)", "A restored registration block is not verified again."),
    ("the_accepted_mark_sets_both_bits", _BC, "the marker (D2)", "Bits 6 and 5 together; an empty slot refused."),
    ("a_restart_judges_the_evidence_again", _BC, "restart (AC6)", "The pass clears bit 6 and verifies once more."),
    ("a_genesis_anchored_pass_refuses_an_invalid_evidence", _BC, "pass, exact (AC7)", "Wrong vote sum: FR5, Ready on <code>d</code>."),
    ("a_window_anchored_pass_trusts_an_evidence_without_its_window", _BC, "pass, trusted (AC7)", "<code>W &gt; p</code>: a junk claim trusted; genesis-anchored refuses it."),
    ("a_window_anchored_pass_checks_its_exact_zone", _BC, "pass zones (D5)", "Exact through seed sources; each trust condition alone (review rewrite)."),
    ("the_window_condition_is_judged_before_d", _BC, "pass zones (review)", "An unresolvable <code>d</code> is trusted below the anchor, local in the exact zone."),
    ("an_evidence_counts_its_claim_clamped_at_the_cap", _BC, "FR21 value (AC9, D7)", "<code>u64::MAX</code> counts the cap; the cap and one below count themselves."),
    ("only_an_active_evidence_stops_the_accumulator", _BC, "the stop (AC10, D3)", "Side evidence, verified or not, does not stop; an active one does."),
    ("the_own_side_evidence_releases_the_accumulator", _BC, "the release (AC10)", "Own evidence as a side block releases; the builder refuses above it."),
    ("an_evidence_on_another_fork_stops_nothing", _BC, "the release (AC10)", "Review: the proposer&#x2019;s own evidence on another fork releases nothing."),
    ("a_foreign_evidence_above_d_does_not_release", _BC, "the release (review)", "Another creator&#x2019;s evidence above <code>d</code> does not release."),
    ("a_run_ends_by_the_bound_complete_or_not", _BC, "the bound (AC11)", "Replay at 14 refused, complete or not. Renamed from <code>a_complete_package_outlives_the_bound</code>."),
    ("evidence_verdicts_are_replay_deterministic", _BC, "AR16", "One stream on two fresh nodes: identical verdicts, heads, runs, values."),
    ("the_run_walk_ends_at_genesis", _BC, "walk (review)", "Genesis #0 answers no run."),
    ("an_unreadable_ancestry_still_judges_the_slot_at_intake", _BC, "intake walk fault (review)", "An unclean slot block refused; a clean one held Stored, unmarked."),
    ("a_restart_equals_a_fresh_node_once_every_vote_is_seeded", _BC, "restart projection (6.7 finding)", "FR50-complete: a restart equals a fresh node."),
    ("a_supporter_refuses_another_creator_above_p", _BC, "converted 6.4 test (D4)", "Was <code>no_support_with_another_creator_above_p</code>: the block is refused at intake."),
    ("a_refused_foreign_creator_leaves_the_subgroup_half_running", _BC, "converted 6.5 test (D4)", "Was <code>a_foreign_creator_above_the_deviation_defers_the_subgroup_half</code>."),
    ("a_run_ends_before_the_subgroup_half_defers", _BC, "converted 6.5 test (D1)", "Was <code>a_deep_deviation_defers_only_the_subgroup_half</code>: the head never reaches the deferral."),
    ("a_refused_foreign_creator_leaves_the_open_possible", _BC, "converted 6.6 test (D4)", "Was <code>open_refuses_another_creator_above_the_parent</code>."),
    ("the_builder_refuses_a_resolved_or_off_branch_tip", _BC, "converted 6.6 test (D4)", "Was <code>the_builder_refuses_a_resolved_or_foreign_branch</code>."),
    ("fr22_admissibility_follows_the_w6_window", _BC, "fixture move (check 21)", "Was the W4 window test: <code>W = 4</code> has no legal <code>H</code>; now W6 / H3."),
    ("snake_genesis_at_w_two_is_refused", _BC, "fixture move (check 21)", "Was <code>&#x2026;_releases_nothing</code>: <code>W = 2</code> admits no horizon."),
]


def _check_tests():
    """Every added or renamed test fn of the three diffs is in the table, and nothing else."""
    found = set()
    for repo in REPOS:
        for rel in changed_files(repo):
            old = "\n".join(lines_at(repo, BASES[repo], rel))
            new = "\n".join(lines_at(repo, HEADS[repo], rel))
            pat = r"#\[test\]\s*(?:#\[[^\n]*\]\s*)*fn ([a-z0-9_]+)\("
            found |= set(re.findall(pat, new)) - set(re.findall(pat, old))
    tabled = {t[0] for t in TEST_ROWS}
    assert found == tabled, (sorted(found - tabled), sorted(tabled - found))
    return len(found)


N_NEW_TESTS = _check_tests()

OPEN = [
    "<b>Story 8.3</b> (with 9.4 and 8.5): the creator side of the clean slots &#x2014; clean content at a slot, or the wait as "
    "with an empty mempool; creating deviations; <b>8.4</b> emits replays and the evidence; <b>8.5</b> turns on support emission.",
    "<b>Story 7.2</b>: the watermark&#x2019;s FR23 inverse, which the deferred <code>last_node</code> position needs.",
    "<b>Deferred, owner none</b>: a real window-anchored pass judging an evidence; the full site matrices; "
    "<code>reentry_due</code> on the continuation and the switch walk; AC11&#x2019;s obligated-drop slot test; the "
    "<code>|A&#x2032;| &#x2265; 9</code> fixture (bitmap ranks &#x2265; 8); the late-list truncation at the validator.",
    "<b>AR-026</b>: the D1 switch residual and the D2 / D6 residuals (a junk claim ranks until its walk; the inline "
    "verification blocks a call for seconds).",
]

CHECKLIST = [
    "D5&#x2019;s trust rule is safe in both directions: a node whose latest seed source lies at or above <code>p</code> makes "
    "the pass trust the evidence (<a href=\"#api-seeded\">vote_seeded_below</a>), and the window condition is judged before "
    "<code>d</code> is resolved (<a href=\"#api-judge\">judge_evidence</a>). An exact check on an inexact vote would split "
    "consensus.",
    "Every failed restore ends in exactly one re-entry, from a root: set only outside the pass, consumed by "
    "<a href=\"#api-receive\">receive_block</a>, by <a href=\"#api-switch\">compare_and_switch</a>&#x2019;s new arm (init and "
    "nested re-entries) and by <code>reenter_collecting</code>; nothing judges a block while it is set.",
    "A side block whose run walk fails stays Stored (local) after its slot rule, and the driver retries it "
    "(<a href=\"#api-tier2\">tier2_check</a>).",
    "<code>run_before</code> is the exact inverse of <code>run_after</code> under the run rules "
    "(<a href=\"#api-runafter\">card</a>); <code>active_open_run</code> is right after a switch, an abort, FR5 and a re-entry.",
    "Core&#xA0;1: <code>bls-min-sig</code> 57&#xA0;KiB with <code>MAX_NODES</code> 258 leaves 101&#xA0;B of the 264&#xA0;KB "
    "budget; <code>bls-min-pk</code> 21&#xA0;B. The <code>moonblokz-node</code> change is uncommitted local work.",
    "Check 21 is <code>H &#x2265; 3</code> and <code>H | W</code> everywhere (configuration, KB DEC-265, test fixtures), and no "
    "shipped profile breaks it.",
    "The value clamp (<a href=\"#bv-value\">block_value</a>) bounds a junk claim but lets it rank until its walk&#x2019;s Tier 3; "
    "the compile-time sum bound (<code>MAX_BLOCKS &#xB7; MAX_NODES</code> below about 8.6&#xB7;10<sup>7</sup>) holds for every profile.",
    "Bit 6 is set after a trusted acceptance in the pass as well (kept by the Project Lead), and every pass clears it first.",
]

# ---------------------------------------------------------------------------
# Coverage bookkeeping
# ---------------------------------------------------------------------------

def _leftover_docs():
    out = {}
    for repo in REPOS:
        for rel in changed_files(repo):
            if diff_hunks(repo, rel):
                out[(repo, rel)] = ("left-%s-%s" % (repo, re.sub(r"[^a-z0-9]+", "-", rel.lower())), "",
                                    "Doc-comment and comment hunks that no card above shows, verbatim from the diff; "
                                    "no behaviour changes.")
    return out


LEFTOVER_DOCS = _leftover_docs()
# Lines git pairs differently from the cards because new items were inserted
# between unchanged ones (`&mut self,` of a new method, the `}` / attribute of
# the split `build_active_set`); each occurs, unchanged, on both sides.
ALIGNMENT_ONLY = {"&mut self,", "&self,", "#[inline(never)]", "}"}
_api_old = {t.strip() for t in lines_at("bc", BASES["bc"], API)}
_api_new = {t.strip() for t in lines_at("bc", HEADS["bc"], API)}
assert ALIGNMENT_ONLY <= (_api_old & _api_new)
MOVED = {}
# Items git shows as removed and re-added because new items were inserted
# above them; their cards show the real change (difflib, item against item).
for _name in ("    pub(crate) fn approval_step(", "    fn derive_block("):
    _bucket = MOVED.setdefault(("bc", API), {})
    for _kind, _ref in (("del", BASES["bc"]), ("add", HEADS["bc"])):
        for _t in grab(lines_at("bc", _ref, API), it(_name))[1]:
            _bucket[(_kind, _t)] = _bucket.get((_kind, _t), 0) + 1
for _name in MOVED_METHODS:
    _old = grab(lines_at("bc", BASES["bc"], API), it("    fn %s(" % _name))[1]
    _new = grab(lines_at("bc", HEADS["bc"], API), it("    fn %s(" % _name))[1]
    assert _old == _new, "moved method changed: %s" % _name
    _bucket = MOVED.setdefault(("bc", API), {})
    for _t in _old:
        for _kind in ("add", "del"):
            _bucket[(_kind, _t)] = _bucket.get((_kind, _t), 0) + 1


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def owner(repo):
    return REPOS[repo][0]


def sidebar():
    out = ['<p class="side-h">Orientation</p><ul>',
           '<li><a href="#overview">Overview</a></li>',
           '<li><a href="#footprint">Node footprint</a></li>',
           '<li><a href="#essence">What this story is</a></li>',
           '<li><a href="#rulings">Decisions</a></li>',
           '<li><a href="#api">API surface</a></li>',
           '<li><a href="#acs">AC &#x2194; code &#x2194; test</a></li>',
           '<li><a href="#findings">Review findings</a></li>',
           '<li><a href="#examples">Worked examples</a></li>',
           '</ul>']
    for repo, rel, _, ids in FILE_SECTIONS:
        out.append('<p class="side-h">%s</p><ul>' % esc(owner(repo).replace("moonblokz-", "") + "/" + rel))
        for cid in ids:
            c = next(x for x in CARDS if x["id"] == cid)
            out.append('<li><a href="#%s">%s</a></li>' % (cid, c["title"]))
        out.append("</ul>")
    out.append('<p class="side-h">Close</p><ul>'
               '<li><a href="#tests">Tests</a></li>'
               '<li><a href="#open">Handed on</a></li>'
               '<li><a href="#checklist">Reviewer checklist</a></li></ul>')
    return "\n".join(out)


def stat_chips():
    return "".join('<div class="stat"><span class="k">%s</span><span class="v">%s</span>'
                   '<span class="n">%s</span></div>' % (esc(k), v, n) for k, v, n in STATS)


def budget_bar():
    total = sum(n for _, n, _ in BUDGET)
    segs = "".join('<span class="seg %s" style="width:%.2f%%" title="%s: %d"></span>'
                   % (k, 100.0 * n / total, esc(lab), n) for lab, n, k in BUDGET)
    legend = "".join('<span class="lg"><i class="%s"></i>%s <b>%d</b></span>' % (k, esc(lab), n)
                     for lab, n, k in BUDGET)
    per = "; ".join("%s +%d (logic %d, docs %d, tests %d, other %d)" % (
        REPOS[k][0].replace("moonblokz-", ""), t[0], b["logic"], b["doc"], b["test"], b["misc"])
        for k, (t, b) in _PER_REPO.items())
    return ('<div class="budget"><div class="bar">%s</div><div class="legend">%s</div>'
            '<p class="note">Of the +%d added lines, only the <b>production logic</b> slice is rendered as diffs below. '
            'Long doc-comments are elided behind an ellipsis marker, test code is tabulated rather than shown, and the '
            'unchanged middle of a long method is replaced by a marker line. Per repository: %s.</p></div>'
            % (segs, legend, total, per))


def footprint_html():
    b, a = FPB["before"], FPB["after"]
    rows = [("Binary size (flash, estimated node)", b["estimate"]["flash"], a["estimate"]["flash"]),
            ("&#xA0;&#xA0;of which the blockchain probe", b["blockchain"]["flash"], a["blockchain"]["flash"]),
            ("RAM without stack (static, estimated node)", b["estimate"]["ram_other"], a["estimate"]["ram_other"]),
            ("&#xA0;&#xA0;of which blockchain static RAM", b["blockchain"]["ram"], a["blockchain"]["ram"]),
            ("Stack: Core 1 reservation (blockchain task)", b["estimate"]["stack_reserved"], a["estimate"]["stack_reserved"]),
            ("Stack: blockchain worst-case peak", b["estimate"]["stack_peak"], a["estimate"]["stack_peak"])]
    for entry in ENTRIES:
        rows.append(("Stack peak: <code>%s</code>" % entry, b["blockchain"]["stack"][entry], a["blockchain"]["stack"][entry]))
    out = []
    for label, x, y in rows:
        cls, change = _delta(y - x)
        out.append('<tr><td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num %s">%s</td></tr>'
                   % (label, nb(x), nb(y), cls, change))
    return "".join(out)


def footprint_bls_html():
    rows = [("Binary size (flash, estimated node)", lambda f: f["estimate"]["flash"]),
            ("&#xA0;&#xA0;of which the blockchain probe", lambda f: f["blockchain"]["flash"]),
            ("RAM without stack (static, estimated node)", lambda f: f["estimate"]["ram_other"]),
            ("&#xA0;&#xA0;of which blockchain static RAM", lambda f: f["blockchain"]["ram"]),
            ("Stack: Core 1 reservation", lambda f: f["estimate"]["stack_reserved"]),
            ("Stack: blockchain worst-case peak", lambda f: f["estimate"]["stack_peak"])]
    rows += [("Stack peak: <code>%s</code>" % e, (lambda e: lambda f: f["blockchain"]["stack"][e])(e)) for e in ENTRIES]
    rows += [("<code>MAX_NODES</code> profile (<code>max_nodes_fit</code>)", lambda f: f["budget"]["max_nodes_fit"]),
             ("264&#xA0;KB budget margin", lambda f: f["budget"]["margin"])]
    out = []
    for label, fn in rows:
        cells = []
        for s in BLS:
            x, y = fn(FP66[s]), fn(FP[s])
            cls, change = _delta(y - x)
            if "MAX_NODES" in label:
                change = "%+d nodes" % (y - x)
            cells.append('<td class="num">%s</td><td class="num">%s</td><td class="num %s">%s</td>' % (nb(x), nb(y), cls, change))
        out.append('<tr><td>%s</td>%s</tr>' % (label, "".join(cells)))
    return "".join(out)


def rulings_html():
    decs = "".join('<tr><th scope="row">%s</th><td class="mono dim">%s</td><td>%s</td></tr>' % d for d in DECISIONS)
    return ("".join('<section class="ruling"><header><span class="rid">%s</span><h3>%s</h3></header><p>%s</p></section>'
                    % (r, t, b) for r, t, b in RULINGS) +
            '<p class="prose" style="margin-top:18px"><b>The story&#x2019;s ratified decisions</b> (Project Lead, '
            '2026-11-18 / 19), as the code implements them:</p><div class="scroll"><table class="sites"><thead><tr>'
            '<th>Story</th><th>Register</th><th>Decision</th></tr></thead><tbody>%s</tbody></table></div>' % decs)


def findings_html():
    return "".join(
        '<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4>'
        '<span class="state %s">%s</span></header><div class="fw">%s</div>'
        '<p class="res"><span class="lab">Resolution</span>%s</p></article>'
        % (sev, fid, title, state.split()[0], esc(state), what, res)
        for fid, sev, state, title, what, res in FINDINGS)


def api_rows():
    return "".join('<tr><td>%s</td><td class="mono">%s</td><td><span class="pill %s">%s</span></td>'
                   '<td>%s</td><td class="mono">%s</td></tr>'
                   % (n, r, k.split()[0], esc(k), w, esc(e)) for n, r, k, w, e in API_ROWS)


def ac_rows():
    return "".join('<tr><th scope="row">%s</th><td>%s</td><td>%s</td><td>%s</td></tr>' % row for row in AC_ROWS)


def test_rows():
    return "".join('<tr><td class="mono">%s</td><td class="mono dim">%s</td><td>%s</td><td>%s</td></tr>'
                   % (t, esc(f), ac, w) for t, f, ac, w in TEST_ROWS)


def diagrams_html(diagrams):
    out = []
    for did, title, src, cap in diagrams:
        if src.startswith("HTML:"):
            out.append('<figure class="dia" id="%s"><figcaption class="dia-h">%s</figcaption>'
                       '%s<figcaption class="dia-c">%s</figcaption></figure>' % (did, title, src[5:], cap))
            continue
        out.append('<figure class="dia" id="%s"><figcaption class="dia-h">%s</figcaption>'
                   '<pre class="mermaid">%s</pre><figcaption class="dia-c">%s</figcaption></figure>'
                   % (did, title, src, cap))
    return "\n".join(out)


def file_sections(cards):
    out = []
    for repo, rel, role, ids in FILE_SECTIONS:
        name = owner(repo) + "/" + rel
        out.append('<section class="filesec" id="f-%s"><header class="fh"><h3>%s</h3>'
                   '<span class="badge">%s</span><p>%s</p></header>%s</section>'
                   % (name.replace("/", "-").replace(".", "-"), esc(name), badge(repo, rel), role,
                      "\n".join(cards[i] for i in ids)))
    return "\n".join(out)


def li(items):
    return "".join("<li>%s</li>" % i for i in items)


def checklist_html():
    return "".join('<li><label><input type="checkbox" id="ck%d"><span>%s</span></label></li>' % (n, t)
                   for n, t in enumerate(CHECKLIST))




EXTRA_CSS = """
table.fp{max-width:900px}
td.num,th.num{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
td.grow{color:var(--warn);font-weight:600}td.shrink{color:var(--ok);font-weight:600}td.flat{color:var(--muted)}
tr.probe td{border-top:2px solid var(--border);font-style:italic}
aside .side-h{overflow-wrap:anywhere}
.state.dismissed{color:var(--muted)}.state.fixed{color:var(--ok)}
.fw{margin:0 0 8px}.fw .notes{margin-top:0}
table.sites td.ok,.ok{color:var(--ok)}table.sites td.no,.no{color:var(--risk)}
table.sites th.lbl{font-family:var(--ui);color:var(--ink);font-weight:500;white-space:normal}
table.mini{font-size:.8rem}table.mini td,table.mini th{padding:5px 8px}
table.mini tr.hl td,table.mini tr.hl th{background:var(--accent-soft)}
#api td:first-child{min-width:210px}
.bytes-h{font-size:.84rem;font-weight:600;margin:16px 0 6px}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.25fr);gap:18px}
@media (max-width:1100px){.two{grid-template-columns:1fr}}
.strip8{display:grid;grid-template-columns:repeat(8,minmax(62px,1fr));gap:6px;min-width:560px}
.strip16{display:grid;grid-template-columns:repeat(16,minmax(40px,1fr));gap:4px;min-width:720px}
.strip16 .sc{font-size:.78rem;padding:5px 1px 3px}
.sc .nt{text-transform:none;letter-spacing:0;font-size:.64rem;color:var(--muted)}
.sc.z-dev{background:var(--surface);border:2px solid var(--accent)}
.sc.par{border:2px solid var(--warn)}
.strip-legend i.z-dev{background:var(--surface);border:2px solid var(--accent)}
.strip-legend i.z-par{background:var(--accent-soft);border:2px solid var(--warn)}
.sl{display:grid;grid-template-columns:128px repeat(8,minmax(104px,1fr));gap:5px;min-width:1000px}
.sl-h{font-size:.7rem;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:600;padding:0 2px 2px}
.sl-h.here{color:var(--accent)}
.sl-l{font-size:.82rem;padding:6px 8px;border-right:2px solid var(--border);line-height:1.3}
.sl-l small{display:block;color:var(--muted);font-size:.7rem}
.sl-c{min-height:54px;border-top:1px dashed var(--border);padding-top:4px;display:flex;flex-direction:column;gap:4px}
.ev{font-size:.76rem;line-height:1.35;border-radius:4px;padding:5px 7px;border:1px solid var(--border);background:var(--surface);cursor:help}
.ev code{overflow-wrap:anywhere}
.ev .evs{display:block;font-family:var(--mono);font-size:.62rem;font-weight:700;letter-spacing:.03em;margin-bottom:2px}
.ev.here{background:var(--accent-soft);border:1.5px solid var(--accent)}.ev.here .evs{color:var(--accent)}
.ev.later{background:var(--surface2);border:1px dashed var(--muted);color:var(--muted)}.ev.later .evs{color:var(--muted)}
.ev.quiet{background:var(--surface);border:1.5px solid var(--accent)}.ev.quiet .evs{color:var(--accent)}
.strip-legend i.ev-here{background:var(--accent-soft);border:1.5px solid var(--accent)}
.strip-legend i.ev-later{background:var(--surface2);border:1px dashed var(--muted)}
.strip-legend i.ev-quiet{background:var(--surface);border:1.5px solid var(--accent)}
.prodnote{margin:12px 0 0;padding:8px 12px;border:1px solid var(--warn);border-radius:4px;background:var(--surface2);font-size:.86rem;max-width:92ch}
.pipe-row{display:flex;align-items:stretch;gap:6px;min-width:820px;margin:6px 0 4px}
.pb{flex:1 1 0;border-radius:4px;padding:7px 9px;font-size:.78rem;line-height:1.35;border:1px solid var(--border);background:var(--surface);cursor:help;min-width:0}
.pb.pbnew{background:var(--accent-soft);border-color:var(--accent)}
.pb b{display:block;font-size:.72rem;color:var(--muted);font-weight:600}
.pb span{display:block;font-family:var(--mono);font-size:.84rem;font-weight:600;margin:2px 0;overflow-wrap:anywhere}
.pb small{display:block;color:var(--muted);font-size:.7rem}
.pa{align-self:center;color:var(--muted);font-size:1.1rem}
.regs{min-width:820px;display:flex;flex-direction:column;gap:8px}
.regbar{display:flex;gap:2px;width:100%}
.rf{display:block;border:1px solid var(--border);border-radius:3px;padding:4px 5px;font-size:.72rem;text-align:center;
  overflow:hidden;white-space:nowrap;text-overflow:ellipsis;cursor:help}
.rf small{display:block;font-family:var(--mono);color:var(--muted);font-size:.68rem}
.rf.fx{background:var(--surface2)}.rf.pk{background:var(--accent-soft);border-color:var(--accent)}
.rf.pop{background:var(--add-bg);border-color:var(--add-edge)}.rf.sg{background:var(--del-bg);border-color:var(--del-edge)}
.pill.seam{color:var(--accent);border-color:var(--accent)}.pill.internal{color:var(--muted)}
"""

BODY = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.7 review</title>
__CSS__
</head>
<body>
<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">Story 6.7 &#xB7; incoming approval-evidence validation (FR6, FR9 Tier 1 / Tier 3, FR12, FR16, FR21,
      FR27, ADR-015)</p>
    <h1>A node now judges a deviation&#x2019;s run and its approval evidence the way the proposer built them, everywhere a
      block is applied</h1>
    <p class="prose"><b>Run rules:</b> above an open deviation <code>d@p</code> only <code>d</code>&#x2019;s creator may
      extend, in override form; its replays end by <code>p + H &#x2212; 1</code>, its evidence (naming <code>p</code>) by
      <code>p + H</code>; and every block at a clean slot <code>s &#x2261; H &#x2212; 1 (mod H)</code> carries no registration
      and no UTXO output. These run at intake, at connect, in every forward step and in the FR3 pass, from a 4&#xA0;B
      <code>active_open_run</code> on the active chain and a header walk for side blocks. <b>Tier&#xA0;1:</b> the evidence
      frames exactly, with no signer bit at a rank &#x2265; <code>m</code>. <b>Tier&#xA0;3:</b> the subgroup at <code>p
      &#x2212; 1</code>, the claimed value <code>B_k &#x2212; cv(d)</code> and the late list through a rewind of the live vote
      engine, then the aggregate, once; bit 6 records that it never needs verifying again. <b>FR3 pass:</b> exact on a
      genesis anchor; on a window anchor exact only where the window and every vote are known, trusted elsewhere.
      <b>Value:</b> the claim counts before Tier&#xA0;3, clamped. <b>Configuration:</b> checks 20 (the evidence fits a block)
      and 21 (<code>H &#x2265; 3</code>, <code>H | W</code>).</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the two figures under <a href="#essence">What this story is</a>;
      then <a href="#api-runrules">run_rules</a> with <a href="#api-runafter">run_after / run_before</a> and
      <a href="#api-checkrules">check_run_rules</a>; <a href="#api-judge">judge_evidence</a> with
      <a href="#api-members">evidence_members</a> and <a href="#api-seeded">vote_seeded_below</a>; the root&#x2019;s
      re-entry in <a href="#api-receive">receive_block</a> and <a href="#api-switch">the switch path</a>; then
      <a href="#api-intake">tier1_admit</a>, <a href="#api-tier2">tier2_check</a> and the <a href="#examples">worked
      examples</a>. The scrutiny boxes sit on the load-bearing ones.</div>
    <p class="prose dim" style="margin-top:14px">Branches <code>story-6-7-evidence-validation</code> against each
      repository&#x2019;s <code>main</code> (the Story 6.6 merges), including both code-review rounds: __BRANCHES__.
      Workspace files outside any repository (not carded): <code>tools/footprint/probe/src/main.rs</code> (the
      <code>bls-min-sig</code> profile re-fitted, 330 &#x2192; 258 nodes) and <code>moonblokz-node/src/main.rs</code>
      (<code>bls-min-sig</code> <code>CORE1_STACK_SIZE</code> 49 &#x2192; 57&#xA0;KiB; the node repository has no commits,
      so this is uncommitted local work and has no git diff to show). The knowledge-base changes are documentation:
      moonblokz-info #82 (ratification of DEC-258..265) and #83 (built status, the review&#x2019;s DEC-262 refinement).</p>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose"><b>Schnorr, before &#x2192; after</b>, measured by <code>tools/footprint/footprint.py --base</code> with
      chain-types, configuration and blockchain at their <code>main</code> commits
      (<code>story-6-7-review.base.footprint.json</code>): the <code>moonblokz-node</code> release firmware plus the
      blockchain&#x2019;s flash and static RAM from the footprint probe (the node does not instantiate the blockchain yet, so
      these are estimates); stack is the Core 1 reservation and the probe&#x2019;s worst-case path per API entry point, in
      bytes. Static RAM grows __RAMGROWTH__ (the two fields, padded); the roots move by at most __ROOTMAX__; the peak stays
      <code>process_genesis</code>, which the evidence check is kept off (D6). The node&#x2019;s own flash differs by
      __NODEFLASH__ between the two builds; its source is identical on both sides (uncommitted, copied as is), so the
      difference is the dependency build, not this story&#x2019;s code.</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Schnorr</th><th class="num">Before</th><th class="num">After</th><th class="num">Change</th></tr></thead>
      <tbody>__FOOTPRINT__</tbody></table></div>
    <p class="prose" style="margin-top:16px"><b>BLS, 6.6 &#x2192; 6.7</b>: <code>footprint.py --scheme S</code> after this
      story&#x2019;s production code (<code>story-6-7-review.footprint.json</code>, measured after the first review round;
      the second changed tests only) against the Story 6.6 page&#x2019;s measurement
      (<code>story-6-6-review.footprint.json</code>), since <code>--base</code> compares Schnorr only. On
      <code>bls-min-sig</code> the aggregate verification under <code>receive_block</code> and the pass becomes the deepest
      path (46&#xA0;584&#xA0;B), so Core&#xA0;1 grows 49 &#x2192; 57&#xA0;KiB and <code>MAX_NODES</code> is re-fitted 330
      &#x2192; 258 to stay inside 264&#xA0;KB (the Project Lead&#x2019;s choice, D6); that is why its static RAM
      <i>falls</i>. On <code>bls-min-pk</code> the peak stays <code>process_genesis</code> and nothing is re-fitted.</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Metric</th><th class="num">min-sig 6.6</th><th class="num">min-sig 6.7</th><th class="num">change</th>
      <th class="num">min-pk 6.6</th><th class="num">min-pk 6.7</th><th class="num">change</th></tr></thead>
      <tbody>__FPBLS__</tbody></table></div>
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <p class="prose">First one deviation run end to end, with what 6.7 judges in the accent colour; then the Tier-3 check
      on the fixture its tests use: who is in the subgroup, how the claimed value is recomputed at <code>p &#x2212; 1</code>,
      what the late list must be, and what the bytes say. Hover any box.</p>
    __DIAGRAMS_TOP__
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">Four outcomes from dev-story and the code review, then the story&#x2019;s ratified D1&#x2013;D8.</p>
    __RULINGS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">Two public additions in chain-types and two acceptance checks in configuration; the blockchain&#x2019;s
      public signatures are unchanged and its behaviour changes are internal.</p>
    <div class="scroll"><table>
      <thead><tr><th>Item</th><th>Type</th><th>Kind</th><th>What it is / consumers</th><th>File</th></tr></thead>
      <tbody>__APIROWS__</tbody></table></div>
  </section>

  <section class="b" id="acs">
    <h2>Acceptance criteria &#x2194; code &#x2194; test</h2>
    <div class="scroll"><table>
      <thead><tr><th>AC</th><th>What it requires</th><th>Where it lives</th><th>What covers it</th></tr></thead>
      <tbody>__ACROWS__</tbody></table></div>
  </section>

  <section class="b" id="findings">
    <h2>Review findings</h2>
    <p class="prose">BMAD <code>code-review</code>, 2026-11-19, in two chunks (production code, then tests), each with three
      layers &#x2014; Blind Hunter, Edge Case Hunter (with line coverage), Acceptance Auditor. Chunk 1: one decision, fifteen
      patches, one defer, fourteen dismissed. Chunk 2: eighteen patches, seven defers (plus two noted while patching),
      fifteen dismissed. Grouped below.</p>
    __FINDINGS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <p class="prose">Mechanism details next to the code they explain, on the tests&#x2019; own fixtures.</p>
    __DIAGRAMS_LOW__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the changed item as a diff against <code>main</code>. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note; an italic <span style="color:var(--faint)">&#x22EF;</span>
      line marks elided doc-comments or an unchanged stretch. Not carded: test modules (listed under Tests). The generator
      fails if a changed production line is on no card (a moved method counts only if it is byte-identical on both sides)
      or if a hover note names a line that did not change.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">__NTESTS__ new or renamed test names, every one listed (the generator checks the table against the
      diffs). Counts: blockchain 471 &#x2192; 523 under each of the three schemes; configuration 68 &#x2192; 70;
      chain-types 92 &#x2192; 93. Dev-story ran 56 mutations (41 caught first, the rest pinned or recorded); the review
      mutation-checked every new case.</p>
    <div class="scroll"><table>
      <thead><tr><th>Test</th><th>File</th><th>Covers</th><th>What it asserts</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
  </section>

  <section class="b prose" id="open">
    <h2>Handed on</h2>
    <ul>__OPEN__</ul>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <p class="prose">The questions this change cannot answer for itself. Ticks are session-local.</p>
    <ol class="checklist">__CHECKLIST__</ol>
  </section>

  <footer>Generated by <code>story-6-7-review.gen.py</code> from git objects only (<code>git show</code> of each base and
    each story head); the footprint from <code>story-6-7-review.base.footprint.json</code>,
    <code>story-6-7-review.footprint.json</code> and <code>story-6-6-review.footprint.json</code>; figure 2&#x2019;s numbers
    from a temporary test (removed), re-checked by the generator. Re-run it after any change to the branches: the code comes
    from the source, the prose does not.</footer>
</main>
</div>
<div id="tip"></div>
__SCRIPTS__</body>
</html>
"""


def build():
    for extra in leftover_doc_cards():
        extra["what"] = LEFTOVER_WHAT.get((extra["repo"], extra["file"])) or "Doc and comment lines the cards above do not show."
        CARDS.append(extra)
        section = next((s for s in FILE_SECTIONS if (s[0], s[1]) == (extra["repo"], extra["file"])), None)
        assert section, "no file section for %s %s" % (extra["repo"], extra["file"])
        section[3].append(extra["id"])
    for (repo, rel) in LEFTOVER_DOCS:
        assert any((s[0], s[1]) == (repo, rel) for s in FILE_SECTIONS), (repo, rel)
    ids = [c["id"] for c in CARDS]
    assert len(ids) == len(set(ids)), "duplicate card id"
    carded = [i for _, _, _, s in FILE_SECTIONS for i in s]
    assert sorted(carded) == sorted(ids), (sorted(set(carded) ^ set(ids)))
    cards = {c["id"]: card(c) for c in CARDS}
    short = lambda repo, ref: git(repo, "rev-parse", "--short", ref).strip()
    b, a = FPB["before"], FPB["after"]
    roots = max(abs(a["blockchain"]["stack"][e] - b["blockchain"]["stack"][e]) for e in ENTRIES)
    branches = ", ".join("%s <code>%s</code> &#x2192; <code>%s</code> (draft PR #%d)"
                         % (REPOS[k][0], BASES[k], short(k, HEADS[k]), PRS[k]) for k in REPOS)
    page = BODY
    for token, value in [
        ("__CSS__", CSS.replace("</style>", EXTRA_CSS + "</style>")),
        ("__SCRIPTS__", SCRIPTS),
        ("__SIDEBAR__", sidebar()),
        ("__STATS__", stat_chips()),
        ("__BUDGET__", budget_bar()),
        ("__FOOTPRINT__", footprint_html()),
        ("__FPBLS__", footprint_bls_html()),
        ("__RAMGROWTH__", "+%d&#xA0;B" % _RAM_GROWTH),
        ("__ROOTMAX__", "%d&#xA0;B" % roots),
        ("__NODEFLASH__", "%+d&#xA0;B" % (a["node"]["flash"] - b["node"]["flash"])),
        ("__DIAGRAMS_TOP__", diagrams_html(DIAGRAMS_TOP)),
        ("__DIAGRAMS_LOW__", diagrams_html(DIAGRAMS_LOW)),
        ("__RULINGS__", rulings_html()),
        ("__APIROWS__", api_rows()),
        ("__ACROWS__", ac_rows()),
        ("__FINDINGS__", findings_html()),
        ("__FILESECS__", file_sections(cards)),
        ("__TESTROWS__", test_rows()),
        ("__NTESTS__", str(N_NEW_TESTS)),
        ("__OPEN__", li(OPEN)),
        ("__CHECKLIST__", checklist_html()),
        ("__BRANCHES__", branches),
    ]:
        page = page.replace(token, value)
    leftover = re.findall(r"__[A-Z_]+__", page)
    assert not leftover, leftover
    non_ascii = sorted({hex(ord(c)) for c in page if ord(c) > 127})
    if non_ascii:
        raise SystemExit("non-ASCII glyphs in output: %s" % non_ascii)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("wrote %s (%.1f KB, pure ASCII, %d cards, %d leftover files checked, %d new tests)"
          % (OUT, os.path.getsize(OUT) / 1024, len(CARDS), len(LEFTOVER_DOCS), N_NEW_TESTS))


if __name__ == "__main__":
    build()
