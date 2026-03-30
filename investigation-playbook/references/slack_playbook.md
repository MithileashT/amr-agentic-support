# Slack Investigation Playbook

> **STATUS: PLACEHOLDER** — Awaiting Slack user token (`xoxp-`). Bot token (`xoxb-`) cannot read thread replies via `conversations.replies`.

## What This Will Cover (Phase 6)

Once a user token is provided, this file will be populated with:

- **Thread extraction patterns** — how to parse Slack URLs from ADO tickets (`p<timestamp>` → insert `.` before last 6 digits)
- **MCP tool usage** — `slack_get_thread_replies`, `slack_search_messages` effective query patterns
- **Domain-specific extraction** — what to look for per domain (robot: WiFi/sensor mentions, backend: task/API errors, ops: deployment/alert context)
- **Convergence protocol** — comparing Slack observations against locked log findings (aligns / contradicts / new_info)
- **Safety rules** — `conversations.replies` ONLY, never `conversations.history`; rate limits; pagination

## Known MCP Tools Available

| Tool | Purpose |
|---|---|
| `slack_get_thread_replies` | Read replies in a specific thread |
| `slack_search_messages` | Search across channels |
| `slack_get_channel_info` | Channel metadata |
| `slack_get_user_info` | Resolve user IDs to names |

## Token Requirements

| Token Type | Scope Needed | Status |
|---|---|---|
| User token (`xoxp-`) | `search:read`, `channels:history`, `groups:history` | NOT AVAILABLE |
| Bot token (`xoxb-`) | Available but insufficient for `conversations.replies` on user messages | CURRENT |

## Pending Update Trigger

When user says **"tokens are ready"** or provides a Slack user token:
1. Run Phase 6 on ticket 96902 (thread: `C015TQYHUAX/1773476408.430089`)
2. Document actual MCP call patterns and workarounds discovered
3. Replace this placeholder with live-tested content
4. Tag update with ticket ID

---

*Placeholder created from: Ticket 96902 investigation (Phase 6 skipped)*
