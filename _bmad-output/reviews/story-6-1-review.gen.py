#!/usr/bin/env python3
"""Story 6.1 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's merge base, with hover tooltips, orientation diagrams, an AC/test
traceability table and a reviewer checklist. Output is a pure-ASCII local file;
it is never uploaded.

Both sides of every file are read with `git show <ref>:<path>`, never from the
working tree (other work may be in progress there).

    python3 story-6-1-review.gen.py   ->   story-6-1-review.html
"""
import difflib
import json
import html
import os
import subprocess

REPO = __file__.rsplit("/", 1)[0] + "/moonblokz-blockchain"
HEAD = "origin/story-6-1-branch-value"
BASE = subprocess.run(["git", "merge-base", "origin/main", HEAD], cwd=REPO,
                      capture_output=True, text=True, check=True).stdout.strip()
OUT = __file__.rsplit("/", 1)[0] + "/story-6-1-review.html"
FOOTPRINT_JSON = __file__.rsplit("/", 1)[0] + "/story-6-1-review.footprint.json"

# ---------------------------------------------------------------------------
# Source access (git objects only)
# ---------------------------------------------------------------------------

_cache = {}


def lines_at(ref, path):
    key = (ref, path)
    if key not in _cache:
        out = subprocess.run(["git", "show", "%s:%s" % (ref, path)], cwd=REPO,
                             capture_output=True, text=True, check=True).stdout
        _cache[key] = out.split("\n")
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

def classify(old, new, ws=False):
    """[(kind, text)] with kind in ctx / add / del, in git-diff order.

    `ws=True` compares whitespace-insensitively (`git diff -w`): used only for
    code that moved to a new function and lost indentation. Equal lines are
    shown with the new side's text.
    """
    norm = (lambda s: " ".join(s.split())) if ws else (lambda s: s)
    rows = []
    sm = difflib.SequenceMatcher(None, [norm(x) for x in old], [norm(x) for x in new], autojunk=False)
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


def collapse_del_runs(rows, threshold, label):
    """Collapse runs of >= `threshold` consecutive deletions into one marker.

    Used only where the deleted lines are not gone but *moved* to a card that
    diffs them against their new home: the reviewer needs to see that they
    left, not to read them twice.
    """
    out, run = [], []

    def flush():
        if not run:
            return
        if len(run) >= threshold:
            out.append(("el", label % len(run)))
        else:
            out.extend(run)
        run.clear()

    for kind, text in rows:
        if kind == "del":
            run.append((kind, text))
            continue
        flush()
        out.append((kind, text))
    flush()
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


def seg_rows(path, seg, keep_docs):
    first, new_body = grab(lines_at(HEAD, path), seg["new"])
    old_body = grab(lines_at(BASE, path), seg["old"])[1] if seg.get("old") else []
    rows = elide_docs(classify(old_body, new_body, seg.get("ws", False)), keep_docs)
    if seg.get("collapse_del"):
        rows = collapse_del_runs(rows, seg["collapse_del"], seg["collapse_label"])
    if seg.get("pre"):
        rows = [("el", seg["pre"])] + rows
    if seg.get("post"):
        rows = rows + [("el", seg["post"])]
    return first, rows


def card(c):
    path = c["file"]
    segs = c.get("segs") or [{k: c[k] for k in ("new", "old", "ws", "pre", "post", "collapse_del",
                                                  "collapse_label") if k in c}]
    rows, first = [], None
    for n, seg in enumerate(segs):
        f, r = seg_rows(path, seg, c.get("keep_docs", False))
        first = f if first is None else first
        rows += r
    tags = "".join('<span class="tag %s">%s</span>' % (k, esc(v)) for k, v in c.get("tags", []))
    notes = ""
    if c.get("notes"):
        notes = '<ul class="notes">%s</ul>' % "".join("<li>%s</li>" % n for n in c["notes"])
    scrutiny = ""
    if c.get("scrutiny"):
        level, text = c["scrutiny"]
        glyph = {"warn": "&#x25B2;", "risk": "&#x26A0;", "info": "i"}[level]
        scrutiny = ('<p class="scrutiny %s"><span class="glyph">%s</span>'
                    '<span><b>Verify:</b> %s</span></p>' % (level, glyph, text))
    caption = "moonblokz-blockchain/%s:%d" % (path, first)
    if c.get("ws"):
        caption += "  (whitespace-insensitive: the code moved and lost indentation)"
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



CSS = '<style>\n:root{\n  --bg:#eaeef4;--surface:#ffffff;--surface2:#f4f6fa;--ink:#1a2130;--muted:#5b6676;\n  --border:#d9dfe9;--accent:#4a5fd6;--accent-soft:#e7eafb;--faint:#9aa5b5;\n  --add-bg:#e4f5ea;--add-edge:#1f9350;--add-ink:#137a40;\n  --del-bg:#fdeaea;--del-edge:#d64545;--del-ink:#b33636;\n  --warn:#b7791f;--risk:#c23b3b;--ok:#1f9350;\n  --ui:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;\n  --mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;\n}\n@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){\n  --bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;\n  --border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;--faint:#6b7889;\n  --add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;\n  --del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;\n  --warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;\n}}\n:root[data-theme="dark"]{\n  --bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;\n  --border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;--faint:#6b7889;\n  --add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;\n  --del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;\n  --warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;\n}\n*{box-sizing:border-box}\nbody{margin:0;background:var(--bg);color:var(--ink);font-family:var(--ui);line-height:1.55;font-size:15px}\nh1,h2,h3,h4{margin:0;text-wrap:balance}\nh1{font-size:1.75rem;letter-spacing:-.02em}\nh2{font-size:1.2rem}h3{font-size:1.02rem}h4{font-size:.98rem}\np{margin:0 0 10px}\na{color:var(--accent)}\ncode{font-family:var(--mono);font-size:.87em}\n.mono{font-family:var(--mono);font-size:.84rem}\n.dim{color:var(--muted)}\n.layout{display:grid;grid-template-columns:250px minmax(0,1fr);gap:28px;\n  max-width:1360px;margin:0 auto;padding-inline:20px;padding-block:0 80px}\naside{position:sticky;top:env(safe-area-inset-top,0px);align-self:start;max-height:100vh;overflow-y:auto;\n  padding-block:22px;font-size:.84rem}\naside .side-h{font-size:.7rem;letter-spacing:.1em;text-transform:uppercase;color:var(--faint);\n  margin:16px 0 6px;font-weight:600}\naside ul{list-style:none;margin:0;padding:0;border-left:1px solid var(--border)}\naside li{margin:0}\naside a{display:block;padding:3px 10px;color:var(--muted);text-decoration:none;border-left:2px solid transparent;margin-left:-1px;overflow-wrap:anywhere}\naside a:hover{color:var(--ink)}\naside a.active{color:var(--accent);border-left-color:var(--accent);background:var(--accent-soft)}\nmain{min-width:0;padding-block:22px}\nsection.b{margin-top:38px}\nsection.b>h2{padding-bottom:6px;border-bottom:2px solid var(--accent);display:inline-block;margin-bottom:12px}\n.prose{max-width:74ch}\n.stats{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0 6px}\n.stat{background:var(--surface);border:1px solid var(--border);border-radius:5px;padding:8px 12px;min-width:120px;max-width:260px}\n.stat .k{display:block;font-size:.68rem;letter-spacing:.09em;text-transform:uppercase;color:var(--faint)}\n.stat .v{display:block;font-family:var(--mono);font-size:1.02rem;font-weight:600;font-variant-numeric:tabular-nums}\n.stat .n{display:block;font-size:.75rem;color:var(--muted)}\n.budget{margin-top:14px;max-width:74ch}\n.budget .bar{display:flex;height:12px;border-radius:3px;overflow:hidden;border:1px solid var(--border)}\n.seg.add{background:var(--add-edge)}.seg.doc{background:var(--accent)}\n.seg.test{background:var(--muted)}.seg.misc{background:var(--border)}\n.legend{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:7px;font-size:.78rem;color:var(--muted)}\n.lg i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px}\n.lg i.add{background:var(--add-edge)}.lg i.doc{background:var(--accent)}\n.lg i.test{background:var(--muted)}.lg i.misc{background:var(--border)}\n.budget .note{font-size:.8rem;color:var(--muted);margin-top:7px}\n.callout{background:var(--accent-soft);border:1px solid var(--border);border-left:3px solid var(--accent);\n  border-radius:4px;padding:10px 14px;margin-top:14px;max-width:74ch;font-size:.9rem}\ntable{border-collapse:collapse;width:100%;font-size:.88rem;margin-top:10px}\n.scroll{overflow-x:auto}\n#acs table,#tests table{min-width:1020px}\n#acs td:nth-child(2){min-width:230px}\n#acs td:last-child code,#tests td:first-child,#api td:first-child code{overflow-wrap:anywhere}\nth,td{text-align:left;vertical-align:top;padding:8px 11px;border-bottom:1px solid var(--border)}\nthead th{position:sticky;top:0;background:var(--bg);font-size:.7rem;letter-spacing:.09em;\n  text-transform:uppercase;color:var(--muted);z-index:2}\ntbody th{font-family:var(--mono);color:var(--accent);white-space:nowrap}\n.pill{white-space:nowrap;font-family:var(--mono);font-size:.72rem;border-radius:999px;padding:1px 8px;border:1px solid var(--border);color:var(--muted)}\n.pill.added{color:var(--ok);border-color:var(--add-edge)}\n.pill.modified{color:var(--warn);border-color:var(--warn)}\n.ruling{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--warn);\n  border-radius:4px;padding:12px 16px;margin-top:12px;max-width:80ch}\n.ruling header{display:flex;gap:9px;align-items:baseline;margin-bottom:5px;flex-wrap:wrap}\n.rid{font-family:var(--mono);font-size:.74rem;font-weight:700;color:var(--warn)}\n.ruling p{margin:0}\n.finding{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--muted);\n  border-radius:4px;padding:12px 16px;margin-top:12px;max-width:80ch}\n.finding.risk{border-left-color:var(--risk)}.finding.warn{border-left-color:var(--warn)}\n.finding.info{border-left-color:var(--accent)}\n.finding header{display:flex;gap:9px;align-items:baseline;flex-wrap:wrap;margin-bottom:6px}\n.fid{font-family:var(--mono);font-size:.74rem;font-weight:700;color:var(--muted)}\n.state{margin-left:auto;font-family:var(--mono);font-size:.72rem;border:1px solid var(--border);\n  border-radius:999px;padding:1px 9px;color:var(--ok)}\n.state.deferred{color:var(--warn)}.state.decided{color:var(--accent)}\n.res{margin-bottom:0}\n.lab{display:inline-block;font-size:.68rem;letter-spacing:.09em;text-transform:uppercase;color:var(--faint);\n  font-weight:600;margin-right:8px}\n.filesec{margin-top:34px}\n.fh{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:baseline;border-bottom:1px solid var(--border);\n  padding-bottom:7px;margin-bottom:6px}\n.fh h3{font-family:var(--mono)}\n.fh p{margin:0;color:var(--muted);font-size:.85rem;flex-basis:100%}\n.badge{font-family:var(--mono);font-size:.74rem;color:var(--muted);border:1px solid var(--border);\n  border-radius:999px;padding:1px 9px}\n.card{background:var(--surface);border:1px solid var(--border);border-radius:5px;margin-top:16px;overflow:hidden;\n  box-shadow:0 1px 2px rgba(0,0,0,.04)}\n.card>header{padding:12px 16px 0}\n.kicker{font-size:.68rem;letter-spacing:.1em;text-transform:uppercase;color:var(--faint);margin:0 0 2px;font-weight:600}\n.card h4{font-family:var(--mono);font-weight:600}\n.tags{display:flex;gap:6px;margin-top:7px;flex-wrap:wrap}\n.tag{font-family:var(--mono);font-size:.7rem;border-radius:3px;padding:1px 7px;border:1px solid var(--border);color:var(--muted)}\n.tag.add{color:var(--ok);border-color:var(--add-edge)}\n.tag.mod{color:var(--warn);border-color:var(--warn)}\n.tag.fr{color:var(--accent);border-color:var(--accent)}\n.expl{padding:10px 16px 12px;max-width:82ch}\n.expl p{margin:0 0 7px}\n.notes{margin:6px 0 0;padding-left:18px;font-size:.88rem;color:var(--muted)}\n.notes li{margin-bottom:4px}\n.scrutiny{display:flex;gap:9px;align-items:flex-start;margin-top:10px;padding:8px 11px;border-radius:4px;\n  font-size:.87rem;background:var(--surface2);border:1px solid var(--border)}\n.scrutiny .glyph{font-weight:700}\n.scrutiny.warn{border-color:var(--warn)}.scrutiny.warn .glyph{color:var(--warn)}\n.scrutiny.risk{border-color:var(--risk)}.scrutiny.risk .glyph{color:var(--risk)}\n.scrutiny.info{border-color:var(--accent)}.scrutiny.info .glyph{color:var(--accent)}\n.codewrap{border-top:1px solid var(--border);background:var(--surface2)}\n.cap{font-family:var(--mono);font-size:.74rem;color:var(--muted);padding:6px 16px;border-bottom:1px solid var(--border)}\n.code{overflow-x:auto;padding:8px 0;background:var(--surface)}\n.cl{font-family:var(--mono);font-size:12.5px;line-height:1.62;white-space:pre;\n  padding:0 16px 0 34px;position:relative;border-left:3px solid transparent}\n.cl::before{position:absolute;left:12px;color:var(--faint)}\n.cl.ctx::before{content:" "}\n.cl.add{background:var(--add-bg);border-left-color:var(--add-edge)}\n.cl.add::before{content:"+";color:var(--add-ink);font-weight:700}\n.cl.del{background:var(--del-bg);border-left-color:var(--del-edge)}\n.cl.del::before{content:"\\2212";color:var(--del-ink);font-weight:700}\n.cl.el{color:var(--faint);font-style:italic}\n.cl.el::before{content:"\\22EF"}\n.cl[data-tip]{cursor:help}\n.cl[data-tip]::after{content:"\\25CF";position:absolute;right:12px;color:var(--accent);font-size:8px;opacity:.6}\n.dia{margin:16px 0 0;background:var(--surface);border:1px solid var(--border);border-radius:5px;padding:14px 16px}\n.dia-h{font-size:.92rem;font-weight:600;margin-bottom:8px}\n.dia-c{font-size:.82rem;color:var(--muted);margin-top:8px;max-width:90ch}\n.mermaid{margin:0;overflow-x:auto;font-family:var(--mono);font-size:.78rem;color:var(--muted)}\n.dia-svg{overflow-x:auto;text-align:center}\n.dia-svg svg{max-width:100%;height:auto}\n#tip{position:fixed;z-index:60;max-width:340px;background:var(--surface);color:var(--ink);\n  border:1px solid var(--border);border-radius:4px;padding:7px 10px;font-size:.82rem;\n  box-shadow:0 6px 18px rgba(0,0,0,.18);pointer-events:none;display:none;line-height:1.45}\nol.checklist{list-style:none;padding:0;margin:0;max-width:80ch}\nol.checklist li{margin-bottom:8px}\nol.checklist label{display:flex;gap:10px;align-items:flex-start;cursor:pointer}\nol.checklist input{margin-top:5px}\nol.checklist .done{text-decoration:line-through;color:var(--muted)}\nfooter{margin-top:52px;padding-top:16px;border-top:1px solid var(--border);color:var(--muted);\n  font-size:.82rem;max-width:74ch}\n@media (max-width:900px){\n  .layout{grid-template-columns:1fr;padding-inline:16px}\n  aside{position:static;max-height:none;border-bottom:1px solid var(--border)}\n}\n@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}\n</style>'

SCRIPTS = '<script type="module">\nimport mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";\nconst root = document.documentElement;\nconst v = n => getComputedStyle(root).getPropertyValue(n).trim();\nlet gen = 0;\nfunction renderDiagrams(){\n  const my = ++gen;\n  mermaid.initialize({startOnLoad:false, theme:"base", securityLevel:"loose",\n    flowchart:{htmlLabels:true, useMaxWidth:true},\n    themeVariables:{\n      background:v("--surface"), mainBkg:v("--surface2"), primaryColor:v("--surface2"),\n      primaryTextColor:v("--ink"), primaryBorderColor:v("--border"), nodeBorder:v("--border"),\n      lineColor:v("--muted"), textColor:v("--ink"), edgeLabelBackground:v("--surface"),\n      fontFamily:"ui-monospace, SF Mono, Menlo, Consolas, monospace", fontSize:"13px"\n    },\n    themeCSS:".arrowheadPath{fill:"+v("--muted")+";stroke:"+v("--muted")+"} .edgeLabel{color:"+v("--ink")+"}"\n  });\n  document.querySelectorAll("pre.mermaid").forEach(async (pre, i) => {\n    const src = pre.dataset.src || pre.textContent;\n    pre.dataset.src = src;\n    const holder = pre.nextElementSibling && pre.nextElementSibling.classList.contains("dia-svg")\n      ? pre.nextElementSibling\n      : pre.insertAdjacentElement("afterend", Object.assign(document.createElement("div"), {className:"dia-svg"}));\n    try {\n      const {svg} = await mermaid.render("m"+i+"-"+my, src);\n      if (my !== gen) return;\n      holder.innerHTML = svg;\n      pre.style.display = "none";\n    } catch (e) {\n      holder.innerHTML = "";\n      pre.style.display = "";   /* leave the source visible rather than an empty box */\n    }\n  });\n}\nrenderDiagrams();\nmatchMedia("(prefers-color-scheme:dark)").addEventListener("change", renderDiagrams);\nnew MutationObserver(renderDiagrams).observe(root, {attributes:true, attributeFilter:["data-theme"]});\n</script>\n<script>\n/* scrollspy */\nconst links = [...document.querySelectorAll("aside a")];\nconst byId = new Map(links.map(a => [a.getAttribute("href").slice(1), a]));\nconst spy = new IntersectionObserver(es => {\n  es.forEach(e => {\n    const a = byId.get(e.target.id);\n    if (!a) return;\n    if (e.isIntersecting) { links.forEach(x => x.classList.remove("active")); a.classList.add("active"); }\n  });\n}, {rootMargin:"-10% 0px -75% 0px"});\ndocument.querySelectorAll("section[id], article.card[id]").forEach(s => spy.observe(s));\n\n/* tooltip */\nconst tip = document.getElementById("tip");\ndocument.addEventListener("mouseover", e => {\n  const el = e.target.closest("[data-tip]");\n  if (!el) return;\n  tip.textContent = el.getAttribute("data-tip");\n  tip.style.display = "block";\n  const r = tip.getBoundingClientRect();\n  let x = e.clientX + 14, y = e.clientY + 16;\n  if (x + r.width > innerWidth - 12) x = innerWidth - r.width - 12;\n  if (y + r.height > innerHeight - 12) y = e.clientY - r.height - 12;\n  tip.style.left = x + "px"; tip.style.top = y + "px";\n});\ndocument.addEventListener("mouseout", e => {\n  if (e.target.closest("[data-tip]")) tip.style.display = "none";\n});\n\n/* checklist */\ndocument.querySelectorAll("ol.checklist input").forEach(cb => {\n  cb.addEventListener("change", () => cb.nextElementSibling.classList.toggle("done", cb.checked));\n});\n</script>\n'

# ---------------------------------------------------------------------------
# Story content
# ---------------------------------------------------------------------------

STATS = [
    ("story", "6.1", "FR21 branch value; Ready side-block Tier 2 (DEC-038)"),
    ("files", "4", "blockchain <code>src/</code>; <code>api.rs</code> carries 1325 of the additions"),
    ("lines", "+1478 / &#x2212;100", "802 of the additions are test code"),
    ("tests", "295 &#x2192; 309", "<code>cargo test --lib</code>; +13 in <code>api.rs</code>, +1 in <code>branch_value.rs</code>"),
    ("clippy", "0 &#x2192; 0", "<code>--all-targets</code>; fmt, release, dep-tree clean"),
    ("new unsafe", "0", "Miri <code>init_</code> 6, <code>chain_heads::</code> 25, <code>blocks::</code> 23, "
                        "<code>lifecycle::</code> 2, <code>branch_value::</code> 1"),
    ("public API", "unchanged", "only <code>pub(crate)</code> and private additions"),
    ("new state", "+8 B", "<code>Blockchain::active_branch_value</code>; no per-block field, no flag"),
]

BUDGET = [
    ("production logic", 431, "add"),
    ("doc-comments", 164, "doc"),
    ("test code", 802, "test"),
    ("comments / blank / attrs", 81, "misc"),
]

RULINGS = [
    ("D1 &#xB7; DEC-142", "<code>S_tail</code> exclusive; the tail advance subtracts the block that becomes the new <code>S_tail</code>",
     "The value of a branch is the sum of the header <code>consumed_votes</code> over <code>(S_tail, head]</code>. When the "
     "tail moves from <code>t0</code> to <code>t1</code> the sum loses <code>t1</code>; the released <code>t0</code> was never "
     "in it. The value is read in the window gate, before any mutation, so a failed read is a local failure. PRD FR21 (iii), "
     "FR19 (i), FR22 (c) amended."),
    ("D2 &#xB7; DEC-143", "Every block contributes its header <code>consumed_votes</code>; the approval arm moves to 6.7",
     "No payload-type special case: an evidence block contributes 0 through its FR27 header override until Story 6.7 adds "
     "the <code>supporter_vote_sum</code> accessor together with its validation. No chain-types change. Values rest on "
     "unvalidated header fields until E6-8 (6.2) and 6.7 (recorded risk)."),
    ("D3 &#xB7; DEC-144", "One <code>active_branch_value</code> field; side values in their entries",
     "The active head is not always a <code>chain_heads</code> tip: on reverse arrival event (i) moves its entry to the "
     "orphan and event (ii) merges it away. Side values are valid iff the head block is Connected. No mirror into the "
     "active head&#x2019;s entry. PRD FR19 (g) amended."),
    ("D4 &#xB7; DEC-145 / 149", "Tier 2 before the write; incremental side extension; the walk for the rest",
     "A Ready block whose parent is Connected or Active (not the head) is judged at Tier 2 before it is stored; a failure is "
     "<code>Rejected(InvalidEvidence)</code>, nothing stored. The extension of a Connected side head is "
     "<code>bv(parent) + v</code> with no read; a fork is valued by the FR21 (ii) walk from its parent. Reopened once: the "
     "first version gave up the incremental update for no benefit."),
    ("D5 &#xB7; DEC-146", "The FR3 forward walk seeds the active value",
     "The walk already reads every block; one window-tail helper is shared with the Ready-entry trim, so the two cannot "
     "disagree. No extra read and no failure mode after the promotion."),
    ("D6 &#xB7; DEC-147", "Side-block Tier 2 = UTXO structural completion",
     "Ancestor walk, <code>W</code> bound, referenced output exists, declared amount matches; no available-bit read "
     "(spentness on a side branch is Tier 3). A reference below <code>S_tail</code> within <code>W</code> is trusted "
     "pre-window history (DEC-129) &#x2014; 6.3 applies the same trust in the replay. Registration-key uniqueness moves to "
     "Tier 3. PRD FR9 / FR39 amended."),
    ("D7 &#xB7; DEC-148", "The driver scans every pending side head after each Ready admission",
     "No retry bookkeeping; only a transient local failure leaves a head pending (the D6 trust removed the permanent "
     "not-evaluable state)."),
    ("D8 &#xB7; DEC-149", "FR21 (v) in Ready = the retarget of a Tier 2 deletion",
     "FR5 runs only before any value exists. The driver values an entry its own deletion retargets onto a Connected block "
     "from the walk it already made. PRD FR21 (v) amended."),
    ("D9 &#xB7; DEC-150", "Siblings by the FR21 rank at the child level",
     "Value, then the larger block, the lowest creator, the lowest hash; replaces DEC-021&#x2019;s lowest hash. The "
     "comparator is built here; the admissibility predicate is 6.2&#x2019;s."),
    ("DEC-151 (review)", "An unreadable sibling stops the continuation",
     "A node-local read fault must not choose the active branch: the continuation stops as a local failure and retries at "
     "a later admission. Follow-up O-026: release a slot that fails its integrity check and re-fetch the block."),
]

DIAGRAMS = [
    ("d-ready", "A Ready receive_block after Story 6.1",
     """flowchart TD
  R["receive_block - Ready"] --&gt; T1["dedup, FR60, FR17, Tier 1"]
  T1 --&gt;|fails| RJ["Rejected - not stored"]
  T1 --&gt;|passes| P["parent?"]
  P --&gt;|"the active head"| HX["6.0: window gate reads the new tail value, then derive_block"]
  P --&gt;|"Connected or Active, not the head"| T2["tier2_check before the write - D4"]
  P --&gt;|"Stored or unknown"| W["durable write - Stored"]
  T2 --&gt;|evidence| RJ2["Rejected InvalidEvidence - nothing stored"]
  T2 --&gt;|"local"| W
  T2 --&gt;|passes| W2["durable write"]
  W2 --&gt; CJ["connect_judged_side_block"]
  CJ --&gt;|"extends a Connected head"| INC["Connected, value = parent value + v"]
  CJ --&gt;|fork| WK["Connected, value by the walk from the parent"]
  CJ --&gt;|"merged by an orphan"| IN["Connected, interior"]
  HX --&gt; PR["promote: active += v; advance: active and side values -= new tail"]
  PR --&gt; AD["admitted - AcceptedSilently"]
  W --&gt; AD
  INC --&gt; AD
  WK --&gt; AD
  IN --&gt; AD
  AD --&gt;|"after every Ready admission, whatever the parent"| FW["drive_forward_extension - Stored children of the active head by FR21 rank; retries earlier local failures"]
  FW --&gt;|"then, also always"| CS["connect_side_branches - pending side heads; retries earlier local failures"]
  CS --&gt; E["return AcceptedSilently"]""",
     "Three intake paths by parent: the 6.0 head extension (now carrying the value and the new tail&#x2019;s value), the new "
     "pre-store Tier 2 for a block whose parent already reaches the active chain, and the plain Stored admission. The two "
     "loops at the bottom do not depend on the admitted block: they run after every Ready admission, whatever its parent, "
     "and are the retry points of earlier local failures &#x2014; the continuation for Stored children of the active head, "
     "the driver for pending side heads. With nothing to do each costs one RAM scan of the block table or the head slots, "
     "with no read. On a Ready entry the driver also runs after the FR8 lock-time cleanups."),
    ("d-driver", "connect_side_branches: one round over the pending side heads",
     """flowchart TD
  S["slot with connected cache"] --&gt; PD["pending? head Stored, lowest Stored block not a child of the head"]
  PD --&gt;|no| N["next slot"]
  PD --&gt;|yes| WK["walk_side_branch - read each block once, Tier 2 on Stored ones, then the active part"]
  WK --&gt;|"read fails"| N
  WK --&gt;|"all pass"| C["mark Connected; value = active - sum_active + sum_branch"]
  WK --&gt;|"lowest failing block f"| D["mark the passed blocks below f Connected; delete f with descendants"]
  D --&gt; RT["retarget onto f's parent: value from the same walk - FR21 v"]
  RT --&gt; RS["table changed: rescan"]
  C --&gt; N""",
     "Bounded: every progressed round connects a head or deletes at least one block. A Stored child of the active head is "
     "never pending &#x2014; the 6.0 continuation owns it, and it only extends into Stored children."),
]

API_ROWS = [
    ("<code>branch_value::block_value</code>", "fn(&amp;BlockView) -&gt; u64", "added crate",
     "The FR21 per-block value: header <code>consumed_votes</code> (D2).", "branch_value.rs"),
    ("<code>branch_value::Rank</code>, <code>Rank::outranks</code>", "struct + fn(&amp;self, &amp;Rank) -&gt; bool", "added crate",
     "The FR21 order: value, size, creator, hash (D9).", "branch_value.rs"),
    ("<code>ChainHeadsTable::branch_value_of / set_branch_value</code>", "fn(&amp;self, u32) -&gt; Option&lt;u64&gt; / fn(&amp;mut self, u32, u64)",
     "added crate", "A side head&#x2019;s value by head index.", "chain_heads.rs"),
    ("<code>ChainHeadsTable::subtract_branch_value</code>", "fn(&amp;mut self, &amp;BlockTable, u64)", "added crate",
     "Event (iii) on every Connected head.", "chain_heads.rs"),
    ("<code>ChainHeadsTable::connected_head_at</code>", "fn(&amp;self, usize) -&gt; Option&lt;u32&gt;", "added crate",
     "The driver&#x2019;s candidates.", "chain_heads.rs"),
    ("<code>Blockchain::active_branch_value</code>", "u64 field", "added private", "The active branch&#x2019;s value (D3).", "api.rs"),
    ("<code>run_processing_pass</code>", "fn(&amp;mut self, u32) -&gt; Result&lt;u64, ProcessingError&gt;", "modified crate",
     "Returns the window value it summed (D5).", "api.rs"),
    ("<code>promote_candidate_active</code>", "fn(&amp;mut self, u32, u64)", "modified private", "Writes the window value.", "api.rs"),
    ("<code>Extension::Valid</code>, <code>ChildStep::Applied</code>", "private enums", "modified private",
     "<code>advance: Option&lt;u64&gt;</code> carries the new tail&#x2019;s value; <code>Applied</code> carries the block&#x2019;s.", "api.rs"),
    ("<code>SideWalk</code>", "private struct", "added private", "The walk&#x2019;s sums and lowest failure.", "api.rs"),
    ("<code>tier2_check</code>, <code>locate_utxo_source</code>, <code>utxo_output_of</code>", "private fns", "added private",
     "Side-block Tier 2 sharing the resolver&#x2019;s walk and read (D6).", "api.rs"),
    ("<code>connect_side_branches</code>, <code>is_pending_side_head</code>, <code>walk_side_branch</code>, "
     "<code>side_value</code>, <code>mark_connected</code>, <code>connect_judged_side_block</code>", "private fns", "added private",
     "The driver and the D4 connect.", "api.rs"),
    ("<code>best_stored_child</code>, <code>child_rank</code>", "private fns", "added private", "The sibling rank (D9).", "api.rs"),
    ("<code>new_tail_value</code>, <code>block_value_at</code>, <code>window_tail_sequence</code>", "private fns", "added private",
     "Event (iii) pre-read; the shared tail helper.", "api.rs"),
]

AC_ROWS = [
    ("AC1", "Per-block value = header <code>consumed_votes</code>; branch value over <code>(S_tail, head]</code>; overflow-free.",
     "<code>block_value</code>; the compile-time bound in <code>walk_side_branch</code>",
     "every value test compares with <code>brute_value</code>"),
    ("AC2", "<code>active_branch_value</code>; side values valid iff Connected; no other state.",
     "field, <code>init</code> / <code>new</code>, three reset sites; <code>ChainHeadEntry.branch_value</code> doc",
     "<code>init_is_equivalent_to_new</code>, construction test"),
    ("AC3", "Seeded at every Ready entry by the FR3 walk; driver after it.",
     "<code>run_processing_pass</code>, <code>window_tail_sequence</code>, <code>promote_candidate_active</code>; driver in "
     "<code>receive_block</code> and after restart step 6",
     "<code>branch_value_is_seeded_at_every_ready_entry</code>, <code>branch_values_are_order_independent_and_survive_a_restart</code>"),
    ("AC4", "Event (i) for the direct extension and the continuation.", "<code>promote_head_extension</code>, <code>apply_stored_child</code>",
     "<code>branch_value_follows_direct_and_continuation_extensions</code>"),
    ("AC5", "Event (iii): subtract the new tail, read before any mutation; a failed read is local.",
     "<code>judge_head_extension</code>, <code>new_tail_value</code>, <code>promote_head_extension</code>, "
     "<code>subtract_branch_value</code>",
     "<code>tail_advance_subtracts_the_new_tail_everywhere</code>, <code>failed_new_tail_read_is_a_local_failure</code>"),
    ("AC6", "Side-block Tier 2 and Stored &#x2192; Connected; the driver.",
     "<code>tier2_check</code>, <code>connect_side_branches</code>, <code>walk_side_branch</code>, <code>is_pending_side_head</code>, "
     "<code>tier1_admit</code> (D4)",
     "<code>driver_deletes_a_failing_side_block_and_values_the_retarget</code>, <code>side_walk_read_failure_is_retried</code>, "
     "<code>tier2_read_failure_at_intake_is_retried_by_the_driver</code>, <code>side_reference_below_the_tail_within_w_is_trusted</code>"),
    ("AC7", "Switch, eviction, FR5: nothing to build; the 6.3 hand-over noted.", "<code>branch_value.rs</code> module doc", "&#x2014;"),
    ("AC8", "Siblings by the FR21 rank; comparator here.", "<code>Rank</code>, <code>best_stored_child</code>, <code>child_rank</code>",
     "<code>sibling_choice_follows_the_fr21_rank</code>, <code>unreadable_sibling_stops_the_continuation</code>, "
     "<code>forward_extension_takes_the_lowest_hash_sibling_on_an_equal_rank</code>, the <code>Rank</code> unit test"),
    ("AC9", "Equal to brute force, to an FR3 node, after a restart, across orders.", "&#x2014;",
     "<code>tail_advance_subtracts_the_new_tail_everywhere</code> (FR3 node), "
     "<code>branch_values_are_order_independent_and_survive_a_restart</code>"),
    ("AC10", "The required tests and a negative check.", "&#x2014;",
     "see Tests; negative checks: subtracting the released block fails 2 tests (24 &#x2260; 23); dropping the driver after "
     "the continuation fails 5"),
    ("AC11", "Gates, Miri, stack, KB.", "&#x2014;",
     "309 tests, clippy 0, fmt, release, dep-tree, Miri; footprint panel above; KB in moonblokz-info #35 (decisions) and #36"),
    ("D4", "Pre-store Tier 2; EXTEND incremental; FORK by the walk.", "<code>tier1_admit</code>, <code>connect_judged_side_block</code>",
     "<code>side_blocks_are_judged_before_their_write_and_valued</code>, <code>side_block_failing_tier2_at_intake_is_not_stored</code>"),
]

FINDINGS = [
    ("DEC", "warn", "decided (b)", "An unreadable sibling was skipped",
     "A transient local read fault decided which sibling the continuation promoted, unlike every other local failure in "
     "the Ready path.",
     "DEC-151: the continuation stops and retries; <code>unreadable_sibling_stops_the_continuation</code>. Follow-up O-026 "
     "(release a slot that fails its integrity check and re-fetch it)."),
    ("P1", "warn", "fixed", "The fork valuation read back the block it had just written",
     "<code>walk_side_branch(idx, idx)</code> read <code>idx</code> although its value was in hand; a read-back fault left a "
     "judged block Stored.",
     "The walk starts at the parent and adds the value in hand; the <code>judged</code> parameter is gone."),
    ("P2", "risk", "fixed", "Restart valued side heads before the FR8 lock-time cleanups",
     "A cleanup deletion in restart step 6 that retargeted an entry onto a Connected block kept the deleted head&#x2019;s "
     "value, and nothing corrected it.",
     "The driver runs at the end of a Ready entry, after every cleanup: in <code>receive_block</code> and after restart step "
     "6, no longer inside the acquisition spine."),
    ("P3", "info", "fixed", "Genesis seeding was dead code", "Block #1 is built with <code>consumed_votes = 0</code>.",
     "Removed; the field doc says so."),
    ("P4-P8", "info", "fixed", "Test strength and docs",
     "Vacuous mesh seeding (<code>0 == 0</code>); order test never delivered the side branch first; the driver path covered "
     "only one failure kind and no active UTXO bits; no interior-Connected fork refusal; no Tier 2 read failure at intake; a "
     "stale cost doc on the continuation.",
     "All strengthened; the <code>W = 1</code> tail-is-head branch turned out unreachable (FR60) and was removed."),
    ("P9", "info", "fixed", "Operating-model Built cells lacked owned remainders",
     "Stored &#x2192; Connected (6.6), head <code>branch_value</code> (6.3 hand-over), &#xA7;7.6 step 6 (6.7).", "moonblokz-info #36."),
    ("Dfr-1", "warn", "deferred", "A side head with a permanent local fault is re-walked at every admission",
     "Not evidence, so never deleted; FR19 eviction is its only exit.", "O-026; deferred-work."),
    ("Dfr-2", "info", "deferred", "On <code>W = 1</code> a chain can never grow",
     "FR60 refuses <code>s_new &#x2265; s_head + W</code>, so the head&#x2019;s successor is out of window; acceptance allows "
     "<code>W &#x2265; 1</code>. Pre-existing (9.1 / FR60).", "Project Lead; deferred-work."),
]

API = "src/api.rs"
CH = "src/chain_heads.rs"
BV = "src/branch_value.rs"
SV = "src/staged_validation.rs"

CARDS = [
    # ---- branch_value.rs ----------------------------------------------------------
    dict(id="v-file", file=BV, kind="added", title="<code>branch_value.rs</code> &#x2014; value and rank",
         new=dict(start="//! `branch_value.rs`", end="#[cfg(test)]", extra=-1),
         old=dict(start="//! `branch_value.rs`", end="// stateless"),
         keep_docs=True, tags=[("add", "AC1"), ("add", "AC8"), ("fr", "FR21")],
         what="The skeleton becomes the FR21 vocabulary: where the values live, the per-block value, and the rank.",
         why="Every value in the story is a sum of <code>block_value</code>; the continuation and, from 6.2, the FR22 trigger "
             "order candidates by <code>Rank</code>.",
         tips={"    u64::from(view.consumed_votes())": "D2: header consumed_votes for every payload type.",
               "        (": "Tuple order = FR21 order; Reverse makes the lower creator and hash win."}),
    # ---- chain_heads.rs -----------------------------------------------------------
    dict(id="c-field", file=CH, kind="modified", title="<code>ChainHeadEntry.branch_value</code> &#x2014; meaning",
         segs=[dict(new=dict(start="//! **specified** (documented below)", end="//!"),
                    old=dict(start="//! **specified** (documented below)", end="//!")),
               dict(new=dict(start="#[allow(dead_code)] // `arrival_timestamp`", end="    flags: u8,"),
                    old=dict(start="#[allow(dead_code)] // `arrival_timestamp`", end="    flags: u8,"))],
         keep_docs=True, tags=[("mod", "AC2"), ("fr", "D3")],
         what="The field is a side head&#x2019;s value, valid iff its head is Connected; the active value is elsewhere.",
         why="Stored-head entries keep a stale number on purpose: every consumer gates on <code>status == Connected</code>."),
    dict(id="c-acc", file=CH, kind="added", title="Four value accessors",
         new=dict(start="    /// The `branch_value` of the entry whose head is `head_idx`",
                  end="    // -- FR19 mutation events (i) + (ii): block admission ---------------------", extra=-1),
         keep_docs=True, tags=[("add", "AC2"), ("add", "AC5"), ("add", "AC6")],
         what="Read and write by head index, the event (iii) subtraction over Connected heads, and the driver&#x2019;s "
              "candidate iterator.",
         why="Each has a production caller; the table stays the only owner of its slots.",
         tips={"                head.branch_value = head.branch_value.saturating_sub(value);":
               "Exact by construction: every Connected sum contains the new tail.",
               "            .filter(|head| !head.is_empty() && head.is_connected())":
               "The FR19 ancestry cache, not Tier 2: the caller checks the block status."}),
    # ---- api.rs: types and state ---------------------------------------------------
    dict(id="a-types", file=API, kind="modified", title="<code>Extension</code>, <code>ChildStep</code>, <code>SideWalk</code>",
         segs=[dict(new=dict(start="/// The verdict on a prospective extension"), old=dict(start="/// The verdict on a prospective extension")),
               dict(new=dict(start="/// What the continuation does with a stored child"),
                    old=dict(start="/// What the continuation does with a stored child")),
               dict(new=dict(start="/// What [`Blockchain::walk_side_branch`] found"))],
         keep_docs=True, tags=[("mod", "AC4"), ("mod", "AC5"), ("add", "AC6")],
         what="<code>advance</code> becomes <code>Option&lt;u64&gt;</code>, the new tail&#x2019;s value; <code>Applied</code> "
              "carries the promoted block&#x2019;s value; <code>SideWalk</code> carries the walk&#x2019;s sums.",
         why="The values ride the existing verdicts, so the read happens once, before any mutation, and nothing is re-read "
             "at promotion.",
         tips={"        advance: Option<u64>,": "Some(value of the block that becomes S_tail).",
               "    Applied { advance: Option<u64>, value: u64 },": "The block's own FR21 value, from the view in hand.",
               "    failing: Option<(u32, u64)>,": "Lowest failing block and the sum through it, for the D8 retarget."}),
    dict(id="a-field", file=API, kind="modified", title="<code>Blockchain::active_branch_value</code>",
         segs=[dict(new=dict(start="    snake_chain_tail_idx: u32,", end="    // Deliberately no standalone placeholder for:"),
                    old=dict(start="    snake_chain_tail_idx: u32,", end="    // Deliberately no standalone placeholder for:")),
               dict(new=dict(start="            (&raw mut (*p).snake_chain_tail_idx).write(NONE_REF);", end="        }"),
                    old=dict(start="            (&raw mut (*p).snake_chain_tail_idx).write(NONE_REF);", end="        }")),
               dict(new=dict(start="            snake_chain_tail_idx: NONE_REF,", end="        }"),
                    old=dict(start="            snake_chain_tail_idx: NONE_REF,", end="        }"))],
         keep_docs=True, tags=[("add", "AC2"), ("fr", "D3"), ("fr", "+8 B")],
         what="The active branch&#x2019;s value, written in <code>init</code> and its executable specification <code>new</code>.",
         why="The one new piece of state in the story.",
         tips={"    active_branch_value: u64,": "D3: the active head is not always a tip."}),
    dict(id="a-resets", file=API, kind="modified", title="Reset sites",
         segs=[dict(new=dict(start="        self.active_chain_head_idx = NONE_REF;", after="Pass 3 ", end="        for idx in 0..limit {"),
                    old=dict(start="        self.active_chain_head_idx = NONE_REF;", after="Pass 3 ", end="        for idx in 0..limit {"),
                    pre="rebuild_block_tree_from_storage, pass 3"),
               dict(new=dict(start="        // No window while Collecting (FR48)", end="        for idx in 0..MAX_BLOCKS {"),
                    old=dict(start="        // No window while Collecting (FR48)", end="        for idx in 0..MAX_BLOCKS {"),
                    pre="recover_from_failed_pass"),
               dict(new=dict(start="        if deleted.contains(&self.active_chain_head_idx) {", end="        }"),
                    old=dict(start="        if deleted.contains(&self.active_chain_head_idx) {", end="        }"),
                    pre="delete_subtree_with_followup")],
         tags=[("mod", "AC2")],
         what="The value is cleared wherever the active head is.",
         why="Index hygiene: no value outlives the window it was summed over.",
         tips={"        self.active_branch_value = 0;": "Cleared with the head and the tail.",
               "            self.active_branch_value = 0;": "Cleared with the head and the tail."}),
    # ---- api.rs: seeding --------------------------------------------------------------
    dict(id="a-pass", file=API, kind="modified", title="<code>run_processing_pass</code> &#x2014; window value",
         segs=[dict(new=dict(start="    pub(crate) fn run_processing_pass(", end="    ) -> Result<u64, ProcessingError> {"),
                    old=dict(start="    pub(crate) fn run_processing_pass(", end="    ) -> Result<(), ProcessingError> {")),
               dict(new=dict(start="        let mut prev_hash: Option<[u8; 32]> = None;", after="pub(crate) fn run_processing_pass(", end="    }"),
                    old=dict(start="        let mut prev_hash: Option<[u8; 32]> = None;", after="pub(crate) fn run_processing_pass(", end="    }"),
                    pre="backward mark, chain-config preload, floor seed, projection (unchanged)")],
         tags=[("mod", "AC3"), ("fr", "D5")],
         what="The forward walk sums the values of the blocks above the window tail the promotion will establish and "
              "returns the sum.",
         why="Seeding costs no read and adds no failure mode: a read failure here is the pass&#x2019;s own local failure.",
         tips={"        let window_tail = self.window_tail_sequence(": "The same helper the trim uses.",
               "            if view.sequence() > window_tail {": "S_tail exclusive.",
               "        result.map(|()| window_value)": "A failed pass drops the sum with everything else."}),
    dict(id="a-wts", file=API, kind="added", title="<code>window_tail_sequence</code>",
         new=dict(start="    /// The sequence of the tail the window over a chain"),
         keep_docs=True, tags=[("add", "AC3"), ("fr", "D5")],
         what="<code>max(root_seq, head_seq + 1 &#x2212; W)</code>, the whole chain when no <code>W</code> is held.",
         why="One definition for the trim and the sum."),
    dict(id="a-establish", file=API, kind="modified", title="<code>establish_snake_chain_window</code>",
         new=dict(start="    fn establish_snake_chain_window("), old=dict(start="    fn establish_snake_chain_window("),
         tags=[("mod", "AC3")],
         what="The trim loops up to the helper&#x2019;s tail instead of re-deriving the length test.",
         why="Equivalent condition; now provably the tail the FR3 sum assumed.",
         tips={"        let target = self.window_tail_sequence(root_seq, head_seq);": "Shared with the FR3 walk.",
               "                .is_none_or(|tail| tail.sequence() >= target)": "Stop at the target tail."}),
    dict(id="a-promote-cand", file=API, kind="modified", title="<code>promote_candidate_active</code>",
         new=dict(start="    fn promote_candidate_active("), old=dict(start="    fn promote_candidate_active("),
         tags=[("mod", "AC3")], what="Takes the window value and writes it after the window exists.",
         why="The FR3 Ready entry for a fresh join and a restart.",
         tips={"        self.active_branch_value = window_value;": "The walk summed exactly this window."}),
    dict(id="a-acq", file=API, kind="modified", title="<code>drive_dominant_chain_acquisition</code>",
         segs=[dict(new=dict(start="            match self.run_processing_pass(candidate_tip_idx) {", end="                Ok(window_value) => {"),
                    old=dict(start="            match self.run_processing_pass(candidate_tip_idx) {", end="                Ok(()) => {")),
               dict(new=dict(start="                        // FR6 passed over the full candidate", end="                    break;"),
                    old=dict(start="                        // FR6 passed over the full candidate", end="                    break;"),
                    pre="the FR8 lock and the size re-evaluation (unchanged)")],
         tags=[("mod", "AC3")],
         what="Hands the window value to the promotion. The driver is not called here: the caller runs it after every "
              "cleanup (review P2).",
         why="The spine is shared by a fresh join and a restart; restart step 6 runs more cleanups after it."),
    dict(id="a-init", file=API, kind="modified", title="<code>initialize_from_storage</code> &#x2014; driver after step 6",
         new=dict(start="        if self.chain_config.is_durable_locked() {", after="Step 6 ", end="        let outcome = if self.is_ready() {"),
         old=dict(start="        if self.chain_config.is_durable_locked() {", after="Step 6 ", end="        let outcome = if self.is_ready() {"),
         tags=[("mod", "AC3"), ("mod", "review P2")],
         what="Side branches retained across the restart are connected and valued after the FR8 lock-time cleanups.",
         why="A cleanup retarget onto a Connected block can no longer keep a value computed before it.",
         scrutiny=("info", "this is the only Ready entry that runs cleanups after the spine; the other one is "
                   "<code>receive_block</code>, whose driver call also comes last.")),
    dict(id="a-genesis", file=API, kind="modified", title="<code>process_genesis</code> &#x2014; nothing to seed",
         new=dict(start="        self.establish_snake_chain_window();", after="pub fn process_genesis(",
                  end="        // Node #0 authored a complete, valid chain, so it is immediately Ready:"),
         old=dict(start="        self.establish_snake_chain_window();", after="pub fn process_genesis(",
                  end="        // Node #0 authored a complete, valid chain, so it is immediately Ready:"),
         tags=[("mod", "AC3"), ("mod", "review P3")],
         what="A comment only: the value stays 0, because block #1 is built with <code>consumed_votes = 0</code>.",
         why="The seeding that first stood here was dead code (review P3)."),
    # ---- api.rs: intake --------------------------------------------------------------
    dict(id="a-admiterr", file=API, kind="modified", title="<code>AdmitError::InvalidExtension</code> &#x2014; doc",
         new=dict(start="    /// A Ready-state direct extension of the active head failed", end="    InvalidExtension,"),
         old=dict(start="    /// A Ready-state direct extension of the active head failed", end="    InvalidExtension,"),
         keep_docs=True, tags=[("mod", "D4")],
         what="The refusal now also covers a side block failing its pre-store Tier 2.",
         why="Same outcome, <code>Rejected(InvalidEvidence)</code>, same meaning: exact evidence, not stored."),
    dict(id="a-admit", file=API, kind="modified", title="<code>tier1_admit</code> &#x2014; pre-store side Tier 2",
         segs=[dict(new=dict(start="                // continuation retries it at a later admission.", end="        if self.persist(idx, block).is_err() {"),
                    old=dict(start="                // continuation retries it at a later admission.", end="        if self.persist(idx, block).is_err() {"),
                    pre="Tier 1 gate, genesis guard, slot, FR8 load, parent, entry, 6.0 head judgment (unchanged)"),
               dict(new=dict(start="            self.tentative_config_block_idx = idx;", after="pub(crate) fn tier1_admit(", end="    }"),
                    old=dict(start="            self.tentative_config_block_idx = idx;", after="pub(crate) fn tier1_admit(", end="    }"),
                    pre="durable write, commit of a judged extension, genesis anchor (unchanged)")],
         tags=[("mod", "D4"), ("fr", "DEC-145"), ("fr", "FR16")],
         what="A block whose parent is Connected or Active but not the head is judged at Tier 2 before the write; after "
              "<code>chain_heads</code> sees it, it is connected and valued. The parent&#x2019;s value is read before event "
              "(i) moves the entry.",
         why="Check first, then write (DEC-019): its ancestry already reaches the active chain, so its Tier 2 verdict is "
             "final at intake.",
         scrutiny=("warn", "the parent is read Connected <i>before</i> <code>on_block_admitted</code>; confirm no path "
                   "between the two reads changes its status or its entry (eviction inside event (i) never evicts a "
                   "Connected parent&#x2019;s entry that the block extends, because that entry is the one being moved)."),
         tips={"            match self.tier2_check(block, idx, p) {": "Tier 2 only; its Tier 3 is the chain switch's.",
               "                    return Err(AdmitError::InvalidExtension);": "Nothing stored (D4).",
               "                self.chain_heads.branch_value_of(p)": "Some only if the parent is a head: the EXTEND case.",
               "            self.connect_judged_side_block(idx, p, block_value(block), parent_value);":
               "Connected and valued; the block itself is never read back.",
               "            self.promote_head_extension(idx, block_value(block), advance);": "Event (i) value from the view."}),
    dict(id="a-receive", file=API, kind="modified", title="<code>receive_block</code> &#x2014; driver last",
         new=dict(start="        if outcome == ReceiveBlockOutcome::AcceptedSilently && was_ready {", end="    }"),
         old=dict(start="        if outcome == ReceiveBlockOutcome::AcceptedSilently && was_ready {", end="    }"),
         tags=[("mod", "AC6"), ("mod", "review P2")],
         what="The driver runs after every Ready admission and on the call that reaches Ready.",
         why="After the continuation, which can turn a sibling into a side block; after the acquisition&#x2019;s cleanups.",
         tips={"        if outcome == ReceiveBlockOutcome::AcceptedSilently && self.is_ready() {":
               "Ready after the call, whether it was Ready before or not."}),
    dict(id="a-connect-judged", file=API, kind="added", title="<code>connect_judged_side_block</code>",
         new=dict(start="    /// Story 6.1 D4 — connects a side block judged"),
         keep_docs=True, tags=[("add", "D4"), ("fr", "FR21 (i)")],
         what="Merged away by an orphan: Connected, interior. Extension of a Connected head: <code>parent value + v</code>. "
              "Fork: the walk from the parent plus <code>v</code>.",
         why="The incremental FR21 (i) for side heads, with the walk only where the entry&#x2019;s field is not the "
             "parent&#x2019;s value.",
         tips={"            Some(parent_value) => parent_value + value,": "EXTEND: no read.",
               "            None => match self.walk_side_branch(parent) {": "FORK: from the parent, value in hand (review P1).",
               "                Err(()) => return,": "Local: stays Stored, the driver judges it again."}),
    # ---- api.rs: Tier 2 ----------------------------------------------------------------
    dict(id="a-resolve", file=API, kind="modified", title="<code>resolve_and_spend_utxo</code> &#x2014; factored",
         new=dict(start="    pub(crate) fn resolve_and_spend_utxo("),
         old=dict(start="    // Its own frame (stack budget, DEC-136): the read buffer must not merge"),
         tags=[("mod", "D6")],
         what="Steps 1&#x2013;3 and the read move into two helpers shared with Tier 2; the spend adds the bit check and clear.",
         why="One implementation of the ancestor walk, the <code>W</code> bound and the output read.",
         tips={"        let ref_idx = match self.locate_utxo_source(parent_idx, consuming_seq, block_sequence)? {":
               "Causality, W bound, ancestor walk.",
               "            .utxo_output_of(ref_idx, output_index)?": "The read, in its own frame."}),
    dict(id="a-locate", file=API, kind="added", title="<code>locate_utxo_source</code>",
         new=dict(start="    /// Steps 1"), keep_docs=True, tags=[("add", "D6")],
         what="Causality, the <code>W</code> distance bound and the ancestor walk.",
         why="<code>Ok(None)</code> means below the anchor; each caller decides whether that is trusted."),
    dict(id="a-output", file=API, kind="added", title="<code>utxo_output_of</code>",
         new=dict(start="    /// Reads the referenced block once for the output"), keep_docs=True, tags=[("add", "D6")],
         what="One read of the referenced block; <code>Ok(None)</code> when it holds no such output.",
         why="Keeps the 2 KB buffer out of the caller&#x2019;s frame (DEC-136)."),
    dict(id="a-tier2", file=API, kind="added", title="<code>tier2_check</code>",
         new=dict(start="    /// FR9 Tier 2 of a side block in Ready"), keep_docs=True,
         tags=[("add", "D6"), ("fr", "FR9 Tier 2"), ("fr", "DEC-129")],
         what="UTXO structural completion per input: within <code>W</code> the output must exist with the declared amount; "
              "below <code>S_tail</code> it is trusted. No available bit.",
         why="The one Tier 2 item built now; later owners extend this function and the head step together.",
         scrutiny=("warn", "the trust of a below-<code>S_tail</code> reference relies on the ancestor walk ending exactly at "
                   "the tail root (its <code>parent_ref</code> is <code>NONE_REF</code> after the 9.1 unlink); confirm no "
                   "side block can reach a different root."),
         tips={"                    Ok(None) => continue,": "Below S_tail within W: trusted pre-window history (D6).",
               "                        Ok(None) => ValidationReason::UtxoUnresolvable,": "No such output: evidence.",
               "                        Ok(Some(_)) => ValidationReason::UtxoAmountMismatch,": "Declared amount differs: evidence.",
               "                        Err(_) => return Err(ProcessingError::StorageRead),": "A read fault is local."}),
    # ---- api.rs: head extension -----------------------------------------------------------
    dict(id="a-judge", file=API, kind="modified", title="<code>judge_head_extension</code> &#x2014; new-tail pre-read",
         new=dict(start="    fn judge_head_extension("), old=dict(start="    fn judge_head_extension("),
         tags=[("mod", "AC5"), ("fr", "D1")],
         what="When the gate advances the tail, the new tail&#x2019;s value is read before the derive half runs.",
         why="A failed read is <code>Extension::Local</code>: no evidence, nothing mutated, retried later.",
         tips={"        let mut advance = None;": "None = no advance.",
               "                let Some(tail_value) = self.new_tail_value() else {": "Read before any mutation.",
               "                    return Extension::Local;": "FR16: no evidence."}),
    dict(id="a-newtail", file=API, kind="added", title="<code>new_tail_value</code>, <code>block_value_at</code>",
         segs=[dict(new=dict(start="    /// The FR21 value of the block that becomes `S_tail` when the window")),
               dict(new=dict(start="    /// Reads a retained block and returns its FR21 value"))],
         keep_docs=True, tags=[("add", "AC5")],
         what="The current tail&#x2019;s active child, read in its own frame.",
         why="On <code>W = 1</code> the tail would be the head, but FR60 refuses every extension there, so there is no such "
             "case (review)."),
    dict(id="a-promote", file=API, kind="modified", title="<code>promote_head_extension</code>",
         new=dict(start="    /// Promotes a block that passed the whole per-block step"),
         old=dict(start="    /// Promotes a block that passed the whole per-block step"),
         keep_docs=True, tags=[("mod", "AC4"), ("mod", "AC5")],
         what="Adds the block&#x2019;s value, then after a successful advance subtracts the new tail&#x2019;s value from the "
              "active value and every Connected head.",
         why="The two incremental events of the active branch, at the one promotion point both entry points share.",
         scrutiny=("warn", "the subtraction is applied only after <code>advance_snake_chain_tail()</code> returns "
                   "<code>true</code>, and that step first deletes every fork at the released block &#x2014; so every "
                   "remaining Connected sum contains the new tail."),
         tips={"        self.active_branch_value += value;": "FR21 (i).",
               "            self.active_branch_value = self.active_branch_value.saturating_sub(tail_value);": "FR21 (iii), D1.",
               "                .subtract_branch_value(&self.blocks, tail_value);": "Every Connected side head."}),
    dict(id="a-advance", file=API, kind="modified", title="<code>advance_snake_chain_tail</code> &#x2014; comment",
         new=dict(start="        self.reclaim_stale_fragments(s_tail);", after="fn advance_snake_chain_tail", end="    }"),
         old=dict(start="        self.reclaim_stale_fragments(s_tail);", after="fn advance_snake_chain_tail", end="    }"),
         tags=[("mod", "AC5")], what="The placeholder becomes a note on where the subtraction lives.",
         why="The step also serves the Ready-entry trim, which runs before the seeding and must not subtract."),
    dict(id="a-drive", file=API, kind="modified", title="<code>drive_forward_extension</code>",
         new=dict(start="    /// Story 6.0 AC4 — continues the active head"),
         old=dict(start="    /// Story 6.0 AC4 — continues the active head"),
         keep_docs=True, tags=[("mod", "AC8"), ("fr", "D9")],
         what="The child is chosen by <code>best_stored_child</code>; the promoted value rides <code>ChildStep::Applied</code>.",
         why="Replaces the lowest-hash scan.",
         tips={"            let Some(child) = self.best_stored_child() else {": "None: no child, or a sibling unreadable."}),
    dict(id="a-best", file=API, kind="added", title="<code>best_stored_child</code>, <code>child_rank</code>",
         segs=[dict(new=dict(start="    /// The Stored child of the active head the continuation takes next")),
               dict(new=dict(start="    /// The FR21 rank of a stored child of the head"))],
         keep_docs=True, tags=[("add", "AC8"), ("fr", "D9"), ("fr", "DEC-151")],
         what="A single child needs no read; several are ranked by value and creator (one read each), size and hash (RAM).",
         why="All siblings share the active value, so each one&#x2019;s own value decides.",
         tips={"            let rank = self.child_rank(idx)?;": "DEC-151: any unreadable sibling stops the continuation.",
               "            return Some(first);": "One child: no read."}),
    dict(id="a-applychild", file=API, kind="modified", title="<code>apply_stored_child</code>",
         new=dict(start="    fn apply_stored_child("), old=dict(start="    fn apply_stored_child("),
         tags=[("mod", "AC4")], what="Returns the child&#x2019;s value with the verdict.",
         why="The view is in this frame; the value leaves it before the frame does."),
    # ---- api.rs: driver ----------------------------------------------------------------------
    dict(id="a-driver", file=API, kind="added", title="<code>connect_side_branches</code>",
         new=dict(start="    /// Story 6.1 AC6 — Tier 2 and Stored"), keep_docs=True,
         tags=[("add", "AC6"), ("fr", "D7"), ("fr", "D8")],
         what="Rounds over the slots: each pending side head is walked once and either connected, cut at its lowest failing "
              "block, or left pending on a local failure.",
         why="Handles every block stored before its Tier 2 could run: orphans, blocks retained while Collecting, retries.",
         scrutiny=("warn", "after a deletion the parent&#x2019;s value is <code>side_value(active, branch &#x2212; through)</code> "
                   "&#x2014; the walk&#x2019;s sum minus the deleted part; confirm <code>through</code> covers exactly the "
                   "blocks from the head down to the failing block."),
         tips={"                        self.mark_connected(parent);": "Blocks below the lowest failure passed Tier 2.",
               "                        self.delete_subtree_with_followup(failing);": "Stored to deleted on Tier 2 failure (FR9).",
               "                            let value = self.side_value(walk.active, walk.branch - through);":
               "FR21 (v) in Ready, from the same walk (D8).",
               "                        break;": "The table changed: rescan."}),
    dict(id="a-pending", file=API, kind="added", title="<code>is_pending_side_head</code>",
         new=dict(start="    /// A pending side head: Stored"), keep_docs=True, tags=[("add", "AC6")],
         what="Stored head whose lowest Stored block is not a child of the active head.",
         why="A Stored child of the head belongs to the continuation; marking it Connected would hide it from that loop.",
         tips={"        lowest != NONE_REF && cur != NONE_REF && cur != self.active_chain_head_idx":
               "Excludes the continuation's children."}),
    dict(id="a-walk", file=API, kind="added", title="<code>walk_side_branch</code>",
         new=dict(start="    /// Walks the side branch of `head` down"), keep_docs=True,
         tags=[("add", "AC6"), ("fr", "FR21 (ii)")],
         what="One read per block down to the connection point (Tier 2 on Stored blocks), then one per active block above it.",
         why="The FR21 (ii) sums; reports the lowest failure with its partial sum.",
         tips={"        const { assert!((MAX_BLOCKS as u128) * (u32::MAX as u128) <= u64::MAX as u128) };":
               "AC1: the sums cannot overflow.",
               "                    Err(err) if is_evidence(&err) => failing = Some((cur, branch)),":
               "Walking down, a later failure is a lower one."}),
    dict(id="a-small", file=API, kind="added", title="<code>side_value</code>, <code>mark_connected</code>",
         segs=[dict(new=dict(start="    /// FR21 (ii): a side head's value from the walk's sums.")),
               dict(new=dict(start="    /// Stored → Connected for `from`"))],
         keep_docs=True, tags=[("add", "AC6")],
         what="The FR21 (ii) formula; Stored &#x2192; Connected down a path.",
         why="Shared by the driver and the D4 connect."),
    # ---- staged_validation.rs -------------------------------------------------------------
    dict(id="s-docs", file=SV, kind="modified", title="Docs: where Tier 2 and Connected now live",
         segs=[dict(new=dict(start="//! Tier 2 ancestry/lookup completion is realized", end="//! validation (Epic 7)."),
                    old=dict(start="//! Tier 2 ancestry/lookup completion is realized",
                             end="//! the same paths plus transaction/balance/UTXO validation (Epic 7).")),
               dict(new=dict(start="    /// A Stored block whose ancestry reaches the active chain and which passed", end="    Connected,"),
                    old=dict(start="    /// A Stored block whose ancestry reaches the active chain and which passed", end="    Connected,"))],
         keep_docs=True, tags=[("mod", "docs")], what="Documentation only.",
         why="<code>tier2_check</code> reads storage, so it lives in <code>api.rs</code>, not in this stateless module."),
]

FILE_SECTIONS = [
    ("src/api.rs", "+1325 / &#x2212;86",
     "State, seeding, the head-extension events, the pre-store side Tier 2, the driver and the sibling rank. 768 of the "
     "additions are tests.",
     ["a-types", "a-field", "a-resets", "a-pass", "a-wts", "a-establish", "a-promote-cand", "a-acq", "a-init",
      "a-genesis", "a-admiterr", "a-admit", "a-receive", "a-connect-judged", "a-resolve", "a-locate", "a-output",
      "a-tier2", "a-judge", "a-newtail", "a-promote", "a-advance", "a-drive", "a-best", "a-applychild", "a-driver",
      "a-pending", "a-walk", "a-small"]),
    ("src/branch_value.rs", "+94 / &#x2212;7", "The skeleton becomes the value and the rank (and their unit test).", ["v-file"]),
    ("src/chain_heads.rs", "+51 / &#x2212;4", "The field&#x2019;s meaning and four accessors.", ["c-field", "c-acc"]),
    ("src/staged_validation.rs", "+8 / &#x2212;3", "Docs only.", ["s-docs"]),
]

TEST_ROWS = [
    ("branch_value_is_seeded_at_every_ready_entry", "api.rs", "AC10.1 / AC3",
     "Genesis 0; a genesis-anchored mesh join with a valued #1 holds 5; the W4 window-anchored join holds 3+5+7; each equals "
     "the brute force."),
    ("tail_advance_subtracts_the_new_tail_everywhere", "api.rs", "AC10.3 / AC5 / AC9",
     "W4: a fork at #101 is valued 3+13 before the write path; #104 advances the tail: active 23, side 13, both brute; a "
     "fresh FR3 node over the same blocks holds the same."),
    ("failed_new_tail_read_is_a_local_failure", "api.rs", "AC10.3 / AC5",
     "The new tail unreadable: the extension stays Stored, value and window unchanged; extended at the next admission."),
    ("branch_value_follows_direct_and_continuation_extensions", "api.rs", "AC10.2 / AC4",
     "A direct extension adds 5; an orphan continuation adds 3 and 7; brute force."),
    ("sibling_choice_follows_the_fr21_rank", "api.rs", "AC10.6 / AC8",
     "The higher value wins over the lower hash; on equal value the larger block wins over the lower hash; the loser is a "
     "Connected side head valued <code>active &#x2212; v(winner) + v(loser)</code>."),
    ("unreadable_sibling_stops_the_continuation", "api.rs", "AC8 / DEC-151",
     "One sibling unreadable: the head stays at the parent, both Stored; after the fault the higher rank is taken."),
    ("side_blocks_are_judged_before_their_write_and_valued", "api.rs", "AC10.4 / AC10.12 / D4",
     "Fork from an older active block, extension of a Connected head (its slot&#x2019;s reads fail &#x2014; no read), fork "
     "from an interior Connected block: Connected, brute-force values, active value untouched."),
    ("side_block_failing_tier2_at_intake_is_not_stored", "api.rs", "AC10.7 / AC10.12",
     "Amount mismatch, index beyond the outputs, and a fork from an interior Connected block: InvalidEvidence, no slot, "
     "storage and state equal to a twin; a matching amount passes with no bit touched."),
    ("tier2_read_failure_at_intake_is_retried_by_the_driver", "api.rs", "AC6 / D4",
     "The referenced block unreadable at intake: stored Stored; connected and valued once the fault clears."),
    ("driver_deletes_a_failing_side_block_and_values_the_retarget", "api.rs", "AC10.5 / AC10.7 / D8",
     "Orphan chains through the driver: amount mismatch, index beyond the outputs (W16) and a reference more than W back "
     "(W4) each delete the failing block with its descendants; the surviving parent is Connected and valued; node_info, "
     "votes, active value and the active UTXO bits equal a twin. A valid orphan chain connects whole."),
    ("side_reference_below_the_tail_within_w_is_trusted", "api.rs", "AC10.8 / D6",
     "W4: a reference to #99 (below S_tail, within W) passes Tier 2; to #97 (more than W back) is refused."),
    ("side_walk_read_failure_is_retried", "api.rs", "AC10.9",
     "A side block unreadable during the walk: left pending; connected at the next admission."),
    ("branch_values_are_order_independent_and_survive_a_restart", "api.rs", "AC10.11 / AC9",
     "Active first vs the side branch first (child first): same values and statuses; a restart rebuilds them."),
    ("branch_value::rank_orders_by_value_then_size_then_creator_then_hash", "branch_value.rs", "AC8",
     "Each criterion decides only a tie on the earlier ones; a rank never outranks itself."),
]

CHANGED_TESTS = [
    "<code>forward_extension_takes_the_lowest_hash_sibling</code> &#x2192; <code>&#x2026;_on_an_equal_rank</code>: equal value, "
    "size and creator still fall to the hash; the loser is now a Connected side head.",
    "<code>init_is_equivalent_to_new</code> and the construction test name and compare the new field.",
    "Four tests compare <code>run_processing_pass(..).map(|_| ())</code> now that it returns the window value.",
    "AC10.10 (a Stored child of the head left by a local failure is not the driver&#x2019;s) is covered by the 6.0 test "
    "<code>read_failure_at_intake_stores_the_extension_and_retries_it</code>, still green.",
]

OPEN = [
    "<b>Story&#xA0;6.2</b>: the FR22 trigger and the admissibility predicate, reusing <code>Rank</code> for heads (creator "
    "read only on a value-and-size tie); E6-8 (<code>consumed_votes</code> verification) &#x2014; until then values are "
    "unvalidated header fields.",
    "<b>Story&#xA0;6.3</b>: the value hand-over on a switch; the below-<code>S_tail</code> trust in the replay "
    "(<code>trust_below_anchor</code>); registration-key uniqueness on side branches (Tier 3).",
    "<b>Story&#xA0;6.6 / 6.7</b>: the approval payload format; the <code>supporter_vote_sum</code> accessor and value arm with "
    "its validation (DEC-143).",
    "<b>Stories&#xA0;7.2, 7.3, 9.2, 9.3, 9.5, 6.6</b>: the remaining FR9 Tier 2 items, in <code>tier2_check</code> and the "
    "head step together.",
    "<b>Story&#xA0;9.6</b>: FR57 eviction by value &#x2014; Stored side heads carry none.",
    "<b>Open decisions:</b> O-026 (release and re-fetch a slot that fails its integrity check); <code>W = 1</code> under "
    "FR60 (deferred-work).",
    "<b>Merge order:</b> moonblokz-blockchain&#xA0;#28, then moonblokz-info&#xA0;#36.",
]

CHECKLIST = [
    "Event (iii): every Connected side sum contains the new tail at the moment of the subtraction (forks at the released "
    "block are deleted first, Stored fragments carry no value).",
    "<code>tier1_admit</code>: the D4 path runs only in Ready with a durably locked configuration, so no tentative load can "
    "be pending when it refuses.",
    "<code>connect_judged_side_block</code>: the EXTEND test (<code>branch_value_of(idx).is_some()</code> plus a "
    "<code>parent_value</code>) cannot confuse a FORK entry or a merged entry with an extended one.",
    "<code>is_pending_side_head</code> plus the continuation: a Stored child of the active head is never Connected by the "
    "driver, and every other Stored block reachable from the active chain is eventually walked.",
    "The driver&#x2019;s retarget value after a deletion equals a fresh walk of the parent (compare with "
    "<code>brute_value</code> mentally on a two-level side branch).",
    "Restart: <code>initialize_from_storage</code> runs the driver after step 6; <code>drive_dominant_chain_acquisition</code> "
    "no longer runs it, and its other caller (<code>receive_block</code>) runs it after the spine.",
    "<code>tier2_check</code>&#x2019;s trust of a below-<code>S_tail</code> reference matches DEC-129&#x2019;s FR3 rule, "
    "including the trusted declared amount (DEC-131).",
    "DEC-151: a permanently unreadable sibling now stalls the continuation until FR19 eviction (O-026). Acceptable for now?",
]


# ---------------------------------------------------------------------------
# Page assembly
# ---------------------------------------------------------------------------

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
    for rel, _, _, ids in FILE_SECTIONS:
        out.append('<p class="side-h">%s</p><ul>' % esc(rel))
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
            '<p class="note">Of the +%d added lines, only the <b>logic</b> slice is rendered as diffs below. Long '
            'doc-comments are elided behind an ellipsis marker, test code is tabulated rather than shown, and the '
            'unchanged middle of a long method is replaced by a marker line.</p></div>' % (segs, legend, total))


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
    return "".join('<tr><td class="mono">%s</td><td class="mono dim">%s</td><td class="mono">%s</td><td>%s</td></tr>'
                   % (esc(t), esc(f), esc(ac), w) for t, f, ac, w in TEST_ROWS)


def diagrams_html():
    out = []
    for did, title, src, cap in DIAGRAMS:
        out.append('<figure class="dia" id="%s"><figcaption class="dia-h">%s</figcaption>'
                   '<pre class="mermaid">%s</pre><figcaption class="dia-c">%s</figcaption></figure>'
                   % (did, esc(title), src, cap))
    return "\n".join(out)


def file_sections(cards):
    out = []
    for rel, badge, role, ids in FILE_SECTIONS:
        out.append('<section class="filesec" id="f-%s"><header class="fh"><h3>%s</h3>'
                   '<span class="badge">%s</span><p>%s</p></header>%s</section>'
                   % (rel.replace("/", "-").replace(".", "-"), esc("moonblokz-blockchain/" + rel), badge, role,
                      "\n".join(cards[i] for i in ids)))
    return "\n".join(out)


def li(items):
    return "".join("<li>%s</li>" % i for i in items)


def checklist_html():
    return "".join('<li><label><input type="checkbox" id="ck%d"><span>%s</span></label></li>' % (n, t)
                   for n, t in enumerate(CHECKLIST))


BODY = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.1 review</title>
__CSS__
</head>
<body>
<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">Story 6.1 &#xB7; FR21 / FR19 / FR9 Tier 2: branch value and ready-state side-block Tier 2</p>
    <h1>Every Connected and Active branch now carries its FR21 value, and side blocks in Ready get their Tier 2</h1>
    <p class="prose">The active branch&#x2019;s value is one field, seeded by the FR3 walk at Ready entry, grown on every head
      extension and reduced by the block that becomes the new <code>S_tail</code> on every tail advance. Side branches are
      new territory in Ready: a block whose parent already reaches the active chain is judged at Tier 2 <i>before</i> it is
      stored (check first, then write), the extension of a Connected side head is valued incrementally, and a driver
      connects whatever was stored before its Tier 2 could run &#x2014; orphans, blocks retained while Collecting, local
      retries &#x2014; deleting a failing block with its descendants. The continuation now chooses siblings by the FR21 rank.
      Nothing acts on the values yet: Story 6.2 compares them.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the two diagrams; then the active value &#x2014;
      <a href="#a-pass"><code>run_processing_pass</code></a>, <a href="#a-judge"><code>judge_head_extension</code></a>,
      <a href="#a-promote"><code>promote_head_extension</code></a>; then the side path &#x2014;
      <a href="#a-admit"><code>tier1_admit</code></a>, <a href="#a-tier2"><code>tier2_check</code></a>,
      <a href="#a-connect-judged"><code>connect_judged_side_block</code></a>, <a href="#a-driver"><code>connect_side_branches</code></a>
      and <a href="#a-walk"><code>walk_side_branch</code></a>; last the sibling rank. The scrutiny boxes sit on
      <code>tier1_admit</code>, <code>tier2_check</code>, <code>promote_head_extension</code>, the driver and the restart.</div>
    <p class="prose dim" style="margin-top:14px">Branch <code>story-6-1-branch-value</code> against its merge base with
      <code>origin/main</code>: moonblokz-blockchain <code>__BASE__</code> &#x2192; <code>__HEADSHA__</code> (<code>a56591e</code>,
      <code>5e6aae0</code>; draft PR #28). The decisions landed in the KB ahead of development (moonblokz-info #35: PRD FR9,
      FR16, FR19, FR21, FR22, FR39, DEC-142..150); Built cells, DEC-151 and O-026 are in moonblokz-info #36. Neither is shown
      as a diff.</p>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">Measured by <code>tools/footprint/footprint.py --base moonblokz-blockchain=main</code>: the
      <code>moonblokz-node</code> release firmware plus the blockchain&#x2019;s flash and static RAM from the footprint probe at
      the architecture &#xA7;5 defaults (the node does not yet instantiate the blockchain, so these are estimates); stack is the
      Core 1 reservation and the probe&#x2019;s worst-case path per API entry point (prologue frames summed along the deepest
      call chain).</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Metric</th><th class="num">Before</th><th class="num">After</th><th class="num">Change</th></tr></thead>
      <tbody>__FOOTPRINT__</tbody></table></div>
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">D1&#x2013;D9 were ratified by the Project Lead at create-story (2026-10-19/20; D4 reopened and extended,
      D6 revised) and are DEC-142..150; DEC-151 resolved the code review&#x2019;s one decision.</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">The public API is unchanged: every item below is <code>pub(crate)</code> or private.</p>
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
    <p class="prose">One BMAD <code>code-review</code> pass, 2026-10-20, with three layers on Fable 5.1 &#x2014; Blind
      Hunter, Edge Case Hunter, Acceptance Auditor &#x2014; over <code>main&#x2026;story-6-1-branch-value</code>. One decision
      (DEC-151), nine patches (all applied in <code>5e6aae0</code> and moonblokz-info #36), two deferred, ten dismissed in
      triage.</p>
    __FINDINGS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the changed item as a diff against the merge base. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note; an italic <span style="color:var(--faint)">&#x22EF;</span>
      line marks elided doc-comments or the unchanged middle of a long method. Not carded: the <code>use</code> line that
      imports <code>block_value</code> and <code>Rank</code>, and the test modules.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Fourteen new tests (295 &#x2192; 309). Negative checks: subtracting the released block instead of the new
      tail fails <code>tail_advance_subtracts_the_new_tail_everywhere</code> (24 &#x2260; 23) and
      <code>failed_new_tail_read_is_a_local_failure</code>; removing the driver call after the continuation fails five tests.</p>
    <div class="scroll"><table>
      <thead><tr><th>Test</th><th>File</th><th>AC</th><th>What it asserts</th></tr></thead>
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

  <footer>Generated by <code>story-6-1-review.gen.py</code> from git objects only (<code>git show</code> of the merge base and
    <code>origin/story-6-1-branch-value</code>; no working tree) and the footprint measurement. Re-run it after any change
    to the branch: the code comes from the source, the prose does not.</footer>
</main>
</div>
<div id="tip"></div>
__SCRIPTS__</body>
</html>
"""

EXTRA_CSS = """
table.fp{max-width:760px}
td.num,th.num{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
td.grow{color:var(--warn);font-weight:600}td.shrink{color:var(--ok);font-weight:600}td.flat{color:var(--muted)}
"""


def build():
    ids = [c["id"] for c in CARDS]
    assert len(ids) == len(set(ids)), "duplicate card id"
    carded = [i for _, _, _, s in FILE_SECTIONS for i in s]
    assert sorted(carded) == sorted(ids), "every card is placed exactly once"
    cards = {c["id"]: card(c) for c in CARDS}
    head_sha = subprocess.run(["git", "rev-parse", "--short", HEAD], cwd=REPO,
                              capture_output=True, text=True, check=True).stdout.strip()
    page = BODY
    for token, value in [
        ("__CSS__", CSS.replace("</style>", EXTRA_CSS + "</style>")),
        ("__SCRIPTS__", SCRIPTS),
        ("__SIDEBAR__", sidebar()),
        ("__STATS__", stat_chips()),
        ("__BUDGET__", budget_bar()),
        ("__FOOTPRINT__", footprint_html()),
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
        ("__BASE__", BASE[:7]),
        ("__HEADSHA__", head_sha),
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
