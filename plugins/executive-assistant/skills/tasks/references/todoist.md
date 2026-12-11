# Tasks in Todoist

Read this when `python ${CLAUDE_PLUGIN_ROOT}/scripts/tasks.py backend` says
`"backend": "todoist"` (the `task_backend` plugin setting). Then the user's
tasks live in Todoist, through the claude.ai Todoist connector, and not in
`{vault}/tasks/`. Every skill follows this page for every task read and write.

```bash
T="python ${CLAUDE_PLUGIN_ROOT}/scripts/tasks.py"
$T backend            # {"backend": "todoist", "labels": {...}, "today_cap": 5, "park_cap": 3}
```

## What stays the same

`tasks.py` still owns everything that is not a task: `context`, `stats`,
`log`, `brief-save`, `brief-get`, `shutdown-save`, `schedule-save` and the
focus timer (`focus-start`, `focus-status`, `focus-end`). Points, streak and
speed keep working. The file commands (`add`, `list`, `show`, `update`,
`move`, `drop`, `park`, `resume`) refuse with exit code 6 and say so. That is
expected: use the connector instead.

## The mapping

| Assistant | Todoist |
|---|---|
| Now | label `now`, on one task only. It is also due today. |
| Today | due today or overdue. Now plus Today hold at most five. |
| This week | due later this week. A task with no day gets Friday (Sunday from Friday on). |
| Later | no due date. A due date after this week also reads as Later. |
| Parked | label `parked`, at most three. The next step goes in a comment. |
| Waiting | label `waiting`. Not counted toward the five. |
| Priority high, med, low | p1, p2, p3. p4 reads as low. |
| Estimate | the task's duration (`30m`, `1h15m`). |
| First step | the first description line: `First step: ...` |
| Source | a description line: `Source: <link>` |
| Tags | other Todoist labels |
| Done | `complete-tasks`. **Never delete a task.** |
| Dropped | `complete-tasks`, plus a comment "Dropped, not done." No points. |

Connector tools, by short name (the full name carries an account id):
`find-tasks`, `find-tasks-by-date`, `add-tasks`, `update-tasks`,
`complete-tasks`, `add-comments`, `find-labels`. Never call `delete-object`.

## Read

1. Read the open tasks: `find-tasks-by-date` with `startDate: "today"`,
   `daysCount: 7`, `limit: 100` (this includes overdue), and `find-tasks`
   with `filter: "no date | @now | @parked | @waiting"`, `limit: 100`. Follow
   `nextCursor` while `hasMore` is true.
2. Write both results, as they came back, to one JSON file in the session
   scratchpad (a list of the two results is fine) and run
   `$T todoist-save <file>`. Delete the file after.
3. The output sorts every task into `now`, `today`, `week`, `later`,
   `parked`, `waiting` and `overdue`, with `first_step`, `source`,
   `estimate_min` and `priority` already read out, plus `today_used`,
   `today_full`, `park_full` and `problems`. Answer from it. It is also the
   copy Day Desk shows, so save after every full read.

`problems` names a broken limit (two `now` labels, more than five in Today).
Say it in one line and offer the fix; do not fix it silently.

For one quick question ("what's next?"), `$T todoist-get` returns the last
saved copy with `as_of`. Use it only when `as_of` is from the last hour;
otherwise read Todoist again.

## Write

Build every change with `$T todoist-args`, then send its `tasks` to the tool
it names (`add-tasks` or `update-tasks`) in one call, together with every
entry in `also_update`. It applies the limits against the saved copy, keeps
the user's own labels and description text, and writes the fields in the
shape the mapping above needs.

```bash
$T todoist-args --parse "call the bank fri 15m !high #admin"        # new task
$T todoist-args --title "Draft release notes" --due 2026-12-15 --estimate 45m \
   --priority high --first-step "Open the release in Linear" --source "<url>"
$T todoist-args --id <id> --list now          # make it Now; also_update drops the old Now's label
$T todoist-args --id <id> --list today        # due today (refused at five, exit 4)
$T todoist-args --id <id> --list week         # due this week
$T todoist-args --id <id> --list later        # clears the due date
$T todoist-args --id <id> --due 2026-12-16    # a day
$T todoist-args --id <id> --first-step "Open the PR and read the description"
$T todoist-args --id <id> --park              # refused when three are parked
$T todoist-args --id <id> --unpark --list now # resume
$T todoist-args --id <id> --waiting           # or --not-waiting
```

Exit code 4 means a limit: say so plainly and offer the two moves that fix it
(swap a task out of Today, or put the new one in This week). Never raise the
limit. When `checked_against` is null the limits were not checked (no copy
from today): read first, then build the change again.

After a write, run the Read steps again only when you need the new lists;
otherwise put the change in your one-line answer and move on.

**Park** also adds a comment with `add-comments`: `Next step: <words>`, with
`notifyUsers: ["none"]`. **Resume** reads that comment back with the task (or
the `next_step` line in the description, when the user wrote one).

## Done

1. `complete-tasks` with the id.
2. `$T done <id>` logs the points. It reads the priority and estimate from the
   saved copy (pass `--priority`, `--estimate` and `--title` when the task is
   not in it) and adds the focus time it recorded. Its `suggest_now` names
   the next task to make Now.

When `complete-tasks` fails, say so in one line and do not log the points.

## Focus timer

`$T focus-start <todoist id> --minutes 25m` (add `--title` when the task is
not in the saved copy). The result holds `make_now`: send its `tasks` and
`also_update` with `update-tasks` so the task carries the `now` label.
`$T focus-end --result done` returns `complete: <id>`: run `complete-tasks`
on it. The other results work as in markdown mode.

## Pointer tasks

A pointer task for a Linear issue, PR or ticket puts the link on the
`Source:` line. Before you add one, search for it: `find-tasks` with
`searchText` set to the issue key or PR number. One pointer per source.
