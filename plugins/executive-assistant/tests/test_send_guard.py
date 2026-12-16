"""The send guard: email-assistant can draft mail but never send it."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / "scripts" / "send_guard.py"
ENTRY = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0]
AGENT = "executive-assistant:email-assistant"


def run(text):
    return subprocess.run([sys.executable, str(GUARD)], input=text, capture_output=True, text=True)


class SendGuardTests(unittest.TestCase):
    def test_matcher_catches_send_tools_under_any_account_id(self):
        for name in ("mcp__0b5e66b0-f707__send_message", "mcp__0b5e66b0-f707__reply",
                     "mcp__0b5e66b0-f707__forward", "mcp__claude_ai_Gmail__send_message",
                     "mcp__google-workspace__send_gmail_message", "mcp__x__send_draft",
                     "mcp__x__reply_all", "mcp__639a6ff4-78af__slack_send_message"):
            self.assertRegex(name, ENTRY["matcher"])

    def test_matcher_leaves_the_agents_own_tools_alone(self):
        for name in ("search_threads", "get_thread", "get_message", "list_labels", "create_label",
                     "label_thread", "unlabel_thread", "update_message_labels", "trash_thread",
                     "create_draft"):
            self.assertIsNone(re.search(ENTRY["matcher"], f"mcp__0b5e66b0-f707__{name}"), name)
        self.assertIsNone(re.search(ENTRY["matcher"], "SendMessage"))

    def test_email_assistant_is_blocked(self):
        for agent in (AGENT, "email-assistant"):
            out = run(json.dumps({"tool_name": "mcp__x__send_message", "agent_type": agent}))
            self.assertEqual(out.returncode, 2, agent)
            self.assertIn("create_draft", out.stderr)

    def test_everyone_else_passes(self):
        for extra in ({}, {"agent_type": "general-purpose"}, {"agent_type": "executive-assistant:assistant"}):
            out = run(json.dumps({"tool_name": "mcp__x__send_message", **extra}))
            self.assertEqual(out.returncode, 0, extra)

    def test_unreadable_input_blocks(self):
        for text in ("", "not json", "[]"):
            self.assertEqual(run(text).returncode, 2, text)

    def test_hook_runs_the_guard_and_a_failed_hook_blocks(self):
        hook = ENTRY["hooks"][0]
        self.assertEqual(hook["args"], ["${CLAUDE_PLUGIN_ROOT}/scripts/send_guard.py"])
        self.assertEqual(hook["onFailure"], "block")

    def test_blocked_name_is_the_real_agent(self):
        self.assertIn("\nname: email-assistant\n", (ROOT / "agents" / "email-assistant.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
