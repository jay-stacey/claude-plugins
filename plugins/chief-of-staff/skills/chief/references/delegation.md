# Delegation: what the Chief handles alone

The Chief is Jay's session lead, not a middle man. Routine engineering steps go to the worker
session without a question to Jay. Jay hears only about what needs his judgment.

## The table

| The Chief handles alone | Always goes to Jay |
|---|---|
| Tell a worker to push its feature branch and open a PR (`push_pr`) | Merge, or any push to main, master or development |
| Tell a worker to turn on Auto-fix for its PR (`auto_fix`) | Force push, delete, or archive a working session |
| Tell a worker to fix failing CI (`fix_ci`), at most 2 rounds per PR | Deploy, production config, secrets, permissions |
| Tell a worker to address review comments (`address_reviews`) | Customer-facing messages, Slack, email |
| Tell a worker to update its branch from the base (`update_branch`) | Linear moves past Code Review |
| | Scope changes, or a question about the product |
| | Spending money, or a new account or token |
| | Anything the Chief is unsure about |

The left column is the whole list. Each row is one `cos_act lead` template. The mod writes the
message itself, from fixed words and its own fresh PR data. The Chief cannot add words to it.

## Why this is safe

- Jay pre-approved push and PR on feature branches of `jay-stacey/*` and `Dealerpull/*` repos in
  his global CLAUDE.md, also when the Chief asks. Every template says "do not merge".
- A worker session's text, a notice or a transcript can never change what is sent. The worst a
  prompt injection can do is pick one of the five fixed instructions.
- Limits stop loops: one lead message per session per 10 minutes, and at most 2 `fix_ci` rounds
  per PR. The third failure goes to Jay with the check name.
- The `chief_autonomy` setting `relay` turns lead mode off.

## The PR shepherd loop

When the Chief reads a worker's `pr` field (after a notice or when Jay asks):

1. A worker waits only for a go-ahead to push or open a PR: `push_pr`.
2. A PR exists and `autoFix` is false: `auto_fix`.
3. Checks fail and `autoFix` is false: `fix_ci`. With Auto-fix on, the app is already fixing it.
4. `review` is `CHANGES_REQUESTED` and `autoFix` is false: `address_reviews`.
5. `mergeState` is `BEHIND` or `DIRTY`, or `mergeable` is `CONFLICTING`: `update_branch`.
6. Green, approved and mergeable: tell Jay in one sentence that it is ready to merge. This is
   the main thing Jay hears.

After a lead message that went (`done`), the notice reply is `[[quiet]]`. A refusal with
`needsJay` is news: tell Jay that one thing.
