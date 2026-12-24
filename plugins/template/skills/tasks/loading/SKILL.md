---
name: loading
description: Use when finding out why a skill didn't load, wasn't opened or loaded when it shouldn't have, such as "why didn't the X skill load?" or "you never opened X", or fixing the cause so it can't happen again.
---

# Find out why a skill didn't load

1. **Read the session, not your memory of it.** Name the skill, the session and the first step the skill covered. Claude Code keeps each session at `~/.claude/projects/<folder>/<session id>.jsonl`, or under `CLAUDE_CONFIG_DIR`, and the running one's id is in `CLAUDE_CODE_SESSION_ID`. Run [the session reader](scripts/session.py) on it, from this skill's folder:

   ```sh
   python3 scripts/session.py show <transcript> <plugin>:<skill>          # its listing, the user's prompts, when it was opened
   python3 scripts/session.py show <transcript> <plugin>:<skill> --calls  # and every tool call, to find the first step it covered
   python3 scripts/session.py instructions <transcript>                   # the rules the session always had
   ```

   A subagent has its own transcript, listing and opened skills; `show` prints where each is. Codex keeps sessions under `$CODEX_HOME/sessions/`: read there what its instructions listed and when it read the `SKILL.md`.
2. **Match the evidence to a cause.** One miss can have several.

   | The session shows | Cause | Fix |
   | --- | --- | --- |
   | Not listed, and the project doesn't select its plugin | Selection | Select the plugin, or move the rule to one the project selects |
   | Not listed or older text, though the publisher has it | The plugin's pin, or a session older than the pin | None if the pin moves by itself and the session predates it; otherwise the tool that moves pins |
   | Not listed, at a pin that has it | The manifest or frontmatter | The publisher; its package checker should catch it |
   | Listed without its description, or with it cut | The client's listing budget | Fewer or shorter descriptions, or a larger budget set by the tool that starts the client |
   | Listed in full, and the description doesn't name the step | Description | Its moments, as [template:writing](../../conventions/writing/SKILL.md) says |
   | Listed in full and matching, and other skills were opened only for earlier work | The agent didn't look again | The always-on rule on when to open skills: add it where it's missing, reword it where it was missed |
   | A trigger on a file or tool should have loaded it, and the work went another way, such as files written by a shell script | The trigger | The tool that owns it |
   | Opened, then the session was compacted or a subagent did the work | Its text wasn't in that context | The rule on opening skills, or the subagent's brief |
   | Opened before the step, and not followed | Not a loading fault | The skill's wording |
   | Loaded on work it doesn't cover | Description too broad, or wrongly always-on | The qualifier that keeps it quiet, or on demand |

3. **Prove the cause** before fixing it: run the miss as it was, then with only the suspected cause changed, at least three times each, and more when the miss comes back only sometimes. Give every run the plugins at the versions that session loaded, its always-on rules and its listing budget, and count only a run that reached the step. Read each run's `--output-format stream-json --verbose` output with `show`. If the miss doesn't come back, you haven't found the cause.
   - **For a listing or description**, give a fresh session an ordinary task in that moment, as step 5 of [template:new-skill](../new-skill/SKILL.md) says.
   - **For a miss partway through a session**, replay it. Give each run its own disposable clone of the project, with no remote, at the commit the session was on, holding the worktrees and uncommitted changes the session had by then. Cut the transcript at the first step the skill covered, moving each repository and worktree root it used, and resume the copy in the clone with edits allowed there and the user's own settings and MCP servers off. Keep every run's output outside the clones. Repeat with a second wording of the message. Codex has no such replay: report that the cause is unproven there.

     ```sh
     python3 scripts/session.py cut <transcript> <line> <runs>/<run>-copy.jsonl --move <repository root> <clone>
     cd <clone>
     claude -p "<the user's next message>" --resume <runs>/<run>-copy.jsonl --fork-session --no-session-persistence --system-prompt-snapshot off --append-system-prompt-file <always-on rules> --plugin-dir <plugin> --settings '{"skillListingBudgetFraction": <its budget>}' --setting-sources project --strict-mcp-config --permission-mode acceptEdits --allowedTools Skill --disallowedTools Agent WebFetch --max-turns 12 --output-format stream-json --verbose > <runs>/<run>.jsonl
     ```

     `<runs>` is an absolute path.

4. **Fix the cause for every skill it can reach**, not only the one that was missed. Look first for a rule, an open item or a merged fix that already covers it, and extend that. Change a skill as [template:update-skill](../update-skill/SKILL.md) says. Mark a skill always-on only when no description can name its moment, and state the characters it adds to every session. File what only a tool can prevent in that tool's tracker, with the miss as its acceptance case.
5. **Rerun the proof on the fix**, with a moment that must leave the skill unopened when you changed a description. Report the cause with its evidence, the counts before and after, what you didn't test, and when sessions get the fix: once the pin moves and they restart.

## Check

Check that the cause was read from the session, that at least three runs each side of the fix reached the step and the miss came back less often after it, that the fix sits with the cause's owner, and that whatever an instruction can't guarantee is filed with the tool that can.
