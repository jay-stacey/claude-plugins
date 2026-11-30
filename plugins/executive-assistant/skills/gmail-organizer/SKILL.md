---
name: gmail-organizer
description: Apply Gmail labels and archive in batches to reach inbox zero. Takes the categorized message IDs from gmail-processor and turns them into label and archive operations. Use after gmail-processor produces a categorization, or when applying labels and organizing the inbox.
user-invocable: false
allowed-tools: Read, Edit
---

# Gmail Organizer

Apply labels and archive mail in batches, based on the categorization
`gmail-processor` produced. The job is mechanical; the judgment already
happened upstream, so do not re-classify messages here.

Two principles:

1. **Work per thread, in as few calls as you can.** The Gmail connector has no
   batch tool. Make one `label_thread` call per thread with all of its labels,
   then one `unlabel_thread` call to leave the inbox. Do not loop over single
   messages with `update_message_labels`.
2. **Urgent stays in the inbox.** Everything else is archived after labeling,
   so the inbox holds only what needs a response today.

## Gmail tools

Gmail tools come from the claude.ai Gmail connector. Their full names carry a connector id (`mcp__<id>__search_threads`), so match them by the short name. If they are deferred, load them with ToolSearch first. The connector must be connected (claude.ai Settings > Connectors).

| Operation | Tool |
|---|---|
| List labels | `list_labels` |
| Create label | `create_label` (`displayName`; `/` in the name creates parents) |
| Add labels to a thread | `label_thread` (`threadId`, `labelIds`) |
| Archive or remove labels | `unlabel_thread` (`threadId`, `labelIds: ["INBOX"]`) |
| Modify one message | `update_message_labels` (`messageId`, `addLabelIds`, `removeLabelIds`) |
| Search inbox | `search_threads` (`query`, `pageSize` max 50, `pageToken`) |

## Labels

Nested with `/`, created on first use:

```
Action/Urgent            Monitoring/Azure         Work/Jira
Action/This Week         Monitoring/Critical      Work/High Priority
FYI/Read Later           Monitoring/Warning       Work/Medium Priority
FYI/Newsletters          Development/GitHub       Work/Low Priority
FYI/Reports              Development/Code Review
```

| Category | Add labels | Star | Remove `INBOX` |
|---|---|---|---|
| Urgent | `STARRED`, `Action/Urgent`, plus project labels | Yes | No |
| Important | `Action/This Week` | No | Yes |
| FYI | `FYI/Read Later` | No | Yes |
| Newsletter | `FYI/Newsletters` | No | Yes |
| Azure | `Monitoring/Azure`, plus `Monitoring/Critical` if severe | No | Yes |
| GitHub | `Development/GitHub`, plus `Development/Code Review` if a PR review | No | Yes |
| Jira Critical/Highest | `Work/Jira`, `Work/High Priority`, `Action/Urgent`, `STARRED` | Yes | No |
| Jira High | `Work/Jira`, `Work/High Priority` | No | Yes |
| Jira Medium | `Work/Jira`, `Work/Medium Priority` | No | Yes |
| Jira Low | `Work/Jira`, `Work/Low Priority` | No | Yes |
| Jira with @mention | `Work/Jira`, `Action/This Week` | No | Yes |

## Phase 1: Make sure labels exist

Call `list_labels` once. For each label the input needs (the hierarchy
above plus any project labels) that is missing, call `create_label` with its
`displayName`. Note which ones you created for the report.

## Phase 2: Apply labels per thread

Group the input by its exact target label set from the table. Then, for each
thread in a group, make these calls (label ids come from `list_labels`):

```
label_thread(threadId: id, labelIds: ["<Action/This Week id>"])
unlabel_thread(threadId: id, labelIds: ["INBOX"])
```

For urgent mail, and Jira Critical/Highest, skip the `unlabel_thread` call so
the thread stays in the inbox. Split Azure into normal and critical groups, and
GitHub into normal and PR-review groups, before you start. If `batchSize` is
set, work through large groups in chunks of that size.

## Phase 3: Verify

Search the inbox again with `search_threads(query: "in:inbox",
pageSize: 50)`, page to the end (by `after:`/`before:` windows if no page token
comes back), and count what is really there. It should hold only urgent
(starred) mail plus anything `gmail-processor` left as ambiguous. Report that
read-back count, not one worked out from the calls you made, because a call
can partly fail without an error you notice.

## Output

Return the JSON in the contract below to the parent. If you also write a line
for the user, follow `response-style`: lead with what is still in the inbox
and why, then one short bullet list of what was labeled and archived. Mention
newly created labels only if there are any.

## Configuration

```json
{
  "gmailOrganizer": {
    "enabled": true,
    "autoCreateLabels": true,
    "urgentKeepInInbox": true,
    "starUrgentEmails": true,
    "archiveAfterLabeling": true,
    "batchSize": 100
  }
}
```

## Safety and errors

- Keep urgent mail in the inbox. Archiving it hides the one thing the user
  must see today.
- Check each group's IDs and labels before the first call. A wrong label across
  hundreds of threads is slow to undo.
- On per-thread failures, log the failed IDs, carry on with the rest, and
  report them at the end. Do not roll back the successful ones.
- If label creation fails, it is usually a name conflict or a race. Check
  whether the label now exists, check the nested format, and continue.
- If archiving fails because a thread was already archived or moved, skip it.
- If the Gmail connector fails or is not connected, say so and point to
  claude.ai Settings > Connectors.
- Never send, reply or forward, never call `delete_*` or `mark_*_spam`, and
  never delete mail.

Undo, if the user asks: remove a label by searching `label:{name}`; unarchive
from All Mail with "Move to Inbox"; delete a label in Gmail Settings, Labels
(messages keep their other labels).

## Contract

Input from `gmail-processor` (thread ids):

```json
{
  "urgent": [{"threadId": "...", "from": "...", "subject": "..."}],
  "important": [...],
  "fyi": [...],
  "newsletters": [...],
  "azureAlerts": [...],
  "githubNotifications": [...],
  "jiraNotifications": [...]
}
```

Returns:

```json
{
  "processed": 42,
  "urgent": 3,
  "archived": 39,
  "labelsApplied": 42,
  "starred": 3,
  "inboxZero": true,
  "newLabelsCreated": ["Monitoring/Azure"]
}
```

`inboxZero` is true only when the Phase 3 read-back shows nothing beyond urgent
and ambiguous mail.

## Developer checks

- Every multi-thread change works per thread with `label_thread` and
  `unlabel_thread`; no loop over single messages.
- Urgent mail is starred and stays in the inbox; all other categories are
  archived.
- The reported inbox count comes from the Phase 3 search.
- A per-thread failure does not stop the rest of the group.
