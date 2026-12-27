"""The token total of an opencode session and the sessions below it (nifeos/agent_workflow#375).

`script/opencode_junior` loads this module; it is not a command, and it loads nothing.

WHAT IT DOES. `tree_total` reads opencode's store (`mode=ro`) and sums the input, output,
reasoning, cache read and cache write tokens of a session and of every session below it, over all
its runs. A token count that is null counts as 0, and a session with no row is 0. A store that
cannot be read is None, which stops nothing.

Name: provisional, `script/session_tokens.py` and `tree_total`, minted 2026-12-26 (UTC) by
lane/375-spend-limits.
"""

import sqlite3
import urllib.parse


def tree_total(store, session):
    """The integer sum of the five token counts of `session` and every session below it, over
    all its runs, or 0 when the session has no row; None when the store cannot be read.
    Name: provisional, minted 2026-12-26 (UTC) by lane/375-spend-limits."""
    connection = None
    try:
        connection = sqlite3.connect('file:%s?mode=ro' % urllib.parse.quote(store), uri=True)
        row = connection.execute(
            'with recursive tree(id) as (values(?) union select s.id from session_v2 s '
            'join tree t on s.parent_id = t.id) select coalesce(sum('
            'coalesce(s.tokens_input, 0) + coalesce(s.tokens_output, 0) + '
            'coalesce(s.tokens_reasoning, 0) + coalesce(s.tokens_cache_read, 0) + '
            'coalesce(s.tokens_cache_write, 0)), 0) from tree t '
            'join session_v2 s on s.id = t.id', (session,)).fetchone()
        return int(row[0]) if row is not None and row[0] is not None else 0
    except sqlite3.Error:
        return None
    finally:
        if connection is not None:
            connection.close()
