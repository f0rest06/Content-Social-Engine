"""tools/creator/queue.py — the content calendar (approved queue + published log).

Owns `content/CALENDAR.md`: the single home for what is approved-and-waiting vs live.
The Ideas stage reads it to never re-propose a queued piece; the approval step appends
to it; a manual paste going live moves the row to Published.

The file is markdown (human-first — the operator reads it), so this module is a small,
deliberately-rigid parser for exactly the two tables it owns. It rewrites the file
in place, preserving the header prose above the first table heading.
"""
from __future__ import annotations

import datetime as dt
import os
import re

DEFAULT_CALENDAR = "content/CALENDAR.md"

APPROVED_HEADING = "## ✅ Approved — ready to paste"
PUBLISHED_HEADING = "## 🟢 Published — live"

_HEADER = """---
type: Queue
title: "Content Calendar — approved + queued"
owner: the-operator
timestamp: {today}
---

# Content Calendar — approved + queued

The publish queue for the CONTENT-ENGINE (SM-Creator). Approved posts sit here, ready to
paste, until they go live. Posting is a manual paste (no LinkedIn/X integration; posting
is an irreversible public action — see the spec card's 🔴 line). Once a post is live,
move its row to **Published** with the live link.

Last updated: {today}
"""


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def _parse_table(lines, start):
    """Parse a pipe table starting at/after `start`; return (rows, first_idx, last_idx).
    rows = list of cell-lists; header + separator rows are skipped."""
    rows, first, last = [], None, None
    for i in range(start, len(lines)):
        ln = lines[i]
        if ln.startswith("## "):
            break
        if not ln.lstrip().startswith("|"):
            continue
        if first is None:
            first = i
        last = i
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if not cells or set("".join(cells)) <= set("-: ") or cells[0].lower() in ("approved", "date"):
            continue
        rows.append(cells)
    return rows, first, last


def load(path=DEFAULT_CALENDAR):
    """Return {"approved": [rows], "published": [rows], "lines": [...]} — rows are
    cell-lists; a missing file returns empty tables."""
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return {"approved": [], "published": [], "lines": []}
    approved, published = [], []
    for i, ln in enumerate(lines):
        if ln.strip() == APPROVED_HEADING:
            approved, _, _ = _parse_table(lines, i + 1)
        elif ln.strip() == PUBLISHED_HEADING:
            published, _, _ = _parse_table(lines, i + 1)
    approved = [r for r in approved if r and "(none" not in r[0].lower()]
    published = [r for r in published if r and "(none" not in r[0].lower()]
    return {"approved": approved, "published": published, "lines": lines}


def queued_pieces(path=DEFAULT_CALENDAR):
    """Every piece name already on the calendar (approved OR published) — the Ideas
    stage's de-dupe set. Returns the raw names."""
    cal = load(path)
    names = []
    for r in cal["approved"]:
        if len(r) >= 2:
            names.append(r[1])
    for r in cal["published"]:
        if len(r) >= 2:
            names.append(r[1])
    return names


def is_queued(piece, path=DEFAULT_CALENDAR, threshold=0.6):
    """Fuzzy membership: token-Jaccard vs every calendar piece name. Deterministic."""
    cand = set(_norm(piece).split())
    if not cand:
        return False
    for name in queued_pieces(path):
        have = set(_norm(name).split())
        if not have:
            continue
        j = len(cand & have) / len(cand | have)
        if j >= threshold:
            return True
    return False


def _render(cal, today):
    lines = [_HEADER.format(today=today)]
    lines.append(APPROVED_HEADING)
    lines.append("")
    lines.append("| Approved | Piece | Channels | Draft |")
    lines.append("|---|---|---|---|")
    if cal["approved"]:
        for r in cal["approved"]:
            lines.append("| " + " | ".join((r + [""] * 4)[:4]) + " |")
    else:
        lines.append("| _(none yet)_ | | | |")
    lines.append("")
    lines.append(PUBLISHED_HEADING)
    lines.append("")
    lines.append("| Date | Piece | Channel | Link |")
    lines.append("|---|---|---|---|")
    if cal["published"]:
        for r in cal["published"]:
            lines.append("| " + " | ".join((r + [""] * 4)[:4]) + " |")
    else:
        lines.append("| _(none yet)_ | | | |")
    lines.append("")
    return "\n".join(lines)


def _save(cal, path, today=None):
    today = today or dt.date.today().isoformat()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(_render(cal, today))


def add_approved(piece, draft_path, channels="LinkedIn + X", path=DEFAULT_CALENDAR,
                 approved_on=None, today=None):
    """Append an operator-approved draft to the queue (idempotent by piece name)."""
    cal = load(path)
    if any(len(r) >= 2 and _norm(r[1]) == _norm(piece) for r in cal["approved"]):
        return False
    approved_on = approved_on or (today or dt.date.today().isoformat())
    rel = os.path.relpath(draft_path, os.path.dirname(path) or ".")
    cal["approved"].append([approved_on, piece, channels, "[draft](%s)" % rel])
    _save(cal, path, today)
    return True


def mark_published(piece, link, channel="LinkedIn", path=DEFAULT_CALENDAR, today=None):
    """Move a queued piece to Published with its live link. Returns False if absent."""
    cal = load(path)
    today = today or dt.date.today().isoformat()
    keep, moved = [], None
    for r in cal["approved"]:
        if moved is None and len(r) >= 2 and _norm(r[1]) == _norm(piece):
            moved = r
        else:
            keep.append(r)
    if moved is None:
        return False
    cal["approved"] = keep
    cal["published"].append([today, moved[1], channel, link])
    _save(cal, path, today)
    return True
