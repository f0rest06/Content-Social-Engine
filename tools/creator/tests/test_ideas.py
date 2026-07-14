"""Hermetic tests for tools/creator/ideas.py — slate pooling, de-dupe, cap.

Fixture-free on purpose: the RTM verifier calls cited tests directly (no pytest
fixtures), so each test makes its own temp dir.
"""
import datetime as dt
import os
import tempfile

from tools.creator import harvest as H
from tools.creator import ideas as I
from tools.creator import queue as Q
from tools.creator import source as S

NOW = dt.datetime(2026, 7, 14, 12, 0, tzinfo=dt.timezone.utc)
TODAY = "2026-07-14"


def _candidates_file(td):
    picked = [
        {"kind": "github", "id": "c1", "text": "built the Reddit citation study, 19,509 rows",
         "ts": NOW, "score": 3.5, "sig": H.signals("built 19509"), "ctx": "org/example-study",
         "src": "gh org/example-study@abc"},
        {"kind": "chat", "id": "c2", "text": "decided the enricher moves to Supabase",
         "ts": NOW, "score": 2.5, "sig": H.signals("decided moved"), "ctx": "",
         "src": "work:a.jsonl"},
    ]
    path = os.path.join(td, "cands.md")
    with open(path, "w") as fh:
        fh.write(H.render_candidates_md(TODAY, picked, {"since_days": 7, "found": 2}))
    return path


def test_parse_candidates_round_trips_titles_and_scores():
    with tempfile.TemporaryDirectory() as td:
        path = _candidates_file(td)
        cands = I.parse_candidates(path)
        assert len(cands) == 2
        assert cands[0]["kind"] == "github" and cands[0]["score"] == 3.5
        assert "Reddit citation study" in cands[0]["title"]


def test_parse_candidates_missing_file_is_empty():
    with tempfile.TemporaryDirectory() as td:
        assert I.parse_candidates(os.path.join(td, "nope.md")) == []


def test_existing_draft_slugs_strips_dates():
    with tempfile.TemporaryDirectory() as td:
        d = os.path.join(td, "drafts")
        os.makedirs(d)
        open(os.path.join(d, "2026-06-17-why-ai-cites-reddit.md"), "w").write("x")
        open(os.path.join(d, "notes.txt"), "w").write("x")
        assert I.existing_draft_slugs(d) == ["why ai cites reddit"]


def _workspace(td):
    cal = os.path.join(td, "CALENDAR.md")
    drafts = os.path.join(td, "drafts")
    ledger = os.path.join(td, "processed.json")
    os.makedirs(drafts)
    return cal, drafts, ledger


def test_build_slate_source_pieces_lead_and_cap_applies():
    with tempfile.TemporaryDirectory() as td:
        cal, drafts, ledger = _workspace(td)
        cands = [{"title": "moment %d" % i, "kind": "chat", "score": 5 - i, "src": ""}
                 for i in range(5)]
        pieces = [{"Title": "Finished article on AI pricing", "doc_id": "D1",
                   "Status": "Published"}]
        res = I.build_slate(cands, pieces, calendar_path=cal, drafts_dir=drafts,
                            ledger_path=ledger, max_items=3)
        slate = res["slate"]
        assert len(slate) == 3
        assert slate[0]["priority"] == 0 and "Finished article" in slate[0]["title"]
        assert [d["why"] for d in res["dropped"]] == ["over the day's cap"] * 3


def test_build_slate_drops_calendar_drafts_ledger_and_slate_dupes():
    with tempfile.TemporaryDirectory() as td:
        cal, drafts, ledger = _workspace(td)
        Q.add_approved("Why AI Engines Cite Reddit", "r.md", path=cal, today=TODAY)
        open(os.path.join(drafts, "2026-06-17-ai-pricing-wrong-71.md"), "w").write("x")
        S.stamp("D9", "Reddit Strategy 90 Days", "Published", path=ledger)

        cands = [
            {"title": "Why AI engines cite Reddit", "kind": "github", "score": 4, "src": ""},
            {"title": "AI pricing wrong 71", "kind": "chat", "score": 3, "src": ""},
            {"title": "Reddit strategy 90 days", "kind": "chat", "score": 2, "src": ""},
            {"title": "A genuinely new moment about the router build", "kind": "git",
             "score": 1, "src": ""},
            {"title": "genuinely new moment about the router build!", "kind": "chat",
             "score": 0.5, "src": ""},
        ]
        res = I.build_slate(cands, [], calendar_path=cal, drafts_dir=drafts,
                            ledger_path=ledger, max_items=5)
        titles = [e["title"] for e in res["slate"]]
        assert titles == ["A genuinely new moment about the router build"]
        whys = sorted(d["why"] for d in res["dropped"])
        assert whys == ["already in calendar", "already in drafts",
                        "already in processed", "duplicate of slate item"]


def test_build_slate_never_pads():
    with tempfile.TemporaryDirectory() as td:
        cal, drafts, ledger = _workspace(td)
        res = I.build_slate([], [], calendar_path=cal, drafts_dir=drafts,
                            ledger_path=ledger, max_items=5)
        assert res["slate"] == [] and res["dropped"] == []
