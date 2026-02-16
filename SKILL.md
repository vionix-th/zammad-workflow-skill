---
name: zammad-workflow
description: >-
  Operate Zammad (https://unio72.vionix.cloud) via API v1 for the private condominium issue tracker: create/search/update tickets, add articles/notes, triage queues, and (when explicitly approved) perform admin operations. Use when the user asks to handle Zammad tickets, notifications, or administrative tasks.
---

# Zammad Workflow

## Guard rails

- Follow workspace policy: `ZAMMAD.md` (privacy/safety; condo-only; no secrets).
- Do not hardcode or store tokens in the repo/workspace.

## Required configuration

`scripts/zammad_api.py` loads configuration in this order:

1) **Process environment** (`ZAMMAD_*`)
2) If a local **`zammad.env`** file exists, it is loaded and **overrides** the existing `ZAMMAD_*` vars.

Where `zammad.env` is searched:
- `./zammad.env` (current working directory)
- `zammad.env` next to `zammad_api.py`

Expected keys:

- `ZAMMAD_BASE_URL`
- `ZAMMAD_USER_API_TOKEN`
- `ZAMMAD_ADMIN_API_TOKEN`

Token rule:
- Default to **user** token.
- Use **admin** token only for admin-only work and confirm with **the user** first.

## Preferred tooling

Use the bundled script for deterministic API calls:

- `scripts/zammad_api.py`

Examples:

```bash
./scripts/zammad_api.py me
./scripts/zammad_api.py groups

./scripts/zammad_api.py ticket-create \
  --title "TEST" \
  --group-id 1 \
  --customer-email "user@example.com" \
  --body "Test ticket created via API" \
  --internal

./scripts/zammad_api.py ticket-comment \
  --ticket-id 123 \
  --subject "Update" \
  --body-file ./note.md
```

Output is JSON `{status, data}`.

## Shell and quoting safety

- Use `scripts/zammad_api.py` directly; avoid nested wrappers like `bash -lc "zsh -lc ..."`.
- For multiline or quote-heavy text, use `--body-file <path>` or `--body-stdin` instead of inline `--body`.
- Use exactly one body source per command: `--body`, `--body-file`, or `--body-stdin`.
- Keep command shape stable across runs to reduce escalation/approval churn.

## API documentation (reference)

- Zammad API intro/auth/content-type: https://docs.zammad.org/en/latest/api/intro.html
- Ticket endpoints: https://docs.zammad.org/en/latest/api/ticket/index.html

## API notes (practical)

Minimal things that matter when you go beyond `zammad_api.py`:

- **Auth:** use access tokens via header `Authorization: Token token=<token>`
- **JSON writes:** for POST/PUT/PATCH, send `Content-Type: application/json`
- **Ticket create:** `POST /api/v1/tickets`
  - Practical gotcha observed on this instance: using `customer_id` triggered a server-side 500.
    Using `customer` (email/login) worked reliably.
- **Add internal note/article:** `POST /api/v1/ticket_articles` with `ticket_id`
- **Search:** `GET /api/v1/tickets/search?query=...`
- If you need richer objects, check the docs for `?expand=true`.
