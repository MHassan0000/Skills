# Skills Workbench

<img src="plugins/workbench/assets/icon.png" alt="" width="72" />

Reusable agent skills for building software, creating media, and keeping project knowledge. Browse the catalog or install a focused selection into Codex or Claude Code.

[Browse skills](docs/catalog.md) · [Set up pstack and gstack](docs/native-stacks.md) · [Sources and licenses](THIRD_PARTY_NOTICES.md) · [Migration notes](docs/migration.md)

| Get started with | Try | Useful for |
| --- | --- | --- |
| Matt Pocock's engineering skills | `grill-with-docs`, `to-spec`, `tdd` | Define the change, agree on vocabulary, and build it in tested slices |
| pstack | `poteto-help`, `architect`, `interrogate` | Explore an approach and verify engineering decisions |
| gstack | `office-hours`, `review`, `qa` on Codex, with `gstack-` prefixes on Claude Code | Pressure-test plans, review a diff, and check an app in a browser |
| Obsidian project memory | `obsidian-project-memory`, `obsidian-markdown`, `handoff` | Record decisions, maintain a Markdown wiki, and resume work across sessions |
| Media production | `video-director`, `take-one`, `earshot`, `reanimate` | Direct a film, build motion graphics, and design its sound |
| Workbench library | [Engineering](docs/catalog.md#engineering), [Design](docs/catalog.md#design), [Product](docs/catalog.md#product), [Growth](docs/catalog.md#growth), [Docs](docs/catalog.md#docs), [Knowledge](docs/catalog.md#knowledge), [Media](docs/catalog.md#media) | Pick skills by task or install a whole category |

## Install selected skills

Clone this repo and run the installer with Python 3.12 or newer. The default `starter` selection includes Matt Pocock's published engineering and productivity skills, Obsidian's Markdown, Bases, and Canvas skills, and `obsidian-project-memory`.

```sh
git clone --depth 1 https://github.com/MHassan0000/Skills.git
cd Skills
python scripts/skills.py list --group starter
python scripts/skills.py install --agent both --user
```

For one project, pass its existing directory. For a smaller selection, pass `--skill` or `--group` as many times as needed.

```sh
python scripts/skills.py install --agent codex --project /path/to/project --group design
python scripts/skills.py install --agent claude --project /path/to/project --skill obsidian-project-memory
python scripts/skills.py install --agent codex --user --skill paper-desk
```

The installer compares existing copies and reports any conflicts before copying. Use `--dry-run` to preview the destinations. Project installs use `.agents/skills` for Codex and `.claude/skills` for Claude Code. Use `$<name>` in Codex and `/<name>` in Claude Code. Start a new session if an installed skill is missing from the picker.

The media group includes Danny Why’s 11 editing styles. The installer downloads those ZIPs directly from the author and verifies their checksums. Follow each skill’s setup instructions for renderer dependencies, media tools, or accounts.

For Matt Pocock's issue-driven workflows, run `setup-matt-pocock-skills` once in the target project to record its tracker, labels, and docs locations. Point `obsidian-project-memory` at the project wiki or vault you want it to use.

## Install as plugins

The marketplace offers `workbench` for the bundled library and `pstack` for Lauren Tan's engineering workflows. Use the Python installer for upstream downloads. Choose either the Workbench plugin or copied Workbench skills per client to keep the skill picker free of duplicate entries.

**Codex CLI**

```sh
codex plugin marketplace add MHassan0000/Skills
codex plugin add workbench@hassan-skills
codex plugin add pstack@hassan-skills
```

**Claude Code**

```sh
claude plugin marketplace add MHassan0000/Skills
claude plugin install workbench@hassan-skills
claude plugin install pstack@hassan-skills
```

Claude Code namespaces plugin commands, for example `/pstack:poteto-help` and `/workbench:obsidian-project-memory`. Use the [native stack guide](docs/native-stacks.md) for Cursor and gstack.

## Maintain the pack

Each bundled skill has one canonical folder under `plugins/workbench/skills/`. Keep its references, assets, scripts, and upstream license in that folder. Use the same lowercase, hyphenated name for the folder and the `name` in `SKILL.md`. Record its source and category in `catalog.json`. The `upstream_skills` section records authors’ downloads and their pinned checksums.

```sh
python -m pip install -r scripts/requirements-dev.txt
python scripts/validate.py --write
python scripts/validate.py
```
