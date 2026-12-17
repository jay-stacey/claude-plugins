#!/usr/bin/env python3
"""PreToolUse guard: the email-assistant agent can never send mail.

hooks/hooks.json runs this before any connector tool whose name holds send,
reply or forward. It blocks the call when the email-assistant agent makes it,
because that agent reads untrusted email and a prompt hidden in a message must
not be able to send one. Every other agent and the main session pass through.

This is a hook because the agent file cannot do it: connector tool names carry
an account id (mcp__<id>__send_message), and an agent's disallowedTools does
not match a wildcard in the middle of a name.

Reads the hook JSON on stdin. Exit 0 allows; exit 2 blocks and the reason on
stderr goes back to Claude.
"""
import json
import sys

# The plugin name, and the bare name for a copy in ~/.claude/agents.
BLOCKED_AGENTS = ("executive-assistant:email-assistant", "email-assistant")


def main():
    try:
        data = json.loads(sys.stdin.read())
        agent = data.get("agent_type")
    except (ValueError, AttributeError):
        print("Blocked: the send guard could not read its input.", file=sys.stderr)
        return 2
    if agent in BLOCKED_AGENTS:
        print(f"Blocked: email-assistant can never send, reply or forward ({data.get('tool_name')}). "
              "Save a draft with create_draft and let the user send it.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
