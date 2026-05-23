<!-- Managed by Qualexa/.github. Edit there, not here. Local changes will be overwritten on sync. -->

# Qualexa Backend Project

This repository is a backend service or data pipeline in the Qualexa healthcare platform. Code here processes PHI (protected health information) governed by HIPAA; treat inputs, outputs, logs, and fixtures accordingly.

## Coding style

- Keep implementations short and simple; prefer low cyclomatic complexity
- Only add comments where the code is not obvious
- Implement only what the task requires; no speculative generalization
- No emoji anywhere in code, comments, commit messages, or PR text

## Language and tooling

- Python: `python3` only; use `uv` for environments and dependency management (prefer over `venv`, `pip`, `poetry`, or `pipenv`); type hints on public functions; `ruff` and `black` for lint and format; `pytest` for tests
- TypeScript or Node: `pnpm` only (never `npm` or `yarn`); `vitest` or `jest` for tests
- Match the existing project layout; do not introduce new build tools or frameworks without discussion

## Data and validation

- Base all input validation on published standards (FHIR, X12, HL7, NPPES, etc.) rather than ad hoc rules
- Do not hard-code values that the database already provides as defaults; read from the source of truth
- Treat PHI as sensitive in every code path: never log it, never include it in errors sent to third parties, never commit it to source (including tests and fixtures)

## APIs

- Prefer OpenAPI-first design for HTTP endpoints; keep the spec and implementation in sync
- Use correct HTTP semantics: idempotent methods stay idempotent, status codes match the outcome
- Reject unknown fields on write; validate at the boundary

## Database

- Migrations are reviewed independently; do not bundle schema changes with unrelated work
- Never seed with real or realistic PHI
- Wrap multi-step writes in transactions

## Observability and security

- Emit structured logs; redact or omit PHI
- Never commit secrets; use the project's secret store
- Follow OWASP Top 10; validate and escape all external input

## External integrations

- Gate partner or vendor integrations behind environment configuration so non-production runs do not call real systems

## Testing

- Tests are required for new behavior and bug fixes
- Tests must validate behavior, not just that the code executes. A test that calls a function and only checks it did not throw is insufficient. Cover:
  - Known-good inputs: assert on the actual return value, side effects, and resulting state
  - Known-bad inputs: edge cases, boundary values, invalid data, and error paths — assert the specific exception type or error message, not just that something was raised
- Coverage meets the project standard; do not drop below baseline
- Prefer integration tests that hit real dependencies over broad mocks

## Git and GitHub

- Link every PR to its issue
- Use the shared PR template
- Commit messages: imperative mood, short subject, substantive body where needed
- Never include "Generated with Claude Code", "Co-Authored-By: Claude", or any promotional or feedback-request footer in commits, PR descriptions, or review comments
- Do not post comments, reviews, or replies on GitHub issues or PRs unless the user explicitly asks in the current turn

## Source of truth

Baseline coding standards, templates, and automation live in [Qualexa/.github](https://github.com/Qualexa/.github). This file is synced from there.
