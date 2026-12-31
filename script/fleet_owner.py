#!/usr/bin/env python3
"""Add the `**Fleet:**` field to a lane pull request's first line, and read its host.

    script/fleet_owner.py --selftest

The first line of a lane's pull request body names its fleet, the host whose orchestrator claimed
the lane, as

    **Lane:** `<branch>` · **Fleet:** `<host>` · **Owner:** `<owner>` since <UTC time>

`<host>` is the short host name lowercased, as in an owner string. `script/pull_request_body owner`
and the orchestrator pass add the field when they write a lane line that has none, and never change
one that is there; `script/pull_request_body fleet` is the one command that changes it. `local_fleet`
returns this host's name, `owner_host` the host in an owner string, `fleet_for` picks the host from
the old owner, the new owner or this host in that order, and `with_fleet` adds the field to a body's
first line. `field_fleet` reads the field from the first line, lowercased, or None; `fleet_of` picks
the field, the owner's host on that line, a given local fleet or this host in that order; and
`set_fleet` changes only the Fleet part of a lane line.

`--selftest` prints `fleet_owner selftest: <n> cases pass`, or one line per failure on stderr and
exit 1. Any other argument list prints this usage and exits 2.

BUGS. nife's `script/claim` writes the owner line without the field, so it appears at the first
owner edit through `script/pull_request_body owner` or the pass. `pull_request_body write` does not
refuse a body that drops the field. `script/pull_request_body fleet`, `script/orchestrator start`
(through `script/orchestrator_start.py`), `script/orchestrator handover`, `script/orchestrator_pass.py`,
`script/stale_lanes` and `script/review_wait` read the field.

The names `**Fleet:**`, `fleet_owner.py`, `local_fleet`, `owner_host`, `fleet_for` and `with_fleet`
are provisional, minted 2026-12-29 (UTC) by lane/802-fleet-ownership. The names `FLEET`,
`FLEET_PART`, `OWNER_PART`, `field_fleet`, `fleet_of` and `set_fleet` are provisional, minted
2026-12-29 (UTC) by lane/918-handover.
"""

import re
import socket
import sys

OWNER_HOST = re.compile(r'[\w.-]+@([\w.-]+)/\S+')
FLEET = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_-]*')
FLEET_PART = re.compile(r'\*\*Fleet:\*\*[ \t]*`([A-Za-z0-9_][A-Za-z0-9_-]*)`')
OWNER_PART = re.compile(r'\*\*Owner:\*\*[ \t]*`?([^`\s]+)`?')


def local_fleet():
    """This host's short name, lowercased."""
    return socket.gethostname().split('.')[0].lower()


def owner_host(owner):
    """The host part of an owner string, cut at its first `.` and lowercased, or None."""
    if not isinstance(owner, str):
        return None
    matched = OWNER_HOST.fullmatch(owner)
    return matched.group(1).split('.')[0].lower() if matched else None


def fleet_for(old, new):
    """The fleet of a lane owned by `old` and now `new`: the old host, the new host, or this one."""
    return owner_host(old) or owner_host(new) or local_fleet()


def with_fleet(body, fleet):
    """`body` with `**Fleet:** `<fleet>`` added to its first line, if that line lacks the field."""
    line, newline, rest = body.partition('\n')
    if not line.startswith('**Lane:**') or '**Fleet:**' in line:
        return body
    if '**Owner:**' in line:
        line = line.replace('**Owner:**', f'**Fleet:** `{fleet}` · **Owner:**', 1)
    else:
        end = '\r' if line.endswith('\r') else ''
        line = f'{line.removesuffix(end)} · **Fleet:** `{fleet}`{end}'
    return line + newline + rest


def field_fleet(body):
    """The fleet the first line of `body` names in its Fleet field, lowercased, or None."""
    matched = FLEET_PART.search(body.split('\n', 1)[0])
    return matched.group(1).lower() if matched else None


def fleet_of(body, local=None):
    """The fleet of a lane body: its field, its owner's host, `local` or this host."""
    fleet = field_fleet(body)
    if fleet is not None:
        return fleet
    matched = OWNER_PART.search(body.split('\n', 1)[0])
    if matched:
        host = owner_host(matched.group(1))
        if host:
            return host
    return local_fleet() if local is None else local


def set_fleet(body, fleet):
    """`body` with the Fleet part of its first line set to `fleet`, if it can be changed."""
    line, newline, rest = body.partition('\n')
    if not line.startswith('**Lane:**'):
        return body
    matched = FLEET_PART.search(line)
    if matched:
        line = line[:matched.start()] + f'**Fleet:** `{fleet}`' + line[matched.end():]
        return line + newline + rest
    if '**Fleet:**' in line:
        return body
    return with_fleet(body, fleet)


def selftest():
    """Exercise the field functions; 0 when every case holds."""
    checks = []

    def check(label, got, want):
        checks.append((label, got, want))

    check('owner_host: an owner string', owner_host('opencode@host/agent'), 'host')
    check('owner_host: a dotted upper-case host', owner_host('claude-code@Host.Example/abc'),
          'host')
    check('owner_host: none', owner_host('none'), None)
    check('owner_host: None', owner_host(None), None)
    check('fleet_for: the old owner', fleet_for('opencode@old.example/a', 'none'), 'old')
    check('fleet_for: the old owner before the new',
          fleet_for('opencode@old/a', 'claude-code@new/b'), 'old')
    check('fleet_for: the new owner', fleet_for('none', 'claude-code@New.Example/b'), 'new')
    check('fleet_for: this host', fleet_for('none', None), local_fleet())
    check('with_fleet: before the owner',
          with_fleet('**Lane:** `lane/x` · **Owner:** `opencode@h/x` since T\nRest', 'h'),
          '**Lane:** `lane/x` · **Fleet:** `h` · **Owner:** `opencode@h/x` since T\nRest')
    check('with_fleet: appended without CR',
          with_fleet('**Lane:** `lane/x`\nRest', 'h'),
          '**Lane:** `lane/x` · **Fleet:** `h`\nRest')
    check('with_fleet: appended with CR',
          with_fleet('**Lane:** `lane/x`\r\nRest', 'h'),
          '**Lane:** `lane/x` · **Fleet:** `h`\r\nRest')
    check('with_fleet: an existing field',
          with_fleet('**Lane:** `lane/x` · **Fleet:** `elsewhere` · **Owner:** `none` since T\n',
                     'h'),
          '**Lane:** `lane/x` · **Fleet:** `elsewhere` · **Owner:** `none` since T\n')
    check('with_fleet: no lane line',
          with_fleet('Text.\n**Lane:** `lane/x` · **Owner:** `none` since T\n', 'h'),
          'Text.\n**Lane:** `lane/x` · **Owner:** `none` since T\n')
    check('with_fleet: an owner on a later line',
          with_fleet('**Lane:** `lane/x`\n\n**Owner:** `opencode@h/x` since T\n', 'h'),
          '**Lane:** `lane/x` · **Fleet:** `h`\n\n**Owner:** `opencode@h/x` since T\n')
    check('field_fleet: a readable field',
          field_fleet('**Lane:** `lane/x` · **Fleet:** `Host` · **Owner:** `none` since T\nOne.'),
          'host')
    check('field_fleet: no field',
          field_fleet('**Lane:** `lane/x` · **Owner:** `none` since T\nOne.'), None)
    check('field_fleet: a field on a later line',
          field_fleet('**Lane:** `lane/x`\n**Fleet:** `host`\n'), None)
    check('field_fleet: an unreadable field',
          field_fleet('**Lane:** `lane/x` · **Fleet:** `h.example`\n'), None)
    check('fleet_of: the field before the owner',
          fleet_of('**Lane:** `lane/x` · **Fleet:** `far` · **Owner:** `opencode@host/x` since T\n',
                   'loc'),
          'far')
    check('fleet_of: the owner host',
          fleet_of('**Lane:** `lane/x` · **Owner:** `opencode@host/x` since T\n'), 'host')
    check('fleet_of: a dotted upper-case owner host',
          fleet_of('**Lane:** `lane/x` · **Owner:** `claude-code@Host.Example/x` since T\n'),
          'host')
    check('fleet_of: owner none uses the given local fleet',
          fleet_of('**Lane:** `lane/x` · **Owner:** `none` since T\n', 'loc'), 'loc')
    check('fleet_of: owner none uses this host',
          fleet_of('**Lane:** `lane/x` · **Owner:** `none` since T\n'), local_fleet())
    check('fleet_of: an owner on a later line is not read',
          fleet_of('**Lane:** `lane/x`\n**Owner:** `opencode@h/x` since T\n', 'loc'), 'loc')
    check('fleet_of: neither uses the given local fleet',
          fleet_of('**Lane:** `lane/x`\n', 'loc'), 'loc')
    check('fleet_of: neither uses this host',
          fleet_of('**Lane:** `lane/x`\n'), local_fleet())
    check('set_fleet: replaces only the Fleet part',
          set_fleet('**Lane:** `lane/x` · **Fleet:** `old` · **Owner:** `opencode@h/x` since T\n'
                    'Rest\n', 'new'),
          '**Lane:** `lane/x` · **Fleet:** `new` · **Owner:** `opencode@h/x` since T\nRest\n')
    check('set_fleet: adds the field before the owner',
          set_fleet('**Lane:** `lane/x` · **Owner:** `opencode@h/x` since T\n', 'new'),
          '**Lane:** `lane/x` · **Fleet:** `new` · **Owner:** `opencode@h/x` since T\n')
    check('set_fleet: keeps CRLF',
          set_fleet('**Lane:** `lane/x` · **Fleet:** `old`\r\nRest\r\n', 'new'),
          '**Lane:** `lane/x` · **Fleet:** `new`\r\nRest\r\n')
    check('set_fleet: adds the field with CRLF',
          set_fleet('**Lane:** `lane/x`\r\nRest\r\n', 'new'),
          '**Lane:** `lane/x` · **Fleet:** `new`\r\nRest\r\n')
    check('set_fleet: an unreadable Fleet part stays',
          set_fleet('**Lane:** `lane/x` · **Fleet:** `h.example`\n', 'new'),
          '**Lane:** `lane/x` · **Fleet:** `h.example`\n')
    check('set_fleet: a line that is no lane line stays',
          set_fleet('Text · **Fleet:** `old`\n', 'new'), 'Text · **Fleet:** `old`\n')
    check('set_fleet: no Lane line stays',
          set_fleet('Text.\n**Lane:** `lane/x` · **Fleet:** `old`\n', 'new'),
          'Text.\n**Lane:** `lane/x` · **Fleet:** `old`\n')

    bad = 0
    for label, got, want in checks:
        if got != want:
            print(f'fleet_owner selftest: {label}: got {got!r}, want {want!r}',
                  file=sys.stderr)
            bad += 1
    if bad:
        return 1
    print(f'fleet_owner selftest: {len(checks)} cases pass')
    return 0


def main(argv):
    if argv[1:] == ['--selftest']:
        return selftest()
    print(__doc__.split('\n\n')[1], file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
