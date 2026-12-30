#!/usr/bin/env python3
"""Story 6.16 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, worked examples computed by the crate's own
functions, an AC/test traceability table and a reviewer checklist. Output is a
pure-ASCII local file; it is never uploaded.

Seven repositories change in this story, each on `story-6-16-crypto-backends`
against its `main`. Both sides of every file are read with `git show <ref>:<path>`,
never from a working tree. Three local places have no repository or no commits
(`test_crypto`, `tools/footprint`, `moonblokz-node`): their files are read from
disk and diffed against the pre-story text recorded in LOCAL_BASE.

The footprint panel reads `story-6-16-review.footprint.json`, written by
`tools/footprint/footprint.py --json --base ...=main` (a one-off copy that patches
the pre-6.16 feature names and Core 1 size into the base side).

    python3 story-6-16-review.gen.py   ->   story-6-16-review.html
"""
import difflib
import json
import html
import os
import subprocess

ROOT = __file__.rsplit("/", 1)[0]
BRANCH = "story-6-16-crypto-backends"
REPOS = {
    "cr": ("moonblokz-crypto-lib", BRANCH, "367c5e1"),
    "ct": ("moonblokz-chain-types", BRANCH, "50d52d0"),
    "st": ("moonblokz-storage", BRANCH, "0f0afbb"),
    "cfg": ("moonblokz-configuration", BRANCH, "774d928"),
    "vote": ("moonblokz-vote", BRANCH, "6737de1"),
    "mp": ("moonblokz-mempool", BRANCH, "2bcaad3"),
    "bc": ("moonblokz-blockchain", BRANCH, "79ba625"),
}
PRS = {"cr": 2, "ct": 6, "st": 6, "cfg": 8, "vote": 8, "mp": 4, "bc": 35}


def git(repo, *args):
    return subprocess.run(["git"] + list(args), cwd=os.path.join(ROOT, REPOS[repo][0]),
                          capture_output=True, text=True, check=True).stdout


HEADS = {k: v[1] for k, v in REPOS.items()}
BASES = {k: v[2] for k, v in REPOS.items()}
for _k in REPOS:
    # The stated base must be the branch's fork point from main.
    assert git(_k, "merge-base", "main", HEADS[_k]).strip().startswith(BASES[_k]), _k
OUT = os.path.join(ROOT, "story-6-16-review.html")
FOOTPRINT_JSON = os.path.join(ROOT, "story-6-16-review.footprint.json")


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
            # the `#[cfg(test)]` attribute above it belongs to the test module
            return n - 1 if n > 1 and lines[n - 2].strip() == "#[cfg(test)]" else n
    return None


def diff_hunks(repo, path):
    """The production hunks of `git diff -U1 BASE..HEAD -- path`: (new start, context text, rows).

    Rows at or below the file's `mod tests` are dropped line by line, so a new file
    (one hunk from line 1) keeps only its production part."""
    out, cur, new_no = [], None, 0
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

# Files that are test code although they sit outside a `mod tests`.
TEST_FILES = {("cr", "src/bls_eth_vectors.rs")}
# Files the story deletes: tabulated, not shown line by line.
REMOVED = [
    ("cr", "src/schnorr_malachite_signer.rs", "Schnorr on <code>malachite</code> bigints: allocated on every operation, "
     "the crate&#x2019;s old default."),
    ("cr", "src/schnorr_num_bigint_dig_signer.rs", "Schnorr on a forked <code>num-bigint-dig</code>: allocated on every "
     "operation."),
    ("cr", "src/schnorr_crypto_bigint_signer.rs", "Schnorr on <code>crypto-bigint</code>: the only allocator-free one, "
     "about 650&#x2013;1000&#xD7; slower than <code>k256</code>, scalar multiplication not constant-time, and a custom "
     "little-endian, trimmed-hash scheme."),
    ("cr", "src/bls_bls12_381_bls_signer.rs", "BLS on <code>bls12_381-bls</code> 0.5.1: forgeable "
     "(<code>h0(m) = hash_to_scalar(m)&#xB7;G1</code> makes every message hash&#x2019;s discrete log public), with "
     "<code>MaybeUninit</code> <code>unsafe</code> code."),
    ("cr", "run_miri.sh", "The Miri script for that BLS backend&#x2019;s <code>unsafe</code> code; the crate now forbids "
     "<code>unsafe</code>."),
]


def numstat(repo, rel):
    out = git(repo, "diff", "--numstat", "%s..%s" % (BASES[repo], HEADS[repo]), "--", rel).split()
    return int(out[0]), int(out[1])


def badge(repo, rel):
    if repo in LOCAL:
        rows = local_rows(repo, rel)
        a = sum(1 for k, _ in rows if k == "add")
        d = sum(1 for k, _ in rows if k == "del")
    else:
        a, d = numstat(repo, rel)
    return "+%d / &#x2212;%d" % (a, d) if d else "+%d" % a


def line_budget():
    """Split every added line of the seven diffs, as the skill's awk pass does.

    Test code: a line at or below the file's `mod tests`, or a test-data file
    (TEST_FILES). Markdown docs are counted on their own (they are not carded)."""
    cats = {"logic": 0, "doc": 0, "test": 0, "misc": 0, "md": 0}
    for repo in REPOS:
        for rel in git(repo, "diff", "--name-only", "%s..%s" % (BASES[repo], HEADS[repo])).split():
            deleted = rel in [r for k, r, _ in REMOVED if k == repo]
            limit = test_module_line(repo, rel) if (rel.endswith(".rs") and not deleted) else None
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
                elif (repo, rel) in TEST_FILES or (limit and n >= limit):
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
_REMOVED_LINES = sum(numstat(k, r)[1] for k, r, _ in REMOVED)

STATS = [
    ("story", "6.16", "crypto backends for the node: <code>k256</code> BIP-340 Schnorr with the DEC-194 aggregate, "
                      "zkcrypto BLS in two variants, proofs of possession"),
    ("repos", "7 + KB", "crypto-lib, chain-types, storage, configuration (+ encoder), vote, mempool, blockchain; local "
                        "<code>test_crypto</code>, <code>tools/footprint</code>, node"),
    ("lines", "+%d / &#x2212;%d" % (_ADD, _DEL), "%d removed with the four old backends and the Miri script; %d of the "
                                                 "additions are test code or test vectors" % (_REMOVED_LINES, _B["test"])),
    ("tests", "38 / 35 / 38", "crypto-lib per scheme (<code>schnorr</code> / <code>bls-min-sig</code> / "
                               "<code>bls-min-pk</code>) + doctests; blockchain 429 &#x2192; 430"),
    ("clippy", "0", "<code>-D warnings</code> in all seven repos (storage and mempool after fixing their old lints)"),
    ("unsafe", "forbidden", "<code>#![forbid(unsafe_code)]</code>; the old BLS backend&#x2019;s <code>MaybeUninit</code> code and its Miri script are gone"),
    ("allocator", "none", "every scheme links on thumbv6m without one: 43&#xA0;280 / 101&#xA0;276 / 103&#xA0;348&#xA0;B text"),
    ("Core 1 stack", "24 &#x2192; 32 KiB", "k256&#x2019;s verify frame raised the measured peak to 25.1&#xA0;KiB "
                                         "(Project Lead decision)"),
]

BUDGET = [
    ("production logic", _B["logic"], "add"),
    ("doc-comments", _B["doc"], "doc"),
    ("test code and vectors", _B["test"], "test"),
    ("comments / blank / attrs", _B["misc"], "misc"),
    ("markdown docs (not carded)", _B["md"], "md"),
]

RULINGS = [
    ("D1 &#xB7; DEC-235", "Single signatures are standard BIP-340 through <code>k256::schnorr</code>; the aggregate is "
     "DEC-194 on BIP-340 encodings",
     "32&#xA0;B x-only keys, 64&#xA0;B <code>r &#x2016; s</code> signatures, deterministic (zero auxiliary randomness). The "
     "aggregate uses BIP-340-style tagged hashes (<code>MoonBlokz/aggregate</code>, <code>MoonBlokz/weight</code>, the BIP-340 "
     "challenge), fixed-width big-endian values with no trimming, and checks the full point equation (the old scheme also "
     "accepted the negated point). Replaces a custom little-endian scheme whose three backends did not even agree with "
     "each other."),
    ("D2 &#xB7; DEC-244", "The aggregate check makes no multiscalar call",
     "Two constant-time scalar multiplications per signer into one accumulator: about 1.02&#xA0;G instructions and 6.1&#xA0;KB "
     "stack for 40 signers, against 20&#x2013;50&#xA0;KB for k256&#x2019;s <code>lincomb</code>. The evidence check runs "
     "under <code>receive_block</code>, so the frame matters more than the time."),
    ("D3 &#xB7; DEC-245", "The <code>crypto-bigint</code> backend is removed, with malachite and num-bigint-dig",
     "Only allocator-free, pure-Rust libraries qualify (Project Lead). <code>crypto-bigint</code> was the only allocator-free "
     "one but slow and not constant-time; the official BIP-340 vectors replace its regression vector."),
    ("D4 &#xB7; DEC-246", "The Schnorr / BLS choice stays selectable through the whole stack, under scheme names",
     "<code>schnorr</code> (default), <code>bls-min-sig</code>, <code>bls-min-pk</code>, forwarded by every crate; "
     "<code>bls</code> is a private helper the guards refuse alone. chain-types refuses both BLS schemes until Story 6.17 "
     "derives the wire layouts from the scheme."),
    ("D5 &#xB7; DEC-247", "BLS keeps both IETF size variants on zkcrypto <code>bls12_381</code> 0.9.2",
     "min-sig (48&#xA0;B signatures, 96&#xA0;B keys) and min-pk (48&#xA0;B keys, 96&#xA0;B signatures) through one generic "
     "core; the key array&#x2019;s RAM can be relieved later by an LRU key cache, wire sizes cannot."),
    ("D6 &#xB7; DEC-248", "Proofs of possession are built now and used at registration",
     "<code>prove_possession</code> / <code>verify_possession</code> on the trait; the registration&#x2019;s new-key "
     "signature becomes this proof (chain-types builder, blockchain Tier&#xA0;1). Schnorr signs "
     "<code>&quot;MoonBlokz/pop&quot; &#x2016; key</code>; BLS uses the suite&#x2019;s PoP DST. Review decision: the Schnorr "
     "encoding stays, and the docs now state that it separates by message prefix only."),
    ("D7 &#xB7; DEC-249", "RP2040 timings are measured on hardware, by UF2 and USB serial",
     "The Project Lead&#x2019;s board has USB-C only, so a <code>crypto_timing</code> firmware per scheme logs through "
     "<code>rp-usb-console</code>; until that run the KB carries QEMU estimates, marked as such."),
    ("D8 &#xB7; DEC-250", "Clean-up: the stale crate <code>docs/</code> go, <code>sha2</code> 0.11 now, the lmul override waits",
     "23 stale doc files deleted rather than patched; chain-types moves to <code>sha2</code> 0.11 (k256&#x2019;s), BLS keeps "
     "0.10 for zkcrypto&#x2019;s hash-to-curve; the ARMv6-M <code>__aeabi_lmul</code> speed-up is deferred."),
    ("dev &#xB7; DEC-137", "The Core 1 stack grows to 32&#xA0;KiB (amended)",
     "Decided during dev-story when the stack gate failed: the measured peak <code>process_genesis</code> is 25&#xA0;692&#xA0;B, "
     "and the gate needs Core 1 &#x2265; 1.25 &#xD7; peak = 32&#xA0;115&#xA0;B. The single-verify fallback (our own verify "
     "beside k256&#x2019;s, still needing about 28&#xA0;KiB) was not taken. The Schnorr RAM margin drops from about 19 to "
     "about 11&#xA0;KiB."),
]


# --- figure helpers -----------------------------------------------------------

def hx(s, n=8):
    """A hex value shortened for display; the full value goes in the tooltip."""
    return '<span class="hex" data-tip="%s">%s&#x2026;</span>' % (s, s[:n])


def _fl(cls, step, who, title, body, cost="", tip=""):
    t = (' data-tip="%s"' % tip) if tip else ""
    c = ('<span class="cost">%s</span>' % cost) if cost else ""
    return ('<div class="fl %s"%s><span class="st">%s</span><span class="who">%s</span><b>%s</b>'
            '<span class="bd">%s</span>%s</div>' % (cls, t, step, who, title, body, c))


# Essence 1: where the crypto sits in the chain, end to end.
_FLOW_LEG = ('<div class="strip-legend"><span class="lg"><i class="f-here"></i>built in this story</span>'
             '<span class="lg"><i class="f-prev"></i>existing caller, new backend underneath</span>'
             '<span class="lg"><i class="f-next"></i>later story, API ready here</span></div>')
D_FLOW = "HTML:" + '<div class="strip-wrap">' + _FLOW_LEG + '<div class="flow">' + "".join([
    _fl("here", "build", "every crate", "One scheme per binary",
        "<code>schnorr</code> by default; the blockchain forwards it to vote, configuration, chain-types, crypto, storage. "
        "chain-types refuses <code>bls-min-sig</code> / <code>bls-min-pk</code> until 6.17.",
        "BLS: compile error", tip="Cargo features (D4, DEC-246); the guard is a compile_error! in chain-types lib.rs."),
    _fl("here", "1", "new node", "Key and proof",
        "<code>Crypto::new(sk)</code> gives the 32&#xA0;B x-only key; <code>prove_possession()</code> signs "
        "<code>&quot;MoonBlokz/pop&quot; &#x2016; key</code> (45&#xA0;B).", "sign 12.1&#xA0;M instr., 5.9&#xA0;KB",
        tip="Registration::new_signed writes crypto.prove_possession() into new_key_signature (chain-types)."),
    _fl("here", "2", "every node, Tier 1", "Registration gate",
        "<code>verify_possession(new key, proof)</code>; a malformed or ordinary signature is "
        "<code>InvalidNewKeySignature</code>.", "verify 15.9&#xA0;M, 10.1&#xA0;KB",
        tip="tier1_transaction_block in blockchain staged_validation.rs, via verify_possession_bytes."),
    _fl("prev", "3", "creators, validators", "Blocks and transactions",
        "BIP-340 <code>sign</code> / <code>verify_signature</code>; callers unchanged (Epics 4&#x2013;6).",
        "verify 15.9&#xA0;M, 10.1&#xA0;KB",
        tip="The deepest blockchain roots now carry k256's ~10 KB verify frame at the bottom (see the stack example)."),
    _fl("prev", "4", "subgroup supporters", "Support messages",
        "<code>multi_sign(&quot;MBSUP&quot; &#x2016; proposer &#x2016; seq &#x2016; hash)</code> (Story 6.5).",
        "12.1&#xA0;M, 5.9&#xA0;KB", tip="sign_support in blockchain api.rs; the bytes are the 45 B support message."),
    _fl("next", "5", "proposer", "Aggregate 40 supports",
        "<code>aggregate_signatures(sigs, keys, m)</code>: the DEC-194 weights bind every <code>r</code>, every key and "
        "<code>m</code> (Story 6.6).", "1.5&#xA0;M, 1.1&#xA0;KB",
        tip="New signature: the signers' 32 B keys in aggregation order. The caller verifies each contribution first."),
    _fl("next", "6", "every node", "Evidence check",
        "<code>verify_aggregated_signature</code>: one full point equation, two multiplications per signer "
        "(Story 6.7).", "1.02&#xA0;G, 6.1&#xA0;KB",
        tip="Signer distinctness is the caller's check (6.7); the crypto crate does not refuse a repeated key."),
]) + "</div></div>"


# Essence 2: the DEC-194 aggregate, worked on the pinned vector.
_P1 = "1b84c5567b126440995d3ed5aaba0565d71e1834604819ff9c17f5e9d5dd078f"
_P2 = "4d4b6cd1361032ca9bd2aeb9d900aa4d45d9ead80ac9423374c451a7254d0766"
_R1 = "c2a99c7c32fe4c8d222be783e0897640e37b3e7f8cb0cedae47569a6e20ccc53"
_S1 = "ef8252149b64c70bfacfad0b71fbeece8620dea745add281a43c1b9d1dc41ec6"
_R2 = "bf8a691d4a4934cfbfb3f47db6284658422ae64d82dd32b37d5e1eb87ebb77bb"
_S2 = "a5a6042a7e9b16dc54e5f97aef32791f08fa842d935d5008d077c8d11cd66935"
_SEED = "4adab10ac5fdb68ed83117208570d79c3fbef62e74ae5de799f53ce5c682571f"
_W1 = "eef47c86580715b8581098531940264a4a0143ff0dd62ed99620a889236727ab"
_W2 = "6196494cab57eba5e468dc82238d40177442221f0b4ac0567c0577dd42d8c83d"
_E1 = "19a6bcebb072ec73549c79471b67c6349f15486293e37093edd99e8868100274"
_E2 = "867be8b35be2b4a01be9743d698ee1b0b4dacd14f77b48497343cd9f6bc776d6"
_S = "8d787f11407874788b97342640e804a9b04bc1057b57f64610ec7bf8bee23754"


def _pp(head, body, cls=""):
    return '<div class="pp %s"><b>%s</b>%s</div>' % (cls, head, body)


def _bf(cls, name, typ, ex="", tip=""):
    t = (' data-tip="%s"' % tip) if tip else ""
    exs = ('<span class="ex">%s</span>' % ex) if ex else ""
    return '<div class="bf %s"%s><b>%s</b><small>%s</small>%s</div>' % (cls, t, name, typ, exs)


D_AGG = "HTML:" + '<div class="strip-wrap"><div class="pipe">' + "".join([
    _pp("1 &#xB7; two signers",
        "<code>sk = [1;32]</code>, <code>[2;32]</code> sign <code>&quot;Hello, world!&quot;</code> with plain BIP-340:"
        "<br>P&#x2081; " + hx(_P1) + " r&#x2081; " + hx(_R1) + " s&#x2081; " + hx(_S1) +
        "<br>P&#x2082; " + hx(_P2) + " r&#x2082; " + hx(_R2) + " s&#x2082; " + hx(_S2)),
    _pp("2 &#xB7; seed",
        "<code>H<sub>tag</sub>(&quot;MoonBlokz/aggregate&quot;, r&#x2081; &#x2016; r&#x2082; &#x2016; P&#x2081; &#x2016; "
        "P&#x2082; &#x2016; m)</code><br>= " + hx(_SEED) + "<br><span class=\"dim\">all 32&#xA0;B values untrimmed, big-endian; "
        "no count (it is in the wire format)</span>"),
    _pp("3 &#xB7; weights",
        "<code>w<sub>i</sub> = (H<sub>tag</sub>(&quot;MoonBlokz/weight&quot;, seed &#x2016; i as u32) mod (q&#x2212;1)) + 1</code>"
        "<br>w&#x2081; = " + hx(_W1) + "<br>w&#x2082; = " + hx(_W2) + "<br><span class=\"dim\">always in [1, q&#x2212;1]</span>"),
    _pp("4 &#xB7; one scalar",
        "<code>s = w&#x2081;&#xB7;s&#x2081; + w&#x2082;&#xB7;s&#x2082; mod q</code><br>= " + hx(_S) +
        "<br><span class=\"dim\">the aggregator&#x2019;s only arithmetic: 1.5&#xA0;M instructions for 40</span>", "here"),
    _pp("5 &#xB7; verify",
        "<code>s&#xB7;G = w&#x2081;&#xB7;R&#x2081; + w&#x2082;&#xB7;R&#x2082; + (w&#x2081;e&#x2081;)&#xB7;P&#x2081; + "
        "(w&#x2082;e&#x2082;)&#xB7;P&#x2082;</code><br>R<sub>i</sub> = lift_x(r<sub>i</sub>), e&#x2081; = " + hx(_E1) +
        ", e&#x2082; = " + hx(_E2) + "<br><span class=\"dim\">a full point check: the negated aggregate fails</span>", "here"),
]) + '</div><p class="bytes-h">The 98-byte wire form, exactly the pinned vector <code>pinned_aggregate_vector</code></p>' \
    '<div class="bytes">' + "".join([
        _bf("chg", "count", "u16 BE", "00 02", "Big-endian, unlike the workspace's little-endian wire integers (D1)."),
        _bf("chg", "s", "32 B BE", _S[:8] + "&#x2026;", "s = w1*s1 + w2*s2 mod q: the only value the aggregator computes."),
        _bf("mov", "r&#x2081;", "32 B", _R1[:8] + "&#x2026;", "Signer 1's r, copied unchanged from its signature."),
        _bf("mov", "r&#x2082;", "32 B", _R2[:8] + "&#x2026;", "Signer 2's r. A 40-signer aggregate is 34 + 32*40 = 1314 B."),
    ]) + "</div></div>"


# Worked example: the proof of possession and what it is not.
D_POP = "HTML:" + '<div class="scroll"><table class="sites">' \
    "<thead><tr><th>Scheme</th><th>What the proof signs</th><th>Separation</th><th>Refused as a proof</th>" \
    "<th>Not refused</th></tr></thead><tbody>" + "".join([
        "<tr><th scope=\"row\">schnorr</th><td><code>&quot;MoonBlokz/pop&quot; &#x2016; P</code>, 13 + 32 = 45&#xA0;B: "
        "for key <code>[1;32]</code> the message is <code>4d6f6f6e&#x2026;706f70</code> &#x2016; " + hx(_P1) +
        " and the proof begins " + hx("da5e8477429fa9fcd027c9196dac2d8a3721aa6fda20ab30a8e44674f50722607be18a1e8b813a27"
                                      "d793d202c53d4e0afab6956bfc008f6df05d18d011f9c368") + "</td>"
        "<td>by message prefix, under BIP-340&#x2019;s own challenge tag</td>"
        "<td class=\"ok\">an ordinary signature over the 32 key bytes; another key&#x2019;s proof</td>"
        "<td class=\"loc\">an ordinary signature over exactly those 45&#xA0;B (pinned by "
        "<code>schnorr_possession_is_separated_by_message</code>); no MoonBlokz message has that form</td></tr>",
        "<tr><th scope=\"row\">bls-min-sig / bls-min-pk</th><td>the serialized key (96 or 48&#xA0;B), hashed to the signature "
        "group</td><td>by DST: <code>BLS_POP_&#x2026;</code> instead of <code>BLS_SIG_&#x2026;</code></td>"
        "<td class=\"ok\">any ordinary signature; another key&#x2019;s proof; an identity or off-subgroup key "
        "(KeyValidate)</td><td>&#x2014;</td></tr>",
    ]) + "</tbody></table></div>"


# Worked example: sizes per scheme (lib.rs constants).
D_SIZES = "HTML:" + '<div class="scroll"><table class="sites">' \
    "<thead><tr><th>Scheme</th><th class=\"num\">Signature</th><th class=\"num\">Key</th><th class=\"num\">Private key</th>" \
    "<th class=\"num\">Aggregate</th><th class=\"num\">40 signers</th><th>On the chain</th></tr></thead><tbody>" + "".join([
        "<tr><th scope=\"row\">schnorr</th><td class=\"num\">64</td><td class=\"num\">32</td><td class=\"num\">32</td>"
        "<td class=\"num\">34 + 32&#xB7;k</td><td class=\"num\">1314</td><td class=\"ok\">yes (default)</td></tr>",
        "<tr><th scope=\"row\">bls-min-sig</th><td class=\"num\">48</td><td class=\"num\">96</td><td class=\"num\">32</td>"
        "<td class=\"num\">50</td><td class=\"num\">50</td><td class=\"no\">refused until 6.17</td></tr>",
        "<tr><th scope=\"row\">bls-min-pk</th><td class=\"num\">96</td><td class=\"num\">48</td><td class=\"num\">32</td>"
        "<td class=\"num\">98</td><td class=\"num\">98</td><td class=\"no\">refused until 6.17</td></tr>",
    ]) + "</tbody></table></div>"


def _qrow(scheme, flash, cells):
    return "<tr><th scope=\"row\">%s</th><td class=\"num\">%s</td>%s</tr>" % (
        scheme, flash, "".join('<td class="num">%s</td>' % c for c in cells))


D_COST = "HTML:" + '<div class="scroll"><table class="sites">' \
    "<thead><tr><th>Scheme</th><th class=\"num\">Flash (link proof)</th><th class=\"num\">Keygen</th>" \
    "<th class=\"num\">Sign</th><th class=\"num\">Verify</th><th class=\"num\">Key decompress</th>" \
    "<th class=\"num\">Aggregate 40</th><th class=\"num\">Verify aggregate 40</th></tr></thead><tbody>" + "".join([
        _qrow("schnorr", "43&#xA0;280&#xA0;B", ["12.1&#xA0;M / 6.3&#xA0;KB", "12.1&#xA0;M / 5.9&#xA0;KB",
                                                "15.9&#xA0;M / 10.1&#xA0;KB", "1.0&#xA0;M / 1.6&#xA0;KB",
                                                "1.5&#xA0;M / 1.1&#xA0;KB", "1.02&#xA0;G / 6.1&#xA0;KB"]),
        _qrow("bls-min-sig", "101&#xA0;276&#xA0;B", ["147&#xA0;M / 17.4&#xA0;KB", "79&#xA0;M / 14.5&#xA0;KB",
                                                     "772&#xA0;M / 22.5&#xA0;KB", "71&#xA0;M / 22.2&#xA0;KB",
                                                     "1.06&#xA0;G / 9.8&#xA0;KB", "3.56&#xA0;G / 26.0&#xA0;KB"]),
        _qrow("bls-min-pk", "103&#xA0;348&#xA0;B", ["50&#xA0;M / 12.2&#xA0;KB", "299&#xA0;M / 41.3&#xA0;KB",
                                                    "895&#xA0;M / 33.6&#xA0;KB", "26&#xA0;M / 9.8&#xA0;KB",
                                                    "2.86&#xA0;G / 22.7&#xA0;KB", "1.93&#xA0;G / 35.6&#xA0;KB"]),
    ]) + "</tbody></table></div>"


def _stack_rows():
    with open(FOOTPRINT_JSON, encoding="utf-8") as fh:
        fp = json.load(fh)
    b, a = fp["before"]["blockchain"]["stack"], fp["after"]["blockchain"]["stack"]
    core1 = fp["after"]["estimate"]["stack_reserved"]
    scale = 100.0 / 33000
    out = []
    for entry in ("process_genesis", "initialize_from_storage", "receive_block", "receive_support", "on_tick"):
        out.append('<div class="sb"><span class="sbl"><code>%s</code></span><span class="sbt">'
                   '<i class="old" style="width:%.2f%%" data-tip="before: %d B"></i>'
                   '<i class="new" style="width:%.2f%%" data-tip="after: %d B (+%d B)"></i>'
                   '<i class="core" style="left:%.2f%%"></i><i class="gate" style="left:%.2f%%"></i></span>'
                   '<span class="sbn">%d &#x2192; %d&#xA0;B</span></div>'
                   % (entry, b[entry] * scale, b[entry], a[entry] * scale, a[entry], a[entry] - b[entry],
                      core1 * scale, 24576 * scale, b[entry], a[entry]))
    return "".join(out)


D_STACK = "HTML:" + '<div class="strip-wrap"><div class="strip-legend">' \
    '<span class="lg"><i class="s-old"></i>before (crypto-bigint)</span>' \
    '<span class="lg"><i class="s-new"></i>after (k256)</span>' \
    '<span class="lg"><i class="s-gate"></i>old Core 1: 24&#xA0;576&#xA0;B</span>' \
    '<span class="lg"><i class="s-core"></i>new Core 1: 32&#xA0;768&#xA0;B</span></div>' \
    '<div class="sbars">__STACKROWS__</div></div>'


D_FEATURES = """flowchart LR
  N["moonblokz-node&lt;br&gt;blockchain defaults&lt;br&gt;storage: backend-rp2040, schnorr, block-size-2016"] --&gt; BC["blockchain&lt;br&gt;schnorr | bls-min-sig | bls-min-pk"]
  BC --&gt; V["vote"]
  BC --&gt; CF["configuration"]
  BC --&gt; ST["storage"]
  BC --&gt; CT["chain-types&lt;br&gt;refuses bls-* until 6.17"]
  BC --&gt; CR["crypto&lt;br&gt;schnorr: k256&lt;br&gt;bls-min-sig / bls-min-pk: bls12_381"]
  V --&gt; CT
  CF --&gt; CT
  CF --&gt; CR
  ST --&gt; CT
  ST --&gt; CR
  CT --&gt; CR
  E["config-encoder&lt;br&gt;pins schnorr"] --&gt; CF
"""

D_WEIGHT = "HTML:" + '<div class="scroll"><table class="sites">' \
    "<thead><tr><th>Hash value <code>h</code></th><th>Branch</th><th>Weight <code>(h mod (q&#x2212;1)) + 1</code></th></tr>" \
    "</thead><tbody>" + "".join([
        "<tr><td><code>0</code></td><td>no subtraction</td><td><code>1</code></td></tr>",
        "<tr><td><code>q &#x2212; 2</code></td><td>no subtraction</td><td><code>q &#x2212; 1</code>, the largest weight</td></tr>",
        "<tr><td><code>q &#x2212; 1</code></td><td>subtract once</td><td><code>1</code></td></tr>",
        "<tr><td><code>q</code></td><td>subtract once</td><td><code>2</code></td></tr>",
        "<tr><td><code>2<sup>256</sup> &#x2212; 1</code></td><td>subtract once (one is enough: "
        "<code>2<sup>256</sup> &lt; 2(q &#x2212; 1)</code>)</td><td><code>2<sup>256</sup> &#x2212; q + 1</code>, still &#x2264; "
        "<code>q &#x2212; 1</code></td></tr>",
    ]) + "</tbody></table></div>"

DIAGRAMS_TOP = [
    ("d-flow", "Where the crypto sits: one key, from registration to the evidence check", D_FLOW,
     "Steps 1&#x2013;2 are this story&#x2019;s new chain behaviour; 3&#x2013;4 keep their callers and change only the backend "
     "underneath; 5&#x2013;6 are Story 6.6&#x2019;s and 6.7&#x2019;s callers of an API this story ships. Costs are the "
     "built trait under QEMU (<code>mps2-an385 -icount</code>, thumbv6m code): instructions and painted stack. Hover a box for "
     "the code that does it."),
    ("d-agg", "The DEC-194 aggregate on the pinned vector: two signers, one scalar, one point check", D_AGG,
     "Every value is computed by the crate&#x2019;s own functions (<code>aggregate_seed</code>, <code>weight</code>, "
     "<code>challenge</code>) on the inputs of <code>pinned_aggregate_vector</code>; hover a value for its full 32 bytes. "
     "<code>H<sub>tag</sub></code> is BIP-340&#x2019;s tagged hash, <code>q</code> the group order. Changing the order of "
     "the signers changes the seed, so the Schnorr aggregate binds the order; the BLS sum does not."),
]

DIAGRAMS_LOW = [
    ("d-pop", "Proof of possession: what the proof signs, and what it is not", D_POP,
     "The registration&#x2019;s <code>new_key_signature</code> keeps its size (one <code>Signature</code>). The Schnorr limit "
     "is the code-review decision: keep the ratified encoding, state it precisely, pin it in a test."),
    ("d-sizes", "Sizes per scheme (bytes), from the crate&#x2019;s constants", D_SIZES,
     "<code>k</code> is the signer count, at most <code>MAX_AGGREGATED_SIGNATURES = 50</code>. The chain&#x2019;s layouts "
     "stay Schnorr-sized until Story 6.17 derives them from these constants."),
    ("d-cost", "Cost per scheme on the built trait: instructions / painted stack", D_COST,
     "QEMU <code>mps2-an385 -icount shift=0</code> (thumbv6m code on the Cortex-M3 model), logs in "
     "<code>6-16-crypto-eval/final/</code>. RP2040 times are estimates until the hardware run "
     "(<code>crypto_timing-*.uf2</code>): roughly 1.2&#x2013;3 cycles per instruction at 125&#xA0;MHz. The min-pk stacks "
     "(33&#x2013;41&#xA0;KB) are what 6.17&#x2019;s BLS profiles size Core 1 against."),
    ("d-stack", "The stack gate: every verify-carrying root grew by about 6.3&#xA0;KiB", D_STACK,
     "Measured by <code>tools/footprint</code> on the probe binary (frames summed along the deepest call path; the tool now "
     "follows <code>blx</code> through literals and <code>b</code> tail calls). The k256 verify chain (about 10.2&#xA0;KB, its "
     "inlined wNAF tables) sits at the bottom of each. The gate wants Core 1 &#x2265; 1.25 &#xD7; peak = 32&#xA0;115&#xA0;B: "
     "24&#xA0;KiB failed, so Core 1 became 32&#xA0;KiB (DEC-137 amended)."),
    ("d-features", "Feature forwarding: the scheme is chosen once, at the top", D_FEATURES,
     "Each crate forwards <code>schnorr</code> / <code>bls-min-sig</code> / <code>bls-min-pk</code> to its dependencies with "
     "<code>default-features = false</code> on every MoonBlokz edge; a matrix leg never enables two schemes."),
    ("d-weight", "Weight reduction at its boundaries (<code>weight_reduction_boundaries</code>)", D_WEIGHT,
     "Hashing almost never reaches the subtracting branch (probability about 2<sup>&#x2212;127</sup>), so the helper "
     "<code>weight_value</code> is tested directly at these five inputs."),
]

API_ROWS = [
    ("<code>schnorr</code> / <code>bls-min-sig</code> / <code>bls-min-pk</code>", "cargo features", "added pub",
     "Exactly one per binary, forwarded by every crate; <code>bls</code> is a private helper. Replace the four "
     "implementation-named backend features.", "every Cargo.toml"),
    ("<code>CryptoTrait::aggregate_signatures</code>", "fn(&amp;self, &amp;[&amp;MultiSignature], &amp;[&amp;[u8; PUBLIC_KEY_SIZE]], "
     "&amp;[u8]) -&gt; Result&lt;AggregatedSignature, CryptoError&gt;", "modified pub",
     "Takes the signers&#x2019; keys in aggregation order (DEC-194 binds the weights to them); BLS ignores them.", "crypto lib.rs"),
    ("<code>CryptoTrait::prove_possession</code>", "fn(&amp;self) -&gt; Signature", "added pub",
     "The registration proof (D6).", "crypto lib.rs"),
    ("<code>CryptoTrait::verify_possession</code>", "fn(&amp;self, &amp;PublicKey, &amp;Signature) -&gt; bool", "added pub",
     "BLS: KeyValidate and the PoP pairing check.", "crypto lib.rs"),
    ("<code>Crypto</code>, <code>PublicKey</code>, <code>Signature</code>, <code>MultiSignature</code>, "
     "<code>AggregatedSignature</code>", "pub struct", "modified pub",
     "Re-exported from the new modules; byte-only representations, validated at parse.", "crypto lib.rs"),
    ("<code>AggregatedSignature</code> wire form", "bytes", "modified pub",
     "Schnorr: <code>count u16 BE &#x2016; s &#x2016; r&#x2081;&#x2026;r<sub>k</sub></code> (was little-endian with trimmed "
     "values); BLS: <code>count u16 BE &#x2016; point</code>; <code>count = 0</code> is refused at parse.", "both backends"),
    ("<code>SIGNATURE_SIZE</code>, <code>PUBLIC_KEY_SIZE</code>, <code>AGGREGATED_SIGNATURE_CONSTANT_SIZE</code>, &#x2026;",
     "pub const usize", "modified pub", "Gated per scheme; a <code>bls-min-pk</code> set is new; "
     "<code>PRIVATE_KEY_SIZE = 32</code> is shared.", "crypto lib.rs"),
    ("<code>Registration::new_signed</code>", "fn", "modified pub",
     "Writes <code>crypto.prove_possession()</code> as the new-key signature.", "chain-types transaction.rs"),
    ("<code>Tier1Failure::InvalidNewKeySignature</code>", "enum variant", "modified crate",
     "Now means &#x201C;the proof of possession does not verify&#x201D; (was an ordinary signature over the key).",
     "blockchain staged_validation.rs"),
    ("<code>schnorr-malachite</code>, <code>schnorr-num-bigint-dig</code>, <code>schnorr-crypto-bigint</code>, "
     "<code>bls-bls12_381-bls</code>", "cargo features + modules", "removed pub", "With their dependencies (D3).",
     "crypto-lib and every forwarder"),
]

AC_ROWS = [
    ("AC1", "The Schnorr backend: BIP-340 through <code>k256</code>, byte-only types, the DEC-194 aggregate with a full point "
     "check and no multiscalar call, no <code>unsafe</code> (D1, D2).",
     "<code>schnorr_k256_signer.rs</code>; <code>#![forbid(unsafe_code)]</code>",
     "<code>bip340_verification_vectors</code> (0&#x2013;18), <code>bip340_signing_through_the_trait</code> (0, 15&#x2013;18), "
     "<code>pinned_aggregate_vector</code>, the <code>dec194</code> refusals, <code>weight_reduction_boundaries</code>, "
     "<code>tagged_hash_matches_bip340_challenge_of_k256</code>"),
    ("AC2", "The BLS backend: both IETF PoP variants through one generic core, KeyValidate, big-endian private key, "
     "vectors, aggregation, no <code>unsafe</code>; chain-types refuses BLS (D5, D6).",
     "<code>bls_zkcrypto_signer.rs</code> (<code>Variant</code>, <code>MinSig</code>, <code>MinPk</code>); chain-types "
     "<code>lib.rs</code> guard",
     "<code>hash_to_g1/g2_matches_rfc9380</code>, the <code>blst</code> cross-check, the vendored Ethereum vectors (sign, "
     "verify, fast aggregate verify, deserialization), <code>aggregate_of_forty_&#x2026;</code>"),
    ("AC3", "The trait: keys passed to <code>aggregate_signatures</code>; <code>prove_possession</code> / "
     "<code>verify_possession</code>; the BLS precondition documented (D6).", "crypto <code>lib.rs</code> trait",
     "the <code>possession_*</code> tests, <code>aggregate_refuses_a_key_count_mismatch</code>, "
     "<code>aggregate_verification_refuses_&#x2026;_wrong_order</code>"),
    ("AC4", "Removal and features: four modules and their dependencies gone; three scheme features and guards; BIP-340 "
     "vectors replace the old regression vector; <code>sha2</code> split; gates per scheme (D3, D4, D8).",
     "crypto <code>Cargo.toml</code>, <code>lib.rs</code> guards and constants, <code>run_tests.sh</code>",
     "<code>run_tests.sh</code>: fmt, clippy, coverage and doctests for all three schemes"),
    ("AC5", "The workspace: every crate forwards the scheme; storage scripts fixed; pinned leaves; the PoP consumers; "
     "<code>NoCrypto</code>; gates incl. Miri <code>init_</code>.",
     "every <code>Cargo.toml</code>, storage scripts and examples, chain-types <code>new_signed</code>, blockchain Tier&#xA0;1 "
     "and test helpers, node",
     "<code>tier1_rejects_ordinary_signature_as_proof_of_possession</code>; blockchain 430, Miri 6 / 2 / 2"),
    ("AC6", "Embedded proof and measurements: no allocator per scheme, QEMU counts and painted stacks, the stack gate, "
     "footprint, the D7 timing build. The scheme-generic footprint probe moved to 6.17 (review decision).",
     "<code>test_crypto</code> link proof and <code>crypto_timing</code>; <code>tools/footprint</code>; node "
     "<code>CORE1_STACK</code>",
     "the link proofs (no <code>__rust_alloc</code>), <code>6-16-crypto-eval/final/</code> logs, the footprint panel above"),
    ("AC7", "Documentation: crate README / AGENTS.md / crate docs; <code>docs/</code> deleted; KB.",
     "crypto <code>README.md</code>, <code>AGENTS.md</code>, <code>lib.rs</code> docs", "&#x2014; (KB: moonblokz-info)"),
]

FINDINGS = [
    ("decision (a)", "warn", "decided", "The Schnorr proof of possession is separated by message prefix only",
     "An ordinary BIP-340 signature over exactly <code>&quot;MoonBlokz/pop&quot; &#x2016; key</code> is also a valid proof, "
     "while the docs claimed no ordinary signature could be.",
     "Project Lead: keep DEC-248&#x2019;s encoding; the docs (crate, Tier&#xA0;1 comment, KB) now state the limit, and "
     "<code>schnorr_possession_is_separated_by_message</code> pins it."),
    ("decision (a)", "warn", "decided", "The Ethereum consensus-spec min-pk vectors were not vendored",
     "AC2 asked for sign / verify / aggregate vectors with source and commit; one sign vector was used.",
     "Vendored all cases of <code>ethereum/bls12-381-tests</code> v0.1.2 (<code>89ff3a8</code>), plus the G1 / G2 "
     "deserialization cases under both variants."),
    ("decision (a)", "info", "decided", "The scheme-generic footprint probe was deferred without a ratified decision",
     "AC6 still listed <code>--scheme</code>, the <code>PUBLIC_KEY_SIZE</code> key and the support size.",
     "Deferral to Story 6.17 ratified; AC6 trimmed."),
    ("decision (a)", "info", "decided", "Storage and mempool did not pass clippy <code>-D warnings</code>",
     "Pre-existing lints in untouched sources, against AC5&#x2019;s gate list.", "Fixed in this story&#x2019;s PRs."),
    ("patch", "warn", "fixed", "BLS could aggregate to the identity, which its own parser refuses",
     "<code>&#x3C3; + (&#x2212;&#x3C3;)</code> gave an <code>Ok</code> aggregate that <code>AggregatedSignature::new</code> "
     "rejects.", "<code>aggregate_signatures</code> refuses it; a test covers it."),
    ("patch", "warn", "fixed", "Missing test for the subgroup check (Task 4)",
     "Only the compressed identity and garbage bytes were tested.",
     "The Ethereum <code>not_in_G1</code> / <code>not_in_G2</code> points, asserted on-curve, are refused by our parsers."),
    ("patch", "info", "fixed", "Undocumented preconditions and panic",
     "The trait did not say that contributions must be verified and signers distinct, nor that Schnorr signing can panic "
     "with probability about 2<sup>&#x2212;2048</sup> (AC1).", "Trait docs updated."),
    ("patch", "info", "fixed", "Tests and tooling that claimed more than they did",
     "The zero-count test was not isolated for BLS; a test comment promised scalar multiples; the link proof used two "
     "signers and skipped the parse items; <code>build.rs</code> read the node&#x2019;s layout even without "
     "<code>timing</code>; <code>stack_depth.py</code> memoized cycle-truncated depths; <code>run_tests.sh</code> skipped "
     "doctests; the node did not forward <code>block-size-2016</code>; a measurement log was truncated.",
     "All fixed (crypto-lib <code>df15f68</code>, storage <code>7cdb4ff</code>, mempool <code>d2fb837</code>, blockchain "
     "<code>f4697f6</code>, KB <code>2ef8fb5</code>, local files)."),
    ("defer", "info", "deferred", "The BLS secret scalar is not zeroized on drop",
     "Hardening only: a node keeps its key for life.", "deferred-work."),
    ("defer", "info", "deferred", "Every verify re-parses and re-validates its keys",
     "40 G2 decompressions per min-sig aggregate check.", "With the D5 key cache, in deferred-work."),
    ("dismissed", "info", "dismissed", "Fifteen findings dismissed",
     "Among them: the DEC-194 seed carries no count (ratified), <code>multi_miller_loop</code> needs <code>alloc</code>, "
     "<code>new_signed</code> deliberately has no key assert (a Tier&#xA0;1 test builds a mismatched one).",
     "Listed in the story&#x2019;s review record."),
]

CR = "src/lib.rs"
SCH = "src/schnorr_k256_signer.rs"
BLS = "src/bls_zkcrypto_signer.rs"
CT_TX = "src/transaction.rs"
SV = "src/staged_validation.rs"

CARDS = [
    # ---- moonblokz-crypto-lib: Cargo.toml, run_tests.sh, lib.rs -------------------
    dict(id="cr-cargo", repo="cr", file="Cargo.toml", kind="modified", title="Dependencies and the three scheme features",
         new=dict(start="[dependencies]", end='bls = ["dep:bls12_381", "dep:sha2"]'),
         old=dict(start="[dependencies]", end='bls-bls12_381-bls = ["bls","dep:bls12_381-bls","dep:dusk-bls12_381","dep:dusk-bytes"]'),
         tags=[("mod", "no C, no allocator", "D3, DEC-245"), ("add", "scheme names", "D4, DEC-246"),
               ("add", "both BLS variants", "D5, DEC-247")],
         what="Seven dependencies (malachite, a forked num-bigint-dig, num-traits, crypto-bigint, bls12_381-bls, dusk-*) become "
              "two: <code>k256</code> 0.14 with <code>arithmetic</code> + <code>schnorr</code>, and zkcrypto "
              "<code>bls12_381</code> 0.9.2. <code>sha2</code> 0.10 stays optional, for BLS only.",
         why="This is the whole supply chain of the node&#x2019;s signatures. <code>precomputed-tables</code> (k256) and "
             "<code>sqrt-table</code> / <code>alloc</code> (bls12_381) stay off: the first costs 31.7&#xA0;KB RAM and "
             "64&#x2013;97&#xA0;KB stack, the second pulls an allocator.",
         notes=["<code>experimental</code> is what exposes zkcrypto&#x2019;s hash-to-curve; RFC 9380 and the Ethereum vectors "
                "pin it.", "<code>bls</code> is reachable as a public feature, so the guards refuse it alone."],
         tips={'k256 = { version = "0.14"': "BIP-340 through k256::schnorr; pure Rust, links without an allocator.",
               'bls12_381 = { version = "0.9.2"': "zkcrypto; groups + pairings + experimental (hash-to-curve).",
               'default = ["schnorr"]': "Was schnorr-malachite, which allocated on every operation.",
               'bls = ["dep:bls12_381", "dep:sha2"]': "Private helper: both BLS variants enable it."}),
    dict(id="cr-runtests", repo="cr", file="run_tests.sh", kind="modified", title="The gate: fmt, clippy, coverage and doctests per scheme",
         new=dict(start="#!/bin/sh", end="cargo llvm-cov report --lcov --output-path ./target/lcov.info"),
         old=dict(start="cargo llvm-cov clean", end="cargo llvm-cov report --lcov --output-path ./target/lcov.info"),
         tags=[("mod", "gates per scheme", "AC4")],
         what="One loop over the three schemes runs clippy <code>-D warnings</code>, the coverage tests and the doctests; "
              "<code>cargo fmt --check</code> first; <code>set -e</code>.",
         why="<code>cargo test</code> alone tests only the default scheme. The old script ran four backends without clippy "
             "or fmt and without failing on errors. Doctests came in at review (the crate docs carry a compiled example)."),
    dict(id="cr-forbid", repo="cr", file=CR, kind="added", title="#![forbid(unsafe_code)]",
         new=dict(start="#![no_std]", end="#![forbid(unsafe_code)]"), old=dict(start="#![no_std]", end="#![no_std]"),
         tags=[("add", "no unsafe", "AC1, AC2")],
         what="The crate forbids <code>unsafe</code>.",
         why="The removed BLS backend had <code>MaybeUninit</code> code that was never Miri-checked; neither new backend "
             "needs any, so the crate drops its Miri gate (the workspace AGENTS.md says so)."),
    dict(id="cr-guards", repo="cr", file=CR, kind="modified", title="Exactly-one-scheme guards",
         new=dict(start="#[cfg(any(", end='compile_error!("`bls` is a private helper feature: enable `bls-min-sig` or `bls-min-pk`");'),
         old=dict(start="#[cfg(any(", end='compile_error!("At least one crypto implementation feature must be enabled");'),
         tags=[("mod", "one scheme per build", "D4, DEC-246")],
         what="Three <code>compile_error!</code>s: two schemes at once, none at all, and the private <code>bls</code> helper "
              "without a variant.",
         why="Every downstream crate relies on one set of size constants; two schemes in one build would be two definitions "
             "of each.",
         tips={'compile_error!("Enable exactly one of the features': "Two schemes at once.",
               'compile_error!("Enable one of the features': "No scheme.",
               'compile_error!("`bls` is a private helper feature': "bls alone selects no variant."}),
    dict(id="cr-consts", repo="cr", file=CR, kind="modified", title="Size constants per scheme",
         new=dict(start='#[cfg(feature = "schnorr")]', end="pub const PRIVATE_KEY_SIZE: usize = 32;"),
         old=dict(start='#[cfg(feature = "schnorr")]', end="pub const AGGREGATED_SIGNATURE_VARIABLE_SIZE: usize = 0;"),
         tags=[("add", "min-pk sizes", "D5, DEC-247")],
         what="The BLS constants split into a <code>bls-min-sig</code> set (48 / 96 / 50) and a new <code>bls-min-pk</code> set "
              "(96 / 48 / 98); <code>PRIVATE_KEY_SIZE = 32</code> is now shared instead of repeated per family.",
         why="These are the numbers the chain&#x2019;s layouts will be derived from in Story 6.17; today chain-types still "
             "asserts the Schnorr values.",
         tips={"pub const AGGREGATED_SIGNATURE_CONSTANT_SIZE: usize = 98;": "count u16 + a 96 B G2 signature.",
               "pub const PUBLIC_KEY_SIZE: usize = 48;": "min-pk: keys in G1, half the key array of min-sig."}),
    dict(id="cr-modules", repo="cr", file=CR, kind="modified", title="Module wiring",
         new=dict(start='#[cfg(feature = "schnorr")]', after="pub const MAX_AGGREGATED_SIGNATURE_BYTES",
                  end="pub use bls_zkcrypto_signer::{AggregatedSignature, Crypto, MultiSignature, PublicKey, Signature};"),
         old=dict(start='#[cfg(feature = "schnorr-malachite")]', end="pub use bls_bls12_381_bls_signer::Signature;"),
         squeeze=True,
         tags=[("mod", "two backends", "D3")],
         what="Four backend modules with 20 re-export lines become two modules with one re-export each; the vendored "
              "Ethereum vectors are a test-only module.",
         why="Everything above the trait is selected here: the rest of the workspace only sees <code>Crypto</code> and "
             "the four artifact types."),
    dict(id="cr-trait", repo="cr", file=CR, kind="modified", title="CryptoTrait: keys for the aggregate, proof of possession",
         segs=[dict(new=dict(start="    /// Creates a `Signature` for a message.", end="    fn sign(&self, message: &[u8]) -> Signature;"),
                    old=dict(start="    /// Creates a `Signature` for a message.", end="    fn sign(&self, message: &[u8]) -> Signature;"),
                    pre="sign"),
               dict(new=dict(start="    /// Aggregates aggregation-ready", end="    ) -> Result<AggregatedSignature, CryptoError>;"),
                    old=dict(start="    /// Aggregates multiple aggregation-ready", end="    ) -> Result<AggregatedSignature, CryptoError>;"),
                    pre="aggregate_signatures"),
               dict(new=dict(start="    /// Verifies an `AggregatedSignature`", end="    ) -> bool;"),
                    old=dict(start="    /// Verifies an `AggregatedSignature`", end="    ) -> bool;"),
                    pre="verify_aggregated_signature"),
               dict(new=dict(start="    /// Proves possession", end="    fn verify_possession(&self, public_key: &PublicKey, proof: &Signature) -> bool;"),
                    pre="prove_possession, verify_possession (added)")],
         keep_docs=True,
         tags=[("mod", "keys bind the weights", "DEC-194"), ("add", "proof of possession", "D6, DEC-248")],
         what="<code>aggregate_signatures</code> takes the signers&#x2019; serialized keys; two methods are added; the docs "
              "state the panic, the aggregation preconditions and the exact PoP separation.",
         why="The Schnorr weights must bind every key, so the aggregator needs them. The registration needs a proof that "
             "the new key&#x2019;s owner holds its secret, which is what makes BLS key aggregation rogue-key safe.",
         scrutiny=("warn", "the preconditions moved to the caller: Story 6.6 verifies every contribution before aggregating, "
                           "Story 6.7 requires distinct subgroup signers. Neither is checked here, and a repeated key is "
                           "counted twice."),
         tips={"        public_keys: &[&[u8; PUBLIC_KEY_SIZE]],": "The signers' 32 B (Schnorr) wire keys, in the order of signatures.",
               "    fn prove_possession(&self) -> Signature;": "Same size as a signature, so the registration layout is unchanged.",
               "    fn verify_possession(&self, public_key: &PublicKey, proof: &Signature) -> bool;": "The Tier 1 check."}),

    # ---- schnorr_k256_signer.rs (new) ---------------------------------------------------
    dict(id="sch-header", repo="cr", file=SCH, kind="added", title="Module doc and imports",
         new=dict(start="//! BIP-340 Schnorr signatures", end="use k256::{FieldBytes, ProjectivePoint, Scalar, U256};"),
         keep_docs=True, tags=[("add", "BIP-340 + DEC-194", "D1, DEC-235")],
         what="The module states the scheme in full: BIP-340 single signatures and the DEC-194 aggregate formulas.",
         why="This doc is the reviewer&#x2019;s spec for every card below; it matches the KB&#x2019;s crypto algorithm "
             "document."),
    dict(id="sch-consts", repo="cr", file=SCH, kind="added", title="Tags, layout and q &#x2212; 1",
         new=dict(start="/// The proof-of-possession domain tag",
                  end='    U256::from_be_hex("FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364140");'),
         keep_docs=True, tags=[("add", "domain separation", "D1, D6")],
         what="The PoP prefix, the two MoonBlokz tags and BIP-340&#x2019;s challenge tag; the aggregate&#x2019;s constant and "
              "per-signer sizes; <code>q &#x2212; 1</code> for the weight reduction.",
         why="Tags are what keep the seed, the weights and the challenge in separate hash domains.",
         scrutiny=("info", "the PoP doc states the review decision: separation by message prefix, not by challenge tag."),
         tips={'const POP_TAG: &[u8] = b"MoonBlokz/pop";': "13 ASCII bytes, unterminated; the proof signs POP_TAG || key.",
               'const CHALLENGE_TAG: &[u8] = b"BIP0340/challenge";': "The standard BIP-340 challenge, recomputed for the aggregate."}),
    dict(id="sch-types", repo="cr", file=SCH, kind="added", title="Byte-only types",
         new=dict(start="/// A BIP-340 signature, `r", end="    public_key: PublicKey,", extra=1),
         tags=[("add", "no duplicated state", "AC1")],
         what="Signatures and keys hold their bytes only; the aggregate holds <code>count</code>, <code>s</code> and up to 50 "
              "<code>r</code> values; <code>Crypto</code> holds k256&#x2019;s signing key and the serialized public key.",
         why="The trait hands out <code>&amp;[u8; N]</code> and <code>&amp;PublicKey</code>; bytes-only keeps 40 keys at "
             "about 1.3&#xA0;KB in Story 6.7, at the cost of re-lifting a key at each use (about 1&#xA0;M instructions)."),
    dict(id="sch-parse", repo="cr", file=SCH, kind="added", title="parse_signature, lift_x",
         new=dict(start="/// Parses a 64-byte BIP-340 signature", end="    VerifyingKey::from_bytes(&FieldBytes::from(*x)).ok()", extra=1),
         tags=[("add", "validation", "D1")],
         what="Signature parsing through k256 (refuses <code>r &#x2265; p</code>, <code>s &#x2265; q</code>, zero values); "
              "<code>lift_x</code> through <code>VerifyingKey::from_bytes</code> (even y).",
         why="Both are reused by the aggregate check: <code>R<sub>i</sub> = lift_x(r<sub>i</sub>)</code>."),
    dict(id="sch-tagged", repo="cr", file=SCH, kind="added", title="tagged, hash_bytes",
         new=dict(start="/// A SHA-256 state primed", end="    out", extra=1),
         tags=[("add", "BIP-340 tagged hash", "D1")],
         what="BIP-340&#x2019;s tagged hash as a streaming SHA-256 state: <code>SHA256(tag) &#x2016; SHA256(tag)</code>, then "
              "the data.",
         why="k256&#x2019;s own tagged hash is private, so the module has one; streaming avoids a concatenation buffer for "
             "40 <code>r</code> values and 40 keys.",
         scrutiny=("info", "<code>tagged_hash_matches_bip340_challenge_of_k256</code> checks this against a k256 signature.")),
    dict(id="sch-weight", repo="cr", file=SCH, kind="added", title="weight_value, scalar_from_be, weight",
         new=dict(start="/// The 32-byte big-endian value", end="    scalar_from_be(value.to_be_bytes().into()).unwrap_or(Scalar::ONE)", extra=1),
         tags=[("add", "weights in [1, q-1]", "DEC-194")],
         what="<code>w<sub>i</sub> = (int(H<sub>tag</sub>(&quot;MoonBlokz/weight&quot;, seed &#x2016; i as u32 BE)) mod "
              "(q &#x2212; 1)) + 1</code>, reduced by one conditional subtraction.",
         why="A zero weight would drop a signer from the equation; the <code>+ 1</code> excludes it.",
         scrutiny=("warn", "the <code>unwrap_or(Scalar::ONE)</code> fallback is unreachable (a value in [1, q&#x2212;1] is "
                           "always canonical); confirm the boundary table under Worked examples."),
         tips={"fn weight_value(h: U256) -> U256 {": "One subtraction suffices: 2^256 < 2(q-1).",
               "    hasher.update((index as u32).to_be_bytes());": "Fixed-width big-endian index: no trimming, unlike the old scheme."}),
    dict(id="sch-seed", repo="cr", file=SCH, kind="added", title="aggregate_seed, challenge",
         new=dict(start="/// The aggregate seed over", end="    <Scalar as Reduce<FieldBytes>>::reduce(&FieldBytes::from(hash_bytes(hasher)))", extra=1),
         tags=[("add", "binds r, keys, message", "DEC-194")],
         what="The seed hashes every <code>r</code>, then every key, then the message; the challenge is BIP-340&#x2019;s "
              "<code>e = H<sub>tag</sub>(&quot;BIP0340/challenge&quot;, r &#x2016; P &#x2016; m) mod q</code>.",
         why="Binding all nonces and all keys is what stops a signer from choosing its contribution after seeing the others "
             "(the half-aggregation security argument).",
         notes=["No signer count in the seed: it is fixed by the wire format (Project Lead, create-story 6.6)."]),
    dict(id="sch-popmsg", repo="cr", file=SCH, kind="added", title="pop_message, verify_bytes",
         new=dict(start="fn pop_message(", end="        _ => false,", extra=2),
         tags=[("add", "PoP message", "D6, DEC-248")],
         what="The 45-byte PoP message, and single-signature verification through k256&#x2019;s <code>verify_raw</code>.",
         why="<code>verify_raw</code> is the whole BIP-340 check, and the source of the ~10&#xA0;KB verify frame "
             "(inlined wNAF tables) that set the new Core 1 stack."),
    dict(id="sch-wire", repo="cr", file=SCH, kind="added", title="Signature, MultiSignature, PublicKey parsing",
         segs=[dict(new=dict(start="impl SignatureTrait for Signature {"), pre="SignatureTrait"),
               dict(new=dict(start="impl MultiSignatureTrait for MultiSignature {"), pre="MultiSignatureTrait"),
               dict(new=dict(start="impl PublicKeyTrait for PublicKey {"), pre="PublicKeyTrait")],
         tags=[("add", "exact lengths", "D1")],
         what="Each parser takes exactly its size (the old ones took &#x201C;at least&#x201D;) and validates through k256.",
         why="A key or signature that parses is one k256 accepts, so Tier&#xA0;1&#x2019;s parse failures and verification "
             "failures mean the same thing."),
    dict(id="sch-aggwire", repo="cr", file=SCH, kind="added", title="AggregatedSignature: prefix parse and serialize",
         new=dict(start="impl AggregatedSignatureTrait for AggregatedSignature {"),
         tags=[("add", "big-endian count", "D1")],
         what="<code>count u16 BE &#x2016; s &#x2016; r&#x2081; &#x2026; r<sub>k</sub></code>; <code>count = 0</code> or above "
              "50 is refused; trailing bytes are left to the caller.",
         why="Story 6.7 parses the aggregate out of the evidence payload with a late-node count after it, hence the prefix "
             "parse with <code>serialized_len</code>.",
         notes=["<code>s</code> and the <code>r</code> values are checked at verification, not at parse."]),
    dict(id="sch-sign", repo="cr", file=SCH, kind="added", title="Keys, signing and single verification",
         segs=[dict(new=dict(start="impl Crypto {"), pre="sign_bytes"),
               dict(new=dict(start="impl CryptoTrait for Crypto {", end="        verify_bytes(message, &signature.bytes, &public_key.bytes)", extra=1),
                    pre="CryptoTrait: new .. verify_signature")],
         tags=[("add", "deterministic BIP-340", "D1, FR63")],
         what="<code>sign</code> and <code>multi_sign</code> are the same deterministic BIP-340 signature "
              "(<code>sign_prehash</code>, zero auxiliary randomness); the key is k256&#x2019;s x-only key.",
         why="Deterministic signing keeps nodes reproducible; <code>sign_prehash</code> treats its input as the BIP-340 "
             "message of any length.",
         tips={'            .expect("BIP-340 signing fails only with negligible probability");':
               "k256 retries 256 auxiliary bytes; all fail only if the nonce is 0 each time (~2^-2048)."}),
    dict(id="sch-aggregate", repo="cr", file=SCH, kind="added", title="aggregate_signatures",
         new=dict(start="    fn aggregate_signatures("),
         tags=[("add", "DEC-194", "D1")],
         what="Copies the <code>r</code> values, computes the seed over them, the keys and the message, and sums "
              "<code>w<sub>i</sub>&#xB7;s<sub>i</sub></code>.",
         why="This is the proposer&#x2019;s step in Story 6.6: 1.5&#xA0;M instructions for 40 signers.",
         scrutiny=("warn", "it does not verify the contributions or lift the keys: an invalid one yields an aggregate that "
                           "never verifies. That is the documented precondition (6.6 verifies each support first)."),
         tips={"        let seed = aggregate_seed(r.iter().take(count), public_keys.iter().copied(), message);":
               "Keys as given by the caller, in signature order.",
               "            s += weight(&seed, i) * s_i;": "The only arithmetic of the aggregator."}),
    dict(id="sch-verifyagg", repo="cr", file=SCH, kind="added", title="verify_aggregated_signature",
         new=dict(start="    fn verify_aggregated_signature("),
         tags=[("add", "full point check", "D1"), ("add", "no multiscalar", "D2, DEC-244")],
         what="Recomputes seed, weights and challenges, accumulates <code>w<sub>i</sub>&#xB7;R<sub>i</sub> + "
              "(w<sub>i</sub>e<sub>i</sub>)&#xB7;P<sub>i</sub></code> one signer at a time, and checks "
              "<code>s&#xB7;G &#x2212; sum</code> is the identity.",
         why="The evidence check of Story 6.7, under <code>receive_block</code>: 1.02&#xA0;G instructions and 6.1&#xA0;KB "
             "stack for 40, where a multiscalar call would take 20&#x2013;50&#xA0;KB.",
         scrutiny=("risk", "consensus-critical: a full point equation (the negated aggregate fails), <code>s &#x2265; q</code> "
                           "and an unliftable <code>r</code> refused, <code>count</code> must equal the key count. Covered by "
                           "the <code>dec194</code> tests."),
         tips={"        let Some(s) = scalar_from_be(aggregated_signature.s) else {": "s >= q is refused here.",
               "        (ProjectivePoint::GENERATOR * s - sum).is_identity().into()": "Full point check, not an x-coordinate comparison."}),
    dict(id="sch-pop", repo="cr", file=SCH, kind="added", title="prove_possession, verify_possession",
         new=dict(start="    fn prove_possession(&self) -> Signature {", end="}"),
         tags=[("add", "PoP", "D6, DEC-248")],
         what="A BIP-340 signature over <code>&quot;MoonBlokz/pop&quot; &#x2016; key</code>, and its verification.",
         why="The registration&#x2019;s new-key signature; Tier&#xA0;1 calls <code>verify_possession</code> on every "
             "registration."),

    # ---- bls_zkcrypto_signer.rs (new) ---------------------------------------------------
    dict(id="bls-header", repo="cr", file=BLS, kind="added", title="Module doc and imports",
         new=dict(start="//! BLS12-381 signatures", end="use bls12_381::{G1Affine, G1Projective, G2Affine, G2Projective, Scalar, pairing};"),
         keep_docs=True, tags=[("add", "IETF PoP suites", "D5, DEC-247")],
         what="Both variants, their DSTs and sizes, the aggregation model (FastAggregateVerify) and its precondition.",
         why="The rogue-key safety of a plain key sum rests entirely on the proof of possession; the doc says so up front."),
    dict(id="bls-variant", repo="cr", file=BLS, kind="added", title="trait Variant: the group-dependent part",
         new=dict(start="/// The group-dependent part of a ciphersuite."),
         tags=[("add", "one generic core", "D5")],
         what="Types for the signature and key groups and their sums, the two DSTs, parsing, key derivation, signing, the "
              "pairing check and the sum operations.",
         why="The Project Lead&#x2019;s rule against duplicated logic: everything else in the module is written once and "
             "instantiated for the selected variant."),
    dict(id="bls-hash", repo="cr", file=BLS, kind="added", title="Hash to curve and point parsing",
         new=dict(start='#[cfg(feature = "bls-min-sig")]', end="    (!bool::from(point.is_identity())).then_some(point)", nth=2, extra=1),
         tags=[("add", "KeyValidate", "D6")],
         what="RFC 9380 hash to G1 / G2 with <code>ExpandMsgXmd&lt;Sha256&gt;</code>; decompression with the subgroup check, "
              "and the identity refused.",
         why="<code>from_compressed</code> accepts the infinity encoding; the explicit identity check makes parsing the "
             "suite&#x2019;s KeyValidate for keys and the same rule for signatures.",
         scrutiny=("info", "the Ethereum <code>not_in_G1</code> / <code>not_in_G2</code> points are on the curve and refused "
                           "here: that is the subgroup check under test.")),
    dict(id="bls-minsig", repo="cr", file=BLS, kind="added", title="MinSig: signatures in G1, keys in G2",
         new=dict(start="/// Signatures in G1, keys in G2.", end="}"),
         tags=[("add", "48 B signatures", "D5")],
         what="The min-sig instantiation: DSTs <code>BLS_SIG_BLS12381G1_&#x2026;</code> / <code>BLS_POP_BLS12381G1_&#x2026;</code>, "
              "pairing <code>e(&#x3C3;, g&#x2082;) = e(H(m), P)</code>.",
         why="Smaller wire artifacts (LoRa-friendly), a 96&#xA0;B key per node in RAM.",
         notes=["Two <code>pairing()</code> calls and a comparison: <code>multi_miller_loop</code> needs <code>alloc</code>."]),
    dict(id="bls-minpk", repo="cr", file=BLS, kind="added", title="MinPk: keys in G1, signatures in G2",
         new=dict(start="/// Keys in G1, signatures in G2.", end="}"),
         tags=[("add", "48 B keys", "D5")],
         what="The min-pk instantiation, with the pairing arguments in the other order.",
         why="Half the key array for RAM-bound builds; signatures and the aggregate double to 96 / 98&#xA0;B."),
    dict(id="bls-suite", repo="cr", file=BLS, kind="added", title="Suite and the byte-only types",
         segs=[dict(new=dict(start='#[cfg(feature = "bls-min-sig")]', after="/// Keys in G1, signatures in G2.", end="type Suite = MinPk;"),
                    pre="the selected variant"),
               dict(new=dict(start="/// A BLS signature in the variant", end="    public_key: PublicKey,", extra=1), pre="types")],
         tags=[("add", "bytes only", "AC2")],
         what="One <code>Suite</code> alias per build; signatures, keys and the aggregate hold compressed bytes; "
              "<code>Crypto</code> holds the secret scalar.",
         why="Same representation rule as the Schnorr side."),
    dict(id="bls-verifybytes", repo="cr", file=BLS, kind="added", title="verify_bytes",
         new=dict(start="fn verify_bytes("),
         tags=[("add", "parse then pair", "AC2")],
         what="Parses the key and the signature (KeyValidate) and runs the pairing check under a given DST.",
         why="Shared by signature verification and PoP verification; only the DST differs."),
    dict(id="bls-wire", repo="cr", file=BLS, kind="added", title="Parsing: Signature, MultiSignature, PublicKey, AggregatedSignature",
         segs=[dict(new=dict(start="impl SignatureTrait for Signature {"), pre="SignatureTrait"),
               dict(new=dict(start="impl MultiSignatureTrait for MultiSignature {"), pre="MultiSignatureTrait"),
               dict(new=dict(start="impl PublicKeyTrait for PublicKey {"), pre="PublicKeyTrait"),
               dict(new=dict(start="impl AggregatedSignatureTrait for AggregatedSignature {"), pre="AggregatedSignatureTrait")],
         tags=[("add", "validated at parse", "D6")],
         what="Exact lengths; every point validated when parsed; the aggregate is <code>count u16 BE &#x2016; point</code> with "
              "<code>count = 0</code> refused.",
         why="Unlike Schnorr, a BLS aggregate&#x2019;s point is validated at parse, so a parsed aggregate is always a "
             "subgroup point."),
    dict(id="bls-crypto", repo="cr", file=BLS, kind="added", title="Keys, signing and single verification",
         new=dict(start="impl CryptoTrait for Crypto {", end="            &signature.bytes,", extra=2),
         tags=[("add", "big-endian sk", "AC2")],
         what="The private key is the suite&#x2019;s big-endian integer, reversed for zkcrypto&#x2019;s little-endian "
              "<code>Scalar::from_bytes</code>; zero and values &#x2265; r are refused.",
         why="The I2OSP form makes keys and vectors portable to other implementations (the Ethereum and blst vectors use it)."),
    dict(id="bls-aggregate", repo="cr", file=BLS, kind="added", title="aggregate_signatures",
         new=dict(start="    /// Sums the signatures;"),
         tags=[("add", "plain sum", "AC2")],
         what="Sums the signature points; the keys are only counted. A sum that cancels to the identity is refused (review).",
         why="No key coefficients in the PoP suite: rogue-key safety comes from the verified proofs.",
         tips={"        Suite::parse_sig(&bytes).ok_or(CryptoError::InvalidSignature)?;":
               "Review fix: sigma + (-sigma) would serialize to bytes AggregatedSignature::new refuses."}),
    dict(id="bls-verifyagg", repo="cr", file=BLS, kind="added", title="verify_aggregated_signature",
         new=dict(start="    fn verify_aggregated_signature("),
         tags=[("add", "FastAggregateVerify", "AC2")],
         what="Sums the keys (each re-validated), refuses an identity sum, and runs one pairing check.",
         why="3.56&#xA0;G instructions for 40 under min-sig, most of it the 40 G2 decompressions (the deferred key cache).",
         scrutiny=("warn", "precondition: every key carries a verified proof of possession; a repeated key is not refused.")),
    dict(id="bls-pop", repo="cr", file=BLS, kind="added", title="prove_possession, verify_possession",
         new=dict(start="    /// `PopProve`", end="}"),
         tags=[("add", "PopProve / PopVerify", "D6")],
         what="<code>sk &#xB7; H<sub>pop</sub>(key)</code> under the PoP DST, and its pairing check after KeyValidate.",
         why="A different DST from ordinary signatures: no ordinary signature is a proof."),

    # ---- moonblokz-chain-types ----------------------------------------------------------
    dict(id="ct-cargo", repo="ct", file="Cargo.toml", kind="modified", title="Scheme features and sha2 0.11",
         segs=[dict(new=dict(start="[features]", end='bls-min-pk = ["moonblokz-crypto/bls-min-pk"]'),
                    old=dict(start="[features]", end='schnorr-num-bigint-dig = ["moonblokz-crypto/schnorr-num-bigint-dig"]'),
                    pre="features"),
               dict(new=dict(start="sha2 = ", end='sha2 = { version = "0.11", default-features = false }'),
                    old=dict(start="sha2 = ", end='sha2 = { version = "0.10", default-features = false }'), pre="sha2")],
         tags=[("mod", "scheme names", "D4"), ("mod", "one sha2 for Schnorr builds", "D8.3")],
         what="The three Schnorr backends become <code>schnorr</code> / <code>bls-min-sig</code> / <code>bls-min-pk</code>; "
              "<code>sha2</code> moves to 0.11, the version k256 uses.",
         why="Block hashes and k256 now share one <code>sha2</code> in a Schnorr build."),
    dict(id="ct-guard", repo="ct", file="src/lib.rs", kind="modified", title="The scheme guard and the BLS refusal",
         new=dict(start="#![no_std]", end=");", nth=2), old=dict(start="#![no_std]", end=");", nth=2),
         tags=[("mod", "BLS refused until 6.17", "D4, AC2")],
         what="No scheme is an error, as before; selecting either BLS scheme is now an explicit error naming Story 6.17.",
         why="The chain&#x2019;s wire layouts are Schnorr-sized (the size asserts below stay); a BLS build would otherwise "
             "fail with an opaque assertion."),
    dict(id="ct-newsigned", repo="ct", file=CT_TX, kind="modified", title="Registration::new_signed writes the proof",
         new=dict(start="    /// Creates and signs a registration transaction."),
         old=dict(start="    /// Creates and signs a registration transaction."), squeeze=True,
         tags=[("mod", "proof of possession", "D6, DEC-248")],
         what="The new-key signature is <code>crypto.prove_possession()</code> instead of <code>crypto.sign(new_public_key)</code>.",
         why="The builder is the one place a node makes its own registration.",
         notes=["No assert that <code>crypto</code>&#x2019;s key equals <code>new_public_key</code>: a Tier&#xA0;1 test "
                "deliberately builds a mismatched one (AC5)."],
         tips={"        let new_key_signature = crypto.prove_possession();": "Was crypto.sign(new_public_key)."}),

    # ---- the other crates' Cargo forwarding -------------------------------------------------
    dict(id="st-cargo", repo="st", file="Cargo.toml", kind="modified", title="Scheme forwarding",
         new=dict(start="[features]", end='bls-min-pk = ["moonblokz-chain-types/bls-min-pk", "moonblokz-crypto/bls-min-pk"]'),
         old=dict(start="[features]", end='schnorr-num-bigint-dig = ["moonblokz-chain-types/schnorr-num-bigint-dig", "moonblokz-crypto/schnorr-num-bigint-dig"]'),
         tags=[("mod", "scheme names", "D4")],
         what="Pure forwards to chain-types and crypto; default <code>schnorr</code>.",
         why="No storage source gates on the scheme."),
    dict(id="st-examples", repo="st", file="examples/moonblokz-storage-std-example/Cargo.toml", kind="modified",
         title="Example pins", new=dict(start="moonblokz-crypto = ", end='moonblokz-crypto = { path = "../../../moonblokz-crypto-lib", default-features = false, features = ["schnorr"] }'),
         old=dict(start="moonblokz-crypto = ", end='moonblokz-crypto = { path = "../../../moonblokz-crypto-lib", default-features = false, features = ["schnorr-crypto-bigint"] }'),
         tags=[("mod", "pinned leaf", "AC5")],
         what="Both examples pin <code>schnorr</code> (the embedded example&#x2019;s line is identical; next card).",
         why="The examples are leaves of the graph, so they pin a scheme."),
    dict(id="st-examples2", repo="st", file="examples/moonblokz-storage-embedded-example/Cargo.toml", kind="modified",
         title="Embedded example pin", new=dict(start="moonblokz-crypto = ", end='moonblokz-crypto = { path = "../../../moonblokz-crypto-lib", default-features = false, features = ["schnorr"] }'),
         old=dict(start="moonblokz-crypto = ", end='moonblokz-crypto = { path = "../../../moonblokz-crypto-lib", default-features = false, features = ["schnorr-crypto-bigint"] }'),
         tags=[("mod", "pinned leaf", "AC5")], what="The same pin for the RP2040 example.",
         why="It builds for thumbv6m release, which was checked."),
    dict(id="st-scripts", repo="st", file="scripts/check_backend_features.sh", kind="modified", title="Feature checks",
         new=dict(start="#!/usr/bin/env sh", whole=True), old=dict(start="#!/usr/bin/env sh", whole=True), squeeze=True,
         tags=[("mod", "scripts valid again", "AC5")],
         what="The checks name <code>schnorr</code> and <code>block-size-2016</code> explicitly, including the "
              "two-storage-backends negative check.",
         why="They called a <code>schnorr</code> feature storage did not define and lacked the block-size tier, so CI ran "
             "invalid commands."),
    dict(id="st-matrix", repo="st", file="scripts/run_backend_matrix.sh", kind="modified", title="Backend matrix",
         new=dict(start="#!/usr/bin/env sh", whole=True), old=dict(start="#!/usr/bin/env sh", whole=True),
         tags=[("mod", "scripts valid again", "AC5")],
         what="Both storage backends are tested with <code>schnorr,block-size-2016</code>.", why="Same reason."),
    dict(id="st-lints", repo="st", file="src/backend_memory.rs", kind="modified", title="Pre-existing clippy lints",
         segs=[dict(new=dict(start="impl<const STORAGE_SIZE: usize> Default for MemoryBackend<STORAGE_SIZE> {"), pre="Default (added)"),
               dict(new=dict(start="        let encoded = Self::serialize_record(&record);", end="        Ok(record)"),
                    old=dict(start="        let encoded = Self::serialize_record(&record);", end="        Ok(record)"),
                    pre="repair loop")],
         tags=[("mod", "clippy -D warnings", "review D4")],
         what="A <code>Default</code> impl delegating to <code>new</code>, and the repair loop as an iterator.",
         why="Review decision: the AC5 gate covers clippy in every repo; no behaviour change."),
    dict(id="cfg-cargo", repo="cfg", file="Cargo.toml", kind="modified", title="Scheme forwarding",
         new=dict(start="[features]", end='bls-min-pk = ["moonblokz-chain-types/bls-min-pk", "moonblokz-crypto/bls-min-pk"]'),
         old=dict(start="[features]", end="]", nth=3),
         tags=[("mod", "scheme names", "D4")], what="Forwards to chain-types and crypto; default <code>schnorr</code>.",
         why="The configuration crate reads the signature width and the aggregation ceiling from crypto."),
    dict(id="enc-cargo", repo="cfg", file="tools/config-encoder/Cargo.toml", kind="modified", title="The encoder pins schnorr",
         new=dict(start="graph has to agree on one", end='moonblokz-crypto = { path = "../../../moonblokz-crypto-lib", default-features = false, features = ["schnorr"] }'),
         old=dict(start="graph has to agree on one", end='moonblokz-crypto = { path = "../../../moonblokz-crypto-lib", default-features = false, features = ["schnorr-crypto-bigint"] }'),
         tags=[("mod", "Schnorr chains only", "AC5")],
         what="The host encoder founds Schnorr chains until 6.17 adds the BLS schemes and the scheme parameter.",
         why="A host tool is a leaf, so it pins."),
    dict(id="vote-cargo", repo="vote", file="Cargo.toml", kind="modified", title="Scheme forwarding; dev-dependency unpinned",
         segs=[dict(new=dict(start="[features]", end='bls-min-pk = ["moonblokz-chain-types/bls-min-pk"]'),
                    old=dict(start="[features]", end='schnorr-num-bigint-dig = ["moonblokz-chain-types/schnorr-num-bigint-dig"]'),
                    pre="features"),
               dict(new=dict(start="[dev-dependencies]", end='moonblokz-crypto = { path = "../moonblokz-crypto-lib", default-features = false }'),
                    old=dict(start="[dev-dependencies]", end='moonblokz-crypto = { path = "../moonblokz-crypto-lib", default-features = false, features = ["schnorr-crypto-bigint"] }'),
                    pre="dev-dependencies")],
         tags=[("mod", "scheme names", "D4")],
         what="Forwards through chain-types; the test-only crypto dependency no longer pins a scheme.",
         why="A pinned dev-dependency would enable two schemes in a BLS matrix leg."),
    dict(id="mp-cargo", repo="mp", file="Cargo.toml", kind="modified", title="Scheme forwarding",
         new=dict(start="default = [", end='bls-min-pk = ["moonblokz-chain-types/bls-min-pk"]'),
         old=dict(start="default = [", end='schnorr-num-bigint-dig = ["moonblokz-chain-types/schnorr-num-bigint-dig"]'),
         tags=[("mod", "scheme names", "D4")], what="Forwards through chain-types.", why="&#x2014;"),
    dict(id="mp-lints", repo="mp", file="src/lib.rs", kind="modified", title="Pre-existing clippy lints",
         segs=[dict(new=dict(start="    fn nth_own_slot(&self, n: usize) -> Option<usize> {"),
                    old=dict(start="    fn nth_own_slot(&self, n: usize) -> Option<usize> {"), pre="nth_own_slot"),
               dict(new=dict(start="    fn nth_non_own_slot(&self, n: usize) -> Option<usize> {"),
                    old=dict(start="    fn nth_non_own_slot(&self, n: usize) -> Option<usize> {"), pre="nth_non_own_slot"),
               dict(new=dict(start="    pub fn recheck_eligibility<F>("), old=dict(start="    pub fn recheck_eligibility<F>("),
                    pre="recheck_eligibility")],
         tags=[("mod", "clippy -D warnings", "review D4")],
         what="Two collapsed <code>if let &#x2026; &amp;&amp;</code> chains and a <code>.flatten()</code> loop.",
         why="Review decision; same logic. Miri <code>init_</code> passes.",
         notes=["The test module&#x2019;s complex tuple type became a local <code>type Snapshot</code> (not shown)."]),
    dict(id="bc-cargo", repo="bc", file="Cargo.toml", kind="modified", title="The scheme is chosen here, at the top",
         new=dict(start="[features]", end="]", nth=5), old=dict(start="[features]", end="]", nth=5), squeeze=True,
         tags=[("mod", "scheme names", "D4")],
         what="The blockchain forwards the scheme to vote, configuration, chain-types, crypto and storage; default "
              "<code>schnorr</code>.",
         why="The blockchain is where the whole stack&#x2019;s scheme is selected (the node takes its defaults)."),
    dict(id="bc-pop", repo="bc", file=SV, kind="modified", title="Tier 1 checks the proof of possession",
         segs=[dict(new=dict(start="/// Verifies a proof of possession for a public key given as raw bytes."),
                    pre="verify_possession_bytes (added)"),
               dict(new=dict(start="            // new_key_signature is the new key's proof of possession", end="            }"),
                    old=dict(start="            // new_key_signature proves possession", end="            }"),
                    pre="tier1_transaction_block, registration arm")],
         tags=[("mod", "registration gate", "D6, DEC-248"), ("fr", "Tier 1", "FR9")],
         what="A registration&#x2019;s new-key signature must verify as a proof of possession of its new key; malformed bytes "
              "fail closed.",
         why="Every node runs this on every admitted registration: a key enters the chain only with a proof, which is what "
             "BLS aggregation will rely on (6.17) and what the KB requires for both schemes.",
         scrutiny=("risk", "a consensus rule change: blocks made under the old rule (an ordinary signature over the key) "
                           "are now <code>InvalidNewKeySignature</code>. Nothing is deployed; the new test pins the "
                           "refusal."),
         tips={"            if !verify_possession_bytes(crypto, reg.new_public_key(), reg.new_key_signature()) {":
               "Was verify_signature_bytes(crypto, key, sig, key): an ordinary signature over the key bytes."}),
]

SEG_LABELS = {}
for _c in CARDS:
    for _seg, _lab in zip(_c.get("segs", []), SEG_LABELS.get(_c["id"], [])):
        if _lab and not _seg.get("pre"):
            _seg["pre"] = _lab

# ---- local, not version-controlled files (test_crypto, tools, node) -------------------
LOCAL = {"tc": ("test_crypto",), "tools": ("tools/footprint",), "node": ("moonblokz-node",)}

TC_CARGO_BASE = '''[package]
name = "test_crypto"
version = "0.1.0"
edition = "2024"

[[bin]]
name = "test_crypto"
path = "src/main.rs"
test = false
bench = false
doc = false

[dependencies]
cortex-m = { version = "0.7", features = ["inline-asm"] }
cortex-m-rt = "0.7"
panic-halt = "0.2"
moonblokz-crypto = { path = "../moonblokz-crypto-lib", default-features = false, features = ["schnorr-crypto-bigint"] }

[profile.release]
lto = true
opt-level = "z"
incremental = false
codegen-units = 1
debug = false
panic = "abort"

[profile.dev]
lto = true
opt-level = "z"
incremental = false
codegen-units = 1
debug = false
panic = "abort"
'''

TC_BUILD_BASE = '''use std::env;
use std::fs::File;
use std::io::Write;
use std::path::PathBuf;

fn main() {
    let out = &PathBuf::from(env::var_os("OUT_DIR").unwrap());
    File::create(out.join("memory.x"))
        .unwrap()
        .write_all(include_bytes!("memory.x"))
        .unwrap();
    println!("cargo:rustc-link-search={}", out.display());
    println!("cargo:rerun-if-changed=memory.x");
}
'''

SD_BASE = '''import re, sys
dis = open(sys.argv[1]).read().split('\\n')
fn_re = re.compile(r'^([0-9a-f]+) <(.+)>:$')
ins_re = re.compile(r'^\\s*([0-9a-f]+):\\s+(\\S+)\\s*(.*)$')
words = {}
funcs = {}  # name -> list of (addr, op, args)
cur = None
for line in dis:
    m = fn_re.match(line)
    if m:
        cur = m.group(2); funcs[cur] = []; continue
    m = ins_re.match(line)
    if m and cur:
        addr, op, args = int(m.group(1), 16), m.group(2), m.group(3)
        funcs[cur].append((addr, op, args))
        if op == '.word':
            words[addr] = int(args.split()[0], 16)
frames, edges, indirect = {}, {}, {}
for name, ins in funcs.items():
    frame = 0; lits = {}; e = set(); ind = False
    for addr, op, args in ins:
        if op == 'push':
            frame += 4 * len(args.strip('{} ').split(','))
        elif op.startswith('sub') and args.startswith('sp, #'):
            frame += int(args.split('#')[1].split()[0])
        elif op == 'ldr' and '[pc' in args:
            m = re.search(r'[;@] \\(([0-9a-f]+)', args)
            if m: lits[args.split(',')[0]] = words.get(int(m.group(1), 16))
        elif op == 'add' and args.startswith('sp, r'):
            v = lits.get(args.split(',')[1].strip())
            if v is not None:
                v = v - (1 << 32) if v & 0x80000000 else v
                if v < 0: frame += -v
        elif op in ('bl', 'b', 'b.w') or op.startswith('b') and '<' in args and op not in ('bx','blx'):
            m = re.search(r'<([^>+]+)>', args)
            if m and m.group(1) != name and m.group(1) in funcs and op == 'bl':
                e.add(m.group(1))
        if op == 'blx':
            ind = True
    frames[name] = frame; edges[name] = e; indirect[name] = ind
memo = {}
def depth(n, stack=()):
    if n in stack: return (0, ['<cycle ' + n + '>'])
    if n in memo: return memo[n]
    best = (0, [])
    for c in edges[n]:
        d = depth(c, stack + (n,))
        if d[0] > best[0]: best = d
    r = (frames[n] + best[0], [n] + best[1])
    memo[n] = r
    return r
for root in sys.argv[2:]:
    d, path = depth(root)
    print(f'== {root}: worst-case {d} B')
    for p in path:
        print(f'   {frames.get(p, 0):6}  {p[:110]}' + ('  [indirect call]' if indirect.get(p) else ''))
big = sorted(frames.items(), key=lambda kv: -kv[1])[:12]
print('== largest frames')
for n, f in big: print(f'   {f:6}  {n[:110]}')
'''


def _node_main_base(cur):
    new = ("// this is sized to the blockchain's measured peak plus ~25%: 25.1 KB\n"
           "// (`process_genesis`, k256 Schnorr) → 32 KB (architecture §8, DEC-137).\n"
           "static mut CORE1_STACK: Stack<{ 32 * 1024 }> = Stack::new();")
    old = ("// this is sized to the blockchain's measured peak: 19.2 KB plus ~25%\n"
           "// (architecture §8, DEC-137).\n"
           "static mut CORE1_STACK: Stack<{ 24 * 1024 }> = Stack::new();")
    assert cur.count(new) == 1, "node main.rs anchor"
    return cur.replace(new, old)


def _replace_once(a, b):
    def f(cur):
        assert cur.count(a) >= 1, a
        return cur.replace(a, b)
    return f


# path -> base text, or a function of the current text, or None (shown whole)
LOCAL_BASE = {
    ("tc", "Cargo.toml"): TC_CARGO_BASE,
    ("tc", "build.rs"): TC_BUILD_BASE,
    ("tc", "src/main.rs"): None,
    ("tc", "src/bin/crypto_timing.rs"): None,
    ("tools", "stack_depth.py"): SD_BASE,
    ("tools", "probe/Cargo.toml.in"): _replace_once('features = ["schnorr"] }', 'features = ["schnorr-crypto-bigint"] }'),
    ("node", "Cargo.toml"): _replace_once('features = ["backend-rp2040", "schnorr", "block-size-2016"] }',
                                          'features = ["backend-rp2040", "schnorr-crypto-bigint"] }'),
    ("node", "src/main.rs"): _node_main_base,
}


def local_rows(repo, rel, squeeze=False):
    path = os.path.join(ROOT, LOCAL[repo][0], rel)
    with open(path, encoding="utf-8") as fh:
        cur = fh.read()
    base = LOCAL_BASE[(repo, rel)]
    if base is None:
        old_text = ""
    elif callable(base):
        old_text = base(cur)
    else:
        old_text = base
    new, old = cur.rstrip("\n").split("\n"), (old_text.rstrip("\n").split("\n") if old_text else [])
    rows = classify(old, new)
    return elide_ctx(rows) if squeeze else rows


LOCAL_CARDS = [
    dict(id="tc-cargo", repo="tc", file="Cargo.toml", kind="modified", title="Scheme features and the timing binary",
         tags=[("mod", "link proof per scheme", "AC6"), ("add", "hardware timing", "D7, DEC-249")],
         what="The link proof selects its scheme by its own features; a second binary <code>crypto_timing</code> needs the "
              "<code>timing</code> feature, which pulls embassy-rp, the executor, time, <code>log</code> and "
              "<code>rp-usb-console</code> at the node&#x2019;s versions.",
         why="The no-allocator proof is per scheme; the timing build is the only way to get RP2040 numbers without a debug "
             "probe."),
    dict(id="tc-build", repo="tc", file="build.rs", kind="modified", title="Two memory layouts",
         tags=[("add", "UF2-bootable", "D7")],
         what="With <code>timing</code>, the build script writes the node&#x2019;s layout (BOOT2 at 0x10000000, flash at "
              "0x10000100) and adds <code>-Tlink-rp.x</code> for <code>crypto_timing</code>; otherwise the link-proof layout.",
         why="A UF2 of the plain link proof would not boot (no BOOT2). The link-proof layout was renamed "
             "<code>memory-link-proof.x</code>, because the linker finds a <code>memory.x</code> in the package root before "
             "the generated one.",
         notes=["Review fix: the file is read with <code>std::fs::read</code>, so the link-proof build no longer needs the "
                "node&#x2019;s repository."]),
    dict(id="tc-main", repo="tc", file="src/main.rs", kind="rewritten", title="The no-allocator link proof",
         tags=[("mod", "every trait item", "AC6")],
         what="Rewritten: 40 signers, the 40-signer aggregate with its keys, the proof of possession, and every parse and "
              "serialize item, linked without a <code>#[global_allocator]</code>. Shown whole: the previous two-signer version "
              "is not under version control.",
         why="If any backend allocated, this would not link. Text sizes: 43&#xA0;280 / 101&#xA0;276 / 103&#xA0;348&#xA0;B; no "
             "<code>__rust_alloc</code> symbol in any."),
    dict(id="tc-timing", repo="tc", file="src/bin/crypto_timing.rs", kind="added", title="crypto_timing: RP2040 timings over USB",
         tags=[("add", "hardware run", "D7, DEC-249")],
         what="Measures keygen, sign, verify, the proof of possession, multi-sign, the 40-signer aggregate and its check with "
              "the 1&#xA0;&#x3BC;s timer, all before logging; then logs <code>&lt;scheme&gt; &lt;op&gt; &lt;&#x3BC;s&gt;</code> "
              "every 10&#xA0;s, paced.",
         why="The Project Lead flashes one UF2 per scheme (BOOTSEL, then <code>/BS</code> from the console) and reads the "
             "lines in a serial terminal; the numbers replace DEC-180&#x2019;s malachite figures.",
         scrutiny=("info", "the measurement blocks the executor for minutes under BLS; the USB device may re-enumerate, the "
                           "results are logged afterwards anyway.")),
    dict(id="tools-sd", repo="tools", file="stack_depth.py", kind="modified", title="stack_depth.py: blx and tail calls",
         squeeze=True, tags=[("mod", "measured, not estimated", "AC6")],
         what="Follows <code>blx rX</code> when <code>rX</code> holds a literal function address (also through "
              "<code>mov</code> and stack spill slots) and <code>b</code> / <code>b.w</code> tail calls; lists unresolved "
              "<code>blx</code>; memoizes only complete depths.",
         why="The old tool followed <code>bl</code> only and under-reported k256 code; the stack gate decision rests on these "
             "numbers.",
         scrutiny=("warn", "a tail call is counted on top of the caller&#x2019;s frame (over-reports slightly, never under). "
                           "Remaining unresolved <code>blx</code> are two embassy functions outside the probe roots and "
                           "<code>VmHost::call</code>; the 25&#xA0;% Core 1 margin covers indirect calls by design.")),
    dict(id="tools-probe", repo="tools", file="probe/Cargo.toml.in", kind="modified", title="Probe template feature name",
         tags=[("mod", "schnorr only here", "AC6")],
         what="The probe pins <code>schnorr</code>.",
         why="The scheme-generic probe (<code>--scheme</code>, the key and support sizes) moved to Story 6.17 (review "
             "decision)."),
    dict(id="node-cargo", repo="node", file="Cargo.toml", kind="modified", title="Node storage features",
         tags=[("mod", "explicit tier", "AC5")],
         what="Storage gets <code>schnorr</code> and, explicitly, <code>block-size-2016</code> (review).",
         why="With <code>default-features = false</code> the tier otherwise arrived only through Cargo&#x2019;s feature "
             "unification."),
    dict(id="node-core1", repo="node", file="src/main.rs", kind="modified", title="CORE1_STACK 24 to 32 KiB",
         tags=[("mod", "stack gate", "DEC-137")],
         what="The Core 1 stack, which hosts the blockchain task, is 32&#xA0;KiB.",
         why="Measured peak 25&#xA0;692&#xA0;B &#xD7; 1.25 = 32&#xA0;115&#xA0;B (Project Lead).",
         scrutiny=("warn", "RAM: +8&#xA0;KiB static. The KB&#x2019;s Schnorr budget keeps about 11&#xA0;KiB margin; the "
                           "radio&#x2019;s 60&#xA0;KB is not linked yet, so the node&#x2019;s own figure does not show it.")),
]
for _c in LOCAL_CARDS:
    _c["local"] = True
CARDS += LOCAL_CARDS

_LEFT_WHY = "Doc-comment and comment hunks that no card above shows, verbatim from the diff; no behaviour changes."
LEFTOVER_DOCS = {
    ("cr", "Cargo.toml"): ("cr-left0", "", _LEFT_WHY),
    ("cr", CR): ("cr-left1", "The crate docs: the three features, the usage block, the example without "
                             "<code>fn main</code>.", _LEFT_WHY),
    ("ct", "Cargo.toml"): ("ct-left0", "", _LEFT_WHY),
    ("ct", "src/lib.rs"): ("ct-left1", "", _LEFT_WHY),
    ("ct", CT_TX): ("ct-left2", "", _LEFT_WHY),
    ("st", "Cargo.toml"): ("st-left0", "The forwarding comment names the scheme features.", _LEFT_WHY),
    ("cfg", "Cargo.toml"): ("cfg-left0", "The forwarding comment.", _LEFT_WHY),
    ("cfg", "tools/config-encoder/Cargo.toml"): ("enc-left0", "", _LEFT_WHY),
    ("vote", "Cargo.toml"): ("vote-left0", "The forwarding comment.", _LEFT_WHY),
    ("mp", "Cargo.toml"): ("mp-left0", "", _LEFT_WHY),
    ("bc", "Cargo.toml"): ("bc-left0", "The feature comment: the scheme is chosen here and forwarded.", _LEFT_WHY),
    ("bc", SV): ("sv-left", "", _LEFT_WHY),
    ("cr", "run_tests.sh"): ("cr-left2", "", _LEFT_WHY),
    ("cr", SCH): ("sch-left", "", _LEFT_WHY),
    ("cr", BLS): ("bls-left", "", _LEFT_WHY),
    ("st", "examples/moonblokz-storage-std-example/Cargo.toml"): ("st-left1", "", _LEFT_WHY),
    ("st", "examples/moonblokz-storage-embedded-example/Cargo.toml"): ("st-left2", "", _LEFT_WHY),
    ("st", "scripts/check_backend_features.sh"): ("st-left3", "", _LEFT_WHY),
    ("st", "scripts/run_backend_matrix.sh"): ("st-left4", "", _LEFT_WHY),
    ("st", "src/backend_memory.rs"): ("st-left5", "", _LEFT_WHY),
    ("st", "src/conformance.rs"): ("st-left6", "", _LEFT_WHY),
    ("vote", "src/lib.rs"): ("vote-left1", "", _LEFT_WHY),
    ("mp", "src/lib.rs"): ("mp-left1", "", _LEFT_WHY),
    ("bc", "src/api.rs"): ("bc-left1", "", _LEFT_WHY),
}
ALIGNMENT_ONLY = set()

FILE_SECTIONS = [
    ("cr", "Cargo.toml", "Two curve libraries instead of seven dependencies.", ["cr-cargo"]),
    ("cr", "run_tests.sh", "The gate per scheme.", ["cr-runtests"]),
    ("cr", CR, "Guards, constants, wiring, the trait (most additions are the cross-backend tests).",
     ["cr-forbid", "cr-guards", "cr-consts", "cr-modules", "cr-trait"]),
    ("cr", SCH, "BIP-340 through k256, the DEC-194 aggregate, the proof of possession (new file).",
     ["sch-header", "sch-consts", "sch-types", "sch-parse", "sch-tagged", "sch-weight", "sch-seed", "sch-popmsg",
      "sch-wire", "sch-aggwire", "sch-sign", "sch-aggregate", "sch-verifyagg", "sch-pop"]),
    ("cr", BLS, "Both IETF PoP variants through one generic core (new file).",
     ["bls-header", "bls-variant", "bls-hash", "bls-minsig", "bls-minpk", "bls-suite", "bls-verifybytes", "bls-wire",
      "bls-crypto", "bls-aggregate", "bls-verifyagg", "bls-pop"]),
    ("ct", "Cargo.toml", "Scheme features, <code>sha2</code> 0.11.", ["ct-cargo"]),
    ("ct", "src/lib.rs", "The BLS refusal.", ["ct-guard"]),
    ("ct", CT_TX, "The registration builder.", ["ct-newsigned"]),
    ("st", "Cargo.toml", "Forwarding.", ["st-cargo"]),
    ("st", "examples/moonblokz-storage-std-example/Cargo.toml", "Pin.", ["st-examples"]),
    ("st", "examples/moonblokz-storage-embedded-example/Cargo.toml", "Pin.", ["st-examples2"]),
    ("st", "scripts/check_backend_features.sh", "CI feature checks.", ["st-scripts"]),
    ("st", "scripts/run_backend_matrix.sh", "CI matrix.", ["st-matrix"]),
    ("st", "src/backend_memory.rs", "Clippy (review); its test lines are not shown.", ["st-lints"]),
    ("cfg", "Cargo.toml", "Forwarding.", ["cfg-cargo"]),
    ("cfg", "tools/config-encoder/Cargo.toml", "The encoder pin.", ["enc-cargo"]),
    ("vote", "Cargo.toml", "Forwarding (vote&#x2019;s <code>lib.rs</code> change is two test comments).", ["vote-cargo"]),
    ("mp", "Cargo.toml", "Forwarding.", ["mp-cargo"]),
    ("mp", "src/lib.rs", "Clippy (review).", ["mp-lints"]),
    ("bc", "Cargo.toml", "The scheme selection.", ["bc-cargo"]),
    ("bc", SV, "The proof-of-possession gate (one test added); <code>api.rs</code> changes are all test code.", ["bc-pop"]),
    ("tc", "Cargo.toml", "Local: the link proof and the timing build.", ["tc-cargo"]),
    ("tc", "build.rs", "Local.", ["tc-build"]),
    ("tc", "src/main.rs", "Local.", ["tc-main"]),
    ("tc", "src/bin/crypto_timing.rs", "Local (new).", ["tc-timing"]),
    ("tools", "stack_depth.py", "Local.", ["tools-sd"]),
    ("tools", "probe/Cargo.toml.in", "Local.", ["tools-probe"]),
    ("node", "Cargo.toml", "Local, uncommitted (the node repo is pending).", ["node-cargo"]),
    ("node", "src/main.rs", "Local, uncommitted.", ["node-core1"]),
]

TEST_ROWS = [
    ("bip340_verification_vectors", "crypto lib.rs", "BIP-340 verification (AC1, AC4)",
     "All 19 official vectors through the trait; a parse failure counts as invalid (5 and 14 at <code>PublicKey::new</code>, "
     "12 and 13 at <code>Signature::new</code>)."),
    ("bip340_signing_through_the_trait", "crypto lib.rs", "deterministic signing (AC1)",
     "Vectors 0 and 15&#x2013;18 (zero auxiliary randomness) produce the official signatures."),
    ("pinned_aggregate_vector", "schnorr_k256_signer.rs", "the aggregate&#x2019;s bytes (AC1)",
     "Keys <code>[1;32]</code>, <code>[2;32]</code>, message <code>Hello, world!</code>: exactly the 98 bytes of the figure "
     "above; it verifies."),
    ("weight_reduction_boundaries", "schnorr_k256_signer.rs", "weights in [1, q&#x2212;1] (AC1)",
     "<code>q&#x2212;2</code>, <code>q&#x2212;1</code>, <code>q</code>, <code>2<sup>256</sup>&#x2212;1</code> and 0."),
    ("tagged_hash_matches_bip340_challenge_of_k256", "schnorr_k256_signer.rs", "our tagged hash (AC1)",
     "A k256 signature satisfies <code>s&#xB7;G &#x2212; e&#xB7;P = R</code> with our <code>challenge</code>."),
    ("lift_x_refuses_off_curve_and_out_of_range_x", "schnorr_k256_signer.rs", "unliftable r (AC1)",
     "x = 5 (non-residue) and x &#x2265; p are refused; x = 1 lifts."),
    ("dec194::*", "crypto lib.rs", "aggregate refusals (AC1)",
     "Big-endian layout; the negated aggregate, <code>s &#x2265; q</code>, an unliftable <code>r</code> and a changed message "
     "are refused."),
    ("aggregate_verification_refuses_&#x2026;_wrong_order", "crypto lib.rs", "keys and order (AC3)",
     "A wrong key or a dropped signer fails; for Schnorr, a swapped order fails and the matching order passes."),
    ("aggregate_refuses_a_key_count_mismatch", "crypto lib.rs", "keys passed (AC3)", "Two signatures, one key: error."),
    ("aggregated_signature_refuses_a_zero_count", "crypto lib.rs", "count = 0 (AC1, AC2)",
     "A valid aggregate parses; with only its count zeroed it is refused (isolated at review)."),
    ("possession_round_trip, &#x2026;_refuses_another_keys_proof, &#x2026;_is_not_an_ordinary_signature", "crypto lib.rs",
     "proof of possession (AC3)", "A proof verifies for its key, through parsing and on another verifier; not for another "
     "key; an ordinary signature over the key bytes is not a proof and vice versa."),
    ("schnorr_possession_is_separated_by_message", "crypto lib.rs", "the documented limit (review)",
     "An ordinary Schnorr signature over <code>&quot;MoonBlokz/pop&quot; &#x2016; key</code> is a valid proof."),
    ("min_sig / min_pk_matches_the_blst_cross_check", "bls_zkcrypto_signer.rs", "independent implementation (AC2)",
     "<code>sk = 7</code>: key, signature and proof equal <code>blst</code>&#x2019;s (one-off cross-check, pinned)."),
    ("ethereum_sign / verify / fast_aggregate_verify_vectors", "bls_zkcrypto_signer.rs", "Ethereum vectors (AC2, review)",
     "All cases of <code>ethereum/bls12-381-tests</code> v0.1.2 under min-pk: 10 sign, 29 verify, 12 fast-aggregate-verify "
     "(through this crate&#x2019;s aggregate format)."),
    ("ethereum_deserialization_vectors", "bls_zkcrypto_signer.rs", "KeyValidate and the subgroup check (AC2, review)",
     "The G1 / G2 deserialization cases under both variants; the identity is refused; the not-in-subgroup points are "
     "asserted on-curve."),
    ("hash_to_g1 / hash_to_g2_matches_rfc9380", "bls_zkcrypto_signer.rs", "hash to curve (AC2)",
     "RFC 9380 J.9.1 and J.10.1, empty message and <code>abc</code>."),
    ("identity_and_garbage_keys_are_refused, private_keys_are_big_endian_and_bounded", "bls_zkcrypto_signer.rs",
     "parsing and keys (AC2)", "Compressed identity and zero bytes refused; <code>sk</code> 0 and &#x2265; r refused; "
     "<code>sk = 1</code> gives the generator."),
    ("a_signature_does_not_verify_under_the_pop_dst", "bls_zkcrypto_signer.rs", "PoP DST (AC3)",
     "An ordinary signature over the key is not a proof; the proof is."),
    ("aggregate_of_forty_verifies_and_a_missing_key_fails", "bls_zkcrypto_signer.rs", "aggregation (AC2)",
     "40 signers verify; 39 keys or another message fail."),
    ("an_aggregate_that_cancels_to_the_identity_is_refused", "bls_zkcrypto_signer.rs", "identity sum (review)",
     "<code>&#x3C3;</code> and <code>&#x2212;&#x3C3;</code> do not aggregate."),
    ("tier1_rejects_ordinary_signature_as_proof_of_possession", "blockchain staged_validation.rs", "Tier 1 PoP gate (AC5)",
     "A registration whose new-key signature is the key&#x2019;s ordinary signature over its own bytes is "
     "<code>InvalidNewKeySignature</code>."),
]

CHANGED_TESTS = [
    "<b>crypto-lib:</b> the 18 existing cross-backend tests (<code>test_basic</code> &#x2026; "
    "<code>test_aggregated_signature_empty_public_keys</code>) pass keys to <code>aggregate_signatures</code>; an empty "
    "aggregate no longer verifies; the BLS aggregate tests do not assert an order. The crypto-bigint regression vector is "
    "gone (replaced by the BIP-340 vectors).",
    "<b>Vendored vectors:</b> <code>src/bls_eth_vectors.rs</code> (552 lines, test-only module) holds the Ethereum cases with "
    "source, release and commit.",
    "<b>blockchain <code>api.rs</code>:</b> all test code &#x2014; <code>NoCrypto</code> implements the new trait items "
    "(construction tests never call them), and two registration helpers sign with <code>prove_possession()</code>. No "
    "fixture needed re-deriving: no test pins a value derived from a signature.",
    "<b>vote <code>lib.rs</code>:</b> two test comments; <b>storage</b> <code>conformance.rs</code> / <b>mempool</b> tests: "
    "clippy fixes; <b>markdown:</b> crypto-lib README / AGENTS.md, storage README (not shown).",
]

OPEN = [
    "<b>Story 6.17</b> (BLS on the chain): wire layouts derived from the scheme&#x2019;s constants, the "
    "<code>signature_scheme</code> chain parameter, BLS RP2040 profiles with their own Core 1 (min-pk signing takes "
    "41&#xA0;KB of stack), the scheme-generic footprint probe, the three-scheme test matrix.",
    "<b>Story 6.6</b>: the proposer verifies every support before aggregating, and passes the keys in rank order; refresh "
    "its stack figures from this page.",
    "<b>Story 6.7</b>: the evidence check requires distinct subgroup signers before "
    "<code>verify_aggregated_signature</code>.",
    "<b>The hardware run (DEC-249)</b>: flash the three <code>crypto_timing</code> UF2s; the numbers replace DEC-180 and the "
    "QEMU estimates in the KB.",
    "<b>Deferred</b>: the LRU / validated-key cache, BLS secret zeroization, the <code>__aeabi_lmul</code> override, "
    "<code>bls12_381</code> 0.9.x advisories; <code>moonblokz-lib</code> does not build (pre-existing).",
    "<b>Merge order</b>: moonblokz-info&#xA0;#73 (ratification) &#x2192; crypto-lib&#xA0;#2 &#x2192; chain-types&#xA0;#6 "
    "&#x2192; configuration&#xA0;#8, storage&#xA0;#6, vote&#xA0;#8, mempool&#xA0;#4 &#x2192; blockchain&#xA0;#35 &#x2192; "
    "moonblokz-info&#xA0;#74 (built status, retarget to <code>main</code> after #73).",
]

CHECKLIST = [
    "<b>The aggregate equation.</b> <code>verify_aggregated_signature</code> recomputes the seed from the parsed "
    "<code>r</code> values and the caller&#x2019;s keys, and checks a full point equation; confirm nothing in it compares "
    "x-coordinates only, and that <code>count</code> must equal the key count.",
    "<b>Who verifies the contributions.</b> <code>aggregate_signatures</code> neither verifies nor deduplicates. Is it "
    "acceptable that one bad support makes the proposer&#x2019;s aggregate fail without saying which (6.6 verifies each "
    "first)?",
    "<b>The Schnorr PoP limit.</b> The proof is separated by message prefix. Spot-check the claim that no MoonBlokz-signed "
    "preimage can be exactly <code>&quot;MoonBlokz/pop&quot; &#x2016; key</code> (supports are also 45&#xA0;B, but start with "
    "<code>MBSUP</code>).",
    "<b>The Tier 1 rule change.</b> Old-rule registrations are now invalid. Is &#x201C;nothing is deployed&#x201D; still "
    "true for every test network?",
    "<b>The stack gate.</b> 25&#xA0;692&#xA0;B &#xD7; 1.25 = 32&#xA0;115&#xA0;B &#x2264; 32&#xA0;768&#xA0;B leaves 653&#xA0;B. "
    "Any blockchain growth in Epics 6&#x2013;10 that adds to <code>process_genesis</code>&#x2019;s path re-opens it.",
    "<b>BLS KeyValidate.</b> Both <code>g1_from_bytes</code> and <code>g2_from_bytes</code> refuse the identity after "
    "<code>from_compressed</code>; the aggregate refuses an identity sum on both sides.",
    "<b>Endianness.</b> The aggregate&#x2019;s count and values are big-endian, unlike the workspace&#x2019;s little-endian "
    "wire integers (D1). Fine for 6.7&#x2019;s parse, which reads the aggregate as one blob?",
    "<b>The experimental feature.</b> zkcrypto&#x2019;s hash-to-curve sits behind <code>experimental</code>; RFC 9380 and the "
    "Ethereum vectors pin it. Enough, given 0.9.2&#x2019;s recency?",
    "<b>The timing build.</b> Flash a UF2 and confirm the log lines appear; the numbers are DEC-249&#x2019;s input.",
]


def owner(repo):
    return REPOS[repo][0] if repo in REPOS else LOCAL[repo][0]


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
           '<li><a href="#removed">Removed files</a></li>',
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
    return ('<div class="budget"><div class="bar">%s</div><div class="legend">%s</div>'
            '<p class="note">Of the +%d added lines (all seven repositories), only the <b>logic</b> slice is rendered as '
            'diffs below (Rust, <code>Cargo.toml</code> and the shell scripts). Long doc-comments are elided behind an '
            'ellipsis marker, test code and the vendored vectors are tabulated rather than shown, the unchanged middle of a '
            'long item is replaced by a marker line, and the markdown docs are not shown. The %d removed lines of the four '
            'old backends are listed under Removed files, not shown line by line.</p></div>'
            % (segs, legend, total, _REMOVED_LINES))


def kib(n):
    return "%.1f KiB" % (n / 1024.0)


def _fp():
    with open(FOOTPRINT_JSON, encoding="utf-8") as fh:
        return json.load(fh)


def footprint_html():
    fp = _fp()
    b, a = fp["before"], fp["after"]
    rows = [("Binary size (flash, estimated node)", b["estimate"]["flash"], a["estimate"]["flash"]),
            ("RAM without stack (static, estimated node)", b["estimate"]["ram_other"], a["estimate"]["ram_other"]),
            ("Stack: Core 1 reservation (blockchain task)", b["estimate"]["stack_reserved"], a["estimate"]["stack_reserved"]),
            ("Stack: blockchain worst-case peak", b["estimate"]["stack_peak"], a["estimate"]["stack_peak"])]
    for entry in ("receive_block", "initialize_from_storage", "process_genesis", "on_tick", "receive_support"):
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
    fp = _fp()
    b, a = fp["before"], fp["after"]
    return (a["blockchain"]["flash"] - b["blockchain"]["flash"], a["node"]["flash"] - b["node"]["flash"],
            a["blockchain"]["ram"] - b["blockchain"]["ram"], a["estimate"]["stack_peak"])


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
                   % (t, esc(f), ac, w) for t, f, ac, w in TEST_ROWS)


def removed_rows():
    return "".join('<tr><td class="mono">%s/%s</td><td class="num">&#x2212;%d</td><td>%s</td></tr>'
                   % (esc(REPOS[k][0]), esc(r), numstat(k, r)[1], why) for k, r, why in REMOVED)


def diagrams_html(diagrams):
    out = []
    for did, title, src, cap in diagrams:
        if src.startswith("HTML:"):
            out.append('<figure class="dia" id="%s"><figcaption class="dia-h">%s</figcaption>'
                       '%s<figcaption class="dia-c">%s</figcaption></figure>'
                       % (did, title, src[5:].replace("__STACKROWS__", _stack_rows()), cap))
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
table.fp{max-width:760px}
td.num,th.num{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
td.grow{color:var(--warn);font-weight:600}td.shrink{color:var(--ok);font-weight:600}td.flat{color:var(--muted)}
.pill.removed{color:var(--risk);border-color:var(--del-edge)}
.pill.rewritten{color:var(--warn);border-color:var(--warn)}
.seg.md{background:var(--warn)}.lg i.md{background:var(--warn)}
aside .side-h{overflow-wrap:anywhere}
.state.dismissed{color:var(--muted)}
table.sites td.ok{color:var(--ok)}table.sites td.no{color:var(--risk)}table.sites td.loc{color:var(--warn)}
.hex{font-family:var(--mono);font-size:.8em;cursor:help;border-bottom:1px dotted var(--faint)}
.flow{display:grid;grid-template-columns:repeat(7,minmax(128px,1fr));gap:6px;min-width:930px}
.fl{border:1px solid var(--border);border-radius:4px;background:var(--surface);padding:8px 9px;font-size:.78rem;line-height:1.4;
  display:flex;flex-direction:column;gap:3px;cursor:help}
.fl b{font-size:.86rem}
.fl .bd{display:block}
.fl code{overflow-wrap:anywhere}
#api td:first-child{min-width:190px}
.fl .st{font-family:var(--mono);font-size:.7rem;color:var(--faint);text-transform:uppercase;letter-spacing:.06em}
.fl .who{font-size:.72rem;color:var(--muted)}
.fl .cost{margin-top:auto;font-family:var(--mono);font-size:.72rem;color:var(--muted);border-top:1px dashed var(--border);padding-top:4px}
.fl.here{background:var(--accent-soft);border-color:var(--accent)}
.fl.prev{background:var(--surface)}
.fl.next{background:var(--surface2);border-style:dashed}
.strip-legend i.f-here{background:var(--accent-soft);border-color:var(--accent)}
.strip-legend i.f-prev{background:var(--surface)}
.strip-legend i.f-next{background:var(--surface2);border-style:dashed}
.pipe{display:grid;grid-template-columns:repeat(5,minmax(170px,1fr));gap:6px;min-width:900px}
.pp{border:1px solid var(--border);border-radius:4px;background:var(--surface);padding:8px 10px;font-size:.78rem;line-height:1.5}
.pp b{display:block;font-size:.84rem;margin-bottom:3px}
.pp.here{background:var(--accent-soft);border-color:var(--accent)}
.bytes-h{font-size:.84rem;font-weight:600;margin:14px 0 6px}
.bytes{display:flex;gap:4px;min-width:600px}
.bf{flex:1 1 0;border:1px solid var(--border);border-radius:4px;background:var(--surface);padding:6px 5px 5px;
  font-family:var(--mono);font-size:.76rem;text-align:center;line-height:1.3;font-variant-numeric:tabular-nums;cursor:help}
.bf:nth-child(1){flex:0 0 90px}
.bf b{display:block;font-size:.78rem}.bf small{display:block;color:var(--muted);font-size:.68rem}
.bf .ex{display:block;color:var(--ink);font-size:.7rem;margin-top:3px}
.bf.chg{background:var(--add-bg);border-color:var(--add-edge)}
.bf.mov{background:var(--accent-soft);border-color:var(--accent)}
.sbars{min-width:640px;display:flex;flex-direction:column;gap:8px}
.sb{display:grid;grid-template-columns:200px 1fr 150px;gap:10px;align-items:center;font-size:.8rem}
.sbt{position:relative;height:22px;background:var(--surface2);border:1px solid var(--border);border-radius:3px}
.sbt i{position:absolute;top:0;bottom:0;left:0;display:block}
.sbt i.new{background:var(--warn);opacity:.35;border-right:2px solid var(--warn)}
.sbt i.old{background:var(--accent);opacity:.55;z-index:1}
.sbt i.core{left:auto;width:0;border-left:2px solid var(--ok);z-index:2}
.sbt i.gate{left:auto;width:0;border-left:2px dashed var(--risk);z-index:2}
.sbn{font-family:var(--mono);font-size:.76rem;color:var(--muted);white-space:nowrap}
.strip-legend i.s-old{background:var(--accent);opacity:.55}
.strip-legend i.s-new{background:var(--warn);opacity:.35}
.strip-legend i.s-core{background:none;border:none;border-left:2px solid var(--ok);border-radius:0}
.strip-legend i.s-gate{background:none;border:none;border-left:2px dashed var(--risk);border-radius:0}
"""

BODY = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.16 review</title>
__CSS__
</head>
<body>
<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">Story 6.16 &#xB7; crypto backends for the node &#x2014; k256 Schnorr with DEC-194, zkcrypto BLS,
      the allocating backends retired</p>
    <h1>Every node signs and verifies with established, allocation-free curve libraries; keys enter the chain only with a
      proof of possession</h1>
    <p class="prose"><b>Schnorr</b> is now standard BIP-340 through <code>k256</code> 0.14 (32&#xA0;B x-only keys, 64&#xA0;B
      signatures, deterministic), with the DEC-194 half-aggregate built on top: weights bound to every nonce, every key and
      the message, one full point check, no multiscalar call. <b>BLS</b> is the IETF proof-of-possession suite on zkcrypto
      <code>bls12_381</code>, in both size variants (<code>bls-min-sig</code>, <code>bls-min-pk</code>) through one generic
      core. <b>The trait</b> passes the signers&#x2019; keys to <code>aggregate_signatures</code> and gains
      <code>prove_possession</code> / <code>verify_possession</code>; the registration builder writes the proof and Tier&#xA0;1
      checks it. <b>Features</b> name the scheme, are forwarded through every crate, and chain-types refuses BLS until
      Story 6.17. <b>Removed:</b> the malachite, num-bigint-dig and crypto-bigint Schnorr backends and the forgeable BLS
      backend. <b>Measured:</b> no allocator in any scheme; the k256 verify frame raised the blockchain&#x2019;s stack peak, so
      Core 1 grew to 32&#xA0;KiB.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the two figures under <a href="#essence">What this story is</a>;
      then the consensus-relevant cards &#x2014; <a href="#sch-verifyagg">the aggregate check</a>,
      <a href="#sch-aggregate">the aggregator</a>, <a href="#sch-weight">the weights</a>, <a href="#bc-pop">the Tier&#xA0;1
      proof check</a>, <a href="#bls-hash">BLS KeyValidate</a>, <a href="#cr-trait">the trait&#x2019;s preconditions</a>; then
      the <a href="#d-stack">stack gate</a> and <a href="#node-core1">the Core 1 change</a>. The Cargo cards are quick. The
      scrutiny boxes sit on the load-bearing ones.</div>
    <p class="prose dim" style="margin-top:14px">Branches <code>story-6-16-crypto-backends</code> against <code>main</code>,
      including the code-review patches: __BRANCHES__. Local, not version-controlled: <code>test_crypto</code>,
      <code>tools/footprint</code>, <code>moonblokz-node</code> (diffed against their recorded pre-story text). The
      knowledge-base changes (ratification of DEC-235 and DEC-244..250, the built status, the DEC-137 amendment) are
      moonblokz-info #73 and #74, not shown as diffs.</p>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">Measured by <code>tools/footprint/footprint.py --base</code> with all seven repositories at
      <code>main</code> (the base side built with its own feature names and the node&#x2019;s old 24&#xA0;KiB Core 1): the
      <code>moonblokz-node</code> release firmware plus the blockchain&#x2019;s flash and static RAM from the footprint probe at
      the architecture &#xA7;5 defaults (the node does not instantiate the blockchain yet, so these are estimates); stack is
      the Core 1 reservation and the probe&#x2019;s worst-case path per API entry point. Of the flash change, the blockchain
      probe accounts for __BCFLASH__ (the k256 and BIP-340 code replacing crypto-bigint) and the node image for __NODEFLASH__.
      The blockchain&#x2019;s static RAM changes by __BCRAM__. The +8&#xA0;KiB of Core 1 is the stack gate&#x2019;s decision,
      below; every verify-carrying entry point grew by about 6.3&#xA0;KiB (the k256 verify frame).</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Metric</th><th class="num">Before</th><th class="num">After</th><th class="num">Change</th></tr></thead>
      <tbody>__FOOTPRINT__</tbody></table></div>
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <p class="prose">One key&#x2019;s path through the chain, and the aggregate at its centre, with real values. Hover a box
      or a value for the code and the full bytes.</p>
    __DIAGRAMS_TOP__
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">Eight story decisions ratified by the Project Lead on 2026-11-16 (DEC-235, DEC-244..250); D9&#x2013;D13,
      BLS on the chain, moved to Story 6.17. One more came during dev-story, when the stack gate failed (the DEC-137
      amendment), and four at code review (in the findings below).</p>
    __RULINGS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">The trait changes by one parameter and two methods; the rest is representation, wire form and the
      feature set.</p>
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
    <p class="prose">One BMAD <code>code-review</code> pass, 2026-11-16, three layers &#x2014; Blind Hunter, Edge Case
      Hunter, Acceptance Auditor &#x2014; over all seven repositories and the local files. Four decisions (all resolved as
      recommended), nineteen patches (all applied, grouped below), two deferrals, fifteen dismissed.</p>
    __FINDINGS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <p class="prose">Mechanism details next to the code they explain: the proof of possession, sizes, costs, the stack
      gate, the feature graph and the weight reduction.</p>
    __DIAGRAMS_LOW__
  </section>

  <section class="b" id="removed">
    <h2>Removed files</h2>
    <p class="prose">Deleted whole, with their dependencies (D3). Shown as a table, not as __REMOVEDLINES__ red lines. The
      crate&#x2019;s 23 stale <code>docs/</code> files are also gone (D8.1).</p>
    <div class="scroll"><table>
      <thead><tr><th>File</th><th class="num">Lines</th><th>What it was, and why it went</th></tr></thead>
      <tbody>__REMOVEDROWS__</tbody></table></div>
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the changed item as a diff against <code>main</code> (or, for the local files, against
      their recorded pre-story text). Lines carrying a <span style="color:var(--accent)">&#x25CF;</span> have a hover note;
      an italic <span style="color:var(--faint)">&#x22EF;</span> line marks elided doc-comments, an unchanged stretch, or
      where a segment comes from. Not carded: test modules and the vendored vectors (listed under Tests) and markdown docs.
      The generator fails if a changed production line &#x2014; Rust, <code>Cargo.toml</code> or shell &#x2014; is on no
      card.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">crypto-lib: 38 (<code>schnorr</code>), 35 (<code>bls-min-sig</code>), 38 (<code>bls-min-pk</code>) plus
      the doctest per scheme; blockchain 429 &#x2192; 430; chain-types 87 + 9, configuration 67 + 1 and encoder 24, storage
      23 + 7, vote 58, mempool 33, unchanged. Miri <code>init_</code>: blockchain 6, mempool 2, vote 2. The tables list the
      new tests.</p>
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

  <footer>Generated by <code>story-6-16-review.gen.py</code> from git objects only for the seven repositories
    (<code>git show</code> of each base and the story branches) and from disk for the three local places; the footprint
    comes from <code>story-6-16-review.footprint.json</code>, the costs from <code>6-16-crypto-eval/final/</code>. Re-run it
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
    bc_flash, node_flash, bc_ram, peak = footprint_parts()
    fp = _fp()
    assert fp["after"]["estimate"]["stack_reserved"] >= 1.25 * peak, "the stack gate"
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
        ("__BCFLASH__", signed(bc_flash)),
        ("__NODEFLASH__", signed(node_flash)),
        ("__BCRAM__", signed(bc_ram)),
        ("__DIAGRAMS_TOP__", diagrams_html(DIAGRAMS_TOP)),
        ("__DIAGRAMS_LOW__", diagrams_html(DIAGRAMS_LOW)),
        ("__RULINGS__", rulings_html()),
        ("__APIROWS__", api_rows()),
        ("__ACROWS__", ac_rows()),
        ("__FINDINGS__", findings_html()),
        ("__REMOVEDLINES__", "%d" % _REMOVED_LINES),
        ("__REMOVEDROWS__", removed_rows()),
        ("__FILESECS__", file_sections(cards)),
        ("__TESTROWS__", test_rows()),
        ("__CHANGED__", li(CHANGED_TESTS)),
        ("__OPEN__", li(OPEN)),
        ("__CHECKLIST__", checklist_html()),
        ("__BRANCHES__", branches),
    ]:
        page = page.replace(token, value)
    leftover = [t for t in ("__CSS__", "__STACKROWS__", "__FILESECS__") if t in page]
    assert not leftover, leftover
    non_ascii = sorted({hex(ord(c)) for c in page if ord(c) > 127})
    if non_ascii:
        raise SystemExit("non-ASCII glyphs in output: %s" % non_ascii)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("wrote %s (%.1f KB, pure ASCII, %d cards)" % (OUT, os.path.getsize(OUT) / 1024, len(CARDS)))


if __name__ == "__main__":
    build()
