---
name: plugin-scope
description: Use when deciding whether something is a standard at all, or adding, changing, moving or reviewing a rule, skill or standard in a standards publisher, to decide which publisher, plugin and skill own it and whether it holds everywhere it loads.
metadata:
  covers-files: ["plugins/*/skills/*/*/SKILL.md"]
  loads-on: {write: plugins/acme/skills/conventions/tides/SKILL.md}
  not-on: {write: .claude/skills/tides/SKILL.md}
---

# Plugin scope

Owns where a rule is published, which skill holds it and what each plugin may hold.

- A standard holds conventions and tasks. Anything that changes how the agent runs, such as stopping processes, reloading plugins, choosing lanes, merging or moving pins, belongs in the agent's tooling, and deterministic behaviour in code: that tooling's, or a publisher's own check script.
- Put a rule in the publisher that owns its subject: a language's in its repository, how agents work in tommystandards/agent, branching, commits, review and landing in tommystandards/dev, requirements and design in tommystandards/design, documentation in tommystandards/documentation, and how standards are made in plugin-template. Rules for any employer go in `work`, and for the current employer only in the private `company`.
- Put a rule in the skill whose subject it is, as its `Owns …` line names it, never in one chosen because it loads often. When that skill doesn't load at the right moment, change its description. When an `Owns …` line claims more than its skill's subject, narrow it.
- Put in a plugin only rules, examples and links true everywhere it loads. A generic plugin, such as `design`, `dev`, `documentation`, `agent` or a language's, may say another plugin or the agent's tooling can add something. Rules for your own projects go in `personal`, and for one project in the plugin only its own repositories select, or in its `AGENTS.md` where it has none.
- Before settling on a generic plugin, ask what the project, employer or person whose work raised the rule needs beyond it, such as its own tools, places to look or people to tell. When there is something, publish both in the same piece of work: the general rule in the generic plugin, and in the specific one a skill that applies it by name and holds only what it adds, or lines that do so in the `AGENTS.md` of a project without a plugin. Have the generic plugin load wherever the variant applies: list it in the specific plugin's marketplace `dependencies` when every project that selects that plugin should have it, and otherwise have the project select it. Say which you chose and why, unasked.
- Put a framework's conventions in a plugin in its language's repository, and create a new repository only for a subject no publisher covers.

```text
SeaORM conventions -> a seaorm plugin in tommystandards/rust.
"Give a value from a fixed set a type, not a string" -> rust:code-style, not rust:domain-design, whose enums model the domain.
"Never kill a process by a pattern matching your own shell" -> the agent's tooling, not a skill.
"Link the product owner's PRD" -> work, not design.
"Label and remove workarounds" -> dev:workarounds, and tjentic:upgrades applies it to Claude Code and Codex.
```

## Check

Check that it is a convention or task, not the agent tooling's behaviour; that it sits in the publisher and the skill owning its subject; and that it, with its examples and links, holds everywhere its plugin loads, and that a generic home came with a stated answer on whether the work that raised it needs a specific variant too. Check that a variant names the general skill and repeats none of it, and that the general skill's plugin loads wherever the variant applies and nowhere it isn't wanted.
