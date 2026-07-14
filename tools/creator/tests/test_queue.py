"""Hermetic tests for tools/creator/queue.py — the calendar's parse/append/publish.

Fixture-free on purpose: the RTM verifier calls cited tests directly (no pytest
fixtures), so each test makes its own temp dir.
"""
import os
import tempfile

from tools.creator import queue as Q

TODAY = "2026-07-14"


def test_load_missing_file_is_empty():
    with tempfile.TemporaryDirectory() as td:
        cal = Q.load(os.path.join(td, "CALENDAR.md"))
        assert cal["approved"] == [] and cal["published"] == []


def test_add_approved_creates_file_with_okf_and_row():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "CALENDAR.md")
        ok = Q.add_approved("Why AI Cites Reddit", os.path.join(td, "drafts", "reddit.md"),
                            path=path, today=TODAY)
        assert ok
        text = open(path).read()
        assert text.startswith("---\ntype: Queue")
        assert "Why AI Cites Reddit" in text

        cal = Q.load(path)
        assert len(cal["approved"]) == 1 and cal["published"] == []
        assert cal["approved"][0][1] == "Why AI Cites Reddit"


def test_add_approved_is_idempotent_by_piece():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "CALENDAR.md")
        Q.add_approved("Piece A", "a.md", path=path, today=TODAY)
        assert Q.add_approved("piece a", "a.md", path=path, today=TODAY) is False
        assert len(Q.load(path)["approved"]) == 1


def test_queued_pieces_and_fuzzy_is_queued():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "CALENDAR.md")
        Q.add_approved("Research-Backed Reddit Strategy (90-day experiment)", "r.md",
                       path=path, today=TODAY)
        assert Q.queued_pieces(path) == ["Research-Backed Reddit Strategy (90-day experiment)"]
        assert Q.is_queued("reddit strategy 90 day experiment research backed", path=path)
        assert not Q.is_queued("AI pricing study", path=path)


def test_mark_published_moves_row():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "CALENDAR.md")
        Q.add_approved("Piece A", "a.md", path=path, today=TODAY)
        ok = Q.mark_published("Piece A", "https://linkedin.com/post/1", path=path,
                              today=TODAY)
        assert ok
        cal = Q.load(path)
        assert cal["approved"] == []
        assert len(cal["published"]) == 1
        assert cal["published"][0][3] == "https://linkedin.com/post/1"


def test_mark_published_absent_piece_is_false():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "CALENDAR.md")
        Q.add_approved("Piece A", "a.md", path=path, today=TODAY)
        assert Q.mark_published("Piece B", "https://x", path=path, today=TODAY) is False


def test_round_trip_preserves_both_tables():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "CALENDAR.md")
        Q.add_approved("Piece A", "a.md", path=path, today=TODAY)
        Q.add_approved("Piece B", "b.md", path=path, today=TODAY)
        Q.mark_published("Piece A", "https://x/1", path=path, today=TODAY)
        Q.add_approved("Piece C", "c.md", path=path, today=TODAY)

        cal = Q.load(path)
        assert [r[1] for r in cal["approved"]] == ["Piece B", "Piece C"]
        assert [r[1] for r in cal["published"]] == ["Piece A"]
