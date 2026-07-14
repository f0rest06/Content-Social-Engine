"""tools/creator — the CONTENT-ENGINE's deterministic code layer (SM-Creator's tool).

The brain (`agents/sm-creator.md`) points here; this package never holds judgment.
Public surface:

    from tools.creator import harvest_all, build_slate, eligible_rows, stamp
    from tools.creator.queue import add_approved, mark_published, queued_pieces
"""
from .harvest import harvest_all  # noqa: F401
from .ideas import build_slate, parse_candidates  # noqa: F401
from .source import eligible_rows, load_processed, stamp  # noqa: F401
from .queue import add_approved, mark_published, queued_pieces  # noqa: F401
