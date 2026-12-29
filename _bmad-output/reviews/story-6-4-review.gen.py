#!/usr/bin/env python3
"""Story 6.4 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, worked-example chain strips (sequence-numbered
blocks coloured by zone, before/after rows, side branches beneath), an AC/test
traceability table and a reviewer checklist. Output is a pure-ASCII local file;
it is never uploaded.

Two repositories change in this story, each on `story-6-4-subgroup-support`
against its `main`. Both sides of every file are read with
`git show <ref>:<path>`, never from a working tree.

The footprint panel reads `story-6-4-review.footprint.json`, written by
`tools/footprint/footprint.py --json --base ...=main` (reference tier).

    python3 story-6-4-review.gen.py   ->   story-6-4-review.html
"""
import difflib
import json
import html
import os
import subprocess

ROOT = __file__.rsplit("/", 1)[0]
BRANCH = "story-6-4-subgroup-support"
REPOS = {
    "cfg": ("moonblokz-configuration", BRANCH, "8c223da"),
    "bc": ("moonblokz-blockchain", BRANCH, "353bf47"),
}
PRS = {"cfg": 7, "bc": 33}


def git(repo, *args):
    return subprocess.run(["git"] + list(args), cwd=os.path.join(ROOT, REPOS[repo][0]),
                          capture_output=True, text=True, check=True).stdout


HEADS = {k: v[1] for k, v in REPOS.items()}
BASES = {k: v[2] for k, v in REPOS.items()}
for _k in REPOS:
    # The stated base must be the branch's fork point from main.
    assert git(_k, "merge-base", "main", HEADS[_k]).strip().startswith(BASES[_k]), _k
OUT = os.path.join(ROOT, "story-6-4-review.html")
FOOTPRINT_JSON = os.path.join(ROOT, "story-6-4-review.footprint.json")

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
            return n - 1 if n > 1 and lines[n - 2].strip() == "#[cfg(test)]" else n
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


CSS = '<style>\n:root{\n  --bg:#eaeef4;--surface:#ffffff;--surface2:#f4f6fa;--ink:#1a2130;--muted:#5b6676;\n  --border:#d9dfe9;--accent:#4a5fd6;--accent-soft:#e7eafb;--faint:#9aa5b5;\n  --add-bg:#e4f5ea;--add-edge:#1f9350;--add-ink:#137a40;\n  --del-bg:#fdeaea;--del-edge:#d64545;--del-ink:#b33636;\n  --warn:#b7791f;--risk:#c23b3b;--ok:#1f9350;\n  --ui:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;\n  --mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;\n}\n@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){\n  --bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;\n  --border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;--faint:#6b7889;\n  --add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;\n  --del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;\n  --warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;\n}}\n:root[data-theme="dark"]{\n  --bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;\n  --border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;--faint:#6b7889;\n  --add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;\n  --del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;\n  --warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;\n}\n*{box-sizing:border-box}\nbody{margin:0;background:var(--bg);color:var(--ink);font-family:var(--ui);line-height:1.55;font-size:15px}\nh1,h2,h3,h4{margin:0;text-wrap:balance}\nh1{font-size:1.75rem;letter-spacing:-.02em}\nh2{font-size:1.2rem}h3{font-size:1.02rem}h4{font-size:.98rem}\np{margin:0 0 10px}\na{color:var(--accent)}\ncode{font-family:var(--mono);font-size:.87em}\n.mono{font-family:var(--mono);font-size:.84rem}\n.dim{color:var(--muted)}\n.layout{display:grid;grid-template-columns:250px minmax(0,1fr);gap:28px;\n  max-width:1360px;margin:0 auto;padding-inline:20px;padding-block:0 80px}\naside{position:sticky;top:env(safe-area-inset-top,0px);align-self:start;max-height:100vh;overflow-y:auto;\n  padding-block:22px;font-size:.84rem}\naside .side-h{font-size:.7rem;letter-spacing:.1em;text-transform:uppercase;color:var(--faint);\n  margin:16px 0 6px;font-weight:600}\naside ul{list-style:none;margin:0;padding:0;border-left:1px solid var(--border)}\naside li{margin:0}\naside a{display:block;padding:3px 10px;color:var(--muted);text-decoration:none;border-left:2px solid transparent;margin-left:-1px;overflow-wrap:anywhere}\naside a:hover{color:var(--ink)}\naside a.active{color:var(--accent);border-left-color:var(--accent);background:var(--accent-soft)}\nmain{min-width:0;padding-block:22px}\nsection.b{margin-top:38px}\nsection.b>h2{padding-bottom:6px;border-bottom:2px solid var(--accent);display:inline-block;margin-bottom:12px}\n.prose{max-width:74ch}\n.stats{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0 6px}\n.stat{background:var(--surface);border:1px solid var(--border);border-radius:5px;padding:8px 12px;min-width:120px;max-width:260px}\n.stat .k{display:block;font-size:.68rem;letter-spacing:.09em;text-transform:uppercase;color:var(--faint)}\n.stat .v{display:block;font-family:var(--mono);font-size:1.02rem;font-weight:600;font-variant-numeric:tabular-nums}\n.stat .n{display:block;font-size:.75rem;color:var(--muted)}\n.budget{margin-top:14px;max-width:74ch}\n.budget .bar{display:flex;height:12px;border-radius:3px;overflow:hidden;border:1px solid var(--border)}\n.seg.add{background:var(--add-edge)}.seg.doc{background:var(--accent)}\n.seg.test{background:var(--muted)}.seg.misc{background:var(--border)}\n.legend{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:7px;font-size:.78rem;color:var(--muted)}\n.lg i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px}\n.lg i.add{background:var(--add-edge)}.lg i.doc{background:var(--accent)}\n.lg i.test{background:var(--muted)}.lg i.misc{background:var(--border)}\n.budget .note{font-size:.8rem;color:var(--muted);margin-top:7px}\n.callout{background:var(--accent-soft);border:1px solid var(--border);border-left:3px solid var(--accent);\n  border-radius:4px;padding:10px 14px;margin-top:14px;max-width:74ch;font-size:.9rem}\ntable{border-collapse:collapse;width:100%;font-size:.88rem;margin-top:10px}\n.scroll{overflow-x:auto}\n#acs table,#tests table{min-width:1020px}\n#acs td:nth-child(2){min-width:230px}\n#acs td:last-child code,#tests td:first-child,#api td:first-child code{overflow-wrap:anywhere}\nth,td{text-align:left;vertical-align:top;padding:8px 11px;border-bottom:1px solid var(--border)}\nthead th{position:sticky;top:0;background:var(--bg);font-size:.7rem;letter-spacing:.09em;\n  text-transform:uppercase;color:var(--muted);z-index:2}\ntbody th{font-family:var(--mono);color:var(--accent);white-space:nowrap}\n.pill{white-space:nowrap;font-family:var(--mono);font-size:.72rem;border-radius:999px;padding:1px 8px;border:1px solid var(--border);color:var(--muted)}\n.pill.added{color:var(--ok);border-color:var(--add-edge)}\n.pill.modified{color:var(--warn);border-color:var(--warn)}\n.ruling{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--warn);\n  border-radius:4px;padding:12px 16px;margin-top:12px;max-width:80ch}\n.ruling header{display:flex;gap:9px;align-items:baseline;margin-bottom:5px;flex-wrap:wrap}\n.rid{font-family:var(--mono);font-size:.74rem;font-weight:700;color:var(--warn)}\n.ruling p{margin:0}\n.finding{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--muted);\n  border-radius:4px;padding:12px 16px;margin-top:12px;max-width:80ch}\n.finding.risk{border-left-color:var(--risk)}.finding.warn{border-left-color:var(--warn)}\n.finding.info{border-left-color:var(--accent)}\n.finding header{display:flex;gap:9px;align-items:baseline;flex-wrap:wrap;margin-bottom:6px}\n.fid{font-family:var(--mono);font-size:.74rem;font-weight:700;color:var(--muted)}\n.state{margin-left:auto;font-family:var(--mono);font-size:.72rem;border:1px solid var(--border);\n  border-radius:999px;padding:1px 9px;color:var(--ok)}\n.state.deferred{color:var(--warn)}.state.decided{color:var(--accent)}\n.res{margin-bottom:0}\n.lab{display:inline-block;font-size:.68rem;letter-spacing:.09em;text-transform:uppercase;color:var(--faint);\n  font-weight:600;margin-right:8px}\n.filesec{margin-top:34px}\n.fh{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:baseline;border-bottom:1px solid var(--border);\n  padding-bottom:7px;margin-bottom:6px}\n.fh h3{font-family:var(--mono)}\n.fh p{margin:0;color:var(--muted);font-size:.85rem;flex-basis:100%}\n.badge{font-family:var(--mono);font-size:.74rem;color:var(--muted);border:1px solid var(--border);\n  border-radius:999px;padding:1px 9px}\n.card{background:var(--surface);border:1px solid var(--border);border-radius:5px;margin-top:16px;overflow:hidden;\n  box-shadow:0 1px 2px rgba(0,0,0,.04)}\n.card>header{padding:12px 16px 0}\n.kicker{font-size:.68rem;letter-spacing:.1em;text-transform:uppercase;color:var(--faint);margin:0 0 2px;font-weight:600}\n.card h4{font-family:var(--mono);font-weight:600}\n.tags{display:flex;gap:6px;margin-top:7px;flex-wrap:wrap}\n.tag{font-family:var(--mono);font-size:.7rem;border-radius:3px;padding:1px 7px;border:1px solid var(--border);color:var(--muted)}\n.tag.add{color:var(--ok);border-color:var(--add-edge)}\n.tag.mod{color:var(--warn);border-color:var(--warn)}\n.tag.fr{color:var(--accent);border-color:var(--accent)}\n.expl{padding:10px 16px 12px;max-width:82ch}\n.expl p{margin:0 0 7px}\n.notes{margin:6px 0 0;padding-left:18px;font-size:.88rem;color:var(--muted)}\n.notes li{margin-bottom:4px}\n.scrutiny{display:flex;gap:9px;align-items:flex-start;margin-top:10px;padding:8px 11px;border-radius:4px;\n  font-size:.87rem;background:var(--surface2);border:1px solid var(--border)}\n.scrutiny .glyph{font-weight:700}\n.scrutiny.warn{border-color:var(--warn)}.scrutiny.warn .glyph{color:var(--warn)}\n.scrutiny.risk{border-color:var(--risk)}.scrutiny.risk .glyph{color:var(--risk)}\n.scrutiny.info{border-color:var(--accent)}.scrutiny.info .glyph{color:var(--accent)}\n.codewrap{border-top:1px solid var(--border);background:var(--surface2)}\n.cap{font-family:var(--mono);font-size:.74rem;color:var(--muted);padding:6px 16px;border-bottom:1px solid var(--border)}\n.code{overflow-x:auto;padding:8px 0;background:var(--surface)}\n.cl{font-family:var(--mono);font-size:12.5px;line-height:1.62;white-space:pre;\n  padding:0 16px 0 34px;position:relative;border-left:3px solid transparent}\n.cl::before{position:absolute;left:12px;color:var(--faint)}\n.cl.ctx::before{content:" "}\n.cl.add{background:var(--add-bg);border-left-color:var(--add-edge)}\n.cl.add::before{content:"+";color:var(--add-ink);font-weight:700}\n.cl.del{background:var(--del-bg);border-left-color:var(--del-edge)}\n.cl.del::before{content:"\\2212";color:var(--del-ink);font-weight:700}\n.cl.el{color:var(--faint);font-style:italic}\n.cl.el::before{content:"\\22EF"}\n.cl[data-tip]{cursor:help}\n.cl[data-tip]::after{content:"\\25CF";position:absolute;right:12px;color:var(--accent);font-size:8px;opacity:.6}\n.dia{margin:16px 0 0;background:var(--surface);border:1px solid var(--border);border-radius:5px;padding:14px 16px}\n.dia-h{font-size:.92rem;font-weight:600;margin-bottom:8px}\n.dia-c{font-size:.82rem;color:var(--muted);margin-top:8px;max-width:90ch}\n.strip-wrap{overflow-x:auto}\n.strip-legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:.78rem;color:var(--muted);margin:2px 0 12px}\n.strip-legend i{display:inline-block;width:12px;height:12px;border-radius:2px;margin-right:6px;vertical-align:-1px;border:1px solid var(--border)}\n.strip-legend i.z-rel{background:var(--surface2);border-style:dashed}\n.strip-legend i.z-hor{background:var(--surface);border:2px solid var(--warn)}\n.strip-legend i.z-win{background:var(--accent-soft);border-color:var(--accent)}\n.strip-legend i.z-new{background:var(--add-bg);border-color:var(--add-edge)}\n.strip-legend i.z-bnd{background:none;border:none;border-left:2px dashed var(--accent);border-radius:0}\n.strip-h{font-size:.84rem;font-weight:600;margin:12px 0 6px}\n.strip{display:grid;grid-template-columns:repeat(8,minmax(58px,1fr));gap:6px;min-width:520px}\n.strip.forks{margin-top:6px}\n.sc{position:relative;font-family:var(--mono);font-size:.9rem;font-weight:600;text-align:center;padding:7px 2px 5px;border-radius:4px;border:1px solid var(--border);background:var(--surface);font-variant-numeric:tabular-nums;line-height:1.25}\n.sc small{display:block;font-family:var(--ui);font-weight:500;font-size:.66rem;letter-spacing:.04em;color:var(--muted);text-transform:uppercase}\n.sc.z-rel{background:var(--surface2);border-style:dashed;color:var(--faint)}\n.sc.z-hor{border:2px solid var(--warn)}\n.sc.z-win{background:var(--accent-soft);border-color:var(--accent)}\n.sc.z-new{background:var(--add-bg);border-color:var(--add-edge)}\n.sc.z-empty{border:none;background:none}\n.sc.bnd::before{content:\"\";position:absolute;left:-5px;top:-6px;bottom:-6px;border-left:2px dashed var(--accent)}\n.sc.fork{font-size:.84rem;border-style:solid}\n.sc.fork.keep{background:var(--surface);border-color:var(--add-edge)}\n.sc.fork.gone{background:var(--del-bg);border-color:var(--del-edge);color:var(--del-ink);text-decoration:line-through}\n.sc.fork.gone small{text-decoration:none;color:var(--del-ink)}\n.sc.fork.undone{background:var(--surface2);border:1px dashed var(--muted);color:var(--muted)}\n.strip-legend i.z-und{background:var(--surface2);border:1px dashed var(--muted)}\n.strip-legend i.z-del{background:var(--del-bg);border-color:var(--del-edge)}\n.sc[data-tip]{cursor:help}\nol.steps{margin:14px 0 0;padding-left:20px;max-width:90ch;font-size:.9rem}\nol.steps li{margin-bottom:6px}\ntable.sites{margin-top:12px;font-size:.84rem}\n.mermaid{margin:0;overflow-x:auto;font-family:var(--mono);font-size:.78rem;color:var(--muted)}\n.dia-svg{overflow-x:auto;text-align:center}\n.dia-svg svg{max-width:100%;height:auto}\n#tip{position:fixed;z-index:60;max-width:340px;background:var(--surface);color:var(--ink);\n  border:1px solid var(--border);border-radius:4px;padding:7px 10px;font-size:.82rem;\n  box-shadow:0 6px 18px rgba(0,0,0,.18);pointer-events:none;display:none;line-height:1.45}\nol.checklist{list-style:none;padding:0;margin:0;max-width:80ch}\nol.checklist li{margin-bottom:8px}\nol.checklist label{display:flex;gap:10px;align-items:flex-start;cursor:pointer}\nol.checklist input{margin-top:5px}\nol.checklist .done{text-decoration:line-through;color:var(--muted)}\nfooter{margin-top:52px;padding-top:16px;border-top:1px solid var(--border);color:var(--muted);\n  font-size:.82rem;max-width:74ch}\n@media (max-width:900px){\n  .layout{grid-template-columns:1fr;padding-inline:16px}\n  aside{position:static;max-height:none;border-bottom:1px solid var(--border)}\n}\n@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}\n</style>'

SCRIPTS = '<script type="module">\nimport mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";\nconst root = document.documentElement;\nconst v = n => getComputedStyle(root).getPropertyValue(n).trim();\nlet gen = 0;\nfunction renderDiagrams(){\n  const my = ++gen;\n  mermaid.initialize({startOnLoad:false, theme:"base", securityLevel:"loose",\n    flowchart:{htmlLabels:true, useMaxWidth:true},\n    themeVariables:{\n      background:v("--surface"), mainBkg:v("--surface2"), primaryColor:v("--surface2"),\n      primaryTextColor:v("--ink"), primaryBorderColor:v("--border"), nodeBorder:v("--border"),\n      lineColor:v("--muted"), textColor:v("--ink"), edgeLabelBackground:v("--surface"),\n      fontFamily:"ui-monospace, SF Mono, Menlo, Consolas, monospace", fontSize:"13px"\n    },\n    themeCSS:".arrowheadPath{fill:"+v("--muted")+";stroke:"+v("--muted")+"} .edgeLabel{color:"+v("--ink")+"}"\n  });\n  document.querySelectorAll("pre.mermaid").forEach(async (pre, i) => {\n    const src = pre.dataset.src || pre.textContent;\n    pre.dataset.src = src;\n    const holder = pre.nextElementSibling && pre.nextElementSibling.classList.contains("dia-svg")\n      ? pre.nextElementSibling\n      : pre.insertAdjacentElement("afterend", Object.assign(document.createElement("div"), {className:"dia-svg"}));\n    try {\n      const {svg} = await mermaid.render("m"+i+"-"+my, src);\n      if (my !== gen) return;\n      holder.innerHTML = svg;\n      pre.style.display = "none";\n    } catch (e) {\n      holder.innerHTML = "";\n      pre.style.display = "";   /* leave the source visible rather than an empty box */\n    }\n  });\n}\nrenderDiagrams();\nmatchMedia("(prefers-color-scheme:dark)").addEventListener("change", renderDiagrams);\nnew MutationObserver(renderDiagrams).observe(root, {attributes:true, attributeFilter:["data-theme"]});\n</script>\n<script>\n/* scrollspy */\nconst links = [...document.querySelectorAll("aside a")];\nconst byId = new Map(links.map(a => [a.getAttribute("href").slice(1), a]));\nconst spy = new IntersectionObserver(es => {\n  es.forEach(e => {\n    const a = byId.get(e.target.id);\n    if (!a) return;\n    if (e.isIntersecting) { links.forEach(x => x.classList.remove("active")); a.classList.add("active"); }\n  });\n}, {rootMargin:"-10% 0px -75% 0px"});\ndocument.querySelectorAll("section[id], article.card[id]").forEach(s => spy.observe(s));\n\n/* tooltip */\nconst tip = document.getElementById("tip");\ndocument.addEventListener("mouseover", e => {\n  const el = e.target.closest("[data-tip]");\n  if (!el) return;\n  tip.textContent = el.getAttribute("data-tip");\n  tip.style.display = "block";\n  const r = tip.getBoundingClientRect();\n  let x = e.clientX + 14, y = e.clientY + 16;\n  if (x + r.width > innerWidth - 12) x = innerWidth - r.width - 12;\n  if (y + r.height > innerHeight - 12) y = e.clientY - r.height - 12;\n  tip.style.left = x + "px"; tip.style.top = y + "px";\n});\ndocument.addEventListener("mouseout", e => {\n  if (e.target.closest("[data-tip]")) tip.style.display = "none";\n});\n\n/* checklist */\ndocument.querySelectorAll("ol.checklist input").forEach(cb => {\n  cb.addEventListener("change", () => cb.nextElementSibling.classList.toggle("done", cb.checked));\n});\n</script>\n'

# ---------------------------------------------------------------------------
# Story content
#
# Rule (skill, "Say what an identifier means"): every invariant, decision,
# risk or requirement number is preceded by its short content; the number is
# only a secondary reference in parentheses or a tooltip.
# ---------------------------------------------------------------------------

def numstat(repo, rel):
    out = git(repo, "diff", "--numstat", "%s..%s" % (BASES[repo], HEADS[repo]), "--", rel).split()
    return int(out[0]), int(out[1])


def badge(repo, rel):
    a, d = numstat(repo, rel)
    return "+%d / &#x2212;%d" % (a, d) if d else "+%d" % a


def line_budget():
    """Split every added line of the two diffs, as the skill's awk pass does.

    Test code: a `src/tests.rs` file, or a line at or below the file's `mod tests`.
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
                elif rel.endswith("src/tests.rs") or (limit and n >= limit):
                    cats["test"] += 1
                elif s.startswith(("///", "//!")):
                    cats["doc"] += 1
                elif s == "" or s.startswith("//") or s.startswith("#[") or s == "#" or s.startswith("# "):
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
    ("story", "6.4", "deterministic ADR-015 subgroup, FR12 endorsement eligibility and the support message"),
    ("repos", "2 + KB", "configuration (+ encoder) #7, blockchain #33; knowledge base moonblokz-info #70"),
    ("lines", "+%d / &#x2212;%d" % (_ADD, _DEL), "%d of the additions are test code" % _B["test"]),
    ("tests", "355 &#x2192; 393", "blockchain <code>--lib</code>; configuration 68 &#x2192; 67 (+1 doctest), "
                                  "config-encoder 24, vote 58 (unchanged)"),
    ("clippy", "0 new", "<code>--all-targets -D warnings</code> and <code>cargo fmt --check</code> in each touched repo"),
    ("new unsafe", "1", "<code>ActiveSetCounter::init</code> (in-place zeroing, <code>write_bytes</code>); "
                        "<code>cargo +nightly miri test init_</code>: 6 passed"),
    ("public API", "+1 type, +1 variant", "<code>SupportMessage</code>, <code>AcceptedAndSendSupport</code>; configuration: "
                                         "one accessor and one constant retired"),
    ("static RAM", "+2216&#xA0;B", "active-set counter 2000 + its tail creator 4 + ring 208 + floor 4"),
    ("production emission", "none yet", "the grace seam returns <code>false</code> until Story 8.5"),
]

BUDGET = [
    ("production logic", _B["logic"], "add"),
    ("doc-comments", _B["doc"], "doc"),
    ("test code", _B["test"], "test"),
    ("comments / blank / attrs", _B["misc"], "misc"),
    ("markdown docs (not carded)", _B["md"], "md"),
]

RULINGS = [
    ("D1 &#xB7; DEC-212", "The seed&#x2019;s circulating currency is a fixed stub until Story 7.6",
     "<code>circulating_currency_at</code> returns <code>CIRCULATING_CURRENCY_STUB = 0</code> at every position, so the "
     "subgroup and its tests run; until then the seed varies only with <code>p</code> and the proposer and is grindable "
     "(the pre-DEC-192 state of AR-013), the same on every node. Story 7.6 replaces the body and must land before 8.5 "
     "enables production emission. Ratified in this modified form (the recommendation was a <code>None</code> seam)."),
    ("D2 &#xB7; DEC-213", "The active set <code>A</code> is the specified per-node appearance counter",
     "<code>[u16; MAX_NODES]</code> (2&#xA0;KB at 1000 nodes) plus the tail&#x2019;s creator, maintained at the window "
     "events from reads they already do, built by one window walk at every ready entry; creators only in 6.4. The "
     "<code>W</code>-read walk per evaluation was the rejected alternative (DEC-139: keep a specified incremental "
     "mechanism). Signers in <code>A</code> are the new open item O-037 (owner 6.6)."),
    ("D3 &#xB7; DEC-214", "Evaluate once at the end of <code>receive_block</code>; <code>u</code> from a validated header; "
     "a boolean grace seam; the sibling&#x2019;s signature at Tier&#xA0;1",
     "<code>u</code> (the originally-top creator at <code>p &#x2212; 1</code>) is <code>x</code>&#x2019;s own "
     "<code>first_voted_node</code> in shape (a), <code>d</code>&#x2019;s in shape (b), sound above the support floor. "
     "<code>grace_admits(creator)</code> replaces DEC-200&#x2019;s <code>expansion_rank()</code> seam; Story 8.5 implements "
     "it. Tier&#xA0;1&#x2019;s branch-independent-key bound becomes the parent&#x2019;s sequence for a block on a flagged "
     "active-chain parent (amends DEC-157)."),
    ("D4 &#xB7; DEC-215", "<code>SupportMessage</code> is owned; <code>ReceiveBlockOutcome</code> gets no lifetime",
     "108&#xA0;B on Schnorr, carried only on <code>receive_block</code>&#x2019;s return, instead of a 113&#xA0;B static "
     "scratch buffer plus a lifetime on every caller. <code>SupportView</code> stays the name of 6.5&#x2019;s inbound view "
     "(amends architecture &#xA7;3.2)."),
    ("D5 &#xB7; DEC-216", "An approved deviation outweighs every normal block at <code>p</code>, and each later grace round "
     "strictly more &#x2014; knowledge base only, no 6.4 code",
     "Ratified 2026-11-10 as <code>B_k = h&#xB7;(cvf + 1) + &#x3A3;<sub>j=0..k</sub>(s_j + 1)</code>; <b>amended 2026-11-12</b> "
     "after the code review to <code>B_k = h&#xB7;&#x3A3;<sub>j=0..k</sub>(s_j + vs)</code> (<code>vs</code> = "
     "<code>vote_scale</code>, one credit), <code>supporter_vote_sum = B_k &#x2212; cv(d)</code>: with <code>h</code> on every "
     "term an adjacent cartel needs about <code>h</code> accomplice blocks again (DEC-183&#x2019;s bound) to make a late "
     "earlier-round evidence win. The formula lives only in the KB; Stories 6.6 and 6.7 build and validate it."),
    ("D6 &#xB7; DEC-217", "ID 5 is registered as <code>mining_reward</code> now (a data row only)",
     "<code>u32</code>, literal or program, default 0; no accessor and no check until Story 7.2. Keeps the registry dense and "
     "positional instead of adding an unallocated-slot mechanism 7.2 would delete again."),
    ("D7 &#xB7; DEC-218", "Byte encodings: integers little-endian, ASCII tags unterminated, <code>mod 2<sup>32</sup></code> = "
     "the digest&#x2019;s last four bytes, big-endian",
     "Seed <code>&quot;MBSEED&quot; &#x2016; p u32 &#x2016; currency u64 &#x2016; proposer u32</code> (22&#xA0;B); node value "
     "<code>seed &#x2016; id u32</code> (36&#xA0;B); support <code>&quot;MBSUP&quot; &#x2016; proposer u32 &#x2016; p u32 "
     "&#x2016; hash[32]</code> (45&#xA0;B). Follows the KB&#x2019;s &#x201C;digest as a big-endian number&#x201D; rule, not "
     "the epics note&#x2019;s first-four-bytes LE."),
    ("D8 &#xB7; DEC-219", "The non-conflict ring keys on the hash&#x2019;s first four bytes; one monotone support floor "
     "<code>F</code>; same-<code>p</code> reuse; never cleared",
     "<code>F</code> is raised to the head at every ready entry and to <code>S_head &#x2212; H</code> at every evaluation; "
     "no support at <code>p &#x2264; F</code>, and an entry at <code>s &#x2264; F</code> is resolved. A full ring reuses a "
     "live support entry at the same <code>p</code> for another proposer (the residual is a twin, FR70 evidence) before it "
     "abstains, so 16 failed grace rounds in a small network cannot stall the chain. Amends DEC-198."),
    ("D9", "Scope: what 6.4 does not build",
     "The evidence half of the resolution stop, signers and FR72 / late-node exclusions in <code>A</code>, "
     "<code>supporter_vote_sum</code> (6.6 / 6.7 / 6.13 / 7.2); the grace-expiry re-evaluation and a <code>TickOutcome</code> "
     "support variant (8.5); support intake and the radio layout (6.5). Recorded in <code>epics.md</code>, not a register row."),
]


# ---------------------------------------------------------------------------
# Worked-example strips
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


_SUPPORT_BASE = [
    _c("0", "node 0", "z-win", "Genesis block #0 by node 0 (process_genesis); node 0's seed source."),
    _c("1", "node 0", "z-win", "Genesis block #1 by node 0: the chain configuration (W = 16 on these tests)."),
    _c("2", "node 0", "z-win", "a2 by node 0: registers nodes 1 to 5."),
    _c("3", "node 1", "z-win", "a3 by node 1: one credit for node 4."),
    _c("4", "node 4", "z-win", "a4 by node 4: three credits for node 1."),
    _c("5", "node 3", "z-win", "a5 by node 3: one credit for node 5. This is p - 1: node 1 tops the creator order here, "
                               "so u = node 1. A at #5 = {0, 1, 3, 4}; node 2 is registered but never creates.",
       "p &#x2212; 1"),
]

D_SHAPES = "HTML:" + '<div class="strip-wrap">' + (
    '<div class="strip-legend"><span class="lg"><i class="z-win"></i>active window (growth phase: all of it)</span>'
    '<span class="lg"><i class="z-new"></i><code>x</code>, the candidate</span>'
    '<span class="lg"><i class="z-dev"></i><code>d</code>, another proposer&#x2019;s active deviation</span>'
    '<span class="lg"><i class="z-side"></i>side block</span>'
    '<span class="lg"><i class="z-oth"></i>a block that makes <code>x</code> ineligible</span></div>'
) + "".join([
    _h("(a) <code>d = x</code> &#x2014; node 4&#x2019;s deviation extends the head (<code>a_direct_deviation_is_endorsed</code>, "
       "local node 3)"),
    _strip(_SUPPORT_BASE + [
        _c("6", "node 4", "z-new", "x: node 4's deviation at p = 6 on #5. Its header names first_voted_node = 1, the top at #5 "
                                   "(Tier 3 checked it with a complete projection). It extends the head, so it is active: "
                                   "d = x, and u is read from x's own header.", "x = d &#xB7; u=1"),
        _E], 8),
    _h("(b) <code>d &#x2260; x</code> &#x2014; node 5&#x2019;s approval-less deviation <code>d</code> is active; node 2&#x2019;s "
       "sibling <code>x</code> stays a side block (<code>a_sibling_of_an_approval_less_deviation_is_endorsed</code>)"),
    _strip(_SUPPORT_BASE + [
        _c("6", "node 5", "z-dev", "d: node 5's deviation at 6, active (heavier). Validated, so its first_voted_node = 1 gives "
                                   "u. It must be another proposer's (5 != 2: not a twin), itself a deviation (5 != u) and "
                                   "approval-less.", "d &#xB7; u=1"),
        _E], 8),
    _strip([_E] * 6 + [
        _c("6&#x2032;", "node 2", "z-side", "x: node 2's lighter sibling on #5, a side block (Tier 2 only). Tier 1 verified its "
                                            "signature against the key at #5 (D3), so it carries the verified bit. Its own "
                                            "first_voted_node must also name u = 1 (review patch).", "x"),
        _E], 8, forks=True),
    _h("(b) refused &#x2014; a block above <code>p</code> by another creator "
       "(<code>no_support_with_another_creator_above_p</code>)"),
    _strip(_SUPPORT_BASE + [
        _c("6", "node 5", "z-dev", "d, as above.", "d"),
        _c("7", "node 3", "z-oth", "A block above p by node 3. Every active block in (p, S_head] must be by d's creator and "
                                   "carry no approval payload (FR27 is enforced only from 6.7), so x gets no support. A #7 by "
                                   "node 5 itself would keep x eligible.", "&#x2260; d&#x2019;s creator")], 8),
    _strip([_E] * 6 + [_c("6&#x2032;", "node 2", "z-side", "The same sibling x: no support now.", "x"), _E], 8, forks=True),
]) + "</div>" + (
    '<div class="scroll"><table class="sites"><thead><tr><th></th><th>(a) <code>d = x</code></th>'
    '<th>(b) <code>d &#x2260; x</code></th></tr></thead><tbody>'
    '<tr><td><code>u</code>, the originally-top creator at <code>p &#x2212; 1</code></td><td><code>x.first_voted_node</code> '
    '= 1</td><td><code>d.first_voted_node</code> = 1, and <code>x.first_voted_node</code> must equal it</td></tr>'
    '<tr><td>deviation</td><td><code>x</code> by 4 &#x2260; <code>u</code></td><td><code>x</code> by 2 &#x2260; <code>u</code>; '
    '<code>d</code> by 5 &#x2260; 2 and &#x2260; <code>u</code></td></tr>'
    '<tr><td><code>A</code> at <code>p &#x2212; 1</code> (#5)</td><td>{0, 1, 3, 4}</td><td>{0, 1, 3, 4} &#x2014; node 5 is in '
    'the counter at the head only through <code>d</code>, which the correction removes</td></tr>'
    '<tr><td><code>A&#x2032; = A \\ {proposer, u}</code></td><td>{0, 3}</td><td>{0, 3, 4}</td></tr>'
    '<tr><td><code>r_eff</code>, <code>m</code> (<code>required_support</code> 40)</td><td>min(40, 2) = 2; min(3, 2) = 2</td>'
    '<td>min(40, 2) = 2; min(3, 3) = 3</td></tr>'
    '<tr><td>local node 3</td><td class="ok">in the subgroup: endorses</td><td class="ok">in the subgroup: endorses</td></tr>'
    '</tbody></table></div>')

_LONG_TIPS = {
    0: "Genesis #0 by node 0.", 1: "Genesis #1 by node 0: the chain configuration, W = 8, H = 1.",
    2: "a2 by node 0: registers nodes 1 to 5.", 3: "a3 by node 1.", 4: "a4 by node 4: node 4's only block in the window of #11.",
    5: "a5 by node 3.", 6: "a6 by node 2: one credit for node 3.", 7: "a7 by node 5: one credit for node 2.",
    8: "r8 by node 0: balance replay of node 0 (it dropped #0).", 9: "r9 by node 3: chain-configuration replay (it dropped #1).",
    10: "r10 by node 0: balance replay of nodes 1 to 5 (it dropped #2).",
    11: "a11 by node 3: one credit for node 1. The head before x arrives, and p - 1 = 11. u = node 1 (the top at #11).",
}
_LONG_CREATOR = {0: 0, 1: 0, 2: 0, 3: 1, 4: 4, 5: 3, 6: 2, 7: 5, 8: 0, 9: 3, 10: 0, 11: 3}


def _long_row(zone_of, extra=None, role=None):
    cells = []
    for s in range(12):
        cls = zone_of(s)
        cells.append(_c(str(s), "node %d" % _LONG_CREATOR[s], cls,
                        (extra or {}).get(s, _LONG_TIPS[s]), (role or {}).get(s, "")))
    return cells


def _z_before(s):
    return "z-rel" if s <= 2 else ("z-hor" if s == 3 else "z-win")


def _z_after(s):
    return "z-rel" if s <= 3 else ("z-hor" if s == 4 else "z-win")


def _z_parent(s):
    return "z-rel" if s <= 3 else ("c-ret" if s == 4 else "z-win")


D_PARENT = "HTML:" + '<div class="strip-wrap">' + (
    '<div class="strip-legend"><span class="lg"><i class="z-rel"></i>released</span>'
    '<span class="lg"><i class="z-hor"></i>verification horizon (retained below the tail)</span>'
    '<span class="lg"><i class="z-win"></i>window <code>[S_tail, S_head]</code></span>'
    '<span class="lg"><i class="z-new"></i><code>x</code>, the new head</span>'
    '<span class="lg"><i class="c-leave"></i>above <code>p &#x2212; 1</code>: leaves (&#x2212;1)</span>'
    '<span class="lg"><i class="c-ret"></i>dropped by those blocks: returns (+1)</span></div>'
) + "".join([
    _h("1. Before: head #11, <code>W = 8</code>, <code>H = 1</code> &#x2014; window [4..11], horizon #3 "
       "(<code>long_support_chain</code>, local node 4)"),
    _strip(_long_row(_z_before, role={4: "tail", 11: "head &#xB7; p&#x2212;1"}) + [_E], 13),
    _h("2. Node 2&#x2019;s deviation <code>x</code> at <code>p = 12</code> extends the head: the tail advances to #5 and #4 "
       "drops into the horizon"),
    _strip(_long_row(_z_after, extra={4: "a4 by node 4: dropped by x into the horizon. The counter removed node 4 "
                                         "(advance_tail with the cached tail creator); node 4's count at the head is 0.",
                                      3: "a3 by node 1: released (H = 1 keeps only one block below the tail)."},
                     role={4: "dropped", 5: "tail"}) +
           [_c("12", "node 2", "z-new", "x: node 2's deviation at p = 12, first_voted_node = 1 = u. The counter now covers "
                                        "the window [5..12].", "x &#xB7; head")], 13),
    _h("3. <code>A</code> at <code>p &#x2212; 1</code>, rebuilt arithmetically from the head&#x2019;s counter: the "
       "<code>above = 1</code> block in <code>[p, S_head]</code> leaves, the block it dropped "
       "(<code>[p &#x2212; W, S_head &#x2212; W]</code> = #4) returns"),
    _strip(_long_row(_z_parent, extra={4: "Returns: read back from the horizon (one header read, header_at). Its creator "
                                          "node 4 is not creator_d, so returned[4] = true in the transient "
                                          "[bool; MAX_NODES] - the counter itself is never written."},
                     role={4: "+1 node 4", 11: "p&#x2212;1"}) +
           [_c("12", "node 2", "c-leave", "x is above p - 1: its creator is creator_d (shape (a): x's own), so it is "
                                          "taken off node 2's count: in_set_at_parent(2) = count 2 + returning_d 0 > above 1.",
               "&#x2212;1 node 2")], 13),
]) + "</div>" + (
    '<div class="scroll"><table class="sites"><thead><tr><th>Node</th><th class="num">Counter at the head<br/>[5..12]</th>'
    '<th class="num">Correction</th><th class="num"><code>A</code> at <code>p &#x2212; 1</code><br/>[4..11]</th>'
    '<th>In <code>A&#x2032;</code>?</th></tr></thead><tbody>'
    '<tr><td>0</td><td class="num">2 (#8, #10)</td><td class="num">&#x2014;</td><td class="num">2</td><td class="ok">yes</td></tr>'
    '<tr><td>1 (<code>u</code>)</td><td class="num">0</td><td class="num">&#x2014;</td><td class="num">0</td>'
    '<td class="no">excluded (<code>u</code>; its #3 is outside both windows)</td></tr>'
    '<tr><td>2 (proposer)</td><td class="num">2 (#6, #12)</td><td class="num">&#x2212;1 (#12)</td><td class="num">1</td>'
    '<td class="no">excluded (proposer)</td></tr>'
    '<tr><td>3</td><td class="num">3 (#5, #9, #11)</td><td class="num">&#x2014;</td><td class="num">3</td><td class="ok">yes</td></tr>'
    '<tr><td><b>4 (local)</b></td><td class="num">0</td><td class="num">+1 (#4)</td><td class="num">1</td>'
    '<td class="ok"><b>yes &#x2014; only through the returning block</b></td></tr>'
    '<tr><td>5</td><td class="num">1 (#7)</td><td class="num">&#x2014;</td><td class="num">1</td><td class="ok">yes</td></tr>'
    '</tbody></table></div>'
    '<ol class="steps"><li><code>|A&#x2032;| = 4</code> &#x2192; <code>r_eff = min(40, &#x230A;4/2&#x230B; + 1) = 3</code>, '
    '<code>m = min(5, 4) = 4</code>: every member of <code>A&#x2032;</code> is in the subgroup, so node 4 endorses '
    '(<code>a_dropped_block_returns_its_creator_to_the_parent_window</code>). Without the returning half, node 4 would '
    'count 0 and stay silent: that is negative check M7.</li>'
    '<li>The <code>returning_d</code> branch (<code>a_returning_block_of_ds_creator_keeps_it_in_the_parent_window</code>): '
    'if node 4 itself had made <code>d</code> at 12 (and node 2&#x2019;s <code>x</code> were its sibling), node 4 counts 1 '
    'at the head (<code>d</code>); <code>d</code> leaves and #4 returns, counted in <code>returning_d</code>: '
    '<code>1 + 1 &gt; above = 1</code>, so node 4 is still in <code>A</code> at #11 and endorses <code>x</code>.</li>'
    '<li>Why the range is exact: check 1 guarantees <code>p + H &gt; S_head</code>, so the returning blocks '
    '<code>[p &#x2212; W, S_head &#x2212; W]</code> are retained (horizon), and the physical window is always '
    '<code>[max(0, S_head &#x2212; W + 1), S_head]</code> &#x2014; no switch shortens a matured window (DEC-209), the '
    'dismissed review decision.</li></ol>')


def _r(cls, top, sub="", tip=""):
    t = (' data-tip="%s"' % tip) if tip else ""
    return '<div class="rs %s"%s>%s<small>%s</small></div>' % (cls, t, top, sub or "&#xA0;")


def _ring(cells):
    idx = "".join('<div>slot %d</div>' % i for i in range(16))
    return '<div class="ring ringidx">%s</div><div class="ring">%s</div>' % (idx, "".join(cells))


_RING_A = [
    ("r-res", "n3&#xB7;38", "resolved", "s = 38 <= F = 40: resolved. Intake refuses every block at 38 (FR58), so the slot is free."),
    ("r-res", "n4&#xB7;40", "resolved", "s = 40 <= F: resolved, free."),
    ("r-empty", "&#x2014;", "empty", "Never used (kind 0xFF)."),
    ("r-live", "n2&#xB7;41", "", ""), ("r-live", "n5&#xB7;41", "", ""), ("r-live", "n2&#xB7;42", "", ""),
    ("r-live", "n6&#xB7;42", "", ""), ("r-live", "n3&#xB7;43", "", ""), ("r-live", "n5&#xB7;43", "", ""),
    ("r-live", "n2&#xB7;44", "", ""), ("r-live", "n4&#xB7;44", "", ""), ("r-live", "n6&#xB7;44", "", ""),
    ("r-live", "n3&#xB7;45", "", ""),
    ("r-live", "n5&#xB7;45", "key A", "A live support for node 5 at 45 whose block hash starts with key A."),
    ("r-live", "n2&#xB7;46", "", ""), ("r-live", "n6&#xB7;46", "", ""),
]


def _ring_row(over):
    cells = []
    for i, (cls, top, sub, tip) in enumerate(_RING_A):
        cls, top, sub, tip = over.get(i, (cls, top, sub, tip))
        cells.append(_r(cls, top, sub, tip))
    return cells


D_RING = "HTML:" + '<div class="strip-wrap">' + (
    '<div class="strip-legend"><span class="lg"><i class="r-empty"></i>empty</span>'
    '<span class="lg"><i class="r-res"></i>resolved: <code>s &#x2264; F</code> (free)</span>'
    '<span class="lg"><i class="r-live"></i>live support <code>node&#xB7;p</code></span>'
    '<span class="lg"><i class="r-new"></i>just recorded</span>'
    '<span class="lg"><i class="r-reuse"></i>reused live slot (same <code>p</code>, other proposer)</span></div>'
    ) + "".join([
    _h("1. The ring with <code>F = 40</code>: two resolved slots, one empty, thirteen live entries (16 &#xD7; 13&#xA0;B = "
       "208&#xA0;B, packed <code>kind &#x2016; proposer &#x2016; p &#x2016; key</code>)"),
    _ring(_ring_row({})),
    _h("2. Support for node 7 at <code>p = 46</code>: <code>check</code> finds no live <code>(support, 7, 46)</code>; "
       "<code>insert</code> takes the first free slot &#x2014; slot 0, resolved"),
    _ring(_ring_row({0: ("r-new", "n7&#xB7;46", "new", "insert: the first slot with kind 0xFF or s <= F. Slot 0 (s = 38) "
                                                      "comes before the empty slot 2.")})),
    _h("3. Later every slot is live (slots 1, 2 now hold <code>n3&#xB7;46</code>, <code>n4&#xB7;47</code>). Support for node 8 "
       "at 46: no free slot, so the first live support entry at 46 for another proposer is reused"),
    _ring(_ring_row({0: ("r-reuse", "n8&#xB7;46", "was n7", "Same-p reuse (D8): a live support entry with the same sequence "
                                                          "46 and a different proposer. The evicted node 7 could now only get "
                                                          "a second variant at 46 endorsed - a twin, FR70 evidence against node 7."),
                     1: ("r-live", "n3&#xB7;46", "", ""), 2: ("r-live", "n4&#xB7;47", "", "")})),
]) + "</div>" + (
    '<ol class="steps">'
    '<li><b>Re-send:</b> node 5&#x2019;s same block at 45 (key A) again &#x2192; <code>RingCheck::SameBlock</code>: the '
    'support is signed and sent again, the ring is unchanged (FR26 relay dedupe drops duplicates).</li>'
    '<li><b>Conflict:</b> another block by node 5 at 45 (key B) &#x2192; <code>RingCheck::Conflict</code>: no support. '
    'The key is the hash&#x2019;s first four bytes (D8), compared only when <code>(kind, proposer, p)</code> match.</li>'
    '<li><b>Abstain:</b> with the ring of row 3, support for node 8 at 48 &#x2192; no free slot and no live entry at 48: '
    '<code>insert</code> returns <code>false</code> and the node gives no support. An entry at another sequence, or the '
    'same <code>(proposer, p)</code>, is never overwritten (DEC-198).</li>'
    '<li><b>The floor only rises:</b> each evaluation first sets <code>F = max(F, S_head &#x2212; H)</code> and each ready '
    'entry <code>F = max(F, head)</code>. A DEC-205 re-entry to collecting that comes back on head 39 leaves <code>F = 40</code> '
    '&#x2014; the ring is never cleared, so 41..47 stay guarded; with <code>S_head = 47</code>, <code>H = 5</code> a later '
    'evaluation raises <code>F</code> to 42, and the entries at 41 and 42 become free. A restart is a fresh '
    '<code>init</code>: empty ring, <code>F = 0</code> until the ready entry raises it to the head (DEC-198).</li></ol>')

D_CHECKS = "HTML:" + (
    '<ol class="pipe">'
    '<li><span class="ram">RAM</span><b>Live sequence.</b> Raise <code>F</code> to <code>S_head &#x2212; H</code> as soon as '
    'the head and <code>H</code> are known, before the other early returns; then require Ready, a valid counter, a held configuration and <code>p &gt; F</code>. Implies '
    '<code>p + H &gt; S_head</code>.</li>'
    '<li><span class="ram">RAM</span><b>Grace.</b> <code>grace_admits(x.creator)</code> &#x2014; <code>false</code> in '
    'production until Story 8.5, so production stops here with no read.</li>'
    '<li><span class="ram">RAM</span><b>Non-conflict and the verified bit.</b> No live ring entry for '
    '<code>(support, proposer, p)</code> with another key; <code>x</code> signature-verified at Tier&#xA0;1; its parent '
    'is the flagged active block at <code>p &#x2212; 1</code>.</li>'
    '<li><span class="ram">RAM</span><b>Nothing due at the head.</b> The block the next extension would drop '
    '(<code>dropped_by_extension</code>, shared with the FR48 gate) classifies to no obligation; nothing is due in the '
    'growth phase.</li>'
    '<li><span class="io">reads</span><b>Shape and <code>u</code>.</b> <code>d = ancestor_at(head, p)</code>; '
    '<code>d</code>&#x2019;s header (shape b) and the at most <code>H &#x2212; 1</code> blocks above <code>p</code> &#x2014; '
    'the first storage reads.</li>'
    '<li><span class="io">reads</span><b>Resolution stop.</b> No other retained block at <code>p</code> on <code>p &#x2212; 1</code> '
    'created by <code>u</code>: a RAM scan of the table, one header read per sibling.</li>'
    '<li><span class="io">reads</span><b><code>A&#x2032;</code> and the subgroup.</b> The <code>p &#x2212; 1</code> correction '
    '(at most <code>H</code> horizon reads), <code>|A&#x2032;|</code> hashes for the rank count; then record in the ring and '
    'sign in its own frame.</li></ol>')

DIAGRAMS = [
    ("d-shapes", "Shapes (a) and (b): which block is d, where u comes from, and who may build above p", D_SHAPES,
     "The fixture of the integration tests (<code>support_chain</code>, <code>W = 16</code>, still in its growth phase). "
     "<code>u</code> is never computed from vote state here (D3): it is read from a header that passed the vote check "
     "with a complete projection, which the support floor guarantees for every block above it. Hover a block for its role."),
    ("d-parent", "The A at p \u2212 1 correction on a chain carried past genesis (W = 8, H = 1)", D_PARENT,
     "The counter always describes the window at the head; support needs the window of <code>p &#x2212; 1</code>. "
     "<code>local_in_subgroup</code> corrects it on the fly from the blocks the shape check already read, plus at most "
     "<code>H</code> horizon reads, without writing the counter (review decision b1). The numbers are the "
     "<code>long_support_chain</code> fixture and its two tests."),
    ("d-ring", "The non-conflict ring and the monotone support floor F, slot by slot", D_RING,
     "An invented 16-slot state that walks every branch of <code>check</code> and <code>insert</code>; the unit tests "
     "<code>the_ring_records_and_detects_conflicts</code>, <code>the_ring_reuses_resolved_then_same_sequence_slots_else_abstains</code> "
     "and <code>the_support_floor_is_monotone</code> cover the same branches. Entries read <code>proposer&#xB7;p</code>."),
    ("d-checks", "The seven eligibility checks of evaluate_support, in code order", D_CHECKS,
     "Any failure is <code>AcceptedSilently</code> with no reason (minimal response). Checks 1&#x2013;4 touch only RAM, "
     "so a production evaluation, stopped at check 2, costs no storage read (test 3d)."),
]


# ---------------------------------------------------------------------------
# The essence: two orientation figures at the top of the page
# ---------------------------------------------------------------------------

def _ev(kind, story, text, tip):
    """One event in the swimlane. kind: b64 (built here), later (a later story), quiet (silent outcome)."""
    return ('<div class="ev %s" data-tip="%s"><span class="evs">%s</span>%s</div>' % (kind, tip, story, text))


_LANES = [
    ("u", "<b>node 1</b> = <code>u</code><small>tops the order at #5</small>"),
    ("x", "<b>node 4</b> = proposer<small>creates the deviation</small>"),
    ("s3", "<b>node 3</b><small>in <code>A&#x2032;</code>, in the subgroup</small>"),
    ("s5", "<b>node 5</b><small>not in <code>A</code> at #5</small>"),
    ("net", "<b>every node</b><small>network-wide</small>"),
]
_STEPS = ["1 &#xB7; grace", "2 &#xB7; deviation", "3 &#xB7; intake", "4 &#xB7; eligibility", "5 &#xB7; support",
          "6 &#xB7; evidence", "7 &#xB7; validation"]

_E64 = "Story 6.4"
_CELLS = {
    ("u", 1): _ev("quiet", "", "silent at <code>p = 6</code>: no block on #5",
                  "u = node 1, the top of the creator order at #5, should create at 6 and does not (withheld or offline)."),
    ("net", 1): _ev("later", "Story 8.5 &#xB7; 6.4 seam",
                    "grace expiry admits the next creators; in 6.4 a seam, <code>grace_admits</code>, <b>false in production</b>",
                    "The Algorithm-5 grace window over the creator order at p - 1 (Story 8.5). Here the order is node 1, then "
                    "node 5 (1000 votes), then the 0-vote nodes, node 4 among them. In 6.4 the decision is the boolean "
                    "seam grace_admits(creator) (D3, amends DEC-200's expansion_rank); tests switch it on."),
    ("x", 2): _ev("later", "Story 8.3 / 8.5", "creates <code>x</code> at 6 on #5, <code>first_voted_node = 1</code>",
                  "The deviating block: created by node 4, not by u, and its header names u (node 1) as the top at #5. "
                  "Block creation is Epic 8's; the tests build it with the deviation_after fixture."),
    ("net", 3): _ev("b64", _E64, "Tier&#xA0;1 checks node 4&#x2019;s signature against the key at #5 &#x2192; stored, "
                                 "promoted to head",
                    "tier1_admit: the branch-independent-key bound is the parent's sequence for a block on a flagged "
                    "active-chain parent (D3, DEC-214, amends DEC-157). A forged x is Rejected(InvalidEvidence) before "
                    "anything is written; a good one carries the verified bit FR12 requires."),
    ("x", 4): _ev("quiet", "", "evaluates: local = proposer &#x2192; <code>AcceptedSilently</code>",
                  "evaluate_support: the proposer never endorses itself (A' excludes it)."),
    ("u", 4): _ev("quiet", "", "evaluates: local = <code>u</code> &#x2192; <code>AcceptedSilently</code>",
                  "u is in A but never in A' (negative check M1)."),
    ("s3", 4): _ev("b64", _E64, "all 7 FR12 checks pass; node 3 is in <code>A&#x2032; = {0, 3}</code> and among the "
                                "<code>m = 2</code> smallest &#x2192; ring entry, signs <code>MBSUP&#x2016;4&#x2016;6&#x2016;hash</code> "
                                "&#x2192; <code>AcceptedAndSend&#x200B;Support</code>",
                   "receive_block end hook -> evaluate_support: live sequence (p > F), grace, no conflicting ring entry, "
                   "x verified, nothing due at the head, shape (a) with u from x's validated header, u's block at 6 not "
                   "held, local in A' and among the m smallest node values (local_in_subgroup). Then the ring entry "
                   "(D8), sign_support signs MBSUP || 4 || 6 || hash with the multi-signature key, and the bridge gets "
                   "the 108-byte SupportMessage (D4)."),
    ("s5", 4): _ev("quiet", "", "check 7 fails: created nothing in the window of #5 &#x2192; <code>AcceptedSilently</code>",
                   "No reason is given (minimal response). Node 5 holds votes but created no block in #0..#5, so it is "
                   "not in A at p - 1."),
    ("s3", 5): _ev("later", "Story 6.5", "<code>SupportMessage</code> &#x2192; node 4 (also node 0&#x2019;s)",
                   "The bridge frames it into the 113-byte radio Support message (DEC-187); support intake and relay "
                   "are Story 6.5's. Node 0 is the other member of A' = {0, 3} and signs too."),
    ("x", 6): _ev("later", "Story 6.6", "collects <code>r_eff = 2</code> supports, emits evidence <code>e</code>: "
                                        "<code>supporter_vote_sum = B_k &#x2212; cv(x)</code>",
                  "The accumulator and the evidence block are Story 6.6's. B_k = h * sum over j = 0..k of (s_j + vs), "
                  "the amended D5 formula (DEC-216): an approval outweighs every normal block at p, and every later "
                  "grace round strictly more."),
    ("net", 7): _ev("later", "Story 6.7", "validates <code>e</code>; the branch at 6 is worth <code>B_k</code>",
                    "Evidence validation recomputes the same subgroup (on the currency stub until 7.6) and checks the "
                    "D5 value."),
}


def _swimlane():
    head = '<div class="sl-h"></div>' + "".join(
        '<div class="sl-h%s">%s%s</div>' % ((" here", s, " &#xB7; 6.4") if i in (2, 3) else ("", s, ""))
        for i, s in enumerate(_STEPS))
    rows = []
    for key, label in _LANES:
        rows.append('<div class="sl-l">%s</div>' % label)
        for step in range(1, 8):
            rows.append('<div class="sl-c">%s</div>' % _CELLS.get((key, step), ""))
    return '<div class="sl">%s%s</div>' % (head, "".join(rows))


E_ROUND = "HTML:" + '<div class="strip-wrap">' + (
    '<div class="strip-legend"><span class="lg"><i class="ev-b64"></i>built in Story 6.4</span>'
    '<span class="lg"><i class="ev-later"></i>a later story (number on the box)</span>'
    '<span class="lg"><i class="ev-quiet"></i>silent outcome, no reason given</span></div>'
) + _swimlane() + "</div>" + (
    '<p class="prodnote"><b>In production nothing is emitted yet:</b> step 1&#x2019;s seam, <code>grace_admits</code>, '
    'returns <code>false</code> until Story 8.5, so a ready node stops at check 2 of step 4 with no storage read. '
    'Story 7.6 replaces the subgroup seed&#x2019;s fixed currency stub, and must land before 8.5.</p>')


def _nv_rows(members, local, cut, note):
    """members: [(node, value)] sorted ascending; the first `cut` sign."""
    out = []
    for rank, (node, value) in enumerate(members):
        high = value >> 32
        signs = rank < cut
        pct = 100.0 * high / 2 ** 32
        who = "node %d%s" % (node, " (local)" if node == local else "")
        out.append(
            '<div class="nv-row %s" data-tip="node_value(%d) = 0x%08x_%08x: the high word is the last four digest '
            'bytes of H(seed || %d) read big-endian, the low word is the node id. Rank %d of %d.">'
            '<span class="nv-n">%s</span><span class="nv-bar"><i style="width:%.1f%%"></i></span>'
            '<span class="nv-v">0x%08x_%08x</span><span class="nv-s">%s</span></div>'
            % ("sign" if signs else "quiet", node, high, value & 0xFFFFFFFF, node, rank + 1, len(members), who, pct,
               high, value & 0xFFFFFFFF, "signs" if signs else "silent"))
        if rank + 1 == cut:
            out.append('<div class="nv-cut"><span>m = %d: %s</span></div>'
                       % (cut, "every member of A&#x2032; signs" if cut == len(members)
                          else "the %d smallest sign, the rest stay silent" % cut if cut > 1
                          else "only the smallest signs"))
    return '<div class="nv">%s</div><p class="nv-note">%s</p>' % ("".join(out), note)


def _box(title, body, tip, cls=""):
    return '<div class="pb %s" data-tip="%s"><b>%s</b>%s</div>' % (cls, tip, title, body)


_ARROW = '<div class="pa">&#x2192;</div>'

# Values computed with approval.rs's subgroup_seed / node_value (verbatim copies,
# linked against moonblokz_chain_types::calculate_hash) for the two fixtures.
_LONG_SEED = "d5d2696d&#x2026;62dfdeb3"
_LONG_MEMBERS = [(0, 0x4AB8F56D00000000), (3, 0x4C05C26D00000003), (4, 0x57B1EE6100000004), (5, 0xA5020EB200000005)]
_SHORT_SEED = "2ff47202&#x2026;a67c6cc5"
_SHORT_MEMBERS = [(0, 0x617B1E1C00000000), (3, 0x83924FFA00000003)]

_DOWN = '<div class="pa"><span class="pa-r">&#x2192;</span><span class="pa-d">&#x2193;</span></div>'


def _pin(text, tip):
    return '<div class="pin" data-tip="%s"><span>%s</span></div>' % (tip, text)


def _merge(title, seed_in, set_in, inputs, window, seed_box, set_boxes, merge_box):
    """Two independent branches (seed; A at p - 1 -> A' -> size) that meet only at the ranking."""
    return (
        '<div class="strip-h">%s</div><div class="mg">'
        '<div class="mg-br">'
        '<div class="br"><span class="br-l">%s</span>%s%s%s</div>'
        '<div class="br"><span class="br-l">%s</span>%s%s%s</div>'
        '</div><div class="mg-join" aria-hidden="true"></div>%s</div>'
        % (title, seed_in, inputs, _DOWN, seed_box, set_in, window, _DOWN, _DOWN.join(set_boxes), merge_box))


E_SUBGROUP = "HTML:" + '<div class="mg-wrap">' + _merge(
    "1. <code>long_support_chain</code> (<code>W = 8</code>, <code>H = 1</code>): node 2&#x2019;s deviation at "
    "<code>p = 12</code>, <code>u</code> = node 1, local node 4 (<code>a_dropped_block_returns_its_creator_to_the_parent_window</code>)",
    "the seed", "the voting set",
    _pin("<code>p = 12</code>, proposer 2, currency(#11) = 0", "The only inputs of the seed: the deviation's sequence, its "
         "proposer, and the circulating currency at p - 1 - the fixed stub 0 until Story 7.6 (D1, DEC-212). No chain "
         "membership enters it."),
    _pin("the chain window of #11: [4..11]", "Chain state only: the creators of the active blocks in the window of p - 1. "
         "Independent of the seed."),
    _box("seed", "<span><code>%s</code></span><small>H(&quot;MBSEED&quot; &#x2016; 12 &#x2016; 0 &#x2016; 2): 22&#xA0;B, "
         "integers LE</small>" % _LONG_SEED,
         "subgroup_seed (DEC-192, D7): one SHA-256 over a 22-byte stack buffer. Identical on every node.", "pb64"),
    [_box("<code>A</code> at <code>p &#x2212; 1</code>", "<span>{0, 2, 3, 4, 5}</span><small>the head&#x2019;s counter, "
          "corrected (#12 leaves, #4 returns)</small>",
          "The active-set counter (D2) describes the window at the head [5..12]; local_in_subgroup corrects it to the "
          "window of p - 1 without writing it (second worked example).", "pb64"),
     _box("<code>A&#x2032;</code>", "<span>{0, 3, 4, 5}</span><small>minus proposer 2 and <code>u</code> 1</small>",
          "FR12, DEC-185: neither the proposer nor the originally-top creator may endorse. |A'| = 4, counted bit-exact "
          "(O-030).", "pb64"),
     _box("size", "<span><code>r_eff = 3</code>, <code>m = 4</code></span><small>min(40, &#x230A;4/2&#x230B; + 1); "
          "min(2&#xB7;3 &#x2212; 1, 4)</small>",
          "subgroup_size (DEC-172): r_eff = min(required_support, floor(|A'|/2) + 1), m = min(2*r_eff - 1, |A'|). "
          "required_support is the chain's literal, default 40 (DEC-197).", "pb64")],
    _box("rank", "<span>node_value(seed, n)</span><small>for every <code>n</code> in <code>A&#x2032;</code>, sorted; the "
         "<code>m</code> smallest sign</small>",
         "in_subgroup: rank counting over A' with the seed's node values; no m-sized array. The two branches meet only "
         "here.", "pb64 mg-out"),
) + _nv_rows(
    _LONG_MEMBERS, 4, 4,
    "Sorted by <code>node_value(n) = (H(seed &#x2016; n) mod 2<sup>32</sup>) &#xB7; 2<sup>32</sup> + n</code> (bar = the "
    "high word). With <code>m = 4</code> every member signs; local node 4 is third. Had the chain declared "
    "<code>required_support = 2</code>, <code>m</code> would be 3 and node 5 silent; with 1, <code>m = 1</code> and only "
    "node 0 signs.") + _merge(
    "2. The cut, as tested: <code>support_chain</code> with <code>required_support = 1</code>, node 4&#x2019;s deviation "
    "at <code>p = 6</code> (<code>only_the_m_smallest_node_values_endorse</code>)",
    "the seed", "the voting set",
    _pin("<code>p = 6</code>, proposer 4, currency(#5) = 0", "Sequence, proposer and the currency stub: the seed's only "
         "inputs."),
    _pin("the chain window of #5: [0..5]", "Growth phase: every block #0..#5 is in the window (W = 16)."),
    _box("seed", "<span><code>%s</code></span><small>H(&quot;MBSEED&quot; &#x2016; 6 &#x2016; 0 &#x2016; 4)</small>"
         % _SHORT_SEED, "The same seed every node computes for this deviation.", "pb64"),
    [_box("<code>A</code> at #5", "<span>{0, 1, 3, 4}</span><small>creators of #0..#5</small>",
          "Node 2 is registered but never created; node 5 created nothing up to #5.", "pb64"),
     _box("<code>A&#x2032;</code>", "<span>{0, 3}</span><small>minus proposer 4 and <code>u</code> 1</small>",
          "|A'| = 2.", "pb64"),
     _box("size", "<span><code>r_eff = 1</code>, <code>m = 1</code></span><small>min(1, &#x230A;2/2&#x230B; + 1); "
          "min(2&#xB7;1 &#x2212; 1, 2)</small>",
          "With the default 40 it would be r_eff = 2, m = 2: both sign (the first figure).", "pb64")],
    _box("rank", "<span>node_value(seed, n)</span><small>for <code>n</code> in {0, 3}, sorted; the smallest signs</small>",
         "in_subgroup with m = 1.", "pb64 mg-out"),
) + _nv_rows(
    _SHORT_MEMBERS, 3, 1,
    "Node 0&#x2019;s value is the smaller, so node 0 (the test&#x2019;s builder node) endorses and local node 3 stays "
    "silent; the test asserts exactly this against the same <code>node_value</code> comparison.") + "</div>"

ESSENCE = [
    ("e-round", "One approval round, and what Story 6.4 builds", E_ROUND,
     "The <code>support_chain</code> fixture: chain #0..#5, <code>p = 6</code>, <code>u</code> = node 1, proposer node 4, "
     "<code>A&#x2032; = {0, 3}</code>, <code>m = 2</code>. Story 6.4 is the supporter&#x2019;s side of steps 3 and 4: "
     "deciding, from chain state alone, whether this node endorses a deviation, and producing the signed message. Hover a "
     "box for the function and the decision behind it."),
    ("e-subgroup", "Who signs: the deterministic subgroup", E_SUBGROUP,
     "The seed and the voting set are independent inputs that meet only at the ranking. The proposer contributes only "
     "itself and <code>p</code> to the seed, while membership (<code>A&#x2032;</code>) comes from the chain, so it cannot "
     "choose its supporters. Every node computes the same list independently, without communication, from chain state. "
     "Only <code>p</code>, the proposer and the circulating currency at <code>p &#x2212; 1</code> enter the seed, and until Story 7.6 the currency is the fixed stub, so the seed is grindable for now (D1). "
     "The node values are computed with <code>approval.rs</code>&#x2019;s own functions."),
]

API_ROWS = [
    ("<code>SupportMessage</code>", "pub struct (108&#xA0;B Schnorr / 92&#xA0;B BLS)", "added pub",
     "Owned; public fields <code>supporter_node_id</code>, <code>proposer_node_id</code>, <code>deviation_sequence</code>, "
     "<code>deviation_block_hash</code>, <code>support_signature</code> (the serialized multi-signature); no "
     "<code>Clone</code>. Re-exported at the crate root.", "blockchain approval.rs, lib.rs"),
    ("<code>ReceiveBlockOutcome::AcceptedAndSendSupport</code>", "enum variant (outcome 112&#xA0;B)", "added pub",
     "Admitted as <code>AcceptedSilently</code> would be, and endorsed: the bridge frames and sends the message (AR12). "
     "No production path returns it before Story 8.5.", "blockchain api.rs"),
    ("<code>parameter::MINING_REWARD</code> (5)", "pub const u8", "added pub",
     "Registry row <code>u32</code>, literal or program, default 0; no accessor (Story 7.2).", "configuration lib.rs"),
    ("<code>parameter::MAX_AGGREGATED_SIGNATURES</code>, <code>ActiveConfig::max_aggregated_signatures</code>",
     "pub const / fn", "removed pub", "Retired with its registry row, check arm and list entry (DEC-075).",
     "configuration lib.rs"),
    ("<code>ActiveConfig::required_support</code>", "fn(&amp;self) -&gt; u8", "modified pub",
     "No clamp; literal-only, default 40, <code>1 ..= MAX_AGGREGATED_SIGNATURES</code> at acceptance.", "configuration lib.rs"),
    ("<code>config_encoder::NAMES</code>", "[(&amp;str, u8); 32]", "modified pub", "ID 5 is named <code>mining_reward</code>.",
     "config-encoder lib.rs"),
    ("<code>evaluate_support</code>, <code>local_in_subgroup</code>, <code>grace_admits</code>, "
     "<code>circulating_currency_at</code>, <code>header_at</code>, <code>sign_support</code>", "fn (private)", "added private",
     "The FR12 evaluation and its seams; Story 8.5 calls <code>evaluate_support</code> for a held candidate.", "blockchain api.rs"),
    ("<code>NonConflictRing</code>, <code>RingCheck</code>, <code>ActiveSetCounter</code>", "pub(crate) types", "added crate",
     "The ring and floor (D8), the counter (D2).", "blockchain approval.rs"),
    ("<code>subgroup_seed</code>, <code>node_value</code>, <code>subgroup_size</code>, <code>in_subgroup</code>, "
     "<code>support_message_bytes</code>", "pub(crate) fn", "added crate",
     "The ADR-015 math and the D7 encodings; 6.5, 6.6, 6.7 and 6.13 reuse them.", "blockchain approval.rs"),
    ("<code>dropped_by_extension</code>, <code>TailStep</code>, <code>tail_step_at</code>, <code>abort_switch</code>, "
     "<code>unwind_virtual_advances</code>, <code>build_active_set</code>", "fn / struct (private)", "added private",
     "The shared &#x201C;which block drops next&#x201D; helper and the counter&#x2019;s maintenance.", "blockchain api.rs"),
]

AC_ROWS = [
    ("AC1", "Configuration: ID 10 <code>required_support</code> literal-only, default 40, check 3 restored, an absent ID 10 "
     "measured by its default; <code>max_aggregated_signatures</code> retired; ID 5 = <code>mining_reward</code> (D6).",
     "registry, <code>PER_BUILD_LIMITED_IDS</code>, <code>ceiling_fits</code> pin, <code>check_bound</code>, "
     "<code>accept_content</code>, <code>required_support()</code>, encoder <code>NAMES</code>, README",
     "<code>required_support_is_bounded_by_the_backend_ceiling</code>, <code>required_support_is_literal_only</code>, "
     "<code>an_absent_required_support_is_measured_by_its_default</code>, <code>mining_reward_accepts_a_literal_and_a_program</code>, "
     "<code>every_default_satisfies_its_own_bound</code>, encoder <code>names_match_the_registry</code>"),
    ("AC2", "The owned <code>SupportMessage</code> and the <code>AcceptedAndSendSupport</code> variant; no lifetime; the FR2 "
     "gates still see <code>AcceptedSilently</code>; the size pin (D4).",
     "<code>approval.rs</code> <code>SupportMessage</code>, <code>ReceiveBlockOutcome</code>, <code>receive_block</code> gate comment",
     "<code>the_support_outcome_has_its_pinned_size</code> (108 / 112&#xA0;B)"),
    ("AC3", "Evaluate once at the end of <code>receive_block</code>; re-find <code>x</code>; shapes (a)/(b); "
     "<code>u</code> from a validated header; the sibling&#x2019;s signature at Tier&#xA0;1 with the parent&#x2019;s bound (D3).",
     "<code>receive_block</code> end hook, <code>evaluate_support</code>, <code>tier1_admit</code>, "
     "<code>key_is_branch_independent</code> doc",
     "<code>a_direct_deviation_is_endorsed</code>, <code>a_sibling_of_an_approval_less_deviation_is_endorsed</code>, "
     "<code>tier1_verifies_a_sibling_against_the_key_at_its_active_parent</code>, <code>an_unverified_sibling_gets_no_support</code>, "
     "<code>a_forged_direct_extension_is_refused</code>, <code>no_support_for_a_normal_form_sibling</code>"),
    ("AC4", "The subgroup: the active-set counter (D2), its maintenance, the <code>p &#x2212; 1</code> correction, "
     "<code>A&#x2032;</code>, <code>r_eff</code> / <code>m</code>, the seed with the currency stub (D1), node values (D7), "
     "rank counting.",
     "<code>approval.rs</code> math and <code>ActiveSetCounter</code>; <code>local_in_subgroup</code>; the window events in "
     "<code>api.rs</code>; <code>build_active_set</code>",
     "the seed / node-value / size / rank unit tests, <code>the_parent_correction_matches_a_recomputed_window</code>, "
     "<code>the_active_set_is_taken_at_the_parent</code>, the two <code>long_support_chain</code> tests, the 3c window-walk "
     "checks"),
    ("AC5", "The seven eligibility checks, RAM-only first; any failure is silent (D1, D3, D8).",
     "<code>evaluate_support</code>, <code>dropped_by_extension</code>, <code>grace_admits</code>",
     "one <code>no_support_*</code> test per check; <code>an_evaluation_in_production_reads_nothing</code> (3d); "
     "<code>no_support_while_an_obligation_is_due_at_the_head</code> and test 1 as the growth-phase case (3b)"),
    ("AC6", "The non-conflict ring: 16 &#xD7; 13&#xA0;B, 4-byte key, the monotone floor <code>F</code>, same-<code>p</code> "
     "reuse, never cleared (D8).",
     "<code>NonConflictRing</code>; floor raised in <code>evaluate_support</code> and <code>establish_snake_chain_window</code>",
     "<code>the_ring_records_and_detects_conflicts</code>, <code>the_ring_reuses_resolved_then_same_sequence_slots_else_abstains</code>, "
     "<code>the_support_floor_is_monotone</code>, <code>no_support_with_a_full_ring</code>, "
     "<code>no_support_at_or_below_the_restart_floor</code>, <code>the_ring_survives_a_re_entry</code>"),
    ("AC7", "Emission: the 45&#xA0;B content, <code>multi_sign</code> in its own frame, record, return; no chain-state side "
     "effect.", "<code>support_message_bytes</code>, <code>sign_support</code>, the tail of <code>evaluate_support</code>",
     "test 1 verifies the signature with <code>verify_multi_signature</code>; <code>the_support_message_bytes_are_pinned</code>"),
    ("AC8", "Determinism: chain-derived, no <code>Prng</code>; two nodes emit byte-identical messages.",
     "the seed has no <code>Prng</code> input", "<code>support_is_replay_deterministic</code>, "
     "<code>support_is_replay_deterministic_in_the_other_order</code>"),
    ("AC9", "Tests: the grace seam (thread-local, 0&#xA0;B in production), the fixtures, unit and integration tests, "
     "negative checks M1&#x2013;M9 (plus M10&#x2013;M13 from review).",
     "<code>test_seams</code>, <code>extern crate std</code> under <code>cfg(test)</code>",
     "see Tests; every M check makes a named test fail (completion notes)"),
    ("AC10", "Gates and footprint.", "&#x2014;", "the stat chips and the footprint panel"),
]

FINDINGS = [
    ("decision 1", "info", "dismissed", "<code>A</code> at <code>p &#x2212; 1</code> after a switch to a shorter branch",
     "The correction assumes the physical window is <code>[max(0, S_head &#x2212; W + 1), S_head]</code>.",
     "Dismissed by the Project Lead: no switch shortens a matured window (FR21 admits only tips at or above "
     "<code>S_tail + W &#x2212; 1</code>, DEC-209); before maturity the tail is #0; a DEC-205 re-entry rebuilds at the "
     "ready entry."),
    ("decision 2", "warn", "decided b1", "The mark-bit <code>p &#x2212; 1</code> correction narrowed the ratified width",
     "The first build marked returning creators with a bit inside the <code>u16</code> counts "
     "(<code>SNAKE_CHAIN_LENGTH_MAX &#x2264; 32&#xA0;767</code>) and wrote to the counter during an evaluation.",
     "Option (b1): a transient <code>[bool; MAX_NODES]</code> in <code>local_in_subgroup</code>&#x2019;s frame (about "
     "1&#xA0;KB of stack), <code>u16</code> counts with <code>SNAKE_CHAIN_LENGTH_MAX &#x2264; u16::MAX</code>, no counter write "
     "during evaluation. Applied as one of the twenty patches, with the mark-bit note removed from DEC-213."),
    ("patch", "risk", "fixed", "The counter stayed &#x201C;valid&#x201D; after the window it described was gone",
     "<code>commit_switch</code> returned early on a failed deferred advance and the caller still recorded the virtual "
     "tail&#x2019;s creator; <code>delete_subtree_with_followup</code> cleared head and tail but not the counter.",
     "Both paths invalidate the counter (no support until the next ready entry)."),
    ("patch", "risk", "fixed", "Shape (b) accepted a sibling that does not name <code>u</code>",
     "A side block <code>x</code> in normal form, or naming another top, passed the shape check.",
     "<code>x_first_voted == u</code> is required in shape (b) too &#x2014; the safe direction."),
    ("patch", "warn", "fixed", "The floor was not raised on every evaluation",
     "With the counter invalid or no configuration held, <code>evaluate_support</code> returned before raising "
     "<code>F</code>.", "<code>F</code> is raised as soon as the head and <code>H</code> are known, before the Ready, counter and "
     "configuration returns (AC6)."),
    ("patch", "info", "fixed", "Small code clean-ups (three findings)",
     "<code>unwind_virtual_advances</code> read storage for an already invalid counter; <code>creator_at</code> duplicated "
     "<code>header_at</code>; a dead <code>p == 0 ||</code> in check 1.",
     "Early return; <code>header_at(..).0</code>; removed."),
    ("patch", "info", "fixed", "Documentation (three findings)",
     "D8 / DEC-219 justified the monotone floor by a switch lowering <code>S_head</code> (DEC-209 rules that out); the ring "
     "doc still said &#x201C;abstains rather than overwrite&#x201D;; the <code>evaluate_support(x_idx, x_creator, "
     "x_first_voted)</code> signature differs from AC3&#x2019;s sketch.",
     "Rationale corrected to the DEC-205 re-entry and the restart; same-<code>p</code> reuse documented; the signature "
     "recorded in the doc and the completion notes; DEC-219 fixed in the KB (#70)."),
    ("patch", "warn", "fixed", "Tests that did not test what they claimed (nine findings)",
     "The conflicting-candidate test was refused by the twin rule, not the ring; the determinism test fed one order; the "
     "correction unit test never returned a <code>d</code>-creator block; test 3d counted only <code>d</code>&#x2019;s "
     "slot; &#x201C;exactly one endorses&#x201D; did not say which; test 4&#x2019;s second half was vacuous and AC3&#x2019;s "
     "known safe case missing; the returning-blocks path had no chain-level test; leftover scaffolding; ring and "
     "<code>r_eff</code>/<code>m</code> table gaps.",
     "All rewritten or added: <code>long_support_chain</code> with its two tests, the other arrival order, "
     "<code>an_unverified_sibling_gets_no_support</code>, <code>no_support_for_a_normal_form_sibling</code>, full read counting."),
    ("defer", "info", "deferred", "The DEC-173 refusal path cannot run on any shipped backend",
     "A backend below 40 aggregated signatures would refuse a chain that keeps the default; every shipped backend aggregates 50.",
     "Deferred: untestable without a sub-40 backend."),
    ("defer", "info", "deferred", "Evaluation cost once the grace seam opens",
     "<code>|A&#x2032;|</code> SHA-256 hashes plus up to about <code>2H</code> reads inside <code>receive_block</code>, "
     "unmeasured.", "Deferred to Story 8.5, the first production evaluation."),
    ("dismissed", "info", "dismissed", "Twenty-one findings dismissed", "Listed in the story&#x2019;s review record.",
     "No change."),
]

AP = "src/api.rs"
AR = "src/approval.rs"
LIB = "src/lib.rs"
ENC = "tools/config-encoder/src/lib.rs"

CARDS = [
    # ---- moonblokz-configuration -------------------------------------------------
    dict(id="cfg-params", repo="cfg", file=LIB, kind="modified", title="<code>parameter::MINING_REWARD</code> replaces ID 5",
         new=dict(start="    pub const MAX_BLOCK_UTXO_OUTPUT: u8 = 4;", end="    pub const REQUIRED_SUPPORT: u8 = 10;"),
         old=dict(start="    pub const MAX_BLOCK_UTXO_OUTPUT: u8 = 4;", end="    pub const REQUIRED_SUPPORT: u8 = 10;"),
         keep_docs=True,
         tags=[("add", "ID 5 is the mining reward", "D6, DEC-217, DEC-109"), ("mod", "support threshold literal-only", "DEC-197")],
         what="Identifier 5 is reassigned from <code>max_aggregated_signatures</code> to <code>mining_reward</code>; "
              "<code>REQUIRED_SUPPORT</code>&#x2019;s doc drops the clamp and names its acceptance bound.",
         why="The registry is dense and positional (<code>REGISTRY[id &#x2212; 1]</code>), so retiring ID 5 without a "
             "successor would need an unallocated-slot mechanism; the specification already assigns it to the mining reward.",
         tips={"    pub const MINING_REWARD: u8 = 5;": "Same identifier value: no other ID moves."}),
    dict(id="cfg-registry", repo="cfg", file=LIB, kind="modified", title="Registry rows 5 and 10",
         new=dict(start="const REGISTRY: [ParameterSpec; 32] = [", end="];"),
         old=dict(start="const REGISTRY: [ParameterSpec; 32] = [", end="];"), squeeze=True,
         tags=[("mod", "support threshold literal-only, default 40", "AC1, DEC-075, DEC-197"),
               ("add", "mining reward row", "D6")],
         what="ID 5: <code>u32</code>, literal or program (<code>true</code>), default 0. ID 10: literal-only "
              "(<code>false</code>), default 3 &#x2192; 40.",
         why="Literal-only means acceptance checks the declared value against this build&#x2019;s ceiling; a program could "
             "only be held to a bound by a fallback, which would make builds diverge (README rule 2).",
         tips={"    spec_of(parameter::REQUIRED_SUPPORT, 1, false, 40),": "1 byte, literal-only, default 40 (the specification's value).",
               "    spec_of(parameter::MINING_REWARD, 4, true, 0),": "u32, L/B, default 0 (spec section 4.1)."}),
    dict(id="cfg-lists", repo="cfg", file=LIB, kind="modified", title="<code>PER_BUILD_LIMITED_IDS</code> and the expressibility pin",
         segs=[dict(new=dict(start="const PER_BUILD_LIMITED_IDS: [u8; 6] = [", end="];"),
                    old=dict(start="const PER_BUILD_LIMITED_IDS: [u8; 6] = [", end="];")),
               dict(new=dict(start="const _: () = assert!(ceiling_fits(", end="));"),
                    old=dict(start="const _: () = assert!(ceiling_fits(", end="));"), pre="the ceiling_fits pin")],
         tags=[("mod", "per-build ceiling list", "AC1")],
         what="ID 10 takes ID 5&#x2019;s place in the list (still six entries: 3, 4, 10, 21, 30, 32), and the compile-time pin "
              "that the backend&#x2019;s <code>MAX_AGGREGATED_SIGNATURES</code> fits the parameter&#x2019;s width moves to ID 10.",
         why="The list drives the existing assertion that every per-build-limited parameter is literal-only with "
             "<code>default == fallback</code>, so ID 10 is now held to it. The pin replaces the removed "
             "&#x201C;ceiling uniform across backends&#x201D; test: without the clamp the ceiling is off the resolution path."),
    dict(id="cfg-accessor", repo="cfg", file=LIB, kind="modified", title="<code>required_support()</code> without the clamp",
         segs=[dict(old=dict(after="impl<'a> ActiveConfig<'a> {",
                             start="    /// Maximum aggregated signatures per approval-evidence block (ADR-015).", end="    }"), new=None),
               dict(new=dict(start="    /// ADR-015 `required_support`, the cap"), old=dict(start="    /// ADR-015 required support count, **clamped"),
                    pre="required_support")],
         keep_docs=True, tags=[("mod", "no clamp", "AC1, DEC-075, DEC-173")],
         what="<code>max_aggregated_signatures()</code> is removed; <code>required_support()</code> returns the resolved value "
              "as is. The doc now carries the ADR-015 formulas <code>r_eff</code> and <code>m</code>.",
         why="Every value that reaches the accessor already passed <code>1 &#x2264; v &#x2264; MAX_AGGREGATED_SIGNATURES</code> "
             "at acceptance, or is the default 40 that acceptance measured. Its consumer is <code>local_in_subgroup</code>.",
         tips={"        narrow_u8(self.resolve(parameter::REQUIRED_SUPPORT))": "No .min(...): literal-only, so the build honours every accepted value.",
               "        narrow_u8(self.resolve(parameter::REQUIRED_SUPPORT)).min(self.max_aggregated_signatures())": "The clamp to the chain's own ceiling (ID 5), retired."}),
    dict(id="cfg-accept", repo="cfg", file=LIB, kind="modified", title="<code>accept_content</code>: an absent ID 10 is measured",
         new=dict(start="pub fn accept_content("), old=dict(start="pub fn accept_content("), squeeze=True,
         tags=[("add", "build below 40 refuses the default", "AC1, DEC-173")],
         what="The entry loop notes whether ID 10 is declared; when it is not, <code>check_bound(REQUIRED_SUPPORT, 40)</code> runs "
              "after the caller-limited defaults.",
         why="A chain that keeps the default needs 40 aggregated signatures; a build that cannot aggregate them must refuse "
             "the chain at acceptance (DEC-173), not fail to compile &#x2014; it must still accept a chain that declares a "
             "value it can honour.",
         tips={"    if !required_support_declared {": "Runs only for an absent ID 10; a declared one was checked in the loop.",
               "            parameter::REQUIRED_SUPPORT => required_support_declared = true,": "Noted while scanning the literals."}),
    dict(id="cfg-bound", repo="cfg", file=LIB, kind="modified", title="<code>check_bound</code>: check 3 is back on ID 10",
         new=dict(start="fn check_bound(id: u8, declared: u64)"), old=dict(start="fn check_bound(id: u8, declared: u64)"),
         squeeze=True, tags=[("mod", "support threshold within the aggregation ceiling", "AC1, spec 6 checks 2-3, DEC-075")],
         what="The <code>REQUIRED_SUPPORT</code> arm becomes <code>1 &#x2264; declared &#x2264; MAX_AGGREGATED_SIGNATURES</code>; "
              "the <code>MAX_AGGREGATED_SIGNATURES</code> arm (the withdrawn check 8) goes.",
         why="The ceiling is imported from <code>moonblokz-crypto</code>, not supplied by the caller, so the arm stays in "
             "<code>check_bound</code> (spec &#xA7;4.5 rule 4). Because ID 10 is literal-only, no program ever reaches this "
             "per-build bound through the resolution guard.",
         tips={"        parameter::REQUIRED_SUPPORT => {": "Checks 2 and 3: a floor of 1 and the backend's aggregation ceiling."}),
    dict(id="enc-names", repo="cfg", file=ENC, kind="modified", title="Encoder name table",
         new=dict(start="pub const NAMES: [(&str, u8); 32] = [", end="];"),
         old=dict(start="pub const NAMES: [(&str, u8); 32] = [", end="];"), squeeze=True,
         tags=[("mod", "ID 5 named", "AC1, D6")],
         what="<code>(&quot;mining_reward&quot;, parameter::MINING_REWARD)</code> replaces the retired name.",
         why="<code>names_match_the_registry</code> requires every identifier to be named; nothing else in the encoder changes."),

    # ---- moonblokz-blockchain: approval.rs ---------------------------------------
    dict(id="ap-module", repo="bc", file=AR, kind="modified", title="Module: the placeholder becomes the supporter side",
         new=dict(start="//! `approval.rs`", end="use moonblokz_crypto::MULTI_SIGNATURE_SIZE;"),
         old=dict(start="//! `approval.rs`", end="pub(crate) struct ApprovalState;"), keep_docs=True,
         tags=[("mod", "supporter side of deviance approval", "FR12, ADR-015")],
         what="The 12-line skeleton (<code>ApprovalState</code>) is replaced; the module doc now scopes it to the supporter side.",
         why="The proposer-side accumulator and the evidence block remain Story 6.6&#x2019;s."),
    dict(id="ap-msg", repo="bc", file=AR, kind="added", title="<code>SupportMessage</code>",
         new=dict(start="the support message a node returns"),
         tags=[("add", "owned support message", "AC2, D4, DEC-215")],
         what="Three <code>u32</code>s, the 32&#xA0;B hash and the serialized multi-signature &#x2014; 108&#xA0;B on Schnorr, "
              "no padding; <code>PartialEq</code>, <code>Debug</code> only under test, no <code>Clone</code>.",
         why="It travels only along <code>receive_block</code>&#x2019;s return; the bridge frames it into the radio "
             "<code>Support</code> message (DEC-187). Holding the backend <code>MultiSignature</code> value would cost about "
             "128&#xA0;B on crypto-bigint.",
         tips={"    pub support_signature: [u8; MULTI_SIGNATURE_SIZE],": "Serialized bytes, never the backend value."}),
    dict(id="ap-seed", repo="bc", file=AR, kind="added", title="The seed: currency stub, <code>subgroup_seed</code>, <code>node_value</code>",
         segs=[dict(new=dict(start="/// The circulating currency every subgroup seed uses",
                             end="pub(crate) const SUPPORT_MESSAGE_SIZE: usize = 5 + 4 + 4 + HASH_SIZE;")),
               dict(new=dict(start="/// ADR-015 / DEC-192")),
               dict(new=dict(start="a node's ordering key in the subgroup draw"))],
         tags=[("add", "fixed currency until 7.6", "D1, DEC-212"), ("add", "byte encodings", "D7, DEC-218")],
         what="<code>H(&quot;MBSEED&quot; &#x2016; p &#x2016; currency &#x2016; proposer)</code> over a 22&#xA0;B stack buffer; "
              "a node&#x2019;s key is <code>(H(seed &#x2016; n) mod 2<sup>32</sup>) &#xB7; 2<sup>32</sup> + n</code> with the "
              "digest&#x2019;s last four bytes read big-endian.",
         why="Pure functions with explicit inputs, so the tests pin the byte layouts with a non-zero currency even though "
             "production feeds the stub. The low word <code>n</code> makes every key distinct: no tie rule is needed.",
         tips={"pub(crate) const CIRCULATING_CURRENCY_STUB: u64 = 0;": "The only currency source until Story 7.6 (D1).",
               "    let high = u32::from_be_bytes([digest[28], digest[29], digest[30], digest[31]]);": "mod 2^32 of the digest as a big-endian number: its last four bytes (negative check M3).",
               "    preimage[10..18].copy_from_slice(&currency.to_le_bytes());": "Currency as u64 LE at bytes 10..18."}),
    dict(id="ap-size", repo="bc", file=AR, kind="added", title="<code>subgroup_size</code> and <code>in_subgroup</code>",
         segs=[dict(new=dict(start="the subgroup size `m` for a voting set")),
               dict(new=dict(start="/// Whether `local` is among the `m` members"))],
         tags=[("add", "approval threshold and subgroup size", "AC4, DEC-172"), ("add", "rank counting", "ADR-015")],
         what="<code>r_eff = min(required_support, &#x230A;|A&#x2032;|/2&#x230B; + 1)</code>, <code>m = min(2&#xB7;r_eff &#x2212; 1, "
              "|A&#x2032;|)</code>, <code>None</code> for an empty <code>A&#x2032;</code>. Membership counts the members whose key "
              "is below the local one and stops at <code>m</code>.",
         why="One pass over <code>A&#x2032;</code> with no <code>m</code>-sized array; monotone in <code>m</code>. The strict "
             "<code>&lt;</code> matters: <code>&#x2264;</code> would count the local node against itself (M2).",
         tips={"        if node_value(seed, node) < local_value {": "Strict: the local node never counts against itself (M2).",
               "    let r_eff = u32::from(required_support).min(eligible / 2 + 1);": "A majority of A' at most."}),
    dict(id="ap-bytes", repo="bc", file=AR, kind="added", title="<code>support_message_bytes</code>",
         new=dict(start="the 45 bytes a support signature covers"),
         tags=[("add", "signed support content", "AC7, D7, DEC-187")],
         what="<code>&quot;MBSUP&quot; &#x2016; proposer u32 LE &#x2016; p u32 LE &#x2016; hash[32]</code>, 45&#xA0;B on the stack.",
         why="The one definition of what a support signature covers; Story 6.5&#x2019;s intake verification reuses it."),
    dict(id="ap-ring", repo="bc", file=AR, kind="added", title="<code>NonConflictRing</code>: layout and verdicts",
         segs=[dict(new=dict(start="/// The `kind` of a ring entry", end="const RING_ENTRY_SIZE: usize = 13;")),
               dict(new=dict(start="the non-conflict record: the supports this node")),
               dict(new=dict(start="/// What the ring says about a candidate support"))],
         keep_docs=True, tags=[("add", "non-conflict record and support floor", "AC6, D8, DEC-219, DEC-198")],
         what="16 packed 13-byte entries (208&#xA0;B) plus the floor <code>F</code> (4&#xA0;B); <code>kind 0xFF</code> marks "
              "an unused slot; <code>RingCheck</code> distinguishes no entry, the same block (re-send allowed) and a conflict.",
         why="Kind 1 is reserved for Story 6.13&#x2019;s twin vote, which shares the ring; the arm is not built.",
         tips={"const RING_ENTRY_SIZE: usize = 13;": "Packed, so 208 B rather than 256 B with padding."}),
    dict(id="ap-ring-impl", repo="bc", file=AR, kind="added", title="<code>impl NonConflictRing</code>: floor, check, insert",
         new=dict(start="impl NonConflictRing {"),
         tags=[("add", "monotone floor", "D8"), ("add", "same-p reuse", "D8"), ("add", "abstain, never overwrite", "DEC-198")],
         what="<code>raise_floor</code> is a <code>max</code>; a slot is free when unused or at <code>s &#x2264; F</code>; "
              "<code>check</code> compares the key only for a matching <code>(kind, proposer, p)</code>; <code>insert</code> "
              "takes the first free slot, then a live support entry at the same <code>p</code> for another proposer, else "
              "returns <code>false</code>.",
         why="This is the whole of DEC-198 as amended by D8 (third diagram). <code>F</code> is raised by the caller before "
             "<code>check</code> and <code>insert</code>, so the free test and the conflict test see the same boundary.",
         scrutiny=("warn", "the reuse order in <code>insert</code>: a free (resolved or empty) slot always wins over a same-<code>p</code> "
                           "live one; the same-<code>p</code> branch requires <code>k == RING_KIND_SUPPORT</code> on <em>both</em> "
                           "sides and <code>p != proposer</code>, so a live entry for the same <code>(proposer, p)</code> or at "
                           "another sequence is never overwritten. The evicted proposer&#x2019;s second variant at <code>p</code> "
                           "would then be a twin (FR70) &#x2014; confirm that residual is the one D8 ratified."),
         tips={"        self.floor = self.floor.max(to);": "Never lowered (M9).",
               "        kind == RING_KIND_EMPTY || sequence <= self.floor": "Resolved: intake refuses every block at s <= F.",
               "                    kind == RING_KIND_SUPPORT": "Same-p reuse is for supports only.",
               "            return false;": "Abstain rather than overwrite."}),
    dict(id="ap-counter", repo="bc", file=AR, kind="added", title="<code>ActiveSetCounter</code>",
         segs=[dict(new=dict(start="the active-set counter: per node, how many blocks", end="const COUNTER_INVALID: u32 = u32::MAX;")),
               dict(new=dict(start="impl<const MAX_NODES: usize> ActiveSetCounter<MAX_NODES> {"))],
         tags=[("add", "active set as appearance counts", "AC4, D2, DEC-213"), ("add", "new unsafe: in-place init", "Miri init_")],
         what="<code>[u16; MAX_NODES]</code> plus <code>tail_creator</code>, which doubles as the validity flag "
              "(<code>u32::MAX</code> = invalid). <code>add</code> / <code>remove</code> are checked and invalidate on "
              "overflow, underflow or an out-of-range id; <code>advance_tail</code> removes the cached tail creator and caches "
              "the next; <code>in_set_at_parent</code> applies the <code>p &#x2212; 1</code> correction for one node.",
         why="The window events call these from reads they already make; an inconsistency is a local failure that only "
             "costs support until the next ready entry rebuilds. <code>init</code> zeroes 2&#xA0;KB in place so no "
             "<code>MAX_NODES</code>-sized temporary lands on the embedded stack.",
         notes=["<code>init</code> is this story&#x2019;s one new <code>unsafe</code> block: <code>write_bytes(0, MAX_NODES)</code> "
                "through a <code>u16</code> cast of the <code>counts</code> field, then <code>tail_creator</code>; covered by "
                "<code>init_is_equivalent_to_new</code> under Miri.",
                "<code>start_build(0)</code> makes the counter valid for the build walk; <code>build_active_set</code> sets the "
                "real tail creator when it reaches the tail, or invalidates."],
         tips={"                .write_bytes(0, MAX_NODES);": "Zero is a valid u16; MAX_NODES elements, not bytes.",
               "            u32::from(count) + returning_d > above": "d's creator: its blocks above p - 1 leave, its returning ones come back.",
               "            count > 0 || returned": "Any other node: in the head's window, or returning from the horizon.",
               "            Some(count) if *count > 0 => *count -= 1,": "Checked: an underflow invalidates rather than wraps."}),
    dict(id="ap-seams", repo="bc", file=AR, kind="added", title="Test seam: <code>grace_admits</code> override",
         new=dict(start="/// Test-only overrides of the production seams"),
         tags=[("add", "test-only grace override", "AC9, D3")],
         what="A <code>thread_local!</code> boolean, default <code>false</code> (the production value), set per test thread.",
         why="Production compiles <code>grace_admits</code> to <code>false</code> with no field and no branch; the currency stub "
             "needs no override (D1)."),

    # ---- moonblokz-blockchain: lib.rs ---------------------------------------------
    dict(id="bc-lib", repo="bc", file=LIB, kind="modified", title="<code>extern crate std</code> for tests; re-export",
         segs=[dict(new=dict(start="// The AC9 test seams use", end="extern crate std;")),
               dict(new=dict(start="pub use api::{", end="pub use approval::SupportMessage;"),
                    old=dict(start="pub use api::{", end="};"), pre="re-exports")],
         tags=[("add", "public support type", "AC2")],
         what="<code>std</code> is linked only under <code>cfg(test)</code> (the crate stays <code>#![no_std]</code>); "
              "<code>SupportMessage</code> is re-exported beside <code>ReceiveBlockOutcome</code>.",
         why="The bridge matches on the variant and reads the message fields."),

    # ---- moonblokz-blockchain: api.rs ---------------------------------------------
    dict(id="bc-imports", repo="bc", file=AP, kind="modified", title="Imports",
         segs=[dict(new=dict(start="use moonblokz_chain_types::{", end="};"), old=dict(start="use moonblokz_chain_types::{", end="};")),
               dict(new=dict(start="use moonblokz_crypto::{", end="};"), old=dict(start="use moonblokz_crypto::{", end="};")),
               dict(new=dict(start="use crate::approval::{", end="};")),
               dict(new=dict(start="use crate::snake_chain::", end="use crate::snake_chain::{TailBinding, TailObligation, classify_tail_drop, tail_drop_binding};"),
                    old=dict(start="use crate::snake_chain::", end="use crate::snake_chain::{TailBinding, classify_tail_drop, tail_drop_binding};"))],
         tags=[("mod", "wiring")],
         what="<code>PAYLOAD_TYPE_APPROVAL</code> (the above-<code>p</code> check), the multi-signature types, the "
              "<code>approval</code> items and <code>TailObligation</code>.",
         why="No behaviour of its own."),
    dict(id="bc-outcome", repo="bc", file=AP, kind="modified", title="<code>ReceiveBlockOutcome::AcceptedAndSendSupport</code>",
         segs=[dict(new=dict(start="/// Epic 4 realizes the three terminal variants", end="/// Epic 8; that borrowing variant introduces the `<'a>` lifetime when it lands."),
                    old=dict(start="/// Epic 4 realizes the three terminal variants below.", end="/// these borrowing variants introduce the `<'a>` lifetime when they land.")),
               dict(new=dict(start="pub enum ReceiveBlockOutcome {"), old=dict(start="pub enum ReceiveBlockOutcome {"))],
         keep_docs=True, tags=[("add", "owned support outcome, no lifetime", "AC2, D4, DEC-215")],
         what="The new variant carries the owned message; the forward-tag doc now leaves only Epic 8&#x2019;s relay variant "
              "to introduce a lifetime.",
         why="The outcome grows to 112&#xA0;B on Schnorr, pinned by <code>the_support_outcome_has_its_pinned_size</code>.",
         tips={"    AcceptedAndSendSupport(SupportMessage),": "Owned: no <'a> on the enum (D4)."}),
    dict(id="bc-fields", repo="bc", file=AP, kind="modified", title="New <code>Blockchain</code> fields",
         new=dict(start="    active_branch_value: u64,", end="    non_conflict: NonConflictRing,"),
         old=dict(start="    active_branch_value: u64,", end="    active_branch_value: u64,"),
         tags=[("add", "active set", "D2, DEC-213"), ("add", "ring and floor", "D8, DEC-219")],
         what="<code>active_set</code> (2000 + 4&#xA0;B at <code>MAX_NODES = 1000</code>) and <code>non_conflict</code> "
              "(208 + 4&#xA0;B).",
         why="The +2216&#xA0;B of static RAM in the footprint. The counter is part of the projection (reset with it); the ring "
             "and floor are not, and survive every reset."),
    dict(id="bc-assert", repo="bc", file=AP, kind="modified", title="<code>SNAKE_CHAIN_LENGTH_MAX &#x2264; u16::MAX</code>",
         new=dict(start="        snake_chain_length_max: {", end="        },"),
         old=dict(start="        snake_chain_length_max: {", end="        },"),
         tags=[("add", "counter width", "AC4, D2, review b1")],
         what="A compile-time assertion inside <code>BUILD_LIMITS</code> next to the existing capacity checks.",
         why="A count is at most one per window block while only creators count; Story 6.6 re-checks the width when evidence "
             "signers count too (O-037).",
         tips={"                SNAKE_CHAIN_LENGTH_MAX <= u16::MAX as u32,": "Evaluated at compile time for every instantiation."}),
    dict(id="bc-ctor", repo="bc", file=AP, kind="modified", title="<code>init</code> / <code>new</code>",
         segs=[dict(new=dict(start="    pub fn init("), old=dict(start="    pub fn init(")),
               dict(new=dict(after="    pub fn init(", start="    pub(crate) fn new("),
                    old=dict(after="    pub fn init(", start="    pub(crate) fn new("), pre="new (test-only specification)")],
         squeeze=True, tags=[("add", "constructed once, invalid counter, empty ring", "AC6")],
         what="<code>init</code> builds the counter in place and writes an empty ring with <code>F = 0</code>; the by-value "
              "<code>new</code> is the test-only specification.",
         why="Ring and floor are written only here and never cleared: a restart is a fresh <code>init</code> (non-durable, FR59).",
         tips={"            ActiveSetCounter::init(field_slot(&raw mut (*p).active_set));": "No 2 KB stack temporary."}),
    dict(id="bc-tier1", repo="bc", file=AP, kind="modified", title="<code>tier1_admit</code>: the bound at the active parent",
         segs=[dict(new=dict(start="    pub(crate) fn tier1_admit("), old=dict(start="    pub(crate) fn tier1_admit(")),
               dict(new=dict(start="    /// Whether `creator`'s key is the same on every branch that forks at or"),
                    old=dict(start="    /// Whether `creator`'s key is the same on every branch that forks at or"),
                    pre="key_is_branch_independent (doc)")],
         squeeze=True, keep_docs=True,
         tags=[("mod", "sibling verified at intake", "AC3, D3, DEC-214, DEC-157"),
               ("mod", "promote passes the creator", "D2")],
         what="The parent lookup moves ahead of the signature check; when the parent is a flagged active-chain block the "
              "branch-independent-key bound is <code>max(parent&#x2019;s sequence, tail&#x2019;s)</code> instead of the tail&#x2019;s.",
         why="A key seeded at or below <code>p &#x2212; 1</code> is <code>x</code>&#x2019;s own branch key, so a deviating "
             "sibling is verified at Tier&#xA0;1 &#x2014; and a forged one is <code>Rejected(InvalidEvidence)</code> before "
             "anything is written. FR12 needs the verified bit to endorse a sibling.",
         scrutiny=("risk", "this is a behaviour change outside support: <b>a forged sibling of an active block is now refused at "
                           "intake</b> (it used to be stored and caught later by the 6.3 pre-pass; <code>fr23_signature_prepass</code> "
                           "was rebased for it). Check the soundness argument &#x2014; <code>p &#x2212; 1 &#x2265; S_head &#x2212; H "
                           "&#x2265; S_tail</code> for anything intake admits, seed sources only move forward along the active chain, "
                           "keys never change after registration &#x2014; and that <code>find_parent</code>&#x2019;s move did not "
                           "change any other early return."),
         tips={"                    let bound =": "Never below the tail: only ever verifies more (D3).",
               "                        .filter(|entry| entry.is_on_active_chain())": "Flagged on the active chain: its ancestry is this block's ancestry.",
               "        let parent = self.blocks.find_parent(&prev_hash, block.sequence());": "Moved ahead of the signature check; a pure RAM lookup."}),
    dict(id="bc-receive", repo="bc", file=AP, kind="modified", title="<code>receive_block</code>: the end hook",
         new=dict(start="    pub fn receive_block("), old=dict(start="    pub fn receive_block("), squeeze=True,
         tags=[("add", "support decided once, at the end", "AC2, AC3, D3")],
         what="The admitted block&#x2019;s <code>(sequence, hash)</code> is captured after <code>classify_block</code>; after the "
              "drive and FR22, it is re-found by hash and evaluated; a message replaces <code>AcceptedSilently</code> only in "
              "the return value.",
         why="The FR2 gates still see <code>AcceptedSilently</code>, so no admission misses a gate; the drive or a switch may "
             "have deleted <code>x</code>, and a missing entry means no support.",
         tips={"            && let Some(x_idx) = self.blocks.find(sequence, &hash)": "Re-found by hash: the index may be stale after the drive or a switch.",
               "            outcome = ReceiveBlockOutcome::AcceptedAndSendSupport(message);": "Only the return value changes; the gates above already ran.",
               "                self.evaluate_support(x_idx, block.creator(), block.first_voted_node())": "Creator and first_voted_node from the view in hand: no read."}),
    dict(id="bc-eval", repo="bc", file=AP, kind="added", title="<code>evaluate_support</code>",
         new=dict(start="FR12 / ADR-015 (Story 6.4)"), keep_docs=True,
         tags=[("add", "FR12 endorsement eligibility", "AC3, AC5, AC7"), ("add", "u from a validated header", "D3"),
               ("add", "support floor first", "D8")],
         what="The seven checks in story order (fourth diagram), then record in the ring and sign. Any failure returns "
              "<code>None</code>.",
         why="This is the single function Story 8.5 will call again at a grace expiry; it changes no chain state beyond the "
             "ring and the floor.",
         notes=["Shape (b) requires <code>d</code> by another proposer (not a twin), <code>d</code> itself a deviation, and "
                "<code>x</code> naming the same top (review patch).",
                "Check 6 scans every table slot for a sibling at <code>p</code> on <code>p &#x2212; 1</code> and reads its "
                "creator; <code>x</code> and <code>d</code> are skipped.",
                "A re-send of the same block (<code>RingCheck::SameBlock</code>) skips the insert and signs again."],
         scrutiny=("risk", "the order and the source of <code>u</code>. (1) <code>raise_floor</code> must run before the Ready, counter "
                           "and configuration returns, and the <code>p &#x2264; F</code> test is what makes <code>u</code> trustworthy: only blocks "
                           "above the ready-entry head were validated with a complete projection, which pins "
                           "<code>first_voted_node</code> to the top at <code>p &#x2212; 1</code>. (2) In shape (a) <code>u</code> "
                           "comes from <code>x</code>&#x2019;s own header, in (b) from <code>d</code>&#x2019;s, and "
                           "<code>x_first_voted != d_first_voted</code> refuses. (3) The above-<code>p</code> loop walks "
                           "<code>above &#x2212; 1</code> parents from the head and must land exactly on <code>d</code>. (4) Nothing "
                           "before check 5 reads storage."),
         tips={"        self.non_conflict.raise_floor(s_head.saturating_sub(h));": "F = max(F, S_head - H), before any other return (review patch).",
               "        if p <= self.non_conflict.floor() {": "Check 1: no support at or below the floor.",
               "        if !self.grace_admits(x_creator) {": "Check 2: false in production until Story 8.5.",
               "        if ring == RingCheck::Conflict || !x_verified {": "Check 3: a conflicting live support, or x not verified at Tier 1.",
               "            let (d_creator, d_first_voted) = self.header_at(d_idx)?;": "The first storage read: d's header.",
               "                || x_first_voted != d_first_voted": "x must name the same top as d (review patch).",
               "        if x_creator == u {": "x by u is no deviation.",
               "        if cur != d_idx {": "The walk from the head must reach d exactly.",
               "                && self.header_at(idx)?.0 == u": "Check 6: u's own block at p is held (DEC-183).",
               "        if ring == RingCheck::Free": "Record only a new support; a re-send leaves the ring as is."}),
    dict(id="bc-local", repo="bc", file=AP, kind="added", title="<code>local_in_subgroup</code>",
         new=dict(start="AC5 check 7: the local node is in"), keep_docs=True,
         tags=[("add", "A at p - 1 by correction", "AC4, D2, review b1"), ("add", "subgroup draw", "ADR-015")],
         what="Reads the creators of the blocks the above-<code>p</code> blocks dropped (<code>[p &#x2212; W, S_head &#x2212; W]</code>), "
              "marks them in a transient <code>[bool; MAX_NODES]</code> (or counts them in <code>returning_d</code> when by "
              "<code>d</code>&#x2019;s creator), then counts <code>A&#x2032;</code> and runs the rank count.",
         why="The counter is at the head; FR12&#x2019;s <code>A</code> is at <code>p &#x2212; 1</code> (second diagram). Its own "
             "<code>#[inline(never)]</code> frame holds the 1&#xA0;KB mark array off <code>evaluate_support</code>&#x2019;s path.",
         scrutiny=("warn", "the arithmetic of the correction: <code>s_head = p + above &#x2212; 1</code> reconstructs the head "
                           "sequence; the returning range is empty while <code>S_head &lt; W</code>; a creator id &#x2265; "
                           "<code>MAX_NODES</code> or a failed read returns <code>false</code> (local, never evidence); "
                           "<code>u</code> and the proposer are excluded both from <code>|A&#x2032;|</code> and from the rank "
                           "count; <code>max_known_node_id</code> bounds the loop. The returning blocks are read by "
                           "<code>ancestor_at</code> from the head, so they must be retained &#x2014; guaranteed by check 1."),
         tips={"        let mut returned = [false; MAX_NODES];": "About 1 KB of stack, in this frame only (review decision b1).",
               "            for sequence in p.saturating_sub(w)..=last {": "[p - W, S_head - W]: the blocks the above-p blocks dropped.",
               "                    Some(c) if c == creator_d => returning_d += 1,": "d's creator: counted, not marked.",
               "        let eligible = (0..=last_node).filter(member).count() as u32;": "|A'|, bit-exact (O-030).",
               "                let seed = subgroup_seed(p, self.circulating_currency_at(parent), proposer);": "Currency at p - 1: the stub until Story 7.6."}),
    dict(id="bc-seams", repo="bc", file=AP, kind="added", title="Seams: <code>grace_admits</code>, <code>circulating_currency_at</code>",
         segs=[dict(new=dict(start="whether the local grace expansion admits")),
               dict(new=dict(start="`circulating_currency` after the block at `idx`"))],
         keep_docs=True, tags=[("add", "boolean grace seam", "D3"), ("add", "currency stub", "D1, DEC-212")],
         what="<code>grace_admits</code> is <code>false</code> in production and reads the test seam under test; "
              "<code>circulating_currency_at</code> returns the stub for every position.",
         why="Together they keep production emission off and the seed deterministic until Stories 8.5 and 7.6; the "
             "<code>idx</code> parameter already names the position 7.6&#x2019;s projection needs."),
    dict(id="bc-header-sign", repo="bc", file=AP, kind="added", title="<code>header_at</code> and <code>sign_support</code>",
         segs=[dict(new=dict(start="The `(creator, first_voted_node)` of a retained block")),
               dict(new=dict(start="signs the support content with the local node"))],
         keep_docs=True, tags=[("add", "read and sign frames", "AC7, DEC-136")],
         what="One header read into its own <code>MAX_BLOCK_SIZE</code> buffer; <code>multi_sign</code> then "
              "<code>serialize()</code> into the 64&#xA0;B array.",
         why="Both are <code>#[inline(never)]</code>: the read buffer and the signer&#x2019;s working set never share a frame "
             "(the stack discipline of DEC-136). <code>creator_at</code> was folded into <code>header_at</code> in review.",
         tips={"        *self.crypto.multi_sign(bytes).serialize()": "multi_sign, not sign: ADR-015 aggregates supports."}),
    dict(id="bc-reset", repo="bc", file=AP, kind="modified", title="<code>reset_vote_engine</code> invalidates the counter",
         new=dict(start="    fn reset_vote_engine(&mut self) {"), old=dict(start="    fn reset_vote_engine(&mut self) {"),
         tags=[("add", "counter is part of the projection", "D2")],
         what="Every projection reset (including the DEC-205 re-entry to collecting) marks the counter invalid.",
         why="The ring and the floor are deliberately <em>not</em> reset here (AC6).",
         tips={"        self.active_set.invalidate();": "Rebuilt at the next ready entry."}),
    dict(id="bc-dropped", repo="bc", file=AP, kind="modified", title="<code>dropped_by_extension</code>, shared with the FR48 gate",
         segs=[dict(new=dict(start="the block an extension of `head` at")),
               dict(new=dict(start="    fn judge_head_extension("), old=dict(start="    fn judge_head_extension("),
                    pre="judge_head_extension")],
         keep_docs=True, squeeze=True,
         tags=[("add", "which block drops next", "AC5 check 4, DEC-204"), ("mod", "tail step carries the creator", "D2")],
         what="&#x201C;Which block would an extension of the head drop?&#x201D; is factored out of "
              "<code>judge_head_extension</code>: <code>Ok(None)</code> in the growth phase, the tail when the window is full, "
              "else <code>ancestor_at(head, S_head + 1 &#x2212; W)</code>.",
         why="Check 4 (&#x201C;no obligation due at the head&#x201D;) uses the same rule as the extension&#x2019;s binding, not "
             "an unconditional <code>classify_tail_drop(tail)</code>, which would refuse all support while a chain is shorter "
             "than <code>W</code> (M8).",
         tips={"        if sequence < w {": "Growth phase: nothing drops, nothing is due.",
               "            match self.dropped_by_extension(head, tail, w) {": "The same helper as check 4."}),
    dict(id="bc-tailread", repo="bc", file=AP, kind="modified", title="<code>TailStep</code>: the tail read also yields the creator",
         segs=[dict(new=dict(start="/// What a tail advance needs from the block that becomes")),
               dict(new=dict(start="enum Extension {"), old=dict(start="enum Extension {")),
               dict(new=dict(start="enum ChildStep {"), old=dict(start="enum ChildStep {")),
               dict(new=dict(start="    /// The [`TailStep`] of the block that becomes `S_tail`"),
                    old=dict(start="    /// The FR21 value of the block that becomes `S_tail` when the window")),
               dict(new=dict(start="    /// Reads a retained block and returns its FR21 value and creator"),
                    old=dict(start="    /// Reads a retained block and returns its FR21 value; `None` on a failed"))],
         keep_docs=True, tags=[("mod", "creator from the existing tail read", "D2, system-constraints 0.1 rule 3")],
         what="<code>new_tail_value</code> / <code>block_value_at</code> become <code>new_tail_step</code> / <code>tail_step_at</code>, "
              "returning the new tail&#x2019;s FR21 value and its creator from the same read; <code>ChildStep::Applied</code> "
              "carries the applied block&#x2019;s creator.",
         why="<code>BlockEntry</code> stores no creator, so this is how the counter learns the next decrement without a "
             "second read.",
         tips={"            creator: view.creator(),": "Same view, same read."}),
    dict(id="bc-promote", repo="bc", file=AP, kind="modified", title="<code>promote_head_extension</code>: enter and leave",
         segs=[dict(new=dict(start="    /// Promotes a block that passed the whole per-block step to the active"),
                    old=dict(start="    /// Promotes a block that passed the whole per-block step to the active")),
               dict(new=dict(start="    fn drive_forward_extension("), old=dict(start="    fn drive_forward_extension("),
                    pre="drive_forward_extension")],
         keep_docs=True, squeeze=True, tags=[("add", "window events maintain A", "AC4, D2")],
         what="<code>+1</code> for the promoted block&#x2019;s creator; on a tail advance, <code>advance_tail</code> removes the "
              "cached tail creator and caches the new tail&#x2019;s.",
         why="The steady-state path: one head extension, at most one tail advance, no extra read.",
         tips={"        self.active_set.add(creator);": "The block enters the window.",
               "            self.active_set.advance_tail(step.creator);": "The old tail leaves; the new tail's creator is cached."}),
    dict(id="bc-switch", repo="bc", file=AP, kind="modified", title="Switch path: <code>switch_toward</code>, <code>abort_switch</code>, "
                                                                     "<code>unwind_virtual_advances</code>",
         segs=[dict(new=dict(start="    fn switch_toward(&mut self, head: u32) -> SwitchOutcome {"),
                    old=dict(start="    fn switch_toward(&mut self, head: u32) -> SwitchOutcome {")),
               dict(new=dict(start="    /// A failed replay: unwinds the active set")),
               dict(new=dict(start="    /// Puts back the creators the replay's"))],
         squeeze=True, keep_docs=True,
         tags=[("add", "virtual advances decrement eagerly", "AC4, D2"), ("add", "unwind on failure", "D2")],
         what="Each replayed block <code>+1</code>s its creator; each virtual tail advance removes the creator of the block that "
              "leaves (the physical tail&#x2019;s first, then the one the previous advance read) at once. On success the "
              "commit only records the new tail creator; on any failure <code>abort_switch</code> puts the removed creators "
              "back, re-reading <code>advances &#x2212; 1</code> successors, then restores.",
         why="The commit executes the deferred tail advances without reading, so the decrements cannot wait for it; "
             "restore then undoes the replayed blocks and re-applies the old ones through the counted paths.",
         scrutiny=("risk", "trace a failed switch with two virtual advances: the replay removes the physical tail&#x2019;s creator "
                           "and the first successor&#x2019;s; <code>unwind</code> adds back <code>tail_creator()</code> (still the "
                           "physical tail&#x2019;s, never overwritten during the replay) and re-reads exactly one successor "
                           "(<code>1..advances</code>); <code>restore_original</code>&#x2019;s undo removes each replayed "
                           "creator and its re-apply adds the old ones. Confirm every early return now goes through "
                           "<code>abort_switch</code>, and that <code>set_tail_creator</code> runs only after a "
                           "<code>commit_switch</code> that did not invalidate."),
         tips={"                        self.active_set.remove(virtual_tail_creator);": "Eager: the commit advances without reads.",
               "                        virtual_tail_creator = step.creator;": "The next block to leave the virtual window.",
               "            self.active_set.set_tail_creator(virtual_tail_creator);": "After the commit's deferred advances.",
               "        self.active_set.add(self.active_set.tail_creator());": "The physical tail's creator, removed by the first virtual advance.",
               "                self.active_set.invalidate();": "A failed re-read: no support until the next ready entry."}),
    dict(id="bc-commit", repo="bc", file=AP, kind="modified", title="<code>commit_switch</code>: invalidate on a failed advance",
         new=dict(start="    fn commit_switch("), old=dict(start="    fn commit_switch("), squeeze=True,
         tags=[("mod", "unreachable breach invalidates", "D2, review patch")],
         what="The &#x201C;unreachable&#x201D; failed deferred advance now also invalidates the counter.",
         why="Without it the caller recorded the virtual tail&#x2019;s creator on a window that never moved (review finding).",
         tips={"                self.active_set.invalidate();": "The window did not move as the replay counted."}),
    dict(id="bc-undo", repo="bc", file=AP, kind="modified", title="Undo: the creator leaves the active set",
         segs=[dict(new=dict(start="    fn undo_active_head(&mut self)"), old=dict(start="    fn undo_active_head(&mut self)")),
               dict(new=dict(start="    /// Story 6.3 AC2: the exact inverse of the per-block step on the"),
                    old=dict(start="    /// Story 6.3 AC2: the exact inverse of the per-block step on the"),
                    pre="undo_committed_block")],
         squeeze=True, keep_docs=True, tags=[("mod", "undo is a window event", "AC4, D2")],
         what="<code>undo_committed_block</code> returns the creator from the view it already reads; "
              "<code>undo_active_head</code> removes it from the counter.",
         why="Used by the switch&#x2019;s backward walk and by the restore.",
         tips={"        self.active_set.remove(creator);": "The undone head leaves the window.",
               "        Ok(view.creator())": "From the read the undo already does."}),
    dict(id="bc-replayed", repo="bc", file=AP, kind="modified", title="<code>promote_replayed</code>, <code>restore_original</code>, "
                                                                       "<code>apply_stored_child</code>",
         segs=[dict(new=dict(start="    /// Promotes a block the replay (or the restore) just applied"),
                    old=dict(start="    /// Promotes a block the replay (or the restore) just applied")),
               dict(new=dict(start="    fn restore_original("), old=dict(start="    fn restore_original("), pre="restore_original"),
               dict(new=dict(start="    fn apply_stored_child("), old=dict(start="    fn apply_stored_child("), pre="apply_stored_child")],
         squeeze=True, keep_docs=True, tags=[("mod", "replayed blocks enter A", "D2")],
         what="A replayed (or re-applied) block&#x2019;s creator joins the counter; <code>apply_stored_child</code> reports it.",
         why="The restore re-applies the original chain through the same promotion, so the counts follow it back."),
    dict(id="bc-ready", repo="bc", file=AP, kind="modified", title="Ready entry: the floor reaches the head; <code>build_active_set</code>",
         segs=[dict(new=dict(start="    fn establish_snake_chain_window(&mut self) {"),
                    old=dict(start="    fn establish_snake_chain_window(&mut self) {")),
               dict(new=dict(start="    /// Story 6.4 D2: builds the active set by one walk over the window"))],
         squeeze=True, keep_docs=True,
         tags=[("add", "restart floor", "AC6, D8, DEC-198"), ("add", "one window walk per ready entry", "D2")],
         what="After the trim, <code>F = max(F, head)</code> and the counter is rebuilt by walking head to tail (at most "
              "<code>W</code> reads in one <code>#[inline(never)]</code> frame); a failed read, or no window, leaves it invalid.",
         why="One function covers every ready entry: genesis, FR3 promotion, restart and the DEC-205 re-entry. Raising "
             "<code>F</code> to the ready-entry head is what makes check 1 imply a complete-projection validation of "
             "<code>d</code> and <code>x</code>.",
         tips={"        self.non_conflict.raise_floor(head_seq);": "DEC-198's restart floor; also covers the re-entry, whose ring survives.",
               "        self.active_set.start_build(0);": "Valid for the walk; the real tail creator is set at the tail."}),
    dict(id="bc-delete", repo="bc", file=AP, kind="modified", title="<code>delete_subtree_with_followup</code> invalidates the counter",
         new=dict(start="    fn delete_subtree_with_followup(&mut self, target: u32) -> usize {"),
         old=dict(start="    fn delete_subtree_with_followup(&mut self, target: u32) -> usize {"), squeeze=True,
         tags=[("mod", "no window, no active set", "D2, review patch")],
         what="Deleting the active head clears head and tail; the counter is now invalidated with them.",
         why="Review finding: the counter stayed valid for a window that no longer existed.",
         tips={"            self.active_set.invalidate();": "Added in review."}),
]

# Doc/comment-only hunks no card above shows are collected per file by
# `leftover_doc_cards` (the card appears only when there is something left).
# Every production file the diff touches is listed, so a changed code line on no
# card stops the build. Test-only files (configuration `src/tests.rs`) are
# tabulated, and markdown docs are not carded.
_LEFT_WHY = "Doc-comment and comment hunks that no card above shows, verbatim from the diff; no behaviour changes."
LEFTOVER_DOCS = {
    ("cfg", LIB): ("cfg-left", "<code>BuildLimits</code> (the imported ceiling is now <code>required_support</code>&#x2019;s), "
                               "<code>CALLER_LIMITED_IDS</code> and <code>bounded</code>: the clamp wording replaced by "
                               "check 3.", _LEFT_WHY),
    ("cfg", ENC): ("enc-left", "", _LEFT_WHY),
    ("bc", AP): ("bc-left", "Comments in the receive path and the key-bound doc that no card above shows.", _LEFT_WHY),
    ("bc", AR): ("ap-left", "", _LEFT_WHY),
    ("bc", LIB): ("lib-left", "", _LEFT_WHY),
}
ALIGNMENT_ONLY = set()

FILE_SECTIONS = [
    ("cfg", LIB, "ID 10 literal-only with check 3; <code>max_aggregated_signatures</code> retired; ID 5 = "
                 "<code>mining_reward</code> (tests in <code>src/tests.rs</code>).",
     ["cfg-params", "cfg-registry", "cfg-lists", "cfg-accessor", "cfg-accept", "cfg-bound"]),
    ("cfg", ENC, "The name table.", ["enc-names"]),
    ("bc", AR, "The ADR-015 math, the ring and floor, the counter, the support message, the test seam (unit tests below "
               "the production code).",
     ["ap-module", "ap-msg", "ap-seed", "ap-size", "ap-bytes", "ap-ring", "ap-ring-impl", "ap-counter", "ap-seams"]),
    ("bc", LIB, "Test-only <code>std</code>; the re-export.", ["bc-lib"]),
    ("bc", AP, "The outcome, the Tier&#xA0;1 bound, the evaluation, the counter&#x2019;s maintenance at every window event "
               "(most additions are tests).",
     ["bc-imports", "bc-outcome", "bc-fields", "bc-assert", "bc-ctor", "bc-tier1", "bc-receive", "bc-eval", "bc-local",
      "bc-seams", "bc-header-sign", "bc-dropped", "bc-tailread", "bc-promote", "bc-switch", "bc-commit", "bc-undo",
      "bc-replayed", "bc-ready", "bc-reset", "bc-delete"]),
]

TEST_ROWS = [
    # approval.rs unit tests
    ("the_seed_preimage_is_pinned_byte_by_byte", "blockchain approval.rs", "seed layout (AC4, D7)",
     "The 22-byte preimage byte by byte with a non-zero currency passed explicitly, so its position and endianness are pinned "
     "despite the stub."),
    ("the_node_value_takes_the_digests_last_four_bytes", "blockchain approval.rs", "node value (AC4, D7, M3)",
     "The 36-byte preimage; the high word is digest[28..32] big-endian, the low word the node id."),
    ("the_support_message_bytes_are_pinned", "blockchain approval.rs", "signed content (AC7, D7)",
     "The 45-byte <code>MBSUP</code> layout."),
    ("the_subgroup_size_table", "blockchain approval.rs", "r_eff and m (AC4, DEC-172)",
     "<code>|A&#x2032;| &#x2208; {0, 1, 2, 3, 4, 100}</code> &#xD7; <code>required_support &#x2208; {1, 2, 40}</code>, plus "
     "<code>(0, 2)</code>; an empty <code>A&#x2032;</code> has no subgroup."),
    ("rank_counting_matches_a_sorted_reference", "blockchain approval.rs", "rank counting (AC4, M2)",
     "Equals a sort-based reference over random sets (deterministic seed); a larger <code>m</code> only adds members."),
    ("the_ring_records_and_detects_conflicts", "blockchain approval.rs", "ring verdicts (AC6, M4)",
     "Insert, conflict on another key, re-send of the same block."),
    ("the_ring_reuses_resolved_then_same_sequence_slots_else_abstains", "blockchain approval.rs", "ring reuse order (AC6, D8)",
     "A resolved slot is reused first; with all live, a same-<code>p</code> other-proposer entry is reused and only that slot "
     "changes; otherwise abstain."),
    ("the_support_floor_is_monotone", "blockchain approval.rs", "monotone floor (AC6, M9)",
     "A lower value never lowers <code>F</code>; a closed sequence stays closed."),
    ("the_counter_counts_and_invalidates_on_inconsistency", "blockchain approval.rs", "counter arithmetic (AC4)",
     "<code>+1</code> / <code>&#x2212;1</code>, invalid until built, checked arithmetic invalidates instead of wrapping."),
    ("the_parent_correction_matches_a_recomputed_window", "blockchain approval.rs", "p - 1 correction (AC4)",
     "The corrected membership equals a recomputed <code>[p &#x2212; W, p &#x2212; 1]</code> window, including a returning "
     "block by <code>d</code>&#x2019;s creator (review fix)."),
    # api.rs integration tests
    ("the_support_outcome_has_its_pinned_size", "blockchain api.rs", "size pin (AC2)",
     "<code>SupportMessage</code> 108&#xA0;B, <code>ReceiveBlockOutcome</code> 112&#xA0;B on Schnorr (92 / 96 on BLS)."),
    ("a_forged_direct_extension_is_refused", "blockchain api.rs", "direct-extension signature (AC3)",
     "A forged head extension is exact evidence and never stored &#x2014; the deferred FR16 item, already built by 6.0, pinned."),
    ("tier1_verifies_a_sibling_against_the_key_at_its_active_parent", "blockchain api.rs", "Tier 1 bound (AC3, D3, M6)",
     "A sibling by node 1 (seeded inside <code>(tail, p &#x2212; 1]</code>) is admitted verified, and a forged one is "
     "<code>Rejected(InvalidEvidence)</code> and not stored; a node 1 block whose parent lies below node 1&#x2019;s seeding "
     "is admitted unverified."),
    ("a_direct_deviation_is_endorsed", "blockchain api.rs", "shape (a), emission, growth phase (AC3, AC7, 3b, M8)",
     "Node 3 endorses node 4&#x2019;s deviation; all fields; the signature verifies over the 45 bytes; the ring says "
     "<code>SameBlock</code>; counter equals a window walk."),
    ("a_sibling_of_an_approval_less_deviation_is_endorsed", "blockchain api.rs", "shape (b) and the switch case (AC3)",
     "Node 2&#x2019;s side sibling of node 5&#x2019;s <code>d</code> is endorsed and stays Connected with the verified bit; "
     "then a heavier sibling becomes active through FR22 and is endorsed in shape (a)."),
    ("no_support_while_collecting", "blockchain api.rs", "not Ready (AC5)", "A collecting node returns no support."),
    ("no_support_for_a_block_by_u", "blockchain api.rs", "no deviation (AC3)", "A normal-form block by <code>u</code>."),
    ("no_support_when_local_is_the_proposer", "blockchain api.rs", "local = proposer (AC4)", "Local node 4 proposes."),
    ("no_support_when_local_is_u", "blockchain api.rs", "local = u (AC4, M1)", "Local node 1 is <code>u</code>, although in <code>A</code>."),
    ("no_support_when_local_is_outside_the_window", "blockchain api.rs", "local not in A (AC4)",
     "Node 2 created nothing in the window."),
    ("no_support_while_grace_refuses", "blockchain api.rs", "grace seam (AC5 check 2)", "The production value refuses."),
    ("no_support_for_a_conflicting_candidate", "blockchain api.rs", "non-conflict (AC5 check 3, M4, M11)",
     "Two shape-(b) siblings by node 2 beside node 5&#x2019;s <code>d</code>: only the ring refuses the second (review rewrite)."),
    ("no_support_once_us_block_is_held", "blockchain api.rs", "resolution stop (AC5 check 6)",
     "A block by node 1 (<code>u</code>) on #5 is held; the sibling gets nothing."),
    ("no_support_with_another_creator_above_p", "blockchain api.rs", "only d's creator above p (AC3, M13)",
     "A #7 by node 3 above <code>d</code> refuses the sibling."),
    ("no_support_with_a_full_ring", "blockchain api.rs", "abstain (AC6)", "16 live entries at other sequences: abstain."),
    ("the_active_set_is_taken_at_the_parent", "blockchain api.rs", "A at p - 1, leaving half (AC4, M7)",
     "Node 5 is in the counter only through <code>d</code> and its own #7; it does not endorse a sibling."),
    ("no_support_while_an_obligation_is_due_at_the_head", "blockchain api.rs", "obligation due (AC5 check 4, M5)",
     "On <code>W = 7</code> the next extension would drop #0, node 0&#x2019;s seed source; the same deviation is endorsed on "
     "<code>W = 16</code>."),
    ("no_support_after_the_head_advanced_past_the_horizon", "blockchain api.rs", "p + H <= S_head in-call (AC5 check 1)",
     "<code>x</code> arrives after its seven descendants (<code>H = 7</code>), which the drive promotes behind it."),
    ("no_support_at_or_below_the_restart_floor", "blockchain api.rs", "restart floor (AC6)",
     "A restarted node&#x2019;s floor is its ready-entry head; the sibling it would have endorsed is refused."),
    ("the_ring_survives_a_re_entry", "blockchain api.rs", "ring never cleared (AC6)",
     "After a DEC-205 re-entry to a lower head, <code>F</code> no longer covers 6 and only the ring refuses a conflicting "
     "candidate; a node that never endorsed <code>x</code> endorses it."),
    ("only_the_m_smallest_node_values_endorse", "blockchain api.rs", "rank on a chain (AC4, M2)",
     "With <code>required_support = 1</code> exactly the member of <code>{0, 3}</code> with the smaller node value endorses "
     "(review: asserts which)."),
    ("an_evaluation_in_production_reads_nothing", "blockchain api.rs", "zero reads in production (AC9 3d)",
     "With the seams at their defaults a direct <code>evaluate_support</code> call performs no storage read of any slot."),
    ("an_unverified_sibling_gets_no_support", "blockchain api.rs", "known safe case (AC3, test 4, M10)",
     "<code>d</code> is a balance block listing node 2, which moves node 2&#x2019;s seed source above <code>p &#x2212; 1</code>: "
     "the sibling is admitted unverified and gets nothing."),
    ("support_is_replay_deterministic", "blockchain api.rs", "determinism (AC8)",
     "Two nodes, <code>d</code> then <code>x</code>: byte-identical messages."),
    ("support_is_replay_deterministic_in_the_other_order", "blockchain api.rs", "determinism, other order (AC8)",
     "<code>x</code> first (direct), then the heavier <code>d</code> wins FR22 and is endorsed after the switch; two nodes agree."),
    ("a_dropped_block_returns_its_creator_to_the_parent_window", "blockchain api.rs", "returning half (AC4, M7)",
     "Second diagram: node 4 is in <code>A</code> at #11 only through #4, read back from the horizon."),
    ("a_returning_block_of_ds_creator_keeps_it_in_the_parent_window", "blockchain api.rs", "returning_d branch (AC4)",
     "Node 4&#x2019;s own <code>d</code> at 12 drops its #4; node 4 still endorses node 2&#x2019;s sibling."),
    ("no_support_for_a_normal_form_sibling", "blockchain api.rs", "normal-form sibling (AC3, M12)",
     "A shape-(b) sibling naming itself as <code>first_voted_node</code> gets nothing (review patch)."),
    # configuration
    ("required_support_is_bounded_by_the_backend_ceiling", "configuration tests.rs", "check 3 (AC1)",
     "1 and the ceiling accepted; 0 and ceiling + 1 <code>BoundViolation(10)</code>; no clamp at resolution."),
    ("required_support_is_literal_only", "configuration tests.rs", "literal-only (AC1, DEC-197)",
     "Bytecode under ID 10 is <code>BytecodeNotPermitted</code>."),
    ("an_absent_required_support_is_measured_by_its_default", "configuration tests.rs", "absent ID 10 (AC1, DEC-173)",
     "Content without ID 10 is accepted (the shipped backends aggregate 50) and resolves 40."),
    ("mining_reward_accepts_a_literal_and_a_program", "configuration tests.rs", "ID 5 row (AC1, D6)",
     "A <code>u32</code> literal and a program are both accepted."),
]

CHANGED_TESTS = [
    "<b>Blockchain, changed:</b> <code>init_sets_expected_defaults</code> and <code>init_is_equivalent_to_new</code> destructure "
    "the two new fields (invalid counter, empty ring, <code>F = 0</code>); <code>code_baked_defaults_reproduce_the_retired_stub</code> "
    "asserts <code>required_support() == 40</code> instead of the retired ceiling; the read-failing storage wrappers count "
    "every read (test 3d); five existing switch / window tests gained <code>assert_active_set_matches</code> (3c: after a tail "
    "advance, a window-anchored entry, a commit with advances, a restore after advances).",
    "<b><code>fr23_signature_prepass</code> rebased</b> (Task 5): its forged sibling of the active block <code>a2</code> is now "
    "refused at intake by the Tier&#xA0;1 bound, so the pre-pass case forges a block on a side block <code>s3</code> instead, "
    "and the old branch is no longer read at all.",
    "<b>Configuration, removed (5):</b> <code>required_support_is_floored_at_acceptance_and_clamped_at_resolution</code>, "
    "<code>the_required_support_clamp_reads_the_chains_own_ceiling</code>, "
    "<code>max_aggregated_signatures_is_bounded_by_the_backend_ceiling</code>, "
    "<code>a_computed_required_support_is_floored_by_fallback_and_capped_by_clamp</code>, "
    "<code>the_aggregation_ceiling_is_uniform_across_backends</code> (replaced by the compile-time <code>ceiling_fits</code> pin). "
    "<b>Changed:</b> <code>empty_override_set_resolves_every_default</code> (ID 10 = 40, no ID 5 accessor); a comment in "
    "<code>every_default_satisfies_its_own_bound</code>.",
    "<b>Not carded:</b> configuration <code>README.md</code> (the computed-parameter example and the clamp rule now say "
    "<code>required_support</code> is literal-only, checked against the aggregation ceiling).",
]

OPEN = [
    "<b>Story 8.5</b>: implement <code>grace_admits</code> over the creator order at <code>p &#x2212; 1</code>; the DEC-203 "
    "grace-expiry re-evaluation through <code>evaluate_support</code>; a <code>TickOutcome</code> support variant; measure the "
    "evaluation cost (deferred review finding).",
    "<b>Story 7.6</b>: replace the currency stub with the per-position projection &#x2014; and land before 8.5.",
    "<b>Story 6.6</b>: the evidence half of the resolution stop; signers in <code>A</code> and their decrement (O-037), with a "
    "re-check of the <code>u16</code> width; <code>supporter_vote_sum</code> by the amended D5 formula.",
    "<b>Story 6.7</b>: validate evidence on the same subgroup code (on the stub until 7.6) and check D5.",
    "<b>Story 6.5</b>: support intake reuses <code>support_message_bytes</code>; the radio <code>Support</code> layout.",
    "<b>Story 6.13</b>: twin votes as ring <code>kind = 1</code>, with the D7 encoding for the twin seed.",
    "<b>Story 7.2</b>: <code>mining_reward()</code> and FR6&#x2019;s <code>mined_amount</code> rule.",
    "<b>Merge order</b>: configuration&#xA0;#7 &#x2192; blockchain&#xA0;#33 (path dependency); knowledge base moonblokz-info&#xA0;#70.",
]

KB = [
    "<b>Ratification</b> (<code>27c2ef1</code>): decision rows DEC-212..219 for D1&#x2013;D8 and the open item O-037 (how an "
    "evidence signer&#x2019;s count is decremented when its block leaves the window; owner 6.6); amendment notes on DEC-192 "
    "(currency source pending), DEC-200 (boolean grace seam), DEC-157 (Tier&#xA0;1 bound at the parent), DEC-198 (key, "
    "resolved = <code>s &#x2264; F</code>, same-<code>p</code> reuse), DEC-109 (ID 5).",
    "<b>Follow-through</b> (<code>7e45be1</code>, <code>ee865f9</code>, <code>453f0bd</code>): FR12 (interim currency, formula, "
    "signature, ring, encodings), FR9, FR21, FR27; ADR-015&#x2019;s encodings section; architecture &#xA7;3.2 (owned variant), "
    "&#xA7;4.2, &#xA7;7.1; operating model &#xA7;6 (the &#x201C;recomputed&#x201D; <code>A</code> row dropped); epics notes for "
    "6.6, 6.7, 6.13, 7.2, 7.6, 8.5; stale tail-hash seeds removed (ADR index, implementation doc, DEC-185, AR-008).",
    "<b>Built status and footprint</b> (<code>e87cc74</code>): I-37, I-49 (the <code>u</code>-block half), I-51 (creators), "
    "specification check 3, the DEC rows; review corrections to DEC-213 and DEC-219 (<code>71ac570</code>).",
    "<b>D5 amendment</b> (<code>8eb3ed2</code>, 2026-11-12): DEC-216 becomes <code>B_k = h&#xB7;&#x3A3;(s_j + vs)</code>; "
    "DEC-183, DEC-182, FR12, FR21, FR27, AR-006 and the algorithm docs follow. It closes the &#x201C;approval depth vs "
    "<code>H</code>&#x201D; item the dev pass flagged. No code in this story depends on it.",
]

CHECKLIST = [
    "<b>Where <code>u</code> comes from.</b> It is read from a header, not the vote engine. Confirm that every block above the "
    "support floor was validated with a complete projection (ready extensions and switch replays use "
    "<code>Projection::COMPLETE</code>), and that every path into Ready goes through <code>establish_snake_chain_window</code>, "
    "which raises <code>F</code> to the head.",
    "<b>The Tier&#xA0;1 bound change is visible outside support.</b> A forged sibling of any flagged active block is now "
    "<code>Rejected(InvalidEvidence)</code> at intake. The active-chain flag also covers the horizon, where "
    "<code>max(parent, tail)</code> falls back to the tail: confirm that is the intended bound there, and that the "
    "<code>fr23_signature_prepass</code> rebase faithfully replaces the old case.",
    "<b>Counter maintenance on the switch path.</b> Eager decrements at each virtual advance, the tail creator recorded after "
    "the commit, <code>advances &#x2212; 1</code> re-reads on failure: trace one failed and one committed switch with two "
    "advances against <code>assert_active_set_matches</code>.",
    "<b>The <code>p &#x2212; 1</code> correction&#x2019;s premise</b>: the physical window is always "
    "<code>[max(0, S_head &#x2212; W + 1), S_head]</code> (the dismissed review decision, DEC-209). Any path that leaves a "
    "shorter window with the counter still valid?",
    "<b>Every invalidation site.</b> <code>reset_vote_engine</code>, the commit&#x2019;s failed advance, the deleted active head, "
    "a failed unwind read, a failed build walk. Is any projection change missing one (no window &#x2192; must be invalid)?",
    "<b>Same-<code>p</code> ring reuse.</b> The evicted proposer&#x2019;s second variant could be endorsed &#x2014; a twin, FR70 "
    "evidence. Acceptable, as D8 ratified, and is the &#x201C;first matching slot&#x201D; choice deterministic enough?",
    "<b>The measured stack.</b> <code>receive_block</code> grew only 144&#xA0;B, while the evaluation adds a 1&#xA0;KB mark array "
    "and read / sign frames. With <code>grace_admits</code> compiling to <code>false</code>, the measured path may not include "
    "them; Story 8.5 must re-measure (deferred finding).",
    "<b>The currency stub.</b> The seed is grindable until Story 7.6; is the &#x201C;7.6 before 8.5&#x201D; ordering recorded "
    "where the sprint planner will see it?",
    "<b>The new <code>unsafe</code>.</b> <code>ActiveSetCounter::init</code> writes <code>MAX_NODES</code> <code>u16</code> "
    "elements through a cast pointer; Miri <code>init_</code> passed (6).",
    "<b>Resolution-stop cost.</b> Check 6 scans all <code>MAX_BLOCKS</code> entries and reads one header per sibling at "
    "<code>p</code> &#x2014; fine for the reference table (600)?",
    "<b>Configuration.</b> An absent ID 10 is measured by its default at acceptance; the refusal path cannot run on a shipped "
    "backend (deferred). The README&#x2019;s rule 2 now says no parameter clamps &#x2014; still true?",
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
           '<li><a href="#shape">Worked examples</a></li>',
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
            'diffs below. Long doc-comments are elided behind an ellipsis marker, test '
            'code is tabulated rather than shown, the unchanged middle of a long method is replaced by a marker line, and '
            'the repositories&#x2019; markdown docs are not shown.</p></div>' % (segs, legend, total))


def kib(n):
    return "%.1f KiB" % (n / 1024.0)


def footprint_html():
    with open(FOOTPRINT_JSON, encoding="utf-8") as fh:
        fp = json.load(fh)
    b, a = fp["before"], fp["after"]
    rows = [("Binary size (flash, estimated node)", b["estimate"]["flash"], a["estimate"]["flash"]),
            ("RAM without stack (static, estimated node)", b["estimate"]["ram_other"], a["estimate"]["ram_other"]),
            ("Stack: Core 1 reservation (blockchain task)", b["estimate"]["stack_reserved"], a["estimate"]["stack_reserved"]),
            ("Stack: blockchain worst-case peak", b["estimate"]["stack_peak"], a["estimate"]["stack_peak"])]
    for entry in ("receive_block", "initialize_from_storage", "process_genesis", "on_tick"):
        rows.append(("Stack peak: <code>%s</code>" % entry, b["blockchain"]["stack"][entry], a["blockchain"]["stack"][entry]))
    out = []
    for label, x, y in rows:
        d = y - x
        cls = "grow" if d > 0 else ("shrink" if d < 0 else "flat")
        change = ("%+d B" % d) if abs(d) < 512 else ("%+.1f KiB" % (d / 1024.0))
        out.append('<tr><td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num %s">%s</td></tr>'
                   % (label, kib(x), kib(y), cls, change if d else "0"))
    return "".join(out)


def footprint_parts():
    with open(FOOTPRINT_JSON, encoding="utf-8") as fh:
        fp = json.load(fh)
    b, a = fp["before"], fp["after"]
    return (a["blockchain"]["flash"] - b["blockchain"]["flash"], a["node"]["flash"] - b["node"]["flash"],
            b["blockchain"]["ram"], a["blockchain"]["ram"], a["estimate"]["ram_other"] - b["estimate"]["ram_other"])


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
                   % (esc(t), esc(f), esc(ac), w) for t, f, ac, w in TEST_ROWS)


def diagrams_html(items=None):
    out = []
    for did, title, src, cap in (DIAGRAMS if items is None else items):
        if src.startswith("HTML:"):
            out.append('<figure class="dia" id="%s"><figcaption class="dia-h">%s</figcaption>'
                       '%s<figcaption class="dia-c">%s</figcaption></figure>'
                       % (did, esc(title), src[5:], cap))
            continue
        out.append('<figure class="dia" id="%s"><figcaption class="dia-h">%s</figcaption>'
                   '<pre class="mermaid">%s</pre><figcaption class="dia-c">%s</figcaption></figure>'
                   % (did, esc(title), src, cap))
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
td.num,th.num{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
td.grow{color:var(--warn);font-weight:600}td.shrink{color:var(--ok);font-weight:600}td.flat{color:var(--muted)}
.pill.removed{color:var(--risk);border-color:var(--del-edge)}
.pill.added{color:var(--ok);border-color:var(--add-edge)}
.seg.md{background:var(--warn)}.lg i.md{background:var(--warn)}
aside .side-h{overflow-wrap:anywhere}
.state.dismissed{color:var(--muted)}
table.sites td.ok{color:var(--ok)}table.sites td.no{color:var(--risk)}
.ruling h3{font-size:.98rem}
.sc .role{display:block;font-family:var(--ui);font-style:normal;font-weight:600;font-size:.64rem;color:var(--accent);
  letter-spacing:.02em;margin-top:1px}
.sc.z-dev{background:var(--surface);border:2px solid var(--accent)}
.sc.z-side{background:var(--surface);border:1px dashed var(--add-edge)}
.sc.z-oth{background:var(--del-bg);border-color:var(--del-edge);color:var(--del-ink)}
.sc.c-leave{background:var(--del-bg);border-color:var(--del-edge);color:var(--del-ink)}
.sc.c-ret{background:var(--add-bg);border:2px dashed var(--add-edge)}
.strip-legend i.z-dev{background:var(--surface);border:2px solid var(--accent)}
.strip-legend i.z-side{background:var(--surface);border:1px dashed var(--add-edge)}
.strip-legend i.z-oth,.strip-legend i.c-leave{background:var(--del-bg);border-color:var(--del-edge)}
.strip-legend i.c-ret{background:var(--add-bg);border:2px dashed var(--add-edge)}
.ring{display:grid;grid-template-columns:repeat(16,minmax(50px,1fr));gap:4px;min-width:880px}
.ringidx div{font-family:var(--mono);font-size:.6rem;color:var(--faint);text-align:center}
.rs{font-family:var(--mono);font-size:.74rem;font-weight:600;text-align:center;padding:6px 1px 4px;border-radius:4px;
  border:1px solid var(--border);background:var(--surface);line-height:1.25;font-variant-numeric:tabular-nums}
.rs small{display:block;font-family:var(--ui);font-weight:500;font-size:.6rem;color:var(--muted)}
.rs.r-empty{background:none;border-style:dashed;color:var(--faint)}
.rs.r-res{background:var(--surface2);border-style:dashed;color:var(--faint)}
.rs.r-live{background:var(--accent-soft);border-color:var(--accent)}
.rs.r-new{background:var(--add-bg);border-color:var(--add-edge)}
.rs.r-reuse{background:var(--surface);border:2px solid var(--warn)}
.rs[data-tip]{cursor:help}
.strip-legend i.r-empty{background:none;border-style:dashed}
.strip-legend i.r-res{background:var(--surface2);border-style:dashed}
.strip-legend i.r-live{background:var(--accent-soft);border-color:var(--accent)}
.strip-legend i.r-new{background:var(--add-bg);border-color:var(--add-edge)}
.strip-legend i.r-reuse{background:var(--surface);border:2px solid var(--warn)}
ol.pipe{margin:4px 0 0;padding-left:22px;max-width:92ch;font-size:.9rem}
ol.pipe li{margin-bottom:7px;padding-left:4px}
ol.pipe .ram,ol.pipe .io{display:inline-block;min-width:52px;text-align:center;font-family:var(--mono);font-size:.68rem;
  border-radius:999px;padding:0 7px;margin-right:8px;border:1px solid var(--border)}
ol.pipe .ram{color:var(--ok);border-color:var(--add-edge)}
ol.pipe .io{color:var(--warn);border-color:var(--warn)}
ul.kb{max-width:86ch;padding-left:20px}ul.kb li{margin-bottom:7px}
.sl{display:grid;grid-template-columns:150px repeat(7,minmax(128px,1fr));gap:5px;min-width:1100px}
.sl-h{font-size:.7rem;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:600;padding:0 2px 2px}
.sl-l{font-size:.82rem;padding:6px 8px;border-right:2px solid var(--border);line-height:1.3}
.sl-l small{display:block;color:var(--muted);font-size:.7rem}
.sl-c{min-height:54px;border-top:1px dashed var(--border);padding-top:4px}
.ev{font-size:.76rem;line-height:1.35;border-radius:4px;padding:5px 7px;border:1px solid var(--border);background:var(--surface);cursor:help}
.ev code{overflow-wrap:anywhere}
.sl-h.here{color:var(--accent)}
.ev .evs{display:block;font-family:var(--mono);font-size:.62rem;font-weight:700;letter-spacing:.03em;margin-bottom:2px}
.ev.b64{background:var(--accent-soft);border:1.5px solid var(--accent)}.ev.b64 .evs{color:var(--accent)}
.ev.later{background:var(--surface2);border:1px dashed var(--muted);color:var(--muted)}.ev.later .evs{color:var(--muted)}
.ev.quiet{background:var(--surface);color:var(--muted)}
.strip-legend i.ev-b64{background:var(--accent-soft);border:1.5px solid var(--accent)}
.strip-legend i.ev-later{background:var(--surface2);border:1px dashed var(--muted)}
.strip-legend i.ev-quiet{background:var(--surface)}
.prodnote{margin:12px 0 0;padding:8px 12px;border:1px solid var(--warn);border-radius:4px;background:var(--surface2);font-size:.86rem;max-width:92ch}
.pipe-row{display:flex;align-items:stretch;gap:6px;min-width:900px;margin-top:4px}
.mg{display:grid;grid-template-columns:minmax(0,1fr) 22px minmax(150px,210px);gap:0 6px;align-items:center;margin-top:4px}
.mg-br{display:flex;flex-direction:column;gap:8px;min-width:0}
.br{display:flex;align-items:stretch;gap:6px;min-width:0}
.br-l{writing-mode:vertical-rl;transform:rotate(180deg);font-size:.62rem;letter-spacing:.08em;text-transform:uppercase;
  color:var(--faint);text-align:center;font-weight:600}
.br .pb{min-width:0}
.pin{flex:0 0 132px;border:1px dashed var(--muted);border-radius:4px;padding:6px 8px;font-size:.74rem;line-height:1.35;
  color:var(--muted);background:var(--surface2);cursor:help;align-self:stretch;display:flex;align-items:center}
.mg-join{align-self:stretch;margin:28px 0;border:2px solid var(--accent);border-left:none;border-radius:0 8px 8px 0;position:relative}
.mg-join::after{content:"\\2192";position:absolute;right:-17px;top:50%;transform:translateY(-55%);color:var(--accent);font-size:1rem}
.pb.mg-out{align-self:center;border-width:2px}
.pa .pa-d{display:none}
.mg-wrap .nv{min-width:0}
.prose code,.dia-c code,.strip-h code{overflow-wrap:anywhere}
@media (max-width:720px){
  .mg{display:block}
  .br{flex-direction:column}
  .br-l{writing-mode:horizontal-tb;transform:none;text-align:left}
  .pin{flex:none}
  .mg-join{display:block;height:22px;margin:4px 0 4px 24px;border:none;border-left:2px solid var(--accent);border-radius:0}
  .mg-join::after{content:"\\2193";right:auto;left:-8px;top:auto;bottom:-14px;transform:none}
  .pa .pa-r{display:none}.pa .pa-d{display:inline}
  .mg-wrap .nv-row{grid-template-columns:78px minmax(60px,1fr) auto;grid-template-areas:"n bar s" "v v v";gap:2px 6px}
  .mg-wrap .nv-n{grid-area:n}.mg-wrap .nv-bar{grid-area:bar}.mg-wrap .nv-s{grid-area:s}
  .mg-wrap .nv-v{grid-area:v;font-size:.72rem}
  .mg-join::before{content:"the seed and the voting set meet here";position:absolute;left:12px;top:2px;
    font-size:.66rem;color:var(--accent);white-space:nowrap}
}
.pb{flex:1 1 0;border-radius:4px;padding:7px 9px;font-size:.78rem;line-height:1.35;border:1px solid var(--border);background:var(--surface);cursor:help}
.pb.pb64{background:var(--accent-soft);border-color:var(--accent)}
.pb b{display:block;font-size:.72rem;color:var(--muted);text-transform:none}
.pb span{display:block;font-family:var(--mono);font-size:.9rem;font-weight:600;margin:2px 0}
.pb small{display:block;color:var(--muted);font-size:.7rem}
.pa{align-self:center;color:var(--muted);font-size:1.1rem}
.nv{margin:10px 0 0;min-width:900px}
.nv-row{display:grid;grid-template-columns:120px minmax(240px,1fr) 180px 70px;gap:10px;align-items:center;padding:3px 6px;border-radius:4px;cursor:help;font-size:.8rem}
.nv-row.sign{background:var(--add-bg)}
.nv-n{font-family:var(--mono)}
.nv-bar{height:12px;background:var(--surface2);border:1px solid var(--border);border-radius:3px;overflow:hidden}
.nv-bar i{display:block;height:100%;background:var(--muted)}
.nv-row.sign .nv-bar i{background:var(--add-edge)}
.nv-v{font-family:var(--mono);font-variant-numeric:tabular-nums}
.nv-row.sign .nv-s{color:var(--ok);font-weight:600}.nv-row.quiet .nv-s{color:var(--muted)}
.nv-cut{border-top:2px dashed var(--add-edge);margin:3px 0 3px;position:relative;height:0}
.nv-cut span{position:absolute;right:6px;top:-9px;background:var(--surface);padding:0 6px;font-size:.68rem;font-family:var(--mono);color:var(--ok)}
.nv-note{font-size:.8rem;color:var(--muted);margin:6px 0 4px;max-width:92ch}

table.sites thead th{text-transform:none;letter-spacing:.01em;font-size:.76rem}
.ringidx{margin-bottom:2px}
"""

BODY = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.4 review</title>
__CSS__
</head>
<body>
<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">Story 6.4 &#xB7; ADR-015 deterministic subgroup selection, FR12 endorsement eligibility and the support
      message</p>
    <h1>A node can now decide, from chain state alone, whether to endorse a deviating block &#x2014; and sign the support
      message when it does</h1>
    <p class="prose"><b>Configuration:</b> the support threshold <code>required_support</code> (ID 10) becomes literal-only with
      default 40 and is checked against the backend&#x2019;s aggregation ceiling at acceptance (check 3), also when it is
      absent; the clamp and <code>max_aggregated_signatures</code> are retired, and ID 5 becomes the <code>mining_reward</code>
      row. <b>Blockchain:</b> at the end of <code>receive_block</code>, an admitted block <code>x</code> at sequence
      <code>p</code> on the active block at <code>p &#x2212; 1</code> is evaluated against seven checks; if the local node is
      in the deterministic ADR-015 subgroup of <code>A&#x2032;</code> (active creators at <code>p &#x2212; 1</code> minus the
      proposer and the originally-top creator <code>u</code>), it records the support in a 16-slot non-conflict ring and returns
      <code>AcceptedAndSendSupport</code> with a 45-byte multi-signed message. To feed it: a per-node active-set counter
      maintained at every window event, a monotone support floor <code>F</code>, and a Tier&#xA0;1 signature bound at the active
      parent. <b>Nothing is emitted in production yet</b>: the grace seam returns <code>false</code> until Story 8.5, and the
      seed&#x2019;s currency is a fixed stub until Story 7.6.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the two figures under
      <a href="#essence">The essence</a>; then the first two <a href="#shape">worked examples</a> (the two shapes and the
      <code>p &#x2212; 1</code> correction), then <a href="#bc-eval"><code>evaluate_support</code></a> and
      <a href="#bc-local"><code>local_in_subgroup</code></a>; then the counter&#x2019;s life cycle &#x2014;
      <a href="#ap-counter">the type</a>, <a href="#bc-promote">head extension</a>, <a href="#bc-switch">the switch path</a>,
      <a href="#bc-ready">the ready-entry build</a>; then <a href="#ap-ring-impl">the ring</a> with the third example, and
      <a href="#bc-tier1">the Tier&#xA0;1 bound</a>, the one behaviour change outside support. The configuration cards are
      quick. Scrutiny boxes sit on the load-bearing units.</div>
    <p class="prose dim" style="margin-top:14px">Branches <code>story-6-4-subgroup-support</code> against <code>main</code>,
      including the code-review fix commit: __BRANCHES__. The knowledge-base change is moonblokz-info #70 (branch
      <code>kb/story-6-4-ratification</code>), summarised under <a href="#kb">Knowledge base</a>, not shown as a diff.</p>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">Measured by <code>tools/footprint/footprint.py --base</code> with both repositories at <code>main</code>,
      on the reference tier, after the review fixes: the <code>moonblokz-node</code> release firmware plus the
      blockchain&#x2019;s flash and static RAM from the footprint probe at the architecture &#xA7;5 defaults (the node does not
      yet instantiate the blockchain, so these are estimates); stack is the Core&#xA0;1 reservation and the probe&#x2019;s
      worst-case path per API entry point. Of the flash change, the blockchain probe accounts for __BCFLASH__ and the node
      image for __NODEFLASH__ (the node itself is local, uncommitted work, copied unchanged to both sides). The static RAM
      growth, __BCRAM__, is exactly the two new fields: the active-set counter <code>[u16; 1000]</code> (2000&#xA0;B) and its
      tail creator (4&#xA0;B), the ring (16 &#xD7; 13 = 208&#xA0;B) and the floor (4&#xA0;B). <code>process_genesis</code>
      keeps the peak; the evaluation&#x2019;s frames are behind the grace seam (see the checklist).</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Metric</th><th class="num">Before</th><th class="num">After</th><th class="num">Change</th></tr></thead>
      <tbody>__FOOTPRINT__</tbody></table></div>
  </section>

  <section class="b" id="essence">
    <h2>The essence: an approval round, and who signs</h2>
    <p class="prose">What this story is, on the test fixtures&#x2019; real values: the first figure places Story 6.4 in a
      whole approval round, the second shows how the signing subgroup is drawn. The mechanisms behind them have their own
      <a href="#shape">worked examples</a> further down.</p>
    __ESSENCE__
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">Nine story decisions, all ratified by the Project Lead between 2026-11-09 and 2026-11-11 (the currency
      stub, D1, in a modified form), and one amendment after the code review (D5, 2026-11-12, knowledge base only). Each heading
      carries its story label and register number for reference (D1&#x2013;D8 = DEC-212..219; D9 is scoping).</p>
    __RULINGS__
  </section>

  <section class="b prose" id="kb">
    <h2>Knowledge base (moonblokz-info #70)</h2>
    <ul class="kb">__KB__</ul>
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">One public type and one public variant in the blockchain; on the configuration side one accessor and
      one constant retired, one constant added. The rest is crate-private.</p>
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
    <p class="prose">One BMAD <code>code-review</code> pass, 2026-11-11, three layers on Fable &#x2014; Blind Hunter, Edge
      Case Hunter, Acceptance Auditor. Two decisions (one dismissed, one resolved as option b1), twenty patches (all applied,
      grouped below; fix commit <code>348bace</code>), two deferrals, twenty-one dismissed. The real defects were in the
      counter&#x2019;s validity and in the shape (b) check.</p>
    __FINDINGS__
  </section>

  <section class="b" id="shape">
    <h2>Worked examples</h2>
    <p class="prose">The mechanisms, on concrete chains with real sequence numbers and creators from the story&#x2019;s test fixtures, plus one
      invented ring state. Blocks are coloured by zone; side blocks sit beneath their sequence. Hover a block or a slot for
      what the code does with it.</p>
    __DIAGRAMS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the changed item as a diff against <code>main</code>. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note; an italic <span style="color:var(--faint)">&#x22EF;</span>
      line marks elided doc-comments, an unchanged stretch of a long function, or where a segment comes from. Not carded:
      the test modules (listed under Tests) and the configuration README. The generator fails if a changed production line
      is on no card.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Blockchain <code>cargo test --lib</code> 355 &#x2192; 393 (38 new: 10 unit tests in
      <code>approval.rs</code>, 28 in the Story 6.4 banner of <code>api.rs</code>); configuration 68 &#x2192; 67 (+1 doctest;
      5 removed, 4 added); config-encoder 24; vote 58. Every integration test sets the grace override, starts from a fixture
      that does emit, and flips one condition. Negative checks, each made a named test fail: the <code>u</code> exclusion
      removed (M1), <code>&#x2264;</code> in the rank count (M2), the digest&#x2019;s first four bytes (M3), the ring ignoring the
      key (M4), the replay-completion check skipped (M5), Tier&#xA0;1&#x2019;s bound left at the tail (M6), <code>A</code> from
      the head instead of <code>p &#x2212; 1</code> (M7, both halves), an unconditional <code>classify_tail_drop(tail)</code> (M8),
      a non-monotone <code>F</code> (M9); from review, the verified bit ignored (M10), the chain-level conflict (M11), a
      normal-form sibling (M12), another creator above <code>p</code> (M13).</p>
    <div class="scroll"><table>
      <thead><tr><th>Test</th><th>File</th><th>Covers</th><th>What it asserts</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
    <p class="prose" style="margin-top:14px"><b>Changed tests and uncarded files:</b></p>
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

  <footer>Generated by <code>story-6-4-review.gen.py</code> from git objects only (<code>git show</code> of each base and the
    story branches; no working tree) and the footprint measurement in <code>story-6-4-review.footprint.json</code>. Re-run it
    after any change to the branches: the code comes from the source, the prose does not.</footer>
</main>
</div>
<div id="tip"></div>
__SCRIPTS__</body>
</html>
"""


def signed(n):
    return "%+d&#xA0;B" % n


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
    bc_flash, node_flash, bc_ram_b, bc_ram_a, est_ram = footprint_parts()
    # The probe's static RAM growth is exactly the two new fields at MAX_NODES = 1000:
    # the u16 counter and its tail creator, the 16 x 13 B ring and the floor.
    assert bc_ram_a - bc_ram_b == est_ram == 2 * 1000 + 4 + 16 * 13 + 4, (bc_ram_b, bc_ram_a, est_ram)
    branches = ", ".join("%s <code>%s</code> &#x2192; <code>%s</code> (draft PR #%d)"
                         % (REPOS[k][0], BASES[k], short(k, HEADS[k]), PRS[k]) for k in REPOS)
    scripts = SCRIPTS
    if not any(not d[2].startswith("HTML:") for d in DIAGRAMS + ESSENCE):
        # No mermaid diagram on this page: drop the CDN import, keep the inline script.
        scripts = SCRIPTS[SCRIPTS.index("<script>\n/* scrollspy */"):]
    page = BODY
    for token, value in [
        ("__CSS__", CSS.replace("</style>", EXTRA_CSS + "</style>")),
        ("__SCRIPTS__", scripts),
        ("__SIDEBAR__", sidebar()),
        ("__STATS__", stat_chips()),
        ("__BUDGET__", budget_bar()),
        ("__FOOTPRINT__", footprint_html()),
        ("__BCFLASH__", signed(bc_flash)),
        ("__NODEFLASH__", signed(node_flash)),
        ("__BCRAM__", signed(bc_ram_a - bc_ram_b)),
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
    non_ascii = sorted({hex(ord(c)) for c in page if ord(c) > 127})
    if non_ascii:
        raise SystemExit("non-ASCII glyphs in output: %s" % non_ascii)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("wrote %s (%.1f KB, pure ASCII, %d cards)" % (OUT, os.path.getsize(OUT) / 1024, len(CARDS)))
    print("budget:", _B, "added", _ADD, "deleted", _DEL)


if __name__ == "__main__":
    build()
