"""tools/creator/ideas.py — Stage 3 (IDEAS): pool, de-dupe, and cap the day's slate.

The judgment half of the Ideas stage (which angle, which pillar) belongs to the brain.
This module owns the DETERMINISTIC half:

  - parse the day's harvest candidates file back into records
  - drop anything already queued/published on the calendar, already sitting in
    content/drafts/, or already repurposed (the source ledger)
  - order the survivors (repurposed finished pieces outrank harvest moments — the
    playbook's priority rule) and cap the slate (default 5; fewer is fine, never pad)

The brain then picks angles from the surviving slate.
"""
from __future__ import annotations

import os
import re

from . import queue as _queue
from . import source as _source

DEFAULT_DRAFTS_DIR = "content/drafts"
DEFAULT_MAX = 5

_CAND_HEADING = re.compile(
    r"^## \d+\. \[(?P<score>[\d.]+)\] (?P<kind>[\w-]+) — (?P<title>.+)$")


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def _jaccard(a, b):
    sa, sb = set(_norm(a).split()), set(_norm(b).split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def parse_candidates(path):
    """Read a `content/ideas/<date>-candidates.md` file back into records:
    [{title, kind, score, src}]. Missing file = []."""
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return []
    out = []
    for i, ln in enumerate(lines):
        m = _CAND_HEADING.match(ln.strip())
        if not m:
            continue
        src = ""
        if i + 1 < len(lines) and lines[i + 1].lstrip().startswith("- source:"):
            src = lines[i + 1].split("- source:", 1)[1].strip()
        out.append({
            "title": m.group("title").rstrip("…").strip(),
            "kind": m.group("kind"),
            "score": float(m.group("score")),
            "src": src,
        })
    return out


def existing_draft_slugs(drafts_dir=DEFAULT_DRAFTS_DIR):
    """The slugs already drafted (date prefix stripped) — awaiting approval counts
    as taken."""
    try:
        names = os.listdir(drafts_dir)
    except OSError:
        return []
    out = []
    for n in names:
        if not n.endswith(".md"):
            continue
        stem = n[:-3]
        stem = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", stem)
        out.append(stem.replace("-", " "))
    return out


def build_slate(candidates, source_pieces=None, calendar_path=_queue.DEFAULT_CALENDAR,
                drafts_dir=DEFAULT_DRAFTS_DIR, ledger_path=_source.DEFAULT_LEDGER,
                max_items=DEFAULT_MAX, dupe_threshold=0.6):
    """The day's slate. `candidates` = harvest records ({title, kind, score, ...});
    `source_pieces` = eligible tracker rows (each with a title key) from
    source.eligible_rows — they lead the slate by rule.

    De-dupe: a candidate is dropped when its title fuzzy-matches (token Jaccard >=
    threshold) anything on the calendar, in drafts/, in the source ledger, or earlier
    in the slate. Returns {"slate": [...], "dropped": [{item, why}]}."""
    taken = []
    taken += [("calendar", n) for n in _queue.queued_pieces(calendar_path)]
    taken += [("drafts", s) for s in existing_draft_slugs(drafts_dir)]
    taken += [("processed", e.get("title", ""))
              for e in _source.load_processed(ledger_path).values()]

    def clashes(title):
        for where, name in taken:
            if name and _jaccard(title, name) >= dupe_threshold:
                return where
        return None

    slate, dropped = [], []

    def consider(item, title, priority):
        why = clashes(title)
        if why:
            dropped.append({"item": title, "why": "already in %s" % why})
            return
        for s in slate:
            if _jaccard(title, s["title"]) >= dupe_threshold:
                dropped.append({"item": title, "why": "duplicate of slate item"})
                return
        entry = dict(item)
        entry["title"] = title
        entry["priority"] = priority
        slate.append(entry)

    for piece in (source_pieces or []):
        low = {str(k).strip().lower(): v for k, v in piece.items()}
        title = str(low.get("title") or low.get("piece") or
                    low.get("article title") or "").strip()
        if not title:
            title = "(untitled tracker piece %s)" % piece.get("doc_id", "?")
        consider(piece, title, priority=0)  # finished pieces lead, by rule

    for cand in sorted(candidates or [], key=lambda c: c.get("score", 0), reverse=True):
        consider(cand, str(cand.get("title", "")).strip(), priority=1)

    slate.sort(key=lambda e: (e["priority"], -float(e.get("score", 0) or 0)))
    if len(slate) > max_items:
        for cut in slate[max_items:]:
            dropped.append({"item": cut["title"], "why": "over the day's cap"})
        slate = slate[:max_items]
    return {"slate": slate, "dropped": dropped}
