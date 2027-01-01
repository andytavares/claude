---
name: implement
description: Implement a brief or spec. Plans and orchestrates, delegates the building to `at:worker` subagents, ends in a PR.
disable-model-invocation: true
argument-hint: "[--ship] [briefs/<id>.md | spec path | spec URL | ticket key | quick ask]"
model: inherit
---
Work: $ARGUMENTS

`--ship` in the arguments: follow "Ship mode" in `rules/environment.md`.

If the argument is a path, read it; it is the brief or spec. If it is a published spec URL, read it as `rules/environment.md` says; it is the spec. If it looks like a ticket key, read the ticket through the tracker capability, including comments and linked issues. Otherwise it is the ask, and a size-S brief in your head is enough.

If the brief or spec has open questions (an "Open questions" section, or items marked open, TBD or unresolved), ask the user each one through the questions capability in `rules/environment.md` before you start any other step. Ask up to 4 per call, with the recommended answer as the first option, marked "(Recommended)". Treat each answer as part of the spec. Start the plan only when every open question has an answer or the user defers it.

Work in a git worktree. If you are not in one, use the existing worktree for this work, or create one as `rules/environment.md` says. Run `git fetch` first and create a new worktree from the remote default branch (from `default-branch.sh`, called `<default>` below). In an existing worktree, pull its branch, and merge the default branch if it has commits from more than 3 hours ago that the branch lacks. A worktree location in the prompt or in the repo's `CLAUDE.md` replaces this default.

## Plan

If the brief does not say `needs /at:interview` and you can state the diff in one sentence, say the sentence, skip the survey and the workers: write the failing test, make it pass, commit, then go to Prove.

Run the `at:survey` skill on the brief first. Read the files the brief names and their callers. Write the plan as a numbered list of units, each one a change a worker can make in one sitting without seeing the others: the files it touches, the Reuse and Shape lines from the survey it needs, the test it writes first, and the command that proves it. Units that must touch the same files are one unit. Order them by dependency. Keep the list as short as the work allows.

If the brief says `needs /at:interview` or a unit cannot be written without a decision the brief does not make, stop and say which decision. Do not guess it.

## Build

Before launching any worker, do the shared setup once yourself: install, build, anything every unit's checks need. Workers never rebuild or reinstall while another worker's checks are running.

Delegate each unit to the `at:worker` subagent, with the unit's text as its whole brief, the glossary directory path (get it by running the `glossary` skill) when that directory exists, plus the repo's lint and test commands, scoped to what the unit touches. Each brief ends with a time box ("report within 20 minutes with what you have").

Checks in a brief are targeted, never whole-suite: the tests for the files the unit touches, run once. Never a loop that runs every test on its own, and never a repeated run.

Launch independent units in one message so they run concurrently; launch dependent ones after their dependency reports back. Brief each worker precisely the first time. When a worker reports, take its result; do not redo its work.

A worker that reports a failing check gets one relaunch with the failure text added to its brief. A second failure comes back to you: fix that unit yourself, in this session.

A worker that has not reported by its time box, or says it is waiting on its own background work, gets one message asking for its report now.

When a unit's checks pass, commit it on the feature branch in the repo's convention, one commit per unit, so Prove sees the work in `<default>...HEAD`.

## Prove

1. For a large or complex change, run the `at:code-review` skill once, as `at:code-review <default branch> <the brief or spec path or URL>` when the work has one, and wait for its report. Fix the `Against the spec` list too. Skip it for trivial work. If its first line counts fewer files than the diff has, review the missing files yourself. Fix each finding in this session; do not relaunch workers for review findings. Commit the fixes. Do not review again after the fixes.
2. Run precommit checks once until every exit code 0, or fix until it is. After a fix, rerun only what the fix touches, then the full command once more.
3. Run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/hooks/clean-gate/gate.py" report <default>..HEAD` once and fix what it lists. It also covers files edited through Bash, which the edit hook does not see.
4. Blast radius, as the operating rules say. For each file in `git diff --name-only <default>...HEAD`, code-search its path, its basename and the names it changes. List every consumer outside the diff, including CI steps and jobs. For each consumer, run the check that exercises it, or find the CI job that ran it on this branch, and keep the link. Where a sibling consumer does setup for the same input, such as a login and a pre-pull, copy all of that setup, not part of it. Each consumer with no run goes under "Not verified" in the PR, marked BREAKING when it can fail.

## Ship

Commit anything Prove changed, then open a draft PR through the code host (`rules/environment.md`). The body uses the PR format in `rules/writing.md`.

## Rollout

If the ask names a rollout checklist, this work is one of its steps. Update that checklist with the new PR, even when none of the cases below is true. Keep the id of each step, because the saved ticks use it. Otherwise decide whether to make one.

Make a rollout checklist when merging this PR does not put the work in production by itself. That is when at least one of these is true:
- More than one PR has to merge, in this repo or another, including a PR that can't be opened yet.
- Someone has to run, click or set something before or after the merge, such as a migration, a secret, a flag or an install. A step that every release of the repo needs counts too.
- Two things have to happen in a fixed order.

Look for these in the plan, the consumers from Prove, the repo's README and deploy docs, and its CI config. If none is true, make no checklist, and put this line in the report: No rollout steps: merging the PR ships it.

1. List every step from the merge to production, in the order they must happen. The merge is a step.
   - Each command is exact and ready to paste. When a value is known only later, give the command that finds it.
   - Run each read-only command first. Put `[UNVERIFIED INFORMATION]` in `expect` for each command you could not run.
   - A step is the user's when it needs their sign-in or approval, or can't be undone. An agent can do the rest. Its `prompt` holds the goal, the folder, the commands in order, the expected output and what to do otherwise, because that agent knows nothing about this work. The page adds how to tick the step.
   - A PR that can't be opened yet is an agent step. Its prompt starts with `/at:implement`.
   - Never put a secret on the page. Say where it is kept.
2. Copy `${CLAUDE_SKILL_DIR}/rollout.html` to a temporary directory. Fill in its `<title>` and its data block, and change nothing else. The title is `Rollout: {ticket key, or the repo's name}, {feature}`. `ask` is the user's own words, shortened if long.
3. Run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_SKILL_DIR}/check_rollout.py" <page>`. Fix each line it prints, and run it again until it exits 0.
4. Publish the page with icon `checklist`, through the publish and saved page state capabilities in `rules/environment.md`. The page already has its design. Then put its URL in `url` and publish again, so the agent prompts name it. With only the publish fallback, write the same fields as Markdown, one checkbox per step. End each agent prompt with the file's path and the box to tick.

The checklist is the only list of these steps: do not record them in another tool too. It is private to the user, so its URL goes in the report and not in the PR.

## Report

Finish with the PR URL, and the checklist URL when there is one. Then the short report CLAUDE.md asks for: what was done, what was skipped, what differs from the plan.
