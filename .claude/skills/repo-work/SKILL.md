---
name: repo-work
description: How to change this repo with few tokens and few mistakes. Use before adding or editing skills, agents, scripts, tests, workflows or shared files here.
---

# Working on the repo

**Set up once:** `pip install -r requirements.txt` and `git config core.hooksPath .githooks`. The hook stops private data
before it is committed.

**Read little**
- Start from `python tools/brief.py --agent YOUR_ID`. Search with `rg` first, then open only the lines you need.
- Load one skill at a time. Open `references/` only when its step comes up.
- Let scripts do sums, layouts, checks and logs. Do not work them out in the chat.

**Change little**
- On shared local compute, use `docs/AI_COORDINATION.md` to claim exact paths before editing. Check unread messages at checkpoints; use `coord guard` before handoff. A claim is advisory, not permission.
- Find what already exists and extend it. Shared PDF, Excel and format code is in `design-language/scripts/house.py`.
- Make the smallest change that finishes the task. No spare options, no copies of a rule: link to the one place.
- Values that change with time go in JSON, not in code.
- Keep `SKILL.md` under 100 lines. Move detail that is seldom needed to `references/`.

**Prove it**
- Add a test for each new behaviour. While fixing, run only what failed:
  `python -m unittest tests.test_skills -k NAME`. GitHub runs everything on the pull request.
- Look at a rendered page or slide after any change to layout.
- Say what you ran and what you did not.

**Hand over**
- Commit titles say what changed for the firm; they become the session log. No client or company names in them.
- Send a compact local handoff/review request where connected; otherwise use a PR comment. Update your own file in `notes/`, release your claim, then push. Work that is not pushed is lost.

**New skill:** `.claude/skills/<name>/SKILL.md` with `name` and `description`, and `scripts/`, `references/`, `examples/` only
if needed. Add it to the table in `README.md` and to `catalog/skills.json`. **New agent:** `.claude/agents/<name>.md`, listing its skills. Examples use
made-up data only.
