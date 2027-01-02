---
name: naming
description: Use when naming or renaming a skill or plugin, or reviewing a skill's or plugin's name.
metadata:
  covers-new-files: ["**/SKILL.md", "**/.claude-plugin/plugin.json"]
  loads-on: {create: plugins/acme/skills/conventions/tides/SKILL.md}
  not-on: {write: plugins/acme/skills/conventions/tides/SKILL.md}
---

# Skill and plugin names

Owns how a skill or plugin is named.

- Name a skill with one plain word for what it covers, such as `migrations` or `naming`. Hyphenate only when one word can't say what the skill covers or can't tell it from a sibling, such as `plugin-scope`, or `code-style` beside `code-excerpts`.
- Name a plugin by its subject, a single word where one covers it, and the main plugin of a repository named `standards` for its organisation. The plugin manifest's `name` is the namespace; leave it out of each skill name.
- A rename follows [template:update-skill](../../tasks/update-skill/SKILL.md).

```text
tjentic, published from tjentic/standards, not standards.
personal:migrations, not personal:migration-baselines.
personal:replacements, not personal:one-cutover.
template:plugin-scope, not template:scope.
rust:code-style beside rust:code-excerpts, because `code` alone can't tell them apart.
```

## Check

Check that each skill name is one plain word, or hyphenated only where one word can't say what it covers or tell it from a sibling, and that the plugin name is the subject's plain word, or the organisation's name in a repository named `standards`.
