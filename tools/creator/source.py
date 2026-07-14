"""tools/creator/source.py — the Drive content-tracker repurpose contract.

Stage 2 (REPURPOSE) of the CONTENT-ENGINE. The team's finished long-form pieces (the
Drive content tracker) are the highest-priority content source — a finished article
outranks a chat/git moment. This module owns the DETERMINISTIC half of that stage:

  - which tracker rows are eligible  (`Writer == Tushar` AND `Status` in the ready set)
  - the de-dupe ledger               (`content/source/processed.json`, keyed by Doc id)
  - stamping a piece drafted/approved so it is never repurposed twice

The NON-deterministic half — actually fetching the sheet + reading each Google Doc —
happens in the brain via the Drive connector (there is no Drive API key in this repo;
the cloud env reaches Drive through the operator's connector). The brain fetches rows,
passes them here to filter, drafts from the eligible ones, then stamps them.

Tracker contract (one home — cite this, never restate elsewhere):
  sheet id: <CONTENT_TRACKER_SHEET_ID>
  eligible: Writer == "Tushar" AND Status in {"Ready for Publishing", "Published"}
  doc URL:  plain text in the "Article Content Brief" column
"""
from __future__ import annotations

import json
import os
import re

TRACKER_SHEET_ID = "<CONTENT_TRACKER_SHEET_ID>"
ELIGIBLE_WRITER = "Tushar"
ELIGIBLE_STATUSES = {"Ready for Publishing", "Published"}
DEFAULT_LEDGER = "content/source/processed.json"

_DOC_ID_RE = re.compile(r"/(?:document|spreadsheets)/d/([A-Za-z0-9_-]{20,})")


def doc_id_from_url(url):
    """Pull the Google Doc id out of a docs URL. Returns None when there isn't one."""
    if not url:
        return None
    m = _DOC_ID_RE.search(str(url))
    if m:
        return m.group(1)
    bare = str(url).strip()
    return bare if re.fullmatch(r"[A-Za-z0-9_-]{20,}", bare) else None


# ── the ledger ──────────────────────────────────────────────────────────────────

def load_processed(path=DEFAULT_LEDGER):
    """Return the ledger dict {doc_id: entry}. Missing/corrupt file = empty ledger."""
    try:
        with open(path) as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    out = {}
    for entry in data.get("processed", []):
        did = entry.get("doc_id")
        if did:
            out[did] = entry
    return out


def is_processed(doc_id, path=DEFAULT_LEDGER):
    return doc_id in load_processed(path)


def stamp(doc_id, title, status_at_run, draft_file=None, approved=None,
          drafted=None, path=DEFAULT_LEDGER):
    """Record a piece as repurposed (idempotent — re-stamping updates the entry).
    Call with drafted=<date> when the draft is written; call again with approved=<date>
    on the operator's yes."""
    ledger = load_processed(path)
    entry = ledger.get(doc_id, {"doc_id": doc_id})
    entry["title"] = title or entry.get("title", "")
    entry["status_at_run"] = status_at_run or entry.get("status_at_run", "")
    if drafted:
        entry["drafted"] = drafted
    if draft_file:
        entry["draft_file"] = draft_file
    if approved:
        entry["approved"] = approved
    ledger[doc_id] = entry
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as fh:
        json.dump({
            "_comment": ("content-source de-dupe ledger. One entry per piece already "
                         "repurposed, keyed by Google Doc id. A tracker row whose doc_id "
                         "is here is NEVER repurposed again. Remove an entry by hand to "
                         "force a fresh take."),
            "processed": [ledger[k] for k in sorted(ledger)],
        }, fh, indent=2)
        fh.write("\n")
    return entry


# ── row filtering ───────────────────────────────────────────────────────────────

def eligible_rows(rows, ledger_path=DEFAULT_LEDGER, writer=ELIGIBLE_WRITER,
                  statuses=None):
    """Filter tracker rows (list of dicts with at least Writer / Status / a doc-URL
    column) down to the repurposable set: right writer, ready status, not yet in the
    ledger, and carrying a parseable doc id. Each returned row gains `doc_id`.

    Column names are matched case-insensitively; the doc URL is looked for in
    'Article Content Brief' first, then any column containing 'brief' or 'doc'."""
    statuses = statuses if statuses is not None else set(ELIGIBLE_STATUSES)
    processed = load_processed(ledger_path)
    out = []
    for row in rows or []:
        low = {str(k).strip().lower(): v for k, v in row.items()}
        if str(low.get("writer", "")).strip() != writer:
            continue
        if str(low.get("status", "")).strip() not in statuses:
            continue
        url = low.get("article content brief")
        if not url:
            for k, v in low.items():
                if ("brief" in k or "doc" in k) and v:
                    url = v
                    break
        did = doc_id_from_url(url)
        if not did or did in processed:
            continue
        enriched = dict(row)
        enriched["doc_id"] = did
        out.append(enriched)
    return out
