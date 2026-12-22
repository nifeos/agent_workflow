"""Load and check the role permission table.

    import role_permissions
    roles = role_permissions.load()

`script/role_permissions.toml` holds one row per agent definition: the GitHub App permissions its
token carries (nifeos/agent_workflow#158). The `github-reads` row is the exception: it belongs to a
program, `script/gh_reads.py`, not to an agent. Keys and values are App permission names and levels,
`read` or `write`; `metadata: read` is implied for every token and never written.

`validate` returns one problem string per fault, empty when the table is clean. `load` raises
`ValueError` carrying every problem when it is not. The faults are: a permission outside `KNOWN`; a
level other than `read` or `write`; `metadata` written; a permission in `FORBIDDEN`; `workflows`
written in `permissions`, since it comes only through `workflows_on_request`; `token = false` with
a permission or with `workflows_on_request`; `workflows_on_request` or `token` that is not a
boolean; a `definition` that is not a non-empty string; an `app` that is not a string in `APPS`;
an `app` on a row with `token = false`; a row key other than `permissions`,
`workflows_on_request`, `token`, `definition` and `app`; a role with no `agents/<role>.md` and no
`definition`; and an `agents/<name>.md` other than `agents/README.md` with no row. A `definition`
on a role whose file exists is not a fault, so #160 can land in either order.

`FORBIDDEN` lives in code and not in the table so that a row cannot relax it: administration,
deployments, environments, secrets, variables and repository hooks are reachable only through the
operations workflows (part 4), except `deployments`, which only the job of
`.github/workflows/stable.yml` holds.

BUGS. `KNOWN` covers the app permissions this table uses and the obvious neighbours, not every
permission GitHub mints; a newly documented permission is added here or refused as unknown, which
is the safe direction. `load` reads the table beside this file and the `agents/` above it, so a
caller that keeps a table elsewhere calls `validate` itself. The names are provisional
(nifeos/record:design/naming.md).
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field

KNOWN = frozenset({
    "actions", "administration", "checks", "contents", "deployments", "environments", "issues",
    "metadata", "packages", "pages", "pull_requests", "repository_hooks", "repository_projects",
    "secret_scanning_alerts", "secrets", "security_events", "statuses", "variables",
    "vulnerability_alerts", "workflows",
})

FORBIDDEN = frozenset({
    "administration", "deployments", "environments", "secrets", "variables", "repository_hooks",
})

ACTIONS_KEYS = {
    "actions": "actions",
    "checks": "checks",
    "contents": "contents",
    "issues": "issues",
    "pull_requests": "pull-requests",
    "statuses": "statuses",
}

ROW_KEYS = frozenset({"permissions", "workflows_on_request", "token", "definition", "app"})
LEVELS = ("read", "write")
APPS = ("agents", "reviewer")


@dataclass(frozen=True)
class Role:
    """One row: its name, permissions, definition and the two switches."""

    name: str
    permissions: dict = field(default_factory=dict)
    definition: str | None = None
    workflows_on_request: bool = False
    token: bool = True
    app: str | None = None


def validate(document, agents_dir):
    """One problem string per fault in `document`, each naming the role and the key."""
    problems = []
    rows = document.get("roles")
    if not isinstance(rows, dict):
        return ["roles: the table has no roles"]
    for name, row in rows.items():
        prefix = f"role {name!r}"
        if not isinstance(row, dict):
            problems.append(f"{prefix}: row: not a table")
            continue
        for key in row:
            if key not in ROW_KEYS:
                problems.append(f"{prefix}: {key}: a row holds only "
                                f"{', '.join(sorted(ROW_KEYS))}")
        permissions = row.get("permissions", {})
        if not isinstance(permissions, dict):
            problems.append(f"{prefix}: permissions: not a table")
            permissions = {}
        for permission, level in permissions.items():
            if permission == "metadata":
                problems.append(f"{prefix}: {permission}: metadata read is implied and never "
                                f"written")
            elif permission == "workflows":
                problems.append(f"{prefix}: {permission}: workflows comes only through "
                                f"workflows_on_request")
            elif permission not in KNOWN:
                problems.append(f"{prefix}: {permission}: unknown permission")
            if permission in FORBIDDEN:
                problems.append(f"{prefix}: {permission}: forbidden; no role holds it at any "
                                f"level")
            if level not in LEVELS:
                problems.append(f"{prefix}: {permission}: level {level!r} is not read or write")
        if row.get("token", True) is False:
            if permissions:
                problems.append(f"{prefix}: permissions: token = false holds no permission")
            if row.get("workflows_on_request"):
                problems.append(f"{prefix}: workflows_on_request: token = false cannot request "
                                f"workflows")
        if "workflows_on_request" in row and not isinstance(row["workflows_on_request"], bool):
            problems.append(f"{prefix}: workflows_on_request: not a boolean")
        if "token" in row and not isinstance(row["token"], bool):
            problems.append(f"{prefix}: token: not a boolean")
        if "definition" in row and not (isinstance(row["definition"], str)
                                        and row["definition"]):
            problems.append(f"{prefix}: definition: not a non-empty string")
        if "app" in row:
            app = row["app"]
            if not isinstance(app, str) or app not in APPS:
                problems.append(f"{prefix}: app: {app!r} is not "
                                f"{' or '.join(APPS)}")
            if row.get("token", True) is False:
                problems.append(f"{prefix}: app: token = false holds no App")
    agent_names = set()
    if os.path.isdir(agents_dir):
        agent_names = {entry[:-3] for entry in os.listdir(agents_dir)
                       if entry.endswith(".md") and entry != "README.md"}
    for name, row in rows.items():
        if not isinstance(row, dict):
            continue
        if name not in agent_names and not row.get("definition"):
            problems.append(f"role {name!r}: definition: no agents/{name}.md and no definition")
    for name in sorted(agent_names - set(rows)):
        problems.append(f"role {name!r}: row: agents/{name}.md has no row in the table")
    return problems


def load(path=None):
    """The table as `dict[str, Role]`, or raise `ValueError` with every problem."""
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "role_permissions.toml")
    with open(path, "rb") as handle:
        document = tomllib.load(handle)
    agents_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(path))), "agents")
    problems = validate(document, agents_dir)
    if problems:
        raise ValueError("\n".join(problems))
    roles = {}
    for name, row in document["roles"].items():
        token = row.get("token", True)
        roles[name] = Role(
            name=name,
            permissions=dict(row.get("permissions", {})),
            definition=row.get("definition"),
            workflows_on_request=row.get("workflows_on_request", False),
            token=token,
            app=row.get("app", "agents") if token else None,
        )
    return roles