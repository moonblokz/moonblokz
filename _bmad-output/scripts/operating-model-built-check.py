"""Check the KB operating model's Built columns against BMAD sprint status.

Flags rows whose Built cell has fallen behind the plan:
  - "not built" / "partial" whose owner story (a number not inside "built (...)"
    or "built in ...") is done in sprint-status;
  - "partial" with no owner story and no "§" pointer for the remaining work;
  - a story number that sprint-status does not know;
  - a Built cell that starts with none of the three words.

Usage: python3 -I operating-model-built-check.py [MODEL.md]   (exit 1 if anything is flagged)
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
MODEL = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "moonblokz-info/moonblokz-blockchain-operating-model.md"
SPRINT = ROOT / "_bmad-output/implementation-artifacts/sprint-status.yaml"

status = {}
for m in re.finditer(r"^\s+(\d+)-(\d+)-[a-z0-9-]+:\s*([a-z-]+)", SPRINT.read_text(), re.M):
    status[f"{m.group(1)}.{m.group(2)}"] = m.group(3)

findings = []
section = ""
rows, in_built = 0, False
for line in MODEL.read_text().splitlines():
    if line.startswith("#"):
        section = line.lstrip("# ").strip()
        continue
    if not line.startswith("|"):
        in_built = False
        continue
    cells = [c.strip() for c in line.strip("|").split("|")]
    built = cells[-1]
    if built == "Built":  # the head of a table with this column
        in_built = True
        continue
    kind = next((k for k in ("not built", "partial", "built") if built.startswith(k)), None)
    if kind is None:
        if in_built and built.strip("-—: "):
            findings.append(f"unreadable Built cell '{built[:40]}': {section} | {cells[0]}")
        continue
    rows += 1
    num = r"(?<![\d.])(\d{1,2}\.\d{1,2})(?![\d.])"
    row = f"{section} | {cells[0]}"
    if kind == "built":
        delivered, open_ = re.findall(num, built), []
    else:
        # "built (5.4, 5.9)" / "built in 5.1" name the stories that delivered the
        # built part; every other story number owns remaining work.
        spans = [m.span() for m in re.finditer(r"built(?: in)? (?:\([^)]*\)|[\d.,\s–-]+)", built)]
        delivered, open_ = [], []
        for m in re.finditer(num, built):
            (delivered if any(a <= m.start() < b for a, b in spans) else open_).append(m.group(1))
    for s in delivered + open_:
        if s not in status:
            findings.append(f"unknown story {s}: {row}")
    done = [s for s in open_ if status.get(s) == "done"]
    if done:
        findings.append(f"'{kind}' but owner {', '.join(done)} is done: {row}")
    if kind == "partial" and not open_ and "§" not in built:
        findings.append(f"'partial' with no owner for the remaining work: {row}")

for f in findings:
    print(f)
if not rows:
    sys.exit("no row with a Built cell found")
print(f"{rows} rows, {len(findings)} finding(s)")
sys.exit(1 if findings else 0)
