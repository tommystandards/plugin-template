# Plugin template

Create a skill for a TJentic plugin with `template:new-skill`. In Claude Code,
invoke `/template:new-skill`. In Codex, select `template:new-skill` from the
skill picker. Give it the target repository and the task the skill should cover.
[Create a skill](plugins/template/skills/tasks/new-skill/SKILL.md)

A repository named `tommystandards/documentation` publishes the plugin
`documentation`. Its README skill is `documentation:repository-readme`.
The plugin manifest owns the namespace. The skill directory and the `name` in
its `SKILL.md` both use the task name.

Decide whether something is a standard at all, which publisher owns it, and
whether it holds everywhere its plugin loads, with `template:plugin-scope`.
Name a skill or plugin with `template:naming`, and write its text with `template:writing`.
Create a plugin with `template:new-plugin`, and change, move or remove a skill
with `template:update-skill`. When a skill didn't load when it should have, or
loaded when it shouldn't, find out why and fix the cause with `template:loading`.
[Plugin scope rule](plugins/template/skills/conventions/plugin-scope/SKILL.md) ·
[Naming rule](plugins/template/skills/conventions/naming/SKILL.md) ·
[Writing rule](plugins/template/skills/conventions/writing/SKILL.md) ·
[Create a plugin](plugins/template/skills/tasks/new-plugin/SKILL.md) ·
[Update a skill](plugins/template/skills/tasks/update-skill/SKILL.md) ·
[Find out why a skill didn't load](plugins/template/skills/tasks/loading/SKILL.md)

A new standard goes into the existing publisher repository that owns its
language or subject. A framework's conventions, such as SeaORM, SQLx or Tauri,
are a plugin inside its language's standards repository, listed in the
[tommystandards marketplace](https://github.com/tommystandards/marketplace/blob/main/plugins.toml)
with its `path`. Never create a repository for it.

## How a publisher is laid out

Every publisher repository has this one structure, and the check below enforces
it. Every plugin lives at `plugins/<plugin>/`, including a repository's main or
only plugin, so a skill's path has the same shape everywhere.

```text
<publisher>/
  AGENTS.md, CLAUDE.md, README.md
  plugins/
    <plugin>/
      .claude-plugin/plugin.json      lists skills/conventions and skills/tasks
      .codex-plugin/plugin.json       the same
      skills/
        conventions/<name>/SKILL.md   a rule set for one subject, written in full
        tasks/<name>/SKILL.md         a procedure that needs judgement
  src/<package>/                      the publisher's deterministic tools: checkers, generators
  tests/
  .github/workflows/
```

- The main plugin is named for its repository: `tommystandards/rust` holds
  `plugins/rust/`. There are two exceptions: `plugin-template` holds `template`,
  and a repository named `standards` holds the plugin named for its organisation,
  as `tjentic/standards` holds `plugins/tjentic/`. A framework, such as `diesel`,
  is another folder under `plugins/`.
- A skill is a convention (a rule work follows, which opens with `Owns …`) or a
  task (a procedure that needs judgement). Nothing else is a skill.
  Deterministic steps are code, in `src/<package>/` or a script beside a task,
  and anything that changes how the agent runs belongs in the agent's tooling.
- Skill names are flat: a family member is `errors-carriers`, not
  `errors/carriers`.
- Frontmatter holds only `name`, `description` and `metadata`. The `name` equals
  the skill's folder. `metadata` holds only `always-on`, `covers-files` and
  `covers-commands`. `always-on` is written `true` or `false`.
  TJentic puts a skill marked true in every agent's instructions, in Claude Code
  and Codex, subagents included. Neither client reads the mark itself, so without
  TJentic the skill loads only when an agent uses it. Mark only a short rule that
  must hold in every reply.
- `covers-files` and `covers-commands` say what a skill covers, each a string or a
  list of strings, none empty. TJentic, from the version that has
  [item 605](https://github.com/tjentic/tjentic/issues/605), puts the skill's text
  in front of an agent before the first step it covers. A skill marked always-on
  needs neither.
  - `covers-files` holds globs over a written file's path from the root of its Git
    repository, with `/` on every system. `*` stays inside one folder, `**`
    crosses folders, and there are no braces.
  - `covers-commands` holds the first words of a command, such as `git commit`.
    Options may stand between the words, and a word starting with `-` may stand
    anywhere later, as in `git checkout -b`.
- A `description` starts `Use when` and the agent's action, such as
  `Use when writing`, in at most 250 characters: Claude Code and Codex load a
  skill when the agent's moment matches it.
- Both manifests list the folders the plugin uses:
  `"skills": ["./skills/conventions/", "./skills/tasks/"]`. Claude Code adds
  listed folders to `skills/` and finds nothing nested otherwise, while Codex
  reads only the listed folders, so a missing entry is silently skipped.
- Every language has a `naming` convention, beside code-style, project-layout,
  domain-design, error-handling, testing, toolchain and dependency-selection.

## Set up a repository

Select contributor standards for a new or existing repository with the
`repo-standards` command. It reads the plugin list from the
[tommystandards marketplace](https://github.com/tommystandards/marketplace), so setup and CI
share one list. Run these commands from this template checkout or install the
command with `uv tool install .`.

```sh
uv run --locked repo-standards apply /path/to/project --workflow
uv run --locked repo-standards check /path/to/project --workflow
```

Pass `--select PLUGIN` to either command for a planned stack in an empty repo
or an opt-in plugin, such as `--select diesel`. Repeat the option for multiple
plugins. Names are plain plugin names from the marketplace's list. With
`--workflow`, setup writes a pinned CI caller and carries these choices into
future checks. A caller it wrote keeps whatever commit it names, which Renovate
moves; one edited in any other way is reported for you to merge. File detection includes tracked and unignored working files at
any depth.

Applying writes the same selection for each host and preserves unrelated
settings:

| Host | File | Entries |
| --- | --- | --- |
| Claude Code | `.claude/settings.json` | `extraKnownMarketplaces.tommystandards` and `enabledPlugins."<name>@tommystandards"` |
| Codex | `.codex/config.toml` | `[marketplaces.tommystandards]` and `[plugins."<name>@tommystandards"]` |

A selected plugin's dependencies are enabled too, because Codex doesn't install
them: `--select diesel` also enables `rust`. A project never pins a version. It
uses the commit the marketplace pins. Applying also removes the old
per-publisher marketplaces and their plugins (`python@tjentic-python` and the
like), which the central marketplace replaces. It moves what a project declares
under the marketplace's former name, `tjentic`, to `tommystandards`, and leaves
another marketplace under that name alone. A different source under the name
`tommystandards` is reported for review. Each host retains its usual installation
and trust steps.

A plugin is selected from files when its `match` patterns in the marketplace's
`plugins.toml` fit one of the project's files, and otherwise by `--select`. The
list is data and carries no commands to execute.
[Plugin list](https://github.com/tommystandards/marketplace/blob/main/plugins.toml)

## Install the authoring skills

Add the tommystandards marketplace and install this plugin in the host you use. Start a
fresh session in your project, then select `template:new-skill`.

**Claude Code**

```sh
claude plugin marketplace add tommystandards/marketplace
claude plugin install template@tommystandards --scope local
```

**Codex**

```sh
codex plugin marketplace add tommystandards/marketplace
codex plugin add template@tommystandards
```

The Codex install enables the plugin for your user. To scope it to one trusted
project, set `enabled = false` in the user config under
`[plugins."template@tommystandards"]` and enable the same entry in the
project's `.codex/config.toml`.

To publish a new plugin, add it to the marketplace's
[`plugins.toml`](https://github.com/tommystandards/marketplace/blob/main/plugins.toml),
not to a publisher's own marketplace. This repository publishes no marketplace
files.

## Check a plugin

Run the checker from this checkout against a plugin directory. Pass
`--repository-name <owner>/<repository>` when the checkout directory has a
different name or the repository is named `standards`.

```sh
uv run --locked python plugins/template/skills/tasks/new-skill/scripts/check_skills.py /path/to/documentation
```

A plugin pins this repository by commit in `.github/workflows/`. For CI, check
out the consumer and run the `tommystandards/plugin-template` action pinned to a
reviewed commit. It checks every `plugins/<plugin>/`. The action fails for:

- a plugin manifest or a `skills/` folder at the repository root, or no plugin at
  `plugins/<name>/` for the repository's own name, or its organisation's when the
  repository is named `standards`;
- a `SKILL.md` outside `skills/conventions/<name>/` and `skills/tasks/<name>/`
  of a plugin, including `skills/<name>/` and anything deeper;
- a manifest that doesn't list each of those folders the plugin uses, in either
  client's manifest, or whose name differs from the plugin's folder;
- frontmatter with a field other than `name`, `description` and `metadata`, or
  a key named twice in one mapping;
- a `metadata` that isn't a mapping, a key in it other than `always-on`,
  `covers-files` and `covers-commands`, or an `always-on` other than true or false;
- a `covers-files` or `covers-commands` that isn't a non-empty string or a non-empty
  list of them, or a file pattern that no path could match: one with `\`, `{`, a
  space around it, or an empty, `.` or `..` part, as in `/src/**` and `./src/**`;
- a `name` that differs from its folder, repeats the namespace or appears twice
  in a plugin;
- a `description` that runs over 250 characters, or doesn't open `Use when`
  and an action ending in `ing`. The action may follow a hyphenated prefix such
  as `e2e-`. It has a vowel (`a`, `e`, `i`, `o`, `u` or `y`, in either case)
  somewhere before its `ing`, or two capitals in a row, as in `SSHing` or
  `gRPCing`. `something`, `anything`, `nothing` and `everything` fail in any
  case, as the action or as a prefix. The check rejects `string` and `Spring`,
  but not every noun;
- client settings that don't select `template`, so its tasks load wherever
  skills are written;
- a rule that lives outside the skill that applies it: a file under
  `standards/convention/`, or a skill linking to Markdown in the repository
  outside its plugin's `skills/`. Write each convention in full in its own
  skill.

The action also runs `check-docs` from tommystandards/documentation on the whole
repository, so a broken link or a design page under `docs/` fails the check.

It warns, without failing, when a language repository lacks a convention for
code-style, naming, project-layout, domain-design, error-handling, testing,
toolchain or dependency-selection. A repository counts as a language when the
marketplace selects its main plugin from file names.
[Consumer workflow](plugins/template/skills/tasks/new-skill/assets/check-plugin.yml)

The action also checks the selected standards. Use the action input
`check-skills: false` in ordinary repositories, and `select` to name plugins
(one per line) that file detection cannot find.
