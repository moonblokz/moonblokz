#!/usr/bin/env python3
"""Story 6.6 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, the two essence figures worked through on a
real test fixture (true numbers, printed by a temporary test that was removed
again), the footprint measured by the tool, an AC/test traceability table and a
reviewer checklist. Output is a pure-ASCII local file; it is never uploaded.

Three repositories change in this story, each on `story-6-6-approval-evidence`
against the Story 6.17 merge commit. Both sides of every file are read with
`git show <ref>:<path>`, never from a working tree.

The footprint panel reads three measurements by `tools/footprint/footprint.py`:

    story-6-6-review.base.footprint.json   --json --base <three repos>=<6.17 merges> (schnorr)
    story-6-6-review.footprint.json        --json --scheme bls-min-sig / bls-min-pk (after only)
    story-6-17-review.footprint.json       the BLS "before" (the 6.17 page's measurement)

    python3 story-6-6-review.gen.py   ->   story-6-6-review.html
"""
import difflib
import json
import html
import os
import re
import subprocess

ROOT = __file__.rsplit("/", 1)[0]
BRANCH = "story-6-6-approval-evidence"
REPOS = {
    "ct": ("moonblokz-chain-types", "1071a34", "37f1bf8"),
    "vote": ("moonblokz-vote", "fd61cde", "2da63a2"),
    "bc": ("moonblokz-blockchain", "043ee83", "1d8756b"),
}
PRS = {"ct": 8, "vote": 10, "bc": 37}
LOCAL = {}


def git(repo, *args):
    return subprocess.run(["git"] + list(args), cwd=os.path.join(ROOT, REPOS[repo][0]),
                          capture_output=True, text=True, check=True).stdout


HEADS = {k: v[1] for k, v in REPOS.items()}
BASES = {k: v[2] for k, v in REPOS.items()}
for _k in REPOS:
    # The stated head is the pushed story branch; the base is its fork point.
    assert git(_k, "rev-parse", "origin/" + BRANCH).strip().startswith(HEADS[_k]), _k
    assert git(_k, "merge-base", BASES[_k], HEADS[_k]).strip().startswith(BASES[_k]), _k
OUT = os.path.join(ROOT, "story-6-6-review.html")
FOOTPRINT_JSON = os.path.join(ROOT, "story-6-6-review.footprint.json")
BASE_FOOTPRINT_JSON = os.path.join(ROOT, "story-6-6-review.base.footprint.json")
PREV_FOOTPRINT_JSON = os.path.join(ROOT, "story-6-17-review.footprint.json")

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

CT_B = "src/block.rs"
VL = "src/lib.rs"
API = "src/api.rs"
APR = "src/approval.rs"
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


CARDS = [
    # ---- moonblokz-chain-types ------------------------------------------------------------
    dict(id="ct-lib", repo="ct", file="src/lib.rs", kind="modified", title="Re-exports: the view, the layout constants, <code>approval_fixed_size</code>",
         new=dict(start="pub use block::{", end="};"), old=dict(start="pub use block::{", end="};"),
         tags=[("add", "one layout statement", "code review P4: the writer shares the framing's constants")],
         what="<code>ApprovalView</code>, <code>approval_fixed_size</code> and six <code>APPROVAL_*</code> constants join the "
              "crate&#x2019;s public surface.",
         why="The blockchain writes the evidence payload with the same offsets and the same fixed-size formula the framing "
             "reads it with; the code review moved the writer&#x2019;s hard-coded offsets 0 / 8 / 12 onto these exports."),
    dict(id="ct-imports", repo="ct", file=CT_B, kind="modified", title="Crypto constants imported",
         new=dict(start="use moonblokz_crypto::", end="};"), old=dict(start="use moonblokz_crypto::", end="use moonblokz_crypto::{CryptoTrait, SIGNATURE_SIZE, SignatureTrait};"),
         tags=[("mod", "aggregate sized by the scheme")],
         what="The aggregate&#x2019;s constant and per-signer sizes and <code>MAX_AGGREGATED_SIGNATURES</code>.",
         why="Every size in the evidence layout comes from the crypto crate, so one code path serves Schnorr and both BLS "
             "variants (Story 6.17&#x2019;s derived layouts)."),
    dict(id="ct-consts", repo="ct", file=CT_B, kind="added", title="The evidence layout, stated once: constants and <code>approval_fixed_size</code>",
         new=dict(start="/// Offset of the approval evidence's signer bitmap", end="}"), keep_docs=True,
         tags=[("add", "evidence wire layout", "DEC-195 as amended by DEC-241 (bitmap kept) and DEC-242 (late_count u16)"),
               ("add", "m fits a u8", "code review P5")],
         what="Prefix 13&#xA0;B (<code>supporter_vote_sum u64 &#x2016; deviation_sequence u32 &#x2016; m u8</code>), the "
              "<code>&#x2308;m/8&#x2309;</code>-byte signer bitmap, the aggregate, a <code>u16</code> late count, then "
              "8-byte late entries. <code>APPROVAL_MAX_SUBGROUP = 2&#xB7;MAX_AGGREGATED_SIGNATURES &#x2212; 1</code> "
              "(99) with a compile-time bound <code>&#x2264; u8::MAX</code>.",
         why="The framing (<code>approval_content_len</code>), the blockchain&#x2019;s writer and the late-entry room "
             "computation all call <code>approval_fixed_size</code>; there is no second statement of the layout to drift.",
         notes=["Fixed part at <code>required_support = 40</code> (<code>m = 79</code>, 40 signers): 1&#xA0;339 / 75 / 123&#xA0;B "
                "for Schnorr / <code>bls-min-sig</code> / <code>bls-min-pk</code>, pinned per scheme by "
                "<code>approval_fixed_size_matches_the_ratified_layout_figures</code>."],
         tips={"pub const APPROVAL_PREFIX_SIZE: usize = 13;": "8 + 4 + 1: the bitmap starts here.",
               "pub const APPROVAL_LATE_COUNT_SIZE: usize = 2;": "late_count is u16 (DEC-242): a bound of 65 535 entries; "
                                                                "the block size binds long before.",
               "pub const APPROVAL_MAX_SUBGROUP: usize = 2 * MAX_AGGREGATED_SIGNATURES - 1;": "m = 2r - 1 with r <= 50: 99.",
               "const _: () = assert!(APPROVAL_MAX_SUBGROUP <= u8::MAX as usize);": "m and a rank travel as u8 (review P5).",
               "        + AGGREGATED_SIGNATURE_VARIABLE_SIZE * n": "Schnorr: 32 B per signer (its r); BLS: 0 (one point)."}),
    dict(id="ct-frame", repo="ct", file=CT_B, kind="added", title="<code>approval_content_len</code>: the type-4 framing",
         new=it("fn approval_content_len("),
         tags=[("add", "structural framing", "Story 6.6 AC2; closes deferred-work D52"),
               ("fr", "restart recovery", "FR59 recovers a block from its padded slot by this length")],
         what="Reads <code>m</code>, counts the bitmap&#x2019;s set bits as <code>n</code>, sizes the aggregate from "
              "<code>n</code> (on Schnorr the aggregate&#x2019;s own big-endian count must equal <code>n</code>), reads "
              "<code>late_count</code> at the end of the fixed part and returns the framed length, or <code>None</code>.",
         why="This one function decides how many bytes of a type-4 block are its content: the restart&#x2019;s "
             "<code>content_length</code>, <code>ApprovalView</code> and (since DEC-256) Tier 1&#x2019;s exact-framing "
             "rule all rest on it. Before this story only an all-zero type-4 payload framed, so a padding bit flip lost "
             "the block at restart (D52).",
         scrutiny=("warn", "every slice is taken with <code>get(..)?</code> before it is read (a short payload is "
                           "<code>None</code>, never a panic); <code>fixed - APPROVAL_LATE_COUNT_SIZE</code> cannot underflow "
                           "(the fixed part is at least 13 + 0 + constant + 2); bits at positions &#x2265; <code>m</code> are "
                           "counted into <code>n</code> but deliberately not judged here (Story 6.7&#x2019;s Tier 1); and the "
                           "BLS build has no count to cross-check, so its <code>n</code> rests on the bitmap alone."),
         tips={"    let m = usize::from(*payload.get(APPROVAL_M_OFFSET)?);": "A payload shorter than 13 B is None.",
               "    if n == 0 || n > MAX_AGGREGATED_SIGNATURES {": "No signer, or more than the crypto crate can aggregate: refused.",
               "        if usize::from(u16::from_be_bytes([count[0], count[1]])) != n {": "Schnorr's aggregate leads with count u16 "
                                                                                       "(big-endian, crypto-lib's serialization); it must agree with the bitmap.",
               "    (len <= payload.len()).then_some(len)": "Bytes after len are padding here; Tier 1 refuses them on the wire (DEC-256)."}),
    dict(id="ct-content", repo="ct", file=CT_B, kind="modified", title="<code>BlockView::content_length</code>: the type-4 arm",
         new=it("    pub fn content_length(&self)"), old=it("    pub fn content_length(&self)"),
         tags=[("mod", "evidence framed", "AC2, D52")],
         what="The approval arm calls <code>approval_content_len</code> instead of accepting only an all-zero payload.",
         why="An empty type-4 payload no longer frames (a type-4 block always carries its content); a real evidence block "
             "now survives a restart, and a bit flip in its padding no longer loses it.",
         tips={"            PAYLOAD_TYPE_APPROVAL => approval_content_len(payload)?,": "Structural: the evidence's own fields give its length.",
               "                if payload.iter().any(|byte| *byte != 0) {": "The old placeholder: any non-zero byte refused the block."}),
    dict(id="ct-view", repo="ct", file=CT_B, kind="added", title="<code>ApprovalView</code> with one accessor",
         new=dict(start="/// Borrowed view of an approval evidence payload", end="}", nth=2), keep_docs=True,
         tags=[("add", "the evidence reader", "AC2; Story 6.7 adds the other accessors")],
         what="<code>from_payload</code> frames exactly like <code>content_length</code>; <code>deviation_sequence</code> "
              "reads the <code>u32</code> at offset 8.",
         why="The only field Story 6.6 reads: <code>holds_evidence_at(p)</code> asks which deviation an evidence names. No "
             "derives (embedded minimalism).",
         tips={"        let len = approval_content_len(payload)?;": "Same framing as content_length: a view never reads past the frame."}),
    dict(id="ct-paymut", repo="ct", file=CT_B, kind="added", title="<code>BlockBuilder::approval_payload_mut</code>",
         new=it("    pub fn approval_payload_mut("),
         tags=[("add", "write in place", "AC2: no second payload-sized buffer on the stack")],
         what="Sets the payload length, sets <code>payload_type = 4</code> and lends out the builder&#x2019;s own payload "
              "buffer; refused when the header names another type or <code>len &gt; MAX_PAYLOAD_SIZE</code>. Callable again "
              "to shrink; the bytes are kept.",
         why="The builder writes the evidence (and the crypto crate serializes the aggregate) straight into this buffer, "
             "then shrinks it to the framed length: no 1.9&#xA0;KB copy-in buffer in <code>build_evidence_block</code>&#x2019;s "
             "frame. It departs from the copy-in setters for that stack reason only.",
         tips={"        self.payload_len = len;": "Length first, then the slice: called with the full room, then with the framed length."}),
    # ---- moonblokz-vote --------------------------------------------------------------------
    dict(id="vote-grown", repo="vote", file=VL, kind="added", title="<code>VoteEngine::grown</code>",
         new=it("    pub fn grown("),
         tags=[("add", "post-interest snapshot", "AC3; FR37 step 1, DEC-156 I(av)")],
         what="The private <code>apply_growth_to_value</code> exposed under the engine&#x2019;s parameters.",
         why="The evidence value (<code>s_j = grown(av_{p&#x2212;1}(n_j))</code>, DEC-216) and the late-node values "
             "(<code>grown(av_tip(n))</code>, DEC-184) are post-interest snapshots; the builder computes them with the "
             "engine&#x2019;s own rule, not a copy of it.",
         tips={"        Self::apply_growth_to_value(self.params()?, value)": "Fails on overflow and on an unparameterized engine, like apply_block."}),
    dict(id="vote-order", repo="vote", file=VL, kind="added", title="<code>key_above</code> and <code>ranks_above</code>: the creator order once",
         segs=[dict(new=it("    pub fn ranks_above(")), dict(new=it("fn key_above("), pre="free function after the impl")],
         tags=[("add", "creator order", "AC3; FR38: vote descending, ties by ascending id")],
         what="<code>key_above</code> is the one statement of the FR38 order on <code>(accumulated_vote, node_id)</code>; "
              "<code>ranks_above</code> applies it to two node ids.",
         why="The builder needs the order at <code>p &#x2212; 1</code> without sorting (O(<code>MAX_NODES</code>) passes); the "
             "three rank scans below are rewritten onto the same function, so the rule exists once.",
         tips={"    a.0 > b.0 || (a.0 == b.0 && a.1 < b.1)": "Higher vote first; on a tie the lower id."}),
    dict(id="vote-scans", repo="vote", file=VL, kind="modified", title="<code>top_creator</code>, <code>creator_at_rank</code>, <code>is_creator_within_rank</code> on <code>key_above</code>",
         segs=[both("    pub fn top_creator("), both("    pub fn creator_at_rank("), both("    pub fn is_creator_within_rank(")],
         tags=[("mod", "same order, one rule", "AC3: their tests unchanged")],
         what="Each comparison is replaced by <code>key_above</code>; <code>top_creator</code> now keeps "
              "<code>(vote, id)</code> keys.",
         why="Behaviour-preserving: <code>top_creator</code>&#x2019;s old strict <code>&gt;</code> kept the lowest id on a tie, "
             "which is exactly <code>key_above</code>&#x2019;s tie rule; the vote suite (58 tests) passes unchanged.",
         tips={"            if top.is_none_or(|best| key_above(key, best)) {": "Iterating ids upward with a strict 'above' keeps the lowest id on ties, as before.",
               "                if cursor.is_some_and(|cur| !key_above(cur, key)) {": "Skip what is not strictly after the cursor.",
               "            if key_above((self.accumulated_vote[other_id], other_id as u32), own) {": "A node never ranks above itself, so the old self-skip is implied."}),
    # ---- moonblokz-blockchain: staged_validation.rs ------------------------------------------
    dict(id="sv-tier1", repo="bc", file=SV, kind="modified", title="<code>tier1_gate</code>: no byte after the framed payload",
         new=it("pub(crate) fn tier1_gate<"), old=it("pub(crate) fn tier1_gate<"), squeeze=True,
         tags=[("mod", "exact framing, every type", "DEC-256 (Project Lead, dev-story)"), ("fr", "FR59 restart safety")],
         what="After the per-type checks, every block must satisfy <code>content_length() == Some(len())</code>; the approval "
              "arm stays a schema recognition (its field checks are Story 6.7&#x2019;s).",
         why="The hash and the signature cover the whole wire bytes, while the restart recovers a block from its padded slot "
             "by <code>content_length</code>. A block with bytes after its framed payload was accepted live, then trimmed at "
             "restart, failed its own signature and cut the restarted node&#x2019;s chain below it (worked example below).",
         scrutiny=("risk", "that the rule is right for all four types: transaction and balance framing is count-based "
                           "(<code>payload_content_len</code>), the chain-config envelope was already exact, and type&#xA0;4 "
                           "is now framed by <code>approval_content_len</code>, so an empty or unframeable evidence block is "
                           "<code>MalformedPayload</code> at Tier&#xA0;1. A block parsed from the wire has <code>len()</code> = its "
                           "wire length, so this is a pure wire check; it changes no stored block (anything stored passed it)."),
         tips={"    if block.content_length() != Some(block.len()) {": "The DEC-256 rule: the structurally framed length is the whole block.",
               "            // Recognized schema; its DEC-195 field checks are Story 6.7's.": "Bit order, bits beyond m, value, signers: 6.7."}),
    dict(id="sv-version", repo="bc", file=SV, kind="modified", title="<code>SUPPORTED_VERSION</code> crate-visible",
         new=dict(start="const SUPPORTED_VERSION: u8 = 1;", end="pub(crate) const SUPPORTED_VERSION: u8 = 1;"),
         old=dict(start="const SUPPORTED_VERSION: u8 = 1;", end="const SUPPORTED_VERSION: u8 = 1;"),
         tags=[("mod", "the version a created block carries")],
         what="<code>pub(crate)</code> instead of private.",
         why="<code>post_deviation_header</code> stamps the evidence block with the one version Tier 1 accepts, rather than a "
             "literal."),
    # ---- moonblokz-blockchain: approval.rs --------------------------------------------------
    dict(id="apr-imports", repo="bc", file=APR, kind="modified", title="Module doc and imports",
         new=dict(start="//! chain state alone, whether it endorses", end="use moonblokz_crypto::{MAX_AGGREGATED_SIGNATURES, MULTI_SIGNATURE_SIZE};"),
         old=dict(start="//! chain state alone, whether it endorses", end="use moonblokz_crypto::MULTI_SIGNATURE_SIZE;"), keep_docs=True,
         tags=[("mod", "proposer side")],
         what="The module doc names the proposer side; <code>MAX_AGGREGATED_SIGNATURES</code> is imported from the crypto crate.",
         why="The accumulator&#x2019;s capacity is the crypto crate&#x2019;s aggregation bound (50)."),
    dict(id="apr-acc", repo="bc", file=APR, kind="added", title="<code>ApprovalAccumulator</code>: the struct and its in-place <code>init</code>",
         segs=[dict(new=dict(start="/// The largest subgroup, the DEC-195 bound", end="const NONE_SEQ: u32 = u32::MAX;")),
               dict(new=it("pub(crate) struct ApprovalAccumulator {")),
               dict(new=dict(start="impl ApprovalAccumulator {", end="    }", nth=2), pre="impl ApprovalAccumulator, first part")],
         keep_docs=False,
         tags=[("add", "one static accumulator", "AC4; D2 / DEC-236: ranked subgroup once, r_eff supports in wire form"),
               ("add", "new unsafe: in-place init", "Miri init_ green")],
         what="One <code>Blockchain</code> field: the deviation <code>(p, hash)</code> (<code>p = u32::MAX</code> = closed), "
              "<code>m</code>, <code>r_eff</code>, <code>held</code>, the <code>m</code> member ids in rank order, and up to "
              "50 held supports as <code>(rank, signature wire bytes)</code>. <code>init</code> zeroes it in place and writes "
              "<code>p</code>; the test-only <code>new</code> is its executable specification.",
         why="Static RAM: 3&#xA0;688&#xA0;B on Schnorr (the measured growth), about 2.9&#xA0;KB <code>bls-min-sig</code> and "
             "5.3&#xA0;KB <code>bls-min-pk</code>, which the BLS node profiles pay for in nodes (330 / 211). Wire-form "
             "signatures, aggregated only at build time, keep the field half the size of parsed ones and need no second "
             "copy of the aggregate.",
         notes=["The one new <code>unsafe</code> of the story: <code>write_bytes(0)</code> then the <code>p</code> field; every "
                "field is an integer or integer array, so all-zero bytes are valid (the <code>ActiveSetCounter</code> precedent). "
                "<code>init_sets_expected_defaults</code> and <code>init_is_equivalent_to_new</code> compare it with "
                "<code>new()</code>."],
         tips={"    sigs: [[u8; MULTI_SIGNATURE_SIZE]; MAX_AGGREGATED_SIGNATURES],": "50 x 64 B on Schnorr (48 / 96 B on BLS): the bulk of the 3.7 KB.",
               "    members: [u32; MAX_SUBGROUP],": "Up to 99 ids, ascending node_value: rank j = position j.",
               "            p.cast::<u8>().write_bytes(0, core::mem::size_of::<Self>());": "Never a stack temporary of its size.",
               "            (&raw mut (*p).p).write(NONE_SEQ);": "Closed: no accumulator."}),
    dict(id="apr-ops", repo="bc", file=APR, kind="added", title="Accumulator operations: <code>open</code>, <code>rank_of</code>, <code>store</code>, <code>held_in_rank_order</code>",
         new=dict(start="    /// Opens for the deviation `(p, hash)` with the subgroup `members`", end="}", after="pub(crate) struct ApprovalAccumulator {"),
         tags=[("add", "one support per rank", "D2: the first arrival wins; exactly r_eff kept")],
         what="<code>open</code> stores the members and sets <code>r_eff = &#x230A;m/2&#x230B; + 1</code>; "
              "<code>rank_of</code> is the authoritative subgroup check (a position in <code>members</code>); "
              "<code>store</code> appends <code>(j, signature)</code>; <code>held_in_rank_order</code> yields the held "
              "supports in ascending rank, whatever their arrival order.",
         why="The rank order is the aggregation order and the bitmap order; arrival order never reaches the evidence "
             "(mutation N5 aggregates in arrival order and fails a test).",
         tips={"        self.r_eff = (m / 2 + 1) as u8;": "ADR-015: h = floor(m/2) + 1 = r_eff (m = 3 gives 2).",
               "    pub(crate) fn store(&mut self, j: u8, signature: &[u8]) {": "The caller has checked open, incomplete, rank not held.",
               "        (0..self.m).filter_map(move |j| {": "Walks ranks 0..m, so the output is rank-ordered: O(m x held)."}),
    dict(id="apr-step", repo="bc", file=APR, kind="added", title="<code>ApprovalStep</code>",
         new=it("pub(crate) enum ApprovalStep {"),
         tags=[("add", "FR29 decision", "AC8; consumer Story 8.4")],
         what="<code>Evidence</code>, <code>Replay</code>, <code>WaitUntil(ms)</code>, <code>Hold</code>; "
              "<code>Debug</code> / <code>PartialEq</code> only in tests (code review P7).",
         why="The answer of <code>approval_step</code> to Epic 8&#x2019;s emission scheduler; no production caller yet."),
    dict(id="apr-seams", repo="bc", file=APR, kind="added", title="Test-only seams: two counters and a payload-room cap",
         new=dict(start="    std::thread_local! {", end="    }", after="pub(crate) static GRACE_ADMITS", nth=4),
         tags=[("add", "test-only", "#[cfg(test)] module test_seams")],
         what="<code>VERIFICATIONS</code> and <code>SUBGROUP_EVALS</code> count multi-signature verifications and FR26 "
              "(iv-b) subgroup evaluations; <code>PAYLOAD_ROOM</code> caps the evidence room.",
         why="They let the tests prove &#x201C;no support verified twice&#x201D; and &#x201C;(iv-b) skipped for the own "
             "tuple&#x201D; by count (mutations N2 / N3), and truncate the late list without a chain whose "
             "<code>block_size_limit</code> would refuse the fixture&#x2019;s own blocks. Compiled only under "
             "<code>cfg(test)</code>; their call sites are <code>#[cfg(test)]</code> lines in <code>api.rs</code>."),
    # ---- moonblokz-blockchain: api.rs -------------------------------------------------------
    dict(id="api-imports", repo="bc", file=API, kind="modified", title="Imports",
         segs=[dict(new=dict(start="use moonblokz_chain_types::{", end="};"), old=dict(start="use moonblokz_chain_types::{", end="};")),
               dict(new=dict(start="use moonblokz_crypto::{", end="};"), old=dict(start="use moonblokz_crypto::{", end="};")),
               dict(new=dict(start="use crate::approval::{", end="};"), old=dict(start="use crate::approval::{", end="};")),
               dict(new=dict(start="use crate::snake_chain::", end="};"), old=dict(start="use crate::snake_chain::", end="use crate::snake_chain::{TailBinding, TailObligation, classify_tail_drop, tail_drop_binding};")),
               dict(new=dict(start="use crate::staged_validation::{", end="};"), old=dict(start="use crate::staged_validation::{", end="};"))],
         tags=[("mod", "rustfmt reflow")],
         what="The layout constants and <code>ApprovalView</code>, the aggregation trait and bound, the accumulator types, "
              "<code>TailUnreadable</code> and <code>SUPPORTED_VERSION</code>.",
         why="Mechanical; most of the +/&#x2212; is rustfmt reflowing the lists."),
    dict(id="api-aprime", repo="bc", file=API, kind="added", title="<code>APrime</code>: the one A&#x2032;-at-<code>p &#x2212; 1</code> predicate",
         segs=[dict(new=it("struct APrime<'a, const MAX_NODES: usize> {")),
               dict(new=it("impl<const MAX_NODES: usize> APrime<'_, MAX_NODES> {"))],
         tags=[("add", "shared membership", "AC4: 6.4 emission, 6.5 intake and 6.6 open use one predicate")],
         what="<code>A&#x2032; = A \\ {proposer, u}</code> at <code>p &#x2212; 1</code>: the head&#x2019;s active-set counts "
              "with the correction for the blocks above <code>p &#x2212; 1</code> (they leave the window again, the blocks "
              "they dropped return).",
         why="<code>in_subgroup_at</code> (6.4 / 6.5) and <code>ranked_subgroup</code> (6.6) build the same "
             "<code>APrime</code> from <code>parent_set_correction</code>, so the supporter&#x2019;s question &#x201C;am I in "
             "the subgroup?&#x201D; and the proposer&#x2019;s ranking cannot disagree on membership."),
    dict(id="api-field", repo="bc", file=API, kind="modified", title="The <code>approval</code> field, constructed in place",
         segs=[dict(new=dict(start="    support_dedupe: SupportDedupe,", end="    approval: ApprovalAccumulator,"),
                    old=dict(start="    support_dedupe: SupportDedupe,", end="    support_dedupe: SupportDedupe,"), pre="pub struct Blockchain"),
               dict(new=dict(start="            ApprovalAccumulator::init(field_slot(&raw mut (*p).approval));", end="            ApprovalAccumulator::init(field_slot(&raw mut (*p).approval));"), pre="Blockchain::init, the per-field writes"),
               dict(new=dict(start="            approval: ApprovalAccumulator::new(),", end="            approval: ApprovalAccumulator::new(),"), pre="Blockchain::new (test-only)")],
         tags=[("add", "non-durable", "AC4: not persisted; a restart starts closed")],
         what="The last field of <code>Blockchain</code>; <code>init</code> writes it through <code>field_slot</code> like every "
              "other large field, <code>new</code> by value.",
         why="FR59 restart constructs a fresh module, so nothing about the accumulator survives a restart (it is Ready-state "
             "work)."),
    dict(id="api-clears", repo="bc", file=API, kind="modified", title="Cleared at re-entry to collecting and at FR5 recovery",
         segs=[both("    pub(crate) fn recover_from_failed_pass("), both("    fn reenter_collecting(")], squeeze=True,
         tags=[("mod", "Ready-state work", "AC4; DEC-205 re-entry, FR5 recovery")],
         what="<code>self.approval.clear()</code> as the first step of both resets (mutation N19 removes the re-entry clear and "
              "fails).",
         why="The accumulator&#x2019;s subgroup and liveness assume the Ready projection; both paths rebuild it from scratch.",
         tips={"        self.approval.clear();": "Before node_info / vote-engine reset: the accumulator is part of the Ready working set."}),
    dict(id="api-receive", repo="bc", file=API, kind="modified", title="<code>receive_support</code>: the intake hook",
         new=it("    pub fn receive_support("), old=it("    pub fn receive_support("),
         tags=[("mod", "proposer exception", "D3 / DEC-237"), ("fr", "public outcome unchanged")],
         what="The acceptance condition gains two links: <code>support_is_acceptable</code> now answers whether (ii) "
              "verified the signature, and <code>accumulate_support</code> runs before the dedupe insert. The doc states the "
              "proposer&#x2019;s exception exactly (code review P8 fixed its ordering claim).",
         why="This is live code: every support a node receives passes it. For any tuple but the local node&#x2019;s open "
             "accumulator the hook returns <code>true</code> at once, so relays behave as in 6.5.",
         tips={"            && let Some(verified) = self.support_is_acceptable(&support)": "None: an FR26 check failed. Some(false): (ii) deferred.",
               "            && self.accumulate_support(&support, verified)": "False only for the own tuple: a non-member or a bad deferred signature."}),
    dict(id="api-acceptable", repo="bc", file=API, kind="modified", title="<code>support_is_acceptable</code> and <code>is_own_tuple</code>",
         segs=[both("    fn support_is_acceptable("), dict(new=it("    fn is_own_tuple("))],
         tags=[("mod", "verified or deferred", "D3: the intake's knowledge is passed on, no second verification"),
               ("mod", "(iv-b) skipped for the own tuple", "D3, code review P1")],
         what="Returns <code>Option&lt;bool&gt;</code>: <code>None</code> when a check fails, else whether the signature was "
              "verified. For the local node&#x2019;s own tuple <b>with a live accumulator</b>, (iv-b) (the subgroup check, "
              "<code>|A&#x2032;|</code> hashes plus reads) is skipped: the rank lookup answers it.",
         why="The own-tuple skip is only sound while the rank lookup will run; with a dead accumulator the hook clears it "
             "and the support is a plain relay, so (iv-b) must still classify it (P1, pinned by "
             "<code>a_dead_accumulator_does_not_skip_the_subgroup_check</code>, mutation N31).",
         scrutiny=("risk", "the coupling between this function and <code>accumulate_support</code>: (iv-b) is skipped exactly "
                           "when <code>approval_live_ram()</code> is <code>Some</code> here, and the hook then either ranks the "
                           "supporter (non-member &#x2192; <code>Rejected</code>) or, if liveness changed in between (it cannot: "
                           "both run in one <code>&amp;mut</code> call with no state change between), clears. Confirm no path "
                           "relays an own-tuple support that neither (iv-b) nor the rank lookup judged."),
         tips={"            let own = self.is_own_tuple(p, &hash, proposer) && self.approval_live_ram().is_some();": "P1: the skip needs a live accumulator.",
               "            verdict => Some(verdict.is_some()),": "Some(true) verified, Some(false) deferred (no derivable key)."}),
    dict(id="api-accumulate", repo="bc", file=API, kind="added", title="<code>accumulate_support</code> and <code>registered_key</code>",
         segs=[dict(new=it("    fn accumulate_support(")), dict(new=it("    fn registered_key("))],
         tags=[("add", "own-tuple intake", "AC5; D3 / DEC-237; FR27")],
         what="For the own tuple: RAM liveness (dead &#x2192; clear, relay as usual) &#x2192; rank lookup (non-member "
              "&#x2192; <code>Rejected</code>) &#x2192; complete or rank held &#x2192; <code>Accepted</code>, not stored "
              "&#x2192; if (ii) was deferred: the read half of liveness, then verify against the registered key (bad "
              "&#x2192; <code>Rejected</code>) &#x2192; store.",
         why="The proposer keeps exactly <code>r_eff</code> verified supports, one per rank, and never relays what it has "
             "proven junk. In the direct case FR26 already verified, so no second verification runs; only the DEC-200 "
             "sibling case pays one (worked example below).",
         scrutiny=("risk", "the ordering: the deferred verification (1.9&#xA0;s on the RP2040) runs only after the rank and "
                           "the held check and after the read half of liveness, so a junk stream for a held rank costs no "
                           "verification; a missing registered key returns <code>true</code> (relay, not stored, never "
                           "evidence) because a member of A at <code>p &#x2212; 1</code> created a block and so is registered. "
                           "Keys never change (registration takes <code>watermark + 1</code> only), so the head&#x2019;s key "
                           "is the key at <code>p &#x2212; 1</code>."),
         tips={"        let Some(d_idx) = self.approval_live_ram() else {": "RAM half first, at every add.",
               "            self.approval.clear();": "A &mut site: the only kind that clears (the predicate itself is pure).",
               "            return false;": "Rejected: a non-member (D3).",
               "        if self.approval.is_complete() || self.approval.holds_rank(j) {": "Valid but not needed: Accepted, not stored.",
               "            if !self.support_verifies(support, key) {": "The deferred FR26 (ii), now against the registered key.",
               "        self.approval.store(j, support.signature());": "First arrival per rank wins."}),
    dict(id="api-live", repo="bc", file=API, kind="added", title="The liveness predicate: <code>approval_live</code>, its RAM half and its read half",
         segs=[dict(new=it("    fn approval_live(&self)")), dict(new=it("    fn approval_live_ram(")),
               dict(new=it("    fn approval_live_reads(")), dict(new=it("    fn approval_live_reads_with(")),
               dict(new=it("    fn approval_parent_holds("))],
         tags=[("add", "one lazy rule for discard and release", "AC6; D5 / DEC-239 as amended 2026-11-17")],
         what="Pure; never mutates. RAM half: open, <code>d</code> held, its parent the active block at <code>p &#x2212; 1</code> "
              "inside the window (by sequence, not by the flag alone), and <b>only while incomplete</b> <code>p &gt; F</code> "
              "and <code>p + H &gt; S_head</code>. Read half: no validated evidence for a deviation at <code>p</code>, no "
              "validated block of <code>u</code> at <code>p</code> on <code>p &#x2212; 1</code>.",
         why="Discard and release are one rule: the proposer&#x2019;s own evidence, once admitted, is a validated evidence at "
             "<code>p</code>. Only validated blocks (on the active chain or signature-verified) count, so a planted unverified "
             "block cannot silence a deviation; a failed read never discards.",
         scrutiny=("warn", "the DEC-239 amendment: <code>p &gt; F</code> is checked only while incomplete, because "
                           "<code>F</code> follows <code>S_head &#x2212; H</code> and an unconditional test would kill a complete "
                           "package exactly where the cap is lifted (worked example). The ready-entry part of <code>F</code> was "
                           "checked at open and cannot pass <code>p</code> while the accumulator lives (only a new ready entry "
                           "raises it that way, and the re-entry before it clears the accumulator)."),
         tips={"        if !self.approval.is_complete() {": "D6 / DEC-239: a complete package may be carried past the bound by its own replays.",
               "            if p <= self.non_conflict.floor() {": "Support floor F (DEC-219), only while incomplete.",
               "        self.holds_evidence_at(p) != Some(true)": "None (a failed read) counts as not held: local I/O never discards.",
               "                self.creator_block_at(parent, p, u, [d_idx, d_idx], true) != Some(true)": "validated_only = true (D5).",
               "                .is_ok_and(|(tail, head)| tail < p && p <= head + 1)": "Window membership by sequence (the 6.14 pitfall)."}),
    dict(id="api-evidence", repo="bc", file=API, kind="added", title="<code>holds_evidence_at</code> and <code>evidence_deviation</code>",
         segs=[dict(new=it("    fn holds_evidence_at(")), dict(new=it("    fn evidence_deviation("))],
         tags=[("add", "evidence half of the resolution stop", "AC6; DEC-183 (built here), D5")],
         what="A RAM scan of the block table for validated type-4 entries above <code>p</code>, then one read each: the read "
              "header must be type 4 before <code>ApprovalView</code> frames it; <code>Some(true)</code> on a match, "
              "<code>None</code> when none matched but a read failed.",
         why="Two consumers read the <code>None</code> differently: the proposer&#x2019;s discard as &#x201C;not held&#x201D;, "
             "6.4&#x2019;s support emission as &#x201C;held&#x201D; (no support: the conservative side).",
         scrutiny=("risk", "the recorded residual (AR-025, owner Story 6.7): until 6.7 validates evidence content, any "
                           "signature-verified type-4 block that frames and names <code>p</code> stops support at <code>p</code> "
                           "and discards the accumulator, whatever its aggregate, bitmap, value or ancestry; each also costs a "
                           "read per scan. Production emission is off until Story 8.5, so the window is pre-production."),
         tips={"                || entry.sequence() <= p": "An evidence extends the deviation's branch, so it lies above p.",
               "                || (!entry.is_on_active_chain() && !entry.is_signature_verified())": "Validated only (D5): unverified never stops.",
               "            (view.payload_type() == PAYLOAD_TYPE_APPROVAL)": "The read header, not only the RAM entry, must say type 4."}),
    dict(id="api-onchain", repo="bc", file=API, kind="modified", title="<code>on_chain_support_holds</code>: the <code>own</code> flag",
         new=it("    fn on_chain_support_holds("), old=it("    fn on_chain_support_holds("), squeeze=True,
         tags=[("mod", "(iv-b) skipped for the own tuple", "D3")],
         what="A new <code>own</code> parameter returns <code>true</code> just before the (iv-b) subgroup evaluation.",
         why="Every cheaper FR26 check (watermark, (iv-a), (iii), (iv-c)) still runs for the own tuple.",
         tips={"        if own {": "Only the subgroup half is skipped; everything above it ran."}),
    dict(id="api-sig", repo="bc", file=API, kind="modified", title="<code>support_signature_holds</code> split; <code>support_verifies</code>",
         segs=[both("    fn support_signature_holds("), dict(new=it("    fn support_verifies("))],
         tags=[("mod", "verified vs deferred", "D3; closes deferred-work :598")],
         what="<code>support_signature_holds</code> returns <code>Option&lt;bool&gt;</code> (<code>None</code> = no derivable "
              "key, deferred); the verification itself moves into <code>support_verifies</code>, which keeps the "
              "<code>#[inline(never)]</code> frame and counts verifications in tests.",
         why="The accumulator reuses <code>support_verifies</code> for the deferred check against the registered key, so there "
             "is one verification path.",
         tips={"        Some(self.support_verifies(support, key?))": "key? : None (deferred) when no key is derivable."}),
    dict(id="api-evaluate", repo="bc", file=API, kind="modified", title="<code>evaluate_support</code> (6.4): replay completion at <code>p</code>, the evidence half",
         new=it("    fn evaluate_support("), old=it("    fn evaluate_support("), squeeze=True,
         tags=[("mod", "replay completion anchored at p", "D6 / DEC-240"), ("mod", "evidence half, validated only", "D5 / DEC-239, amends DEC-233")],
         what="Step (4) checks the drop the candidate <code>x</code> itself makes at <code>p</code> (the block at "
              "<code>p &#x2212; W</code>) instead of the next head extension&#x2019;s. Step (6) adds the evidence half "
              "(a validated evidence at <code>p</code>, a failed read counting as held) and moves the <code>u</code>-block half "
              "to <code>validated_only = true</code>.",
         why="Live code. With the head anchor, about <code>H</code> obligated tail blocks after an approval-less deviation "
             "closed <code>p</code> before any support could arrive; and a planted unverified <code>u</code>-block silenced "
             "supporters. Production emission still waits for Story 8.5&#x2019;s grace seam.",
         notes=["Deferred to Story 9.2 (code review decision): in the DEC-200 sibling case <code>classify_tail_drop</code> reads "
                "the active branch&#x2019;s state, so a sibling <code>x</code> without its replay may still be endorsed (the "
                "support is wasted; Tier&#xA0;3 refuses such an <code>x</code> at a switch)."],
         tips={"        if let Some(dropped_sequence) = p.checked_sub(w) {": "None while p < W: nothing dropped.",
               "            let dropped = self.ancestor_at(x_parent, dropped_sequence).ok()??;": "Released or unreadable: no support (local I/O never endorses).",
               "            if !self.extension_preserves(x_idx, dropped) {": "x must carry the replay its own drop needs.",
               "        if self.holds_evidence_at(p) != Some(false)": "Evidence half: a failed read counts as held here.",
               "            || self.creator_block_at(x_parent, p, u, [x_idx, d_idx], true) != Some(false)": "validated_only flipped to true (D5).",
               "            .dropped_by_extension(head, self.snake_chain_tail_idx, w)": "The old anchor: the head's next extension."}),
    dict(id="api-preserves", repo="bc", file=API, kind="added", title="<code>extension_preserves</code>",
         new=it("    fn extension_preserves("),
         tags=[("add", "replay completion at p", "D6; FR48 tail binding")],
         what="No obligation: <code>true</code> (RAM). Otherwise one read of <code>x</code> and Story 9.1&#x2019;s "
              "<code>tail_drop_binding</code> must say <code>Advance</code>. Unclassifiable: <code>false</code>.",
         why="For an <code>x</code> on the active chain Tier 3 already guaranteed this; for a side <code>x</code> it is the "
             "same rule checked early.",
         tips={"            Err(_) => false,": "Never endorse what cannot be classified."}),
    dict(id="api-insub", repo="bc", file=API, kind="modified", title="<code>in_subgroup_at</code> onto <code>APrime</code>; <code>parent_set_correction</code> extracted",
         segs=[both("    fn in_subgroup_at("), dict(new=it("    fn parent_set_correction("))],
         tags=[("mod", "same frames and results", "AC4: 6.4 / 6.5 suites unchanged")],
         what="The <code>p &#x2212; 1</code> correction loop moves into <code>parent_set_correction</code> (it reports an "
              "out-of-capacity creator as <code>Some(None)</code>, a failed read as <code>None</code>); the membership closure "
              "becomes <code>APrime::contains</code>.",
         why="<code>ranked_subgroup</code> needs the same correction with <code>DEC-200</code>&#x2019;s sibling creator; "
             "sharing only the predicate keeps 6.4 / 6.5&#x2019;s single-node rank count (no array).",
         tips={"        crate::approval::test_seams::count(&crate::approval::test_seams::SUBGROUP_EVALS);": "Test-only counter: proves the own tuple skips (iv-b).",
               "                    Some(_) => return Some(None),": "Chain data beyond capacity: no member (was Some(false) inline)."}),
    dict(id="api-open", repo="bc", file=API, kind="added", title="<code>open_approval</code> and <code>ranked_subgroup</code>",
         segs=[dict(new=it("    pub(crate) fn open_approval(")), dict(new=it("    fn ranked_subgroup("))],
         tags=[("add", "subgroup once, at the event", "AC4; D2 / DEC-236; ADR-015"), ("fr", "no production caller", "consumers Stories 8.3 / 8.5")],
         what="Preconditions (Ready, valid active set, configuration, <code>d</code> the local node&#x2019;s deviation-form "
              "block on the active <code>p &#x2212; 1</code>, <code>p + H &gt; S_head</code>, <code>p &gt; F</code>, the "
              "chain above <code>p &#x2212; 1</code> clean), then one pass over <code>A&#x2032;</code> keeping the <code>m</code> "
              "smallest node values by bounded insertion into a transient <code>[u64; 99]</code>; the ids are the values&#x2019; "
              "low words.",
         why="Figure 2 runs this on a real chain. In DEC-200&#x2019;s sibling case (another proposer&#x2019;s approval-less "
             "<code>y@p</code> is active) the correction uses <code>y</code>&#x2019;s creator above <code>p &#x2212; 1</code>, "
             "and <code>y</code> must claim the same <code>u</code>.",
         tips={"        if p.checked_add(h)? <= s_head || p <= self.non_conflict.floor() {": "p + H > S_head and p > F (DEC-214's soundness bound).",
               "        if creator_d != self.local_node_id || creator_d == u {": "The local node's block, in deviation form.",
               "                if c_y == creator_d || c_y == u_y || u_y != u {": "Sibling: another proposer, deviation form, the same u.",
               "            *slot = *value as u32;": "ADR-015: a node value's low word is the node id."}),
    dict(id="api-build", repo="bc", file=API, kind="added", title="<code>build_evidence_block</code>",
         new=it("    pub(crate) fn build_evidence_block("),
         tags=[("add", "the evidence block", "AC7; FR27, DEC-216 value, DEC-184 late list, DEC-195 layout"),
               ("fr", "no production caller", "consumers Stories 8.3 / 8.4; never from receive_block")],
         what="Liveness (RAM, then reads with <code>u</code> from the one header read) and completeness; the tip on "
              "<code>d</code>&#x2019;s branch; the payload written in place: <code>p</code>, <code>m</code>, the LSB-first "
              "bitmap, the aggregate; then the projection writes <code>supporter_vote_sum</code> and the late list; the "
              "payload is shrunk to its framed length and the header signed.",
         why="Figure 2 is this function on a real fixture. It emits, admits and releases nothing: Epic 8 emits the block, "
             "its admission through the shared path releases the accumulator.",
         scrutiny=("risk", "four things. (1) The value: <code>B_k = r_eff &#xB7; &#x3A3; (grown(av) + vs)</code> over "
                           "<code>u</code>, every node ranked above the proposer and the proposer itself, all checked "
                           "<code>u64</code>, minus <code>cv(d)</code>; <code>k = 0</code> refuses. (2) The late list: ranks above "
                           "the proposer except <code>u</code>, kept in creator order by bounded insertion into the payload "
                           "slots, valued at the tip after the interest step. (3) The room: <code>late_room</code> from "
                           "<code>block_size_limit</code> and the fixed part; a room below the fixed part is <code>None</code>. "
                           "(4) The stack: 23&#xA0;972&#xA0;B measured (Schnorr), the deepest path being a restore failure&#x2019;s "
                           "re-entry to collecting; accepted, but Epic 8 must call it from <code>on_tick</code> only."),
         tips={"        let d_idx = self.approval_live_ram()?;": "RAM half once (review P6: was evaluated twice).",
               "        let (cv_d, u) = self.deviation_votes(d_idx)?;": "One read: cv(d) for the value and u for the read half.",
               "        if self.ancestor_at(tip_idx, p).ok()? != Some(d_idx) {": "The tip must be d or above it on d's branch.",
               "            payload[APPROVAL_PREFIX_SIZE + usize::from(rank) / 8] |= 1 << (rank % 8);": "D7: rank j is bit j % 8 of byte j / 8, LSB-first.",
               "            if engine.top_creator() != Some(u) {": "At p - 1, u must head the order, else the projection is inconsistent.",
               "                let Some(next) = sum.checked_add(u64::from(grown) + vs) else {": "s_j + vs, checked (DEC-216).",
               "                .then(|| sum.checked_mul(r_eff as u64))": "h = r_eff = floor(m/2) + 1.",
               "                .and_then(|b_k| b_k.checked_sub(u64::from(cv_d)));": "supporter_vote_sum = B_k - cv(d).",
               "                    let Ok(vote) = engine.grown(engine.accumulated_vote_of(id_at(payload, i)))": "DEC-184: after the evidence block's interest step, at the tip.",
               "        builder.build_signed(&self.crypto).ok()": "Signed with the local key (the process_genesis precedent)."}),
    dict(id="api-devvotes", repo="bc", file=API, kind="added", title="<code>deviation_votes</code>",
         new=it("    fn deviation_votes("),
         tags=[("add", "one read of d")],
         what="<code>(consumed_votes, first_voted_node)</code> of the deviation: <code>cv(d)</code> and <code>u</code>, in its own "
              "read-buffer frame.",
         why="git pairs it with <code>header_at</code> (which moved below unchanged); it is a new sibling of it."),
    dict(id="api-aggregate", repo="bc", file=API, kind="added", title="<code>aggregate_supports</code>",
         new=it("    fn aggregate_supports("),
         tags=[("add", "aggregation in rank order", "D1 / D2; DEC-194 seed over the r values, keys and message")],
         what="Parses each held wire signature (<code>MultiSignature::new</code>), takes each signer&#x2019;s registered key "
              "in ascending rank order, aggregates over the 45&#xA0;B support content and serializes into the payload.",
         why="Its own <code>#[inline(never)]</code> frame: the parsed signatures and the crypto call never overlap a read "
             "buffer. The crypto crate&#x2019;s preconditions hold by construction: every contribution was verified (FR26 (ii) "
             "or the accumulator) and the signers are distinct (one per rank).",
         tips={"            keys[n] = self.registered_key(*members.get(usize::from(rank))?)?;": "Rank order: on Schnorr the aggregate is bound to it (DEC-194).",
               "            .aggregate_signatures(&signatures[..n], &keys[..n], &message)": "One call; BLS ignores the keys."}),
    dict(id="api-header", repo="bc", file=API, kind="added", title="<code>post_deviation_header</code>",
         new=it("    fn post_deviation_header("),
         tags=[("add", "override header", "FR27 / I-11; reused by Epic 9's replays")],
         what="<code>consumed_votes = 0</code>, <code>first_voted_node = creator = local</code>, "
              "<code>consumed_votes_from_first_voted_node = 0</code>, <code>sequence = tip + 1</code> (refused at "
              "<code>u32::MAX</code>), <code>previous_hash = hash(tip)</code>.",
         why="The one place that encodes the post-deviation header rule.",
         notes=["<code>mined_amount</code> is <b>0</b> until Story 7.2 adds the <code>mining_reward</code> (ID 5) accessor; FR27 "
                "does not override it, FR45 governs it."],
         tips={"            mined_amount: 0,": "Code-baked default 0 until Story 7.2 (FR45's mining_reward at the block's sequence)."}),
    dict(id="api-projection", repo="bc", file=API, kind="added", title="<code>vote_projection</code>: the scoped in-place rewind",
         new=it("    fn vote_projection("),
         tags=[("add", "rewind, read, restore", "AC7; D4 / DEC-238: no engine copy"), ("fr", "reused by 6.7 and 8.5")],
         what="RAM pre-check; <code>undo_block</code> over the active blocks above <code>p &#x2212; 1</code>, head down; "
              "<code>step(self, false)</code> at <code>p &#x2212; 1</code>; then the direct case re-applies and reads at the "
              "head (the tip), the sibling case applies <code>d ..= tip</code>, reads, undoes it and re-applies the active "
              "blocks.",
         why="DEC-216&#x2019;s value and DEC-184&#x2019;s late prefix need the creator order at <code>p &#x2212; 1</code>; the "
             "Project Lead rejected both a working copy of the engine (duplicated memory) and a sparse back-computation "
             "(duplicated logic). The cost is this bounded failure mode.",
         scrutiny=("risk", "the restore guarantee: every early exit after an undo still runs the restore loops (the "
                           "<code>ok</code> flag, never a <code>return</code> before them); a failed restore is the only path "
                           "that leaves the engine changed and it re-enters collecting (review P3 added the FR22 comparison after "
                           "it). In the direct case the closing <code>step(self, true)</code> runs <i>after</i> the restore, at "
                           "the head; in the sibling case at the applied tip. Invariant tested: after every other outcome the "
                           "engine is byte-identical (16 nodes compared)."),
         tips={"        let mut ok = undone == above && step(self, false);": "A partial rewind skips the read but still restores.",
               "                if !self.vote_step(idx, false, Some(local), true) {": "Sibling branch: creator and vote-header checked first (review P2).",
               "                    self.reenter_after_failed_restore(now);": "6.3's RestoreFailed: re-enter collecting (DEC-205).",
               "        ok && (!direct || step(self, true))": "Direct case: the tip is the head, read after the restore."}),
    dict(id="api-reenter", repo="bc", file=API, kind="added", title="<code>reenter_after_failed_restore</code> and <code>vote_step</code>",
         segs=[dict(new=it("    fn reenter_after_failed_restore(")), dict(new=it("    fn vote_step("))],
         tags=[("add", "one-read vote step", "D4"), ("add", "re-entry as 6.3", "review P3")],
         what="<code>vote_step</code> reads one block in its own frame, optionally checks its creator and (for a block the "
              "engine never applied) its vote header, then <code>undo_block</code> or <code>apply_block</code>, both atomic. "
              "The re-entry runs FR22 once more when it reaches Ready, as <code>compare_and_switch</code> does.",
         why="<code>undo_block</code> restores a creator from the header&#x2019;s snapshot, so an unchecked sibling header "
             "would make the undo inexact (P2, pinned by <code>a_sibling_branch_with_a_wrong_vote_header_is_not_applied</code>).",
         tips={"        if check && self.vote_engine.check_header(&view, true, |_| true) != Ok(true) {": "I-09 check before a first application (P2)."}),
    dict(id="api-step", repo="bc", file=API, kind="added", title="<code>approval_step</code>: the FR29 decision function",
         new=it("    pub(crate) fn approval_step("),
         tags=[("add", "precedence and pacing", "AC8; FR29, D6 cap, D9: the deadline is the caller's"),
               ("fr", "no production caller", "consumer Story 8.4")],
         what="Not live &#x2192; <code>Hold</code>; unreadable tail &#x2192; <code>Hold</code>; no obligation &#x2192; "
              "<code>Evidence</code> once complete, else <code>Hold</code>; a replay due while incomplete that would put "
              "<code>p &#x2264; tip + 1 &#x2212; H</code> &#x2192; <code>Hold</code>; otherwise <code>Replay</code> once the "
              "insertion delay has passed since <code>last_emit_ms</code>, else <code>WaitUntil</code>.",
         why="No new state: the last emission time is FR46&#x2019;s fifth tracked deadline, owned by Story 8.4. Precedence is "
             "not re-implemented: an evidence can only extend where the drop is clean (Story 9.1&#x2019;s binding).",
         tips={"            Err(TailUnreadable) => return ApprovalStep::Hold,": "Never treat an unreadable tail as no obligation.",
               "            Ok(TailObligation::None) if complete => return ApprovalStep::Evidence,": "Never paced (FR29), never gated by FR45 (FR27).",
               "        if !complete && u64::from(p) + u64::from(h) <= u64::from(tip_seq) + 1 {": "D6 cap: the replay at tip + 1 would close p.",
               "        let due = last_emit_ms.saturating_add(u64::from(": "FR29's insertion delay, ID 27, read at the head's post-state."}),
]

# The four methods git shows as removed and re-added (it pairs `header_at` with
# the new `deviation_votes`): moved below `approval_step`, unchanged.
MOVED_METHODS = ["grace_admits", "circulating_currency_at", "header_at", "sign_support"]


# ---------------------------------------------------------------------------
# Line counts and footprint
# ---------------------------------------------------------------------------

TEST_FILES = set()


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
    below the file's `mod tests`)."""
    cats = {"logic": 0, "doc": 0, "test": 0, "misc": 0}
    for repo in (repos or REPOS):
        for rel in changed_files(repo):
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
                if limit and n >= limit:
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


FP = _load(FOOTPRINT_JSON)            # bls-min-sig, bls-min-pk after; the builder probe (dev-story)
FPB = _load(BASE_FOOTPRINT_JSON)      # schnorr before / after
FP17 = _load(PREV_FOOTPRINT_JSON)     # 6.17's per-scheme measurement: the BLS "before"
BLS = ("bls-min-sig", "bls-min-pk")
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
ENTRIES = ("process_genesis", "initialize_from_storage", "receive_block", "receive_support", "on_tick")
PROFILE_BEFORE = {"bls-min-sig": 356, "bls-min-pk": 291}
PROFILE_AFTER = {"bls-min-sig": 330, "bls-min-pk": 211}
PROBE = FP["build_evidence_block_probe"]

# The probe source carries the re-fitted profile constants.
_probe_src = open(os.path.join(ROOT, "tools/footprint/probe/src/main.rs"), encoding="utf-8").read()
for _s, _n in PROFILE_AFTER.items():
    assert ('#[cfg(feature = "%s")]\nconst PROFILE_MAX_NODES: usize = %d;' % (_s, _n)) in _probe_src, _s
    assert FP[_s]["budget"]["max_nodes_fit"] == _n, _s
    assert FP[_s]["budget"]["margin"] >= 0 and FP[_s]["budget"]["core1_ok"], _s
for _s, _n in PROFILE_BEFORE.items():
    assert FP17[_s]["budget"]["max_nodes_fit"] == _n, _s
# Schnorr static RAM grows by the accumulator only.
_RAM_GROWTH = FPB["after"]["blockchain"]["ram"] - FPB["before"]["blockchain"]["ram"]
assert _RAM_GROWTH == 3688, _RAM_GROWTH


def nb(n):
    return "{:,}".format(n).replace(",", "&#xA0;")


def kib(n):
    return "%.1f KiB" % (n / 1024.0)


def _delta(d):
    cls = "grow" if d > 0 else ("shrink" if d < 0 else "flat")
    change = ("%+d B" % d) if abs(d) < 4096 else ("%+.1f KiB" % (d / 1024.0))
    return cls, (change if d else "0")


# ---------------------------------------------------------------------------
# Sizes per scheme (crypto-lib constants), checked against chain-types' pins
# ---------------------------------------------------------------------------

AGG = {"schnorr": (34, 32), "bls-min-sig": (50, 0), "bls-min-pk": (98, 0)}   # constant, per signer
MSIG = {"schnorr": 64, "bls-min-sig": 48, "bls-min-pk": 96}
HDR = {"schnorr": 122, "bls-min-sig": 106, "bls-min-pk": 154}


def fixed_size(s, m, n):
    c, v = AGG[s]
    return 13 + (m + 7) // 8 + c + v * n + 2


def room(s, m, n, limit=2016):
    return (limit - HDR[s] - fixed_size(s, m, n)) // 8


def acc_ram(s):
    raw = 4 + 32 + 3 + 4 * 99 + 50 + 50 * MSIG[s]
    return (raw + 3) // 4 * 4


assert [fixed_size(s, 79, 40) for s in SCHEMES] == [1339, 75, 123]
assert [room(s, 79, 40) for s in SCHEMES] == [69, 229, 217]
assert (fixed_size("schnorr", 99, 50), room("schnorr", 99, 50)) == (1662, 29)
assert acc_ram("schnorr") == _RAM_GROWTH
_ct_src = "\n".join(lines_at("ct", HEADS["ct"], "src/block.rs"))
for _s, _f, _r in (("schnorr", 1339, 69), ("bls-min-sig", 75, 229), ("bls-min-pk", 123, 217)):
    assert ('#[cfg(feature = "%s")]\n        assert_eq!(fixed, %d);' % (_s, _f)) in _ct_src, _s
    assert ('#[cfg(feature = "%s")]\n        assert_eq!(room, %d);' % (_s, _r)) in _ct_src, _s

# ---------------------------------------------------------------------------
# Figure 2's numbers: printed on 2026-11-17 by a temporary test that rebuilt the
# fixture of `the_evidence_block_carries_the_approval` (moonblokz-blockchain
# 043ee83, schnorr, debug) and called the crate's own functions (node_value,
# subgroup_seed, VoteEngine::grown / ranks_above / creator_at_rank,
# open_approval, receive_support, build_evidence_block); the test was removed
# and the tree verified clean. The generator re-checks the arithmetic below.
# ---------------------------------------------------------------------------

CHAIN = [  # seq, creator, note, first_voted_node, consumed_votes, cvf
    (0, 0, "genesis", 0, 0, 0), (1, 0, "chain config", 0, 0, 0), (2, 0, "registers 1..5", 0, 0, 0),
    (3, 1, "credits node 4", 1, 0, 0), (4, 4, "credits node 1 x3", 4, 1005, 0), (5, 3, "credits node 5", 3, 0, 0),
    (6, 3, "credits node 2", 3, 0, 0), (7, 2, "d: deviation", 1, 1005, 3045),
]
VS = 1000          # vote_scale (one credit)
H, WIN = 7, 16     # verification horizon, window
NODE_VALUE = {0: "056fa4bf", 1: "dc469e61", 2: "aadaa65e", 3: "f673e689", 4: "10a8a174", 5: "9d611319"}
IN_A6 = {0: True, 1: True, 2: False, 3: True, 4: True, 5: False}
U, PROPOSER, P = 1, 2, 7
MEMBERS = [0, 4, 3]
AV6 = {0: 0, 1: 3030, 2: 1000, 3: 0, 4: 0, 5: 1005}
GROWN6 = {0: 0, 1: 3045, 2: 1005, 3: 0, 4: 0, 5: 1010}
ORDER6 = [1, 5, 2, 0, 3, 4]
AV7 = {0: 1000, 1: 0, 2: 0, 3: 0, 4: 0, 5: 1010}
GROWN7 = {0: 1005, 1: 0, 2: 0, 3: 0, 4: 0, 5: 1015}
ARRIVALS = [(3, 2), (0, 0)]        # (supporter, rank)
SVS = 15115
LATE = [(5, 1015)]
PAYLOAD_HEX = ("0b3b000000000000070000000305000297" "11bff6c6b26766db3379c77f450203705e23f89108b64398021259603bbb7257e0"
               "81bc2a01968574651c3c71bb153b05edded2f477816c90b0d7fe1258f99a19cca37abb209883fe6caf220332f52082f69189582d1d"
               "88dd371258592197f0010005000000f7030000")
EVIDENCE_LEN, EVIDENCE_PAYLOAD = 244, 122
D_HASH = "97791cfa"
P5_MEMBERS = [3, 0, 4]
DELAY = 300000

# Checks: the ranking, the threshold, the bitmap, DEC-216's value, the late list, the layout.
_a_prime = [n for n in range(6) if IN_A6[n] and n not in (U, PROPOSER)]
assert _a_prime == [0, 3, 4]
assert sorted(_a_prime, key=lambda n: NODE_VALUE[n]) == MEMBERS
_m = 2 * (len(_a_prime) // 2 + 1) - 1
_r_eff = _m // 2 + 1
assert (_m, _r_eff) == (3, 2)
assert sorted(ORDER6, key=lambda n: (-AV6[n], n)) == ORDER6 and ORDER6[0] == U
_k = ORDER6.index(PROPOSER)
_terms = [(GROWN6[n] + VS) for n in ORDER6[:_k + 1]]
_sum = sum(_terms)
assert (_k, _sum, _r_eff * _sum - CHAIN[7][4]) == (2, 8060, SVS)
assert [(n, GROWN7[n]) for n in ORDER6[:_k] if n != U] == LATE
_bitmap = sum(1 << r for _, r in ARRIVALS)
assert _bitmap == 0b101
_pl = bytes.fromhex(PAYLOAD_HEX)
assert len(_pl) == EVIDENCE_PAYLOAD and EVIDENCE_LEN == HDR["schnorr"] + EVIDENCE_PAYLOAD
assert int.from_bytes(_pl[0:8], "little") == SVS and int.from_bytes(_pl[8:12], "little") == P
assert _pl[12] == _m and _pl[13] == _bitmap
assert int.from_bytes(_pl[14:16], "big") == 2                                   # Schnorr aggregate count
_fx = fixed_size("schnorr", _m, 2)
assert _fx == 114 and int.from_bytes(_pl[_fx - 2:_fx], "little") == len(LATE)
assert (int.from_bytes(_pl[_fx:_fx + 4], "little"), int.from_bytes(_pl[_fx + 4:_fx + 8], "little")) == LATE[0]
assert GROWN6[2] == CHAIN[7][4] and GROWN6[1] == CHAIN[7][5]     # cv(d) = I(av_2), cvf(d) = I(av_u)

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

STATS = [
    ("story", "6.6", "proposer-side support accumulation, the approval evidence block, FR29 precedence and pacing"),
    ("repos", "3 + KB", "chain-types, vote, blockchain; moonblokz-info #79 (ratification) and #80 (built status)"),
    ("lines", "+%d / &#x2212;%d" % (_ADD, _DEL), "%d of the additions are test code, %d doc-comments" % (_B["test"], _B["doc"])),
    ("tests", "431 &#x2192; 471", "blockchain <code>cargo test --lib</code>, under each of schnorr / bls-min-sig / "
                                  "bls-min-pk; chain-types 88 &#x2192; 92 (+9 doctests); vote 58 &#x2192; 60"),
    ("clippy", "0 new", "<code>-D warnings</code>, all targets; <code>cargo fmt --check</code> clean"),
    ("new unsafe", "1", "<code>ApprovalAccumulator::init</code> (in-place zeroing); Miri <code>init_</code> green"),
    ("public API", "+9 / +2", "chain-types: <code>ApprovalView</code>, <code>approval_fixed_size</code>, "
                              "<code>approval_payload_mut</code>, 6 layout constants; vote: <code>grown</code>, "
                              "<code>ranks_above</code>; blockchain: <code>pub(crate)</code> only"),
    ("static RAM", "+%s&#xA0;B" % nb(_RAM_GROWTH), "the accumulator (Schnorr); nothing else"),
    ("mutations", "30 / 30", "N1&#x2013;N32 each fail &#x2265; 1 test; N15 / N22 are the crypto crate&#x2019;s (Story 6.16)"),
    ("BLS profiles", "356&#x2192;330 / 291&#x2192;211", "<code>MAX_NODES</code> re-fitted for the accumulator "
                                                         "(min-sig / min-pk); Core 1 unchanged"),
]

BUDGET = [
    ("production logic", _B["logic"], "add"),
    ("doc-comments", _B["doc"], "doc"),
    ("test code", _B["test"], "test"),
    ("comments / blank / attrs", _B["misc"], "misc"),
]

# ---------------------------------------------------------------------------
# Figure 1: one approval round, end to end
# ---------------------------------------------------------------------------


def _ev(kind, story, text, tip):
    return '<div class="ev %s" data-tip="%s"><span class="evs">%s</span>%s</div>' % (kind, tip, story, text)


_S = "6.6"
_LANES = [
    ("prop", "<b>proposer</b><small>node 2, the local node; deviates at <code>p = 7</code></small>"),
    ("sup", "<b>subgroup</b><small><code>A&#x2032; = {0, 3, 4}</code>, <code>m = 3</code>, <code>r_eff = 2</code></small>"),
    ("rel", "<b>relays</b><small>any node: FR26 intake</small>"),
    ("oth", "<b>other nodes</b><small>receive the evidence</small>"),
]
_STEPS = ["1 &#xB7; deviate", "2 &#xB7; open", "3 &#xB7; endorse", "4 &#xB7; relay", "5 &#xB7; accumulate",
          "6 &#xB7; pace", "7 &#xB7; build", "8 &#xB7; admit &#x2192; release"]
_HERE = (2, 5, 6, 7, 8)
_CELLS = {
    ("prop", 1): [_ev("later", "Story 8.3", "creates <code>d@7</code> on #6: creator 2, <code>first_voted_node = 1</code> "
                                            "(<code>u</code>), deviation form",
                      "Block creation is Epic 8's; the tests build d with the deviation_after fixture.")],
    ("prop", 2): [_ev("here", _S + " &#xB7; seam", "<code>open_approval(d)</code>: subgroup once, ranked <code>[0, 4, 3]</code>",
                      "pub(crate), no production caller until Epic 8 (8.3 / 8.5). Figure 2 shows the ranking.")],
    ("sup", 3): [_ev("later", "Story 6.4", "<code>evaluate_support</code> signs <code>MBSUP &#x2016; 2 &#x2016; 7 &#x2016; "
                                           "h(d)</code>",
                     "Production emission is off: grace_admits is false until Story 8.5."),
                 _ev("here", _S + " &#xB7; live", "replay completion judged at <code>p</code>; a validated evidence at "
                                                  "<code>p</code> stops support; an unverified <code>u</code>-block no longer does",
                     "D6 (DEC-240) and D5 (DEC-239, amending DEC-233): two changes inside 6.4's emission step.")],
    ("rel", 4): [_ev("later", "Story 6.5", "FR26 intake, dedupe, relay: unchanged for every tuple but the proposer&#x2019;s own",
                     "receive_support's public outcome is unchanged.")],
    ("prop", 5): [_ev("here", _S + " &#xB7; live", "intake hook: node 3 &#x2192; rank 2 stored; node 0 &#x2192; rank 0 "
                                                   "stored; <b>2 = r_eff</b>",
                      "accumulate_support: liveness, rank lookup, held / complete, deferred verification, store. A non-member "
                      "or a bad deferred signature is Rejected."),
                  _ev("quiet", _S, "a duplicate rank or a support past <code>r_eff</code>: <code>Accepted</code>, not stored",
                      "Valid FR26 messages, relayed; only storage is refused (D3).")],
    ("prop", 6): [_ev("here", _S + " &#xB7; seam", "<code>approval_step</code>: <code>Hold</code> / <code>WaitUntil</code> "
                                                   "/ <code>Replay</code> while incomplete; <code>Evidence</code> when complete "
                                                   "and the drop is clean",
                      "FR29: replays paced by deviation_replay_insertion_delay_ms (300 000 ms by default); the D6 cap holds a "
                      "replay that would close p while incomplete. Consumer Story 8.4."),
                  _ev("later", "Story 8.4", "emits the replays; owns the last-emission deadline",
                      "FR46's fifth tracked deadline (D9).")],
    ("prop", 7): [_ev("here", _S + " &#xB7; seam", "<code>build_evidence_block</code> &#x2192; #8, 244&#xA0;B: value "
                                                   "15&#xA0;115, bitmap <code>0b101</code>, late <code>[(5, 1015)]</code>",
                      "Rewinds the live engine to p - 1 and restores it; signs; emits nothing. Called from on_tick only.")],
    ("rel", 7): [_ev("later", "Story 8.4", "emits the evidence; it travels like any block", "No new radio message.")],
    ("oth", 8): [_ev("here", _S, "Tier 1: exact framing (no byte after the payload)",
                     "DEC-256, every payload type; the evidence's fields are checked by 6.7."),
                 _ev("later", "Story 6.7", "Tier 1 fields and Tier 3 content (value, signers, late list)",
                     "Until then, AR-025: a signature-verified type-4 naming p is trusted for the stop.")],
    ("sup", 8): [_ev("here", _S + " &#xB7; live", "holding a validated evidence at <code>p</code>: no further support at "
                                                  "<code>p</code>", "The evidence half of FR12's resolution stop (DEC-183).")],
    ("prop", 8): [_ev("here", _S + " &#xB7; live", "own evidence admitted &#x2192; <code>approval_live</code> false: "
                                                   "released", "Release and discard are one lazy rule (D5).")],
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
    '<div class="strip-legend"><span class="lg"><i class="ev-here"></i>built in Story 6.6 (live or seam)</span>'
    '<span class="lg"><i class="ev-later"></i>another story (number on the box)</span>'
    '<span class="lg"><i class="ev-quiet"></i>an outcome of the 6.6 code</span></div>'
) + _swimlane() + "</div>" + (
    '<p class="prodnote"><b>Live versus seam.</b> Live today: the intake hook, the liveness predicate, and the two '
    'changes to 6.4&#x2019;s emission. Seams with no production caller until Epic 8 '
    '(<code>#[cfg_attr(not(test), allow(dead_code))]</code>): <code>open_approval</code>, <code>build_evidence_block</code>, '
    '<code>approval_step</code>. And no node emits a support in production yet (<code>grace_admits</code> is '
    '<code>false</code> until Story 8.5), so no accumulator opens outside the tests and the footprint probe.</p>')

# ---------------------------------------------------------------------------
# Figure 2: the mechanism on the_evidence_block_carries_the_approval
# ---------------------------------------------------------------------------


def _cell(seq, creator, note, cls, tip):
    return ('<div class="sc %s" data-tip="%s">#%d<small>node %d</small><small class="nt">%s</small></div>'
            % (cls, tip, seq, creator, note))


def _chain_strip():
    cells = []
    for seq, creator, note, fvn, cv, cvf in CHAIN:
        cls = "z-win"
        if seq == P - 1:
            cls = "z-win par"
        if seq == P:
            cls = "z-dev"
        tip = "creator %d, first_voted_node %d, consumed_votes %d, cvf %d" % (creator, fvn, cv, cvf)
        cells.append(_cell(seq, creator, note, cls, tip))
    cells.append('<div class="sc z-new" data-tip="the block build_evidence_block returns: creator 2, first_voted_node 2, '
                 'consumed_votes 0, cvf 0, previous_hash = hash(d) = %s..., 244 B">#8<small>node 2</small>'
                 '<small class="nt">evidence</small></div>' % D_HASH)
    return '<div class="strip9">%s</div>' % "".join(cells)


def _rank_table():
    rows = []
    rank = {n: i for i, n in enumerate(MEMBERS)}
    for n in range(6):
        why = ("u (tops the order at #6)" if n == U else "the proposer" if n == PROPOSER
               else "created no block in the window" if not IN_A6[n] else "")
        in_ap = n in MEMBERS
        rows.append('<tr%s><th scope="row">node %d</th><td class="%s">%s</td><td class="%s">%s</td>'
                    '<td class="num mono">%s&#x2026;</td><td class="num">%s</td></tr>'
                    % (' class="hl"' if in_ap else "", n, "ok" if IN_A6[n] else "dim", "yes" if IN_A6[n] else "no",
                       "ok" if in_ap else "dim", "yes" if in_ap else "no &#x2014; " + why, NODE_VALUE[n],
                       "<b>%d</b>" % rank[n] if in_ap else "&#x2014;"))
    return ('<table class="sites mini"><thead><tr><th>Node</th><th>in <code>A</code> at #6</th><th>in <code>A&#x2032;</code>'
            '</th><th class="num">node value (high word)</th><th class="num">rank</th></tr></thead><tbody>%s</tbody></table>'
            % "".join(rows))


def _arrivals():
    out = []
    held = 0
    for i, (n, r) in enumerate(ARRIVALS, 1):
        held += 1
        out.append('<div class="pb pbnew" data-tip="receive_support: FR26 checks pass, (iv-b) skipped for the own tuple, '
                   'rank lookup in members, signature already verified by FR26 (ii), stored">'
                   '<b>arrival %d</b><span>node %d &#x2192; rank %d</span><small>stored; held %d of 2</small></div>'
                   % (i, n, r, held))
    out.append('<div class="pb" data-tip="held_in_rank_order walks ranks 0..m: the aggregation and the bitmap follow '
               'rank, not arrival"><b>rank order</b><span>[0, 2]</span><small>signers node 0, node 3</small></div>')
    out.append('<div class="pb pbnew" data-tip="D7: rank j is bit j %% 8 of byte j / 8, LSB-first; bits at or above m '
               'are zero"><b>bitmap</b><span>0b00000101</span><small>one byte: &#x2308;3/8&#x2309;</small></div>')
    return '<div class="pipe-row">%s</div>' % '<span class="pa">&#x2192;</span>'.join(out)


def _rewind():
    steps = [
        ("engine at the head", "#7 = <code>d</code>", "the live vote engine: node 5 1010, node 0 1000, others 0", ""),
        ("undo <code>d@7</code>", "1 block above <code>p &#x2212; 1</code>", "vote_step(undo): one read, undo_block", "pbnew"),
        ("read at <code>p &#x2212; 1</code>", "#6: order 1, 5, <b>2</b>, 0, 3, 4", "step(self, false): u = top_creator = 1; "
         "the proposer ranks k = 2", "pbnew"),
        ("re-apply <code>d@7</code>", "restore", "vote_step(apply): the engine is back at the head, byte-identical", "pbnew"),
        ("read at the tip", "#7: node 5 &#x2192; grown 1015", "step(self, true): the late values after the evidence "
         "block's interest step", "pbnew"),
    ]
    out = ['<div class="pb %s" data-tip="%s"><b>%s</b><span>%s</span></div>' % (c, t, a, b) for a, b, t, c in steps]
    return '<div class="pipe-row">%s</div>' % '<span class="pa">&#x2192;</span>'.join(out)


def _value_table():
    rows = []
    for rank, n in enumerate(ORDER6):
        in_sum = rank <= _k
        role = "u" if n == U else ("proposer (k = %d)" % _k if n == PROPOSER else ("late" if in_sum else ""))
        late = next((v for i, v in LATE if i == n), None)
        rows.append('<tr%s><td class="num">%d</td><th scope="row">node %d</th><td>%s</td><td class="num">%s</td>'
                    '<td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td></tr>'
                    % (' class="hl"' if in_sum else "", rank, n, role, nb(AV6[n]), nb(GROWN6[n]),
                       ("%s" % nb(GROWN6[n] + VS)) if in_sum else "&#x2014;",
                       nb(AV7[n]), ("<b>%s</b>" % nb(late)) if late is not None else "&#x2014;"))
    return ('<div class="scroll"><table class="sites mini"><thead><tr><th class="num">rank at #6</th><th>Node</th><th>role</th>'
            '<th class="num"><code>av</code> at #6</th><th class="num"><code>grown(av)</code></th>'
            '<th class="num"><code>+ vs</code> (in <code>B_k</code>)</th><th class="num"><code>av</code> at #7</th>'
            '<th class="num">late value <code>grown(av_tip)</code></th></tr></thead><tbody>%s</tbody></table></div>' % "".join(rows))


_SEGS = [  # label, start, end, class, tip
    ("supporter_vote_sum", 0, 8, "pk", "u64 LE: 15 115 = 0x3B0B"),
    ("deviation_sequence", 8, 12, "fx", "u32 LE: 7"),
    ("m", 12, 13, "fx", "u8: 3"),
    ("bitmap", 13, 14, "pop", "0x05: ranks 0 and 2"),
    ("aggregate: count, s, r(node 0), r(node 3)", 14, 112, "sg", "98 B = 34 + 32 x 2; count u16 big-endian = 2, then s, then each signer's r in rank order"),
    ("late_count", 112, 114, "fx", "u16 LE: 1"),
    ("late entry", 114, 122, "pop", "node 5 (u32 LE) and 1015 (u32 LE)"),
]


def _payload_bar():
    segs = "".join('<span class="rf %s" style="flex:%d 1 0" data-tip="%s: bytes %d..%d; %s">%s<small>%d..%d</small></span>'
                   % (c, max(e - b, 6), lab, b, e, tip, lab, b, e) for lab, b, e, c, tip in _SEGS)
    return '<div class="regbar">%s</div>' % segs


D_MECH = "HTML:" + (
    '<p class="bytes-h">The chain (the <code>support_chain(2)</code> fixture plus <code>a6</code>; window <code>W = 16</code>, '
    'horizon <code>H = 7</code>, <code>vote_scale = 1000</code>)</p>'
    '<div class="strip-wrap"><div class="strip-legend"><span class="lg"><i class="z-win"></i>active chain</span>'
    '<span class="lg"><i class="z-par"></i><code>p &#x2212; 1</code>: where the subgroup and the order are taken</span>'
    '<span class="lg"><i class="z-dev"></i>the deviation <code>d@7</code></span>'
    '<span class="lg"><i class="z-new"></i>the evidence block built</span></div>' + _chain_strip() + '</div>'
    '<div class="two">'
    '<div><p class="bytes-h">&#x2460; The subgroup at open: <code>A&#x2032; = A \\ {proposer, u}</code>, ranked by node value</p>'
    + _rank_table() +
    '<p class="dia-c">Seed <code>H(MBSEED &#x2016; 7 &#x2016; currency stub &#x2016; 2) = 415cb930&#x2026;</code>. '
    '<code>|A&#x2032;| = 3</code> gives <code>r = &#x230A;3/2&#x230B; + 1 = 2</code>, <code>m = 2r &#x2212; 1 = 3</code>: all '
    'three are members, in ascending node value <code>[0, 4, 3]</code>.</p></div>'
    '<div><p class="bytes-h">&#x2462; The value at <code>p &#x2212; 1</code> (DEC-216) and the late list (DEC-184)</p>'
    + _value_table() +
    '<p class="dia-c"><code>B_k = r_eff &#xB7; &#x3A3;<sub>j&#x2264;k</sub>(grown(av) + vs) = 2 &#xB7; (4&#xA0;045 + 2&#xA0;010 + '
    '2&#xA0;005) = 16&#xA0;120</code>; <code>supporter_vote_sum = B_k &#x2212; cv(d) = 16&#xA0;120 &#x2212; 1&#xA0;005 = '
    '<b>15&#xA0;115</b></code>. <code>cv(d) = 1&#xA0;005</code> is node 2&#x2019;s own credit from <code>a6</code> after '
    'interest. Late: the ranks above the proposer except <code>u</code> = node 5, valued at the tip: <b>1&#xA0;015</b>.</p></div>'
    '</div>'
    '<p class="bytes-h">&#x2461; Supports arrive out of rank order; the evidence follows rank</p>' + _arrivals() +
    '<p class="bytes-h">&#x2463; The scoped rewind of the live engine (direct case: <code>d</code> is the head)</p>' + _rewind() +
    '<p class="bytes-h">&#x2464; The payload written in place: 122&#xA0;B (fixed part 114 + one late entry), block 244&#xA0;B</p>'
    '<div class="strip-wrap"><div class="regs">' + _payload_bar() + '</div></div>'
)

DIAGRAMS_TOP = [
    ("d-flow", "One approval round, end to end: what Story 6.6 builds and what it leaves to Epic 8 and Story 6.7", E_FLOW,
     "The proposer, subgroup and values are those of figure 2&#x2019;s fixture. Accent boxes are 6.6 code (&#x201C;live&#x201D; "
     "runs in production today, &#x201C;seam&#x201D; has no production caller yet); dashed boxes are other stories with "
     "their number. Hover a box for the function and the rule it implements."),
    ("d-mech", "The mechanism on a real fixture: <code>the_evidence_block_carries_the_approval</code>", D_MECH,
     "Every number was printed by a temporary test that rebuilt this test&#x2019;s fixture on the Schnorr build and called the "
     "crate&#x2019;s own functions (<code>subgroup_seed</code>, <code>node_value</code>, <code>VoteEngine::grown</code> / "
     "<code>ranks_above</code>, <code>open_approval</code>, <code>receive_support</code>, <code>build_evidence_block</code>); "
     "it was removed and the tree verified clean. The generator re-checks the ranking, the threshold, the bitmap, the "
     "DEC-216 arithmetic, the late list and every payload offset against the printed payload bytes. Hover a cell for its "
     "header fields or bytes."),
]

# ---------------------------------------------------------------------------
# Worked examples (lower)
# ---------------------------------------------------------------------------

_FR29 = [
    ("6", "none", "1 of 2", "&#x2014;", "Hold", "wait for supports: the evidence needs r_eff"),
    ("6", "unreadable", "1 of 2", "&#x2014;", "Hold", "never taken as no obligation"),
    ("6", "seed source", "1 of 2", "last 100, now 150", "WaitUntil(300&#xA0;100)", "paced from the last emission, not from now"),
    ("6", "seed source", "1 of 2", "now 300&#xA0;099", "WaitUntil(300&#xA0;100)", "one ms short"),
    ("6", "seed source", "1 of 2", "now 300&#xA0;100", "Replay", "the boundary is inclusive"),
    ("11", "seed source", "1 of 2", "delay passed", "Replay", "a replay at 12: p = 6 &gt; 12 &#x2212; 7 = 5, p stays open"),
    ("12", "seed source", "1 of 2", "delay passed", "<b>Hold</b>", "D6 cap: a replay at 13 would put p = 6 &#x2264; 13 &#x2212; 7"),
    ("6", "none", "2 of 2", "last 100, now 100", "<b>Evidence</b>", "never paced (FR29), never gated by FR45"),
    ("6", "unreadable", "2 of 2", "&#x2014;", "Hold", "still never taken as clean"),
    ("12", "seed source", "2 of 2", "delay passed", "<b>Replay</b>", "complete: the cap is lifted"),
]

D_FR29 = "HTML:" + '<div class="scroll"><table class="sites"><thead><tr><th class="num"><code>tip_seq</code></th>' \
    '<th>next drop&#x2019;s obligation</th><th>held</th><th>time (ms)</th><th><code>ApprovalStep</code></th><th>why</th>' \
    '</tr></thead><tbody>' + "".join(
        '<tr><td class="num">%s</td><td>%s</td><td>%s</td><td class="mono">%s</td><td class="mono">%s</td><td class="dim">%s</td></tr>'
        % r for r in _FR29) + '</tbody></table></div>'

_BOUND = []
for _head in range(7, 14):
    _floor = _head - H
    _open_bound = 6 + H > _head
    _p_gt_f = 6 > _floor
    _BOUND.append((_head, _floor, _open_bound, _p_gt_f, _open_bound and _p_gt_f, _head <= 13))

D_BOUND = "HTML:" + '<div class="scroll"><table class="sites"><thead><tr><th class="num"><code>S_head</code></th>' \
    '<th class="num"><code>S_head &#x2212; H</code> (F follows it)</th><th><code>p + H &gt; S_head</code></th>' \
    '<th><code>p &gt; F</code></th><th>live, incomplete</th><th>live, complete (as built)</th>' \
    '<th>live, complete, if <code>p &gt; F</code> were unconditional</th></tr></thead><tbody>' + "".join(
        '<tr><td class="num">%d</td><td class="num">%d</td><td class="%s">%s</td><td class="%s">%s</td><td class="%s">%s</td>'
        '<td class="ok">yes</td><td class="%s">%s</td></tr>'
        % (h, f, "ok" if a else "no", "yes" if a else "no", "ok" if b else "no", "yes" if b else "no",
           "ok" if c else "no", "yes" if c else "<b>no</b>", "ok" if b else "no", "yes" if b else "<b>no &#x2014; dies</b>")
        for h, f, a, b, c, _ in _BOUND) + '</tbody></table></div>'

D_RESTART = "HTML:" + '<div class="scroll"><table class="sites"><thead><tr><th>Step</th><th>Before DEC-256</th>' \
    '<th>After (Tier 1 exact framing)</th></tr></thead><tbody>' + "".join(
        '<tr><th scope="row" class="lbl">%s</th><td class="%s">%s</td><td class="%s">%s</td></tr>' % r for r in [
            ("The block", "", "a transaction block #6 by node 1 on Story 6.4&#x2019;s chain, 3 bytes appended after its last "
                              "transaction, signed over all 228 wire bytes (<code>content_length</code> = 225)", "", "the same"),
            ("Live <code>receive_block</code>", "no", "accepted; becomes the head #6",
             "ok", "<code>Rejected(InvalidEvidence)</code>: Tier&#xA0;1 <code>MalformedPayload</code>; the head stays #5"),
            ("A child #7 on it", "no", "accepted live", "ok", "never built: its parent was refused"),
            ("Restart (<code>initialize_from_storage</code>)", "no",
             "the slot is trimmed to 225&#xA0;B, which no longer verify: the block is held under neither hash, the head falls "
             "back to #5, #7 is orphaned", "ok", "the clean 225-byte block survives: <code>ResumedReady</code>, head #6"),
        ]) + '</tbody></table></div>'


def _room_rows():
    out = []
    for s in SCHEMES:
        c, v = AGG[s]
        out.append('<tr><th scope="row">%s</th><td class="num">%d</td><td class="num">%d + %d&#xB7;n = %d</td>'
                   '<td class="num"><b>%s</b></td><td class="num">%d</td><td class="num"><b>%d</b></td>'
                   '<td class="num">%s</td></tr>'
                   % (s, HDR[s], c, v, c + v * 40, nb(fixed_size(s, 79, 40)), 2016 - HDR[s] - fixed_size(s, 79, 40),
                      room(s, 79, 40), nb(acc_ram(s))))
    return "".join(out)


D_ROOM = "HTML:" + '<div class="scroll"><table class="sites"><thead><tr><th>Scheme</th><th class="num">header</th>' \
    '<th class="num">aggregate, 40 signers</th><th class="num">fixed part (m = 79)</th>' \
    '<th class="num">left in a 2016&#xA0;B block</th><th class="num">late entries that fit</th>' \
    '<th class="num">accumulator RAM</th></tr></thead><tbody>' + _room_rows() + '</tbody></table></div>'


_INTAKE = [
    ("node 1 (u)", "&#x2014;", "FR26 passes; signature verified by (ii)", "not a member", "Rejected", "0", "D3: a proven non-member is not relayed"),
    ("node 2", "&#x2014;", "FR26 passes; verified", "not a member", "Rejected", "0", "node 2 created nothing in the window"),
    ("node 3", "rank 0", "verified", "stored", "Accepted", "1", ""),
    ("node 3 again (past the dedupe cache)", "rank 0", "verified", "rank held: not stored", "Accepted", "1", "the first arrival wins"),
    ("node 0", "rank 1", "verified", "stored", "Accepted", "2 = r_eff", "complete"),
    ("node 4", "rank 2", "verified", "complete: not stored", "Accepted", "2", "past r_eff"),
    ("another tuple (proposer 4)", "&#x2014;", "verified", "untouched (plain relay)", "Accepted", "2", ""),
    ("sibling case: a forged support from a member", "a rank", "(ii) deferred: no derivable key", "read half, then verify: fails",
     "Rejected", "0", "the accumulator&#x2019;s one verification"),
]

D_INTAKE = "HTML:" + '<div class="scroll"><table class="sites"><thead><tr><th>Support (for proposer 5&#x2019;s <code>d@6</code>)</th>' \
    '<th>rank in <code>[3, 0, 4]</code></th><th>FR26 (iv-b) skipped; (ii)</th><th>accumulator</th><th>outcome</th>' \
    '<th>held</th><th>note</th></tr></thead><tbody>' + "".join(
        '<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td class="mono">%s</td><td class="num">%s</td><td class="dim">%s</td></tr>' % r
        for r in _INTAKE) + '</tbody></table></div>'

D_PROJ = """flowchart TD
  PC["pre-check, RAM only: every block above p-1 held; direct: tip is the head"] --&gt;|"fails"| N0["None, nothing changed"]
  PC --&gt; RW["undo the active blocks above p-1, head down, one read each"]
  RW --&gt;|"all undone"| S1["step at p-1: order, B_k, late ids"]
  RW --&gt;|"a read or undo fails"| RS["re-apply what this call undid"]
  S1 --&gt;|"direct case"| RS
  S1 --&gt;|"sibling case"| AP["apply d up to the tip, header checked; step at the tip"]
  AP --&gt; UB["undo the applied branch"]
  UB --&gt;|"ok"| RS
  UB --&gt;|"an undo fails"| RE["re-enter collecting, FR22 once more"]
  RS --&gt;|"ok"| OK["direct: step at the head = tip; engine byte-identical"]
  RS --&gt;|"a re-apply fails"| RE
"""

DIAGRAMS_LOW = [
    ("d-intake", "The own-tuple intake, step by step (<code>accumulation_keeps_the_first_support_of_each_rank</code>)", D_INTAKE,
     "Proposer 5&#x2019;s <code>d@6</code> on the 6.4 chain: <code>A&#x2032; = {0, 3, 4}</code>, ranked <code>[3, 0, 4]</code> "
     "(printed by the same temporary test), <code>r_eff = 2</code>. The test counts three verifications for the first three "
     "supports (once each, by FR26) and no (iv-b) evaluation. The last row is "
     "<code>sibling_supports_are_verified_by_the_accumulator</code>: in DEC-200&#x2019;s sibling case FR26 defers the "
     "signature, so the accumulator verifies it, once."),
    ("d-fr29", "FR29&#x2019;s decision function on the <code>p = 6</code>, <code>H = 7</code> fixture "
               "(<code>approval_step_follows_fr29</code>)", D_FR29,
     "<code>deviation_replay_insertion_delay_ms</code> = 300&#xA0;000 (configuration ID 27, default). The cap is "
     "<code>p + H &#x2264; tip_seq + 1</code> while incomplete: the replay at <code>tip_seq + 1</code> would close "
     "<code>p</code> by the support floor and FR58, so the proposer holds and supports keep arriving under the amended "
     "FR12 (nothing extends, nothing drops)."),
    ("d-bound", "Why <code>p &gt; F</code> is checked only while incomplete (the DEC-239 amendment)", D_BOUND,
     "<code>a_complete_package_outlives_the_bound</code>: seven blocks above <code>d@6</code> bring the head to #13 and the "
     "floor to <code>F &#x2265; 6</code>. Since <code>F</code> follows <code>S_head &#x2212; H</code>, <code>p &gt; F</code> is "
     "the same test as <code>p + H &gt; S_head</code>; an unconditional <code>p &gt; F</code> would kill a complete package "
     "exactly where D6 lifts the cap. The ready-entry floor (DEC-214) is checked at open."),
    ("d-restart", "The restart-loss bug the story found and fixed (DEC-256)", D_RESTART,
     "From the investigation recorded in deferred-work and pinned by <code>a_block_with_bytes_after_its_payload_is_refused</code>. "
     "The transaction and balance views checked counts, not the remaining length; only the chain-config envelope was exact. "
     "Any creator could produce such a block; every node restarting from storage would then cut its chain below it."),
    ("d-room", "The evidence&#x2019;s fixed part and late-entry room per scheme (<code>required_support = 40</code>)", D_ROOM,
     "Computed from the crypto constants by <code>approval_fixed_size</code> (13 + &#x2308;79/8&#x2309; + aggregate + 2) and "
     "pinned per scheme by <code>approval_fixed_size_matches_the_ratified_layout_figures</code>; the generator re-checks both "
     "pins. At <code>required_support = 50</code> on Schnorr: 1&#xA0;662&#xA0;B, 29 entries. Accumulator RAM: 4 + 32 + 3 + "
     "99&#xB7;4 + 50 + 50&#xB7;<code>MULTI_SIGNATURE_SIZE</code>, word-aligned; Schnorr&#x2019;s equals the measured growth."),
    ("d-proj", "<code>vote_projection</code>: every path restores, or re-enters collecting", D_PROJ,
     "The only outcome that leaves the engine changed is a failed restore, which is 6.3&#x2019;s <code>RestoreFailed</code>: "
     "re-enter collecting (DEC-205) and, if that reaches Ready, run FR22 once more (review P3). The restore re-reads blocks "
     "read moments earlier and the call writes no storage, so it fails only on a transient hardware fault."),
]

# ---------------------------------------------------------------------------
# Decisions, API, ACs, findings
# ---------------------------------------------------------------------------

RULINGS = [
    ("DEC-239 amended", "The floor test <code>p &gt; F</code> applies at open and only while the package is incomplete",
     "Project Lead, option (a), 2026-11-17. <code>F</code> is raised to <code>S_head &#x2212; H</code> at every evaluation, "
     "so an unconditional test would void D6&#x2019;s lift; the ready-entry part of <code>F</code> cannot pass <code>p</code> "
     "while the accumulator lives. Rejected: a separate ready-entry floor field (duplicated state)."),
    ("DEC-256", "Tier 1 requires exact payload framing for every type",
     "<code>content_length() == Some(len())</code>: no byte after the framed payload (FR27&#x2019;s &#x201C;no trailing "
     "bytes&#x201D;, generalised). Found by a test in this story; fixed here (option 3) rather than in a chore story."),
    ("DEC-257", "Chain acceptance guarantees room for an evidence block (owner Story 6.7)",
     "Configuration &#xA7;6 check 20: <code>block_size_limit &#x2265; HEADER_SIZE + approval_fixed_size(2&#xB7;required_support "
     "&#x2212; 1, required_support)</code>. Not built here: until it is, a small block size with a large "
     "<code>required_support</code> makes <code>build_evidence_block</code> return <code>None</code>."),
    ("BLS re-fit", "The BLS node profiles pay for the accumulator in nodes",
     "<code>bls-min-sig</code> 356 &#x2192; 330 nodes (margin 93&#xA0;B), <code>bls-min-pk</code> 291 &#x2192; 211 (margin "
     "29&#xA0;B), in <code>tools/footprint/probe/src/main.rs</code>; Core 1 stays 49 / 70&#xA0;KiB (no root&#x2019;s peak "
     "moved enough). Recorded in the KB (system constraints &#xA7;3.2 / &#xA7;3.4, DEC-254)."),
    ("builder stack", "The ~25&#xA0;KB Schnorr path through <code>build_evidence_block</code> is accepted",
     "Measured with a temporary probe root: 23&#xA0;972 / 38&#xA0;056 / 49&#xA0;776&#xA0;B (Schnorr / min-sig / min-pk), "
     "deepest at a failed restore&#x2019;s re-entry to collecting atop the builder&#x2019;s frame; below each scheme&#x2019;s "
     "<code>process_genesis</code> peak, so Core 1 is unchanged. Splitting the re-entry out would save about 4&#xA0;KB if Epic 8 "
     "needs it."),
]

DECISIONS = [
    ("D2", "DEC-236", "The ranked subgroup is computed once at open; exactly <code>r_eff</code> supports, one per rank, first "
                      "arrival wins; stored in wire form; aggregated at build time."),
    ("D3", "DEC-237", "For the own tuple the accumulator&#x2019;s checks are part of classification: a non-member or a bad "
                      "signature is <code>Rejected</code>; verified supports are not verified again."),
    ("D4", "DEC-238", "The <code>p &#x2212; 1</code> projection is a scoped in-place rewind of the live engine, restored on every "
                      "path; a failed restore re-enters collecting."),
    ("D5", "DEC-239", "One lazy predicate discards and releases; only validated blocks stop (also 6.4&#x2019;s emission "
                      "<code>u</code>-block half, amending DEC-233); residual AR-025."),
    ("D6", "DEC-240", "FR12&#x2019;s replay completion is anchored at <code>p</code>; the proposer holds a <code>p</code>-closing "
                      "replay while incomplete."),
    ("D7", "DEC-241", "<code>A</code> counts creators only; the signer bitmap stays, LSB-first."),
    ("D8", "DEC-242", "<code>late_count</code> is <code>u16</code>; the ids stay."),
    ("D9", "DEC-243", "Scope and seams; the FR29 deadline is FR46&#x2019;s fifth, owned by Story 8.4."),
]

API_ROWS = [
    ("<code>ApprovalView&lt;'a&gt;</code>: <code>from_payload</code>, <code>deviation_sequence</code>", "pub struct", "added pub",
     "Frames a type-4 payload; one accessor. Story 6.7 adds the others.", "chain-types block.rs"),
    ("<code>approval_fixed_size(m, n)</code>", "pub const fn &#x2192; usize", "added pub",
     "The one statement of the evidence layout without its late entries.", "chain-types block.rs"),
    ("<code>APPROVAL_PREFIX_SIZE</code> 13, <code>_DEVIATION_SEQUENCE_OFFSET</code> 8, <code>_M_OFFSET</code> 12, "
     "<code>_LATE_COUNT_SIZE</code> 2, <code>_LATE_ENTRY_SIZE</code> 8, <code>_MAX_SUBGROUP</code> 99", "pub const usize",
     "added pub", "Shared by the framing and the blockchain&#x2019;s writer (review P4).", "chain-types block.rs"),
    ("<code>BlockBuilder::approval_payload_mut(len)</code>", "&#x2192; Result&lt;&amp;mut [u8], BlockError&gt;", "added pub",
     "Write the evidence in place; refuses another payload type or an oversize length.", "chain-types block.rs"),
    ("<code>BlockView::content_length</code>", "type-4 arm", "modified pub",
     "Frames the evidence; the empty type-4 payload no longer frames.", "chain-types block.rs"),
    ("<code>VoteEngine::grown(value)</code>", "&#x2192; Result&lt;u32, VoteEngineError&gt;", "added pub",
     "FR37 step-1 interest under the engine&#x2019;s parameters.", "vote lib.rs"),
    ("<code>VoteEngine::ranks_above(a, b)</code>", "&#x2192; bool", "added pub", "The FR38 creator order.", "vote lib.rs"),
    ("<code>open_approval(d_idx)</code>", "pub(crate) &#x2192; bool", "seam",
     "Consumers Stories 8.3 / 8.5 (when the local node creates a deviation).", "blockchain api.rs"),
    ("<code>build_evidence_block(tip_idx, now)</code>", "pub(crate) &#x2192; Option&lt;Block&gt;", "seam",
     "Consumers Stories 8.3 / 8.4; from <code>on_tick</code> only.", "blockchain api.rs"),
    ("<code>approval_step(tip_seq, obligation, last_emit_ms, now)</code>", "pub(crate) &#x2192; ApprovalStep", "seam",
     "Consumer Story 8.4 (the deadline and the emission); Stories 9.2&#x2013;9.5 (replay content).", "blockchain api.rs"),
    ("<code>vote_projection(d_idx, tip_idx, now, step)</code>", "private &#x2192; bool", "internal",
     "Reused by Story 6.7 (Tier 3 of an incoming evidence) and Story 8.5 (the sibling&#x2019;s <code>cv</code> / <code>cvf</code>).",
     "blockchain api.rs"),
    ("<code>post_deviation_header(tip_seq, tip_hash)</code>", "private &#x2192; Option&lt;BlockHeader&gt;", "internal",
     "Reused by Stories 9.2&#x2013;9.5 (replay blocks); Story 7.2 adds <code>mined_amount</code>.", "blockchain api.rs"),
    ("<code>receive_support</code>", "pub, outcome unchanged", "modified pub",
     "Accumulates the own tuple; a non-member or bad deferred signature for it is <code>Rejected</code>.", "blockchain api.rs"),
]

AC_ROWS = [
    ("AC1", "<i>Moved to Story 6.16</i> (the DEC-194 aggregation with key bytes); verified in place here.", "&#x2014;", "&#x2014;"),
    ("AC2", "chain-types: the evidence payload is framed structurally from its own fields (padding ignored, the empty "
            "payload refused), written in place, read through <code>ApprovalView</code>.",
     "<a href=\"#ct-frame\"><code>approval_content_len</code></a>, <a href=\"#ct-consts\">layout constants</a>, "
     "<a href=\"#ct-view\"><code>ApprovalView</code></a>, <a href=\"#ct-paymut\"><code>approval_payload_mut</code></a>",
     "<code>content_length_frames_an_approval_and_ignores_its_padding</code>, "
     "<code>content_length_refuses_an_empty_or_malformed_approval</code>, <code>approval_view_&#x2026;</code>, "
     "<code>approval_fixed_size_matches_&#x2026;</code>, <code>approval_payload_mut_&#x2026;</code>; blockchain "
     "<code>fr59_restart_skips_&#x2026;</code> (flipped fixture)"),
    ("AC3", "vote: the post-interest snapshot and the creator order, stated once; no engine copy.",
     "<a href=\"#vote-grown\"><code>grown</code></a>, <a href=\"#vote-order\"><code>ranks_above</code></a>, "
     "<a href=\"#vote-scans\">three scans</a>",
     "<code>grown_matches_the_interest_apply_block_gives</code>, <code>ranks_above_is_the_creator_order</code>; the 58 "
     "existing vote tests unchanged"),
    ("AC4", "The accumulator (one static field, in-place init) and its open seam: the subgroup once, ranked by node value; "
            "every precondition refuses with no change; cleared at re-entry and FR5.",
     "<a href=\"#apr-acc\"><code>ApprovalAccumulator</code></a>, <a href=\"#api-open\"><code>open_approval</code></a>, "
     "<a href=\"#api-aprime\"><code>APrime</code></a>, <a href=\"#api-clears\">the clears</a>",
     "<code>open_ranks_the_subgroup_in_every_case</code>, the six <code>open_refuses_&#x2026;</code>, "
     "<code>a_second_open_replaces_the_first</code>, <code>the_subgroup_keeps_the_m_smallest_node_values</code>, "
     "<code>the_fr5_recovery_clears_the_accumulator</code>; constructor tests; Miri <code>init_</code>"),
    ("AC5", "Accumulation at intake for the own tuple: (iv-b) skipped, rank lookup, one per rank, deferred verification "
            "once; non-member or bad signature <code>Rejected</code>.",
     "<a href=\"#api-receive\"><code>receive_support</code></a>, <a href=\"#api-acceptable\"><code>support_is_acceptable</code></a>, "
     "<a href=\"#api-accumulate\"><code>accumulate_support</code></a>",
     "<code>accumulation_keeps_the_first_support_of_each_rank</code>, <code>sibling_supports_are_verified_by_the_accumulator</code>, "
     "<code>a_dead_accumulator_does_not_skip_the_subgroup_check</code>"),
    ("AC6", "One pure liveness predicate (discard = release, validated blocks only); the evidence half of 6.4&#x2019;s stop; "
            "the <code>u</code>-block half validated-only; FR12 replay completion at <code>p</code>.",
     "<a href=\"#api-live\"><code>approval_live*</code></a>, <a href=\"#api-evidence\"><code>holds_evidence_at</code></a>, "
     "<a href=\"#api-evaluate\"><code>evaluate_support</code></a>, <a href=\"#api-preserves\"><code>extension_preserves</code></a>",
     "<code>only_validated_blocks_stop_the_accumulator</code>, <code>a_dead_accumulator_is_cleared</code>, "
     "<code>the_own_evidence_releases_the_accumulator</code>, <code>the_evidence_half_stops_emission</code>, "
     "<code>support_ignores_an_obligation_due_above_the_deviation</code>, <code>an_unverified_u_block_stops_neither_&#x2026;</code>, "
     "<code>local_read_failures_and_other_sequences_never_discard</code>"),
    ("AC7", "The builder: the DEC-216 value and DEC-184 late list from a scoped rewind of the live engine, the rank-ordered "
            "aggregate, the LSB-first bitmap, the override header; restored on every path.",
     "<a href=\"#api-build\"><code>build_evidence_block</code></a>, <a href=\"#api-projection\"><code>vote_projection</code></a>, "
     "<a href=\"#api-aggregate\"><code>aggregate_supports</code></a>, <a href=\"#api-header\"><code>post_deviation_header</code></a>",
     "<code>the_evidence_block_carries_the_approval</code> (figure 2), <code>the_sibling_case_builds_the_direct_case_block</code>, "
     "<code>the_late_list_is_truncated_to_the_room</code>, <code>the_rewind_restores_or_reenters_collecting</code>, "
     "<code>the_builder_refuses_a_resolved_or_foreign_branch</code>"),
    ("AC8", "FR29&#x2019;s decision function: evidence never paced, replays paced, the D6 cap while incomplete, an unreadable "
            "tail holds; precedence by Story 9.1&#x2019;s binding.",
     "<a href=\"#api-step\"><code>approval_step</code></a>, <a href=\"#apr-step\"><code>ApprovalStep</code></a>",
     "<code>approval_step_follows_fr29</code>, <code>a_complete_package_outlives_the_bound</code>, "
     "<code>an_evidence_over_an_obligated_drop_is_refused</code>"),
    ("AC9", "Tests under all three schemes; negative checks N1&#x2013;N29 (+ N30&#x2013;N32 from the reviews); AR16 replay.",
     "<a href=\"#tests\">Tests</a>", "<code>the_evidence_is_replay_deterministic</code>; N1&#x2013;N32 except the crypto "
                                     "crate&#x2019;s N15 / N22, each failing &#x2265; 1 test"),
    ("AC10", "Gates, footprint per scheme (the accumulator only), BLS profiles re-fitted, the builder&#x2019;s frames measured, "
             "KB built status.", "<a href=\"#footprint\">Footprint</a>",
     "clippy / fmt / Miri green; footprint JSON; moonblokz-info #80"),
]

FINDINGS = [
    ("chunk 1 &#xB7; decision", "info", "deferred to 9.2", "A sibling <code>x</code>&#x2019;s replay completion is judged on the "
     "active branch&#x2019;s state",
     "<code>classify_tail_drop(p &#x2212; W)</code> reads the head&#x2019;s seed-source and UTXO flags; if the active "
     "<code>y@p</code> carried the replay, a sibling <code>x</code> that does not is still endorsed. Safety holds (Tier&#xA0;3 "
     "keeps such an <code>x</code> off the active chain); the support is wasted.",
     "Project Lead, option 1: exact off-chain classification belongs to Story 9.2; production emission is off until 8.5."),
    ("P1", "risk", "fixed", "The own-tuple (iv-b) skip needed a live accumulator",
     "With a dead accumulator an own-tuple support passed neither (iv-b) nor the rank lookup and was relayed.",
     "<code>own</code> requires <code>approval_live_ram()</code>; pinned by "
     "<code>a_dead_accumulator_does_not_skip_the_subgroup_check</code> (N31). <a href=\"#api-acceptable\">Card</a>."),
    ("P2", "risk", "fixed", "The sibling branch was applied without a vote-header check",
     "<code>undo_block</code> restores a creator from the header snapshot, so the restore was exact only if the header was.",
     "<code>vote_step(.., check = true)</code> runs <code>check_header</code> first; pinned by "
     "<code>a_sibling_branch_with_a_wrong_vote_header_is_not_applied</code> (N32). <a href=\"#api-reenter\">Card</a>."),
    ("P3", "warn", "fixed", "The restore-failure re-entry dropped <code>reenter_collecting</code>&#x2019;s result",
     "The <code>compare_and_switch</code> precedent runs one more FR22 comparison after a re-entry that reaches Ready.",
     "<code>reenter_after_failed_restore</code>; covered by the existing re-entry test."),
    ("P4&#x2013;P8", "info", "fixed", "Layout stated once, a compile-time bound, one liveness pass, test-only derives, docs",
     "<ul class=\"notes\"><li>P4: the writer hard-coded offsets 0 / 8 / 12 and the 2&#xA0;B count; <code>MAX_SUBGROUP</code> "
     "duplicated chain-types.</li><li>P5: no bound <code>MAX_SUBGROUP &#x2264; u8::MAX</code>.</li><li>P6: the builder evaluated "
     "the RAM half twice and re-read <code>d</code>.</li><li>P7: <code>ApprovalStep</code> derived <code>PartialEq</code> in "
     "production.</li><li>P8: two doc comments overclaimed the order of checks.</li></ul>",
     "Constants exported from chain-types; <code>const _</code> assert; one pass with <code>u</code> from the one header read; "
     "<code>cfg_attr(test, derive(..))</code>; docs corrected."),
    ("chunk 1 &#xB7; defer", "warn", "deferred to 6.7", "Any signature-verified type-4 block naming <code>p</code> stops support",
     "Whatever its content or ancestry, it stops emission and kills the accumulator, and costs a read per evidence scan.",
     "The recorded residual AR-025 (DEC-239); Story 6.7&#x2019;s validation makes it exact and scopes the scan to evidence "
     "above the same <code>p &#x2212; 1</code>."),
    ("chunk 2 &#xB7; 14 patches", "info", "fixed", "Tests tightened (13) and added (9): blockchain 461 &#x2192; 471",
     "<ul class=\"notes\"><li>FR29 / ordering pins assert exactly (<code>TailUnreadable</code> with a complete package, the "
     "<code>WaitUntil</code> boundary, distinct times).</li><li>Open refusals isolated, one cause each; a second open resets "
     "<code>held</code>; <code>m &lt; |A&#x2032;|</code> with <code>required_support = 1</code>.</li><li>Lifecycle: a heavier "
     "<code>y</code> after the open keeps it; FR5 clears; read failures never discard.</li><li>Builder refusals; a longer sibling "
     "branch; exact read counts in test 8b; truncation at room = fixed part.</li><li>Late-entry room per scheme (69 / 229 / "
     "217); Tier&#xA0;1 refuses a framed evidence plus one byte.</li></ul>", "All applied."),
    ("chunk 2 &#xB7; 3 defers", "warn", "deferred", "Behaviour the 16-slot fixtures cannot reach",
     "<ul class=\"notes\"><li>The D6 converse is not observable end to end (Tier&#xA0;3 refuses an active <code>x</code> first; a "
     "sibling&#x2019;s classification is the 9.2 item).</li><li>The builder&#x2019;s bitmap for ranks &#x2265; 8 needs "
     "<code>|A&#x2032;| &#x2265; 9</code>.</li><li>A complete package carried until <code>p &#x2212; 1</code> leaves the window "
     "needs <code>W</code> blocks above <code>d</code>.</li></ul>", "Owners 9.2, none (a larger fixture), 9.x / 6.7."),
    ("dismissed", "info", "dismissed (13 + 15)", "Notable dismissals",
     "<ul class=\"notes\"><li>&#x201C;Clear the accumulator in the predicate&#x201D;: AC6 makes clearing lazy and "
     "<code>&amp;mut</code>-only by design.</li><li>&#x201C;<code>engine_votes</code> is not the whole engine&#x201D;: it "
     "covers all 16 nodes; parameters never change.</li><li>&#x201C;Keep-first versus keep-last per rank&#x201D;: signing is "
     "deterministic, and N4 is caught.</li><li><code>approval_step</code> without a configuration: unreachable in Ready, "
     "where liveness fails first.</li></ul>", "No change."),
]

# ---------------------------------------------------------------------------
# File sections, tests, checklist
# ---------------------------------------------------------------------------

LEFTOVER_WHAT = {
    ("bc", API): "<code>creator_block_at</code>&#x2019;s doc: <code>validated_only</code> now serves FR26 (iv-c), FR12 emission "
                 "and the accumulator alike (DEC-233 as amended by D5).",
    ("bc", SV): "<code>Tier1Failure::MalformedPayload</code>&#x2019;s doc names bytes after the framed length.",
}

FILE_SECTIONS = [
    ("ct", "src/lib.rs", "Re-exports.", ["ct-lib"]),
    ("ct", CT_B, "The evidence layout, its framing, its view and the in-place writer (most additions are tests).",
     ["ct-imports", "ct-consts", "ct-frame", "ct-content", "ct-view", "ct-paymut"]),
    ("vote", VL, "The interest step and the creator order, exposed and stated once.", ["vote-grown", "vote-order", "vote-scans"]),
    ("bc", APR, "The accumulator, the FR29 answer type and the test-only seams.",
     ["apr-imports", "apr-acc", "apr-ops", "apr-step", "apr-seams"]),
    ("bc", API, "Intake hook, liveness, 6.4&#x2019;s two changes, open, builder, projection, FR29 step (tests: 1&#xA0;622 "
                "added lines, tabulated below). Four methods git shows as removed and re-added "
                "(<code>grace_admits</code>, <code>circulating_currency_at</code>, <code>header_at</code>, "
                "<code>sign_support</code>) only moved below <code>approval_step</code>; the generator checks they are "
                "byte-identical and shows them on the last card.",
     ["api-imports", "api-aprime", "api-field", "api-receive", "api-acceptable", "api-accumulate", "api-live", "api-evidence",
      "api-onchain", "api-sig", "api-evaluate", "api-preserves", "api-insub", "api-open", "api-build", "api-devvotes",
      "api-aggregate", "api-header", "api-projection", "api-reenter", "api-step", "api-clears", "api-moved"]),
    ("bc", SV, "Tier 1: exact framing (DEC-256).", ["sv-version", "sv-tier1"]),
]

CARDS.append(dict(id="api-moved", repo="bc", file=API, kind="moved", title="Moved, unchanged: four helpers",
                  segs=[dict(new=it("    fn %s(" % n), old=it("    fn %s(" % n)) for n in MOVED_METHODS],
                  keep_docs=True, tags=[("mod", "position only")],
                  what="<code>grace_admits</code>, <code>circulating_currency_at</code>, <code>header_at</code> and "
                       "<code>sign_support</code> now follow <code>approval_step</code>; every line is unchanged (all "
                       "context below).",
                  why="git&#x2019;s diff pairs <code>header_at</code> with the new <code>deviation_votes</code> and shows the "
                      "four as removed and re-added; they are not changes to review."))

TEST_ROWS = [
    # chain-types
    ("content_length_frames_an_approval_and_ignores_its_padding", "chain-types block.rs", "structural framing; padding ignored (AC2, D52)",
     "A real evidence (<code>m = 5</code>, ranks 0, 2, 4, two late entries) recovers from its padded slot; a flipped padding byte "
     "keeps the exact length."),
    ("content_length_refuses_an_empty_or_malformed_approval", "chain-types block.rs", "every <code>None</code> case (AC2) &#x2014; flipped pin",
     "Was <code>&#x2026;answers_an_empty_approval&#x2026;</code>. The empty and all-zero payloads, a frame one byte too long, "
     "<code>m</code> too large, <code>n = 0</code>, <code>n &gt; 50</code>, <code>late_count</code> overflow, and on Schnorr a "
     "count that differs from the bitmap."),
    ("approval_view_reads_the_deviation_and_frames_like_content_length", "chain-types block.rs", "the evidence reader (AC2)",
     "<code>deviation_sequence</code> = 77 (a rank-8 signer: bitmap byte 1); 64 zero bytes do not frame."),
    ("approval_fixed_size_matches_the_ratified_layout_figures", "chain-types block.rs", "the layout figures per scheme (D8)",
     "Fixed part 1&#xA0;339 / 75 / 123&#xA0;B and room 69 / 229 / 217 entries at <code>m = 79</code>, from the constants."),
    ("approval_payload_mut_sets_the_type_and_refuses_a_mismatch", "chain-types block.rs", "write in place (AC2)",
     "Refuses header type 3 and an oversize length; the buffer keeps its bytes across a resize."),
    # vote
    ("grown_matches_the_interest_apply_block_gives", "vote lib.rs", "post-interest snapshot (AC3)",
     "Equals what <code>apply_block</code> gives a non-credited node below and above the cap; overflow and unparameterized fail."),
    ("ranks_above_is_the_creator_order", "vote lib.rs", "the creator order (AC3)",
     "Vote first, ties by lower id, strict, out-of-bounds as zero; consistent with <code>creator_at_rank</code>."),
    # approval.rs
    ("the_accumulator_opens_only_on_a_bounded_subgroup", "blockchain approval.rs", "the accumulator (AC4)",
     "<code>m = 0</code>, <code>m &gt; 99</code>, <code>p = NONE</code> refused with no change; <code>r_eff = &#x230A;m/2&#x230B; + 1</code>; "
     "<code>m = 99</code> gives 50."),
    ("the_accumulator_ranks_stores_and_yields_in_rank_order", "blockchain approval.rs", "one per rank, rank order (D2)",
     "Stores ranks 3, 0, 1 and yields <code>(0, 1, 3)</code>; <code>clear</code> closes it."),
    # staged_validation
    ("tier1_rejects_bytes_after_the_framed_payload", "blockchain staged_validation.rs", "exact framing (DEC-256)",
     "A passing transaction, balance and chain-config block each with one byte appended: <code>MalformedPayload</code>; the "
     "empty approval block too."),
]

_API_TESTS = [
    ("open_ranks_the_subgroup_in_every_case", "the subgroup at open (AC4)", "Direct and sibling case equal the hand recomputation."),
    ("open_refuses_while_not_ready_or_for_a_foreign_block", "open preconditions (AC4)", "Not Ready; another creator&#x2019;s block; nothing changes."),
    ("open_refuses_a_normal_form_block", "open preconditions (AC4)", "<code>creator = first_voted_node</code> is not a deviation."),
    ("open_refuses_at_or_below_the_floor_or_without_an_active_set", "open preconditions (AC4)", "<code>p &#x2264; F</code>; an invalid active-set counter; positive controls."),
    ("open_refuses_past_the_horizon", "open preconditions (AC4)", "<code>p + H &#x2264; S_head</code> alone (floor reset)."),
    ("open_refuses_another_creator_above_the_parent", "open preconditions (AC4)", "A foreign block above <code>d</code>."),
    ("open_refuses_a_twin_as_the_sibling", "sibling shape (AC4, DEC-200)", "The active block at <code>p</code> is the proposer&#x2019;s own twin."),
    ("a_second_open_replaces_the_first", "one at a time (AC4)", "A new deviation replaces it and resets <code>held</code>; a refused open keeps it."),
    ("the_subgroup_keeps_the_m_smallest_node_values", "bounded insertion (AC4)", "<code>required_support = 1</code>: <code>m = 1</code> of three; one signer evidence."),
    ("the_fr5_recovery_clears_the_accumulator", "cleared at FR5 (AC4)", "FR5 recovery closes it."),
    ("accumulation_keeps_the_first_support_of_each_rank", "own-tuple intake (AC5, D3)", "Worked example above: non-members rejected, one per rank, verified once, (iv-b) never run."),
    ("sibling_supports_are_verified_by_the_accumulator", "deferred verification (AC5, D3)", "A forged support from a deferred-key member is rejected and not stored; verified once."),
    ("a_dead_accumulator_does_not_skip_the_subgroup_check", "P1 (AC5)", "<code>p &#x2264; F</code> while incomplete: node 2&#x2019;s own-tuple support runs (iv-b) and is rejected."),
    ("a_deferred_support_after_a_validated_evidence_clears_it", "read half before verification (AC5, AC6)", "A validated evidence at <code>p</code> clears it at the intake; the support is a plain relay."),
    ("a_dead_accumulator_is_cleared", "RAM discard triggers (AC6)", "<code>d</code> deleted, <code>p &#x2212; 1</code> flag cleared, re-entry: cleared."),
    ("only_validated_blocks_stop_the_accumulator", "validated only (AC6, D5)", "A validated <code>u</code>-block stops it; a planted evidence only once verified; the heavier sibling keeps it."),
    ("an_unverified_u_block_does_not_stop_the_accumulator", "validated only (AC6, D5)", "The 6.5 fixture&#x2019;s unverified <code>u</code>-block."),
    ("a_heavier_sibling_after_the_open_keeps_the_accumulator", "DEC-200 keep (AC6)", "A heavier approval-less <code>y</code> arriving after the open."),
    ("the_own_evidence_releases_the_accumulator", "release (AC6)", "The proposer&#x2019;s own evidence admitted: the predicate is false."),
    ("local_read_failures_and_other_sequences_never_discard", "local I/O (AC6)", "Failed reads never discard; another sequence&#x2019;s evidence does not stop."),
    ("the_evidence_half_stops_emission", "6.4&#x2019;s evidence half (AC6)", "Validated evidence stops emission, unverified does not, a failed read does."),
    ("an_unverified_u_block_stops_neither_emission_nor_relay", "D5 &#x2014; flipped and renamed", "Was <code>&#x2026;stops_emission_but_not_relay</code>: now neither."),
    ("support_ignores_an_obligation_due_above_the_deviation", "D6 &#x2014; flipped and renamed", "Was <code>no_support_while_an_obligation_is_due_at_the_head</code>: <code>x@6</code> on <code>W = 7</code> drops nothing, so it is endorsed."),
    ("an_obligated_own_drop_needs_its_replay", "D6 converse (AC6)", "Block #0&#x2019;s seed source: a transaction block does not preserve it, a balance block does; unclassifiable never endorses."),
    ("the_evidence_block_carries_the_approval", "the builder (AC7)", "Figure 2: framing, admission by a second node, override header, bitmap <code>0b101</code>, rank-ordered aggregate, value 15&#xA0;115, late <code>[(5, 1015)]</code>."),
    ("the_sibling_case_builds_the_direct_case_block", "sibling projection (AC7)", "Byte-identical to the direct case&#x2019;s block; the engine stays at <code>y</code>; below threshold nothing."),
    ("the_late_list_is_truncated_to_the_room", "late-list room (AC7)", "Two entries untruncated; one at one entry&#x2019;s room; none at the fixed part; <code>None</code> below it."),
    ("the_builder_refuses_a_resolved_or_foreign_branch", "builder refusals (AC7)", "A validated <code>u</code>-block; a tip off <code>d</code>&#x2019;s branch; a foreign creator above <code>d</code>."),
    ("the_rewind_restores_or_reenters_collecting", "restore guarantee (AC7, D4)", "A read failure while rewinding restores; one while restoring re-enters collecting."),
    ("a_missing_block_above_the_parent_refuses_up_front", "RAM pre-check (D4)", "Refused before any vote step (exact read count)."),
    ("a_failed_sibling_application_restores_the_engine", "restore guarantee (D4)", "<code>y</code> re-applied; byte-identical."),
    ("a_longer_sibling_branch_builds_and_restores", "longer branch (AC7, D4)", "Two-block branch: same evidence; a mid-branch failure restores; a failed undo re-enters."),
    ("a_sibling_branch_with_a_wrong_vote_header_is_not_applied", "P2 (D4)", "<code>d</code> claims votes its creator never held: refused, byte-identical."),
    ("approval_step_follows_fr29", "FR29 (AC8)", "Every branch; worked example above."),
    ("a_complete_package_outlives_the_bound", "D6 lift (AC8, DEC-239)", "Seven blocks above <code>d</code>: live and buildable only when complete."),
    ("an_evidence_over_an_obligated_drop_is_refused", "ordering pin (AC8)", "On <code>W = 7</code> a Ready node refuses an evidence that drops #0&#x2019;s seed source; <code>approval_step</code> asks for the replay."),
    ("the_evidence_is_replay_deterministic", "AR16 replay (AC9)", "Fixed supports and ticks, twice: byte-identical evidence and steps."),
    ("a_block_with_bytes_after_its_payload_is_refused", "DEC-256", "Worked example above."),
    ("tier1_refuses_a_framed_evidence_with_a_byte_after_it", "DEC-256 on an evidence", "Framed: passes Tier&#xA0;1; plus one byte: malformed."),
    ("fr59_restart_skips_a_slot_whose_length_cannot_be_recovered", "fixture changed (AC2)", "The unmeasurable slot is now an evidence whose <code>late_count</code> frames it beyond the slot (premise asserted)."),
]
TEST_ROWS += [(n, "blockchain api.rs", ac, w) for n, ac, w in _API_TESTS]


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
    assert found <= tabled, sorted(found - tabled)
    extra = tabled - found
    assert extra == {"fr59_restart_skips_a_slot_whose_length_cannot_be_recovered"}, extra
    return len(found)


N_NEW_TESTS = _check_tests()

OPEN = [
    "<b>Story 6.7</b>: incoming evidence validation (Tier&#xA0;1 fields: bits &#x2265; <code>m</code>, the bitmap; Tier&#xA0;3: the "
    "value through <code>vote_projection</code>, the signers, the late list), creator exclusivity and the override header above "
    "a deviation (I-11), configuration check 20 (DEC-257), and AR-025 including scoping <code>holds_evidence_at</code> to "
    "evidence above the same <code>p &#x2212; 1</code>.",
    "<b>Story 7.2</b>: <code>mined_amount</code> in <code>post_deviation_header</code> (FR45&#x2019;s <code>mining_reward</code>, "
    "ID 5); applying the late-node resets and exclusions.",
    "<b>Stories 8.3 / 8.4 / 8.5</b>: the callers of <code>open_approval</code>, <code>build_evidence_block</code> (from "
    "<code>on_tick</code> only) and <code>approval_step</code>; FR46&#x2019;s fifth deadline; the grace seam that turns on "
    "production emission.",
    "<b>Story 9.2</b>: exact off-chain obligation classification for a sibling (the code-review decision), which also makes "
    "the D6 converse observable.",
    "<b>9.x / 6.7</b>: the D6 residual: more than <code>W</code> consecutive obligated tail blocks after completion move "
    "<code>p &#x2212; 1</code> out of the window, and no evidence can be built.",
]

CHECKLIST = [
    "AR-025 is acceptable until Story 6.7: a signature-verified, framing-valid type-4 block naming <code>p</code> stops "
    "support and discards the accumulator whatever its content (<a href=\"#api-evidence\">holds_evidence_at</a>); production "
    "emission is off until 8.5.",
    "The DEC-239 amendment holds: <code>p &gt; F</code> only while incomplete (<a href=\"#api-live\">approval_live_ram</a>), and "
    "the ready-entry floor cannot pass <code>p</code> while the accumulator lives (every new ready entry is preceded by the "
    "re-entry that clears it).",
    "The own-tuple (iv-b) skip and the rank lookup cover each other exactly (<a href=\"#api-acceptable\">support_is_acceptable</a> "
    "and <a href=\"#api-accumulate\">accumulate_support</a>): no own-tuple support is relayed unjudged.",
    "<code>vote_projection</code> restores on every path that undid something; only a failed restore leaves the engine "
    "changed, and it re-enters collecting (<a href=\"#api-projection\">card</a>, <a href=\"#d-proj\">flow</a>).",
    "DEC-216&#x2019;s value and DEC-184&#x2019;s late list as built match the KB on figure 2&#x2019;s numbers (15&#xA0;115; "
    "<code>[(5, 1015)]</code>), including <code>k = 0</code> refused and <code>u</code> excluded from the late list.",
    "The sibling-case classification gap is acceptable until Story 9.2 (wasted support, not an unsafe one): "
    "<a href=\"#api-evaluate\">evaluate_support</a> step (4).",
    "The builder&#x2019;s ~25&#xA0;KB Schnorr stack path (23&#xA0;972&#xA0;B measured, 49&#xA0;776&#xA0;B on min-pk) stays "
    "acceptable, and Epic 8 calls <code>build_evidence_block</code> from <code>on_tick</code> only, never from "
    "<code>receive_block</code>.",
    "The BLS re-fit (330 / 211 nodes, margins 93 / 29&#xA0;B) is recorded where the bridge will pick it up; the margins are "
    "measured against estimated rows (radio, mempool, other stacks).",
    "<code>mined_amount</code> is 0 in the evidence (and future replay) header until Story 7.2 adds the "
    "<code>mining_reward</code> accessor (<a href=\"#api-header\">post_deviation_header</a>).",
    "The test-only seams in <code>approval::test_seams</code> (two counters, the payload-room cap) compile out of production "
    "and every call site is <code>#[cfg(test)]</code> (<a href=\"#apr-seams\">card</a>).",
    "DEC-256&#x2019;s Tier-1 rule fits every legitimate block shape: no valid producer writes bytes after a framed payload "
    "(genesis, chain config, balance and transaction builders all frame exactly) (<a href=\"#sv-tier1\">card</a>).",
    "The one new <code>unsafe</code>, <code>ApprovalAccumulator::init</code>, zeroes integer-only fields "
    "(<a href=\"#apr-acc\">card</a>); Miri <code>init_</code> is green.",
    "The builder&#x2019;s bitmap for ranks &#x2265; 8 (<code>rank / 8</code>) is covered only by chain-types&#x2019; framing "
    "test; acceptable until a larger fixture exists.",
]


# ---------------------------------------------------------------------------
# Coverage bookkeeping: every changed production file gets a leftover slot, and
# the moved methods' lines are tolerated only if byte-identical on both sides.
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
# git pairs the tail of `in_subgroup_at` as removed and re-added because the
# correction loop between was extracted into `parent_set_correction`; these lines
# are unchanged lines of the same method on both sides (the card shows them as
# context). Exempted only after checking that.
ALIGNMENT_ONLY = {
    "Some(", "member(&node)", "&& subgroup_size(required_support, eligible).is_some_and(|m| {",
    "let seed = subgroup_seed(p, self.circulating_currency_at(parent), proposer);",
    "in_subgroup(&seed, node, (0..=last_node).filter(member), m)", "}),", ")",
    "let mut returned = [false; MAX_NODES];", "let eligible = (0..=last_node).filter(member).count() as u32;",
}
_isa_old = {t.strip() for t in grab(lines_at("bc", BASES["bc"], API), it("    fn in_subgroup_at("))[1]}
_isa_new = {t.strip() for t in grab(lines_at("bc", HEADS["bc"], API), it("    fn in_subgroup_at("))[1]}
assert ALIGNMENT_ONLY <= (_isa_old & _isa_new), ALIGNMENT_ONLY - (_isa_old & _isa_new)
MOVED = {}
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
    out.append('<tr class="probe"><td>Stack: <code>build_evidence_block</code> (temporary probe root, dev-story; no production '
               'caller)</td><td class="num">&#x2014;</td><td class="num">%s</td><td class="num dim">below the %s peak</td></tr>'
               % (nb(PROBE["schnorr"]), nb(a["estimate"]["stack_peak"])))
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
            x, y = fn(FP17[s]), fn(FP[s])
            cls, change = _delta(y - x)
            if "MAX_NODES" in label:
                change = "%+d nodes" % (y - x)
            cells.append('<td class="num">%s</td><td class="num">%s</td><td class="num %s">%s</td>' % (nb(x), nb(y), cls, change))
        out.append('<tr><td>%s</td>%s</tr>' % (label, "".join(cells)))
    out.append('<tr class="probe"><td>Stack: <code>build_evidence_block</code> (temporary probe root, dev-story)</td>%s</tr>' % "".join(
        '<td class="num">&#x2014;</td><td class="num">%s</td><td class="num dim">peak %s</td>'
        % (nb(PROBE[s]), nb(FP[s]["estimate"]["stack_peak"])) for s in BLS))
    return "".join(out)


def rulings_html():
    decs = "".join('<tr><th scope="row">%s</th><td class="mono dim">%s</td><td>%s</td></tr>' % d for d in DECISIONS)
    return ("".join('<section class="ruling"><header><span class="rid">%s</span><h3>%s</h3></header><p>%s</p></section>'
                    % (r, t, b) for r, t, b in RULINGS) +
            '<p class="prose" style="margin-top:18px"><b>The story&#x2019;s ratified decisions</b> (create-story, '
            '2026-11-14..16), as the code implements them:</p><div class="scroll"><table class="sites"><thead><tr>'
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
.strip9{display:grid;grid-template-columns:repeat(9,minmax(62px,1fr));gap:6px;min-width:620px}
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
<title>Story 6.6 review</title>
__CSS__
</head>
<body>
<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">Story 6.6 &#xB7; proposer-side support accumulation, the approval evidence block, FR29 precedence and
      pacing (FR27, FR29, FR12)</p>
    <h1>A deviation proposer turns its subgroup&#x2019;s supports into a signed evidence block, in bounded memory and a
      deterministic order</h1>
    <p class="prose"><b>Accumulate:</b> when the local node&#x2019;s own deviation <code>d@p</code> is open, its
      <code>receive_support</code> keeps the first support of each subgroup rank, exactly <code>r_eff</code> of them, in a
      static 3.7&#xA0;KB accumulator whose subgroup was ranked once at open; a non-member or a bad (deferred) signature is
      <code>Rejected</code>. <b>Live or dead:</b> one pure predicate decides discard and release alike; only validated blocks
      stop it. <b>Build:</b> <code>build_evidence_block</code> rewinds the live vote engine to <code>p &#x2212; 1</code> in
      place, reads the creator order and votes there (the DEC-216 value, the DEC-184 late list), restores it, aggregates the
      supports in rank order and writes the DEC-195 payload straight into the block builder. <b>Pace:</b>
      <code>approval_step</code> answers Evidence / Replay / WaitUntil / Hold, and holds a replay that would close
      <code>p</code> while the package is incomplete. <b>Two supporter-side changes</b> (6.4&#x2019;s emission): replay
      completion is judged at <code>p</code>, and a validated evidence at <code>p</code> stops support. <b>Found on the way:</b>
      Tier&#xA0;1 now refuses bytes after any payload&#x2019;s framed length (a block with them was lost at restart).</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the two figures under <a href="#essence">What this story is</a>;
      then the load-bearing cards &#x2014; <a href="#api-accumulate">accumulate_support</a> with
      <a href="#api-acceptable">support_is_acceptable</a>, <a href="#api-live">the liveness predicate</a> and
      <a href="#api-evidence">holds_evidence_at</a>, <a href="#api-build">build_evidence_block</a> and
      <a href="#api-projection">vote_projection</a>, <a href="#sv-tier1">Tier&#xA0;1&#x2019;s exact framing</a>,
      <a href="#ct-frame">approval_content_len</a>; then <a href="#api-evaluate">evaluate_support</a> and
      <a href="#api-step">approval_step</a> with the <a href="#examples">worked examples</a>. The scrutiny boxes sit on the
      load-bearing ones.</div>
    <p class="prose dim" style="margin-top:14px">Branches <code>story-6-6-approval-evidence</code> against the Story 6.17
      merge commits, including both code-review commits: __BRANCHES__. Workspace files outside any repository (not carded):
      <code>tools/footprint/probe/src/main.rs</code> (the BLS profiles re-fitted, 356 &#x2192; 330 and 291 &#x2192; 211
      nodes) and <code>moonblokz-node/src/main.rs</code> (a comment with the profile counts; the node repository has no
      commits). The knowledge-base changes are documentation, not shown as diffs: moonblokz-info #79 (ratification of
      DEC-236..243) and #80 (built status, DEC-256, DEC-257, the DEC-239 amendment).</p>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose"><b>Schnorr, before &#x2192; after</b>, measured by <code>tools/footprint/footprint.py --base</code> with
      chain-types, vote and blockchain at their Story 6.17 merge commits (<code>story-6-6-review.base.footprint.json</code>):
      the <code>moonblokz-node</code> release firmware plus the blockchain&#x2019;s flash and static RAM from the footprint
      probe (the node does not instantiate the blockchain yet, so these are estimates); stack is the Core 1 reservation and
      the probe&#x2019;s worst-case path per API entry point, in bytes. Static RAM grows by exactly the accumulator
      (__RAMGROWTH__); the roots move by at most __ROOTMAX__. Flash grows __BCFLASH__ on the probe; dev-story measured
      +1&#xA0;168&#xA0;B before the code-review patches. The builder has no production caller, so its frame is the
      dev-story&#x2019;s temporary probe root (removed after measurement; not re-added here).</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Schnorr</th><th class="num">Before</th><th class="num">After</th><th class="num">Change</th></tr></thead>
      <tbody>__FOOTPRINT__</tbody></table></div>
    <p class="prose" style="margin-top:16px"><b>BLS, 6.17 &#x2192; 6.6</b>: <code>footprint.py --scheme S</code> after this
      story (<code>story-6-6-review.footprint.json</code>) against the Story 6.17 page&#x2019;s measurement
      (<code>story-6-17-review.footprint.json</code>), since <code>--base</code> compares Schnorr only. The BLS profiles had
      no slack after 6.17, so the accumulator (about 2.9 / 5.3&#xA0;KB) comes out of the node count: <code>MAX_NODES</code> is
      re-fitted to the largest count that fits 264&#xA0;KB, which is why static RAM <i>falls</i>. Core 1 is unchanged (49 /
      70&#xA0;KiB); every root moves by a few bytes.</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Metric</th><th class="num">min-sig 6.17</th><th class="num">min-sig 6.6</th><th class="num">change</th>
      <th class="num">min-pk 6.17</th><th class="num">min-pk 6.6</th><th class="num">change</th></tr></thead>
      <tbody>__FPBLS__</tbody></table></div>
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <p class="prose">First the round end to end, with what 6.6 builds in the accent colour; then the mechanism on the
      test fixture the builder is pinned with: who ranks where, which supports are kept, how the value and the late list
      come out of a rewind of the live engine, and where each byte lands. Hover any box.</p>
    __DIAGRAMS_TOP__
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">Five Project Lead decisions taken during dev-story (2026-11-17), then the story&#x2019;s ratified D2&#x2013;D9.
      D1 (the DEC-194 aggregation) moved to Story 6.16 and is consumed here unchanged.</p>
    __RULINGS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">Nine new public items in chain-types and two in vote; the blockchain adds nothing public. Its new
      <code>pub(crate)</code> seams have no production caller until Epic 8, and two private helpers are written for reuse.</p>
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
    <p class="prose">BMAD <code>code-review</code>, 2026-11-17, in two chunks (production code, then tests), each with three
      layers &#x2014; Blind Hunter, Edge Case Hunter, Acceptance Auditor; no AC violated. Chunk 1: one decision (deferred to
      Story 9.2), eight patches, one defer, thirteen dismissed. Chunk 2: fourteen patches, three defers, fifteen dismissed.</p>
    __FINDINGS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <p class="prose">Mechanism details next to the code they explain, on the tests&#x2019; own fixtures.</p>
    __DIAGRAMS_LOW__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the changed item as a diff against the Story 6.17 merge commit. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note; an italic <span style="color:var(--faint)">&#x22EF;</span>
      line marks elided doc-comments, an unchanged stretch, or where a segment comes from. Not carded: test modules (listed
      under Tests). The generator fails if a changed production line is on no card (a moved method counts only if it is
      byte-identical on both sides).</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">__NTESTS__ new test names &#x2014; 46 new tests and 3 flipped pins under new names &#x2014; plus one
      changed fixture, every one listed (the generator checks the table against the diffs). Counts: blockchain 431 &#x2192; 471 under each of the three schemes (37 in <code>api.rs</code> behind
      the &#x201C;Story 6.6&#x201D; banners, 2 in <code>approval.rs</code>, 1 in <code>staged_validation.rs</code>);
      chain-types 88 &#x2192; 92 (+9 doctests); vote 58 &#x2192; 60. Mutations N1&#x2013;N32 each fail at least one test,
      except N15 / N22, which belong to the crypto crate (Story 6.16).</p>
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

  <footer>Generated by <code>story-6-6-review.gen.py</code> from git objects only (<code>git show</code> of each base and
    each story head); the footprint from <code>story-6-6-review.base.footprint.json</code>,
    <code>story-6-6-review.footprint.json</code> and <code>story-6-17-review.footprint.json</code>; figure 2&#x2019;s numbers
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
        ("__RAMGROWTH__", "+%s&#xA0;B" % nb(_RAM_GROWTH)),
        ("__ROOTMAX__", "%d&#xA0;B" % roots),
        ("__BCFLASH__", "%+d&#xA0;B" % (a["blockchain"]["flash"] - b["blockchain"]["flash"])),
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
