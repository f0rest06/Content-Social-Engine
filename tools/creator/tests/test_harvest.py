"""Hermetic tests for tools/creator/harvest.py — no network, no real git/gh.

The subprocess seam (`runner`) is injected everywhere, so every source is fed canned
output. Transcript mining runs against a tmp fixture tree.
"""
import datetime as dt
import json
import os
import tempfile
from pathlib import Path

from tools.creator import harvest as H

NOW = dt.datetime(2026, 7, 14, 12, 0, tzinfo=dt.timezone.utc)


# ── signals + scoring ───────────────────────────────────────────────────────────

def test_signals_number_decision_story_shipped():
    sig = H.signals("we decided to move to Supabase, turns out it saved $400 and shipped in 2 days")
    assert sig == {"number": True, "decision": True, "story": True, "shipped": True}


def test_signals_none_on_plain_chatter():
    assert not any(H.signals("ok sounds good, thanks").values())


def test_score_recency_and_postability_add_up():
    sig = {"number": True, "decision": True, "story": False, "shipped": False}
    fresh = H.score(sig, NOW, NOW, since_days=7)          # recency 1.0 → 2 + 2*1
    old = H.score(sig, NOW - dt.timedelta(days=7), NOW, 7)  # recency 0.0
    assert fresh == 4.0 and old == 2.0 and fresh > old


def test_title_of_truncates_long_lines():
    t = H.title_of("x" * 200)
    assert len(t) == 91 and t.endswith("…")


# ── transcripts ────────────────────────────────────────────────────────────────

def _write_jsonl(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")


def test_harvest_transcripts_excludes_personal_and_finds_signal():
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        _run_transcripts_case(tmp_path)


def _run_transcripts_case(tmp_path):
    src = tmp_path / "projects"
    good = {"type": "user", "uuid": "u1", "timestamp": NOW.isoformat(),
            "message": {"content": "we decided to kill the old enricher, saved $200/mo"}}
    throwaway = {"type": "user", "uuid": "u2", "timestamp": NOW.isoformat(),
                 "message": {"content": "ok do that"}}
    _write_jsonl(str(src / "work-repo" / "a.jsonl"), [good, throwaway])
    _write_jsonl(str(src / "Personal-notes" / "b.jsonl"), [good])

    included, excluded, moments = H.harvest_transcripts(
        str(src), NOW - dt.timedelta(days=7), NOW, 7, H.DEFAULT_EXCLUDE)

    assert included == ["work-repo"]
    assert excluded == ["Personal-notes"]
    assert [m["id"] for m in moments] == ["u1"]
    assert moments[0]["kind"] == "chat"


def test_harvest_transcripts_missing_dir_is_silent():
    with tempfile.TemporaryDirectory() as td:
        inc, exc, moments = H.harvest_transcripts(
            os.path.join(td, "nope"), NOW - dt.timedelta(days=7), NOW, 7, [])
        assert (inc, exc, moments) == ([], [], [])


# ── local git (runner injected) ────────────────────────────────────────────────

def _git_runner(records):
    stdout = "".join("%s\x1f%s\x1f%s\x1f%s\x1e" % r for r in records)

    def runner(args, timeout=30):
        assert args[0] == "git"
        return 0, stdout
    return runner


def test_harvest_git_parses_records_and_scores():
    sha = "a" * 40
    runner = _git_runner([(sha, NOW.isoformat(), "feat: shipped the enricher", "body")])
    moments = H.harvest_git("/repo", 7, NOW, runner=runner)
    assert len(moments) == 1
    m = moments[0]
    assert m["id"] == sha[:12] and m["kind"] == "git" and m["sig"]["shipped"]


def test_harvest_git_failure_is_empty():
    moments = H.harvest_git("/repo", 7, NOW, runner=lambda a, t=30: (1, ""))
    assert moments == []


# ── github org (runner injected) ───────────────────────────────────────────────

def _gh_runner():
    sha = "b" * 40

    def runner(args, timeout=30):
        if args[0] == "git":
            return 1, ""
        joined = " ".join(args)
        if "repo list" in joined:
            return 0, json.dumps([{"name": "example-repo"}])
        if "repos/ExampleOrg/example-repo/commits" in joined:
            return 0, json.dumps([{"sha": sha, "commit": {
                "message": "built the router", "author": {"date": NOW.isoformat()}}}])
        if "search prs" in joined:
            return 0, json.dumps([{"title": "Creator engine", "url": "https://x/pr/9",
                                   "repository": {"name": "example-repo"},
                                   "updatedAt": NOW.isoformat()}])
        return 1, ""
    return runner, sha


def test_harvest_github_commits_and_prs():
    runner, sha = _gh_runner()
    moments = H.harvest_github("ExampleOrg", "operator-login", 7, NOW, runner=runner)
    kinds = sorted(m["kind"] for m in moments)
    assert kinds == ["github", "github-pr"]
    ids = {m["id"] for m in moments}
    assert sha[:12] in ids and "ghpr_9" in ids


def test_harvest_github_no_org_or_author_is_empty():
    assert H.harvest_github("", "x", 7, NOW) == []
    assert H.harvest_github("org", "", 7, NOW) == []


# ── pooling + end-to-end ───────────────────────────────────────────────────────

def test_dedupe_pool_keeps_highest_score():
    a = {"id": "s", "score": 1.0}
    b = {"id": "s", "score": 3.0}
    pooled = H.dedupe_pool([a, b])
    assert pooled == [b]


def test_harvest_all_writes_candidates_and_seen_ledger():
    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        _run_harvest_all_case(tmp_path)


def _run_harvest_all_case(tmp_path):
    out = tmp_path / "ideas"
    runner, sha = _gh_runner()
    res = H.harvest_all(source=str(tmp_path / "none"), repo="", out_dir=str(out),
                        use_prompts=True, use_github=True, github_org="ExampleOrg",
                        github_author="operator-login", now=NOW, runner=runner)
    assert res["written"] == 2
    text = open(res["out_path"]).read()
    assert text.startswith("---\ntype: Capture")       # OKF frontmatter present
    assert "built the router" in text
    ledger = json.load(open(res["state_path"]))
    assert sha[:12] in ledger["seen"]

    # second run: everything already seen → nothing fresh
    res2 = H.harvest_all(source=str(tmp_path / "none"), repo="", out_dir=str(out),
                         use_prompts=True, use_github=True, github_org="ExampleOrg",
                         github_author="operator-login", now=NOW, runner=runner)
    assert res2["written"] == 0 and res2["found"] == 0
