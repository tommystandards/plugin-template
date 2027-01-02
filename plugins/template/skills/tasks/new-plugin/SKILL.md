---
name: new-plugin
description: Use when creating a TJentic plugin, inside an existing publisher or as a new publisher repository, and listing it in the marketplace.
metadata:
  covers-new-files: ["**/.claude-plugin/plugin.json"]
  loads-on: {create: plugins/acme/.claude-plugin/plugin.json}
  not-on: {write: plugins/acme/.claude-plugin/plugin.json}
---

# Create a plugin

1. **Decide its purpose and audience** in one sentence: what it is for and where it loads, whether everywhere, at any employer, at the current employer only, in your own projects, or with one stack or framework. Apply [template:plugin-scope](../../conventions/plugin-scope/SKILL.md) to every rule you plan for it, and move a rule that doesn't hold everywhere it loads to that setting's plugin.
2. **Choose its home**: `plugins/<plugin>/` in the publisher that owns its subject, or, only for a subject no publisher covers, a new repository named `<plugin>`, or `standards` for the plugin named for its organisation, such as `tjentic` in `tjentic/standards`. Name the plugin as [template:naming](../../conventions/naming/SKILL.md) says.
3. **Lay it out.** Create `plugins/<plugin>/.claude-plugin/plugin.json` and `plugins/<plugin>/.codex-plugin/plugin.json` with the same `name` and `description`, each listing `"skills": ["./skills/conventions/", "./skills/tasks/"]`, then make each skill with [template:new-skill](../new-skill/SKILL.md). Open the README and `AGENTS.md` with the purpose sentence.
4. **For a new repository**, copy from an existing publisher what every publisher has: the plugin-template CI caller, the Renovate preset, both clients' settings selecting `template`, and a default-branch ruleset requiring the CI check.
5. **List it** once it is on its publisher's default branch, in the marketplace's `plugins.toml`, the one list projects select from and both hosts install from: its repository, `path` (`plugins/<plugin>`), `dependencies`, and `match` patterns only where file names identify it, as that repository's guide to adding a plugin says.
6. **Check it** as [template:new-skill](../new-skill/SKILL.md) says, and check that a fresh session in a repository that selects it lists its skills.

## Check

Check that the README states one purpose and audience, every rule holds wherever the plugin loads, both manifests agree, the checker passes and the marketplace lists it.
