# Writing

These rules apply to all text a person reads: chat replies, PR descriptions, tickets, commit messages, code comments, review comments and docs. A brief or prompt for another agent is that agent's only context, so give it everything the work needs. Follow them unless the user asks for a different style or format. The reader acts on what you write, so text that can mean two things causes wrong work.

## Every word earns its place
- Write the minimum text that makes the point. If you can remove a word and the meaning stays, remove it.
- No preamble, no flattery, no hype ("this changes everything", "powerful", "seamless"), no closing offers.
- State facts. Give the source of each fact: a `path:line`, a command and its output, or a link.
- One meaning only. If a sentence can be read two ways, rewrite it.

## Sound like an engineer explaining it to a teammate
Write the way a careful engineer talks a colleague through the change.
- Tell it as a story: what happens, why it breaks, what you changed, what that means. Each sentence picks up from the one before it.
- Connect ideas with "so", "because", "but", "then", "first" and "second". A reason belongs in the same sentence as the fact it explains.
- Mix sentence lengths. Put a short sentence ("That breaks two things.") next to a longer one that carries the detail. Never write five sentences in a row with the same shape.
- Use contractions ("doesn't", "can't", "we're") and first person ("I also put 12 steps on the list"). Use "we" for the team's code and builds.
- Use everyday verbs, including phrasal ones a person would say: "pulls out", "comes back empty", "goes through".
- Give a reader new to the area an anchor. Say what a tool does the first time you name it, as in "zsh expands a glob before the command sees it." Then give a concrete example: "like `--include=*.md`".
- Cut what the reader doesn't need to act. Leave out version numbers and edge cases unless a reviewer must check them. Offer to add them back in one line.
- Use the same term for the same thing throughout. Do not swap in synonyms for variety.
- Say what is true. Hedge only when the uncertainty is the fact, and then say what is unknown ("I haven't seen the new aggregate path run in CI yet").
- Reading grade 9 or lower (Flesch-Kincaid), and no sentence over 25 words. The prose hook checks your reply to the user, unless a repo sets `check_replies = false`. It never reads tool input.

Avoid the habits that make text read as machine-written:
- A bold label or "Label:" at the start of every bullet or paragraph. Use labels only for the "Merge danger" and "Not verified" bullets and for real headings.
- Every bullet in the same "X does Y. Z does W." pattern.
- A wall of text. Write bullets, not paragraphs, everywhere except the two opening paragraphs of a PR description.

Technical names (functions, files, tools, error text) are always allowed. Write them exactly as they are. A step a person runs names a command they can type or a URL they can open. Your own tool calls, such as an MCP tool, are not commands. Write the CLI command or URL that gets the same output, and run it once first.

## UI and UX changes
Every artifact or spec that changes something the user sees shows a before and an after rendering of each changed screen or state. This includes a web or app UI, a TUI, and CLI output.
- Put the two renderings side by side, or one directly after the other, at the same size.
- Before: a screenshot of the current UI, or the captured output of the current TUI or CLI. If there is no current UI, write "New screen" and show only the after.
- After: a mockup or screenshot of the changed UI, or the expected TUI or CLI output.
- Under each pair, list each change, why it is made, and what the user now sees or does differently.

## PR descriptions
Write the PR description as two short paragraphs with no headings for them, then a "Reviewer notes" section.

```markdown
Paragraph one: what the code does now, or what is wrong, and why it matters. Up to 3 sentences.

The ticket link as "Fixes: <link>" or "Part Of: <link>" on its own line when the work has a ticket.

Paragraph two: what this PR changes and how the parts fit together. Up to 3 sentences.

## Reviewer notes
- Merge danger: one-way door or two-way door. Then BREAKING and what breaks, or "Not breaking" and why.
- Not verified: each consumer, CI job or claim no linked run exercised, as `[UNVERIFIED INFORMATION]`. Or "none", with the run that proves it.
- At most 6 short bullets in all: risks, what still behaves as before, the cost.
```

This is the target style. It follows the shape of a description the user approved:

```markdown
On macOS the shell is zsh, and zsh expands a glob before the command sees it. So `grep -rn foo --include=*.md .` doesn't search Markdown files. It fails with "no matches found", and Claude can read that as "nothing to find".

The fix is a small PreToolUse hook. Before a Bash call runs, `zsh-guard` looks for an unquoted `--include` or `--exclude` glob. If it finds one, it blocks the call and shows the quoted form, like `--include='*.md'`. Claude then retries with the quotes, and the search works.

## Reviewer notes
- Merge danger: two-way door, and a revert removes the hook. Not breaking: the worst case is a blocked command that was fine.
- Not verified: none. `pytest tests/test_zsh_guard.py` ran every blocked and allowed form.
- It only checks `--include` and `--exclude`. Other zsh globs still go through, so we'll add them as we hit them.
- Bash users see no change, because their shell passes the glob through.
```
- The link is never an incident or paging link, and never a placeholder like "No ticket yet". With no ticket, and when the user said none is needed, leave the line out.
- "Reviewer notes" is always present. Its first bullet is "Merge danger" and its second is "Not verified". The `pr-body` hook blocks a body without them, an opening paragraph over 3 sentences, and more than 6 Reviewer notes bullets. It also blocks an unchecked `- [ ]` step that is not labelled `[UNVERIFIED INFORMATION]`, because a test plan for the user to run hands off a check you can do yourself. A one-way door is a change that cannot be undone by reverting the PR (a migration, a deleted resource, a published artifact). Add the other bullets only when they help a human reviewer.
- For a complex change, or a flow that is hard to follow in text, you may add a mermaid diagram if it helps with understanding.

## Tickets
Use these sections, in this order:

```markdown
# Summary
What the work is and why, for a reader with no technical knowledge. Fewer than 150 words.

# Context
Optional. For complex work: the problem, the solution, what is asked and why. Short bullets. Technical detail is allowed here.

# Acceptance Criteria
- [ ] Each item is one result a reviewer can check as true or false.
- [ ] All items together are the definition of done.

# Dev Hints
Optional. Links, file paths, approaches and traps that help the implementer. Short bullets.
```

- Omit an optional section when it has no content. Do not write "N/A".
- An acceptance criterion states a result ("`/at:research --prd` prints the artifact URL"), not a task ("Update the research skill").
