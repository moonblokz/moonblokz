#!/usr/bin/env python3
"""Story 6.17 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, worked examples whose numbers come from the
code's own constants and the footprint tool, an AC/test traceability table and a
reviewer checklist. Output is a pure-ASCII local file; it is never uploaded.

Eight repositories change in this story, each on `story-6-17-bls-on-chain`
against `origin/main` (the 6.16 merge commits). Both sides of every file are
read with `git show <ref>:<path>`, never from a working tree. Two local places
have no repository or no commits (`moonblokz-node`, `tools/footprint`): their
files are read from disk and diffed against the pre-story copies kept in
`story-6-17-review.local-base/` (BACKUP).

The footprint panel reads two measurements by `tools/footprint/footprint.py`:

    story-6-17-review.footprint.json        --json --scheme S, per scheme (after only)
    story-6-17-review.base.footprint.json   --json --base <six repos>=origin/main (schnorr)

    python3 story-6-17-review.gen.py   ->   story-6-17-review.html
"""
import difflib
import json
import html
import math
import os
import re
import subprocess

ROOT = __file__.rsplit("/", 1)[0]
BRANCH = "story-6-17-bls-on-chain"
REPOS = {
    "cr": ("moonblokz-crypto-lib", BRANCH, "1218a09"),
    "ct": ("moonblokz-chain-types", BRANCH, "49bb7d3"),
    "cfg": ("moonblokz-configuration", BRANCH, "8c07b64"),
    "st": ("moonblokz-storage", BRANCH, "d958eb8"),
    "vote": ("moonblokz-vote", BRANCH, "e76ac63"),
    "mp": ("moonblokz-mempool", BRANCH, "66f7ef2"),
    "bc": ("moonblokz-blockchain", BRANCH, "f6bb489"),
    "rd": ("moonblokz-radio-lib", BRANCH, "c2605ff"),
}
PRS = {"cr": 3, "ct": 7, "cfg": 9, "st": 7, "vote": 9, "mp": 5, "bc": 36, "rd": 5}


def git(repo, *args):
    return subprocess.run(["git"] + list(args), cwd=os.path.join(ROOT, REPOS[repo][0]),
                          capture_output=True, text=True, check=True).stdout


HEADS = {k: v[1] for k, v in REPOS.items()}
BASES = {k: v[2] for k, v in REPOS.items()}
for _k in REPOS:
    # The stated base must be the branch's fork point from origin/main.
    assert git(_k, "merge-base", "origin/main", HEADS[_k]).strip().startswith(BASES[_k]), _k
OUT = os.path.join(ROOT, "story-6-17-review.html")
FOOTPRINT_JSON = os.path.join(ROOT, "story-6-17-review.footprint.json")
BASE_FOOTPRINT_JSON = os.path.join(ROOT, "story-6-17-review.base.footprint.json")
BACKUP = os.path.join(ROOT, "story-6-17-review.local-base")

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
TEST_FILES = {("cfg", "src/tests.rs")}
REMOVED = []


def numstat(repo, rel):
    out = git(repo, "diff", "--numstat", "%s..%s" % (BASES[repo], HEADS[repo]), "--", rel).split()
    return int(out[0]), int(out[1])


def changed_files(repo):
    return git(repo, "diff", "--name-only", "%s..%s" % (BASES[repo], HEADS[repo])).split()


def badge(repo, rel):
    if repo in LOCAL:
        rows = local_rows(repo, rel)
        a = sum(1 for k, _ in rows if k == "add")
        d = sum(1 for k, _ in rows if k == "del")
    else:
        a, d = numstat(repo, rel)
    return "+%d / &#x2212;%d" % (a, d) if d else "+%d" % a


def line_budget():
    """Split every added line of the eight diffs, as the skill's awk pass does.

    Test code: a line at or below the file's `mod tests`, or a test file
    (TEST_FILES). Markdown docs are counted on their own (they are not carded)."""
    cats = {"logic": 0, "doc": 0, "test": 0, "misc": 0, "md": 0}
    for repo in REPOS:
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


def _fp():
    with open(FOOTPRINT_JSON, encoding="utf-8") as fh:
        return json.load(fh)


def _fpb():
    with open(BASE_FOOTPRINT_JSON, encoding="utf-8") as fh:
        return json.load(fh)


FP = _fp()
FPB = _fpb()
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
ENTRIES = ("process_genesis", "initialize_from_storage", "receive_block", "receive_support", "on_tick")
# The measured BLS profiles (probe constants), checked against the probe source below.
PROFILE_NODES = {"schnorr": 1000, "bls-min-sig": 356, "bls-min-pk": 291}


def nb(n):
    """A byte count with thin grouping, as on the earlier pages: 25&#xA0;692."""
    s = "{:,}".format(n).replace(",", "&#xA0;")
    return s


# ---- the sizes, from the formulas in chain-types, checked against its own pinned test --
SIZES = {"schnorr": (64, 32), "bls-min-sig": (48, 96), "bls-min-pk": (96, 48)}


def layout(sig, pk):
    header = 58 + sig
    payload = 2016 - header
    node_info = 16 + pk
    transfer = 5 + 32 + sig
    registration = 5 + 24 + pk + 2 * sig
    return dict(sig=sig, pk=pk, header=header, payload=payload, node_info=node_info,
                entries=(payload - 8) // node_info, transfer=transfer,
                transfers=(payload - 2) // transfer, registration=registration,
                utxo_in=1 + 14 + sig, bal_in=1 + 24 + sig, utxo_out=1 + pk + 8,
                support_body=44 + sig, support=49 + sig,
                small_limit=max(header + 29 + sig, header + 8 + node_info) + 5,
                core_header=58)


L = {s: layout(*SIZES[s]) for s in SCHEMES}


def _pinned():
    """The EXPECTED arrays of `wire_sizes_match_the_story_6_17_table_for_the_built_scheme`."""
    src = "\n".join(lines_at("ct", HEADS["ct"], "src/transaction.rs"))
    out = {}
    for s in SCHEMES:
        m = re.search(r'#\[cfg\(feature = "%s"\)\]\s*const EXPECTED: \[usize; 7\] = \[([^\]]*)\];' % s, src)
        out[s] = [int(x) for x in m.group(1).split(",")]
    return out


for _s, _exp in _pinned().items():
    _l = L[_s]
    assert [_l["header"], _l["transfer"], _l["registration"], _l["utxo_in"], _l["bal_in"], _l["utxo_out"],
            _l["node_info"]] == _exp, (_s, _exp)
# The balance-capacity test and the radio doc pin these too.
assert [L[s]["entries"] for s in SCHEMES] == [39, 16, 28]
assert [L[s]["support"] for s in SCHEMES] == [113, 97, 145]
assert [L[s]["small_limit"] for s in SCHEMES] == [220, 231, 284]
_probe_src = open(os.path.join(ROOT, "tools/footprint/probe/src/main.rs"), encoding="utf-8").read()
for _s, _n in PROFILE_NODES.items():
    assert ('#[cfg(feature = "%s")]\nconst PROFILE_MAX_NODES: usize = %d;' % (_s, _n)) in _probe_src, _s
_node_src = open(os.path.join(ROOT, "moonblokz-node/src/main.rs"), encoding="utf-8").read()
for _s in SCHEMES:
    _core1 = FP[_s]["node"]["core1_stack"]
    assert ('#[cfg(feature = "%s")]\nconst CORE1_STACK_SIZE: usize = %d * 1024;' % (_s, _core1 // 1024)) in _node_src, _s
    _peak = FP[_s]["estimate"]["stack_peak"]
    assert _core1 == math.ceil(_peak * 1.25 / 1024) * 1024, _s
    _b = FP[_s]["budget"]
    assert _b["total"] == FP[_s]["blockchain"]["ram"] + FP[_s]["node"]["ram_static"] + sum(_b["estimated_rows"].values())

STATS = [
    ("story", "6.17", "BLS on the chain: wire layouts derived from the scheme, the scheme as chain parameter ID 33, "
                      "BLS RP2040 profiles, a three-scheme test matrix"),
    ("repos", "8 + KB", "crypto-lib, chain-types, configuration (+ encoder), storage, vote, mempool, blockchain, radio-lib; "
                        "local <code>moonblokz-node</code> and <code>tools/footprint</code>"),
    ("lines", "+%d / &#x2212;%d" % (_ADD, _DEL), "%d of the additions are test code; the dev-profile blocks are %d lines "
                                                 "of <code>Cargo.toml</code>" % (_B["test"], 7 * 25)),
    ("tests", "430 &#x2192; 431", "blockchain debug <code>cargo test --lib</code>, under each of the three schemes; "
                                  "chain-types 87 &#x2192; 88; configuration +1, encoder +1; crypto-lib +2"),
    ("clippy", "0", "<code>-D warnings</code>; radio-lib&#x2019;s gate has 7 pre-existing lints in untouched files"),
    ("new unsafe", "0", "Miri <code>init_</code> 6 / 6 per scheme"),
    ("public API", "+3", "<code>SIGNATURE_SCHEME</code> (crypto), <code>BuildLimits::signature_scheme</code> and "
                         "<code>parameter::SIGNATURE_SCHEME</code> (configuration); chain-types re-exports the two sizes "
                         "and every size-typed signature follows the scheme"),
    ("Core 1 stack", "32 / 49 / 70 KiB", "per scheme, 1.25 &#xD7; the measured <code>process_genesis</code> peak"),
    ("BLS profiles", "356 / 291 nodes", "<code>MAX_NODES</code> for <code>bls-min-sig</code> / <code>bls-min-pk</code> "
                                        "inside 264&#xA0;KB (Schnorr keeps 1000)"),
]

BUDGET = [
    ("production logic", _B["logic"], "add"),
    ("doc-comments", _B["doc"], "doc"),
    ("test code", _B["test"], "test"),
    ("comments / blank / attrs", _B["misc"], "misc"),
    ("markdown docs (not carded)", _B["md"], "md"),
]

RULINGS = [
    ("D9 &#xB7; DEC-251", "Every wire layout is derived from the scheme&#x2019;s sizes; each scheme gets its own exact layout",
     "Every signature- and key-sized field, and every offset after one, is computed from <code>SIGNATURE_SIZE</code> / "
     "<code>PUBLIC_KEY_SIZE</code> (option (a)): no padding, one layout code path. Rejected: fixed maximal 96&#xA0;B fields, "
     "which would tax the LoRa Schnorr profile by 32&#x2013;64&#xA0;B per signature. Consequence: capacities differ per "
     "scheme (18 / 22 / 13 transfers, 39 / 16 / 28 balance entries per reference block)."),
    ("D10 &#xB7; DEC-252", "The chain names its scheme: configuration ID 33 <code>signature_scheme</code>, checked by equality",
     "A literal <code>u8</code> (0 <code>schnorr</code>, 1 <code>bls-min-sig</code>, 2 <code>bls-min-pk</code>, default 0), "
     "compared at acceptance with <code>BuildLimits::signature_scheme</code> (configuration check 19). On the network a "
     "foreign-scheme block already fails to frame at Tier&#xA0;1; the explicit refusal is reachable at genesis and in the "
     "encoder. <b>Confirmed during dev (Project Lead, 2026-11-17; the encoder open item O-041 folded into DEC-252):</b> an "
     "encoder built for a BLS scheme writes ID 33 itself when the input omits it; a Schnorr build writes nothing."),
    ("D11 &#xB7; DEC-253", "The UTXO address stays the raw public key",
     "So a <code>bls-min-sig</code> UTXO output grows to 105&#xA0;B, with no protocol change. Hash addresses (32&#xA0;B, key "
     "revealed at the spend) are recorded as considered, not planned: they protect only unspent non-node keys against a "
     "future curve break."),
    ("D12 &#xB7; DEC-254", "The RP2040 node gets measured BLS build profiles",
     "The node forwards the scheme; Core 1 is sized per scheme at 1.25 &#xD7; the deepest measured root; each BLS variant "
     "caps <code>MAX_NODES</code> at the largest count that fits 264&#xA0;KB. The profile constants live in the footprint "
     "probe until the node instantiates the blockchain (the bridge, AR12 / Epic 8). Measured: 356 (min-sig) and 291 "
     "(min-pk) nodes, against the earlier estimates of 450&#x2013;500 and 700&#x2013;800, which assumed a 24&#xA0;KiB Core 1."),
    ("D13 &#xB7; DEC-255", "Every suite runs under all three schemes, with the crypto crates optimized in debug runs",
     "Each Cargo root gets <code>[profile.dev.package.*] opt-level = 3</code> for the curve crates, so a BLS pairing in a "
     "debug test run is fast enough to keep all three legs as gates. Fixtures become size-generic; dev-dependencies pin no "
     "scheme (mempool reads the sizes through chain-types&#x2019; new re-export)."),
    ("AC0 &#xB7; O-040", "BLS aggregation stops re-validating what <code>MultiSignature</code> already validated",
     "Added first by the Project Lead after the RP2040 run measured 31.4&#xA0;s / 39.6&#xA0;s for a 40-signer aggregation. "
     "<code>aggregate_signatures</code> decompresses without the subgroup check, relying on the type invariant (every "
     "constructor validates; the field is private); the identity-sum refusal stays. Measured 5.85&#xA0;s / 20.0&#xA0;s."),
    ("DEC-137 &#xB7; per scheme", "Core 1 is sized per scheme: 32 / 49 / 70 KiB",
     "The DEC-137 margin (Core 1 &#x2265; 1.25 &#xD7; the deepest root, rounded up to a KiB) now gives one size per scheme, "
     "<code>#[cfg]</code>-selected in <code>moonblokz-node/src/main.rs</code>; Schnorr is unchanged at 32&#xA0;KiB."),
]


# --- figure helpers -----------------------------------------------------------

def _fl(cls, step, who, title, body, cost="", tip=""):
    t = (' data-tip="%s"' % tip) if tip else ""
    c = ('<span class="cost">%s</span>' % cost) if cost else ""
    return ('<div class="fl %s"%s><span class="st">%s</span><span class="who">%s</span><b>%s</b>'
            '<span class="bd">%s</span>%s</div>' % (cls, t, step, who, title, body, c))


def three(key):
    return " / ".join(str(L[s][key]) for s in SCHEMES)


_FLOW_LEG = ('<div class="strip-legend"><span class="lg"><i class="f-here"></i>built in this story</span>'
             '<span class="lg"><i class="f-prev"></i>Story 6.16, unchanged here</span>'
             '<span class="lg"><i class="f-next"></i>later: the bridge (AR12 / Epic 8) and Story 6.6</span></div>')

_FLOW = '<div class="flow">' + "".join([
    _fl("prev", "build", "one Cargo feature", "One scheme per binary",
        "<code>schnorr</code> (default), <code>bls-min-sig</code> or <code>bls-min-pk</code>, forwarded through every crate.",
        "6.16 forwarding; node, encoder and probe join here",
        tip="The node, the config-encoder and the footprint probe now declare the three features too."),
    _fl("here", "1", "moonblokz-crypto", "Sizes and a code",
        "<code>SIGNATURE_SIZE</code> / <code>PUBLIC_KEY_SIZE</code> = 64/32, 48/96, 96/48; new <code>SIGNATURE_SCHEME</code> "
        "= 0 / 1 / 2.", "the only size source",
        tip="SIGNATURE_SCHEME is cfg-gated per feature in crypto lib.rs."),
    _fl("here", "2", "moonblokz-chain-types", "Every layout derived",
        "Header <code>58 + SIG</code> = " + three("header") + "&#xA0;B; transfer " + three("transfer") +
        "; registration " + three("registration") + "; UTXO output " + three("utxo_out") + ".",
        "BLS <code>compile_error!</code> removed",
        tip="block.rs, transaction.rs, balance.rs; the AC1 table is pinned per scheme by a test."),
    _fl("here", "3", "configuration", "ID 33 checked by equality",
        "<code>BUILD_LIMITS.signature_scheme</code> = the build&#x2019;s code; check 19: <code>declared == build</code>; "
        "absent means 0.", "per-build and caller-limited",
        tip="check_build_limit arm; ID 33 is in PER_BUILD_LIMITED_IDS and CALLER_LIMITED_IDS, so an absent entry is measured by its default."),
    _fl("here", "4", "genesis / encoder", "A chain of the build&#x2019;s scheme only",
        "<code>process_genesis</code> refuses foreign content; a BLS encoder writes ID 33 itself.",
        "network: Tier&#xA0;1 refuses first",
        tip="On the network another scheme's blocks fail framing or the signature check at Tier 1, before acceptance."),
    _fl("here", "5", "RP2040 node", "Per-scheme profile",
        "Core 1 <code>32 / 49 / 70</code>&#xA0;KiB; <code>MAX_NODES</code> 1000 / 356 / 291 inside 264&#xA0;KB.",
        "measured by tools/footprint",
        tip="Core 1 in moonblokz-node/src/main.rs; MAX_NODES in the footprint probe until the node instantiates the blockchain."),
    _fl("next", "next", "Story 6.6, the bridge", "Evidence and the real node",
        "6.6 builds the approval evidence on these layouts and re-fits the BLS profiles; the bridge links the profile.",
        "", tip="6.6 AC10 re-fits the profiles for its accumulator."),
]) + "</div>"


def _size_rows():
    rows = [
        ("Signature / public key", "the crypto constants", "sig", "pk", "the only inputs"),
        ("<code>HEADER_SIZE</code>", "58 + SIG", "header", None, "block.rs"),
        ("<code>MAX_PAYLOAD_SIZE</code>", "2016 &#x2212; header", "payload", None, "reference tier"),
        ("Node transfer", "37 + SIG", "transfer", None, "also the DEC-181 fee floor"),
        ("&#x2026; per reference block", "(payload &#x2212; 2) / transfer", "transfers", None, "D9 consequence"),
        ("Registration", "29 + PK + 2&#xB7;SIG", "registration", None, "the proof of possession is SIG-sized"),
        ("UTXO input", "15 + SIG", "utxo_in", None, "type, sequence, index, amount, signature"),
        ("Balance input", "25 + SIG", "bal_in", None, ""),
        ("UTXO output", "9 + PK", "utxo_out", None, "the address is the key (D11)"),
        ("<code>NODE_INFO_SIZE</code>", "16 + PK", "node_info", None, "one balance entry"),
        ("&#x2026; per reference block", "(payload &#x2212; 8) / entry", "entries", None, "a 1000-node replay: 26 / 63 / 36 blocks"),
        ("Radio <code>Support</code>", "49 + SIG", "support", None, "one 215&#xA0;B packet in every scheme"),
    ]
    out = []
    for label, formula, key, key2, note in rows:
        cells = "".join('<td class="num">%s</td>' % ("%d / %d" % (L[s][key], L[s][key2]) if key2 else nb(L[s][key]))
                        for s in SCHEMES)
        out.append('<tr><th scope="row" class="lbl">%s</th><td class="mono">%s</td>%s<td class="dim">%s</td></tr>'
                   % (label, formula, cells, note))
    return "".join(out)


def _id33_rows():
    def cell(build, declared):
        ok = (declared == build) if declared is not None else (build == 0)
        return ('<td class="ok" data-tip="Ok: blocks #0 and #1 written">founded</td>' if ok
                else '<td class="no" data-tip="Err(InitialChainConfigRejected), no block written">refused</td>')
    out = []
    for b, s in enumerate(SCHEMES):
        enc = "nothing (the default is 0)" if b == 0 else "<code>signature_scheme = %d</code> when the input omits it" % b
        out.append('<tr><th scope="row">%s (%d)</th>%s<td>%s</td></tr>'
                   % (s, b, "".join(cell(b, d) for d in (0, 1, 2, None)), enc))
    return "".join(out)


D_FLOW = "HTML:" + '<div class="strip-wrap">' + _FLOW_LEG + _FLOW + '</div>' \
    '<p class="bytes-h">One size source, every layout: bytes per scheme (2016&#xA0;B reference tier)</p>' \
    '<div class="scroll"><table class="sites sizes"><thead><tr><th>Item</th><th>Formula</th>' \
    '<th class="num">schnorr</th><th class="num">bls-min-sig</th><th class="num">bls-min-pk</th><th>Note</th></tr></thead>' \
    '<tbody>' + _size_rows() + '</tbody></table></div>' \
    '<p class="bytes-h">The scheme as a chain parameter: <code>process_genesis</code> per build and per declared ID 33</p>' \
    '<div class="scroll"><table class="sites"><thead><tr><th>Build</th><th>declares 0</th><th>declares 1</th>' \
    '<th>declares 2</th><th>omits ID 33</th><th>config-encoder writes</th></tr></thead><tbody>' + _id33_rows() + \
    '</tbody></table></div>'


# Essence 2: the 264 KB budget per scheme.
_SEGS = [("slot", "blockchain static RAM (<code>SLOT</code>)"), ("core", "Core 1 stack"),
         ("node", "node&#x2019;s other statics"), ("est", "estimated rows (radio, mempool, other stacks, crypto, storage page)")]


def _budget_bars():
    limit = FP["schnorr"]["budget"]["limit"]
    scale = 100.0 / 280000
    out = []
    for s in SCHEMES:
        f = FP[s]
        b = f["budget"]
        parts = [("slot", f["blockchain"]["ram"], "SLOT at MAX_NODES %d: about 54.8 KB + %d B per node" % (
                     PROFILE_NODES[s], b["slot_per_node"])),
                 ("core", f["node"]["core1_stack"], "Core 1: ceil(1.25 x %d B) to a KiB" % f["estimate"]["stack_peak"]),
                 ("node", f["node"]["ram_static"] - f["node"]["core1_stack"],
                  "the node's .data + .bss without Core 1 (executor, radio-lib today)"),
                 ("est", sum(b["estimated_rows"].values()),
                  "; ".join("%s %d B" % (k, v) for k, v in b["estimated_rows"].items()))]
        segs = "".join('<i class="b-%s" style="width:%.3f%%" data-tip="%s: %d B"></i>' % (k, v * scale, t, v)
                       for k, v, t in parts)
        out.append('<div class="bud"><span class="sbl"><b>%s</b><small>MAX_NODES %d</small></span>'
                   '<span class="budt">%s<i class="lim" style="left:%.3f%%"></i></span>'
                   '<span class="sbn">%s&#xA0;B<br><span class="%s">margin %s&#xA0;B</span></span></div>'
                   % (s, PROFILE_NODES[s], segs, limit * scale, nb(b["total"]),
                      "ok" if b["margin"] >= 0 else "no", nb(b["margin"])))
    return "".join(out)


def _budget_table():
    rows = [
        ("Deepest root (<code>process_genesis</code>)", lambda f: nb(f["estimate"]["stack_peak"]) + "&#xA0;B"),
        ("Core 1 = &#x2308;1.25 &#xD7; peak&#x2309; to a KiB", lambda f: "%d&#xA0;KiB" % (f["node"]["core1_stack"] // 1024)),
        ("Blockchain static RAM per node", lambda f: "%d&#xA0;B" % f["budget"]["slot_per_node"]),
        ("<code>MAX_NODES</code> profile", lambda f: "<b>%d</b>" % PROFILE_NODES[f["scheme"]]),
        ("<code>SLOT</code> at the profile", lambda f: nb(f["blockchain"]["ram"]) + "&#xA0;B"),
        ("Node statics + Core 1", lambda f: nb(f["node"]["ram_static"]) + "&#xA0;B"),
        ("Estimated rows", lambda f: nb(sum(f["budget"]["estimated_rows"].values())) + "&#xA0;B"),
        ("Total against 270&#xA0;336&#xA0;B (264&#xA0;KB)", lambda f: "<b>" + nb(f["budget"]["total"]) + "&#xA0;B</b>"),
        ("Margin", lambda f: nb(f["budget"]["margin"]) + "&#xA0;B"),
        ("<code>max_nodes_fit</code> (tool)", lambda f: "%d" % f["budget"]["max_nodes_fit"]),
    ]
    head = "".join('<th class="num">%s</th>' % s for s in SCHEMES)
    body = "".join('<tr><th scope="row" class="lbl">%s</th>%s</tr>' % (lab, "".join(
        '<td class="num">%s</td>' % fn(FP[s]) for s in SCHEMES)) for lab, fn in rows)
    return '<div class="scroll"><table class="sites budtab"><thead><tr><th>Step</th>%s</tr></thead><tbody>%s</tbody></table></div>' % (head, body)


D_BUDGET = "HTML:" + '<div class="strip-wrap"><div class="strip-legend">' + "".join(
    '<span class="lg"><i class="b-%s"></i>%s</span>' % (k, t) for k, t in _SEGS) + \
    '<span class="lg"><i class="b-lim"></i>264&#xA0;KB = 270&#xA0;336&#xA0;B</span></div>' \
    '<div class="buds">' + _budget_bars() + '</div></div>' + _budget_table()


DIAGRAMS_TOP = [
    ("d-flow", "One scheme choice, end to end: the sizes it fixes, the layouts derived from them, the chain that names it",
     D_FLOW,
     "Every number is computed from the formulas in chain-types and checked by the generator against the per-scheme pins "
     "in <code>wire_sizes_match_the_story_6_17_table_for_the_built_scheme</code> (header, transfer, registration, inputs, "
     "output, node info), <code>a_reference_balance_block_holds_the_entries_its_payload_fits</code> (39 / 16 / 28) and the "
     "radio doc (113 / 97 / 145). The ID 33 table is the logic of <code>genesis_founds_a_chain_of_the_builds_scheme_only</code>, "
     "which runs the row of the built scheme: founded means blocks #0 and #1 are written, refused means <code>InitialChainConfigRejected</code> with no block written. Hover a box for where it lives."),
    ("d-budget", "The BLS RP2040 profiles: the 264&#xA0;KB budget, per scheme", D_BUDGET,
     "Measured by <code>footprint.py --scheme S</code> (<code>story-6-17-review.footprint.json</code>), which now computes "
     "the sum itself (review decision). Bar widths are to scale; the dashed line is 264&#xA0;KB. The profile for each BLS "
     "variant is the largest <code>MAX_NODES</code> that fits, so its margin is a few bytes by construction. "
     "<b>Finding:</b> <code>bls-min-pk</code> fits fewer nodes than <code>bls-min-sig</code> although its keys are half the "
     "size: its hash-to-G2 signing frame makes <code>process_genesis</code> 56.5&#xA0;KB deep and forces a 70&#xA0;KiB Core 1, "
     "about 21&#xA0;KiB more than min-sig, which costs about 320 nodes at 66&#xA0;B each. Schnorr keeps the architecture "
     "default of 1000 nodes; the tool says 1161 would fit."),
]


# --- worked examples (lower) ---------------------------------------------------

D_AC0 = "HTML:" + '<div class="scroll"><table class="sites"><thead><tr><th>40-signer aggregation</th>' \
    '<th class="num">QEMU instructions</th><th class="num">painted stack</th><th class="num">RP2040</th></tr></thead><tbody>' + \
    "".join('<tr><th scope="row">%s</th><td class="num">%s</td><td class="num">%s</td><td class="num ok">%s</td></tr>' % r for r in [
                ("bls-min-sig", "1&#xA0;063.6&#xA0;M &#x2192; 275.7&#xA0;M (3.86&#xD7;)", "9&#xA0;768 &#x2192; 7&#xA0;176&#xA0;B",
                 "31.4 &#x2192; 5.85&#xA0;s (5.37&#xD7;)"),
                ("bls-min-pk", "2&#xA0;858.3&#xA0;M &#x2192; 1&#xA0;461.0&#xA0;M (1.96&#xD7;)", "22&#xA0;656 &#x2192; 17&#xA0;952&#xA0;B",
                 "39.6 &#x2192; 20.0&#xA0;s (1.98&#xD7;)"),
                ("schnorr", "unchanged", "&#x2014;", "its aggregate parses no points"),
            ]) + "</tbody></table></div>"


def _reg_rows():
    out = []
    for s in SCHEMES:
        sig, pk = SIZES[s]
        k0 = 29
        cells = [("type, vote, initializer, new id, price, fee", 0, k0), ("new public key", k0, k0 + pk),
                 ("proof of possession", k0 + pk, k0 + pk + sig), ("signature", k0 + pk + sig, k0 + pk + 2 * sig)]
        segs = "".join('<span class="rf %s" style="flex:%d 1 0" data-tip="%s: bytes %d..%d">%s<small>%d..%d</small></span>'
                       % (c, e - b, n, b, e, "fixed fields" if c == "fx" else n, b, e)
                       for (n, b, e), c in zip(cells, ("fx", "pk", "pop", "sg")))
        out.append('<div class="regrow"><span class="sbl"><b>%s</b><small>%d&#xA0;B</small></span><span class="regbar">%s</span></div>'
                   % (s, L[s]["registration"], segs))
    return "".join(out)


D_REG = "HTML:" + '<div class="strip-wrap"><div class="regs">' + _reg_rows() + '</div></div>'

D_UTXO = "HTML:" + '<div class="scroll"><table class="sites"><thead><tr><th>Scheme</th><th>Output after the type byte</th>' \
    '<th>Old <code>amount()</code>: <code>read_u64_le(data, 32)</code></th><th>New: <code>read_u64_le(data, PUBLIC_KEY_SIZE)</code></th>' \
    '</tr></thead><tbody>' + "".join([
        '<tr><th scope="row">schnorr</th><td>address 0..32, amount 32..40</td><td class="ok">bytes 32..40: the amount</td>'
        '<td class="ok">bytes 32..40</td></tr>',
        '<tr><th scope="row">bls-min-sig</th><td>address 0..96, amount 96..104</td><td class="no">bytes 32..40: '
        'key bytes, a wrong amount</td><td class="ok">bytes 96..104</td></tr>',
        '<tr><th scope="row">bls-min-pk</th><td>address 0..48, amount 48..56</td><td class="no">bytes 32..40: '
        'key bytes, a wrong amount</td><td class="ok">bytes 48..56</td></tr>',
    ]) + "</tbody></table></div>"


def _stack_table():
    peak = max(FP[s]["estimate"]["stack_peak"] for s in SCHEMES)
    scale = 100.0 / 72000
    head = "".join('<th>%s</th>' % s for s in SCHEMES)
    rows = []
    for e in ENTRIES:
        cells = "".join('<td><span class="mb"><i style="width:%.2f%%"></i></span><span class="mbn">%s&#xA0;B</span></td>'
                        % (FP[s]["blockchain"]["stack"][e] * scale, nb(FP[s]["blockchain"]["stack"][e])) for s in SCHEMES)
        rows.append('<tr><th scope="row" class="lbl"><code>%s</code></th>%s</tr>' % (e, cells))
    rows.append('<tr class="core1"><th scope="row" class="lbl">Core 1 reservation</th>%s</tr>' % "".join(
        '<td><span class="mb"><i class="c1" style="width:%.2f%%"></i></span><span class="mbn">%s&#xA0;B</span></td>'
        % (FP[s]["node"]["core1_stack"] * scale, nb(FP[s]["node"]["core1_stack"])) for s in SCHEMES))
    assert peak == FP["bls-min-pk"]["estimate"]["stack_peak"]
    return '<div class="scroll"><table class="sites stk"><thead><tr><th>Root</th>%s</tr></thead><tbody>%s</tbody></table></div>' % (
        head, "".join(rows))


D_STACK = "HTML:" + _stack_table()

D_REACH = """flowchart TD
  A["a chain of another scheme"] --&gt; N["its blocks arrive over the radio"]
  A --&gt; G["process_genesis with its content"]
  A --&gt; E["config-encoder acceptance pass"]
  N --&gt;|"header and envelope sizes differ"| T1["Tier 1: malformed or bad signature, refused"]
  G --&gt; L["load_tentative, accept_content"]
  E --&gt; L
  L --&gt; C["check 19: declared ID 33 against BUILD_LIMITS.signature_scheme"]
  C --&gt;|"equal"| OK["accepted"]
  C --&gt;|"different, or absent on a BLS build"| R["BoundViolation 33: refused"]
"""


def _fixture_rows():
    out = []
    for s in SCHEMES:
        l = L[s]
        cfgb, balb = l["header"] + 29 + l["sig"], l["header"] + 8 + l["node_info"]
        out.append('<tr><th scope="row">%s</th><td class="num">%d</td><td class="num">%d</td><td class="num"><b>%d</b></td>'
                   '</tr>' % (s, cfgb, balb, l["small_limit"]))
    return "".join(out)


D_FIXTURES = "HTML:" + '<div class="scroll"><table class="sites"><thead><tr><th>Scheme</th>' \
    '<th class="num">config block: header + 29 + SIG</th><th class="num">balance block: header + 8 + entry</th>' \
    '<th class="num">SMALL_BLOCK_SIZE_LIMIT = larger + 5</th></tr></thead><tbody>' + _fixture_rows() + \
    '</tbody></table></div>' \
    '<p class="dia-c" style="margin-top:10px"><b>Key bytes below <code>0x74</code>.</b> A BLS private key is a big-endian '\
    'scalar below the group order <code>r = 0x73ed&#x2026;0001</code>, so <code>[0x74; 32]</code> and above is not a key: '\
    '<code>key_of(n)</code> moves from <code>0xB0 + n</code> to <code>0x30 + n</code> (now <code>assert</code>ed), the '\
    'fixture selectors <code>0xBn</code> / <code>0xCn</code> to <code>0x3n</code> / <code>0x4n</code>, the forger '\
    '<code>0x77</code> to <code>0x66</code>. <code>[0x73; 32] = 0x7373&#x2026;</code> is still below '\
    '<code>0x73ed&#x2026;</code>.</p>'

DIAGRAMS_LOW = [
    ("d-ac0", "AC0: the 40-signer BLS aggregation without the repeated subgroup check", D_AC0,
     "QEMU <code>mps2-an385 -icount</code> on the final <code>crypto_timing</code> harness "
     "(<code>6-17-ac0/measure-aggregate40.log</code>; before: <code>6-16-crypto-eval/final/</code>) and the RP2040 run of "
     "<code>crypto_timing-&lt;scheme&gt;-ac0.uf2</code> (<code>6-17-ac0/hardware-rp2040-bls-*.log</code>). The other "
     "operations moved by at most +0.7&#xA0;% (code layout). min-pk gains less: its contributions are G2 points, whose "
     "decompression (a square root in F<sub>p&#xB2;</sub>) stays."),
    ("d-reg", "A registration record per scheme: four fields, offsets derived", D_REG,
     "<code>REGISTRATION_NEW_KEY_OFFSET = 5 + 24</code>, then key, proof of possession and signature in turn; the const "
     "asserts tie <code>REGISTRATION_SIGNATURE_OFFSET + SIGNATURE_SIZE == REGISTRATION_SIZE</code>. Under BLS a registration "
     "(221 / 269&#xA0;B) takes two radio packets of 215&#xA0;B; accepted in D13, no protocol change."),
    ("d-utxo", "A latent bug the derivation fixed: <code>UtxoOutputView::amount</code>", D_UTXO,
     "The amount was read at the fixed offset 32, correct only for a 32-byte key. No BLS chain existed before this story, "
     "so nothing read a wrong amount; the review&#x2019;s per-scheme size pin would not have caught it, the view tests "
     "(<code>complex_view_utxo_round_trip</code>, now size-generic) do."),
    ("d-stack", "Measured stack per root and per scheme", D_STACK,
     "Probe binary at each profile, frames summed along the deepest call path by <code>tools/footprint/stack_depth.py</code>. "
     "The signing root <code>process_genesis</code> is the deepest on every scheme; <code>receive_support</code> carries one "
     "verify. Core 1 = 1.25 &#xD7; the deepest, rounded up to a KiB."),
    ("d-reach", "Where a chain of another scheme is refused (D10 reachability)", D_REACH,
     "Tier 1 is not reordered: on the network a foreign block cannot even frame (header and configuration envelope sizes "
     "differ), so the explicit scheme check is reached at genesis and in the encoder; both are tested."),
    ("d-fixtures", "Test fixtures that follow the scheme", D_FIXTURES,
     "<code>SMALL_BLOCK_SIZE_LIMIT</code> must admit the test configuration block and the one-entry balance block and refuse "
     "the larger fixtures (254 / 430 / 334&#xA0;B for the smaller of those)."),
]

API_ROWS = [
    ("<code>moonblokz_crypto::SIGNATURE_SCHEME</code>", "pub const u8", "added pub",
     "0 / 1 / 2, one <code>#[cfg]</code> per scheme feature; the code configuration ID 33 compares.", "crypto lib.rs"),
    ("<code>MultiSignatureTrait</code>, <code>CryptoTrait::aggregate_signatures</code>", "docs", "modified pub",
     "The invariant is now part of the contract: a <code>MultiSignature</code> is always a validated, non-identity point; "
     "a new constructor must keep it (AC0).", "crypto lib.rs"),
    ("<code>PUBLIC_KEY_SIZE</code>, <code>SIGNATURE_SIZE</code>", "pub use", "added pub",
     "Re-exported by chain-types so crates without a crypto dependency (mempool) can frame chain data.", "chain-types lib.rs"),
    ("<code>HEADER_SIZE</code>, <code>MAX_PAYLOAD_SIZE</code>, <code>NODE_INFO_SIZE</code>, <code>NODE_TRANSFER_SIZE</code>, "
     "<code>REGISTRATION_SIZE</code>", "pub const usize", "modified pub",
     "Values per scheme (table above); Schnorr values unchanged.", "chain-types"),
    ("<code>BlockHeader::signature</code>, <code>NodeInfo::new</code>, <code>NodeTransfer::new</code>, "
     "<code>Registration::new</code> / <code>new_signed</code>, <code>ComplexTransaction::add_balance_input</code> / "
     "<code>add_utxo_output</code>", "array parameters", "modified pub",
     "<code>[u8; 64]</code> &#x2192; <code>[u8; SIGNATURE_SIZE]</code>, <code>[u8; 32]</code> &#x2192; "
     "<code>[u8; PUBLIC_KEY_SIZE]</code>; source-compatible on Schnorr.", "chain-types"),
    ("<code>BuildLimits::signature_scheme</code>", "pub u8 field", "added pub",
     "Every <code>BuildLimits</code> literal must state it (struct literal, no <code>Default</code>).", "configuration lib.rs"),
    ("<code>parameter::SIGNATURE_SCHEME</code> (33)", "pub const u8", "added pub",
     "One-byte literal, default 0; <code>PARAMETER_COUNT</code> 32 &#x2192; 33.", "configuration lib.rs"),
    ("<code>Blockchain::BUILD_LIMITS</code>", "pub const", "modified pub",
     "Gains <code>signature_scheme: moonblokz_crypto::SIGNATURE_SCHEME</code>.", "blockchain api.rs"),
    ("config-encoder features, <code>NAMES</code>, <code>encode</code>", "cargo features, fn", "modified pub",
     "<code>schnorr</code> (default) / <code>bls-min-sig</code> / <code>bls-min-pk</code>; the name "
     "<code>signature_scheme</code>; a BLS build writes ID 33 when the input omits it.", "encoder"),
    ("<code>moonblokz-node</code> features, <code>footprint.py --scheme</code>", "local", "added local",
     "The node forwards the scheme and sizes Core 1 per scheme; the tool reports <code>budget</code> "
     "(total, margin, <code>max_nodes_fit</code>, the Core 1 gate).", "node, tools/footprint"),
]

AC_ROWS = [
    ("AC0", "BLS aggregation decompresses contributions without the subgroup check, relying on the "
            "<code>MultiSignature</code> invariant; identity sum still refused; re-measured; Schnorr unaffected.",
     "<a href=\"#bls-aggregate\"><code>aggregate_signatures</code></a>, <a href=\"#bls-variant\"><code>Variant</code></a>, "
     "<a href=\"#cr-invariant\">trait docs</a>",
     "<code>a_multi_signature_cannot_hold_an_off_subgroup_point_or_the_identity</code>; the aggregation, Ethereum and "
     "identity-sum tests under both BLS variants; QEMU and RP2040 logs (<code>6-17-ac0/</code>)"),
    ("AC1", "The whole stack builds, runs and passes under all three schemes; every size derived from the crypto constants "
            "(D9); the scheme is chain parameter ID 33, checked by equality (D10); the address stays the key (D11).",
     "chain-types <a href=\"#ct-header\">block.rs</a>, <a href=\"#tx-consts\">transaction.rs</a>, "
     "<a href=\"#bal-size\">balance.rs</a>; configuration <a href=\"#cfg-check\"><code>check_build_limit</code></a>; "
     "blockchain <a href=\"#bc-limits\"><code>BUILD_LIMITS</code></a>, <a href=\"#bc-sig\">signature offsets</a>",
     "<code>wire_sizes_match_the_story_6_17_table_for_the_built_scheme</code>, "
     "<code>signature_scheme_must_equal_the_build_scheme</code>, "
     "<code>genesis_founds_a_chain_of_the_builds_scheme_only</code>, <code>signature_scheme_matches_the_sizes</code>, "
     "<code>support_layout_round_trips_for_every_signature_size</code>; every suite per scheme"),
    ("AC2", "The config-encoder can found a chain of each scheme; its reference limits take the build&#x2019;s scheme.",
     "<a href=\"#enc-cargo\">encoder Cargo.toml</a>, <a href=\"#enc-limits\"><code>REFERENCE_BUILD_LIMITS</code></a>, "
     "<a href=\"#enc-encode\"><code>encode</code></a>",
     "<code>the_encoder_founds_a_chain_of_its_own_scheme</code> (25 tests per scheme)"),
    ("AC3", "Footprint and stack per scheme: probe and <code>footprint.py --scheme</code>; Core 1 &#x2265; 1.25 &#xD7; the "
            "deepest root; each BLS profile fits 264&#xA0;KB.",
     "<a href=\"#tools-fp\">footprint.py</a>, <a href=\"#tools-probe\">probe</a>, <a href=\"#node-core1\">node Core 1</a>",
     "<code>story-6-17-review.footprint.json</code>: margins 8&#xA0;069 / 13 / 37&#xA0;B, <code>core1_ok</code> on all three; "
     "the node links for thumbv6m under each scheme"),
    ("AC4", "Every crate&#x2019;s suite is a gate under all three schemes, with the crypto crates optimized in debug runs.",
     "the dev-profile block in seven <code>Cargo.toml</code>; <a href=\"#st-matrix\"><code>run_backend_matrix.sh</code></a>; "
     "the per-scheme commands in the workspace <code>AGENTS.md</code> (review decision)",
     "blockchain 431, chain-types 88 + 9, configuration 68 + 1, encoder 25, vote 58, mempool 33, storage 3 schemes &#xD7; 2 backends, crypto-lib "
     "39 / 37 / 40, per scheme; radio-lib 65 + 16"),
]

FINDINGS = [
    ("decision 1", "info", "decided (a)", "The 264&#xA0;KB fit and the Core 1 gate were computed by hand",
     "<code>footprint.py --scheme</code> reported the parts, not the sum or the gate, so Story 6.6 would have had to re-fit "
     "the profiles by hand (AC3 &#x201C;make it executable&#x201D;).",
     "Project Lead: (a). <code>footprint.py</code> now reports <code>budget</code>: total, margin, per-node static RAM from "
     "two probe builds at 200 / 300 nodes (<code>FOOTPRINT_MAX_NODES</code>), <code>max_nodes_fit</code>, "
     "<code>core1_required</code>, <code>core1_ok</code>; it reproduces 262&#xA0;267 / 270&#xA0;323 / 270&#xA0;299&#xA0;B and "
     "356 / 291 nodes. See <a href=\"#tools-fp\">the card</a>."),
    ("decision 2", "info", "decided (a)", "The three-scheme matrix was scripted only in crypto-lib and storage",
     "chain-types, configuration + encoder, vote, mempool and blockchain had no script or documented command (AC4).",
     "Project Lead: (a). The workspace <code>AGENTS.md</code> (not version-controlled) lists the per-scheme commands, the "
     "encoder through <code>-p moonblokz-config-encoder</code>, and the footprint command."),
    ("patches 1&#x2013;3", "warn", "fixed", "Crypto-lib dev profile, the invariant in the public docs, the size table pinned",
     "crypto-lib lacked its own <code>opt-level = 3</code> block; the trait docs did not name the invariant AC0 relies on; "
     "the rewritten wire tests compared the code with its own constants, so a formula wrong under one scheme could pass.",
     "Block added; <code>MultiSignatureTrait</code> and <code>aggregate_signatures</code> docs state the invariant; "
     "<code>wire_sizes_match_the_story_6_17_table_for_the_built_scheme</code> pins seven sizes per scheme, and const asserts "
     "tie the builders&#x2019; signature offsets to the sizes."),
    ("patches 4&#x2013;6", "warn", "fixed", "Genesis scheme test, bounded fixture searches, the key bound enforced",
     "No blockchain test reached the scheme refusal at genesis; three fixture searches were open-ended (<code>(100..)</code>, "
     "<code>(0..)</code>) and would hang rather than fail; <code>key_of</code>&#x2019;s &#x201C;below 0x74&#x201D; rule was "
     "only a comment.",
     "<code>genesis_founds_a_chain_of_the_builds_scheme_only</code> (also restores a production-shaped content without ID 33 "
     "on Schnorr); searches bounded at 100&#xA0;000 with the <code>expect</code> kept; <code>key_of</code> "
     "<code>assert</code>s the bound."),
    ("patches 7&#x2013;9", "info", "fixed", "Stale size docs, a mempool comment, Cargo.toml blank lines",
     "&#x201C;64 bytes&#x201D; / &#x201C;(48 bytes)&#x201D; left in chain-types and blockchain docs, the "
     "<code>BUILD_LIMITS</code> doc list lacked <code>signature_scheme</code>; the wide-buffer test&#x2019;s comment was "
     "imprecise per scheme; double blank lines before the dev-profile block in three crates.",
     "All reworded per scheme (they show in the cards below as doc lines)."),
    ("dismissed", "info", "dismissed (22)", "Notable dismissals",
     "<ul class=\"notes\"><li>&#x201C;The <code>MultiSignature</code> invariant could be broken&#x201D;: it holds &#x2014; "
     "only <code>MultiSignatureTrait::new</code> (subgroup-checked parse) and <code>multi_sign</code> construct one, the "
     "field is private, the type derives nothing that would build it.</li><li>&#x201C;The <code>[0xC1; PK]</code> Tier-1 "
     "test key is not a valid BLS key&#x201D;: the test fails at the self-vote check before any key is parsed.</li>"
     "<li>&#x201C;The dev-profile block is duplicated in seven repos&#x201D;: Cargo reads profiles only from the root "
     "manifest, and every repo is its own root.</li><li>&#x201C;The <code>u_block</code> salts might not hold the u-block"
     "&#x201D;: the old fixed salts always targeted the held case; the search now asserts it per scheme.</li></ul>",
     "No change."),
    ("pre-existing", "warn", "deferred (pre-existing)", "Flagged, not changed by this story",
     "<ul class=\"notes\"><li>The blockchain suite does not complete on the 65536-byte tier (default test-thread stack "
     "overflow; with a 64&#xA0;MB stack 60 tests fail); the gate is the 2016 tier.</li><li>radio-lib&#x2019;s documented "
     "clippy gate fails on 7 lints in untouched files.</li><li>The KB still has the evidence block&#x2019;s "
     "<code>late_count</code> as <code>u8</code> (1&#xA0;338 / 74 / 122&#xA0;B fixed part); Story 6.6 ratified "
     "<code>u16</code> (1&#xA0;339 / 75 / 123&#xA0;B) and updates it.</li></ul>",
     "Recorded in <code>deferred-work.md</code>; no owning story for the first two."),
    ("page", "info", "fixed", "Noticed while building this page: a test doc-comment moved",
     "In chain-types <code>transaction.rs</code> the review's new test <code>wire_sizes_match_the_story_6_17_table_for_the_built_scheme</code> "
     "had been inserted between the UTXO-input test and its doc-comment (&#x201C;ADR-016 / DEC-131 / DEC-222 wire format: the "
     "entry is &#x2026; 15 bytes plus the signature&#x201D;), which then documented the wrong test.",
     "Fixed: the doc-comment is back on its test (chain-types <code>a6030ae</code>, test-only)."),
]

CR = "src/lib.rs"
BLS = "src/bls_zkcrypto_signer.rs"
CT_B = "src/block.rs"
CT_T = "src/transaction.rs"
CT_BAL = "src/balance.rs"
CFG = "src/lib.rs"
ENC = "tools/config-encoder/src/lib.rs"
API = "src/api.rs"
W = {"whole": True}

CARDS = [
    # ---- moonblokz-crypto-lib --------------------------------------------------------
    dict(id="cr-cargo", repo="cr", file="Cargo.toml", kind="modified", title="Dev profile: the curve crates optimized",
         new=W, old=W, squeeze=True, tags=[("add", "debug BLS runs fast", "D13, DEC-255; review patch")],
         what="Eleven <code>[profile.dev.package.&lt;crate&gt;] opt-level = 3</code> entries: the crypto crate (where the curve "
              "code is monomorphized), <code>k256</code> and its stack, <code>bls12_381</code> and its stack, "
              "<code>sha2</code>, <code>subtle</code>. The same 25-line block is added to every Cargo root below.",
         why="A BLS pairing in an unoptimized build is very slow; this keeps all three debug test legs usable as gates. "
             "Cargo honours profiles only in the root manifest, so each repo carries its own copy (a review dismissal).",
         tips={"[profile.dev.package.moonblokz-crypto]": "The generic curve code is instantiated in this crate.",
               "[profile.dev.package.bls12_381]": "The pairing and hash-to-curve code."}),
    dict(id="cr-scheme", repo="cr", file=CR, kind="added", title="<code>SIGNATURE_SCHEME</code>",
         new=dict(start="/// The build's signature scheme as the chain names it", end="pub const SIGNATURE_SCHEME: u8 = 2;"),
         keep_docs=True, tags=[("add", "the scheme as a code", "D10, DEC-252")],
         what="One <code>u8</code> per scheme feature: 0 <code>schnorr</code>, 1 <code>bls-min-sig</code>, 2 <code>bls-min-pk</code>.",
         why="The value configuration ID 33 must equal: the blockchain&#x2019;s <code>BUILD_LIMITS</code> and the "
             "encoder&#x2019;s reference limits read it, so the build states its own scheme in one place.",
         tips={"pub const SIGNATURE_SCHEME: u8 = 0;": "schnorr",
               "pub const SIGNATURE_SCHEME: u8 = 1;": "bls-min-sig: 48 B signatures, 96 B keys",
               "pub const SIGNATURE_SCHEME: u8 = 2;": "bls-min-pk: 96 B signatures, 48 B keys"}),
    dict(id="cr-invariant", repo="cr", file=CR, kind="modified", title="The <code>MultiSignature</code> invariant, in the contract",
         segs=[dict(new=dict(start="/// A trait representing a `MultiSignature`.", end="pub trait MultiSignatureTrait: Sized {"),
                    old=dict(start="/// A trait representing a `MultiSignature`.", end="pub trait MultiSignatureTrait: Sized {")),
               dict(new=dict(start="    /// The caller verifies every contribution against its key before aggregating",
                             end="    fn aggregate_signatures("),
                    old=dict(start="    /// The caller verifies every contribution against its key before aggregating",
                             end="    fn aggregate_signatures("), pre="CryptoTrait::aggregate_signatures")],
         keep_docs=True, tags=[("mod", "docs: what AC0 relies on", "AC0; review patch")],
         what="The trait docs state that every <code>MultiSignature</code> holds a well-formed signature (on BLS a subgroup point "
              "other than the identity), that <code>new</code> and <code>multi_sign</code> are the only constructors, and that "
              "<code>aggregate_signatures</code> relies on it.",
         why="The shortcut below is safe only while this holds; naming it in the public contract is what stops a future "
             "constructor (a <code>Default</code>, a raw-bytes helper) from silently breaking it."),
    dict(id="bls-variant", repo="cr", file=BLS, kind="modified", title="<code>Variant</code>: an unchecked parse and an identity test",
         segs=[dict(new=dict(start="trait Variant {"), old=dict(start="trait Variant {")),
               dict(new=dict(start="impl Variant for MinSig {"), old=dict(start="impl Variant for MinSig {"),
                    pre="impl Variant for MinSig"),
               dict(new=dict(start="impl Variant for MinPk {"), old=dict(start="impl Variant for MinPk {"),
                    pre="impl Variant for MinPk")],
         squeeze=True, keep_docs=True, tags=[("add", "aggregation fast path", "AC0, O-040")],
         what="Two trait methods and their two implementations: <code>parse_valid_sig</code> decompresses with "
              "<code>from_compressed_unchecked</code> (no subgroup check), <code>sum_is_identity</code> tests the projective sum.",
         why="The subgroup check on each of 40 contributions was most of the aggregation&#x2019;s cost on the RP2040; the "
             "check already ran when each <code>MultiSignature</code> was built.",
         tips={"    fn parse_valid_sig(bytes: &[u8; SIGNATURE_SIZE]) -> Option<Self::Sig>;":
                   "Only for bytes a constructor has already validated.",
               "        Option::<G1Affine>::from(G1Affine::from_compressed_unchecked(bytes))":
                   "Still checks the encoding and that the point is on the curve; skips only the subgroup check.",
               "        Option::<G2Affine>::from(G2Affine::from_compressed_unchecked(bytes))":
                   "min-pk: the G2 decompression (a square root in Fp2) remains, which is why its gain is smaller."}),
    dict(id="bls-aggregate", repo="cr", file=BLS, kind="modified", title="<code>aggregate_signatures</code> (BLS)",
         new=dict(start="    fn aggregate_signatures("), old=dict(start="    fn aggregate_signatures("),
         tags=[("mod", "no repeated validation", "AC0, O-040"), ("fr", "identity sum refused")],
         what="Each contribution is decompressed with <code>parse_valid_sig</code>; the identity check moves from re-parsing "
              "the serialized sum to <code>sum_is_identity</code> on the projective point.",
         why="40-signer aggregation: RP2040 31.4&#xA0;&#x2192;&#xA0;5.85&#xA0;s (min-sig), 39.6&#xA0;&#x2192;&#xA0;20.0&#xA0;s "
             "(min-pk). The result is the same: a sum of subgroup points stays in the subgroup.",
         scrutiny=("risk", "that no path builds a <code>MultiSignature</code> from unvalidated bytes. Today: "
                           "<code>MultiSignature::new</code> parses with the subgroup check and refuses the identity, "
                           "<code>multi_sign</code> outputs <code>sk&#xB7;H(m)</code>, the <code>bytes</code> field is private "
                           "and the type has no deriving constructor; the new test pins that an off-subgroup point and the "
                           "identity are refused by <code>new</code>. A contribution outside the subgroup would make the "
                           "aggregate an off-subgroup point that verification would still check by pairing, but its subgroup "
                           "guarantee would be gone."),
         tips={"                Suite::parse_valid_sig(&signature.bytes).ok_or(CryptoError::InvalidSignature)?;":
                   "Decompression only: the MultiSignature invariant supplies the subgroup check.",
               "        if Suite::sum_is_identity(&sum) {": "Cheaper than serializing and re-parsing the sum; same refusal.",
               "        Suite::parse_sig(&bytes).ok_or(CryptoError::InvalidSignature)?;":
                   "The old identity check re-parsed the sum with the full subgroup check."}),
    # ---- moonblokz-chain-types --------------------------------------------------------
    dict(id="ct-cargo", repo="ct", file="Cargo.toml", kind="modified", title="BLS no longer refused; dev profile",
         new=W, old=W, squeeze=True, tags=[("mod", "derived layouts", "D9, DEC-251"), ("add", "dev profile", "D13")],
         what="The feature comment drops &#x201C;BLS refused until Story 6.17&#x201D;; the dev-profile block is added.",
         why="chain-types is the crate that refused BLS; with the layouts derived, it accepts all three schemes."),
    dict(id="ct-lib", repo="ct", file="src/lib.rs", kind="modified", title="The BLS refusal and the Schnorr asserts go; the sizes are re-exported",
         new=W, old=W, squeeze=True, keep_docs=True,
         tags=[("mod", "all three schemes build", "AC1, D9, DEC-251"), ("add", "size re-export", "D13")],
         what="The <code>compile_error!</code> for <code>bls-min-sig</code> / <code>bls-min-pk</code> and the two Schnorr size "
              "asserts are removed; one assert stays: a multi-signature is signature-sized. <code>PUBLIC_KEY_SIZE</code> and "
              "<code>SIGNATURE_SIZE</code> are re-exported.",
         why="The support body and the evidence contributions are <code>MultiSignature</code>s laid out as signatures; the "
             "re-export gives mempool the sizes without a crypto dependency of its own.",
         tips={"const _: () = assert!(moonblokz_crypto::MULTI_SIGNATURE_SIZE == moonblokz_crypto::SIGNATURE_SIZE);":
                   "Holds in all three schemes; the layouts rely on it.",
               "pub use moonblokz_crypto::{PUBLIC_KEY_SIZE, SIGNATURE_SIZE};": "New public re-export.",
               "const _: () = assert!(moonblokz_crypto::SIGNATURE_SIZE == 64);": "The Schnorr-only pin, gone."}),
    dict(id="ct-header", repo="ct", file=CT_B, kind="modified", title="<code>HEADER_SIZE</code> = 58 + <code>SIGNATURE_SIZE</code>",
         segs=[dict(new=dict(start="use moonblokz_crypto::", end="use moonblokz_crypto::{CryptoTrait, SIGNATURE_SIZE, SignatureTrait};"),
                    old=dict(start="use moonblokz_crypto::", end="use moonblokz_crypto::{CryptoTrait, SignatureTrait};")),
               dict(new=dict(start="/// Header size in bytes: 58 fixed bytes", end="const _: () = assert!(PAYLOAD_OFFSET == HEADER_SIZE);"),
                    old=dict(start="/// Fixed header size in bytes for the current MoonBlokz block format.",
                             end="const _: () = assert!(PAYLOAD_OFFSET == HEADER_SIZE);"), pre="block layout constants")],
         keep_docs=True, squeeze=True, tags=[("mod", "122 / 106 / 154 B", "AC1, D9, DEC-251")],
         what="The header size becomes <code>SIGNATURE_OFFSET + SIGNATURE_SIZE</code>; the layout assert uses the size.",
         why="The signature is the header&#x2019;s last field, so <code>SIGNATURE_OFFSET</code> (58) and the previous hash "
             "do not move; only the header end and the payload offset follow the scheme.",
         tips={"pub const HEADER_SIZE: usize = SIGNATURE_OFFSET + SIGNATURE_SIZE;": "122 / 106 / 154 B.",
               "const _: () = assert!(SIGNATURE_OFFSET + SIGNATURE_SIZE == HEADER_SIZE);": "Was + 64."}),
    dict(id="ct-headerstruct", repo="ct", file=CT_B, kind="modified", title="<code>BlockHeader::signature</code>",
         new=dict(start="pub struct BlockHeader {"), old=dict(start="pub struct BlockHeader {"), squeeze=True,
         tags=[("mod", "scheme-sized field", "D9")],
         what="<code>[u8; 64]</code> &#x2192; <code>[u8; SIGNATURE_SIZE]</code>.",
         why="Every header literal in the workspace follows (genesis, tests, examples).",
         tips={"    pub signature: [u8; SIGNATURE_SIZE],": "48 or 96 B under BLS."}),
    dict(id="ct-view", repo="ct", file=CT_B, kind="modified", title="<code>BlockView::signature</code> and <code>content_length</code>",
         segs=[dict(new=dict(start="    /// Block signature ("), old=dict(start="    /// Block signature (")),
               dict(new=dict(start="    pub fn content_length(&self) -> Option<usize> {"),
                    old=dict(start="    pub fn content_length(&self) -> Option<usize> {"), pre="content_length")],
         keep_docs=True, squeeze=True, tags=[("mod", "derived slices", "D9")],
         what="The signature slice ends at <code>HEADER_SIZE</code>; the chain-config arm of <code>content_length</code> uses the "
              "imported <code>SIGNATURE_SIZE</code> (a rustfmt reflow of the same expression).",
         why="<code>content_length</code> recovers a stored block&#x2019;s length for its hash at restart; it already used the "
             "crypto constant for the configuration envelope.",
         tips={"        &self.bytes[SIGNATURE_OFFSET..HEADER_SIZE]": "SIGNATURE_OFFSET + SIGNATURE_SIZE == HEADER_SIZE (asserted)."}),
    dict(id="ct-builder", repo="ct", file=CT_B, kind="modified", title="<code>BlockBuilder::new</code> and <code>build_signed</code>",
         segs=[dict(new=dict(start="    pub fn new() -> Self {"), old=dict(start="    pub fn new() -> Self {")),
               dict(new=dict(start="    pub fn build_signed<"), old=dict(start="    pub fn build_signed<"), pre="build_signed")],
         squeeze=True, tags=[("mod", "sign the zeroed field", "D9")],
         what="The default header&#x2019;s signature and the zero-fill / write-back of the signature field use the scheme size.",
         why="The block signature signs the canonical bytes with its own field zeroed; the field&#x2019;s extent must be the "
             "scheme&#x2019;s or a BLS signature would be cut or overrun.",
         tips={"        data[SIGNATURE_OFFSET..HEADER_SIZE].copy_from_slice(&[0u8; SIGNATURE_SIZE]);": "Zero the field before signing.",
               "        data[SIGNATURE_OFFSET..HEADER_SIZE].copy_from_slice(signature.serialize());":
                   "serialize() is SIGNATURE_SIZE bytes; a length mismatch would panic."}),
    dict(id="tx-consts", repo="ct", file=CT_T, kind="modified", title="Transaction sizes and offsets, derived",
         segs=[dict(new=dict(start="use moonblokz_crypto::", end="use moonblokz_crypto::{CryptoTrait, PUBLIC_KEY_SIZE, SIGNATURE_SIZE, SignatureTrait};"),
                    old=dict(start="use moonblokz_crypto::", end="use moonblokz_crypto::{CryptoTrait, SignatureTrait};")),
               dict(new=dict(start="// Transaction common header: type(1) + vote(4) = 5 bytes.", end="const BALANCE_OUTPUT_SIZE: usize = 13;"),
                    old=dict(start="// Transaction common header: type(1) + vote(4) = 5 bytes.", end="const BALANCE_OUTPUT_SIZE: usize = 13;"),
                    pre="size and offset constants")],
         tags=[("mod", "no literal sizes", "AC1, D9, DEC-251"), ("fr", "the address is the key", "D11, DEC-253")],
         what="Node-transfer and registration bodies, the registration&#x2019;s three offsets (a new "
              "<code>REGISTRATION_NEW_KEY_OFFSET</code>), the balance input and the UTXO output are computed; the field order "
              "is written beside each.",
         why="This block is where the AC1 table lives: transfer 101 / 85 / 133, registration 189 / 221 / 269, inputs 79 / 63 / 111 "
             "and 89 / 73 / 121, UTXO output 41 / 105 / 57&#xA0;B.",
         scrutiny=("warn", "each formula against its field list: node transfer <code>32 + SIG</code> = 4+4+4+8+4+8; "
                           "registration <code>24 + PK + 2&#xB7;SIG</code> = 4+4+8+8; balance input <code>1 + 24 + SIG</code> = "
                           "type + 4+4+8+8. The per-scheme pin test was added at review precisely because these are "
                           "otherwise only compared with themselves."),
         tips={"const NODE_TRANSFER_BODY_SIZE: usize = 32 + SIGNATURE_SIZE;": "96 / 80 / 128 B body (+5 header).",
               "const REGISTRATION_BODY_SIZE: usize = 24 + PUBLIC_KEY_SIZE + 2 * SIGNATURE_SIZE;": "Key, proof of possession, signature.",
               "const REGISTRATION_NEW_KEY_OFFSET: usize = TX_HEADER_SIZE + 24;": "29 in every scheme.",
               "const BALANCE_INPUT_SIZE: usize = 1 + BALANCE_INPUT_SIGNATURE_OFFSET + SIGNATURE_SIZE;": "89 / 73 / 121 B.",
               "const UTXO_OUTPUT_SIZE: usize = 1 + PUBLIC_KEY_SIZE + 8;": "41 / 105 / 57 B: the address is the raw key (D11)."}),
    dict(id="tx-views", repo="ct", file=CT_T, kind="modified", title="Views: signature and key slices",
         segs=[dict(new=dict(start="impl<'a> NodeTransferView<'a> {"), old=dict(start="impl<'a> NodeTransferView<'a> {")),
               dict(new=dict(start="impl<'a> RegistrationView<'a> {"), old=dict(start="impl<'a> RegistrationView<'a> {"),
                    pre="RegistrationView"),
               dict(new=dict(start="impl<'a> BalanceInputView<'a> {"), old=dict(start="impl<'a> BalanceInputView<'a> {"),
                    pre="BalanceInputView")],
         squeeze=True, tags=[("mod", "derived slices", "D9")],
         what="Each slice end is computed from the sizes instead of 96, 56, 120, 184, 88.",
         why="These views read every transaction a node validates; under BLS the old literal slices would have returned the "
             "wrong bytes or panicked.",
         tips={"        &self.data[24 + PUBLIC_KEY_SIZE..24 + PUBLIC_KEY_SIZE + SIGNATURE_SIZE]": "The proof of possession.",
               "        &self.data[24 + PUBLIC_KEY_SIZE + SIGNATURE_SIZE..REGISTRATION_BODY_SIZE]": "The transaction signature, last."}),
    dict(id="tx-utxo", repo="ct", file=CT_T, kind="modified", title="<code>UtxoOutputView</code>: a latent offset bug fixed",
         new=dict(start="impl<'a> UtxoOutputView<'a> {"), old=dict(start="impl<'a> UtxoOutputView<'a> {"),
         tags=[("mod", "amount after the key", "AC1, D11")],
         what="<code>amount()</code> reads at <code>PUBLIC_KEY_SIZE</code> instead of 32.",
         why="With a 96&#xA0;B or 48&#xA0;B key the old code read key bytes as the amount (worked example below).",
         tips={"        read_u64_le(self.data, PUBLIC_KEY_SIZE)": "Was 32: right only for a 32-byte key."}),
    dict(id="tx-builders", repo="ct", file=CT_T, kind="modified", title="<code>NodeTransfer</code> and <code>Registration</code> builders",
         segs=[dict(new=dict(start="impl NodeTransfer {"), old=dict(start="impl NodeTransfer {")),
               dict(new=dict(start="impl Registration {"), old=dict(start="impl Registration {"), pre="impl Registration")],
         squeeze=True, keep_docs=True, tags=[("mod", "scheme-sized parameters", "D9")],
         what="Signature and key parameters are scheme-sized arrays; the zero signature used by <code>new_signed</code> too; the "
              "registration key is written between the two named offsets.",
         why="<code>new_signed</code> signs the transaction with its signature field zeroed; the blockchain&#x2019;s "
             "<code>verify_tx_signature</code> rebuilds the same preimage.",
         tips={"        data[REGISTRATION_NEW_KEY_OFFSET..REGISTRATION_NEW_KEY_SIGNATURE_OFFSET]": "Was 29..61."}),
    dict(id="tx-asserts", repo="ct", file=CT_T, kind="added", title="Const asserts: offsets end where the sizes say",
         new=dict(start="const _: () = assert!(BALANCE_INPUT_SIZE >= UTXO_INPUT_SIZE);",
                  end="const _: () = assert!(1 + UTXO_INPUT_SIGNATURE_OFFSET + SIGNATURE_SIZE == UTXO_INPUT_SIZE);"),
         old=dict(start="const _: () = assert!(BALANCE_INPUT_SIZE >= UTXO_INPUT_SIZE);",
                  end="const _: () = assert!(REGISTRATION_SIZE <= MAX_TRANSACTION_SIZE);"),
         tags=[("add", "compile-time layout check", "review patch")],
         what="The builders&#x2019; signature offsets plus the signature end exactly at each record&#x2019;s size.",
         why="Offsets and body sizes are written independently; a mismatch now fails to compile under the scheme that "
             "exposes it."),
    dict(id="tx-complex", repo="ct", file=CT_T, kind="modified", title="<code>add_balance_input</code> and <code>add_utxo_output</code>",
         segs=[dict(new=dict(start="    pub fn add_balance_input("), old=dict(start="    pub fn add_balance_input(")),
               dict(new=dict(start="    pub fn add_utxo_output("), old=dict(start="    pub fn add_utxo_output("),
                    pre="add_utxo_output")],
         squeeze=True, tags=[("mod", "derived write offsets", "D9, D11")],
         what="The balance input&#x2019;s signature lands at <code>p + 1 + 24</code> up to the record end; the UTXO output writes "
              "the key, then the amount after it.",
         why="The complex transaction is built record by record into one buffer; every write position after a key or a "
             "signature follows the scheme.",
         tips={"        self.data[p + 1 + BALANCE_INPUT_SIGNATURE_OFFSET..p + BALANCE_INPUT_SIZE]": "Was p + 25..p + 89.",
               "        self.data[p + 1 + PUBLIC_KEY_SIZE..p + UTXO_OUTPUT_SIZE]": "Was p + 33..p + 41."}),
    dict(id="bal-size", repo="ct", file=CT_BAL, kind="modified", title="<code>NODE_INFO_SIZE</code> = 16 + <code>PUBLIC_KEY_SIZE</code>",
         segs=[dict(new=dict(start="use crate::block::{read_u32_le, read_u64_le};", end="pub const NODE_INFO_SIZE: usize = 16 + PUBLIC_KEY_SIZE;"),
                    old=dict(start="use crate::block::{read_u32_le, read_u64_le};", end="pub const NODE_INFO_SIZE: usize = 48;")),
               dict(new=dict(start="impl<'a> NodeInfoView<'a> {"), old=dict(start="impl<'a> NodeInfoView<'a> {"), pre="NodeInfoView"),
               dict(new=dict(start="impl NodeInfo {"), old=dict(start="impl NodeInfo {"), pre="NodeInfo")],
         keep_docs=True, squeeze=True, tags=[("mod", "48 / 112 / 64 B entries", "D9")],
         what="A balance entry is owner, balance, vote count and the key; its size, view slice and builder follow the key size.",
         why="This is what costs BLS its node capacity on the wire: 39 / 16 / 28 entries per reference block, so a 1000-node "
             "balance replay takes 26 / 63 / 36 blocks.",
         tips={"pub const NODE_INFO_SIZE: usize = 16 + PUBLIC_KEY_SIZE;": "48 / 112 / 64 B."}),
    # ---- moonblokz-configuration --------------------------------------------------------
    dict(id="cfg-cargo", repo="cfg", file="Cargo.toml", kind="modified", title="Dev profile (workspace root)",
         new=W, old=W, squeeze=True, tags=[("add", "dev profile", "D13")],
         what="The same block; this <code>[workspace]</code> root&#x2019;s profile also covers the encoder.",
         why="The encoder&#x2019;s BLS legs sign and verify too."),
    dict(id="cfg-limits", repo="cfg", file=CFG, kind="modified", title="<code>BuildLimits::signature_scheme</code>",
         new=dict(start="pub struct BuildLimits {"), old=dict(start="pub struct BuildLimits {"),
         keep_docs=True, squeeze=True, tags=[("add", "the build's scheme", "AC1, D10, DEC-252")],
         what="A fifth caller-stated limit: the build&#x2019;s scheme code.",
         why="The configuration crate cannot see which scheme the binary was built with; the caller states it, like its "
             "storage and node capacities.",
         tips={"    pub signature_scheme: u8,": "moonblokz_crypto::SIGNATURE_SCHEME in the blockchain and the encoder."}),
    dict(id="cfg-param", repo="cfg", file=CFG, kind="added", title="ID 33 <code>signature_scheme</code> in the registry",
         segs=[dict(new=dict(start="    pub const MAX_NODE_COUNT: u8 = 32;", end="    pub const SIGNATURE_SCHEME: u8 = 33;"),
                    old=dict(start="    pub const MAX_NODE_COUNT: u8 = 32;", end="    pub const MAX_NODE_COUNT: u8 = 32;")),
               dict(new=dict(start="const REGISTRY: [ParameterSpec;", end="];"),
                    old=dict(start="const REGISTRY: [ParameterSpec;", end="];"), pre="REGISTRY")],
         keep_docs=True, squeeze=True, tags=[("add", "scheme is chain configuration", "D10, DEC-252")],
         what="Identifier 33, one byte, literal-only, default 0; the registry grows to 33 entries.",
         why="A chain-wide, immutable choice belongs in the founding configuration; the default 0 makes every existing "
             "(Schnorr) chain valid without the entry.",
         tips={"    spec_of(parameter::SIGNATURE_SCHEME, 1, false, 0),": "1 byte, no program, default 0 (schnorr)."}),
    dict(id="cfg-lists", repo="cfg", file=CFG, kind="modified", title="ID 33 is per-build and caller-limited",
         segs=[dict(new=dict(start="const PER_BUILD_LIMITED_IDS", end="];"), old=dict(start="const PER_BUILD_LIMITED_IDS", end="];")),
               dict(new=dict(start="const CALLER_LIMITED_IDS", end="];"), old=dict(start="const CALLER_LIMITED_IDS", end="];"),
                    pre="CALLER_LIMITED_IDS")],
         tags=[("mod", "absent entry checked too", "D10; spec 4.5 rule 4")],
         what="ID 33 joins both lists.",
         why="Per-build limited forces the literal form (no program could resolve differently per build); caller limited "
             "makes acceptance measure an <b>absent</b> ID 33 by its default 0, which is how a BLS build refuses a chain that "
             "never named its scheme.",
         tips={"    parameter::SIGNATURE_SCHEME,": "Its u8 bitmask of declared caller-limited IDs still has room."}),
    dict(id="cfg-check", repo="cfg", file=CFG, kind="modified", title="<code>check_build_limit</code>: check 19, an equality",
         new=dict(start="fn check_build_limit("), old=dict(start="fn check_build_limit("), squeeze=True,
         tags=[("add", "scheme must match", "AC1, D10, check 19"), ("fr", "build refusal", "FR8")],
         what="<code>declared == limits.signature_scheme</code>; every other arm is a ceiling (<code>&#x2264;</code>).",
         why="A different scheme has different wire sizes in both directions, so neither &#x201C;smaller&#x201D; nor "
             "&#x201C;larger&#x201D; is safe. A mismatch is <code>BoundViolation(33)</code>, the FR8 build refusal.",
         scrutiny=("warn", "the arm is an equality while the surrounding code and comments speak of ceilings; confirm that "
                           "<code>limits_are_expressible</code> needs no conjunct for it (a <code>u8</code> code in a one-byte "
                           "parameter can always be declared differently) and that the encoder&#x2019;s error text "
                           "(&#x201C;structural bound&#x201D;) is acceptable for a scheme mismatch."),
         tips={"        parameter::SIGNATURE_SCHEME => declared == limits.signature_scheme as u64,": "Check 19 (DEC-252)."}),
    dict(id="enc-cargo", repo="cfg", file="tools/config-encoder/Cargo.toml", kind="modified", title="The encoder forwards the scheme",
         new=W, old=W, squeeze=True, tags=[("mod", "founds every scheme", "AC2, D10")],
         what="The pinned <code>schnorr</code> goes; three features forward the scheme to configuration, chain-types and crypto.",
         why="The encoder signs node #0&#x2019;s chain configuration, so it must be built for the chain&#x2019;s scheme; a "
             "pinned <code>schnorr</code> would also unify with a BLS leg and fail to build.",
         tips={"default = [\"schnorr\"]": "Unchanged behaviour for a plain cargo build."}),
    dict(id="enc-limits", repo="cfg", file=ENC, kind="modified", title="Encoder: reference limits and <code>NAMES</code>",
         segs=[dict(new=dict(start="const REFERENCE_BUILD_LIMITS: BuildLimits = BuildLimits {", end="};"),
                    old=dict(start="const REFERENCE_BUILD_LIMITS: BuildLimits = BuildLimits {", end="};")),
               dict(new=dict(start="pub const NAMES", end="];"), old=dict(start="pub const NAMES", end="];"), pre="NAMES")],
         squeeze=True, tags=[("mod", "the tool's own scheme", "AC2")],
         what="The reference build&#x2019;s scheme is the encoder&#x2019;s own; the name <code>signature_scheme</code> is known.",
         why="&#x201C;Whatever this tool accepts, the network&#x2019;s reference build accepts&#x201D; now includes the scheme.",
         tips={"    signature_scheme: moonblokz_crypto::SIGNATURE_SCHEME,": "From the build, not a literal."}),
    dict(id="enc-encode", repo="cfg", file=ENC, kind="modified", title="<code>encode</code>: a BLS build writes ID 33",
         new=dict(start="pub fn encode("), old=dict(start="pub fn encode("), squeeze=True,
         tags=[("add", "self-describing BLS chains", "AC2, DEC-252 (O-041)")],
         what="When the build&#x2019;s scheme is not 0 and the input has no <code>signature_scheme</code>, the literal is added "
              "before signing.",
         why="Otherwise a BLS encoder&#x2019;s own output would be refused by check 19 (absent means 0). A Schnorr build writes "
             "nothing, so its output is byte-identical to before. Confirmed by the Project Lead (2026-11-17).",
         tips={"    if moonblokz_crypto::SIGNATURE_SCHEME != 0 && !declares_scheme {": "An explicit declaration wins (and is then checked).",
               "                    \"the signature scheme no longer fits one chain-config payload\",":
                   "Only when the payload is already full."}),
    # ---- moonblokz-storage ------------------------------------------------------------------
    dict(id="st-cargo", repo="st", file="Cargo.toml", kind="modified", title="Dev profile",
         new=W, old=W, squeeze=True, tags=[("add", "dev profile", "D13; review patch: one blank line")],
         what="The same block.", why="Storage&#x2019;s conformance tests sign blocks."),
    dict(id="st-matrix", repo="st", file="scripts/run_backend_matrix.sh", kind="modified", title="Both backends under every scheme",
         new=W, old=W, tags=[("mod", "six legs", "AC4, D13")],
         what="A loop over the three schemes around the two backend runs.",
         why="<code>run_tests.sh</code> runs this, then the feature checks; it is storage&#x2019;s gate under all three schemes.",
         tips={"for scheme in schnorr bls-min-sig bls-min-pk; do": "Each leg enables exactly one scheme."}),
    dict(id="st-ex1", repo="st", file="examples/moonblokz-storage-std-example/src/main.rs", kind="modified",
         title="std example: header signature size", new=W, old=W, squeeze=True, tags=[("mod", "builds on every scheme", "D13")],
         what="<code>signature: [1u8; SIGNATURE_SIZE]</code>.", why="The examples build in the matrix too."),
    dict(id="st-ex2", repo="st", file="examples/moonblokz-storage-embedded-example/src/main.rs", kind="modified",
         title="embedded example: header signature size", new=W, old=W, squeeze=True, tags=[("mod", "builds on every scheme", "D13")],
         what="The same change.", why="The RP2040 example."),
    dict(id="vote-cargo", repo="vote", file="Cargo.toml", kind="modified", title="Dev profile",
         new=W, old=W, squeeze=True, tags=[("add", "dev profile", "D13")],
         what="The same block; vote&#x2019;s <code>lib.rs</code> changes are all in tests (size-generic fixtures).",
         why="Vote&#x2019;s tests build signed blocks."),
    dict(id="mp-cargo", repo="mp", file="Cargo.toml", kind="modified", title="Dev profile",
         new=W, old=W, squeeze=True, tags=[("add", "dev profile", "D13")],
         what="The same block; mempool&#x2019;s <code>lib.rs</code> changes are all in tests.",
         why="Mempool has no crypto dependency of its own; its tests reach the sizes through chain-types&#x2019; re-export."),
    # ---- moonblokz-blockchain ------------------------------------------------------------------
    dict(id="bc-cargo", repo="bc", file="Cargo.toml", kind="modified", title="Dev profile",
         new=W, old=W, squeeze=True, tags=[("add", "dev profile", "D13")],
         what="The same block.", why="The 431-test suite under BLS is the gate this makes affordable."),
    dict(id="bc-limits", repo="bc", file=API, kind="modified", title="<code>BUILD_LIMITS</code> states the scheme",
         new=dict(start="    /// This build's capacities, stated for the configuration module", end="    };"),
         old=dict(start="    /// This build's capacities, stated for the configuration module", end="    };"),
         keep_docs=True, squeeze=True, tags=[("add", "the build's scheme", "AC1, D10, DEC-252")],
         what="<code>signature_scheme: moonblokz_crypto::SIGNATURE_SCHEME</code>, and its line in the doc list (review).",
         why="Every acceptance the blockchain runs (genesis, a configuration block) now compares the chain&#x2019;s ID 33 with "
             "the scheme this node was built for.",
         tips={"        signature_scheme: moonblokz_crypto::SIGNATURE_SCHEME,": "0 / 1 / 2."}),
    dict(id="bc-genesis", repo="bc", file=API, kind="modified", title="<code>process_genesis</code>: header literals",
         new=dict(start="    pub fn process_genesis("), old=dict(start="    pub fn process_genesis("), squeeze=True,
         tags=[("mod", "scheme-sized literals", "AC1")],
         what="Blocks #0 and #1&#x2019;s header literals use <code>[0u8; SIGNATURE_SIZE]</code>.",
         why="The builder ignores the field and signs; the literal only has to have the right type. Genesis is also where "
             "check 19 is reachable, through <code>load_tentative</code>."),
    dict(id="bc-sig", repo="bc", file=API, kind="modified", title="Block-creator and transaction signature preimages",
         segs=[dict(new=dict(start="    /// Verifies the FR6 block-creator signature (AC2b)"),
                    old=dict(start="    /// Verifies the FR6 block-creator signature (AC2b)")),
               dict(new=dict(start="    /// Verifies a node-transfer / registration transaction signature (AC3)"),
                    old=dict(start="    /// Verifies a node-transfer / registration transaction signature (AC3)"),
                    pre="verify_tx_signature")],
         keep_docs=True, squeeze=True, tags=[("mod", "trailing signature", "AC1"), ("fr", "creator signature", "FR6")],
         what="<code>SIG_LEN = 64</code> goes; the creator signature starts at <code>HEADER_SIZE &#x2212; SIGNATURE_SIZE</code>, "
              "and a transaction&#x2019;s trailing signature is its last <code>SIGNATURE_SIZE</code> bytes.",
         why="Both rebuild the signing preimage with the signature zeroed; a wrong extent would verify the wrong bytes and "
             "refuse every valid BLS block.",
         scrutiny=("info", "<code>verify_tx_signature</code>&#x2019;s length guard is now <code>SIGNATURE_SIZE..=REGISTRATION_SIZE</code>; "
                           "it is only reached for node transfers and registrations, both at least 85&#xA0;B, so the lower bound "
                           "only protects the slice arithmetic."),
         tips={"        let sig_off = HEADER_SIZE - SIGNATURE_SIZE;": "58 in every scheme.",
               "        if !(SIGNATURE_SIZE..=REGISTRATION_SIZE).contains(&len) {": "Was 64..=REGISTRATION_SIZE.",
               "        for b in preimage[len - SIGNATURE_SIZE..len].iter_mut() {": "Zero the trailing signature."}),
    dict(id="bc-utxo", repo="bc", file=API, kind="modified", title="UTXO resolver: the address is a key",
         segs=[dict(new=dict(start="    pub(crate) fn resolve_and_spend_utxo(", end="    ) -> Result<Option<[u8; PUBLIC_KEY_SIZE]>, UtxoSpendError> {"),
                    old=dict(start="    pub(crate) fn resolve_and_spend_utxo(", end="    ) -> Result<Option<[u8; 32]>, UtxoSpendError> {"),
                    pre="resolve_and_spend_utxo signature (body unchanged)"),
               dict(new=dict(start="    fn utxo_output_of("), old=dict(start="    fn utxo_output_of("), pre="utxo_output_of")],
         tags=[("mod", "key-sized address", "AC1, D11, DEC-253")],
         what="The resolved address type is <code>[u8; PUBLIC_KEY_SIZE]</code>.",
         why="The spender proves ownership against this address; under BLS it is the 96&#xA0;B or 48&#xA0;B key."),
    dict(id="bc-avail", repo="bc", file="src/available_utxo.rs", kind="modified", title="<code>utxo_output_at</code>",
         new=W, old=W, squeeze=True, tags=[("mod", "key-sized address", "D11")],
         what="Returns <code>([u8; PUBLIC_KEY_SIZE], u64)</code>.", why="Feeds <code>utxo_output_of</code> above."),
]

# ---- local, not version-controlled ----------------------------------------------------------
LOCAL = {"node": ("moonblokz-node",), "tools": ("tools/footprint",)}
LOCAL_BASE = {
    ("node", "Cargo.toml"): "node-Cargo.toml.bak",
    ("node", "src/main.rs"): "node-main.rs.bak",
    ("tools", "footprint.py"): "footprint.py.bak",
    ("tools", "probe/Cargo.toml.in"): "probe-Cargo.toml.in.bak",
    ("tools", "probe/build.rs"): "probe-build.rs.bak",
    ("tools", "probe/src/main.rs"): "probe-main.rs.bak",
}


def local_rows(repo, rel, squeeze=False):
    with open(os.path.join(ROOT, LOCAL[repo][0], rel), encoding="utf-8") as fh:
        cur = fh.read()
    with open(os.path.join(BACKUP, LOCAL_BASE[(repo, rel)]), encoding="utf-8") as fh:
        old_text = fh.read()
    new, old = cur.rstrip("\n").split("\n"), old_text.rstrip("\n").split("\n")
    rows = classify(old, new)
    return elide_ctx(rows) if squeeze else rows


LOCAL_CARDS = [
    dict(id="node-cargo", repo="node", file="Cargo.toml", kind="modified", title="The node forwards the scheme",
         squeeze=True, tags=[("add", "three features", "D12, DEC-254")],
         what="<code>schnorr</code> (default) / <code>bls-min-sig</code> / <code>bls-min-pk</code> go to blockchain and "
              "storage; both dependencies drop their pinned scheme (blockchain with <code>default-features = false</code> and "
              "the 2016 tier).",
         why="The firmware is the one place the scheme is chosen; <code>cargo build --features bls-min-sig</code> now gives a "
             "BLS node image that links (checked for all three on thumbv6m)."),
    dict(id="node-core1", repo="node", file="src/main.rs", kind="modified", title="Core 1 per scheme: 32 / 49 / 70 KiB",
         squeeze=True, tags=[("mod", "stack gate per scheme", "DEC-137, D12")],
         what="<code>CORE1_STACK_SIZE</code> is <code>#[cfg]</code>-selected; the comment carries the measured peaks and where "
              "the capacity profile lives.",
         why="Core 1 hosts the blockchain task; its size is 1.25 &#xD7; the deepest root (<code>process_genesis</code>, which "
             "signs), rounded up to a KiB: 32&#xA0;115 &#x2192; 32&#xA0;KiB, 49&#xA0;800 &#x2192; 49&#xA0;KiB, "
             "70&#xA0;680 &#x2192; 70&#xA0;KiB.",
         scrutiny=("warn", "the 25&#xA0;% margin covers what the static analysis cannot see (indirect calls, interrupt frames). "
                           "Under BLS the signing paths of block creation (Epic 7/8) will carry the same hash-to-curve frame as "
                           "genesis; re-measure when they land.")),
    dict(id="tools-fp", repo="tools", file="footprint.py", kind="modified", title="footprint.py: <code>--scheme</code> and the 264 KB budget",
         squeeze=True, tags=[("add", "per-scheme measurement", "AC3, D12"), ("add", "fit computed", "review decision 1")],
         what="<code>--scheme S</code> builds node and probe with <code>--no-default-features --features S</code>; "
              "<code>fit()</code> builds the probe twice more at 200 and 300 nodes to get the static RAM per node, adds the "
              "node&#x2019;s statics and the named estimate rows, and reports total, margin, <code>max_nodes_fit</code> and the "
              "Core 1 gate. <code>--base</code> stays Schnorr-only.",
         why="Story 6.6 and the bridge re-fit the BLS profiles by re-running this, not by hand.",
         scrutiny=("info", "<code>ESTIMATED_ROWS</code> are system-constraints &#xA7;3.2 estimates (radio 60&#xA0;KB, mempool "
                           "24.3&#xA0;KB, crypto and storage 4&#xA0;KB each, other stacks 18&#xA0;KB); the BLS margins of 13 and "
                           "37&#xA0;B are only as good as those rows. Note the KB&#x2019;s pre-existing 18&#xA0;KB vs &#xA7;3.3&#x2019;s "
                           "4&#xA0;KB &#x201C;other tasks&#x201D; discrepancy flagged in the story.")),
    dict(id="tools-probe", repo="tools", file="probe/Cargo.toml.in", kind="modified", title="Probe template: scheme features",
         tags=[("add", "one scheme feature picks the graph", "AC3")],
         what="The probe declares the three features and forwards the scheme through the blockchain; no crate pins one.",
         why="The probe stands in for the node&#x2019;s future <code>Blockchain</code> instance."),
    dict(id="tools-build", repo="tools", file="probe/build.rs", kind="modified", title="Probe build script: <code>FOOTPRINT_MAX_NODES</code>",
         tags=[("add", "per-node RAM measurement", "review decision 1")],
         what="Writes <code>max_nodes.rs</code> as <code>Some(n)</code> or <code>None</code> into <code>OUT_DIR</code>.",
         why="Lets <code>fit()</code> build the probe at other node counts without editing the source."),
    dict(id="tools-pmain", repo="tools", file="probe/src/main.rs", kind="modified", title="Probe: the profiles and scheme-sized inputs",
         squeeze=True, tags=[("add", "MAX_NODES 1000 / 356 / 291", "D12, DEC-254")],
         what="<code>PROFILE_MAX_NODES</code> per scheme (overridable), the key <code>[0u8; PUBLIC_KEY_SIZE]</code> and a support "
              "body of <code>44 + MULTI_SIGNATURE_SIZE</code> bytes.",
         why="With the old 32&#xA0;B key the probe did not compile under BLS, and with the old 108&#xA0;B support body the parse "
             "would fail and the optimizer remove the <code>receive_support</code> root."),
]
for _c in LOCAL_CARDS:
    _c["local"] = True
CARDS += LOCAL_CARDS

_LEFT_WHY = "Doc-comment and comment hunks that no card above shows, verbatim from the diff; no behaviour changes."
LEFTOVER_WHAT = {
    ("ct", CT_B): "Doctest headers and two &#x201C;64 bytes&#x201D; docs become scheme-generic (review patch).",
    ("ct", CT_BAL): "&#x201C;48 bytes&#x201D; becomes <code>NODE_INFO_SIZE</code> in two struct docs.",
    ("cfg", CFG): "The <code>limits_are_expressible</code> doctest states <code>signature_scheme: 0</code>.",
    ("rd", "src/messages/radio_message.rs"): "The support layout doc gives all three sizes: 113 / 97 / 145&#xA0;B; the code "
                                             "(<code>support_with</code>) already sized the signature at runtime.",
}


def _leftover_docs():
    """Every changed production file gets a leftover slot, so coverage is checked on all of them."""
    out = {}
    for repo in REPOS:
        for rel in changed_files(repo):
            if rel.endswith(".md") or (repo, rel) in TEST_FILES:
                continue
            if diff_hunks(repo, rel):
                out[(repo, rel)] = ("left-%s-%s" % (repo, re.sub(r"[^a-z0-9]+", "-", rel.lower())),
                                    LEFTOVER_WHAT.get((repo, rel), ""), _LEFT_WHY)
    return out


LEFTOVER_DOCS = _leftover_docs()
ALIGNMENT_ONLY = set()

FILE_SECTIONS = [
    ("cr", "Cargo.toml", "The dev profile (review patch).", ["cr-cargo"]),
    ("cr", CR, "The scheme code and the invariant in the trait docs.", ["cr-scheme", "cr-invariant"]),
    ("cr", BLS, "AC0: aggregation without the repeated subgroup check.", ["bls-variant", "bls-aggregate"]),
    ("ct", "Cargo.toml", "BLS accepted; dev profile.", ["ct-cargo"]),
    ("ct", "src/lib.rs", "The refusal goes; the sizes are re-exported.", ["ct-lib"]),
    ("ct", CT_B, "The header and the block signature field (most additions are test code).",
     ["ct-header", "ct-headerstruct", "ct-view", "ct-builder"]),
    ("ct", CT_T, "Every transaction layout (most additions are test code).",
     ["tx-consts", "tx-views", "tx-utxo", "tx-builders", "tx-asserts", "tx-complex"]),
    ("ct", CT_BAL, "The balance entry.", ["bal-size"]),
    ("cfg", "Cargo.toml", "Dev profile.", ["cfg-cargo"]),
    ("cfg", CFG, "ID 33 and check 19 (<code>src/tests.rs</code> is tabulated under Tests).",
     ["cfg-limits", "cfg-param", "cfg-lists", "cfg-check"]),
    ("cfg", "tools/config-encoder/Cargo.toml", "The encoder&#x2019;s features.", ["enc-cargo"]),
    ("cfg", ENC, "Founding a chain of the encoder&#x2019;s own scheme.", ["enc-limits", "enc-encode"]),
    ("st", "Cargo.toml", "Dev profile.", ["st-cargo"]),
    ("st", "scripts/run_backend_matrix.sh", "The matrix.", ["st-matrix"]),
    ("st", "examples/moonblokz-storage-std-example/src/main.rs", "Example.", ["st-ex1"]),
    ("st", "examples/moonblokz-storage-embedded-example/src/main.rs", "Example.", ["st-ex2"]),
    ("vote", "Cargo.toml", "Dev profile.", ["vote-cargo"]),
    ("mp", "Cargo.toml", "Dev profile.", ["mp-cargo"]),
    ("bc", "Cargo.toml", "Dev profile.", ["bc-cargo"]),
    ("bc", API, "Scheme-sized literals, offsets and addresses (1&#xA0;220 of the changed lines are test code).",
     ["bc-limits", "bc-genesis", "bc-sig", "bc-utxo"]),
    ("bc", "src/available_utxo.rs", "The UTXO output reader.", ["bc-avail"]),
    ("rd", "src/messages/radio_message.rs", "Docs and one test only: the support message fits one packet in every scheme.", []),
    ("node", "Cargo.toml", "Local, uncommitted (the node repository has no commits yet).", ["node-cargo"]),
    ("node", "src/main.rs", "Local, uncommitted.", ["node-core1"]),
    ("tools", "footprint.py", "Local: workspace root, outside any repository.", ["tools-fp"]),
    ("tools", "probe/Cargo.toml.in", "Local.", ["tools-probe"]),
    ("tools", "probe/build.rs", "Local.", ["tools-build"]),
    ("tools", "probe/src/main.rs", "Local.", ["tools-pmain"]),
]

TEST_ROWS = [
    ("a_multi_signature_cannot_hold_an_off_subgroup_point_or_the_identity", "crypto bls_zkcrypto_signer.rs",
     "the invariant AC0 relies on (AC0)",
     "The Ethereum <code>deserialization_fails_not_in_G1/G2</code> vector and the compressed identity are refused by "
     "<code>MultiSignature::new</code>, per BLS variant."),
    ("signature_scheme_matches_the_sizes", "crypto lib.rs", "the scheme code (AC1, D10)",
     "<code>SIGNATURE_SCHEME</code> is 0 / 1 / 2 exactly for the size pairs 64/32, 48/96, 96/48."),
    ("wire_sizes_match_the_story_6_17_table_for_the_built_scheme", "chain-types transaction.rs", "the AC1 size table (D9)",
     "Header, node transfer, registration, UTXO input, balance input, UTXO output and node info against literals written "
     "down per scheme, independently of the formulas (review patch)."),
    ("a_reference_balance_block_holds_the_entries_its_payload_fits", "chain-types block.rs", "balance capacity (D9)",
     "Renamed from <code>&#x2026;_holds_39_entries</code>: 39 / 16 / 28 entries fit, one more is <code>PayloadTooLarge</code>."),
    ("utxo_input_entry_is_15_bytes_plus_the_signature_&#x2026;", "chain-types transaction.rs", "UTXO input layout (D9)",
     "Renamed from <code>&#x2026;_is_79_bytes_&#x2026;</code>: the entry is <code>15 + SIGNATURE_SIZE</code> (79 pinned on Schnorr)."),
    ("signature_scheme_must_equal_the_build_scheme", "configuration tests.rs", "check 19 (D10)",
     "For every build 0..=2 and declared 0..=3: equal accepted, other <code>BoundViolation(33)</code>; absent accepted only "
     "on build 0; a bytecode entry is <code>BytecodeNotPermitted(33)</code>."),
    ("the_encoder_founds_a_chain_of_its_own_scheme", "config-encoder lib.rs", "the encoder&#x2019;s ID 33 (AC2)",
     "A Schnorr build writes no ID 33, a BLS build writes its own; declaring the own scheme encodes, another is refused."),
    ("genesis_founds_a_chain_of_the_builds_scheme_only", "blockchain api.rs", "check 19 at genesis (D10)",
     "Two foreign schemes refused with zero blocks written; the own scheme founds blocks #0 and #1; an absent ID 33 founds "
     "on Schnorr only (review patch)."),
    ("support_layout_round_trips_for_every_signature_size", "radio-lib radio_message.rs", "radio support (AC1)",
     "Renamed from <code>&#x2026;_for_both_signature_sizes</code>: adds the 96&#xA0;B min-pk signature (145&#xA0;B, one packet)."),
]

CHANGED_TESTS = [
    "<b>Every suite under three schemes</b> (AC4): blockchain 431, chain-types 88 + 9 doctests (65536 tier 86 + 9), "
    "configuration 68 + 1, encoder 25, mempool 33, storage <code>run_tests.sh</code> (3 schemes &#xD7; 2 "
    "backends), crypto-lib <code>run_tests.sh</code> 39 / 37 / 40; vote 58 and radio-lib 65 + 16. Clippy "
    "<code>-D warnings</code> and <code>cargo fmt --check</code> clean; Miri <code>init_</code> 6 / 6 per scheme.",
    "<b>Size-generic fixtures</b> in every crate: <code>[u8; 64]</code> &#x2192; <code>[u8; SIGNATURE_SIZE]</code>, key-like "
    "<code>[u8; 32]</code> &#x2192; <code>[u8; PUBLIC_KEY_SIZE]</code> (hash-sized <code>[u8; 32]</code> stays); chain-types "
    "hand-built byte arrays use the offset constants; mempool&#x2019;s buffer-full and wide-buffer tests compute their fills "
    "per scheme.",
    "<b>Every blockchain test configuration declares ID 33</b> with the build&#x2019;s scheme (also on Schnorr, so one fixture "
    "set serves all three): <code>BASE_CONFIG_CONTENT</code> 20 &#x2192; 23 bytes, <code>OTHER_CONFIG_CONTENT</code> 23 "
    "&#x2192; 26, <code>declare_build_scheme</code> in the builder helpers, the FR8 lock fingerprint 3 &#x2192; 4 entries.",
    "<b>Key bytes below 0x74</b> (a BLS private key is a big-endian scalar below <code>r = 0x73ed&#x2026;</code>): "
    "<code>key_of</code> <code>0xB0+n</code> &#x2192; <code>0x30+n</code>, selectors <code>0xBn</code> / <code>0xCn</code> "
    "&#x2192; <code>0x3n</code> / <code>0x4n</code>, forger <code>0x77</code> &#x2192; <code>0x66</code>.",
    "<b>Hash-ordered fixtures search their salt</b>: <code>u_block</code> searches for a block hashing above its siblings, the "
    "FR22 sibling scans run over <code>100..100_000</code> instead of <code>100..400</code>; bounded at review so a miss fails "
    "instead of hanging.",
    "<b><code>SMALL_BLOCK_SIZE_LIMIT</code></b> is derived (220 / 231 / 284&#xA0;B; worked example above).",
]

OPEN = [
    "<b>Story 6.6</b> (next) builds the approval evidence block on these derived layouts, with BLS accumulation, and re-fits "
    "the BLS profiles with <code>footprint.py --scheme</code> (its AC10); the evidence block&#x2019;s <code>late_count</code> "
    "becomes <code>u16</code> there.",
    "<b>The bridge (AR12 / Epic 8)</b>: the node instantiates the blockchain; the profile constants move from the probe into "
    "the node, and the estimated &#xA7;3.2 rows (radio, mempool, other stacks) become measured, so the BLS margins of 13 / "
    "37&#xA0;B must be re-checked. A running BLS node on hardware waits for it.",
    "<b>min-pk&#x2019;s node count</b> (291 &lt; 356): recorded for a deployment&#x2019;s choice of BLS variant; a slimmer "
    "hash-to-G2 frame would buy back about 15 nodes per KiB of Core 1. Not planned.",
    "<b>LRU public-key cache</b> (deferred since 6.16): the lever if the BLS key array binds; hash-based UTXO addresses are "
    "recorded as considered, not planned (D11).",
    "<b>Local, uncommitted:</b> <code>moonblokz-node</code> (no commits yet; the build fix and these features wait for the "
    "Project Lead&#x2019;s GitHub repository) and <code>tools/footprint</code> (workspace root, outside any repository), plus "
    "the workspace <code>AGENTS.md</code> matrix commands.",
    "<b>Knowledge base</b> (documentation, not shown as diffs): moonblokz-info #76 ratifies DEC-251..255 and the "
    "configuration specification&#x2019;s ID 33 (&#xA7;4.1, &#xA7;4.5 rule 4, &#xA7;6 check 19) and makes every size per "
    "scheme; #77 (stacked on #76) records the built status, DEC-137 per scheme, O-040&#x2019;s status and DEC-252&#x2019;s "
    "encoder rule. Merge order: info #76 &#x2192; crypto-lib #3 &#x2192; chain-types #7 &#x2192; configuration #9 &#x2192; "
    "storage #7, vote #9, mempool #5 &#x2192; blockchain #36, radio-lib #5 &#x2192; info #77 (retarget to <code>main</code> "
    "after #76 merges).",
    "<b>Pre-existing, flagged:</b> the blockchain 65536-tier suite does not complete; radio-lib&#x2019;s clippy debt; the "
    "KB&#x2019;s &#xA7;3.2 &#x201C;other tasks&#x201D; 18&#xA0;KB against &#xA7;3.3&#x2019;s 4&#xA0;KB.",
]

CHECKLIST = [
    "AC0: no constructor of <code>MultiSignature</code> bypasses <code>MultiSignature::new</code>&#x2019;s subgroup check "
    "(look for <code>MultiSignature {</code> literals and any <code>Default</code> / <code>From</code> impl in crypto-lib).",
    "The transaction layout formulas match their field lists (<a href=\"#tx-consts\">tx-consts</a>) and the per-scheme pins "
    "were written independently of them.",
    "<code>UtxoOutputView::amount</code> and <code>add_utxo_output</code> agree on the amount&#x2019;s offset under BLS "
    "(<a href=\"#tx-utxo\">tx-utxo</a>, <a href=\"#tx-complex\">tx-complex</a>).",
    "No remaining literal 64 / 32 in production code that is a signature or key size (hash-sized 32 stays); the cards "
    "plus the generator&#x2019;s coverage check show every changed line, not the ones that were missed.",
    "Check 19 as an equality and ID 33 in both limited lists: an absent ID 33 on a BLS build is refused, on Schnorr "
    "accepted (<a href=\"#cfg-check\">cfg-check</a>).",
    "The encoder&#x2019;s implicit ID 33 on BLS builds (DEC-252 as confirmed) is what operators expect, and a Schnorr build&#x2019;s "
    "output is byte-identical to before.",
    "Core 1 32 / 49 / 70&#xA0;KiB against the measured peaks, and the 264&#xA0;KB budget rows: are the &#xA7;3.2 estimates "
    "(radio 60&#xA0;KB, mempool 24.3&#xA0;KB, other stacks 18&#xA0;KB) the right ones to fit against with 13 / 37&#xA0;B margins?",
    "The finding that min-pk fits fewer nodes than min-sig is acceptable as recorded (no action).",
    "The node and footprint changes are local only; they need committing once the node repository exists.",
    "Optional: the moved doc-comment in chain-types&#x2019; tests (findings, &#x201C;noticed&#x201D;).",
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
            '<p class="note">Of the +%d added lines (all eight repositories), only the <b>logic</b> slice is rendered as '
            'diffs below (Rust, <code>Cargo.toml</code>, the shell script); %d of those logic lines are the seven identical '
            'dev-profile blocks. Long doc-comments are elided behind an ellipsis marker, test code is tabulated rather than '
            'shown, the unchanged middle of a long item is replaced by a marker line, and the markdown docs (radio-lib '
            'README) are not shown. The local node and footprint-tool changes (+%d / &#x2212;%d) are carded too but are not '
            'in these counts.</p></div>' % (segs, legend, total, 7 * 22, _LOCAL_ADD, _LOCAL_DEL))


def kib(n):
    return "%.1f KiB" % (n / 1024.0)


def _delta(d):
    cls = "grow" if d > 0 else ("shrink" if d < 0 else "flat")
    change = ("%+d B" % d) if abs(d) < 512 else ("%+.1f KiB" % (d / 1024.0))
    return cls, (change if d else "0")


def footprint_html():
    b, a = FPB["before"], FPB["after"]
    rows = [("Binary size (flash, estimated node)", b["estimate"]["flash"], a["estimate"]["flash"]),
            ("&#xA0;&#xA0;of which the blockchain probe", b["blockchain"]["flash"], a["blockchain"]["flash"]),
            ("RAM without stack (static, estimated node)", b["estimate"]["ram_other"], a["estimate"]["ram_other"]),
            ("Stack: Core 1 reservation (blockchain task)", b["estimate"]["stack_reserved"], a["estimate"]["stack_reserved"]),
            ("Stack: blockchain worst-case peak", b["estimate"]["stack_peak"], a["estimate"]["stack_peak"])]
    for entry in ENTRIES:
        rows.append(("Stack peak: <code>%s</code>" % entry, b["blockchain"]["stack"][entry], a["blockchain"]["stack"][entry]))
    out = []
    for label, x, y in rows:
        cls, change = _delta(y - x)
        out.append('<tr><td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num %s">%s</td></tr>'
                   % (label, kib(x), kib(y), cls, change))
    return "".join(out)


def footprint_schemes_html():
    rows = [("Binary size (flash, estimated node)", lambda f: f["estimate"]["flash"]),
            ("&#xA0;&#xA0;of which the blockchain probe", lambda f: f["blockchain"]["flash"]),
            ("RAM without stack (static, estimated node)", lambda f: f["estimate"]["ram_other"]),
            ("&#xA0;&#xA0;of which blockchain <code>SLOT</code> at the profile", lambda f: f["blockchain"]["ram"]),
            ("Stack: Core 1 reservation", lambda f: f["estimate"]["stack_reserved"]),
            ("Stack: blockchain worst-case peak", lambda f: f["estimate"]["stack_peak"])]
    rows += [("Stack peak: <code>%s</code>" % e, (lambda e: lambda f: f["blockchain"]["stack"][e])(e)) for e in ENTRIES]
    out = []
    for label, fn in rows:
        out.append('<tr><td>%s</td>%s</tr>' % (label, "".join('<td class="num">%s</td>' % kib(fn(FP[s])) for s in SCHEMES)))
    out.append('<tr><td><code>MAX_NODES</code> profile</td>%s</tr>' % "".join(
        '<td class="num">%d</td>' % PROFILE_NODES[s] for s in SCHEMES))
    out.append('<tr><td>264&#xA0;KB budget: total / margin</td>%s</tr>' % "".join(
        '<td class="num">%s / <span class="ok">%s&#xA0;B</span></td>' % (kib(FP[s]["budget"]["total"]), nb(FP[s]["budget"]["margin"]))
        for s in SCHEMES))
    return "".join(out)


def rulings_html():
    return "".join('<section class="ruling"><header><span class="rid">%s</span><h3>%s</h3></header><p>%s</p></section>'
                   % (r, t, b) for r, t, b in RULINGS)


def findings_html():
    return "".join(
        '<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4>'
        '<span class="state %s">%s</span></header><div class="fw">%s</div>'
        '<p class="res"><span class="lab">Resolution</span>%s</p></article>'
        % (sev, esc(fid) if "&" not in fid else fid, title, state.split()[0], esc(state), what, res)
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


def _local_totals():
    a = d = 0
    for (repo, rel) in LOCAL_BASE:
        for k, _ in local_rows(repo, rel):
            a += k == "add"
            d += k == "del"
    return a, d


_LOCAL_ADD, _LOCAL_DEL = _local_totals()

EXTRA_CSS = """
table.fp{max-width:820px}
td.num,th.num{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
td.grow{color:var(--warn);font-weight:600}td.shrink{color:var(--ok);font-weight:600}td.flat{color:var(--muted)}
.seg.md{background:var(--warn)}.lg i.md{background:var(--warn)}
aside .side-h{overflow-wrap:anywhere}
.state.dismissed{color:var(--muted)}.state.noticed{color:var(--accent)}.state.fixed{color:var(--ok)}
.fw{margin:0 0 8px}.fw .notes{margin-top:0}
table.sites td.ok,.ok{color:var(--ok)}table.sites td.no,.no{color:var(--risk)}
table.sites th.lbl{font-family:var(--ui);color:var(--ink);font-weight:500;white-space:normal}
table.sizes td.num{font-weight:600}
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
.bytes-h{font-size:.84rem;font-weight:600;margin:16px 0 4px}
.buds{min-width:700px;display:flex;flex-direction:column;gap:10px}
.bud{display:grid;grid-template-columns:120px 1fr 130px;gap:10px;align-items:center;font-size:.8rem}
.bud .sbl b{display:block;font-family:var(--mono)}.bud .sbl small{color:var(--muted)}
.budt{position:relative;height:26px;display:flex;gap:2px;background:var(--surface);border-radius:3px}
.budt i{display:block;height:100%;cursor:help}
.budt i:first-child{border-radius:3px 0 0 3px}
.b-slot{background:var(--accent)}.b-core{background:var(--warn)}.b-node{background:var(--muted)}
.b-est{background:repeating-linear-gradient(45deg,var(--border) 0 4px,var(--surface2) 4px 8px);border:1px solid var(--border)}
.budt i.lim{position:absolute;top:-4px;bottom:-4px;width:0;border-left:2px dashed var(--risk);background:none}
.strip-legend i.b-slot{background:var(--accent)}.strip-legend i.b-core{background:var(--warn)}
.strip-legend i.b-node{background:var(--muted)}
.strip-legend i.b-est{background:repeating-linear-gradient(45deg,var(--border) 0 3px,var(--surface2) 3px 6px)}
.strip-legend i.b-lim{background:none;border:none;border-left:2px dashed var(--risk);border-radius:0}
.sbn{font-family:var(--mono);font-size:.76rem;color:var(--muted);white-space:nowrap}
table.budtab td.num,table.stk td{white-space:nowrap}
.regs{min-width:720px;display:flex;flex-direction:column;gap:8px}
.regrow{display:grid;grid-template-columns:120px 1fr;gap:10px;align-items:center;font-size:.78rem}
.regrow .sbl b{display:block;font-family:var(--mono)}.regrow .sbl small{color:var(--muted)}
.regbar{display:flex;gap:2px;width:100%}
.rf{display:block;border:1px solid var(--border);border-radius:3px;padding:4px 5px;font-size:.72rem;text-align:center;
  overflow:hidden;white-space:nowrap;text-overflow:ellipsis;cursor:help}
.rf small{display:block;font-family:var(--mono);color:var(--muted);font-size:.68rem}
.rf.fx{background:var(--surface2)}.rf.pk{background:var(--accent-soft);border-color:var(--accent)}
.rf.pop{background:var(--add-bg);border-color:var(--add-edge)}.rf.sg{background:var(--del-bg);border-color:var(--del-edge)}
.mb{display:inline-block;width:110px;height:9px;background:var(--surface2);border-radius:2px;vertical-align:middle;margin-right:8px}
.mb i{display:block;height:100%;background:var(--accent);border-radius:2px}
.mb i.c1{background:var(--warn)}
.mbn{font-family:var(--mono);font-size:.8rem;font-variant-numeric:tabular-nums}
tr.core1 th,tr.core1 td{border-top:2px solid var(--border)}
"""

BODY = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.17 review</title>
__CSS__
</head>
<body>
<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">Story 6.17 &#xB7; BLS on the chain &#x2014; derived wire layouts, the signature-scheme chain parameter,
      BLS RP2040 profiles, a three-scheme test matrix</p>
    <h1>The chain stack builds, runs and tests under <code>schnorr</code>, <code>bls-min-sig</code> and
      <code>bls-min-pk</code>, with every layout derived from one size source</h1>
    <p class="prose"><b>Layouts:</b> chain-types computes every signature- and key-sized field and every offset after one
      from the crypto crate&#x2019;s <code>SIGNATURE_SIZE</code> / <code>PUBLIC_KEY_SIZE</code> (64/32, 48/96, 96/48): the
      header is 122 / 106 / 154&#xA0;B, a registration 189 / 221 / 269&#xA0;B. Its BLS <code>compile_error!</code> is gone, and
      so is a latent bug that read a UTXO output&#x2019;s amount at a Schnorr-only offset. <b>Naming the scheme:</b> the chain
      configuration gains ID 33 <code>signature_scheme</code> (0 / 1 / 2, default 0), checked by <i>equality</i> against
      <code>BuildLimits::signature_scheme</code>; a BLS build refuses a chain that never named its scheme, and a BLS encoder
      writes ID 33 itself. <b>AC0, first:</b> BLS aggregation stops re-validating contributions that
      <code>MultiSignature</code> already validated &#x2014; 40 signers on the RP2040 drop from 31.4 to 5.85&#xA0;s (min-sig)
      and from 39.6 to 20.0&#xA0;s (min-pk). <b>Profiles:</b> the node forwards the scheme; Core 1 is 32 / 49 / 70&#xA0;KiB;
      the BLS variants fit 356 and 291 nodes in 264&#xA0;KB, which <code>footprint.py --scheme</code> now computes.
      <b>Tests:</b> every crate&#x2019;s suite passes under all three schemes, with the curve crates optimized in debug runs.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the two figures under <a href="#essence">What this story is</a>; then
      the load-bearing cards &#x2014; <a href="#bls-aggregate">the BLS aggregation shortcut</a> and
      <a href="#cr-invariant">the invariant it relies on</a>, <a href="#tx-consts">the transaction size formulas</a>,
      <a href="#tx-utxo">the UTXO amount offset</a>, <a href="#cfg-check">check 19</a> with
      <a href="#cfg-lists">the two lists</a>, <a href="#enc-encode">the encoder&#x2019;s implicit ID 33</a>,
      <a href="#bc-sig">the signature preimages</a>; then <a href="#node-core1">Core 1</a> and
      <a href="#tools-fp">the budget tool</a>. The seven dev-profile cards are the same block; skim one. The scrutiny boxes
      sit on the load-bearing ones.</div>
    <p class="prose dim" style="margin-top:14px">Branches <code>story-6-17-bls-on-chain</code> against <code>origin/main</code>
      (the Story 6.16 merge commits), including the code-review patches: __BRANCHES__. <b>Local, uncommitted:</b>
      <code>moonblokz-node</code> (the repository has no commits yet) and <code>tools/footprint</code> (workspace root, outside
      any repository), diffed against their pre-story copies. The knowledge-base changes are documentation, not shown as
      diffs: moonblokz-info #76 (ratification of DEC-251..255, configuration ID 33, every size per scheme) and #77 (built
      status, stacked on #76).</p>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose"><b>Schnorr, before &#x2192; after</b>, measured by <code>tools/footprint/footprint.py --base</code> with
      crypto-lib, chain-types, configuration, storage, vote and blockchain at <code>origin/main</code>
      (<code>story-6-17-review.base.footprint.json</code>): the <code>moonblokz-node</code> release firmware plus the
      blockchain&#x2019;s flash and static RAM from the footprint probe (the node does not instantiate the blockchain yet, so
      these are estimates); stack is the Core 1 reservation and the probe&#x2019;s worst-case path per API entry point.
      Schnorr is unchanged except flash: the blockchain probe __BCFLASH__ (+44&#xA0;B against the 6.16 page&#x2019;s measurement of the
      same base code) and the node image __NODEFLASH__. The node&#x2019;s own sources are identical on both sides (copied, no
      commits), and the 6.16 page measured the identical 29&#xA0;472 &#x2192; 29&#xA0;416&#xA0;B against its own, different
      base, which points to how the base side is built rather than to this story.</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Schnorr</th><th class="num">Before</th><th class="num">After</th><th class="num">Change</th></tr></thead>
      <tbody>__FOOTPRINT__</tbody></table></div>
    <p class="prose" style="margin-top:16px"><b>Per scheme, after only</b> (<code>footprint.py --scheme S</code>,
      <code>story-6-17-review.footprint.json</code>): BLS has no &#x201C;before&#x201D; &#x2014; chain-types refused it until
      this story, so there was nothing to build. Each column is that scheme&#x2019;s profile (<code>MAX_NODES</code> 1000 /
      356 / 291, <code>SNAKE_CHAIN_LENGTH_MAX</code> 500, <code>MAX_BLOCKS</code> 600, 40, 256). RAM without stack falls as the
      node cap falls (the blockchain&#x2019;s <code>SLOT</code>); the Core 1 reservation, outside that row, grows.</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Metric</th><th class="num">schnorr</th><th class="num">bls-min-sig</th><th class="num">bls-min-pk</th></tr></thead>
      <tbody>__FPSCHEMES__</tbody></table></div>
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <p class="prose">One build-time choice fixes two sizes, and everything else follows from them: the wire layouts, the
      code the chain must name, the stack the node reserves and the node count that fits. Hover a box or a bar segment for
      where it lives and the exact bytes.</p>
    __DIAGRAMS_TOP__
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">Five story decisions ratified by the Project Lead on 2026-11-16 during create-story 6.16 (story labels
      D9&#x2013;D13, register DEC-251..255), plus AC0 added on 2026-11-17 and the per-scheme Core 1. The two code-review
      decisions are in the findings below.</p>
    __RULINGS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">Three new public items; the rest is the same API with scheme-sized arrays and per-scheme values.</p>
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
    <p class="prose">One BMAD <code>code-review</code> pass, 2026-11-17, three layers &#x2014; Blind Hunter, Edge Case Hunter,
      Acceptance Auditor &#x2014; over the whole multi-repo diff and the local files. Two decisions (both resolved (a) by the
      Project Lead), nine patches (all applied, grouped below), none deferred, twenty-two dismissed. Pre-existing items the
      story flagged and one observation from building this page close the list.</p>
    __FINDINGS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <p class="prose">Mechanism details next to the code they explain: the AC0 measurement, a registration&#x2019;s layout per
      scheme, the UTXO amount bug, the stack per root, where a foreign chain is refused, and the fixtures that follow the
      scheme.</p>
    __DIAGRAMS_LOW__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the changed item as a diff against <code>origin/main</code> (or, for the local files,
      against their pre-story copies). Lines carrying a <span style="color:var(--accent)">&#x25CF;</span> have a hover note;
      an italic <span style="color:var(--faint)">&#x22EF;</span> line marks elided doc-comments, an unchanged stretch, or
      where a segment comes from. Not carded: test modules (listed under Tests), <code>src/tests.rs</code> and markdown.
      The generator fails if a changed production line &#x2014; Rust, <code>Cargo.toml</code> or shell &#x2014; is on no card;
      vote&#x2019;s and mempool&#x2019;s <code>lib.rs</code>, chain-types&#x2019; <code>chain_config.rs</code> and blockchain&#x2019;s
      <code>intake.rs</code>, <code>snake_chain.rs</code> and <code>staged_validation.rs</code> change only in tests.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">New and renamed tests below; every other change is a size-generic fixture. Counts per scheme: blockchain
      430 &#x2192; 431, chain-types 87 &#x2192; 88 (+ 9 doctests), configuration 67 &#x2192; 68 (+ 1 doctest), encoder 24
      &#x2192; 25, crypto-lib 39 / 37 / 40 (+2 tests, cfg-gated per scheme), vote 58 and mempool 33 unchanged, radio-lib 65 + 16
      (one test renamed).</p>
    <div class="scroll"><table>
      <thead><tr><th>Test</th><th>File</th><th>Covers</th><th>What it asserts</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
    <p class="prose" style="margin-top:14px"><b>Changed tests and the matrix:</b></p>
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

  <footer>Generated by <code>story-6-17-review.gen.py</code> from git objects only for the eight repositories
    (<code>git show</code> of each base and the story branches) and from disk for the two local places, diffed against their
    pre-story copies; the footprint comes from <code>story-6-17-review.footprint.json</code> and
    <code>story-6-17-review.base.footprint.json</code>, the AC0 numbers from <code>6-17-ac0/</code>. Re-run it after any
    change to the branches: the code comes from the source, the prose does not.</footer>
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
        if not extra["what"]:
            extra["what"] = "Doc and comment lines the cards above do not show."
        CARDS.append(extra)
        section = next((s for s in FILE_SECTIONS if (s[0], s[1]) == (extra["repo"], extra["file"])), None)
        assert section, "no file section for %s %s" % (extra["repo"], extra["file"])
        section[3].append(extra["id"])
    # Every changed production file has a section (all its code lines are on cards: leftover_doc_cards checks).
    for (repo, rel) in LEFTOVER_DOCS:
        assert any((s[0], s[1]) == (repo, rel) for s in FILE_SECTIONS), (repo, rel)
    for s in FILE_SECTIONS:
        assert s[3], "empty file section %s" % s[1]
    ids = [c["id"] for c in CARDS]
    assert len(ids) == len(set(ids)), "duplicate card id"
    carded = [i for _, _, _, s in FILE_SECTIONS for i in s]
    assert sorted(carded) == sorted(ids), "every card is placed exactly once"
    cards = {c["id"]: card(c) for c in CARDS}
    short = lambda repo, ref: git(repo, "rev-parse", "--short", ref).strip()
    b, a = FPB["before"], FPB["after"]
    for k in ("ram_other", "stack_reserved", "stack_peak"):
        assert b["estimate"][k] == a["estimate"][k], k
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
        ("__FPSCHEMES__", footprint_schemes_html()),
        ("__BCFLASH__", signed(a["blockchain"]["flash"] - b["blockchain"]["flash"])),
        ("__NODEFLASH__", signed(a["node"]["flash"] - b["node"]["flash"])),
        ("__DIAGRAMS_TOP__", diagrams_html(DIAGRAMS_TOP)),
        ("__DIAGRAMS_LOW__", diagrams_html(DIAGRAMS_LOW)),
        ("__RULINGS__", rulings_html()),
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
    leftover = re.findall(r"__[A-Z_]+__", page)
    assert not leftover, leftover
    non_ascii = sorted({hex(ord(c)) for c in page if ord(c) > 127})
    if non_ascii:
        raise SystemExit("non-ASCII glyphs in output: %s" % non_ascii)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("wrote %s (%.1f KB, pure ASCII, %d cards, %d leftover files checked)"
          % (OUT, os.path.getsize(OUT) / 1024, len(CARDS), len(LEFTOVER_DOCS)))


if __name__ == "__main__":
    build()
