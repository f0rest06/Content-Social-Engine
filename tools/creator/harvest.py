"""tools/creator/harvest.py — mine the operator's real work for postable moments.

Stage 1 (HARVEST) of the CONTENT-ENGINE (SM-Creator, spec/SPEC.md card CONTENT-ENGINE,
issue #13). Three sources, each optional and each failing soft:

  1. Claude Code chat transcripts (`~/.claude/projects/*/*.jsonl`) — the operator's own
     prompts are the highest-signal seed. EXCLUDES any project folder whose name matches
     an exclude term (default: personal, private, finance). Absent dir (the cloud env)
     = source skipped silently, never an error.
  2. The local git repo's log (what shipped here).
  3. The operator's commits + open PRs across the WHOLE GitHub org via `gh`
     (author-filtered via DEFAULT_AUTHOR) — portable, runs anywhere `gh` is authed,
     so the cloud routine sees cross-repo work no local checkout can.

Every subprocess call goes through the injectable `runner` seam so the whole module is
hermetically testable offline (design law: no network in tests).

Mechanical only — no LLM calls. Scoring is the postability heuristic from issue #13
("has a number, has a story, made a decision" + shipped), plus recency.
"""
from __future__ import annotations

import datetime as dt
import glob
import hashlib
import json
import os
import re
import subprocess

DEFAULT_EXCLUDE = ["personal", "private", "finance"]
DEFAULT_ORG = "your-org"
DEFAULT_AUTHOR = "operator-login"

# A postable "moment" is a concise human statement (a decision, a finding, a ship).
# Prompts shorter than MIN are throwaway ("ok do that"); longer than MAX are pastes/dumps.
MIN_PROMPT_CHARS = 25
MAX_PROMPT_CHARS = 1500

RE_NUMBER = re.compile(r"(\$\d[\d,]*|\b\d+%|\b\d+x\b|\b\d{2,}\b)")
DECISION = ["decided", "decision", "switched to", "going with", "we'll use", "we will use",
            "moved to", "chose", "killed", "dropped", "replaced", "settled on", "the rule is",
            "from now on", "standing rule"]
STORY = ["turns out", "realized", "surprised", "surprising", "finally", "struggled",
         "broke", "it broke", "fixed", "learned", "mistake", "took me", "i thought",
         "honestly", "the trick"]
SHIPPED = ["shipped", "launched", "built", "created", "set up", "wired", "deployed",
           "added", "rolled out", "live now", "now live", "got it working"]


# ── the one subprocess seam (injectable for tests) ─────────────────────────────

def run_cmd(args, timeout=30):
    """Run a command; return (returncode, stdout). Never raises — failure = (1, "")."""
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return out.returncode, out.stdout or ""
    except (subprocess.SubprocessError, OSError):
        return 1, ""


# ── shared helpers ──────────────────────────────────────────────────────────────

def is_excluded(folder, terms):
    f = folder.lower()
    return any(t.strip().lower() in f for t in terms if t.strip())


def parse_ts(s):
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def signals(text):
    t = text.lower()
    return {
        "number": bool(RE_NUMBER.search(text)),
        "decision": any(k in t for k in DECISION),
        "story": any(k in t for k in STORY),
        "shipped": any(k in t for k in SHIPPED),
    }


def score(sig, ts, now, since_days, base=0.0):
    days = (now - ts).total_seconds() / 86400 if ts else since_days
    recency = max(0.0, 1.0 - days / max(since_days, 1))  # 0..1, newer = higher
    postability = sum(1 for v in sig.values() if v)
    return round(base + postability + recency * 2, 2)


def title_of(text):
    line = " ".join(text.strip().split())
    return (line[:90] + "…") if len(line) > 90 else line


# ── source 1: chat transcripts ─────────────────────────────────────────────────

def harvest_transcripts(source, since, now, since_days, exclude):
    """Mine the operator's prompts. Returns (included_folders, excluded_folders, moments).
    A missing source dir returns ([], [], []) — the cloud env has no transcripts."""
    included, excluded, moments = [], [], []
    if not source or not os.path.isdir(source):
        return included, excluded, moments
    for folder in sorted(os.listdir(source)):
        fpath = os.path.join(source, folder)
        if not os.path.isdir(fpath):
            continue
        if is_excluded(folder, exclude):
            excluded.append(folder)
            continue
        files = [f for f in glob.glob(os.path.join(fpath, "*.jsonl"))
                 if dt.datetime.fromtimestamp(os.path.getmtime(f), dt.timezone.utc) >= since]
        if files:
            included.append(folder)
        for fp in files:
            try:
                with open(fp, "r", encoding="utf-8", errors="ignore") as fh:
                    for ln in fh:
                        try:
                            o = json.loads(ln)
                        except (json.JSONDecodeError, ValueError):
                            continue
                        if o.get("type") != "user":
                            continue  # human prompts are the highest-signal seed
                        msg = o.get("message")
                        if not (isinstance(msg, dict) and isinstance(msg.get("content"), str)):
                            continue  # skip tool_result and block-list turns
                        ts = parse_ts(o.get("timestamp"))
                        if ts and ts < since:
                            continue
                        text = msg["content"].strip()
                        if not (MIN_PROMPT_CHARS <= len(text) <= MAX_PROMPT_CHARS):
                            continue
                        sig = signals(text)
                        if not any(sig.values()):
                            continue  # a prompt must carry a postable signal
                        uid = o.get("uuid") or hashlib.sha1(
                            (fp + text[:60]).encode()).hexdigest()[:12]
                        moments.append({
                            "kind": "chat", "id": uid, "text": text,
                            "ts": ts, "score": score(sig, ts, now, since_days),
                            "sig": sig, "ctx": o.get("gitBranch") or "",
                            "src": "%s:%s" % (folder, os.path.basename(fp)),
                        })
            except OSError:
                continue
    return included, excluded, moments


# ── source 2: local git ────────────────────────────────────────────────────────

def harvest_git(repo, since_days, now, runner=run_cmd):
    moments = []
    rc, stdout = runner(["git", "-C", repo, "log", "--since=%d days ago" % since_days,
                         "--no-merges", "--pretty=%H%x1f%cI%x1f%s%x1f%b%x1e"])
    if rc != 0:
        return moments
    for rec in stdout.split("\x1e"):
        rec = rec.strip()
        if not rec:
            continue
        parts = rec.split("\x1f")
        if len(parts) < 3:
            continue
        sha, iso, subj = parts[0], parts[1], parts[2]
        body = parts[3] if len(parts) > 3 else ""
        ts = parse_ts(iso)
        text = (subj + "\n" + body).strip()
        sig = signals(text)
        moments.append({
            "kind": "git", "id": sha[:12], "text": text,
            "ts": ts, "score": score(sig, ts, now, since_days, base=1.0),
            "sig": sig, "ctx": os.path.basename(os.path.abspath(repo)),
            "src": "git %s" % sha[:9],
        })
    return moments


# ── source 3: the GitHub org (the operator's work everywhere) ──────────────────

def gh_json(args, runner=run_cmd, timeout=30):
    rc, stdout = runner(["gh"] + args, timeout)
    if rc != 0 or not stdout.strip():
        return None
    try:
        return json.loads(stdout)
    except (json.JSONDecodeError, ValueError):
        return None


def harvest_github(org, author, since_days, now, runner=run_cmd):
    """The operator's merged commits (what shipped) + open PRs (what's in motion) across
    every org repo. A commit also caught by local git shares its sha id, so it de-dupes."""
    moments = []
    if not (org and author):
        return moments
    since_iso = (now - dt.timedelta(days=since_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    repos = gh_json(["repo", "list", org, "--json", "name", "--limit", "100"], runner)
    if not repos:
        return moments
    for r in repos:
        name = r.get("name")
        if not name:
            continue
        commits = gh_json(["api", "repos/%s/%s/commits?author=%s&since=%s&per_page=20"
                           % (org, name, author, since_iso)], runner)
        for c in (commits or []):
            commit = c.get("commit", {})
            msg = (commit.get("message") or "").strip()
            if not msg:
                continue
            ts = parse_ts((commit.get("author") or {}).get("date"))
            sha = (c.get("sha") or "")[:12]
            sig = signals(msg)
            moments.append({
                "kind": "github", "id": sha or ("gh_" + msg[:20]), "text": msg,
                "ts": ts, "score": score(sig, ts, now, since_days, base=1.0),
                "sig": sig, "ctx": "%s/%s" % (org, name),
                "src": "gh %s/%s@%s" % (org, name, sha[:9]),
            })
    prs = gh_json(["search", "prs", "--owner", org, "--author", author, "--state", "open",
                   "--json", "title,repository,url,updatedAt", "--limit", "30"], runner)
    for p in (prs or []):
        title = (p.get("title") or "").strip()
        if not title:
            continue
        ts = parse_ts(p.get("updatedAt"))
        repo = (p.get("repository") or {}).get("name", org)
        sig = signals(title)
        moments.append({
            "kind": "github-pr",
            "id": "ghpr_" + (p.get("url", "").rsplit("/", 1)[-1] or title[:20]),
            "text": "PR in progress: " + title, "ts": ts,
            "score": score(sig, ts, now, since_days, base=1.0),
            "sig": sig, "ctx": "%s/%s" % (org, repo), "src": "gh-pr " + p.get("url", ""),
        })
    return moments


# ── pooling + seen-state (persists across cloud runs, so it lives in git) ──────

def dedupe_pool(moments):
    """Within-run de-dupe by id — keep the highest-scored duplicate."""
    by_id = {}
    for m in moments:
        if m["id"] not in by_id or m["score"] > by_id[m["id"]]["score"]:
            by_id[m["id"]] = m
    return list(by_id.values())


def load_seen(state_path):
    try:
        with open(state_path) as fh:
            return set(json.load(fh).get("seen", []))
    except (OSError, ValueError):
        return set()


def save_seen(state_path, seen):
    os.makedirs(os.path.dirname(state_path) or ".", exist_ok=True)
    with open(state_path, "w") as fh:
        json.dump({"_comment": "content-harvest seen-ledger: candidate ids already surfaced "
                               "to the Ideas stage. Committed so cloud runs never re-pitch "
                               "the same moment.",
                   "seen": sorted(seen)}, fh, indent=0)


# ── the candidates file ────────────────────────────────────────────────────────

def render_candidates_md(day, picked, meta):
    lines = []
    lines.append("---")
    lines.append("type: Capture")
    lines.append('title: "Content idea candidates — %s"' % day)
    lines.append("owner: the-operator")
    lines.append("timestamp: %s" % day)
    lines.append("---")
    lines.append("")
    lines.append("# Content idea candidates — %s" % day)
    lines.append("")
    lines.append("> Harvested by `tools/creator` (harvest stage) from chats + git + the GitHub org. "
                 "Ranked by recency + postability. RAW candidates for the Ideas stage to rank, "
                 "de-dupe, and draft — not posts. Nothing here is approved or public.")
    lines.append("")
    lines.append("- Window: last %d days" % meta.get("since_days", 0))
    lines.append("- Transcript folders **included**: %s" %
                 (", ".join("`%s`" % f for f in meta.get("included", [])) or "_none_"))
    lines.append("- Transcript folders **excluded** (privacy): %s" %
                 (", ".join("`%s`" % f for f in meta.get("excluded", [])) or "_none_"))
    lines.append("- Local repo mined: `%s`" % meta.get("repo", "_off_"))
    lines.append("- GitHub work mined: %s" % meta.get("github", "_off_"))
    lines.append("- Candidates found: %d · written: %d" % (meta.get("found", 0), len(picked)))
    lines.append("")
    lines.append("---")
    lines.append("")
    for i, m in enumerate(picked, 1):
        sigs = ", ".join(k for k, v in m["sig"].items() if v) or "—"
        when = m["ts"].date().isoformat() if m.get("ts") else "?"
        lines.append("## %d. [%.2f] %s — %s" % (i, m["score"], m["kind"], title_of(m["text"])))
        lines.append("- source: `%s` · when: %s · signals: %s · ctx: %s" %
                     (m["src"], when, sigs, m["ctx"]))
        quote = m["text"].strip()
        if len(quote) > 600:
            quote = quote[:600] + " …"
        lines.append("")
        for q in quote.splitlines():
            lines.append("> " + q)
        lines.append("")
    return "\n".join(lines) + "\n"


def harvest_all(source=None, repo=".", since_days=7, exclude=None, out_dir="content/ideas",
                max_candidates=20, use_prompts=True, github_org=DEFAULT_ORG,
                github_author=DEFAULT_AUTHOR, use_github=True, reset_seen=False,
                now=None, runner=run_cmd):
    """The full harvest: all three sources → pool → de-dupe (within-run + vs the seen
    ledger) → write `content/ideas/<date>-candidates.md` + update the ledger.
    Returns a summary dict (counts, paths, top pick)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    since = now - dt.timedelta(days=since_days)
    exclude = exclude if exclude is not None else list(DEFAULT_EXCLUDE)
    if source is None:
        source = os.path.expanduser("~/.claude/projects")
    state_path = os.path.join(out_dir, "harvested.json")
    seen = set() if reset_seen else load_seen(state_path)

    included, excluded, chat = ([], [], [])
    if use_prompts:
        included, excluded, chat = harvest_transcripts(source, since, now, since_days, exclude)
    git_moments = harvest_git(repo, since_days, now, runner) if repo else []
    github_moments = (harvest_github(github_org, github_author, since_days, now, runner)
                      if use_github else [])

    pool = dedupe_pool(chat + git_moments + github_moments)
    fresh = [m for m in pool if m["id"] not in seen]
    fresh.sort(key=lambda m: m["score"], reverse=True)
    picked = fresh[:max_candidates]

    day = now.date().isoformat()
    out_path = os.path.join(out_dir, "%s-candidates.md" % day)
    meta = {
        "since_days": since_days, "included": included, "excluded": excluded,
        "repo": os.path.abspath(repo) if repo else "_off_",
        "github": ("`%s` commits + open PRs across `%s` org repos" % (github_author, github_org)
                   if use_github else "_off_"),
        "found": len(fresh),
    }
    os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(render_candidates_md(day, picked, meta))

    seen.update(m["id"] for m in picked)
    save_seen(state_path, seen)

    return {
        "out_path": out_path, "state_path": state_path,
        "written": len(picked), "found": len(fresh),
        "included": included, "excluded": excluded,
        "top": (picked[0] if picked else None),
    }
