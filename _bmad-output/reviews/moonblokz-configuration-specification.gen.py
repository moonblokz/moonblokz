#!/usr/bin/env python3
"""Render configuration-spec.md to a self-contained HTML page with diagrams."""
import io, re, html

SRC = __file__.rsplit("/", 1)[0] + "/moonblokz-info/moonblokz-configuration-specification.md"
DST = __file__.rsplit("/", 1)[0] + "/moonblokz-configuration-specification.html"

# ---------------------------------------------------------------- inline

def slug(text):
    t = re.sub(r"`", "", text).lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t

def inline(s):
    # protect code spans
    spans = []
    def keep(m):
        spans.append(m.group(1))
        return f"\x00{len(spans)-1}\x00"
    s = re.sub(r"`([^`]+)`", keep, s)
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", s)
    def back(m):
        return "<code>" + html.escape(spans[int(m.group(1))], quote=False) + "</code>"
    return re.sub(r"\x00(\d+)\x00", back, s)

def cell(s):
    return inline(s.replace("\\|", "|").strip())

# ---------------------------------------------------------------- diagrams

PAL = {
    "control": "#c2410c", "const": "#b45309", "stack": "#4d7c0f",
    "locals": "#0f766e", "arith": "#1d4ed8", "bit": "#6d28d9",
    "cmp": "#a21caf", "host": "#be123c",
    "mem": "#64748b", "state": "#64748b", "bytes": "#64748b", "frames": "#64748b",
}
GROUPS = [
    (0x01, 0x0F, "control", "Control / return", 0x04),
    (0x10, 0x1F, "const", "Constants", 0x13),
    (0x20, 0x2F, "stack", "Stack", 0x22),
    (0x30, 0x3F, "locals", "Locals / args", 0x32),
    (0x40, 0x4F, "arith", "Arithmetic", 0x46),
    (0x50, 0x5F, "bit", "Bitwise", 0x55),
    (0x60, 0x6F, "cmp", "Comparison", 0x65),
    (0x70, 0x7F, "host", "Host calls", 0x70),
    (0x80, 0x8F, "mem", "Linear memory", -1),
    (0x90, 0x9F, "state", "Persistent state", -1),
    (0xA0, 0xAF, "bytes", "Byte values", -1),
    (0xB0, 0xBF, "frames", "Call frames", -1),
]

def fig(body, caption, width=940, height=400, cls=""):
    return (f'<figure class="dia {cls}">\n<svg viewBox="0 0 {width} {height}" '
            f'role="img" xmlns="http://www.w3.org/2000/svg">\n{body}\n</svg>\n'
            f'<figcaption>{inline(caption)}</figcaption>\n</figure>\n')

def box(x, y, w, h, label, sub="", kind="n"):
    o = f'<rect class="bx bx-{kind}" x="{x}" y="{y}" width="{w}" height="{h}" rx="7"/>'
    if sub:
        o += f'<text class="bl" x="{x+w/2}" y="{y+h/2-4}">{html.escape(label)}</text>'
        o += f'<text class="bs" x="{x+w/2}" y="{y+h/2+13}">{html.escape(sub)}</text>'
    else:
        o += f'<text class="bl" x="{x+w/2}" y="{y+h/2+5}">{html.escape(label)}</text>'
    return o

def arrow(x1, y1, x2, y2, label="", dash=False, lx=None, ly=None):
    d = ' stroke-dasharray="5 4"' if dash else ""
    o = f'<line class="ar" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" marker-end="url(#ah)"{d}/>'
    if label:
        o += (f'<text class="al" x="{lx if lx is not None else (x1+x2)/2}" '
              f'y="{ly if ly is not None else (y1+y2)/2-6}">{html.escape(label)}</text>')
    return o

def d_crates():
    s = []
    s.append('<rect class="zone" x="14" y="34" width="588" height="316" rx="10"/>')
    s.append('<text class="zt" x="26" y="54">no_std · no-alloc · no embassy · no alloc</text>')
    s.append('<rect class="zone zone-b" x="620" y="34" width="306" height="316" rx="10"/>')
    s.append('<text class="zt" x="632" y="54">embassy runtime</text>')

    s.append('<rect class="grp" x="34" y="74" width="228" height="256" rx="8"/>')
    s.append('<text class="zt" x="44" y="94">existing shared crates</text>')
    s.append(box(48, 106, 200, 42, "moonblokz-chain-types", "", "b"))
    s.append(box(48, 158, 200, 42, "moonblokz-crypto-lib", "", "b"))
    s.append(box(48, 210, 200, 42, "moonblokz-storage", "", "b"))
    s.append(box(48, 262, 200, 42, "moonblokz-mempool · -vote", "", "b"))

    s.append(box(320, 82, 262, 56, "moonblokz-blockchain", "owns X: ChainConfigTrait", "a"))
    s.append(box(320, 178, 262, 56, "moonblokz-configuration", "registry · defaults · FR8 state", "hi"))
    s.append(box(320, 274, 262, 56, "moonblokz-vm", "bytecode execution, no domain concepts", "a"))

    s.append(box(650, 82, 246, 56, "moonblokz-node-runtime", "implements ConfigChangeSink", "c"))
    s.append(box(650, 186, 246, 44, "Watch<RadioConfiguration>", "", "d"))
    s.append(box(650, 274, 246, 56, "moonblokz-radio-lib", "tx_scheduler · rx_handler", "c"))

    s.append(arrow(451, 138, 451, 178, "trait seam", dash=True, lx=513, ly=163))
    s.append(arrow(451, 234, 451, 274, "drives", lx=487, ly=259))
    s.append(arrow(320, 104, 262, 126, "depends"))
    s.append(arrow(320, 200, 262, 226, "depends", dash=True, lx=272, ly=196))
    s.append(arrow(650, 100, 584, 100, "owns + calls", lx=618, ly=88))
    s.append('<path class="ar" d="M582 196 H616 V126 H650" marker-end="url(#ah)"/>')
    s.append('<text class="al" x="616" y="152">sink call</text>')
    s.append(arrow(773, 138, 773, 186, "publish on diff", lx=838, ly=166))
    s.append(arrow(773, 230, 773, 274, "subscribe", lx=826, ly=256))
    return fig("".join(s),
               "Crate topology. The dependency gate is the left zone: nothing in it may pull in "
               "`embassy` or `alloc`, which is exactly why the radio transport is injected through "
               "`ConfigChangeSink` rather than imported.", 940, 366)

def d_envelope():
    s = []
    y = 74
    segs = [(30, 92, "count", "u16 LE", "hi"),
            (122, 60, "key", "u8", "e"), (182, 60, "len", "u8", "e"), (242, 116, "value", "len bytes", "e"),
            (358, 60, "key", "u8", "e"), (418, 60, "len", "u8", "e"), (478, 116, "value", "len bytes", "e"),
            (594, 96, "…", "", "e"),
            (690, 220, "content_signature", "SIGNATURE_SIZE, node #0", "sig")]
    for x, w, t, sub, k in segs:
        s.append(f'<rect class="seg seg-{k}" x="{x}" y="{y}" width="{w}" height="56" rx="4"/>')
        s.append(f'<text class="sl" x="{x+w/2}" y="{y+(26 if sub else 32)}">{html.escape(t)}</text>')
        if sub:
            s.append(f'<text class="ss" x="{x+w/2}" y="{y+44}">{html.escape(sub)}</text>')
    s.append(f'<path class="brace" d="M30 {y+70} v10 H686 v-10"/>')
    s.append(f'<text class="cap" x="358" y="{y+104}">content region — boundary derived by walking entries, never a fixed offset</text>')
    s.append(f'<path class="brace" d="M690 {y+70} v10 H910 v-10"/>')
    s.append(f'<text class="cap" x="800" y="{y+104}">trailer</text>')
    s.append('<text class="hd" x="30" y="46">payload_type = 3 payload</text>')
    s.append(f'<text class="note" x="30" y="{y+142}">Truncation, padding and a length that runs past the end are all detectable precisely '
             'because content_end is computed, not read.</text>')
    return fig("".join(s),
               "Chain-config payload envelope (§3.1). Entry order is not semantically significant "
               "but is byte-significant: the signature covers the bytes as written.", 940, 250)

def d_keybyte():
    s = []
    x0, y0, cw = 120, 70, 74
    for i in range(8):
        bit = 7 - i
        k = "hi" if bit == 7 else "e"
        s.append(f'<rect class="seg seg-{k}" x="{x0+i*cw}" y="{y0}" width="{cw-6}" height="52" rx="4"/>')
        s.append(f'<text class="ss" x="{x0+i*cw+(cw-6)/2}" y="{y0-10}">bit {bit}</text>')
    s.append(f'<text class="sl" x="{x0+(cw-6)/2}" y="{y0+32}">form</text>')
    s.append(f'<text class="sl" x="{x0+cw+3*cw+(cw-6)/2}" y="{y0+32}">parameter id (0–126)</text>')
    s.append(f'<text class="cap" x="{x0+(cw-6)/2}" y="{y0+72}">0 = literal · 1 = bytecode</text>')

    ex = [("0x03", "literal, parameter 3", "e"),
          ("0x83", "bytecode, parameter 3", "hi"),
          ("0x00 / 0x80", "invalid (id 0)", "bad"),
          ("0xFF", "multi-byte key escape (reserved)", "bad")]
    for i, (b, t, k) in enumerate(ex):
        y = 172 + i * 42
        s.append(f'<rect class="seg seg-{k}" x="120" y="{y}" width="120" height="30" rx="4"/>')
        s.append(f'<text class="sl" x="180" y="{y+20}">{html.escape(b)}</text>')
        s.append(f'<text class="note" x="258" y="{y+20}">{html.escape(t)}</text>')
    s.append('<text class="note" x="600" y="192">Parameter id 127 is permanently unallocated:</text>')
    s.append('<text class="note" x="600" y="212">its bytecode form 0x7F | 0x80 would be 0xFF</text>')
    s.append('<text class="note" x="600" y="232">and collide with the escape.</text>')
    return fig("".join(s), "Key byte encoding (§3.2).", 940, 356)

def d_tiers():
    s = []
    lanes = [("Tier 1", "chain-config override", 92),
             ("Tier 2", "code-baked default", 186),
             ("Tier 3", "code-baked fallback literal", 280)]
    for name, desc, y in lanes:
        s.append(f'<text class="lane" x="30" y="{y+30}">{name}</text>')
        s.append(box(110, y, 250, 54, desc, "", "a" if y < 280 else "d"))
    s.append(box(430, 92, 170, 54, "evaluate", "fresh fuel budget", "b"))
    s.append(box(430, 186, 170, 54, "evaluate", "fresh fuel budget", "b"))
    s.append(box(680, 140, 200, 60, "accessor returns", "always a value", "hi"))

    s.append(arrow(360, 119, 430, 119, "present"))
    s.append(arrow(360, 213, 430, 213, "absent above"))
    s.append(arrow(600, 110, 680, 155, "Completed"))
    s.append(arrow(600, 204, 680, 175, "Completed"))
    s.append(arrow(515, 146, 515, 186, "OutOfFuel / Trapped", lx=612, ly=170))
    s.append(arrow(515, 240, 515, 280, "OutOfFuel / Trapped", lx=612, ly=264))
    s.append('<path class="ar" d="M360 307 H780 V200" marker-end="url(#ah)"/>')
    s.append('<text class="al" x="560" y="299">constant — cannot fail</text>')
    s.append('<text class="note" x="30" y="356">Each tier starts with a fresh budget: an exhausted budget inherited downward '
             'would make tier 2 dead code whenever fuel was the cause of failure.</text>')
    return fig("".join(s), "Three-tier resolution (§5.1). The last tier is a plain constant, which is what makes every accessor total.", 940, 376)

def d_opmap():
    s = []
    cw, ch, x0, y0 = 44, 26, 96, 62
    s.append('<text class="hd" x="30" y="40">Opcode space — one cell per byte</text>')
    for c in range(16):
        s.append(f'<text class="ss" x="{x0+c*cw+cw/2}" y="{y0-8}">{c:X}</text>')
    for r in range(16):
        s.append(f'<text class="ss" x="{x0-12}" y="{y0+r*ch+17}" text-anchor="end">0x{r:X}_</text>')
        for c in range(16):
            op = r * 16 + c
            kind, col = "none", "#64748b"
            if op == 0x00:
                kind = "never"
            else:
                for lo, hi, key, _l, last in GROUPS:
                    if lo <= op <= hi:
                        col = PAL[key]
                        kind = "alloc" if (last >= 0 and op <= last) else "res"
                        break
            s.append(f'<rect class="op op-{kind}" x="{x0+c*cw}" y="{y0+r*ch}" width="{cw-3}" '
                     f'height="{ch-3}" rx="3" fill="{col}"/>')
    ly = y0 + 16 * ch + 26
    for i, (lo, hi, key, label, last) in enumerate(GROUPS):
        cx, cy = 30 + (i % 4) * 232, ly + (i // 4) * 24
        s.append(f'<rect class="op op-alloc" x="{cx}" y="{cy-10}" width="13" height="13" rx="3" fill="{PAL[key]}"/>')
        s.append(f'<text class="note" x="{cx+20}" y="{cy}">0x{lo:02X}–0x{hi:02X} {label}</text>')
    cy = ly + 3 * 24
    s.append(f'<rect class="op op-alloc" x="30" y="{cy-10}" width="13" height="13" rx="3" fill="#1d4ed8"/>')
    s.append(f'<text class="note" x="50" y="{cy}">allocated</text>')
    s.append(f'<rect class="op op-res" x="150" y="{cy-10}" width="13" height="13" rx="3" fill="#1d4ed8"/>')
    s.append(f'<text class="note" x="170" y="{cy}">reserved inside an allocated group</text>')
    s.append(f'<rect class="op op-none" x="450" y="{cy-10}" width="13" height="13" rx="3" fill="#64748b"/>')
    s.append(f'<text class="note" x="470" y="{cy}">reserved for a future group / unassigned</text>')
    s.append(f'<rect class="op op-never" x="760" y="{cy-10}" width="13" height="13" rx="3" fill="#64748b"/>')
    s.append(f'<text class="note" x="780" y="{cy}">0x00, never allocated</text>')
    return fig("".join(s),
               "Opcode map (§7.2.2). 0x00 stays undefined so that a zero-filled buffer traps on its "
               "first instruction instead of executing.", 940, cy + 26)

def d_lifecycle():
    s = []
    s.append(box(60, 130, 180, 60, "Absent", "no handle", "d"))
    s.append(box(360, 130, 180, 60, "Tentative", "handle, commitment = T", "a"))
    s.append(box(690, 130, 190, 60, "Durable", "locked for chain life", "hi"))
    s.append(arrow(240, 150, 360, 150, "verified content accepted (FR8)", ly=142))
    s.append('<path class="ar" d="M400 190 q -80 70 -160 0" marker-end="url(#ah)"/>')
    s.append('<text class="al" x="322" y="262">discard on FR8 mismatch</text>')
    s.append(arrow(540, 150, 690, 150, "byte-identical check → set-once commit", ly=142))
    s.append('<path class="ar" d="M150 130 q 300 -104 600 0" marker-end="url(#ah)"/>')
    s.append('<text class="al" x="450" y="52">genesis (FR54) — locks directly</text>')
    s.append('<path class="ar" d="M872 190 q 34 44 -8 56 q -40 12 -48 -30" marker-end="url(#ah)"/>')
    s.append('<text class="al" x="812" y="272">second promotion refused</text>')
    s.append('<text class="note" x="60" y="316">One MAX_PAYLOAD_SIZE buffer plus a flag backs all three states: promotion flips the flag over the same bytes, '
             'so tentative and durable are never two different values at once.</text>')
    return fig("".join(s), "Commitment lifecycle (§8.1). There is no edge out of Durable.", 940, 336)

def d_radio():
    s = []
    s.append('<rect class="zone" x="14" y="34" width="452" height="286" rx="10"/>')
    s.append('<text class="zt" x="24" y="54">Core 1 — blockchain task</text>')
    s.append('<rect class="zone zone-b" x="486" y="34" width="440" height="286" rx="10"/>')
    s.append('<text class="zt" x="496" y="54">Core 0 — radio tasks</text>')
    s.append(box(46, 76, 200, 50, "configuration module", "state transition", "a"))
    s.append(box(46, 158, 200, 50, "ConfigChangeSink", "mandatory generic", "b"))
    s.append(box(46, 240, 200, 54, "node runtime impl", "builds snapshot", "c"))
    s.append(box(300, 158, 140, 136, "Watch", "latest value", "d"))
    s.append(box(524, 88, 180, 46, "tx_scheduler", "", "c"))
    s.append(box(524, 156, 180, 46, "rx_handler", "", "c"))
    s.append(box(524, 224, 180, 46, "relay_manager / wait_pool", "", "c"))
    s.append(arrow(146, 126, 146, 158, "calls"))
    s.append(arrow(146, 208, 146, 240))
    s.append(arrow(246, 266, 300, 240, "publish only if changed", lx=300, ly=310))
    s.append(arrow(440, 200, 524, 111, "snapshot"))
    s.append(arrow(440, 214, 524, 179))
    s.append(arrow(440, 228, 524, 247))
    s.append('<text class="note" x="744" y="300">New values apply to</text>')
    s.append('<text class="note" x="744" y="318">decisions taken after</text>')
    s.append('<text class="note" x="744" y="336">the update; scheduled</text>')
    s.append('<text class="note" x="744" y="354">deadlines stand.</text>')
    return fig("".join(s),
               "Radio parameter distribution (§10). The configuration module drives the change; "
               "the transport lives on the firmware side so `embassy-sync` stays out of its dependency graph.",
               940, 372)

def d_rent():
    s = []
    ox, oy, w, h = 90, 60, 780, 200
    s.append(f'<line class="ax" x1="{ox}" y1="{oy+h}" x2="{ox+w}" y2="{oy+h}"/>')
    s.append(f'<line class="ax" x1="{ox}" y1="{oy}" x2="{ox}" y2="{oy+h}"/>')
    s.append(f'<text class="ss" x="{ox-10}" y="{oy+10}" text-anchor="end">rent</text>')
    s.append(f'<text class="ss" x="{ox+w}" y="{oy+h+24}" text-anchor="end">block sequence →</text>')
    s.append(f'<polyline class="pl" points="{ox},{oy+20} {ox+250},{oy+130} {ox+250},{oy+18} {ox+560},{oy+h} "/>')
    s.append(f'<line class="gd" x1="{ox+250}" y1="{oy}" x2="{ox+250}" y2="{oy+h}"/>')
    s.append(f'<text class="al" x="{ox+258}" y="{oy+8}">top-up (permissionless)</text>')
    s.append(f'<circle class="pt" cx="{ox+560}" cy="{oy+h}" r="6"/>')
    s.append(f'<text class="al" x="{ox+570}" y="{oy+h-12}">death_sequence — state simply not replayed</text>')
    s.append(f'<text class="note" x="{ox}" y="{oy+h+56}">remaining = balance_at_topup − (current_sequence − last_topup_sequence) × rate_per_block</text>')
    s.append(f'<text class="note" x="{ox}" y="{oy+h+78}">No per-block transaction: every node derives the same line, and the termination point is known in advance.</text>')
    return fig("".join(s),
               "Rent and termination (§14.4) — the generalization of FR51's custodian fee, which already "
               "discards a UTXO that can no longer pay for its own carry-forward.", 940, 366)

DIAGRAMS = {
    "2-crate-layout-and-dependency-rules": d_crates,
    "3-1-chain-config-payload-envelope": d_envelope,
    "3-2-key-byte-encoding": d_keybyte,
    "5-1-three-tiers": d_tiers,
    "7-2-2-opcode-space": d_opmap,
    "8-1-commitment-states": d_lifecycle,
    "10-2-radio-parameters": d_radio,
    "14-4-state-under-snake-chain-the-rent-model": d_rent,
}

# ---------------------------------------------------------------- block parse

def convert(md):
    lines = md.split("\n")
    out, toc = [], []
    i, n = 0, len(lines)
    pending = None  # diagram to emit after the heading's first paragraph

    def flush_pending():
        nonlocal pending
        if pending:
            out.append(DIAGRAMS[pending]())
            pending = None

    while i < n:
        ln = lines[i]

        if ln.startswith("```"):
            lang = ln[3:].strip()
            i += 1
            buf = []
            while i < n and not lines[i].startswith("```"):
                buf.append(lines[i]); i += 1
            i += 1
            out.append(f'<pre class="code" data-lang="{html.escape(lang)}"><code>'
                       + html.escape("\n".join(buf), quote=False) + "</code></pre>")
            continue

        if re.match(r"^---\s*$", ln):
            out.append('<hr>'); i += 1; continue

        m = re.match(r"^(#{1,4})\s+(.*)$", ln)
        if m:
            flush_pending()
            lvl, txt = len(m.group(1)), m.group(2).strip()
            sid = slug(txt)
            if lvl == 1:
                out.append(f'<h1 id="{sid}">{inline(txt)}</h1>')
            else:
                out.append(f'<h{lvl} id="{sid}">{inline(txt)}</h{lvl}>')
                if lvl in (2, 3):
                    toc.append((lvl, sid, txt))
            if sid in DIAGRAMS:
                pending = sid
            i += 1
            continue

        if ln.strip().startswith("|"):
            tbl = []
            while i < n and lines[i].strip().startswith("|"):
                tbl.append(lines[i].strip()); i += 1
            head = [c for c in tbl[0].strip("|").split("|")]
            align = []
            for c in tbl[1].strip("|").split("|"):
                c = c.strip()
                align.append("right" if c.endswith(":") and not c.startswith(":")
                             else "center" if c.startswith(":") and c.endswith(":") else "left")
            rows = []
            for r in tbl[2:]:
                parts, cur, esc = [], "", False
                for ch_ in r.strip().strip("|"):
                    if esc:
                        cur += "\\" + ch_; esc = False
                    elif ch_ == "\\":
                        esc = True
                    elif ch_ == "|":
                        parts.append(cur); cur = ""
                    else:
                        cur += ch_
                parts.append(cur)
                rows.append(parts)
            t = ['<div class="tw"><table><thead><tr>']
            for j, c in enumerate(head):
                t.append(f'<th class="a-{align[j]}">{cell(c)}</th>')
            t.append("</tr></thead><tbody>")
            for r in rows:
                t.append("<tr>")
                for j, c in enumerate(r):
                    a = align[j] if j < len(align) else "left"
                    t.append(f'<td class="a-{a}">{cell(c)}</td>')
                t.append("</tr>")
            t.append("</tbody></table></div>")
            out.append("".join(t))
            continue

        if re.match(r"^\s*[-*]\s+", ln):
            items = []
            while i < n and re.match(r"^\s*[-*]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*]\s+", "", lines[i])); i += 1
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ul>")
            continue

        if re.match(r"^\s*\d+\.\s+", ln):
            items = []
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                items.append(re.sub(r"^\s*\d+\.\s+", "", lines[i])); i += 1
            out.append("<ol>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ol>")
            continue

        if ln.strip() == "":
            i += 1; continue

        buf = []
        while i < n and lines[i].strip() != "" and not lines[i].startswith(("#", "|", "```", "---")) \
                and not re.match(r"^\s*([-*]|\d+\.)\s+", lines[i]):
            buf.append(lines[i].strip()); i += 1
        out.append(f"<p>{inline(' '.join(buf))}</p>")
        flush_pending()

    return "\n".join(out), toc

# ---------------------------------------------------------------- shell

CSS = """
:root{
 --bg:#fbfaf8; --panel:#ffffff; --ink:#1c1a17; --dim:#5d574e; --line:#e2ddd4;
 --accent:#9a3412; --accent-soft:#fdf0e7; --code-bg:#f4f1ec; --code-ink:#7c2d12;
 --dia-a:#fdf0e7; --dia-b:#f1f3f6; --dia-c:#eef3ee; --dia-d:#f7f4ee; --dia-hi:#fde7cf;
 --dia-stroke:#b8b0a4; --zone:#f4f1ec; --zone-b:#eef1f5;
}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){
 --bg:#16151a; --panel:#1d1c22; --ink:#eae6df; --dim:#a09a91; --line:#33313a;
 --accent:#f0a06a; --accent-soft:#2a211c; --code-bg:#242229; --code-ink:#f0b48a;
 --dia-a:#2a211c; --dia-b:#1f242c; --dia-c:#1e2620; --dia-d:#26242c; --dia-hi:#3a2a1c;
 --dia-stroke:#4b4754; --zone:#201f26; --zone-b:#1b2029;
}}
:root[data-theme="dark"]{
 --bg:#16151a; --panel:#1d1c22; --ink:#eae6df; --dim:#a09a91; --line:#33313a;
 --accent:#f0a06a; --accent-soft:#2a211c; --code-bg:#242229; --code-ink:#f0b48a;
 --dia-a:#2a211c; --dia-b:#1f242c; --dia-c:#1e2620; --dia-d:#26242c; --dia-hi:#3a2a1c;
 --dia-stroke:#4b4754; --zone:#201f26; --zone-b:#1b2029;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
 font:16px/1.62 ui-serif,Georgia,"Iowan Old Style",serif;-webkit-text-size-adjust:100%}
.wrap{display:grid;grid-template-columns:262px minmax(0,1fr);gap:44px;
 max-width:1240px;margin:0 auto;padding:0 26px}
nav{position:sticky;top:0;align-self:start;max-height:100vh;overflow-y:auto;
 padding:34px 0 44px;font-family:ui-sans-serif,system-ui,sans-serif;font-size:12.5px}
nav .nt{font-size:10.5px;letter-spacing:.13em;text-transform:uppercase;color:var(--dim);
 margin:0 0 12px}
nav a{display:block;color:var(--dim);text-decoration:none;padding:3px 0;line-height:1.4}
nav a:hover{color:var(--accent)}
nav a.l3{padding-left:15px;font-size:11.5px;opacity:.86}
main{padding:34px 0 120px;min-width:0}
h1{font-size:34px;line-height:1.18;margin:0 0 6px;letter-spacing:-.015em}
h2{font-size:23px;margin:56px 0 14px;padding-top:22px;border-top:1px solid var(--line);
 letter-spacing:-.01em}
h3{font-size:17.5px;margin:34px 0 10px}
h4{font-size:14.5px;margin:26px 0 8px;font-family:ui-sans-serif,system-ui,sans-serif;
 letter-spacing:.02em;color:var(--dim);text-transform:uppercase;font-size:11.5px}
p{margin:0 0 15px}
h1+p{color:var(--dim);font-size:14px;font-family:ui-sans-serif,system-ui,sans-serif}
hr{border:0;border-top:1px solid var(--line);margin:40px 0;display:none}
ul,ol{margin:0 0 16px;padding-left:22px}
li{margin:0 0 7px}
code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:.855em;
 background:var(--code-bg);color:var(--code-ink);padding:.1em .35em;border-radius:4px}
pre.code{background:var(--code-bg);border:1px solid var(--line);border-radius:9px;
 padding:15px 17px;overflow-x:auto;margin:0 0 20px}
pre.code code{background:none;color:var(--ink);padding:0;font-size:12.8px;line-height:1.62}
strong{font-weight:640}
.tw{overflow-x:auto;margin:0 0 22px;border:1px solid var(--line);border-radius:9px;
 background:var(--panel)}
table{border-collapse:collapse;width:100%;font-family:ui-sans-serif,system-ui,sans-serif;
 font-size:13px}
th,td{padding:8px 12px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
th{background:var(--code-bg);font-weight:620;font-size:11.5px;letter-spacing:.04em;
 text-transform:uppercase;color:var(--dim);white-space:nowrap}
tbody tr:last-child td{border-bottom:0}
td code,th code{font-size:12px}
.a-right{text-align:right}.a-center{text-align:center}
figure.dia{margin:6px 0 26px;padding:16px 16px 8px;background:var(--panel);
 border:1px solid var(--line);border-radius:11px;overflow-x:auto}
figure.dia svg{display:block;width:100%;height:auto;min-width:640px}
figcaption{font-family:ui-sans-serif,system-ui,sans-serif;font-size:12px;color:var(--dim);
 margin-top:10px;line-height:1.5}
svg text{font-family:ui-sans-serif,system-ui,sans-serif}
.bx{stroke:var(--dia-stroke);stroke-width:1.2}
.bx-a{fill:var(--dia-a)}.bx-b{fill:var(--dia-b)}.bx-c{fill:var(--dia-c)}
.bx-d{fill:var(--dia-d)}.bx-hi{fill:var(--dia-hi);stroke:var(--accent);stroke-width:1.6}
.bl{font-size:12.5px;font-weight:600;fill:var(--ink);text-anchor:middle}
.bs{font-size:10.5px;fill:var(--dim);text-anchor:middle}
.ar{stroke:var(--dia-stroke);stroke-width:1.5;fill:none}
.al{font-size:10.5px;fill:var(--dim);text-anchor:middle}
.zone{fill:var(--zone);stroke:var(--line);stroke-width:1}
.zone-b{fill:var(--zone-b)}
.grp{fill:none;stroke:var(--line);stroke-width:1;stroke-dasharray:4 4}
.zt{font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;fill:var(--dim)}
.seg{stroke:var(--dia-stroke);stroke-width:1.2;fill:var(--dia-b)}
.seg-hi{fill:var(--dia-hi)}.seg-e{fill:var(--dia-a)}.seg-sig{fill:var(--dia-c)}
.seg-bad{fill:var(--dia-d)}
.sl{font-size:12px;font-weight:600;fill:var(--ink);text-anchor:middle}
.ss{font-size:10px;fill:var(--dim);text-anchor:middle}
.cap{font-size:11px;fill:var(--dim);text-anchor:middle}
.hd{font-size:11px;letter-spacing:.08em;text-transform:uppercase;fill:var(--dim)}
.note{font-size:11.5px;fill:var(--dim)}
.brace{stroke:var(--dia-stroke);stroke-width:1.2;fill:none}
.lane{font-size:11px;letter-spacing:.06em;text-transform:uppercase;fill:var(--dim)}
.op{stroke:none}
.op-alloc{opacity:.92}.op-res{opacity:.3}.op-none{opacity:.14}.op-never{opacity:.5}
.ax{stroke:var(--dia-stroke);stroke-width:1.2}
.pl{fill:none;stroke:var(--accent);stroke-width:2.2}
.gd{stroke:var(--dia-stroke);stroke-width:1;stroke-dasharray:4 4}
.pt{fill:var(--accent)}
@media(max-width:940px){.wrap{grid-template-columns:1fr;gap:0}
 nav{position:static;max-height:none;border-bottom:1px solid var(--line);padding-bottom:20px}
 main{padding-top:22px}}
"""

def build():
    md = io.open(SRC, encoding="utf-8").read()
    body, toc = convert(md)
    nav = ['<p class="nt">Contents</p>']
    for lvl, sid, txt in toc:
        cls = "" if lvl == 2 else ' class="l3"'
        nav.append(f'<a href="#{sid}"{cls}>{inline(txt)}</a>')
    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MoonBlokz Configuration Module Specification</title>
<style>{CSS}</style>
</head>
<body>
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
<marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7"
 orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="var(--dia-stroke)"/></marker>
</defs></svg>
<div class="wrap">
<nav>{''.join(nav)}</nav>
<main>{body}</main>
</div>
</body>
</html>
"""
    io.open(DST, "w", encoding="utf-8").write(doc)
    print(f"wrote {DST}  ({len(doc)/1024:.1f} KB, {len(toc)} toc entries)")

build()
