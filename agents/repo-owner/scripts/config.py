#!/usr/bin/env python3
"""The adopter configuration of the repo-owner scripts.

`REPO_OWNER_CONFIG` names an explicit TOML file when set. Otherwise the shipped file
`agents/repo-owner/config.toml` is read. A missing file, an unreadable one, a TOML parse
error, an unknown section or key, a value of the wrong type, an empty or whitespace-only value
of a key whose emptiness is meaningless, and a `[models.routes]` key that is not a role the
launcher knows are refused with a Failure naming the path and the offending name. A found file
overlays `DEFAULTS` key by key.

The sections and keys are: `[lease]` (`repository`, `label`, `title`, `ttl_minutes`); `[outbox]`
(`repository`, `approver`, `pending_label`, `sent_label`); `[labels]` (`ready`, `primary_ready`,
`holds`, `closed`, `ignore`, `ledger`, `ledger_title`, `ledger_description`, `request`,
`request_description`, `ready_color`, `ready_description`); `[claim]` (`command`; empty when the
organization has no claim command); `[ledger]` (`wip_limit`, the default limit;
`wip_limit_by_repository`, a table mapping casefolded `<owner>/<repo>` to
that repository's limit); `[triage]`
(`budget`, the most untriaged issues one owner run acts on; `age_hours`, the age past which an
untriaged issue is stale for `triage.py stale`); `[governance]`
(`decision_maker`, a non-empty string, a GitHub login or an `org/team` slug); `[trust]`
(`organizations`, the organizations whose members are trusted; `bots`, the bot logins trusted as
authors; `accepted_label`, the label a human member applies to accept an outside issue;
`acceptance_not_before`, the UTC time after which an accepting label event can count, empty when
none counts; `untrusted_role`, the role untrusted events are routed to; `untrusted_label`, the
label written on an untrusted item; `label_writes_per_run`, the cap on `untrusted_label` writes in
one run; `pull_request_reads_per_run`, the cap on outside pull request reads in one run); and
`[models]` with `[models.routes]` mapping each role `ROLES` in `script/opencode_junior` names to a
model id and `[models.trailers.<model>]` carrying `name`, `address` and optionally `snapshot` (a
build string, taking precedence over the build read from the model id, or `none` for a router with
no single build).

`load(env=None)` returns the sections as nested dicts, with `decision_maker` at
`values['governance']['decision_maker']`. `ttl_minutes`, `budget` and `age_hours` are integers at
least 1, and so are `wip_limit` and each limit in `[ledger.wip_limit_by_repository]`, a table whose
keys are `<owner>/<repo>` and are casefolded; a value below 1 or of a non-integer type is refused,
and two keys that collide after casefolding are refused with a Failure naming the path and both
keys. `ready`, `holds`,
`closed` and `ignore` are tuples of strings.
The string keys in `NONEMPTY_KEYS`, and every member of a label tuple, must not be empty or
whitespace-only; `[claim] command` alone may be the empty string, the documented way to say the
organization has no claim command.
The loader adds the configured `[lease] label` and `[outbox] pending_label` and `sent_label`
to `[labels] ignore` when it builds the set, so renaming those labels keeps the tool's own
issues out of the work counts.

`wip_limit_for(settings, repo)` returns the repository's configured limit, its entry in
`[ledger.wip_limit_by_repository]` when that map names the repository after casefolding, or
`wip_limit` when the map does not. Repository names match case-insensitively: `wip_limit_for`
casefolds `repo` and the loader casefolds the map's keys.
A file's `[ledger.wip_limit_by_repository]` replaces the default map whole, and a file without that
table keeps the default map. `config.py --selftest` checks the loader against fixed configurations.
The names `wip_limit_by_repository` and `wip_limit_for` are provisional, minted 2026-12-21 (UTC) in
nifeos/agent_workflow#333.

Requires Python 3.11 or newer for `tomllib`.
"""

import ast
import copy
import datetime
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
        'holds': ('needs-architect', 'needs-bench', 'blocked'),
        'closed': ('wontfix', 'duplicate', 'invalid'),
        'ignore': ('repo-owners', 'outbound-pending', 'outbound-sent'),
        'ledger': 'repo-ledger',
        'ledger_title': 'Repo ledger',
        'ledger_description': 'The roadmap, dependencies and health of this repository.',
        'request': 'request',
        'request_description': 'A request from another repository of the project.',
        'ready_color': 'fbca04',
        'ready_description': 'Assessed, ordered and claimable unless a hold label says otherwise.',
    },
    'claim': {
        'command': 'script/claim',
    },
    'ledger': {
        'wip_limit': 4,
        'wip_limit_by_repository': {'nifeos/agent_workflow': 16},
    },
    'triage': {
        'budget': 10,
        'age_hours': 24,
    },
    'governance': {
        'decision_maker': 'calef',
    },
    'trust': {
        'organizations': ('nifeos', 'partsfoundry'),
        'bots': ('dependabot[bot]', 'github-actions[bot]', 'nife-smelter[bot]',
                 'partsfoundry-smelter[bot]'),
        'accepted_label': 'intake-accepted',
        'acceptance_not_before': '',
        'untrusted_role': 'intake',
        'untrusted_label': 'intake-untrusted',
        'label_writes_per_run': 30,
        'pull_request_reads_per_run': 20,
    },
    'models': {
        'routes': {
            'repo-owner': 'openrouter/deepseek/deepseek-v4.1-flash-1214',
            'senior-engineer': 'openrouter/deepseek/deepseek-v4.1-flash-1214',
            'lane': 'openrouter/deepseek/deepseek-v4.1-flash-1214',
            'pull-request-reviewer': 'openrouter/deepseek/deepseek-v4.1-flash-1214',
            'junior-engineer': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
            'research-gatherer': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
            'shepherd': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
            'technical-writer': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
            'organization-steward': 'openrouter/deepseek/deepseek-v4.1-flash-1017',
        },
        'trailers': {
            'openrouter/deepseek/deepseek-v4.1-flash-1214': {
                'name': 'DeepSeek V4.1 Flash',
                'address': 'noreply@deepseek.com',
            },
            'openrouter/deepseek/deepseek-v4.1-flash-1017': {
                'name': 'DeepSeek V4.1 Flash',
                'address': 'noreply@deepseek.com',
            },
        },
    },
}

SECTIONS = {
    'lease': ('repository', 'label', 'title', 'ttl_minutes'),
    'outbox': ('repository', 'approver', 'pending_label', 'sent_label'),
    'labels': (
        'ready', 'primary_ready', 'holds', 'closed', 'ignore', 'ledger', 'ledger_title',
        'ledger_description', 'request', 'request_description', 'ready_color',
        'ready_description',
    ),
    'claim': ('command',),
    'ledger': ('wip_limit', 'wip_limit_by_repository'),
    'triage': ('budget', 'age_hours'),
    'governance': ('decision_maker',),
    'trust': ('organizations', 'bots', 'accepted_label', 'acceptance_not_before',
              'untrusted_role', 'untrusted_label', 'label_writes_per_run',
              'pull_request_reads_per_run'),
}
LIST_KEYS = {
    ('labels', 'ready'), ('labels', 'holds'), ('labels', 'closed'), ('labels', 'ignore'),
    ('trust', 'organizations'), ('trust', 'bots'),
}
INT_KEYS = {
    ('lease', 'ttl_minutes'), ('ledger', 'wip_limit'), ('trust', 'label_writes_per_run'),
    ('trust', 'pull_request_reads_per_run'), ('triage', 'budget'), ('triage', 'age_hours'),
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
    if (section, key) == ('ledger', 'wip_limit_by_repository'):
        if not isinstance(value, dict):
            raise Failure(f'{path}: wip_limit_by_repository in [ledger] must be a table')
        limits = {}
        folded_names = {}
        for name, limit in value.items():
            if not isinstance(name, str) or not re.fullmatch(r'[^/\s]+/[^/\s]+', name):
                raise Failure(f'{path}: repository {name!r} in [ledger.wip_limit_by_repository] '
                              'must be <owner>/<repo>')
            folded = name.casefold()
            if folded in folded_names:
                raise Failure(
                    f'{path}: repository {name!r} in [ledger.wip_limit_by_repository] '
                    f'collides with {folded_names[folded]!r} after casefolding')
            if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
                raise Failure(f'{path}: limit for {name!r} in [ledger.wip_limit_by_repository] '
                              'must be an integer at least 1')
            folded_names[folded] = name
            limits[folded] = limit
        return limits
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


def _overlay_models(path, body, values):
    if not isinstance(body, dict):
        raise Failure(f'{path}: [models] must be a table')
    for key, value in body.items():
        if key not in ('routes', 'trailers'):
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


def wip_limit_for(settings, repo):
    """The WIP limit for one repository: its configured override, else the default.

    Repository names match case-insensitively: the map keys and `repo` are casefolded.
    """
    ledger = settings['ledger']
    return ledger['wip_limit_by_repository'].get(repo.casefold(), ledger['wip_limit'])


def main(argv):
    """Run the selftest, or say how to run it."""
    if '--selftest' in argv:
        return selftest()
    print('config.py: usage: config.py --selftest', file=sys.stderr)
    return 2


def selftest():
    shipped = load(env={})
    cases = [
        ('shipped default wip limit', shipped['ledger']['wip_limit'], 4),
        ('shipped agent_workflow limit',
         wip_limit_for(shipped, 'nifeos/agent_workflow'), 16),
        ('shipped other repository limit', wip_limit_for(shipped, 'nifeos/nife'), 4),
        ('shipped mixed-case repository lookup',
         wip_limit_for(shipped, 'NifeOS/agent_workflow'), 16),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        override_path = os.path.join(tmp, 'override.toml')
        with open(override_path, 'w', encoding='utf-8') as f:
            f.write('[ledger]\nwip_limit = 5\n[ledger.wip_limit_by_repository]\n"o/r" = 9\n')
        alt = load(env={ENV: override_path})
        cases += [
            ('override wip limit', alt['ledger']['wip_limit'], 5),
            ('per-repository limit read', wip_limit_for(alt, 'o/r'), 9),
            ('default applied to another repository', wip_limit_for(alt, 'o/other'), 5),
            ('map replaced whole', wip_limit_for(alt, 'nifeos/agent_workflow'), 5),
        ]

        mixed_path = os.path.join(tmp, 'mixed-key.toml')
        with open(mixed_path, 'w', encoding='utf-8') as f:
            f.write('[ledger]\nwip_limit = 5\n'
                    '[ledger.wip_limit_by_repository]\n"Meta/Repo" = 7\n')
        mixed = load(env={ENV: mixed_path})
        cases += [
            ('mixed-case map key lookup', wip_limit_for(mixed, 'meta/repo'), 7),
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

        map_path, map_text = refusal('non-table.toml',
                                     '[ledger]\nwip_limit_by_repository = 8\n')
        key_path, key_text = refusal('bad-key.toml',
                                     '[ledger.wip_limit_by_repository]\n"not-a-repo" = 8\n')
        zero_path, zero_text = refusal('zero.toml',
                                       '[ledger.wip_limit_by_repository]\n"o/r" = 0\n')
        bool_path, bool_text = refusal('bool.toml',
                                       '[ledger.wip_limit_by_repository]\n"o/r" = true\n')
        collide_path, collide_text = refusal(
            'case-collision.toml',
            '[ledger.wip_limit_by_repository]\n"o/r" = 8\n"O/R" = 9\n')
        cases += [
            ('non-table per-repository map refused',
             map_path in map_text
             and 'wip_limit_by_repository in [ledger] must be a table' in map_text, True),
            ('malformed repository key refused',
             key_path in key_text and "'not-a-repo'" in key_text
             and 'must be <owner>/<repo>' in key_text, True),
            ('non-positive limit refused',
             zero_path in zero_text and "'o/r'" in zero_text
             and 'must be an integer at least 1' in zero_text, True),
            ('boolean limit refused',
             bool_path in bool_text and "'o/r'" in bool_text
             and 'must be an integer at least 1' in bool_text, True),
            ('repository keys differing only in case refused',
             collide_path in collide_text and "'o/r'" in collide_text
             and "'O/R'" in collide_text
             and 'collides with' in collide_text
             and 'after casefolding' in collide_text, True),
        ]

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
