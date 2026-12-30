#!/usr/bin/env python3
"""Story 6.5 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, worked-example figures (the check pipeline
on a real test fixture, chain strips, the dedupe ring, the wait pool), an
AC/test traceability table and a reviewer checklist. Output is a pure-ASCII
local file; it is never uploaded.

Two repositories change in this story, each on `story-6-5-support-intake`
against its `main`. Both sides of every file are read with
`git show <ref>:<path>`, never from a working tree.

The footprint panel reads `story-6-5-review.footprint.json`, written by
`tools/footprint/footprint.py --json --base ...=main` (reference tier) with
the pre-story probe, plus the live run with the story's `probe_support` root.

The fixture values in the figures (dedupe keys, salts, node values, the
per-check verdicts of the replay stream) were printed by a temporary test in
`moonblokz-blockchain` (removed again) that called the crate's own functions.

    python3 story-6-5-review.gen.py   ->   story-6-5-review.html
"""
import difflib
import json
import html
import os
import subprocess

ROOT = __file__.rsplit("/", 1)[0]
BRANCH = "story-6-5-support-intake"
REPOS = {
    "bc": ("moonblokz-blockchain", BRANCH, "334970c"),
    "rl": ("moonblokz-radio-lib", BRANCH, "cc25c66"),
}
PRS = {"bc": 34, "rl": 4}


def git(repo, *args):
    return subprocess.run(["git"] + list(args), cwd=os.path.join(ROOT, REPOS[repo][0]),
                          capture_output=True, text=True, check=True).stdout


HEADS = {k: v[1] for k, v in REPOS.items()}
BASES = {k: v[2] for k, v in REPOS.items()}
for _k in REPOS:
    # The stated base must be the branch's fork point from main.
    assert git(_k, "merge-base", "main", HEADS[_k]).strip().startswith(BASES[_k]), _k
OUT = os.path.join(ROOT, "story-6-5-review.html")
FOOTPRINT_JSON = os.path.join(ROOT, "story-6-5-review.footprint.json")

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
    begin = 0
    if spec.get("after"):
        begin = next(n for n, ln in enumerate(lines) if spec["after"] in ln) + 1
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
    caption = "%s/%s:%d%s" % (REPOS[repo][0], path, first, " (line at the base; removed)" if at_base else "")
    return """<article class="card" id="%s">
  <header><p class="kicker">%s</p><h4>%s</h4><div class="tags">%s</div></header>
  <div class="expl">
    <p><span class="lab">What</span>%s</p>
    <p><span class="lab">Why it matters</span>%s</p>
    %s%s
  </div>
  <div class="codewrap"><div class="cap">%s</div><div class="code">%s</div></div>
</article>""" % (c["id"], esc(c["kind"]), c["title"], tags, c["what"], c["why"], notes, scrutiny,
                 esc(caption), render_rows(rows, c.get("tips", {})))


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
            # Its `#[cfg(test)]` attribute belongs to the test module too.
            # (also `#[cfg(all(test, feature = "std"))]`, radio-lib's wait pool).
            prev = lines[n - 2].strip() if n > 1 else ""
            return n - 1 if prev.startswith("#[cfg(") and "test" in prev else n
    return None


def diff_hunks(repo, path):
    """The production hunks of `git diff -U1 BASE..HEAD -- path`: (new start, context text, rows)."""
    out, cur = [], None
    limit = test_module_line(repo, path)
    for ln in git(repo, "diff", "-U1", "%s..%s" % (BASES[repo], HEADS[repo]), "--", path).split("\n"):
        if ln.startswith("@@"):
            head, _, ctx = ln[2:].partition("@@")
            new_start = int(head.split("+")[1].split(",")[0])
            cur = None if (limit and new_start >= limit) else {"new": new_start, "ctx": ctx.strip(), "rows": []}
            if cur:
                out.append(cur)
            continue
        if cur is None or ln.startswith(("+++", "---", "\\")):
            continue
        kind = {"+": "add", "-": "del", " ": "ctx"}.get(ln[:1])
        if kind:
            # A hunk that runs into the test module (a new file is one hunk)
            # is cut at it: test code is tabulated, not carded.
            if limit and kind != "del" and cur["new"] + cur.setdefault("_n", 0) >= limit:
                cur = None
                continue
            if kind != "del":
                cur["_n"] = cur.get("_n", 0) + 1
            cur["rows"].append((kind, ln[1:]))
    return out


def covered_lines():
    """Multiset of (kind, text) changed lines shown by the hand-written cards, per file."""
    cov = {}
    for c in CARDS:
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
        rows, first = [], None
        for h in diff_hunks(repo, path):
            changed = [(k, t) for k, t in h["rows"] if k != "ctx"]
            unmatched = []
            for key in changed:
                if bucket.get(key, 0) > 0:
                    bucket[key] -= 1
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


CSS = '<style>\n:root{\n  --bg:#eaeef4;--surface:#ffffff;--surface2:#f4f6fa;--ink:#1a2130;--muted:#5b6676;\n  --border:#d9dfe9;--accent:#4a5fd6;--accent-soft:#e7eafb;--faint:#9aa5b5;\n  --add-bg:#e4f5ea;--add-edge:#1f9350;--add-ink:#137a40;\n  --del-bg:#fdeaea;--del-edge:#d64545;--del-ink:#b33636;\n  --warn:#b7791f;--risk:#c23b3b;--ok:#1f9350;\n  --ui:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;\n  --mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;\n}\n@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){\n  --bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;\n  --border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;--faint:#6b7889;\n  --add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;\n  --del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;\n  --warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;\n}}\n:root[data-theme="dark"]{\n  --bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;\n  --border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;--faint:#6b7889;\n  --add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;\n  --del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;\n  --warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;\n}\n*{box-sizing:border-box}\nbody{margin:0;background:var(--bg);color:var(--ink);font-family:var(--ui);line-height:1.55;font-size:15px}\nh1,h2,h3,h4{margin:0;text-wrap:balance}\nh1{font-size:1.75rem;letter-spacing:-.02em}\nh2{font-size:1.2rem}h3{font-size:1.02rem}h4{font-size:.98rem}\np{margin:0 0 10px}\na{color:var(--accent)}\ncode{font-family:var(--mono);font-size:.87em}\n.mono{font-family:var(--mono);font-size:.84rem}\n.dim{color:var(--muted)}\n.layout{display:grid;grid-template-columns:250px minmax(0,1fr);gap:28px;\n  max-width:1360px;margin:0 auto;padding-inline:20px;padding-block:0 80px}\naside{position:sticky;top:env(safe-area-inset-top,0px);align-self:start;max-height:100vh;overflow-y:auto;\n  padding-block:22px;font-size:.84rem}\naside .side-h{font-size:.7rem;letter-spacing:.1em;text-transform:uppercase;color:var(--faint);\n  margin:16px 0 6px;font-weight:600}\naside ul{list-style:none;margin:0;padding:0;border-left:1px solid var(--border)}\naside li{margin:0}\naside a{display:block;padding:3px 10px;color:var(--muted);text-decoration:none;border-left:2px solid transparent;margin-left:-1px;overflow-wrap:anywhere}\naside a:hover{color:var(--ink)}\naside a.active{color:var(--accent);border-left-color:var(--accent);background:var(--accent-soft)}\nmain{min-width:0;padding-block:22px}\nsection.b{margin-top:38px}\nsection.b>h2{padding-bottom:6px;border-bottom:2px solid var(--accent);display:inline-block;margin-bottom:12px}\n.prose{max-width:74ch}\n.stats{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0 6px}\n.stat{background:var(--surface);border:1px solid var(--border);border-radius:5px;padding:8px 12px;min-width:120px;max-width:260px}\n.stat .k{display:block;font-size:.68rem;letter-spacing:.09em;text-transform:uppercase;color:var(--faint)}\n.stat .v{display:block;font-family:var(--mono);font-size:1.02rem;font-weight:600;font-variant-numeric:tabular-nums}\n.stat .n{display:block;font-size:.75rem;color:var(--muted)}\n.budget{margin-top:14px;max-width:74ch}\n.budget .bar{display:flex;height:12px;border-radius:3px;overflow:hidden;border:1px solid var(--border)}\n.seg.add{background:var(--add-edge)}.seg.doc{background:var(--accent)}\n.seg.test{background:var(--muted)}.seg.misc{background:var(--border)}\n.legend{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:7px;font-size:.78rem;color:var(--muted)}\n.lg i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px}\n.lg i.add{background:var(--add-edge)}.lg i.doc{background:var(--accent)}\n.lg i.test{background:var(--muted)}.lg i.misc{background:var(--border)}\n.budget .note{font-size:.8rem;color:var(--muted);margin-top:7px}\n.callout{background:var(--accent-soft);border:1px solid var(--border);border-left:3px solid var(--accent);\n  border-radius:4px;padding:10px 14px;margin-top:14px;max-width:74ch;font-size:.9rem}\ntable{border-collapse:collapse;width:100%;font-size:.88rem;margin-top:10px}\n.scroll{overflow-x:auto}\n#acs table,#tests table{min-width:1020px}\n#api td:first-child{min-width:230px}\n#acs td:nth-child(2){min-width:230px}\n#acs td:last-child code,#tests td:first-child,#api td:first-child code{overflow-wrap:anywhere}\nth,td{text-align:left;vertical-align:top;padding:8px 11px;border-bottom:1px solid var(--border)}\nthead th{position:sticky;top:0;background:var(--bg);font-size:.7rem;letter-spacing:.09em;\n  text-transform:uppercase;color:var(--muted);z-index:2}\ntbody th{font-family:var(--mono);color:var(--accent);white-space:nowrap}\n.pill{white-space:nowrap;font-family:var(--mono);font-size:.72rem;border-radius:999px;padding:1px 8px;border:1px solid var(--border);color:var(--muted)}\n.pill.added{color:var(--ok);border-color:var(--add-edge)}\n.pill.modified{color:var(--warn);border-color:var(--warn)}\n.ruling{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--warn);\n  border-radius:4px;padding:12px 16px;margin-top:12px;max-width:80ch}\n.ruling header{display:flex;gap:9px;align-items:baseline;margin-bottom:5px;flex-wrap:wrap}\n.rid{font-family:var(--mono);font-size:.74rem;font-weight:700;color:var(--warn)}\n.ruling p{margin:0}\n.finding{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--muted);\n  border-radius:4px;padding:12px 16px;margin-top:12px;max-width:80ch}\n.finding.risk{border-left-color:var(--risk)}.finding.warn{border-left-color:var(--warn)}\n.finding.info{border-left-color:var(--accent)}\n.finding header{display:flex;gap:9px;align-items:baseline;flex-wrap:wrap;margin-bottom:6px}\n.fid{font-family:var(--mono);font-size:.74rem;font-weight:700;color:var(--muted)}\n.state{margin-left:auto;font-family:var(--mono);font-size:.72rem;border:1px solid var(--border);\n  border-radius:999px;padding:1px 9px;color:var(--ok)}\n.state.deferred{color:var(--warn)}.state.decided{color:var(--accent)}\n.res{margin-bottom:0}\n.lab{display:inline-block;font-size:.68rem;letter-spacing:.09em;text-transform:uppercase;color:var(--faint);\n  font-weight:600;margin-right:8px}\n.filesec{margin-top:34px}\n.fh{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:baseline;border-bottom:1px solid var(--border);\n  padding-bottom:7px;margin-bottom:6px}\n.fh h3{font-family:var(--mono)}\n.fh p{margin:0;color:var(--muted);font-size:.85rem;flex-basis:100%}\n.badge{font-family:var(--mono);font-size:.74rem;color:var(--muted);border:1px solid var(--border);\n  border-radius:999px;padding:1px 9px}\n.card{background:var(--surface);border:1px solid var(--border);border-radius:5px;margin-top:16px;overflow:hidden;\n  box-shadow:0 1px 2px rgba(0,0,0,.04)}\n.card>header{padding:12px 16px 0}\n.kicker{font-size:.68rem;letter-spacing:.1em;text-transform:uppercase;color:var(--faint);margin:0 0 2px;font-weight:600}\n.card h4{font-family:var(--mono);font-weight:600}\n.tags{display:flex;gap:6px;margin-top:7px;flex-wrap:wrap}\n.tag{font-family:var(--mono);font-size:.7rem;border-radius:3px;padding:1px 7px;border:1px solid var(--border);color:var(--muted)}\n.tag.add{color:var(--ok);border-color:var(--add-edge)}\n.tag.mod{color:var(--warn);border-color:var(--warn)}\n.tag.fr{color:var(--accent);border-color:var(--accent)}\n.expl{padding:10px 16px 12px;max-width:82ch}\n.expl p{margin:0 0 7px}\n.notes{margin:6px 0 0;padding-left:18px;font-size:.88rem;color:var(--muted)}\n.notes li{margin-bottom:4px}\n.scrutiny{display:flex;gap:9px;align-items:flex-start;margin-top:10px;padding:8px 11px;border-radius:4px;\n  font-size:.87rem;background:var(--surface2);border:1px solid var(--border)}\n.scrutiny .glyph{font-weight:700}\n.scrutiny.warn{border-color:var(--warn)}.scrutiny.warn .glyph{color:var(--warn)}\n.scrutiny.risk{border-color:var(--risk)}.scrutiny.risk .glyph{color:var(--risk)}\n.scrutiny.info{border-color:var(--accent)}.scrutiny.info .glyph{color:var(--accent)}\n.codewrap{border-top:1px solid var(--border);background:var(--surface2)}\n.cap{font-family:var(--mono);font-size:.74rem;color:var(--muted);padding:6px 16px;border-bottom:1px solid var(--border)}\n.code{overflow-x:auto;padding:8px 0;background:var(--surface)}\n.cl{font-family:var(--mono);font-size:12.5px;line-height:1.62;white-space:pre;\n  padding:0 16px 0 34px;position:relative;border-left:3px solid transparent}\n.cl::before{position:absolute;left:12px;color:var(--faint)}\n.cl.ctx::before{content:" "}\n.cl.add{background:var(--add-bg);border-left-color:var(--add-edge)}\n.cl.add::before{content:"+";color:var(--add-ink);font-weight:700}\n.cl.del{background:var(--del-bg);border-left-color:var(--del-edge)}\n.cl.del::before{content:"\\2212";color:var(--del-ink);font-weight:700}\n.cl.el{color:var(--faint);font-style:italic}\n.cl.el::before{content:"\\22EF"}\n.cl[data-tip]{cursor:help}\n.cl[data-tip]::after{content:"\\25CF";position:absolute;right:12px;color:var(--accent);font-size:8px;opacity:.6}\n.dia{margin:16px 0 0;background:var(--surface);border:1px solid var(--border);border-radius:5px;padding:14px 16px}\n.dia-h{font-size:.92rem;font-weight:600;margin-bottom:8px}\n.dia-c{font-size:.82rem;color:var(--muted);margin-top:8px;max-width:90ch}\n.strip-wrap{overflow-x:auto}\n.strip-legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:.78rem;color:var(--muted);margin:2px 0 12px}\n.strip-legend i{display:inline-block;width:12px;height:12px;border-radius:2px;margin-right:6px;vertical-align:-1px;border:1px solid var(--border)}\n.strip-legend i.z-rel{background:var(--surface2);border-style:dashed}\n.strip-legend i.z-hor{background:var(--surface);border:2px solid var(--warn)}\n.strip-legend i.z-win{background:var(--accent-soft);border-color:var(--accent)}\n.strip-legend i.z-new{background:var(--add-bg);border-color:var(--add-edge)}\n.strip-legend i.z-bnd{background:none;border:none;border-left:2px dashed var(--accent);border-radius:0}\n.strip-h{font-size:.84rem;font-weight:600;margin:12px 0 6px}\n.strip{display:grid;grid-template-columns:repeat(8,minmax(58px,1fr));gap:6px;min-width:520px}\n.strip.forks{margin-top:6px}\n.sc{position:relative;font-family:var(--mono);font-size:.9rem;font-weight:600;text-align:center;padding:7px 2px 5px;border-radius:4px;border:1px solid var(--border);background:var(--surface);font-variant-numeric:tabular-nums;line-height:1.25}\n.sc small{display:block;font-family:var(--ui);font-weight:500;font-size:.66rem;letter-spacing:.04em;color:var(--muted);text-transform:uppercase}\n.sc.z-rel{background:var(--surface2);border-style:dashed;color:var(--faint)}\n.sc.z-hor{border:2px solid var(--warn)}\n.sc.z-win{background:var(--accent-soft);border-color:var(--accent)}\n.sc.z-new{background:var(--add-bg);border-color:var(--add-edge)}\n.sc.z-empty{border:none;background:none}\n.sc.bnd::before{content:\"\";position:absolute;left:-5px;top:-6px;bottom:-6px;border-left:2px dashed var(--accent)}\n.sc.fork{font-size:.84rem;border-style:solid}\n.sc.fork.keep{background:var(--surface);border-color:var(--add-edge)}\n.sc.fork.gone{background:var(--del-bg);border-color:var(--del-edge);color:var(--del-ink);text-decoration:line-through}\n.sc.fork.gone small{text-decoration:none;color:var(--del-ink)}\n.sc.fork.undone{background:var(--surface2);border:1px dashed var(--muted);color:var(--muted)}\n.strip-legend i.z-und{background:var(--surface2);border:1px dashed var(--muted)}\n.strip-legend i.z-del{background:var(--del-bg);border-color:var(--del-edge)}\n.sc[data-tip]{cursor:help}\nol.steps{margin:14px 0 0;padding-left:20px;max-width:90ch;font-size:.9rem}\nol.steps li{margin-bottom:6px}\ntable.sites{margin-top:12px;font-size:.84rem}\n.mermaid{margin:0;overflow-x:auto;font-family:var(--mono);font-size:.78rem;color:var(--muted)}\n.dia-svg{overflow-x:auto;text-align:center}\n.dia-svg svg{max-width:100%;height:auto}\n#tip{position:fixed;z-index:60;max-width:340px;background:var(--surface);color:var(--ink);\n  border:1px solid var(--border);border-radius:4px;padding:7px 10px;font-size:.82rem;\n  box-shadow:0 6px 18px rgba(0,0,0,.18);pointer-events:none;display:none;line-height:1.45}\nol.checklist{list-style:none;padding:0;margin:0;max-width:80ch}\nol.checklist li{margin-bottom:8px}\nol.checklist label{display:flex;gap:10px;align-items:flex-start;cursor:pointer}\nol.checklist input{margin-top:5px}\nol.checklist .done{text-decoration:line-through;color:var(--muted)}\nfooter{margin-top:52px;padding-top:16px;border-top:1px solid var(--border);color:var(--muted);\n  font-size:.82rem;max-width:74ch}\n@media (max-width:900px){\n  .layout{grid-template-columns:1fr;padding-inline:16px}\n  aside{position:static;max-height:none;border-bottom:1px solid var(--border)}\n}\n@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}\n</style>'

SCRIPTS = '<script type="module">\nimport mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";\nconst root = document.documentElement;\nconst v = n => getComputedStyle(root).getPropertyValue(n).trim();\nlet gen = 0;\nfunction renderDiagrams(){\n  const my = ++gen;\n  mermaid.initialize({startOnLoad:false, theme:"base", securityLevel:"loose",\n    flowchart:{htmlLabels:true, useMaxWidth:true},\n    themeVariables:{\n      background:v("--surface"), mainBkg:v("--surface2"), primaryColor:v("--surface2"),\n      primaryTextColor:v("--ink"), primaryBorderColor:v("--border"), nodeBorder:v("--border"),\n      lineColor:v("--muted"), textColor:v("--ink"), edgeLabelBackground:v("--surface"),\n      fontFamily:"ui-monospace, SF Mono, Menlo, Consolas, monospace", fontSize:"13px"\n    },\n    themeCSS:".arrowheadPath{fill:"+v("--muted")+";stroke:"+v("--muted")+"} .edgeLabel{color:"+v("--ink")+"}"\n  });\n  document.querySelectorAll("pre.mermaid").forEach(async (pre, i) => {\n    const src = pre.dataset.src || pre.textContent;\n    pre.dataset.src = src;\n    const holder = pre.nextElementSibling && pre.nextElementSibling.classList.contains("dia-svg")\n      ? pre.nextElementSibling\n      : pre.insertAdjacentElement("afterend", Object.assign(document.createElement("div"), {className:"dia-svg"}));\n    try {\n      const {svg} = await mermaid.render("m"+i+"-"+my, src);\n      if (my !== gen) return;\n      holder.innerHTML = svg;\n      pre.style.display = "none";\n    } catch (e) {\n      holder.innerHTML = "";\n      pre.style.display = "";   /* leave the source visible rather than an empty box */\n    }\n  });\n}\nrenderDiagrams();\nmatchMedia("(prefers-color-scheme:dark)").addEventListener("change", renderDiagrams);\nnew MutationObserver(renderDiagrams).observe(root, {attributes:true, attributeFilter:["data-theme"]});\n</script>\n<script>\n/* scrollspy */\nconst links = [...document.querySelectorAll("aside a")];\nconst byId = new Map(links.map(a => [a.getAttribute("href").slice(1), a]));\nconst spy = new IntersectionObserver(es => {\n  es.forEach(e => {\n    const a = byId.get(e.target.id);\n    if (!a) return;\n    if (e.isIntersecting) { links.forEach(x => x.classList.remove("active")); a.classList.add("active"); }\n  });\n}, {rootMargin:"-10% 0px -75% 0px"});\ndocument.querySelectorAll("section[id], article.card[id]").forEach(s => spy.observe(s));\n\n/* tooltip */\nconst tip = document.getElementById("tip");\ndocument.addEventListener("mouseover", e => {\n  const el = e.target.closest("[data-tip]");\n  if (!el) return;\n  tip.textContent = el.getAttribute("data-tip");\n  tip.style.display = "block";\n  const r = tip.getBoundingClientRect();\n  let x = e.clientX + 14, y = e.clientY + 16;\n  if (x + r.width > innerWidth - 12) x = innerWidth - r.width - 12;\n  if (y + r.height > innerHeight - 12) y = e.clientY - r.height - 12;\n  tip.style.left = x + "px"; tip.style.top = y + "px";\n});\ndocument.addEventListener("mouseout", e => {\n  if (e.target.closest("[data-tip]")) tip.style.display = "none";\n});\n\n/* checklist */\ndocument.querySelectorAll("ol.checklist input").forEach(cb => {\n  cb.addEventListener("change", () => cb.nextElementSibling.classList.toggle("done", cb.checked));\n});\n</script>\n'

# ---------------------------------------------------------------------------
# Story content
#
# Rule (skill, "Say what an identifier means"): every invariant, decision,
# risk or requirement number is preceded by its short content; the number is
# only a secondary reference in parentheses or a tooltip.
#
# Prose below may use Unicode glyphs: `build` turns every non-ASCII character
# of the page into a numeric entity (the CSS and the scripts are ASCII), so the
# output stays pure ASCII.
# ---------------------------------------------------------------------------

def numstat(repo, rel):
    out = git(repo, "diff", "--numstat", "%s..%s" % (BASES[repo], HEADS[repo]), "--", rel).split()
    return int(out[0]), int(out[1])


def badge(repo, rel):
    a, d = numstat(repo, rel)
    return "+%d / &#x2212;%d" % (a, d) if d else "+%d" % a


def line_budget():
    """Split every added line of the two diffs, as the skill's awk pass does.

    Test code: a line at or below the file's `mod tests` (and its cfg attribute).
    Markdown docs are counted on their own (they are not carded)."""
    cats = {"logic": 0, "doc": 0, "test": 0, "misc": 0, "md": 0}
    for repo in REPOS:
        for rel in git(repo, "diff", "--name-only", "%s..%s" % (BASES[repo], HEADS[repo])).split():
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
                if rel.endswith(".md"):
                    cats["md"] += 1
                elif limit and n >= limit:
                    cats["test"] += 1
                elif s.startswith(("///", "//!")):
                    cats["doc"] += 1
                elif s == "" or s.startswith("//") or s.startswith("#["):
                    cats["misc"] += 1
                else:
                    cats["logic"] += 1
    return cats


def totals():
    a = d = 0
    for repo in REPOS:
        for ln in git(repo, "diff", "--numstat", "%s..%s" % (BASES[repo], HEADS[repo])).strip().split("\n"):
            x, y, _ = ln.split("\t")
            a, d = a + int(x), d + int(y)
    return a, d


_ADD, _DEL = totals()
_B = line_budget()
assert sum(_B.values()) == _ADD, (_B, _ADD)

STATS = [
    ("story", "6.5", "FR26 support-message intake, classification and the relay-dedupe cache; the radio Support layout"),
    ("repos", "2 + KB", "blockchain #34, radio-lib #4; knowledge base moonblokz-info #72"),
    ("lines", "+%d / &#x2212;%d" % (_ADD, _DEL), "%d of the additions are test code" % _B["test"]),
    ("tests", "393 → 429", "blockchain <code>cargo test --lib</code> (debug); radio-lib 57 → 65 unit (+16 doc, unchanged)"),
    ("clippy", "0 new", "<code>--all-targets -D warnings</code> clean in the blockchain; radio-lib keeps its 7 lints "
                        "that already fail on <code>main</code>, adds none; <code>cargo fmt --check</code> clean in both"),
    ("new unsafe", "0 blocks", "one more field write inside <code>init</code>&#x2019;s existing <code>unsafe</code> block; "
                               "<code>cargo +nightly miri test init_</code>: 6 passed"),
    ("public API", "+3 / radio +1 ~1", "<code>SupportView</code> (+<code>from_bytes</code>), <code>ReceiveSupportOutcome</code>, "
                                       "<code>receive_support</code>; radio-lib <code>support_body</code> added, "
                                       "<code>support_with</code> changed"),
    ("static RAM", "+1544 B", "the dedupe cache: 128 × 12 B entries + 1 B cursor + 8 B salt (<code>size_of</code> 1545 B)"),
    ("production", "dormant", "nothing emits a support until Story 8.5, and no bridge calls the intake yet (AR12)"),
]

BUDGET = [
    ("production logic", _B["logic"], "add"),
    ("doc-comments", _B["doc"], "doc"),
    ("test code", _B["test"], "test"),
    ("comments / blank / attrs", _B["misc"], "misc"),
    ("markdown docs (not carded)", _B["md"], "md"),
]

RULINGS = [
    ("D1 · DEC-229", "The inbound support is a borrowed <code>SupportView</code>; its parser is the format check",
     "<code>SupportView::from_bytes(&amp;[u8]) -&gt; Option&lt;Self&gt;</code> accepts exactly one body (108 B with Schnorr, "
     "92 B with BLS): the radio message&#x2019;s bytes <code>[5..len)</code>, <code>deviation_sequence ‖ supporter ‖ proposer ‖ "
     "hash ‖ signature</code>, integers little-endian. The type byte and the relay sender are outside it, so the verdict cannot "
     "depend on who relayed it. The bridge drops a <code>None</code> exactly like <code>Rejected</code> (the "
     "<code>BlockView</code> precedent). Chosen over a raw <code>&amp;[u8]</code>, which the create-story recommended."),
    ("D2 · DEC-230", "The dedupe key is a digest prefix over everything after the sequence, salted per node",
     "First four bytes (LE) of <code>SHA-256(salt ‖ body[4..])</code>: supporter, proposer, hash and signature. Covering the "
     "proposer stops a forger who copies a support, changes only the proposer and races it ahead to take the real "
     "copy&#x2019;s slot; a CRC would not, since CRC is affine. <b>Amended at the code review:</b> the 8 B secret salt "
     "(<code>derive_subseed(&quot;support-dedupe&quot;)</code> of the construction seed), because an unsalted 4-byte key can be "
     "ground in about 2<sup>32</sup> hashes."),
    ("D3 · DEC-231", "A FIFO ring, not an LRU; insert only on Accepted; never cleared",
     "128 entries of <code>(sequence, key, node)</code>, 12 B each, and a 1 B cursor. A hit does not refresh (a hit already "
     "stops the relay). Rejected messages are not inserted, so garbage cannot evict honest entries for free. A re-entry to "
     "collecting keeps the cache; a restart starts empty (non-durable)."),
    ("D4 · DEC-232 + AR-023", "&#x201C;On the active chain&#x201D; decides which checks run; the signature runs whenever the "
     "key is derivable",
     "On the active chain = Ready, the hash found at <code>p</code> with the active-chain flag, and <code>S_tail ≤ p ≤ "
     "S_head</code> by sequence. Only there: the supporter watermark and the proposer/deviation-form check. The signature "
     "runs for node 0 always, for any registered key on the active chain, and off it for a key branch-independent at the tail "
     "(which in practice is only node 0 or a released seed source). The accepted risk: off the active chain, a support with "
     "a non-derivable key is relayed unverified (AR-023)."),
    ("D5 · DEC-233", "The subgroup gate splits into an evidence half, a subgroup half, and the <code>u</code>-block stop",
     "(iv-a) a RAM walk: an approval block above <code>d</code> on the active chain is its evidence &#x2192; Rejected, at any "
     "depth. (iv-b) the ADR-015 subgroup at <code>p − 1</code>, only while <code>s_head − p &lt; H</code>, with a valid "
     "counter, a configuration and only <code>d</code>&#x2019;s creator above it; otherwise deferred. (iv-c), added in "
     "discussion: a validated block of the originally-top node <code>u</code> beside <code>d</code> stops the relay, since the "
     "deviation can no longer win."),
    ("D6 · DEC-234", "The radio wait pool matches a <code>Support</code> only by full equality",
     "<code>Support</code> has no payload checksum, and the wait pool treated <code>None</code> as a wildcard, so every support "
     "for one sequence merged into the first item and only that one was relayed. Full <code>PartialEq</code> over bytes "
     "<code>[5..len)</code> fixes it; a CRC32C checksum (option a) was rejected: affine, so a forgery could shadow the real "
     "support."),
    ("D7", "Scope: what 6.5 does not build",
     "The FR27 accumulation after <code>Accepted</code> (6.6), evidence validity (6.7), twin-vote intake and radio type "
     "<code>0x0A</code> (6.13), the bridge mapping <code>Accepted</code> &#x2192; <code>NewSupportAdded</code> (AR12). Recorded "
     "in <code>epics.md</code>, not a register row."),
]

KB = [
    "<b>Ratification</b> (branch <code>kb/story-6-5-ratification</code>, PR #72): decision rows DEC-229..234 for D1&#x2013;D6; "
    "amendment notes on DEC-199 (the key and FIFO), DEC-215 (<code>SupportView</code> built in <code>approval.rs</code>), "
    "DEC-187 (the body), DEC-183 (the evidence half is RAM-checkable at intake, and the <code>u</code>-block stop also gates "
    "relay); two risks: off-chain supports relayed unverified (AR-023) and the radio&#x2019;s forgeable AddBlock "
    "<code>(sequence, CRC32C)</code> relay identity (AR-024, open, owner the AR12 bridge / radio).",
    "<b>PRD and architecture</b>: FR26 (i)&#x2013;(v) and its order sentence aligned with the implemented order, FR71&#x2019;s "
    "twin key, the FR-index digest; architecture &#xA7;2.2 (the view is the blockchain&#x2019;s), &#xA7;3.1/&#xA7;3.2, &#xA7;4.2, "
    "&#xA7;7.1 (the 1.5 KB cache and the accepted +3.3 KB flash); operating model &#xA7;3, &#xA7;6, &#xA7;7.6, I-49; radio docs "
    "(the layout built, the wait-pool rule); <code>epics.md</code> notes for 6.6, 6.7, 6.13.",
    "<b>Code-review amendment</b>: DEC-230 gains the per-node secret salt; the production seed must be unpredictable "
    "(architecture decision 2).",
]

OPEN = [
    "<b>Story 6.6</b>: the FR27 accumulation call goes inside <code>receive_support</code> after <code>Accepted</code>, and it "
    "must verify every signature it aggregates itself &#x2014; <code>Accepted</code> does not tell a verified support from a "
    "deferred one (deferred finding). Also the possible liveness dead end of a deep approval-less <code>d</code>.",
    "<b>Story 6.7</b>: evidence validation makes the evidence half&#x2019;s RAM flag exact; no change here.",
    "<b>Story 6.13</b>: twin-vote intake and its radio type <code>0x0A</code> reuse <code>SupportDedupe</code> as is, with a "
    "digest key over the twin&#x2019;s signed fields.",
    "<b>AR12 bridge</b>: <code>support_body()</code> &#x2192; <code>SupportView::from_bytes</code> &#x2192; "
    "<code>receive_support</code>; <code>Accepted</code> &#x2192; <code>NewSupportAdded</code>, <code>Rejected</code> or "
    "<code>None</code> &#x2192; drop; frame outbound supports with <code>support_with</code>; feed an unpredictable seed. Also "
    "owns the forgeable AddBlock relay identity (AR-024).",
    "<b>Story 8.5</b>: the grace seam that keeps 6.4&#x2019;s emission off; until then no node emits a support.",
    "<b>Simulator (AR-007 / AR-023)</b>: about 79 supports per round against a 5 / 10 / 20-item wait pool; junk supports now "
    "take one wait-pool item each and can displace block relays (deferred finding).",
    "<b>Known gaps recorded</b>: (iv-c) case (d) cannot derive <code>u</code> when the deviation is not held and the active block "
    "at <code>p</code> is <code>u</code>&#x2019;s own; case (c) can stop a support for a competing fork; 6.4&#x2019;s emission "
    "stop still counts unverified <code>u</code>-blocks.",
    "<b>Merge order</b>: none forced &#x2014; radio-lib #4 and blockchain #34 are independent (the blockchain does not depend on "
    "radio-lib); knowledge base #72.",
]


# ---------------------------------------------------------------------------
# Figure helpers
# ---------------------------------------------------------------------------

def _c(num, small="", cls="", tip="", role=""):
    t = (' data-tip="%s"' % tip) if tip else ""
    r = ('<em class="role">%s</em>' % role) if role else ""
    s = ("<small>%s</small>" % small) if small else ""
    return '<div class="sc %s"%s>%s%s%s</div>' % (cls, t, num, s, r)


_E = '<div class="sc z-empty"></div>'


def _strip(cells, n, forks=False):
    return ('<div class="strip%s" style="grid-template-columns:repeat(%d,minmax(58px,1fr));min-width:%dpx">%s</div>'
            % (" forks" if forks else "", n, n * 64, "".join(cells)))


def _h(text):
    return '<div class="strip-h">%s</div>' % text


def _box(title, body, tip, cls=""):
    return '<div class="pb %s" data-tip="%s"><b>%s</b>%s</div>' % (cls, tip, title, body)


_SUPPORT_BASE = [
    _c("0", "node 0", "z-win", "Genesis block #0 by node 0."),
    _c("1", "node 0", "z-win", "Genesis block #1 by node 0: the chain configuration (W = 16, so H = 7)."),
    _c("2", "node 0", "z-win", "a2 by node 0: registers nodes 1 to 5 (so max_known_node_id = 5, and nodes 1..5 are seeded here)."),
    _c("3", "node 1", "z-win", "a3 by node 1."),
    _c("4", "node 4", "z-win", "a4 by node 4."),
    _c("5", "node 3", "z-win", "a5 by node 3. p - 1: node 1 tops the creator order here, so u = 1. "
                               "A at #5 = {0, 1, 3, 4}; node 2 is registered but never creates.", "p &#x2212; 1"),
]

# ---------------------------------------------------------------------------
# The essence, figure 1: the end-to-end flow of one support
# ---------------------------------------------------------------------------

def _ev(kind, story, text, tip):
    """kind: here (built in 6.5), later (another story, muted), quiet (an outcome)."""
    return ('<div class="ev %s" data-tip="%s"><span class="evs">%s</span>%s</div>' % (kind, tip, story, text))


_LANES = [
    ("prop", "<b>node 4</b> = proposer<small>creates the deviation <code>x</code> at 6</small>"),
    ("sup", "<b>nodes 3 and 0</b><small><code>A′ = {0, 3}</code>, <code>m = 2</code>: both sign</small>"),
    ("br", "<b>the bridge</b><small>radio ↔ blockchain glue (AR12)</small>"),
    ("radio", "<b>radio layer</b><small>moonblokz-radio-lib, every hop</small>"),
    ("rx", "<b>node 2</b><small>a relaying node; holds <code>x</code> on its active chain</small>"),
]
_STEPS = ["1 · deviation", "2 · endorse", "3 · frame", "4 · relay queue", "5 · intake", "6 · relay decision",
          "7 · accumulate"]
_HERE_STEPS = (3, 4, 5)
_S = "Story 6.5"
_CELLS = {
    ("prop", 1): [_ev("later", "Story 8.3 / 8.5", "creates <code>x</code> at 6 on #5, <code>first_voted_node = 1</code>",
                      "The deviating block: created by node 4 although node 1 (u) tops the order at #5. Block creation is "
                      "Epic 8's; the tests build it with the deviation_after fixture.")],
    ("sup", 2): [_ev("later", "Story 6.4", "<code>evaluate_support</code> &#x2192; <code>SupportMessage</code> "
                                           "<code>(3, 4, 6, h, sig)</code>, 108 B",
                     "FR12 emission at the end of receive_block: node 3 is in A' = {0, 3} and among the m = 2 smallest "
                     "node values, so it signs MBSUP || 4 || 6 || h. Node 0 signs too."),
                 _ev("here", _S, "its own support&#x2019;s key goes into its dedupe cache",
                     "evaluate_support now inserts (6, key, 3) into SupportDedupe, keyed through support_body_tail exactly "
                     "as a received copy would be, so a neighbour's echo is not relayed back "
                     "(a_nodes_own_support_is_not_relayed_back).")],
    ("br", 3): [_ev("later", "AR12", "frames it: <code>support_with(sender, 6, 3, 4, &amp;h, &amp;sig)</code>",
                    "The bridge does not exist yet (moonblokz-node's core 1 is an empty loop). It will turn the outbound "
                    "SupportMessage into the radio message.")],
    ("radio", 3): [_ev("here", _S + " · radio-lib", "Support layout <code>0x09 ‖ sender ‖ 6 ‖ 3 ‖ 4 ‖ h ‖ sig</code> = 113 B",
                       "RadioMessage::support_with builds the DEC-187 layout: type, relay sender (rewritten per hop), "
                       "deviation sequence, supporter, proposer, 32-byte hash, signature (64 B Schnorr / 48 B BLS). A "
                       "signature that would exceed one 215-byte packet is refused with MessageSizeOverflow.")],
    ("radio", 4): [_ev("here", _S + " · radio-lib", "the wait pool keeps node 3&#x2019;s and node 0&#x2019;s supports for 6 as "
                                                    "<b>two</b> items; a copy via another relay updates its own item",
                       "WaitPool::update_message matches a Support only by full equality (PartialEq over bytes [5..len), "
                       "which ignores the relay sender). Before, the missing checksum acted as a wildcard and every support "
                       "for sequence 6 merged into the first item, so only one was relayed (D6).")],
    ("rx", 5): [_ev("here", _S, "<code>support_body()</code> = bytes <code>[5..113)</code> &#x2192; "
                                "<code>SupportView::from_bytes</code> (108 B) &#x2192; <code>receive_support</code>: not cached, "
                                "on the active chain, every check holds &#x2192; <b>Accepted</b>, key cached",
                    "Figure 2 walks every check on this exact fixture. Accepted inserts (6, key, 3) into the FIFO; the only "
                    "state intake ever changes."),
                _ev("quiet", _S, "the same support again, from any relay &#x2192; <b>Rejected</b> (cache hit)",
                    "The relay sender is not in the body, so a copy from a different neighbour has the same key: "
                    "already relayed, not relayed again (FR26 (v)).")],
    ("br", 6): [_ev("later", "AR12", "<code>Accepted</code> &#x2192; <code>NewSupportAdded</code> (queued for relay); "
                                     "<code>Rejected</code> or a <code>None</code> view &#x2192; dropped",
                    "The mapping is documented on ReceiveSupportOutcome; building it is the bridge's.")],
    ("prop", 7): [_ev("later", "Story 6.6", "its own <code>receive_support</code> accepts, then accumulates "
                                            "<code>r_eff = 2</code> supports (0 and 3) &#x2192; evidence",
                      "The proposer classifies like any node; the FR27 accumulation call goes inside receive_support after "
                      "Accepted, and must verify each signature itself (Accepted may be a deferred verdict).")],
}


def _swimlane():
    head = '<div class="sl-h"></div>' + "".join(
        '<div class="sl-h%s">%s%s</div>' % ((" here", s, " · 6.5") if i + 1 in _HERE_STEPS else ("", s, ""))
        for i, s in enumerate(_STEPS))
    rows = []
    for key, label in _LANES:
        rows.append('<div class="sl-l">%s</div>' % label)
        for step in range(1, len(_STEPS) + 1):
            rows.append('<div class="sl-c">%s</div>' % "".join(_CELLS.get((key, step), [])))
    return '<div class="sl">%s%s</div>' % (head, "".join(rows))


E_FLOW = "HTML:" + '<div class="strip-wrap">' + (
    '<div class="strip-legend"><span class="lg"><i class="ev-here"></i>built in Story 6.5</span>'
    '<span class="lg"><i class="ev-later"></i>another story or the bridge (number on the box)</span>'
    '<span class="lg"><i class="ev-quiet"></i>an outcome of the 6.5 code</span></div>'
) + _swimlane() + "</div>" + (
    '<p class="prodnote"><b>Wired but dormant.</b> In production no node emits a support yet (6.4&#x2019;s grace seam, '
    '<code>grace_admits</code>, returns <code>false</code> until Story 8.5), and no bridge calls <code>receive_support</code> '
    '(AR12; <code>moonblokz-node</code>&#x2019;s core 1 is an empty loop). Today the intake runs only in the tests and in '
    'the footprint probe.</p>')

# ---------------------------------------------------------------------------
# The essence, figure 2: the check pipeline on on_chain_receiver()
#
# Values printed by a temporary test in moonblokz-blockchain (removed): node 2's
# salt (seed 0) and dedupe keys; the per-check verdicts of each message of
# `support_intake_is_replay_deterministic`'s stream, from the crate's own
# on_chain_support_holds / active_above / header_at / creator_block_at /
# in_subgroup_at / off_chain_u_block_stops / support_signature_holds, before
# each receive_support call; and the node values of the seed (6, 0, 4).
# ---------------------------------------------------------------------------

_XHASH = "9df0ab92&#x2026;"

_FACTS = [
    ("on the active chain", "<code>x</code> at 6: held, flagged, 0 ≤ 6 ≤ 6",
     "blocks.find(6, h) gives x's slot, it carries the active-chain flag, and the window by sequence is [0, 6]."),
    ("watermark", "<code>max_known_node_id</code> = 5",
     "Node ids are contiguous: a supporter in A at #5 has an id of at most 5. Not public_key_of: a pre-seed node has no key."),
    ("<code>x</code>&#x2019;s header", "creator 4, <code>first_voted_node</code> 1",
     "One read (header_at). Proposer 4 = creator 4; deviation form because 4 != 1; and u = 1 for the u-block stop and A'."),
    ("<code>A</code> at #5 &#x2192; <code>A′</code>", "{0, 1, 3, 4} &#x2192; {0, 3}",
     "The active-set counter, corrected to p - 1 (nothing to correct: x is the head). A' drops proposer 4 and u = 1."),
    ("<code>r_eff</code>, <code>m</code>", "min(40, ⌊2/2⌋ + 1) = 2; min(3, 2) = 2",
     "subgroup_size with required_support 40 (the default); both members of A' sign."),
    ("node values (seed 6, 0, 4)", "0: <code>617b1e1c</code> · 3: <code>83924ffa</code>",
     "node_value(seed, n) high words; seed = H(MBSEED || 6 || 0 || 4) = 2ff47202...a67c6cc5. Both rank inside m = 2. "
     "The other nodes' values (1: 03035999, 2: 6b11c1dc, 4: 0e753c4c, 5: 7e75f3a9) never count: they are not in A'."),
    ("dedupe salt", "seed 0 &#x2192; <code>6ff69ff41cadc420</code>",
     "Prng::new(0).derive_subseed(b&quot;support-dedupe&quot;): every test fixture builds its nodes with seed 0."),
]

_COLS = [
    ("(v) dedupe", "RAM", "Linear scan of 128 entries for (sequence, key, supporter). The key is the salted digest prefix."),
    ("on the active chain?", "RAM", "Ready, find(p, hash) flagged active, S_tail ≤ p ≤ S_head by sequence."),
    ("watermark", "RAM", "supporter ≤ max_known_node_id, on the active chain only."),
    ("(iv-a) evidence", "RAM", "No approval block (payload type 4) above d on the active chain: a flag walk, no reads."),
    ("(iii) proposer, form", "1 read", "d's header: proposer == creator(d), and creator(d) != first_voted_node(d)."),
    ("(iv-c) <code>u</code>-block", "RAM scan", "No validated block of u beside d: parent_ref scan, a read per candidate."),
    ("(iv-b) subgroup", "≤ 2H reads", "Supporter in A' at p - 1 and among the m smallest node values (ADR-015)."),
    ("(ii) signature", "~1.9 s", "Multi-signature over MBSUP || proposer || p || hash, when the key is derivable."),
]

P, F, D, S, N = "pass", "fail", "defer", "skip", "nr"


def _v(kind, text, tip=""):
    return (kind, text, tip)


_NR = _v(N, "·", "Not reached: an earlier check decided.")
_OFF = _v(S, "off", "Not on the active chain: this check is not run (D4).")
_ON = [_v(P, "miss"), _v(P, "yes"), _v(P, "≤ 5"), _v(P, "clean"), _v(P, "4 = 4, 4 ≠ 1"), _v(P, "none")]

_STREAM = [
    ("1", "<code>support_by(3, 4, 6, h)</code>", "e25ab476",
     _ON[:2] + [_v(P, "3 ≤ 5")] + _ON[3:] + [_v(P, "member", "Node 3 is in A' = {0, 3}, rank 2 of m = 2."),
                                             _v(P, "valid", "Node 3's registered key (on the active chain).")],
     ("acc", "Accepted &#x2192; slot 0")),
    ("2", "the same message again", "e25ab476",
     [_v(F, "HIT", "(6, e25ab476, 3) is in slot 0: already relayed.")] + [_NR] * 7, ("rej", "Rejected at (v)")),
    ("3", "<code>forged(support_by(0, 4, 6, h))</code>", "87be0518",
     _ON[:2] + [_v(P, "0 ≤ 5")] + _ON[3:] + [_v(P, "member", "Node 0 is in A', rank 1."),
                                             _v(F, "INVALID", "Node 0's key is the trust anchor, always derivable; the "
                                                              "flipped signature byte fails verification.")],
     ("rej", "Rejected at (ii)")),
    ("4", "<code>support_by(2, 4, 6, h)</code>", "f4f60004",
     _ON[:2] + [_v(P, "2 ≤ 5")] + _ON[3:] + [_v(F, "not in A", "Node 2 created nothing in [0, 5]: not in A at #5, so "
                                                                "in_subgroup_at returns Some(false)."), _NR],
     ("rej", "Rejected at (iv-b)")),
    ("5", "<code>support_by(0, 4, 6, h)</code>", "7c529948",
     _ON[:2] + [_v(P, "0 ≤ 5")] + _ON[3:] + [_v(P, "member"), _v(P, "valid", "Verified against node_zero_public_key.")],
     ("acc", "Accepted &#x2192; slot 1")),
    ("6", "<code>forged(support_by(3, 4, 7, [5; 32]))</code>", "49d16075",
     [_v(P, "miss"), _v(S, "no", "The hash at 7 is not held: not on the active chain.")] + [_OFF] * 3 +
     [_v(D, "defer", "Case (d): the hash is not held and there is no active block at 7, so u cannot be derived.")] +
     [_OFF] + [_v(D, "defer", "Node 3's key is not derivable off the active chain: seeded at #2, above the tail #0, so not "
                              "branch-independent at the tail (D4's narrow reach).")],
     ("acc", "Accepted, unverified (AR-023) &#x2192; slot 2")),
    ("7", "<code>support_by(9, 4, 6, h)</code>", "beb8e813",
     [_v(P, "miss"), _v(P, "yes"), _v(F, "9 > 5", "Above the watermark: no id above 5 can be in A at #5.")] + [_NR] * 5,
     ("rej", "Rejected at the watermark")),
    ("8", "row 1 again, after 128 deferred junk supports", "e25ab476",
     [_v(P, "miss", "Evicted: 128 newer inserts went round the FIFO (worked example c).")] + _ON[1:2] +
     [_v(P, "3 ≤ 5")] + _ON[3:] + [_v(P, "member"), _v(P, "valid")], ("acc", "Accepted again")),
]


def _stream_table():
    head = "".join('<th data-tip="%s">%s<span class="cost">%s</span></th>' % (tip, name, cost) for name, cost, tip in _COLS)
    rows = []
    for n, msg, key, cells, (oc, otext) in _STREAM:
        tds = "".join('<td class="v %s"%s>%s</td>' % (k, (' data-tip="%s"' % t) if t else "", x) for k, x, t in cells)
        rows.append('<tr><td class="num">%s</td><td>%s</td><td class="mono">%s</td>%s<td class="oc %s">%s</td></tr>'
                    % (n, msg, key, tds, oc, otext))
    return ('<div class="scroll"><table class="stream"><thead><tr><th>#</th><th>message</th><th>key at node 2</th>%s'
            '<th>outcome</th></tr></thead><tbody>%s</tbody></table></div>' % (head, "".join(rows)))


E_PIPE = "HTML:" + '<div class="strip-wrap">' + (
    '<div class="strip-legend"><span class="lg"><i class="z-win"></i>active window [0, 6]</span>'
    '<span class="lg"><i class="z-new"></i><code>x</code> = <code>d</code>, node 4&#x2019;s deviation, the head</span></div>'
) + _h("Node 2&#x2019;s chain in <code>on_chain_receiver()</code> (the 6.4 <code>support_chain</code>, <code>W = 16</code>, "
       "<code>H = 7</code>), hash <code>h</code> = " + _XHASH) + _strip(_SUPPORT_BASE + [
    _c("6", "node 4", "z-new", "x: node 4's deviation at p = 6, first_voted_node = 1 = u. Node 2 admitted it as the head, so "
                               "a support for (6, h) is on the active chain here.", "x = d")], 7) + "</div>" + (
    '<div class="facts">%s</div>' % "".join(_box(t, "<span>%s</span>" % b, tip) for t, b, tip in _FACTS)
) + _stream_table() + (
    '<p class="nv-note">Columns run in code order, left to right; the first failing check decides and the rest are not '
    'reached (<b>·</b>). <b>defer</b> = not evaluable here, so it counts as a pass; <b>off</b> = not run off the active '
    'chain. Rows 1&#x2013;7 are the stream of <code>support_intake_is_replay_deterministic</code>, whose expected array is '
    '[Accepted, Rejected, Rejected, Rejected, Accepted, Accepted, Rejected]; row 8 is its after-eviction assertion. The test '
    'feeds the stream to two independently built nodes and requires identical outcomes.</p>')

ESSENCE = [
    ("e-flow", "One support, end to end, and what Story 6.5 builds", E_FLOW,
     "The <code>support_chain</code> fixture: chain #0..#5, node 4&#x2019;s deviation <code>x</code> at 6, <code>u</code> = "
     "node 1, <code>A′ = {0, 3}</code>. Story 6.5 is the transport-facing middle: the radio layout and the wait-pool match "
     "(steps 3&#x2013;4) and the intake that decides whether a node relays (step 5). Hover a box for the function behind it."),
    ("e-pipe", "The core mechanism: every check, on a real fixture", E_PIPE,
     "<code>receive_support</code> on node 2 (registered, never a creator), which holds <code>x</code> on its active chain. "
     "Every number is computed by the crate&#x2019;s own functions; the keys are node 2&#x2019;s (salt from seed 0). Hover a "
     "header for what the check reads, a cell for why it passed or failed."),
]


# ---------------------------------------------------------------------------
# Worked examples (lower on the page)
# ---------------------------------------------------------------------------

_LONG_CREATOR = {0: 0, 1: 0, 2: 0, 3: 1, 4: 4, 5: 3, 6: 2, 7: 5, 8: 0, 9: 3, 10: 0, 11: 3}


def _z_long(s):
    return "z-rel" if s <= 2 else ("z-hor" if s == 3 else "z-win")


D_CLASSIFY = "HTML:" + '<div class="strip-wrap">' + (
    '<div class="strip-legend"><span class="lg"><i class="z-rel"></i>released</span>'
    '<span class="lg"><i class="z-hor"></i>verification horizon (flagged, below the tail)</span>'
    '<span class="lg"><i class="z-win"></i>window <code>[S_tail, S_head]</code></span>'
    '<span class="lg"><i class="z-new"></i>the supported deviation, on the active chain</span>'
    '<span class="lg"><i class="z-dev"></i>another proposer&#x2019;s active deviation</span>'
    '<span class="lg"><i class="z-side"></i>the supported deviation, a side block</span></div>'
) + "".join([
    _h("1. On the active chain &#x2014; node 2 in <code>on_chain_receiver()</code>: every check runs (figure 2)"),
    _strip(_SUPPORT_BASE + [_c("6", "node 4", "z-new", "x at 6: held, flagged, inside [0, 6]. Watermark, (iv-a), (iii), "
                                                       "(iv-c) case (a), (iv-b) and (ii) with any registered key.", "on chain")], 7),
    _h("2. Held off the active chain &#x2014; 6.4&#x2019;s shape (b): node 5&#x2019;s <code>d</code> is active, node 2&#x2019;s "
       "<code>x</code> a side block (<code>a_support_for_a_side_block_defers_the_active_chain_checks</code>)"),
    _strip(_SUPPORT_BASE + [_c("6", "node 5", "z-dev", "d: node 5's deviation, the heavier block, active.", "d")], 7),
    _strip([_E] * 6 + [_c("6&#x2032;", "node 2", "z-side", "x: held, but not flagged active. Supports by node 3, by the "
                                                            "proposer node 2 itself, and naming proposer 9 are all Accepted: "
                                                            "(iii), (iv-a), (iv-b) are deferred; (iv-c) runs as case (b); "
                                                            "node 3's key is not derivable here.", "x")], 7, forks=True),
    _h("3. Below the tail &#x2014; <code>long_support_chain</code> (<code>W = 8</code>, <code>H = 1</code>, window [4, 11]): "
       "<code>a3</code> keeps the active flag but is not &#x201C;on the active chain&#x201D; "
       "(<code>a_support_below_the_tail_is_deferred</code>)"),
    _strip([_c(str(s), "node %d" % _LONG_CREATOR[s], _z_long(s),
               "a3 by node 1: in the horizon, still flagged is_on_active_chain, but below S_tail = 4. A support naming the "
               "wrong proposer 9 is Accepted: the window test is by sequence, never by the flag (negative check N5)."
               if s == 3 else "", {3: "flag, &lt; tail", 4: "tail", 11: "head"}.get(s, ""))
            for s in range(12)], 12),
]) + "</div>" + (
    '<div class="scroll"><table class="sites"><thead><tr><th>Check</th><th>Collecting</th>'
    '<th>Ready, on the active chain</th><th>Ready, not on the active chain</th></tr></thead><tbody>'
    '<tr><td>(v) dedupe</td><td class="ok">yes</td><td class="ok">yes</td><td class="ok">yes</td></tr>'
    '<tr><td>watermark <code>id ≤ max_known_node_id</code></td><td class="dim">&#x2014;</td><td class="ok">yes</td>'
    '<td class="dim">&#x2014;</td></tr>'
    '<tr><td>(iv-a) evidence above <code>d</code></td><td class="dim">&#x2014;</td><td class="ok">yes, any depth</td>'
    '<td class="dim">&#x2014;</td></tr>'
    '<tr><td>(iii) proposer = creator(<code>d</code>), deviation form</td><td class="dim">&#x2014;</td>'
    '<td class="ok">yes (a failed read defers)</td><td class="dim">deferred</td></tr>'
    '<tr><td>(iv-c) <code>u</code>-block stop</td><td class="dim">&#x2014;</td><td class="ok">case (a)</td>'
    '<td class="ok">cases (b), (c); (d) deferred</td></tr>'
    '<tr><td>(iv-b) subgroup at <code>p − 1</code></td><td class="dim">&#x2014;</td><td class="ok">if <code>s_head − p &lt; H</code>, '
    'a valid counter, a configuration and only <code>d</code>&#x2019;s creator above; else deferred</td>'
    '<td class="dim">deferred</td></tr>'
    '<tr><td>(ii) signature, if the key is derivable</td><td class="ok">node 0 only</td><td class="ok">node 0, any registered key</td>'
    '<td class="ok">node 0, or a key branch-independent at the tail</td></tr>'
    '</tbody></table></div>')

D_UBLOCK = "HTML:" + '<div class="strip-wrap">' + (
    _h("Case (a) as tested: a verified block by <code>u</code> (node 1) beside the active <code>x</code> at 6 "
       "(<code>a_verified_u_block_beside_an_on_chain_deviation_stops_the_relay</code>)")
    + _strip(_SUPPORT_BASE + [_c("6", "node 4", "z-new", "x, still the active head: it outweighs u's light block.", "x = d")], 7)
    + _strip([_E] * 6 + [_c("6&#x2032;", "node 1", "z-oth", "u's own normal-form block on #5, signature-verified at Tier 1: "
                                                            "node 0's support was Accepted before it arrived, node 3's is "
                                                            "Rejected after.", "u-block")], 7, forks=True)
) + "</div>" + (
    '<div class="scroll"><table class="sites"><thead><tr><th>Case</th><th>When</th><th><code>u</code> and <code>p − 1</code> '
    'from</th><th>Pinned by</th></tr></thead><tbody>'
    '<tr><td>(a)</td><td><code>d</code> on the active chain</td><td><code>d</code>&#x2019;s validated header; '
    '<code>d.parent_ref</code></td><td><code>a_verified_u_block_beside_an_on_chain_deviation_stops_the_relay</code> (Rejected); '
    '<code>an_unverified_u_block_stops_emission_but_not_relay</code> (an unverified one: Accepted)</td></tr>'
    '<tr><td>(b)</td><td>the hash is held off the active chain, on the active block at <code>p − 1</code></td>'
    '<td>its own header (Tier 2 only: a forged one can stop only its own creator&#x2019;s supports); its parent</td>'
    '<td><code>a_u_block_stops_the_relay_for_a_held_side_deviation</code>; '
    '<code>an_active_u_block_stops_the_relay_for_a_held_deviation</code> (the active-flag arm)</td></tr>'
    '<tr><td>(c)</td><td>the hash is not held; the active block at <code>p</code> is an approval-less deviation</td>'
    '<td>that block&#x2019;s validated header; its parent</td><td><code>a_u_block_stops_the_relay_for_an_unheld_deviation</code></td></tr>'
    '<tr><td>(d)</td><td>the hash is not held; the active block at <code>p</code> is in normal form, or absent</td>'
    '<td class="no">not derivable: deferred (a known gap)</td>'
    '<td><code>the_u_block_stop_is_not_evaluable_without_a_deviation_header</code></td></tr>'
    '</tbody></table></div>'
    '<ol class="steps"><li><b>Validated only</b> (intake passes <code>validated_only = true</code>): a sibling counts when it is '
    'on the active chain or signature-verified. Stopping relay is the liveness side, so a planted unverified <code>u</code>-block '
    'must not silence a deviation. 6.4&#x2019;s emission passes <code>false</code> and keeps its stricter &#x201C;any held '
    'block&#x201D; rule (negative checks N13, N15).</li>'
    '<li><b>Local I/O never rejects:</b> an unreadable sibling is skipped (<code>a_failed_read_of_a_sibling_does_not_stop_the_relay</code>, '
    'which also asserts the read was attempted), and an unresolved <code>NONE_REF</code> parent returns <code>None</code> instead '
    'of matching every root (<code>the_sibling_scan_defers_on_an_unresolved_parent</code>, a review patch).</li></ol>')


def _slot(cls, top, sub="", tip=""):
    t = (' data-tip="%s"' % tip) if tip else ""
    return '<div class="rs %s"%s>%s<small>%s</small></div>' % (cls, t, top, sub or "&#xA0;")


def _ring(cells, cursor):
    idx = ["0", "1", "2", "3", "4", "&#x2026;", "125", "126", "127"]
    head = "".join('<div%s>%s</div>' % (' class="cur"' if i == cursor else "", "slot " + x if x != "&#x2026;" else x)
                   for i, x in enumerate(idx))
    return '<div class="ring9 ringidx">%s</div><div class="ring9">%s</div>' % (head, "".join(cells))


_EMPTY = _slot("r-empty", "FF&#x2026;", "empty", "All twelve bytes 0xFF: only the junk triple (u32::MAX, 0xFFFFFFFF, u32::MAX) "
                                                  "could match it.")
_GAP = _slot("r-gap", "&#x2026;", "", "")

D_DEDUPE = "HTML:" + (
    '<div class="strip-h">The key of row 1&#x2019;s support at node 2 (<code>SupportDedupe::key</code>)</div>'
    '<div class="pipe-row">'
    + _box("salt", "<span>6ff69ff41cadc420</span><small>8 B, from the construction seed 0</small>",
           "derive_subseed(b&quot;support-dedupe&quot;) = seed XOR FNV-1a(&quot;support-dedupe&quot;). FNV-1a of the label is "
           "0x6ff69ff41cadc420, so with seed 0 the salt is the constant itself.", "pbnew")
    + '<div class="pa">‖</div>'
    + _box("body[4..]", "<span>3 ‖ 4 ‖ h ‖ sig</span><small>104 B: supporter, proposer, hash, signature</small>",
           "SupportView::tail(): everything after deviation_sequence. The sequence lives in the entry instead.")
    + '<div class="pa">&#x2192;</div>'
    + _box("SHA-256", "<span>112 B preimage</span><small>calculate_hash, already linked</small>",
           "The preimage buffer lives in the intake frame (304 B); calculate_hash 400 B + compress 304 B + digest 72 B of stack.")
    + '<div class="pa">&#x2192;</div>'
    + _box("key", "<span>e25ab476</span><small>first four bytes, LE</small>", "NonConflictRing::key_of, reused.", "pbnew")
    + '<div class="pa">&#x2192;</div>'
    + _box("entry", "<span>(6, e25ab476, 3)</span><small>sequence ‖ key ‖ node, 12 B</small>",
           "Packed little-endian; 128 entries = 1536 B.", "pbnew")
    + '</div>'
    '<div class="scroll"><table class="sites"><thead><tr><th>Same bytes, two nodes</th><th>node with seed 0 (every fixture)</th>'
    '<th>a node with seed 1</th></tr></thead><tbody>'
    '<tr><td>salt</td><td class="mono">6ff69ff41cadc420</td><td class="mono">6ff69ff41cadc421</td></tr>'
    '<tr><td>key of <code>support_by(3, 4, 6, h)</code></td><td class="mono">e25ab476</td><td class="mono">6c9bc227</td></tr>'
    '<tr><td>key of the same with proposer 4 &#x2192; 5</td><td class="mono">2195e894</td><td class="mono">6c761112</td></tr>'
    '</tbody></table></div>'
    '<p class="nv-note">Why the salt (code-review decision 1c): unsalted, anyone could grind about 2<sup>32</sup> SHA-256 calls '
    '(under a second on a GPU) for a junk body with a seen support&#x2019;s <code>(sequence, key, supporter)</code>; a node that '
    'accepts the junk unverified (off the active chain) would then drop the real copy as a duplicate. With a secret per-node salt '
    'the keys differ per node (above) and cannot be computed. Note the salt is the seed XOR a public constant, so it is exactly '
    'as secret as the seed.</p>'
    + _h("1. After rows 1&#x2013;7 of figure 2: three inserts (rows 1, 5, 6), the cursor at slot 3")
    + _ring([_slot("r-live", "6 · e25ab476", "node 3", "Row 1."), _slot("r-live", "6 · 7c529948", "node 0", "Row 5."),
             _slot("r-live", "7 · 49d16075", "node 3", "Row 6: the deferred, unverified support (AR-023)."),
             _EMPTY, _EMPTY, _GAP, _EMPTY, _EMPTY, _EMPTY], 3)
    + _h("2. After 128 deferred junk supports (supporters 1000..1127 at 7): slots 3..127 take 1000..1124, the cursor wraps, "
         "slots 0..2 take 1125..1127 &#x2014; the stream&#x2019;s entries are gone, the cursor is back at 3")
    + _ring([_slot("r-new", "junk 1125", "", "Overwrote row 1's entry: FIFO, the oldest insertion goes first."),
             _slot("r-new", "junk 1126"), _slot("r-new", "junk 1127"), _slot("r-new", "junk 1000"),
             _slot("r-new", "junk 1001"), _GAP, _slot("r-new", "junk 1122"), _slot("r-new", "junk 1123"),
             _slot("r-new", "junk 1124")], 3)
    + _h("3. Row 8: row 1&#x2019;s support again &#x2014; no hit, every check passes, Accepted into slot 3; the cursor moves to 4")
    + _ring([_slot("r-new", "junk 1125"), _slot("r-new", "junk 1126"), _slot("r-new", "junk 1127"),
             _slot("r-reuse", "6 · e25ab476", "node 3", "Re-inserted: at most one duplicate relay per eviction, which FR26 "
                                                        "accepts."),
             _slot("r-new", "junk 1001"), _GAP, _slot("r-new", "junk 1122"), _slot("r-new", "junk 1123"),
             _slot("r-new", "junk 1124")], 4)
    + '<ol class="steps"><li>A hit never refreshes (row 2 left slot 0 where it was), and a Rejected message is never inserted '
      '(rows 2, 3, 4, 7): garbage cannot buy a slot without passing every applicable check.</li>'
      '<li>The junk is accepted because a Ready node holds no block at 7 and supporters 1000+ have no derivable key: exactly the '
      'accepted risk AR-023. Each one costs one relay per node and evicts at most one honest entry.</li></ol>')

D_WAITPOOL = "HTML:" + (
    '<div class="wp"><div class="wp-col"><div class="strip-h">Before (<code>main</code>): matched by '
    '<code>(type, sequence, checksum)</code>, and a <code>Support</code> has no checksum</div>'
    '<div class="wpi" data-tip="The first support for 110 is queued normally.">item 1 · Support · seq 110 · supporter 3</div>'
    '<div class="wpi gone" data-tip="payload_checksum() is None for Support and update_message treats None as a wildcard: '
    'this second support matches item 1 by (type, sequence) alone, only updates item 1\'s connection scores, and is never '
    'queued or relayed.">supporter 4&#x2019;s support &#x2192; merged into item 1</div>'
    '<p class="nv-note">One round is about 79 supports at the same <code>p</code> (AR-007): every node would relay only the '
    'first. The test <code>supports_from_different_supporters_for_one_sequence_are_pooled_apart</code> was written first and '
    'was red on <code>main</code>.</p></div>'
    '<div class="wp-col"><div class="strip-h">After: a <code>Support</code> matches only an identical message</div>'
    '<div class="wpi ok" data-tip="Item 1, unchanged.">item 1 · Support · seq 110 · supporter 3</div>'
    '<div class="wpi ok" data-tip="item.message == *message fails (bytes 9..13 differ), so add_or_update_message creates a new '
    'item.">item 2 · Support · seq 110 · supporter 4</div>'
    '<div class="wpi upd" data-tip="PartialEq compares bytes [5..len) and ignores the relay sender [1..5): the copy of '
    'supporter 3\'s support relayed by node 6 updates item 1 (its connection to the sender becomes 30), as the test '
    'an_identical_support_from_another_relay_updates_its_item asserts.">the same supporter-3 support via relay 6 &#x2192; '
    'updates item 1</div>'
    '<p class="nv-note">The scoring call on the receive path (<code>process_received_message</code>) now passes the message '
    'too, so it credits the matching item rather than the first with the same sequence '
    '(<code>a_support_update_credits_the_matching_item</code>). The packet path passes <code>None</code>: a '
    '<code>Support</code> is single-packet and never reaches it.</p></div></div>'
    '<p class="nv-note">The fixture of the radio-lib tests: <code>support_with(sender 5, 110, supporter, 9, &amp;[0x11; 32], '
    '&amp;[0x22; 64])</code>, a 4-item pool. No <code>Support</code> checksum was added: CRC32C is affine, so a forgery '
    'could be made to collide and shadow the real support in the pool (the rejected option of D6).</p>')

DIAGRAMS = [
    ("x-classify", "a. On the active chain or not: which checks run", D_CLASSIFY,
     "Three receivers from the tests. &#x201C;On the active chain&#x201D; is a receiver-side test (D4): held, flagged, and "
     "inside the window <b>by sequence</b>. Everything the table marks deferred counts as a pass, so a support that is not on "
     "the receiver&#x2019;s active chain is relayed unless node 0&#x2019;s or a tail-seeded key proves it forged, or the "
     "<code>u</code>-block stop applies."),
    ("x-ublock", "b. The u-block stop (iv-c): where u comes from, and what may stop a relay", D_UBLOCK,
     "Once a node holds the originally-top node <code>u</code>&#x2019;s own block at <code>p</code>, the deviation cannot win "
     "(supporters stop, the proposer discards), so relaying more supports is wasted airtime. <code>u</code> is always read from "
     "a header that cannot be forged to someone else&#x2019;s harm. The scan is one helper, <code>creator_block_at</code>, shared "
     "with 6.4&#x2019;s emission stop."),
    ("x-dedupe", "c. The relay-dedupe cache: salted key, FIFO ring, eviction", D_DEDUPE,
     "Real values from the temporary test: node 2&#x2019;s salt and keys, and the cache through the replay stream of figure 2 "
     "(the junk keys were not printed; the junk is the test&#x2019;s supporters 1000..1127). Slots 0..4 and 125..127 of the "
     "128 are drawn; the highlighted index is the cursor."),
    ("x-waitpool", "d. The radio wait pool: two supports for sequence 110, before and after", D_WAITPOOL,
     "From the radio-lib wait-pool tests. Hover an item for the matching rule that placed it."),
]


API_ROWS = [
    ("<code>Blockchain::receive_support</code>", "fn(&amp;mut self, SupportView&lt;&#x27;_&gt;, u64) -&gt; "
     "CallResult&lt;ReceiveSupportOutcome&gt;", "added pub",
     "Architecture &#xA7;3.1&#x2019;s signature unchanged; any lifecycle state; <code>now</code> unused; <code>NextCall</code> = "
     "the pending parent-recovery deadline, <code>Idle</code> only for a node that refused its restart. 6.6 adds the "
     "accumulation after <code>Accepted</code>.", "blockchain api.rs"),
    ("<code>ReceiveSupportOutcome</code>", "pub enum { Accepted, Rejected }", "added pub",
     "No reason payload (minimal response). <code>Accepted</code> = relay it, <code>Rejected</code> = drop it. Re-exported.",
     "blockchain api.rs, lib.rs"),
    ("<code>SupportView&lt;&#x27;a&gt;</code>, <code>SupportView::from_bytes</code>", "pub struct; fn(&amp;[u8]) -&gt; "
     "Option&lt;Self&gt;", "added pub",
     "The format check: exactly 44 + <code>MULTI_SIGNATURE_SIZE</code> bytes. No public field accessors, no derives. "
     "Re-exported.", "blockchain approval.rs, lib.rs"),
    ("<code>RadioMessage::support_with</code>", "fn(u32, u32, u32, u32, &amp;[u8; 32], &amp;[u8]) -&gt; "
     "Result&lt;Self, MessageError&gt;", "modified pub",
     "Gains <code>proposer_node</code> and <code>hash</code>; refuses a signature beyond one packet with "
     "<code>MessageSizeOverflow</code> instead of panicking. Its only caller was its doc example.", "radio-lib radio_message.rs"),
    ("<code>RadioMessage::support_body</code>", "fn(&amp;self) -&gt; Option&lt;&amp;[u8]&gt;", "added pub",
     "Bytes <code>[5..len)</code> of a <code>Support</code>, <code>None</code> for other types: the slice the bridge hands to "
     "<code>SupportView::from_bytes</code>. No per-field getters.", "radio-lib radio_message.rs"),
    ("<code>WaitPool::update_message</code>", "+ <code>message: Option&lt;&amp;RadioMessage&gt;</code>", "modified crate",
     "A <code>Support</code> matches only an identical message; other types keep the <code>(type, sequence, checksum)</code> "
     "match.", "radio-lib wait_pool.rs"),
    ("<code>SupportDedupe</code>, <code>support_body_tail</code>, <code>DEDUPE_SALT_LABEL</code>, the view&#x2019;s field "
     "reads", "pub(crate)", "added crate", "The cache and its key; the shared emission/intake byte layout.",
     "blockchain approval.rs"),
    ("<code>support_is_acceptable</code>, <code>on_chain_support_holds</code>, <code>off_chain_u_block_stops</code>, "
     "<code>support_signature_holds</code>, <code>active_above</code> / <code>AboveP</code>, <code>creator_block_at</code>",
     "fn / enum (private)", "added private", "The check sequence and the two helpers factored out of 6.4.",
     "blockchain api.rs"),
    ("<code>in_subgroup_at</code> (was <code>local_in_subgroup</code>)", "fn(.., node: u32, ..) -&gt; Option&lt;bool&gt;",
     "modified private", "Any node, bounds-checked first; <code>None</code> = a local read failure.", "blockchain api.rs"),
    ("<code>BlockTable::stamp_payload_type</code>", "#[cfg(test)] pub(crate) fn", "added test",
     "Plants an approval block for the evidence-half tests; nothing can admit one before 6.6 / 6.7.", "blockchain blocks.rs"),
]

AC_ROWS = [
    ("AC1", "The intake surface: <code>SupportView</code> with <code>from_bytes</code> as the format check (D1), "
     "<code>receive_support</code> with the &#xA7;3.1 signature, <code>ReceiveSupportOutcome</code>, the pending "
     "<code>NextCall</code>, <code>Idle</code> after a refused restart; no gate on the lifecycle phase; no change but the cache.",
     "<code>SupportView</code>, <code>receive_support</code>, the outcome enum, <code>lib.rs</code> re-exports",
     "<code>a_support_view_takes_exactly_one_body</code>, <code>a_node_that_refused_its_restart_rejects_supports</code>, "
     "<code>support_intake_keeps_the_pending_deadline</code>"),
    ("AC2", "The check order and the per-state rule: dedupe, on the active chain, watermark, evidence half, proposer and form, "
     "<code>u</code>-block stop, subgroup half, signature; deferred checks never reject (D3, D4, D5).",
     "<code>support_is_acceptable</code>, <code>on_chain_support_holds</code>, <code>off_chain_u_block_stops</code>, "
     "<code>support_signature_holds</code>",
     "one Rejected test per check, the deferred-path tests and the 3b <code>u</code>-block tests (see Tests)"),
    ("AC3", "The cache: 128 × 12 B FIFO, the digest key covering the proposer (D2, salted at review), insert only on Accepted, "
     "never cleared, own emissions inserted.", "<code>SupportDedupe</code>, the field and both constructors, "
     "<code>support_body_tail</code>, the insert in <code>evaluate_support</code>",
     "<code>the_dedupe_cache_is_a_fifo</code>, <code>the_dedupe_key_covers_the_proposer_and_matches_an_emitted_copy</code>, "
     "<code>only_accepted_supports_are_cached_and_the_cache_survives_a_re_entry</code>, "
     "<code>an_evicted_support_is_accepted_again</code>, <code>a_nodes_own_support_is_not_relayed_back</code>, the two "
     "<code>init_</code> tests"),
    ("AC4", "Reuse 6.4&#x2019;s subgroup code for any node: <code>in_subgroup_at</code> with the bounds check first, the shared "
     "walk above <code>p</code>, the shared sibling scan with <code>validated_only</code>; 6.4 unchanged.",
     "<code>in_subgroup_at</code>, <code>active_above</code>, <code>creator_block_at</code>, <code>evaluate_support</code>",
     "<code>the_subgroup_helper_refuses_an_out_of_range_id_itself</code>, <code>an_unverified_u_block_stops_emission_but_not_relay</code>, "
     "all 393 earlier tests including 6.4&#x2019;s M1&#x2013;M13"),
    ("AC5", "Radio-lib: the DEC-187 <code>Support</code> layout, the oversize refusal, <code>support_body</code>, the "
     "full-equality wait-pool match (D6), docs.", "<code>support_with</code>, <code>support_body</code>, "
     "<code>update_message</code> and its three callers, README",
     "the four <code>radio_message.rs</code> and four <code>wait_pool.rs</code> tests"),
    ("AC6", "No proposer or twin-vote seam: the proposer classifies like any node; the DEC-200 note on the epics AC.",
     "the <code>receive_support</code> doc", "&#x2014; (nothing built)"),
    ("AC7", "Deterministic tests, including the replay (AR16) and negative checks N1&#x2013;N15 (+ N16 from review).",
     "the Story 6.5 test banner in <code>api.rs</code>", "see Tests; each mutation made a named test fail"),
    ("AC8", "Gates and footprint.", "&#x2014;", "the stat chips and the footprint panel"),
]

FINDINGS = [
    ("decision 1", "risk", "decided 1c", "The 4-byte dedupe key could be ground",
     "About 2<sup>32</sup> SHA-256 calls find a junk body with a seen support&#x2019;s <code>(sequence, key, supporter)</code>. "
     "Nodes that accept the junk unverified (off the active chain) then drop the real copy as a duplicate. D2&#x2019;s "
     "&#x201C;cannot be steered&#x201D; held only against an affine CRC.",
     "Option (c), a per-node secret salt: 8 B from <code>derive_subseed(&quot;support-dedupe&quot;)</code> of the construction "
     "seed; the key stays 4 B and the entry 12 B. DEC-230 amended; the production seed must be unpredictable."),
    ("decision 2", "warn", "decided 2a", "Flash grows about 3.3 KB, ten times AC8&#x2019;s &#x201C;a few hundred bytes&#x201D;",
     "The intake links the multi-signature verification, which no path called before.",
     "Accepted: FR26 (ii) requires it and 6.6 / 6.7 need it anyway; architecture &#xA7;7.1 notes it."),
    ("patch", "risk", "fixed", "The sibling scan matched every root for an unresolved parent",
     "<code>creator_block_at</code> with <code>parent == NONE_REF</code> compared every unlinked block&#x2019;s "
     "<code>parent_ref</code> equal.", "It returns <code>None</code> (defer); pinned by "
     "<code>the_sibling_scan_defers_on_an_unresolved_parent</code> (N16)."),
    ("patch", "warn", "fixed", "<code>p + h &lt;= s_head</code> could overflow <code>u32</code>",
     "A wire sequence near <code>u32::MAX</code>.", "<code>s_head − p &gt;= h</code> (<code>p ≤ s_head</code> holds on the "
     "active chain)."),
    ("patch", "info", "fixed", "Order: the RAM-only evidence walk ran after the header read",
     "(iv-a) is RAM only, (iii) costs a read.", "(iv-a) now runs first; the FR26 order sentence in the KB (#72) and the story "
     "notes follow the implemented order: watermark, (iv-a), (iii), (iv-c), (iv-b), (ii)."),
    ("patch", "info", "fixed", "Doc overclaim on the key", "The cache&#x2019;s doc said the key "
     "&#x201C;cannot be steered&#x201D;.", "Corrected with the salt decision."),
    ("patch", "warn", "fixed", "Tests that did not test what they claimed (seven findings)",
     "N8 as specified survived; the failed-read sibling test could pass for the wrong reason; the replay test had no eviction; "
     "the watermark under a deferred subgroup half lacked an id beyond <code>MAX_NODES</code>; case (b) with the active "
     "<code>u</code>-block was missing; thin pins (side-branch proposer, absent active block, proposer forgery); the radio "
     "&#x201C;identical copy&#x201D; test held even if the second add were dropped.",
     "<code>a_key_seeded_at_the_tail_is_checked_off_the_active_chain</code>, <code>attempts &gt; 0</code>, the 128-junk "
     "eviction, ids 9 and 20, <code>an_active_u_block_stops_the_relay_for_a_held_deviation</code>, "
     "<code>a_proposer_forgery_does_not_take_the_real_supports_slot</code>, the connection-score assertion."),
    ("patch", "info", "fixed", "Mutation record and AC8 frames",
     "A second mutation run started from a file that still held the N2 mutation; the AC8 stack numbers were not recorded.",
     "N1&#x2013;N15 re-run on clean code; the dedupe key&#x2019;s SHA-256 chain (about 776 B, nested in nothing) and the "
     "emission&#x2019;s 104 B buffer recorded (footprint panel)."),
    ("defer", "warn", "deferred", "Junk supports take radio wait-pool items",
     "Each accepted junk support (AR-023) holds one of 5 / 10 / 20 slots and can displace block and transaction relays.",
     "Deferred to the AR-007 / AR-023 simulator confirmation."),
    ("defer", "info", "deferred", "Nonce freedom: one supporter, many valid signatures",
     "An on-chain subgroup member can mint distinct valid signatures for one support, each a new dedupe key.",
     "Deferred: AR-023 scope, bounded by the duty cycle."),
    ("defer", "info", "deferred", "<code>Accepted</code> does not say &#x201C;verified&#x201D;",
     "A deferred support and a verified one look the same to the caller.", "Deferred to 6.6: verify before aggregating."),
    ("defer", "info", "deferred", "Case (c) can stop a support for a competing fork",
     "<code>u</code> and <code>p − 1</code> come from the local active block at <code>p</code>.",
     "Deferred as ratified (DEC-233): a propagation loss for another fork only."),
    ("dismissed", "info", "dismissed", "Thirteen findings dismissed", "Listed in the story&#x2019;s review record.", "No change."),
]


AP = "src/api.rs"
AR = "src/approval.rs"
LIB = "src/lib.rs"
BLK = "src/blocks.rs"
RM = "src/messages/radio_message.rs"
RP = "src/messages/radio_packet.rs"
WP = "src/wait_pool.rs"
RLM = "src/relay_manager.rs"

CARDS = [
    # ---- moonblokz-blockchain: approval.rs ---------------------------------------
    dict(id="ap-module", repo="bc", file=AR, kind="modified", title="Module doc: the inbound side",
         new=dict(start="//! `approval.rs`", end="use moonblokz_crypto::MULTI_SIGNATURE_SIZE;"),
         old=dict(start="//! `approval.rs`", end="use moonblokz_crypto::MULTI_SIGNATURE_SIZE;"), keep_docs=True,
         tags=[("mod", "FR26 intake lives here", "D1, architecture 4.2")],
         what="The module doc now names Story 6.5&#x2019;s part: the parsed view of a received support and the relay-dedupe cache.",
         why="Architecture &#xA7;2.2 had put a support view in chain-types; D1 keeps it in the blockchain, next to the outbound "
             "<code>SupportMessage</code>."),
    dict(id="ap-view", repo="bc", file=AR, kind="added", title="<code>SupportView</code>: the body layout and the format check",
         segs=[dict(new=dict(start="/// Length of a support body (DEC-229)",
                             end="const SUPPORT_SIGNATURE_AT: usize = SUPPORT_HASH_AT + HASH_SIZE;")),
               dict(new=dict(start="/// FR26 — a received support message, borrowed")),
               dict(new=dict(start="impl<'a> SupportView<'a> {"))],
         tags=[("add", "format check by the module's own parser", "FR26 (i), D1, DEC-229"),
               ("add", "transport-independent by construction", "FR63")],
         what="A borrowed slice of exactly <code>4 + 4 + 4 + 32 + MULTI_SIGNATURE_SIZE</code> bytes (108 B with Schnorr). "
              "<code>from_bytes</code> is the only constructor and checks the length only; the field reads are crate-private "
              "fixed-offset helpers, plus <code>tail()</code>, the bytes the dedupe key covers.",
         why="The bridge parses the radio body with the module&#x2019;s own parser, as it does blocks with "
             "<code>BlockView</code>; a <code>None</code> is the format rejection and is dropped like <code>Rejected</code>. "
             "The relay sender never reaches the module, so no verdict can depend on it.",
         tips={"const SUPPORT_BODY_SIZE: usize = 4 + 4 + 4 + HASH_SIZE + MULTI_SIGNATURE_SIZE;": "108 B Schnorr, 92 B BLS.",
               "        (body.len() == SUPPORT_BODY_SIZE).then_some(Self { body })": "FR26 (i): exact length, nothing else.",
               "        &self.body[4..]": "Supporter, proposer, hash, signature: the dedupe key's coverage (D2)."}),
    dict(id="ap-tail", repo="bc", file=AR, kind="added", title="<code>support_body_tail</code>",
         new=dict(start="/// The body after `deviation_sequence` — supporter"),
         tags=[("add", "one byte layout for emission and intake", "AC3")],
         what="Builds <code>supporter ‖ proposer ‖ hash ‖ signature</code> (104 B with Schnorr) from an outbound support.",
         why="6.4&#x2019;s emission keys its own message through it, so a neighbour&#x2019;s echo hashes to the same key; the "
             "test helper builds full bodies as <code>sequence ‖ support_body_tail(..)</code>. No other serializer exists."),
    dict(id="ap-dedupe", repo="bc", file=AR, kind="added", title="<code>SupportDedupe</code>: sizes and layout",
         segs=[dict(new=dict(start="/// The label of the relay-dedupe salt's sub-seed", end="const DEDUPE_ENTRY_SIZE: usize = 12;")),
               dict(new=dict(start="/// FR26 (v) / DEC-199 / DEC-231 — the relay-dedupe cache"))],
         tags=[("add", "relay-dedupe cache, FIFO", "FR26 (v), D3, DEC-199, DEC-231"),
               ("add", "per-node salt", "code review decision 1c, DEC-230")],
         what="128 packed 12-byte entries <code>(sequence, key, node)</code>, a <code>u8</code> cursor and an 8-byte salt: "
              "<code>size_of</code> 1545 B. A never-used slot is all <code>0xFF</code>.",
         why="The 1.5 KB that DEC-199 budgeted, key-agnostic so Story 6.13&#x2019;s twin vote can reuse it as is "
             "(worked example c shows its states).",
         tips={"    salt: [u8; 8],": "Added by the code review: keys are secret per node.",
               "const DEDUPE_ENTRY_SIZE: usize = 12;": "Packed: 128 x 12 = 1536 B, the KB's real size."}),
    dict(id="ap-dedupe-impl", repo="bc", file=AR, kind="added", title="<code>impl SupportDedupe</code>: key, lookup, insert",
         new=dict(start="impl SupportDedupe {"),
         tags=[("add", "salted digest key", "D2, DEC-230"), ("add", "no refresh on hit", "D3")],
         what="<code>key</code> hashes <code>salt ‖ tail</code> (112 B on the stack) and takes the first four bytes LE; "
              "<code>contains</code> is a linear scan for the exact 12 bytes; <code>insert</code> overwrites the slot at the "
              "cursor and advances it modulo 128.",
         why="Every intake computes the key first (the cache is check (v), right after the format). A hit is the cheapest "
             "rejection there is.",
         scrutiny=("risk", "the key is only as secret as the construction seed: the salt is <code>seed XOR "
                           "FNV-1a(&quot;support-dedupe&quot;)</code> (seed 0 gives <code>6ff69ff41cadc420</code>, seed 1 "
                           "<code>&#x2026;421</code>), so any other <code>derive_subseed</code> output that leaks reveals it, "
                           "and a predictable seed reopens the 2<sup>32</sup> grind. Confirm the bridge&#x2019;s seed source "
                           "(AR12) and that no sub-seed is observable on the wire."),
         tips={"        preimage[..8].copy_from_slice(&self.salt);": "The salt first, then the 104-byte tail.",
               "        NonConflictRing::key_of(&calculate_hash(&preimage))": "First four digest bytes, LE (6.4's helper).",
               "        self.next = ((self.next as usize + 1) % DEDUPE_SLOTS) as u8;": "FIFO: the oldest insertion goes next.",
               "        self.entries.contains(&wanted)": "Exact 12-byte match; a hit does not move anything."}),

    # ---- moonblokz-blockchain: api.rs -------------------------------------------
    dict(id="bc-imports", repo="bc", file=AP, kind="modified", title="Imports",
         segs=[dict(new=dict(start="use moonblokz_chain_types::{", end="};"), old=dict(start="use moonblokz_chain_types::{", end="};")),
               dict(new=dict(start="use moonblokz_crypto::{", end="};"), old=dict(start="use moonblokz_crypto::{", end="};")),
               dict(new=dict(start="use crate::approval::{", end="};"), old=dict(start="use crate::approval::{", end="};"))],
         tags=[("mod", "imports")],
         what="<code>HASH_SIZE</code>, the backend <code>MultiSignature</code> / <code>PublicKey</code> types, and the new "
              "approval items.",
         why="The verification builds backend values from the wire bytes; nothing else is new."),
    dict(id="bc-outcome", repo="bc", file=AP, kind="added", title="<code>ReceiveSupportOutcome</code>",
         new=dict(start="/// FR26 — the classification of a received support message"),
         tags=[("add", "relay or drop", "FR26, FR10, DEC-229")],
         what="Two variants, no payload; <code>Debug</code> only under test, as the other outcome enums.",
         why="It gates the radio relay: the bridge reports <code>Accepted</code> as <code>NewSupportAdded</code> (queued for "
             "relay) and drops <code>Rejected</code>.", keep_docs=True),
    dict(id="bc-abovep", repo="bc", file=AP, kind="added", title="<code>AboveP</code>",
         new=dict(start="/// What lies on the active chain above a deviation `d` at `p`"),
         tags=[("add", "shared 6.4 / 6.5 walk result", "AC4")],
         what="Clean, Evidence (an approval block above <code>d</code>), Foreign (another creator), Unreadable (a failed read "
              "or a walk that does not reach <code>d</code>).",
         why="6.4 inlined this walk and returned <code>None</code> for every bad case; intake must tell evidence (reject) from "
             "a local failure or a foreign creator (defer).", keep_docs=True),
    dict(id="bc-field", repo="bc", file=AP, kind="modified", title="The <code>support_dedupe</code> field",
         new=dict(start="    non_conflict: NonConflictRing,", end="    support_dedupe: SupportDedupe,"),
         old=dict(start="    non_conflict: NonConflictRing,", end="    non_conflict: NonConflictRing,"),
         tags=[("add", "+1545 B static RAM", "D3, architecture 7.1")],
         what="Next to 6.4&#x2019;s non-conflict ring, with a size comment in the same style.",
         why="Initialized only in the constructors and never cleared: a re-entry to collecting keeps it; a restart is a fresh "
             "<code>init</code>."),
    dict(id="bc-ctor", repo="bc", file=AP, kind="modified", title="Constructors: <code>init</code> and <code>new</code>",
         segs=[dict(new=dict(start="            (&raw mut (*p).non_conflict).write(NonConflictRing::new());", end="            ));"),
                    old=dict(start="            (&raw mut (*p).non_conflict).write(NonConflictRing::new());",
                             end="            (&raw mut (*p).non_conflict).write(NonConflictRing::new());"), pre="init (in place)"),
               dict(new=dict(start="            non_conflict: NonConflictRing::new(),", end="            ),"),
                    old=dict(start="            non_conflict: NonConflictRing::new(),", end="            non_conflict: NonConflictRing::new(),"),
                    pre="new")],
         tags=[("add", "salt from the construction seed", "decision 1c")],
         what="Both write an empty cache salted with <code>Prng::new(prng_seed).derive_subseed(DEDUPE_SALT_LABEL)</code>.",
         why="<code>init_sets_expected_defaults</code> and <code>init_is_equivalent_to_new</code> destructure the field, and "
             "Miri <code>init_</code> passes (6).",
         tips={"            (&raw mut (*p).support_dedupe).write(SupportDedupe::new(": "Inside init's existing unsafe block.",
               "                Prng::new(prng_seed).derive_subseed(DEDUPE_SALT_LABEL),": "seed XOR FNV-1a(label): as secret as the seed."}),
    dict(id="bc-receive", repo="bc", file=AP, kind="added", title="<code>receive_support</code>",
         new=dict(start="    /// FR26 (Story 6.5) — classifies a received support message"),
         tags=[("add", "FR26 intake entry point", "FR26, FR63, AC1"), ("add", "dedupe first", "D3")],
         what="Refused restart &#x2192; <code>(Rejected, Idle)</code>. Otherwise the key, then: not cached <b>and</b> every "
              "applicable check holds &#x2192; insert and <code>Accepted</code>; else <code>Rejected</code>. Always returns "
              "<code>next_parent_recovery_call()</code>.",
         why="The only public intake for supports. It schedules nothing, so it reports the deadline the bridge must keep; "
             "returning <code>Idle</code> would drop a pending parent-recovery timer (N7).",
         tips={"        if self.restart_refused {": "As receive_block's gate: a refused node does no work.",
               "            self.support_dedupe.key(support.tail()),": "Computed once; the SHA-256 frame nests in no other frame.",
               "            && self.support_is_acceptable(&support)": "Short-circuit: a cache hit costs no further check.",
               "            self.support_dedupe.insert(sequence, key, supporter);": "Only on Accepted (N6).",
               "        (outcome, self.next_parent_recovery_call())": "Never Idle here (N7)."}),
    dict(id="bc-acceptable", repo="bc", file=AP, kind="added", title="<code>support_is_acceptable</code>",
         new=dict(start="    /// FR26 checks (ii)–(iv) for a support not in the dedupe cache"),
         tags=[("add", "on the active chain, by sequence", "D4, DEC-232")],
         what="Decides &#x201C;on the active chain&#x201D;: <code>find(p, hash)</code>, the active-chain flag, and the window "
              "<code>tail ≤ p ≤ head</code>. On it, the on-chain checks; off it but Ready, the <code>u</code>-block stop; then "
              "the signature in every case.",
         why="This is the per-state rule of worked example (a). The window test is by sequence because horizon blocks keep the "
             "flag (N5).",
         scrutiny=("warn", "that <code>active_snake_chain_window()</code> is <code>Err</code> outside Ready, so nothing is "
                           "on the active chain while collecting, and that the off-chain branch is reached only with "
                           "<code>is_ready()</code>; and that the signature is the last check on every path (it costs "
                           "about 1.9 s on the target)."),
         tips={"                    .is_ok_and(|(tail, head)| tail <= p && p <= head)": "By sequence, never by the flag (N5).",
               "        } else if self.is_ready() && self.off_chain_u_block_stops(p, &hash) {": "(iv-c) cases (b)-(d), Ready only.",
               "        self.support_signature_holds(support, on_chain.is_some())": "(ii) last, on every path."}),
    dict(id="bc-onchain", repo="bc", file=AP, kind="added", title="<code>on_chain_support_holds</code>",
         new=dict(start="    /// FR26 for a deviation `d` (at `d_idx`, sequence `p`) on the active chain"),
         tags=[("add", "watermark", "D4, F2 rule"), ("add", "evidence half", "D5 (iv-a)"), ("add", "proposer and form", "FR26 (iii)"),
               ("add", "u-block stop", "D5 (iv-c)"), ("add", "subgroup half", "D5 (iv-b), ADR-015")],
         what="Watermark &#x2192; evidence walk (RAM) &#x2192; <code>d</code>&#x2019;s header: proposer = creator, deviation "
              "form &#x2192; validated <code>u</code>-block beside <code>d</code> &#x2192; the subgroup at <code>p − 1</code>, "
              "only within <code>s_head − p &lt; H</code>, a valid counter, a configuration and a clean shape above.",
         why="Figure 2&#x2019;s columns 3&#x2013;7. Every &#x201C;not evaluable&#x201D; exit returns <code>true</code> "
             "(deferred); only a definite chain-data verdict returns <code>false</code>.",
         scrutiny=("risk", "the direction of every early return: the <code>let .. else { return true }</code> exits (no head, "
                           "a failed header read, no <code>W</code> / <code>H</code> / configuration) must defer, never "
                           "reject; <code>in_subgroup_at(..) != Some(false)</code> maps a local <code>None</code> to accept "
                           "(N10); and <code>s_head − p</code> cannot underflow because the window test put "
                           "<code>p ≤ s_head</code>."),
         tips={"        if supporter > self.node_info.max_known_node_id() {": "Contiguous ids: above the watermark cannot be in A (N11).",
               "        if self.active_above(d_idx, above, None) == AboveP::Evidence {": "(iv-a), RAM flags only, any depth (N3).",
               "            && (proposer != creator_d || creator_d == first_voted_d)": "(iii): the signed proposer, and a real deviation (N4).",
               "        if self.creator_block_at(parent, p, u, [d_idx, d_idx], true) == Some(true) {": "(iv-c) case (a), validated siblings only.",
               "            || s_head - p >= h": "Review patch: no u32 overflow; deferred beyond the horizon bound.",
               "        ) != Some(false)": "Only a definite non-member rejects; None (local I/O) defers (N10)."}),
    dict(id="bc-offchain", repo="bc", file=AP, kind="added", title="<code>off_chain_u_block_stops</code>",
         new=dict(start="    /// FR26 (iv-c) for a deviation not on the active chain, in ready state"),
         tags=[("add", "u-block stop off the active chain", "D5 (iv-c), DEC-233")],
         what="Case (b): the hash is held and its parent is the active block at <code>p − 1</code> &#x2192; its own header. "
              "Case (c): not held &#x2192; the active block at <code>p</code>, if approval-less. Then <code>u</code> = "
              "<code>first_voted_node</code> of a deviation-form header, and the validated sibling scan.",
         why="Worked example (b). Any other shape is case (d): not evaluable, <code>false</code>.",
         tips={"            Some((creator, u)) if creator != u => {": "Only a deviation-form header names a u to stop for.",
               "                if self.active_above(a_idx, s_head - p + 1, None) != AboveP::Clean {": "Case (c) needs an approval-less active block at p."}),
    dict(id="bc-sig", repo="bc", file=AP, kind="added", title="<code>support_signature_holds</code>",
         new=dict(start="    /// FR26 (ii): the supporter's signature over the 45 B content"),
         tags=[("add", "verify when the key is derivable", "FR26 (ii), D4, DEC-157 rule")],
         what="Node 0&#x2019;s anchor key always; nothing else outside Ready; on the active chain any registered key; off it a "
              "key branch-independent at the tail. No key &#x2192; <code>true</code> (deferred). Builds the 45-byte signed "
              "content and verifies in its own <code>#[inline(never)]</code> frame.",
         why="The worst stack path of the intake (4016 B, the verification). Off the active chain the third case is narrow in "
             "practice (FR50 moves seed sources into the window), as figure 2 row 6 shows.",
         tips={"        let key = if supporter == 0 {": "The trust anchor: derivable in every state.",
               "        } else if !self.is_ready() {": "The key table is empty outside Ready.",
               "                .is_some_and(|tail| self.key_is_branch_independent(supporter, tail.sequence()))": "Tier 1's DEC-157 rule at the tail (N8).",
               "            return true;": "Not derivable: deferred (AR-023).",
               "            _ => false,": "A malformed signature or key is a failed verification."}),
    dict(id="bc-eval", repo="bc", file=AP, kind="modified", title="<code>evaluate_support</code> (6.4): shared helpers, own key cached",
         new=dict(start="    /// FR12 / ADR-015 (Story 6.4) — whether the local node endorses"),
         old=dict(start="    /// FR12 / ADR-015 (Story 6.4) — whether the local node endorses"), squeeze=True,
         tags=[("mod", "walk and scan factored out", "AC4"), ("add", "own emission cached", "AC3")],
         what="The inline walk above <code>p</code> becomes <code>active_above(.., Some(creator_d))</code>, the inline "
              "resolution-stop loop becomes <code>creator_block_at(.., false)</code>, <code>local_in_subgroup</code> becomes "
              "<code>in_subgroup_at(self.local_node_id, ..) != Some(true)</code>; the emitted support&#x2019;s key is inserted.",
         why="Behaviour is meant to be unchanged: every non-Clean walk, a held <code>u</code>-block of any kind, and any "
             "non-<code>Some(true)</code> membership still give no support; all 393 earlier tests pass and the messages are "
             "byte-identical.",
         tips={"        if self.active_above(d_idx, above, Some(creator_d)) != AboveP::Clean {": "Evidence, Foreign and Unreadable all stop emission, as before.",
               "        if self.creator_block_at(x_parent, p, u, [x_idx, d_idx], false) != Some(false) {": "validated_only = false: any held u-block stops the signer (N15); a failed read too.",
               "        ) != Some(true)": "None (read failure) stays 'no support'.",
               "            self.support_dedupe.insert(p, dedupe_key, local);": "So a neighbour's echo of it is Rejected (test 5)."}),
    dict(id="bc-above", repo="bc", file=AP, kind="added", title="<code>active_above</code>",
         new=dict(start="    /// The active blocks above `d_idx`, the active block at `p`, walked down from"),
         tags=[("add", "evidence first, then creators", "D5, FR27")],
         what="Two passes from the head over <code>above − 1</code> blocks: the payload-type flags (RAM) for an approval "
              "block, then, only when a creator is given, one header read per block. A walk that does not land on "
              "<code>d</code> is Unreadable.",
         why="Intake calls it with <code>None</code> for the evidence half (no reads, any depth) and with "
             "<code>Some(creator_d)</code> for the subgroup half&#x2019;s shape condition.",
         tips={"            if entry.payload_type() == PAYLOAD_TYPE_APPROVAL {": "The first type-4 block above d is d's evidence (FR27).",
               "        if cur != d_idx {": "Not a chain through d: local inconsistency, never a verdict.",
               "                Some((c, _)) if c != creator => return AboveP::Foreign,": "An FR27 violation: (iv-b) defers."}),
    dict(id="bc-creator", repo="bc", file=AP, kind="added", title="<code>creator_block_at</code>",
         new=dict(start="    /// Whether a retained child of `parent` at `p`, other than the `skip`"),
         tags=[("add", "one sibling scan, two policies", "AC4, D5 (iv-c)")],
         what="Scans the table for children of <code>parent</code> at <code>p</code> (RAM filters first, then one header read "
              "per candidate): <code>Some(true)</code> if one is by <code>creator</code>, <code>None</code> if none is but a "
              "read failed, else <code>Some(false)</code>.",
         why="<code>validated_only</code> is the only policy difference: intake counts a sibling only if it is on the active "
             "chain or signature-verified.",
         tips={"        if parent == NONE_REF {": "Review patch: an unlinked block would match every root (N16).",
               "                || (validated_only && !entry.is_on_active_chain() && !entry.is_signature_verified())": "A planted unverified u-block cannot stop a relay (N13).",
               "        (!failed).then_some(false)": "A failed read means 'unknown', never 'none'."}),
    dict(id="bc-insub", repo="bc", file=AP, kind="modified", title="<code>in_subgroup_at</code> (was <code>local_in_subgroup</code>)",
         new=dict(start="    /// AC5 check 7 (6.4) and FR26 (iv-b) (6.5)"),
         old=dict(start="    /// AC5 check 7: the local node is in"),
         tags=[("mod", "any node, tri-state", "AC4")],
         what="Takes the <code>node</code> to test and returns <code>Option&lt;bool&gt;</code>: the id bound is checked before "
              "anything indexes by it; a returning creator id beyond <code>MAX_NODES</code> is <code>Some(false)</code> (chain "
              "data), a failed read <code>None</code> (local).",
         why="The supporter is a wire value, so the helper must guard its own index even though intake&#x2019;s watermark "
             "already rejects such ids (N2).",
         tips={"        if node > last_node {": "Before the eager returned[node] index in the member closure (N2).",
               "                    Some(_) => return Some(false),": "Chain data: no member.",
               "                    None => return None,": "Local I/O: not evaluable.",
               "            member(&node)": "The node under test, no longer self.local_node_id."}),

    # ---- moonblokz-blockchain: lib.rs, blocks.rs ---------------------------------
    dict(id="bc-lib", repo="bc", file=LIB, kind="modified", title="Re-exports",
         new=dict(start="pub use api::{", end="pub use approval::{SupportMessage, SupportView};"),
         old=dict(start="pub use api::{", end="pub use approval::SupportMessage;"),
         tags=[("add", "public surface", "AC1")],
         what="<code>ReceiveSupportOutcome</code> and <code>SupportView</code> at the crate root.",
         why="The bridge needs both: the view to call the intake, the outcome to map onto the radio layer."),
    dict(id="bk-stamp", repo="bc", file=BLK, kind="added", title="<code>stamp_payload_type</code> (test only)",
         new=dict(start="    /// Test-only: overwrites the cached payload type"),
         tags=[("add", "test aid", "AC7")],
         what="Overwrites an occupied entry&#x2019;s cached payload type; compiled only under <code>cfg(test)</code>.",
         why="No admission path can produce an approval block before 6.6 / 6.7, so the evidence-half tests plant one."),
]


CARDS += [
    # ---- moonblokz-radio-lib -----------------------------------------------------
    dict(id="rl-const", repo="rl", file=RM, kind="added", title="<code>SUPPORT_SIGNATURE_OFFSET</code>",
         new=dict(start="/// Offset of the signature in a Support message", end="const SUPPORT_SIGNATURE_OFFSET: usize = 49;"),
         tags=[("add", "layout constant", "DEC-187")],
         what="49 = 13 B header (type, sender, sequence, supporter) + 4 B proposer + 32 B hash.",
         why="One constant for the constructor and the oversize test."),
    dict(id="rl-support-with", repo="rl", file=RM, kind="modified", title="<code>RadioMessage::support_with</code>",
         new=dict(start="    /// Creates a new Support message"), old=dict(start="    /// Creates a new Support message"),
         keep_docs=True,
         tags=[("mod", "DEC-187 layout", "DEC-187, DEC-218, D6"), ("mod", "refuses an oversize signature", "AC5")],
         what="Adds the proposer and the deviation hash, writes the fixed offsets, and returns "
              "<code>Err(MessageSizeOverflow)</code> when <code>49 + signature.len()</code> exceeds one packet (215 B).",
         why="The body <code>[5..len)</code> is exactly what <code>SupportView::from_bytes</code> parses. Before, the message "
             "carried no proposer and no hash, and an oversize signature panicked in the slice copy.",
         tips={"        let length = SUPPORT_SIGNATURE_OFFSET + signature.len();": "113 B Schnorr, 97 B BLS.",
               "        if length > RADIO_PACKET_SIZE {": "Single-packet only: at most a 166-byte signature.",
               "        full_payload[13..17].copy_from_slice(&proposer_node.to_le_bytes());": "New: the proposer the support is addressed to.",
               "        full_payload[17..SUPPORT_SIGNATURE_OFFSET].copy_from_slice(hash);": "New: the deviation block hash.",
               "    ) -> Result<Self, MessageError> {": "Was infallible; its only caller was the doc example."}),
    dict(id="rl-body", repo="rl", file=RM, kind="added", title="<code>RadioMessage::support_body</code>",
         new=dict(start="    /// Returns the hop-invariant body of a Support message"),
         tags=[("add", "the slice the bridge passes on", "AC5")],
         what="<code>Some(&amp;payload[5..length])</code> for a <code>Support</code>, else <code>None</code>; no length check "
              "(the blockchain&#x2019;s parser does it).",
         why="The one accessor the bridge needs; no per-field getters (system constraints &#xA7;0).",
         tips={"        self.payload.get(5..self.length)": "Skips the type byte and the relay sender."}),
    dict(id="rl-seq", repo="rl", file=RM, kind="modified", title="<code>sequence()</code>: comment fixed",
         new=dict(start="    /// Returns the sequence number from messages that have one"),
         old=dict(start="    /// Returns the sequence number from messages that have one"), squeeze=True,
         tags=[("mod", "comment only")],
         what="The inline comment now lists the four types that carry a sequence.",
         why="The old comment said &#x201C;Only AddBlock and AddTransaction&#x201D;, wrong twice (AddTransaction has none)."),
    dict(id="wp-import", repo="rl", file=WP, kind="modified", title="Import <code>MessageType</code>",
         new=dict(start="use crate::{MessageType, RadioMessage, ScoringMatrix};", end="use crate::{MessageType, RadioMessage, ScoringMatrix};"),
         old=dict(start="use crate::{RadioMessage, ScoringMatrix};", end="use crate::{RadioMessage, ScoringMatrix};"),
         tags=[("mod", "imports")], what="For the <code>Support</code> type test.", why="&#x2014;"),
    dict(id="wp-update", repo="rl", file=WP, kind="modified", title="<code>WaitPool::update_message</code>: full equality for <code>Support</code>",
         new=dict(start="    /// Updates an existing message's network scores"),
         old=dict(start="    /// Updates an existing message's network scores"), squeeze=True,
         tags=[("mod", "no wildcard merge of supports", "D6, DEC-234")],
         what="A new <code>message: Option&lt;&amp;RadioMessage&gt;</code> parameter; for a <code>Support</code> an item matches "
              "only if <code>item.message == *message</code>, and without the message nothing matches.",
         why="Worked example (d). <code>PartialEq</code> compares bytes <code>[5..len)</code>, so a copy relayed by another "
             "node still updates its own item, while a different supporter&#x2019;s support for the same sequence gets a new one.",
         scrutiny=("warn", "the new branch sits <em>after</em> the checksum comparison, which for a <code>Support</code> is "
                           "always skipped (<code>payload_checksum()</code> is <code>None</code>); that the packet path passes "
                           "<code>None</code> only because a <code>Support</code> is never multi-packet; and that "
                           "<code>RadioMessage</code>&#x2019;s <code>PartialEq</code> really ignores bytes <code>[1..5)</code> "
                           "and compares the length."),
         tips={"        message: Option<&RadioMessage>,": "Present on the message paths, None on the packet path.",
               "                        if message_type == MessageType::Support as u8": "Support only: other types keep (type, sequence, checksum).",
               "                            && !message.is_some_and(|m| item.message == *m)": "Full equality; None never matches (N12)."}),
    dict(id="wp-add", repo="rl", file=WP, kind="modified", title="<code>add_or_update_message</code> passes the message",
         new=dict(start="    pub(crate) fn add_or_update_message("), old=dict(start="    pub(crate) fn add_or_update_message("),
         squeeze=True, tags=[("mod", "caller", "D6")],
         what="<code>Some(&amp;message)</code> for the new parameter.",
         why="The <code>NewSupportAdded</code> path: an accepted support now becomes its own wait-pool item.",
         tips={"                Some(&message),": "So a Support is matched by full equality."}),
    dict(id="rm-packet", repo="rl", file=RLM, kind="modified", title="<code>process_received_packet</code>: the packet path",
         new=dict(start="    pub(crate) fn process_received_packet("), old=dict(start="    pub(crate) fn process_received_packet("),
         squeeze=True, tags=[("mod", "caller", "D6")],
         what="Passes <code>None</code>: it has only the packet&#x2019;s identity triple.",
         why="Multi-packet messages only; a <code>Support</code> is single-packet and is handed straight to message processing.",
         tips={"                None, // multi-packet only: a Support never takes this path": "Never a Support here."}),
    dict(id="rm-message", repo="rl", file=RLM, kind="modified", title="<code>process_received_message</code>: the scoring update",
         new=dict(start="    pub(crate) fn process_received_message("), old=dict(start="    pub(crate) fn process_received_message("),
         squeeze=True, tags=[("mod", "caller; scoring fix", "D6")],
         what="Passes <code>Some(message)</code> to the score update for a message already in the pool.",
         why="Before, a heard <code>Support</code> credited the first item with the same sequence; now the matching one "
             "(<code>a_support_update_credits_the_matching_item</code>).",
         tips={"                    Some(message),": "The full message: Support matches by equality."}),
]

_LEFT_WHY = "Doc-comment and comment hunks that no card above shows, verbatim from the diff; no behaviour changes."
LEFTOVER_DOCS = {
    ("bc", AP): ("bc-left", "Comments in the touched code that no card above shows.", _LEFT_WHY),
    ("bc", AR): ("ap-left", "<code>SupportMessage</code>&#x2019;s doc now points at the <code>SupportView</code> layout.",
                 _LEFT_WHY),
    ("bc", LIB): ("lib-left", "", _LEFT_WHY),
    ("bc", BLK): ("blk-left", "", _LEFT_WHY),
    ("rl", RM): ("rm-left", "", _LEFT_WHY),
    ("rl", RP): ("rp-left", "<code>RadioPacket::payload_checksum</code>&#x2019;s doc: <code>Support</code> carries no "
                            "checksum (it is matched by full equality), and <code>AddTransaction</code> does.", _LEFT_WHY),
    ("rl", WP): ("wp-left", "", _LEFT_WHY),
    ("rl", RLM): ("rlm-left", "", _LEFT_WHY),
}
ALIGNMENT_ONLY = set()

FILE_SECTIONS = [
    ("bc", AR, "The view, the body layout helper and the dedupe cache (unit tests below the production code).",
     ["ap-module", "ap-view", "ap-tail", "ap-dedupe", "ap-dedupe-impl"]),
    ("bc", AP, "The outcome, the field, <code>receive_support</code> and its checks, the 6.4 helpers generalized (most "
               "additions are tests).",
     ["bc-imports", "bc-outcome", "bc-abovep", "bc-field", "bc-ctor", "bc-receive", "bc-acceptable", "bc-onchain",
      "bc-offchain", "bc-sig", "bc-eval", "bc-above", "bc-creator", "bc-insub"]),
    ("bc", LIB, "The re-exports.", ["bc-lib"]),
    ("bc", BLK, "A test-only helper.", ["bk-stamp"]),
    ("rl", RM, "The <code>Support</code> layout and body accessor (tests below).", ["rl-const", "rl-support-with", "rl-body", "rl-seq"]),
    ("rl", WP, "The full-equality match (the new test module below).", ["wp-import", "wp-update", "wp-add"]),
    ("rl", RLM, "The two callers of <code>update_message</code>.", ["rm-packet", "rm-message"]),
    ("rl", RP, "A doc correction only.", []),
]

_AT = "blockchain approval.rs"
_AA = "blockchain api.rs"
_RM = "radio-lib radio_message.rs"
_RW = "radio-lib wait_pool.rs"
TEST_ROWS = [
    ("a_support_view_takes_exactly_one_body", _AT, "format check (AC1, AC2 (i))",
     "The fields at the body offsets, LE; one byte short, one long and empty are <code>None</code>."),
    ("the_dedupe_key_covers_the_proposer_and_matches_an_emitted_copy", _AT, "key coverage, salt (AC3, D2, N1)",
     "Changing supporter, proposer, hash or signature changes the key; the sequence does not; an emitted tail keys equal; "
     "another salt keys differently."),
    ("the_dedupe_cache_is_a_fifo", _AT, "FIFO (AC3, D3)",
     "The 129th insert drops the first despite a hit on it; only the all-ones junk triple matches an empty slot; "
     "<code>size_of</code> = 1545."),
    ("an_endorsement_of_an_on_chain_deviation_is_accepted_once", _AA, "accepted, then a duplicate (AC7 test 1)",
     "The message node 3 actually emits (6.4) is Accepted by node 2, then Rejected as a duplicate."),
    ("an_on_chain_support_with_a_bad_signature_is_rejected", _AA, "signature (AC7 test 2)", "Forged Rejected, genuine Accepted."),
    ("an_on_chain_support_naming_another_proposer_is_rejected", _AA, "proposer = creator (N4)", "Proposer 5 Rejected, 4 Accepted."),
    ("an_on_chain_support_for_a_normal_form_block_is_rejected", _AA, "deviation form", "A support for u&#x2019;s own block at 6."),
    ("an_on_chain_support_from_outside_the_subgroup_is_rejected", _AA, "subgroup half",
     "Proposer 4, u = 1 and idle node 2 Rejected; node 0 Accepted."),
    ("an_on_chain_support_from_an_unknown_id_is_rejected", _AA, "watermark (N11)", "Ids 9 and 20 (beyond <code>MAX_NODES</code>), no panic."),
    ("only_a_support_from_the_m_smallest_is_accepted", _AA, "rank cut", "<code>required_support = 1</code>: only the smaller "
     "node value of {0, 3} is Accepted."),
    ("an_on_chain_support_after_the_evidence_is_rejected", _AA, "evidence half (N3)",
     "A stamped approval block above <code>d</code> turns Accepted into Rejected."),
    ("a_node_that_refused_its_restart_rejects_supports", _AA, "refused restart (AC1)", "<code>(Rejected, Idle)</code>."),
    ("a_collecting_node_checks_only_node_zeros_signature", _AA, "collecting (AC7 test 3)",
     "Node 3 forged Accepted; node 0 forged Rejected, genuine Accepted."),
    ("a_ready_node_checks_a_derivable_key_off_the_active_chain", _AA, "off-chain derivable key (D4)",
     "Unknown hash: node 0 forged Rejected; node 3 forged Accepted (seeded above the tail)."),
    ("a_support_for_a_side_block_defers_the_active_chain_checks", _AA, "off-chain deferral",
     "Shape-(b) side block: supporter 3, the proposer itself and a wrong proposer all Accepted."),
    ("a_support_below_the_tail_is_deferred", _AA, "window by sequence (N5)", "<code>a3</code> flagged but below the tail."),
    ("a_deep_deviation_defers_only_the_subgroup_half", _AA, "horizon bound (D5)",
     "<code>s_head − p ≥ H</code>: <code>u</code> Accepted, ids 9 and 20 Rejected, evidence Rejected (N3, N11)."),
    ("a_foreign_creator_above_the_deviation_defers_the_subgroup_half", _AA, "foreign creator", "Idle node 2 Accepted."),
    ("an_invalid_counter_defers_the_subgroup_half", _AA, "invalid counter (N9)", "Idle node 2 Accepted."),
    ("a_failed_read_in_the_correction_defers_the_subgroup_half", _AA, "local read failure (N10)",
     "<code>u</code> Rejected when <code>a4</code> reads, Accepted when it fails."),
    ("a_verified_u_block_beside_an_on_chain_deviation_stops_the_relay", _AA, "u-block case (a) (N14)",
     "Accepted before u&#x2019;s verified block arrives, Rejected after."),
    ("an_unverified_u_block_stops_emission_but_not_relay", _AA, "validated only (N13, N15)",
     "Unverified u-block: intake Accepts, 6.4 emission stays silent."),
    ("a_u_block_stops_the_relay_for_a_held_side_deviation", _AA, "u-block case (b)", "Accepted, then Rejected."),
    ("a_u_block_stops_the_relay_for_an_unheld_deviation", _AA, "u-block case (c)", "Accepted, then Rejected."),
    ("the_u_block_stop_is_not_evaluable_without_a_deviation_header", _AA, "u-block case (d)",
     "Normal-form active block at 6, and no block at 7: both Accepted."),
    ("a_failed_read_of_a_sibling_does_not_stop_the_relay", _AA, "local I/O never rejects",
     "The verified u-block&#x2019;s slot fails to read: Accepted, and the read was attempted."),
    ("only_accepted_supports_are_cached_and_the_cache_survives_a_re_entry", _AA, "insert on Accepted (N6)",
     "A Rejected key is absent; an Accepted one is still a hit after a re-entry to collecting."),
    ("an_evicted_support_is_accepted_again", _AA, "eviction through the API", "128 newer inserts evict the first."),
    ("a_nodes_own_support_is_not_relayed_back", _AA, "own emission (AC7 test 5)", "Its echo is Rejected."),
    ("support_intake_keeps_the_pending_deadline", _AA, "NextCall (N7)", "The same <code>At</code> as the recovery deadline."),
    ("the_subgroup_helper_refuses_an_out_of_range_id_itself", _AA, "bounds first (N2)",
     "<code>in_subgroup_at</code> for 9, 20, <code>u32::MAX</code> is <code>Some(false)</code>."),
    ("the_sibling_scan_defers_on_an_unresolved_parent", _AA, "NONE_REF guard (N16)", "<code>None</code>, not a match."),
    ("a_key_seeded_at_the_tail_is_checked_off_the_active_chain", _AA, "tail-seeded key (N8)",
     "Seed source moved to the tail: forged Rejected, genuine Accepted."),
    ("an_active_u_block_stops_the_relay_for_a_held_deviation", _AA, "u-block case (b), active arm",
     "u&#x2019;s block active at 6, node 4&#x2019;s deviation beside it: Rejected."),
    ("a_proposer_forgery_does_not_take_the_real_supports_slot", _AA, "forgery slot (D2)",
     "Forgery and real both Accepted; the real one then a duplicate."),
    ("support_intake_is_replay_deterministic", _AA, "replay (AR16, AC7 test 7)",
     "Two nodes, the stream of figure 2 plus 128 junk: identical outcomes, the expected array, eviction."),
    ("support_layout_round_trips_for_both_signature_sizes", _RM, "layout (AC5)",
     "64 and 48 B signatures: lengths, fields, body, one packet and back."),
    ("a_support_signature_beyond_one_packet_is_refused", _RM, "oversize refused", "215 B fits; one more byte is "
     "<code>MessageSizeOverflow</code>."),
    ("the_support_body_is_only_served_for_supports", _RM, "accessor", "AddBlock, RequestFullBlock: <code>None</code>."),
    ("supports_relayed_by_different_senders_are_equal", _RM, "equality ignores the sender", "Another proposer differs."),
    ("supports_from_different_supporters_for_one_sequence_are_pooled_apart", _RW, "the collision fix (N12)",
     "Supporters 3 and 4 at 110: two items (red on <code>main</code>)."),
    ("an_identical_support_from_another_relay_updates_its_item", _RW, "same support, other relay",
     "One item, its connection to the new sender updated to 30."),
    ("a_support_update_credits_the_matching_item", _RW, "scoring fix", "Only the second item&#x2019;s score changes."),
    ("a_support_matches_nothing_without_the_full_message", _RW, "packet path", "<code>None</code> matches no Support."),
]

CHANGED_TESTS = [
    "<b>Blockchain, changed:</b> <code>init_sets_expected_defaults</code> and <code>init_is_equivalent_to_new</code> destructure "
    "the new field (an empty cache salted from the test seed); <code>FailingReadStorage</code> gains a capacity parameter "
    "(16 slots for the longer chain); <code>long_support_chain</code> is split into <code>long_support_chain_on&lt;S&gt;</code>.",
    "<b>Negative checks</b> (re-run on clean code after the review): N1 key without the proposer, N2 bounds after the index, "
    "N3 evidence half skipped, N4 proposer check skipped, N5 window by the flag, N6 insert on Rejected, N7 <code>Idle</code>, "
    "N8 off-chain signature skipped for a derivable key, N9 subgroup half on an invalid counter, N10 <code>None</code> as "
    "Rejected, N11 no watermark, N12 (radio) match by <code>(type, sequence)</code>, N13 no validated filter, N14 u-block stop "
    "skipped, N15 emission with <code>validated_only = true</code>, N16 no <code>NONE_REF</code> guard: each made a named test fail.",
    "<b>Not carded:</b> radio-lib <code>README.md</code> (message sizing: Support is 113 B; the Support relay rule).",
]

CHECKLIST = [
    "<b>Defer means accept.</b> In <code>on_chain_support_holds</code> every &#x201C;cannot evaluate&#x201D; exit returns "
    "<code>true</code>; trace each <code>let .. else</code> and confirm none of them can be reached on a forged message to "
    "skip a check that <em>is</em> evaluable.",
    "<b>The window test by sequence.</b> <code>tail ≤ p ≤ head</code>, never the flag; and outside Ready the window is "
    "<code>Err</code>, so nothing is on the active chain while collecting.",
    "<b>The on-chain key.</b> (ii) verifies against the key table at the head. Above <code>d</code> only <code>d</code>&#x2019;s "
    "creator builds (or the subgroup half defers): can a registration or seed move between <code>p</code> and the head change "
    "the supporter&#x2019;s key and reject an honest support?",
    "<b>The salt.</b> <code>seed XOR FNV-1a(&quot;support-dedupe&quot;)</code>: as secret as the seed, and any leaked "
    "<code>derive_subseed</code> output reveals it. Is the AR12 note (&#x201C;the production seed must be unpredictable&#x201D;) "
    "enough, or should the salt be derived through the PRNG stream?",
    "<b>AR-023 in numbers.</b> Off the active chain, figure 2 row 6 and the 128 junk show any id is relayed unverified; each "
    "costs one relay per node and evicts at most one honest entry. Acceptable alongside the wait-pool displacement (deferred)?",
    "<b>The <code>u</code>-block stop</b> stops relay only for validated siblings, while 6.4&#x2019;s emission still stops on any "
    "held one; case (d) cannot derive <code>u</code>; case (c) can stop a competing fork&#x2019;s support. Agree these are the "
    "ratified trade-offs.",
    "<b>The 6.4 refactor is behaviour-preserving.</b> <code>active_above</code> runs the RAM evidence pass over all blocks before "
    "the creator reads (6.4 interleaved them, stopping at the first bad block); both orders give &#x201C;no support&#x201D; for "
    "any non-Clean shape. Same for <code>creator_block_at(.., false) != Some(false)</code> versus the old loop&#x2019;s "
    "<code>header_at(idx)?</code>.",
    "<b>Wait pool.</b> A <code>Support</code> with <code>message = None</code> never matches: confirm no single-packet path still "
    "calls <code>update_message</code> with <code>None</code>, and that <code>PartialEq</code> compares the length.",
    "<b>Footprint.</b> +3.3 KB flash once the intake is linked (accepted); <code>receive_support</code> peaks at 4016 B in the "
    "verification frame, far under <code>process_genesis</code>&#x2019;s 19 KB, and the dedupe SHA-256 chain nests in no other "
    "frame.",
    "<b>Accepted is not &#x201C;verified&#x201D;.</b> Is the 6.6 hand-over (verify before aggregating) recorded where 6.6&#x2019;s "
    "create-story will see it?",
]


def sidebar():
    out = ['<p class="side-h">Orientation</p><ul>',
           '<li><a href="#overview">Overview</a></li>',
           '<li><a href="#footprint">Node footprint</a></li>',
           '<li><a href="#essence">The essence</a></li>',
           '<li><a href="#rulings">Decisions</a></li>',
           '<li><a href="#kb">Knowledge base</a></li>',
           '<li><a href="#api">API surface</a></li>',
           '<li><a href="#acs">AC &#x2194; code &#x2194; test</a></li>',
           '<li><a href="#findings">Review findings</a></li>',
           '<li><a href="#examples">Worked examples</a></li>',
           '</ul>']
    for repo, rel, _, ids in FILE_SECTIONS:
        out.append('<p class="side-h">%s</p><ul>' % esc(REPOS[repo][0].replace("moonblokz-", "") + "/" + rel))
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
    return ('<div class="budget"><div class="bar">%s</div><div class="legend">%s</div>'
            '<p class="note">Of the +%d added lines (both repositories), only the <b>logic</b> slice is rendered as '
            'diffs below. Long doc-comments are elided behind an ellipsis marker, test code is tabulated rather than '
            'shown, the unchanged middle of a long method is replaced by a marker line, and the README is not shown.</p>'
            '</div>' % (segs, legend, total))


def kib(n):
    return "%.1f KiB" % (n / 1024.0)


def _fp():
    with open(FOOTPRINT_JSON, encoding="utf-8") as fh:
        return json.load(fh)


def _fp_row(label, x, y):
    if x is None:
        return ('<tr><td>%s</td><td class="num flat">none</td><td class="num">%s</td><td class="num grow">new</td></tr>'
                % (label, kib(y)))
    d = y - x
    cls = "grow" if d > 0 else ("shrink" if d < 0 else "flat")
    change = ("%+d B" % d) if abs(d) < 512 else ("%+.1f KiB" % (d / 1024.0))
    return ('<tr><td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num %s">%s</td></tr>'
            % (label, kib(x), kib(y), cls, change if d else "0"))


def footprint_html():
    fp = _fp()
    b, a, s = fp["before"], fp["after"], fp["after_with_support_probe"]
    rows = [_fp_row("Binary size (flash, estimated node)", b["estimate"]["flash"], a["estimate"]["flash"]),
            _fp_row("RAM without stack (static, estimated node)", b["estimate"]["ram_other"], a["estimate"]["ram_other"]),
            _fp_row("Stack: Core 1 reservation (blockchain task)", b["estimate"]["stack_reserved"], a["estimate"]["stack_reserved"]),
            _fp_row("Stack: blockchain worst-case peak", b["estimate"]["stack_peak"], a["estimate"]["stack_peak"])]
    for entry in ("receive_block", "initialize_from_storage", "process_genesis", "on_tick"):
        rows.append(_fp_row("Stack peak: <code>%s</code>" % entry, b["blockchain"]["stack"][entry],
                            a["blockchain"]["stack"][entry]))
    rows.append('<tr class="sub"><td colspan="4">With the story&#x2019;s <code>probe_support</code> root (the intake linked)'
                '</td></tr>')
    rows.append(_fp_row("Binary size (flash, estimated node)", b["estimate"]["flash"], s["estimate"]["flash"]))
    rows.append(_fp_row("RAM without stack (static, estimated node)", b["estimate"]["ram_other"], s["estimate"]["ram_other"]))
    rows.append(_fp_row("Stack: blockchain worst-case peak", b["estimate"]["stack_peak"], s["estimate"]["stack_peak"]))
    rows.append(_fp_row("Stack peak: <code>receive_support</code>", None, s["blockchain"]["stack"]["receive_support"]))
    rows.append(_fp_row("Stack peak: <code>receive_block</code>", b["blockchain"]["stack"]["receive_block"],
                        s["blockchain"]["stack"]["receive_block"]))
    return "".join(rows)


def footprint_parts():
    fp = _fp()
    b, a, s = fp["before"], fp["after"], fp["after_with_support_probe"]
    return dict(bc_flash=a["blockchain"]["flash"] - b["blockchain"]["flash"],
                node_flash=a["node"]["flash"] - b["node"]["flash"],
                bc_ram=a["blockchain"]["ram"] - b["blockchain"]["ram"],
                sup_flash=s["estimate"]["flash"] - b["estimate"]["flash"],
                frames=fp["code_review_2026_11_13"]["dedupe_key_frames"])


def rulings_html():
    return "".join('<section class="ruling"><header><h3>%s</h3><span class="rid">%s</span></header><p>%s</p></section>'
                   % (t, r, b) for r, t, b in RULINGS)


def findings_html():
    return "".join(
        '<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4>'
        '<span class="state %s">%s</span></header><p>%s</p>'
        '<p class="res"><span class="lab">Resolution</span>%s</p></article>'
        % (sev, esc(fid), title, state.split()[0], esc(state), what, res)
        for fid, sev, state, title, what, res in FINDINGS)


def api_rows():
    return "".join('<tr><td>%s</td><td class="mono">%s</td><td><span class="pill %s">%s</span></td>'
                   '<td>%s</td><td class="mono">%s</td></tr>'
                   % (n, r, k.split()[0], esc(k), w, esc(e)) for n, r, k, w, e in API_ROWS)


def ac_rows():
    return "".join('<tr><th scope="row">%s</th><td>%s</td><td>%s</td><td>%s</td></tr>' % row for row in AC_ROWS)


def test_rows():
    return "".join('<tr><td class="mono">%s</td><td class="mono dim">%s</td><td>%s</td><td>%s</td></tr>'
                   % (esc(t), esc(f), ac, w) for t, f, ac, w in TEST_ROWS)


def diagrams_html(items=None):
    out = []
    for did, title, src, cap in (DIAGRAMS if items is None else items):
        out.append('<figure class="dia" id="%s"><figcaption class="dia-h">%s</figcaption>'
                   '%s<figcaption class="dia-c">%s</figcaption></figure>' % (did, esc(title), src[5:], cap))
    return "\n".join(out)


def file_sections(cards):
    out = []
    for repo, rel, role, ids in FILE_SECTIONS:
        name = REPOS[repo][0] + "/" + rel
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
table.fp{max-width:760px}
table.fp tr.sub td{font-size:.7rem;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);padding-top:14px}
td.num,th.num{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
td.grow{color:var(--warn);font-weight:600}td.shrink{color:var(--ok);font-weight:600}td.flat{color:var(--muted)}
.pill.removed{color:var(--risk);border-color:var(--del-edge)}
.pill.test{color:var(--muted)}
.seg.md{background:var(--warn)}.lg i.md{background:var(--warn)}
aside .side-h{overflow-wrap:anywhere}
.state.dismissed{color:var(--muted)}
table.sites td.ok{color:var(--ok)}table.sites td.no{color:var(--risk)}
table.sites thead th{text-transform:none;letter-spacing:.01em;font-size:.76rem}
.ruling h3{font-size:.98rem}
.sc .role{display:block;font-family:var(--ui);font-style:normal;font-weight:600;font-size:.64rem;color:var(--accent);
  letter-spacing:.02em;margin-top:1px}
.sc.z-dev{background:var(--surface);border:2px solid var(--accent)}
.sc.z-side{background:var(--surface);border:1px dashed var(--add-edge)}
.sc.z-oth{background:var(--del-bg);border-color:var(--del-edge);color:var(--del-ink)}
.strip-legend i.z-dev{background:var(--surface);border:2px solid var(--accent)}
.strip-legend i.z-side{background:var(--surface);border:1px dashed var(--add-edge)}
ol.steps{margin:14px 0 0;padding-left:20px;max-width:90ch;font-size:.9rem}
ol.steps li{margin-bottom:6px}
ul.kb{max-width:86ch;padding-left:20px}ul.kb li{margin-bottom:7px}
.sl{display:grid;grid-template-columns:128px repeat(7,minmax(108px,1fr));gap:5px;min-width:940px}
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
.pb{flex:1 1 0;border-radius:4px;padding:7px 9px;font-size:.78rem;line-height:1.35;border:1px solid var(--border);background:var(--surface);cursor:help;min-width:0}
.pb.pbnew{background:var(--accent-soft);border-color:var(--accent)}
.pb b{display:block;font-size:.72rem;color:var(--muted);font-weight:600}
.pb span{display:block;font-family:var(--mono);font-size:.86rem;font-weight:600;margin:2px 0;overflow-wrap:anywhere}
.pb small{display:block;color:var(--muted);font-size:.7rem}
.pa{align-self:center;color:var(--muted);font-size:1.1rem}
.pipe-row{display:flex;align-items:stretch;gap:6px;min-width:820px;margin:6px 0 4px}
.facts{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:6px;margin:12px 0 4px}
.nv-note{font-size:.8rem;color:var(--muted);margin:8px 0 4px;max-width:96ch}
table.stream{font-size:.8rem;min-width:960px}
table.stream thead th{text-transform:none;letter-spacing:0;font-size:.74rem;color:var(--ink);cursor:help;vertical-align:bottom}
table.stream th .cost{display:block;font-family:var(--mono);font-size:.62rem;color:var(--muted);font-weight:500;margin-top:2px}
table.stream td{padding:6px 7px}
table.stream td.v{text-align:center;font-family:var(--mono);font-size:.74rem;white-space:nowrap}
table.stream td[data-tip]{cursor:help}
td.v.pass{color:var(--ok)}
td.v.fail{color:var(--risk);font-weight:700;background:var(--del-bg);outline:2px solid var(--del-edge);outline-offset:-3px}
td.v.defer{color:var(--warn);font-weight:600}
td.v.skip{color:var(--faint);font-style:italic}
td.v.nr{color:var(--faint)}
td.oc{font-weight:600;min-width:110px}td.oc.acc{color:var(--ok)}td.oc.rej{color:var(--risk)}
.ring9{display:grid;grid-template-columns:repeat(9,minmax(86px,1fr));gap:4px;min-width:820px}
.ringidx div{font-family:var(--mono);font-size:.62rem;color:var(--faint);text-align:center}
.ringidx div.cur{color:var(--accent);font-weight:700}
.ringidx div.cur::after{content:" \\25BC cursor"}
.rs{font-family:var(--mono);font-size:.72rem;font-weight:600;text-align:center;padding:6px 1px 4px;border-radius:4px;
  border:1px solid var(--border);background:var(--surface);line-height:1.25;font-variant-numeric:tabular-nums}
.rs small{display:block;font-family:var(--ui);font-weight:500;font-size:.6rem;color:var(--muted)}
.rs.r-empty{background:none;border-style:dashed;color:var(--faint)}
.rs.r-gap{background:none;border:none;color:var(--faint)}
.rs.r-live{background:var(--accent-soft);border-color:var(--accent)}
.rs.r-new{background:var(--surface2);border-color:var(--border);color:var(--muted)}
.rs.r-reuse{background:var(--add-bg);border:2px solid var(--add-edge)}
.rs[data-tip]{cursor:help}
.wp{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.wp-col{min-width:0}
.wpi{font-family:var(--mono);font-size:.8rem;border:1px solid var(--accent);background:var(--accent-soft);border-radius:4px;
  padding:7px 10px;margin:6px 0;cursor:help}
.wpi.gone{background:var(--del-bg);border-color:var(--del-edge);color:var(--del-ink);border-style:dashed}
.wpi.ok{background:var(--add-bg);border-color:var(--add-edge)}
.wpi.upd{background:var(--surface);border:1px dashed var(--add-edge);color:var(--muted)}
.prose code,.dia-c code,.strip-h code{overflow-wrap:anywhere}
@media (max-width:720px){.wp{grid-template-columns:1fr}}
"""

BODY = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.5 review</title>
__CSS__
</head>
<body>
<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">Story 6.5 · FR26 support-message intake, classification and relay dissemination</p>
    <h1>A node can now decide, for every support message it hears, whether to relay it &#x2014; and the radio layer can
      carry and queue those messages</h1>
    <p class="prose"><b>Blockchain:</b> <code>receive_support(SupportView, now)</code> classifies a received support as
      <code>Accepted</code> (relay it) or <code>Rejected</code> (drop it) in every lifecycle state, from the message bytes and
      the module&#x2019;s state alone. It first looks the message up in a 1.5 KB FIFO relay-dedupe cache keyed by a salted
      digest; then, when the deviation is on this node&#x2019;s active chain, it checks the supporter id, the evidence above the
      deviation, the proposer, the originally-top node&#x2019;s competing block and the ADR-015 subgroup; last, the signature,
      whenever the supporter&#x2019;s key is derivable. Anything it cannot evaluate is deferred, never rejected. 6.4&#x2019;s
      subgroup code is generalized to any node and its emission caches its own support. <b>Radio-lib:</b> the
      <code>Support</code> message gets its specified layout (113 B), a body accessor, and a fix for a wait-pool bug that merged
      every support for one sequence into a single item. <b>Nothing runs in production yet</b>: no node emits a support before
      Story 8.5, and no bridge calls the intake (AR12).</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the two figures under <a href="#essence">The essence</a> (the
      second is the whole check sequence on a real fixture); then <a href="#bc-receive"><code>receive_support</code></a>,
      <a href="#bc-acceptable"><code>support_is_acceptable</code></a> and <a href="#bc-onchain"><code>on_chain_support_holds</code></a>
      with <a href="#x-classify">worked example a</a>; the cache (<a href="#ap-dedupe-impl">its impl</a>, <a href="#x-dedupe">example
      c</a>); then the 6.4 refactor (<a href="#bc-eval"><code>evaluate_support</code></a>, <a href="#bc-above">the walk</a>,
      <a href="#bc-creator">the scan</a>, <a href="#bc-insub">the subgroup helper</a>); the radio-lib last, with
      <a href="#x-waitpool">example d</a>. Scrutiny boxes sit on the load-bearing units.</div>
    <p class="prose dim" style="margin-top:14px">Branches <code>story-6-5-support-intake</code> against <code>main</code>,
      including the code-review fixes: __BRANCHES__. The knowledge-base change is moonblokz-info #72 (branch
      <code>kb/story-6-5-ratification</code>), summarised under <a href="#kb">Knowledge base</a>, not shown as a diff.</p>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">Measured by <code>tools/footprint/footprint.py --base moonblokz-blockchain=main,moonblokz-radio-lib=main</code>
      on the reference tier after the review fixes: the <code>moonblokz-node</code> release firmware plus the blockchain&#x2019;s
      flash and static RAM from the footprint probe at the architecture &#xA7;5 defaults (the node does not instantiate the
      blockchain yet, so these are estimates); stack is the Core&#xA0;1 reservation and the probe&#x2019;s worst-case path per
      API entry point. <b>Two probe variants:</b> the upper rows use the pre-story probe, which has no
      <code>receive_support</code> root (<code>main</code> has no such method), so the intake&#x2019;s code is dead-stripped and
      only the cache, the 6.4 changes and radio-lib show; the lower rows use the live probe with the story&#x2019;s
      <code>probe_support</code> root, which links the intake and the multi-signature verification it is the first to call.
      Upper rows: the blockchain probe __BCFLASH__, the node image __NODEFLASH__ (radio-lib, a path dependency of the node). The
      static RAM growth, __BCRAM__, is the cache (<code>size_of</code> 1545 B). With the intake linked, flash grows
      __SUPFLASH__, which the review accepted. The dedupe key&#x2019;s SHA-256 chain (<code>calculate_hash</code> __F1__ B +
      compress __F2__ B + digest round __F3__ B, with the __F4__ B preimage inside the intake&#x2019;s __F5__ B frame) runs first
      and nests in no other frame; the worst path is the signature verification. 6.4&#x2019;s emission buffer
      (<code>support_body_tail</code>, 104 B) does not raise <code>receive_block</code>. The &#x2212;112 B on <code>receive_block</code> and the peak in the lower rows is a code-layout effect of the extra probe root: the
      same live code measures 12 120 B for <code>receive_block</code> with the pre-story probe.</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Metric</th><th class="num">Before</th><th class="num">After</th><th class="num">Change</th></tr></thead>
      <tbody>__FOOTPRINT__</tbody></table></div>
  </section>

  <section class="b" id="essence">
    <h2>The essence: one support&#x2019;s journey, and every check it meets</h2>
    <p class="prose">What this story is, on the test fixtures&#x2019; real values: the first figure places Story 6.5 in the
      life of one support message; the second runs the intake&#x2019;s checks, column by column, on eight real messages. The
      mechanisms behind them have their own <a href="#examples">worked examples</a> further down.</p>
    __ESSENCE__
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">Seven story decisions, ratified by the Project Lead on 2026-11-12 and 2026-11-13 (D1 as the view, not the
      recommended raw slice; D5 with the <code>u</code>-block stop added in discussion), and one amendment from the code review
      (the salt in D2). Each heading carries its story label and register number for reference.</p>
    __RULINGS__
  </section>

  <section class="b prose" id="kb">
    <h2>Knowledge base (moonblokz-info #72)</h2>
    <ul class="kb">__KB__</ul>
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">Three public items in the blockchain, one added and one changed public method in radio-lib; the rest is
      crate-private.</p>
    <div class="scroll"><table>
      <thead><tr><th>Item</th><th>Type</th><th>Kind</th><th>What it is</th><th>File</th></tr></thead>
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
    <p class="prose">One BMAD <code>code-review</code> pass, 2026-11-13, three layers on Fable &#x2014; Blind Hunter, Edge
      Case Hunter, Acceptance Auditor: two decisions (the salt, 1c; the flash, accepted as 2a), thirteen patches (all applied,
      grouped below; blockchain commit <code>f9d2101</code>, radio-lib <code>55ccae3</code>), four deferrals, thirteen
      dismissed.</p>
    __FINDINGS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <p class="prose">The mechanisms behind figure 2, on the story&#x2019;s test fixtures with real sequence numbers, creators and
      computed keys. Blocks are coloured by zone; side blocks sit beneath their sequence. Hover a block, slot or item for what
      the code does with it.</p>
    __DIAGRAMS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the changed item as a diff against <code>main</code>. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note; an italic <span style="color:var(--faint)">&#x22EF;</span>
      line marks elided doc-comments, an unchanged stretch of a long function, or where a segment comes from. Not carded: the
      test modules (listed under Tests) and the radio-lib README. The generator fails if a changed production line is on no
      card.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Blockchain <code>cargo test --lib</code> (debug) 393 &#x2192; 429: 3 unit tests in <code>approval.rs</code>
      and 33 in the Story 6.5 banner of <code>api.rs</code>; clippy, fmt and Miri <code>init_</code> (6) clean. Radio-lib 57
      &#x2192; 65 unit tests (+16 doc tests) with the echo and the simulator feature sets. Every Rejected test mutates one thing
      of an Accepted fixture, and every deferred test pins that the deferred check would have failed.</p>
    <div class="scroll"><table>
      <thead><tr><th>Test</th><th>File</th><th>Covers</th><th>What it asserts</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
    <p class="prose" style="margin-top:14px"><b>Changed tests, negative checks and uncarded files:</b></p>
    <ul class="prose">__CHANGED__</ul>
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

  <footer>Generated by <code>story-6-5-review.gen.py</code> from git objects only (<code>git show</code> of each base and the
    story branches; no working tree), the footprint measurement in <code>story-6-5-review.footprint.json</code>, and fixture
    values printed by a temporary test (removed). Re-run it after any change to the branches: the code comes from the source,
    the prose does not.</footer>
</main>
</div>
<div id="tip"></div>
__SCRIPTS__</body>
</html>
"""


def signed(n):
    return "%+d&#xA0;B" % n


def to_ascii(page):
    """Every non-ASCII glyph as a numeric entity, outside <script> and <style> (which stay ASCII)."""
    return "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in page)


def build():
    for extra in leftover_doc_cards():
        assert extra["what"], "a leftover doc card needs its description: %s" % extra["id"]
        CARDS.append(extra)
        section = next(s for s in FILE_SECTIONS if (s[0], s[1]) == (extra["repo"], extra["file"]))
        section[3].append(extra["id"])
    ids = [c["id"] for c in CARDS]
    assert len(ids) == len(set(ids)), "duplicate card id"
    carded = [i for _, _, _, s in FILE_SECTIONS for i in s]
    assert sorted(carded) == sorted(ids), "every card is placed exactly once"
    cards = {c["id"]: card(c) for c in CARDS}
    short = lambda repo, ref: git(repo, "rev-parse", "--short", ref).strip()
    fp = footprint_parts()
    # The probe's static RAM grows by the cache: 128 x 12 B + cursor + 8 B salt (1545 B), one byte absorbed by layout.
    assert fp["bc_ram"] == 1544, fp
    branches = ", ".join("%s <code>%s</code> &#x2192; <code>%s</code> (draft PR #%d)"
                         % (REPOS[k][0], BASES[k], short(k, HEADS[k]), PRS[k]) for k in REPOS)
    scripts = SCRIPTS[SCRIPTS.index("<script>\n/* scrollspy */"):]   # no mermaid on this page
    css = CSS.replace("</style>", EXTRA_CSS + "</style>")
    assert all(ord(c) < 128 for c in css + scripts), "CSS and scripts must stay ASCII"
    fr = fp["frames"]
    page = BODY
    for token, value in [
        ("__CSS__", css),
        ("__SCRIPTS__", scripts),
        ("__SIDEBAR__", sidebar()),
        ("__STATS__", stat_chips()),
        ("__BUDGET__", budget_bar()),
        ("__FOOTPRINT__", footprint_html()),
        ("__BCFLASH__", signed(fp["bc_flash"])),
        ("__NODEFLASH__", signed(fp["node_flash"])),
        ("__BCRAM__", signed(fp["bc_ram"])),
        ("__SUPFLASH__", signed(fp["sup_flash"])),
        ("__F1__", str(fr["calculate_hash"])),
        ("__F2__", str(fr["sha256_compress"])),
        ("__F3__", str(fr["sha256_digest_round_x2"])),
        ("__F4__", str(fr["preimage_buffer_in_intake_frame"])),
        ("__F5__", str(fr["probe_support_frame_total"])),
        ("__RULINGS__", rulings_html()),
        ("__KB__", li(KB)),
        ("__DIAGRAMS__", diagrams_html()),
        ("__ESSENCE__", diagrams_html(ESSENCE)),
        ("__APIROWS__", api_rows()),
        ("__ACROWS__", ac_rows()),
        ("__FINDINGS__", findings_html()),
        ("__FILESECS__", file_sections(cards)),
        ("__TESTROWS__", test_rows()),
        ("__CHANGED__", li(CHANGED_TESTS)),
        ("__OPEN__", li(OPEN)),
        ("__CHECKLIST__", checklist_html()),
        ("__BRANCHES__", branches),
    ]:
        page = page.replace(token, value)
    page = to_ascii(page)
    non_ascii = sorted({hex(ord(c)) for c in page if ord(c) > 127})
    if non_ascii:
        raise SystemExit("non-ASCII glyphs in output: %s" % non_ascii)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("wrote %s (%.1f KB, pure ASCII, %d cards)" % (OUT, os.path.getsize(OUT) / 1024, len(CARDS)))
    print("budget:", _B, "added", _ADD, "deleted", _DEL)


if __name__ == "__main__":
    build()
