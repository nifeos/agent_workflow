#!/usr/bin/env python3
"""The adopter configuration of the repo-owner scripts.

`REPO_OWNER_CONFIG` names an explicit TOML file when set. Otherwise the shipped file
`agents/repo-owner/config.toml` is read. A missing file, an unreadable one, a TOML parse
error, an unknown section or key, a value of the wrong type, an empty or whitespace-only value
of a key whose emptiness is meaningless, and a `[models.routes]` key that is not a role the
launcher knows are refused with a Failure naming the path and the offending name. A found file
overlays the checkout's shipped `[trust]` table, when the shipped file exists, and then `DEFAULTS`
key by key; the other tables still overlay `DEFAULTS` alone.

The sections and keys are: `[lease]` (`repository`, `label`, `title`, `ttl_minutes`); `[outbox]`
(`repository`, `approver`, `pending_label`, `sent_label`); `[labels]` (`ready`, `primary_ready`,
`holds`, `closed`, `ignore`, `ledger`, `ledger_title`, `ledger_description`, `request`,
`request_description`, `ready_description`); `[claim]` (`command`; empty when the
organization has no claim command); `[triage]`
(`budget`, the most untriaged issues one owner run acts on; `age_hours`, the age past which an
untriaged issue is stale for `triage.py stale`; `host_days`, the age in days of a host-account
issue's oldest trusted `Triage: missing` comment after which it is fleet-agent-filed);
`[governance]`
(`decision_maker`, a non-empty string, a GitHub login or an `org/team` slug); `[trust]`
(`organizations`, the organizations whose members are trusted; `bots`, the bot logins trusted as
authors; `review_bots`, the bot logins whose review counts as a lane's review, trusted for
nothing else; `wait_bots`, the bot logins whose `WAITING` line counts as a lane's wait and whose
own pull request is read as a lane, and who also counts as an author whose pull request or issue
states its security class, as the account that sets the label `security` on an issue
(`script/security_senior.py`), as an account whose closing of an issue counts
(`closer_trusted`) and as an author whose pull request, in any repository, refuses an issue a new
lane (test 4 of `deps.py`), trusted for nothing else unless `bots` names it too;
`accepted_label`, the label a human
member applies to accept an outside issue; `acceptance_not_before`, the UTC time after which an
accepting label event can count, empty when none counts; `untrusted_role`, the role untrusted
events are routed to; `untrusted_label`, the label written on an untrusted item;
`label_writes_per_run`, the cap on `untrusted_label` writes in one run;
`pull_request_reads_per_run`, the cap on outside pull request reads in one run); and `[models]` with
`[models.routes]` mapping each role `ROLES` in `script/opencode_junior` names to a model id,
`[models.trailers.<model>]` carrying `name`, `address` and optionally `snapshot` (a build string,
taking precedence over the build read from the model id, or `none` for a router with no single
build), and `[models.capabilities]`: a table whose keys are capability names (`[a-z][a-z0-9-]*`)
and whose values are ordered lists of entry tables. Each entry has `model` (a model id
`provider/name` with one or more `/`) or `route` (a role of `ROLES`), exactly one of the two;
`non_public` (a boolean, absent is false), whether the entry may see text that is not public;
`runs` (an integer at least 1, absent is 1), how many runs of this entry one work item may have;
and `effort` (one of `low`, `medium`, `high`, `xhigh` and `max`; absent means the model's default
effort). An unknown key in an entry, including `panel` and `judge`, is refused. A host file
replaces the whole list of a capability it names and leaves the other capabilities as in
`DEFAULTS`.

`EFFORTS` is the one home of the five effort levels. Name: provisional, minted 2027-01-02 (UTC)
by lane/1011-effort in nifeos/agent_workflow#1011.

`load(env=None)` returns the sections as nested dicts, with `decision_maker` at
`values['governance']['decision_maker']`. `ttl_minutes`, `budget`, `age_hours` and `host_days` are
integers at least 1; a value below 1 or of a non-integer type is refused. `ready`, `holds`,
`closed` and `ignore` are tuples of strings. `config.py --selftest` checks the loader against fixed
configurations.
The string keys in `NONEMPTY_KEYS`, and every member of a label tuple, must not be empty or
whitespace-only; `[claim] command` alone may be the empty string, the documented way to say the
organization has no claim command.
The loader adds the configured `[lease] label` and `[outbox] pending_label` and `sent_label`
to `[labels] ignore` when it builds the set, so renaming those labels keeps the tool's own
issues out of the work counts.

Requires Python 3.11 or newer for `tomllib`.
"""

import ast
import copy
import datetime
import functools
import os
import re
import sys
import tempfile
import tomllib
from pathlib import Path

ENV = 'REPO_OWNER_CONFIG'
DEFAULT_PATH = Path(__file__).resolve().parent.parent / 'config.toml'
# The launcher's ROLES table is the one copy of the role names; this loader keeps no second copy
# (nifeos/agent_workflow#143). The launcher loads this module, so it is not imported here: its
# ROLES assignment is read as a literal.
LAUNCHER_NAME = 'script/opencode_junior'
LAUNCHER = Path(__file__).resolve().parents[3] / LAUNCHER_NAME
# The bound in seconds on one `gh` call of triage.py, deps.py and trust.py. A call that writes may
# have reached GitHub before the bound ended it.
GH_TIMEOUT = 60
# The effort levels a capability entry may name. Name: provisional, minted 2027-01-02 (UTC) by
# lane/1011-effort in nifeos/agent_workflow#1011.
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')

DEFAULTS = {
    'lease': {
        'repository': 'nifeos/agent_workflow',
        'label': 'repo-owners',
        'title': 'Repo owners: the single-threaded lease for each repository',
        'ttl_minutes': 240,
    },
    'outbox': {
        'repository': '',
        'approver': 'partsfoundry-smelter[bot]',
        'pending_label': 'outbound-pending',
        'sent_label': 'outbound-sent',
    },
    'labels': {
        'ready': ('triaged', 'agent-ready'),
        'primary_ready': 'triaged',
        'holds': ('needs-architect', 'needs-bench', 'needs-owner', 'needs-settings',
                  'batching'),
        'closed': ('wontfix', 'duplicate', 'invalid'),
        'ignore': ('repo-owners', 'outbound-pending', 'outbound-sent'),
        'ledger': 'repo-ledger',
        'ledger_title': 'Repo ledger',
        'ledger_description': 'The roadmap, dependencies and health of this repository.',
        'request': 'request',
        'request_description': 'A request from another repository of the project.',
        'ready_description': 'Assessed, ordered and claimable unless a hold label says otherwise.',
    },
    'claim': {
        'command': 'script/claim',
    },
    'triage': {
        'budget': 10,
        'age_hours': 24,
        'host_days': 7,
    },
    'governance': {
        'decision_maker': 'calef',
    },
    'trust': {
        'organizations': ('nifeos', 'partsfoundry'),
        'bots': ('dependabot[bot]', 'github-actions[bot]', 'nife-smelter[bot]',
                 'partsfoundry-smelter[bot]', 'nifeos-agents[bot]'),
        'review_bots': ('nifeos-reviewer[bot]',),
        'wait_bots': ('nifeos-agents[bot]',),
        'accepted_label': 'intake-accepted',
        'acceptance_not_before': '',
        'untrusted_role': 'intake',
        'untrusted_label': 'intake-untrusted',
        'label_writes_per_run': 30,
        'pull_request_reads_per_run': 20,
    },
    'models': {
        'routes': {
            'repo-owner': 'vercel/deepseek/deepseek-v4.1-flash-1214',
            'issue-triager': 'vercel/deepseek/deepseek-v4.1-flash-1214',
            'senior-engineer': 'vercel/deepseek/deepseek-v4.1-flash-1214',
            'lane': 'vercel/deepseek/deepseek-v4.1-flash-1214',
            'pull-request-reviewer': 'vercel/deepseek/deepseek-v4.1-flash-1214',
            'junior-engineer': 'vercel/deepseek/deepseek-v4.1-flash-1214',
            'research-gatherer': 'vercel/deepseek/deepseek-v4.1-flash-1214',
            'shepherd': 'vercel/deepseek/deepseek-v4.1-flash-1214',
            'technical-writer': 'vercel/deepseek/deepseek-v4.1-flash-1214',
            'organization-steward': 'vercel/deepseek/deepseek-v4.1-flash-1214',
        },
        'trailers': {
            'vercel/deepseek/deepseek-v4.1-flash-1214': {
                'name': 'DeepSeek V4.1 Flash',
                'address': 'noreply@deepseek.com',
            },
            'vercel/deepseek/deepseek-v4.1-flash-1017': {
                'name': 'DeepSeek V4.1 Flash',
                'address': 'noreply@deepseek.com',
            },
            'openrouter/deepseek/deepseek-v4.1-flash-1214': {
                'name': 'DeepSeek V4.1 Flash',
                'address': 'noreply@deepseek.com',
            },
            'openrouter/deepseek/deepseek-v4.1-flash-1017': {
                'name': 'DeepSeek V4.1 Flash',
                'address': 'noreply@deepseek.com',
            },
        },
        'capabilities': {
            'repo-owner': [{'route': 'repo-owner', 'non_public': True, 'runs': 1}],
            'issue-triager': [{'route': 'issue-triager', 'non_public': True, 'runs': 1}],
            'senior-engineer': [{'route': 'senior-engineer', 'non_public': True, 'runs': 1}],
            'lane': [{'route': 'lane', 'non_public': True, 'runs': 1}],
            'pull-request-reviewer': [{'route': 'pull-request-reviewer', 'non_public': True,
                                       'runs': 1}],
            'junior-engineer': [{'route': 'junior-engineer', 'non_public': True, 'runs': 1}],
            'research-gatherer': [{'route': 'research-gatherer', 'non_public': True, 'runs': 1}],
            'shepherd': [{'route': 'shepherd', 'non_public': True, 'runs': 1}],
            'technical-writer': [{'route': 'technical-writer', 'non_public': True, 'runs': 1}],
            'organization-steward': [{'route': 'organization-steward', 'non_public': True,
                                      'runs': 1}],
            'security-engineer': [{'model': 'claude-code/claude-opus-5.6', 'non_public': True,
                                   'runs': 1}],
            'senior-fallback': [{'model': 'claude-code/claude-sonnet-5.6', 'non_public': True,
                                 'runs': 1}],
            'plan-review': [
                {'model': 'claude-code/claude-sonnet-5.6', 'non_public': True, 'runs': 1},
                {'model': 'claude-code/claude-opus-5.6', 'non_public': True, 'runs': 1},
                {'model': 'claude-code/claude-opus-5.5', 'non_public': True, 'runs': 1},
            ],
            'plan-review-again': [
                {'model': 'claude-code/claude-opus-5.6', 'non_public': True, 'runs': 1},
                {'model': 'claude-code/claude-opus-5.5', 'non_public': True, 'runs': 1},
            ],
            'code-review': [
                {'model': 'claude-code/claude-opus-5.6', 'non_public': True, 'runs': 1},
                {'model': 'claude-code/claude-opus-5.5', 'non_public': True, 'runs': 1},
            ],
            'security-review': [
                {'model': 'claude-code/claude-opus-5.6', 'non_public': True, 'runs': 1},
                {'model': 'claude-code/claude-opus-5.5', 'non_public': True, 'runs': 1},
            ],
            'security-plan-review-again': [
                {'model': 'claude-code/claude-sonnet-5.6', 'non_public': True, 'runs': 1},
                {'model': 'claude-code/claude-opus-5.6', 'non_public': True, 'runs': 1},
                {'model': 'claude-code/claude-opus-5.5', 'non_public': True, 'runs': 1},
            ],
            'low-risk-review': [
                {'route': 'pull-request-reviewer', 'non_public': True, 'runs': 1},
                {'model': 'vercel/deepseek/deepseek-v4.1-flash-1214', 'non_public': True,
                 'runs': 1},
                {'model': 'claude-code/claude-opus-5.6', 'non_public': True, 'runs': 1},
                {'model': 'claude-code/claude-opus-5.5', 'non_public': True, 'runs': 1},
            ],
        },
    },
}

SECTIONS = {
    'lease': ('repository', 'label', 'title', 'ttl_minutes'),
    'outbox': ('repository', 'approver', 'pending_label', 'sent_label'),
    'labels': (
        'ready', 'primary_ready', 'holds', 'closed', 'ignore', 'ledger', 'ledger_title',
        'ledger_description', 'request', 'request_description', 'ready_description',
    ),
    'claim': ('command',),
    'triage': ('budget', 'age_hours', 'host_days'),
    'governance': ('decision_maker',),
    'trust': ('organizations', 'bots', 'review_bots', 'wait_bots', 'accepted_label',
              'acceptance_not_before', 'untrusted_role', 'untrusted_label', 'label_writes_per_run',
              'pull_request_reads_per_run'),
}
LIST_KEYS = {
    ('labels', 'ready'), ('labels', 'holds'), ('labels', 'closed'), ('labels', 'ignore'),
    ('trust', 'organizations'), ('trust', 'bots'), ('trust', 'review_bots'),
    ('trust', 'wait_bots'),
}
INT_KEYS = {
    ('lease', 'ttl_minutes'), ('trust', 'label_writes_per_run'),
    ('trust', 'pull_request_reads_per_run'), ('triage', 'budget'), ('triage', 'age_hours'),
    ('triage', 'host_days'),
}
NONEMPTY_KEYS = {
    ('lease', 'repository'),
    ('lease', 'label'),
    ('lease', 'title'),
    ('outbox', 'pending_label'),
    ('outbox', 'sent_label'),
    ('labels', 'primary_ready'),
    ('labels', 'ledger'),
    ('labels', 'ledger_title'),
    ('labels', 'request'),
    ('claim', 'command'),
    ('governance', 'decision_maker'),
    ('trust', 'accepted_label'),
    ('trust', 'untrusted_role'),
    ('trust', 'untrusted_label'),
}


class Failure(Exception):
    """A configuration refusal the action scripts turn into their own error line."""


@functools.lru_cache(maxsize=None)
def launcher_roles(path=None):
    """The role names that `ROLES` in the launcher defines, as strings.

    `script/opencode_junior` is the one copy of the role list. It loads this module, so it is not
    imported here; its `ROLES` assignment is read from the source as a literal.
    """
    path = Path(path) if path is not None else LAUNCHER
    name = str(path) if path != LAUNCHER else LAUNCHER_NAME
    try:
        tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    except (OSError, UnicodeDecodeError) as err:
        raise Failure(f'{name}: cannot read the roles: {err}')
    except SyntaxError as err:
        raise Failure(f'{name}: cannot read the roles: {err}')
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == 'ROLES'
                for target in node.targets):
            try:
                roles = ast.literal_eval(node.value)
            except (ValueError, TypeError, SyntaxError) as err:
                raise Failure(f'{name}: cannot read the roles: {err}')
            if isinstance(roles, dict):
                return tuple(roles)
            raise Failure(f'{name}: ROLES is not a table of role names')
    raise Failure(f'{name}: no ROLES table of role names')


def config_path(env=None):
    env = os.environ if env is None else env
    explicit = env.get(ENV)
    if explicit:
        return explicit
    return str(DEFAULT_PATH)


def _parses_utc(value):
    try:
        datetime.datetime.strptime(value, '%Y-%m-%dT%H:%M:%SZ')
    except ValueError:
        return False
    return True


def _check_value(path, section, key, value):
    if (section, key) in LIST_KEYS:
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise Failure(f'{path}: {key} in [{section}] must be a list of strings')
        for item in value:
            if not item.strip():
                raise Failure(f'{path}: {key} in [{section}] must not hold an empty or '
                              'whitespace-only label')
        if (section, key) == ('trust', 'organizations') and not value:
            raise Failure(f'{path}: organizations in [trust] must name at least one organization')
        return tuple(value)
    if (section, key) == ('trust', 'acceptance_not_before'):
        if isinstance(value, str) and value == '':
            return value
        if (isinstance(value, str)
                and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z',
                                 value)
                and _parses_utc(value)):
            return value
        raise Failure(f'{path}: acceptance_not_before in [trust] must be empty or a UTC time '
                      'such as 2027-01-01T00:00:00Z')
    if (section, key) in INT_KEYS:
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise Failure(f'{path}: {key} in [{section}] must be an integer at least 1')
        return value
    if not isinstance(value, str):
        raise Failure(f'{path}: {key} in [{section}] must be a string')
    if (section, key) in NONEMPTY_KEYS and not value.strip():
        # An empty command is the documented way to say there is no claim command; only a
        # whitespace-only one is a mistake that would run nothing when a claim is expected.
        if (section, key) == ('claim', 'command') and value == '':
            return value
        raise Failure(f'{path}: {key} in [{section}] must be a non-empty string')
    if (section, key) == ('trust', 'untrusted_role') and not re.fullmatch(
            r'[a-z][a-z0-9-]*', value):
        raise Failure(f'{path}: untrusted_role in [trust] must be a role name')
    return value


def _overlay_capabilities(path, table, values):
    """Check `[models.capabilities]`, replacing the list of each capability it names."""
    roles = launcher_roles()
    for capability, entries in table.items():
        if not isinstance(capability, str) or not re.fullmatch(r'[a-z][a-z0-9-]*', capability):
            raise Failure(f'{path}: capability {capability!r} in [models.capabilities] must be '
                          'a name of the form [a-z][a-z0-9-]*')
        if not isinstance(entries, list):
            raise Failure(f'{path}: capability {capability!r} in [models.capabilities] must be a '
                          'list of tables')
        checked = []
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise Failure(f'{path}: entry {index} of capability {capability!r} in '
                              '[models.capabilities] must be a table')
            for field in entry:
                if field not in ('model', 'route', 'non_public', 'runs', 'effort'):
                    raise Failure(f'{path}: unknown key {field!r} in entry {index} of capability '
                                  f'{capability!r} in [models.capabilities]')
            if ('model' in entry) == ('route' in entry):
                raise Failure(f'{path}: entry {index} of capability {capability!r} in '
                              '[models.capabilities] needs exactly one of model and route')
            if 'model' in entry:
                model = entry['model']
                if not isinstance(model, str) or not re.fullmatch(
                        r'[^/\s]+(?:/[^/\s]+)+', model):
                    raise Failure(f'{path}: model {model!r} of entry {index} of capability '
                                  f'{capability!r} in [models.capabilities] must be a model id '
                                  'provider/name with one or more /')
                normalised = {'model': model}
            else:
                route = entry['route']
                if not isinstance(route, str) or route not in roles:
                    raise Failure(f"{path}: route {route!r} of entry {index} of capability "
                                  f"{capability!r} in [models.capabilities] is not a role; "
                                  f"ROLES in {LAUNCHER_NAME} names {', '.join(roles)}")
                normalised = {'route': route}
            if 'effort' in entry:
                effort = entry['effort']
                if not isinstance(effort, str) or effort not in EFFORTS:
                    raise Failure(f'{path}: effort of entry {index} of capability {capability!r} '
                                  f'in [models.capabilities] must be one of '
                                  f'{", ".join(EFFORTS)}')
                normalised['effort'] = effort
            non_public = entry.get('non_public', False)
            if not isinstance(non_public, bool):
                raise Failure(f'{path}: non_public of entry {index} of capability '
                              f'{capability!r} in [models.capabilities] must be a boolean')
            runs = entry.get('runs', 1)
            if not isinstance(runs, int) or isinstance(runs, bool) or runs < 1:
                raise Failure(f'{path}: runs of entry {index} of capability {capability!r} in '
                              '[models.capabilities] must be an integer at least 1')
            normalised['non_public'] = non_public
            normalised['runs'] = runs
            checked.append(normalised)
        values['models']['capabilities'][capability] = checked


def _overlay_models(path, body, values):
    if not isinstance(body, dict):
        raise Failure(f'{path}: [models] must be a table')
    for key, value in body.items():
        if key not in ('routes', 'trailers', 'capabilities'):
            raise Failure(f'{path}: unknown key {key!r} in [models]')
        if not isinstance(value, dict):
            raise Failure(f'{path}: [models.{key}] must be a table')
        if key == 'routes':
            roles = launcher_roles()
            for role, model in value.items():
                if role not in roles:
                    raise Failure(
                        f"{path}: route {role!r} in [models.routes] is not a role; ROLES in "
                        f"{LAUNCHER_NAME} names {', '.join(roles)}")
                if not isinstance(model, str):
                    raise Failure(f'{path}: route {role!r} in [models.routes] must be a string')
                values['models']['routes'][role] = model
            continue
        if key == 'capabilities':
            _overlay_capabilities(path, value, values)
            continue
        for model, row in value.items():
            if not isinstance(row, dict):
                raise Failure(f'{path}: trailer {model!r} in [models.trailers] must be a table')
            for field in row:
                if field not in ('name', 'address', 'snapshot'):
                    raise Failure(
                        f'{path}: unknown key {field!r} in [models.trailers.{model!r}]')
            for field in ('name', 'address'):
                if field not in row:
                    raise Failure(
                        f'{path}: trailer {model!r} in [models.trailers] needs {field}')
            for field in ('name', 'address', 'snapshot'):
                if field in row and not isinstance(row[field], str):
                    raise Failure(
                        f'{path}: {field} of trailer {model!r} in [models.trailers] must be a '
                        'string')
            overlaid = {
                'name': row['name'],
                'address': row['address'],
            }
            if 'snapshot' in row:
                overlaid['snapshot'] = row['snapshot']
            merged = dict(values['models']['trailers'].get(model, {}))
            merged.update(overlaid)
            values['models']['trailers'][model] = merged


def _overlay(path, document, values):
    for section, body in document.items():
        if section == 'models':
            _overlay_models(path, body, values)
            continue
        if section not in SECTIONS:
            raise Failure(f'{path}: unknown section [{section}]')
        if not isinstance(body, dict):
            raise Failure(f'{path}: [{section}] must be a table')
        for key, value in body.items():
            if key not in SECTIONS[section]:
                raise Failure(f'{path}: unknown key {key!r} in [{section}]')
            values[section][key] = _check_value(path, section, key, value)


def load(env=None):
    """The configuration from REPO_OWNER_CONFIG or the shipped file, overlaid on DEFAULTS."""
    path = config_path(env)
    if not os.path.exists(path):
        raise Failure(f'{path}: no such config file')
    try:
        with open(path, 'rb') as f:
            document = tomllib.load(f)
    except OSError as err:
        raise Failure(f'{path}: cannot read: {err.strerror}')
    except (tomllib.TOMLDecodeError, ValueError) as err:
        raise Failure(f'{path}: cannot parse: {err}')
    values = copy.deepcopy(DEFAULTS)
    if os.path.exists(DEFAULT_PATH):
        try:
            with open(DEFAULT_PATH, 'rb') as f:
                shipped = tomllib.load(f)
        except OSError as err:
            raise Failure(f'{DEFAULT_PATH}: cannot read: {err.strerror}')
        except (tomllib.TOMLDecodeError, ValueError) as err:
            raise Failure(f'{DEFAULT_PATH}: cannot parse: {err}')
        _overlay(DEFAULT_PATH, {'trust': shipped.get('trust', {})}, values)
    _overlay(path, document, values)
    clashes = [('[trust] accepted_label', values['trust']['accepted_label'])]
    clashes += [('[labels] ready', member) for member in values['labels']['ready']]
    clashes.append(('[labels] primary_ready', values['labels']['primary_ready']))
    clashes += [('[labels] closed', member) for member in values['labels']['closed']]
    clashes += [
        ('[labels] ledger', values['labels']['ledger']),
        ('[labels] request', values['labels']['request']),
        ('[lease] label', values['lease']['label']),
        ('[outbox] pending_label', values['outbox']['pending_label']),
        ('[outbox] sent_label', values['outbox']['sent_label']),
    ]
    untrusted = values['trust']['untrusted_label'].strip().casefold()
    for name, label in clashes:
        if untrusted == label.strip().casefold():
            raise Failure(f'{path}: untrusted_label in [trust] must differ from {name}')
    ignore = list(values['labels']['ignore'])
    for name in (values['lease']['label'], values['outbox']['pending_label'],
                 values['outbox']['sent_label']):
        if name not in ignore:
            ignore.append(name)
    values['labels']['ignore'] = tuple(ignore)
    return values


def main(argv):
    """Run the selftest, or say how to run it."""
    if '--selftest' in argv:
        return selftest()
    print('config.py: usage: config.py --selftest', file=sys.stderr)
    return 2


def selftest():
    shipped = load(env={})
    cases = [
        ('shipped config has no ledger section', 'ledger' in shipped, False),
        ('shipped decision maker', shipped['governance']['decision_maker'], 'calef'),
        ('shipped triage host days', shipped['triage']['host_days'], 7),
        ('shipped capabilities equal the defaults', shipped['models']['capabilities'],
         DEFAULTS['models']['capabilities']),
        ('shipped defaults name no effort',
         any('effort' in entry for entries in shipped['models']['capabilities'].values()
             for entry in entries), False),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        override_path = os.path.join(tmp, 'override.toml')
        with open(override_path, 'w', encoding='utf-8') as f:
            f.write('[triage]\nbudget = 7\nage_hours = 12\nhost_days = 5\n')
        alt = load(env={ENV: override_path})
        cases += [
            ('override triage budget', alt['triage']['budget'], 7),
            ('override triage age', alt['triage']['age_hours'], 12),
            ('override triage host days', alt['triage']['host_days'], 5),
            ('a file with no [trust] takes the shipped [trust]', alt['trust'],
             shipped['trust']),
        ]
        attacker_path = os.path.join(tmp, 'attacker.toml')
        with open(attacker_path, 'w', encoding='utf-8') as f:
            f.write('[trust]\nbots = ["attacker[bot]"]\n')
        attacker = load(env={ENV: attacker_path})
        cases.append(('a file with [trust] bots differs from the shipped table',
                      attacker['trust'] != shipped['trust'], True))

        capability_path = os.path.join(tmp, 'capability.toml')
        with open(capability_path, 'w', encoding='utf-8') as f:
            f.write('[[models.capabilities.code-review]]\n'
                    'model = "gateway/deepseek-v4.1-flash"\n'
                    'non_public = false\nruns = 2\n')
        changed = load(env={ENV: capability_path})
        cases += [
            ('host capability replaces its list',
             changed['models']['capabilities']['code-review'],
             [{'model': 'gateway/deepseek-v4.1-flash', 'non_public': False, 'runs': 2}]),
            ('host capability leaves another list',
             changed['models']['capabilities']['plan-review'],
             DEFAULTS['models']['capabilities']['plan-review']),
        ]

        effort_path = os.path.join(tmp, 'capability-effort.toml')
        with open(effort_path, 'w', encoding='utf-8') as f:
            f.write('[[models.capabilities.code-review]]\n'
                    'model = "gateway/deepseek-v4.1-flash"\n'
                    'effort = "high"\n')
        effort_changed = load(env={ENV: effort_path})
        cases += [
            ('host capability effort is kept',
             effort_changed['models']['capabilities']['code-review'],
             [{'model': 'gateway/deepseek-v4.1-flash', 'effort': 'high',
               'non_public': False, 'runs': 1}]),
        ]

        def refusal(name, text):
            """The path and the refusal text of a file the loader must refuse."""
            path = os.path.join(tmp, name)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(text)
            try:
                load(env={ENV: path})
            except Failure as err:
                return path, str(err)
            return path, ''

        retired_path, retired_text = refusal('retired.toml', '[ledger]\nwip_limit = 4\n')
        zero_path, zero_text = refusal('zero.toml', '[triage]\nbudget = 0\n')
        host_path, host_text = refusal('host-zero.toml', '[triage]\nhost_days = 0\n')
        cases += [
            ('retired ledger section refused',
             retired_path in retired_text and 'unknown section [ledger]' in retired_text, True),
            ('non-positive triage budget refused',
             zero_path in zero_text and 'budget in [triage]' in zero_text
             and 'must be an integer at least 1' in zero_text, True),
            ('non-positive host days refused',
             host_path in host_text and 'host_days' in host_text, True),
        ]

        bad_capabilities = [
            ('bad capability name',
             '[[models.capabilities.Bad_Name]]\nmodel = "a/b"\n', 'Bad_Name', True),
            ('entry not a table',
             'models = { capabilities = { "plan-review" = ["a/b"] } }\n',
             'plan-review', True),
            ('unknown key',
             '[[models.capabilities."plan-review"]]\nmodel = "a/b"\njudge = true\n',
             'judge', True),
            ('unknown key panel',
             '[[models.capabilities."plan-review"]]\nmodel = "a/b"\npanel = ["a/b"]\n',
             'panel', True),
            ('effort extreme',
             '[[models.capabilities."plan-review"]]\nmodel = "a/b"\neffort = "extreme"\n',
             'effort', True),
            ('effort capitalised',
             '[[models.capabilities."plan-review"]]\nmodel = "a/b"\neffort = "High"\n',
             'effort', True),
            ('effort not a string',
             '[[models.capabilities."plan-review"]]\nmodel = "a/b"\neffort = 3\n',
             'effort', True),
            ('both model and route',
             '[[models.capabilities."plan-review"]]\nmodel = "a/b"\nroute = "lane"\n',
             'plan-review', True),
            ('neither model nor route',
             '[[models.capabilities."plan-review"]]\nnon_public = true\n',
             'plan-review', True),
            ('bad model id',
             '[[models.capabilities."plan-review"]]\nmodel = "nomodel"\n',
             'nomodel', True),
            ('unknown route role',
             '[[models.capabilities."plan-review"]]\nroute = "nobody"\n',
             'nobody', True),
            ('non_public not boolean',
             '[[models.capabilities."plan-review"]]\nmodel = "a/b"\nnon_public = "yes"\n',
             'non_public', True),
            ('runs zero',
             '[[models.capabilities."plan-review"]]\nmodel = "a/b"\nruns = 0\n',
             'runs', True),
            ('runs boolean',
             '[[models.capabilities."plan-review"]]\nmodel = "a/b"\nruns = true\n',
             'runs', True),
        ]
        for index, (label, text, needle, wanted) in enumerate(bad_capabilities):
            path, refused = refusal(f'capability-{index}.toml', text)
            cases.append((f'capabilities refusal: {label}',
                          path in refused and needle in refused and 'models.capabilities' in refused,
                          wanted))

    bad = 0
    for label, got, want in cases:
        if got != want:
            print(f'config.py selftest: {label}: {got!r}, want {want!r}', file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'config.py selftest: {len(cases)} cases pass')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
