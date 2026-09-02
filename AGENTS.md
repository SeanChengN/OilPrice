# OilPrice AI Collaboration Entry

This repository contains the `oilprice` Home Assistant custom integration. The parent [AGENTS.md](../AGENTS.md) supplies the shared ecosystem and Hindsight rules.

## Hindsight Memory

This repository inherits the shared Hindsight bank `home-assistant-ecosystem` and memory boundary from the parent file. Use Hindsight as historical context for architecture, cross-file behavior, and recurring problems, then verify current source and documentation when memory conflicts. Do not add a repository-local Hindsight configuration or separate bank, and never retain credentials, tokens, raw `auth.json`, Home Assistant storage data, or private endpoints in memory.

## Analysis Tools

- For unfamiliar, cross-file, or call-chain questions, run `codegraph status .` first. Use `codegraph sync .` for an existing stale index, `codegraph index .` when the index is missing or must be rebuilt, and `codegraph explore "<query>"` or the focused callers/callees commands for the analysis.
- For noisy read-only commands, prefer the RTK wrapper, such as `rtk git status --short --branch` or `rtk rg <pattern>`. Use native tools for exact searches, configuration, logs, diffs, and all mutations.
- If either tool is unavailable or its result is stale, report that fact and verify the conclusion with native tools; do not treat the presence of `.codegraph/` alone as proof of a current index.

## Project Rules

- Preserve compatibility with existing YAML and config-entry installations, existing entity names, update cadence, region selection, and dashboard attributes unless a migration is deliberately designed.
- Treat the upstream fuel-price website as an external, failure-prone dependency. Keep parsing failures bounded and avoid breaking Home Assistant setup or update cycles when upstream content changes.
- Keep `manifest.json`, `hacs.json`, configuration flow behavior, and `readme.md` aligned with user-visible changes.

## Validation

This repository currently has no automated test suite. For relevant changes, run `python -m compileall -q custom_components`, parse `manifest.json` and `hacs.json` as JSON, and run `git diff --check`. Add focused tests when changing parsing or configuration behavior where practical.
