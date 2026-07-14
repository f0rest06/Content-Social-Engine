"""Hermetic tests for tools/creator/source.py — the tracker contract + ledger.

Fixture-free on purpose: the RTM verifier calls cited tests directly (no pytest
fixtures), so each test makes its own temp dir.
"""
import json
import os
import tempfile

from tools.creator import source as S


def test_doc_id_from_url_document_form():
    url = "https://docs.google.com/document/d/1Bj18GFWnLR8AkCUURMpy6viMQB1uuo5rIojcHbGqTLU/edit"
    assert S.doc_id_from_url(url) == "1Bj18GFWnLR8AkCUURMpy6viMQB1uuo5rIojcHbGqTLU"


def test_doc_id_from_bare_id_and_garbage():
    assert S.doc_id_from_url("1Bj18GFWnLR8AkCUURMpy6viMQB1uuo5rIojcHbGqTLU").startswith("1Bj18")
    assert S.doc_id_from_url("not a url") is None
    assert S.doc_id_from_url("") is None
    assert S.doc_id_from_url(None) is None


def test_ledger_missing_file_is_empty():
    with tempfile.TemporaryDirectory() as td:
        assert S.load_processed(os.path.join(td, "nope.json")) == {}


def test_stamp_writes_and_updates_idempotently():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "processed.json")
        S.stamp("D1", "Piece One", "Published", drafted="2026-07-14",
                draft_file="content/drafts/x.md", path=path)
        S.stamp("D1", "Piece One", "Published", approved="2026-07-15", path=path)

        ledger = S.load_processed(path)
        assert set(ledger) == {"D1"}
        e = ledger["D1"]
        assert e["drafted"] == "2026-07-14" and e["approved"] == "2026-07-15"
        assert e["draft_file"] == "content/drafts/x.md"
        raw = json.load(open(path))
        assert "_comment" in raw and len(raw["processed"]) == 1


def _rows(doc="https://docs.google.com/document/d/%s/edit" % ("d" * 25)):
    return [
        {"Writer": "Tushar", "Status": "Published", "Article Content Brief": doc,
         "Title": "Good piece"},
        {"Writer": "Tushar", "Status": "Draft", "Article Content Brief": doc,
         "Title": "Wrong status"},
        {"Writer": "Pushkar", "Status": "Published", "Article Content Brief": doc,
         "Title": "Wrong writer"},
        {"Writer": "Tushar", "Status": "Ready for Publishing", "Article Content Brief": "",
         "Title": "No doc URL"},
    ]


def test_eligible_rows_filters_writer_status_and_url():
    with tempfile.TemporaryDirectory() as td:
        ledger = os.path.join(td, "processed.json")
        rows = S.eligible_rows(_rows(), ledger_path=ledger)
        assert [r["Title"] for r in rows] == ["Good piece"]
        assert rows[0]["doc_id"] == "d" * 25


def test_eligible_rows_respects_ledger_dedupe():
    with tempfile.TemporaryDirectory() as td:
        ledger = os.path.join(td, "processed.json")
        S.stamp("d" * 25, "Good piece", "Published", path=ledger)
        assert S.eligible_rows(_rows(), ledger_path=ledger) == []


def test_eligible_rows_falls_back_to_any_doc_column():
    with tempfile.TemporaryDirectory() as td:
        ledger = os.path.join(td, "processed.json")
        rows = [{"Writer": "Tushar", "Status": "Published", "Doc link":
                 "https://docs.google.com/document/d/%s/edit" % ("e" * 25),
                 "Title": "Alt col"}]
        out = S.eligible_rows(rows, ledger_path=ledger)
        assert len(out) == 1 and out[0]["doc_id"] == "e" * 25
