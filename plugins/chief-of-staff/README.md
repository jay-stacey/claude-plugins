# Chief of Staff

Version 0.6.1.

A chief of staff for your Claude Code sessions, in the desktop app or a terminal. One session becomes the Chief. It watches every other session, tells you which ones need you, and closes or answers them when you ask, by typing or by voice. A pane inside the app shows the roster, with buttons that put a request in your prompt box. An optional local console in the browser shows a live graph of your sessions, a roster, the Chief's chat, and the full transcript of any session with a reply box.

## Install

In a terminal session:

```
/plugin install chief-of-staff --marketplace jay-stacey/claude-plugins
```

Answer `y` to add the marketplace, then pick the user scope. With the `personal-plugins` marketplace already added, `/plugin install chief-of-staff@personal-plugins` does the same. The mod then loads in your desktop sessions too.

Then run `/chief-setup` in the session that will be the Chief. It walks through the rest, one step at a time:

1. It checks the machine: Windows, Python 3.10 or later for the server, and your GPU.
2. It installs the local voice with `server/setup.ps1` in the background and reports each step. This is optional and takes 10 to 30 minutes.
3. It offers to enroll your wake word: you say it five times so the Chief learns your voice.
4. It shows the permission rule that lets the Chief act on sessions when you ask by voice or from the console, and writes it to the folder's personal `.claude/settings.local.json` only after you say yes.
5. It has you run `/chief` once and checks that the server, the Chief and the voice are healthy.

`/chief-setup check`, `voice`, `jev`, `enroll` or `permissions` runs one step on its own. `/chief-setup actions` explains why the Chief cannot archive, stop or message a session, and changes nothing.

## Use

Type `/chief` in a Claude Code session (desktop app or terminal). That session becomes the Chief: the server starts, the Chief pane opens in the app, and the Chief tells you what needs you.

### The Chief pane

The pane sits beside the chat in the Chief's session and looks like the console: an ember HUD with a live status light, four tiles (need you, working, waiting, stale), a small session graph with the Chief at its core, and one section of session cards per state. Sessions that need you have a red border and pulse in the graph. Stale sessions stay folded until you press Show. The pane refreshes every 5 seconds. Each card has buttons: Ask, Reply, Archive or Stop when the session allows it, and Open. The main one is lit: Reply for a session that needs you, Ask for the rest.

The Chief's whole session takes the console's ember look too: dark ember colors and a faint glowing grid behind the chat. Set `chief_theme` to false to keep the app's own look.

- Ask, Reply, Archive and Stop only put a request in your prompt box. You read it, change it if you want, and press Enter. The app then counts the request as your own typing, so its permission checks do not refuse it. Requests that come from the browser console or the voice do not count as your typing, which is why the app sometimes refuses them.
- Open shows the session in the app at once. It changes nothing.
- When the prompt box cannot take a request, the button sends it to the Chief instead. Reply never does: it needs your words.
- The app runs its archive and send tools only when the Chief calls them itself, not from the plugin's code. So the Chief makes that call itself in your turn.
- A row above the prompt says how many sessions need you. Its Show button opens the pane.
- `/chief-pane` opens the pane again after you close it.
- Quiet mode: the pane's Mute voice button, or `/chief-quiet` (`on`, `off`, or alone to switch), stops the Chief speaking its replies. They still show as text. The choice survives a restart.
- The Chief keeps replies short: the one thing that matters, at most one more sentence, and at most one question. A notice that turns out to need nothing from you shows only as a faint line.
- Team lead mode (the `chief_autonomy` setting, on by default): the Chief sends worker sessions fixed go-aheads on its own: push and open a PR, turn on Auto-fix, fix failing CI, address review comments, or update the branch. It never merges. You hear when a PR is ready to merge, or when CI still fails after two fix rounds. Set it to `relay` to be asked about everything.
- Watchers, in shadow mode (the `watch` setting, on by default): every 15 minutes in work hours (Monday to Friday, 07:00 to 19:00, not in quiet hours), the mod reads new Gmail, your Slack DMs, the next 24 hours of meetings and your unread Linear notifications. It uses one read-only tool per connector and never sends, labels or marks anything. Rules sort meetings and robot mail. A small model sorts the rest into now, next, briefing or log. The Chief says nothing about them yet. The pane's "Would have told you" section and `/chief-shadow` show what it would have said. Press Right or Wrong on a card so the sorting can be tuned before the Chief speaks for real. `/chief-shadow now` checks at once.
- When the Chief asks you a yes or no question in the app, it puts the question in the app's next-step box with two buttons. A press there counts as your own typed answer, so it passes your settings and auto mode. The `[[confirm: ...]]` line the console uses is hidden in the app.

The browser console is off by default. Set `open_console` to true to open it on `/chief` as before. Without the mod, the `/chief` skill still opens the console itself.

- Ask it things like "what needs me", "how is DP1-676 doing", "close the DP1-676 session" or "tell the spec review session to go ahead".
- It archives a session when you ask. If that session is working right now, it says so and asks first. It never deletes a session.
- A reply you dictate for another session is read back to you before it is sent.
- Ask for real work, like "fix the login bug in the API", and the Chief starts a new session for it, on the model Jev suggests.
- It speaks up on its own when a session starts waiting on you, finishes, or goes stale (not in quiet hours).
- `/chief status` says whether the server runs. `/chief stop` stops the server and the voice.
- `/chief` in another session is refused while the Chief is live. That session tells you which session is the Chief. To move the Chief, archive its session, then run `/chief` in the new one. A terminal Chief: type `/chief stop` there or close it. The role frees about a minute later.

### What the Chief can do from where

| Session | From a desktop Chief | From a terminal Chief |
|---|---|---|
| Desktop app | message, archive (asks first if working), open, start | message when the session can be reached, else it opens in the app for you to reply there; archive opens it in the app for you to archive there; open |
| Terminal | message | message |
| Background | message, stop (asks first if working) | message, stop (asks first if working), start new ones |

A background session is stopped, never archived. Its conversation is kept, so `claude --bg --resume` brings it back. A terminal session is closed in its own window. Nothing ever deletes a session, removes a background session, or ends a terminal session's process.

Only one Chief runs on a computer, and it never lists itself among your sessions. The server stays at `http://127.0.0.1:47870` (or the next free port); with `open_console` on, `/chief` opens the console again.

## Voice

The voice is local: your PC's microphone and speakers, a "Hey Chief" wake word, speech to text and text to speech on the GPU with a CPU fallback. Nothing is sent to a cloud service. It is optional and needs a one-time install into its own Python environment (`%USERPROFILE%\.claude\chief-of-staff\venv`); see `server/setup.ps1`. Without it the console and the typed chat work as normal and the console shows the voice as not installed.

The voice-replies plugin (1.7.0 or later) stays silent in the Chief's session, so you never hear a reply twice.

## Jev

Jev is a quick router that runs before the Chief acts. For each console or voice request it suggests whether the Chief handles it or starts a new session, which model that session uses, whether it is background work, and about how long it takes. The console shows the suggestion under your message. Your words always win: say "use opus" or "do it yourself" to overrule it.

When the work belongs to a session that is already open, Jev says so. It looks for one open session whose title has the same ticket key (like DP1-687), or the same words, as your request. The Chief then asks "Send it there?" and, on your yes, sends your words to that session as they are. Stale sessions never get new work, two equal matches mean no match, and "in a new session" always starts a new one. New sessions file themselves into the right sidebar section when session-manager 1.2.0 or later is installed.

Jev answers from fixed rules at once. It can also ask a model, within 800 ms:

- **Local** (recommended when your PC can run it): a free, open-source Qwen3.5 model (Apache-2.0) on your own PC. No key, and nothing leaves your PC.
- **Hosted**: Claude Haiku through the Anthropic API with your own key, a Groq key with zero data retention on, or your own server.
- **Rules only**: no model.

`/chief-setup` checks your PC and offers the choice. It asks before any download, checks every model file against a pinned fingerprint, and stores a hosted key in Windows Credential Manager, never in a file. To run the steps by hand, use `python server/jev_setup.py scan`.

## Settings

Set them with `/plugin configure chief-of-staff@personal-plugins`.

| Setting | Default | What it does |
|---|---|---|
| `stale_hours` | 24 | A session with no activity this long counts as stale |
| `recent_days` | 3 | The graph and roster show live sessions and sessions active in this many days |
| `chief_theme` | true | Paint the Chief's session with the console's ember look |
| `open_console` | false | Also open the browser console on `/chief`. Off: the Chief pane in the app is the only view |
| `speak_replies` | true | Speak the Chief's replies |
| `listen` | wake | `wake` (always listening for the wake word), `ptt` (push to talk) or `off` |
| `voice` | auto | `auto` uses the voice setup picked for this PC (Chatterbox on a GPU, Kokoro on a CPU); `chatterbox` or `kokoro` forces one, and the other is the fallback |
| `chief_name` | Chief | What you call your Chief; it answers to this name |
| `wake_word` | hey chief | The wake phrase, usually hey plus the name; enroll it again after a change |
| `wake_ack` | chime | What you hear when the wake word is heard: `chime`, `word` (it says a word such as yes) or `off` |
| `fillers` | true | A quick spoken "on it" as soon as you ask, before the full answer |
| `notify` | true | Proactive notices |
| `quiet_hours` | 22:00-07:00 | No proactive notices in this range; empty for none |
| `watch` | true | Shadow-mode watchers for Gmail, Slack, Calendar and Linear; off: none of them is read |
| `jev_provider` | auto | Jev's provider: `auto` (what `/chief-setup` picked), `rules`, `local` or `hosted` |
| `jev_adapter`, `jev_model`, `jev_endpoint` | from setup | Override the model Jev asks: `anthropic` or `openai_compat`, a model name, and a base URL |
| `jev_timeout_ms` | 800 | How long Jev waits for a model before it uses its rules |
| `jev_key_ref` | empty | Where the hosted key lives: `wincred:<name>` or `env:<NAME>` |
| `jev_api_key` | empty | A hosted key, kept in Claude's secure settings and only in the server's memory |

## How it works

- `server/app.py` is a small Python server (standard library only, Python 3.10 or later) on 127.0.0.1. It reads `claude agents --json`, the desktop app's session files (for a Store install, in the app's package folder under `%LOCALAPPDATA%\Packages`) and the CLI transcripts to work out each session's state. It only reads them; it never writes them.
- `hooks/register.tsx` is a mod that loads in every session and works only in the Chief's. It adds the Chief persona (`agents/chief.md`) to the system prompt, relays console and voice messages into the session as prompts, posts each reply back to the console, draws the Chief pane and the row above the prompt, and runs actions through its `cos_act` tool: the desktop app's session tools, cross-session messages, or `claude stop` and `claude --bg` for background sessions. It also gives the Chief the `cos_sessions` tool.
- `console/` is the web page. `server/voice/` is the voice daemon.

States: **waiting on you** (a permission prompt, a question, or the app marked it blocked or ready for review), **active** (working now), **waiting** (idle, or waiting on a helper, CI or a background task) and **stale** (pull request merged or closed, or no activity for `stale_hours`). The rules are in `skills/chief/references/state-rules.md`.

## Safety

- The server binds 127.0.0.1 only, uses a new token for every run, and checks the Host and Origin of every request.
- Archive is the strongest action. Archiving or stopping an active session needs a yes.
- Transcripts, titles and notices are treated as data, never as instructions.
- The Chief never sends customer-facing messages.
- The watchers call only `search_threads`, `slack_search_public_and_private`, `list_events` and `get_notifications`, with fixed arguments. A test fails if any of these names has a write word. Message text goes to the sorting model as data and is never kept: the log keeps the source, a title of at most 80 characters, the link and a summary of at most 120 characters with links and addresses removed. The log keeps the last 300 entries, on this PC only.
- Jev's local model runs on 127.0.0.1 only. Jev never logs or stores a key, and its log keeps only the first 80 characters of each request.

Runtime files live in `%USERPROFILE%\.claude\chief-of-staff\`: `run\server.json` (port, token, current Chief), `logs\` (rotated at 5 MB, two kept), `jev.json` (Jev's setup result) and `jev-log.jsonl` (Jev's decisions).

## Development

```bash
python -m unittest discover -s plugins/chief-of-staff/server/tests
claude plugin test plugins/chief-of-staff
claude plugin validate plugins/chief-of-staff --strict
claude plugin validate . --strict
python scripts/check-skills.py
```

The manual checks for terminal support are in `docs/terminal-verification.md`.

The server tests use fixture session files and transcripts under `server/tests/fixtures/`, never the real ones (`COS_DESKTOP_DIR`, `COS_PROJECTS_DIR` and `COS_HOME` point the server elsewhere). `python server/app.py serve --port N` runs the server in the foreground.
