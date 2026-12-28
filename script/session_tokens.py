"""The token total of an opencode session and the sessions below it (nifeos/agent_workflow#375),
and the reasoning tokens of its steps (nifeos/agent_workflow#737).

`script/opencode_junior` loads this module; it is not a command, and it loads nothing.

WHAT IT DOES. `tree_total` reads opencode's store (`mode=ro`) and sums the input, output,
reasoning, cache read and cache write tokens of a session and of every session below it, over all
its runs. A token count that is null counts as 0, and a session with no row is 0. A store that
cannot be read is None, which stops nothing. `reasoning_steps` reads the assistant rows of
`session_message` from `since` (epoch milliseconds) and counts the steps and reasoning tokens of
each agent and `<provider>/<model>`. A store that cannot be read is None there too.

Name: provisional, `script/session_tokens.py` and `tree_total`, minted 2026-12-26 (UTC) by
lane/375-spend-limits; `reasoning_steps` minted 2026-12-28 (UTC) by lane/737-reasoning-per-step.
"""

import json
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


def reasoning_steps(store, since):
    """A dict from `(agent, '<provider>/<model>')` to `[steps, reasoning tokens]` over the
    assistant rows of `session_message` from `since` (epoch milliseconds); None when the store
    cannot be read.
    Name: provisional, minted 2026-12-28 (UTC) by lane/737-reasoning-per-step."""
    steps = {}
    connection = None
    try:
        connection = sqlite3.connect('file:%s?mode=ro' % urllib.parse.quote(store), uri=True)
        for row in connection.execute(
                "select json_extract(data, '$.agent', '$.tokens.reasoning', "
                "'$.model.providerID', '$.model.id') from session_message "
                "where type = 'assistant' and time_created >= ?", (since,)):
            agent, reasoning, provider, model = json.loads(row[0])
            if not isinstance(reasoning, int) or isinstance(reasoning, bool):
                continue
            if not all(isinstance(value, str) for value in (agent, provider, model)):
                continue
            total = steps.setdefault((agent, f'{provider}/{model}'), [0, 0])
            total[0] += 1
            total[1] += reasoning
        return steps
    except sqlite3.Error:
        return None
    finally:
        if connection is not None:
            connection.close()
