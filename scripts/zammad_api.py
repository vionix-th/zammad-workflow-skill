#!/usr/bin/env python3
"""Minimal Zammad API v1 CLI (stdlib-only).

Config rules (per user request):
- Read config from the current process environment first.
- If a local `zammad.env` file exists, load it and override existing `ZAMMAD_*` vars.
- No references to global system paths; only optional local file + environment.

Required vars:
  ZAMMAD_BASE_URL
  ZAMMAD_USER_API_TOKEN
  ZAMMAD_ADMIN_API_TOKEN
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request


_ZAMMAD_KEYS = {
    "ZAMMAD_BASE_URL",
    "ZAMMAD_USER_API_TOKEN",
    "ZAMMAD_ADMIN_API_TOKEN",
}


def _parse_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE lines; ignores blanks/comments. Supports optional leading 'export '."""
    out: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except (FileNotFoundError, PermissionError, OSError):
        return out

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k in _ZAMMAD_KEYS:
            out[k] = v
    return out


def _load_local_env() -> None:
    """If a local zammad.env exists, load and override current environment."""

    # Prefer CWD override, then "bundled" next to the script.
    candidates = [
        Path.cwd() / "zammad.env",
        Path(__file__).resolve().parent / "zammad.env",
    ]
    for p in candidates:
        if p.exists():
            for k, v in _parse_env_file(p).items():
                os.environ[k] = v
            break


def _env(name: str, required: bool = True) -> str:
    v = os.environ.get(name, "")
    if required and not v:
        raise SystemExit(f"Missing env var: {name}")
    return v


def _token(which: str) -> str:
    which = which.lower()
    if which == "user":
        return _env("ZAMMAD_USER_API_TOKEN")
    if which == "admin":
        return _env("ZAMMAD_ADMIN_API_TOKEN")
    raise SystemExit("--auth must be 'user' or 'admin'")


def _read_text_file(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except Exception as e:  # pragma: no cover - CLI error surface
        raise SystemExit(f"Unable to read file '{path}': {e}") from e


def _resolve_text_field(*, inline: str | None, file_path: str | None, from_stdin: bool, field_name: str) -> str:
    sources = int(inline is not None) + int(file_path is not None) + int(from_stdin)
    if sources == 0:
        raise SystemExit(f"Provide one of --{field_name}, --{field_name}-file, or --{field_name}-stdin")
    if sources > 1:
        raise SystemExit(f"Use exactly one of --{field_name}, --{field_name}-file, or --{field_name}-stdin")

    if inline is not None:
        return inline
    if file_path is not None:
        return _read_text_file(file_path)
    return sys.stdin.read()


def request_json(method: str, path: str, *, auth: str, data=None, params: dict | None = None):
    base = _env("ZAMMAD_BASE_URL").rstrip("/") + "/"
    token = _token(auth)

    path = path.lstrip("/")
    url = urllib.parse.urljoin(base, path)
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)

    headers = {
        "Authorization": f"Token token={token}",
        "Accept": "application/json",
    }

    body = None
    if method.upper() in {"POST", "PUT", "PATCH"}:
        headers["Content-Type"] = "application/json"
        if data is None:
            data = {}
        body = json.dumps(data).encode("utf-8")

    req = urllib.request.Request(url, data=body, headers=headers, method=method.upper())

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8") if hasattr(e, "read") else ""
        msg = {
            "error": "http_error",
            "status": e.code,
            "reason": getattr(e, "reason", ""),
            "body": raw,
            "url": url,
            "method": method.upper(),
        }
        return e.code, msg
    except Exception as e:
        return 0, {"error": "exception", "message": str(e), "url": url, "method": method.upper()}


def cmd_me(args):
    status, data = request_json("GET", "/api/v1/users/me", auth=args.auth)
    print(json.dumps({"status": status, "data": data}, indent=2, sort_keys=True))


def cmd_groups(args):
    status, data = request_json("GET", "/api/v1/groups", auth=args.auth)
    print(json.dumps({"status": status, "data": data}, indent=2, sort_keys=True))


def cmd_ticket_get(args):
    status, data = request_json("GET", f"/api/v1/tickets/{args.ticket_id}", auth=args.auth)
    print(json.dumps({"status": status, "data": data}, indent=2, sort_keys=True))


def cmd_ticket_search(args):
    params = {"query": args.query}
    if args.page is not None:
        params["page"] = args.page
    if args.per_page is not None:
        params["per_page"] = args.per_page
    if args.with_total_count:
        params["with_total_count"] = "true"
    if args.only_total_count:
        params["only_total_count"] = "true"
    if args.sort_by is not None:
        params["sort_by"] = args.sort_by
    if args.order_by is not None:
        params["order_by"] = args.order_by

    status, data = request_json(
        "GET",
        "/api/v1/tickets/search",
        auth=args.auth,
        params=params,
    )
    print(json.dumps({"status": status, "data": data}, indent=2, sort_keys=True))


def cmd_ticket_search_state(args):
    query = f"state.name:{args.state}"
    status, data = request_json(
        "GET",
        "/api/v1/tickets/search",
        auth=args.auth,
        params={"query": query},
    )
    print(json.dumps({"status": status, "data": data}, indent=2, sort_keys=True))


def cmd_ticket_create(args):
    body = _resolve_text_field(
        inline=args.body,
        file_path=args.body_file,
        from_stdin=args.body_stdin,
        field_name="body",
    )

    # Known-good pattern: use `customer` (email/login) rather than customer_id.
    payload = {
        "title": args.title,
        "group_id": args.group_id,
        "customer": args.customer_email,
        "article": {
            "subject": args.title,
            "body": body,
            "type": args.article_type,
            "internal": bool(args.internal),
        },
    }
    status, data = request_json("POST", "/api/v1/tickets", auth=args.auth, data=payload)
    print(json.dumps({"status": status, "data": data}, indent=2, sort_keys=True))


def cmd_ticket_comment(args):
    body = _resolve_text_field(
        inline=args.body,
        file_path=args.body_file,
        from_stdin=args.body_stdin,
        field_name="body",
    )

    payload = {
        "ticket_id": args.ticket_id,
        "subject": args.subject,
        "body": body,
        "type": args.article_type,
        "internal": bool(args.internal),
    }
    status, data = request_json("POST", "/api/v1/ticket_articles", auth=args.auth, data=payload)
    print(json.dumps({"status": status, "data": data}, indent=2, sort_keys=True))


def cmd_ticket_update(args):
    patch = {}
    if args.state_id is not None:
        patch["state_id"] = args.state_id
    if args.priority_id is not None:
        patch["priority_id"] = args.priority_id
    if args.owner_id is not None:
        patch["owner_id"] = args.owner_id
    if args.group_id is not None:
        patch["group_id"] = args.group_id
    if args.title is not None:
        patch["title"] = args.title

    if not patch:
        raise SystemExit("No fields specified to update")

    status, data = request_json("PUT", f"/api/v1/tickets/{args.ticket_id}", auth=args.auth, data=patch)
    print(json.dumps({"status": status, "data": data}, indent=2, sort_keys=True))


def build_parser():
    p = argparse.ArgumentParser(prog="zammad_api.py")
    p.add_argument("--auth", choices=["user", "admin"], default="user", help="Which token to use")

    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("me", help="Show authenticated user")
    sp.set_defaults(fn=cmd_me)

    sp = sub.add_parser("groups", help="List groups")
    sp.set_defaults(fn=cmd_groups)

    sp = sub.add_parser("ticket-get", help="Get a ticket")
    sp.add_argument("--ticket-id", type=int, required=True)
    sp.set_defaults(fn=cmd_ticket_get)

    sp = sub.add_parser("ticket-search", help="Search tickets")
    sp.add_argument("--query", required=True)
    sp.add_argument("--page", type=int, help="Result page number")
    sp.add_argument("--per-page", dest="per_page", type=int, help="Results per page")
    sp.add_argument("--with-total-count", action="store_true", help="Include total count in search response")
    sp.add_argument("--only-total-count", action="store_true", help="Return only total count")
    sp.add_argument("--sort-by", help="Sort field")
    sp.add_argument("--order-by", choices=["ASC", "DESC"], help="Sort direction")
    sp.set_defaults(fn=cmd_ticket_search)

    sp = sub.add_parser("ticket-search-state", help="Search tickets by state name")
    sp.add_argument("--state", required=True, choices=["new", "open", "pending reminder", "pending action", "closed"])
    sp.set_defaults(fn=cmd_ticket_search_state)

    sp = sub.add_parser("ticket-create", help="Create a ticket")
    sp.add_argument("--title", required=True)
    sp.add_argument("--group-id", type=int, required=True)
    sp.add_argument("--customer-email", required=True, help="Customer email/login")
    sp.add_argument("--body")
    sp.add_argument("--body-file", help="Read article body from file")
    sp.add_argument("--body-stdin", action="store_true", help="Read article body from stdin")
    sp.add_argument("--article-type", default="note", help="note|email|... (Zammad article type)")
    sp.add_argument("--internal", action="store_true")
    sp.set_defaults(fn=cmd_ticket_create)

    sp = sub.add_parser("ticket-comment", help="Add an article to a ticket")
    sp.add_argument("--ticket-id", type=int, required=True)
    sp.add_argument("--subject", required=True)
    sp.add_argument("--body")
    sp.add_argument("--body-file", help="Read article body from file")
    sp.add_argument("--body-stdin", action="store_true", help="Read article body from stdin")
    sp.add_argument("--article-type", default="note")
    sp.add_argument("--internal", action="store_true")
    sp.set_defaults(fn=cmd_ticket_comment)

    sp = sub.add_parser("ticket-update", help="Update a ticket")
    sp.add_argument("--ticket-id", type=int, required=True)
    sp.add_argument("--state-id", type=int)
    sp.add_argument("--priority-id", type=int)
    sp.add_argument("--owner-id", type=int)
    sp.add_argument("--group-id", type=int)
    sp.add_argument("--title")
    sp.set_defaults(fn=cmd_ticket_update)

    return p


def main(argv):
    _load_local_env()

    p = build_parser()
    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main(sys.argv[1:])
