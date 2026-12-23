# Set up a publisher in one run, and fail one that drifts

| Fact | Value |
| --- | --- |
| Status | Proposed 23 Dec 2026 |
| Owner | Tommy |
| Scope | Every standards publisher repository |

### In 30 seconds

- Every publisher shares a few files with the same content. They had drifted: five different template commits, a missing workflow, and Python scripts without the Python plugin.
- One command, `setup.sh`, writes those files. Running it again changes nothing.
- CI fails a publisher whose files differ from that shape, and names `setup.sh` as the fix. Commits that Renovate moves are exempt.
- Setup stops, and changes nothing, for what needs a person: two instruction files that both hold text, or other jobs inside `skills.yml`.

---

## 1. How it works

```mermaid
---
config:
  markdownAutoWrap: false
  flowchart:
    wrappingWidth: 400
---
flowchart TB
    author(["Publisher author"]):::outside
    subgraph boundary["Publisher setup"]
        setup["Setup command"]:::inside
        shape[("The template's shape")]:::inside
        check["CI check"]:::inside
    end
    publisher[("Publisher repository")]:::outside
    renovate["Renovate"]:::outside

    author -->|"1 runs it"| setup
    shape -->|"2 gives the files"| setup
    setup -->|"3 writes the files"| publisher
    publisher -->|"4 is compared"| check
    renovate -->|"5 moves the pins"| publisher

    classDef inside fill:#1F6FEB,stroke:#0B3D91,color:#FFFFFF
    classDef outside fill:#F2CC60,stroke:#9A6700,color:#1F2328
```

| # | What moves |
| --- | --- |
| 1 | The author runs setup.sh on a publisher checkout |
| 2 | Setup reads the shape the template defines |
| 3 | Setup writes every file that differs, or none |
| 4 | CI compares the publisher with the shape on every push |
| 5 | Renovate moves the commits the publisher pins, which the check allows |

<details>
<summary>Diagram spec</summary>

```toml
kind = "boundary"
name = "Publisher setup"
inside.setup = { name = "Setup command" }
inside.check = { name = "CI check" }
inside.shape = { name = "The template's shape", kind = "store" }
outside.author = { name = "Publisher author", kind = "person" }
outside.publisher = { name = "Publisher repository", kind = "store" }
outside.renovate = { name = "Renovate" }
moves = [
    { source = "author", target = "setup", what = "runs it", detail = "The author runs setup.sh on a publisher checkout" },
    { source = "shape", target = "setup", what = "gives the files", detail = "Setup reads the shape the template defines" },
    { source = "setup", target = "publisher", what = "writes the files", detail = "Setup writes every file that differs, or none" },
    { source = "publisher", target = "check", what = "is compared", detail = "CI compares the publisher with the shape on every push" },
    { source = "renovate", target = "publisher", what = "moves the pins", detail = "Renovate moves the commits the publisher pins, which the check allows" },
]
```

</details>

Here is one run on a publisher that has an `AGENTS.md` and nothing else:

1. **The author runs `./setup.sh /path/to/publisher --select rust`.**
   - Setup refuses a template checkout that has local changes or isn't at the published `main`, so a pin always names a real commit.
2. **Setup prints what it wrote.**
   - `Updated CLAUDE.md`, `Updated renovate.json`, `Updated .github/workflows/skills.yml`, and the two client settings files.
3. **A second run writes nothing and prints no `Updated` line.**

---

## 2. The shape

A publisher's shape is these files. The template's own checkout runs its action directly, so setup writes no `skills.yml` there.

| File | Holds |
| --- | --- |
| `.github/workflows/skills.yml` | Only the template's job, pinned to a template commit |
| `renovate.json` | The shared Renovate preset |
| `CLAUDE.md` | Only an import of `AGENTS.md` |
| `.claude/settings.json`, `.codex/config.toml` | The `template` and `python` plugins, plus any the files call for |

Setup does not write `.tjentic/config.toml` or a ruleset. They grant merge authority and gate merges, so a person adds them.

---

## 3. What setup refuses

Setup refuses in these cases, before it writes anything, and says what to do.

| Case | What the author does |
| --- | --- |
| `CLAUDE.md` and `AGENTS.md` both hold text | Merge them into `AGENTS.md` |
| `skills.yml` holds other jobs or steps | Move them to another workflow such as `ci.yml`, under the same job names |
| An action in `skills.yml` is pinned to a tag | Pin it to a full commit |
| The template's action runs from another workflow | Delete that workflow, and require the `skills` check in the ruleset |
| Renovate settings sit in another file, or in `package.json` | Move them into `renovate.json` |
| `CLAUDE.md` or a folder such as `.github` is a link | Replace the link with the file it points to, such as `@AGENTS.md` for `CLAUDE.md` |

---

## 4. What could go wrong

| Risk | Effect | Answer |
| --- | --- | --- |
| Renovate moves a publisher's pin to a template commit with this check | That publisher's CI fails until `setup.sh` has run on it | Run setup on every publisher before its next pin pull request, one pull request each |
| A publisher keeps its own settings in a file setup refuses | Setup stops and writes nothing | The message names the file to move |
| Renovate bumps the checkout pin in the workflow template | A test that held the old pin would fail | The test reads the pin from the template, and Renovate skips the placeholder commit |

The check compares what the workflow says, so comments and quoting differ without failing it. Tests cover each refusal and each write in `tests/test_publisher.py`, and the entry point's one-line errors.

---

## 5. How it is built

| Part | Answer |
| --- | --- |
| Package | The template's one Python package, `repo_standards` |
| Modules | `publisher.py` holds the shape and setup, `updates.py` plans and writes client settings, `skill_names.py` runs the CI check |
| Dependencies | `publisher` uses `updates` and `selection`, and nothing uses `publisher` but the check and the entry point |
| Entry point | `setup-publisher`, started by `setup.sh` or `setup.ps1` |
| Errors | Each refusal is a `PublisherError`, which the entry point prints in one line |
| Libraries | PyYAML reads workflows, as `selection.py` already does |

---

## 6. Decisions for Tommy

| Decision | Chosen here | Instead |
| --- | --- | --- |
| Which plugins every publisher selects | `template` and `python`, enforced by the check | Leave `python` to file detection |
| What CI accepts as a pin | Any full commit, since Renovate moves them | Only the template's current `main` |
| Other jobs in `skills.yml` | They move to `ci.yml` | Let `skills.yml` hold them |

Setup itself pins only the template's published `main`.

---

## 7. Open questions

- [ ] Roll out one pull request per publisher once this merges (owner: Tommy)

---

## 8. Glossary

| Term | Meaning |
| --- | --- |
| Publisher | A repository that publishes standards as plugins |
| Shape | The set of files every publisher holds with the same content |
| Pin | The full commit a workflow names for an action, which Renovate moves |
