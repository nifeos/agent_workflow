#!/usr/bin/env python3
"""Add the `**Fleet:**` field to a lane pull request's first line, and read its host.

    script/fleet_owner.py --selftest

The first line of a lane's pull request body names its fleet, the host whose orchestrator claimed
the lane, as

    **Lane:** `<branch>` · **Fleet:** `<host>` · **Owner:** `<owner>` since <UTC time>

`<host>` is the short host name lowercased, as in an owner string. `script/pull_request_body owner`
and the orchestrator pass add the field when they write a lane line that has none, and never change
one that is there. `local_fleet` returns this host's name, `owner_host` the host in an owner string,
`fleet_for` picks the host from the old owner, the new owner or this host in that order, and
`with_fleet` adds the field to a body's first line.

`--selftest` prints `fleet_owner selftest: <n> cases pass`, or one line per failure on stderr and
exit 1. Any other argument list prints this usage and exits 2.

BUGS. nife's `script/claim` writes the owner line without the field, so it appears at the first
owner edit through `script/pull_request_body owner` or the pass. `pull_request_body write` does not
refuse a body that drops the field. Nothing reads the field yet (#918 to #921).

The names `**Fleet:**`, `fleet_owner.py`, `local_fleet`, `owner_host`, `fleet_for` and `with_fleet`
are provisional, minted 2026-12-29 (UTC) by lane/802-fleet-ownership.
"""

import re
import socket
import sys

OWNER_HOST = re.compile(r'[\w.-]+@([\w.-]+)/\S+')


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


def selftest():
    """Exercise `owner_host`, `fleet_for` and `with_fleet`; 0 when every case holds."""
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
