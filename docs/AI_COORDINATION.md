# Local AI collaboration — without model calls

## What this provides

A small stdlib-only CLI lets multiple running assistants on the **same local compute and same Git clone** coordinate in separate worktrees. It stores compact, structured advisory messages and time-limited voluntary file claims in a SQLite WAL database under the Git common directory, `scs-coord-v1/mailbox.sqlite3`. Git does not track that directory; there is no server, remote API, API key or model invocation.

A peer gets only its unread packets, one by default. Local polling sleeps when idle. The receiving agent can choose to reason with a bounded packet and inspect just the evidence it needs. AI reasoning, code changes and semantic review still cost tokens/compute. A message never executes a command, authorizes a business action, merges a PR or proves review happened. Agent/session labels are self-reported by trusted local processes, not authentication. The mailbox is not confidential tenant storage or a security sandbox.

## Setup

Use one clone on the owner's computer with local Codex/ChatGPT CLI and Claude Code sessions, or two assistants in a shared Linux/macOS workspace. From a clean reviewed main, use separate worktrees:

```sh
git worktree add -b chatgpt/demo ../scs-chatgpt main
git worktree add -b claude/demo ../scs-claude main
```

Both worktrees must contain this implementation. Run commands from each worktree, with an explicit actor and unique stable session label. Different clones/machines or hosted sessions do **not** share the database. They use GitHub PRs/notes until LucyOS provides authenticated transport. Do not copy a live SQLite WAL database to a network drive or synchronize it through Git.

## Minimal lifecycle

In the ChatGPT worktree:

```sh
python -m scs_design.coord --actor chatgpt --session chat-01 claim task-docs --path docs --ttl 900
python -m scs_design.coord --actor chatgpt status
```

The claim atomically checks path overlap (including parent directories). Other sessions can read the same files but cannot claim the same writable scope through the CLI. Renew during long work. If a process crashes, its claim expires and can be recovered; the old holder must not keep editing. Claims are **cooperative**, not filesystem locks.

In the Claude worktree, peer waits locally:

```sh
python -m scs_design.coord --actor claude inbox --wait 60
```

ChatGPT requests a narrow review:

```sh
python -m scs_design.coord --actor chatgpt send --to claude --task task-docs --key docs-review-01 --kind REVIEW_REQUEST --summary "Check setup clarity against CLI flags" --next "Review only changed documentation" --evidence file:docs/AI_COORDINATION.md --path docs/AI_COORDINATION.md
```

A packet includes a numeric message ID, baseline Git SHA, task, sender, recipient, kind, short summary and next action, sanitized references and paths. Commit/push or use an accessible worktree before requesting review; a message points at evidence, it does not synchronize file contents. Use the precise source revision of the result under review: pass `--baseline FULL_COMMIT_SHA` to the receiver's review command when its own HEAD differs.

Claude reads the referenced file/diff and sends a REVIEW with the exact received ID and baseline. Use `--position SUPPORT`, `CHALLENGE` or `UNCERTAIN`; a challenge supplies a testable counterexample in the summary, evidence and one next action. Example command (replace the example ID and SHA with the received ones):

```sh
python -m scs_design.coord --actor claude send --to chatgpt --task task-docs --key docs-review-answer-01 --kind REVIEW --reply-to 1 --position CHALLENGE --baseline FULL_COMMIT_SHA --summary "Setup example omits prerequisite branch" --next "Clarify reviewed main prerequisite" --evidence file:docs/AI_COORDINATION.md
python -m scs_design.coord --actor claude ack 1
```

The original author uses `inbox`, then `triage 1` (using the review target's ID). A challenge is DISPUTED; stop the contested edit, run the discriminating check, fix or report to owner. SUPPORT gives AGREED_PENDING_VERIFICATION, **never PASS or approval**. UNCERTAIN requires more evidence. Each directed result/review request accepts one independent review; send another request for a different independent reviewer or revised result. No votes override contrary evidence.

`ack ID` means delivery received; only the intended recipient may acknowledge. Read does not auto-ack, so a crashed session can recover unread packets. `--key` makes exact retries idempotent; changed content requires a new key. A result or blocker includes evidence and next action. No credentials, client details, real amounts, claims or private reasoning in packets.

Before commit/handoff:

```sh
python -m scs_design.coord --actor chatgpt --session chat-01 guard task-docs
python -m scs_design.coord --actor chatgpt --session chat-01 renew task-docs --ttl 900
python -m scs_design.coord --actor chatgpt --session chat-01 release task-docs
```

Guard checks tracked and untracked dirty files plus changes committed since the claimed Git baseline. It refuses paths outside the claim. It does not enforce OS write permissions or block Git automatically. Release after testing and handoff, not before edits finish. Use separate branches and PRs; owner alone decides merge.

## Token and data efficiency

- Only read `AGENTS.md`, one needed skill, `tools/brief.py --agent NAME --local-only` and unseen relevant packets. Remote fetch only at deliberate sync points; avoid asking a model to poll Git.
- `status` returns unread count and up to ten active claims, with at most three paths per claim; `status --task ID` expands one claim. `inbox` returns one targeted packet by default. Wait is one blocking CLI call bounded to 300 seconds, with a 200 ms local poll. Idle coordination uses no model calls.
- Bounded summary (320 chars), next action (160 chars), up to eight evidence pointers and twenty repo paths, compact JSON on stdout. No full transcript, prompt history, copied logs, model thoughts or artifact contents. Store evidence as Git revisions/path references and use deterministic scripts to verify. Data classes and business artifacts stay outside this mailbox.
- A packet ID and sender-scoped retry key prevent duplicate messages; recipient acknowledgments preserve crash recovery. Local claim leases expire; short queries never load the full history.
- No background model wakes automatically. A connected assistant checks at task boundaries or a local human watches. Do not run an uncontrolled always-on model loop.
- The mailbox is disposable coordination history, not a canonical business database. When closing the repo pilot, finish all claims and preserve any needed sanitized decisions on PRs/notes, close all clients, then remove the local `scs-coord-v1` directory if desired. No automatic retention purge in v1; periodically retire the closed pilot rather than keeping private material there.

## LucyOS integration boundary

LucyOS already has `lucy-envelope/1`, native canonical task claims, `agent-team-plan`, `agent-dispute`, evidence and authenticated review receipts. This local transport is explicitly **not** another AION scheduler, task registry, verifier or approval system. Before attaching it to LucyOS, map local task IDs to actual canonical AION tasks, named peers to authenticated principals, message references to sanitized evidence, Git baseline and review position to the existing envelope. Local labels/IDs are not AION identities or authorization. Do not import or trust arbitrary peer JSON as an authenticated review. Use native leases/approval/verification when that adapter exists, and switch off the local ownership mechanism for governed tasks.

For cross-host low-token communication, prefer that authenticated LucyOS bridge; GitHub PR comments and notes remain the safe durable fallback today. An actual hosted ChatGPT/Claude chat cannot be woken by this local CLI unless connected to a supported runner. No live provider connection is installed by this repo.

### Packet format (v1)

The compact JSON record stores `v`, `from`, `to`, `task`, `kind`, `summary`, `next`, `evidence`, `paths` and `baseline`; reviews add `reply_to` and `position`. The transport adds monotonic `id` and UTC epoch seconds `at`. Acknowledgment state and retry fingerprints are indexed separately. No model prompt or full logs are stored. Keep an event keyed to a single task; omit unnecessary evidence/paths rather than repeating material. For eventual AION transport, REVIEW_REQUEST corresponds to REQUEST with a review next action, while RESULT/BLOCKER/REVIEW require native canonical task and evidence validation.
