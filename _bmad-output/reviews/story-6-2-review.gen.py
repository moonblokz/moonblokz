#!/usr/bin/env python3
"""Story 6.2 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's merge base, with hover tooltips, orientation diagrams, an AC/test
traceability table and a reviewer checklist. Output is a pure-ASCII local file;
it is never uploaded.

Two repositories change in this story (moonblokz-vote and moonblokz-blockchain).
Both sides of every file are read with `git show <ref>:<path>`, never from a
working tree.

    python3 story-6-2-review.gen.py   ->   story-6-2-review.html
"""
import difflib
import json
import html
import os
import subprocess

ROOT = __file__.rsplit("/", 1)[0]
REPOS = {
    "bc": ("moonblokz-blockchain", "story-6-2-reevaluation"),
    "vote": ("moonblokz-vote", "story-6-2-vote-header-check"),
}


def git(repo, *args):
    return subprocess.run(["git"] + list(args), cwd=os.path.join(ROOT, REPOS[repo][0]),
                          capture_output=True, text=True, check=True).stdout


HEADS = {k: v[1] for k, v in REPOS.items()}
BASES = {k: git(k, "merge-base", "origin/main", HEADS[k]).strip() for k in REPOS}
OUT = os.path.join(ROOT, "story-6-2-review.html")
FOOTPRINT_JSON = os.path.join(ROOT, "story-6-2-review.footprint.json")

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
    first, new_body = grab(lines_at(repo, HEADS[repo], path), seg["new"])
    old_body = grab(lines_at(repo, BASES[repo], path), seg["old"])[1] if seg.get("old") else []
    rows = elide_docs(classify(old_body, new_body), keep_docs)
    if squeeze:
        rows = elide_ctx(rows)
    if seg.get("pre"):
        rows = [("el", seg["pre"])] + rows
    return first, rows


def card(c):
    repo, path = c["repo"], c["file"]
    segs = c.get("segs") or [{k: c[k] for k in ("new", "old", "pre") if k in c}]
    rows, first = [], None
    for seg in segs:
        f, r = seg_rows(repo, path, seg, c.get("keep_docs", False), c.get("squeeze", False))
        first = f if first is None else first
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
    caption = "%s/%s:%d" % (REPOS[repo][0], path, first)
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
#
# Rule (skill, "Say what an identifier means"): every invariant, decision,
# risk or requirement number is preceded by its short content; the number is
# only a secondary reference in parentheses or a tooltip.
# ---------------------------------------------------------------------------

STATS = [
    ("story", "6.2", "branch re-evaluation trigger, admissibility, two-stage deviation scoring, vote-header check"),
    ("repos", "2", "moonblokz-vote (1 file) and moonblokz-blockchain (6 files)"),
    ("lines", "+1666 / &#x2212;203", "1213 of the additions are test code"),
    ("tests", "309 &#x2192; 326", "blockchain <code>cargo test</code>; vote 51 &#x2192; 58"),
    ("clippy", "0 &#x2192; 0", "blockchain; vote 7 &#x2192; 0 (pre-existing warnings fixed in review)"),
    ("new unsafe", "0", "Miri <code>init_</code>, <code>chain_heads::</code>, <code>blocks::</code>, <code>lifecycle::</code>, "
                        "<code>branch_value::</code>; vote and mempool <code>init_</code>"),
    ("public API", "+1", "<code>VoteEngine::check_header</code> (vote crate); blockchain additions are <code>pub(crate)</code> or private"),
    ("new state", "+0 B", "a spare <code>flags</code> bit; a <code>#[cfg(test)]</code> field only in tests"),
]

BUDGET = [
    ("production logic", 259, "add"),
    ("doc-comments", 140, "doc"),
    ("test code", 1213, "test"),
    ("comments / blank / attrs", 54, "misc"),
]

RULINGS = [
    ("D1 &#xB7; DEC-152", "One comparison at the end of the admission, over the heads it valued",
     "The places that value a side head hand it up in the same call; nothing is stored. The candidates are the block "
     "judged at intake and the side-branch driver&#x2019;s best admissible valued head (a newly connected branch or the "
     "head a Tier 2 deletion retargets); the higher-ranked one is compared with the active branch once, after the "
     "continuation and the driver, never inside them. The Ready entry and the restart count as places that value heads."),
    ("D2 &#xB7; DEC-153", "A no-op switch seam until the chain-switch story",
     "A win calls <code>switch_toward(head)</code>, which only carries the logging placeholder (and, in tests, records the "
     "target). A win dropped before Story 6.3 resurfaces at the head&#x2019;s next extension or at a restart; no pending "
     "state is kept."),
    ("D3 &#xB7; DEC-154", "Operational admissibility from the window",
     "The chain has matured once the window spans <code>W</code> blocks (<code>S_head &#x2212; S_tail + 1 &#x2265; W</code>); "
     "then a candidate must reach <code>S_tail + W &#x2212; 1</code>; before maturity every connected candidate starts at "
     "genesis and is admissible. No flag. Interaction with the replay-insertion delay: a late normal block at a "
     "deviation&#x2019;s sequence competes once its branch reaches the head&#x2019;s sequence."),
    ("D4 &#xB7; DEC-155", "The branch tie-break drops the creator",
     "Value, then the larger tip, then the lowest tip hash &#x2014; for heads and the continuation&#x2019;s sibling choice "
     "alike. Every head comparison is RAM-only. The Project Lead&#x2019;s revision of the first proposal (a creator read on "
     "a tie)."),
    ("D5 &#xB7; DEC-156", "Vote-header check with pre-credit snapshots",
     "<code>consumed_votes</code> and <code>consumed_votes_from_first_voted_node</code> are the post-interest, pre-credit "
     "votes of the creator and of the originally-top node. The step order stays, so the creator reset still wipes the "
     "credits a creator puts in its own block: no new lever for colluders concentrating votes (AR-003) or for node "
     "0&#x2019;s self-vote (AR-012). A deviation is therefore never worth more than the normal block it replaces "
     "(&#x201C;strictly lower&#x201D; holds by construction, E6-8; a deviation outweighed by its own credits is fixed, "
     "AR-005). Applying the credits after the reset was recommended first and reversed after the risk-register check."),
    ("D6 &#xB7; DEC-157", "Ready intake: header form, branch-independent signatures, verify once",
     "The intake checks the header vote form in every phase. In Ready the creator signature is exact evidence before the "
     "write when the creator&#x2019;s key is the same on every branch that can connect (node 0, or seeded at or below "
     "<code>S_tail</code>). A <code>flags</code> bit marks a verified signature, and the per-block step never verifies it "
     "again. Replaces the earlier no-signature-cache rule (DEC-001)."),
    ("D7 &#xB7; DEC-158", "Short-chain Ready entry goes to the verification-horizon story",
     "A node can go Ready on a short config-bearing chain while a higher window-anchored segment exists (D56). That "
     "segment can never connect, because its missing parents are out of window, so no re-evaluation event occurs for it. "
     "Story 9.7 rules on it, weighing acquisition capture by a forged segment (AR-014)."),
]

DIAGRAMS = [
    ("d-admission", "A Ready receive_block after Story 6.2",
     """flowchart TD
  R["receive_block - Ready"] --&gt; G["tier1_gate: header vote form, every phase"]
  G --&gt;|fails| RJ["Rejected InvalidEvidence"]
  G --&gt; K["creator key branch-independent?"]
  K --&gt;|"yes: verify now"| V["signature"]
  V --&gt;|"Some false"| RJ
  V --&gt;|"Some true"| M["entry marked verified"]
  K --&gt;|no| A["admission as in 6.1"]
  M --&gt; A
  A --&gt;|"head extension or continuation"| D["derive_block: skip a marked signature; vote-header check"]
  D --&gt;|mismatch| RJ2["evidence: refused or deleted"]
  A --&gt;|"side block judged at intake"| J["candidate 1: the admitted slot"]
  A --&gt; F["drive_forward_extension"]
  F --&gt; S["connect_side_branches: candidate 2, best admissible valued head"]
  J --&gt; C["switch_target over both candidates"]
  S --&gt; C
  C --&gt;|"outranks the active branch"| W["switch_toward - no-op until 6.3"]
  C --&gt;|otherwise| E["AcceptedSilently"]
  W --&gt; E""",
     "The intake gains a header-form check (every phase) and, in Ready, an early signature verdict for creators whose "
     "key is the same on every branch; the per-block step skips a signature already verified and checks the vote header "
     "against the parent state. The branch comparison runs once, after both loops, over the admitted slot and the "
     "driver&#x2019;s best; anything no longer a valued, connected, admissible head drops out."),
    ("d-votes", "Per-block vote accumulation and the two header snapshots",
     """flowchart TD
  P["parent state av"] --&gt; I["1 interest to every node"]
  I --&gt; SN["snapshots: consumed_votes = I(av creator); cvffvn = I(av top)"]
  SN --&gt; CR["2 this block's vote credits"]
  CR --&gt; RS["3 creator reset; deviation: top reset"]
  RS --&gt; Q["new state"]""",
     "The header records the creator&#x2019;s (and, for a deviation, the top&#x2019;s) vote between steps 1 and 2, so a "
     "block&#x2019;s own credits never enter its value; step 3 still wipes the credits a block gave its creator and, for a "
     "deviation, the top. Undo restores those two nodes as the interest pre-image of the snapshot, with no credit "
     "subtraction."),
]

API_ROWS = [
    ("<code>VoteEngine::check_header</code>", "fn(&amp;self, &amp;BlockView, bool, impl Fn(u32) -&gt; bool) -&gt; Result&lt;bool, VoteEngineError&gt;",
     "added pub", "The vote-header check: creator value, normal form, the deviation&#x2019;s top and its snapshot, each "
     "judged only where the vote state is authoritative.", "moonblokz-vote lib.rs"),
    ("<code>VoteEngine::apply_block</code> / <code>undo_block</code>", "unchanged signatures", "modified pub",
     "A deviation is recognized by <code>first_voted_node != creator</code>; undo restores the two snapshots without "
     "subtracting credits.", "moonblokz-vote lib.rs"),
    ("<code>branch_value::is_admissible</code>", "fn(u32, u32, u32, u32) -&gt; bool", "added crate",
     "Operational admissibility from the window.", "branch_value.rs"),
    ("<code>branch_value::Rank</code>", "struct, <code>outranks</code>", "modified crate",
     "No <code>creator</code> field: value, size, hash.", "branch_value.rs"),
    ("<code>BlockEntry::is_signature_verified / set_signature_verified</code>, <code>BlockTable::mark_signature_verified</code>",
     "fns on flags bit 5", "added crate", "The verify-once mark.", "blocks.rs"),
    ("<code>NodeInfoState::seed_source_of</code>", "fn(&amp;self, u32) -&gt; Option&lt;u32&gt;", "added crate",
     "Read by the branch-independent-key test.", "node_info.rs"),
    ("<code>Tier1Failure::VoteHeaderForm / CreatorSignatureInvalid</code>", "enum variants", "added crate",
     "The header-form refusal; the intake signature refusal.", "staged_validation.rs"),
    ("<code>classify_block</code>", "-&gt; (ReceiveBlockOutcome, Option&lt;u32&gt;)", "modified crate",
     "Also returns the admitted slot, the first comparison candidate.", "intake.rs"),
    ("<code>ValidationReason::VoteHeaderMismatch</code>", "enum variant", "added crate", "A vote-header mismatch.", "api.rs"),
    ("<code>connect_side_branches</code>", "-&gt; Option&lt;u32&gt;", "modified private", "Returns its best admissible valued head.",
     "api.rs"),
    ("<code>switch_target</code>, <code>switch_toward</code>, <code>consider</code>, <code>head_rank</code>, "
     "<code>active_rank</code>, <code>is_admissible_head</code>, <code>key_is_branch_independent</code>", "private fns",
     "added private", "The comparison, the switch seam, the branch-independent-key rule.", "api.rs"),
    ("<code>Blockchain::last_switch_target</code>", "<code>#[cfg(test)] Option&lt;u32&gt;</code>", "added test-only",
     "What the switch seam received; the chain-switch story removes it.", "api.rs"),
]

AC_ROWS = [
    ("AC1", "The places that value a side head hand it up; one comparison at the end of the admission; the Ready entry "
     "and the restart count.",
     "<code>classify_block</code>, <code>connect_side_branches</code>, <code>receive_block</code>, <code>initialize_from_storage</code>",
     "<code>fr22_side_extension_and_fork_that_outrank_switch</code>, <code>fr22_connected_orphans_and_the_retarget_reach_the_seam</code>, "
     "<code>fr22_ready_entry_and_restart_compare_side_heads</code>, <code>fr22_compares_after_the_continuation</code>"),
    ("AC2", "A head wins only if admissible and it outranks the active branch; the rank (value, size, hash) reads nothing.",
     "<code>switch_target</code>, <code>consider</code>, <code>head_rank</code>, <code>active_rank</code>, <code>Rank</code>",
     "<code>fr22_equal_value_goes_to_the_larger_tip</code>, <code>fr22_tie_goes_to_the_lower_hash_not_the_creator</code>, "
     "<code>fr22_comparison_reads_nothing</code>"),
    ("AC3", "Admissibility derived from the window.", "<code>is_admissible</code>, <code>is_admissible_head</code>",
     "<code>admissibility_follows_the_window</code>, <code>fr22_admissibility_follows_the_w4_window</code>"),
    ("AC4", "The switch seam; the decision observable in tests.", "<code>switch_toward</code>, <code>last_switch_target</code>",
     "every branch-comparison test; direct <code>switch_target</code> cases"),
    ("AC5", "The vote-header check: pre-credit snapshots, judged where authoritative, exact evidence, undo from the "
     "snapshots.",
     "<code>derive_block</code>, <code>check_header</code>, <code>undo_value_for</code>, <code>apply_block</code>",
     "<code>i09_vote_headers_are_verified_at_ready_intake</code>, <code>i09_mismatch_in_the_fr3_pass_is_deleted</code>, the vote "
     "round-trip and <code>check_header</code> tests"),
    ("AC6", "Header form in every phase; intake signature for branch-independent keys; the verified bit.",
     "<code>tier1_gate</code>, <code>tier1_admit</code>, <code>key_is_branch_independent</code>, <code>derive_block</code>, flags bit 5",
     "<code>header_vote_form_is_refused_while_collecting</code>, <code>ready_intake_checks_branch_independent_signatures</code>, "
     "<code>branch_independent_keys_beyond_node_zero</code>, <code>a_verified_block_is_not_verified_again</code>"),
    ("AC7", "Events that cannot raise a side value compare nothing.", "candidate filtering in <code>switch_target</code>",
     "<code>fr22_non_triggers_compare_nothing</code>"),
    ("AC8", "A deviation on the active path rides the ordinary extension step.",
     "<code>derive_block</code> (only the vote-header check is new)", "<code>fr28_two_stage_scoring_end_to_end</code>"),
    ("AC9", "The same decisions in every arrival order.", "&#x2014;",
     "three arrival orders in <code>fr22_connected_orphans_and_the_retarget_reach_the_seam</code>"),
    ("AC10", "The required tests and negative checks.", "&#x2014;",
     "see Tests; negative checks: comparing before the continuation, the old post-credit snapshot definition, the "
     "creator credit subtraction in undo &#x2014; each fails its test"),
    ("AC11", "Gates, Miri, footprint, knowledge base.", "&#x2014;",
     "326 / 58 tests, clippy 0 in both crates, fmt, release, dep-tree, Miri; footprint above; KB in moonblokz-info #37 and #38"),
]

FINDINGS = [
    ("code", "warn", "fixed", "The intake verdict rejected on a missing key verdict too",
     "<code>!= Some(true)</code> treated <code>None</code> as evidence.", "Rejects only <code>Some(false)</code>, marks only "
     "<code>Some(true)</code>."),
    ("code", "warn", "fixed", "A deviation could name a nonexistent first-voted node",
     "In a partial projection the snapshot is not judged, so a block naming node 60000 applied with no penalty.",
     "Refused as an out-of-range node id through <code>check_node_id_in_range</code>, as transaction node ids are."),
    ("tests", "info", "fixed", "Test strength (nine findings)",
     "A vacuous <code>None &lt; Some</code> assertion; a tie expectation computed with the code&#x2019;s own rule; a size case "
     "that could pass because the per-block step refused the other sibling; missing cases (smaller tip, keys seeded at the "
     "tail, a released seed source, deviation deletions in the processing pass, the header form while collecting, direct "
     "<code>switch_target</code>, the vote overflow path); naming.",
     "All added or strengthened; <code>ae0ae3c</code>, <code>8f09171</code>."),
    ("vote crate", "info", "fixed", "Seven pre-existing clippy warnings in moonblokz-vote", "The gates ask for zero.",
     "<code>clippy --fix</code> plus one unused binding; the <code>check_header</code> doc on the context-free normal form."),
    ("KB", "info", "fixed", "Decision-register drift",
     "The switch-seam decision (DEC-153) placed the seam in <code>reconciliation.rs</code>; the interim branch-value "
     "decision (DEC-143) still named 6.2 as an owner.", "moonblokz-info <code>57062b8</code>."),
    ("deferred", "warn", "deferred", "Undo of pre-seed-zone blocks restores unverified snapshots",
     "A window-anchored join judges a node&#x2019;s snapshot only once the node is seeded; a backward walk over such a block "
     "can restore an unverified value or fail with <code>UnreachableInterestState</code>.", "Owner: the chain-switch story (6.3)."),
    ("deferred", "info", "deferred", "Creator id range in a partial projection",
     "Pre-existing; no creator range check exists.", "Owner: the creator-entitlement work in Epic 8 (I-10)."),
    ("dismissed", "info", "dismissed", "&#x201C;Head extensions are verified twice&#x201D;",
     "The diff-only reviewer could not see that the mark is set on the entry before <code>insert_at</code>, and the judge "
     "runs after it.", "Verified in the source; a test now asserts the marked head extension. 25 more dismissed (style, "
     "recorded decisions, unreachable cases)."),
]

V = "src/lib.rs"
API = "src/api.rs"

CARDS = [
    # ---- moonblokz-vote -----------------------------------------------------------
    dict(id="v-doc", repo="vote", file=V, kind="modified", title="Module doc &#x2014; deviation and header snapshots",
         new=dict(start="//! Deviation-block penalty:", end="use core::cmp::Ordering;", extra=-1),
         old=dict(start="//! Deviation-block penalty:", end="use core::cmp::Ordering;", extra=-1),
         keep_docs=True, tags=[("mod", "pre-credit snapshots", "D5, DEC-156"), ("fr", "vote accumulation", "FR37")],
         what="The crate states how a deviation is recognized and where the header snapshots are taken.",
         why="The doc is the contract the blockchain&#x2019;s vote-header check relies on."),
    dict(id="v-apply", repo="vote", file=V, kind="modified", title="<code>apply_block</code>",
         new=dict(start="    pub fn apply_block("), old=dict(start="    pub fn apply_block("), squeeze=True,
         tags=[("mod", "pre-credit snapshots", "D5, DEC-156"), ("fr", "vote accumulation", "FR37"),
               ("fr", "grace-period penalty", "FR47")],
         what="The penalty keys on <code>first_voted_node != creator</code>; the no-op mismatch comment goes; two "
              "<code>if</code>s are collapsed by clippy.",
         why="With pre-credit snapshots a top whose snapshot is 0 can still have received credits in the deviation block; "
             "the old <code>cvffvn &gt; 0</code> test would have let it keep them.",
         scrutiny=("warn", "the penalty runs for every deviation, including <code>cvffvn == 0</code>, and only within "
                   "<code>MAX_NODES</code>; the blockchain refuses an out-of-range first-voted node before this runs."),
         tips={"        let victim = block.first_voted_node();": "A deviation names someone else as the top (FR45).",
               "        if victim != creator && (victim as usize) < MAX_NODES {": "Applies whatever the snapshot; the header was checked first.",
               "        let consumed_from_first_voted_node = block.consumed_votes_from_first_voted_node();": "The old detection, removed."}),
    dict(id="v-undo", repo="vote", file=V, kind="modified", title="<code>undo_block</code>",
         new=dict(start="    /// Applies the exact inverse of [`apply_block`]", end="    }", nth=1),
         old=dict(start="    /// Applies the exact inverse of [`apply_block`]", end="    }", nth=1),
         keep_docs=True, tags=[("mod", "pre-credit snapshots", "D5, DEC-156")],
         what="The victim is the first-voted node of a deviation, carried with its snapshot.",
         why="The same recognition as the forward step, so apply and undo stay inverses.",
         tips={"        let victim = (first_voted != creator_idx && first_voted < MAX_NODES)": "Mirror of apply_block's recognition."}),
    dict(id="v-undo-value", repo="vote", file=V, kind="modified", title="<code>undo_value_for</code>",
         new=dict(start="    /// Computes one node's post-undo accumulated vote"),
         old=dict(start="    /// Computes one node's post-undo accumulated vote"),
         keep_docs=True, tags=[("mod", "pre-credit snapshots", "D5, DEC-156")],
         what="The creator and the victim restore as the interest pre-image of their snapshot, with no credit subtraction; "
              "every other node as before.",
         why="The snapshots precede the credits, and the reset or penalty wiped them; subtracting them again would "
             "underflow or restore a wrong value.",
         scrutiny=("risk", "the early return covers exactly the two overwritten slots; a snapshot the partial projection never "
                   "judged (pre-seed zone) is restored as is &#x2014; deferred to the chain-switch story."),
         tips={"            return Self::undo_growth_value(params, pre_credit);": "Snapshot to pre-interest value; no credits involved.",
               "            _ if node_id == creator_idx => Some(block.consumed_votes()),": "The creator's pre-credit snapshot."}),
    dict(id="v-check", repo="vote", file=V, kind="added", title="<code>check_header</code>",
         new=dict(start="    /// Checks a block's vote header fields"),
         keep_docs=True, tags=[("add", "vote-header check", "AC5, I-09"), ("fr", "staged validation, Tier 3", "FR9")],
         what="The read-only vote-header check: the creator&#x2019;s value, the normal form, the deviation&#x2019;s top and its "
              "snapshot.",
         why="The blockchain calls it before every vote apply; it reads no payload.",
         scrutiny=("warn", "where each rule applies: a node&#x2019;s own value in a complete projection or for a seeded node; "
                   "the top&#x2019;s identity only in a complete projection; the normal form always."),
         tips={"        if (complete || is_seeded(creator)) && block.consumed_votes() != snapshot(creator)? {":
               "The creator's value; the && short-circuits before the snapshot for an unseeded node.",
               "            return Ok(recorded == 0);": "The normal form, context-free (also the intake form).",
               "        if complete && self.top_creator() != Some(first_voted) {": "Only a complete projection knows the top.",
               "        if (complete || is_seeded(first_voted)) && recorded != snapshot(first_voted)? {": "The top's snapshot."}),
    dict(id="v-clippy", repo="vote", file=V, kind="modified", title="Clippy cleanup (review)",
         segs=[dict(new=dict(start="    fn compute_cap_threshold("), old=dict(start="    fn compute_cap_threshold(")),
               dict(new=dict(start="        // Fast path for the capped linear region", end="        }", nth=2),
                    old=dict(start="        // Fast path for the capped linear region", end="        }", nth=2),
                    pre="undo_growth_value"),
               dict(new=dict(start="            let mut best: Option<(u32, u32)> = None;", end="            cursor = best;"),
                    old=dict(start="            let mut best: Option<(u32, u32)> = None;", end="            cursor = best;"),
                    pre="creator_at_rank")],
         squeeze=True, tags=[("mod", "zero-warning gate", "AC11")],
         what="<code>div_ceil</code>, a collapsed <code>if let</code> and a <code>?</code>; behaviour unchanged.",
         why="The gates ask for zero clippy warnings; these predate the story."),
    # ---- moonblokz-blockchain: blocks.rs ------------------------------------------
    dict(id="b-flag", repo="bc", file="src/blocks.rs", kind="modified", title="<code>FLAG_SIGNATURE_VERIFIED</code>",
         segs=[dict(new=dict(start="/// `flags` bit assignment:", end="const FLAG_ON_ACTIVE_CHAIN: u8 = 0b0000_0001;"),
                    old=dict(start="/// `flags` bit assignment:", end="const FLAG_ON_ACTIVE_CHAIN: u8 = 0b0000_0001;")),
               dict(new=dict(start="const FLAG_PAYLOAD_TYPE_MASK: u8", end="const FLAG_SIGNATURE_VERIFIED: u8 = 0b0010_0000;"),
                    old=dict(start="const FLAG_PAYLOAD_TYPE_MASK: u8", end="const FLAG_PAYLOAD_TYPE_MASK: u8 = 0b0001_1000;"))],
         keep_docs=True, tags=[("add", "verify once", "AC6, D6, DEC-157"), ("fr", "+0 B")],
         what="Bit 5 of <code>flags</code> marks a creator signature verified against the block&#x2019;s own ancestry key.",
         why="The verify-once rule needs one bit of state, and the flags byte had three spare.",
         tips={"const FLAG_SIGNATURE_VERIFIED: u8 = 0b0010_0000;": "RAM-only; a new entry starts at 0."}),
    dict(id="b-entry", repo="bc", file="src/blocks.rs", kind="added", title="Entry and table accessors for the bit",
         segs=[dict(new=dict(start="    /// See [`FLAG_SIGNATURE_VERIFIED`].", end="    }", nth=2)),
               dict(new=dict(start="    /// Marks the creator signature of an **already-inserted** block"))],
         keep_docs=True, tags=[("add", "verify once", "AC6, D6")],
         what="Read, set on a not-yet-inserted entry (intake), and mark an inserted one (the per-block step).",
         why="One-way and value-based like the module&#x2019;s other narrow setters; nothing unverifies a block."),
    # ---- branch_value.rs ------------------------------------------------------------
    dict(id="bv-file", repo="bc", file="src/branch_value.rs", kind="modified", title="Rank without the creator; <code>is_admissible</code>",
         new=dict(start="//! `branch_value.rs`", end="#[cfg(test)]", extra=-1),
         old=dict(start="//! `branch_value.rs`", end="#[cfg(test)]", extra=-1),
         keep_docs=True, tags=[("mod", "rank: value, size, hash", "AC2, D4, DEC-155"),
                               ("add", "admissibility from the window", "AC3, D3, DEC-154"), ("fr", "branch value", "FR21")],
         what="<code>Rank</code> is <code>(value, len, Reverse(hash))</code>; <code>is_admissible</code> decides admissibility "
              "from four numbers.",
         why="Both are pure and unit-tested; the blockchain supplies the window.",
         scrutiny=("info", "the arithmetic is done in <code>u64</code>, so no sequence near <code>u32::MAX</code> wraps."),
         tips={"        (self.value, self.len, Reverse(self.hash)) > (other.value, other.len, Reverse(other.hash))": "No creator criterion.",
               "    let matured = u64::from(head) + 1 >= u64::from(tail) + u64::from(w);": "The window has reached W.",
               "    !matured || u64::from(tip) + 1 >= u64::from(tail) + u64::from(w)": "tip >= tail + W - 1."}),
    # ---- node_info.rs / staged_validation.rs / intake.rs -----------------------------
    dict(id="n-seed", repo="bc", file="src/node_info.rs", kind="added", title="<code>seed_source_of</code>",
         new=dict(start="    /// `node_id`'s FR50 seed-source block-table index"),
         keep_docs=True, tags=[("add", "branch-independent keys", "AC6, D6")],
         what="A node&#x2019;s seed-source slot, or the released sentinel; <code>None</code> if unseeded.",
         why="The branch-independent-key test compares that block&#x2019;s sequence with <code>S_tail</code>."),
    dict(id="s-variants", repo="bc", file="src/staged_validation.rs", kind="added", title="Two <code>Tier1Failure</code> variants",
         new=dict(start="    /// FR9 Tier 1 header vote form (Story 6.2 D6", end="    CreatorSignatureInvalid,"),
         keep_docs=True, tags=[("add", "header form, intake signature", "AC6")],
         what="<code>VoteHeaderForm</code> (from the gate) and <code>CreatorSignatureInvalid</code> (from the stateful intake).",
         why="Both map to <code>Rejected(InvalidEvidence)</code>; the cause stays distinguishable in tests."),
    dict(id="s-form", repo="bc", file="src/staged_validation.rs", kind="modified", title="<code>tier1_gate</code> &#x2014; the header vote form",
         new=dict(start="    if block.len() > block_size_limit as usize {", end="        return Err(Tier1Failure::VoteHeaderForm);", extra=1),
         old=dict(start="    if block.len() > block_size_limit as usize {", end="    }"),
         tags=[("mod", "header form", "AC6"), ("fr", "intake checks, Tier 1", "FR9")],
         what="Normal form: no deviation field; deviation form: <code>consumed_votes &#x2264; cvffvn</code>.",
         why="Every valid block satisfies it (the pre-credit snapshots, and the top holding the most votes), so it is exact "
             "evidence in every phase, side blocks included.",
         tips={"        block.consumed_votes() <= block.consumed_votes_from_first_voted_node()": "I(av x) <= I(av top)."}),
    dict(id="i-classify", repo="bc", file="src/intake.rs", kind="modified", title="<code>classify_block</code> returns the admitted slot",
         segs=[dict(new=dict(start="/// Also returns the admitted block's slot", end="///")),
               dict(new=dict(start="pub(crate) fn classify_block<"), old=dict(start="pub(crate) fn classify_block<"))],
         keep_docs=True, squeeze=True, tags=[("mod", "comparison candidates", "AC1, D1, DEC-152")],
         what="Every return becomes a pair; only a Tier 1 admission carries <code>Some(idx)</code>.",
         why="The judged head reaches <code>receive_block</code> without changing <code>tier1_admit</code>&#x2019;s 104 call sites.",
         tips={"        Ok(idx) => (ReceiveBlockOutcome::AcceptedSilently, Some(idx)),": "The first comparison candidate."}),
    # ---- api.rs ---------------------------------------------------------------------
    dict(id="a-state", repo="bc", file=API, kind="modified", title="State: the test-only seam field; a new <code>ValidationReason</code>",
         segs=[dict(new=dict(start="    // block's value on every tail advance (D1), 0 without a window.", end="    // Deliberately no standalone placeholder for:", extra=-1),
                    old=dict(start="    // block's value on every tail advance (D1), 0 without a window.", end="    // Deliberately no standalone placeholder for:", extra=-1)),
               dict(new=dict(start="            (&raw mut (*p).active_branch_value).write(0);", end="        }"),
                    old=dict(start="            (&raw mut (*p).active_branch_value).write(0);", end="        }"), pre="init"),
               dict(new=dict(start="            active_branch_value: 0,", end="        }"),
                    old=dict(start="            active_branch_value: 0,", end="        }"), pre="new"),
               dict(new=dict(start="    /// Block-creator signature invalid against the creator's derived key.",
                             end="    /// A node-transfer / registration transaction signature is invalid.", extra=-1),
                    old=dict(start="    /// Block-creator signature invalid against the creator's derived key.",
                             end="    /// A node-transfer / registration transaction signature is invalid.", extra=-1),
                    pre="ValidationReason")],
         keep_docs=True, tags=[("add", "switch seam", "AC4"), ("add", "vote-header check", "AC5")],
         what="<code>last_switch_target</code> exists only under <code>cfg(test)</code>, written in <code>init</code> and "
              "<code>new</code>; <code>VoteHeaderMismatch</code> is the evidence reason of the vote-header check.",
         why="The firmware layout is unchanged; the chain-switch story removes the field when the switch is observable.",
         tips={"    last_switch_target: Option<u32>,": "Test-only: the last head switch_toward received."}),
    dict(id="a-admit-sig", repo="bc", file=API, kind="modified", title="<code>tier1_admit</code> &#x2014; the intake signature",
         new=dict(start="        if block.sequence() == 0 && self.active_chain_head_idx != NONE_REF {",
                  end="        let idx = self.blocks.next_free_index().ok_or(AdmitError::TableFull)?;"),
         old=dict(start="        if block.sequence() == 0 && self.active_chain_head_idx != NONE_REF {",
                  end="        let idx = self.blocks.next_free_index().ok_or(AdmitError::TableFull)?;"),
         tags=[("mod", "branch-independent signatures", "AC6, D6, DEC-157"), ("fr", "intake checks, Tier 1", "FR9")],
         what="In Ready, the signature of a creator whose key is the same on every branch is verified before the slot is "
              "taken; a definite failure is evidence, a success marks the entry.",
         why="Check first, then write (DEC-019): a forged block in such a creator&#x2019;s name never reaches storage or the "
             "head table, which partly closes eviction of side branches by forged heads (AR-009).",
         scrutiny=("warn", "it also runs for a direct head extension; the mark set here is what makes the judge skip the "
                   "second verification."),
         tips={"            && self.key_is_branch_independent(block.creator())": "RAM-only rule: node 0, or seeded at or below S_tail.",
               "                Some(false) => {": "A definite failure: Rejected(InvalidEvidence).",
               "                None => false,": "No key verdict: nothing judged, nothing marked."}),
    dict(id="a-admit-entry", repo="bc", file=API, kind="modified", title="<code>tier1_admit</code> &#x2014; the entry carries the mark",
         new=dict(after="        if block.sequence() == 0 && self.active_chain_head_idx != NONE_REF {",
                  start="        let mut entry = BlockEntry::new(", end="        self.blocks.insert_at(idx, entry);"),
         old=dict(after="        if block.sequence() == 0 && self.active_chain_head_idx != NONE_REF {",
                  start="        let mut entry = BlockEntry::new(", end="        self.blocks.insert_at(idx, entry);"),
         tags=[("mod", "verify once", "AC6")],
         what="The bit is set on the entry before it is inserted.",
         why="The judge of a head extension runs after <code>insert_at</code>, so it already sees the mark.",
         tips={"            entry.set_signature_verified();": "Before insert_at: the per-block step skips the check."}),
    dict(id="a-derive-sig", repo="bc", file=API, kind="modified", title="<code>derive_block</code> &#x2014; verify once",
         new=dict(start="        // (c) block-creator signature.", end="        let mut derivation = BlockDerivation {", extra=-1),
         old=dict(start="        // (c) block-creator signature.", end="        let mut derivation = BlockDerivation {", extra=-1),
         tags=[("mod", "verify once", "AC6, D6, DEC-157")],
         what="A marked block skips the signature; a successful verification marks it.",
         why="The chain-switch replay and its restore of the original chain will not re-verify, which removes the "
             "re-verification amplifier of forced switch attempts (E6-12).",
         tips={"                Some(true) => {": "Marks the block: its ancestry, hence its key, never changes."}),
    dict(id="a-derive-i09", repo="bc", file=API, kind="added", title="<code>derive_block</code> &#x2014; the vote-header check",
         new=dict(start="        // I-09 (FR9 Tier 3; Story 6.2 D5, DEC-156)", end="        // FR36 creator credit, checked here so the commit tail cannot fail."),
         old=dict(start="        // FR36 creator credit, checked here so the commit tail cannot fail.",
                  end="        // FR36 creator credit, checked here so the commit tail cannot fail."),
         tags=[("add", "vote-header check", "AC5, I-09"), ("fr", "staged validation, Tier 3", "FR9")],
         what="The first-voted node of a deviation must exist; then <code>check_header</code> against the parent state.",
         why="Every block on the active chain now carries verified vote headers &#x2014; the branch values and the undo of "
             "the chain-switch story rely on them.",
         scrutiny=("risk", "placement: after the balance-block seeding (a floor-seeded creator is judged) and before "
                   "<code>commit_block</code>&#x2019;s apply (the engine still holds the parent state); both refusals invert "
                   "the transactions already applied."),
         tips={"            && let Err(reason) = self.check_node_id_in_range(first_voted)": "Review fix: a nonexistent top is evidence.",
               "            .check_header(view, projection.complete, |node| {": "Judged where the projection is complete or the node seeded.",
               "                _ => invalid(ValidationReason::VoteHeaderMismatch),": "Exact evidence; an unparameterized engine stays local."}),
    dict(id="a-keyind", repo="bc", file=API, kind="added", title="<code>key_is_branch_independent</code>",
         new=dict(start="    /// Whether `creator`'s key is the same on every branch that can connect"),
         keep_docs=True, tags=[("add", "branch-independent signatures", "AC6, D6")],
         what="Node 0, the released sentinel, or a seed-source block at or below <code>S_tail</code>.",
         why="Every branch that can connect contains the chain up to <code>S_tail</code> (forks at or below it are deleted, "
             "DEC-125), so such a node has one key on all of them.",
         scrutiny=("risk", "a seed source is always an active-chain block, and the tail release replaces it with the sentinel; "
                   "a stale slot would compare an unrelated block&#x2019;s sequence."),
         tips={"            Some(SEED_SOURCE_RELEASED) => true,": "Seeded below the released tail.",
               "                (Some(source), Some(tail)) => source.sequence() <= tail.sequence(),": "Seeded at or below S_tail."}),
    dict(id="a-receive", repo="bc", file=API, kind="modified", title="<code>receive_block</code> &#x2014; the comparison at the end",
         new=dict(start="        let window = self.active_snake_chain_window().ok();", end="        (outcome, self.next_parent_recovery_call())"),
         old=dict(start="        let window = self.active_snake_chain_window().ok();", end="        (outcome, self.next_parent_recovery_call())"),
         squeeze=True, tags=[("mod", "one comparison per admission", "AC1, D1, DEC-152"), ("fr", "branch re-evaluation", "FR22")],
         what="The admitted slot and the driver&#x2019;s best go to <code>switch_target</code> once, after both loops.",
         why="The continuation can raise the active value between a valuation and the end; a switch inside a loop would "
             "rewrite the table under it.",
         tips={"        let (outcome, admitted) = classify_block(self, &block, window, now);": "Candidate 1.",
               "            driver_best = self.connect_side_branches();": "Candidate 2.",
               "            && let Some(head) = self.switch_target([admitted, driver_best])": "One RAM-only comparison."}),
    dict(id="a-restart", repo="bc", file=API, kind="modified", title="Restart step 6 compares too",
         new=dict(start="        // Story 6.1 AC3: side branches get their Tier 2", end="        let outcome = if self.is_ready() {", extra=-1),
         old=dict(start="        // Story 6.1 AC3: side branches get their Tier 2", end="        let outcome = if self.is_ready() {", extra=-1),
         tags=[("mod", "one comparison per admission", "AC1"), ("fr", "switch seam", "D2, DEC-153")],
         what="Every head the restart driver values went Stored &#x2192; Connected: one comparison follows.",
         why="This is where a win dropped before the chain-switch story resurfaces."),
    dict(id="a-driver", repo="bc", file=API, kind="modified", title="<code>connect_side_branches</code> returns its best",
         new=dict(start="    /// Bounded: each round connects a head or deletes a block, or ends."),
         old=dict(start="    /// Bounded: each round connects a head or deletes a block, or ends."),
         keep_docs=True, squeeze=True,
         tags=[("mod", "comparison candidates", "AC1"), ("fr", "newly connected branch", "FR22 (ii)"),
               ("fr", "retarget after a deletion", "FR21 (v)")],
         what="Each valued head &#x2014; a connected branch or a retarget &#x2014; is offered to <code>consider</code>.",
         why="Filtering by admissibility before choosing keeps an inadmissible top from hiding an admissible runner-up.",
         tips={"                        self.consider(&mut best, head);": "A newly connected branch.",
               "                            self.consider(&mut best, parent);": "The head a Tier 2 deletion retargets."}),
    dict(id="a-compare", repo="bc", file=API, kind="added", title="The comparison and the seam",
         new=dict(start="    /// The FR21 rank of a valued side head", end="    /// A pending side head: Stored, and the lowest Stored block of its branch", extra=-1),
         keep_docs=True,
         tags=[("add", "rank", "AC2"), ("add", "admissibility", "AC3"), ("add", "switch seam", "AC4"),
               ("fr", "branch re-evaluation", "FR22")],
         what="<code>head_rank</code>, <code>active_rank</code>, <code>is_admissible_head</code>, <code>consider</code>, "
              "<code>switch_target</code>, <code>switch_toward</code>.",
         why="The whole re-evaluation decision, RAM-only, with the chain-switch story&#x2019;s entry point.",
         scrutiny=("warn", "<code>head_rank</code> is the filter: Connected and a valued entry. A Stored block, the active "
                   "extension, a merged-away block and a released fork all drop out there."),
         tips={"        if entry.status() != BlockStatus::Connected {": "The candidate filter.",
               "            value: self.chain_heads.branch_value_of(head)?,": "A side value is valid only while the head is Connected (DEC-144).",
               "            value: self.active_branch_value,": "The active value is never an entry (DEC-144).",
               "        rank.outranks(&self.active_rank()?).then_some(head)": "Wins only by outranking the active branch.",
               "            self.last_switch_target = Some(head);": "The test-only observation; the chain-switch story removes it."}),
    dict(id="a-child", repo="bc", file=API, kind="modified", title="The sibling rank follows the new tie-break",
         segs=[dict(new=dict(start="    /// The FR21 rank of a stored child of the head"),
                    old=dict(start="    /// The FR21 rank of a stored child of the head")),
               dict(new=dict(start="    /// The Stored child of the active head the continuation takes next", end="    fn best_stored_child(&self) -> Option<u32> {", extra=-1),
                    old=dict(start="    /// The Stored child of the active head the continuation takes next", end="    fn best_stored_child(&self) -> Option<u32> {", extra=-1),
                    pre="best_stored_child doc")],
         keep_docs=True, tags=[("mod", "rank: value, size, hash", "D4, DEC-155")],
         what="<code>child_rank</code> no longer fills a creator; the read stays, for the value.",
         why="One rank order for heads and siblings; an unreadable sibling still stops the continuation (DEC-151)."),
]

FILE_SECTIONS = [
    ("vote", "src/lib.rs", "+349 / &#x2212;87", "The pre-credit snapshots, <code>check_header</code>, the deviation recognition and undo.",
     ["v-doc", "v-apply", "v-undo", "v-undo-value", "v-check", "v-clippy"]),
    ("bc", "src/api.rs", "+1165 / &#x2212;65", "The intake signature, the vote-header check, the comparison and the seam (most additions are tests).",
     ["a-state", "a-admit-sig", "a-admit-entry", "a-derive-sig", "a-derive-i09", "a-keyind", "a-receive", "a-restart",
      "a-driver", "a-compare", "a-child"]),
    ("bc", "src/blocks.rs", "+36 / &#x2212;1", "The verified bit.", ["b-flag", "b-entry"]),
    ("bc", "src/branch_value.rs", "+48 / &#x2212;27", "The rank and admissibility.", ["bv-file"]),
    ("bc", "src/staged_validation.rs", "+21", "The header form.", ["s-variants", "s-form"]),
    ("bc", "src/intake.rs", "+37 / &#x2212;23", "The admitted slot (tests adapted).", ["i-classify"]),
    ("bc", "src/node_info.rs", "+10", "The seed-source read.", ["n-seed"]),
]

TEST_ROWS = [
    ("fr22_side_extension_and_fork_that_outrank_switch", "api.rs", "side extension and fork reach the seam (AC10.1-2, AC4)",
     "A lower fork does not switch; its extension past the active value does; a fork from #1 does; direct "
     "<code>switch_target</code> cases (valued head, interior block, active head, none)."),
    ("fr22_equal_value_goes_to_the_larger_tip", "api.rs", "tie-break by size (AC10.1)",
     "Equal value: a smaller tip never switches (both hash orders); a larger tip does."),
    ("fr22_tie_goes_to_the_lower_hash_not_the_creator", "api.rs", "tie-break by hash, no creator (AC10.1)",
     "Equal value and size: node 0&#x2019;s tip wins only with the lower hash &#x2014; never by its lower creator id."),
    ("fr22_connected_orphans_and_the_retarget_reach_the_seam", "api.rs",
     "newly connected branches and retargets, in any arrival order (AC10.3-4, AC9)",
     "Two orphans connected in one driver pass: the higher is the target in three arrival orders; a Tier 2 deletion&#x2019;s "
     "retarget onto a heavier parent is the target."),
    ("fr22_ready_entry_and_restart_compare_side_heads", "api.rs", "Ready entry and restart compare (AC10.5, AC10.11)",
     "A join through the processing pass with a heavier side fork reports it; so does the restart, whose rebuild marks the "
     "active blocks."),
    ("fr22_admissibility_follows_the_w4_window", "api.rs", "admissibility on a matured window (AC10.6, AC10.10)",
     "Matured four-block window: a shorter heavier branch waits until it covers the window; the late case after the head "
     "moved on."),
    ("fr22_non_triggers_compare_nothing", "api.rs", "events that cannot raise a side value (AC10.7)",
     "A dropped win stays uncompared through direct and continuation extensions and a tail advance; a 0-valued side block "
     "does not switch."),
    ("fr22_comparison_reads_nothing", "api.rs", "the comparison reads nothing (AC10.8)",
     "A size-and-value tie decided by hash while the active tip&#x2019;s slot fails every read."),
    ("fr22_compares_after_the_continuation", "api.rs", "comparison after the continuation (AC10.13)",
     "A fork outranking the active branch at intake but not after the same admission&#x2019;s continuation does not switch."),
    ("i09_vote_headers_are_verified_at_ready_intake", "api.rs", "vote-header check at Ready intake (AC10.9, AC5)",
     "Seven inconsistent headers refused with nothing stored; the correct deviation accepted; the penalty and reset wipe "
     "the credits it carried."),
    ("i09_mismatch_in_the_fr3_pass_is_deleted", "api.rs", "vote-header check in the processing pass (AC10.9)",
     "A wrong normal value and three deviation cases each deleted by the processing pass; Ready on the valid prefix."),
    ("header_vote_form_is_refused_while_collecting", "api.rs", "header form in every phase (AC6)",
     "Both form violations refused by a collecting node."),
    ("fr28_two_stage_scoring_end_to_end", "api.rs", "two-stage deviation scoring (AC10.10)",
     "An active deviation loses to the late normal block; reversed, it does not win; the all-zero tie pinned for both hash "
     "orders."),
    ("ready_intake_checks_branch_independent_signatures", "api.rs", "intake signature for node 0 (AC10.11, AC6)",
     "Node 0: a forged fork, a forged orphan and a malformed form refused with nothing stored; a good fork marked; node 1 "
     "inside the window not judged."),
    ("branch_independent_keys_beyond_node_zero", "api.rs", "intake signature beyond node 0 (AC10.11, AC6)",
     "A node seeded at <code>S_tail</code> and one with a released source are judged; one seeded inside the window is "
     "not; a head extension and a good orphan are marked."),
    ("a_verified_block_is_not_verified_again", "api.rs", "verify once (AC10.11)",
     "A marked Stored child with a bad signature is promoted unverified; unmarked it is deleted; the freed slot&#x2019;s next "
     "occupant starts unmarked."),
    ("branch_value::admissibility_follows_the_window", "branch_value.rs", "admissibility from the window (AC3)",
     "Before maturity, the matured bound, the first matured window, no overflow."),
    ("deviation_credits_are_wiped_and_undo_restores_from_snapshots", "vote lib.rs", "undo from the snapshots (AC5)",
     "A deviation crediting creator and top: header passes, both wiped, undo restores the pre-state."),
    ("penalty_applies_when_the_first_voted_node_holds_no_vote", "vote lib.rs", "deviation recognition (AC5)",
     "A top at 0 credited in the deviation is still reset; undo restores 0."),
    ("creator_self_credit_round_trips_through_undo", "vote lib.rs", "undo from the snapshots (AC5)",
     "Own-block credit wiped; undo does not subtract it."),
    ("check_header_rejects_each_inconsistent_field", "vote lib.rs", "vote-header check (AC5)",
     "Each rule&#x2019;s mismatch, a deviation counting its own credit, and the partial-projection skip of the top&#x2019;s "
     "identity."),
    ("check_header_skips_unseeded_values_in_a_partial_projection", "vote lib.rs", "where the check applies (AC5)",
     "Unseeded creator not judged; the normal form still is."),
    ("check_header_reports_interest_overflow_only_where_it_judges", "vote lib.rs", "vote-header check errors (AC5)",
     "Overflow is an error where a value is judged, nothing for an unseeded node."),
    ("check_header_requires_parameters", "vote lib.rs", "vote-header check errors (AC5)", "NotParameterized before a configuration."),
]

CHANGED_TESTS = [
    "Twelve Story 6.1 branch-value tests moved to real vote headers (commit <code>b0d6971</code>, green before the check "
    "was switched on): new helpers <code>alt</code>, <code>real_on</code>, <code>resign</code>, <code>votes_for</code>, "
    "<code>vote_snapshot</code>, <code>v</code>; active blocks alternate node 0 and node 1, side blocks keep free values.",
    "<code>rank_orders_by_value_then_size_then_hash</code> replaces the creator-aware rank test.",
    "The eleven <code>classify_block</code> callers in <code>intake.rs</code> tests take <code>.0</code>; the init equivalence "
    "tests name <code>last_switch_target</code>.",
    "moonblokz-vote fixtures use the normal form (<code>first_voted_node = creator</code>).",
]

OPEN = [
    "<b>Chain switch (Story&#xA0;6.3)</b>: implement <code>switch_toward</code> and remove <code>last_switch_target</code>; "
    "skip re-verification of marked blocks in the replay and the restore; decide the undo of pre-seed-zone blocks; rule "
    "on the cheap verification zone being empty while the verification horizon is 0; bound repeated forced attempts by "
    "registered forgers.",
    "<b>Support messages (Story&#xA0;6.4)</b>: the deviation-endorsement formula still assumes every registered node holds "
    "at least one vote (FR12 (a)).",
    "<b>Approval evidence (Stories&#xA0;6.6 / 6.7)</b>: the value of the evidence block (DEC-143), and the rule that only "
    "the deviation&#x2019;s creator extends its branch (I-11).",
    "<b>Ordinary block creation (Story&#xA0;8.3)</b>: building headers with the pre-credit snapshots.",
    "<b>Verification horizon (Story&#xA0;9.7)</b>: Ready on a short chain beside a higher segment (D56, O-013), weighing "
    "acquisition capture by a forged segment (AR-014); admissibility if blocks below <code>S_tail</code> are retained.",
    "<b>Creator entitlement (Epic&#xA0;8)</b>: the creator id range in a partial projection (I-10).",
    "<b>Merge order:</b> moonblokz-vote&#xA0;#4, then moonblokz-blockchain&#xA0;#29, then moonblokz-info&#xA0;#38.",
]

CHECKLIST = [
    "Where <code>check_header</code> judges matches the processing-pass seeding: a floor-seeded creator is judged (the "
    "check runs after the balance-block seeding), an unseeded one is not, and the top&#x2019;s identity only in a complete "
    "projection.",
    "<code>undo_value_for</code>: the early return covers exactly the creator and a deviation&#x2019;s top, and "
    "<code>apply_block</code> overwrote exactly those two slots.",
    "<code>key_is_branch_independent</code>: no path leaves a seed source pointing at a freed or reused slot (the tail "
    "release sets the sentinel; atomic recovery resets the projection).",
    "<code>switch_target</code>: every candidate that is not a valued, Connected, admissible head drops out in "
    "<code>head_rank</code> / <code>consider</code>, including a fork the same admission&#x2019;s tail advance released.",
    "The intake mark is set before <code>insert_at</code>, and nothing clears it short of a new entry; a local failure "
    "after a successful verification leaves a correctly marked Stored block.",
    "The comparison is RAM-only: no storage read on any path from <code>switch_target</code>.",
    "The vote economics are unchanged: the creator reset still wipes own-block credits, so neither colluders concentrating "
    "votes (AR-003) nor node 0&#x2019;s self-vote (AR-012) gains a lever.",
    "Interim behaviour: a win before the chain-switch story is dropped and resurfaces at the head&#x2019;s next extension "
    "or at a restart. Acceptable until then?",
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
    return "".join('<tr><td class="mono">%s</td><td class="mono dim">%s</td><td>%s</td><td>%s</td></tr>'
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


EXTRA_CSS = """
table.fp{max-width:760px}
td.num,th.num{text-align:right;font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
td.grow{color:var(--warn);font-weight:600}td.shrink{color:var(--ok);font-weight:600}td.flat{color:var(--muted)}
"""



# ---------------------------------------------------------------------------
# Two-repository overrides of the page assembly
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


def file_sections(cards):
    out = []
    for repo, rel, badge, role, ids in FILE_SECTIONS:
        name = REPOS[repo][0] + "/" + rel
        out.append('<section class="filesec" id="f-%s"><header class="fh"><h3>%s</h3>'
                   '<span class="badge">%s</span><p>%s</p></header>%s</section>'
                   % (name.replace("/", "-").replace(".", "-"), esc(name), badge, role,
                      "\n".join(cards[i] for i in ids)))
    return "\n".join(out)


BODY = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.2 review</title>
__CSS__
</head>
<body>
<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">Story 6.2 &#xB7; branch re-evaluation trigger, admissibility, two-stage deviation scoring and the vote-header check</p>
    <h1>A side branch is compared with the active branch exactly when its value can have risen, on values the chain now verifies</h1>
    <p class="prose">Three things land together. <b>The re-evaluation trigger:</b> the heads an admission values &#x2014; the
      block judged at intake and the side-branch driver&#x2019;s best &#x2014; are compared once with the active branch at
      the end of the admission, by the branch rank (value, size, hash: the creator criterion is gone) and only if
      operationally admissible; a win reaches a no-op switch seam that the chain-switch story (6.3) fills. <b>The
      vote-header check:</b> every block on the active chain now
      carries verified vote headers &#x2014; post-interest, pre-credit snapshots that make a deviation never worth more than
      the normal block it replaces, and that the vote engine&#x2019;s undo restores from. <b>Ready intake:</b> a header-form
      check in every phase, an early signature verdict for creators whose key is the same on every branch, and a
      &#x201C;verified&#x201D; bit so no block is verified twice.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the two diagrams; then the vote engine &#x2014;
      <a href="#v-check"><code>check_header</code></a>, <a href="#v-apply"><code>apply_block</code></a>,
      <a href="#v-undo-value"><code>undo_value_for</code></a>; then the blockchain intake &#x2014;
      <a href="#s-form">the header form</a>, <a href="#a-admit-sig">the intake signature</a>,
      <a href="#a-keyind"><code>key_is_branch_independent</code></a>, <a href="#a-derive-i09">the vote-header
      check in <code>derive_block</code></a>; last the comparison &#x2014; <a href="#a-receive"><code>receive_block</code></a>,
      <a href="#a-driver"><code>connect_side_branches</code></a>, <a href="#a-compare"><code>switch_target</code></a>.
      The scrutiny boxes sit on the load-bearing ones.</div>
    <p class="prose dim" style="margin-top:14px">Branches against their merge base with <code>origin/main</code>:
      moonblokz-vote <code>__VBASE__</code> &#x2192; <code>__VHEAD__</code> (draft PR #4) and moonblokz-blockchain
      <code>__BBASE__</code> &#x2192; <code>__BHEAD__</code> (draft PR #29), including the code-review patches. The decisions
      landed in the KB ahead of development (moonblokz-info #37: the staged-validation, branch-value,
      re-evaluation, deviation-scoring and vote-accumulation requirements in the PRD, and the seven decisions below); Built cells and the review&#x2019;s register fixes are in moonblokz-info #38. Neither is shown as a
      diff.</p>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">Measured by <code>tools/footprint/footprint.py --base moonblokz-blockchain=main,moonblokz-vote=main</code>
      after the review patches: the <code>moonblokz-node</code> release firmware plus the blockchain&#x2019;s flash and static
      RAM from the footprint probe at the architecture &#xA7;5 defaults (the node does not yet instantiate the blockchain, so
      these are estimates); stack is the Core 1 reservation and the probe&#x2019;s worst-case path per API entry point. The
      node itself is local, uncommitted work, copied unchanged to both sides.</p>
    <div class="scroll"><table class="fp">
      <thead><tr><th>Metric</th><th class="num">Before</th><th class="num">After</th><th class="num">Change</th></tr></thead>
      <tbody>__FOOTPRINT__</tbody></table></div>
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">The seven story decisions were ratified by the Project Lead at create-story (2026-10-20; the
      tie-break, the snapshots and the Ready intake in the form the Project Lead revised them). Each heading carries its
      story label and register number for reference (D1&#x2013;D7, DEC-152..158). The verified bit replaces the earlier
      rule that kept no signature-verification cache (DEC-001).</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">One public addition, in moonblokz-vote. The blockchain&#x2019;s public API is unchanged.</p>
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
    <p class="prose">One BMAD <code>code-review</code> pass, 2026-10-21, three layers on Fable 5.1 &#x2014; Blind Hunter, Edge
      Case Hunter, Acceptance Auditor &#x2014; over both branches and the Built-cell PR. No decision; fifteen patches (all
      applied); two deferred; twenty-six dismissed in triage.</p>
    __FINDINGS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the changed item as a diff against the merge base. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note; an italic <span style="color:var(--faint)">&#x22EF;</span>
      line marks elided doc-comments or an unchanged stretch of a long function. Not carded: the <code>use</code> line that
      imports <code>SEED_SOURCE_RELEASED</code>, the test modules, and the 6.1 test fixtures moved to real vote headers
      (listed under Tests).</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Seventeen new blockchain tests (309 &#x2192; 326) and seven new vote tests (51 &#x2192; 58). Negative
      checks: comparing before the continuation fails <code>fr22_compares_after_the_continuation</code>; the old post-credit
      snapshot definition (DEC-074) in <code>check_header</code> fails <code>i09_vote_headers_are_verified_at_ready_intake</code>; restoring the
      creator&#x2019;s credit subtraction in undo fails two vote tests.</p>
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

  <footer>Generated by <code>story-6-2-review.gen.py</code> from git objects only (<code>git show</code> of each merge base
    and the story branches; no working tree) and the footprint measurement. Re-run it after any change to the branches:
    the code comes from the source, the prose does not.</footer>
</main>
</div>
<div id="tip"></div>
__SCRIPTS__</body>
</html>
"""


def build():
    ids = [c["id"] for c in CARDS]
    assert len(ids) == len(set(ids)), "duplicate card id"
    carded = [i for _, _, _, _, s in FILE_SECTIONS for i in s]
    assert sorted(carded) == sorted(ids), "every card is placed exactly once"
    cards = {c["id"]: card(c) for c in CARDS}
    short = lambda repo, ref: git(repo, "rev-parse", "--short", ref).strip()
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
        ("__VBASE__", BASES["vote"][:7]),
        ("__VHEAD__", short("vote", HEADS["vote"])),
        ("__BBASE__", BASES["bc"][:7]),
        ("__BHEAD__", short("bc", HEADS["bc"])),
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
