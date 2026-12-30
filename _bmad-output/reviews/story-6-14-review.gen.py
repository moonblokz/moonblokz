#!/usr/bin/env python3
"""Story 6.14 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, orientation diagrams, an AC/test
traceability table and a reviewer checklist. Output is a pure-ASCII local file;
it is never uploaded.

Three repositories change in this story (moonblokz-configuration,
moonblokz-blockchain, moonblokz-vote), each on `story-6-14-verification-horizon`
against its `main`. Both sides of every file are read with
`git show <ref>:<path>`, never from a working tree.

The footprint panel reads `story-6-14-review.footprint.json`, written by

    python3 -I tools/footprint/footprint.py --json \\
        --base moonblokz-blockchain=main,moonblokz-configuration=main,moonblokz-vote=main

    python3 story-6-14-review.gen.py   ->   story-6-14-review.html
"""
import difflib
import json
import html
import os
import subprocess

ROOT = __file__.rsplit("/", 1)[0]
BRANCH = "story-6-14-verification-horizon"
REPOS = {
    "cfg": ("moonblokz-configuration", BRANCH, "e7605a6"),
    "bc": ("moonblokz-blockchain", BRANCH, "fb4168b"),
    "vote": ("moonblokz-vote", BRANCH, "1b6a9ba"),
}


def git(repo, *args):
    return subprocess.run(["git"] + list(args), cwd=os.path.join(ROOT, REPOS[repo][0]),
                          capture_output=True, text=True, check=True).stdout


HEADS = {k: v[1] for k, v in REPOS.items()}
BASES = {k: v[2] for k, v in REPOS.items()}
for _k in REPOS:
    # The stated base must be the branch's fork point from main.
    assert git(_k, "merge-base", "main", HEADS[_k]).strip().startswith(BASES[_k]), _k
OUT = os.path.join(ROOT, "story-6-14-review.html")
FOOTPRINT_JSON = os.path.join(ROOT, "story-6-14-review.footprint.json")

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
    s = text.strip()
    return s == "" or s.startswith("//")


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

STATS = [
    ("story", "6.14", "verification-horizon retention, <code>H</code> configuration, <code>W + H</code> readiness"),
    ("repos", "3", "configuration (3 files), blockchain (7 files), vote (1 doc hunk)"),
    ("lines", "+1763 / &#x2212;672", "1170 of the additions are test code"),
    ("tests", "341 &#x2192; 351", "blockchain debug <code>cargo test --lib</code>; configuration 64 &#x2192; 65 (+1 doctest); "
                                  "config-encoder 24; vote 58"),
    ("clippy", "0 new", "<code>-D warnings</code> in every touched crate"),
    ("new unsafe", "0", "Miri <code>init_</code>: 6 passed (the constructor lost a field write)"),
    ("public API", "+3", "configuration: <code>BuildLimits::max_blocks</code>, <code>ActiveConfig::verification_horizon</code>, "
                         "<code>parameter::VERIFICATION_HORIZON</code>; blockchain changes are crate-private"),
    ("static state", "&#x2212;4 B", "the completeness-horizon field goes; the horizon root is a walk, not a field"),
]

BUDGET = [
    ("production logic", 258, "add"),
    ("doc-comments", 246, "doc"),
    ("test code", 1170, "test"),
    ("comments / blank / attrs", 89, "misc"),
]

RULINGS = [
    ("D1 &#xB7; DEC-206", "Horizon blocks stay linked, flagged and Active; the root is found by a walk",
     "A block that leaves the window keeps its entry, <code>parent_ref</code>, <code>Active</code> status, "
     "<code>is_on_active_chain</code> flag, available-UTXO bits and the seed pointers naming it. The window is still the "
     "two indices <code>[S_tail, S_head]</code>; the root (the lowest retained active block, <code>parent_ref == NONE_REF</code>) "
     "is derived by an O(<code>H</code>) RAM walk. Ratification note: under D2, D3 and the intake bound, nothing but the active "
     "path can lie in the horizon, so the horizon-leave fork deletion was dropped as unreachable."),
    ("D2 &#xB7; DEC-207", "Check 15 becomes <code>H &lt; W</code>",
     "So <code>S_head &#x2212; H &#x2265; S_tail</code>: every switch FR58 admits has its common ancestor in the window. At "
     "<code>H = W</code> a horizon block would be admissible as the ancestor, which the in-place walk cannot take (five "
     "mechanisms would break). Cost: no chain can pick <code>H = W</code>, and <code>W = 1</code> is no longer acceptable."),
    ("D3 &#xB7; DEC-208", "FR58 reclamation keyed on <code>S_head &#x2212; H</code>, built here",
     "Every branch forked at an active block at or below <code>S_head &#x2212; H &#x2212; 1</code>, and every Stored fragment "
     "whose missing parent is at <code>q &#x2264; S_head &#x2212; H</code> (the fragment criterion of DEC-161, tightened by one), "
     "is deleted at the head extension, switch commit or Ready entry that moves it out of the bound; Ready intake refuses "
     "<code>S_new &#x2264; S_head &#x2212; H</code> in O(1). Supersedes the window-drop fork deletion (DEC-125) and the "
     "tail-keyed fragment criterion (DEC-126). Pulled from Story 9.7."),
    ("D4 &#xB7; DEC-209", "Branch admissibility stays window-based",
     "A matured candidate is admissible iff <code>tip &#x2265; S_tail + W &#x2212; 1</code>: the horizon is retained but not "
     "counted, because a switch to a shorter tip would leave a matured chain with a window shorter than <code>W</code> "
     "(the state DEC-205 forbids). No code change; docs and the PRD sentence."),
    ("D5 &#xB7; DEC-210", "Vote seeding at <code>a + H</code> built here (Option A)",
     "On a window-anchored candidate with earliest block <code>a</code>, a node&#x2019;s accumulated vote is judged only once it "
     "is vote-seeded: registered inside the segment, or seeded from a balance entry at or after <code>a + H</code>. Before "
     "that, the vote checks are auto-accepted. Pass-local, no per-node RAM. The liveness credit that makes it necessary "
     "(DEC-178) is still Story 7.2&#x2019;s."),
    ("D6 &#xB7; DEC-211", "No completeness horizon: a switch may undo below the pass&#x2019;s seed points",
     "A balance entry is a snapshot of its node at its position, so undoing a floor or vote seed is identity on the values, "
     "and every earlier state follows from the exact inverses. The completeness horizon <code>C</code> (DEC-167) is "
     "withdrawn: &#x2212;4 B, one gate conjunct and the pass&#x2019;s <code>C</code> computation removed, and the joiner residual "
     "it caused disappears. Raised by the Project Lead."),
]

DIAGRAMS = [
    ("d-horizon", "One head extension: window advance, horizon release and the FR58 reclamation",
     "HTML:" + '<div class="strip-wrap">\n<div class="strip-legend"><span class="lg"><i class="z-rel"></i>released (slot freed)</span><span class="lg"><i class="z-hor"></i>verification horizon: retained, flagged, outside the window</span><span class="lg"><i class="z-win"></i>window <code>[S_tail, S_head]</code></span><span class="lg"><i class="z-new"></i>the new head</span><span class="lg"><i class="z-bnd"></i>switch bound: a fork point must be <code>&#x2265; S_head &#x2212; H</code></span></div>\n\n<div class="strip-h">Before #106 arrives &#x2014; <code>S_head = 105</code>, <code>S_tail = 102</code>, root #100, bound 103</div>\n<div class="strip">\n  <div class="sc z-rel" data-tip="Released by an earlier advance: the slot is free, nodes seeded from it name SEED_SOURCE_RELEASED.">99</div>\n  <div class="sc z-hor" data-tip="Horizon root: parent_ref = NONE_REF, found by a walk down from the tail.">100<small>root</small></div>\n  <div class="sc z-hor" data-tip="Horizon block: keeps its entry, link, Active status, flag, UTXO bits and seed pointers (DEC-206).">101</div>\n  <div class="sc z-win" data-tip="The window tail S_tail.">102<small>tail</small></div>\n  <div class="sc z-win bnd" data-tip="S_head - H = 103: the lowest fork point FR58 still admits.">103</div>\n  <div class="sc z-win">104</div>\n  <div class="sc z-win" data-tip="The active head S_head.">105<small>head</small></div>\n  <div class="sc z-empty"></div>\n</div>\n<div class="strip forks">\n  <div class="sc z-empty"></div><div class="sc z-empty"></div><div class="sc z-empty"></div><div class="sc z-empty"></div><div class="sc z-empty"></div>\n  <div class="sc fork keep" data-tip="A fork whose first block is #104, so its fork point is #103 = S_head - H: inside the bound, kept.">104&#x2032;<small>fork at #103</small></div>\n  <div class="sc z-empty"></div><div class="sc z-empty"></div>\n</div>\n\n<div class="strip-h">After #106 &#x2014; <code>S_head = 106</code>, <code>S_tail = 103</code>, root #101, bound 104</div>\n<div class="strip">\n  <div class="sc z-rel">99</div>\n  <div class="sc z-rel" data-tip="Step 2: three blocks lay below the tail, more than H = 2, so the root #100 left the horizon and was released.">100<small>released</small></div>\n  <div class="sc z-hor" data-tip="The new root: its parent link was cleared.">101<small>root</small></div>\n  <div class="sc z-hor" data-tip="Step 1: the old tail entered the horizon; nothing was deleted.">102</div>\n  <div class="sc z-win" data-tip="The new tail.">103<small>tail</small></div>\n  <div class="sc z-win bnd" data-tip="The bound moved up by one: S_head - H = 104.">104</div>\n  <div class="sc z-win">105</div>\n  <div class="sc z-new" data-tip="The head extension that triggered the steps below.">106<small>head</small></div>\n</div>\n<div class="strip forks">\n  <div class="sc z-empty"></div><div class="sc z-empty"></div><div class="sc z-empty"></div><div class="sc z-empty"></div><div class="sc z-empty"></div>\n  <div class="sc fork gone" data-tip="Step 3: its fork point #103 is now S_head - H - 1, outside the bound; deleted whole (delete_forks_at).">104&#x2032;<small>deleted</small></div>\n  <div class="sc fork keep" data-tip="A fork at #104 = S_head - H: still inside the bound, kept.">105&#x2032;<small>fork at #104</small></div>\n  <div class="sc z-empty"></div>\n</div>\n</div>\n\n<ol class="steps">\n  <li><b>Window advance</b> &#x2014; <code>advance_snake_chain_tail</code>. The tail moves from #102 to its flagged child #103. #102 is <em>not</em> released: it becomes a horizon block, and nothing is deleted.</li>\n  <li><b>Horizon release</b> &#x2014; <code>release_beyond_horizon</code>. Now three blocks lie below the tail (#100&#x2013;#102), one more than <code>H = 2</code>, so the root #100 is released: flag cleared, slot freed, its seed pointers become released, and #101 is unlinked as the new root. No fork is deleted here, because step 3 has already removed every fork that low.</li>\n  <li><b>FR58 reclamation</b> &#x2014; <code>reclaim_out_of_bound</code>. The bound <code>S_head &#x2212; H</code> moved from 103 to 104, so exactly one active block, #103, crossed it. Every branch forked at #103 is deleted whole (<code>delete_forks_at</code>), and every Stored fragment whose missing parent is at or below 104 is deleted too. A branch forked at #104 stays.</li>\n  <li><b>Intake from now on</b> &#x2014; <code>snake_chain_window_verdict</code>. A block not already known at <code>S_new &#x2264; S_head &#x2212; H = 104</code> could only belong to a branch outside the bound, so Ready intake refuses it as Out-of-Snake-Chain-Window and stores nothing.</li>\n</ol>\n\n<div class="scroll"><table class="sites">\n<thead><tr><th>Where</th><th>Steps 1&#x2013;2 (advance, release)</th><th>Step 3 (reclamation)</th></tr></thead>\n<tbody>\n<tr><td>Head extension (<code>promote_head_extension</code>)</td><td>one advance once the chain is longer than <code>W</code></td><td>the one block at <code>S_head &#x2212; H &#x2212; 1</code>, after the advance</td></tr>\n<tr><td>Switch commit (<code>commit_switch</code>)</td><td>every advance the replay deferred, each with its release</td><td>everything that crossed with the switch: <code>[S_head_old &#x2212; H, S_head_new &#x2212; H &#x2212; 1]</code> along the new chain, the demoted old branch included</td></tr>\n<tr><td>Ready entry and restart (<code>establish_snake_chain_window</code>)</td><td>the trim: advances from the root until the window is <code>W</code>, keeping <code>H</code> below it</td><td>the whole adopted chain, <em>before</em> the trim, so the releases meet only the active path</td></tr>\n</tbody></table></div>',
     "A worked example with <code>W = 4</code> and <code>H = 2</code>: block #106 extends the head. Below each strip are the "
     "side branches. The reclamation and the intake keep everything below the bound free of anything but the active path, "
     "which is what lets the release in step 2 skip the fork deletion. Hover a block for what happened to it."),
    ("d-gate", "The chain-switch gate and walk with a retained horizon",
     "HTML:" + '<div class="strip-wrap">\n<div class="strip-legend"><span class="lg"><i class="z-rel"></i>released</span><span class="lg"><i class="z-und"></i>undone by the walk (kept, Connected)</span><span class="lg"><i class="z-del"></i>deleted</span><span class="lg"><i class="z-hor"></i>verification horizon</span><span class="lg"><i class="z-win"></i>window</span><span class="lg"><i class="z-new"></i>new branch / new head</span><span class="lg"><i class="z-bnd"></i>switch bound: <code>A &#x2265; S_head &#x2212; H</code></span></div>\n\n<div class="strip-h">1. A matured chain &#x2014; <code>W = 4</code>, <code>H = 2</code>: root #100, horizon #100&#x2013;#101, window #102&#x2013;#105, bound 103</div>\n<div class="strip">\n  <div class="sc z-hor" data-tip="Root of the retained chain (parent_ref = NONE_REF), found by horizon_root().">100<small>root</small></div>\n  <div class="sc z-hor">101</div>\n  <div class="sc z-win" data-tip="S_tail: the gate\'s first condition is A &gt;= S_tail.">102<small>tail</small></div>\n  <div class="sc z-win bnd" data-tip="S_head - H = 103: the lowest common ancestor FR58 admits.">103</div>\n  <div class="sc z-win">104</div>\n  <div class="sc z-win">105<small>head</small></div>\n  <div class="sc z-empty"></div><div class="sc z-empty"></div>\n</div>\n<div class="strip forks">\n  <div class="sc z-empty"></div><div class="sc z-empty"></div><div class="sc z-empty"></div><div class="sc z-empty"></div>\n  <div class="sc fork keep" data-tip="The new branch forks at #103: A = 103. It outranks the active branch (FR21), so FR22 calls switch_toward.">104&#x2032;<small>fork at #103</small></div>\n  <div class="sc fork keep">105&#x2032;</div>\n  <div class="sc fork keep">106&#x2032;<small>new tip</small></div>\n  <div class="sc z-empty"></div>\n</div>\n</div>\n\n<div class="strip-h">2. The gate: <code>in_place_switch_allowed</code> &#x2192; <code>switch_admitted</code>, for each possible common ancestor <code>A</code></div>\n<div class="scroll"><table class="sites">\n<thead><tr><th>A</th><th>(1) in the window<br/><code>A &#x2265; S_tail = 102</code></th><th>(2) FR58 bound<br/><code>A &#x2265; S_head &#x2212; H = 103</code></th><th>(3) everything retained<br/><code>max(A + 1 &#x2212; W, 0) &#x2265; S_root = 100</code></th><th>Verdict</th></tr></thead>\n<tbody>\n<tr><td class="mono">105</td><td>yes</td><td>yes</td><td>yes (102)</td><td>admitted &#x2014; no backward walk: the branch starts at the head</td></tr>\n<tr><td class="mono">104</td><td>yes</td><td>yes</td><td>yes (101)</td><td>admitted</td></tr>\n<tr><td class="mono">103</td><td>yes</td><td>yes</td><td>yes (100)</td><td>admitted &#x2014; the deepest switch; its first replayed block drops #100, the horizon root</td></tr>\n<tr><td class="mono">102</td><td>yes</td><td><b>no</b></td><td><b>no</b> (99 is released)</td><td>refused, nothing changes &#x2014; in practice it never gets here: intake refuses its first block (<code>S_new = 103 &#x2264; S_head &#x2212; H</code>) and the reclamation deletes such a fork</td></tr>\n<tr><td class="mono">101</td><td><b>no</b></td><td><b>no</b></td><td><b>no</b></td><td>refused</td></tr>\n</tbody></table></div>\n<p class="dia-c">With the horizon full, (2) and (3) are the same line: <code>A + 1 &#x2212; W &#x2265; S_tail &#x2212; H</code> is <code>A &#x2265; S_head &#x2212; H</code>. (1) never decides under <code>H &lt; W</code>; it is kept as a real check. The 6.3 completeness-horizon condition is gone (the walk may cross the FR3 pass&#x2019;s seed points).</p>\n\n<div class="strip-h">3. An admitted switch, A = #103 &#x2192; #106&#x2032;</div>\n<div class="strip">\n  <div class="sc z-hor">100</div><div class="sc z-hor">101</div><div class="sc z-win">102</div><div class="sc z-win">103<small>A</small></div>\n  <div class="sc fork undone" data-tip="Backward walk: undone with its exact inverse (undo_active_head) and demoted from Active to Connected - not deleted.">104<small>undone 2nd</small></div>\n  <div class="sc fork undone" data-tip="Backward walk, first step: the head is undone and demoted, not deleted.">105<small>undone 1st</small></div>\n  <div class="sc z-empty"></div><div class="sc z-empty"></div>\n</div>\n<div class="strip forks">\n  <div class="sc z-empty"></div><div class="sc z-empty"></div><div class="sc z-empty"></div><div class="sc z-empty"></div>\n  <div class="sc z-new" data-tip="FR48 is positional: the block at s answers for block s - W. On the original chain #104 dropped #100 (window 100..103 became 101..104), so 104&#x2032; in the same position must preserve #100&#x2019;s essential state too. The binding is judged against #100, which the horizon retained. The tail itself does not move: after the backward walk the chain is 102..103, and 104&#x2032; makes it only 3 long.">104&#x2032;<small>binds #100</small></div>\n  <div class="sc z-new" data-tip="Position 105 answers for #101, the other horizon block; the chain is 102..105, still W long, so the tail does not move.">105&#x2032;<small>binds #101</small></div>\n  <div class="sc z-new" data-tip="Position 106 answers for #102, the tail - and this is the only replayed block that makes the chain longer than W, so the virtual tail advances #102 to #103 (executed at the commit).">106&#x2032;<small>binds #102, tail moves</small></div>\n  <div class="sc z-empty"></div>\n</div>\n<div class="strip-h">After the commit &#x2014; window #103&#x2013;#106&#x2032;, horizon #101&#x2013;#102, bound 104</div>\n<div class="strip">\n  <div class="sc z-rel" data-tip="The deferred advance moved the tail to #103; three blocks then lay below it, so the root #100 was released.">100<small>released</small></div>\n  <div class="sc z-hor">101<small>root</small></div><div class="sc z-hor">102</div>\n  <div class="sc z-win">103<small>tail</small></div>\n  <div class="sc z-win bnd">104&#x2032;</div><div class="sc z-win">105&#x2032;</div><div class="sc z-new">106&#x2032;<small>head</small></div>\n  <div class="sc z-empty"></div>\n</div>\n<div class="strip forks">\n  <div class="sc z-empty"></div><div class="sc z-empty"></div><div class="sc z-empty"></div><div class="sc z-empty"></div>\n  <div class="sc fork gone" data-tip="The old branch now forks at #103 = S_head - H - 1, outside the bound: the commit\'s sweep deletes it whole.">104<small>deleted</small></div>\n  <div class="sc fork gone">105<small>deleted</small></div>\n  <div class="sc z-empty"></div><div class="sc z-empty"></div>\n</div>\n</div>\n\n<ol class="steps">\n  <li><b>Find the common ancestor</b> &#x2014; <code>common_ancestor</code>: walk the new tip&#x2019;s parents down to the first flagged block, #103.</li>\n  <li><b>Gate</b> &#x2014; <code>in_place_switch_allowed</code>: the tail (#102) and the root found by <code>horizon_root()</code> (#100) are passed separately; all three conditions hold for A = 103. A refusal changes nothing.</li>\n  <li><b>Signature pre-pass</b> (unchanged from 6.3): the new branch&#x2019;s creator signatures are checked before anything is mutated.</li>\n  <li><b>Backward walk</b> &#x2014; <code>undo_active_head</code>: #105, then #104, each undone by its exact inverse. Undoing a balance block that seeded a node in the FR3 pass is identity on the values (no completeness horizon any more).</li>\n  <li><b>Replay</b> &#x2014; <code>apply_stored_child</code> with a virtual tail: 104&#x2032;, 105&#x2032;, 106&#x2032; through the full head-extension step. FR48 is positional: the block at <code>s</code> answers for block <code>s &#x2212; W</code> &#x2014; the block the original block at <code>s</code> dropped &#x2014; so 104&#x2032; must preserve #100&#x2019;s essential state exactly as #104 had to. That binding, and every UTXO reference, is judged against the retained block &#x2014; here #100 and #101 in the horizon. The tail itself moves only when the chain exceeds <code>W</code> (at 106&#x2032;); those advances are counted, not executed.</li>\n  <li><b>Commit</b> &#x2014; <code>releases_will_succeed</code> (tail flagged, virtual tail on the new branch), then <code>commit_switch</code>: the deferred advance (tail #102 &#x2192; #103), the horizon release (#100), and the FR58 sweep of everything that crossed the bound, from the old bound 103 up to <code>S_head_new &#x2212; H &#x2212; 1 = 103</code> &#x2014; which deletes the demoted old branch.</li>\n  <li><b>On failure</b> &#x2014; <code>restore_original</code>: undo the replayed blocks, re-apply #104 and #105. Exact evidence (a skipped replay, a forged header) also deletes the offending block with its descendants; a local fault deletes nothing; a second fault while restoring re-enters collecting (DEC-205).</li>\n</ol>',
     "A worked example with <code>W = 4</code> and <code>H = 2</code>. Hover a block for what the walk does to it. The "
     "point of Story 6.14 here: the blocks a deep switch drops or references (#100, #101) are now retained, so a chain "
     "whose tail has advanced can switch again, and nothing below the root is ever trusted."),
    ("d-pass", "One block of the FR3 pass after Story 6.14",
     """flowchart TD
  L["forward loop: block marked i, sequence s"] --&gt; Q["dropped = marked i + W"]
  Q --&gt;|"i + W beyond the segment"| PW["pre-window trust: no binding"]
  Q --&gt;|"in the segment"| CL["classify_tail_drop on the pass state"]
  CL --&gt;|"empty slot"| MB["MissingBlock - local, nothing deleted"]
  CL --&gt; TB["tail_drop_binding against the block"]
  TB --&gt;|Invalid| EV["Invalid TailDropUnpreserved - FR5 deletes the offender"]
  TB --&gt;|"preserved or none due"| D["validate_and_derive_block"]
  PW --&gt; D
  D --&gt; VS["vote checks only for vote-seeded nodes"]
  D --&gt; BS["balance entry at s &gt;= a + H: seed the vote, not compare it"]""",
     "The binding is evaluated before the per-block step, which clears the bits the block spends and moves seed pointers, "
     "so the classification sees the pre-state a head extension would see. Vote-seeded means: a complete projection, a node "
     "registered inside the segment, or a seed source at or after <code>a + H</code>."),
]

API_ROWS = [
    ("<code>BuildLimits::max_blocks</code>", "pub u16 field", "added pub",
     "The caller&#x2019;s block-storage capacity, for check 16 (<code>W + 2&#xB7;H &#x2264; max_blocks</code>).",
     "configuration lib.rs"),
    ("<code>ActiveConfig::verification_horizon</code>", "fn(&amp;self) -&gt; u16", "added pub",
     "Resolves ID 30; its relations to <code>W</code> and storage are upheld at acceptance.", "configuration lib.rs"),
    ("<code>parameter::VERIFICATION_HORIZON</code>", "pub const u8 = 30", "added pub",
     "u16, literal-only, default 50; next free identifier 31.", "configuration lib.rs"),
    ("<code>config_encoder::NAMES</code>", "[(&amp;str, u8); 30]", "modified pub",
     "Gains <code>verification_horizon</code>; <code>REFERENCE_BUILD_LIMITS.max_blocks = 600</code>.", "config-encoder lib.rs"),
    ("<code>Blockchain::BUILD_LIMITS</code>", "pub const BuildLimits", "modified pub",
     "Now states <code>max_blocks: MAX_BLOCKS</code>, with a compile-time <code>u16</code> fit assertion.", "blockchain api.rs"),
    ("<code>verification_horizon</code>", "fn(&amp;self) -&gt; Option&lt;u32&gt;", "added crate",
     "Reads <code>H</code> from the held configuration; replaces the fixed-50 seam.", "blockchain api.rs"),
    ("<code>reclaim_out_of_bound</code>, <code>delete_forks_at</code>, <code>horizon_root</code>, "
     "<code>release_beyond_horizon</code>, <code>vote_seeded</code>", "private fns", "added private",
     "The reclamation, the root walk, the horizon release, the vote-seeded predicate.", "blockchain api.rs"),
    ("<code>reclaim_stale_fragments</code>, <code>complete_from_sequence</code>, <code>Projection::last_floor_seed</code>",
     "private fn / fields", "removed private", "Replaced by the reclamation; the completeness horizon is withdrawn.",
     "blockchain api.rs"),
    ("<code>ValidationReason::TailDropUnpreserved</code>", "enum variant", "added crate",
     "A skipped FR48 replay found by the FR3 pass.", "blockchain api.rs"),
    ("<code>WindowVerdict::BelowBound</code>", "enum variant (replaces <code>BelowTail</code>)", "modified crate",
     "<code>snake_chain_window_verdict(s_new, s_head, w, h)</code>.", "blockchain intake.rs"),
    ("<code>switch_admitted</code>", "fn(ancestor, tail, root, head, w, h) -&gt; bool", "modified crate",
     "Gains <code>tail</code>; loses <code>complete_from</code>.", "blockchain reconciliation.rs"),
    ("<code>snake_chain::BELOW_TAIL_RETENTION</code>", "pub(crate) const", "removed crate",
     "<code>R = H</code> is chain configuration and cannot be a constant.", "blockchain snake_chain.rs"),
]

AC_ROWS = [
    ("AC1", "Configuration ID 30, <code>BuildLimits::max_blocks</code>, check 14 (<code>H &#x2265; 1</code>), check 15 "
     "(<code>H &lt; W</code>), check 16 (<code>W + 2&#xB7;H &#x2264; max_blocks</code>) on declared-or-default values, the "
     "accessor, the encoder.",
     "<code>check_bound</code>, <code>check_window_horizon</code>, <code>accept_content</code> pass 3, registry, "
     "<code>PER_BUILD_LIMITED_IDS</code>, <code>verification_horizon</code>, encoder <code>NAMES</code>",
     "<code>verification_horizon_is_bounded_by_the_window_and_the_block_storage</code>, the <code>W = 1</code> rejection in "
     "<code>active_chain_length_is_bounded_by_the_compile_time_capacity</code>, <code>names_match_the_registry</code>"),
    ("AC2", "The blockchain states <code>MAX_BLOCKS</code> and reads the configured <code>H</code>; a missing <code>H</code> "
     "means no switch.", "<code>BUILD_LIMITS</code>, <code>verification_horizon</code>, <code>in_place_switch_allowed</code>",
     "<code>the_configured_horizon_reaches_the_bound</code>"),
    ("AC3", "The tail advance keeps the dropped block in the horizon; the root is released past <code>H</code> and its child "
     "unlinked; no fork deletion at the window drop.",
     "<code>advance_snake_chain_tail</code>, <code>release_beyond_horizon</code>, <code>horizon_root</code>",
     "<code>the_horizon_holds_only_the_active_path</code>, <code>a_horizon_block_keeps_its_available_utxo_bits</code>, rebased "
     "9.1 window tests"),
    ("AC4", "A matured node switches again: the gate takes the root, the tail check stays real; the commit runs the "
     "horizon releases; no completeness horizon.",
     "<code>in_place_switch_allowed</code>, <code>switch_admitted</code>, <code>releases_will_succeed</code>, "
     "<code>commit_switch</code>; <code>complete_from_sequence</code> removed",
     "<code>a_switch_undoes_seed_points_as_identity</code>, <code>fr23_replay_binds_against_the_horizon</code>, "
     "<code>side_reference_into_the_horizon_is_resolved</code>, <code>reconciliation</code> unit test"),
    ("AC5", "FR58 reclamation below <code>S_head &#x2212; H</code> at the head extension, the switch commit and Ready entry; "
     "the intake discard <code>S_new &#x2264; S_head &#x2212; H</code>.",
     "<code>reclaim_out_of_bound</code>, <code>delete_forks_at</code>, <code>snake_chain_window_verdict</code>",
     "<code>ready_intake_refuses_blocks_outside_the_switch_bound</code>, <code>ready_entry_reclaims_a_deep_fork</code>, "
     "<code>snake_extension_reclaims_fragments_that_can_never_connect</code>, "
     "<code>a_young_chain_reclaims_a_fragment_below_its_tail</code>, the commit sweep in "
     "<code>a_switch_undoes_seed_points_as_identity</code>"),
    ("AC6", "Ready entry keeps <code>W + H</code>; a restart rebuilds it.", "<code>establish_snake_chain_window</code>",
     "<code>snake_ready_entry_on_exactly_w_plus_h_releases_nothing</code>, the restart half of "
     "<code>the_horizon_holds_only_the_active_path</code>"),
    ("AC7", "FR2: a window-anchored segment qualifies only at <code>W + H</code>.", "<code>evaluate_stopping_condition</code>",
     "rebased <code>fr2_*</code> length tests"),
    ("AC8", "FR3: a window-anchored candidate&#x2019;s vote is seeded at or after <code>a + H</code>; vote checks gated on "
     "vote-seeded.", "<code>Projection</code>, <code>vote_seeded</code>, <code>derive_block</code>",
     "<code>fr3_pass_seeds_a_window_anchored_vote_at_a_plus_h</code>"),
    ("AC9", "The FR3 pass evaluates every FR48 binding whose dropped block lies in the segment.",
     "<code>run_processing_pass</code>, <code>TailDropUnpreserved</code>",
     "<code>fr3_pass_evaluates_the_binding_inside_the_segment</code>"),
    ("AC10", "Admissibility unchanged with the horizon retained.", "<code>is_admissible</code> doc only",
     "rebased <code>fr22_admissibility_follows_the_w4_window</code>"),
    ("AC11", "Replay determinism across horizon releases, a switch and a <code>W + H</code> join.", "&#x2014;",
     "<code>horizon_switch_and_release_are_replay_deterministic</code>"),
    ("AC12", "The test list, nine negative checks, the fixture rebase.", "&#x2014;",
     "see Tests; mutations M1&#x2013;M9 each fail a test; the horizon UTXO-reference case is deferred to Story 9.5"),
]

FINDINGS = [
    ("decision 1a", "info", "decided", "Checks 15 and 16 name the horizon even when the content omits it",
     "A content declaring only <code>W &#x2264; 50</code> is refused with <code>BoundViolation(30)</code>, through the default "
     "<code>H = 50</code>.", "Kept as specified: the actionable fix is to declare <code>H</code>."),
    ("decision 2a", "warn", "decided", "The no-completeness-horizon ground truth was weaker than the AC asked",
     "The switched joiner was compared with a direct join on two nodes&#x2019; balances and votes only.",
     "Strengthened: every node&#x2019;s balances, votes, keys, seeded flags, seed sources by hash, watermark and UTXO bits, "
     "plus a forged twin refused by the replay; AC12.4 reworded (direct join, not a genesis validator)."),
    ("decision 3a", "info", "deferred", "A UTXO reference into the horizon, restored by a failed switch, is untested",
     "Needs a matured chain whose horizon block holds an output spent by an undone block.",
     "Deferred to Story 9.5 (its carry-forward fixtures); the resolution path is shared with window references."),
    ("patch", "risk", "fixed", "Young genesis chain no longer reclaimed a dead fragment",
     "With <code>S_head + 1 &lt; H</code> the bound lies below #0 and the early return skipped the fragment pass; a fragment "
     "missing a parent at #0 (a second genesis) stayed &#x2014; a regression against Story 9.1.",
     "Limit <code>max(S_head + 1 &#x2212; H, S_tail + 1)</code>, early return dropped; "
     "<code>a_young_chain_reclaims_a_fragment_below_its_tail</code>."),
    ("patch", "warn", "fixed", "Test gaps (six findings)",
     "No test for the commit and Ready-entry sweeps, the configured-<code>H</code> wiring, the FR5 outcome through the "
     "acquisition, the restart against a fresh node, the horizon UTXO bits; the non-identity-undo mutation was not run.",
     "All added; the ninth mutation fails the identity-undo test."),
    ("patch", "info", "fixed", "Intake: <code>s_new &lt; s_tail</code> was never decisive",
     "Young chains have <code>S_tail = 0</code>, matured ones <code>S_tail &#x2264; S_head &#x2212; H</code>.",
     "Dropped; <code>snake_chain_window_verdict</code> no longer takes the tail."),
    ("patch", "info", "fixed", "Small corrections (five findings)",
     "<code>Projection::COMPLETE.first_segment_registration</code> was not the <code>u32::MAX</code> sentinel; a typo and an "
     "understated <code>W &#x2265; 1</code> comment in the configuration; stale docs (<code>NotAdmitted</code>, "
     "<code>restore_original</code>, the Tier 2 &#x201C;within <code>W</code>&#x201D;); story and epics text.",
     "Applied in <code>eb02021</code> / <code>2630d96</code> and the story file."),
    ("dismissed", "info", "dismissed", "&#x201C;The horizon release frees an unchecked root&#x201D;",
     "The release deletes the root without scanning for forks.",
     "Invariant verified on every path by the Edge Case Hunter. Seven more dismissed: extension ordering, "
     "<code>tail_successor</code> filtering, the vote-seed pointer, fixtures declaring only <code>W</code>, "
     "<code>classify_tail_drop</code> error mapping, the &#x201C;quadratic&#x201D; trim, the ID 5 literal assertion."),
]

API = "src/api.rs"
CL = "src/lib.rs"

CARDS = [
    # ---- moonblokz-configuration ------------------------------------------------
    dict(id="c-limits", repo="cfg", file=CL, kind="modified", title="<code>BuildLimits</code> gains <code>max_blocks</code>",
         segs=[dict(new=dict(start="pub struct BuildLimits {"), old=dict(start="pub struct BuildLimits {"), keep_docs=True),
               dict(new=dict(start="/// `max_blocks` needs no relation here", end="/// const _: () = assert!(limits_are_expressible(LIMITS));"),
                    old=dict(start="/// Assert it where the capacities are stated", end="/// const _: () = assert!(limits_are_expressible(LIMITS));"),
                    keep_docs=True, pre="limits_are_expressible doc and doctest")],
         tags=[("add", "block-storage capacity", "AC1, DEC-160"), ("fr", "per-build bounds", "spec 6")],
         what="A third caller-stated capacity; <code>limits_are_expressible</code> gets no new conjunct, only a doc line and "
              "<code>max_blocks: 600</code> in the doctest.",
         why="Check 16 measures the chain against the node&#x2019;s own block table, which this crate cannot see; a "
             "<code>u16</code> capacity can never exceed what two <code>u16</code> parameters can frame, so a violation is "
             "always expressible.",
         tips={"    pub max_blocks: u16,": "The caller's MAX_BLOCKS: W + 2*H must fit (check 16)."}),
    dict(id="c-param", repo="cfg", file=CL, kind="added", title="ID 30 <code>verification_horizon</code> in the registry",
         segs=[dict(new=dict(start="    /// Fuel budget of one program evaluation.", end="    pub const VERIFICATION_HORIZON: u8 = 30;"),
                    old=dict(start="    /// Fuel budget of one program evaluation.", end="    pub const VM_FUEL_LIMIT: u8 = 29;")),
               dict(new=dict(start="/// The registry, in identifier order.", end="    spec_of(parameter::INTER_BLOCK_INTERVAL_MS, 4, true, 60_000),"),
                    old=dict(start="/// The registry, in identifier order.", end="    spec_of(parameter::INTER_BLOCK_INTERVAL_MS, 4, true, 60_000),"),
                    pre="REGISTRY"),
               dict(new=dict(start="    spec_of(parameter::VM_FUEL_LIMIT, 4, false, 20_000),", end="];"),
                    old=dict(start="    spec_of(parameter::VM_FUEL_LIMIT, 4, false, 20_000),", end="];"))],
         keep_docs=True, tags=[("add", "verification horizon H", "AC1, DEC-160"), ("fr", "switch bound", "FR58")],
         what="<code>u16</code>, literal-only, default 50; the registry grows to 30 entries.",
         why="<code>H</code> is chain configuration (DEC-160): every node must resolve the same horizon, and a per-build bound "
             "on it forces the literal-only form.",
         tips={"    spec_of(parameter::VERIFICATION_HORIZON, 2, false, 50),": "2 bytes, no program, default 50."}),
    dict(id="c-lists", repo="cfg", file=CL, kind="modified", title="<code>PER_BUILD_LIMITED_IDS</code> and its assertions",
         segs=[dict(new=dict(start="const PER_BUILD_LIMITED_IDS", end="};"), old=dict(start="const PER_BUILD_LIMITED_IDS", end="};")),
               dict(new=dict(start="        // Literal-only, for the reason `PER_BUILD_LIMITED_IDS` gives.", end="        index += 1;"),
                    old=dict(start="        // Literal-only, for the reason `PER_BUILD_LIMITED_IDS` gives.", end="        index += 1;"),
                    pre="CALLER_LIMITED_IDS assertion")],
         tags=[("mod", "literal-only rule", "spec 4.5 rule 4")],
         what="ID 30 joins the per-build-limited list; the &#x201C;literal default equals fallback&#x201D; assertion moves into "
              "that list&#x2019;s loop so it covers ID 30, which is not caller-limited.",
         why="Acceptance measures an absent <code>H</code> by its fallback; the assertion guarantees that is the value resolution "
             "returns.",
         tips={"    parameter::VERIFICATION_HORIZON,": "Bounded by W and by the caller's storage: literal-only.",
               "            DefaultValue::Literal(value) => assert!(*value == spec.fallback),": "Now checked for ID 30 too."}),
    dict(id="c-bound", repo="cfg", file=CL, kind="modified", title="<code>check_bound</code> &#x2014; check 14",
         new=dict(start="        parameter::BLOCK_FILL_THRESHOLD_PERCENT => declared <= 100,", end="        parameter::VERIFICATION_HORIZON => declared >= 1,"),
         old=dict(start="        parameter::BLOCK_FILL_THRESHOLD_PERCENT => declared <= 100,", end="        parameter::ACTIVE_CHAIN_LENGTH => declared >= 1,"),
         tags=[("add", "H at least 1", "AC1, spec 6 check 14")],
         what="A universal floor <code>H &#x2265; 1</code>, so it sits with the other universal bounds and the resolution guard "
              "covers it too.",
         why="At zero no switch is admitted at all, not even to a sibling of the head.",
         tips={"        parameter::VERIFICATION_HORIZON => declared >= 1,": "Check 14; also reachable from the resolution guard."}),
    dict(id="c-accept", repo="cfg", file=CL, kind="modified", title="<code>accept_content</code> &#x2014; record <code>W</code>, <code>H</code>; pass 3",
         segs=[dict(new=dict(start="    let mut tx_fee_min = None;", end="    let mut caller_limited_declared = 0u8;"),
                    old=dict(start="    let mut tx_fee_min = None;", end="    let mut caller_limited_declared = 0u8;")),
               dict(new=dict(after="        check_build_limit(spec.id, declared, limits)?;", start="        match spec.id {", end="            _ => {}"),
                    old=dict(after="        check_build_limit(spec.id, declared, limits)?;", start="        match spec.id {", end="            _ => {}")),
               dict(new=dict(start="    // Pass 3", end="    if declared_or_default(tx_fee_min, parameter::TX_FEE_PER_BYTE_MIN)"),
                    old=dict(start="    // Pass 3", end="    if declared_or_default(tx_fee_min, parameter::TX_FEE_PER_BYTE_MIN)"))],
         tags=[("mod", "declared-or-default", "AC1"), ("fr", "acceptance-only", "spec 6")],
         what="Pass 2 records the declared window and horizon as it records the fee pair; pass 3 hands the declared-or-default "
              "values to <code>check_window_horizon</code> before the fee diagnostic.",
         why="Unlike the fee range this is a guarantee, not a diagnostic: both parameters are literal-only, so these are the "
             "values the chain resolves.",
         tips={"    check_window_horizon(": "Checks 15 and 16, acceptance-only.",
               "            parameter::ACTIVE_CHAIN_LENGTH => window = Some(declared),": "Recorded for pass 3.",
               "            parameter::VERIFICATION_HORIZON => horizon = Some(declared),": "Recorded for pass 3."}),
    dict(id="c-cwh", repo="cfg", file=CL, kind="added", title="<code>check_window_horizon</code> &#x2014; checks 15 and 16",
         new=dict(start="/// §6 checks 15 and 16, on the resolved window"), keep_docs=True,
         tags=[("add", "H below W", "AC1, D2, DEC-207"), ("add", "W + 2H fits storage", "AC1, check 16")],
         what="<code>h &lt; w</code> and <code>w + 2&#xB7;h &#x2264; max_blocks</code>, else <code>BoundViolation(30)</code>.",
         why="It takes <code>BuildLimits</code>, so the resolution guard cannot reach it: a per-build bound is never enforced by "
             "fallback (spec &#xA7;6 safety rule).",
         tips={"    if h < w && w + 2 * h <= limits.max_blocks as u64 {": "u64 arithmetic: no overflow from two u16 values.",
               "            parameter::VERIFICATION_HORIZON,": "Decision 1a: the horizon is named even when only W was declared."}),
    dict(id="c-accessor", repo="cfg", file=CL, kind="added", title="<code>ActiveConfig::verification_horizon</code>",
         new=dict(start="    /// FR58 verification horizon `H`."), keep_docs=True,
         tags=[("add", "accessor", "AC1")],
         what="Resolves ID 30 as a <code>u16</code>.",
         why="The blockchain&#x2019;s only way to read <code>H</code>; it is read where needed, never cached (FR56)."),
    # ---- config-encoder ----------------------------------------------------------
    dict(id="e-names", repo="cfg", file="tools/config-encoder/src/lib.rs", kind="modified", title="Encoder: reference capacity and <code>NAMES</code>",
         segs=[dict(new=dict(start="const REFERENCE_BUILD_LIMITS: BuildLimits = BuildLimits {", end="};"),
                    old=dict(start="const REFERENCE_BUILD_LIMITS: BuildLimits = BuildLimits {", end="};")),
               dict(new=dict(start="pub const NAMES", end="    ("), old=dict(start="pub const NAMES", end="    ("), pre="NAMES"),
               dict(new=dict(start='    ("vm_fuel_limit", parameter::VM_FUEL_LIMIT),', end="];"),
                    old=dict(start='    ("vm_fuel_limit", parameter::VM_FUEL_LIMIT),', end="];"))],
         tags=[("mod", "reference build 600 blocks", "AC1")],
         what="The founder tool encodes for 600 blocks of storage and knows the name <code>verification_horizon</code>.",
         why="&#x201C;Whatever this tool accepts, the network accepts&#x201D; holds for the reference build; the default "
             "<code>W + 2&#xB7;H = 600</code> fills it exactly.",
         tips={"    max_blocks: 600,": "The reference firmware's MAX_BLOCKS."}),
    # ---- moonblokz-blockchain: api.rs -----------------------------------------------
    dict(id="a-limits", repo="bc", file=API, kind="modified", title="<code>BUILD_LIMITS</code> states <code>MAX_BLOCKS</code>",
         new=dict(start="    /// This build's capacities, stated for the configuration module", end="    };"),
         old=dict(start="    /// This build's capacities, stated for the configuration module", end="    };"),
         keep_docs=True, squeeze=True, tags=[("add", "block-storage capacity", "AC2")],
         what="<code>max_blocks: MAX_BLOCKS as u16</code> behind a compile-time fit assertion.",
         why="Check 16 now refuses a chain whose window, horizon and one competing branch cannot fit this node&#x2019;s table.",
         tips={"                MAX_BLOCKS <= u16::MAX as usize,": "Compile-time: the capacity must fit the module's u16."}),
    dict(id="a-verif", repo="bc", file=API, kind="added", title="<code>verification_horizon</code> replaces the fixed seam",
         segs=[dict(new=dict(start="    /// FR58's verification horizon `H` (DEC-160) the held configuration")),
               dict(new=None, old=dict(start="    /// FR58's `H` (DEC-160, DEC-166): the registry default until Story 6.14"),
                    pre="removed Story 6.3 seam")],
         keep_docs=True, tags=[("add", "configured H", "AC2, DEC-160"), ("fr", "read where needed", "FR56")],
         what="<code>H</code> from the held configuration &#x2014; tentative in the FR3 pass, durable in Ready &#x2014; or "
              "<code>None</code> with no configuration; the Story 6.3 seam that returned 50 is gone.",
         why="Every user (the gate, the reclamation, the release, FR2, the pass, intake) reads the chain&#x2019;s own value; a "
             "missing <code>H</code> means no switch.",
         tips={"    fn verification_horizon(&self) -> u32 {": "The 6.3 seam: always 50.",
               "            .map(|config| u32::from(config.verification_horizon()))": "Never cached."}),
    dict(id="a-advance", repo="bc", file=API, kind="modified", title="<code>advance_snake_chain_tail</code> &#x2014; only the window moves",
         new=dict(start="    /// FR48 window advance (Story 9.1 AC5; Story 6.14 AC3)"),
         old=dict(start="    /// FR48 window-advance / tail-release step (AC5)"),
         tags=[("mod", "horizon retention", "AC3, D1, DEC-206"), ("fr", "window advance", "FR48")],
         what="The tail moves to its flagged child and the release step follows. The old body &#x2014; fork deletion at the "
              "dropped block, the free, the unlink, the tail-keyed fragment pass &#x2014; leaves; the release part moves to "
              "<code>release_beyond_horizon</code>.",
         why="The dropped block becomes a horizon block that the replay of a switch resolves against. Its precondition changes "
             "from &#x201C;the tail is the root&#x201D; to &#x201C;the tail is flagged and not the head&#x201D;.",
         tips={"            || !self": "Runtime check: a tail off the active path would move the window onto a branch.",
               "        let Some(new_tail) = self.tail_successor(dropped) else {": "The unique flagged child (the same search as before).",
               "        self.release_beyond_horizon();": "Frees only what lies more than H below the new tail.",
               "        self.reclaim_stale_fragments(s_tail);": "Replaced by reclaim_out_of_bound at the caller.",
               "                self.delete_subtree_with_followup(idx);": "The window-drop fork deletion (DEC-125), removed."}),
    dict(id="a-release", repo="bc", file=API, kind="added", title="<code>release_beyond_horizon</code>",
         new=dict(start="    /// The FR58 horizon release (D1, DEC-206)"), keep_docs=True,
         tags=[("add", "horizon release", "AC3, D1, DEC-206"), ("fr", "switch bound", "FR58")],
         what="While <code>S_tail &#x2212; S_root &gt; H</code>: clear the root&#x2019;s flag, free its slot, release the seed "
              "pointers naming it, drop a tentative provenance naming it, unlink its flagged child.",
         why="This is Story 9.1&#x2019;s release, applied to the block leaving the horizon instead of the window; without a "
             "configuration <code>H</code> counts as 0.",
         scrutiny=("risk", "no fork is deleted before <code>BlockTable::delete(root)</code>. A non-flagged child would be left "
                   "naming a freed slot. This relies on the reclamation invariant: every branch forked at or below "
                   "<code>S_head &#x2212; H &#x2212; 1</code> is gone before its fork point can reach the root. Note that at a "
                   "head extension and at a switch commit the release runs <i>before</i> that call&#x2019;s sweep; it is safe "
                   "because under <code>H &lt; W</code> a released root lies at least <code>W &#x2212; H</code> blocks below a "
                   "bound an earlier sweep already passed."),
         tips={"            if tail_seq.saturating_sub(root_seq) <= h {": "Keep at most H blocks below the tail.",
               "            self.blocks.delete(root);": "Lazy free: no fork scan here (DEC-208 invariant).",
               "            self.node_info.release_seed_source(root);": "SEED_SOURCE_RELEASED now means 'left the horizon'.",
               "            self.blocks.set_parent_ref(successor, NONE_REF);": "The successor becomes the new root."}),
    dict(id="a-root", repo="bc", file=API, kind="added", title="<code>horizon_root</code>",
         new=dict(start="    /// The lowest retained active-chain block, below the tail by at most `H`"), keep_docs=True,
         tags=[("add", "root by walk, 0 B", "D1, DEC-206")],
         what="Walks <code>parent_ref</code> down from the tail to the block with none.",
         why="No index names the root, so nothing can name a freed root slot and no reset site needs clearing; at most "
             "<code>H + 1</code> steps in practice.",
         tips={"                Some(entry) if entry.parent_ref() != NONE_REF => root = entry.parent_ref(),": "RAM only, bounded by MAX_BLOCKS."}),
    dict(id="a-establish", repo="bc", file=API, kind="modified", title="<code>establish_snake_chain_window</code> &#x2014; reclaim, then trim",
         new=dict(start="    fn establish_snake_chain_window(&mut self) {"),
         old=dict(start="    fn establish_snake_chain_window(&mut self) {"),
         tags=[("mod", "Ready entry keeps W + H", "AC6"), ("mod", "reclamation at Ready entry", "AC5, DEC-208")],
         what="After the cache recompute, the full reclamation from the root replaces the early fragment pass; the trim then "
              "advances the tail to <code>W</code>, and each advance releases only what lies beyond <code>H</code>.",
         why="A <code>W + H</code> join releases nothing; a longer segment (a restart) keeps exactly <code>W + H</code>. Its "
             "doc is rewritten (shown under <a href=\"#a-left\">Remaining doc and comment updates</a>): the FR3 pass now "
             "evaluates the bindings, so Ratified Decision 4 of Story 9.1 (&#x201C;the binding governs extensions, not "
             "adoption&#x201D;) gives way to DEC-204.",
         tips={"            self.reclaim_out_of_bound(root_seq);": "Before the trim: the releases then meet only the active path.",
               "            self.reclaim_stale_fragments(root_seq);": "The DEC-126 pass, replaced."}),
    dict(id="a-promote-ext", repo="bc", file=API, kind="modified", title="<code>promote_head_extension</code> &#x2014; the per-extension sweep",
         new=dict(start="    fn promote_head_extension("), old=dict(start="    fn promote_head_extension("),
         tags=[("mod", "reclamation per extension", "AC5, D3, DEC-208")],
         what="After the extension and its tail advance, <code>reclaim_out_of_bound(S_head &#x2212; H &#x2212; 1)</code>.",
         why="Exactly one active block leaves the bound per extension; its non-flagged children are deleted, then the fragment "
             "pass. Also before maturity: the bound is measured against the node&#x2019;s own head.",
         tips={"            self.reclaim_out_of_bound(entry.sequence().saturating_sub(h + 1));": "from = S_head - H - 1; before H+1 blocks nothing crosses."}),
    dict(id="a-reclaim", repo="bc", file=API, kind="modified", title="<code>reclaim_out_of_bound</code> (replaces <code>reclaim_stale_fragments</code>)",
         new=dict(start="    /// FR58 reclamation (DEC-159, DEC-208)"),
         old=dict(start="    /// FR58 stale-fragment reclamation (DEC-126)"),
         tags=[("add", "fork sweep below S_head - H", "AC5, D3, DEC-208"), ("mod", "fragment criterion", "DEC-161 tightened"),
               ("fr", "switch bound", "FR58")],
         what="(1) Walks the active chain down from <code>S_head &#x2212; H &#x2212; 1</code> to <code>from</code> and deletes the "
              "forks at each block; (2) deletes every Stored fragment whose lowest block <code>t</code> satisfies "
              "<code>t &#x2264; max(S_head + 1 &#x2212; H, S_tail + 1)</code>.",
         why="Nothing diverging at or below <code>S_head &#x2212; H</code> can ever become active; deleting it frees the storage "
             "check 16 reserves for one competing branch and stops refused switch attempts on deep forks.",
         scrutiny=("warn", "the young-chain term of the fragment limit (the review&#x2019;s one real regression): before "
                   "<code>S_head + 1 &#x2265; H</code> the bound lies below #0 and only <code>S_tail + 1</code> (= 1) reclaims a "
                   "fragment missing a parent at #0. On a matured chain the first term dominates. Also confirm "
                   "<code>ancestor_at</code> and the <code>from &lt;= top</code> guard cover the three <code>from</code> values."),
         tips={"        if let Some(top) = head.checked_sub(h + 1)": "S_head - H - 1, the highest block outside the bound.",
               "            && from <= top": "Nothing new crossed since the previous sweep.",
               "                self.delete_forks_at(cur);": "Walks down by parent_ref; no storage read.",
               "            .max(tail.saturating_add(1));": "Review patch: the young-chain case (Story 9.1's criterion).",
               "                .is_some_and(|entry| entry.sequence() <= limit)": "t - 1 <= S_head - H (DEC-161 tightened by one)."}),
    dict(id="a-delforks", repo="bc", file=API, kind="added", title="<code>delete_forks_at</code>",
         new=dict(start="    /// Deletes, whole, every branch forked at the active block `block`"), keep_docs=True,
         tags=[("add", "fork deletion", "AC5")],
         what="Deletes the subtree of every non-flagged child of one active block.",
         why="The DEC-125 child scan, moved from the dropped tail to the block that crosses the bound.",
         tips={"                .is_some_and(|child| child.parent_ref() == block && !child.is_on_active_chain())": "Every child that is not the active successor."}),
    dict(id="a-inplace", repo="bc", file=API, kind="modified", title="<code>in_place_switch_allowed</code> &#x2014; tail and root",
         new=dict(start="    fn in_place_switch_allowed(&self, ancestor: u32) -> bool {"),
         old=dict(start="    fn in_place_switch_allowed(&self, ancestor: u32) -> bool {"),
         tags=[("mod", "gate on the horizon root", "AC4, DEC-204"), ("fr", "switch bound", "FR58")],
         what="Reads the tail, the horizon root (a walk), the head, <code>W</code> and <code>H</code>; a missing <code>H</code> "
              "means no switch. The completeness horizon argument is gone.",
         why="Passing the tail as <code>root</code> (the 6.3 behaviour while no horizon existed) would refuse every switch on a "
             "matured chain whose replay drops a block below the tail.",
         scrutiny=("warn", "tail versus root: the tail feeds <code>ancestor &#x2265; tail</code> (the kept real check), the root "
                   "feeds the retention conjunct. Swapping them (negative check M2) must fail the tests."),
         tips={"            self.blocks.get(self.horizon_root()),": "The root: lowest retained active block.",
               "            tail.sequence(),": "For the kept real check A >= S_tail.",
               "            self.complete_from_sequence,": "The completeness horizon, withdrawn (DEC-211)."}),
    dict(id="a-releases", repo="bc", file=API, kind="modified", title="<code>releases_will_succeed</code>",
         new=dict(start="    /// Whether the commit's deferred"), old=dict(start="    /// Whether the commit's deferred"),
         keep_docs=True, tags=[("mod", "flagged tail", "AC4")],
         what="The physical tail need only be flagged, no longer the root.",
         why="Once the tail is linked to a horizon block, &#x201C;tail is root&#x201D; is always false, so every switch that "
             "advances the window would have restored.",
         tips={"            .is_some_and(|entry| entry.is_on_active_chain());": "Was: flagged and parent_ref == NONE_REF."}),
    dict(id="a-commit", repo="bc", file=API, kind="modified", title="<code>commit_switch</code> &#x2014; the commit sweep",
         segs=[dict(new=dict(start="    /// AC5 — the commit, after which nothing fails", end="    fn commit_switch(", extra=-1),
                    old=dict(start="    /// AC5 — the commit, after which nothing fails", end="    fn commit_switch(", extra=-1),
                    keep_docs=True),
               dict(new=dict(start="    fn commit_switch("), old=dict(start="    fn commit_switch("))],
         tags=[("mod", "reclamation at the commit", "AC5, DEC-208")],
         what="Reads the old head&#x2019;s sequence first, then, after the deferred advances (with their horizon releases), "
              "reclaims from <code>S_head_old &#x2212; H</code>.",
         why="Every block between the old bound and the new one crossed it with this switch, including the demoted branch once "
             "its common ancestor did.",
         scrutiny=("warn", "the sweep range <code>[S_head_old &#x2212; H, S_head_new &#x2212; H &#x2212; 1]</code> (corrected at "
                   "review): <code>S_head_old &#x2212; H &#x2212; 1</code> was swept by the old head&#x2019;s last extension; "
                   "the old head&#x2019;s sequence is read before anything is deleted; a shorter new head sweeps no forks, "
                   "which is right because the demoted branch is then still inside the bound."),
         tips={"        let old_head_seq = self.blocks.get(old_head).map(|entry| entry.sequence());": "Read before any release or deletion.",
               "            self.reclaim_out_of_bound(seq.saturating_sub(h));": "from = S_head_old - H."}),
    dict(id="a-stop", repo="bc", file=API, kind="modified", title="<code>evaluate_stopping_condition</code> &#x2014; <code>W + H</code>",
         segs=[dict(new=dict(start="    /// **active-length-satisfying** (segment length", end="    /// declares, never the build's capacity `SNAKE_CHAIN_LENGTH_MAX`, which would make the"),
                    old=dict(start="    /// **active-length-satisfying** (segment length", end="    /// `W` is the window the held configuration — tentative or durable — declares,"),
                    keep_docs=True),
               dict(new=dict(start="    pub(crate) fn evaluate_stopping_condition(&self) -> Option<u32> {"),
                    old=dict(start="    pub(crate) fn evaluate_stopping_condition(&self) -> Option<u32> {"))],
         squeeze=True, tags=[("mod", "W + H readiness", "AC7, DEC-177"), ("fr", "stopping condition", "FR2")],
         what="A segment that is not genesis-anchored qualifies at <code>W + H</code>, both from the held configuration.",
         why="A joining node then holds the horizon below its tail from its first Ready moment, so the whole switch bound is "
             "evaluable; genesis-anchored segments are unchanged.",
         tips={"            .zip(self.verification_horizon())": "Both values or neither: no configuration, no length condition.",
               "            let active_length = required.is_some_and(|len| segment_len >= len);": "Was segment_len >= W."}),
    dict(id="a-pass", repo="bc", file=API, kind="modified", title="<code>run_processing_pass</code> &#x2014; the binding, the vote seed, no <code>C</code>",
         segs=[dict(new=dict(start="    /// reuses the same primitive; ready state has no full-reconstruction path", end="    /// establish."),
                    old=dict(start="    /// reuses the same primitive; ready state has no full-reconstruction path", end="    /// establish and the completeness horizon `C` (Story 6.3 D2, DEC-167)."),
                    keep_docs=True),
               dict(new=dict(start="    pub(crate) fn run_processing_pass(", end="    ) -> Result<u64, ProcessingError> {"),
                    old=dict(start="    pub(crate) fn run_processing_pass(", end="    ) -> Result<(u64, u32), ProcessingError> {")),
               dict(new=dict(start="        let mut projection = Projection {", end="        };"),
                    old=dict(start="        let mut projection = Projection {", end="        };"), pre="projection init"),
               dict(new=dict(start="        let mut window_value = 0u64;", end="            let this_hash = view.hash();"),
                    old=dict(start="        let mut window_value = 0u64;", end="            let this_hash = view.hash();"),
                    pre="forward loop"),
               dict(new=dict(start="                self.blocks.clear_available_utxo(*slot);", end="    }"),
                    old=dict(start="                self.blocks.clear_available_utxo(*slot);", end="    }"), pre="end of the pass")],
         squeeze=True, tags=[("add", "binding in the pass", "AC9, DEC-204"), ("add", "vote seed from a + H", "AC8, DEC-210"),
                             ("mod", "no completeness horizon", "D6, DEC-211"), ("fr", "FR3 pass", "FR3")],
         what="Before each block&#x2019;s step, the block <code>W</code> positions below it in the marked set is classified and "
              "the FR48 binding evaluated; <code>vote_seed_from</code> is <code>a + H</code> on a window-anchored candidate; the "
              "completeness horizon <code>C</code> is no longer computed or returned.",
         why="A skipped replay whose dropped block the joiner holds is now exact evidence (FR5 deletes the offender and its "
             "descendants); a block whose dropped block lies below the segment keeps pre-window trust.",
         scrutiny=("info", "the index guard <code>i.checked_add(w).filter(|&amp;d| d &lt; count)</code> and <code>marked.get(d)</code>: "
                   "a wrong <code>W</code> cannot index past the marked set. An empty dropped slot is local "
                   "(<code>MissingBlock</code>), not evidence."),
         tips={"                a.saturating_add(self.verification_horizon().unwrap_or(0))": "a + H: before it a vote snapshot is not judged.",
               "                .filter(|&d| d < count)": "Only when the dropped block lies in the segment.",
               "                        result = Err(ProcessingError::MissingBlock);": "Local: the node's own inconsistency.",
               "                                reason: ValidationReason::TailDropUnpreserved,": "Exact evidence: FR5 applies.",
               "        let complete_from = if genesis_anchored {": "The completeness horizon C, removed (DEC-211).",
               "        result.map(|()| window_value)": "Only the window value is handed over now."}),
    dict(id="a-projection", repo="bc", file=API, kind="modified", title="<code>Projection</code> &#x2014; two pass-local fields",
         new=dict(start="/// The projection context of the per-block step", end="}", nth=2),
         old=dict(start="/// The projection context of the per-block step", end="}", nth=2),
         keep_docs=True, tags=[("add", "vote seed from a + H", "AC8, D5, DEC-210"), ("mod", "no completeness horizon", "D6")],
         what="<code>vote_seed_from</code> (<code>a + H</code>, 0 when complete) and <code>first_segment_registration</code> "
              "(<code>u32::MAX</code> while none) replace <code>last_floor_seed</code>.",
         why="The vote-seeded predicate needs both, and they live only on the pass&#x2019;s stack: no per-node RAM.",
         tips={"    vote_seed_from: u32,": "a + H; 0 in a complete projection.",
               "    first_segment_registration: u32,": "Ids are contiguous: every id from here on registered inside the segment.",
               "        first_segment_registration: u32::MAX,": "Review patch: the sentinel, also in COMPLETE."}),
    dict(id="a-voteseeded", repo="bc", file=API, kind="added", title="<code>vote_seeded</code>",
         new=dict(start="    /// Whether a non-complete FR3 pass may judge `node`'s accumulated vote"), keep_docs=True,
         tags=[("add", "vote-seeded predicate", "AC8, DEC-177, DEC-210")],
         what="True in a complete projection, for a node registered inside the segment, or once the node&#x2019;s seed source "
              "lies at or after <code>a + H</code>.",
         why="Replaces <code>is_seeded</code> as the gate of every vote-dependent check: the creator&#x2019;s header value, the "
             "deviation victim&#x2019;s snapshot and the balance entry&#x2019;s vote compare.",
         scrutiny=("warn", "the predicate. A released seed source (<code>SEED_SOURCE_RELEASED</code>) resolves to no block and "
                   "counts as not vote-seeded; in the pass nothing is released, so it does not arise there. Confirm the "
                   "contiguity argument for <code>first_segment_registration</code>."),
         tips={"            || node >= projection.first_segment_registration": "Registered inside the segment: its vote 0 is exact.",
               "                .is_some_and(|source| source.sequence() >= projection.vote_seed_from)": "Seeded at or after a + H."}),
    dict(id="a-derive", repo="bc", file=API, kind="modified", title="<code>derive_block</code> &#x2014; vote gating and seeding",
         segs=[dict(new=dict(start="                // D9: the payload repeats the pre-state; it seeds only what a", end="            PAYLOAD_TYPE_TRANSACTION => {"),
                    old=dict(start="                // D9: the payload repeats the pre-state; it seeds only what a", end="            PAYLOAD_TYPE_TRANSACTION => {"),
                    pre="balance arm"),
               dict(new=dict(after="            PAYLOAD_TYPE_TRANSACTION => {", start="                    applied += 1;", end="                // FR6 registration/complex mutual-exclusivity is intrinsic (decided"),
                    old=dict(after="            PAYLOAD_TYPE_TRANSACTION => {", start="                    applied += 1;", end="                // FR6 registration/complex mutual-exclusivity is intrinsic (decided"),
                    pre="transaction arm"),
               dict(new=dict(start="        // DEC-177: a node's vote is judged only once it is vote-seeded", end="        if header != Ok(true) {"),
                    old=dict(after="    fn derive_block(", start="        let header = self", end="        if header != Ok(true) {"),
                    pre="vote-header check")],
         squeeze=True, tags=[("mod", "vote-seeded gating", "AC8, DEC-210"), ("mod", "no completeness horizon", "D6")],
         what="Balance arm: a seeded node&#x2019;s vote is compared only if vote-seeded; an entry at or after <code>a + H</code> "
              "for a not-yet-vote-seeded node seeds the vote (whole block). Transaction arm: the first in-segment registration "
              "is recorded. Header check: the closure asks <code>vote_seeded</code> or whether this block&#x2019;s own entry seeds "
              "the node.",
         why="Until DEC-178&#x2019;s liveness credit exists (Story 7.2), a vote seeded earlier would still be exact; built now, the "
             "rule only defers the vote checks. The removed <code>last_floor_seed</code> update was the completeness horizon&#x2019;s "
             "input.",
         scrutiny=("warn", "a floor seed below <code>a + H</code> still calls <code>seed_from_balance_block</code> on the whole "
                   "block, overwriting the votes of listed nodes that are not yet vote-seeded (as before the story); their "
                   "checks stay deferred until a later seed. And <code>seeds_here</code> judges the creator&#x2019;s header "
                   "against the snapshot its own block just seeded."),
         tips={"                        if !vote_known && seq >= projection.vote_seed_from {": "First entry at or after a + H: seed, do not compare.",
               "                            && (!vote_known": "D9 vote compare skipped until vote-seeded.",
               "                if (floor_seeded || vote_seeded_here)": "Whole-block seed; vote-seeded entries were just shown equal.",
               "                    projection.last_floor_seed = projection.last_floor_seed.max(seq);": "The completeness-horizon input, removed.",
               "                            projection.first_segment_registration = reg.new_node_id();": "Every later id is in-segment.",
               "                self.vote_seeded(node, projection) || seeds_here(node)": "Was is_seeded(node)."}),
    dict(id="a-reason", repo="bc", file=API, kind="added", title="<code>ValidationReason::TailDropUnpreserved</code>",
         new=dict(start="    BalanceSnapshotMismatch,", end="}"), old=dict(start="    BalanceSnapshotMismatch,", end="}"),
         keep_docs=True, tags=[("add", "skipped replay is evidence", "AC9, DEC-204")],
         what="The evidence reason for a block that drops a block without replaying its essential state.",
         why="The FR5 recovery reads <code>block_idx</code> and deletes the offender and its descendants."),
    dict(id="a-state", repo="bc", file=API, kind="removed", title="<code>complete_from_sequence</code> removed (&#x2212;4 B)",
         segs=[dict(new=dict(start="    // `W`, never over the capacity (`snake_chain.rs`).", end="    // Deliberately no standalone placeholder for:", extra=-1),
                    old=dict(start="    // `W`, never over the capacity (`snake_chain.rs`).", end="    // Deliberately no standalone placeholder for:", extra=-1),
                    pre="struct Blockchain fields"),
               dict(new=dict(start="            (&raw mut (*p).active_branch_value).write(0);", end="        }"),
                    old=dict(start="            (&raw mut (*p).active_branch_value).write(0);", end="        }"), pre="init"),
               dict(new=dict(start="            active_branch_value: 0,", end="        }"),
                    old=dict(start="            active_branch_value: 0,", end="        }"), pre="new"),
               dict(new=dict(start="        // Pass 3 — re-establish the genesis anchor", end="        for idx in 0..limit {"),
                    old=dict(start="        // Pass 3 — re-establish the genesis anchor", end="        for idx in 0..limit {"),
                    pre="rebuild_block_tree_from_storage"),
               dict(new=dict(start="        // No window while Collecting (FR48): the tail exists only in Ready.", end="        for idx in 0..MAX_BLOCKS {"),
                    old=dict(start="        // No window while Collecting (FR48): the tail exists only in Ready.", end="        for idx in 0..MAX_BLOCKS {"),
                    pre="recover_from_failed_pass"),
               dict(new=dict(after="    fn reenter_collecting(", start="        self.active_chain_head_idx = NONE_REF;", end="        for idx in 0..MAX_BLOCKS as u32 {"),
                    old=dict(after="    fn reenter_collecting(", start="        self.active_chain_head_idx = NONE_REF;", end="        for idx in 0..MAX_BLOCKS as u32 {"),
                    pre="reenter_collecting"),
               dict(new=dict(start="            // A dangling head would name a freed slot", end="        }"),
                    old=dict(start="            // A dangling head would name a freed slot", end="        }"),
                    pre="delete_subtree_with_followup"),
               dict(new=dict(start="    /// Not attempted: outside FR58's bound", end="    NotAdmitted,"),
                    old=dict(start="    /// Not attempted: outside FR58's bound", end="    NotAdmitted,"), pre="SwitchOutcome")],
         keep_docs=True, tags=[("mod", "no completeness horizon", "AC4, D6, DEC-211")],
         what="The field, its two constructor writes and its four reset sites go; the field comments now describe the horizon "
              "below the tail.",
         why="A balance entry is a snapshot, so the undo of a seed is identity; a switch may walk back across the pass&#x2019;s "
             "seed points, and the joiner residual the field caused (a winning fork refused until a restart) disappears.",
         tips={"    complete_from_sequence: u32,": "The 4 B completeness horizon C (DEC-167), withdrawn.",
               "            (&raw mut (*p).complete_from_sequence).write(0);": "Miri init_ re-run: 6 passed."}),
    dict(id="a-promote-cand", repo="bc", file=API, kind="modified", title="<code>promote_candidate_active</code> and its callers",
         segs=[dict(new=dict(start="            match self.run_processing_pass(candidate_tip_idx) {", end="                Ok(window_value) => {"),
                    old=dict(start="            match self.run_processing_pass(candidate_tip_idx) {", end="                Ok((window_value, complete_from)) => {"),
                    pre="drive_dominant_chain_acquisition"),
               dict(new=dict(start="                        // Stored→Active (the Epic-4-deferred FR9 Tier-3", end="                    // Processing→Ready. The FR40-series ready-only surface"),
                    old=dict(start="                        // Stored→Active (the Epic-4-deferred FR9 Tier-3", end="                    // Processing→Ready. The FR40-series ready-only surface")),
               dict(new=dict(start="    fn promote_candidate_active("), old=dict(start="    fn promote_candidate_active("), pre="promote_candidate_active")],
         squeeze=True, tags=[("mod", "no completeness horizon", "D6")],
         what="The completeness-horizon hand-over is removed from the adoption path; the promotion itself is unchanged.",
         why="The promotion flags the whole candidate; the trim inside <code>establish_snake_chain_window</code> clears only the "
             "released blocks, so the horizon stays flagged.",
         tips={"        self.complete_from_sequence = complete_from;": "The C hand-over, removed."}),
    dict(id="a-docs", repo="bc", file=API, kind="modified", title="Doc and comment updates",
         segs=[dict(new=dict(start="    /// connect forks at or above `S_head − H ≥ S_tail`", end="    /// pre-pass passes the common ancestor. RAM only."),
                    old=dict(start="    /// connect contains the chain up to it (DEC-125)", end="    /// pre-pass passes the common ancestor. RAM only."),
                    pre="key_is_branch_independent"),
               dict(new=dict(start="    /// own ancestry from `parent_idx`. A reference within `W`", end="    /// active chain, so whether the output is unspent on this branch is Tier 3."),
                    old=dict(start="    /// own ancestry from `parent_idx`. A reference within `W`", end="    /// active chain, so whether the output is unspent on this branch is Tier 3."),
                    pre="tier2_check (side-block Tier 2)"),
               dict(new=dict(start="                    // original chain fit the window, so an advance means an", end="                    // DEC-205)."),
                    old=dict(start="                    // original chain fit the window, so an advance means an", end="                    // inconsistent window — stop (the stop releases the excess)."),
                    pre="restore_original"),
               dict(new=dict(start="                            // The re-evaluation returns the same tip unless the", end="                            // held before, in which case the segment may no"),
                    old=dict(start="                            // The re-evaluation returns the same tip unless the", end="                            // held before, in which case the segment may no"),
                    pre="adopt retry")],
         keep_docs=True, tags=[("mod", "docs only")],
         what="Four stale statements: the branch-independence bound, the Tier 2 reach into the horizon, the restore stop, the "
              "adopt retry&#x2019;s <code>W + H</code>.",
         why="Review findings named the first three as stale after the horizon; none changes behaviour."),
    # ---- intake.rs ---------------------------------------------------------------------
    dict(id="i-verdict", repo="bc", file="src/intake.rs", kind="modified", title="<code>WindowVerdict</code> and <code>snake_chain_window_verdict</code>",
         segs=[dict(new=dict(start="pub(crate) enum WindowVerdict {"), old=dict(start="pub(crate) enum WindowVerdict {")),
               dict(new=dict(start="/// FR60 window classification"), old=dict(start="/// FR60 window classification"))],
         keep_docs=True, tags=[("mod", "intake bound", "AC5, D3, DEC-208"), ("fr", "window discard", "FR60")],
         what="<code>BelowTail</code> becomes <code>BelowBound</code>: <code>S_new + H &#x2264; S_head</code>, in <code>u64</code>. "
              "The tail argument is gone (review patch: the tail test was never decisive).",
         why="A block not already known at <code>S_new &#x2264; S_head &#x2212; H</code> belongs to a branch diverging at or below "
             "<code>S_new</code>, outside the bound; refusing it in O(1) needs no parent resolution.",
         tips={"    } else if u64::from(s_new) + u64::from(h) <= u64::from(s_head) {": "Widened: no wrap near u32::MAX.",
               "    BelowBound,": "Covers FR60's backward case too (H < W)."}),
    dict(id="i-classify", repo="bc", file="src/intake.rs", kind="modified", title="<code>classify_block</code> &#x2014; the bound at intake",
         new=dict(start='        "a window exists only in Ready, and Ready holds a configuration"', end="            WindowVerdict::InWindow => {}"),
         old=dict(start='        "a window exists only in Ready, and Ready holds a configuration"', end="            WindowVerdict::InWindow => {}"),
         squeeze=True, tags=[("mod", "intake bound", "AC5")],
         what="Reads <code>H</code> beside <code>W</code>; <code>BelowBound</code> returns <code>Rejected(OutOfWindow)</code>.",
         why="Runs after FR11, so a re-sent horizon block stays <code>DuplicateKnown</code>; nothing is stored or forwarded.",
         tips={"        && let Some(h) = bc.verification_horizon()": "Ready always holds it (durable lock).",
               "            WindowVerdict::BelowBound => {": "Not stored, not forwarded, not evidence."}),
    # ---- reconciliation.rs ---------------------------------------------------------------
    dict(id="r-admitted", repo="bc", file="src/reconciliation.rs", kind="modified", title="<code>switch_admitted</code>",
         new=dict(start="/// Whether a chain switch whose common ancestor"), old=dict(start="/// Whether a chain switch whose common ancestor"),
         keep_docs=True, tags=[("mod", "tail and root apart", "AC4, DEC-207"), ("mod", "no completeness horizon", "D6, DEC-211"),
                               ("fr", "switch bound", "FR58")],
         what="<code>ancestor &#x2265; tail</code>, <code>ancestor + h &#x2265; head</code>, "
              "<code>ancestor + 1 &#x2212; w &#x2265; root</code> (saturating).",
         why="The first conjunct used to be against the root; with the horizon retained the root lies below the tail, and the "
             "in-place walk needs <code>A</code> in the window.",
         scrutiny=("info", "with the horizon full (<code>S_root = S_tail &#x2212; H</code>) the third conjunct coincides with the "
                   "second; on a young chain (root #0) the second binds. The unit test covers both and the "
                   "unreachable <code>H = W</code> case."),
         tips={"    ancestor >= tail": "Was ancestor >= root; implied by the bound under H < W, kept real (DEC-166).",
               "        && ancestor >= complete_from": "The completeness horizon, withdrawn."}),
    # ---- snake_chain.rs / branch_value.rs / chain_heads.rs / queries.rs ------------------------
    dict(id="s-retention", repo="bc", file="src/snake_chain.rs", kind="removed", title="<code>BELOW_TAIL_RETENTION</code> removed",
         segs=[dict(new=dict(start="//! The window state and the release step live on `Blockchain`", end="//! rule is Story 8.1; the replay generators are Stories 9.2–9.5."),
                    old=dict(start="//! The window state and the release step live on `Blockchain`", end="//! rule is Story 8.1; the replay generators are Stories 9.2–9.5."),
                    pre="module doc"),
               dict(new=None, old=dict(start="/// Below-tail retention `R`", end=");"), pre="the constant and its assertion")],
         keep_docs=True, tags=[("mod", "R = H is configuration", "AC3")],
         what="The const-asserted <code>R = 0</code> and its assertion go; the module doc describes the horizon.",
         why="The retention is the chain&#x2019;s <code>H</code>, read at run time; a constant could not express it."),
    dict(id="bv-doc", repo="bc", file="src/branch_value.rs", kind="modified", title="<code>is_admissible</code> doc",
         new=dict(start="/// admissible. Once matured, a candidate forks", end="pub(crate) fn is_admissible(tail: u32, head: u32, tip: u32, w: u32) -> bool {", extra=-1),
         old=dict(start="/// admissible. Once matured, a candidate forks", end="pub(crate) fn is_admissible(tail: u32, head: u32, tip: u32, w: u32) -> bool {", extra=-1),
         keep_docs=True, tags=[("mod", "horizon not counted", "AC10, D4, DEC-209"), ("fr", "branch value", "FR21")],
         what="Docs only: candidates fork at or above <code>S_head &#x2212; H</code>, and the horizon is retained but not counted.",
         why="Admissibility stays <code>tip &#x2265; S_tail + W &#x2212; 1</code>; a shorter winner would leave a matured window "
             "below <code>W</code>."),
    dict(id="ch-doc", repo="bc", file="src/chain_heads.rs", kind="modified", title="Event (v) docs",
         segs=[dict(new=dict(start="//! (Story 5.5, the FR5 atomic recovery). Event (v)", end="//! driven by the Story 6.3 walk's commit through"),
                    old=dict(start="//! (Story 5.5, the FR5 atomic recovery). Event (v)", end="//! driven by the Story 6.3 walk's commit through")),
               dict(new=dict(start="    /// entry that *was* Connected", end="    /// rule (a connected branch has nothing left to request)."),
                    old=dict(start="    /// entry that *was* Connected", end="    /// rule (a connected branch has nothing left to request)."),
                    pre="recompute_caches"),
               dict(new=dict(start="    // (v) snake-chain tail", end="    //     is needed."),
                    old=dict(start="    // (v) snake-chain tail", end="    //     freed slot, so no head demotes and no pass of its own is needed."),
                    pre="event list"),
               dict(new=dict(start="    /// to a common ancestor that stays on the active chain", end="    /// this function, every branch forked below `S_head − H` first.)"),
                    old=dict(start="    /// to a common ancestor that stays on the active chain", end="    /// function, every branch forked at the dropped block.)"),
                    pre="on_blocks_deleted")],
         keep_docs=True, tags=[("mod", "docs only")],
         what="Event (v), the tail advance, deletes nothing now; the reclamation has deleted every branch forked below "
              "<code>S_head &#x2212; H</code> through event (iv).",
         why="The no-demotion argument for Connected heads now rests on the reclamation, not the window-drop deletion."),
    dict(id="q-doc", repo="bc", file="src/queries.rs", kind="modified", title="Query-stub note",
         new=dict(start="//! top-mempool-items in 10.4.", end="//! the flag."), old=dict(start="//! top-mempool-items in 10.4.", end="//! top-mempool-items in 10.4."),
         keep_docs=True, tags=[("mod", "flag is not the window", "D1")],
         what="Epic 10 queries must test sequences, not the flag, for &#x201C;the active chain&#x201D;.",
         why="Horizon blocks keep <code>is_on_active_chain</code> but are not part of the active chain."),
    # ---- moonblokz-vote -------------------------------------------------------------------
    dict(id="v-doc", repo="vote", file="src/lib.rs", kind="modified", title="<code>seed_from_balance_block</code> doc",
         new=dict(start="    /// Seeds accumulated-vote state from a balance-block snapshot (FR50).", end="    /// defensive no-op. Owner ids outside `MAX_NODES` are silently skipped."),
         old=dict(start="    /// Seeds accumulated-vote state from a balance-block snapshot (FR50).", end="    /// defensive no-op. Owner ids outside `MAX_NODES` are silently skipped."),
         keep_docs=True, tags=[("mod", "seed undo is identity", "D6, DEC-211")],
         what="&#x201C;Seeding has no inverse&#x201D; becomes &#x201C;its undo is identity on the seeded values&#x201D;.",
         why="The vote engine&#x2019;s contract now matches the blockchain&#x2019;s walk across seed points."),
]

# Doc/comment-only hunks no card above shows are collected per file by
# `leftover_doc_cards` (the card appears only when there is something left).
_LEFT_WHY = "Doc-comment and comment hunks that no card above shows, verbatim from the diff; no behaviour changes."
LEFTOVER_DOCS = {
    ("cfg", "src/lib.rs"): ("c-left", "Stale counts (&#x201C;two capacities&#x201D;, &#x201C;the one invariant&#x201D;) and "
                            "the next free identifier, updated for ID 30 and its two-parameter checks.", _LEFT_WHY),
    ("cfg", "tools/config-encoder/src/lib.rs"): ("e-left", "The reference-build doc now names three per-build checks.", _LEFT_WHY),
    ("bc", "src/api.rs"): ("a-left", "The rewritten <code>establish_snake_chain_window</code> doc (the horizon kept at Ready "
                           "entry; the FR3 pass now evaluates the bindings, so &#x201C;the binding governs extensions, not "
                           "adoption&#x201D; gives way to DEC-204; the reclamation before the trim) and one FR2 doc line.",
                           _LEFT_WHY),
    ("bc", "src/intake.rs"): ("i-left", "", _LEFT_WHY),
    ("bc", "src/reconciliation.rs"): ("r-left", "", _LEFT_WHY),
    ("bc", "src/snake_chain.rs"): ("s-left", "", _LEFT_WHY),
    ("bc", "src/branch_value.rs"): ("bv-left", "", _LEFT_WHY),
    ("bc", "src/chain_heads.rs"): ("ch-left", "", _LEFT_WHY),
    ("bc", "src/queries.rs"): ("q-left", "", _LEFT_WHY),
    ("vote", "src/lib.rs"): ("v-left", "", _LEFT_WHY),
}
# Lines git pairs as moved while difflib keeps them as context (the tail
# assignment and `true` of `advance_snake_chain_tail`): shown, as context.
ALIGNMENT_ONLY = {"self.snake_chain_tail_idx = new_tail;", "true"}

FILE_SECTIONS = [
    ("cfg", "src/lib.rs", "+119 / &#x2212;45", "ID 30, the build&#x2019;s block capacity, checks 14&#x2013;16 and the accessor.",
     ["c-limits", "c-param", "c-lists", "c-bound", "c-accept", "c-cwh", "c-accessor"]),
    ("cfg", "tools/config-encoder/src/lib.rs", "+6 / &#x2212;3", "The reference build and the name table.", ["e-names"]),
    ("bc", "src/api.rs", "+1394 / &#x2212;515",
     "Wiring, the horizon, the reclamation, the switch gate and commit, <code>W + H</code>, the FR3-pass binding and vote seeding, "
     "the completeness horizon&#x2019;s removal (most of the additions are tests).",
     ["a-limits", "a-verif", "a-advance", "a-release", "a-root", "a-establish", "a-promote-ext", "a-reclaim", "a-delforks",
      "a-inplace", "a-releases", "a-commit", "a-stop", "a-pass", "a-projection", "a-voteseeded", "a-derive", "a-reason",
      "a-state", "a-promote-cand", "a-docs"]),
    ("bc", "src/intake.rs", "+82 / &#x2212;39", "The intake bound (tests adapted).", ["i-verdict", "i-classify"]),
    ("bc", "src/reconciliation.rs", "+32 / &#x2212;30", "The switch gate (unit test rewritten).", ["r-admitted"]),
    ("bc", "src/snake_chain.rs", "+3 / &#x2212;12", "The retention constant goes.", ["s-retention"]),
    ("bc", "src/branch_value.rs", "+6 / &#x2212;5", "Admissibility doc.", ["bv-doc"]),
    ("bc", "src/chain_heads.rs", "+16 / &#x2212;14", "Event (v) docs.", ["ch-doc"]),
    ("bc", "src/queries.rs", "+5", "A note for Epic 10.", ["q-doc"]),
    ("vote", "src/lib.rs", "+4 / &#x2212;3", "Doc only.", ["v-doc"]),
]

TEST_ROWS = [
    ("fr3_pass_evaluates_the_binding_inside_the_segment", "api.rs", "FR3-pass binding (AC9, AC12.8)",
     "Genesis-anchored: #5 skipping the replay of the chain-config #1 fails with <code>TailDropUnpreserved</code> at #5, the "
     "replay passes; through the acquisition only the offender is deleted and Ready holds #0 in the horizon, #1&#x2013;#4 in "
     "the window. Window-anchored (<code>a = 99</code>): #104 dropping #100 fails, #103 passes."),
    ("fr3_pass_seeds_a_window_anchored_vote_at_a_plus_h", "api.rs", "vote seed at a + H (AC8, AC12.9)",
     "<code>a = 99</code>, <code>H = 1</code>: node 3&#x2019;s forged header at #101 is auto-accepted; after its seed at #102, a "
     "forged header at #103 is <code>VoteHeaderMismatch</code>."),
    ("ready_intake_refuses_blocks_outside_the_switch_bound", "api.rs", "intake bound (AC5, AC12.5)",
     "A late child of a window block and one of the horizon block are <code>OutOfWindow</code> with nothing stored; the re-sent "
     "horizon block is <code>DuplicateKnown</code>; a fork inside the bound is admitted."),
    ("the_horizon_holds_only_the_active_path", "api.rs", "horizon invariant, restart (AC12.3, AC12.6)",
     "After advances: every block below the tail is flagged and Active, exactly <code>H</code> of them, and the root has one "
     "child; a restart re-enters Ready on window (102, 105) with the same invariant, and equals a fresh node fed the retained "
     "slots (head, root, node info, votes, value)."),
    ("a_switch_undoes_seed_points_as_identity", "api.rs", "identity undo of seeds; commit sweep (AC4, AC5, AC12.4)",
     "A window-anchored joiner switches to #103 across a floor seed and a vote seed and equals a direct join of the new chain "
     "for every node (balances, votes, keys, seeded flags, seed sources by hash, watermark, UTXO bits); a forged twin is "
     "refused and leaves the node unchanged; the demoted head is swept at the commit."),
    ("a_horizon_block_keeps_its_available_utxo_bits", "api.rs", "horizon block state (AC12.3)",
     "#100&#x2019;s bit survives its entry into the horizon and is gone with its slot when it leaves."),
    ("the_configured_horizon_reaches_the_bound", "api.rs", "configured H wiring (AC12.2)",
     "The same late block is <code>OutOfWindow</code> at <code>H = 1</code> and accepted at <code>H = 2</code>."),
    ("ready_entry_reclaims_a_deep_fork", "api.rs", "Ready-entry sweep (AC5, AC12.3)",
     "A fork at #100 retained while collecting is gone after the join; tree length 5, one head."),
    ("a_young_chain_reclaims_a_fragment_below_its_tail", "api.rs", "young-chain fragments (review patch)",
     "A stray #1 on a young genesis chain (<code>S_head + 1 &lt; H</code>) is reclaimed at the next extension."),
    ("horizon_switch_and_release_are_replay_deterministic", "api.rs", "replay determinism (AC11)",
     "A <code>W + H</code> join, a switch across a vote seed and a releasing extension, run at two wall clocks: same window, "
     "head, tail, root, tree, value, node info and votes; #98 has left the horizon."),
    ("verification_horizon_is_bounded_by_the_window_and_the_block_storage", "configuration tests.rs",
     "checks 14&#x2013;16, accessor (AC1, AC12.1)",
     "<code>H = 0</code> refused (also in <code>check_bound</code>); <code>H = W &#x2212; 1</code> passes, <code>H = W</code> "
     "fails, an absent <code>H</code> at <code>W = 50</code> fails and at 51 passes; 600 passes and 599 fails, declared and "
     "absent; <code>BoundViolation(30)</code> throughout."),
    ("snake_extension_reclaims_fragments_that_can_never_connect", "api.rs (rebased)", "fragment criterion (AC5)",
     "Renamed from the tail-advance version: a fragment with <code>q &#x2264; S_head &#x2212; H</code> is deleted at the "
     "extension, one above stays."),
    ("fr23_replay_binds_against_the_horizon", "api.rs (rebased)", "matured switch (AC4)",
     "Was &#x201C;no switch once the tail has advanced&#x201D;: the meaning flipped &#x2014; the replay now binds against #0 in "
     "the horizon, and skipping it is exact evidence; the original chain is restored."),
    ("side_reference_into_the_horizon_is_resolved", "api.rs (rebased)", "references into the horizon (AC4)",
     "Was &#x201C;below the tail within W is trusted&#x201D;: such a reference now resolves against the retained block."),
    ("snake_genesis_at_w_one_is_refused", "api.rs (rebased)", "W = 1 refused (AC1, D2)",
     "A <code>W = 1</code> genesis is refused before anything is written."),
]

CHANGED_TESTS = [
    "<b>Fixture rebase</b> (its own commit, green before the behaviour changes): <code>TEST_H = 7</code> on the "
    "<code>TEST_W</code> harnesses and <code>TEST_MAX_BLOCKS = 30</code>; smaller windows declare <code>H = 1</code>; "
    "<code>new_w4_chain_h</code> / <code>w4_config_anchor_block_h</code> / <code>valued_w4_h</code> give <code>H = 2</code> where "
    "a fork deeper than the head&#x2019;s parent must stay in bound; W4 window-anchored fixtures gained the horizon block #99 "
    "(<code>w4_horizon_block</code>), so window assertions <code>100..=103</code> are unchanged.",
    "<b>Rebased with reasons</b> (story completion notes): the 9.1 window tests (horizon instead of release, forks inside "
    "the bound, seed pointer kept until the horizon leave), <code>fr2_*</code> length tests (<code>W + H</code>), "
    "<code>fr9_*</code> / <code>fr3_preload_*</code> (a #99 below the balance base), "
    "<code>fr22_admissibility_follows_the_w4_window</code> (<code>H = 2</code>), "
    "<code>tail_advance_subtracts_the_new_tail_everywhere</code>, <code>driver_deletes_*</code>, "
    "<code>fr8_lock_is_arrival_order_independent</code>, <code>fr28_two_stage_scoring_end_to_end</code> (two small signer "
    "pools), the constructor field tests and <code>assert_same_projection</code> (no <code>C</code>).",
    "<b>Renamed</b>: <code>snake_ready_entry_on_exactly_w_plus_h_releases_nothing</code>, "
    "<code>snake_advance_refuses_a_tail_off_the_active_path</code>; intake "
    "<code>window_verdict_in_bound_at_lower_boundary</code>; reconciliation "
    "<code>the_admission_rule_follows_bound_and_retention</code>.",
    "<b>Configuration</b>: <code>TEST_LIMITS</code> and the local <code>BuildLimits</code> literals gain <code>max_blocks</code> "
    "(<code>small_build</code> 599); the <code>W = 1</code> acceptance case becomes the rejection case.",
    "<b>Not changed</b>: <code>assert_same_state</code> was not generalized; the restart and replay tests assert window, "
    "root, horizon and projections explicitly instead.",
]

OPEN = [
    "<b>Story 9.5</b>: a UTXO reference into the horizon, resolved and its bit restored by a failed switch (review "
    "decision 3a; needs a matured chain whose horizon block holds an output).",
    "<b>Story 7.2</b>: the liveness credit (DEC-178) and the pass&#x2019;s credit skip at <code>s &lt; a + H</code>; it also "
    "revisits the absent end-of-pass coverage check. The switch never reaches below <code>a + H</code> (D6).",
    "<b>Story 9.3</b>: FR50 coverage enforcement in the pass.",
    "<b>Story 9.6</b>: FR57 eviction must never remove a flagged (window or horizon) block.",
    "<b>Story 9.7</b> keeps: the <code>chain_heads</code> eviction order (DEC-188), the retry (DEC-193), and the short-chain "
    "Ready entry beside a higher segment (D56 / O-013).",
    "<b>New residual</b>: a node with fewer than <code>W + H</code> contiguous readable blocks (one corrupt horizon slot) now "
    "stays collecting after a restart where <code>W</code> used to suffice.",
    "<b>Recorded, not done</b>: the unreadable-dropped-slot case of the pass binding has a classification unit test only.",
    "<b>KB notes</b> from the built-status pass: the 6.2 non-trigger test&#x2019;s tail-advance half is still not restored; a "
    "create-story 6.3 deferred item (owner 9.3) still names the withdrawn <code>C</code>; architecture &#xA7;7.1&#x2019;s RAM table "
    "omits <code>active_branch_value</code>.",
    "<b>Merge order</b>: moonblokz-configuration&#xA0;#5 first, then moonblokz-blockchain&#xA0;#31 and moonblokz-vote&#xA0;#6; "
    "moonblokz-info&#xA0;#68 (ratification and built status).",
]

CHECKLIST = [
    "<b>The reclamation invariant before trusting the unchecked release.</b> <code>release_beyond_horizon</code> frees the root "
    "without a fork scan. Confirm that on every path &#x2014; head extension, switch commit (releases run before the sweep "
    "there), Ready entry and restart (sweep before the trim), <code>reenter_collecting</code> &#x2014; no non-flagged child of a "
    "block at or below <code>S_head &#x2212; H &#x2212; 1</code> can survive until that block becomes the root.",
    "<b>The commit sweep range</b> <code>[S_head_old &#x2212; H, S_head_new &#x2212; H &#x2212; 1]</code>: the old head&#x2019;s "
    "sequence is read first; the demoted branch is deleted exactly when its common ancestor left the new bound; a shorter "
    "winner sweeps no forks.",
    "<b>The young-chain fragment limit</b> <code>max(S_head + 1 &#x2212; H, S_tail + 1)</code>: a matured chain uses the first "
    "term only; a young genesis chain still reclaims a fragment missing a parent at #0, and nothing a valid block could "
    "still link.",
    "<b>The vote-seeding predicate</b>: complete, or <code>node &#x2265; first_segment_registration</code>, or a seed source "
    "at or after <code>a + H</code>; the balance arm seeds the whole block (a floor seed below <code>a + H</code> also "
    "overwrites listed not-yet-vote-seeded votes, as before); <code>seeds_here</code> judges a creator against its own "
    "block&#x2019;s snapshot.",
    "<b>The gate&#x2019;s tail versus root</b>: <code>switch_admitted(ancestor, tail, root, ...)</code> takes the window tail for "
    "<code>A &#x2265; S_tail</code> and the walked root for retention; no caller passes them swapped.",
    "<b>Trust after removing the completeness horizon (D6)</b>: the state at <code>A</code> derived backwards rests on the old "
    "branch&#x2019;s seed snapshots and pre-seed headers &#x2014; the pre-window trust FR3 already gave that branch. A forged "
    "old branch can only make the node refuse a valid new branch; accepting an invalid one needs both forged consistently "
    "(AR-014). Acceptable?",
    "<b><code>TEST_H = 7</code> masks the bound on the <code>TEST_W</code> harnesses</b>: their 8-slot backend never holds a "
    "head above #7, so the bound, the horizon and the reclamation are exercised only on the W4 harness (<code>H = 1</code> or "
    "2). The <code>TEST_H</code> doc says the W4 harness &#x201C;declares <code>H = 3</code> or its own&#x201D;, but "
    "<code>test_horizon</code> gives 1 to every smaller window &#x2014; a stale number in the doc.",
    "<b>Deferred test owned by Story 9.5</b>: the horizon UTXO reference restored by a failed switch is untested here; the "
    "retention of the bits is (<code>a_horizon_block_keeps_its_available_utxo_bits</code>).",
    "<b>Replay test scope (AC11)</b>: <code>horizon_switch_and_release_are_replay_deterministic</code> varies only the wall "
    "clock; it has no bound-refused switch (unreachable through the API, unit-tested in <code>reconciliation.rs</code>) and no "
    "binding verdict. Enough for AC11?",
    "<b>Stale comments outside the diff</b>: <code>switch_toward</code>&#x2019;s refusal comment still says &#x201C;switch-bound / "
    "completeness / evaluability&#x201D;; <code>classify_block</code>&#x2019;s step-1 comment still describes the 9.1 release "
    "(&#x201C;frees only the dropped active block; a side root below <code>S_tail</code> stays retained&#x201D;).",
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
    for repo, rel, _, _, ids in FILE_SECTIONS:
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
            '<p class="note">Of the +%d added lines (all three repositories), only the <b>logic</b> slice is rendered as '
            'diffs below. Long doc-comments are elided behind an ellipsis marker, test code is tabulated rather than shown, '
            'and the unchanged middle of a long method is replaced by a marker line.</p></div>' % (segs, legend, total))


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
            b["blockchain"]["ram"], a["blockchain"]["ram"])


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
    for repo, rel, badge, role, ids in FILE_SECTIONS:
        name = REPOS[repo][0] + "/" + rel
        out.append('<section class="filesec" id="f-%s"><header class="fh"><h3>%s</h3>'
                   '<span class="badge">%s</span><p>%s</p></header>%s</section>'
                   % (name.replace("/", "-").replace(".", "-"), esc(name), badge, role,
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
"""

BODY = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.14 review</title>
__CSS__
</head>
<body>
<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">Story 6.14 &#xB7; verification-horizon retention, <code>H</code> configuration and <code>W + H</code> readiness</p>
    <h1>The node keeps the <code>H</code> blocks below its window, so a matured chain can switch again</h1>
    <p class="prose"><b>Configuration:</b> <code>verification_horizon</code> (ID 30) becomes chain configuration, checked as
      <code>1 &#x2264; H &lt; W</code> and <code>W + 2&#xB7;H &#x2264; MAX_BLOCKS</code>. <b>Retention:</b> the tail advance only
      moves the window; the block it leaves stays linked, flagged and Active below the tail, and the root is released once
      more than <code>H</code> blocks lie there. <b>Reclamation:</b> everything diverging at or below
      <code>S_head &#x2212; H</code> is deleted at the extension, switch commit or Ready entry that moves it out of FR58&#x2019;s
      bound, and intake refuses a new block there. <b>Switching:</b> the gate measures retention against the horizon root, so
      a replay resolves its dropped and referenced blocks against the horizon; the completeness horizon is withdrawn.
      <b>Joining:</b> a window-anchored segment qualifies at <code>W + H</code>, the FR3 pass evaluates every FR48 binding whose
      dropped block it holds, and a vote is seeded only from <code>a + H</code>.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the first diagram; then the horizon &#x2014;
      <a href="#a-advance"><code>advance_snake_chain_tail</code></a>, <a href="#a-release"><code>release_beyond_horizon</code></a>,
      <a href="#a-reclaim"><code>reclaim_out_of_bound</code></a> and its three callers
      (<a href="#a-promote-ext">extension</a>, <a href="#a-commit">commit</a>, <a href="#a-establish">Ready entry</a>),
      <a href="#i-verdict">the intake bound</a>; then the switch &#x2014; <a href="#r-admitted"><code>switch_admitted</code></a>,
      <a href="#a-inplace"><code>in_place_switch_allowed</code></a>; last the FR3 pass &#x2014;
      <a href="#a-pass"><code>run_processing_pass</code></a>, <a href="#a-voteseeded"><code>vote_seeded</code></a>,
      <a href="#a-derive"><code>derive_block</code></a>. The configuration cards are short and can go first or last.
      The scrutiny boxes sit on the load-bearing ones.</div>
    <p class="prose dim" style="margin-top:14px">Branches <code>story-6-14-verification-horizon</code> against
      <code>main</code>: moonblokz-configuration <code>__CBASE__</code> &#x2192; <code>__CHEAD__</code> (draft PR #5),
      moonblokz-blockchain <code>__BBASE__</code> &#x2192; <code>__BHEAD__</code> (draft PR #31) and moonblokz-vote
      <code>__VBASE__</code> &#x2192; <code>__VHEAD__</code> (draft PR #6), including the code-review patches. The knowledge-base
      change (ratification and built status: decision register, configuration specification &#xA7;4.1 ID 30 and &#xA7;6 checks
      14&#x2013;16, PRD FR2, FR3, FR21, FR48, FR58, FR60) is moonblokz-info #68 and is not shown as a diff.</p>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">Measured by <code>tools/footprint/footprint.py --base
      moonblokz-blockchain=main,moonblokz-configuration=main,moonblokz-vote=main</code> after the review patches: the
      <code>moonblokz-node</code> release firmware plus the blockchain&#x2019;s flash and static RAM from the footprint probe at
      the architecture &#xA7;5 defaults (the node does not yet instantiate the blockchain, so these are estimates); stack is the
      Core 1 reservation and the probe&#x2019;s worst-case path per API entry point. Of the flash change, the blockchain probe
      accounts for __BCFLASH__ and the node image for __NODEFLASH__. The probe&#x2019;s static RAM is __BCRAM__ on both sides:
      the 4&#xA0;B field removed by the completeness-horizon withdrawal does not show at this granularity. The node itself is
      local, uncommitted work, copied unchanged to both sides.</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Metric</th><th class="num">Before</th><th class="num">After</th><th class="num">Change</th></tr></thead>
      <tbody>__FOOTPRINT__</tbody></table></div>
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">Six story decisions, ratified by the Project Lead on 2026-11-09 (D2 as option (c); D3 in the Project
      Lead&#x2019;s form, tightening the fragment criterion by one; D5 as Option A; D6 raised by the Project Lead). Each heading
      carries its story label and register number for reference (D1&#x2013;D6, DEC-206..211).</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">Three public additions, all in moonblokz-configuration; the encoder&#x2019;s <code>NAMES</code> grows. In
      the blockchain only the value of <code>BUILD_LIMITS</code> changes publicly; everything else is crate-private.</p>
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
    <p class="prose">One BMAD <code>code-review</code> pass, 2026-11-09, three layers on Fable 5.1 &#x2014; Blind Hunter, Edge
      Case Hunter, Acceptance Auditor &#x2014; over the production diff of all three repositories and the test diff. Three
      decisions (1a kept, 2a strengthened, 3a deferred); thirteen patches, all applied; eight dismissed. One real regression
      was found and fixed: the young-chain fragment reclamation.</p>
    __FINDINGS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the changed item as a diff against <code>main</code>. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note; an italic <span style="color:var(--faint)">&#x22EF;</span>
      line marks elided doc-comments, an unchanged stretch of a long function, or the name of the function a segment comes
      from. Not carded: the test modules and the test-only configuration constants (listed under Tests).</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Ten new blockchain tests (341 &#x2192; 351) and one new configuration test (64 &#x2192; 65, plus the doctest);
      config-encoder 24 and vote 58 unchanged. Negative checks, each made a test fail: release at the window drop (M1), the
      tail passed as root (M2), the pass binding skipped (M3), the intake discard dropped (M4), the fork sweep one block late
      (M5), the untightened fragment criterion (M6), <code>W</code> instead of <code>W + H</code> in FR2 (M7), the vote seeded at
      the floor (M8), and a non-identity undo of a seed entry (M9, added at review).</p>
    <div class="scroll"><table>
      <thead><tr><th>Test</th><th>File</th><th>Covers</th><th>What it asserts</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
    <p class="prose" style="margin-top:14px"><b>Changed tests:</b></p>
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

  <footer>Generated by <code>story-6-14-review.gen.py</code> from git objects only (<code>git show</code> of each base and the
    story branches; no working tree) and the footprint measurement in <code>story-6-14-review.footprint.json</code>. Re-run it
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
        section[4].append(extra["id"])
    ids = [c["id"] for c in CARDS]
    assert len(ids) == len(set(ids)), "duplicate card id"
    carded = [i for _, _, _, _, s in FILE_SECTIONS for i in s]
    assert sorted(carded) == sorted(ids), "every card is placed exactly once"
    cards = {c["id"]: card(c) for c in CARDS}
    short = lambda repo, ref: git(repo, "rev-parse", "--short", ref).strip()
    bc_flash, node_flash, bc_ram_b, bc_ram_a = footprint_parts()
    assert bc_ram_b == bc_ram_a, "the footprint prose says the probe RAM is unchanged"
    page = BODY
    for token, value in [
        ("__CSS__", CSS.replace("</style>", EXTRA_CSS + "</style>")),
        ("__SCRIPTS__", SCRIPTS),
        ("__SIDEBAR__", sidebar()),
        ("__STATS__", stat_chips()),
        ("__BUDGET__", budget_bar()),
        ("__FOOTPRINT__", footprint_html()),
        ("__BCFLASH__", signed(bc_flash)),
        ("__NODEFLASH__", signed(node_flash)),
        ("__BCRAM__", "%d&#xA0;B" % bc_ram_a),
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
        ("__CBASE__", BASES["cfg"]),
        ("__CHEAD__", short("cfg", HEADS["cfg"])),
        ("__BBASE__", BASES["bc"]),
        ("__BHEAD__", short("bc", HEADS["bc"])),
        ("__VBASE__", BASES["vote"]),
        ("__VHEAD__", short("vote", HEADS["vote"])),
    ]:
        page = page.replace(token, value)
    non_ascii = sorted({hex(ord(c)) for c in page if ord(c) > 127})
    if non_ascii:
        raise SystemExit("non-ASCII glyphs in output: %s" % non_ascii)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("wrote %s (%.1f KB, pure ASCII)" % (OUT, os.path.getsize(OUT) / 1024))


if __name__ == "__main__":
    build()
