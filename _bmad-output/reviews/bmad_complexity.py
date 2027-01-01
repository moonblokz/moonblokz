"""Measured complexity of BMAD stories (git + story files), used by
bmad-stories-summary.gen.py. Kept separate so the generator stays readable.

Attribution of a commit to a story, in order:
  1. its subject names "Story X.Y" (first occurrence),
  2. it arrived through a merge whose branch name carries story-X-Y,
  3. MANUAL: the pre-PR commits of Epics 1-5 that name no story.
Open (review) stories are read from their remote story branch.
Per story it also keeps the Rust churn by author date (rs_days) and the time its
last PR merged into main (merged), which the summary uses for velocity / ETA.
"""
import re
import subprocess
import pathlib
import statistics

ROOT = pathlib.Path(__file__.rsplit("/", 1)[0])
IMPL = ROOT / "_bmad-output/implementation-artifacts"

CODE_REPOS = ["moonblokz-blockchain", "moonblokz-chain-types", "moonblokz-mempool",
              "moonblokz-vote", "moonblokz-vm", "moonblokz-configuration",
              "moonblokz-crypto-lib", "moonblokz-storage", "moonblokz-radio-lib",
              "moonblokz-node-runtime", "moonblokz-node-rp2040",
              "moonblokz-radio-simulator"]
KB_REPO = "moonblokz-info"
# Since Story 11.7 everything is in one repository. The history from before the move
# is read from the old checkouts (link-old-checkouts.sh), because MANUAL names their
# commits; from the new repository only what came after the import, so that no commit
# counts twice.
ONE_REPO = "../.."
IMPORT_END = "31444e3"  # "Move moonblokz-model into this repository", the last import
CODE_PATH = r"^(?:crates|firmware|tools)/([^/]+)/.*\.rs$"
KB_PATH = r"^moonblokz-info/.*\.md$"

# Pre-PR commits that name no story (Epics 1-5). A pair means the commit holds two
# stories' work; it is split evenly between them.
MANUAL = {
    ("moonblokz-chain-types", "e576911"): [(1, 1)],
    ("moonblokz-chain-types", "27fd019"): [(1, 1)],
    ("moonblokz-blockchain", "deb5f27"): [(1, 2)],
    ("moonblokz-blockchain", "61c43e7"): [(1, 3)],
    ("moonblokz-blockchain", "969be07"): [(1, 4)],
    ("moonblokz-blockchain", "c0610d2"): [(4, 1)],
    ("moonblokz-blockchain", "d010e47"): [(4, 1)],
    ("moonblokz-mempool", "b3b175f"): [(2, 1)],
    ("moonblokz-mempool", "90e11ec"): [(2, 1)],
    ("moonblokz-mempool", "14f29ff"): [(2, 2)],
    ("moonblokz-vote", "da0340a"): [(3, 1), (3, 2)],
    ("moonblokz-vote", "fed15a4"): [(3, 3)],
    ("moonblokz-vote", "dd34a1f"): [(3, 3)],
    ("moonblokz-vm", "38b2afa"): [(5, 6)],
    ("moonblokz-vm", "1de4c1f"): [(5, 6)],
    ("moonblokz-vm", "e7c7349"): [(5, 6)],
    ("moonblokz-vm", "d63188e"): [(5, 6)],
}
# Stories whose churn is a mechanical move, not new logic (scored without churn).
MECHANICAL = {(6, 18): "api.rs szétvágása gyermek-modulokra, viselkedésváltozás nélkül"}

STORY_MSG_RE = re.compile(r"\bStor(?:y|ies) (\d+)\.(\d+)")
BRANCH_RE = re.compile(r"story-(\d+)-(\d+)\b")


def git(repo, *args):
    r = subprocess.run(["git", "-C", str(ROOT / repo), *args],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ""


def _branch_of_merge(subject):
    m = re.search(r"from \S+?/(\S+)", subject) or re.search(r"Merge branch '([^']+)'", subject)
    return m.group(1) if m else subject


def _commit_stats(repo, h, pattern):
    """(added, deleted, tests_added) over files matching pattern (numstat + patch)."""
    out = git(repo, "show", "--format=", "--numstat", h)
    add = dele = 0
    for line in out.splitlines():
        p = line.split("\t")
        if len(p) == 3 and p[0].isdigit() and re.search(pattern, p[2]):
            add += int(p[0]); dele += int(p[1])
    tests = 0
    if pattern in (r"\.rs$", CODE_PATH):
        patch = git(repo, "show", "--format=", "-U0", h, "--", "*.rs")
        tests = len(re.findall(r"^\+\s*#\[test\]", patch, re.M)) - \
            len(re.findall(r"^-\s*#\[test\]", patch, re.M))
    return add, dele, tests


def _attribute(repo, ref, extra_branches=(), after=None):
    """{commit: (story list, date, kind)} for non-merge commits of ref (+open branches)."""
    by_commit = {}
    # branch inheritance from merges on main
    for line in git(repo, "log", ref, "--merges", "--format=%H\t%s").splitlines():
        h, s = line.split("\t", 1)
        m = BRANCH_RE.search(_branch_of_merge(s))
        if not m:
            continue
        key = (int(m.group(1)), int(m.group(2)))
        for c in git(repo, "rev-list", "--no-merges", f"{h}^1..{h}^2").split():
            by_commit.setdefault(c, key)
    for br, key in extra_branches:
        for c in git(repo, "rev-list", "--no-merges", f"{ref}..{br}").split():
            by_commit.setdefault(c, key)
    revs = [ref] + [br for br, _ in extra_branches] + ([f"^{after}"] if after else [])
    res = {}
    for line in git(repo, "log", *revs, "--no-merges", "--format=%H\t%ad\t%s",
                    "--date=short").splitlines():
        h, d, s = line.split("\t", 2)
        man = MANUAL.get((repo, h[:7]))
        m = STORY_MSG_RE.search(s)
        if man:
            keys = man
        elif m:
            keys = [(int(m.group(1)), int(m.group(2)))]
        elif h in by_commit:
            keys = [by_commit[h]]
        else:
            continue
        res[h] = (keys, d)
    return res


def _open_branches(repo, open_keys):
    out = []
    for line in git(repo, "branch", "-r", "--format=%(refname:short)").splitlines():
        m = BRANCH_RE.search(line)
        if m and (int(m.group(1)), int(m.group(2))) in open_keys:
            out.append((line.strip(), (int(m.group(1)), int(m.group(2)))))
    return out


def _new_metrics():
    return {"rs_add": 0.0, "rs_del": 0.0, "tests": 0.0, "kb": 0.0, "commits": 0.0,
            "repos": set(), "prs": 0, "dates": set(), "rs_days": {}, "merged": ""}


def _crates_of(h):
    names = git(ONE_REPO, "show", "--format=", "--name-only", h).splitlines()
    return {m.group(1) for n in names for m in [re.search(CODE_PATH, n)] if m}


def _collect_prs(repo, met, branches, after=None):
    """PRs: merges on main naming a story branch, plus open story branches."""
    revs = ["origin/main"] + ([f"^{after}"] if after else [])
    for line in git(repo, "log", *revs, "--merges", "--first-parent",
                    "--format=%cI\t%s").splitlines():
        when, line = line.split("\t", 1)
        if not line.startswith("Merge pull request"):
            continue
        m = BRANCH_RE.search(_branch_of_merge(line))
        if m:
            mm = met.setdefault((int(m.group(1)), int(m.group(2))), _new_metrics())
            mm["prs"] += 1
            mm["merged"] = max(mm["merged"], when)
    for _, k in branches:
        met.setdefault(k, _new_metrics())["prs"] += 1


def _collect_one_repo(open_keys, met):
    branches = _open_branches(ONE_REPO, open_keys)
    # A branch that is merged but not deleted yet is not open.
    branches = [(b, k) for b, k in branches
                if git(ONE_REPO, "rev-list", "-n1", f"origin/main..{b}")]
    for h, (keys, d) in _attribute(ONE_REPO, "origin/main", branches, IMPORT_END).items():
        a, dl, t = _commit_stats(ONE_REPO, h, CODE_PATH)
        ka, kd, _ = _commit_stats(ONE_REPO, h, KB_PATH)
        share = 1.0 / len(keys)
        for k in keys:
            m = met.setdefault(k, _new_metrics())
            m["dates"].add(d)
            m["commits"] += share
            m["kb"] += (ka + kd) * share
            m["rs_add"] += a * share; m["rs_del"] += dl * share
            m["tests"] += t * share
            m["rs_days"][d] = m["rs_days"].get(d, 0.0) + (a + dl) * share
            m["repos"] |= _crates_of(h)
    _collect_prs(ONE_REPO, met, branches, IMPORT_END)


def collect_git(open_keys):
    met = {}
    if not git(ONE_REPO, "rev-parse", "--verify", IMPORT_END):
        raise SystemExit("bmad_complexity: the end of the import is not in this repository")
    _collect_one_repo(open_keys, met)
    for repo in CODE_REPOS + [KB_REPO]:
        if not (ROOT / repo / ".git").exists():
            continue
        pattern = r"\.md$" if repo == KB_REPO else r"\.rs$"
        branches = _open_branches(repo, open_keys)
        for h, (keys, d) in _attribute(repo, "origin/main", branches).items():
            a, dl, t = _commit_stats(repo, h, pattern)
            share = 1.0 / len(keys)
            for k in keys:
                m = met.setdefault(k, _new_metrics())
                m["dates"].add(d)
                m["commits"] += share
                if repo == KB_REPO:
                    m["kb"] += (a + dl) * share
                else:
                    m["rs_add"] += a * share; m["rs_del"] += dl * share
                    m["tests"] += t * share
                    m["rs_days"][d] = m["rs_days"].get(d, 0.0) + (a + dl) * share
                    if a + dl:
                        m["repos"].add(repo)
        _collect_prs(repo, met, branches)
    return met


def _section(text, head):
    m = re.search(r"^#{2,3} " + re.escape(head) + r".*?$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


REVIEW_HEAD_RE = re.compile(r"Review Findings|Review Round|^Round \d|Re-review")


def _review_items(t):
    """Top-level list items under the review-findings headings (all rounds)."""
    lines = t.splitlines()
    heads = [(i, len(m.group(1)), m.group(2)) for i, l in enumerate(lines)
             for m in [re.match(r"^(#{2,4}) (.*)$", l)] if m]
    taken = set()
    for j, (i, lvl, title) in enumerate(heads):
        if not REVIEW_HEAD_RE.search(title):
            continue
        end = next((h[0] for h in heads[j + 1:] if h[1] <= lvl), len(lines))
        taken.update(range(i + 1, end))
    items = []
    for i in sorted(taken):
        m = re.match(r"^(?:- (?:\[[ x]\] )?|\d+\. )(.*)", lines[i])
        if m:
            kind = re.search(r"\[Review\]\[(\w+)", m.group(1))
            items.append(kind.group(1) if kind else "patch")
    return items


REVIEW_PAGE_HEAD_RE = re.compile(r"<h2[^>]*>(?:Code review findings|Three reviews: what was wrong)</h2>")


def _review_page_rows(en, mn):
    """Findings of a story that lists them on its review page only (since 12.16):
    the rows of the table under the findings heading, without its header row."""
    page = ROOT / f"story-{en}-{mn}-review.html"
    if not page.exists():
        return 0
    t = page.read_text(encoding="utf-8")
    m = REVIEW_PAGE_HEAD_RE.search(t)
    if not m:
        return 0
    table = re.search(r"<table.*?</table>", t[m.end():], re.S)
    return max(0, len(re.findall(r"<tr\b", table.group(0))) - 1) if table else 0


def collect_story_files():
    """{(en, mn): {...}} from the story markdown files."""
    out = {}
    for f in IMPL.glob("[0-9]*-[0-9]*-*.md"):
        m = re.match(r"(\d+)-(\d+)-", f.name)
        if not m:
            continue
        t = f.read_text(encoding="utf-8")
        ac = _section(t, "Acceptance Criteria")
        n_ac = len(set(re.findall(r"^\*\*AC ?(\d+)\b", ac, re.M))) or \
            len(re.findall(r"^\d+\.\s", ac, re.M))
        dec = "".join(re.findall(r"^## [^\n]*Decisions[^\n]*$(.*?)(?=^## |\Z)", t, re.M | re.S))
        decisions = set(re.findall(r"^\s*(?:#{3,4}\s*|- \*\*|\d+\. \*\*|\*\*)([DR]\d+)\b", dec, re.M)) or \
            set(re.findall(r"\*\*(D\d+)[:*]", t))
        if not decisions:  # Epics 1-5: decisions numbered inline ("decision #3")
            nums = [int(x) for x in re.findall(r"\b[Dd]ecision #?(\d+)\b", t)]
            decisions = set(range(max(nums))) if nums else set()
        findings = _review_items(t)
        tasks = re.findall(r"^- \[[ x]\] \*?\*?Task\b", t, re.M)
        out[(int(m.group(1)), int(m.group(2)))] = {
            "doc_lines": t.count("\n"), "acs": n_ac, "decisions": len(decisions),
            "findings": len(findings) or _review_page_rows(int(m.group(1)), int(m.group(2))),
            "patches": sum(1 for x in findings if x.lower() == "patch"),
            "tasks": len(tasks), "file": f.name,
        }
    return out


def collect(open_keys):
    gitm = collect_git(open_keys)
    files = collect_story_files()
    rows = {}
    for k in set(gitm) | set(files):
        g = gitm.get(k, _new_metrics())
        fm = files.get(k, {})
        ds = sorted(g["dates"])
        rows[k] = {
            "rs": round(g["rs_add"] + g["rs_del"]), "rs_add": round(g["rs_add"]),
            "tests": max(0, round(g["tests"])), "kb": round(g["kb"]),
            "commits": int(g["commits"] + 0.5), "prs": g["prs"], "repos": sorted(g["repos"]),
            "first": ds[0] if ds else "", "last": ds[-1] if ds else "",
            "rs_days": g["rs_days"], "merged": g["merged"],
            **fm,
        }
    return rows


if __name__ == "__main__":
    import json, sys
    rows = collect({(6, 18)})
    for k in sorted(rows):
        r = rows[k]
        print(f"{k[0]}.{k[1]:<3} rs={r['rs']:>6} +{r['rs_add']:>6} tests={r['tests']:>4} kb={r['kb']:>5} "
              f"commits={r['commits']:>3} prs={r['prs']:>2} repos={len(r['repos'])} "
              f"{r['first']}..{r['last']} doc={r.get('doc_lines','-')} ac={r.get('acs','-')} "
              f"dec={r.get('decisions','-')} find={r.get('findings','-')}/{r.get('patches','-')} tasks={r.get('tasks','-')}")
