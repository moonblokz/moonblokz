#!/usr/bin/env python3
"""Generate a self-contained HTML scope-summary of the BMAD epics & stories.

Reads the planning/implementation artifacts and emits bmad-stories-summary.html
into the repo root. Re-run after sprint-status.yaml changes to refresh statuses.
Every run also projects story / epic completion dates from the git velocity of
the last 21 and 28 days (see the ETA block).
"""
import re
import html
import datetime
import pathlib

ROOT = pathlib.Path(__file__.rsplit("/", 1)[0])
EPICS = ROOT / "_bmad-output/planning-artifacts/epics.md"
STATUS = ROOT / "_bmad-output/implementation-artifacts/sprint-status.yaml"
DEFERRED = ROOT / "_bmad-output/implementation-artifacts/deferred-work.md"
OUT = ROOT / "bmad-stories-summary.html"

epics_text = EPICS.read_text(encoding="utf-8")
status_text = STATUS.read_text(encoding="utf-8")
deferred_text = DEFERRED.read_text(encoding="utf-8") if DEFERRED.exists() else ""

FR_RE = re.compile(r"\bFR\d+")

# ---------------------------------------------------------------- helpers
def inline_md(s):
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`]+?)`", r"<code>\1</code>", s)
    return s

def md_block(text):
    out, in_ul = [], False
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip(" >"):
            if in_ul:
                out.append("</ul>"); in_ul = False
            continue
        if line.startswith("#### "):
            if in_ul: out.append("</ul>"); in_ul = False
            out.append(f"<h4>{inline_md(line[5:])}</h4>")
        elif line.startswith("### "):
            if in_ul: out.append("</ul>"); in_ul = False
            out.append(f"<h4>{inline_md(line[4:])}</h4>")
        elif line.startswith("## "):
            if in_ul: out.append("</ul>"); in_ul = False
            out.append(f"<h3>{inline_md(line[3:])}</h3>")
        elif line.startswith("# "):
            if in_ul: out.append("</ul>"); in_ul = False
            out.append(f"<h3>{inline_md(line[2:])}</h3>")
        elif re.fullmatch(r"\*\([^*]+\)\*", line):
            out.append(f'<p class="cxnote"><em>{inline_md(line[1:-1])}</em></p>')
        elif line.startswith("> "):
            if in_ul: out.append("</ul>"); in_ul = False
            out.append(f'<blockquote class="note">{inline_md(line[2:])}</blockquote>')
        elif line.lstrip().startswith("- "):
            if not in_ul: out.append("<ul>"); in_ul = True
            out.append(f"<li>{inline_md(line.lstrip()[2:])}</li>")
        else:
            if in_ul: out.append("</ul>"); in_ul = False
            out.append(f"<p>{inline_md(line)}</p>")
    if in_ul: out.append("</ul>")
    return "\n".join(out)

def frs_in(text):
    seen = {}
    for m in FR_RE.findall(text):
        seen[m] = True
    return sorted(seen, key=lambda x: int(x[2:]))

def mlabel(num, title, n=36):
    t = f"{num}: {title}"
    t = t.replace("—", "-").replace("→", "->").replace("&", "+")
    t = re.sub(r"[^\x20-\x7E]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > n:
        t = t[:n-1].rstrip() + "..."
    return '"' + t.replace('"', "'") + '"'

# ---------------------------------------------------------------- status
def parse_status(text):
    st = {}
    in_dev = False
    for line in text.splitlines():
        if line.strip().startswith("development_status:"):
            in_dev = True
            continue
        if in_dev:
            m = re.match(r"\s+([a-z0-9][a-z0-9-]*):\s*(backlog|ready-for-dev|in-progress|review|done|optional)\s*(?:#.*)?$", line)
            if m:
                st[m.group(1)] = m.group(2)
    return st

status_map = parse_status(status_text)

def parse_order(text):
    """Story keys in sprint-status order (the execution order), each with the
    comment lines written directly above it (reorder rationale)."""
    order, notes, pending, in_dev = [], {}, [], False
    for line in text.splitlines():
        if line.strip().startswith("development_status:"):
            in_dev = True
            continue
        if not in_dev:
            continue
        st = line.strip()
        if st.startswith("#"):
            pending.append(st.lstrip("# ").strip())
            continue
        m = re.match(r"\s+(\d+)-(\d+)-[a-z0-9-]+:\s*\S+", line)
        if m:
            key = (int(m.group(1)), int(m.group(2)))
            order.append(key)
            if pending:
                notes[key] = " ".join(pending)
        pending = []
    return order, notes

exec_order, exec_notes = parse_order(status_text)
# Stories whose ratified place differs from their line in sprint-status.yaml:
# {story: the story it runs right after}. 11.6 = second half of 11.2 (DEC-629).
RUNS_AFTER = {(11, 6): (11, 2)}
for _k, _prev in RUNS_AFTER.items():
    if _k in exec_order and _prev in exec_order:
        exec_order.remove(_k)
        exec_order.insert(exec_order.index(_prev) + 1, _k)
ORDER_POS = {k: i for i, k in enumerate(exec_order)}

def story_status(en, mn):
    pre = f"{en}-{mn}-"
    for k, v in status_map.items():
        if k.startswith(pre):
            return v
    return "backlog"

def epic_status(en):
    return status_map.get(f"epic-{en}", "backlog")

STATUS_LABEL = {
    "done": "Done",
    "review": "In Review",
    "ready-for-dev": "Ready for Dev",
    "in-progress": "In Progress",
    "backlog": "Backlog",
    "optional": "Optional",
}

# ---------------------------------------------------------------- FR glossary
def parse_fr_glossary(text):
    g = {}
    for m in re.finditer(r"^\|\s*(FR\d+)\s*\|\s*(.+?)\s*\|\s*$", text, re.M):
        g[m.group(1)] = m.group(2).strip()
    return g

# epics.md cites FRs by number only; the labels come from the KB FR/NFR index.
FR_INDEX = ROOT.parent.parent / "moonblokz-info/moonblokz-blockchain-prd-fr-index.md"
fr_glossary = parse_fr_glossary(FR_INDEX.read_text(encoding="utf-8"))

# ---------------------------------------------------------------- coverage map
def parse_coverage(text):
    rows = []
    for m in re.finditer(r"^\|\s*\*\*([^|]+?)\*\*\s*\|\s*([^|]+?)\s*\|\s*$", text, re.M):
        rows.append((m.group(1).strip(), m.group(2).strip()))
    return rows

coverage = parse_coverage(epics_text)

# ---------------------------------------------------------------- epics/stories
epic_re = re.compile(r"^## Epic (\d+):\s*(.+)$", re.M)
story_re = re.compile(r"^### Story (\d+)\.(\d+):\s*(.+)$", re.M)

def split_sections(text, header_re):
    ms = list(header_re.finditer(text))
    out = []
    for i, m in enumerate(ms):
        start = m.end()
        end = ms[i+1].start() if i + 1 < len(ms) else len(text)
        out.append((m, text[start:end]))
    return out

def grab_line(prefix, block):
    m = re.search(r"^" + prefix + r"\s+(.+)$", block, re.M)
    return m.group(1).strip().rstrip(",. ") if m else ""

def parse_scenarios(ac):
    toks = re.split(r"\*\*(Given|When|Then|And)\*\*", ac)
    it = iter(toks[1:])
    steps = []
    for kw, txt in zip(it, it):
        txt = " ".join(txt.split())
        note = ""
        m = re.search(r"\s>\s+(?=\*\*)", txt)
        if m:
            note, txt = txt[m.end():], txt[:m.start()]
        steps.append((kw, txt, note))
    scenarios, cur = [], []
    for kw, txt, note in steps:
        if kw == "Given" and cur:
            scenarios.append(cur); cur = []
        cur.append((kw, txt, note))
    if cur:
        scenarios.append(cur)
    return scenarios

EPIC_SHORT = {
    1: "Foundation", 2: "Mempool", 3: "Vote Engine", 4: "Block Intake",
    5: "Lifecycle", 6: "Branch / Switch", 7: "Tx Processing", 8: "Block Creation",
    9: "Retention", 10: "Queries", 11: "Observability", 12: "Node / Sim / Testnet",
    13: "First Release", 14: "ESP32-S3 / Sleep", 15: "Bluetooth / App", 16: "Outdoor Prep",
}
# Epics with a goal and a story outline only: no size forecast and no dates until
# their epic-start pass (much of the work is not Rust: hardware, app, docs).
OUTLINE_EPICS = {13, 14, 15, 16}
NOTES_HEAD = "**Notes for the epic start**"

epics = []
for m, body in split_sections(epics_text, epic_re):
    en = int(m.group(1)); etitle = m.group(2).strip()
    story_sections = split_sections(body, story_re)
    sm0 = story_re.search(body)
    desc_block = body[:sm0.start()] if sm0 else body
    frs_line_m = re.search(r"^\*FRs covered:\s*(.+)$", desc_block, re.M)
    epic_frs_raw = frs_line_m.group(1) if frs_line_m else ""
    epic_frs = frs_in(epic_frs_raw.split("Relevant")[0])
    if frs_line_m:
        desc_block = desc_block[:frs_line_m.start()] + desc_block[frs_line_m.end():]
    epic_notes = ""
    if NOTES_HEAD in body:  # follows the last story in epics.md, belongs to the epic
        epic_notes = body[body.index(NOTES_HEAD) + len(NOTES_HEAD):].strip()
        story_sections = split_sections(body[:body.index(NOTES_HEAD)], story_re)
    paras = [p.strip() for p in desc_block.strip().split("\n\n") if p.strip()]
    stories = []
    for sm, sbody in story_sections:
        mn = int(sm.group(2)); stitle = sm.group(3).strip()
        ac_idx = sbody.find("**Acceptance Criteria:**")
        userstory = sbody[:ac_idx] if ac_idx >= 0 else sbody
        ac = sbody[ac_idx + len("**Acceptance Criteria:**"):] if ac_idx >= 0 else ""
        persona = grab_line(r"As an?", userstory)
        want = grab_line(r"I want", userstory)
        sothat = grab_line(r"So that", userstory)
        # Stories without settled ACs carry a scope text instead of a user story.
        outline = "" if (want or ac) else re.sub(r"^\s*-{3,}\s*$", "", sbody, flags=re.M).strip()
        stories.append({
            "outline": outline,
            "story_notes": "" if outline else "\n".join(l for l in userstory.splitlines() if l.startswith(">")),
            "en": en, "mn": mn, "num": f"{en}.{mn}", "title": stitle,
            "persona": persona, "want": want, "sothat": sothat,
            "scenarios": parse_scenarios(ac),
            "frs": frs_in(sbody),
            "status": story_status(en, mn),
        })
    # Execution order (sprint-status), not epics.md numbering: e.g. 6.8 runs before 6.0.
    stories.sort(key=lambda st: (ORDER_POS.get((st["en"], st["mn"]), 10**6), st["mn"]))
    epics.append({
        "en": en, "title": etitle, "short": EPIC_SHORT.get(en, f"Epic {en}"),
        "paras": paras, "notes": epic_notes, "frs": epic_frs, "status": epic_status(en),
        "stories": stories,
    })

all_stories = [s for e in epics for s in e["stories"]]
counts = {"done": 0, "review": 0, "in-progress": 0, "ready-for-dev": 0, "backlog": 0}
for s in all_stories:
    counts[s["status"]] = counts.get(s["status"], 0) + 1

# ---------------------------------------------------------------- complexity
import sys, math, statistics
sys.path.insert(0, str(ROOT))
import bmad_complexity  # git + story-file measurements

SIZES = ["XS", "S", "M", "L", "XL"]
SIZE_COLOR = {"XS": "#86b6ef", "S": "#5598e7", "M": "#2a78d6", "L": "#1c5cab", "XL": "#104281"}
SIZE_Z = [(-0.9, "XS"), (-0.3, "S"), (0.35, "M"), (0.9, "L")]  # upper z bound -> size

# Remaining stories: size forecast by reference class (analog = the measured stories
# it most resembles), with the drivers that set the size. Reviewed by hand; edit here.
FORECAST = {
    (6, 9):  ("S",  ["6.17", "5.11"], "Storage-trait szétválasztása (két backend), a blockchain test double-jei, node boot; három repó, de egyenes vonalú átvezetés."),
    (6, 10): ("S",  ["5.13", "6.11"], "Genesis-predikátum Tier 1-ben és az FR3 pass genesis-ágain; kevés új kód, sok határeset-teszt."),
    (6, 12): ("L",  ["6.8", "6.2"],   "Változik az aláírás-preimage (chain-types + minden signer/verifier hívóhely), twin-detektálás az intake-ben, FR22 hold, FR40 disputed flag, FR57 guard."),
    (6, 13): ("XL", ["6.6", "6.7"],   "Új rádió-üzenettípus (0x0A TwinVote) + relay, twin evidence blokk (payload_type 5) építése és Tier 3 / FR3 validálása, aggregált verdikt, W-blokkos kizárás a vote crate-ben visszafordíthatóan. Bontás-jelölt."),
    (7, 1):  ("L",  ["6.11", "6.8"],  "A hat projekció egységes felülete, UTXO-cím/érték cache, DEC-196 bemeneti aláírás-preimage (wire-szintű változás), NFR5 batch ≡ inkrementális bizonyítás."),
    (7, 2):  ("XL", ["6.6", "6.3"],   "FR36 kreditálás + mined_amount ellenőrzés, három vote-crate módosítás (kredit-cap, liveness-kredit, late-node kizárás), mind visszafordítható az FR23 walkban; config-encoder figyelmeztetések. Bontás-jelölt."),
    (7, 3):  ("L",  ["4.3", "6.5"],   "Ötkimenetű FR14 osztályozás, díjpolitika (FR56), anchor alsó korlát, #0 no-self-vote, UTXO-távolság szigorítása, blokkméret-korlát; sok szabály, sok teszt."),
    (7, 4):  ("L",  ["6.5", "5.12"],  "Mempool-meghajtás forward / switch / restore hookokkal, „verified” bit a mempool crate-ben; a konszenzus-releváns aláírás-skip kulcs-azonossági feltétellel."),
    (7, 5):  ("M",  ["6.11"],         "FR15 újraértékelés minden láncváltáskor + a szándékosan nem determinisztikus FR13 addendum."),
    (7, 6):  ("M",  ["6.1"],          "u64 futó összeg pontos FR23-inverzzel, a 6.4-es stub cseréje, joiner-ekvivalencia teszt, nem szolgálható pozíció jelzése."),
    (8, 1):  ("XS", ["5.13"],         "Tier-1 u32::MAX elutasítás + kreátor-oldali plafon; kicsi, jól körülhatárolt."),
    (8, 2):  ("S",  ["5.2"],          "Bináris jogosultsági döntés + Algorithm 5 prefix; csak olvasó logika a creator-order felett."),
    (8, 3):  ("XL", ["6.6", "6.7"],   "A teljes blokk-létrehozás: triggerek, determinisztikus szelekció, tartalomosztály, fejléc (DEC-156), közös elfogadási út, inbound pacing (Deferred), tiszta slotok (6.7 D8), evidence-blokk integráció."),
    (8, 4):  ("L",  ["4.4", "6.0"],   "Öt határidő egy ütemezőben (parent-recovery átköltöztetése, replenishment, deviation-replay pacing) és az AR4 NextCall; minden korábbi tick-út átírása."),
    (8, 5):  ("XL", ["6.4", "6.6"],   "Grace-ütemezés E-origóval (DEC-186/203), config ID 31, testvér-deviáció p−1-en (DEC-200), grace_admits + support-emisszió új TickOutcome-variánssal, tiszta-slot kölcsönhatás; a 7.6-ra vár."),
    (9, 2):  ("L",  ["5.9"],          "FR49 detektálás + egylépéses ütemezés, tartalom-reprodukáló hívás a configuration crate-ben, intake + FR3 validálás, off-chain osztályozás pontossága (6.6 review)."),
    (9, 3):  ("XL", ["6.6"],          "seed_source_sequence konverzió (DEC-169), tail-imminent trigger, kanonikus bonus-pack, NodeInfo-snapshot szemantika, byte-szintű validálás kreátor- és validátor-oldalon + FR3 pass."),
    (9, 4):  ("M",  ["6.11"],         "Csak kapuzó feltétel a 9.3 gépezete felett + tiszta-slot kizárás."),
    (9, 5):  ("L",  ["6.8", "9.1"],   "Carry-forward építés + (i)–(v) validálás, custodian-fee, vote-semlegesség a vote crate-ben, FR3 validálás."),
    (9, 6):  ("M",  ["4.4"],          "Determinisztikus egyág-kilakoltatás block-table nyomás alatt; flag-alapú védelem (DEC-206)."),
    (9, 7):  ("M",  ["6.11"],         "Nagy része már a 6.14-ben (DEC-204/208); marad a switch-bound, a DEC-188 head-eviction és a DEC-193 következő-rangú újrapróba."),
    (10, 1): ("M",  ["5.12"],         "Query-szerződés + FR40 (aktív lánc + mempool), final / disputed flag (6.12-függés)."),
    (10, 2): ("M",  ["5.12"],         "Egyenleg + cím-UTXO lista (cím-feloldás storage-olvasással), korlátos válasz."),
    (10, 3): ("S",  ["5.2"],          "Blokk-lekérés sequence / hash szerint az aktív láncon; meglévő storage-olvasásra épül."),
    (10, 4): ("M",  ["6.11"],         "FR43 csere, nem determinisztikus választás, kérő-LRU (DEC-189), mempool-iterátor."),
    (10, 5): ("S",  ["5.1"],          "Vékony FR14-burok, kimenetek átformálása Created / Held / Rejected-re."),
    (11, 1): ("M",  ["5.11"],         "defmt sink + feature-kapu három crate-ben; zero-cost bizonyítás binárisméret-méréssel."),
    (11, 2): ("L",  ["11.1", "6.15"], "A katalógus node-, blokk-, ág- és hibarekordjai (1, 3–6, 8–16, 31, 32), típusos hibaokok az ítéletekben minden buildben (DEC-644), rekordonként teszt mutánssal; plusz két viselkedésjavítás az újraindításnál (DEC-646, DEC-647)."),
    (11, 3): ("XS", ["5.13"],         "Nagyrészt kész (prng.rs, mempool sub-seed); formalizálás és tesztek."),
    (11, 4): ("L",  ["5.10"],         "Replay harness az FR63 teljes eseménylistájára (újraindítás és lekérdezések is), minden mezőt összevető közös teszt-segéd (DEC-632), a 11.3 seed-tesztjei."),
    (11, 5): ("M",  ["12.5", "6.17"], "cfg-guard teszt öt crate forrásán (DEC-634) és board ↔ host digest-egyezés a benchben öt új menettel (DEC-633); a logolás időmérése a 11.1-ből. A szimulátorba építés a 12.11-ben van (DEC-612)."),
    (11, 6): ("L",  ["11.1", "6.15"], "A 11.2 második fele: a 17–30. és 33. rekord (blokk-létrehozás, support, twin, tranzakció, mempool, vote), a próbák trace-kerete, záró teszt mind a 33 rekordra; a típusos hibaokok már a 11.2-ben elkészülnek."),
    (11, 7): ("S",  ["6.18"],         "12 repó összevonása történettel együtt, viselkedésváltozás nélkül: kevés új Rust-sor, de sok script-, útvonal- és KB-átírás, új footprint-alapvonal és nyilvános kezdőlap. A Rust-churn alábecsüli a munkát."),
    (12, 6): ("L",  ["12.1"],         "Rádió és NextCall-ciklus a node-ban, SendSupport, a lánc rádióbeállításainak átadása (ID 11–19), memória újramérése a rádióval; a rádió-könyvtár hibáit a 12.16 javította, az interfésze és a memóriaigénye előtte, a 12.17-ben rendeződik."),
    (12, 7): ("M",  ["12.1"],         "Félbemaradt genesis helyreállítása és a kulcsok törlése a memóriából; jól körülhatárolt."),
    (12, 8): ("M",  ["7.5"],          "Szavazati célpont a rádiós megfigyelésekből; a szabály a create-story-n dől el."),
    (12, 9): ("L",  ["10.1"],         "Válaszoló helyi interfész: tranzakció és regisztráció összeállítása és aláírása a node-on, kívül aláírt tranzakció átvétele, lekérdezések."),
    (12, 10): ("M", ["10.2"],         "Feature-kapus olvasás: mempool, oldalágak, szavazatok, következő kreátor; több crate, de csak olvasás."),
    (12, 11): ("XL", ["12.1"],        "Az igazi node-runtime a szimulátor minden node-jában, időkezelő, automatikus genesis és regisztráció, gyors tesztkonfiguráció, a rádiós terhelés igazolása. Bontás-jelölt."),
    (12, 12): ("L", ["12.3"],         "Egyedi USB-azonosító, több board-ot kezelő eszköz, első teljes futás 4 node-dal; a 12.16-ból ide kerül a vétel igazolása két board-on és a megkezdett csomag kivárása (DEC-688, DEC-691). A munka nagy része Python és hardver, ezt a Rust-churn alábecsüli."),
    (12, 13): ("L", ["11.2"],         "Node-nézet: lánc, blokktartalom, oldalágak, mempool, egyenlegek, szavazatok; hálózati áttekintő. Sok felületi kód."),
    (12, 14): ("M", ["10.5"],         "Kézi és véletlenszerű tranzakciók állítható ütemmel, összeggel és típussal, ismételhető seeddel."),
    (12, 16): ("M", ["12.4"],         "A teljes radio-lib átnézése és a talált hibák javítása, köztük a clippy-hibák és az add_block_with pánikja; a méret a találatok számától függ."),
    (12, 17): ("M", ["12.4"],         "Külső interfész és pufferméretek (ma számítás szerint kb. 57 KB): feldolgozási eredmény üzenet nélkül, tele sor kezelése, hash a blokk-kérésben (E10-6), AR-024, a hiányzó csomagok 60–120 s-os várakozása (12.18). Helyet is csinál (DEC-678): a relay manager helyben építése (64 KB verem helyett 26,5 KB), kb. 28 KB-tal kisebb pufferek, szimulátoros igazolással. API-változás, a szimulátort is érinti; a scope a becslés óta nőtt, felfelé bizonytalan."),
    (12, 15): ("L", ["9.5"],          "Komplex (UTXO) tranzakciók az interfészben, a generátorban és a hardveren, plusz a záró futás."),
}

open_keys = {(s["en"], s["mn"]) for s in all_stories if s["status"] in ("review", "in-progress")}
cx_rows = bmad_complexity.collect(open_keys)
measured_keys = [(s["en"], s["mn"]) for s in all_stories
                 if s["status"] in ("done", "review") and "doc_lines" in cx_rows.get((s["en"], s["mn"]), {})]
L1 = math.log1p
CX_DIMS = [("rs", lambda r: L1(r["rs"])), ("tests", lambda r: L1(r["tests"])),
           ("findings", lambda r: L1(r["findings"])), ("acs", lambda r: r["acs"]),
           ("doc", lambda r: L1(r["doc_lines"]))]
ref_keys = [k for k in measured_keys if k not in bmad_complexity.MECHANICAL]
cx_stats = {}
for name, f in CX_DIMS:
    vals = [f(cx_rows[k]) for k in ref_keys]
    cx_stats[name] = (statistics.mean(vals), statistics.pstdev(vals) or 1.0)

def cx_z(k):
    r = cx_rows[k]
    dims = [(n, f) for n, f in CX_DIMS if not (n == "rs" and k in bmad_complexity.MECHANICAL)]
    return statistics.mean((f(r) - cx_stats[n][0]) / cx_stats[n][1] for n, f in dims)

def size_of(z):
    for bound, sz in SIZE_Z:
        if z < bound:
            return sz
    return "XL"

def pts(z):
    return max(0, min(100, round(50 + 20 * z)))

cx = {}  # (en, mn) -> dict(size, points, kind, ...)
for k in measured_keys:
    z = cx_z(k)
    cx[k] = {"kind": "measured", "z": z, "size": size_of(z), "points": pts(z), **cx_rows[k]}

def _q(vals, p):
    v = sorted(vals)
    if not v:
        return 0
    i = (len(v) - 1) * p
    lo = math.floor(i); hi = math.ceil(i)
    return v[lo] + (v[hi] - v[lo]) * (i - lo)

class_stats = {}
for sz in SIZES:
    ks = [k for k in ref_keys if cx[k]["size"] == sz]
    class_stats[sz] = {
        "n": len(ks),
        "rs_med": _q([cx[k]["rs"] for k in ks], .5), "rs_lo": _q([cx[k]["rs"] for k in ks], .25),
        "rs_hi": _q([cx[k]["rs"] for k in ks], .75),
        "tests_med": _q([cx[k]["tests"] for k in ks], .5),
        "find_med": _q([cx[k]["findings"] for k in ks], .5),
        "pts_med": _q([cx[k]["points"] for k in ks], .5),
    }
for s in all_stories:
    k = (s["en"], s["mn"])
    # A story closed without a dev-story (11.3, DEC-630) has nothing measured or left.
    if k in cx or k not in FORECAST or s["status"] == "done":
        continue
    sz, analog, why = FORECAST[k]
    cs = class_stats[sz]
    cx[k] = {"kind": "forecast", "size": sz, "points": round(cs["pts_med"]), "analog": analog,
             "why": why, "rs": cs["rs_med"], "rs_lo": cs["rs_lo"], "rs_hi": cs["rs_hi"]}
missing_forecast = [s["num"] for s in all_stories
                    if (s["en"], s["mn"]) not in cx and s["status"] != "done"]

# ---------------------------------------------------------------- ETA
# Velocity = story-attributed Rust churn per calendar day over the last 21 and 28
# days, by commit author date (mechanical moves excluded, as in the weighted
# progress). Remaining work = the forecast churn band (class p25 / median / p75)
# minus what an open story already committed. Stories run one at a time in
# sprint-status order, so a story's ETA is today + cumulative remaining / velocity.
NOW = datetime.datetime.now().astimezone()
TODAY = NOW.date()
VEL_WINDOWS = (21, 28)

def _churn_in(days):
    lo = TODAY - datetime.timedelta(days=days)
    tot = 0.0
    for k, r in cx_rows.items():
        if k in bmad_complexity.MECHANICAL:
            continue
        tot += sum(v for d, v in r.get("rs_days", {}).items()
                   if lo < datetime.date.fromisoformat(d) <= TODAY)
    return tot

def _completed_at(k):
    r = cx_rows.get(k, {})
    if r.get("merged"):
        return datetime.datetime.fromisoformat(r["merged"])
    if r.get("last"):
        return datetime.datetime.fromisoformat(r["last"] + "T12:00:00").astimezone()
    return None

done_at = {(s["en"], s["mn"]): _completed_at((s["en"], s["mn"]))
           for s in all_stories if s["status"] == "done"}
vel = {w: _churn_in(w) / w for w in VEL_WINDOWS}
v_exp = statistics.mean(vel.values())
v_fast, v_slow = max(vel.values()), min(vel.values())
n_recent = sum(1 for t in done_at.values() if t and t > NOW - datetime.timedelta(days=max(VEL_WINDOWS)))
weekly = []
for i in range(max(VEL_WINDOWS) // 7):
    hi_d = TODAY - datetime.timedelta(days=7 * i)
    lo_d = hi_d - datetime.timedelta(days=7)
    ch = sum(v for k, r in cx_rows.items() if k not in bmad_complexity.MECHANICAL
             for d, v in r.get("rs_days", {}).items() if lo_d < datetime.date.fromisoformat(d) <= hi_d)
    fin = [k for k, t in done_at.items() if t and lo_d < t.date() <= hi_d]
    weekly.append((lo_d + datetime.timedelta(days=1), hi_d, ch, sorted(fin, key=lambda k: done_at[k])))

eta = {}  # (en, mn) -> dict(lo, exp, hi dates, rem churn band)
cum = [0.0, 0.0, 0.0]
eta_default = []
for k in exec_order:
    st_ = next((s for s in all_stories if (s["en"], s["mn"]) == k), None)
    if not st_ or st_["status"] == "done" or k[0] in OUTLINE_EPICS:
        continue
    sz = FORECAST.get(k, ("M",))[0]
    if k not in FORECAST:
        eta_default.append(st_["num"])
    cs = class_stats[sz]
    spent = cx_rows.get(k, {}).get("rs", 0)
    rem = [max(0.0, cs[q] - spent) for q in ("rs_lo", "rs_med", "rs_hi")]
    cum = [c + r for c, r in zip(cum, rem)]
    if v_slow > 0:
        eta[k] = {"rem": rem, "cum": list(cum), "lo": TODAY + datetime.timedelta(days=cum[0] / v_fast),
                  "exp": TODAY + datetime.timedelta(days=cum[1] / v_exp),
                  "hi": TODAY + datetime.timedelta(days=cum[2] / v_slow)}

def epic_eta(e):
    ks = [(s["en"], s["mn"]) for s in e["stories"]]
    open_ks = [k for k in ks if k in eta]
    if open_ks:
        return {"open": len(open_ks), "rem": sum(eta[k]["rem"][1] for k in open_ks),
                **{q: max(eta[k][q] for k in open_ks) for q in ("lo", "exp", "hi")}}
    ts = [done_at.get(k) for k in ks]
    if ks and all(ts):
        return {"open": 0, "done": max(ts).date()}
    return None

def fmt(n):
    return f"{round(n):,}".replace(",", " ")

def dfmt(d):
    return f'{d.isoformat()} ({["H", "K", "Sze", "Cs", "P", "Szo", "V"][d.weekday()]})'

# ---------------------------------------------------------------- diagrams
MERMAID_STATUS_CLASSDEF = (
    "classDef done fill:#d1f0d1,stroke:#1a5e1a,color:#0c3b0c;\n"
    "classDef review fill:#fff3cd,stroke:#b76e00,color:#5c3a00;\n"
    "classDef inprogress fill:#e8f0fa,stroke:#0066cc,color:#063a73;\n"
    "classDef ready fill:#ede4fb,stroke:#6b3fb5,color:#3a1f66;\n"
    "classDef backlog fill:#f0f0f2,stroke:#b9b9c2,color:#55555f;\n"
)
CLASS_OF = {"done": "done", "review": "review", "in-progress": "inprogress",
            "ready-for-dev": "ready", "backlog": "backlog"}

def epic_dag():
    lines = ["graph LR"]
    for e in epics:
        nid = f"E{e['en']}"
        lines.append(f'  {nid}[{mlabel("E"+str(e["en"]), e["short"], 24)}]')
    edges = [
        ("E1","E2"),("E1","E3"),("E1","E4"),
        ("E4","E5"),("E5","E6"),("E6","E7"),("E7","E8"),
        ("E8","E9"),("E9","E10"),("E10","E11"),("E11","E12"),
        ("E12","E13"),("E13","E14"),("E14","E15"),("E14","E16"),("E15","E16"),
        ("E2","E7"),("E3","E8"),
    ]
    for a, b in edges:
        lines.append(f"  {a} --> {b}")
    lines.append(MERMAID_STATUS_CLASSDEF.rstrip())
    for e in epics:
        lines.append(f'  class E{e["en"]} {CLASS_OF[e["status"]]};')
    return "\n".join(lines)

def story_flow(e):
    if not e["stories"]:
        return ""
    lines = ["graph LR"]
    ids = []
    for s in e["stories"]:
        sid = f'e{s["en"]}s{s["mn"]}'
        ids.append((sid, s["status"]))
        lines.append(f'  {sid}[{mlabel(s["num"], s["title"], 38)}]')
    for i in range(len(ids) - 1):
        lines.append(f"  {ids[i][0]} --> {ids[i+1][0]}")
    lines.append(MERMAID_STATUS_CLASSDEF.rstrip())
    for sid, stt in ids:
        lines.append(f"  class {sid} {CLASS_OF[stt]};")
    return "\n".join(lines)

# ---------------------------------------------------------------- HTML
CSS = """
:root{
  --fg:#1a1a1a;--fg-soft:#54545e;--bg:#ffffff;--bg-soft:#f5f5f7;
  --accent:#0066cc;--accent-soft:#e8f0fa;--warn:#b76e00;--warn-soft:#fff3cd;
  --ok:#1a5e1a;--ok-soft:#d1f0d1;--bad:#a02020;--bad-soft:#f9d6d6;
  --border:#e1e1e6;--code-bg:#f2f2f5;--purple:#5d2a8a;--purple-soft:#ede0fa;
  --grey:#6c6c78;--grey-soft:#f0f0f2;
}
*{box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Helvetica Neue",sans-serif;
  max-width:1240px;margin:0 auto;padding:0 1.5rem 5rem;color:var(--fg);background:var(--bg);
  line-height:1.6;font-size:15.5px}
h1{font-size:2.1rem;margin:1.6rem 0 .3rem;background:linear-gradient(135deg,var(--accent),var(--purple));
  -webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent}
h2{font-size:1.5rem;margin:3rem 0 .6rem;padding-bottom:.35rem;border-bottom:2px solid var(--border);color:var(--accent)}
h3{font-size:1.18rem;margin:1.6rem 0 .4rem}
h4{font-size:1.02rem;margin:1rem 0 .3rem;color:var(--fg-soft)}
p{margin:.5rem 0}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
code{font-family:"SF Mono",Menlo,Consolas,monospace;background:var(--code-bg);
  padding:.08rem .32rem;border-radius:4px;font-size:.86em}
.header-meta{color:var(--fg-soft);font-size:.88rem;margin:.2rem 0 1.2rem}
.intro{background:linear-gradient(135deg,var(--accent-soft),var(--purple-soft));
  padding:1.2rem 1.5rem;border-radius:12px;margin:1rem 0 1.6rem}
.intro p{margin:.35rem 0}

/* sticky toolbar */
.toolbar{position:sticky;top:0;z-index:50;background:rgba(255,255,255,.94);
  backdrop-filter:blur(8px);border-bottom:1px solid var(--border);
  padding:.6rem 0;margin:0 0 1rem;display:flex;flex-wrap:wrap;gap:.5rem;align-items:center}
.toolbar input[type=search]{flex:1;min-width:220px;padding:.45rem .7rem;border:1px solid var(--border);
  border-radius:8px;font-size:.92rem}
.filterbtn{padding:.4rem .7rem;border:1px solid var(--border);background:var(--bg-soft);
  border-radius:20px;cursor:pointer;font-size:.82rem;color:var(--fg-soft)}
.filterbtn.active{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}
.toc{display:flex;flex-wrap:wrap;gap:.35rem;margin:.2rem 0 0}
.toc a{font-size:.78rem;padding:.25rem .55rem;background:var(--bg-soft);border:1px solid var(--border);
  border-radius:16px;color:var(--fg-soft)}

/* dashboard */
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:.8rem;margin:1rem 0}
.stat{background:var(--bg-soft);border:1px solid var(--border);border-radius:12px;padding:.9rem 1rem;text-align:center}
.stat .num{font-size:1.9rem;font-weight:700;line-height:1}
.stat .lbl{font-size:.78rem;color:var(--fg-soft);text-transform:uppercase;letter-spacing:.03em;margin-top:.3rem}
.stat.done .num{color:var(--ok)}.stat.review .num{color:var(--warn)}
.stat.ready .num{color:var(--purple)}
.stat.backlog .num{color:var(--grey)}.stat.total .num{color:var(--accent)}

.epiccards{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:.8rem;margin:1rem 0}
.epiccard{border:1px solid var(--border);border-radius:12px;padding:.85rem 1rem;background:#fff}
.epiccard h4{margin:.1rem 0 .5rem;color:var(--fg)}
.progress{height:8px;border-radius:6px;background:var(--grey-soft);overflow:hidden;display:flex;margin:.5rem 0 .3rem}
.progress span{display:block;height:100%}
.progress .pdone{background:var(--ok)}.progress .preview{background:var(--warn)}
.epiccard .meta{font-size:.78rem;color:var(--fg-soft)}
.epiccard .meta.eta{margin-top:.15rem}
.epiccard .meta.eta strong{color:var(--fg)}

/* mermaid */
.mermaid{text-align:center;margin:1.2rem 0;background:var(--bg-soft);padding:1.2rem;
  border-radius:10px;border:1px solid var(--border);overflow-x:auto}

/* badges */
.badge{display:inline-block;font-size:.7rem;font-weight:600;padding:.15rem .5rem;border-radius:12px;
  vertical-align:middle;white-space:nowrap}
.badge.done{background:var(--ok-soft);color:var(--ok)}
.badge.review{background:var(--warn-soft);color:var(--warn)}
.badge.inprogress{background:var(--accent-soft);color:var(--accent)}
.badge.ready{background:var(--purple-soft);color:var(--purple)}
.badge.backlog{background:var(--grey-soft);color:var(--grey)}
.fr{display:inline-block;font-size:.7rem;font-family:"SF Mono",Menlo,monospace;
  background:var(--accent-soft);color:#063a73;padding:.1rem .4rem;border-radius:6px;margin:0 .15rem .15rem 0}
.fr:hover{text-decoration:none;background:#d2e4f7}

/* epic section */
.epic{margin:2.4rem 0;scroll-margin-top:120px}
.epic-head{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center}
.epic-head h2{border:0;margin:0;flex:1;min-width:60%}
.epic-desc{color:var(--fg-soft);margin:.4rem 0 .6rem}
details.more>summary{cursor:pointer;color:var(--accent);font-size:.85rem;margin:.2rem 0}

/* story card */
.story{border:1px solid var(--border);border-left:4px solid var(--grey);border-radius:10px;
  padding:.85rem 1.1rem;margin:.7rem 0;background:#fff;scroll-margin-top:120px}
.story.s-done{border-left-color:var(--ok)}
.story.s-review{border-left-color:var(--warn)}
.story.s-inprogress{border-left-color:var(--accent)}
.story.s-ready{border-left-color:var(--purple)}
.story.s-backlog{border-left-color:var(--grey)}
.story-head{display:flex;flex-wrap:wrap;gap:.45rem;align-items:baseline}
.story-head .snum{font-family:"SF Mono",Menlo,monospace;font-weight:700;color:var(--accent)}
.story-head .stitle{font-weight:600;flex:1;min-width:50%}
.scope{margin:.5rem 0 .3rem;padding:.5rem .8rem;background:var(--bg-soft);border-radius:8px}
.scope .want{font-weight:600}
.scope .sothat{color:var(--fg-soft)}
.scope .lbl{font-size:.68rem;text-transform:uppercase;letter-spacing:.04em;color:var(--accent);font-weight:700;display:block}
.frlist{margin:.35rem 0}
details.ac>summary{cursor:pointer;color:var(--accent);font-size:.85rem;font-weight:600;margin:.3rem 0}
.scenario{border-left:2px solid var(--border);padding:.1rem 0 .1rem .8rem;margin:.5rem 0}
.scenario .step{margin:.12rem 0;font-size:.92rem}
.kw{font-weight:700;display:inline-block;min-width:3.4em}
.kw.Given{color:var(--purple)}.kw.When{color:var(--accent)}.kw.Then{color:var(--ok)}.kw.And{color:var(--fg-soft)}
blockquote.note{margin:.45rem 0 .45rem 3.4em;padding:.5rem .75rem;border-left:3px solid var(--warn);
  background:var(--bg-soft);border-radius:0 6px 6px 0;font-size:.88rem;color:var(--fg-soft)}
blockquote.note strong{color:var(--fg)}
.empty-hint{display:none;color:var(--fg-soft);font-style:italic;padding:1rem 0}
table.cov{border-collapse:collapse;width:100%;margin:1rem 0;font-size:.9rem}
table.cov th,table.cov td{border:1px solid var(--border);padding:.45rem .7rem;text-align:left;vertical-align:top}
table.cov th{background:var(--bg-soft)}
.glossary{columns:2;column-gap:1.5rem}
.glossary .g{break-inside:avoid;margin:0 0 .55rem;font-size:.86rem;scroll-margin-top:120px}
.glossary .g b{color:var(--accent);font-family:"SF Mono",Menlo,monospace}
@media(max-width:720px){.glossary{columns:1}.epic-head h2{min-width:100%}}
/* complexity */
.szchip{display:inline-block;min-width:2.1em;text-align:center;font-size:.68rem;font-weight:700;
  padding:.1rem .35rem;border-radius:6px;color:#fff;vertical-align:middle;white-space:nowrap}
.szchip.fc{background:repeating-linear-gradient(45deg,#fff 0 3px,#eef3fb 3px 6px)!important;color:var(--fg);
  box-shadow:inset 0 0 0 2px var(--c)}
.cxwrap{overflow-x:auto;background:var(--bg-soft);border:1px solid var(--border);border-radius:10px;
  padding:.8rem .6rem .4rem;margin:1rem 0;position:relative}
.cxwrap svg{display:block}
.cxwrap svg .bar{cursor:default}
.cxwrap svg .bar:hover{opacity:.82}
.cxlegend{display:flex;flex-wrap:wrap;gap:.9rem;font-size:.8rem;color:var(--fg-soft);margin:.2rem .3rem .5rem}
.cxlegend span{display:inline-flex;align-items:center;gap:.3rem}
.cxtip{position:fixed;pointer-events:none;z-index:80;background:#fff;border:1px solid var(--border);
  border-radius:8px;box-shadow:0 4px 14px rgba(0,0,0,.12);padding:.5rem .7rem;font-size:.8rem;
  max-width:340px;display:none;color:var(--fg)}
.cxtip b{color:var(--accent)}
table.cx{border-collapse:collapse;width:100%;margin:.8rem 0;font-size:.84rem}
table.cx th,table.cx td{border-bottom:1px solid var(--border);padding:.35rem .5rem;text-align:left;vertical-align:top}
table.cx th{background:var(--bg-soft);position:sticky;top:52px;cursor:pointer;white-space:nowrap}
table.cx td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
table.cx tr.mech td{color:var(--fg-soft)}
.cxnote{font-size:.85rem;color:var(--fg-soft)}
.findings{background:var(--bg-soft);border-radius:10px;padding:.6rem 1.2rem;margin:1rem 0}
.findings li{margin:.3rem 0}
footer{margin-top:3rem;padding-top:1rem;border-top:1px solid var(--border);color:var(--fg-soft);font-size:.82rem}
"""

MERMAID_JS = """
import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
mermaid.initialize({startOnLoad:true,theme:'neutral',securityLevel:'loose',
  flowchart:{curve:'basis',useMaxWidth:true},themeVariables:{fontSize:'14px'}});
"""

FILTER_JS = """
(function(){
  const q=document.getElementById('q');
  const btns=[...document.querySelectorAll('.filterbtn')];
  let status='all';
  function apply(){
    const term=(q.value||'').toLowerCase().trim();
    document.querySelectorAll('.epic').forEach(ep=>{
      let vis=0;
      ep.querySelectorAll('.story').forEach(st=>{
        const okS=status==='all'||st.dataset.status===status;
        const okT=!term||st.dataset.search.indexOf(term)>=0;
        const show=okS&&okT;
        st.style.display=show?'':'none';
        if(show)vis++;
      });
      ep.style.display=vis?'':'none';
    });
    document.getElementById('emptyHint').style.display=
      document.querySelectorAll('.story:not([style*="none"])').length?'none':'block';
  }
  btns.forEach(b=>b.addEventListener('click',()=>{
    btns.forEach(x=>x.classList.remove('active'));
    b.classList.add('active');status=b.dataset.f;apply();
  }));
  q.addEventListener('input',apply);
})();
(function(){
  const tip=document.getElementById('cxtip');
  if(tip){
    document.querySelectorAll('.cxwrap .bar').forEach(b=>{
      b.addEventListener('mousemove',ev=>{
        tip.innerHTML='<b>'+b.dataset.t.replace(/</g,'&lt;')+'</b><br>Méret: '+b.dataset.s+'<br>'+b.dataset.i.replace(/</g,'&lt;');
        tip.style.display='block';
        const w=tip.offsetWidth;
        let x=ev.clientX+14; if(x+w>window.innerWidth-8)x=ev.clientX-w-14;
        tip.style.left=x+'px'; tip.style.top=(ev.clientY+14)+'px';
      });
      b.addEventListener('mouseleave',()=>{tip.style.display='none';});
    });
  }
  document.querySelectorAll('table.sortable').forEach(t=>{
    t.querySelectorAll('th').forEach((th,ci)=>{
      let asc=false;
      th.addEventListener('click',()=>{
        asc=!asc;
        const rows=[...t.tBodies[0].rows];
        const val=r=>{const c=r.cells[ci];const v=c.dataset.v!==undefined?c.dataset.v:c.textContent.replace(/\\s/g,'');
          const n=parseFloat(v);return isNaN(n)?v:n;};
        rows.sort((a,b)=>{const x=val(a),y=val(b);return (x>y?1:x<y?-1:0)*(asc?1:-1);});
        rows.forEach(r=>t.tBodies[0].appendChild(r));
      });
    });
  });
})();
"""

now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
H = []
H.append('<!DOCTYPE html><html lang="hu"><head><meta charset="UTF-8">')
H.append('<meta name="viewport" content="width=device-width, initial-scale=1">')
H.append("<title>MoonBlokz BMAD — Story Scope összefoglaló</title>")
H.append("<style>" + CSS + "</style></head><body>")

H.append("<h1>MoonBlokz Blockchain — BMAD Story Scope</h1>")
H.append(f'<div class="header-meta">Generálva: {now} · Forrás: '
         '<code>_bmad-output/planning-artifacts/epics.md</code> + '
         '<code>implementation-artifacts/sprint-status.yaml</code></div>')
H.append('<div class="intro"><p><strong>Mire való:</strong> code review közben gyorsan átnézni, '
         'hogy egy adott story miről szól — mi a scope-ja, mely FR-eket fedi le, és hol tart.</p>'
         f'<p><strong>{len(epics)} epic · {len(all_stories)} story.</strong> '
         'A story-scope szövege szándékosan angolul, szó szerint a forrásból (ehhez reviewolod a kódot); '
         'a keret magyarul. Felül szűrhetsz státusz szerint és kereshetsz szabad szövegben.</p></div>')

# toolbar
H.append('<div class="toolbar">')
H.append('<input id="q" type="search" placeholder="Keresés story-címben, scope-ban, FR-ben…">')
H.append('<button class="filterbtn active" data-f="all">Mind</button>')
H.append('<button class="filterbtn" data-f="done">Done</button>')
H.append('<button class="filterbtn" data-f="review">Review</button>')
H.append('<button class="filterbtn" data-f="in-progress">In&nbsp;Progress</button>')
H.append('<button class="filterbtn" data-f="backlog">Backlog</button>')
H.append('</div>')
H.append('<div class="toc">')
for e in epics:
    H.append(f'<a href="#epic-{e["en"]}">E{e["en"]} {html.escape(e["short"])}</a>')
H.append('<a href="#exec-order">Sorrend</a><a href="#eta">Befejezés</a><a href="#complexity">Komplexitás</a><a href="#glossary">FR szótár</a></div>')

# dashboard
H.append('<h2>Állapot-áttekintő</h2>')
H.append('<div class="stats">')
H.append(f'<div class="stat total"><div class="num">{len(all_stories)}</div><div class="lbl">Story összesen</div></div>')
H.append(f'<div class="stat done"><div class="num">{counts.get("done",0)}</div><div class="lbl">Done</div></div>')
H.append(f'<div class="stat review"><div class="num">{counts.get("review",0)}</div><div class="lbl">In Review</div></div>')
H.append(f'<div class="stat ready"><div class="num">{counts.get("ready-for-dev",0)}</div><div class="lbl">Ready for Dev</div></div>')
H.append(f'<div class="stat backlog"><div class="num">{counts.get("backlog",0)}</div><div class="lbl">Backlog</div></div>')
H.append(f'<div class="stat total"><div class="num">{len(epics)}</div><div class="lbl">Epic</div></div>')
H.append('</div>')

# epic cards
H.append('<div class="epiccards">')
for e in epics:
    n = len(e["stories"])
    d = sum(1 for s in e["stories"] if s["status"] == "done")
    r = sum(1 for s in e["stories"] if s["status"] == "review")
    pd = round(100 * d / n) if n else 0
    pr = round(100 * r / n) if n else 0
    H.append('<div class="epiccard">')
    H.append(f'<h4><a href="#epic-{e["en"]}">E{e["en"]} · {html.escape(e["short"])}</a> '
             f'<span class="badge {CLASS_OF[e["status"]]}">{STATUS_LABEL[e["status"]]}</span></h4>')
    H.append(f'<div class="progress"><span class="pdone" style="width:{pd}%"></span>'
             f'<span class="preview" style="width:{pr}%"></span></div>')
    H.append(f'<div class="meta">{d}/{n} done · {n} story · {len(e["frs"])} FR</div>')
    ee = epic_eta(e)
    if ee and ee["open"]:
        H.append(f'<div class="meta eta">Várható befejezés: <strong>{ee["exp"].isoformat()}</strong> '
                 f'({ee["lo"].strftime("%m-%d")} – {ee["hi"].strftime("%m-%d")})</div>')
    elif ee:
        H.append(f'<div class="meta eta">Befejezve: {ee["done"].isoformat()}</div>')
    H.append('</div>')
H.append('</div>')

def eta_cell(k):
    t = eta.get(k)
    if not t:
        return "—"
    return (f'<strong>{t["exp"].isoformat()}</strong><br><span class="cxnote">'
            f'{t["lo"].strftime("%m-%d")} – {t["hi"].strftime("%m-%d")}</span>')

def open_chores_note():
    open_ch = [k for k, v in status_map.items() if k.startswith("chore-") and v != "done"]
    if not open_ch:
        return "Nyitott chore nincs."
    return (f"A nyitott chore-ok ({len(open_ch)}: " + ", ".join(f"<code>{k}</code>" for k in open_ch) +
            ") nincsenek a számban.")

def eta_section():
    out = ['<h2 id="eta">Várható befejezés — git-sebesség alapján</h2>']
    if not eta:
        out.append('<p>Nincs nyitott story, vagy az utolsó 28 napban nem volt mérhető haladás — nincs előrejelzés.</p>')
        return "\n".join(out)
    w1, w2 = VEL_WINDOWS
    out.append(
        f'<p><strong>Módszer.</strong> A sebesség a story-khoz rendelt commitok Rust-churnje (hozzáadott + törölt '
        f'<code>.rs</code> sor) naptári naponként, commit-dátum szerint, az utolsó {w1} és {w2} napban '
        f'({(TODAY - datetime.timedelta(days=w2 - 1)).isoformat()} – {TODAY.isoformat()}); a mechanikus áthelyezés kimarad. '
        'A hátralévő munka minden nyitott story-ra a <a href="#complexity">becsült méret</a> osztályának churn-sávja '
        '(p25 / medián / p75), a már commitolt churnt levonva. A story-k egymás után, a <code>sprint-status.yaml</code> '
        'sorrendjében futnak, így egy story várható dátuma = ma + az addig összegyűlt hátralévő churn / sebesség. '
        f'<strong>Várható</strong>: medián churn a két ablak átlagsebességével; <strong>sáv</strong>: p25 churn a gyorsabb, '
        'p75 churn a lassabb ablak sebességével. Az epic dátuma az utolsó story-jáé. Minden újragenerálás újraszámolja. '
        'A <strong>13–16-os epicek nincsenek benne</strong>: csak vázlatos story-listájuk van, és a munkájuk nagy része nem Rust-kód '
        '(hardver, mobilalkalmazás, dokumentáció, terepi próba), ezért ebből a sebességből nem becsülhetők.</p>')
    last = eta[max(eta, key=lambda k: eta[k]["exp"])]
    tot = last["cum"]
    rem_n = len(eta)
    rate = n_recent / max(VEL_WINDOWS)
    cnt_end = TODAY + datetime.timedelta(days=rem_n / rate) if rate else None
    out.append('<div class="stats">')
    for w in VEL_WINDOWS:
        out.append(f'<div class="stat total"><div class="num">{fmt(vel[w])}</div><div class="lbl">Rust-sor / nap ({w} nap)</div></div>')
    out.append(f'<div class="stat backlog"><div class="num">≈{fmt(tot[1]/1000)}k</div><div class="lbl">Hátralévő churn ({fmt(tot[0]/1000)}–{fmt(tot[2]/1000)}k), {rem_n} story (E1–E12)</div></div>')
    out.append(f'<div class="stat review"><div class="num" style="font-size:1.35rem">{last["exp"].isoformat()}</div>'
               f'<div class="lbl">Epic 12 vége várhatóan ({last["lo"].strftime("%m-%d")} – {last["hi"].strftime("%m-%d")})</div></div>')
    out.append(f'<div class="stat done"><div class="num">{n_recent}</div><div class="lbl">Lezárt story ({max(VEL_WINDOWS)} nap)</div></div>')
    out.append('</div>')
    if cnt_end:
        out.append(f'<p class="cxnote"><strong>Ellenőrzés darabszám alapján:</strong> az utolsó {max(VEL_WINDOWS)} napban '
                   f'{n_recent} story zárult ({rate:.2f}/nap); ezzel a tempóval a {rem_n} hátralévő story '
                   f'{cnt_end.isoformat()} körül fogyna el. Ez a méretkülönbségeket nem veszi figyelembe — a hátralévő '
                   'story-k között több az L/XL, ezért a churn-alapú becslés a mérvadó.</p>')
    if eta_default:
        out.append(f'<p class="cxnote">FORECAST-bejegyzés nélkül, M-méretként számolva: {", ".join(eta_default)}.</p>')

    out.append('<h3>Epicenként</h3>')
    out.append('<table class="cx"><thead><tr><th>Epic</th><th>Nyitott story</th><th>Hátralévő churn (medián)</th>'
               '<th>Várható befejezés</th><th>Sáv</th></tr></thead><tbody>')
    for e in epics:
        ee = epic_eta(e)
        if not ee:
            continue
        lnk = f'<a href="#epic-{e["en"]}">E{e["en"]} {html.escape(e["short"])}</a>'
        if ee["open"]:
            out.append(f'<tr><td>{lnk}</td><td class="n">{ee["open"]}</td><td class="n">≈{fmt(ee["rem"])}</td>'
                       f'<td><strong>{dfmt(ee["exp"])}</strong></td>'
                       f'<td style="white-space:nowrap">{ee["lo"].isoformat()} – {ee["hi"].isoformat()}</td></tr>')
        else:
            out.append(f'<tr class="mech"><td>{lnk}</td><td class="n">0</td><td class="n">—</td>'
                       f'<td>kész: {ee["done"].isoformat()}</td><td></td></tr>')
    out.append('</tbody></table>')

    out.append('<h3>Haladás hetenként</h3>')
    out.append('<table class="cx"><thead><tr><th>Hét</th><th>Rust-churn</th><th>Rust-sor / nap</th>'
               '<th>Lezárt story-k (PR merge)</th></tr></thead><tbody>')
    for lo_d, hi_d, ch, fin in weekly:
        out.append(f'<tr><td style="white-space:nowrap">{lo_d.strftime("%m-%d")} – {hi_d.strftime("%m-%d")}</td>'
                   f'<td class="n">{fmt(ch)}</td><td class="n">{fmt(ch/7)}</td><td>' +
                   (", ".join(f'<a href="#story-{k[0]}-{k[1]}">{k[0]}.{k[1]}</a>' for k in fin) or "—") + '</td></tr>')
    out.append('</tbody></table>')
    out.append('<p class="cxnote"><strong>Korlátok:</strong> a sebesség a kódváltozást méri, a create-story egyeztetést, '
               'a KB-munkát és a review-t csak annyiban, amennyiben az a Rust-churnnel együtt mozog; a hátralévő méretek '
               'becsültek (a komplexitás-szekció szerint inkább alsó értékek), és a szünetek, a párhuzamos (nem story-) munka '
               'vagy egy epic-indító egyeztetés eltolhatja a dátumokat. ' + open_chores_note() + '</p>')
    return "\n".join(out)

# execution order (sprint-status.yaml order)
by_key = {(st["en"], st["mn"]): st for st in all_stories}
ordered = [by_key[k] for k in exec_order if k in by_key]
open_ordered = [st for st in ordered if st["status"] != "done"]
H.append('<h2 id="exec-order">Végrehajtási sorrend</h2>')
H.append('<p>A <code>sprint-status.yaml</code> sorrendje — ez a tényleges munkasorrend, ami eltérhet az '
         'epic/story számozástól (pl. a 9.1 az Epic 6 előtt, a 6.8 a 6.0 előtt fut); a 11.6 a ratifikált helyén, a 11.2 után áll (DEC-629). '
         'Az utolsó lezárt story után a még nyitottak következnek; az első nyitott a soron következő.</p>')
last_done = [st for st in ordered if st["status"] == "done"][-1:]
seq = last_done + open_ordered[:12]
if seq:
    lines = ["graph LR"]
    for st in seq:
        lines.append(f'  x{st["en"]}s{st["mn"]}[{mlabel(st["num"], st["title"], 30)}]')
    for a, b in zip(seq, seq[1:]):
        lines.append(f'  x{a["en"]}s{a["mn"]} --> x{b["en"]}s{b["mn"]}')
    lines.append(MERMAID_STATUS_CLASSDEF.rstrip())
    for st in seq:
        lines.append(f'  class x{st["en"]}s{st["mn"]} {CLASS_OF[st["status"]]};')
    H.append('<div class="mermaid">' + "\n".join(lines) + '</div>')
H.append('<table class="cov"><thead><tr><th>#</th><th>Story</th><th>Epic</th><th>Státusz</th>'
         '<th style="white-space:nowrap">Várható befejezés</th><th>Megjegyzés</th></tr></thead><tbody>')
for i, st in enumerate(open_ordered, 1):
    cls = CLASS_OF[st["status"]]
    note = exec_notes.get((st["en"], st["mn"]), "")
    nxt = ' <strong>← következő</strong>' if i == 1 else ''
    H.append(f'<tr><td>{i}</td><td><a href="#story-{st["en"]}-{st["mn"]}">{st["num"]}</a> '
             f'{html.escape(st["title"])}{nxt}</td><td>E{st["en"]}</td>'
             f'<td><span class="badge {cls}">{STATUS_LABEL[st["status"]]}</span></td>'
             f'<td style="white-space:nowrap">{eta_cell((st["en"], st["mn"]))}</td>'
             f'<td>{inline_md(note)}</td></tr>')
H.append('</tbody></table>')
if len(open_ordered) > 12:
    H.append(f'<p class="meta">A diagram a következő 12 nyitott story-t mutatja; a táblázat mind a {len(open_ordered)}-t.</p>')
H.append(eta_section())

# complexity section
def chip(k):
    c = cx.get(k)
    if not c:
        return ""
    fc = " fc" if c["kind"] == "forecast" else ""
    tip = "becsült" if c["kind"] == "forecast" else f'mért, {c["points"]} pont'
    return (f'<span class="szchip{fc}" style="--c:{SIZE_COLOR[c["size"]]};background-color:var(--c)" '
            f'title="Komplexitás: {c["size"]} ({tip})">{c["size"]}</span>')

def complexity_section():
    out = []
    meas = [k for k in measured_keys]
    fc_keys = [k for k in cx if cx[k]["kind"] == "forecast"]
    rs_done = sum(cx[k]["rs"] for k in ref_keys)
    rs_rem = sum(cx[k]["rs"] for k in fc_keys)
    rs_rem_lo = sum(cx[k]["rs_lo"] for k in fc_keys)
    rs_rem_hi = sum(cx[k]["rs_hi"] for k in fc_keys)
    pts_done = sum(cx[k]["points"] for k in meas)
    pts_rem = sum(cx[k]["points"] for k in fc_keys)
    scope = [s for s in all_stories if s["en"] not in OUTLINE_EPICS]
    n_total = len(scope)
    n_done = sum(1 for s in scope if s["status"] == "done")
    out.append('<h2 id="complexity">Story-komplexitás — mért és becsült</h2>')
    out.append(
        '<p>A lezárt (és review-ban lévő) story-k komplexitása <strong>mért</strong>: öt jelzőszám '
        'z-score-jainak átlaga — Rust-churn (hozzáadott + törölt <code>.rs</code> sor az összes kód-repóban), '
        'új <code>#[test]</code>-ek, review-finding-ok (minden kör), acceptance criteria-k száma és a story-fájl hossza. '
        'A Rust- és tesztszámok git-ből jönnek (a story-ág merge-e vagy a commit „Story X.Y” címe; az Epic 1–5 PR előtti '
        'commitjai kézi hozzárendeléssel), a többi a story-fájlból. A pontszám <code>50 + 20·z</code> (0–100), a méret: '
        'XS &lt; −0.9 ≤ S &lt; −0.3 ≤ M &lt; 0.35 ≤ L &lt; 0.9 ≤ XL (z). '
        'A hátralévő story-k mérete <strong>becsült</strong>: referencia-osztály alapján, a hozzájuk leginkább hasonló mért '
        'story-k (analógia) és a scope fő hajtóerői szerint; a pontszám és a churn-sáv az adott mérető mért story-k '
        'mediánja / kvartilisei.</p>')
    out.append(
        '<p class="cxnote">Miért nem gépi becslés? Az <code>epics.md</code> story-szövegének jellemzői gyengén jósolják a mért '
        'komplexitást (a lezárt story-kon szószám r≈0.44, Given-jelenetek r≈0.15, FR-szám r≈0.03), mert a valódi méretet a '
        'create-story egyeztetés (döntések, PRD-/forráseltérések) és a meglévő kódhoz való illesztés adja.</p>')
    # stat tiles
    by_size_rem = {sz: sum(1 for k in fc_keys if cx[k]["size"] == sz) for sz in SIZES}
    w_done = rs_done / (rs_done + rs_rem) if rs_done + rs_rem else 0
    out.append('<div class="stats">')
    out.append(f'<div class="stat done"><div class="num">{n_done}/{n_total}</div><div class="lbl">Story kész, E1–E12 (darabszám)</div></div>')
    out.append(f'<div class="stat done"><div class="num">{round(100*w_done)}%</div><div class="lbl">Kész — Rust-churnnel súlyozva</div></div>')
    out.append(f'<div class="stat total"><div class="num">{round(100*pts_done/(pts_done+pts_rem))}%</div><div class="lbl">Kész — pontszámmal súlyozva</div></div>')
    out.append(f'<div class="stat total"><div class="num">{fmt(rs_done/1000)}k</div><div class="lbl">Mért Rust-churn (sor)</div></div>')
    out.append(f'<div class="stat backlog"><div class="num">≈{fmt(rs_rem/1000)}k</div><div class="lbl">Becsült hátralévő churn ({fmt(rs_rem_lo/1000)}–{fmt(rs_rem_hi/1000)}k)</div></div>')
    out.append(f'<div class="stat review"><div class="num">{by_size_rem["XL"]}+{by_size_rem["L"]}</div><div class="lbl">Hátralévő XL + L story</div></div>')
    out.append('</div>')
    if bmad_complexity.MECHANICAL:
        out.append('<p class="cxnote">A súlyozott arányokból kimarad a mechanikus áthelyezés: ' + "; ".join(
            f'{k[0]}.{k[1]} — {html.escape(v)}' for k, v in bmad_complexity.MECHANICAL.items()) +
            ' (a pontszáma churn nélkül számol).</p>')

    # chart: every story in execution order
    seq = [by_key[k] for k in exec_order if k in by_key and k in cx]
    bw, gap, left, top, ph = 11, 3, 34, 10, 200
    W = left + len(seq) * (bw + gap) + 10
    Hh = top + ph + 38
    y = lambda p: top + ph - ph * p / 100
    svg = [f'<svg width="{W}" height="{Hh}" viewBox="0 0 {W} {Hh}" role="img" '
           'aria-label="Story-komplexitás pontszáma végrehajtási sorrendben">', '<defs>']
    for sz in SIZES:
        svg.append(f'<pattern id="h{sz}" patternUnits="userSpaceOnUse" width="5" height="5" patternTransform="rotate(45)">'
                   f'<rect width="5" height="5" fill="#fff"/><rect width="2.4" height="5" fill="{SIZE_COLOR[sz]}"/></pattern>')
    svg.append('</defs>')
    for g in (0, 25, 50, 75, 100):
        svg.append(f'<line x1="{left}" x2="{W-6}" y1="{y(g)}" y2="{y(g)}" stroke="#e1e1e6" stroke-width="1"/>'
                   f'<text x="{left-6}" y="{y(g)+4}" text-anchor="end" font-size="10" fill="#6c6c78">{g}</text>')
    prev_e = None
    last_lx = -100
    for i, st in enumerate(seq):
        k = (st["en"], st["mn"]); c = cx[k]
        x = left + i * (bw + gap)
        h = max(2, ph * c["points"] / 100)
        y0 = top + ph - h
        r = min(3, h / 2)
        d = (f"M{x},{top+ph} V{y0+r} Q{x},{y0} {x+r},{y0} H{x+bw-r} Q{x+bw},{y0} {x+bw},{y0+r} V{top+ph} Z")
        fill = f"url(#h{c['size']})" if c["kind"] == "forecast" else SIZE_COLOR[c["size"]]
        stroke = f' stroke="{SIZE_COLOR[c["size"]]}" stroke-width="1"' if c["kind"] == "forecast" else ""
        if c["kind"] == "measured":
            info = (f'mért · {c["points"]} pont · Rust {fmt(c["rs"])} sor · {c["tests"]} új teszt · '
                    f'{c["findings"]} finding · {c["acs"]} AC · {c["decisions"]} döntés · {c["prs"]} PR')
        else:
            info = f'becsült · analógia: {", ".join(c["analog"])} · Rust ≈{fmt(c["rs_lo"])}–{fmt(c["rs_hi"])} sor'
        data = html.escape(f'{st["num"]} {st["title"]}', quote=True)
        svg.append(f'<path class="bar" d="{d}" fill="{fill}"{stroke} data-t="{data}" data-s="{c["size"]}" '
                   f'data-i="{html.escape(info, quote=True)}"><title>{data} — {c["size"]}</title></path>')
        if st["en"] != prev_e:
            if prev_e is not None:
                svg.append(f'<line x1="{x-gap/2}" x2="{x-gap/2}" y1="{top}" y2="{top+ph+22}" stroke="#b9b9c2" stroke-dasharray="2 3"/>')
            lx = max(x, last_lx + 24)
            svg.append(f'<text x="{lx}" y="{top+ph+16}" font-size="10.5" fill="#54545e" font-weight="600">E{st["en"]}</text>')
            last_lx = lx
            prev_e = st["en"]
    first_fc = next((i for i, st in enumerate(seq) if cx[(st["en"], st["mn"])]["kind"] == "forecast"), None)
    if first_fc is not None:
        xf = left + first_fc * (bw + gap) - gap / 2
        svg.append(f'<line x1="{xf}" x2="{xf}" y1="{top-4}" y2="{top+ph}" stroke="#a02020" stroke-width="1.5"/>'
                   f'<text x="{xf+4}" y="{top+ph+31}" font-size="10" fill="#a02020">← mért | becsült →</text>')
    svg.append('</svg>')
    legend = ['<div class="cxlegend">']
    for sz in SIZES:
        legend.append(f'<span><span class="szchip" style="background-color:{SIZE_COLOR[sz]}">{sz}</span></span>')
    legend.append('<span>teli = mért</span><span><span class="szchip fc" style="--c:#2a78d6">&nbsp;</span> sraffozott / keretes = becsült (osztálymedián)</span>')
    legend.append('</div>')
    out.append('<h3>Komplexitás végrehajtási sorrendben</h3>')
    out.append('<div class="cxwrap">' + "".join(legend) + "".join(svg) + '</div><div class="cxtip" id="cxtip"></div>')

    # epic table
    out.append('<h3>Epicenként</h3>')
    out.append('<table class="cx"><thead><tr><th>Epic</th><th>Kész / össz.</th><th>Mért méretek</th>'
               '<th>Hátralévő (becsült)</th><th>Mért Rust-churn</th><th>Becsült hátralévő churn</th>'
               '<th>Kész (churn-súlyozva)</th></tr></thead><tbody>')
    for e in epics:
        ks = [(s["en"], s["mn"]) for s in e["stories"]]
        done_ks = [k for k in ks if k in cx and cx[k]["kind"] == "measured"]
        rem_ks = [k for k in ks if k in cx and cx[k]["kind"] == "forecast"]
        def dist(kk):
            return " ".join(f'{sum(1 for k in kk if cx[k]["size"]==sz)}{chip_lbl(sz, kk)}'
                            for sz in SIZES if any(cx[k]["size"] == sz for k in kk)) or "—"
        rd = sum(cx[k]["rs"] for k in done_ks if k not in bmad_complexity.MECHANICAL)
        rr = sum(cx[k]["rs"] for k in rem_ks)
        pct = f"{round(100*rd/(rd+rr))}%" if rd + rr else "—"
        nd = sum(1 for s in e["stories"] if s["status"] == "done")
        out.append(f'<tr><td><a href="#epic-{e["en"]}">E{e["en"]} {html.escape(e["short"])}</a></td>'
                   f'<td class="n">{nd}/{len(ks)}</td><td>{dist(done_ks)}</td><td>{dist(rem_ks)}</td>'
                   f'<td class="n">{fmt(rd) if done_ks else "—"}</td><td class="n">{"≈"+fmt(rr) if rem_ks else "—"}</td>'
                   f'<td class="n">{pct}</td></tr>')
    out.append('</tbody></table>')

    # measured table
    out.append('<h3>Lezárt story-k — mért adatok</h3>')
    out.append('<p class="cxnote">Kattints az oszlopfejlécre a rendezéshez. Rust = hozzáadott + törölt sor; '
               '„KB” = a <code>moonblokz-info</code> markdown-churnje (Epic 5 végétől); a dátum az első és utolsó hozzárendelt commit.</p>')
    out.append('<table class="cx sortable"><thead><tr><th>Story</th><th>Méret</th><th>Pont</th><th>Rust</th>'
               '<th>+Rust</th><th>Új teszt</th><th>Finding</th><th>AC</th><th>Döntés</th><th>Story-sor</th>'
               '<th>Commit</th><th>PR</th><th>Repó</th><th>KB</th><th>Dátum</th></tr></thead><tbody>')
    for st in [by_key[k] for k in exec_order if k in by_key]:
        k = (st["en"], st["mn"]); c = cx.get(k)
        if not c or c["kind"] != "measured":
            continue
        mech = k in bmad_complexity.MECHANICAL
        out.append(f'<tr class="{"mech" if mech else ""}"><td data-v="{st["en"]*100+st["mn"]}"><a href="#story-{st["en"]}-{st["mn"]}">{st["num"]}</a> '
                   f'{html.escape(st["title"][:58])}{"…" if len(st["title"])>58 else ""}'
                   f'{" <em>(mechanikus)</em>" if mech else ""}</td>'
                   f'<td data-v="{SIZES.index(c["size"])}">{chip(k)}</td><td class="n">{c["points"]}</td>'
                   f'<td class="n" data-v="{c["rs"]}">{fmt(c["rs"])}</td><td class="n" data-v="{c["rs_add"]}">{fmt(c["rs_add"])}</td>'
                   f'<td class="n">{c["tests"]}</td><td class="n">{c["findings"]}</td><td class="n">{c["acs"]}</td>'
                   f'<td class="n">{c["decisions"]}</td><td class="n">{c["doc_lines"]}</td><td class="n">{c["commits"]}</td>'
                   f'<td class="n">{c["prs"]}</td><td class="n">{len(c["repos"])}</td><td class="n">{fmt(c["kb"])}</td>'
                   f'<td style="white-space:nowrap">{c["first"][5:]}{"–"+c["last"][5:] if c["last"]!=c["first"] else ""}</td></tr>')
    out.append('</tbody></table>')
    out.append('<p class="cxnote">Méretosztályok a mért story-kon (medián Rust-churn · p25–p75 · új teszt · finding): ' +
               " · ".join(f'<strong>{sz}</strong> n={class_stats[sz]["n"]}: {fmt(class_stats[sz]["rs_med"])} '
                          f'({fmt(class_stats[sz]["rs_lo"])}–{fmt(class_stats[sz]["rs_hi"])}), '
                          f'{round(class_stats[sz]["tests_med"])} teszt, {round(class_stats[sz]["find_med"])} finding'
                          for sz in SIZES) + '</p>')

    # forecast table
    out.append('<h3>Hátralévő story-k — becslés</h3>')
    out.append('<table class="cx"><thead><tr><th>#</th><th>Story</th><th>Méret</th><th>Analógia</th>'
               '<th>Becsült Rust-churn</th><th>Fő hajtóerők / kockázatok</th></tr></thead><tbody>')
    i = 0
    for st in [by_key[k] for k in exec_order if k in by_key]:
        k = (st["en"], st["mn"]); c = cx.get(k)
        if not c or c["kind"] != "forecast":
            continue
        i += 1
        an = ", ".join(f'<a href="#story-{a.replace(".", "-")}">{a}</a>' for a in c["analog"])
        out.append(f'<tr><td class="n">{i}</td><td><a href="#story-{st["en"]}-{st["mn"]}">{st["num"]}</a> '
                   f'{html.escape(st["title"])}</td><td>{chip(k)}</td><td>{an}</td>'
                   f'<td class="n">{fmt(c["rs_lo"])}–{fmt(c["rs_hi"])}</td><td>{html.escape(c["why"])}</td></tr>')
    out.append('</tbody></table>')

    # findings
    def avg(ks, f):
        v = [f(cx[k]) for k in ks]
        return sum(v) / len(v) if v else 0
    e15 = [k for k in ref_keys if k[0] <= 5]
    e6 = [k for k in ref_keys if k[0] == 6 or k == (9, 1)]
    xl_rem = [f'{k[0]}.{k[1]}' for k in sorted(fc_keys) if cx[k]["size"] == "XL"]
    top3 = sorted(ref_keys, key=lambda k: -cx[k]["points"])[:3]
    out.append('<h3>Megfigyelések</h3><ul class="findings">')
    out.append(f'<li><strong>Az Epic 6 story-k nagyobbak.</strong> Átlagos pontszám E1–E5: {avg(e15, lambda c: c["points"]):.0f}, '
               f'E6 (+9.1): {avg(e6, lambda c: c["points"]):.0f}. Átlagos Rust-churn {fmt(avg(e15, lambda c: c["rs"]))} → '
               f'{fmt(avg(e6, lambda c: c["rs"]))} sor, review-finding {avg(e15, lambda c: c["findings"]):.0f} → '
               f'{avg(e6, lambda c: c["findings"]):.0f}, story-fájl {avg(e15, lambda c: c["doc_lines"]):.0f} → '
               f'{avg(e6, lambda c: c["doc_lines"]):.0f} sor. A fájlhossz és a finding-szám egy része folyamat-hatás '
               '(epic-start egyeztetés, formális döntés-szekciók, háromrétegű review), nem csak kódméret.</li>')
    out.append('<li><strong>A legnagyobb lezárt story-k:</strong> ' + ", ".join(
        f'{k[0]}.{k[1]} ({cx[k]["points"]} pont, {fmt(cx[k]["rs"])} Rust-sor)' for k in top3) + '.</li>')
    out.append(f'<li><strong>XL-kockázatú hátralévő story-k:</strong> {", ".join(xl_rem)}. Több crate-et érint '
               '— create-story-nál érdemes '
               'mérlegelni a bontást (a 6.16 → 6.17 bontás mintájára).</li>' if xl_rem else "")
    diff = 100 * w_done - 100 * n_done / n_total
    verdict = ("közel azonos a darabszám szerintivel" if abs(diff) < 5 else
               "magasabb a darabszám szerintinél (a hátralévő story-k átlagosan kisebbek)" if diff > 0 else
               "alacsonyabb a darabszám szerintinél (a hátralévő story-k átlagosan nagyobbak)")
    e6_rs = avg(e6, lambda c: c["rs"])
    out.append(f'<li><strong>Súlyozott készültség (E1–E12):</strong> darabszám szerint {round(100*n_done/n_total)}% kész, '
               f'Rust-churnnel súlyozva {round(100*w_done)}%, pontszámmal {round(100*pts_done/(pts_done+pts_rem))}% — '
               f'{verdict}. A becsült hátralévő ≈{fmt(rs_rem/1000)}k Rust-sor ({fmt(rs_rem_lo/1000)}–{fmt(rs_rem_hi/1000)}k) '
               f'a lezárt munka ({fmt(rs_done/1000)}k) {rs_rem/rs_done:.1f}-szerese.</li>')
    out.append(f'<li><strong>A becslés inkább alsó érték.</strong> Az osztálymediánok az összes lezárt story-ból jönnek, '
               f'de az utolsó, legjobban hasonló epic (E6) story-jai átlagosan {fmt(e6_rs)} sorosak az összes lezárt '
               f'{fmt(avg(ref_keys, lambda c: c["rs"]))} soros átlagával szemben. Ha a hátralévő story-k az E6 szintjén '
               f'futnak, a p75-ös felső sáv ({fmt(rs_rem_hi/1000)}k) a reálisabb.</li>')
    out.append('<li><strong>Bizonytalanság:</strong> a becslés analógián alapul; a create-story egyeztetés rendszeresen '
               'hozott új döntéseket és scope-bővülést (pl. 6.7: 8 döntés, 42 finding). A FORECAST tábla a '
               '<code>bmad-stories-summary.gen.py</code>-ban szerkeszthető; egy story lezárása után a mért értékek automatikusan '
               'felülírják a becslést.</li>')
    out.append('</ul>')
    gaps = [n for n in missing_forecast if int(n.split(".")[0]) not in OUTLINE_EPICS]
    if gaps:
        out.append(f'<p class="cxnote">Becslés nélküli story-k: {", ".join(gaps)}.</p>')
    out.append('<p class="cxnote">A 13–16-os epicek story-i vázlatok, méretbecslés az epic-indító egyeztetés után készül.</p>')
    return "\n".join(out)

def chip_lbl(sz, kk):
    fc = " fc" if kk and cx[kk[0]]["kind"] == "forecast" else ""
    return f'<span class="szchip{fc}" style="--c:{SIZE_COLOR[sz]};background-color:var(--c);margin-left:.15rem">{sz}</span>'

H.append(complexity_section())

# epic dag
H.append('<h2>Epic build-sorrend (függőségi DAG)</h2>')
H.append('<p>Dependency-vezérelt sorrend: E1 a gyökér (chain-types + scaffold), E2/E3 önálló leaf crate-ek, '
         'E4-től a blokk-pipeline. A keresztélek a crate-függőségeket mutatják (E2→E7 mempool, E3→E8 next-creator). '
         'A node-ok színe az epic státuszát jelzi.</p>')
H.append('<div class="mermaid">' + epic_dag() + '</div>')

# coverage map
if coverage:
    H.append('<h2>FR coverage map</h2>')
    H.append('<p>Minden FR pontosan egy epichez tartozik (kivéve FR52 = szándékos MVP-kihagyás). '
             'A <code>*</code> jelölés: a <code>ChainConfigTrait</code> fix-értékű stub-jára delegált viselkedés.</p>')
    H.append('<table class="cov"><thead><tr><th>Epic</th><th>Functional Requirements</th></tr></thead><tbody>')
    for label, frs in coverage:
        cells = []
        for tok in re.split(r",\s*", frs):
            t = tok.strip()
            num = re.match(r"(FR\d+)", t)
            if num and num.group(1) in fr_glossary:
                star = "*" if "*" in t or "\\*" in t else ""
                extra = t[len(num.group(1)):].replace("\\*", "*")
                cells.append(f'<a class="fr" href="#fr-{num.group(1)}">{num.group(1)}</a>'
                             + (f'<span style="font-size:.7rem;color:var(--fg-soft)">{html.escape(extra.replace("*",""))}</span>' if extra.strip("* ") else "")
                             + ("<sup>*</sup>" if star else ""))
            else:
                cells.append(html.escape(t))
        H.append(f'<tr><td>{inline_md(label)}</td><td>{" ".join(cells)}</td></tr>')
    H.append('</tbody></table>')

# per-epic sections
for e in epics:
    H.append(f'<section class="epic" id="epic-{e["en"]}">')
    H.append('<div class="epic-head">')
    H.append(f'<h2>Epic {e["en"]}: {html.escape(e["title"])}</h2>')
    H.append(f'<span class="badge {CLASS_OF[e["status"]]}">{STATUS_LABEL[e["status"]]}</span>')
    H.append('</div>')
    if e["frs"]:
        H.append('<div class="frlist">' + " ".join(
            f'<a class="fr" href="#fr-{f}">{f}</a>' for f in e["frs"]) + '</div>')
    if e["paras"] or e["notes"]:
        ps = [p for p in e["paras"] if p.strip("- ")]
        lead = next((p for p in ps if not p.startswith(">")), ps[0] if ps else "")
        if lead:
            H.append(f'<div class="epic-desc">{md_block(lead)}</div>')
        rest = [p for p in ps if p is not lead]
        if rest or e["notes"]:
            H.append('<details class="more"><summary>Részletes epic-scope</summary>')
            H.extend(md_block(p) for p in rest)
            if e["notes"]:
                H.append("<h4>Epic-indításkor eldöntendő / figyelembe veendő</h4>" + md_block(e["notes"]))
            H.append('</details>')
    flow = story_flow(e)
    if flow:
        H.append('<div class="mermaid">' + flow + '</div>')
    for s in e["stories"]:
        cls = CLASS_OF[s["status"]]
        search = html.escape(" ".join([s["num"], s["title"], s["want"], s["sothat"], s["outline"],
                                       " ".join(s["frs"])]).lower(), quote=True)
        H.append(f'<div class="story s-{cls}" data-status="{s["status"]}" data-search="{search}" id="story-{s["en"]}-{s["mn"]}">')
        H.append('<div class="story-head">')
        H.append(f'<span class="snum">{s["num"]}</span>')
        H.append(f'<span class="stitle">{html.escape(s["title"])}</span>')
        H.append(chip((s["en"], s["mn"])))
        H.append(f'<span class="badge {cls}">{STATUS_LABEL[s["status"]]}</span>')
        H.append('</div>')
        if s["want"] or s["sothat"]:
            H.append('<div class="scope">')
            if s["persona"]:
                H.append(f'<span class="lbl">As {html.escape(s["persona"])}</span>')
            if s["want"]:
                H.append(f'<div class="want">{inline_md(s["want"])}</div>')
            if s["sothat"]:
                H.append(f'<div class="sothat"><em>So that</em> {inline_md(s["sothat"])}</div>')
            H.append('</div>')
        if s["story_notes"]:
            H.append(md_block(s["story_notes"]))
        if s["outline"]:
            H.append('<div class="scope"><span class="lbl">Scope — vázlat, AC még nincs</span>' + md_block(s["outline"]) + '</div>')
        if s["frs"]:
            H.append('<div class="frlist">' + " ".join(
                f'<a class="fr" href="#fr-{f}">{f}</a>' for f in s["frs"]) + '</div>')
        if s["scenarios"]:
            H.append(f'<details class="ac"><summary>Acceptance criteria ({len(s["scenarios"])} jelenet)</summary>')
            for sc in s["scenarios"]:
                H.append('<div class="scenario">')
                for kw, txt, note in sc:
                    H.append(f'<div class="step"><span class="kw {kw}">{kw}</span> {inline_md(txt)}</div>')
                    if note:
                        H.append(f'<blockquote class="note">{inline_md(note)}</blockquote>')
                H.append('</div>')
            H.append('</details>')
        H.append('</div>')
    H.append('</section>')

H.append('<div id="emptyHint" class="empty-hint">Nincs a szűrőnek megfelelő story.</div>')

# glossary
if fr_glossary:
    H.append('<h2 id="glossary">FR szótár</h2>')
    H.append('<p>Rövid FR-leírások az <code>epics.md</code> Requirements Inventory szekciójából '
             '(a forrásban néhol „…”-vel rövidítve).</p>')
    H.append('<div class="glossary">')
    for f in sorted(fr_glossary, key=lambda x: int(x[2:])):
        H.append(f'<div class="g" id="fr-{f}"><b>{f}</b> — {inline_md(fr_glossary[f])}</div>')
    H.append('</div>')

# deferred work
if deferred_text.strip():
    H.append('<h2>Deferred work (code review-ból elhalasztva)</h2>')
    H.append('<div class="epic-desc">' + md_block(deferred_text) + '</div>')

H.append('<footer>MoonBlokz BMAD story-scope · automatikusan generálva a '
         '<code>bmad-stories-summary.gen.py</code> szkripttel. Újrafuttatás frissíti a státuszokat.</footer>')

H.append('<script type="module">' + MERMAID_JS + '</script>')
H.append('<script>' + FILTER_JS + '</script>')
H.append('</body></html>')

OUT.write_text("".join(H), encoding="utf-8")
print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
print(f"epics={len(epics)} stories={len(all_stories)} counts={counts}")
print(f"fr_glossary={len(fr_glossary)} coverage_rows={len(coverage)}")
