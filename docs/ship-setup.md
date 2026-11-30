# Ship mode setup

`--ship` on `/at:implement` and `/at:cone-of-shame` hands the draft PR to a Claude Code watch. The watch fixes failing checks, merge conflicts and review comments for up to seven days. You merge the PR yourself.

`./install.sh` checks each need below and prints a `ship mode:` line. When it says `ship mode: ready`, go to "Use it". Otherwise do only the steps it names. Run `./install.sh` again to check.

## One-time steps

1. Update Claude Code to 2.1.330 or later. Run `claude update`, then quit and start `claude` again. If `/ship` is still missing from the `/` menu, start it once more.
2. Install the GitHub CLI 2.63 or later from https://cli.github.com. Check with `gh --version`.
3. Sign in to github.com: run `gh auth login`. Check with `gh auth status --hostname github.com`.
4. Use git 2.38 or later. Check with `git --version`.
5. Choose auto mode for unattended watches. Press `Shift+Tab` in a session, or set `"permissions": {"defaultMode": "auto"}` in your user settings. In manual mode the watch waits at each prompt. In `bypassPermissions` mode no watch starts.
6. Remove each setting that install names. For a setting in managed settings, ask your administrator. Install looks for these:
   - `disableBundledSkills`
   - a `ship-local` or `steward` entry set to `"off"` under `skillOverrides`
   - `CLAUDE_CODE_DISABLE_SHIP`
   - a deny rule on `git push` or `git commit`, or an ask rule on `Bash(git *)`

   It reads your user settings, and the current repo's `.claude/settings.json` and `.claude/settings.local.json`.

## Use it

1. Run a skill with the flag: `/at:implement --ship briefs/my-brief.md`. It works as usual and opens a draft PR.
2. When its last line says `Type /steward to start the watch.`, type `/steward` yourself. Claude Code starts it only from a line you type, so a skill cannot do this step.
3. Check the watch: type `/tasks` and look for a task whose name starts with `/steward --tend`.
4. Keep the session open, the computer awake and the PR branch checked out. Do other work in another clone or worktree.
5. When Claude says the checks pass and the comments are answered, merge the PR yourself.

The plugin's Stop hooks skip watch turns. They already ran on the work before the PR opened.

## Stop a watch

- Type `/ship stop`, or press `Esc`. One press can end the watch.
- Switching branches, running `git push -u`, or `/clear` also ends it.

## Before you leave a watch alone

- The watch uses your `gh` and `git` sign-ins. Its pushes and replies show under your name.
- It runs code from the base branch and from other people's pushes to your branch, with your credentials. Run it only where you trust everyone who can merge to the base branch or push to your branch.
- Keep auto-merge off. To turn it off on a PR, run `gh pr merge --disable-auto <number>`.
- To see what the watch may do, type `/ship terms`.

## Optional: Claude Ship for the whole organization

This is separate from `--ship`, and the harness does not need it. An Owner turns on Code Review, PR Steward and Claude Approvals for a repository at https://claude.ai/admin-settings/claude-ship. It is billed to usage credits. It needs the Claude GitHub App and branch rules. See https://code.claude.com/docs/en/claude-ship.

## Sources

- https://code.claude.com/docs/en/ship-command
- https://code.claude.com/docs/en/ship-command-troubleshooting
