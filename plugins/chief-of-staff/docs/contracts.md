# Chief of Staff: contracts

This file is the build spec. Every part is built against it. If a part needs a change here, say so in your report; do not change another part's files.

Plugin root: `plugins/chief-of-staff/` in the `personal-plugins` repo. Approved design: `docs/mockup.html`. Plan: `docs/plan.md`.

## 1. Who owns which files

| Owner | Files | Notes |
|---|---|---|
| Console session | `console/**` | Static HTML, CSS, JS. No build step. No inline script (CSP `script-src 'self'`). |
| Core session | `server/app.py`, `server/cos/**` (Python package: sessions, transcripts, security, events), `server/tests/**`, `hooks/**`, `agents/**`, `skills/**`, `tests/**` (mod engine tests), `.claude-plugin/plugin.json`, `types/**`, `README.md` (plugin), and the small skip change in `plugins/voice-replies/**` | Owns the HTTP API below. |
| Voice session | `server/voice/**`, `server/setup.ps1`, `server/requirements-voice.txt` | Separate process in its own venv. Talks to the app server over HTTP only. |
| Lead (main session) | `docs/**`, repo-root `.claude-plugin/marketplace.json`, repo-root `README.md`, `.github/**` | Integration, versions, PR. |

Never edit a file another owner holds. Never commit. The lead commits.

## 2. Runtime folders and processes

- Runtime home: `%USERPROFILE%\.claude\chief-of-staff\` (call it `HOME`).
  - `HOME\run\server.json`: `{ "api": 1, "version": "0.4.0", "port": 47870, "pid": 1234, "token": "...", "url": "http://127.0.0.1:47870/#<token>", "chiefSessionId": "local_..." | null, "chiefCliId": "..." | null, "voicePid": 5678 | null, "startedAt": 1792160000000 }`. Written by the app server at start, rewritten when the chief changes. Deleted on clean stop. `version` is the plugin version the server runs. `chiefSessionId` is null for a Chief in a terminal (it has no desktop file); `chiefCliId` is set for every Chief.
  - `HOME\venv\` voice venv, `HOME\models\` model files, `HOME\logs\` logs (rotate at 5 MB, keep 2).
  - `HOME\run\voice-state.json`: `{ "listen": "wake" | "ptt" | "off", "speak": bool }`, the console's own toggles. Written on every `/api/voice/control` change of `listen` or `speak` and read at start, so they survive a restart and win over the `listen` and `speak_replies` settings.
  - `HOME\run\notices.json`: `{ "staleDay": "2026-10-17" | null, "youAt": { "local_...": epoch_s } }`, so a restart repeats neither the daily stale notice nor a "waiting on Jay" notice from the last 10 minutes.
- **App server** `server/app.py`: Python 3.10+ standard library only (no venv). `python app.py start|stop|status|restart [--port N] [--open]`. `start` answers `{ url, port, pid, chiefSessionId, version, already_running }`, plus `"stale": true` when a server already runs a different version (or reports none, as every server up to 0.2.2 does). The server never restarts itself: the mod runs `app.py restart --open` only on an explicit `/chief`, and only when no live Chief holds the role. On Windows the server is started with `CREATE_BREAKAWAY_FROM_JOB` (retried without it when Windows refuses), so it outlives a terminal window. `status` also prints `version` and `desktop { source, files, root }`. Binds `127.0.0.1` only. Default port 47870; if busy, tries the next 9 ports. Start runs itself detached, waits up to 5 s on `/api/health`, writes `server.json`. Copy the Day Desk lifecycle (`plugins/executive-assistant/dashboard/server.py` `cmd_start`, `cmd_stop`, pid check by command line). Exits after 12 hours with no console client and no mod poll.
- **Voice daemon** `server/voice/voiced.py`: runs in `HOME\venv`. The app server starts it at start if `HOME\venv` exists and voice is enabled, and stops it on stop. It reads `server.json` for port and token. If the venv is missing, the app server runs without voice and reports `voice.state = "not-installed"`.
- **Chief mod** `hooks/register.tsx`: loads in every session; does work only in the Chief's session (section 6).

## 3. Security (all endpoints)

- Per-run token: `secrets.token_urlsafe(24)`. Header `X-COS-Token`, checked with `secrets.compare_digest`. SSE and the first page load use `?k=<token>` or the `#<token>` hash (the console reads `location.hash`, then sends the header).
- Host must be `127.0.0.1:<port>` or `localhost:<port>`. Origin must be absent or the same origin. No CORS headers.
- No token needed only for `GET /`, static files under `/static/`, and `GET /api/health`.
- JSON bodies up to 64 KB. Over that: 413.
- The server never writes any file of the Claude desktop app, of `~/.claude/projects` or of `~/.claude/sessions`. It only reads them. It never opens the `*.key` files in `~/.claude/sessions`.
- `GET /api/health` shows no folder path and no session id without the token (section 5).

## 4. Data shapes

### Session

```json
{
  "id": "local_ced01055-...",          // desktop session id; terminal sessions use "cli_<cliSessionId>", background jobs "bg_<cliSessionId>"
  "cliId": "bf92d35d-...",             // CLI session id (transcript file name), may be null
  "title": "DP1-676",
  "kind": "desktop" | "cli" | "bg",    // always matches the id prefix local_ / cli_ / bg_; there is no `source` field
  "bgId": "d8d55fa2" | null,           // kind "bg" only: the short id `claude stop` takes; matches ^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$
                                       // For cli and bg sessions cliId is the `claude agents --json` row's full
                                       // sessionId UUID and bgId its 8-character `id`; the mod matches rows by
                                       // sessionId === cliId and runs `claude stop <bgId>`.
  "actions": { "reply": "yes" | "app" | "no", "archive": "...", "stop": "...", "open": "..." },
  "actionNotes": { "archive": "Use Stop for a background session." },   // one plain sentence for every action that is not "yes"
  "state": "you" | "active" | "wait" | "stale",
  "stateReason": "Waiting for a permission prompt",   // short, plain, shown in hover cards
  "live": true,                        // has a running process (listed by `claude agents --json`)
  "liveStatus": "busy" | "idle" | "waiting" | null,
  "waitingFor": "permission prompt" | null,
  "parentId": "local_..." | null,      // from spawnedFrom.sessionId
  "childIds": ["local_..."],
  "cwd": "C:\\Dealerpull\\worktrees\\...",
  "repo": "dp-web-ui" | null,          // last folder of originCwd
  "branch": "DP/dp1-676-ab438c" | null,
  "prNumber": 1216 | null,
  "prState": "OPEN" | "MERGED" | "CLOSED" | null,
  "createdAt": 1791478559622,
  "lastActivityAt": 1792159469445,
  "model": "claude-sonnet-5-5" | null,
  "effort": "high" | null,
  "permissionMode": "auto" | null,
  "summary": "IF-49 now reads the vendor's RIN ...",  // turnWrapUp.description, else lastTurnReport, else postTurnSummary.status_detail; max 400 chars
  "needsAction": "Jay's decision: ..." | null,        // postTurnSummary.needs_action
  "appStatus": "blocked" | "completed" | "review_ready" | null, // postTurnSummary.status_category, as written by the app
  "isChief": false,
  "otherAccount": false,                 // true: a desktop session of another signed-in account (see Sources, item 2)
  "link": "claude://claude.ai/epitaxy/local_..." | null    // desktop sessions only
}
```

`actions` values: `yes` the Chief can do it now; `app` only by opening the session in the Claude desktop app for Jay to finish there; `no` not possible (the note says why). The server builds `actions` and `actionNotes` from the action table below. The console draws its buttons from them, and the mod uses the note word for word as its `refused` detail, so both say the same thing.

TypeScript shapes (from `types/index.d.ts`):

```ts
export type ChiefSessionKind = 'desktop' | 'cli' | 'bg'
export type Avail = 'yes' | 'app' | 'no'
export type ActionVerb = 'reply' | 'archive' | 'stop' | 'open' | 'start'
export type ChiefSessionActions = { reply: Avail; archive: Avail; stop: Avail; open: Avail }
export type ChiefActionNotes = Partial<Record<keyof ChiefSessionActions, string>>
export type ActionOutcomeKind = 'done' | 'refused' | 'failed' | 'needsConfirm' | 'opened' | 'handedOff' | 'unsupported' | 'expired'
export type ChiefCaps = { desktopSessions: boolean; desktopListed: boolean; desktopStart: boolean; sendMessage: boolean;
  listAgents: boolean; cliStop: boolean; cliStart: boolean }
export type ChiefHost = { surface: 'terminal' | 'desktop' | 'vscode' | 'mobile' | null; caps: ChiefCaps }
```

### The action table

The only action table. Inputs: `kind`; the Chief: none connected, or connected with D = `host.caps.desktopSessions` (trusted as sent; the other caps change no value); L = live (listed by `claude agents --json`); I = inbox (the session's `~/.claude/sessions/<pid>.json` row has a `messagingSocketPath`); B = a valid `bgId`; F = finished (the background state is done, stopped or failed). The first rule that matches a cell sets its value and note.

| # | Rule | reply | archive | stop | open |
|---|---|---|---|---|---|
| 1 | The session `isChief` | no: "This is the Chief of Staff session." | no: same note | no: same note | no: same note |
| 2 | `open`, by kind (any Chief state) | | | | desktop: **yes**. cli and bg: no, "Only desktop sessions open in the Claude app." |
| 3 | `stop` on desktop or cli (any Chief state) | | | no: "Only background sessions can be stopped." | |
| 4 | `archive` on cli (any Chief state) | | no: "Close it in its own terminal window. The Chief does not end terminal sessions." When the registry entrypoint is a desktop one: "Archive it in the Claude app." | | |
| 5 | `archive` on bg (any Chief state) | | no: "Use Stop for a background session." | | |
| 6 | Chief none, desktop | app: "No Chief is connected. You can reply in the Claude app." | app: "No Chief is connected. You can archive it in the Claude app." | | |
| 7 | Chief none, cli or bg | no: "No Chief is connected. Type /chief in a Claude Code session first." | | bg: no, same note | |
| 8 | desktop, D | **yes** | **yes** | | |
| 9 | desktop, not D | L and I: **yes**, else app: "Reply in the Claude app. A Chief in a terminal cannot reach this session." | app: "Archive it in the Claude app. A Chief in a terminal cannot archive desktop sessions." | | |
| 10 | cli or bg reply, not L | no: "It is not running, so it cannot get a reply." | | | |
| 11 | cli or bg reply, not I | no: "It has no message inbox (it may run with --bare)." | | | |
| 12 | cli or bg reply, otherwise | **yes** | | | |
| 13 | bg stop, F | | | no: "It already finished. Its conversation is kept." | |
| 14 | bg stop, not L | | | no: "It is not running, so it cannot be stopped." | |
| 15 | bg stop, not B | | | no: "Its background id is missing, so it cannot be stopped." | |
| 16 | bg stop, otherwise | | | **yes** | |

`stop` runs `claude stop <bgId>` (never `claude rm`, never a kill), and keeps the conversation.

### Sources and state rules

Read, every 2 s for live status and every 10 s for files:

1. `claude agents --json` (timeout 20 s; on failure keep the last result and mark `liveStale: true` in the snapshot). Rows: `kind`, `sessionId` (= `cliId`), `id` (background: the short `bgId`), `name`, `status` (interactive: `busy`/`idle`/`waiting`, plus `waitingFor`) or `state` (background: `working`/`blocked`/`done`/`failed`/`stopped`). A row with no desktop file becomes a `cli_` session (interactive) or a `bg_` session (background).
2. Desktop session files: `<root>\*\*\local_*.json`. One root is used, never a merge. The root is, in order: `COS_DESKTOP_DIR` when set (source `env`, not probed); else whichever of `%APPDATA%\Claude\claude-code-sessions` (source `appdata`) and the MSIX folders `%LOCALAPPDATA%\Claude-Data\claude_*\claude-code-sessions` (newer MSIX builds move the data here and leave a `.user-data-left.*` marker in the package folder) and `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\claude-code-sessions` (both source `msix`; folder names must match `^Claude_[A-Za-z0-9]{1,32}$`, any case) holds the newest `local_*.json` file by mtime (a candidate counts only with at least one such file; a tie goes to `appdata`); else source `none`. A found root is kept for 60 s; while the source is `none` it is resolved again on every scan. Skip `isArchived: true`, and do not open files whose id is listed in the org folder's `archived-sessions.idx`. These files are not a documented format: treat every field as optional, never crash on a bad file, and re-read a file only when its mtime or size changes. Join to rows by `cliSessionId`. **Accounts:** the files sit in one folder per signed-in account (`<root>\<accountId>\<orgId>\`), but the app only knows the account signed in now. That account is `lastKnownAccountUuid` in `config.json`, the file beside `claude-code-sessions` (compared without case; the value is never copied or logged). When there are two or more account folders and the value names one of them, sessions in the other folders get `otherAccount: true`, `actions.archive = "no"` and the note "This session belongs to another Claude account. The app that is signed in now cannot archive it.", and the daily stale notice leaves them out. They stay listed, so nothing is hidden. When the account cannot be told (no `config.json`, no key, no match, or one account folder), no session is labelled and nothing changes. When an archive result fails with "not found", the server replaces the detail with a plain sentence that the app could not find the session and that it most likely belongs to another account.
3. Transcripts: `%USERPROFILE%\.claude\projects\*\<cliId>.jsonl` (find by glob, cache the path).
4. The live session registry: `(CLAUDE_CONFIG_DIR or %USERPROFILE%\.claude)\sessions\<pid>.json` (`COS_SESSIONS_DIR` moves it). Only names matching `^\d{1,10}\.json$` under 64 KB are read; `*.key` files are never opened. Kept fields: `pid`, `sessionId`, `kind`, `entrypoint`, `status`, `name`, and `hasInbox` (whether `messagingSocketPath` is set; the pipe name itself is not kept). A row counts only when `claude agents --json` lists its `sessionId`. It feeds the I input of the action table.

First match wins:

| # | State | Rule |
|---|---|---|
| 1 | `you` | live and `status == "waiting"` (a prompt on screen) |
| 2 | `active` | live and has unfinished background work started less than 2 hours ago (stateReason "Running background work"), whatever `appStatus` says |
| 3 | `you` | background job `state` in `blocked`, `failed` |
| 4 | `active` | live and `status == "busy"`; or background `state == "working"` |
| 5 | `stale` | not live, and `prState` in `MERGED`, `CLOSED` or `lastActivityAt` older than `stale_hours` (default 24); this beats an old `appStatus` or `needsAction` |
| 6 | `you` | `appStatus` in `blocked`, `review_ready`, or `needsAction` is set |
| 7 | `active` | the transcript grew in the last 30 s |
| 8 | `stale` | live and `lastActivityAt` older than `stale_hours` |
| 9 | `wait` | everything else (idle, finished, waiting on a helper, CI or a background task) |

Unfinished background work (rule 2) comes from the live session's transcript: a `Bash` or `Agent` `tool_use` with `run_in_background: true`, whose `tool_result` was not an error, and that no later record closes. A record closes it when it is a `<task-notification>` naming its `<tool-use-id>` or its task id (`toolUseResult.backgroundTaskId` or `agentId`), in a user row or a queued `queue-operation` row; a sub-agent hand-back (`origin.kind == "peer"`, `handback: true`, `from` = the agent id); or a `KillShell`/`TaskStop` call on its task id. The scan reads at most the last 16 MB of the transcript, then only appended lines.

`stateReason` examples: "Waiting for a permission prompt", "Running background work", "Needs your decision: <needsAction>", "Working now", "PR 1216 merged", "No activity for 3 days", "Idle, finished its last turn".

The Chief's own session has `isChief: true` and is drawn as the core, not as a node.

### Which sessions the console shows

`GET /api/sessions` returns all open sessions. Each carries `"inView": true` when it is live, or active in the last `recent_days` (default 3), or is a parent or child of an in-view session. The graph draws only in-view sessions. The roster lists in-view sessions and one collapsed row "N older sessions" that expands to the rest, sorted by last activity.

### Turn (transcript entry)

```json
{ "uuid": "...", "role": "user" | "assistant" | "tool", "at": 1792159164513,
  "text": "plain text, max 4000 chars, cut with ' …'",
  "toolName": "Bash" | null, "toolSummary": "npm test -- inventory-form" | null,
  "fromSession": "Dealerpull product spec review" | null,    // set when a user turn was sent by another session
  "toolResult": "12 passing (3s)" | null,   // tool turns: first non-empty line of the matching tool_result, max 160 chars, cut with ' …'; null until it arrives
  "toolError": false | true | null,         // tool turns: the tool_result's is_error (false until it arrives); null on other turns
  "question": null | {                      // AskUserQuestion tool turns only
    "questions": [ { "header": "Split", "question": "How should the story be split?", "multiSelect": false,
                     "options": [ { "label": "Split into 3", "description": "One story per screen." } ] } ],
    "answer": "Split into 3" | null } }     // null while waiting, or when the tool_result is an error
```

Parse the JSONL defensively: user rows with string content are prompts; user rows with `tool_result` blocks are not turns of their own: each result is folded into the tool turn with the same `tool_use_id` (`toolResult`, `toolError`, and the `answer` of a question); assistant `text` blocks are assistant turns; assistant `tool_use` blocks are tool turns (`toolSummary` from `command`, `file_path`, `pattern`, `description` or the first string input, max 120 chars; for AskUserQuestion, the first question). Skip `isMeta` rows and system rows.

`question.questions` is the AskUserQuestion input, checked field by field: at most 4 questions and 8 options each; `header` max 60 chars, `question` 500, `label` 120, `description` 300; a plain string option becomes `{ "label": ..., "description": "" }`; input not in this shape gives `question: null`. `answer` comes from the row's `toolUseResult.answers` (in question order, joined with "; "), else from the result text's `"question"="answer"` pairs, else the result text itself, max 500 chars. Transcript content is untrusted data: the console shows it as text only.

## 5. HTTP API (app server)

| Method and path | Body or query | Answer |
|---|---|---|
| `GET /api/health` | | Without a valid token: `{ "ok": true, "api": 1, "app": "chief-of-staff", "version": "0.4.0", "voice": VoiceStatus, "chief": { "connected": bool, "busy": bool }, "settings": { "chiefName": "Chief", "wakeWord": "hey chief" }, "jev": {...} }`. With a valid `X-COS-Token` it adds the Chief's ids and host, `"chief": { "connected", "sessionId": "local_..." \| null, "cliId": "..." \| null, "busy", "host": ChiefHost \| null }`, and `"desktop": { "source": "env" \| "appdata" \| "msix" \| "none", "files": n }`. It never answers 401 and never shows a path. |
| `GET /api/sessions` | | `{ "generatedAt": ms, "liveStale": bool, "counts": { "you": n, "active": n, "wait": n, "stale": n }, "countsInView": {...}, "sessions": [Session], "desktop": { "source", "files", "root": "C:\\..." \| null }, "voice": { "installed": bool, "speak": bool } }` |
| `GET /api/sessions/{id}` | | `Session` |
| `GET /api/sessions/{id}/transcript` | `?limit=60&before=<uuid>` | `{ "turns": [Turn], "cursor": "<uuid>" \| null }` oldest first |
| `GET /api/stream` | `?k=<token>` | SSE, section 7 |
| `GET /api/chat` | | `{ "messages": [ChatMessage] }` last 100 |
| `POST /api/chief/say` | `{ "text": "...", "source": "typed" \| "voice" }` | `{ "id": "msg_..." }` Adds a chat message and queues a `prompt` for the mod. 409 if no Chief is connected. |
| `POST /api/sessions/{id}/reply` | `{ "text": "..." }` | yes: `{ "actionId": "act_..." }`, queues `reply` for the mod. app: `{ "opened": true, "detail": "Opened it in the Claude app. Reply there." }`, nothing queued. no: 409 `{ "error": <note>, "unsupported": true }`. |
| `POST /api/sessions/{id}/archive` | `{ "confirmed": bool, "reason"?: "..." }` | yes: 409 `{ "needsConfirm": true, "reason": "..." }` when the session or one of its children is `active` and not confirmed, else `{ "actionId" }` and queues `archive`. app: `{ "opened": true, "detail": "Opened it in the Claude app. Archive it there." }`. no: 409 unsupported. |
| `POST /api/sessions/{id}/stop` | `{ "confirmed": bool, "reason"?: "..." }` | Background sessions only. yes: 409 `needsConfirm` (reason "<title> is working right now. Stopping it ends that turn. Its conversation is kept.") when the session or a child is active and not confirmed, else `{ "actionId" }` and queues `stop`; the mod runs `claude stop <bgId>`. no: 409 unsupported. |
| `POST /api/sessions/{id}/open` | `{}` | `{ "ok": true }`. Opens a desktop session in the Claude app by its `claude://claude.ai/epitaxy/<local id>` link. Needs no Chief. 409 unsupported for cli and bg sessions. A failed open is a 500 "The Claude app did not open the session." |
| `POST /api/voice/control` | `{ "listen": "wake" \| "ptt" \| "off", "speak": bool, "stop": bool, "pttDown": bool }` any subset | `VoiceStatus` |
| `GET /api/mod/inbox` | `?wait=25&session=<local id>` | Long poll. `{ "items": [InboxItem] }` (empty after `wait` s). Only the Chief's session gets items. |
| `POST /api/mod/hello` | `{ "cliId": "...", "isChief": bool, "host": ChiefHost, "options": {...} }` (a missing `host`, from an old mod, means `{ "surface": null, "caps": { "desktopSessions": true, "desktopStart": true } }`; absent caps keys mean false) | `{ "ok": true, "sessionId": "local_..." \| null, "settings": Settings }` The mod calls this when it becomes the Chief. `$.session.id()` in a mod returns the CLI session id, not the desktop `local_` id, so the server finds the desktop id by matching `cliSessionId` in the desktop session files. While another session holds the role (still polling, not archived), the answer is `409` with `{ "refused": true, "chief": { "sessionId": "local_..." | null, "title": "..." | null } }`. |
| `POST /api/mod/caps` | `{ "cliId": "...", "host": ChiefHost }` | `{ "ok": true }`, or `{ "ok": true, "ignored": true }` when the caller is not the Chief. Updates the Chief's host, rebuilds the sessions (the actions follow it) and sends `sessions` and `chief` events. The mod calls it when its caps change. |
| `POST /api/mod/reply` | `{ "text": "...", "turnId": "..." }` | Adds a Chief chat message, sends it to the voice daemon if `speak` is on. |
| `POST /api/mod/result` | `{ "actionId": "...", "outcome": ActionOutcomeKind, "detail": "...", "ok": bool }` | `{ "ok": true }`. Pushes an `action` SSE event. The server takes `outcome` when it is one of `done`, `failed`, `refused`, `needsConfirm`, `opened`, `handedOff`, `unsupported`; else `handedOff` for a legacy `handedOff: true`; else `done` for `ok: true`; else `failed`. It sets `ok = outcome == "done"` and ignores the `ok` that was sent. For a prompt item it is only the acknowledgement. |
| `POST /api/mod/busy` | `{ "busy": bool, "cliId": str }` | The Chief's turn started or ended (drives the orb "Thinking"). Ignored unless `cliId` is the Chief's. |
| `POST /api/mod/jev-outcome` | `{ "id": "msg_...", "route": "chief" \| "new_session" \| "existing_session", "model": "claude-..." \| null }` | What the Chief did with Jev's advice for that prompt: it started a session (the mod saw `start_session`), sent the work to an open session (a `cos_act reply` that was done), or its turn ended without either. Appended to `HOME\jev-log.jsonl`. |
| `GET /api/voice/jobs` | `?wait=25` | Long poll for the voice daemon. `{ "jobs": [ { "id": "spk_...", "text": "...", "kind": "speak" \| "stop" \| "control" \| "ack" \| "quit" } ] }`. `control` carries any of `listen`, `speak`, `pttDown`; the server also sends one `control` job with all of `wakeWord`, `wakeAck` (`"chime"` \| `"word"` \| `"off"`), `fillers` (bool) and `chiefName`, first in the daemon's first poll and again whenever one of them changes. `ack` (no text, plus `filler`: `"lookup"` \| `"work"` \| `"chat"` from Jev's rules) asks for a short spoken filler such as "On it" at once, one that fits the kind of request when a fitting filler is cached: the server queues it when a voice `final` arrives, and for a typed `POST /api/chief/say` while `speak` is on, unless `fillers` is off or the voice is not installed. `quit` makes the daemon release the mic and GPU and exit; the server sends it on stop and waits 3 s before it ends the process, because on Windows `terminate()` runs no shutdown handler. |
| `POST /api/voice/event` | VoiceEvent | The voice daemon reports. |

Errors are `{ "error": "plain sentence" }` with 400, 401, 403, 404, 409, 413 or 500.

Check order for reply, archive and stop: 404 for an unknown id; 409 for the Chief's own session; 409 unsupported (`no`); the app open answer (`app`); 409 needsConfirm; 409 when no Chief is connected ("No Chief is connected. Type /chief in a Claude Code session first."); queue the item.

### Other shapes

```json
ChatMessage  { "id": "msg_...", "role": "chief" | "me", "source": "typed" | "voice" | "notice" | null, "text": "...", "at": ms,
               "confirm": { "question": "...", "yes": "Archive anyway", "no": "Leave it running" } | null,
               "jev": JevDecision }          // Jay's messages only, once Jev has advised
JevDecision  { "model": "haiku" | "sonnet" | "opus", "route": "chief" | "new_session" | "existing_session", "background": bool,
               "estimate_s": int, "filler": "lookup" | "work" | "chat", "source": "rules" | "user" | "local" | "hosted",
               "ms": float, "override": bool, "target": "local_..." | null, "target_title": "..." | null,
               "reason": "same ticket NEO-12" | null }   // target fields only on existing_session
InboxItem    { "id": "...", "type": "prompt", "text": "...", "from": "console" | "voice" | "notice", "jev": JevDecision, "hint": "Jev suggests: ..." }
               // jev and hint only on console and voice prompts; the mod adds hint on its own line after text.
               // from is set only by the server code path that queued the item, never from a request body:
               // console = /api/chief/say typed, voice = the voice daemon's final, notice = a proactive notice.
               // The mod treats console and voice as a press-level yes and notice (or a missing from) as none.
           | { "id": "act_...", "type": "archive", "sessionId": "local_...", "title": "...", "kind": "desktop", "reason": "...", "confirmed": bool }
           | { "id": "act_...", "type": "reply", "sessionId": "...", "title": "...", "kind": "desktop" | "cli" | "bg", "text": "..." }
           | { "id": "act_...", "type": "stop", "sessionId": "bg_...", "title": "...", "kind": "bg", "reason": "...", "confirmed": bool }
               // no via or target hints: the mod reads the session again before it acts
VoiceStatus  { "state": "not-installed" | "starting" | "off" | "listening" | "hearing" | "thinking" | "speaking" | "error",
               "listen": "wake" | "ptt" | "off", "speak": bool, "device": "cuda" | "cpu" | null,
               "stt": "faster-whisper large-v3-turbo" | null, "tts": "chatterbox" | "kokoro" | null,
               "wakeWord": "hey chief" | null, "micError": "plain sentence" | null, "detail": "plain sentence" | null }
             // "error" means nothing can be spoken. A mic that will not open sets micError only: the state
             // stays "listening" or "off", and the server still queues speak jobs.
VoiceEvent   { "type": "status", "status": VoiceStatus }
           | { "type": "wake" }                      // wake word heard
           | { "type": "partial", "text": "..." }   // optional live transcript
           | { "type": "final", "text": "..." }     // finished utterance -> server does POST /api/chief/say with source "voice"
           | { "type": "level", "rms": 0.0-1.0 }    // at most 10 per second, for the orb
           | { "type": "spoken", "id": "spk_...", "ok": bool }
           | { "type": "barge" }                     // Jay talked over the Chief: the server drops queued speak and ack jobs
           | { "type": "nearMiss", "score": 0.31 }   // a wake word that almost matched: written to the server log only
Settings     { "staleHours": 24, "recentDays": 3, "speakReplies": true, "listen": "wake", "voice": "auto", "wakeWord": "hey chief", "notify": true, "quietHours": "22:00-07:00" | "",
               "chiefName": "Chief", "wakeAck": "chime" | "word" | "off", "fillers": true }
             // chiefName and wakeWord keep letters, digits, spaces, apostrophes and hyphens, max 30 chars; wakeWord is lower case
```

Confirm buttons: when the Chief asks for a yes or no, it ends its reply with one line `[[confirm: <yes label> | <no label>]]`. The mod strips that line before it posts the reply and sends it as `confirm` beside the text. A button press in the console sends `POST /api/chief/say` with the label text (for example "Archive anyway.") as a typed message. The Chief also accepts a spoken yes.

## 6. Chief mod (hooks/register.tsx)

Phase 0 proved on this machine (cos-spike mod, 2026-10-16): `$.mcp.call('ccd_session_mgmt', 'list_sessions', {...})` works with no prompt; `$.http.fetch('http://127.0.0.1:<port>/...')` works; `$.prompt.submit` from a `$.clock.after` timer starts a new turn in an idle session; `$.session.id()` returns the CLI session id. The `ccd_session_mgmt` tool names and arguments are the ones the desktop app lists (`list_sessions`, `get_session`, `list_events`, `send_message`, `archive_session`).

- **Becoming the Chief.** The `/chief` skill marks the session. The mod hooks `prompt.submit`; when the text starts with `/chief` (or the skill `chief-of-staff:chief` runs), it stores `chief:session = <its session id>` in `$.store`, ensures the app server runs (`$.process.run` `python <root>/server/app.py start`), posts `/api/mod/hello`, and opens the Chief pane (`$.ui.open`, id `chief-of-staff`). It opens the console URL in the browser only when the `open_console` setting is true (0.5.0). Only one Chief per computer: a new `/chief` in another session is refused while the Chief still holds the role, which means it polled the inbox in the last 60 s and its session is not archived. The mod checks `/api/health` before it claims, and the server refuses a second `/api/mod/hello`, so two sessions at once cannot both win. A refused session gets no persona, server start or inbox loop; its model is told which session is the Chief. A Chief that loses the role (a server restart race) shows a toast, clears `chief:session` and gets a notice turn saying so. The Chief's session is marked `isChief` by its desktop id or its CLI id, so it never shows as a session of its own.
- **Persona without `prompt.compose`.** The desktop app's built-in `cc-plugin-sec-default` mod skips plugin `prompt.compose` hooks (seen on 2026-12-02). Where no compose hook has run, the persona rides as context on the `/chief` prompt. After a compaction of the Chief's main conversation (a `session.compact` that returns messages, any trigger but `precompute`), the next prompt carries the persona again, once (0.12.1).
- **Persona.** In the Chief's session the mod adds one `prompt.compose` section (scope `session`) with the body of `agents/chief.md`, every `{name}` replaced by the `chief_name` setting (cleaned as in Settings, default "Chief"). The same file also works as `claude --agent chief-of-staff:chief`, where the name is Chief.
- **Inbox loop.** `$.clock.after` loop: long-poll `GET /api/mod/inbox?wait=25`. `prompt` -> `$.prompt.submit({ text })` (queues a turn; never folded into a running one). For `archive`, `reply` and `stop` the mod reads the session again and follows its `actions` map (plan-a.md section 5.8): a desktop archive with D goes by `$.mcp.call('ccd_session_mgmt', 'archive_session', ...)`; a desktop reply with D by the desktop tool chain; a reply without D, and every cli or bg reply, by `$.session.send` to the `cliId`; a bg stop by `claude stop <bgId>` after a fresh busy check. `no` is reported as `refused` with the note; `app` on a console item is `unsupported`. Report each with `/api/mod/result` and an `outcome`. A refused or failed call is never reported as success: only `done` is `ok`. `handedOff` (the mod asked the Chief to do it with its own tools) is pending, and the mod posts a second, final result when the Chief's own call finishes. Back off 2 s doubling to 30 s when the server is down.
- **Exactly once.** Prompt items the mod took and did not acknowledge go back after 60 s, at most 3 deliveries. Action items (`archive`, `reply`, `stop`) are never put back once taken; the server waits for the mod's result. An archive or stop that was never delivered expires after 120 s with outcome `expired` ("The Chief did not get to it within two minutes, so nothing was archived." or "...so nothing was stopped."). A taken item with no result after 600 s, and a `handedOff` item with no second result after 300 s, get outcome `expired` with "It may have run. Check the session." A real result that arrives after that is still published, with `late: true`. A second real result for the same id is not published.
- **Replies.** `turn.complete` with `agentId === undefined` and `reason === 'answer'` in the Chief's session: strip the confirm line, post `/api/mod/reply`. `turn.start` and `turn.complete` post `/api/mod/busy`.
- **Sending and stopping.** `$.session.send` gets `to` as the bare CLI id (the session's `cliId`), never a session name. The mod reads `claude agents --json` rows by `sessionId` (and `name` for its own start dedupe). A background row is `{ "pid", "id": "d8d55fa2", "cwd", "kind": "background", "startedAt", "sessionId": "<full uuid>", "name": "<exact --name>", "status": "busy" | "idle", "state": "working" | ... }`. After `claude stop <id>` the row leaves the list (it shows only with `--all`), so the session is no longer live.
- **`cos_act` tool (the model's only way to act).** Input `{ "action": "archive" | "stop" | "reply" | "open" | "start", "id"?: "local_... | cli_... | bg_...", "text"?: str, "reason"?: str, "cwd"?: str, "title"?: str, "model"?: "haiku" | "sonnet" | "opus" }`; only `action` is required by the schema, and the mod refuses every action except `start` without an `id` ("Give the session id from cos_sessions."). There is no `confirmed` input: only Jay confirms. `text` is the reply's exact words or the new session's task; `cwd`, `title` and `model` are for `start` only. Result `{ "ok": bool, "outcome": ActionOutcomeKind, "detail": "...", "needsJay"?: "..." }`, where `ActionOutcomeKind` is `done | refused | failed | needsConfirm | opened | handedOff | unsupported | expired` and `ok` is true only for `done` (`expired` comes only from the server). `needsJay` says what Jay must do, for example "Archive it in the Claude app." or "Say yes to stop it while it works." The mod runs the same router for `cos_act` and for console items, follows the session's `actions` map (a `no` is `refused` with the note word for word), and refuses every action in a turn that another session's message started.
- **`cos_act lead` (0.11.0, team lead mode).** Input `{ "action": "lead", "id": "local_... | cli_... | bg_...", "template": "push_pr" | "auto_fix" | "fix_ci" | "address_reviews" | "update_branch" }`. The mod writes the message itself from fixed words and the session's fresh `pr` (read with maxAge 0): only the PR number and up to 3 failing check names, cleaned to plain characters, are filled in. `text` is ignored. Each template checks the PR first and refuses when the PR does not call for it (`push_pr` with an open PR, `fix_ci` with nothing failing, `address_reviews` without CHANGES_REQUESTED, `update_branch` unless `mergeState` is BEHIND or DIRTY or `mergeable` is CONFLICTING, `auto_fix` when it is on). Because no outside words reach the message, `lead` runs in any turn, a notice turn too. Limits: one lead message per session per 10 minutes; at most 2 `fix_ci` rounds per session and PR, after which it refuses with `needsJay` naming the check. A desktop session gets it through the app's `send_message` (`$.mcp.call`), else by CLI id through `$.session.send` after `tool.check` for `SendMessage`: allow sends, ask and deny refuse. Every message says "do not merge". The `chief_autonomy` setting `relay` refuses every `lead`. Each call writes an `act: lead <id> <template> <outcome>` line to mod.log. The limits live in memory and start over when the mod reloads.
- **Tool for the model.** Register a tool `cos_sessions` (no input, or `{ id }`) that returns `GET /api/sessions` compacted (id, title, state, stateReason, summary, needsAction, parentId, live, lastActivityAt), so the Chief answers "what needs me" without reading transcripts. Since 0.9.0, a desktop session with a `prNumber` also has `pr`, read from the app's `ccd_pr` `get_status` through `$.mcp.call`: `{ number, url, state, draft, checks: { passing, failing, pending, failingNames } | null, review, mergeable, mergeState, inMergeQueue, autoFix, readAgo }`, or `null` when the app has no bound PR or the read failed with no earlier one. A list answer reuses a read up to 60 s old; `{ id }` always reads again. Each read times out after 4 s.
- **Chief pane (0.5.0).** In the Chief's session only. `ui.render` on `{ component: 'Pane', requestId: 'chief-of-staff' }` draws the roster from `GET /api/sessions`, read every 5 s into the `$.state` value `chief-of-staff.pane` (shape `pane-1`, type `ChiefPaneView`), the Chief and out-of-view sessions left out, sorted as `cos_sessions` sorts. Row buttons follow the session's `actions` map (no map: Ask and Reply only). Ask, Reply, Archive and Stop call `$.prompt.fill` with a plain request that names the session by title and id; they never submit and never act. Jay sends the request with Enter, so its origin is `composer` and the turn is trusted. Open posts `/api/sessions/<id>/open` at once. `ui.render` on `AbovePrompt` shows "N sessions need you" with a Show button while N > 0. `/chief-pane` (`$.command.register`) opens the pane again. 0.6.0 draws the pane as the console's HUD (hooks/look.ts holds the colors and builds the session graph Svg, desktop only) and, unless `chief_theme` is false, gives the Chief's session the ember look with `$.theme.set` (makeColors, dark only) and a `Backdrop` scene. `ui.render` on `AssistantMessage` (0.5.1) hides every `[[confirm: yes | no]]` line of the Chief's replies. Since 0.10.0 it draws no buttons under the reply and the `$.state` value `chief-of-staff.ask` is gone: those buttons sent the label with `$.prompt.submit({ asUser: true })`, which arrives with a plugin origin, counts only as a press, and auto mode refused actions after it. The Chief asks in the app's next-step box instead (`mcp__ccd_turn__wrap_up` with `ask` and two reply `actions`). A press there reaches `prompt.submit` with `origin.kind = "composer"`, the same as typing (spike S3, 2026-12-02), so it is a typed yes.
- **voice-replies.** voice-replies 1.7.0 skips speaking when `HOME\run\server.json` has `chiefSessionId` equal to its session's id. The Chief's speech comes only from the voice daemon.

## 7. SSE stream (`GET /api/stream?k=`)

Events (`event:` name, `data:` JSON). Snapshot on connect. 15 s heartbeat comment. `id:` counter with a 500-event ring for `Last-Event-ID`.

| Event | Data |
|---|---|
| `snapshot` | `{ "sessions": GET /api/sessions body, "chat": [ChatMessage], "voice": VoiceStatus, "chief": {...} }` |
| `sessions` | same as `GET /api/sessions`, sent when anything changed |
| `activity` | `{ "id": "local_...", "kind": "pulse" }` the transcript grew; or `{ "kind": "message", "from": "local_...", "to": "local_..." }` one session messaged another; or `{ "kind": "chief", "to": "local_..." }` the Chief read or acted on a session |
| `chat` | `ChatMessage` |
| `voice` | `VoiceStatus` |
| `level` | `{ "rms": 0.42 }` |
| `partial` | `{ "text": "close the dp1" }` |
| `action` | `{ "actionId": "...", "ok": bool, "outcome": ActionOutcomeKind, "detail": "...", "pending"?: true, "late"?: true }`. `ok` is true only for `done`. `pending: true` comes only with `handedOff`, which is not final. `expired` is sent only by the server. `late: true` marks a real result after the server already sent `expired` for that id. |
| `notify` | `{ "id": "...", "sessionId": "local_...", "kind": "you" \| "done" \| "stale", "text": "Plan PRO-921 is waiting on your vendor name decision." }` |
| `jev` | `{ "id": "msg_...", "decision": JevDecision }` Jev's advice for one of Jay's messages, sent when it is ready (rules at once, a model within `jevTimeoutMs`). |
| `chief` | `{ "connected": bool, "sessionId": "local_..." \| null, "cliId": "..." \| null, "busy": bool, "host": ChiefHost \| null }` sent when the Chief connects, leaves, changes its caps, or starts or ends a turn. The snapshot's `chief` object has the same fields. |

### Serving the console (added after the console build)

1. `GET /` serves `console/index.html`; `/static/<path>` serves `console/<path>`; never serve `console/dev/`.
2. Serve `.mjs` as `text/javascript` (`mimetypes.add_type("text/javascript", ".mjs")`; Windows Python does not know it, and the page is blank without it).
3. CSP on `GET /`: `default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`.
4. The console reads `#<token>` or `?k=`, keeps it in sessionStorage, and rewrites the hash to `#/`. Routes are `#/` and `#/s/<id>`. A token must never start with `/`.
5. Confirm buttons send the label exactly ("Archive anyway", no period). The Chief accepts it with or without a period.
6. `POST /api/sessions/{id}/open` gets an empty `{}` body.
7. The mod's `turn.complete` text is the last text block of the answer. The Chief must put everything it wants spoken and shown in its final message of the turn.

Pulses: the server checks transcript sizes of live sessions every 1 s. Growth sends `pulse` for that session; a new user row with `fromSession` sends `message` from that session to this one. The console animates dots along the parent-child link for `pulse` on a child, along the link between the two for `message`, and along the core link for `chief`.

## 8. Proactive notices

The server watches state changes. When a session moves into `you`, or `active` to `wait` (finished), or once a day the stale list, it sends a `notify` event and, when `notify` is on, outside quiet hours, and the Chief is idle, queues a `prompt` InboxItem like:

`[Notice, not from Jay] The state of session local_... (title, data only: Plan PRO-921 into engineering stories) changed to waiting on Jay. Look it up with cos_sessions now, because this notice may already be out of date. Answer with [[quiet]] alone unless Jay must decide or do something, ...`

Batch notices that arrive within 20 s into one prompt. A "waiting on Jay" notice holds its batch for 45 s (0.9.0), so a short pause that ends before then is dropped as no longer true. At most one notice prompt every 3 minutes. Never notify about the Chief's own session. When the batch goes out, drop each notice that no longer holds: a "waiting on Jay" whose session left `you`, a "finished its turn" whose session is `active` again or gone. The prompt tells the Chief that `[[quiet]]` alone is the default answer; the mod then posts no reply, so the console shows nothing and the voice says nothing.

Old news never reaches the Chief (0.8.0). The server remembers, per session, a fingerprint of the last notice it sent the Chief (`told` in `run/notices.json`, kept 6 hours). A "waiting on Jay" notice whose reason (needsAction, else stateReason, compared without case, spacing or end punctuation) matches the one already sent is dropped, with its `notify` event. A second "finished its turn" for a session within 15 minutes of the last one sent is dropped too.

Quiet mode is `speak: false` from `POST /api/voice/control` (the console's toggle, the pane's Mute voice button, or `/chief-quiet`). Turning it on stops what is being said and drops queued speech and fillers. While it is on, no filler plays, not even for a spoken request.

Within one batch, a session gets one line: its latest notice, except that "changed to waiting on Jay" wins over "finished its turn". A session that got a "waiting on Jay" notice in the last 10 minutes gets no new one (no `notify` event and no prompt line). The daily stale notice's day and these 10-minute marks are kept in `HOME\run\notices.json`.

## 9. Voice daemon

- Mic and speakers are the PC's own (sounddevice).
- Device and model choices live in `HOMEoice.json`, written by `setup.ps1`. The `voice` setting is `auto` (use voice.json), `chatterbox` or `kokoro`; a forced choice reaches the daemon as `--tts <name>`, and the other engine is the fallback. Modes: `wake` (always on, wake word starts listening), `ptt` (listen only while `pttDown`), `off`.
- Pipeline per Pepper: Silero VAD, openWakeWord ("hey chief" model; a stand-in model or sherpa-onnx keyword spotting until it exists), faster-whisper on CUDA (CPU fallback), echo cancellation with half-duplex fallback.
- After the wake word, record until VAD end-of-speech (max 30 s), transcribe, post `final`.
- Speech: Chatterbox on CUDA by default, Kokoro as fallback, sentence by sentence, first audio as soon as the first sentence is ready. Hearing the wake word while speaking stops the speech (barge-in) and posts `spoken` with `ok: false`.
- Strip markdown before speaking (the Chief should not write any). Never read code blocks or URLs aloud; say "I've put the link on screen".
- Post `status` on every state change and `level` at most 10 times a second.

## 10. Console

Build `docs/mockup.html` for real: same layout, tokens and type. Control center graph (in-view sessions; the Chief as the core; parent-child links; animated dots from `activity` events; hover card with title, state, stateReason, summary; click opens the page view). Roster with state filters and the "N older sessions" row. Chief panel (orb tied to `VoiceStatus` and `level`, toggles for wake word, speak replies and push-to-talk with a hold-to-talk button, chat with confirm buttons, typed input). Page view (`#/s/<id>`: transcript with paging, reply box that posts `/reply`, Open in app, Ask Chief about it (sends "Tell me about <title>."), Archive and Stop with the confirm flow). Every button follows the session's `actions`: `yes` shows it, `app` shows "Archive in the app" or "Reply in the app" (these open the Claude app), `no` hides it and the page shows the note. A server with no `actions` map (0.2.2 and older) keeps the old behavior: reply, archive and open for `local_` sessions only. Toast for `notify` events. Reconnect SSE with backoff 2 s doubling to 30 s and show "Reconnecting" in the header. Respect `prefers-reduced-motion`. Works at 1280 to 2560 wide and degrades to one column under 720.

## 11. Jev (server/cos/jev/)

Jev advises the Chief before it acts: whether it handles a console or voice request itself or starts a new session, which model that session uses, whether the work runs in the background, and roughly how long it takes. Research and the baseline spec: issues #31 and #33.

- **Flow.** `Server.say` builds a `Request` (text, source, the sessions in view without the Chief, the Chief's repo). `rules.quick` answers in under 20 ms; its `filler` goes on the `ack` job at once. One worker thread then runs `Jev.advise`, which asks the configured model within `jevTimeoutMs` (default 800) and falls back to the rules answer on any error or timeout. The prompt is queued only after that, so prompts keep their order. Words in Jay's request ("use opus", "do it yourself", "in a new session") always win and mark `override`.
- **Providers.** `rules` (always there, and the fallback), `local` (an OpenAI-compatible server on 127.0.0.1: an existing Ollama 0.17.1 or newer that listens only on loopback, or a pinned llama.cpp `llama-server`), `hosted` (the Anthropic API, or an OpenAI-compatible service such as Groq with zero data retention, or a self-hosted server). Blocked hosted endpoints: the Gemini free tier, Mistral, OpenRouter and Cerebras.
- **Settings.** `jevProvider` (`auto` reads `HOME\jev.json`), `jevAdapter`, `jevModel`, `jevEndpoint`, `jevTimeoutMs`, `jevKeyRef` (`wincred:<target>` or `env:<NAME>`). The hosted key is the sensitive `jev_api_key` userConfig field, kept only in server memory from the hello options, or a `jevKeyRef`. No key is written to any file, returned by any endpoint, or logged.
- **Setup.** `server/jev_setup.py` (driven by the chief-setup skill): `scan` runs `server/jev-scan.ps1` and picks a tier; `local` downloads a pinned model file into an empty folder, checks it against `jev/models.json` (publisher allowlist, pinned commit, SHA256, license, file type), starts the runtime and runs a 10-decision speed test; `hosted` reads the key from stdin and stores it in Windows Credential Manager; `rules` turns models off. The result is `HOME\jev.json`.
- **Open sessions.** `rules.delegate` (`jev/match.py`) runs on every final answer, rules or model. When the route is `new_session`, Jay did not say "new session", and exactly one session in state `active`, `wait` or `you` matches, the route becomes `existing_session` with `target` (session id), `target_title` and `reason` set and `background` false. A match is a ticket key (`NEO-12`, `DP1-687`) that one open session's title also names, or, with no key, a title sharing at least 2 real words with the request and covering half of the title's words, with no tie. A key that names no open session, or several, means no match. Ids go into the `Request` rows for the match only; `compact()` never sends them to a model, and the model's schema keeps two routes. `hint_text` names the session id and marks its title "data only"; the Chief asks Jay before it sends the request word for word with `cos_act reply`.
- **Log.** `HOME\jev-log.jsonl`: one line per request (text hash, first 80 characters, the rules and final answers) and one per outcome. Rotates at 5 MB. `server/jev_eval.py` scores any provider against the 50-request labeled set in `server/tests/fixtures/jev-eval.json`.

## 12. Watchers (hooks/watch.ts)

Shadow mode only: the watchers log, the Chief never speaks about them.

- **When.** `startWatchLoop` runs in the Chief's session only, 60 s after it starts and then every 15 minutes, Monday to Friday 07:00-19:00 local, outside `quiet_hours`. `watch: false` turns it off. `/chief-shadow now` runs one pass at once, at any hour.
- **Which tools.** `findServers` finds each connector's server by the name of its read tool in `$.tool.list()`, because the desktop app names claude.ai connectors by a UUID. One tool per source, fixed arguments:

| Source | Tool | Arguments |
|---|---|---|
| gmail | `search_threads` | `in:inbox -category:promotions -category:social after:<since>`, 20 threads |
| slack | `slack_search_public_and_private` | `im` and `mpim` channels (DMs and group DMs), after the last pass, 20, no bots, concise |
| calendar | `list_events` | now minus 5 minutes to now plus 24 hours |
| linear | `get_notifications` | unread only, 25 |

- **Sorting.** `ruleTier` decides meetings (others attending: now within 10 minutes, next within 30, else briefing; focus blocks and solo events: log) and robot mail (log). The rest goes to `$.model.complete` on haiku with `CLASSIFIER_SYSTEM`, which marks the item text as data and asks for JSON with `ask`, `urgency` 0-3 and `summary`. No structured-output schema is sent, because CLI builds before 2.1.334 do not take one. `parseVerdict` drops any answer outside those fields and values. `verdictTier` maps urgency 3/2/1/0 to now/next/brief/log; a Linear priority notification moves one step up. At most 20 items go to the model per pass; the rest wait.
- **Stored.** `chief:shadow`: the last 300 `ChiefShadowEntry` values (`id`, `source`, `kind`, `title` up to 80, `url`, `at`, `decidedAt`, `tier`, `why`, `ask`, `urgency`, `summary` up to 120 with links and emails removed, `mark`). `chief:watch-seen`: the last 2000 item keys (a calendar key includes its tier, so a meeting is logged again as it gets closer). `chief:watch-since`: the time of the last pass; the first pass looks back 2 hours.
- **Shown.** `/chief-shadow` gives counts by tier for the last 24 hours and the last 10 entries that are not log. The pane shows the last 8 under "Would have told you", with Right and Wrong buttons that set `mark`.
