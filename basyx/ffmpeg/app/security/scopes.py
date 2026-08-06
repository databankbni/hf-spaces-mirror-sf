from __future__ import annotations

from collections.abc import Mapping, Sequence

ALL_SCOPES = frozenset(
    {
        "templates:read",
        "templates:run",
        "operations:read",
        "operations:execute",
        "jobs:read",
        "jobs:create",
        "jobs:cancel",
        "assets:read",
        "assets:write",
        "assets:delete",
        "mcp:read",
        "mcp:execute",
        "system:read",
        "social:accounts:read",
        "social:accounts:write",
        "social:posts:read",
        "social:posts:write",
        "social:posts:publish",
        "social:schedules:read",
        "social:schedules:write",
        "social:analytics:read",
        "admin",
    }
)

DEFAULT_ROLE_SCOPES: dict[str, frozenset[str]] = {
    "admin": frozenset({"admin"}),
    "developer": frozenset(
        {
            "templates:read",
            "templates:run",
            "operations:read",
            "operations:execute",
            "jobs:read",
            "jobs:create",
            "jobs:cancel",
            "assets:read",
            "assets:write",
            "mcp:read",
            "mcp:execute",
            "system:read",
            "social:accounts:read",
            "social:accounts:write",
            "social:posts:read",
            "social:posts:write",
            "social:posts:publish",
            "social:schedules:read",
            "social:schedules:write",
            "social:analytics:read",
        }
    ),
    "operator": frozenset(
        {
            "templates:read",
            "templates:run",
            "operations:read",
            "operations:execute",
            "jobs:read",
            "jobs:create",
            "jobs:cancel",
            "assets:read",
            "mcp:read",
            "mcp:execute",
            "system:read",
            "social:accounts:read",
            "social:accounts:write",
            "social:posts:read",
            "social:posts:write",
            "social:posts:publish",
            "social:schedules:read",
            "social:schedules:write",
            "social:analytics:read",
        }
    ),
    "viewer": frozenset(
        {
            "templates:read",
            "operations:read",
            "jobs:read",
            "assets:read",
            "mcp:read",
            "system:read",
            "social:accounts:read",
            "social:posts:read",
            "social:schedules:read",
            "social:analytics:read",
        }
    ),
}


def configured_roles(
    overrides: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, frozenset[str]]:
    roles = dict(DEFAULT_ROLE_SCOPES)
    for role, scopes in (overrides or {}).items():
        normalized_role = role.strip().lower()
        normalized_scopes = frozenset(scope.strip().lower() for scope in scopes)
        unknown = normalized_scopes - ALL_SCOPES
        if unknown:
            raise ValueError(f"Role '{normalized_role}' has unsupported scopes: {sorted(unknown)}")
        roles[normalized_role] = normalized_scopes
    return roles


def effective_scopes(
    role: str | None,
    explicit_scopes: Sequence[str],
    overrides: Mapping[str, Sequence[str]] | None = None,
) -> frozenset[str]:
    scopes = set(scope.strip().lower() for scope in explicit_scopes)
    if role:
        scopes.update(configured_roles(overrides).get(role.strip().lower(), ()))
    if "admin" in scopes:
        return ALL_SCOPES
    return frozenset(scopes)
