---
name: writing
description: Use when writing, editing or reviewing any SKILL.md text, including its description, or checking a skill's length.
metadata:
  covers-files: ["**/SKILL.md"]
  loads-on: {write: plugins/acme/skills/conventions/tides/SKILL.md}
  not-on: {write: README.md}
---

# Writing a skill

Owns how a skill's text is written.

Write only the rules, in the fewest words. Keep a line only if it adds a constraint a competent agent would not follow anyway. State what to do. A prohibition critical enough to state is an invariant: enforce it in a check or the agent's tooling instead. Add an example or code snippet only where it says something in fewer words than prose. Reasons, sources and dates go in the commit and pull request, never the skill.

```text
Instead of: Don't add aliases, shims, fallbacks or old names.
Write: Replace the old name outright.
```

Write the `description` as the moments the skill loads in: `Use when`, then the agent's action in its own words, naming the commands it runs, the files and code it edits and the phrases the user says. Make it fire on everyday work in its subject, such as an ordinary helper function: cover every moment the body governs, including reviewing and choosing before any code exists, and end a list of examples with "or other …". Keep the qualifier, such as the language, that keeps it quiet on unrelated work. Put the key moment first, within 250 characters.

```text
Instead of: Use when modelling Rust values, newtypes, entities or aggregates.
Write: Use when writing, changing or reviewing any Rust function, method, struct, enum, trait or impl block, including small helpers.
```

## Check

Check that every line is an example, or a rule adding a constraint a competent agent would not otherwise follow, with no reason, source or date, and that the description names the agent's actions in the moments the skill applies.
