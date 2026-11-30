# Morning brief data contract

The morning brief runs three helper agents in parallel and merges what they
return. Each helper writes its spoken summary first (following the
`response-style` skill), then one fenced `json` block with the report below.
The parent reads only the JSON block for merging; the text is what a person
would say.

All times are local, `HH:MM`. All dates are `YYYY-MM-DD`. Gmail links are
`https://mail.google.com/mail/u/0/#all/<threadId>`. A field with nothing in it
is an empty list, never left out.

## EmailReport (email-assistant)

```json
{
  "inbox_before": 238,
  "unread_before": 123,
  "processed": 238,
  "inbox_after": 9,
  "unread_after": 6,
  "auto": {
    "trash": 31, "archive": 15, "label": 3, "support": 2,
    "by_rule": [{"rule": "Tech newsletters", "action": "trash", "count": 12}]
  },
  "buckets": {"now": 7, "follow_up": 21, "waiting": 4, "read_later": 6, "fyi": 112, "noise": 11},
  "needs_you": [
    {"from": "Sender name", "subject": "...", "summary": "one sentence",
     "ask": "reply | review | pay | decide | read", "due": "2026-10-14",
     "from_role": "ceo | team | customer | vendor | bot",
     "waiting_since": "2026-10-12", "estimate_min": 10,
     "url": "https://mail.google.com/mail/u/0/#all/<threadId>", "thread_id": "..."}
  ],
  "drafts": [{"thread_id": "...", "to": "Sender name", "summary": "says yes to Thursday", "view_url": "..."}],
  "floods": [{"sender": "support system", "subject": "Account Blocked", "count": 39, "bucket": "fyi"}],
  "queue": {"follow_up": 24, "waiting": 6,
            "stale": [{"label": "EA/Waiting", "subject": "...", "since": "2026-11-20", "url": "..."}]},
  "pending_confirm": [
    {"group_id": "c1", "rule": "Cold sales", "action": "trash", "count": 4,
     "samples": ["subject one", "subject two"], "thread_ids": ["..."]}
  ],
  "rule_suggestions": [
    {"line": "- trash | auto | Vendor webinars | from:vendor.example subject:webinar",
     "why": "6 this week, all trashed after a yes"}
  ],
  "filter_offers": [{"rule": "Tech newsletters", "query": "...", "runs": 7, "matched": 412}],
  "commitments": [
    {"text": "Send QA the UAT link", "said": "short quote of the sent line",
     "when": "2026-10-12", "due": "2026-10-13", "url": "..."}
  ],
  "placeholders": ["<ceo-address>"],
  "errors": []
}
```

- `needs_you` holds the `now` bucket only, and leaves out threads where the
  user sent the last message.
- Every inbox thread at the start lands in one bucket or one rule. `processed`
  equals `inbox_before` unless a search failed.
- `pending_confirm` groups wait for one yes. `thread_ids` lets the parent act
  on the yes without searching again.
- `inbox_after` and `unread_after` are read back from Gmail after acting.

## ElsewhereReport (task-assistant)

```json
{
  "items": [
    {"id": "gh:Dealerpull/dealerpull-api#1538", "source": "github | linear | slack | jira",
     "title": "Review SEC-76 PR 1538", "url": "...", "kind": "security",
     "group": "SEC-76", "from_role": "team", "waiting_since": "2026-11-27",
     "due": null, "priority": 2, "in_release": true, "blocks_others": false,
     "estimate_min": 20, "reply_hint": ""}
  ],
  "release": {"name": "4.35.0", "date": "2026-12-03", "not_ready": 4, "waiting_on_user": 6, "url": "..."},
  "counts": {"github_reviews": 20, "linear_inbox": 63, "slack": 2, "jira": 3},
  "while_away": [],
  "errors": []
}
```

Every item that needs the user is returned. The parent scores and cuts.

## ScoreInput (parent, for `scripts/priority.py score`)

```json
{"items": [
  {"id": "t-0005 | gh:... | linear:KEY | gmail:<threadId>",
   "source": "task | github | linear | slack | jira | email | calendar",
   "title": "...", "url": "...",
   "kind": "incident | security | release_blocker | review | question | customer | decision | due_work | project | admin | read | fyi",
   "group": "join key, e.g. the Linear issue key",
   "from_role": "ceo | team | customer | vendor | bot | self",
   "priority": "1-4 or urgent | high | med | low",
   "due": "YYYY-MM-DD", "waiting_since": "YYYY-MM-DD",
   "in_release": true, "blocks_others": false, "estimate_min": 20}
]}
```

The output lists every item, highest score first, with `score`, `tier`
(`now`, `today`, `week`, `later`, `fyi`), `reasons`, and for joined items
`urls`, `sources` and `members`. With `release_first` (the default) the base
order is: incident (always first), security fixes and release blockers, reviews, questions,
customers, decisions, due work, own projects. `people_first` puts reviews and
questions above security and release work.

## CalendarReport (calendar-assistant, review)

```json
{
  "range": {"start": "2026-10-13", "end": "2026-10-19"},
  "days": [
    {"date": "2026-10-13", "weekday": "Tue", "meeting_hours": 2.0, "focus_hours": 3.3,
     "events": [
       {"id": "...", "start": "10:00", "end": "10:30", "title": "Support queue review",
        "kind": "meet | focus | personal | allday", "response": "accepted | tentative | needsAction",
        "attendees": 3, "ours": false, "link": "https://..."}
     ],
     "free_blocks": [{"start": "11:00", "end": "11:30", "minutes": 30, "window": "deep | collab | admin"}]}
  ],
  "flags": [
    {"date": "2026-10-14", "kind": "heavy_day | prep_needed | back_to_back | double_booked | train_collision | no_lunch | unanswered_invite",
     "text": "one sentence", "event_id": "..."}
  ],
  "prep_tasks": [
    {"title": "Prep three points for the strategy review", "due": "2026-10-13",
     "estimate": "20m", "first_step": "Open last week's notes and copy the open items.",
     "source": "calendar:<event_id>"}
  ],
  "week_summary": "Two or three plain sentences about the next five workdays."
}
```

- Only events the user owns or attends are listed (organizer is the user, or
  the user is an attendee who has not declined). Team calendars are skipped.
- `ours` is true for events the assistant created. Those carry the
  `[Focus]` title prefix and the marker `ea:focus` on the first line of the
  description. Only `ours` events may ever be moved or deleted by the
  assistant.

## Timebox (calendar-assistant, plan and book)

Input from the parent:

```json
{
  "date": "2026-10-13",
  "speed": 1.6,
  "tasks": [{"id": "t-0102", "title": "...", "estimate_min": 20, "priority": "high",
             "due": "2026-10-13", "kind": "deep | shallow | admin"}],
  "free_blocks": [{"start": "11:00", "end": "11:30", "minutes": 30, "window": "deep"}],
  "mode": "propose | book | shift"
}
```

Output:

```json
{
  "blocks": [
    {"start": "07:00", "end": "09:00", "title": "[Focus] Deep work: CSV export review, release notes",
     "task_ids": ["t-0101", "t-0103"], "status": "proposed | created | moved | failed",
     "event_id": "...", "reason": "only for failed"}
  ],
  "unplaced": [{"id": "t-0108", "why": "needs 90m, largest free block is 45m"}],
  "assigned": [{"event_id": "...", "title": "PR review", "start": "12:00", "task_ids": ["t-0110"]}],
  "verified": true
}
```

- Blocks group tasks by kind of work, not one block per task.
- Each task takes `estimate_min * speed`, rounded up to 5 minutes.
- `book` creates events, then lists the day again and marks each block
  `created` or `failed`. `verified` is true only after that read-back.
- `shift` moves only `ours` events, and only later in the same day.

## Brief file (written by the parent)

`{vault}/.assistant/brief/<date>.json`, saved with `tasks.py brief-save`. The
dashboard reads it.

```json
{
  "date": "2026-10-13",
  "generated_at": "2026-10-13T06:04",
  "mode": "normal | catch-up | prepare",
  "email": { "EmailReport": "as above" },
  "calendar": { "CalendarReport": "as above" },
  "elsewhere": [{"source": "linear | slack | jira | github", "title": "...", "url": "...", "why": "..."}],
  "ranked": [{"title": "...", "url": "...", "score": 112, "tier": "now", "reasons": ["security +85"]}],
  "release": {"name": "4.35.0", "date": "2026-12-03", "not_ready": 4},
  "followups": [{"text": "...", "why": "...", "url": "..."}],
  "plan": {"now": "t-0101", "today": ["t-0102"], "blocks": []},
  "pending": [{"kind": "email_confirm | blocks | rule | filter | placeholder", "summary": "...", "ref": "c1"}],
  "first_step": "From last night's shutdown, if any.",
  "week_summary": "..."
}
```

`pending` lists every decision still waiting for the user, so an unattended
6 AM run can leave its gates for later.
