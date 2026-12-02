# Session states

The server reads three sources, read only. It never writes them.

1. `claude agents --json`, every 5 seconds while a console or the Chief is connected and every 20 seconds otherwise: which sessions have a running process, and whether each is `busy`, `idle` or `waiting` (with `waitingFor`, such as "permission prompt"). Background jobs report `working`, `blocked`, `done`, `failed` or `stopped`.
2. The desktop app's session files (`%APPDATA%\Claude\claude-code-sessions`, or for a Store install `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\claude-code-sessions`; `COS_DESKTOP_DIR` overrides both), every 10 seconds: title, parent session, last activity, pull request, and the app's own note on the last turn (`postTurnSummary`: `status_category` and `needs_action`). Archived sessions are left out.
3. The CLI transcripts (`%USERPROFILE%\.claude\projects\*\<id>.jsonl`): growth means a session is working, and a message from another session shows as a link between the two.

The first rule that matches wins.

1. `you`: live and waiting (a permission prompt or a question).
2. `active`: live and still running background work it started less than 2 hours ago (a background Bash command or agent with no completion record yet). The stateReason is "Running background work".
3. `you`: a background job blocked or failed.
4. `active`: live and busy, or a background job working.
5. `stale`, for a session that is not running: its pull request merged or closed, or no activity for `stale_hours` (24 by default). This beats the app's old note on its last turn.
6. `you`: the app marked it blocked, ready for review, or needing Jay's action.
7. `active`: its transcript grew in the last 30 seconds.
8. `stale`: a running session with no activity for `stale_hours`.
9. `wait`: everything else, such as idle, finished its last turn, or waiting on a helper, CI or a background task.

`stateReason` says why in a few words, for example "Waiting for a permission prompt", "Needs your decision: ...", "PR 1216 merged" or "No activity for 3 days".

The console shows sessions that are live, active in the last `recent_days` (3 by default), or a parent or child of one of those. `cos_sessions` lists the same set; `{ "all": true }` lists every open session.

## Kinds and actions

Every session has a `kind`, the same as its id prefix:

- `desktop` (`local_`): a session in the Claude desktop app.
- `cli` (`cli_`): an interactive terminal session.
- `bg` (`bg_`): a background session. It also has `bgId`, the short id that `claude stop` takes.

`actions` is a map with the keys `reply`, `archive`, `stop` and `open`. Each value is `yes` (the Chief can do it now), `app` (only by opening the session in the Claude desktop app, where Jay finishes it) or `no` (not possible). `actionNotes` has the same keys, with one plain sentence for every value that is not `yes`. The Chief offers only what `actions` allows, and says the note when Jay asks for something else.

## Proactive notices

The server sends a notice when a session moves into `you`, when one goes from `active` to `wait` (it finished), and once a day after nine in the morning with the stale list. Notices within 20 seconds are batched into one prompt, and a "waiting on Jay" waits 45 seconds first, so a short pause never reaches the Chief, at most one prompt every 3 minutes, only while the Chief is idle, never in quiet hours (22:00 to 07:00 by default), never about the Chief's own session. Just before a batch goes out, the server drops each notice that is no longer true: a session that waited on Jay and is working again (it paused for its tests), or one that finished and started a new turn. The server also drops old news: the same "waiting on Jay" reason it already sent the Chief in the last 6 hours, and a second "finished its turn" for a session within 15 minutes. The prompt starts with "[Notice, not from Jay]". Look the session up again, then answer [[quiet]] alone unless Jay must act or a result he asked for has landed; do not act on it.
