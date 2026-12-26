# Security

## CommandParser — regex safety

`CommandParserRegex.escape()` (`bot/domain/parsers/command_parser_regex.py`) escapes ASCII regex metacharacters before replacing non-ASCII chars with `.`:

```python
escaped = cls.METACHARS.sub(r'\\\g<0>', text)
return cls.NON_ASCII.sub('.', escaped)
```

This means command `name`, `aliases`, `flags`, and `options[].values` are safe to use even if they contain chars like `+`, `|`, `(`, etc. Non-ASCII chars still intentionally become `.` (matches the unaccented equivalent).

## args_pattern — avoid ReDoS

Never use nested quantifiers inside repeating groups (e.g. `(?:@\d+\s*)*`). The outer `\s*` injected by `CommandParserRegex.build()` creates overlap and causes catastrophic backtracking.

**Safe pattern** — separate the whitespace outside the repeating unit:

```python
# Bad — nested quantifiers cause ReDoS
args_pattern = r'^(?:@\d+\s*)*$'

# Good — no nested overlap
args_pattern = r'^(?:@\d+(?:\s+@\d+)*)?$'
```

The outer `?` handles the optional/empty case. `\s+` between mentions eliminates ambiguity with the surrounding `\s*` injected by the parser.

## Dependency cooldown — supply-chain

New releases are held out of resolution for 7 days, giving a compromised release a review window.

- **bun**: `gateway/bunfig.toml` and `web/bunfig.toml` → `[install] minimumReleaseAge = 604800` (native, at resolve; `minimumReleaseAgeExcludes` to exempt).
- **uv**: `pyproject.toml` → `[tool.uv] exclude-newer = "7 days"` (native, at resolve; `exclude-newer-package` to exempt). Same rule for every package, LangChain/LangGraph/LangSmith included. The `security-py` CI job runs `uv lock --check`, which fails when the lock was resolved with another window (e.g. a `--exclude-newer` override).

## orjson is replaced by meteorjson

`orjson` up to 3.13.0 has unfixed CVEs (out-of-bounds writes in `dumps`, swapped keys in `loads`) and no patched release. discord.py parses every gateway event with it when it is installed, and the Redis checkpointer needs it. `[tool.uv] exclude-dependencies` keeps it out, and `meteorjson[orjson]`, the Trail of Bits fork, answers `import orjson` through an import hook. The fork is maintained until 2027-05-31. Before then, go back to a fixed `orjson` or drop the packages that need it.

## Aikido — access

Findings come through the official plugin (`aikido@claude-plugins-official`, MCP `@aikidosec/mcp`), not the REST API. Token lives in `.env` as `AIKIDO_MCP_TOKEN`; the MCP reads `AIKIDO_API_KEY` (precedence over browser login). Headless launch: `AIKIDO_API_KEY="$(grep '^AIKIDO_MCP_TOKEN=' .env | cut -d= -f2-)" claude`. MCP attaches at session start — restart after installing.

- **Feed is paid**: free-tier MCP/REST return `400 - only available for paying customers`; read it via the logged-in browser dashboard (`/api/issues/listGroupedIssues`).
- **Local scan is free**: `aikido_full_scan` (SAST + secrets only — no SCA/feed).
- The token is MCP-only and rejected by the REST API; keep it in `.env`, never print it.

## Sonar S2245 — `random` is not a vulnerability here

SonarCloud flags `random.choice`, `random.randint` and `random.shuffle` with `python:S2245`
("pseudorandom generator"). In `bot/domain` random output is the product (jokes, games,
draws), so `sonar-project.properties` ignores the rule there. Keep `random` with
`# noqa: S311` (the ruff equivalent) and do not switch to `secrets` just to quiet Sonar.

The rule stays active everywhere else, such as `bot/infrastructure` and `bot/adapters`.
Bandit skips `B311` project-wide, so Sonar is the only guard there. Treat a hit outside
`bot/domain` as a real finding and use `secrets` for tokens, ids and secrets.

