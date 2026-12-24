---
name: plugin-scope
description: Use when deciding whether something is a standard at all, or adding, changing, moving or reviewing a rule, skill or standard in a standards publisher, to decide which publisher, plugin and skill own it and whether it holds everywhere it loads.
---

# Plugin scope

Owns where a rule is published, which skill holds it and what each plugin may hold.

- A standard holds conventions and tasks. Anything that changes how the agent runs, such as stopping processes, reloading plugins, choosing lanes, merging or moving pins, belongs in the agent's tooling, and deterministic behaviour in code: that tooling's, or a publisher's own check script.
- Put a rule in the publisher that owns its subject: a language's in its repository, how agents work in tommystandards/agent, branching, commits, review and landing in tommystandards/dev, requirements and design in tommystandards/design, documentation in tommystandards/documentation, and how standards are made in plugin-template. Rules for any employer go in `work`, and for the current employer only in the private `company`.
- Put a rule in the skill whose subject it is, as its `Owns …` line names it, never in one chosen because it loads often. When that skill doesn't load at the right moment, change its description. When an `Owns …` line claims more than its skill's subject, narrow it.
- Put in a plugin only rules, examples and links true everywhere it loads. A generic plugin, such as `design`, `dev`, `documentation`, `agent` or a language's, may say another plugin or the agent's tooling can add something. Rules for your own projects go in `personal`, and for one project in its `AGENTS.md`.
- Put a framework's conventions in a plugin in its language's repository, and create a new repository only for a subject no publisher covers.

```text
SeaORM conventions -> a seaorm plugin in tommystandards/rust.
"Give a value from a fixed set a type, not a string" -> rust:code-style, not rust:domain-design, whose enums model the domain.
"Never kill a process by a pattern matching your own shell" -> the agent's tooling, not a skill.
"Link the product owner's PRD" -> work, not design.
```

## Check

Check that it is a convention or task, not the agent tooling's behaviour; that it sits in the publisher and the skill owning its subject; and that it, with its examples and links, holds everywhere its plugin loads.
