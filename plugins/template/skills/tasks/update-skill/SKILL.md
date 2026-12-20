---
name: update-skill
description: Use when changing, moving, renaming or removing a skill in a TJentic plugin, including its description, rules or links.
---

# Update a skill

1. **Read the plugin's purpose** in its README, and the whole skill.
2. **Place each changed rule** by [template:plugin-scope](../../conventions/plugin-scope/SKILL.md): a rule or example true in only some settings the plugin loads in goes to that setting's plugin.
3. **Keep one home.** Search every publisher for the rule's subject, change the skill that owns it, and make the others link to it.
4. **Rewrite, don't append.** Fold the change into the existing text, rewording, trimming or adding an example, and add a line only for a new requirement, as [template:writing](../../conventions/writing/SKILL.md) says. Update the Check and examples to match.
5. **Re-describe when it loads.** When the change moves what the skill covers, or touches its description, rewrite the description and test it in both hosts, as step 5 of [template:new-skill](../new-skill/SKILL.md) says.
6. **Move, rename or remove in one cutover.** Update the README table, both manifests if a folder changes, every skill and publisher that names it, found with `git grep`, and the marketplace's `dependencies` when a rule moves to another plugin. Name a renamed skill as [template:naming](../../conventions/naming/SKILL.md) says, replacing the old name outright.
7. **Check it** as [template:new-skill](../new-skill/SKILL.md) says.

## Check

Check that every changed rule and example holds everywhere its plugin loads, that the change was folded into the existing text, that a changed scope or description was re-tested in both hosts, that it lives in one skill and is linked elsewhere, and that no file in any publisher still names a moved or removed skill.
