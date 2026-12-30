"""The token total of an opencode session and the sessions below it (nifeos/agent_workflow#375),
and the reasoning tokens of its steps (nifeos/agent_workflow#737).

`script/opencode_junior` loads this module; it is not a command, and it loads nothing.

WHAT IT DOES. `tree_total` reads opencode's store (`mode=ro`) and sums the input, output,
reasoning, cache read and cache write tokens of a session and of every session below it, over all
its runs, weighted into input-equivalent tokens at the fleet model's Token Pass list-price ratios:
input 1.0, output 4.0, reasoning 4.0, cache write 1.0 and cache read 0.02 of the input price,
using integer arithmetic scaled by `WEIGHT_SCALE` (50) so no float rounding enters the ceiling.
`weighted_total` turns the five counts into that weighted total. A token count that is null
counts as 0, and a session with no row is 0. A store that cannot be read is None, which stops
nothing. At the Token Pass list price ($0.15 per million input tokens, $0.60 per million output
and reasoning tokens, $0.15 per million cache-write tokens because the list has no separate
cache-write price, and $0.003 per million cache-read tokens) the default ceiling of 150000000
input-equivalent tokens is about $22.50. `reasoning_steps` reads the assistant rows of
`session_message` from `since` (epoch milliseconds) and counts the steps and reasoning tokens of
each agent and `<provider>/<model>`. A store that cannot be read is None there too.

Name: provisional, `script/session_tokens.py` and `tree_total`, minted 2026-12-26 (UTC) by
lane/375-spend-limits; `reasoning_steps` minted 2026-12-28 (UTC) by lane/737-reasoning-per-step;
`TOKEN_WEIGHTS`, `WEIGHT_SCALE` and `weighted_total` minted 2026-12-30 (UTC) by
lane/1015-token-ceiling.
"""

import json
import sqlite3
import urllib.parse

WEIGHT_SCALE = 50
TOKEN_WEIGHTS = {'input': 50, 'output': 200, 'reasoning': 200, 'cache_write': 50, 'cache_read': 1}


def weighted_total(input=0, output=0, reasoning=0, cache_write=0, cache_read=0):
    """The input-equivalent tokens of the five integer token counts: each count times its
    `TOKEN_WEIGHTS` entry, divided by `WEIGHT_SCALE`, rounded to the nearest integer half up.
    Name: provisional, minted 2026-12-30 (UTC) by lane/1015-token-ceiling."""
    return (input * TOKEN_WEIGHTS['input'] + output * TOKEN_WEIGHTS['output'] +
            reasoning * TOKEN_WEIGHTS['reasoning'] +
            cache_write * TOKEN_WEIGHTS['cache_write'] +
            cache_read * TOKEN_WEIGHTS['cache_read'] + WEIGHT_SCALE // 2) // WEIGHT_SCALE


def tree_total(store, session):
    """The weighted total of `session` and every session below it, over all its runs, or 0 when
    the session has no row; None when the store cannot be read.
    Name: provisional, minted 2026-12-26 (UTC) by lane/375-spend-limits."""
    connection = None
    try:
        connection = sqlite3.connect('file:%s?mode=ro' % urllib.parse.quote(store), uri=True)
        row = connection.execute(
            'with recursive tree(id) as (values(?) union select s.id from session_v2 s '
            'join tree t on s.parent_id = t.id) select '
            'coalesce(sum(coalesce(s.tokens_input, 0)), 0), '
            'coalesce(sum(coalesce(s.tokens_output, 0)), 0), '
            'coalesce(sum(coalesce(s.tokens_reasoning, 0)), 0), '
            'coalesce(sum(coalesce(s.tokens_cache_write, 0)), 0), '
            'coalesce(sum(coalesce(s.tokens_cache_read, 0)), 0) from tree t '
            'join session_v2 s on s.id = t.id', (session,)).fetchone()
        if row is None or row[0] is None:
            return 0
        return weighted_total(*(int(value) for value in row))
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
