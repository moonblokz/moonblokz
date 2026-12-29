#!/usr/bin/env python3
"""Generates story-6-9-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 6.9, the
signing-key boundary (storage control-plane split). Code lines come verbatim
from git; byte values and CRCs are computed here (zlib.crc32 is the same
CRC-32 the backends implement) and asserted against the pinned test values;
footprint numbers come from story-6-9-review.footprint.json.
Run: python3 -I story-6-9-review.gen.py
"""
import ast, difflib, json, re, struct, subprocess, zlib

WS = __file__.rsplit("/", 1)[0]
ST = WS + "/moonblokz-storage"
BC = WS + "/moonblokz-blockchain"
KB = WS + "/moonblokz-info"
OUT = WS + "/story-6-9-review.html"
FPJ = WS + "/story-6-9-review.footprint.json"
BRANCH = "story-6-9-signing-key-boundary"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def show(repo, ref, path):
    return git(repo, "show", "%s:%s" % (ref, path)).split("\n")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def attr(s):
    return esc(s).replace('"', "&quot;")


def nb(n):
    return "{:,}".format(n).replace(",", "&#xA0;")


ST_BASE = git(ST, "merge-base", "main", BRANCH).strip()[:7]
ST_HEAD = git(ST, "rev-parse", "--short", BRANCH).strip()
BC_BASE = git(BC, "merge-base", "main", BRANCH).strip()[:7]
BC_HEAD = git(BC, "rev-parse", "--short", BRANCH).strip()
KB_BASE = git(KB, "merge-base", "main", BRANCH).strip()[:7]
KB_HEAD = git(KB, "rev-parse", "--short", BRANCH).strip()

# --------------------------------------------------------------------------- shared design (6.17 page)
_tree = ast.parse(open(WS + "/story-6-17-review.gen.py", encoding="utf-8").read())
_C = {n.targets[0].id: ast.literal_eval(n.value) for n in _tree.body
      if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
      and n.targets[0].id in ("CSS", "SCRIPTS", "EXTRA_CSS")}
JS = "<script>" + _C["SCRIPTS"].split("</script>\n<script>", 1)[1]   # no mermaid on this page
MY_CSS = """
.sw{display:grid;grid-template-columns:34px minmax(150px,1fr) minmax(150px,1fr) minmax(150px,1fr) minmax(150px,1fr);
  border:1px solid var(--border);border-radius:6px;overflow:hidden;font-size:.8rem;min-width:760px}
.sw>div{padding:7px 9px;border-bottom:1px solid var(--border);border-right:1px solid var(--border);background:var(--surface);line-height:1.4}
.sw>div.h{background:var(--surface2);font-size:.66rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);font-weight:600}
.sw>div.n{font-family:var(--mono);color:var(--muted);text-align:center}
.sw .act{border-radius:4px;padding:5px 7px;border:1px solid var(--border);background:var(--surface2);cursor:help}
.sw .act.here{background:var(--accent-soft);border-color:var(--accent)}
.sw .act.later{border-style:dashed;color:var(--muted)}
.sw .act.same{color:var(--ink)}
.sw .act small{display:block;color:var(--muted);font-size:.7rem;margin-top:2px}
.sw .act code{font-size:.75rem}
.bm{display:grid;grid-template-columns:repeat(10,auto);gap:4px;font-size:.74rem;min-width:760px}
.bf{border:1px solid var(--border);border-radius:4px;padding:5px 7px;background:var(--surface2);cursor:help;line-height:1.35}
.bf b{display:block;font-family:var(--mono);font-size:.74rem;color:var(--ink)}
.bf span{display:block;color:var(--muted);font-variant-numeric:tabular-nums;font-family:var(--mono);font-size:.7rem}
.bf.key{background:var(--del-bg);border-color:var(--risk)}
.bf.dat{background:var(--accent-soft);border-color:var(--accent)}
.bf.meta{border-style:dashed}
.route{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px;margin-top:12px}
@media (max-width:900px){.route{grid-template-columns:minmax(0,1fr)}}
.rbox{border:1px solid var(--border);border-radius:6px;padding:9px 11px;background:var(--surface);font-size:.82rem}
.rbox.key{border-left:4px solid var(--risk)}.rbox.dat{border-left:4px solid var(--accent)}
.rbox h5{margin:0 0 4px;font-size:.8rem}
.rbox pre{margin:6px 0 0;font-family:var(--mono);font-size:.74rem;white-space:pre-wrap;overflow-wrap:anywhere;color:var(--ink)}
.rep{display:grid;grid-template-columns:90px minmax(170px,1fr) minmax(150px,1fr) minmax(170px,1.2fr);border:1px solid var(--border);
  border-radius:5px;overflow:hidden;font-size:.8rem;min-width:640px}
.rep>div{padding:6px 9px;border-bottom:1px solid var(--border);background:var(--surface)}
.rep>div.h{background:var(--surface2);font-size:.66rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);font-weight:600}
.rep .bad{color:var(--risk);font-family:var(--mono)}.rep .good{color:var(--ok);font-family:var(--mono)}
td.num.grow{color:var(--warn)}td.num.shrink{color:var(--ok)}td.num.flat{color:var(--muted)}
.hx{font-family:var(--mono);font-size:.76rem}
"""
CSS = _C["CSS"].replace("</style>", _C["EXTRA_CSS"] + MY_CSS + "</style>")


def cl(kind, text, tip=None):
    t = ' data-tip="%s"' % attr(tip) if tip else ""
    return '<div class="cl %s"%s>%s</div>' % (kind, t, esc(text) if text else "&#xA0;")


# --------------------------------------------------------------------------- the diff
def numstat(repo, base, head):
    out = []
    for l in git(repo, "diff", "--numstat", "%s..%s" % (base, head)).strip().split("\n"):
        a, d, p = l.split("\t")
        out.append((int(a), int(d), p))
    return out


NS_ST = [x for x in numstat(ST, ST_BASE, ST_HEAD) if x[2].startswith("src/")]
NS_BC = [x for x in numstat(BC, BC_BASE, BC_HEAD) if x[2].startswith("src/")]
NS_DOC = [x for x in numstat(ST, ST_BASE, ST_HEAD) if not x[2].startswith("src/")]
NS_KB = numstat(KB, KB_BASE, KB_HEAD)
ADD = sum(a for a, _, _ in NS_ST + NS_BC)
DEL = sum(d for _, d, _ in NS_ST + NS_BC)


def budget():
    """The skill's awk split of the added source lines, with test files and `mod tests` counted as tests."""
    b = dict(tot=0, code=0, doc=0, tests=0, misc=0)
    for repo, base, head in ((ST, ST_BASE, ST_HEAD), (BC, BC_BASE, BC_HEAD)):
        intest = False
        for l in git(repo, "diff", "%s..%s" % (base, head), "--", "src/").split("\n"):
            if l.startswith("diff --git"):
                intest = "/tests/" in l or "conformance.rs" in l
                continue
            if "mod tests" in l:
                intest = True
            if l.startswith("@@") or not l.startswith("+") or l.startswith("+++"):
                continue
            b["tot"] += 1
            body = l[1:].strip()
            if intest:
                b["tests"] += 1
            elif body.startswith(("///", "//!")):
                b["doc"] += 1
            elif body.startswith("//") or body == "" or body.startswith("#["):
                b["misc"] += 1
            else:
                b["code"] += 1
    return b


B = budget()
assert B["tot"] == ADD, (B, ADD)

COMMITS = [("moonblokz-storage", c.split(" ", 1)) for c in
           git(ST, "log", "--reverse", "--format=%h %s", "%s..%s" % (ST_BASE, ST_HEAD)).strip().split("\n")]
COMMITS += [("moonblokz-blockchain", c.split(" ", 1)) for c in
            git(BC, "log", "--reverse", "--format=%h %s", "%s..%s" % (BC_BASE, BC_HEAD)).strip().split("\n")]
COMMITS += [("moonblokz-info", c.split(" ", 1)) for c in
            git(KB, "log", "--reverse", "--format=%h %s", "%s..%s" % (KB_BASE, KB_HEAD)).strip().split("\n")]

# The footprint was measured before the review commit; prove that commit touched no compiled production line.
REVIEW_COMMIT = [h for r, (h, s) in COMMITS if r == "moonblokz-storage" and s.startswith("test(storage)")][0]
MEASURED_AT = git(ST, "rev-parse", "--short", REVIEW_COMMIT + "^").strip()
for path in ("src/lib.rs", "src/backend_memory.rs", "src/backend_rp2040.rs"):
    old, new = show(ST, MEASURED_AT, path), show(ST, REVIEW_COMMIT, path)
    cut = lambda L: L[:next((i for i, l in enumerate(L) if l.startswith("mod tests")), len(L))]
    for op in difflib.ndiff(cut(old), cut(new)):
        if op[:2] in ("+ ", "- "):
            assert op[2:].strip().startswith("///") or op[2:].strip() == "", (path, op)

# --------------------------------------------------------------------------- tests (static count of #[test])
def tests_of(lines):
    names, body = {}, None
    for i, l in enumerate(lines):
        if l.strip() == "#[test]":
            j = i + 1
            while not re.match(r"\s*fn ", lines[j]):
                j += 1
            name = re.match(r"\s*fn (\w+)", lines[j]).group(1)
            ind = re.match(r"(\s*)", lines[j]).group(1)
            k = j
            while lines[k] != ind + "}":
                k += 1
            names[name] = "\n".join(lines[j:k + 1])
    return names


TEST_FILES = [(ST, ST_BASE, ST_HEAD, "src/backend_memory.rs", "memory"),
              (ST, ST_BASE, ST_HEAD, "src/backend_rp2040.rs", "rp2040"),
              (ST, ST_BASE, ST_HEAD, "src/conformance.rs", "both")]
T_OLD, T_NEW = {}, {}
for repo, b, h, p, tag in TEST_FILES:
    T_OLD[p], T_NEW[p] = tests_of(show(repo, b, p)), tests_of(show(repo, h, p))
COUNT = {}
for p in T_OLD:
    COUNT[p] = (len(T_OLD[p]), len(T_NEW[p]))
MEM = (COUNT["src/backend_memory.rs"][0] + COUNT["src/conformance.rs"][0],
       COUNT["src/backend_memory.rs"][1] + COUNT["src/conformance.rs"][1])
RP = (COUNT["src/backend_rp2040.rs"][0] + COUNT["src/conformance.rs"][0],
      COUNT["src/backend_rp2040.rs"][1] + COUNT["src/conformance.rs"][1])
assert MEM == (23, 27) and RP == (31, 36), (MEM, RP)   # equals the cargo test counts recorded in the story

# --------------------------------------------------------------------------- the control plane, computed
PKS, IPS, MBS = 32, 100, 2016
OFF = {}
o = 0
for name, size in (("version", 1), ("key_size", 1), ("private_key", PKS), ("own_node_id", 4), ("init_params_size", 1),
                   ("init_params", IPS), ("max_block_size", 4), ("chain_config", MBS), ("crc32", 4)):
    OFF[name] = (o, o + size)
    o += size
ENTRY = o
assert ENTRY == 2163
KEY = bytes(range(1, PKS + 1))
NODE_ID = 0x01020304
CFG_MEM = bytes([1, 55]) + bytes(MBS - 2)
CFG_RP = bytes([55]) + bytes(MBS - 1)


def entry(cfg, key=KEY):
    e = bytes([1, PKS]) + key + struct.pack("<I", NODE_ID) + bytes([IPS]) + bytes([9] * IPS) + struct.pack("<I", MBS) + cfg
    return e + struct.pack("<I", zlib.crc32(e))


E_MEM, E_RP = entry(CFG_MEM), entry(CFG_RP)
CRC_MEM, CRC_RP = struct.unpack("<I", E_MEM[-4:])[0], struct.unpack("<I", E_RP[-4:])[0]
RESIDUE = zlib.crc32(E_MEM)
RESIDUE2 = zlib.crc32(entry(CFG_RP, key=bytes(PKS)))


def pinned(path, rx):
    src = "\n".join(show(ST, ST_HEAD, path))
    return int(re.search(rx, src).group(1).replace("_", ""), 16)


assert CRC_MEM == pinned("src/backend_memory.rs", r"u32::from_le_bytes\(stored_crc\), (0x[0-9a-f_]+)\)")
assert CRC_RP == pinned("src/backend_rp2040.rs", r"u32::from_le_bytes\(stored_crc\), (0x[0-9a-f_]+)\)")
assert RESIDUE == RESIDUE2 == 0x2144DF1C
OLD_GOLDEN = int(re.search(r"(0x2144_df1c)", "\n".join(show(ST, MEASURED_AT, "src/backend_memory.rs"))).group(1).replace("_", ""), 16)
assert OLD_GOLDEN == RESIDUE
BAD = bytearray(E_MEM)
BAD[OFF["private_key"][0]] ^= 0xFF
BAD_CRC = zlib.crc32(bytes(BAD[:-4]))


def hx(b, n=4):
    s = " ".join("%02x" % x for x in b[:n])
    return s + (" &#x2026;" if len(b) > n else "")


# --------------------------------------------------------------------------- function units (old vs new)
DECL = re.compile(r"^(\s*)(pub(\([a-z]+\))? )?fn (\w+)")


def fn_units(lines):
    stop = next((i for i, l in enumerate(lines) if l.startswith("mod tests")), len(lines))
    out = {}
    for i in range(stop):
        m = DECL.match(lines[i])
        if not m:
            continue
        ind, name = m.group(1), m.group(4)
        s = i
        while s > 0 and lines[s - 1].strip().startswith(("///", "#[")):
            s -= 1
        e = i
        while lines[e] != ind + "}":
            e += 1
        key = name
        while key in out:
            key += "'"
        out[key] = lines[s:e + 1]
    return out


def use_block(lines):
    i = next(i for i, l in enumerate(lines) if l.startswith("use crate::{"))
    j = next(j for j in range(i, len(lines)) if lines[j].startswith("};"))
    return lines[i:j + 1]


TIPS = [
    ("ControlRecord, INIT_PARAMS_SIZE", "Imports the crate-private record that carries the key next to ControlPlaneData (D2)."),
    ("fn serialize_record(record: &ControlRecord)", "The serializer takes the record with the key: the persisted entry still holds it at bytes 2..34."),
    ("fn serialize_control_record(record: &ControlRecord)", "The serializer takes the record with the key: the persisted entry still holds it at bytes 2..34."),
    (".copy_from_slice(&record.private_key)", "Unchanged line: the key is written at the same offset as before, so the layout is byte-identical."),
    ("record.data.own_node_id", "The public fields now live one level down, in record.data; same bytes, same offsets."),
    ("record.data.init_params", "The public fields now live one level down, in record.data; same bytes, same offsets."),
    ("&record.data.chain_configuration", "The chain-config block is read from record.data; written at the same offset."),
    (") -> Result<ControlRecord, StorageError>", "Every internal read now yields the full record: key plus public data."),
    ("Ok(ControlRecord {", "Deserialization builds the record: the key stays in the outer field..."),
    ("data: ControlPlaneData {", "...and the three public fields go into the ControlPlaneData that load_control_data returns."),
    ("Option<ControlRecord>", "Replica scan keeps the first valid full record, key included, so the repair rewrites the key too."),
    ("fn write_record_to_all_replicas(&mut self, record: &ControlRecord)", "Replica writes take the full record; otherwise init / set_chain_configuration / repair would write a zero key."),
    ("record: &ControlRecord,", "Replica writes take the full record; otherwise init / set_chain_configuration / repair would write a zero key."),
    ("pub fn load_private_key(&mut self) -> Result<[u8; PRIVATE_KEY_SIZE], StorageError>", "New inherent method, outside StorageTrait (DEC-267): only code that names the concrete backend can call it; a consumer bound by S: StorageTrait cannot."),
    ("Ok(self.load_primary_record_and_repair()?.private_key)", "Same replica, same errors, same repair as load_control_data; returns only the 32-byte key."),
    ("Ok(self.load_primary_control_record_and_repair()?.private_key)", "Same replica, same errors, same repair as load_control_data; returns only the 32-byte key."),
    ("Ok(self.load_primary_record_and_repair()?.data)", "The trait method returns only the public part; the key bytes are dropped here (not zeroized: deferred, threat model NFR6)."),
    ("Ok(self.load_primary_control_record_and_repair()?.data)", "The trait method returns only the public part; the key bytes are dropped here (not zeroized: deferred, threat model NFR6)."),
    ("let record = ControlRecord {", "init builds the record with the key; init's signature is unchanged (provisioning /I_<id>_<key>_ still works)."),
    ("if record.data.chain_configuration.is_some()", "Set-once guard, unchanged in meaning."),
    ("record.data.chain_configuration = Some(", "Read-modify-write: the record was loaded with its key, so rewriting all replicas keeps it (the D2 regression the tests pin)."),
    ("pub private_key: [u8; PRIVATE_KEY_SIZE],", "Removed: ControlPlaneData no longer carries the key (storage FR11)."),
    ("pub(crate) struct ControlRecord {", "New crate-private record (D2): never leaves the crate; the unit of serialize / repair / rewrite."),
    ('#[cfg(any(feature = "backend-memory", feature = "backend-rp2040"))]', "Only a build with a backend uses it; the blockchain builds storage with no backend, where it would be dead code."),
    ("/// ```compile_fail,E0599", "A doctest that must FAIL to compile with E0599 (no method found): pins that StorageTrait has no key method."),
    ("///     let _ = storage.load_private_key();", "The call a trait-bound consumer (the blockchain) would need; the compiler rejects it."),
    ("/// The private key is persisted in plaintext", "Review fix: the plaintext-at-rest notice now sits where the key is written."),
    ("/// The private key is not part of it (FR11).", "Trait doc: the control-plane load returns no key."),
]


def tip_for(text):
    for sub, tip in TIPS:
        if sub in text:
            return tip
    return None


def render_diff(old, new, elide_doc=True):
    rows = []
    sm = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    pend = []

    def flush():
        if not pend:
            return
        kind = pend[0][0]
        if elide_doc and len(pend) > 3:
            first = pend[0][1].strip()
            rows.append('<div class="cl el" data-tip="%s">%s</div>' % (
                attr("%d doc-comment lines (%s), elided. First line: %s" % (
                    len(pend), "unchanged" if kind == "ctx" else "added", first)),
                esc(re.match(r"\s*", pend[0][1]).group(0) + "/// %d doc-comment lines" % len(pend))))
        else:
            rows.extend(cl(k, t, tip_for(t) if k != "ctx" or tip_for(t) else None) for k, t in pend)
        pend.clear()

    for op, i1, i2, j1, j2 in sm.get_opcodes():
        seq = []
        if op == "equal":
            seq = [("ctx", l) for l in old[i1:i2]]
        else:
            seq = [("del", l) for l in old[i1:i2]] + [("add", l) for l in new[j1:j2]]
        for k, t in seq:
            is_doc = t.strip().startswith("///") and "compile_fail" not in t
            if is_doc and (not pend or pend[0][0] == k):
                pend.append((k, t))
                continue
            flush()
            if is_doc:
                pend.append((k, t))
                continue
            rows.append(cl(k, t, tip_for(t)))
    flush()
    return "".join(rows)


def counts(old, new):
    a = d = 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=old, b=new, autojunk=False).get_opcodes():
        if op != "equal":
            d += i2 - i1
            a += j2 - j1
    return a, d


# --------------------------------------------------------------------------- cards
def card(kind, title, tags, what, why, notes, code, cap, scrutiny="", cid=""):
    tg = "".join('<span class="tag %s"%s>%s</span>' % (c, (' data-tip="%s"' % attr(t)) if t else "", esc(x)) for c, x, t in tags)
    nt = ("<ul class=\"notes\">%s</ul>" % "".join("<li>%s</li>" % n for n in notes)) if notes else ""
    return ('<article class="card"%s><header><p class="kicker">%s</p><h4><code>%s</code></h4><div class="tags">%s</div></header>'
            '<div class="expl"><p><span class="lab">What</span>%s</p><p><span class="lab">Why / where it runs</span>%s</p>%s</div>%s'
            '<div class="codewrap"><div class="cap">%s</div><div class="code">%s</div></div></article>'
            % ((' id="%s"' % cid) if cid else "", kind, esc(title), tg, what, why, nt, scrutiny, cap, code))


def scrut(level, glyph, head, body):
    return ('<div class="scrutiny %s"><span class="glyph">%s</span><div><b>%s</b> %s</div></div>' % (level, glyph, head, body))


ADD_T = ("add", "added", None)
MOD_T = ("mod", "modified", None)
T_BOUND = ("mod", "key boundary", "Storage FR11 / FR54, blockchain FR68: the blockchain never receives the signing key.")
T_REC = ("mod", "record carries the key", "D2: a crate-private ControlRecord keeps the key through serialize, repair and rewrite.")
T_LAYOUT = ("mod", "layout unchanged", "The persisted control-plane bytes are identical (pinned by the stored-CRC golden).")

BACKENDS = {
    "memory": dict(path="src/backend_memory.rs", load="load_primary_record_and_repair", ser="serialize_record",
                   de="deserialize_record", write="write_record_to_all_replicas"),
    "rp2040": dict(path="src/backend_rp2040.rs", load="load_primary_control_record_and_repair", ser="serialize_control_record",
                   de="deserialize_control_record", write="write_control_record_to_replica", read="read_control_record_from_replica"),
}

EXPL = {
    "uses": ("modified", [T_REC], "The backend imports <code>ControlRecord</code> next to <code>ControlPlaneData</code>.",
             "Compile-time wiring only.", []),
    "ser": ("modified", [T_REC, T_LAYOUT],
            "The serializer takes a <code>ControlRecord</code>. The key is still written at bytes 2..34 from <code>record.private_key</code>; "
            "the public fields are read from <code>record.data</code>.",
            "Runs on every control-plane write: <code>init</code>, <code>set_chain_configuration</code> and every replica repair. "
            "The writes are the same bytes at the same offsets as before, which the stored-CRC golden pins.", []),
    "de": ("modified", [T_REC, T_LAYOUT],
           "The deserializer returns a <code>ControlRecord</code>: the key in the outer field, the three public fields in "
           "<code>data</code>. Every check (all-zero, CRC, version, sizes, capacity, chain-config parse) is unchanged and in the same order.",
           "Called for each replica in the scan; the first valid record wins. Both <code>load_control_data</code> and "
           "<code>load_private_key</code> go through it.", []),
    "load": ("modified", [T_REC],
             "Only the type changes: the replica scan keeps the first valid <code>ControlRecord</code> and repairs the invalid replicas from it.",
             "The single read path behind both public loads, so the two calls cannot disagree on errors or on which replica they read "
             "(per call; two calls are two scans &#x2014; see the deferred Story 12.1 note).", []),
    "write": ("modified", [T_REC], "Replica writes take the full record.",
              "If this took <code>ControlPlaneData</code>, every write would have to invent a key: the bug D2 exists to prevent.", []),
    "read": ("modified", [T_REC], "Reads one replica page into a <code>ControlRecord</code>.", "Used by the replica scan.", []),
    "load_private_key": ("added", [ADD_T, T_BOUND],
                         "A new <b>inherent</b> method on the backend struct, not on <code>StorageTrait</code>. It returns the 32-byte key "
                         "from the same scan <code>load_control_data</code> uses.",
                         "Its only intended caller is the node runtime at boot, which hands the key to the crypto module (Story 12.1, "
                         "the bridge). The blockchain is generic over <code>S: StorageTrait</code>, so it cannot name this method.",
                         ["The doc comment carries the plaintext-at-rest notice and an example (storage FR51: one example per public "
                          "function; the memory one runs as a doctest, the rp2040 one is <code>ignore</code> like that backend&#x2019;s other examples)."]),
    "init": ("modified", [T_REC], "<code>init</code> builds a <code>ControlRecord</code>; its signature (key, node id, init params) is unchanged.",
             "Provisioning: the node&#x2019;s <code>/I_&lt;id&gt;_&lt;key&gt;_</code> command calls it. Unchanged on purpose (epic AC1).", []),
    "set_chain_configuration": ("modified", [T_REC],
                                "The set-once guard and the assignment now go through <code>record.data</code>.",
                                "The FR8 durable lock. This is a read-modify-write of the whole record, so it is the place where a "
                                "key-less record type would have zeroed the key on flash.", []),
    "load_control_data": ("modified", [T_BOUND], "Returns <code>record.data</code> instead of the whole record.",
                          "The trait method the blockchain calls in <code>initialize_from_storage</code> and in the genesis "
                          "not-initialized probe. From here on, no key value can reach it.", []),
}
SCRUT = {
    ("memory", "set_chain_configuration"): scrut("risk", "&#x26A0;", "The load-bearing rewrite.",
        "Check that <code>record</code> here is the full <code>ControlRecord</code> from the scan, so all three replicas are rewritten with "
        "the key. The mutation run (zero the key just before this assignment) fails the backend&#x2019;s survival test and the "
        "conformance test on both backends."),
    ("memory", "load_control_data"): scrut("info", "i", "Key bytes on the caller&#x2019;s stack.",
        "The full record, key included, is deserialized in the caller&#x2019;s call chain and dropped without zeroizing. "
        "Accepted under the threat model (plaintext at rest, one address space on RP2040) and deferred; it is still less exposure "
        "than before, when the key was returned outright."),
}


def backend_cards(tag):
    cfg = BACKENDS[tag]
    path = cfg["path"]
    old_l, new_l = show(ST, ST_BASE, path), show(ST, ST_HEAD, path)
    old_u, new_u = fn_units(old_l), fn_units(new_l)
    order = [("uses", None), ("ser", cfg["ser"]), ("de", cfg["de"])]
    if "read" in cfg:
        order.append(("read", cfg["read"]))
    order += [("write", cfg["write"]), ("load", cfg["load"]), ("load_private_key", "load_private_key"),
              ("init", "init"), ("set_chain_configuration", "set_chain_configuration"), ("load_control_data", "load_control_data")]
    out = []
    for key, fn in order:
        if fn is None:
            o, n, title = use_block(old_l), use_block(new_l), "use crate::{ ... }"
        else:
            o, n, title = old_u.get(fn, []), new_u[fn], fn
        if o == n:
            continue
        a, d = counts(o, n)
        kind, tags, what, why, notes = EXPL[key]
        tags = [MOD_T if kind == "modified" else ADD_T] + [t for t in tags if t is not ADD_T]
        start = next(i for i, l in enumerate(new_l) if l == n[0]) + 1
        out.append(card("%s &#xB7; +%d &#x2212;%d" % (kind, a, d), title, tags, what, why, notes, render_diff(o, n),
                        "%s:%d &#xB7; %s, %s &#x2192; %s" % (path, start, "import block" if fn is None else "whole function",
                                                              ST_BASE, ST_HEAD), SCRUT.get((tag, key), "")))
    return "".join(out)


def lib_cards():
    out = []
    hunks = re.split(r"\n(?=@@)", git(ST, "diff", "-U3", "%s..%s" % (ST_BASE, ST_HEAD), "--", "src/lib.rs"))[1:]
    meta = [
        ("ControlPlaneData", [T_BOUND],
         "The public struct loses <code>private_key</code>. Its doc now says where the key comes from instead, and carries a "
         "<code>compile_fail</code> doctest proving a <code>StorageTrait</code>-bound function cannot call <code>load_private_key</code>.",
         "Returned by <code>StorageTrait::load_control_data</code>, which is all the blockchain ever sees of the control plane.",
         scrut("warn", "&#x25B2;", "What the doctest proves, and what it does not.",
               "<code>compile_fail,E0599</code> passes only if the snippet fails with &#x201C;no method found&#x201D;. It pins the "
               "trait boundary; code that names the concrete <code>MemoryBackend</code> / <code>Rp2040Backend</code> type (the "
               "blockchain&#x2019;s own tests do) can still call the method, by design.")),
        ("ControlRecord", [T_REC],
         "A new crate-private struct, <code>ControlPlaneData</code> plus the key, gated on a backend feature. The hunk runs on "
         "into <code>StorageTrait::init</code>&#x2019;s doc, which now states the plaintext-at-rest model (moved from the old struct doc).",
         "The unit both backends serialize, repair and rewrite; it never leaves the crate.", ""),
        ("StorageTrait docs", [("mod", "docs only", None)],
         "One doc line: <code>load_control_data</code> says it returns no key.",
         "No signature on the trait changed.", ""),
    ]
    for i, h in enumerate(hunks):
        lines = h.split("\n")
        start = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", lines[0]).group(1))
        rows = []
        for l in lines[1:]:
            if l.startswith("\\") or l == "":
                continue
            k = {"+": "add", "-": "del", " ": "ctx"}[l[0]]
            rows.append(cl(k, l[1:], tip_for(l[1:])))
        name, tags, what, why, sc = meta[min(i, len(meta) - 1)] if i < 2 else meta[2]
        if i >= 3:
            out[-1] = out[-1].replace("</div></div></article>", '<div class="cl el">&#x22EF;</div>' + "".join(rows)
                                      + "</div></div></article>", 1)
            continue
        a = sum(1 for l in lines[1:] if l.startswith("+"))
        d = sum(1 for l in lines[1:] if l.startswith("-"))
        out.append(card("%s &#xB7; +%d &#x2212;%d" % ("added" if d == 0 and i == 1 else "modified", a, d), name,
                        [MOD_T if not (d == 0 and i == 1) else ADD_T] + tags, what, why, [], "".join(rows),
                        "src/lib.rs:%d &#xB7; git diff -U3 hunk %d, %s &#x2192; %s" % (start, i + 1, ST_BASE, ST_HEAD), sc))
    return "".join(out)


def bc_card():
    d = git(BC, "diff", "-U4", "%s..%s" % (BC_BASE, BC_HEAD), "--", "src/")
    rows = []
    for l in d.split("\n"):
        if l.startswith(("diff ", "index ", "--- ", "+++ ")) or l == "":
            continue
        if l.startswith("@@"):
            rows.append('<div class="cl el">%s</div>' % esc(l))
            continue
        k = {"+": "add", "-": "del", " ": "ctx"}[l[0]]
        tip = "Removed: the test double no longer constructs a key (AC3); ControlPlaneData has no such field." if k == "del" else None
        rows.append(cl(k, l[1:], tip))
    return card("modified (test) &#xB7; +0 &#x2212;2", "CorruptSlotsStorage / BlockWriteFailsStorage :: load_control_data",
                [MOD_T, ("mod", "test doubles", None)],
                "The two hand-written <code>StorageTrait</code> doubles stop putting a key into <code>ControlPlaneData</code>.",
                "The blockchain&#x2019;s whole change: no production line moved, because it only ever read "
                "<code>chain_configuration</code> (restart) or <code>is_err()</code> (genesis probe) from the control plane.",
                [], "".join(rows), "moonblokz-blockchain src/api/tests/mod.rs &#xB7; %s &#x2192; %s" % (BC_BASE, BC_HEAD))


def golden_card():
    path = "src/backend_memory.rs"
    new = fn_units(show(ST, ST_HEAD, path)[:])  # tests are after `mod tests`; extract manually
    L = show(ST, ST_HEAD, path)
    i = next(i for i, l in enumerate(L) if "fn control_plane_layout_matches_pre_split_bytes" in l)
    s = i
    while L[s - 1].strip().startswith(("///", "#[")):
        s -= 1
    e = i
    while L[e] != "    }":
        e += 1
    tips = {"0x0ac7_ba57": "The stored CRC field, captured on main before the change (worked example 1 recomputes it).",
            '#[cfg(feature = "block-size-2016")]': "The value depends on MAX_BLOCK_SIZE (entry size), so it holds for the reference tier only.",
            "stored_crc.copy_from_slice(&entry[CONTROL_CRC32_OFFSET..CONTROL_CRC32_OFFSET + 4]);":
                "Reads the stored CRC field, not CRC32(entry): the latter is the CRC-32 residue for every valid entry."}
    rows = "".join(cl("add", l, next((t for k, t in tips.items() if k in l), None)) for l in L[s:e + 1])
    return card("added in code review &#xB7; test", "control_plane_layout_matches_pre_split_bytes (memory)",
                [ADD_T, T_LAYOUT],
                "Pins the stored CRC field of replica 0 after <code>init</code> + <code>set_chain_configuration</code>. The rp2040 twin "
                "pins <code>0x%08x</code> on its own page layout." % CRC_RP,
                "The OTA-rollback argument rests on this test: an older firmware must read the newer control plane and vice versa.",
                [], rows, "%s:%d (in mod tests) &#xB7; HEAD %s" % (path, s + 1, ST_HEAD),
                scrut("risk", "&#x26A0;", "Its first version was vacuous.",
                      "It pinned <code>CRC32(entry)</code> = <code>0x2144df1c</code>, the CRC-32 residue every valid entry yields "
                      "(worked example 2). All three review layers found it; the fix was checked with a symmetric layout mutation "
                      "(key and node-id offsets swapped), which now fails only this test on both backends."))


# --------------------------------------------------------------------------- footprint
FP = json.load(open(FPJ, encoding="utf-8"))
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
ENTRIES = ("process_genesis", "initialize_from_storage", "receive_block", "receive_support", "on_tick")


def kib(n):
    return "%.2f&#xA0;KiB" % (n / 1024.0)


def delta(d):
    return ("grow" if d > 0 else ("shrink" if d < 0 else "flat")), (("%+d&#xA0;B" % d) if d else "0")


def footprint_rows():
    b, a = FP["schemes"]["schnorr"]["before"], FP["schemes"]["schnorr"]["after"]
    rows = [("Binary size (flash, estimated node)", b["estimate"]["flash"], a["estimate"]["flash"]),
            ("&#xA0;&#xA0;of which the blockchain probe", b["blockchain"]["flash"], a["blockchain"]["flash"]),
            ("&#xA0;&#xA0;of which the node firmware itself", b["node"]["flash"], a["node"]["flash"]),
            ("RAM without stack (static, estimated node)", b["estimate"]["ram_other"], a["estimate"]["ram_other"]),
            ("Stack: Core 1 reservation (blockchain task)", b["estimate"]["stack_reserved"], a["estimate"]["stack_reserved"]),
            ("Stack: blockchain worst-case peak", b["estimate"]["stack_peak"], a["estimate"]["stack_peak"])]
    rows += [("Stack peak: <code>%s</code>" % e, b["blockchain"]["stack"][e], a["blockchain"]["stack"][e]) for e in ENTRIES]
    out = []
    for label, x, y in rows:
        c, ch = delta(y - x)
        out.append('<tr><td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num %s">%s</td></tr>'
                   % (label, kib(x), kib(y), c, ch))
    return "".join(out)


def scheme_rows():
    out = []
    for s in SCHEMES:
        b, a = FP["schemes"][s]["before"], FP["schemes"][s]["after"]
        cells = []
        for x, y in ((b["blockchain"]["stack"]["initialize_from_storage"], a["blockchain"]["stack"]["initialize_from_storage"]),
                     (b["blockchain"]["stack"]["process_genesis"], a["blockchain"]["stack"]["process_genesis"]),
                     (b["estimate"]["stack_peak"], a["estimate"]["stack_peak"]),
                     (b["node"]["flash"], a["node"]["flash"]),
                     (b["blockchain"]["flash"], a["blockchain"]["flash"]),
                     (b["blockchain"]["ram"], a["blockchain"]["ram"]),
                     (b["budget"]["core1_required"], a["budget"]["core1_required"])):
            c, ch = delta(y - x)
            cells.append('<td class="num">%s &#x2192; %s</td><td class="num %s">%s</td>' % (nb(x), nb(y), c, ch))
        out.append('<tr><th scope="row">%s</th>%s<td class="num">%s</td></tr>'
                   % (s, "".join(cells), nb(a["budget"]["max_nodes_fit"])))
    return "".join(out)


# --------------------------------------------------------------------------- figures
def swimlane():
    H = ['<div class="h">#</div><div class="h">Operator / USB console</div><div class="h">Node runtime (moonblokz-node)</div>'
         '<div class="h">Storage control plane</div><div class="h">Blockchain module</div>']
    def act(cls, text, small, tip):
        return '<div class="act %s" data-tip="%s">%s<small>%s</small></div>' % (cls, attr(tip), text, small)
    E = "<div></div>"
    rows = [
        ("1", act("same", "<code>/I_&lt;id&gt;_&lt;key_hex&gt;_</code>", "provisioning, unchanged",
                  "The operator types the node id and the 64-hex-digit key over USB (moonblokz-node main.rs, wait_for_initialization)."),
         act("same", "<code>storage.init(key, id, params)</code>", "unchanged",
             "The node parses the command and calls StorageTrait::init; signature unchanged."),
         act("same", "3 replicas written", "key at bytes 2..34", "init writes the same 2163-byte entry to all three replicas (figure 2)."), E),
        ("2", E, act("same", "<code>load_control_data().is_err()</code>", "not-initialized check, unchanged",
                     "main.rs: only whether the control plane exists matters here."),
         act("here", "<code>load_control_data()</code>", "returns ControlPlaneData, no key", "Story 6.9: the public struct lost private_key."), E),
        ("3", E, act("later", "<code>load_private_key()</code> &#x2192; <code>Crypto::new(key)</code>", "Story 12.1 (Epic 12, the bridge)",
                     "Not built yet: the node does not instantiate the crypto module or the blockchain. Deferred by D3 (DEC-268)."),
         act("here", "<code>load_private_key()</code>", "backend method, outside StorageTrait",
             "Story 6.9: inherent on MemoryBackend and Rp2040Backend (DEC-267)."), E),
        ("4", E, E, act("here", "<code>load_control_data()</code>", "own id, init params, chain config",
                        "The trait call the blockchain makes; the key never appears in its result."),
         act("same", "<code>initialize_from_storage</code> / genesis probe", "restores the FR8 lock; no key reaches it",
             "api/restart.rs and api/genesis.rs, unchanged: they read chain_configuration or is_err() only.")),
        ("5", E, E, E, act("same", "<code>crypto.sign(&#x2026;)</code>", "signs through the crypto module (FR68)",
                            "The blockchain holds a Crypto instance (built from the key by the runtime) and never the key bytes.")),
    ]
    body = "".join('<div class="n">%s</div><div>%s</div><div>%s</div><div>%s</div><div>%s</div>' % r for r in rows)
    return '<div class="sw">%s%s</div>' % (H[0], body)


def bytemap():
    spec = [("version", "meta", "01", "control-plane version, checked"),
            ("key_size", "meta", "%02x (= %d)" % (PKS, PKS), "persisted PRIVATE_KEY_SIZE, checked"),
            ("private_key", "key", hx(KEY), "the signing key &#x2192; ControlRecord.private_key &#x2192; load_private_key only"),
            ("own_node_id", "dat", hx(struct.pack('<I', NODE_ID)), "0x01020304 little-endian &#x2192; ControlPlaneData.own_node_id"),
            ("init_params_size", "meta", "%02x (= %d)" % (IPS, IPS), "persisted INIT_PARAMS_SIZE, checked"),
            ("init_params", "dat", hx(bytes([9] * IPS)), "&#x2192; ControlPlaneData.init_params"),
            ("max_block_size", "meta", hx(struct.pack('<I', MBS)), "2016 LE, must equal the build&#x2019;s MAX_BLOCK_SIZE"),
            ("chain_config", "dat", hx(CFG_MEM), "the test&#x2019;s full-width config block &#x2192; ControlPlaneData.chain_configuration"),
            ("crc32", "meta", hx(E_MEM[-4:]), "CRC32 of bytes 0..2159 = 0x%08x &#x2014; the pinned value" % CRC_MEM)]
    tiles = []
    for name, cls, val, tip in spec:
        a, b = OFF[name]
        tiles.append('<div class="bf %s" data-tip="%s"><b>%s</b><span>[%d..%d) %d&#xA0;B</span><span>%s</span></div>'
                     % (cls, attr(tip), name, a, b, b - a, val))
    return '<div class="scroll"><div class="bm">%s</div></div>' % "".join(tiles)


def replica_table():
    rows = [("replica 0", '<span class="bad">byte 2: 01 &#x2192; fe</span>',
             '<span class="bad">CRC 0x%08x &#x2260; stored 0x%08x</span>' % (BAD_CRC, CRC_MEM), "invalid (ControlPlaneCorrupted), queued for repair"),
            ("replica 1", '<span class="good">intact</span>', '<span class="good">CRC 0x%08x = stored</span>' % CRC_MEM,
             "first valid &#x2192; the ControlRecord, key 01 02 03 04 &#x2026;"),
            ("replica 2", '<span class="good">intact</span>', '<span class="good">CRC 0x%08x = stored</span>' % CRC_MEM, "valid, not needed"),
            ("result", "<code>load_private_key()</code>", "key = 01 02 03 &#x2026; 20", "replica 0 rewritten from the record: its key byte is 01 again")]
    h = '<div class="h">Replica</div><div class="h">State (test fixture)</div><div class="h">Check</div><div class="h">Outcome</div>'
    return '<div class="scroll"><div class="rep">%s%s</div></div>' % (h, "".join("<div>%s</div>" * 4 % r for r in rows))


# --------------------------------------------------------------------------- tables
API_ROWS = [
    ("<code>ControlPlaneData</code> (pub struct)", "changed", "field <code>private_key</code> removed; <code>own_node_id</code>, <code>init_params</code>, <code>chain_configuration</code> remain", "built"),
    ("<code>MemoryBackend::load_private_key(&amp;mut self) -&gt; Result&lt;[u8; 32], StorageError&gt;</code>", "added", "inherent, not on the trait (the key method sits outside StorageTrait, DEC-267)", "built"),
    ("<code>Rp2040Backend::load_private_key(&amp;mut self) -&gt; Result&lt;[u8; 32], StorageError&gt;</code>", "added", "inherent, may repair (erase / program) a replica page", "built"),
    ("<code>StorageTrait</code>", "unchanged", "no signature changed; <code>init</code> still takes the key (provisioning)", "&#x2014;"),
    ("<code>ControlRecord</code> (pub(crate))", "added", "crate-private, never returned", "built"),
    ("Node boot: <code>load_private_key()</code> &#x2192; crypto module", "deferred", "no node code instantiates the crypto module yet", "Story 12.1 (Epic 12, the node runtime bridge)"),
]
AC_ROWS = [
    ("Control-plane load without the key (AC1)", "<code>ControlPlaneData</code> has no key; <code>load_control_data</code> keeps its errors and repair",
     "lib.rs; both backends&#x2019; <code>load_control_data</code>", "all existing control-plane tests, 3 schemes &#xD7; 2 backends"),
    ("Separate key load, layout unchanged (AC2)", "<code>load_private_key</code> on both backends; same replica, errors, repair; byte-identical layout; key survives rewrite + repair",
     "both backends", "uninitialized / incompatible / corrupted parity tests; <code>private_key_survives_&#x2026;</code>; layout goldens; conformance test"),
    ("No key reaches the blockchain (AC3)", "control-plane reads carry no key; test doubles build none; no production mention of the key",
     "blockchain <code>api/restart.rs</code>, <code>api/genesis.rs</code> (unchanged); <code>api/tests/mod.rs</code>", "523 tests &#xD7; 3 schemes, same list; <code>compile_fail</code> doctest on the trait"),
    ("Node unchanged, handoff deferred (AC4)", "node builds per scheme; handoff moves to Story 12.1", "moonblokz-node (no edit)", "release build &#xD7; 3 schemes"),
    ("Gates (AC5)", "storage matrix, clippy, fmt, examples, Miri, downstream builds, footprint", "&#x2014;",
     "see Tests and Node footprint; rp2040 clippy has the same 8 pre-existing findings as main"),
    ("Docs and knowledge base (AC6)", "README, lib docs, storage PRD mirror; KB storage docs, operating model, decision register",
     "storage README, docs/prd.md; moonblokz-info (5 + 4 files)", "operating-model built-check: no finding for 6.9"),
]
FINDINGS = [
    ("1", "risk", "fixed", "The memory layout golden proved nothing",
     "It pinned CRC32 of the whole entry, which is the CRC-32 residue 0x2144DF1C for every valid entry; it also covered init only.",
     "Both backends pin the stored CRC field after init + set_chain_configuration, captured on main, gated on the 2016 tier; a symmetric layout mutation fails only these tests."),
    ("2", "warn", "fixed", "Error-parity tests were incomplete",
     "Task 3 asked for the same errors as load_control_data; corrupted (memory) and incompatible / corrupted (rp2040) were missing.",
     "Added for both backends."),
    ("3", "warn", "fixed", "The repair test did not touch the key",
     "It corrupted the version byte, so it never showed that the key comes from a good replica.", "Now a key byte of replica 0 is flipped (worked example 3)."),
    ("4", "info", "fixed", "The conformance test only checked is_ok()", "", "It asserts the node id and the persisted chain configuration."),
    ("5", "info", "fixed", "No guard on the type-level boundary", "", "A compile_fail,E0599 doctest on ControlPlaneData."),
    ("6", "warn", "fixed", "Operating model stale", "It still said the control-plane load returns the key until Story 6.9.", "Rewritten, pointing to Story 12.1."),
    ("7", "warn", "fixed", "The bridge was still placed in Epic 8 in three KB places", "DEC-254, system constraints, architecture; also two code comments.",
     "All say Epic 12 (the node and probe comments are local edits: no remote / not in git)."),
    ("8", "info", "fixed", "Decision-register status words", "\"built 6.9\" is not the register&#x2019;s vocabulary, and the node side is not built.",
     "Key-boundary decision: done (6.9) storage side, node handoff 12.1; the backend-method decision: done (6.9)."),
    ("9", "info", "fixed", "The PRD boot journey blurred who loads the key", "", "It names the node runtime, not the blockchain module (KB and repo copy)."),
    ("10", "info", "fixed", "The plaintext-at-rest notice lost its general home", "", "On init and in the README."),
    ("D1", "info", "deferred", "An rp2040 repair-write failure withholds a valid record", "Pre-existing; the same before 6.9.", "deferred-work.md"),
    ("D2", "info", "deferred", "A chain-config block that no longer parses hides the key", "Pre-existing in effect.", "deferred-work.md"),
    ("D3", "info", "deferred", "Key bytes left in the load_control_data caller&#x2019;s frame", "Not zeroized; threat model NFR6.", "deferred-work.md"),
    ("D4", "info", "deferred", "Boot-path notes for Story 12.1", "Two validate-and-repair passes; call order before moving the storage; flash writes at boot.", "deferred-work.md, raise at 12.1 create-story"),
]


def findings_html():
    return "".join('<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4><span class="state %s">%s</span>'
                   '</header>%s<p class="res"><span class="lab">Resolution</span>%s</p></article>'
                   % (sev, fid, title, "fixed" if st == "fixed" else "deferred", st, ("<p>%s</p>" % what) if what else "", res)
                   for fid, sev, st, title, what, res in FINDINGS)


TEST_DESC = {
    "load_private_key_reports_uninitialized_before_init": ("An empty control plane answers ControlPlaneUninitialized for the key too.", "Separate key load, same errors (AC2)"),
    "private_key_survives_chain_configuration_and_replica_repair": ("Key 01..20 survives set_chain_configuration and a replica-0 key-byte corruption; replica 0 is rewritten with the key.", "Separate key load, record carries the key (AC2, D2)"),
    "control_plane_layout_matches_pre_split_bytes": ("Stored CRC field after init + config equals the value captured on main.", "Layout unchanged (AC2)"),
    "load_private_key_reports_incompatible_and_corrupted_like_control_data": ("Version+1 on every replica gives Incompatible, then a CRC break on every replica gives Corrupted, for both calls.", "Same errors (AC2)"),
    "conformance_private_key_is_loaded_apart_from_control_data": ("Through the backend alias: uninitialized, then key round-trip after a config write; node id and config persist.", "Separate key load (AC1, AC2)"),
}
MOD_DESC = {
    "init_stores_control_plane_and_clears_block_slots": "the key assertion moved from loaded.private_key to load_private_key()",
    "control_plane_init_and_load_round_trip": "the key assertion moved from loaded.private_key to load_private_key()",
    "load_control_data_reports_incompatible_when_all_replicas_incompatible": "also asserts load_private_key gives ControlPlaneIncompatible",
    "a_record_in_the_two_byte_layout_loads_as_corrupted": "also asserts load_private_key gives ControlPlaneCorrupted",
}


def test_rows():
    out = []
    for repo, b, h, p, tag in TEST_FILES:
        for name in T_NEW[p]:
            if name not in T_OLD[p]:
                d, ac = TEST_DESC[name]
                out.append('<tr><td class="mono">%s</td><td>%s</td><td>added</td><td>%s</td><td>%s</td></tr>' % (name, tag, d, ac))
            elif T_NEW[p][name] != T_OLD[p][name]:
                out.append('<tr><td class="mono">%s</td><td>%s</td><td>modified</td><td>%s</td><td>Same errors / key load (AC2)</td></tr>'
                           % (name, tag, MOD_DESC[name]))
    return "".join(out)


KB_ROWS = "".join('<tr><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_KB)
DOC_ROWS = "".join('<tr><td class="mono">moonblokz-storage/%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_DOC)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS)
seg = lambda k: 100.0 * B[k] / B["tot"]

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.9 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 6.9</div>
  <ul>
    <li><a href="#top">Overview</a></li>
    <li><a href="#footprint">Node footprint</a></li>
    <li><a href="#essence">What this story is</a></li>
    <li><a href="#api">API surface</a></li>
    <li><a href="#acs">AC &#x2194; code &#x2194; test</a></li>
    <li><a href="#findings">Code review</a></li>
    <li><a href="#examples">Worked examples</a></li>
  </ul>
  <div class="side-h">Files</div>
  <ul>
    <li><a href="#f-lib">storage lib.rs</a></li>
    <li><a href="#f-memory">backend_memory.rs</a></li>
    <li><a href="#f-rp2040">backend_rp2040.rs</a></li>
    <li><a href="#f-bc">blockchain tests</a></li>
    <li><a href="#f-docs">docs and KB</a></li>
  </ul>
  <div class="side-h">Closing</div>
  <ul>
    <li><a href="#tests">Tests</a></li>
    <li><a href="#checklist">Checklist</a></li>
  </ul>
</aside>
<main>
  <section id="top">
    <p class="kicker">moonblokz-storage &#xB7; moonblokz-blockchain &#xB7; moonblokz-info &#xB7; key boundary</p>
    <h1>Story 6.9 &#x2014; the signing key leaves the control-plane load</h1>
    <p class="dim mono" style="margin-top:6px">storage __STB__ &#x2192; __STH__ (PR #8) &#xB7; blockchain __BCB__ &#x2192; __BCH__ (PR #40)
      &#xB7; KB __KBB__ &#x2192; __KBH__ (PR #85)</p>
    <div class="stats">
      <div class="stat"><span class="k">source files</span><span class="v">__NFILES__</span><span class="n">storage 4, blockchain 1 (tests)</span></div>
      <div class="stat"><span class="k">lines (src)</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic</span></div>
      <div class="stat"><span class="k">storage tests</span><span class="v">__MEM0__&#x2192;__MEM1__ / __RP0__&#x2192;__RP1__</span><span class="n">memory / rp2040, per scheme</span></div>
      <div class="stat"><span class="k">blockchain tests</span><span class="v">523 &#x2192; 523</span><span class="n">per scheme, same names</span></div>
      <div class="stat"><span class="k">clippy / unsafe</span><span class="v">0 / 0</span><span class="n">new warnings / new unsafe</span></div>
      <div class="stat"><span class="k">public API</span><span class="v">1 field &#x2212;, 2 fn +</span><span class="n">trait unchanged</span></div>
    </div>
    <div class="budget">
      <div class="bar"><div class="seg add" style="width:__S_CODE__%"></div><div class="seg doc" style="width:__S_DOC__%"></div>
        <div class="seg" style="width:__S_TEST__%;background:var(--muted)"></div><div class="seg misc" style="width:__S_MISC__%"></div></div>
      <div class="legend"><span class="lg"><i class="add"></i>production logic __B_CODE__</span>
        <span class="lg"><i class="doc"></i>doc-comments __B_DOC__</span>
        <span class="lg"><i style="background:var(--muted)"></i>test code __B_TEST__</span>
        <span class="lg"><i class="misc"></i>comments / blank / attributes __B_MISC__</span></div>
      <p class="note">The raw +__ADD__ (storage and blockchain <code>src/</code>) is mostly tests and rustdoc. Only the
        production-logic slice is rendered as diffs below, function by function; tests are tabulated, and long doc-comments
        collapse behind a <code>&#x22EF;</code> marker (hover it). Docs and KB files are listed, not diffed.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> Figure 1 shows where the key travels at boot and what this story
      changed on that path; figure 2 shows the 2163-byte replica and which bytes end up where. Then read the backend cards from
      <code>load_private_key</code> and <code>set_chain_configuration</code>: everything else is the same type change repeated.</div>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose"><b>Schnorr, before &#x2192; after</b>, measured by <code>tools/footprint/footprint.py --scheme S --json</code>
      on the <b>same workspace path</b>, once at storage __STB__ / blockchain __BCB__ and once at the branches before the review
      commit (storage __MEAS__; the review commit changed only tests and doc comments, which the generator asserts). Flash and RAM
      are estimates: the node does not instantiate the blockchain yet, so the blockchain&#x2019;s probe binary is added to it.
      <code>--base</code> was not used: it builds the baseline in another directory, which shifts the numbers by itself, and
      it refuses BLS.</p>
    <div class="scroll"><table class="fp"><thead><tr><th>Schnorr</th><th class="num">Before</th><th class="num">After</th>
      <th class="num">Change</th></tr></thead><tbody>__FOOTPRINT__</tbody></table></div>
    <p class="prose" style="margin-top:16px"><b>All three schemes</b>, bytes. The shrink is the <code>ControlPlaneData</code>
      temporary losing its 32-byte key in the two frames that read the control plane, and the node&#x2019;s one
      <code>load_control_data</code> call. <code>core1_required</code> is the tool&#x2019;s rounded Core 1 need; the node&#x2019;s
      <code>CORE1_STACK_SIZE</code> constant is unchanged.</p>
    <div class="scroll"><table class="fp"><thead><tr><th>Scheme</th><th class="num" colspan="2"><code>initialize_from_storage</code></th>
      <th class="num" colspan="2"><code>process_genesis</code></th><th class="num" colspan="2">stack peak</th>
      <th class="num" colspan="2">node flash</th><th class="num" colspan="2">blockchain flash</th><th class="num" colspan="2">blockchain RAM</th>
      <th class="num" colspan="2">Core 1 need</th><th class="num"><code>MAX_NODES</code> fit</th></tr></thead><tbody>__SCHEMES__</tbody></table></div>
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; the key&#x2019;s path at boot: what 6.9 built (accent), what stays, what Story 12.1 builds (dashed)</div>
      <div class="scroll">__SWIM__</div>
      <p class="dia-c">Each row is a step of a provisioned node&#x2019;s boot; columns are the actors. Accent: the storage calls
        this story built. Dashed: the node runtime&#x2019;s handoff, deferred to Story 12.1, the first story that instantiates the
        crypto module and the blockchain on the node. Before 6.9, step 4 handed the key to the blockchain inside
        <code>ControlPlaneData</code>; now nothing on the blockchain&#x2019;s side of the trait can reach it (hover any box).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Figure 2 &#x2014; one control-plane replica (2163&#xA0;B), split into the key and the public data</div>
      __BYTEMAP__
      <div class="route">
        <div class="rbox key"><h5>ControlRecord.private_key &#x2192; <code>load_private_key()</code></h5>
          Backend method only; the node runtime&#x2019;s call (Story 12.1).<pre>[01 02 03 04 &#x2026; 1f 20]</pre></div>
        <div class="rbox dat"><h5>ControlRecord.data &#x2192; <code>StorageTrait::load_control_data()</code></h5>
          What the blockchain receives.<pre>ControlPlaneData { own_node_id: 0x01020304, init_params: [09; 100], chain_configuration: Some(01 37 00 &#x2026;) }</pre></div>
      </div>
      <p class="dia-c">The memory layout-golden test&#x2019;s fixture: key bytes 01..20, node id 0x01020304, init params 09&#xD7;100,
        and a full-width config block starting 01 37. Offsets follow the backend constants; the generator rebuilds the entry and
        its CRC with <code>zlib.crc32</code> (the CRC-32 both backends implement) and asserts it equals the test&#x2019;s pinned
        <code>0x__CRCM__</code>. Red: returned only by the backend method; accent: returned by the trait; dashed: checked, never
        returned. The bytes on flash are the same as before 6.9.</p>
    </div>
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <div class="scroll"><table><thead><tr><th>Item</th><th>State</th><th>Note</th><th>Built / owner</th></tr></thead>
      <tbody>__API__</tbody></table></div>
  </section>

  <section class="b" id="acs">
    <h2>AC &#x2194; code &#x2194; test</h2>
    <div class="scroll"><table><thead><tr><th>Acceptance criterion</th><th>Requires</th><th>Where</th><th>Covered by</th></tr></thead>
      <tbody>__ACS__</tbody></table></div>
  </section>

  <section class="b" id="findings">
    <h2>Code review</h2>
    <p class="prose">Three layers (Blind Hunter on the diff alone, Edge Case Hunter with repository access, Acceptance Auditor
      against the story): 10 patches, all fixed; 4 deferred to <code>deferred-work.md</code>; 10 dismissed (style matching the
      existing code, a clean clippy, an FR order that mirrors the KB). 2026-11-19.</p>
    __FINDINGS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">Example 1 &#x2014; why the first golden passed on anything: the CRC-32 residue</div>
      <div class="scroll"><table><thead><tr><th>Input</th><th class="num">CRC32 of bytes 0..2159</th><th class="num">CRC32 of the whole 2163-byte entry</th></tr></thead>
        <tbody><tr><td>the test fixture (key 01..20)</td><td class="num hx">0x__CRCM__</td><td class="num hx">0x__RES__</td></tr>
        <tr><td>a different entry (zero key, other config block)</td><td class="num hx">different</td><td class="num hx">0x__RES__</td></tr></tbody></table></div>
      <p class="dia-c">Appending a message&#x2019;s own little-endian CRC-32 makes the CRC of the result a constant, the residue
        <code>0x2144df1c</code>. The first golden hashed the whole entry and so pinned that constant (both rows computed here). The
        fixed test reads the stored CRC field, the left column, which changes with every byte before it.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 2 &#x2014; the repair path in the survival test: the key comes from a good replica</div>
      __REPL__
      <p class="dia-c">The fixture of <code>private_key_survives_chain_configuration_and_replica_repair</code> (memory backend):
        byte 2 of replica 0 (the key&#x2019;s first byte) flipped 01 &#x2192; fe. The broken CRC is computed here. Because the scan
        keeps the whole <code>ControlRecord</code>, the repair writes the key back; a record type without the key would have
        rewritten replica 0 with whatever key the code invented.</p>
    </div>
  </section>

  <section class="b" id="files">
    <h2>Per-file changes</h2>
    <section class="filesec" id="f-lib"><div class="fh"><h3>moonblokz-storage/src/lib.rs</h3><span class="badge">__LIBNS__</span>
      <p>The public types: the struct the trait returns, the new crate-private record, trait docs.</p></div>__LIBCARDS__</section>
    <section class="filesec" id="f-memory"><div class="fh"><h3>moonblokz-storage/src/backend_memory.rs</h3><span class="badge">__MEMNS__</span>
      <p>The in-memory backend (tests, simulator). Production units first; the test module is summarised in Tests.</p></div>__MEMCARDS__
      __GOLDEN__</section>
    <section class="filesec" id="f-rp2040"><div class="fh"><h3>moonblokz-storage/src/backend_rp2040.rs</h3><span class="badge">__RPNS__</span>
      <p>The flash backend on the node. The same change as the memory backend, on the page-based replica layout.</p></div>__RPCARDS__</section>
    <section class="filesec" id="f-bc"><div class="fh"><h3>moonblokz-blockchain/src/api/tests/mod.rs</h3><span class="badge">+0 &#x2212;2</span>
      <p>The only blockchain change; no production file is touched.</p></div>__BCCARD__</section>
    <section class="filesec" id="f-docs"><div class="fh"><h3>Docs and knowledge base</h3><p>Listed, not diffed.</p></div>
      <div class="scroll"><table><thead><tr><th>File</th><th class="num">Lines</th></tr></thead><tbody>__DOCROWS____KBROWS__</tbody></table></div>
      <p class="prose" style="margin-top:10px">The KB rows: storage algorithm &#xA7;C1 / &#xA7;C2 (the key method outside the trait),
        storage PRD provenance and boot journey, storage architecture / implementation, the operating model&#x2019;s restart note,
        the decision register (the key-boundary decision done on the storage side; the backend-method decision; the decision that
        the node handoff goes to Epic 12), and the three places that had put the bridge in Epic 8.</p>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Static <code>#[test]</code> counts, matching the cargo runs recorded in the story: memory backend + conformance
      __MEM0__ &#x2192; __MEM1__, rp2040 backend + conformance __RP0__ &#x2192; __RP1__, under all three schemes; doc tests 7 &#x2192; 8
      plus one <code>compile_fail</code>. The blockchain&#x2019;s 523 tests are unchanged in name and count.</p>
    <div class="scroll"><table><thead><tr><th>Test</th><th>Backend</th><th>Change</th><th>Asserts</th><th>Covers</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <ol class="checklist">
      <li><label><input type="checkbox"><span>In both backends, every internal path that writes a replica gets a
        <code>ControlRecord</code> that came from the scan or from <code>init</code>: no path builds one with an invented key.</span></label></li>
      <li><label><input type="checkbox"><span><code>load_private_key</code> and <code>load_control_data</code> call the same
        scan function, so their errors and repair cannot diverge.</span></label></li>
      <li><label><input type="checkbox"><span>The layout goldens read the stored CRC field, not CRC32 of the entry; run them and
        the symmetric-offset mutation yourself if in doubt.</span></label></li>
      <li><label><input type="checkbox"><span>No production file of <code>moonblokz-blockchain</code> mentions the key:
        <code>grep -rn "private_key\\|PRIVATE_KEY_SIZE" src | grep -v tests</code>.</span></label></li>
      <li><label><input type="checkbox"><span>Accept the footprint: stacks &#x2212;32 / &#x2212;64&#xA0;B, node flash &#x2212;32&#xA0;B,
        RAM and blockchain flash unchanged, under all three schemes.</span></label></li>
      <li><label><input type="checkbox"><span>Agree with the four deferrals, especially the unzeroized key bytes in the
        <code>load_control_data</code> caller&#x2019;s frame and the Story 12.1 boot notes.</span></label></li>
      <li><label><input type="checkbox"><span>KB PR #85: storage algorithm &#xA7;C1 / &#xA7;C2, the decision register&#x2019;s two
        new rows, the operating model&#x2019;s restart note, and the bridge now in Epic 12 everywhere.</span></label></li>
      <li><label><input type="checkbox"><span>Merge the storage PR (#8) and the blockchain PR (#40) together: the blockchain
        builds against storage by path.</span></label></li>
    </ol>
  </section>

  <footer>Generated by <code>story-6-9-review.gen.py</code> from git, the footprint JSON and computed control-plane bytes;
    local working file, not published.</footer>
</main>
</div>
__JS__
</body></html>
"""


def ns(path):
    a, d = next((x, y) for x, y, p in NS_ST if p == path)
    return "+%d &#x2212;%d" % (a, d)


rep = {
    "__CSS__": CSS, "__JS__": JS, "__STB__": ST_BASE, "__STH__": ST_HEAD, "__BCB__": BC_BASE, "__BCH__": BC_HEAD,
    "__KBB__": KB_BASE, "__KBH__": KB_HEAD, "__MEAS__": MEASURED_AT,
    "__NFILES__": str(len(NS_ST) + len(NS_BC)), "__ADD__": nb(ADD), "__DEL__": nb(DEL), "__LOGIC__": nb(B["code"]),
    "__MEM0__": str(MEM[0]), "__MEM1__": str(MEM[1]), "__RP0__": str(RP[0]), "__RP1__": str(RP[1]),
    "__S_CODE__": "%.2f" % seg("code"), "__S_DOC__": "%.2f" % seg("doc"), "__S_TEST__": "%.2f" % seg("tests"),
    "__S_MISC__": "%.2f" % seg("misc"), "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]), "__B_TEST__": nb(B["tests"]),
    "__B_MISC__": nb(B["misc"]),
    "__FOOTPRINT__": footprint_rows(), "__SCHEMES__": scheme_rows(), "__SWIM__": swimlane(), "__BYTEMAP__": bytemap(),
    "__CRCM__": "%08x" % CRC_MEM, "__RES__": "%08x" % RESIDUE, "__REPL__": replica_table(),
    "__API__": "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in API_ROWS),
    "__ACS__": "".join('<tr><th scope="row">%s</th><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in AC_ROWS),
    "__FINDINGS__": findings_html(),
    "__LIBNS__": ns("src/lib.rs"), "__MEMNS__": ns("src/backend_memory.rs"), "__RPNS__": ns("src/backend_rp2040.rs"),
    "__LIBCARDS__": lib_cards(), "__MEMCARDS__": backend_cards("memory"), "__RPCARDS__": backend_cards("rp2040"),
    "__GOLDEN__": golden_card(), "__BCCARD__": bc_card(), "__DOCROWS__": DOC_ROWS, "__KBROWS__": KB_ROWS,
    "__COMMITS__": COMMIT_ROWS, "__TESTROWS__": test_rows(),
}
page = PAGE
for k in sorted(rep, key=len, reverse=True):
    page = page.replace(k, rep[k])
for blk in re.findall(r"<script>.*?</script>|<style>.*?</style>", page, flags=re.S):
    assert all(ord(c) < 128 for c in blk), "non-ASCII inside script/style"
page = "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in page)
with open(OUT, "w", encoding="ascii") as fh:
    fh.write(page)
left = sorted(set(re.findall(r"__[A-Z0-9_]+__", re.sub(r"<script>.*?</script>", "", page, flags=re.S))))
print("wrote", OUT, len(page), "bytes; unreplaced:", left, "budget:", B)
