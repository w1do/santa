import re

ALL_SCOPES = frozenset({"content.read", "content.write", "payments.write", "backup.manage", "admin", "auth"})
SCOPE_ALIASES = {
    "read": "content.read",
    "write": "content.write",
    "payments": "payments.write",
}
TOOL_SCOPES: dict[str, str | None] = {
    "capabilities": None,
    "audit_list": "admin",
    "auth_register": "auth",
    "auth_login": "auth",
    "auth_logout": "auth",
    "me_show": "auth",
    "me_donations": "auth",
    "me_gifts_received": "auth",
    "donations_create": "payments.write",
    "stats_show": "content.read",
    "atmosphere_levels": "content.read",
    "feed_list": "content.read",
    "gifts_show": "content.read",
    "leaderboard_show": "content.read",
    "payouts_list": "admin",
    "realtime_status": "content.read",
    "admin_users_list": "admin",
    "admin_user_block": "admin",
    "admin_user_unblock": "admin",
    "admin_donations_list": "admin",
    "admin_config_show": "admin",
    "admin_config_update": "admin",
    "admin_results_freeze": "admin",
    "admin_draw": "admin",
    "backup_create": "backup.manage",
    "backup_list": "backup.manage",
    "backup_restore": "backup.manage",
}
MIN_TOKEN_LENGTH = 16


def normalize_scopes(values: list[str] | tuple[str, ...] | set[str] | frozenset[str]) -> frozenset[str]:
    scopes: set[str] = set()
    for raw in values:
        value = raw.strip().lower()
        if not value:
            continue
        value = SCOPE_ALIASES.get(value, value)
        if value not in ALL_SCOPES:
            raise ValueError(f"неизвестный scope: {raw}")
        if value == "admin":
            return ALL_SCOPES
        scopes.add(value)
    return frozenset(scopes)


def parse_token_entries(values: list[str]) -> dict[str, frozenset[str]]:
    tokens: dict[str, frozenset[str]] = {}
    for raw in values:
        for group in re.split(r"[;\n]+", raw):
            group = group.strip()
            if not group:
                continue
            current_token: str | None = None
            current_scopes: list[str] = []
            for item in re.split(r"[,\s]+", group):
                item = item.strip()
                if not item:
                    continue
                if ":" in item:
                    if current_token is not None:
                        _store_token(tokens, current_token, current_scopes)
                    token, scope_part = item.split(":", 1)
                    current_token = token.strip()
                    current_scopes = []
                    if not current_token:
                        raise ValueError("пустой токен в SANTA_MCP_TOKENS")
                    if scope_part.strip():
                        current_scopes.append(scope_part.strip())
                else:
                    if current_token is None:
                        raise ValueError("SANTA_MCP_TOKENS: нужен формат токен:scope[,..]")
                    current_scopes.append(item)
            if current_token is not None:
                _store_token(tokens, current_token, current_scopes)
    return tokens


def _store_token(tokens: dict[str, frozenset[str]], token: str, scopes: list[str]) -> None:
    if len(token) < MIN_TOKEN_LENGTH:
        raise ValueError(f"SANTA_MCP_TOKENS: токен короче {MIN_TOKEN_LENGTH} символов")
    if not scopes:
        raise ValueError("SANTA_MCP_TOKENS: у токена не указан scope")
    normalized = normalize_scopes(scopes)
    existing = tokens.get(token)
    tokens[token] = normalized if existing is None else existing | normalized


def scope_allows(tool: str, scopes: frozenset[str] | None) -> bool:
    if scopes is None:
        return True
    required = TOOL_SCOPES.get(tool)
    if required is None:
        return tool == "capabilities"
    return required in scopes
