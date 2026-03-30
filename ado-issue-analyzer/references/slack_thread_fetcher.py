#!/usr/bin/env python3
"""
references/slack_thread_fetcher.py — Fetch Slack thread for ADO Issue Analyzer

Replaces Slack MCP for Phase 1b. Uses the same bot token as the L2 Slack bot.
Does NOT call any local LLM — returns raw thread text for the AI (Claude/Copilot)
to reason about directly.

Token resolution order (mirrors preflight.py pattern):
  1. SLACK_BOT_TOKEN env var
  2. ~/.slack_config.json  { "bot_token": "xoxb-...", "team_id": "T0..." }
  3. ~/.ado_pat style flat file ~/.slack_bot_token

Usage:
  # From a Slack thread URL:
  python3 references/slack_thread_fetcher.py \
      --url "https://rapyuta-robotics.slack.com/archives/C08RG3J16MU/p1773629634570419"

  # Or channel + timestamp directly:
  python3 references/slack_thread_fetcher.py \
      --channel C08RG3J16MU --ts 1773629634.570419

  # Save output to file (for AI to read):
  python3 references/slack_thread_fetcher.py \
      --url "https://..." --out attachments/96957/slack_thread.txt

Output:
  Prints structured thread to stdout (or file).
  Each message: [ISO_TIMESTAMP] username: message text
  Exit 0 = success, non-zero = auth/API failure.
"""

from __future__ import annotations
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# ── Token resolution ──────────────────────────────────────────────────────────

SLACK_CONFIG_FILE  = Path.home() / ".slack_config.json"
SLACK_TOKEN_FILE   = Path.home() / ".slack_bot_token"

def get_token() -> str:
    """Resolve Slack bot token — never falls back to local LLM, just auth."""
    # 1. Env var
    token = os.environ.get("SLACK_BOT_TOKEN", "").strip()
    if token:
        return token
    # 2. ~/.slack_config.json (same file used by generate_mcp_config.py)
    if SLACK_CONFIG_FILE.exists():
        try:
            data = json.loads(SLACK_CONFIG_FILE.read_text())
            token = data.get("bot_token", "").strip()
            if token:
                return token
        except (json.JSONDecodeError, KeyError):
            pass
    # 3. Flat token file
    if SLACK_TOKEN_FILE.exists():
        token = SLACK_TOKEN_FILE.read_text().strip()
        if token:
            return token
    print(
        "Error: No Slack bot token found.\n"
        "Set SLACK_BOT_TOKEN env var, or save to ~/.slack_config.json:\n"
        ' { "bot_token": "xoxb-...", "team_id": "T0..." }',
        file=sys.stderr,
    )
    sys.exit(1)


# ── URL parsing ───────────────────────────────────────────────────────────────

def parse_slack_url(url: str) -> tuple[str, str]:
    """
    Parse a Slack thread URL into (channel_id, thread_ts).
    Handles both formats:
      https://workspace.slack.com/archives/C08RG3J16MU/p1773629634570419
      https://app.slack.com/client/T.../C.../p...
    """
    match = re.search(r"/archives/([A-Z0-9]+)/p(\d+)", url)
    if not match:
        print(f"Error: Cannot parse Slack URL: {url}", file=sys.stderr)
        sys.exit(1)
    channel_id = match.group(1)
    raw_ts = match.group(2)
    # Insert dot before last 6 digits: 1773629634570419 → 1773629634.570419
    thread_ts = f"{raw_ts[:-6]}.{raw_ts[-6:]}"
    return channel_id, thread_ts


# ── Slack API (sync, no external deps beyond stdlib) ─────────────────────────

def slack_api_get(token: str, method: str, params: dict) -> dict:
    """Call Slack Web API using only stdlib urllib — no slack_sdk needed here."""
    from urllib.request import Request, urlopen
    from urllib.parse import urlencode

    url = f"https://slack.com/api/{method}?{urlencode(params)}"
    req = Request(url)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    with urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if not data.get("ok"):
        err = data.get("error", "unknown_error")
        print(f"Slack API error ({method}): {err}", file=sys.stderr)
        if err in ("invalid_auth", "not_authed", "token_revoked"):
            print("Check your SLACK_BOT_TOKEN — it may be expired or wrong.", file=sys.stderr)
        sys.exit(1)
    return data


def resolve_usernames(token: str, user_ids: set[str]) -> dict[str, str]:
    """Batch resolve user IDs to display names."""
    names = {}
    for uid in user_ids:
        if not uid or uid == "system":
            continue
        try:
            data = slack_api_get(token, "users.info", {"user": uid})
            profile = data.get("user", {}).get("profile", {})
            names[uid] = (
                profile.get("display_name")
                or profile.get("real_name")
                or uid
            )
        except SystemExit:
            names[uid] = uid  # fallback to ID if lookup fails
    return names


def fetch_thread(token: str, channel: str, thread_ts: str) -> list[dict]:
    messages = []
    params = {"channel": channel, "ts": thread_ts, "limit": 200}
    while True:
        data = slack_api_get(token, "conversations.replies", params)
        messages.extend(data.get("messages", []))
        cursor = data.get("response_metadata", {}).get("next_cursor", "")
        if not cursor:
            break
        params["cursor"] = cursor
    messages.sort(key=lambda m: float(m.get("ts", 0)))
    return messages


def format_thread(messages: list[dict], usernames: dict[str, str]) -> str:
    """
    Format thread as plain text for the AI to read.
    No LLM call — just structured raw text. The AI (Claude/Copilot) does the reasoning.
    """
    lines = []
    lines.append(f"Slack thread ({len(messages)} messages)\n" + "=" * 60)
    for msg in messages:
        uid = msg.get("user", "system")
        name = usernames.get(uid, uid)
        ts = float(msg.get("ts", 0))
        dt = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        text = msg.get("text", "").strip()
        # Skip empty or bot ack messages
        if not text or text in ("", "...", "✓"):
            continue
        lines.append(f"[{dt}] {name}: {text}")
    return "\n".join(lines)


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Fetch a Slack thread for ADO Issue Analyzer (Phase 1b).\n"
                    "Returns raw thread text — NO local LLM involved.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--url",     help="Full Slack thread URL")
    group.add_argument("--channel", help="Slack channel ID (use with --ts)")
    parser.add_argument("--ts",     help="Thread timestamp e.g. 1773629634.570419")
    parser.add_argument("--out",    type=Path, default=None,
                        help="Write output to file (default: stdout)")
    args = parser.parse_args()

    # Resolve channel + ts
    if args.url:
        channel, thread_ts = parse_slack_url(args.url)
    else:
        if not args.ts:
            parser.error("--ts is required when using --channel")
        channel, thread_ts = args.channel, args.ts

    token = get_token()

    print(f"Fetching thread {channel}/{thread_ts} ...", file=sys.stderr)
    messages = fetch_thread(token, channel, thread_ts)

    # Resolve user IDs → display names
    user_ids = {m.get("user") for m in messages}
    print(f"Resolving {len(user_ids)} user(s) ...", file=sys.stderr)
    usernames = resolve_usernames(token, user_ids)

    output = format_thread(messages, usernames)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output)
        print(f"Saved: {args.out}  ({len(messages)} messages)", file=sys.stderr)
    else:
        print(output)


if __name__ == "__main__":
    main()
