"""The AI Gateway's prepaid balance, read with the key opencode uses (nifeos/agent_workflow#580).

`script/opencode_junior` loads this module; it is not a command, and it loads nothing of this
repository.

WHAT IT DOES. `read` returns `(keyed, remaining)`: with no key, `(False, None)` and nothing is
opened; else one GET of `CREDITS_URL` with the key, and `remaining` the balance as a float, or None
when no balance can be read. The key is the first `vercel` row of opencode's store in opencode's
order (`active`, `time_created`, `id`, newest first), else `AI_GATEWAY_API_KEY`. That is the same
query that `_vercel_key` of `script/sandbox_model.py` holds.

THE KEY STAYS HERE. (1) The key exists only inside this module; no function returns it except
`_key`, which only `read` calls. (2) The address is the constant `CREDITS_URL`: no variable, policy
key or argument changes it, and a redirect is refused, since `urllib` would resend the
`Authorization` header to the new host. (3) No exception text is printed, kept or raised:
`http.client` puts a bad header's value, so the key, in its `ValueError`. (4) The launcher adds the
key to no environment, no argument list, no state file and no log; a key that is already in
`AI_GATEWAY_API_KEY` stays there for opencode, which inherits the variable and needs it.

THE ANSWER. The gateway documents `GET https://ai-gateway.vercel.sh/v1/credits` with
`Authorization: Bearer <key>` at
https://vercel.com/docs/ai-gateway/sdks-and-apis/rest-api#check-credit-balance: a JSON object whose
`balance` is a string in USD, among other fields, and the Token Pass is not part of it.

BUGS. The store's form is opencode's own, measured at 2.2.0, so a release that changes it reads as
no key; then `start` and `drain` say `credit unread` and go on, and a pass goes on without a word. A
key that an opencode configuration file gives (`providers.vercel.settings.apiKey`) is not seen, nor
is `VERCEL_OIDC_TOKEN`, which opencode also names as a source, after `AI_GATEWAY_API_KEY`. A
`vercel` model other than the two Flash ones is held to the Token Pass, and its start is compared
all the same. `continue` compares nothing. `status` goes by the roles alone, so while no role is on
a `vercel/` model and a queued entry is, it names OpenRouter and `drain` compares the gateway's
credit. The credit can run out between two reads. While `flash_host` spends prepaid credit, each
`start`, `drain`, `status` and pass, and each chain that starts a junior, makes one call of at most
5 seconds for each socket operation.

Name: provisional, `CREDITS_URL`, `ANSWER_BYTES`, `SECONDS`, `_NoRedirect`, `_open`, `_key`,
`_balance` and `read`, minted 2026-12-29 (UTC) by lane/580-gateway-credit-reserve.
"""

import json
import math
import sqlite3
import urllib.parse
import urllib.request

CREDITS_URL = 'https://ai-gateway.vercel.sh/v1/credits'
ANSWER_BYTES = 65536
SECONDS = 5


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _open(request, timeout):
    return urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout)


def _key(store, env):
    connection = None
    row = None
    try:
        connection = sqlite3.connect('file:%s?mode=ro' % urllib.parse.quote(store), uri=True)
        row = connection.execute(
            "select value from credential where integration_id = 'vercel' "
            "order by active desc, time_created desc, id desc limit 1").fetchone()
    except sqlite3.Error:
        row = None
    finally:
        if connection is not None:
            connection.close()
    if row is not None:
        try:
            value = json.loads(row[0])
        except (ValueError, TypeError, RecursionError):
            value = None
        if isinstance(value, dict) and value.get('type') == 'key':
            key = value.get('key')
            if isinstance(key, str) and key:
                return key
    return env.get('AI_GATEWAY_API_KEY') or None


def _balance(body):
    try:
        data = json.loads(body)
        if not isinstance(data, dict):
            return None
        value = data.get('balance')
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            return None
        value = float(value)
    except (TypeError, ValueError, OverflowError, RecursionError):
        return None
    return value if math.isfinite(value) else None


def read(store, env, opener=None):
    key = _key(store, env)
    if not key:
        return False, None
    try:
        request = urllib.request.Request(
            CREDITS_URL, headers={'Authorization': f'Bearer {key}',
                                  'Accept': 'application/json'})
        response = (opener or _open)(request, timeout=SECONDS)
        try:
            body = response.read(ANSWER_BYTES + 1)
        finally:
            close = getattr(response, 'close', None)
            if close is not None:
                close()
        if len(body) > ANSWER_BYTES:
            return True, None
        return True, _balance(body)
    except Exception:
        return True, None
