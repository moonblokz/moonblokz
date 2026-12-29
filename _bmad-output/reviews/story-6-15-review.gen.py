#!/usr/bin/env python3
"""Story 6.15 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, worked-example byte-layout strips, an AC/test
traceability table and a reviewer checklist. Output is a pure-ASCII local file;
it is never uploaded.

Six repositories change in this story, each on `story-6-15-protocol-sizing`
against its `main`. Both sides of every file are read with
`git show <ref>:<path>`, never from a working tree.

The footprint panel reads `story-6-15-review.footprint.json`, written by
`tools/footprint/footprint.py --json --base ...=main` (reference tier).

    python3 story-6-15-review.gen.py   ->   story-6-15-review.html
"""
import difflib
import json
import html
import os
import subprocess

ROOT = __file__.rsplit("/", 1)[0]
BRANCH = "story-6-15-protocol-sizing"
REPOS = {
    "ct": ("moonblokz-chain-types", BRANCH, "a70d4f1"),
    "cfg": ("moonblokz-configuration", BRANCH, "d3f3d79"),
    "st": ("moonblokz-storage", BRANCH, "4040f62"),
    "mp": ("moonblokz-mempool", BRANCH, "976ddf1"),
    "vote": ("moonblokz-vote", BRANCH, "921502e"),
    "bc": ("moonblokz-blockchain", BRANCH, "ddcb1ef"),
}
PRS = {"ct": 5, "cfg": 6, "st": 5, "mp": 3, "vote": 7, "bc": 32}


def git(repo, *args):
    return subprocess.run(["git"] + list(args), cwd=os.path.join(ROOT, REPOS[repo][0]),
                          capture_output=True, text=True, check=True).stdout


HEADS = {k: v[1] for k, v in REPOS.items()}
BASES = {k: v[2] for k, v in REPOS.items()}
for _k in REPOS:
    # The stated base must be the branch's fork point from main.
    assert git(_k, "merge-base", "main", HEADS[_k]).strip().startswith(BASES[_k]), _k
OUT = os.path.join(ROOT, "story-6-15-review.html")
FOOTPRINT_JSON = os.path.join(ROOT, "story-6-15-review.footprint.json")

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
    for n, ln in enumerate(lines_at(repo, HEADS[repo], path), 1):
        if ln.startswith("mod tests") or ln.startswith("pub mod tests"):
            return n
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
    """Split every added line of the six diffs, as the skill's awk pass does.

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
    ("story", "6.15", "protocol sizing: <code>u32</code> window, horizon and block size; block size and node cap as chain "
                      "parameters bounded by the build"),
    ("repos", "6 + KB", "chain-types, configuration (+ encoder), storage, mempool, vote, blockchain; knowledge base #69"),
    ("lines", "+%d / &#x2212;%d" % (_ADD, _DEL), "%d of the additions are test code" % _B["test"]),
    ("tests", "351 &#x2192; 355", "blockchain debug; chain-types 83 &#x2192; 87, configuration 65 &#x2192; 68 (+1 doctest), "
                                  "storage 22 &#x2192; 23, mempool 33, vote 58, encoder 24"),
    ("65536 tier", "built", "unit suites run except blockchain (build + clippy only); storage needs a 64&#xA0;MiB test stack"),
    ("clippy", "0 new", "<code>-D warnings</code>; mempool and storage keep their pre-existing rust 1.91 set"),
    ("new unsafe", "0", "Miri <code>init_</code>: blockchain 6, mempool 3, vote 2"),
    ("wire", "+2 B / +1 B", "per balance block (count <code>u32</code>) / per UTXO input (<code>output_index u16</code>)"),
    ("static RAM", "+2416 B", "<code>BlockEntry</code> 76 &#x2192; 80&#xA0;B &#xD7; 600, plus the wider build limits"),
]

BUDGET = [
    ("production logic", _B["logic"], "add"),
    ("doc-comments", _B["doc"], "doc"),
    ("test code", _B["test"], "test"),
    ("comments / blank / attrs", _B["misc"], "misc"),
    ("markdown docs (not carded)", _B["md"], "md"),
]

RULINGS = [
    ("D1 &#xB7; DEC-220", "The block capacity is a build tier: mutually exclusive cargo features in chain-types",
     "<code>block-size-2016</code> (default, the reference LoRa tier) and <code>block-size-65536</code>; exactly one, enforced "
     "by <code>compile_error!</code> exactly like the Schnorr backend guard, and forwarded by every dependent "
     "(the encoder pins it). <code>MAX_BLOCK_SIZE</code> stays a plain <code>pub const</code> whose value the build picks, so the "
     "~270 use sites do not change. Const generics were checked and found feasible on stable Rust, but rejected on cost: "
     "derived array lengths need workarounds, and about 270 signatures across six crates would change for gains no node "
     "needs. Amends DEC-108 (&#x201C;<code>MAX_BLOCK_SIZE</code> is the compile-time buffer width&#x201D;)."),
    ("D2 &#xB7; DEC-221", "Two tiers ship; megabyte-class tiers are an open item",
     "2016 and 65536 (the first above <code>u16</code>, which proves the widening on a real build). A 4&#xA0;MiB tier would "
     "compile but cannot run: whole-block stack buffers, the chain-config block embedded in every control-plane replica, "
     "and the available-UTXO bitfield. That buffer strategy is the new open item O-038 (&#x201C;buffer and storage strategy "
     "for MB-class tiers&#x201D;). Counts above <code>u16</code> fit no shipped tier, so they are proven on hand-built bytes."),
    ("D3 &#xB7; DEC-222", "Widen the balance count and the UTXO output index; keep the transaction count as a protocol bound",
     "Balance-entry count <code>u16</code> &#x2192; <code>u32</code> (prefix 6 &#x2192; 8&#xA0;B, <code>max_node_id</code> moves "
     "<code>[2..6]</code> &#x2192; <code>[4..8]</code>); UTXO input <code>output_index</code> <code>u8</code> &#x2192; "
     "<code>u16</code> (input 78 &#x2192; 79&#xA0;B); the transaction count stays <code>u16</code>, a bound of 65&#xA0;535 "
     "transactions per block. Max UTXO outputs per block (ID 4) and the build&#x2019;s bitfield width stay <code>u16</code>. "
     "The builders refuse the 65&#xA0;536th transaction and the 256th input or output instead of wrapping. Amends the "
     "sequence-indexed UTXO input model (ADR-016)."),
    ("D4 &#xB7; DEC-223", "The mempool still holds a whole block, with a <code>u32</code> index",
     "Ratified against the recommendation: <code>COMPACT_BYTES &#x2265; MAX_BLOCK_SIZE</code> stays (&#x201C;a node that "
     "cannot hold a block&#x2019;s worth of transactions cannot take part properly&#x201D;), and the index offsets become "
     "<code>u32</code> (+1&#xA0;KB RAM at 128 entries, once Epic 7 holds a mempool). Review decision (a) widened "
     "<code>entry_count</code> to <code>u16</code> as well. <code>MAX_TRANSACTION_SIZE</code> only sizes the "
     "<code>ComplexTransaction</code> builder. New rule, recorded for Story 7.3 (AC11): a transaction that cannot fit a "
     "block of the chain&#x2019;s limit is invalid at intake."),
    ("D5 &#xB7; DEC-224", "Block lengths in RAM are a plain <code>u32</code> on every tier",
     "<code>BlockEntry.len</code> and <code>Rank.len</code>; no tier-selected alias. Cost accepted for simplicity: "
     "<code>BlockEntry</code> 76 &#x2192; 80&#xA0;B, +4&#xA0;B &#xD7; 600 entries = +2.4&#xA0;KB static RAM on the RP2040."),
    ("D6 &#xB7; DEC-225", "A block above the build&#x2019;s capacity is a local refusal, never evidence",
     "<code>BlockView::from_bytes</code> refuses it (<code>InputTooLarge</code>) in the bridge, before "
     "<code>receive_block</code>; and acceptance never locks a chain whose <code>block_size_limit</code> exceeds the "
     "capacity. The pre-lock fallback stays <code>MAX_BLOCK_SIZE</code>, but it now means &#x201C;this build&#x2019;s "
     "capacity&#x201D;, not &#x201C;the structural ceiling every node shares&#x201D; (amends DEC-105). Build-side names: "
     "<code>block_size_max</code>, <code>node_count_max</code>."),
    ("D7 &#xB7; DEC-226", "The storage control plane stores <code>max_block_size</code> as <code>u32</code>, without a version bump",
     "Field 139..141 &#x2192; 139..143; every later offset moves by 2, entry 2161 &#x2192; 2163&#xA0;B. "
     "<code>CONTROL_PLANE_VERSION</code> stays 1 because nothing is deployed. A record in the other layout fails its CRC, "
     "loads as <code>ControlPlaneCorrupted</code>, and the node re-initializes: the documented rollback, no migration code."),
    ("D8 &#xB7; DEC-227", "Configuration IDs 3, 21, 30 are four bytes; ID 3&#x2019;s ceiling becomes a build check",
     "Block-size limit (ID 3), window (ID 21) and verification horizon (ID 30) are <code>u32</code>, with <code>u32</code> "
     "accessors; <code>BuildLimits</code> gains <code>u32</code> capacities and <code>block_size_max</code>. The ceiling of ID 3 "
     "moves from the universal bounds to the build-capacity check (check 5, <code>check_build_limit</code>); its floor "
     "(<code>&gt; HEADER_SIZE</code>, check 10) stays universal. Amends the <code>u16</code> widths in the literal-only "
     "block-size limit (DEC-099), the caller-stated build limits (DEC-104) and the verification horizon (DEC-160)."),
    ("D9 &#xB7; DEC-228", "The network&#x2019;s node cap is chain parameter ID 32 <code>max_node_count</code>",
     "<code>u32</code>, literal-only, default 1000; acceptance bounds it by the build&#x2019;s <code>MAX_NODES</code> "
     "(<code>BuildLimits::node_count_max</code>, check 18) and floors it at 1 (check 17). A registration with "
     "<code>new_node_id &#x2265; cap</code>, or a balance block with <code>max_node_id &#x2265; cap</code>, is exact evidence "
     "(<code>NodeCountExceeded</code>); the two silent <code>&lt; MAX_NODES</code> guards go. ID 31 "
     "<code>grace_period_step_ms</code> is registered first as a data row, so the registry stays dense. Review patches: an "
     "over-cap FR3 floor balance block is evidence before it seeds the watermark; with no configuration held the cap falls "
     "back to <code>MAX_NODES</code>."),
]


def _bf(cls, name, typ, at, ex="", grow=1, tip=""):
    t = (' data-tip="%s"' % tip) if tip else ""
    exs = ('<span class="ex">%s</span>' % ex) if ex else ""
    where = ("%s @%s" % (typ, at)).strip() if at else typ
    return ('<div class="bf %s" style="flex-grow:%s"%s><b>%s</b><small>%s</small>%s</div>'
            % (cls, grow, t, name, where or "&#xA0;", exs))


def _row(title, fields):
    return '<div class="bytes-h">%s</div><div class="bytes">%s</div>' % (title, "".join(fields))


_LEG = ('<div class="strip-legend"><span class="lg"><i class="b-chg"></i>widened field</span>'
        '<span class="lg"><i class="b-mov"></i>unchanged field, moved</span>'
        '<span class="lg"><i class="b-old"></i>the old width</span>'
        '<span class="lg"><i class="b-free"></i>unused</span></div>')

D_BALANCE = "HTML:" + '<div class="strip-wrap">' + _LEG + "".join([
    _row("main &#x2014; a 39-entry balance block on the reference tier (payload capacity 1894&#xA0;B)", [
        _bf("old", "count", "u16", "0..2", "27 00 = 39", 2, "nodeinfo_count, two bytes: at most 65 535 entries."),
        _bf("", "max_node_id", "u32", "2..6", "0F 00 00 00 = 15", 3),
        _bf("", "39 entries", "48 B each", "6..1878", "1872 B", 9),
        _bf("free", "unused", "", "1878..1894", "16 B", 2)]),
    _row("Story 6.15 &#x2014; the same block, with the widened count (D3, DEC-222)", [
        _bf("chg", "count", "u32", "0..4", "27 00 00 00 = 39", 2, "read_u32_le(payload, 0): a balance replay is never split by its count."),
        _bf("mov", "max_node_id", "u32", "4..8", "0F 00 00 00 = 15", 3, "BALANCE_MAX_NODE_ID_OFFSET = 4."),
        _bf("mov", "39 entries", "48 B each", "8..1880", "1872 B", 9),
        _bf("free", "unused", "", "1880..1894", "14 B &#x2014; a 40th needs 48", 2,
            "The builder refuses the 40th entry with PayloadTooLarge (a_reference_balance_block_holds_39_entries).")]),
    _row("The width proof, on hand-built bytes (<code>balance_count_is_read_as_a_u32</code>)", [
        _bf("chg", "count", "u32", "0..4", "01 00 01 00 = 65&#xA0;537", 2,
            "A u16 read of the same bytes gives 1 (negative check N1 catches it)."),
        _bf("mov", "max_node_id", "u32", "4..8", "07 00 00 00 = 7", 3),
        _bf("free", "no entry bytes", "", "8..", "content_length() = None", 11,
            "The declared count over-runs the bytes, so there is no structural length.")]),
]) + "</div>"

D_UTXO = "HTML:" + '<div class="strip-wrap">' + _LEG.replace("</div>", '<span class="lg"><i class="b-out"></i>past the bitfield</span></div>') + "".join([
    _row("main &#x2014; UTXO input entry, 78&#xA0;B", [
        _bf("", "type", "u8", "0", "00", 1),
        _bf("", "block_sequence", "u32 LE", "1..5", "D4 C3 B2 A1", 3),
        _bf("old", "output_index", "u8", "5", "09", 1, "One byte: index 256 would not fit at all."),
        _bf("", "amount", "u64 LE", "6..14", "08 07 &#x2026; 01", 4),
        _bf("", "signature", "64 B", "14..78", "77 &#xD7; 64", 6)]),
    _row("Story 6.15 &#x2014; 79&#xA0;B (<code>utxo_input_entry_is_79_bytes_with_le_sequence_index_and_amount</code>)", [
        _bf("", "type", "u8", "0", "00", 1),
        _bf("", "block_sequence", "u32 LE", "1..5", "D4 C3 B2 A1 = 0xA1B2C3D4", 3),
        _bf("chg", "output_index", "u16 LE", "5..7", "09 03 = 0x0309 (777)", 2,
            "Covers ID 4's full u16 range. 777 parses and round-trips through UtxoInputView."),
        _bf("mov", "amount", "u64 LE", "7..15", "08 07 &#x2026; 01", 4),
        _bf("mov", "signature", "64 B", "15..79", "77 &#xD7; 64", 6)]),
    _row("Where the index lands: the referenced block&#x2019;s available-UTXO bitfield (32&#xA0;B = 256 bits per "
         "<code>BlockEntry</code>)", [
        _bf("", "byte 0", "bits", "0..8", "outputs 0&#x2013;7", 2),
        _bf("", "&#x2026;", "", "", "", 2),
        _bf("", "byte 31", "bits", "248..256", "outputs 248&#x2013;255", 2),
        _bf("out", "index 256", "byte", "32", "outside: unavailable", 3,
            "utxo_available reads false past the bitfield: exact evidence UtxoUnavailable. A u8 truncation would alias it to output 0 (N2)."),
        _bf("out", "index 777", "byte", "97", "outside: unavailable", 3)]),
]) + "</div>"

D_CP = "HTML:" + '<div class="strip-wrap">' + _LEG + "".join([
    _row("main &#x2014; one control-plane replica, 2161&#xA0;B (reference tier, 32&#xA0;B key)", [
        _bf("", "version", "u8", "0", "01", 1),
        _bf("", "key size", "u8", "1", "20 = 32", 1),
        _bf("", "private key", "32 B", "2..34", "", 2),
        _bf("", "node id", "u32", "34..38", "", 1.5),
        _bf("", "params size", "u8", "38", "64 = 100", 1),
        _bf("", "init params", "100 B", "39..139", "", 2.5),
        _bf("old", "max_block_size", "u16", "139..141", "E0 07 = 2016", 2,
            "Written as MAX_BLOCK_SIZE as u16: 65 536 would truncate to 0."),
        _bf("", "chain-config block", "2016 B", "141..2157", "", 5),
        _bf("", "CRC32", "u32", "2157..2161", "", 1.5)]),
    _row("Story 6.15 &#x2014; 2163&#xA0;B, still version 1 (no version bump, D7, DEC-226)", [
        _bf("", "version", "u8", "0", "01", 1),
        _bf("", "key size", "u8", "1", "20 = 32", 1),
        _bf("", "private key", "32 B", "2..34", "", 2),
        _bf("", "node id", "u32", "34..38", "", 1.5),
        _bf("", "params size", "u8", "38", "64 = 100", 1),
        _bf("", "init params", "100 B", "39..139", "", 2.5),
        _bf("chg", "max_block_size", "u32", "139..143", "E0 07 00 00 = 2016", 2,
            "Compared on load with MAX_BLOCK_SIZE: a mismatch is ControlPlaneIncompatible."),
        _bf("mov", "chain-config block", "2016 B", "143..2159", "", 5),
        _bf("mov", "CRC32", "u32", "2159..2163", "", 1.5,
            "CRC over bytes 0..2159, checked first of all.")]),
    _row("An old record under the new firmware (<code>a_record_in_the_two_byte_layout_loads_as_corrupted</code>)", [
        _bf("", "bytes 0..2157", "old layout", "0..2157", "CRC computed over 0..2159 instead", 12,
            "The new loader hashes two bytes of the old CRC as if they were chain-config bytes."),
        _bf("old", "old CRC", "u32", "2157..2161", "", 1.5),
        _bf("free", "tail", "", "2161..2163", "00 00", 1),
        _bf("old", "read as CRC", "u32", "2159..2163", "mismatch &#x2192; Corrupted", 2,
            "The CRC check runs before the version check, so the unchanged version byte 1 is never consulted.")]),
]) + "</div>" + (
    '<ol class="steps"><li><b>Load</b> &#x2014; all replicas: all-zero is <code>Uninitialized</code>; then the CRC at the new '
    'offset fails, so <code>ControlPlaneCorrupted</code>; the version, key-size, params-size and <code>max_block_size</code> '
    'checks (each <code>Incompatible</code>) are never reached.</li>'
    '<li><b>The reverse</b> (a new record under the old firmware) fails the same way: the old loader reads its CRC at 2157.</li>'
    '<li><b>Rollback</b> &#x2014; the node treats any load error as uninitialized, waits for <code>/I_&#x2026;</code>, and '
    '<code>init</code> wipes identity, chain configuration and blocks. That equals a version bump&#x2019;s outcome without '
    'the bump; the version byte no longer tells the two layouts apart, acceptable only while nothing is deployed.</li></ol>')

D_ACCEPT = "HTML:" + (
    '<div class="scroll"><table class="sites">'
    '<thead><tr><th>Chain content declares</th><th>Reference node<br/><code>block-size-2016</code>, <code>MAX_NODES = 1000</code>'
    '<br/>(<code>block_size_max 2016</code>, <code>node_count_max 1000</code>)</th>'
    '<th>Large node (hypothetical)<br/><code>block-size-65536</code>, <code>MAX_NODES = 4000</code><br/>'
    '(<code>block_size_max 65536</code>, <code>node_count_max 4000</code>)</th></tr></thead><tbody>'
    '<tr><td>A &#x2014; nothing (defaults: limit 2016, cap 1000)</td><td class="ok">accepts &#x2014; an absent ID is measured '
    'by its default: 2016 &#x2264; 2016, 1000 &#x2264; 1000</td><td class="ok">accepts</td></tr>'
    '<tr><td>B &#x2014; <code>block_size_limit 8000</code></td><td class="no">refuses: check 5, the block buffer, '
    '<code>BoundViolation(3)</code></td><td class="ok">accepts (8000 &#x2264; 65536)</td></tr>'
    '<tr><td>C &#x2014; <code>max_node_count 2000</code></td><td class="no">refuses: check 18, the node capacity, '
    '<code>BoundViolation(32)</code></td><td class="ok">accepts (2000 &#x2264; 4000)</td></tr>'
    '<tr><td>D &#x2014; <code>block_size_limit 70000</code></td><td class="no">refuses: check 5, the block buffer</td>'
    '<td class="no">refuses: check 5, the block buffer (70&#xA0;000 &gt; 65&#xA0;536)</td></tr>'
    '<tr><td>E &#x2014; <code>block_size_limit 122</code></td><td class="no">refuses: check 10, the header floor, universal</td>'
    '<td class="no">refuses: the same universal check &#x2014; no build can disagree</td></tr>'
    '</tbody></table></div>'
    '<div class="bytes-h">Then blocks arrive: a block a build cannot frame is a local refusal, never evidence (D6, DEC-225)</div>'
    '<div class="scroll"><table class="sites"><thead><tr><th>Block</th><th>Reference node</th><th>Large node</th></tr></thead><tbody>'
    '<tr><td>3000&#xA0;B on chain A</td><td class="loc">local refusal: <code>BlockView::from_bytes</code> &#x2192; '
    '<code>InputTooLarge</code> in the bridge; <code>receive_block</code> never sees it</td>'
    '<td class="no">exact evidence: Tier&#xA0;1 <code>BlockTooLarge</code> (3000 &gt; the locked limit 2016)</td></tr>'
    '<tr><td>5000&#xA0;B on chain B</td><td class="loc">local refusal (cannot frame it; never locked chain B anyway)</td>'
    '<td class="ok">judged normally (5000 &#x2264; 8000)</td></tr>'
    '<tr><td>9000&#xA0;B on chain B</td><td class="loc">local refusal</td>'
    '<td class="no">exact evidence: <code>BlockTooLarge</code> (9000 &gt; 8000)</td></tr>'
    '</tbody></table></div>')

_SEQ_LEG = ('<div class="strip-legend"><span class="lg"><i class="q-cfg"></i>chain configuration</span>'
            '<span class="lg"><i class="q-ok"></i>accepted</span><span class="lg"><i class="q-ev"></i>exact evidence '
            '(<code>NodeCountExceeded</code>)</span></div>')


def _sq(cls, head, body, wm="", tip=""):
    t = (' data-tip="%s"' % tip) if tip else ""
    w = ('<span class="wm">%s</span>' % wm) if wm else ""
    return '<div class="sq %s"%s><b>%s</b>%s%s</div>' % (cls, t, head, body, w)


def _seq(title, cells):
    return '<div class="bytes-h">%s</div><div class="seqrow">%s</div>' % (title, "".join(cells))


D_NODECAP = "HTML:" + '<div class="strip-wrap">' + _SEQ_LEG + "".join([
    _seq("1. Ready head extensions on a chain declaring <code>max_node_count = 2</code>; the build&#x2019;s "
         "<code>MAX_NODES</code> is 16 (<code>fr6_registration_at_the_node_cap_is_evidence_in_ready</code>)", [
        _sq("", "#0 genesis", "registers node 0", "watermark 0", "Genesis #0 never advances the watermark (FR54(h))."),
        _sq("cfg", "#1 chain config", "cap 2", ""),
        _sq("ok", "#2 registers node 1", "1 &lt; 2", "watermark 1 &#xB7; key seeded"),
        _sq("ev", "#3 registers node 2", "2 &#x2265; 2 &#x2192; <code>Rejected(InvalidEvidence)</code>",
            "head stays #2 &#xB7; watermark 1 &#xB7; node 2 unseeded",
            "Only the chain rule can refuse it: 2 is far below the build's 16 slots.")]),
    _seq("2. The same blocks on a chain declaring cap 3 (the contrast half of the test)", [
        _sq("", "#0 genesis", "registers node 0", "watermark 0"),
        _sq("cfg", "#1 chain config", "cap 3", ""),
        _sq("ok", "#2 registers node 1", "1 &lt; 3", "watermark 1"),
        _sq("ok", "#3 registers node 2", "2 &lt; 3", "watermark 2 &#xB7; node 2 seeded")]),
    _seq("3. The FR3 pass, window-anchored, cap 16 = <code>MAX_NODES</code> "
         "(<code>fr6_registration_at_the_node_cap_is_evidence_in_the_pass</code>)", [
        _sq("cfg", "#99 config anchor", "cap 16", ""),
        _sq("ok", "#100 balance block", "<code>max_node_id 15</code>", "floor seeds watermark 15"),
        _sq("ev", "#101 registers node 16", "the next id by the watermark, but 16 &#x2265; 16", "evidence at #101",
            "On main this registration passed: the watermark silently stayed at 15 and the key was dropped, while a build "
            "with more slots recorded it - two builds, two projections."),
        _sq("empty", "", "")]),
    _seq("4. One below the cap, where cap = <code>MAX_NODES</code> (<code>fr6_registration_just_below_the_node_cap_registers</code>)", [
        _sq("cfg", "#99 config anchor", "cap 16", ""),
        _sq("ok", "#100 balance block", "<code>max_node_id 14</code>", "watermark 14"),
        _sq("ok", "#101 registers node 15", "15 &lt; 16", "slot 15 seeded &#xB7; watermark 15",
            "The equality the guard removal rests on: the last legal id still has a slot."),
        _sq("empty", "", "")]),
    _seq("5. An over-cap balance block (<code>fr6_balance_block_at_the_node_cap_is_evidence</code>)", [
        _sq("cfg", "#99 config anchor", "cap 16", ""),
        _sq("ev", "#100 balance block", "<code>max_node_id 16</code> &#x2265; 16", "evidence before it seeds the watermark",
            "Review patch: the FR3 floor pre-seed checks the cap first, so no block is ever measured against an over-cap watermark."),
        _sq("ok", "variant: #100", "<code>max_node_id 15</code>", "passes"),
        _sq("empty", "", "")]),
]) + "</div>"

DIAGRAMS = [
    ("d-balance", "Balance payload prefix: the count widens to four bytes, max_node_id moves by two", D_BALANCE,
     "Byte offsets are within the payload, after the 122&#xA0;B header. On the reference tier the payload holds 1894&#xA0;B: "
     "<code>(1894 &#x2212; 8) / 48 = 39.3</code>, so a balance block still carries 39 entries (it was "
     "<code>(1894 &#x2212; 6) / 48 = 39.3</code>), and the 39-entry block is 2002&#xA0;B. The transaction payload&#x2019;s "
     "2-byte count does not change. Hover a field for the code that reads it."),
    ("d-utxo", "UTXO input entry: output_index u8 to u16, and what an index past the bitfield means", D_UTXO,
     "The example is the chain-types wire test. The index is block-wide, over the referenced block&#x2019;s UTXO-output stream; "
     "an index the protocol can now express but the build&#x2019;s 256-bit bitfield cannot hold reads as unavailable and is "
     "exact evidence (<code>utxo_out_of_bounds_index_is_unavailable</code> covers 256 and 65&#xA0;535). No input signature "
     "is built yet; the Story 7.1 preimage will cover the 2-byte field."),
    ("d-cp", "Storage control-plane record: max_block_size u16 to u32 without a version bump", D_CP,
     "Offsets on the reference tier (<code>PRIVATE_KEY_SIZE = 32</code>, <code>INIT_PARAMS_SIZE = 100</code>, "
     "<code>MAX_BLOCK_SIZE = 2016</code>); the memory and the rp2040 backends share the layout. On the rp2040 backend the "
     "entry must fit one 4096&#xA0;B page, so the ceiling is now <code>MAX_BLOCK_SIZE &#x2264; 3949</code> and the 65536 tier "
     "does not compile there (intended: the tier is the binary&#x2019;s choice)."),
    ("d-accept", "One chain, two builds: who accepts, and what a too-large block becomes", D_ACCEPT,
     "The chain declares its limits; each build checks them against its own capacities at acceptance (check 5 for the block "
     "size, check 18 for the node cap, both <code>check_build_limit</code>). The large node is an invented example build. "
     "Once locked, every node judges blocks against the <em>chain&#x2019;s</em> limit; a block a build cannot frame never "
     "reaches it. Both nodes refuse the 3000&#xA0;B block on chain A, but the classification differs &#x2014; the review "
     "corrected a doc that claimed the verdicts never differ."),
    ("d-nodecap", "The node cap at work: five worked chains, matching the node-cap tests (AC10)", D_NODECAP,
     "The rule reads only the transaction (or the balance block) and the held configuration, so it applies in every "
     "projection, complete or not. Hover the cells for what changed against <code>main</code>."),
]

API_ROWS = [
    ("<code>block-size-2016</code> / <code>block-size-65536</code>", "cargo features", "added pub",
     "Exactly one per binary; forwarded by configuration, storage, mempool, vote and blockchain; pinned by the encoder.",
     "every Cargo.toml"),
    ("<code>MAX_BLOCK_SIZE</code>", "pub const usize", "modified pub",
     "Its value is the tier: 2016 or 65536. Asserted <code>&#x2264; u32::MAX</code>.", "chain-types block.rs"),
    ("<code>MAX_TRANSACTION_SIZE</code>", "pub const usize", "added pub",
     "<code>min(33&#xA0;157, MAX_PAYLOAD_SIZE &#x2212; 2)</code>: 1892 on 2016, 33&#xA0;157 on 65536. Sizes "
     "<code>ComplexTransaction</code> only.", "chain-types transaction.rs"),
    ("<code>BalanceBlockPayloadView::count</code>", "fn(&amp;self) -&gt; u32", "modified pub",
     "Was <code>u16</code>.", "chain-types balance.rs"),
    ("<code>UtxoInputView::output_index</code>, <code>ComplexTransaction::add_utxo_input</code>", "u16", "modified pub",
     "Was <code>u8</code>; the four add-methods now refuse the 256th input or output.", "chain-types transaction.rs"),
    ("<code>BuildLimits</code>", "pub struct", "modified pub",
     "<code>snake_chain_length_max</code>, <code>max_blocks</code> become <code>u32</code>; new <code>block_size_max</code>, "
     "<code>node_count_max</code>; <code>utxo_unspent_bits</code> stays <code>u16</code>.", "configuration lib.rs"),
    ("<code>ActiveConfig::block_size_limit</code>, <code>active_chain_length</code>, <code>verification_horizon</code>",
     "fn(&amp;self) -&gt; u32", "modified pub", "Were <code>u16</code>.", "configuration lib.rs"),
    ("<code>ActiveConfig::max_node_count</code>", "fn(&amp;self) -&gt; u32", "added pub", "Resolves ID 32.",
     "configuration lib.rs"),
    ("<code>parameter::GRACE_PERIOD_STEP_MS</code> (31), <code>parameter::MAX_NODE_COUNT</code> (32)", "pub const u8",
     "added pub", "<code>PARAMETER_COUNT</code> 30 &#x2192; 32; next free identifier 33.", "configuration lib.rs"),
    ("<code>config_encoder::NAMES</code>", "[(&amp;str, u8); 32]", "modified pub",
     "Gains both names; <code>REFERENCE_BUILD_LIMITS</code> gains 2016 and 1000.", "config-encoder lib.rs"),
    ("<code>Mempool::entry_count</code> / <code>byte_usage</code>", "u16 / u32", "modified pub", "Were <code>u8</code> / "
     "<code>u16</code>.", "mempool lib.rs"),
    ("<code>Blockchain::BUILD_LIMITS</code>", "pub const BuildLimits", "modified pub",
     "States <code>block_size_max = MAX_BLOCK_SIZE</code> and <code>node_count_max = MAX_NODES</code>.", "blockchain api.rs"),
    ("<code>ValidationReason::NodeCountExceeded</code>", "enum variant", "added crate",
     "A registration or balance block at or above the chain&#x2019;s node cap.", "blockchain api.rs"),
    ("<code>max_node_count</code>", "fn(&amp;self) -&gt; u32", "added private",
     "The held configuration&#x2019;s cap, else <code>MAX_NODES</code>.", "blockchain api.rs"),
    ("<code>BlockEntry::len</code> / <code>set_len</code>, <code>Rank.len</code>, <code>tier1_gate</code>&#x2019;s limit",
     "u32", "modified crate", "Were <code>u16</code>.", "blockchain blocks.rs, branch_value.rs, staged_validation.rs"),
]

AC_ROWS = [
    ("AC1", "Block capacity as a build tier: two exclusive features, the guard, the forwarding, the encoder pin, "
     "<code>MAX_BLOCK_SIZE &#x2264; u32::MAX</code> (D1, D2).",
     "chain-types <code>Cargo.toml</code>, <code>lib.rs</code> guard, <code>block.rs</code>; every dependent&#x2019;s "
     "<code>Cargo.toml</code>", "Both tiers build (the gate list, AC9); the guard fires on none or two"),
    ("AC2", "Wire format: balance count <code>u32</code>, <code>output_index u16</code>, the transaction count a protocol "
     "bound, the builder overflows fixed, <code>MAX_TRANSACTION_SIZE</code> (D3).",
     "<code>balance.rs</code>, <code>BlockBuilder</code>, <code>transaction.rs</code>",
     "<code>balance_count_is_read_as_a_u32</code>, <code>a_reference_balance_block_holds_39_entries</code>, "
     "<code>the_65536th_transaction_is_refused</code>, <code>the_256th_input_and_output_are_refused</code>, "
     "<code>utxo_input_entry_is_79_bytes_with_le_sequence_index_and_amount</code>"),
    ("AC3", "Configuration: IDs 3, 21, 30 four bytes; <code>u32</code> accessors; <code>BuildLimits</code> capacities; "
     "ID 3&#x2019;s ceiling a build check (D8).",
     "registry, <code>BuildLimits</code>, <code>limits_are_expressible</code>, <code>check_bound</code>, "
     "<code>check_build_limit</code>, both lists, encoder",
     "<code>block_size_limit_is_bounded_by_the_build_block_buffer</code>, "
     "<code>a_capacity_at_the_top_of_its_width_is_not_expressible</code>, the 70&#xA0;000 window in "
     "<code>verification_horizon_is_bounded_by_the_window_and_the_block_storage</code>, encoder "
     "<code>the_acceptance_checks_of_the_runtime_are_applied</code>"),
    ("AC4", "Blockchain: <code>BUILD_LIMITS</code> states the capacities; <code>u32</code> block lengths; an oversized block "
     "is a local refusal (D5, D6).",
     "<code>BUILD_LIMITS</code>, <code>BlockEntry</code>, <code>Rank</code>, <code>block_size_limit</code>, "
     "<code>tier1_gate</code>, <code>receive_block</code> doc",
     "the <code>BlockEntry</code> 80&#xA0;B pin, the rebased fixtures (four-byte <code>W</code>/<code>H</code>, byte-identical "
     "to the builder), chain-types <code>from_bytes_rejects_oversize</code>"),
    ("AC5", "Mempool: still at least one block; <code>u32</code> index (D4); review: <code>entry_count u16</code>.",
     "<code>IndexEntry</code>, <code>Mempool</code> fields and asserts, <code>insert_tx</code>, "
     "<code>compact_after_removal</code>",
     "<code>a_transaction_is_stored_past_a_u16_offset</code>, <code>more_than_255_entries_are_held</code>"),
    ("AC6", "Storage: <code>u32</code> control-plane field, version stays 1, rollback by re-init (D7).",
     "both backends&#x2019; offsets, serialize / deserialize, the rp2040 guard; <code>lib.rs</code> assert",
     "<code>a_record_in_the_two_byte_layout_loads_as_corrupted</code>; <code>conformance.rs</code> restates +4"),
    ("AC7", "Vote: forward the tier; suites on both tiers.", "vote <code>Cargo.toml</code>", "58 tests on both tiers"),
    ("AC8", "Radio <code>AddBlock</code> carries at most 2000&#xA0;B &lt; 2016: recorded, not fixed.", "&#x2014;",
     "deferred-work entry and the radio KB note"),
    ("AC9", "Gates on both tiers, footprint, negative checks N1&#x2013;N6.", "&#x2014;",
     "see the stat chips and Tests; N5 (control-plane field written as <code>u16</code>) is caught only on the 65536 tier"),
    ("AC10", "The node cap as chain parameter ID 32, checks 17 / 18, the evidence rule, the guards removed (D9).",
     "registry, <code>check_bound</code>, <code>check_build_limit</code>, <code>run_processing_pass</code>, "
     "<code>derive_block</code>, <code>apply_transaction</code>, <code>invert_transactions</code>",
     "<code>max_node_count_is_bounded_by_the_build_node_capacity</code>, "
     "<code>grace_period_step_is_registered_and_accepts_both_forms</code>, the four <code>fr6_*node_cap*</code> tests"),
    ("AC11", "A transaction that cannot fit a block of the chain&#x2019;s limit is invalid at intake: recorded for Story 7.3.",
     "&#x2014;", "epics 7.3 note, the PRD&#x2019;s transaction-intake rule (FR14), deferred-work"),
]

FINDINGS = [
    ("decision (a)", "warn", "decided", "The mempool&#x2019;s <code>u8</code> entry count capped a large tier at 255 transactions",
     "A 65536-tier block holds about 647 node transfers, so the mempool held &#x201C;a block&#x201D; by bytes only, and FR33 "
     "eviction would start on slot count with the buffer under 40&#xA0;% full.",
     "Project Lead: (a) &#x2014; <code>entry_count: u16</code>, <code>MAX_ENTRIES &#x2264; u16::MAX</code> as a compile-time "
     "assertion, a 300-entry test."),
    ("patch", "risk", "fixed", "The FR3 floor pre-seed set the watermark from an uncapped <code>max_node_id</code>",
     "The floor balance block seeded the watermark before the cap rule ever saw the block.",
     "The pre-seed checks the cap first and returns <code>NodeCountExceeded</code> at the floor block."),
    ("patch", "risk", "fixed", "The node-cap rule failed open with no configuration held",
     "With the <code>&lt; MAX_NODES</code> guards gone, a configuration-less step could have moved the watermark past the "
     "node arrays.", "<code>max_node_count()</code> falls back to <code>MAX_NODES</code>."),
    ("patch", "warn", "fixed", "Tests that did not test what they claimed",
     "The mempool offset test never stored past 65&#xA0;535 (34 &#xD7; 1890 = 64&#xA0;260); no blockchain test spent an "
     "<code>output_index &#x2265; 256</code>; no <code>cap &#x2212; 1</code> case with cap = <code>MAX_NODES</code>; no encoder "
     "test for IDs 3 and 32; no content near <code>u32::MAX</code>; weak <code>is_err()</code> / <code>!matches!</code> "
     "assertions; builder refusals did not check that nothing was written.",
     "All added or tightened (six findings)."),
    ("patch", "warn", "fixed", "Forwarding and assertions missing",
     "Mempool still pinned <code>schnorr-crypto-bigint</code>; no const assert beside the storage "
     "<code>MAX_BLOCK_SIZE as u32</code> casts.", "Mempool forwards all three backends with a default; "
     "<code>storage/lib.rs</code> asserts <code>&#x2264; u32::MAX</code>."),
    ("patch", "info", "fixed", "&#x201C;Two builds never disagree on a verdict&#x201D; overstated",
     "A block above a smaller build&#x2019;s capacity is evidence on a larger build locked to a smaller chain limit, and a "
     "local refusal on the smaller build.", "<code>block_size_limit</code> doc: both refuse; the classification differs."),
    ("patch", "info", "fixed", "Stale docs and text (five findings)",
     "&#x201C;Four of &#xA7;6&#x2019;s checks&#x201D; (five), <code>bounded</code> omitting ID 32, two &#x201C;<code>u16</code> "
     "capacity&#x201D; comments, the <code>Blockchain</code> doc block left above a <code>const _</code>, the "
     "<code>SMALL_BLOCK_SIZE_LIMIT</code> doc, storage docs; KB mismatches; the deferred-work entry for the transaction-size "
     "rule (AC11); README tier commands.",
     "Applied (blockchain <code>a92c63d</code>, configuration <code>544c28e</code>, chain-types <code>24fe7a4</code>, storage "
     "<code>ddd276b</code>, mempool <code>c7789f8</code>, KB <code>7848ee7</code>)."),
    ("defer", "info", "deferred", "ID 31 <code>grace_period_step_ms</code> accepts 0 in both forms",
     "It has no <code>check_bound</code> floor.", "Deferred to its consumer, Story 8.5."),
    ("dismissed", "info", "dismissed", "Thirteen findings dismissed", "Listed in the story&#x2019;s review record.",
     "No change."),
]

AP = "src/api.rs"
LIB = "src/lib.rs"
CT_BLOCK = "src/block.rs"
CT_TX = "src/transaction.rs"
ENC = "tools/config-encoder/src/lib.rs"
BM = "src/backend_memory.rs"
BR = "src/backend_rp2040.rs"

CARDS = [
    # ---- moonblokz-chain-types ---------------------------------------------------
    dict(id="ct-features", repo="ct", file="Cargo.toml", kind="modified", title="The two block-size tier features",
         new=dict(start="default = [", end="block-size-65536 = []"),
         old=dict(start="default = [", end='schnorr-num-bigint-dig = ["moonblokz-crypto/schnorr-num-bigint-dig"]'),
         tags=[("add", "block capacity is a build tier", "AC1, D1, DEC-220"), ("add", "two tiers ship", "D2, DEC-221")],
         what="<code>block-size-2016</code> joins <code>default</code>; <code>block-size-65536</code> is the only other tier. "
              "Neither enables anything: the tier only selects a constant.",
         why="Every crate that sizes a buffer by <code>MAX_BLOCK_SIZE</code> reads one build-wide value; plain "
             "<code>cargo build</code> / <code>cargo test</code> are unchanged.",
         tips={'default = ["schnorr-crypto-bigint", "block-size-2016"]': "The reference LoRa tier is the default.",
               "block-size-65536 = []": "The first tier above u16 (D2)."}),
    dict(id="ct-guard", repo="ct", file=LIB, kind="added", title="Exactly-one-tier guard and the new export",
         segs=[dict(new=dict(start="// Exactly one block-size tier", end="pub mod balance;", extra=-1)),
               dict(new=dict(start="pub use transaction::{", end="};"), old=dict(start="pub use transaction::{", end="};"),
                    pre="re-exports")],
         tags=[("add", "one tier per binary", "AC1, D1")],
         what="Two <code>compile_error!</code>s, for no tier and for both, in the form of the Schnorr guard above them; "
              "<code>MAX_TRANSACTION_SIZE</code> is re-exported.",
         why="Feature unification makes a mixed graph silently pick both; the guard turns that into a build error "
             "(the reason the encoder pins and the 65536 gate never uses <code>--workspace</code>).",
         tips={'#[cfg(all(feature = "block-size-2016", feature = "block-size-65536"))]': "Two tiers unified into one build."}),
    dict(id="ct-maxblock", repo="ct", file=CT_BLOCK, kind="modified", title="<code>MAX_BLOCK_SIZE</code> per tier",
         new=dict(start="/// This build's block capacity in bytes: the largest", end="const _: () = assert!(MAX_BLOCK_SIZE <= u32::MAX as usize);"),
         old=dict(start="/// Maximum encoded block size in bytes.", end="pub const MAX_BLOCK_SIZE: usize = 2016;"),
         keep_docs=True, tags=[("mod", "build capacity, not protocol", "D1, D6, DEC-225")],
         what="A plain constant chosen by <code>#[cfg]</code>; <code>HEADER_SIZE</code>, the offsets and "
              "<code>MAX_PAYLOAD_SIZE</code> stay derived from it. The <code>u32</code> assertion backs every lossless "
              "<code>as u32</code> cast downstream.",
         why="The chain&#x2019;s maximum is configuration ID 3; this is only what this build can frame, hold and store.",
         tips={"const _: () = assert!(MAX_BLOCK_SIZE <= u32::MAX as usize);": "Every capacity and block length is a u32 (D5, D8).",
               "pub const MAX_BLOCK_SIZE: usize = 65536;": "65 536 = u16::MAX + 1: the widening is real."}),
    dict(id="ct-balance-consts", repo="ct", file="src/balance.rs", kind="modified", title="Balance prefix 6 &#x2192; 8 bytes",
         new=dict(start="/// Size of the balance payload header", end="pub(crate) const BALANCE_MAX_NODE_ID_OFFSET: usize = 4;"),
         old=dict(start="/// Size of the balance payload header", end="pub(crate) const BALANCE_HEADER_SIZE: usize = 6;"),
         keep_docs=True, tags=[("mod", "balance count u32", "AC2, D3, DEC-222")],
         what="<code>count u32 &#x2016; max_node_id u32</code>; the <code>max_node_id</code> offset gets a name.",
         why="A balance block replays the whole roster; at large tiers it holds more than 65&#xA0;535 entries and must not be "
             "split by its count (first diagram).",
         tips={"pub(crate) const BALANCE_HEADER_SIZE: usize = 8;": "Payload content length is now 8 + count * 48."}),
    dict(id="ct-balance-view", repo="ct", file="src/balance.rs", kind="modified", title="Balance view reads a <code>u32</code> count",
         segs=[dict(new=dict(start="pub(crate) fn payload_content_len("), old=dict(start="pub(crate) fn payload_content_len(")),
               dict(new=dict(start="    /// Number of node-info entries."), old=dict(start="    /// Number of node-info entries.")),
               dict(new=dict(start="    /// Highest node id known to the network"), old=dict(start="    /// Highest node id known to the network")),
               dict(new=dict(start="pub struct BalanceIterator<'a> {"), old=dict(start="pub struct BalanceIterator<'a> {"))],
         keep_docs=True, tags=[("mod", "balance count u32", "AC2, D3")],
         what="<code>payload_content_len</code>, <code>count()</code>, <code>max_node_id()</code> and the iterator&#x2019;s "
              "<code>remaining</code> follow the new prefix.",
         why="<code>content_length</code> (FR59&#x2019;s padded read-back) uses <code>payload_content_len</code>: an over-running "
             "count yields <code>None</code> through the checked arithmetic, never a wrong length.",
         tips={"    let count = read_u32_le(payload, 0) as usize;": "Negative check N1: a u16 read here fails the hand-built test.",
               "        read_u32_le(self.data, BALANCE_MAX_NODE_ID_OFFSET)": "Was offset 2."}),
    dict(id="ct-builder", repo="ct", file=CT_BLOCK, kind="modified", title="<code>BlockBuilder</code>: a <code>u32</code> item count",
         segs=[dict(new=dict(start="use crate::balance::{", end="};"),
                    old=dict(start="use crate::balance::", end="use crate::balance::{BALANCE_HEADER_SIZE, BalanceBlockPayloadView, NodeInfo};"),
                    pre="imports"),
               dict(new=dict(start="pub struct BlockBuilder {"), old=dict(start="pub struct BlockBuilder {")),
               dict(new=dict(start="    pub fn add_node_info("), old=dict(start="    pub fn add_node_info(")),
               dict(new=dict(start="    pub fn set_max_node_id("), old=dict(start="    pub fn set_max_node_id(")),
               dict(new=dict(start="    fn ensure_managed_payload("), old=dict(start="    fn ensure_managed_payload("))],
         keep_docs=True, tags=[("mod", "balance count u32", "AC2, D3")],
         what="<code>item_count</code> is shared by both payload kinds and becomes <code>u32</code>. The balance path checks the "
              "add, writes four count bytes and puts <code>max_node_id</code> at 4..8; the empty prefix is zero-filled "
              "whole.",
         why="The builder is what every test fixture and the future emit path (Epic 8) use; its bytes must match the view.",
         tips={"        self.payload[0..4].copy_from_slice(&self.item_count.to_le_bytes());": "Four count bytes (was 0..2).",
               "    item_count: u32,": "Shared: the transaction path narrows it back (append_item)."}),
    dict(id="ct-append", repo="ct", file=CT_BLOCK, kind="modified", title="<code>append_item</code> refuses the 65&#xA0;536th transaction",
         new=dict(start="    /// Appends one transaction."), old=dict(start="    fn append_item("),
         keep_docs=True, tags=[("mod", "transaction count a protocol bound", "AC2, D3, DEC-222")],
         what="The next count is computed as a <code>u16</code> first; past 65&#xA0;535 the builder returns "
              "<code>MalformedBlock(&quot;too many transactions&quot;)</code> before writing anything.",
         why="The transaction payload keeps its 2-byte count (65&#xA0;535 per block; a signed transaction is at least 101&#xA0;B, "
             "so that is about 6.6&#xA0;MB of transactions). It used to wrap silently.",
         tips={"        let item_count = u16::try_from(self.item_count + 1)": "The protocol bound, checked before the write.",
               "        self.item_count += 1;": "Wrapped at 65 536 before."}),
    dict(id="ct-utxo-layout", repo="ct", file=CT_TX, kind="modified", title="UTXO input layout: <code>output_index u16</code>",
         segs=[dict(new=dict(start="// UTXO input body layout", end="const UTXO_INPUT_BODY_SIZE: usize = UTXO_INPUT_SIGNATURE_OFFSET + UTXO_INPUT_SIGNATURE_SIZE;"),
                    old=dict(start="// UTXO input body layout", end="const UTXO_INPUT_BODY_SIZE: usize = UTXO_INPUT_SIGNATURE_OFFSET + UTXO_INPUT_SIGNATURE_SIZE;")),
               dict(new=dict(start="/// Zero-copy view of a UTXO input body", end="pub struct UtxoInputView<'a> {"),
                    old=dict(start="/// Zero-copy view of a UTXO input body", end="pub struct UtxoInputView<'a> {")),
               dict(new=dict(start="    pub fn output_index(&self)"), old=dict(start="    pub fn output_index(&self)"))],
         keep_docs=True, tags=[("mod", "output index u16", "AC2, D3, ADR-016")],
         what="The amount moves from body offset 5 to 6; <code>UTXO_INPUT_SIZE</code> follows (78 &#x2192; 79&#xA0;B with the "
              "type byte). The view reads two little-endian bytes.",
         why="The index is block-wide over the referenced block&#x2019;s UTXO outputs, whose count is chain parameter ID 4, a "
             "<code>u16</code>; 256 outputs per block would have been a hard ceiling for large blocks (second diagram).",
         tips={"const UTXO_INPUT_AMOUNT_OFFSET: usize = UTXO_INPUT_OUTPUT_INDEX_OFFSET + 2;": "Two index bytes; everything after shifts by one."}),
    dict(id="ct-maxtx", repo="ct", file=CT_TX, kind="added", title="<code>MAX_TRANSACTION_SIZE</code>",
         new=dict(start="/// The largest encoded transaction this build can hold", end="const _: () = assert!(REGISTRATION_SIZE <= MAX_TRANSACTION_SIZE);"),
         keep_docs=True, tags=[("add", "builder buffer size", "AC2, D4, DEC-223")],
         what="<code>min(5 + 2 + 255&#xB7;89 + 255&#xB7;41, MAX_PAYLOAD_SIZE &#x2212; 2)</code> = <code>min(33&#xA0;157, &#x2026;)</code>: "
              "1892&#xA0;B on the reference tier, 33&#xA0;157&#xA0;B on 65536. The asserts prove the formula uses the largest "
              "input and output kinds.",
         why="Without it the 65536 tier&#x2019;s <code>ComplexTransaction</code> would carry a 65&#xA0;414&#xA0;B buffer. Not a "
             "validity rule: validity is the chain&#x2019;s <code>block_size_limit</code> (AC11, Story 7.3).",
         tips={"    let protocol = TX_HEADER_SIZE + 2 + 255 * BALANCE_INPUT_SIZE + 255 * UTXO_OUTPUT_SIZE;": "33 157 B: the u8 counts' maximum."}),
    dict(id="ct-complex", repo="ct", file=CT_TX, kind="modified", title="<code>ComplexTransaction</code> buffer",
         segs=[dict(new=dict(start="pub struct ComplexTransaction {"), old=dict(start="pub struct ComplexTransaction {")),
               dict(new=dict(after="pub struct ComplexTransaction {", start="    pub fn new(vote: u32) -> Self {"),
                    old=dict(after="pub struct ComplexTransaction {", start="    pub fn new(vote: u32) -> Self {"))],
         tags=[("mod", "builder buffer size", "D4")],
         what="<code>[u8; MAX_PAYLOAD_SIZE]</code> &#x2192; <code>[u8; MAX_TRANSACTION_SIZE]</code>: &#x2212;2&#xA0;B of stack on "
              "the reference tier, about 32&#xA0;KB less on 65536.",
         why="A transaction never needs the whole payload: the count prefix of the block is outside it."),
    dict(id="ct-inputs", repo="ct", file=CT_TX, kind="modified", title="Input builders refuse the 256th input",
         segs=[dict(new=dict(start="    pub fn add_utxo_input("), old=dict(start="    pub fn add_utxo_input(")),
               dict(new=dict(start="    pub fn add_balance_input("), old=dict(start="    pub fn add_balance_input("))],
         squeeze=True, tags=[("mod", "no silent count wrap", "AC2, D3"), ("mod", "output index u16", "ADR-016")],
         what="The next input count is taken first (and refused at 256), the bound becomes <code>MAX_TRANSACTION_SIZE</code>, "
              "the UTXO index is written as two bytes, and the count byte is written with the data instead of "
              "<code>+= 1</code> afterwards.",
         why="<code>self.data[5] += 1</code> wrapped 255 &#x2192; 0 with no check: a 256-input transaction would have claimed "
             "zero inputs.",
         tips={"        let input_count = self.next_input_count()?;": "Refused before any byte is written.",
               "        self.data[5] += 1;": "The latent u8 wrap."}),
    dict(id="ct-outputs", repo="ct", file=CT_TX, kind="modified", title="Output builders refuse the 256th output",
         segs=[dict(new=dict(start="    pub fn add_utxo_output("), old=dict(start="    pub fn add_utxo_output(")),
               dict(new=dict(start="    pub fn add_balance_output("), old=dict(start="    pub fn add_balance_output("))],
         tags=[("mod", "no silent count wrap", "AC2, D3")],
         what="The same pattern on <code>output_count</code> (byte 6).",
         why="Carry-forwards (FR51) merge up to 255 outputs; the 256th must be refused, not wrapped.",
         tips={"        let output_count = self.next_output_count()?;": "Refused at 256."}),
    dict(id="ct-next", repo="ct", file=CT_TX, kind="added", title="<code>next_input_count</code> / <code>next_output_count</code>",
         new=dict(start="    /// The input count after one more input.", end="    }", nth=2),
         keep_docs=True, tags=[("add", "no silent count wrap", "AC2")],
         what="<code>checked_add(1)</code> on the count byte, mapped to <code>MalformedBlock</code>.",
         why="Shared by the four add-methods, so the 255 bound is stated once."),
    # ---- moonblokz-configuration ----------------------------------------------------
    dict(id="cfg-features", repo="cfg", file="Cargo.toml", kind="modified", title="Tier forwarding",
         new=dict(start="default = [", end='block-size-65536 = ["moonblokz-chain-types/block-size-65536"]', extra=1),
         old=dict(start="default = [", end='default = ["schnorr-crypto-bigint"]', extra=1),
         tags=[("add", "forward the tier", "AC1")],
         what="Both tiers forwarded to chain-types, the reference tier in <code>default</code>.",
         why="This crate names chain-types with <code>default-features = false</code>, so it must forward the tier exactly as "
             "it forwards <code>schnorr-*</code>."),
    dict(id="cfg-limits", repo="cfg", file=LIB, kind="modified", title="<code>BuildLimits</code>: <code>u32</code> capacities, block buffer, node capacity",
         segs=[dict(new=dict(start="use moonblokz_chain_types::{", end="};"), old=dict(start="use moonblokz_chain_types::{", end="};"),
                    pre="imports"),
               dict(new=dict(start="/// The per-build capacities a chain's declared values must fit inside"),
                    old=dict(start="/// The per-build capacities a chain's declared values must fit inside")),
               dict(new=dict(start="/// Whether `limits` leaves a bound violation expressible"),
                    old=dict(start="/// Whether `limits` leaves a bound violation expressible"), pre="limits_are_expressible")],
         keep_docs=True, squeeze=True,
         tags=[("add", "block buffer capacity", "AC3, D8, DEC-227"), ("add", "node capacity", "AC10, D9, DEC-228")],
         what="Window and block-storage capacities widen to <code>u32</code>; <code>block_size_max</code> and "
              "<code>node_count_max</code> are new; the spent-bit width stays <code>u16</code>. "
              "<code>limits_are_expressible</code> gains two conjuncts. The crate no longer imports "
              "<code>MAX_BLOCK_SIZE</code> at all.",
         why="The caller (the blockchain) owns the capacities; acceptance measures the chain against them. A capacity at the "
             "top of its parameter&#x2019;s width would make a violation unframable, so it must stay below "
             "<code>u32::MAX</code> (negative check N4).",
         scrutiny=("info", "<code>max_blocks</code> still needs no conjunct: with <code>W</code> and <code>H</code> four bytes wide "
                   "the largest framable <code>W + 2&#xB7;H</code> is <code>3&#xB7;(2&#xB3;&#xB2;&#x2212;1)</code>, above any "
                   "<code>u32</code> capacity &#x2014; and <code>check_window_horizon</code> computes it in <code>u64</code>."),
         tips={"    pub block_size_max: u32,": "The build's MAX_BLOCK_SIZE (check 5).",
               "    pub node_count_max: u32,": "The build's MAX_NODES (check 18).",
               "    ) && ceiling_fits(parameter::BLOCK_SIZE_LIMIT, limits.block_size_max as u64)": "block_size_max <= u32::MAX - 1.",
               "        && ceiling_fits(parameter::MAX_NODE_COUNT, limits.node_count_max as u64)": "node_count_max <= u32::MAX - 1."}),
    dict(id="cfg-params", repo="cfg", file=LIB, kind="modified", title="Parameter identifiers 3, 31 and 32",
         segs=[dict(new=dict(start="    /// Block-size limit", end="    pub const BLOCK_SIZE_LIMIT: u8 = 3;"),
                    old=dict(start="    /// Block-size limit", end="    pub const BLOCK_SIZE_LIMIT: u8 = 3;")),
               dict(new=dict(start="    pub const VERIFICATION_HORIZON: u8 = 30;", end="    pub const MAX_NODE_COUNT: u8 = 32;", extra=1),
                    old=dict(start="    pub const VERIFICATION_HORIZON: u8 = 30;", end="    pub const VERIFICATION_HORIZON: u8 = 30;", extra=1))],
         keep_docs=True, tags=[("add", "network node cap", "AC10, D9, DEC-228"), ("add", "dense registry", "D9")],
         what="ID 3&#x2019;s doc now names its floor and the caller&#x2019;s ceiling. ID 31 <code>grace_period_step_ms</code> "
              "(no accessor until Story 8.5) and ID 32 <code>max_node_count</code> are allocated.",
         why="Lookup is positional (<code>REGISTRY[i].id == i + 1</code> is const-asserted), so ID 32 cannot skip 31."),
    dict(id="cfg-registry", repo="cfg", file=LIB, kind="modified", title="Registry rows: widths 4, two new rows",
         segs=[dict(new=dict(start="const REGISTRY: [ParameterSpec;", end="    spec_of(parameter::MAX_BLOCK_UTXO_OUTPUT, 2, false, 255),"),
                    old=dict(start="const REGISTRY: [ParameterSpec;", end="    spec_of(parameter::MAX_BLOCK_UTXO_OUTPUT, 2, false, 255),")),
               dict(new=dict(start="    spec_of(parameter::BLOCK_FILL_THRESHOLD_PERCENT, 1, true, 80),", end="    spec_of(parameter::ACTIVE_CHAIN_LENGTH, 4, false, 500),"),
                    old=dict(start="    spec_of(parameter::BLOCK_FILL_THRESHOLD_PERCENT, 1, true, 80),", end="    spec_of(parameter::ACTIVE_CHAIN_LENGTH, 2, false, 500),"),
                    pre="ID 21"),
               dict(new=dict(start="    spec_of(parameter::VM_FUEL_LIMIT, 4, false, 20_000),", end="];"),
                    old=dict(start="    spec_of(parameter::VM_FUEL_LIMIT, 4, false, 20_000),", end="];"), pre="IDs 29 to 32")],
         tags=[("mod", "IDs 3, 21, 30 four bytes", "AC3, D8, DEC-227"), ("add", "IDs 31, 32", "AC10, D9")],
         what="Forms and defaults unchanged; widths 2 &#x2192; 4 for IDs 3, 21, 30 (ID 4 stays 2). ID 31: 4&#xA0;B, literal or "
              "program, default 900&#xA0;000. ID 32: 4&#xA0;B, literal-only, default 1000.",
         why="Widths are permanent once a chain exists (&#xA7;4.5 rule 2); before the first chain the spec allows the change. "
             "A declared ID costs 2&#xA0;B more in the content.",
         scrutiny=("warn", "a 2-byte literal for IDs 3, 21 or 30 is now a <code>WidthMismatch</code>, far from its cause: every "
                   "hand-encoded content in the test suites was rebased (byte-identical to the builder). ID 32&#x2019;s default "
                   "1000 exceeds the test chains&#x2019; <code>MAX_NODES = 16</code>, so every test configuration now declares "
                   "<code>max_node_count = 16</code>."),
         tips={"    spec_of(parameter::MAX_NODE_COUNT, 4, false, 1000),": "Default = the reference build's MAX_NODES.",
               "    spec_of(parameter::GRACE_PERIOD_STEP_MS, 4, true, 900_000),": "A data row only; Story 8.5 adds the accessor."}),
    dict(id="cfg-lists", repo="cfg", file=LIB, kind="modified", title="IDs 3 and 32 join both per-build lists",
         segs=[dict(new=dict(start="const PER_BUILD_LIMITED_IDS", end="];"), old=dict(start="const PER_BUILD_LIMITED_IDS", end="];")),
               dict(new=dict(start="const CALLER_LIMITED_IDS", end="];"), old=dict(start="const CALLER_LIMITED_IDS", end="];"))],
         tags=[("mod", "literal-only, caller-bounded", "spec 4.5 rule 4")],
         what="Both IDs are literal-only (asserted) and caller-limited, so <code>accept_content</code>&#x2019;s absent-default loop "
              "now measures an undeclared ID 3 by 2016 and an undeclared ID 32 by 1000 against this build &#x2014; no new code.",
         why="A build with fewer slots than the default must refuse a chain that leaves the parameter out, exactly as it "
             "would refuse the default written out."),
    dict(id="cfg-accessors", repo="cfg", file=LIB, kind="modified", title="<code>u32</code> accessors and <code>max_node_count</code>",
         segs=[dict(new=dict(start="    /// The chain's block-size limit (a consensus rule)"),
                    old=dict(start="    /// Chain-config block-size limit, at most `MAX_BLOCK_SIZE`.")),
               dict(new=dict(start="    /// Active-chain window length `W`, at most the caller's"),
                    old=dict(start="    /// Active-chain window length `W`, at most the caller's")),
               dict(new=dict(start="    /// FR58 verification horizon `H`.", end="    }", nth=2),
                    old=dict(start="    /// FR58 verification horizon `H`."))],
         keep_docs=True, tags=[("mod", "u32 accessors", "AC3, D8"), ("add", "node cap accessor", "AC10")],
         what="Three accessors switch from <code>narrow_u16</code> to <code>narrow_u32</code>; one is new.",
         why="Never cached (FR56): the blockchain reads each where it needs it.",
         tips={"    pub fn max_node_count(&self) -> u32 {": "Literal-only, so the accepted value is the resolved one."}),
    dict(id="cfg-bound", repo="cfg", file=LIB, kind="modified", title="<code>check_bound</code>: ID 3 keeps only its floor; check 17",
         segs=[dict(new=dict(start="/// capacity — IDs", end="/// the block format's own `HEADER_SIZE`. ID 10's ceiling was"),
                    old=dict(start="/// capacity — IDs", end="/// the block format's own `HEADER_SIZE` and `MAX_BLOCK_SIZE`. ID 10's ceiling was"),
                    pre="bounded (the resolution guard) doc"),
               dict(new=dict(start="        parameter::VOTE_SCALE => declared != 0,", end="        parameter::MAX_NODE_COUNT => declared >= 1,"),
                    old=dict(start="        parameter::VOTE_SCALE => declared != 0,", end="        parameter::VERIFICATION_HORIZON => declared >= 1,"),
                    pre="check_bound")],
         keep_docs=True, squeeze=True,
         tags=[("mod", "block-size ceiling leaves the universal bounds", "AC3, D8, DEC-227"), ("add", "node cap at least 1", "AC10, check 17")],
         what="<code>declared &gt; HEADER_SIZE</code> stays (check 10); <code>&#x2264; MAX_BLOCK_SIZE</code> leaves. A new "
              "universal floor <code>max_node_count &#x2265; 1</code>.",
         why="This function is reachable from the resolution guard, so every bound in it must hold identically on every build; "
             "the build&#x2019;s buffer is not such a bound any more (negative check N3).",
         scrutiny=("risk", "this is the consensus-safety line of the story: a per-build ceiling left here would let two builds "
                   "resolve different values from one chain with no error. Confirm no other arm in <code>check_bound</code> or "
                   "<code>bounded</code> still measures against a build constant."),
         tips={"        parameter::BLOCK_SIZE_LIMIT => declared > HEADER_SIZE as u64,": "Check 10: universal.",
               "            declared > HEADER_SIZE as u64 && declared <= MAX_BLOCK_SIZE as u64": "The build ceiling, now check 5.",
               "        parameter::MAX_NODE_COUNT => declared >= 1,": "Check 17: node 0 always exists."}),
    dict(id="cfg-build-limit", repo="cfg", file=LIB, kind="modified", title="<code>check_build_limit</code>: checks 5 and 18",
         new=dict(start="/// The single-parameter bounds measured against a capacity of the **caller's**"),
         old=dict(start="/// The single-parameter bounds measured against a capacity of the **caller's**"),
         keep_docs=True, squeeze=True, tags=[("add", "block buffer check", "AC3, D6, D8"), ("add", "node capacity check", "AC10, D9")],
         what="<code>block_size_limit &#x2264; block_size_max</code> and <code>max_node_count &#x2264; node_count_max</code>, "
              "else <code>BoundViolation(id)</code>.",
         why="Acceptance-only: a build that cannot hold the chain refuses it rather than participating with a different value "
             "(fourth diagram). Then a block above the capacity can only be a local refusal.",
         tips={"        parameter::BLOCK_SIZE_LIMIT => declared <= limits.block_size_max as u64,": "Check 5 (DEC-225).",
               "        parameter::MAX_NODE_COUNT => declared <= limits.node_count_max as u64,": "Check 18 (DEC-228)."}),
    dict(id="enc-pin", repo="cfg", file="tools/config-encoder/Cargo.toml", kind="modified", title="Encoder pins the reference tier",
         new=dict(start='moonblokz-configuration = { path = "../.."',
                  end='moonblokz-chain-types = { path = "../../../moonblokz-chain-types", default-features = false, features = ["schnorr-crypto-bigint", "block-size-2016"] }'),
         old=dict(start='moonblokz-configuration = { path = "../.."',
                  end='moonblokz-chain-types = { path = "../../../moonblokz-chain-types", default-features = false, features = ["schnorr-crypto-bigint"] }'),
         tags=[("mod", "host leaf pins", "AC1")],
         what="<code>block-size-2016</code> added to both pins.",
         why="Without it the &#x201C;no tier&#x201D; guard fires even on the reference build. A host tool pins rather than "
             "forwards; it encodes for the reference firmware only."),
    dict(id="enc-limits", repo="cfg", file=ENC, kind="modified", title="Encoder: reference capacities and names",
         segs=[dict(new=dict(start="const REFERENCE_BUILD_LIMITS: BuildLimits = BuildLimits {", end="};"),
                    old=dict(start="const REFERENCE_BUILD_LIMITS: BuildLimits = BuildLimits {", end="};")),
               dict(new=dict(start="pub const NAMES", end="    ("), old=dict(start="pub const NAMES", end="    ("), pre="NAMES"),
               dict(new=dict(start='    ("verification_horizon", parameter::VERIFICATION_HORIZON),', end="];"),
                    old=dict(start='    ("verification_horizon", parameter::VERIFICATION_HORIZON),', end="];"))],
         tags=[("mod", "reference build 2016 B, 1000 nodes", "AC3, AC10")],
         what="The founder tool encodes for <code>block_size_max 2016</code> and <code>node_count_max 1000</code> and knows the "
              "two new names.",
         why="&#x201C;Whatever this tool accepts, the network&#x2019;s reference build accepts&#x201D;: a 70&#xA0;000 window "
             "frames in four bytes and is refused on capacity, not on width.",
         tips={"    block_size_max: 2016,": "The reference tier.", "    node_count_max: 1000,": "The reference MAX_NODES."}),
    # ---- moonblokz-storage ------------------------------------------------------------
    dict(id="st-features", repo="st", file="Cargo.toml", kind="modified", title="Tier forwarding",
         new=dict(start="default = [", end='block-size-65536 = ["moonblokz-chain-types/block-size-65536"]', extra=1),
         old=dict(start="default = [", end='default = ["backend-memory", "schnorr-crypto-bigint"]', extra=1),
         tags=[("add", "forward the tier", "AC1")], what="Both tiers forwarded, the reference tier in <code>default</code>.",
         why="Slots, the control plane and <code>read_block_into(&amp;mut [u8; MAX_BLOCK_SIZE])</code> are sized by the tier."),
    dict(id="st-assert", repo="st", file=LIB, kind="added", title="The <code>u32</code> cast is lossless",
         new=dict(start="// The control plane persists the build's block capacity", end="const _: () = assert!(moonblokz_chain_types::MAX_BLOCK_SIZE <= u32::MAX as usize);"),
         tags=[("add", "lossless field", "AC6, D7")], what="A const assertion beside the two backends&#x2019; casts (review patch).",
         why="The <code>u16</code> field it replaces truncated silently, which is the defect this story removes."),
    dict(id="st-mem-layout", repo="st", file=BM, kind="modified", title="Memory backend: control-plane offsets",
         new=dict(start="const VERSION_OFFSET: usize = 0;", end="const CONTROL_PLANE_RESERVED_BYTES: usize = CONTROL_PLANE_COUNT * CONTROL_PLANE_ENTRY_SIZE;"),
         old=dict(start="const VERSION_OFFSET: usize = 0;", end="const CONTROL_PLANE_RESERVED_BYTES: usize = CONTROL_PLANE_COUNT * CONTROL_PLANE_ENTRY_SIZE;"),
         tags=[("mod", "u32 control-plane field", "AC6, D7, DEC-226")],
         what="The chain-config block starts 4 bytes after the field instead of 2; the CRC and the entry size follow "
              "(entry 2161 &#x2192; 2163&#xA0;B on the reference tier).",
         why="The persisted capacity must hold 65&#xA0;536 (third diagram).",
         tips={"const CHAIN_CONFIG_OFFSET: usize = MAX_BLOCK_SIZE_OFFSET + 4;": "Every later offset moves by 2."}),
    dict(id="st-mem-rw", repo="st", file=BM, kind="modified", title="Memory backend: write and read the <code>u32</code>",
         segs=[dict(new=dict(start="fn serialize_record("), old=dict(start="fn serialize_record(")),
               dict(new=dict(start="fn deserialize_record("), old=dict(start="fn deserialize_record("))],
         squeeze=True, tags=[("mod", "u32 control-plane field", "AC6, D7")],
         what="Four bytes written, four bytes read and compared with <code>MAX_BLOCK_SIZE</code>; the &#x201C;intentional "
              "truncation&#x201D; comment goes. The check order is unchanged: CRC first, then version, sizes and capacity.",
         why="Because the CRC moved, a record in the old layout fails the CRC before its version byte is read: "
             "<code>ControlPlaneCorrupted</code>, the documented rollback signal (negative check N5 &#x2014; caught only on "
             "the 65536 tier, since 2016 reads back identically through a <code>u16</code>).",
         tips={"        let max_block_size = MAX_BLOCK_SIZE as u32;": "Lossless: asserted in lib.rs.",
               "        let persisted_max_block_size = u32::from_le_bytes(max_block_size_bytes) as usize;": "Still Incompatible on a mismatch."}),
    dict(id="st-rp-layout", repo="st", file=BR, kind="modified", title="RP2040 backend: offsets and the page guard",
         segs=[dict(new=dict(start="const CP_VERSION_OFFSET: usize = 0;", end="const CONTROL_PLANE_ENTRY_SIZE: usize = CP_CRC32_OFFSET + 4;"),
                    old=dict(start="const CP_VERSION_OFFSET: usize = 0;", end="const CONTROL_PLANE_ENTRY_SIZE: usize = CP_CRC32_OFFSET + 4;")),
               dict(new=dict(start="// Compile-time geometry guard.", end="};"), old=dict(start="// Compile-time geometry guard.", end="};"))],
         tags=[("mod", "u32 control-plane field", "AC6, D7"), ("mod", "rp2040 fits the 2016 tier only", "AC6")],
         what="The same offset shift; the two compile-time panics now name the tier to select.",
         why="One replica per 4096&#xA0;B page: with the 2-byte growth the ceiling is <code>MAX_BLOCK_SIZE &#x2264; 3949</code>, "
             "so <code>backend-rp2040</code> + <code>block-size-65536</code> fails to compile, as intended."),
    dict(id="st-rp-rw", repo="st", file=BR, kind="modified", title="RP2040 backend: write and read the <code>u32</code>",
         segs=[dict(new=dict(start="fn serialize_control_record("), old=dict(start="fn serialize_control_record(")),
               dict(new=dict(start="fn deserialize_control_record("), old=dict(start="fn deserialize_control_record("))],
         squeeze=True, tags=[("mod", "u32 control-plane field", "AC6, D7")],
         what="Mirror of the memory backend.", why="The two backends share the layout and the rollback behaviour."),
    # ---- moonblokz-mempool --------------------------------------------------------------
    dict(id="mp-features", repo="mp", file="Cargo.toml", kind="modified", title="Forward the crypto backend and the tier",
         new=dict(start="[features]", end='moonblokz-chain-types = { path = "../moonblokz-chain-types", default-features = false }'),
         old=dict(start="[features]", end='moonblokz-chain-types = { path = "../moonblokz-chain-types", default-features = false, features = ["schnorr-crypto-bigint"] }'),
         tags=[("add", "forward the tier", "AC1"), ("mod", "no pinned backend", "review patch")],
         what="The pin on <code>schnorr-crypto-bigint</code> becomes forwarding of all three backends plus both tiers, with "
              "defaults.", why="A pin cannot follow the binary&#x2019;s tier; the backend pin was converted too (review)."),
    dict(id="mp-index", repo="mp", file=LIB, kind="modified", title="<code>IndexEntry</code>: <code>u32</code> offsets",
         new=dict(start="struct IndexEntry {"), old=dict(start="struct IndexEntry {"),
         tags=[("mod", "u32 index", "AC5, D4, DEC-223")],
         what="<code>start</code> and <code>length</code> widen; <code>Option&lt;IndexEntry&gt;</code> 24 &#x2192; 32&#xA0;B "
              "(+1&#xA0;KB at 128 entries).",
         why="A 65536-tier node needs a compact buffer of at least 64&#xA0;KiB; the two old asserts "
             "(&#x2265; a block, &#x2264; <code>u16::MAX</code>) contradicted each other there."),
    dict(id="mp-struct", repo="mp", file=LIB, kind="modified", title="<code>Mempool</code> fields and invariants",
         segs=[dict(new=dict(start="pub struct Mempool<const COMPACT_BYTES"), old=dict(start="pub struct Mempool<const COMPACT_BYTES")),
               dict(new=dict(start="impl<const COMPACT_BYTES: usize, const MAX_ENTRIES: usize> Mempool<COMPACT_BYTES, MAX_ENTRIES> {",
                             end="    const ENTRY_COUNT_FITS: () = assert!(MAX_ENTRIES <= u16::MAX as usize);"),
                    old=dict(start="impl<const COMPACT_BYTES: usize, const MAX_ENTRIES: usize> Mempool<COMPACT_BYTES, MAX_ENTRIES> {",
                             end="    const COMPACT_BYTES_FITS_MAX_TRANSACTION: () = assert!(COMPACT_BYTES >= MAX_BLOCK_SIZE);"))],
         tags=[("mod", "holds a block", "AC5, D4"), ("mod", "u16 entry count", "review decision (a)")],
         what="<code>byte_usage u32</code>, <code>entry_count u16</code>; the &#x2265;-a-block assert is renamed for what it "
              "guarantees, and a compile-time <code>MAX_ENTRIES &#x2264; u16::MAX</code> joins it.",
         why="The mempool decision (D4) keeps &#x201C;a node holds a block&#x2019;s worth of transactions&#x201D;; with the transaction-size rule (AC11, Story 7.3) "
             "no valid transaction exceeds a block, so FR33&#x2019;s drain-to-admit termination stays exact."),
    dict(id="mp-init", repo="mp", file=LIB, kind="modified", title="<code>init</code>: compile-time asserts, <code>u32</code> offsets",
         new=dict(start="    pub fn init("), old=dict(start="    pub fn init("), squeeze=True,
         tags=[("mod", "u32 index", "AC5")],
         what="Both associated-const asserts are forced; the run-time check becomes <code>COMPACT_BYTES &#x2264; u32::MAX</code>; "
              "the <code>u8</code> entry-count panic is gone (now a compile-time bound).",
         why="The two <code>should_panic</code> tests for the old limits were replaced by the offset and 300-entry tests."),
    dict(id="mp-acc", repo="mp", file=LIB, kind="modified", title="<code>entry_count</code> / <code>byte_usage</code> accessors",
         segs=[dict(new=dict(start="    /// Returns the current number of indexed transactions."),
                    old=dict(start="    /// Returns the current number of indexed transactions.")),
               dict(new=dict(start="    /// Returns the current byte-buffer usage."), old=dict(start="    /// Returns the current byte-buffer usage."))],
         keep_docs=True, tags=[("mod", "public widths", "AC5")], what="Public return types follow the fields.",
         why="Nothing outside the crate consumes them yet (Epic 7)."),
    dict(id="mp-insert", repo="mp", file=LIB, kind="modified", title="<code>insert_tx</code>: <code>u32</code> casts",
         new=dict(start="        self.index[slot] = Some(IndexEntry {", end="        AddResult::Admitted"),
         old=dict(start="        self.index[slot] = Some(IndexEntry {", end="        AddResult::Admitted"),
         tags=[("mod", "u32 index", "AC5")], what="Offsets and usage cast to <code>u32</code>.",
         why="<code>as u16</code> here would truncate silently on a large buffer &#x2014; not a compile error."),
    dict(id="mp-compact", repo="mp", file=LIB, kind="modified", title="<code>compact_after_removal</code>",
         new=dict(start="    fn compact_after_removal(&mut self) {"), old=dict(start="    fn compact_after_removal(&mut self) {"),
         squeeze=True, tags=[("mod", "u32 index", "AC5")],
         what="Write offset, last start and the sentinel become <code>u32</code>; the survivor count is cast to <code>u16</code>.",
         why="The survivor count is bounded by <code>MAX_ENTRIES &#x2264; u16::MAX</code>, now asserted at compile time."),
    # ---- moonblokz-vote ----------------------------------------------------------------
    dict(id="vote-features", repo="vote", file="Cargo.toml", kind="modified", title="Tier forwarding",
         new=dict(start="default = [", end='block-size-65536 = ["moonblokz-chain-types/block-size-65536"]', extra=1),
         old=dict(start="default = [", end='default = ["schnorr-crypto-bigint"]', extra=1),
         tags=[("add", "forward the tier", "AC1, AC7")], what="The vote crate&#x2019;s only change.",
         why="Its 51 <code>MAX_BLOCK_SIZE</code> uses are test fixtures; production reads the payload through iterators."),
    # ---- moonblokz-blockchain ---------------------------------------------------------
    dict(id="bc-features", repo="bc", file="Cargo.toml", kind="modified", title="Tier forwarding to four dependencies",
         new=dict(start="default = [", end="]", nth=2, extra=1),
         old=dict(start="default = [", end='default = ["schnorr-crypto-bigint"]', extra=1),
         tags=[("add", "forward the tier", "AC1")],
         what="Each tier feature enables the same tier in vote, configuration, chain-types and storage.",
         why="Every crate in one build must agree, or the chain-types guard fires; the mempool is not yet a dependency."),
    dict(id="bc-assert", repo="bc", file=AP, kind="moved", title="The <code>u16</code> block-length assertion goes; the struct doc returns",
         segs=[dict(new=None, old=dict(start="/// Authoritative blockchain state for a MoonBlokz node.",
                                        end="const _: () = assert!(MAX_BLOCK_SIZE <= u16::MAX as usize);"),
                    pre="before UTXO_BITFIELD_WIDTH (removed)"),
               dict(new=dict(start="/// Authoritative blockchain state for a MoonBlokz node.", end="/// reads `W` through the configuration handle."),
                    pre="before pub struct Blockchain (added)")],
         tags=[("mod", "u32 block lengths", "AC4, D5, DEC-224")],
         what="<code>MAX_BLOCK_SIZE &#x2264; u16::MAX</code> and its comment are removed. The <code>Blockchain</code> doc block, "
              "which on <code>main</code> sat above that <code>const _</code> and so documented nothing, moves onto the struct "
              "(review patch); its text is unchanged.",
         why="With <code>BlockEntry.len</code> a <code>u32</code>, chain-types&#x2019; <code>&#x2264; u32::MAX</code> assertion is "
             "the one that matters.",
         tips={"const _: () = assert!(MAX_BLOCK_SIZE <= u16::MAX as usize);": "Would fail at the 65536 tier."}),
    dict(id="bc-reason", repo="bc", file=AP, kind="added", title="<code>ValidationReason::NodeCountExceeded</code>",
         new=dict(start="    NodeIdOutOfRange,", end="    NodeCountExceeded,"), old=dict(start="    NodeIdOutOfRange,", end="    NodeIdOutOfRange,"),
         keep_docs=True, tags=[("add", "node cap evidence", "AC10, D9, DEC-228")],
         what="The exact-evidence reason for both node-cap violations.",
         why="It maps to <code>Rejected(InvalidEvidence)</code> in Ready and to an FR5 deletion in the FR3 pass, like every "
             "other <code>Invalid</code>."),
    dict(id="bc-limits", repo="bc", file=AP, kind="modified", title="<code>BUILD_LIMITS</code> states every capacity as <code>u32</code>",
         new=dict(start="    /// This build's capacities, stated for the configuration module", end="    };"),
         old=dict(start="    /// This build's capacities, stated for the configuration module", end="    };"),
         keep_docs=True, squeeze=True,
         tags=[("add", "block buffer capacity", "AC4, D8"), ("add", "node capacity", "AC10, D9")],
         what="<code>snake_chain_length_max</code> needs no cast or <code>u16</code> assertion any more; <code>max_blocks</code> "
              "asserts <code>u32</code>; <code>block_size_max = MAX_BLOCK_SIZE as u32</code>; "
              "<code>node_count_max = MAX_NODES as u32</code> behind an assertion.",
         why="This constant is what the node hands to <code>ChainConfiguration::new</code>, so checks 5 and 18 read exactly the "
             "arrays and buffers this build allocated.",
         scrutiny=("info", "dropping the <code>SNAKE_CHAIN_LENGTH_MAX &#x2264; u16::MAX</code> assertion removes the only guard of "
                   "Story 6.4&#x2019;s planned <code>u16</code> active-set counter; 6.4 adds its own (recorded in epics)."),
         tips={"        block_size_max: MAX_BLOCK_SIZE as u32,": "Check 5 measures the chain's ID 3 against this.",
               "            MAX_NODES as u32": "Check 18 measures the chain's ID 32 against this."}),
    dict(id="bc-setlen", repo="bc", file=AP, kind="modified", title="Block lengths stamped as <code>u32</code>",
         segs=[dict(new=dict(start="        let mut entry_0 = BlockEntry::new(block_0.hash(), NONE_REF, 0);", end="        entry_0.set_payload_type(block_0.payload_type());"),
                    old=dict(start="        let mut entry_0 = BlockEntry::new(block_0.hash(), NONE_REF, 0);", end="        entry_0.set_payload_type(block_0.payload_type());"),
                    pre="process_genesis, block #0"),
               dict(new=dict(start="        let mut entry_1 = BlockEntry::new(block_1.hash(), 0, 1);", end="        entry_1.set_payload_type(block_1.payload_type());"),
                    old=dict(start="        let mut entry_1 = BlockEntry::new(block_1.hash(), 0, 1);", end="        entry_1.set_payload_type(block_1.payload_type());"),
                    pre="process_genesis, block #1"),
               dict(new=dict(after="    fn rebuild_block_tree_from_storage(", start="            let mut entry = BlockEntry::new(hash, NONE_REF, sequence);", end="            entry.set_payload_type(view.payload_type());"),
                    old=dict(after="    fn rebuild_block_tree_from_storage(", start="            let mut entry = BlockEntry::new(hash, NONE_REF, sequence);", end="            entry.set_payload_type(view.payload_type());"),
                    pre="rebuild_block_tree_from_storage"),
               dict(new=dict(start="        let mut entry = BlockEntry::new(*hash, parent.unwrap_or(NONE_REF), block.sequence());",
                             end="        entry.set_payload_type(block.payload_type()); // cached in flags for the FR3 floor scan (Story 5.4 review)"),
                    old=dict(start="        let mut entry = BlockEntry::new(*hash, parent.unwrap_or(NONE_REF), block.sequence());",
                             end="        entry.set_payload_type(block.payload_type()); // cached in flags for the FR3 floor scan (Story 5.4 review)"),
                    pre="tier1_admit")],
         tags=[("mod", "u32 block lengths", "AC4, D5")],
         what="The four writers of <code>BlockEntry.len</code>.",
         why="Lossless because <code>MAX_BLOCK_SIZE &#x2264; u32::MAX</code> is asserted; <code>as u16</code> would have been 0 "
             "for a 65&#xA0;536&#xA0;B block.",
         tips={"        entry.set_len(block.len() as u32); // exact length for the FR6 byte-exact checks (Story 5.4)":
               "The length the byte-exact FR6 checks trim to."}),
    dict(id="bc-receive", repo="bc", file=AP, kind="modified", title="<code>receive_block</code> doc: the local refusal",
         new=dict(start="    /// [`Self::on_tick`] exactly when the FR19 parent-recovery scheduler can emit", end="    pub fn receive_block("),
         old=dict(start="    /// [`Self::on_tick`] exactly when the FR19 parent-recovery scheduler can emit", end="    pub fn receive_block("),
         keep_docs=True, tags=[("mod", "local refusal, never evidence", "AC4, D6, DEC-225")],
         what="States where an over-capacity block is stopped (the caller&#x2019;s <code>BlockView::from_bytes</code>) and why "
              "a locked node never judges a size it cannot hold.",
         why="No code changes on this path: the refusal already happens in the bridge, before intake."),
    dict(id="bc-floor", repo="bc", file=AP, kind="modified", title="<code>run_processing_pass</code>: an over-cap floor is evidence",
         new=dict(start="        if !genesis_anchored", end="            self.node_info.set_max_known_node_id(payload.max_node_id());", extra=1),
         old=dict(start="        if !genesis_anchored", end="            self.node_info.set_max_known_node_id(payload.max_node_id());", extra=1),
         tags=[("add", "node cap evidence", "AC10, D9"), ("fr", "existence-floor seed", "FR3")],
         what="Before the earliest balance block of a window-anchored candidate seeds the watermark, its "
              "<code>max_node_id</code> is checked against the cap; at or above it the pass returns <code>Invalid</code> at "
              "that block.",
         why="Review patch: the seed ran before the per-block rule saw the block, so the blocks before it were measured against "
             "a watermark the chain forbids (fifth diagram, row 5).",
         scrutiny=("warn", "the returned <code>block_idx</code> is the floor block, which may lie later in the segment than the "
                   "block the pass is evaluating: confirm the FR5 deletion of the floor block and its descendants is the "
                   "intended outcome for a candidate whose earlier blocks are valid."),
         tips={"            if payload.max_node_id() >= self.max_node_count() {": "Checked before the seed below."}),
    dict(id="bc-derive", repo="bc", file=AP, kind="modified", title="<code>derive_block</code>: the balance-block bound",
         new=dict(start="            PAYLOAD_TYPE_BALANCE => {", end="                if projection.complete || projection.saw_balance_block {"),
         old=dict(start="            PAYLOAD_TYPE_BALANCE => {", end="                if projection.complete || projection.saw_balance_block {"),
         tags=[("add", "node cap evidence", "AC10, D9"), ("fr", "valid or exact evidence everywhere", "FR6")],
         what="Every balance block, in every projection, before the watermark equality or initialization.",
         why="The window-anchored pass otherwise sets the watermark straight from <code>max_node_id</code>, unbounded.",
         tips={"                if payload.max_node_id() >= self.max_node_count() {": "Reads only the block and the configuration."}),
    dict(id="bc-register", repo="bc", file=AP, kind="modified", title="<code>apply_transaction</code>: registrations below the cap; guard removed",
         new=dict(after="    fn apply_transaction(", start="            let debit = reg", end="            self.node_info", extra=1),
         old=dict(after="    fn apply_transaction(", start="            let debit = reg", end="            self.node_info", extra=1),
         squeeze=True, tags=[("add", "node cap evidence", "AC10, D9, DEC-228"), ("mod", "silent guard removed", "D9")],
         what="<code>new_node_id &#x2265; max_node_count</code> is <code>NodeCountExceeded</code> (genesis #0 excepted). The "
              "watermark advance loses its <code>(node_id as usize) &lt; MAX_NODES</code> condition.",
         why="On <code>main</code> an id past <code>MAX_NODES</code> passed validation while the watermark silently stopped and "
             "the key was dropped &#x2014; a build with more slots would derive a different projection from the same chain: a "
             "consensus split, not a refusal.",
         scrutiny=("risk", "the guard removal is safe only if every id that reaches the advance is <code>&lt; max_node_count "
                   "&#x2264; MAX_NODES</code>. That needs check 18 at every acceptance that feeds <code>max_node_count()</code> "
                   "(tentative in the FR3 pass, durable in Ready) and the <code>MAX_NODES</code> fallback with none held. The "
                   "<code>node_info</code> <code>slot()</code> bound stays as the memory-safety net (negative check N6)."),
         tips={"            if !is_genesis_zero && node_id >= self.max_node_count() {": "Before the monotonicity check: the cap is independent of roster state.",
               "            if !is_genesis_zero && (node_id as usize) < MAX_NODES {": "The silent guard: the watermark stopped, nothing was reported."}),
    dict(id="bc-invert", repo="bc", file=AP, kind="modified", title="<code>invert_transactions</code>: the mirrored guard goes",
         new=dict(after="    fn invert_transactions(", start="            } else if let Some(reg) = tx.as_registration() {", end="                }"),
         old=dict(after="    fn invert_transactions(", start="            } else if let Some(reg) = tx.as_registration() {", end="                }"),
         tags=[("mod", "silent guard removed", "AC10, D9")],
         what="The undo of a registration resets the watermark to <code>id &#x2212; 1</code> unconditionally (genesis #0 "
              "excepted).", why="The inverse must mirror the forward step exactly, or a chain switch would leave a different "
                                "watermark than a direct derivation.",
         tips={"                if !is_genesis_zero && (node_id as usize) < MAX_NODES {": "Mirrored the forward guard."}),
    dict(id="bc-utxo", repo="bc", file=AP, kind="modified", title="UTXO resolution takes a <code>u16</code> index",
         segs=[dict(new=dict(start="    pub(crate) fn resolve_and_spend_utxo(", end="    ) -> Result<Option<[u8; 32]>, UtxoSpendError> {"),
                    old=dict(start="    pub(crate) fn resolve_and_spend_utxo(", end="    ) -> Result<Option<[u8; 32]>, UtxoSpendError> {")),
               dict(new=dict(start="    fn utxo_output_of(", end="    ) -> Result<Option<([u8; 32], u64)>, UtxoSpendError> {"),
                    old=dict(start="    fn utxo_output_of(", end="    ) -> Result<Option<([u8; 32], u64)>, UtxoSpendError> {"))],
         tags=[("mod", "output index u16", "AC2, D3")],
         what="Signatures only; the bodies already index the bitfield with <code>output_index as usize</code>.",
         why="An index past the 256-bit bitfield reads unavailable &#x2014; exact evidence, never an alias of output 0 "
             "(second diagram)."),
    dict(id="bc-acc", repo="bc", file=AP, kind="modified", title="Configuration readers; <code>max_node_count</code>",
         segs=[dict(new=dict(start="    pub(crate) fn active_chain_length(&self) -> Option<u32> {"),
                    old=dict(start="    pub(crate) fn active_chain_length(&self) -> Option<u32> {")),
               dict(new=dict(start="    pub(crate) fn verification_horizon(&self) -> Option<u32> {"),
                    old=dict(start="    pub(crate) fn verification_horizon(&self) -> Option<u32> {")),
               dict(new=dict(start="    /// The chain's node cap `max_node_count` (DEC-228) the held configuration"))],
         keep_docs=True, tags=[("add", "node cap reader", "AC10, D9"), ("mod", "u32 accessors", "AC4")],
         what="The <code>u32::from</code> wrappers go (clippy&#x2019;s <code>useless_conversion</code>); "
              "<code>max_node_count</code> reads ID 32 from the held configuration or falls back to <code>MAX_NODES</code>.",
         why="Review patch: without the fallback the rule failed open with no configuration, and with the guards gone the "
             "watermark could have passed the node arrays.",
         tips={"            .map_or(MAX_NODES as u32, |config| config.max_node_count())": "Never above MAX_NODES: acceptance keeps the cap at or below it."}),
    dict(id="bc-size", repo="bc", file=AP, kind="modified", title="<code>block_size_limit</code> / <code>enforceable_block_size_limit</code>",
         segs=[dict(new=dict(start="    /// The block-size limit **the chain declares**"), old=dict(start="    /// The block-size limit **the chain declares**")),
               dict(new=dict(start="    /// The block-size limit that may be **enforced**"), old=dict(start="    /// The block-size limit that may be **enforced**"))],
         keep_docs=True, squeeze=True, tags=[("mod", "the fallback is this build's capacity", "AC4, D6, DEC-225")],
         what="<code>u32</code> results; the pre-lock fallback stays <code>MAX_BLOCK_SIZE</code>. The rationale is rewritten: "
              "not a structural ceiling every node shares, but this build&#x2019;s capacity &#x2014; and two builds can differ in "
              "classification, never in acceptance.",
         why="DEC-105&#x2019;s &#x201C;no block is judged without a limit&#x201D; is kept; the fallback can never judge a block "
             "as evidence, because a larger block cannot be framed here.",
         tips={"            .map_or(MAX_BLOCK_SIZE as u32, |config| config.block_size_limit())": "Was MAX_BLOCK_SIZE as u16: 0 at 65536."}),
    dict(id="bl-entry", repo="bc", file="src/blocks.rs", kind="modified", title="<code>BlockEntry.len: u32</code>",
         segs=[dict(new=dict(start="pub(crate) struct BlockEntry {"), old=dict(start="pub(crate) struct BlockEntry {")),
               dict(new=dict(start="    /// The block's exact serialized length recorded at intake"),
                    old=dict(start="    /// The block's exact serialized length recorded at intake")),
               dict(new=dict(start="    /// Stamps the block's exact serialized length"), old=dict(start="    /// Stamps the block's exact serialized length"))],
         keep_docs=True, squeeze=True, tags=[("mod", "u32 block lengths", "AC4, D5, DEC-224")],
         what="74&#xA0;B of fields, now 78 with a 4-byte <code>len</code>, at align 4 &#x2192; 80&#xA0;B on every tier (was 76: "
              "the 2-byte <code>len</code> sat in the tail padding). The size pin test moves to 80.",
         why="The only static-RAM change of the story: +4&#xA0;B &#xD7; 600 entries = +2400&#xA0;B on the reference build "
             "(footprint panel), accepted for one layout on every tier.",
         tips={"    len: u32,": "+4 B per entry, 600 entries in the reference block table."}),
    dict(id="bv-rank", repo="bc", file="src/branch_value.rs", kind="modified", title="<code>Rank.len: u32</code>",
         new=dict(start="pub(crate) struct Rank {"), old=dict(start="pub(crate) struct Rank {"),
         tags=[("mod", "u32 block lengths", "D5")], what="The FR21 tie-break key carries the block length.",
         why="Built from <code>BlockEntry.len</code>; transient, so no static RAM."),
    dict(id="sv-gate", repo="bc", file="src/staged_validation.rs", kind="modified", title="<code>tier1_gate</code> and <code>BlockTooLarge</code>",
         segs=[dict(new=dict(start="    MalformedPayload,", end="    BlockTooLarge,"), old=dict(start="    MalformedPayload,", end="    BlockTooLarge,"),
                    pre="Tier1Failure"),
               dict(new=dict(start="pub(crate) fn tier1_gate<C: CryptoTrait>(", end="    if block.len() > block_size_limit as usize {"),
                    old=dict(start="pub(crate) fn tier1_gate<C: CryptoTrait>(", end="    if block.len() > block_size_limit as usize {"))],
         keep_docs=True, squeeze=True, tags=[("mod", "evidence means the chain's limit", "AC4, D6")],
         what="The limit parameter widens; the doc now says what the failure measures: the <em>locked chain&#x2019;s</em> limit, "
              "exact evidence. The comparison itself is unchanged.",
         why="The old doc (&#x201C;<code>block size &gt; MAX_BLOCK_SIZE</code>&#x201D;) described the build&#x2019;s capacity, "
             "which after the local-refusal rule (D6) is never evidence."),
    dict(id="au-at", repo="bc", file="src/available_utxo.rs", kind="modified", title="<code>utxo_output_at</code>",
         new=dict(start="pub(crate) fn utxo_output_at("), old=dict(start="pub(crate) fn utxo_output_at("),
         tags=[("mod", "output index u16", "AC2")], what="The index parameter widens.",
         why="It walks the block&#x2019;s UTXO-output stream; the index is compared against a running count, so the width "
             "only has to hold the value."),
]

# Segment labels for multi-item cards (where a segment comes from), applied
# where a card does not name one itself.
SEG_LABELS = {
    "ct-balance-view": ["payload_content_len", "count", "max_node_id", "BalanceIterator"],
    "ct-builder": [None, "BlockBuilder", "add_node_info", "set_max_node_id", "ensure_managed_payload"],
    "ct-utxo-layout": ["layout constants", "UtxoInputView", "UtxoInputView::output_index"],
    "ct-complex": ["ComplexTransaction", "ComplexTransaction::new"],
    "ct-inputs": ["add_utxo_input", "add_balance_input"],
    "ct-outputs": ["add_utxo_output", "add_balance_output"],
    "cfg-limits": [None, "BuildLimits", None],
    "cfg-params": ["parameter::BLOCK_SIZE_LIMIT", "parameter: IDs 30 to 32"],
    "cfg-lists": ["PER_BUILD_LIMITED_IDS", "CALLER_LIMITED_IDS"],
    "cfg-accessors": ["block_size_limit", "active_chain_length", "verification_horizon, max_node_count"],
    "enc-limits": ["REFERENCE_BUILD_LIMITS", None, None],
    "st-mem-rw": ["serialize_record", "deserialize_record"],
    "st-rp-layout": ["layout constants", "compile-time geometry guard"],
    "st-rp-rw": ["serialize_control_record", "deserialize_control_record"],
    "mp-struct": ["Mempool", "associated invariants"],
    "mp-acc": ["entry_count", "byte_usage"],
    "bc-utxo": ["resolve_and_spend_utxo", "utxo_output_of"],
    "bc-acc": ["active_chain_length", "verification_horizon", "max_node_count (added)"],
    "bc-size": ["block_size_limit", "enforceable_block_size_limit"],
    "bl-entry": ["BlockEntry", "BlockEntry::len", "BlockEntry::set_len"],
    "sv-gate": [None, "tier1_gate"],
}
for _c in CARDS:
    for _seg, _lab in zip(_c.get("segs", []), SEG_LABELS.get(_c["id"], [])):
        if _lab and not _seg.get("pre"):
            _seg["pre"] = _lab
assert all(k in {c["id"] for c in CARDS} for k in SEG_LABELS)


# Doc/comment-only hunks no card above shows are collected per file by
# `leftover_doc_cards` (the card appears only when there is something left).
# Every production file the diff touches is listed, so a changed code line on no
# card stops the build. Test-only files (configuration `src/tests.rs`) are
# tabulated, and markdown docs are not carded.
_LEFT_WHY = "Doc-comment and comment hunks that no card above shows, verbatim from the diff; no behaviour changes."
LEFTOVER_DOCS = {
    ("ct", "Cargo.toml"): ("ct-left0", "", _LEFT_WHY),
    ("ct", LIB): ("ct-left1", "", _LEFT_WHY),
    ("ct", CT_BLOCK): ("ct-left2", "", _LEFT_WHY),
    ("ct", "src/balance.rs"): ("ct-left3", "", _LEFT_WHY),
    ("ct", CT_TX): ("ct-left4", "The UTXO input view&#x2019;s body size and the layout comment.", _LEFT_WHY),
    ("ct", "src/chain_config.rs"): ("ct-left5", "", _LEFT_WHY),
    ("cfg", "Cargo.toml"): ("cfg-left0", "", _LEFT_WHY),
    ("cfg", LIB): ("cfg-left1", "The &#x201C;next free identifier&#x201D; (33), the <code>ceiling_fits</code> name, "
                                "<code>ChainConfiguration.limits</code> (&#x201C;a few bytes&#x201D;), the "
                                "<code>accept_content</code> comment (ID 3 is literal-only now, so the one bounded "
                                "parameter that admits a program is the fill threshold).",
                   _LEFT_WHY),
    ("cfg", "tools/config-encoder/Cargo.toml"): ("enc-left0", "", _LEFT_WHY),
    ("cfg", ENC): ("enc-left1", "The reference-build doc now names five per-build checks.", _LEFT_WHY),
    ("st", "Cargo.toml"): ("st-left0", "", _LEFT_WHY),
    ("st", LIB): ("st-left1", "", _LEFT_WHY),
    ("st", BM): ("st-left2", "", _LEFT_WHY),
    ("st", BR): ("st-left3", "", _LEFT_WHY),
    ("st", "src/conformance.rs"): ("st-left4", "", _LEFT_WHY),
    ("mp", "Cargo.toml"): ("mp-left0", "", _LEFT_WHY),
    ("mp", LIB): ("mp-left1", "The <code>init</code> panics doc and the <code>capacity_pressure</code> overflow comment.",
                  _LEFT_WHY),
    ("vote", "Cargo.toml"): ("vote-left0", "", _LEFT_WHY),
    ("bc", "Cargo.toml"): ("bc-left0", "", _LEFT_WHY),
    ("bc", AP): ("bc-left1", "Two comments that still said the window capacity and the <code>W + 2&#xB7;H</code> sum fit a "
                             "<code>u16</code>.", _LEFT_WHY),
    ("bc", "src/blocks.rs"): ("bl-left", "", _LEFT_WHY),
    ("bc", "src/branch_value.rs"): ("bv-left", "", _LEFT_WHY),
    ("bc", "src/staged_validation.rs"): ("sv-left", "", _LEFT_WHY),
    ("bc", "src/available_utxo.rs"): ("au-left", "", _LEFT_WHY),
    ("bc", "src/intake.rs"): ("in-left", "", _LEFT_WHY),
}
ALIGNMENT_ONLY = set()

FILE_SECTIONS = [
    ("ct", "Cargo.toml", "The tier features.", ["ct-features"]),
    ("ct", LIB, "The exactly-one guard; the new export.", ["ct-guard"]),
    ("ct", CT_BLOCK, "The tier constant and the block builder&#x2019;s counts.", ["ct-maxblock", "ct-builder", "ct-append"]),
    ("ct", "src/balance.rs", "The balance prefix.", ["ct-balance-consts", "ct-balance-view"]),
    ("ct", CT_TX, "<code>output_index u16</code>, <code>MAX_TRANSACTION_SIZE</code>, the count bounds.",
     ["ct-utxo-layout", "ct-maxtx", "ct-complex", "ct-inputs", "ct-outputs", "ct-next"]),
    ("cfg", "Cargo.toml", "Tier forwarding.", ["cfg-features"]),
    ("cfg", LIB, "Widths, capacities, IDs 31 and 32, checks 5, 17, 18.",
     ["cfg-limits", "cfg-params", "cfg-registry", "cfg-lists", "cfg-accessors", "cfg-bound", "cfg-build-limit"]),
    ("cfg", "tools/config-encoder/Cargo.toml", "The tier pin.", ["enc-pin"]),
    ("cfg", ENC, "Reference capacities and names (tests extended).", ["enc-limits"]),
    ("st", "Cargo.toml", "Tier forwarding.", ["st-features"]),
    ("st", LIB, "The lossless-cast assertion.", ["st-assert"]),
    ("st", BM, "The <code>u32</code> control-plane field (one test added).", ["st-mem-layout", "st-mem-rw"]),
    ("st", BR, "The same field; the page guard names the tier.", ["st-rp-layout", "st-rp-rw"]),
    ("mp", "Cargo.toml", "Backend and tier forwarding.", ["mp-features"]),
    ("mp", LIB, "The <code>u32</code> index and the <code>u16</code> entry count (tests adapted).",
     ["mp-index", "mp-struct", "mp-init", "mp-acc", "mp-insert", "mp-compact"]),
    ("vote", "Cargo.toml", "Tier forwarding (the vote crate&#x2019;s only change).", ["vote-features"]),
    ("bc", "Cargo.toml", "Tier forwarding.", ["bc-features"]),
    ("bc", AP, "Build limits, <code>u32</code> lengths, the node-cap rule (most additions are tests).",
     ["bc-assert", "bc-reason", "bc-limits", "bc-setlen", "bc-receive", "bc-floor", "bc-derive", "bc-register", "bc-invert",
      "bc-utxo", "bc-acc", "bc-size"]),
    ("bc", "src/blocks.rs", "<code>BlockEntry</code> 80&#xA0;B.", ["bl-entry"]),
    ("bc", "src/branch_value.rs", "<code>Rank.len</code>.", ["bv-rank"]),
    ("bc", "src/staged_validation.rs", "Tier&#xA0;1&#x2019;s limit.", ["sv-gate"]),
    ("bc", "src/available_utxo.rs", "The output walker&#x2019;s index.", ["au-at"]),
]

TEST_ROWS = [
    ("balance_count_is_read_as_a_u32", "chain-types block.rs", "balance count u32 (AC2)",
     "Hand-built prefix <code>01 00 01 00 &#x2016; 07 00 00 00</code>: <code>count() = 65&#xA0;537</code>, "
     "<code>max_node_id() = 7</code>, <code>content_length() = None</code> (the count over-runs the bytes). Both tiers."),
    ("a_reference_balance_block_holds_39_entries", "chain-types block.rs", "39 entries still fit (AC2)",
     "39 <code>add_node_info</code> succeed, the 40th is <code>PayloadTooLarge</code>. 2016 tier only."),
    ("the_65536th_transaction_is_refused", "chain-types block.rs", "transaction count bound (AC2)",
     "With the counter set to 65&#xA0;535 the next transaction is <code>MalformedBlock(&quot;too many transactions&quot;)</code>; "
     "payload length, count bytes and counter unchanged."),
    ("the_256th_input_and_output_are_refused", "chain-types transaction.rs", "u8 counts refused, not wrapped (AC2)",
     "At count 255, a balance and a UTXO input are <code>&quot;too many inputs&quot;</code>, a balance and a UTXO output "
     "<code>&quot;too many outputs&quot;</code>; the count stays 255 and nothing is written."),
    ("utxo_input_entry_is_79_bytes_with_le_sequence_index_and_amount", "chain-types transaction.rs (renamed)",
     "output_index u16 (AC2)",
     "The entry is 79&#xA0;B: <code>00 &#x2016; D4 C3 B2 A1 &#x2016; 09 03 &#x2016; 08..01 &#x2016; 77&#xD7;64</code>; index "
     "0x0309 round-trips through the view."),
    ("block_size_limit_is_bounded_by_the_build_block_buffer", "configuration tests.rs (rewritten)", "check 5, check 10 (AC3)",
     "At <code>block_size_max</code> accepted, +1 <code>BoundViolation(3)</code>; <code>check_bound</code> accepts "
     "<code>u32::MAX</code>; an absent limit refused by a 2015&#xA0;B build; 4&#xA0;MiB accepted by a 4&#xA0;MiB build only; a "
     "content at the <code>u32</code> extremes accepted by a matching build; the header floor unchanged."),
    ("max_node_count_is_bounded_by_the_build_node_capacity", "configuration tests.rs", "checks 17, 18 (AC10)",
     "0 refused (also by <code>check_bound</code>); 1000 accepted, 1001 refused; absent refused by a 999-slot build, 999 "
     "accepted there; bytecode <code>BytecodeNotPermitted(32)</code>; the accessor reads 16 back."),
    ("grace_period_step_is_registered_and_accepts_both_forms", "configuration tests.rs", "ID 31 data row (AC10)",
     "A 600&#xA0;000 literal and a program are both accepted."),
    ("a_capacity_at_the_top_of_its_width_is_not_expressible", "configuration tests.rs", "N4 pin (AC3, AC10)",
     "<code>block_size_max</code> or <code>node_count_max</code> at <code>u32::MAX</code> is not expressible; "
     "<code>u32::MAX &#x2212; 1</code> is."),
    ("the_acceptance_checks_of_the_runtime_are_applied (extended)", "config-encoder lib.rs", "encoder IDs 3, 21, 32 (AC3)",
     "<code>active_chain_length = 70000</code> frames and is refused on capacity; <code>block_size_limit</code> 2016 encodes, "
     "2017 is refused; <code>max_node_count</code> 1000 encodes, 1001 is refused."),
    ("a_record_in_the_two_byte_layout_loads_as_corrupted", "storage backend_memory.rs", "rollback signal (AC6)",
     "A replica rewritten in the old layout (2-byte field, CRC at 2157 over the shorter record) in all three slots loads as "
     "<code>ControlPlaneCorrupted</code>."),
    ("a_transaction_is_stored_past_a_u16_offset", "mempool lib.rs", "u32 index (AC5)",
     "A 70&#xA0;000&#xA0;B mempool admits 1890&#xA0;B complex transactions until one starts past 65&#xA0;535 (the 36th, at 35 "
     "&#xD7; 1890 = 66&#xA0;150); it reads back intact and is found by hash."),
    ("more_than_255_entries_are_held", "mempool lib.rs", "u16 entry count (review decision (a))",
     "300 node transfers admitted into a 300-slot mempool; <code>entry_count() = 300</code>."),
    ("fr6_registration_at_the_node_cap_is_evidence_in_ready", "blockchain api.rs", "node cap in Ready (AC10)",
     "Cap 2: node 1 accepted and seeded; node 2 <code>Rejected(InvalidEvidence)</code>, head and watermark unchanged; on cap 3 "
     "both accepted."),
    ("fr6_registration_at_the_node_cap_is_evidence_in_the_pass", "blockchain api.rs", "node cap in the FR3 pass (AC10)",
     "Watermark 15 from the floor, registration of 16 at cap 16: <code>Invalid { NodeCountExceeded }</code> at that block."),
    ("fr6_registration_just_below_the_node_cap_registers", "blockchain api.rs", "cap \u2212 1 with cap = MAX_NODES (review)",
     "Registration of 15 passes; slot 15 seeded; watermark 15."),
    ("fr6_balance_block_at_the_node_cap_is_evidence", "blockchain api.rs", "balance-block bound, floor (AC10, review)",
     "<code>max_node_id 16</code> at cap 16 is evidence at the floor block; 15 passes."),
    ("utxo_out_of_bounds_index_is_unavailable (extended)", "blockchain api.rs", "index past the bitfield (AC2, review)",
     "Adds indices 256 and 65&#xA0;535: both <code>UtxoUnavailable</code>, never output 0."),
]

CHANGED_TESTS = [
    "<b>Fixture rebase</b> (its own commit, green before the rule): every hand-encoded configuration content in "
    "<code>api.rs</code> and <code>intake.rs</code> carries four-byte <code>W</code> / <code>H</code> and a "
    "<code>max_node_count = 16</code> entry, byte-identical to <code>window_config_builder</code>; "
    "<code>CFG_PAYLOAD_BUF</code> 16 &#x2192; 32 + signature; <code>SMALL_BLOCK_SIZE_LIMIT</code> 200 &#x2192; 220 (the "
    "configuration block grew to 212&#xA0;B); <code>fr8_lock_is_arrival_order_independent</code> fingerprints count 3 instead "
    "of 2; <code>TEST_W</code>, <code>TEST_H</code>, <code>W4</code> and their helpers take <code>u32</code>; UTXO fixtures "
    "take <code>u16</code> indices.",
    "<b>Configuration</b>: <code>TEST_LIMITS</code> and every <code>BuildLimits</code> literal gain the two fields; IDs 3, 21, "
    "30 literals become <code>u32</code> (ID 4 stays <code>u16</code>); a 70&#xA0;000 window is accepted by a wide build.",
    "<b>chain-types</b>: the complex-transaction byte offsets shift by one; two reference-sized tests are tier-aware or "
    "gated to 2016.",
    "<b>Mempool</b>: <code>TEST_COMPACT_BYTES = max(2048, MAX_BLOCK_SIZE)</code>; the 2016-sized eviction test is gated to that "
    "tier; the two <code>should_panic</code> init tests are replaced (33 tests, 32 on 65536).",
    "<b>Storage</b>: <code>conformance.rs</code> restates the entry size with the 4-byte field.",
    "<b>Not carded</b>: chain-types <code>README.md</code> and <code>docs/block-data-structure.md</code>; storage "
    "<code>README.md</code> (the tier is now required with <code>--no-default-features</code>), <code>docs/architecture.md</code>, "
    "<code>docs/prd.md</code>. They are repository documentation, counted in the markdown slice above.",
]

OPEN = [
    "<b>O-038</b> (buffer and storage strategy for megabyte-class tiers): whole-block stack buffers, <code>Block</code> "
    "ownership, the chain-config block embedded per control-plane replica, the available-UTXO bitfield representation; "
    "also large-tier blockchain tests (the test backends are smaller than a 65536-tier control plane).",
    "<b>Story 7.3</b> (AC11): reject at intake a transaction larger than <code>block_size_limit &#x2212; HEADER_SIZE &#x2212; "
    "2</code> &#x2014; <code>Rejected</code>, not <code>Deferred</code>, never admitted to the mempool.",
    "<b>Story 7.1</b>: the UTXO input signature preimage covers the 2-byte <code>output_index</code>.",
    "<b>Story 7.4</b>: the mempool&#x2019;s +1&#xA0;KB <code>u32</code> index (128 entries &#xD7; 8&#xA0;B) once Epic 7 "
    "holds a mempool.",
    "<b>Story 8.5</b>: ID 31&#x2019;s accessor and its floor (review deferral: it accepts 0).",
    "<b>Story 6.4</b>: refresh its baselines (registry IDs 5 and 10 untouched here); its <code>u16</code> active-set counter "
    "needs its own <code>SNAKE_CHAIN_LENGTH_MAX &#x2264; u16::MAX</code> guard.",
    "<b>Story 6.6</b>: the evidence layout&#x2019;s <code>late_count u8</code> (DEC-195) counts late nodes, bounded by the "
    "node count, not 255.",
    "<b>Radio / bridge (AR12)</b> (AC8): <code>AddBlock</code> carries at most 2000&#xA0;B, below the 2016&#xA0;B block; "
    "a 2001&#x2013;2016&#xA0;B block would panic on the slice. Pre-existing, recorded.",
    "<b>Recorded</b>: the storage scripts pass a non-existent <code>schnorr</code> feature; mempool and storage carry a "
    "pre-existing rust 1.91 clippy set.",
    "<b>Merge order</b>: chain-types&#xA0;#5 &#x2192; configuration&#xA0;#6 &#x2192; storage&#xA0;#5 &#x2192; mempool&#xA0;#3 "
    "&#x2192; vote&#xA0;#7 &#x2192; blockchain&#xA0;#32; knowledge base moonblokz-info&#xA0;#69 (ratification and built status).",
]

CHECKLIST = [
    "<b>No per-build bound left on the resolution path.</b> <code>check_bound</code> and <code>bounded</code> must hold "
    "identically on every build; confirm ID 3 keeps only the header floor there and nothing else reads "
    "<code>MAX_BLOCK_SIZE</code> or <code>MAX_NODES</code> on the resolution path.",
    "<b>The node-cap guard removal.</b> Every id reaching the watermark advance is <code>&lt; max_node_count &#x2264; "
    "MAX_NODES</code>: the tentative configuration in the FR3 pass and the durable one in Ready both passed check 18 against "
    "this build&#x2019;s <code>BUILD_LIMITS</code>; the <code>MAX_NODES</code> fallback covers a configuration-less step.",
    "<b>The floor-block verdict.</b> An over-cap floor returns <code>Invalid</code> at the floor block, which may be later "
    "than blocks the pass has not yet walked. Is deleting that block and its descendants (FR5) the right outcome, and is "
    "the earlier part of the segment kept?",
    "<b>Classification can differ between builds (D6).</b> A 3000&#xA0;B block on a 2016-limit chain is evidence on a "
    "large build and a local refusal on the reference build. Acceptable that only one of them deletes it or reports it?",
    "<b>Control-plane rollback without a version bump (D7).</b> Every initialized development board needs "
    "<code>/I_&#x2026;</code> after flashing; the version byte no longer tells the two layouts apart. Is the "
    "&#x201C;nothing is deployed&#x201D; premise still true today?",
    "<b>Silent truncations.</b> The story grepped <code>as u16</code> in every touched crate; spot-check the remaining "
    "ones (e.g. mempool&#x2019;s <code>survivor_total as u16</code>, now bounded by the compile-time "
    "<code>MAX_ENTRIES &#x2264; u16::MAX</code>).",
    "<b>Counts proven on hand-built bytes (D2).</b> No shipped tier exceeds a <code>u16</code> balance count or a 256 "
    "<code>output_index</code> in a real block; the epics AC asked for more than 65&#xA0;535 items at a large capacity. "
    "Enough?",
    "<b>The 65536 tier&#x2019;s blockchain suite is not run</b> (build + clippy only): its test backends are smaller than the "
    "control plane. Any 65536-specific behaviour in the blockchain is therefore untested.",
    "<b>Stale doc outside the diff</b>: <code>Mempool::init</code>&#x2019;s <code>Panics</code> section still says it panics "
    "if &#x201C;<code>MAX_ENTRIES</code> does not fit the <code>u8</code> entry count&#x201D;; the entry count is a "
    "<code>u16</code> and that bound is now a compile-time assertion.",
    "<b>Fixture rebase byte-identity.</b> The hand-encoded contents must match <code>window_config_builder</code> byte for "
    "byte (the 6.14 rule): count byte, width bytes 4, and the 6-byte ID 32 entry in every copy.",
]


def sidebar():
    out = ['<p class="side-h">Orientation</p><ul>',
           '<li><a href="#overview">Overview</a></li>',
           '<li><a href="#footprint">Node footprint</a></li>',
           '<li><a href="#rulings">Decisions</a></li>',
           '<li><a href="#shape">Shape of the change</a></li>',
           '<li><a href="#api">API surface</a></li>',
           '<li><a href="#acs">AC &#x2194; code &#x2194; test</a></li>',
           '<li><a href="#findings">Review findings</a></li>',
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
            '<p class="note">Of the +%d added lines (all six repositories), only the <b>logic</b> slice is rendered as '
            'diffs below (Rust and <code>Cargo.toml</code>). Long doc-comments are elided behind an ellipsis marker, test '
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
    return "".join('<section class="ruling"><header><span class="rid">%s</span><h3>%s</h3></header><p>%s</p></section>'
                   % (r, t, b) for r, t, b in RULINGS)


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


def diagrams_html():
    out = []
    for did, title, src, cap in DIAGRAMS:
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
.seg.md{background:var(--warn)}.lg i.md{background:var(--warn)}
.bytes-h{font-size:.84rem;font-weight:600;margin:14px 0 6px}
.bytes{display:flex;gap:4px;min-width:680px}
.bf{flex:1 1 0;min-width:0;border:1px solid var(--border);border-radius:4px;background:var(--surface);
  padding:6px 5px 5px;font-family:var(--mono);font-size:.76rem;text-align:center;line-height:1.3;
  font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.bf b{display:block;font-size:.78rem}
.bf small{display:block;color:var(--muted);font-size:.68rem}
.bf .ex{display:block;color:var(--ink);font-size:.7rem;margin-top:3px}
.bf.chg{background:var(--add-bg);border-color:var(--add-edge)}
.bf.mov{background:var(--accent-soft);border-color:var(--accent)}
.bf.old{background:var(--del-bg);border-color:var(--del-edge)}
.bf.free{background:var(--surface2);border-style:dashed;color:var(--muted)}
.bf[data-tip],.sq[data-tip]{cursor:help}
.strip-legend i.b-chg{background:var(--add-bg);border-color:var(--add-edge)}
.strip-legend i.b-mov{background:var(--accent-soft);border-color:var(--accent)}
.strip-legend i.b-old{background:var(--del-bg);border-color:var(--del-edge)}
.strip-legend i.b-free{background:var(--surface2);border-style:dashed}
.strip-legend i.q-cfg{background:var(--accent-soft);border-color:var(--accent)}
.strip-legend i.q-ok{background:var(--add-bg);border-color:var(--add-edge)}
.strip-legend i.q-ev{background:var(--del-bg);border-color:var(--del-edge)}
.seqrow{display:grid;grid-template-columns:repeat(4,minmax(150px,1fr));gap:6px;min-width:680px}
.sq{border:1px solid var(--border);border-radius:4px;background:var(--surface);padding:7px 9px;font-size:.8rem;line-height:1.38}
.sq b{display:block;font-family:var(--mono);font-size:.84rem}
.sq .wm{display:block;font-family:var(--mono);font-size:.72rem;color:var(--muted);margin-top:3px}
.sq.ok{background:var(--add-bg);border-color:var(--add-edge)}
.sq.ev{background:var(--del-bg);border-color:var(--del-edge)}
.sq.cfg{background:var(--accent-soft);border-color:var(--accent)}
.sq.empty{border:none;background:none}
aside .side-h{overflow-wrap:anywhere}
.state.dismissed{color:var(--muted)}
.bf{min-width:min-content;overflow-wrap:normal}
.bf.out{background:var(--del-bg);border:1px dashed var(--del-edge)}
.strip-legend i.b-out{background:var(--del-bg);border:1px dashed var(--del-edge)}
table.sites td.ok{color:var(--ok)}table.sites td.no{color:var(--risk)}table.sites td.loc{color:var(--warn)}
"""

BODY = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.15 review</title>
__CSS__
</head>
<body>
<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">Story 6.15 &#xB7; protocol sizing &#x2014; <code>u32</code> window, horizon and block size; block size
      and node cap as chain parameters bounded by the build</p>
    <h1>The protocol stops capping blocks at <code>u16</code>; each build states what it can hold, and refuses a chain that
      needs more</h1>
    <p class="prose"><b>Build tiers:</b> the block capacity <code>MAX_BLOCK_SIZE</code> is selected by exactly one cargo feature,
      <code>block-size-2016</code> (default) or <code>block-size-65536</code>, forwarded through every crate. <b>Wire:</b> the
      balance-entry count becomes <code>u32</code> and a UTXO input&#x2019;s <code>output_index</code> <code>u16</code>; the
      transaction count stays a <code>u16</code> protocol bound and the builders stop wrapping their counts.
      <b>Configuration:</b> block-size limit, window and verification horizon are four bytes wide; the block-size ceiling moves
      from the universal bounds to a build check against <code>BuildLimits::block_size_max</code>. <b>Node cap:</b> the
      network&#x2019;s node cap becomes chain parameter <code>max_node_count</code> (ID 32), bounded by the build&#x2019;s
      <code>MAX_NODES</code>, and a registration or balance block beyond it is exact evidence instead of being silently
      dropped. <b>Storage and mempool:</b> the control plane persists the capacity as <code>u32</code> (no version bump), and
      the mempool index uses <code>u32</code> offsets.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the five worked examples under <a href="#shape">Shape of the
      change</a>; then the consensus-relevant cards &#x2014; <a href="#cfg-bound"><code>check_bound</code></a>,
      <a href="#cfg-build-limit"><code>check_build_limit</code></a>, <a href="#bc-register">the registration rule</a>,
      <a href="#bc-floor">the floor seed</a>, <a href="#bc-acc"><code>max_node_count</code></a>; then the wire format in
      chain-types (<a href="#ct-balance-consts">balance prefix</a>, <a href="#ct-utxo-layout">UTXO input</a>,
      <a href="#ct-append">count bounds</a>) and storage (<a href="#st-mem-rw">control plane</a>). The Cargo cards and the
      <code>u16</code> &#x2192; <code>u32</code> follow-ons are quick. The scrutiny boxes sit on the load-bearing ones.</div>
    <p class="prose dim" style="margin-top:14px">Branches <code>story-6-15-protocol-sizing</code> against <code>main</code>,
      including the code-review patches: __BRANCHES__. The knowledge-base change (ratification of DEC-220..228, O-038, the
      configuration specification, the PRD&#x2019;s node-cap bound (FR6), transaction-intake rule (FR14) and configuration accessors (FR56), storage docs, built status) is moonblokz-info #69 and is not shown
      as a diff.</p>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">Measured by <code>tools/footprint/footprint.py --base</code> with all six repositories at
      <code>main</code>, on the reference tier, after the review patches: the <code>moonblokz-node</code> release firmware plus
      the blockchain&#x2019;s flash and static RAM from the footprint probe at the architecture &#xA7;5 defaults (the node does
      not yet instantiate the blockchain, so these are estimates); stack is the Core 1 reservation and the probe&#x2019;s
      worst-case path per API entry point. Of the flash change, the blockchain probe accounts for __BCFLASH__ and the node
      image for __NODEFLASH__. The probe&#x2019;s static RAM grows by __BCRAM__: __BLOCKENTRY__ from <code>BlockEntry</code>
      76 &#x2192; 80&#xA0;B &#xD7; 600 (D5) and __REST__ from the wider build limits held by the configuration module (D8, D9).
      The mempool&#x2019;s +1&#xA0;KB index (D4) does not show: no mempool is held yet. The node itself is local, uncommitted
      work, copied unchanged to both sides.</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Metric</th><th class="num">Before</th><th class="num">After</th><th class="num">Change</th></tr></thead>
      <tbody>__FOOTPRINT__</tbody></table></div>
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">Nine story decisions, all ratified by the Project Lead on 2026-11-10 &#x2014; the wire counts (D3), the mempool (D4), the
      <code>u32</code> lengths (D5) and the control-plane field (D7) in a different form from the original
      recommendation. Each heading carries its story label and register number for
      reference (D1&#x2013;D9, DEC-220..228); the megabyte-tier buffer strategy (O-038) is the new open item.</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    <p class="prose">Five worked examples with real offsets and values from the code and its tests. Hover a field or a
      block for the line that reads or decides it.</p>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">Every public change is a width or a new capacity; the only new behaviour on the public surface is the
      tier choice and the builder refusals.</p>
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
    <p class="prose">One BMAD <code>code-review</code> pass, 2026-11-10, three layers on Fable &#x2014; Blind Hunter, Edge
      Case Hunter, Acceptance Auditor &#x2014; over all six repositories. One decision (resolved as (a)), fifteen patches (all
      applied, grouped below), one deferral, thirteen dismissed. Two were real correctness gaps in the node-cap rule: the
      uncapped floor pre-seed and the configuration-less fail-open.</p>
    __FINDINGS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the changed item as a diff against <code>main</code>. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note; an italic <span style="color:var(--faint)">&#x22EF;</span>
      line marks elided doc-comments, an unchanged stretch of a long function, or where a segment comes from. Not carded:
      the test modules and test-only files (listed under Tests) and the repositories&#x2019; markdown docs. The generator
      fails if a changed production line &#x2014; Rust or <code>Cargo.toml</code> &#x2014; is on no card.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Blockchain 351 &#x2192; 355, chain-types 83 &#x2192; 87 (85 on 65536), configuration 65 &#x2192; 68 (+1
      doctest), storage 22 &#x2192; 23 (rp2040 31; the 65536 tier needs <code>RUST_MIN_STACK</code> = 64&#xA0;MiB for its
      64&#xA0;KiB block copies), mempool 33 (32 on 65536), vote 58 and config-encoder 24. Negative checks, each made a test
      fail: the balance count read as <code>u16</code> (N1), <code>output_index</code> truncated to <code>u8</code> (N2), the
      ID 3 ceiling left in <code>check_bound</code> (N3), <code>block_size_max</code> missing from
      <code>limits_are_expressible</code> (N4), the control-plane field written as <code>u16</code> (N5, caught on the 65536
      tier only), and the node-cap rule disabled for registrations and for balance blocks (N6).</p>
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

  <footer>Generated by <code>story-6-15-review.gen.py</code> from git objects only (<code>git show</code> of each base and the
    story branches; no working tree) and the footprint measurement in <code>story-6-15-review.footprint.json</code>. Re-run it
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
    # BlockEntry 76 -> 80 B over the reference build's 600 entries (D5); the rest is
    # the configuration module's wider BuildLimits (D8, D9). The prose says so.
    entry_growth = 4 * 600
    assert bc_ram_a - bc_ram_b == est_ram, "the probe RAM growth is the whole estimated growth"
    assert entry_growth < bc_ram_a - bc_ram_b <= entry_growth + 32, (bc_ram_b, bc_ram_a)
    branches = ", ".join("%s <code>%s</code> &#x2192; <code>%s</code> (draft PR #%d)"
                         % (REPOS[k][0], BASES[k], short(k, HEADS[k]), PRS[k]) for k in REPOS)
    scripts = SCRIPTS
    if not any(not d[2].startswith("HTML:") for d in DIAGRAMS):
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
        ("__BLOCKENTRY__", signed(entry_growth)),
        ("__REST__", signed(bc_ram_a - bc_ram_b - entry_growth)),
        ("__RULINGS__", rulings_html()),
        ("__DIAGRAMS__", diagrams_html()),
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


if __name__ == "__main__":
    build()
