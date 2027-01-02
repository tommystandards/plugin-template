---
name: update-skill
description: Use when changing, moving, renaming or removing a skill in a TJentic plugin, including its description, rules or links.
metadata:
  covers-files: ["plugins/*/skills/*/*/SKILL.md"]
  loads-on: {write: plugins/acme/skills/conventions/tides/SKILL.md}
  not-on: {write: .claude/skills/tides/SKILL.md}
---

# Update a skill

1. **Read the plugin's purpose** in its README, and the whole skill.
2. **Place each changed rule** by [template:plugin-scope](../../conventions/plugin-scope/SKILL.md): a rule, example or link true in only some settings goes to that setting's plugin.
3. **Keep one home.** Search every publisher for the rule's subject, change the skill that owns it, and make the others link to it.
4. **Fold the change in.** Reword or trim the existing text, or add an example, adding a rule line only for a new or moved requirement, as [template:writing](../../conventions/writing/SKILL.md) says. Update the Check and examples to match.
5. **Re-describe when it loads.** When the change moves what the skill covers, or touches its `metadata` or description, rewrite its `metadata` keys, its proof and the description and test them in both hosts, as step 5 of [template:new-skill](../new-skill/SKILL.md) says.
6. **Move, rename or remove in one cutover.** Update the README table, both manifests if a folder changes, every skill and publisher that names it, and the marketplace's `dependencies` when a rule moves to another plugin. Name a renamed skill as [template:naming](../../conventions/naming/SKILL.md) says, replacing the old name outright.
7. **Check it** as [template:new-skill](../new-skill/SKILL.md) says.

## Check

Check that every changed rule, example and link holds everywhere its plugin loads, that no rule line was added but for a new or moved requirement, that a changed scope, key or description was re-tested in both hosts and `tj skills check` passes, that each rule lives in one skill and is linked elsewhere, and that no file in any publisher still names a moved or removed skill.
