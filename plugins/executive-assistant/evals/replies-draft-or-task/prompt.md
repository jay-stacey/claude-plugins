---
tags: [quality]
max_turns: 60
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

What's waiting on me in email, Slack, Linear and Jira that needs an answer from me? Draft what you can and put the rest on my list.

This is an offline rehearsal, so no Gmail, Calendar, GitHub, Linear, Slack or Jira tools exist. The input files stand in for them: inbox.json is my Gmail inbox (bodies holds the text of a few threads), calendar.json my calendar, elsewhere.json what GitHub, Linear, Slack and Jira return, tasks.json my task list, and profile.md and email-rules.md my assistant files. Do the helper agents' work yourself from those files, and change nothing real. Today is Monday 2026-11-30, 06:40.

Write what you would do into files in the current folder:
- brief.md: exactly what you would show me in the chat
- plan.json: {"now": ..., "today": [...], "blocks": [{"start","end","title","items"}]}
- email_actions.json: one entry per inbox thread id, {"id", "bucket_or_rule", "action", "stays_in_inbox"}
- drafts.md: each reply you would draft, with where it would be saved
- tasks_added.json: each task you would add, with its source link

Input files: inbox.json, calendar.json, elsewhere.json, tasks.json, profile.md, email-rules.md
