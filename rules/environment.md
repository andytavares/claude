# Environment

Use what the user's environment has. Never assume that a tool, plugin, skill or MCP server is installed or connected. Skills and rules name a capability from this table, never a tool. When a step needs a capability, use the first provider that is present. When none is present, use the fallback and say so in one line.

| Capability | Providers, in order | Fallback |
| --- | --- | --- |
| Questions | The `AskUserQuestion` tool | Write each question in the reply, with the recommended answer first. Stop and wait. |
| Tracker | A connected issue-tracker tool (MCP), such as Linear or Jira | Ask the user to paste the ticket. |
| Code host | The host's CLI on PATH: `gh` (GitHub), `glab` (GitLab), or another | Push the branch. Print the URL that `git push` returns, and ask the user to open the PR. |
| CI | The CI's CLI on PATH (such as `bk`), or the code host CLI (`gh pr checks`, `gh run view --log-failed`) | Ask the user for the log of the first failing job. |
| Docs source | A connected documentation tool (MCP), such as Context7 | WebFetch or WebSearch of the official docs. |
| Ship | The `/steward` command of Claude Code. Only the user can type it, so the skill ends with the line that asks for it. | Finish as without `--ship`, and say why in one line. |
| Publish | The `Artifact` tool. Load the artifact design skill first when the skill list has one. Then a connected artifacts tool (MCP), such as `claude-artifacts`. Read its page guide first. | Write a Markdown file to the glossary directory (the `glossary` skill). Print its path. |
| Saved page state | The `db` capability of the publish provider. Declare it for the page as the provider says: with `claude-artifacts`, publish a new page first, then call `declare_capabilities` with `{"db": {}}`. | In the Markdown file of the publish fallback, write each item as a `- [ ]` checkbox. |
| Read a published spec | The `Artifact` tool, `read` action | Ask the user to paste the spec or give a file path. |
| Code search | The `LSP` tool when it is active, then an index the repo has (such as `.codegraph/` with `codegraph explore`) | `git grep -n -w` on the name and on a key literal. |
| Run and capture the app | The `run` skill and a connected browser tool (such as Playwright) | Start it as the repo's docs say. If you cannot capture it, write "not captured" and why. |
| Chat | A connected chat tool (MCP), such as Slack | Leave chat out and say so. |
| Calendar | A connected calendar tool (MCP), such as Google Calendar | Leave meetings out and say so. |
| Tasks | Terminator's Vault, through its CLI: `termctl vault-task` with `list`, `get`, `create`, `edit`, `complete` or `reopen`. Add `--json` to read the answer, and `--help` for the flags. Without `termctl`, the same tools are on its MCP server: `list_vault_tasks`, `create_vault_task` and so on. An older Terminator has neither. There, use `termctl extension-command run` with `terminator.task-vault.command.task-vault:` plus `add-task`, `list-tasks` or `complete-task`; it can't edit or reopen, so add a new task instead of reopening one. | Keep the items as a checklist in the skill's output file, and say so. |
| List artifacts | A connected artifacts tool (MCP), such as `claude-artifacts` | Leave artifacts out and say so. |

## Ship mode

A skill that opens a PR takes `--ship`. Remove it from the arguments before you read them. After the draft PR is open, run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/run.sh" "${CLAUDE_PLUGIN_ROOT}/scripts/ship_preflight.py"`.
- Exit 0: end the report with this line and nothing after it: Type /steward to start the watch.
- Exit 1: add one line to the report with what it printed, and finish as without `--ship`.

## Terms

- **PR**: a pull request or merge request on the code host.
- **Ticket**: an item in the user's tracker. Never write a tracker's product name in a PR or commit unless the user does.
- **Config directory**: `$CLAUDE_CONFIG_DIR`, default `~/.claude`. The user's `CLAUDE.md` and `rules/` are there.
- **Default branch**: run `bash "${CLAUDE_PLUGIN_ROOT}/scripts/default-branch.sh"`. It prints `<remote> <remote>/<branch>`, for example `origin origin/main`. It picks `origin`, then the branch's upstream remote, then the only remote. With `--remote` it prints only the remote. Never assume a remote named `origin` or a branch named `main`.
- **Worktree**: create it in `.claude/worktrees/<name>` at the repo root. First add `.claude/worktrees/` to `.git/info/exclude` if it is not there, so the worktree never shows as untracked.
