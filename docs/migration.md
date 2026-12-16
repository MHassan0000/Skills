# Migration from the original collection

The original tree had 3,817 skill entrypoints and 13,676 tracked files, including copied repositories, agent definitions, nested prompts, and packaged archives. Its inventory contained 3,776 distinct normalized instruction bodies and 3,586 distinct normalized names. The [pre-migration snapshot](https://github.com/MHassan0000/Skills/tree/a4404a75dc81d6b7e58c5906b6aaffbcb5e84747) remains available in Git history.

Workbench keeps a curated installable library with one folder per skill, source metadata, licenses, and required supporting files. The default install is a smaller starter selection. Bundled pstack and the pinned native gstack checkout retain their upstream layout and command names.

| Original collection | Where to look now |
| --- | --- |
| Anthropic and Obra copies | Workbench retains selected permissively licensed skills. The document tools and complete upstream suites have their own distribution channels. [Anthropic skills](https://github.com/anthropics/skills), [Superpowers](https://github.com/obra/superpowers) |
| Affaan, Claude Skills, and Nexu | Workbench keeps selected skills from their engineering, product, design, and operations collections. [ECC](https://github.com/affaan-m/ECC), [Claude Skills](https://github.com/alirezarezvani/claude-skills), [Open Design](https://github.com/nexu-io/open-design) |
| Agentic Awesome Skills and Composio catalogs | The upstream catalogs remain useful for specialist discovery. The bulk mirrors and integrations were removed from the active tree. [Agentic Awesome Skills](https://github.com/sickn33/agentic-awesome-skills), [Composio collection](https://github.com/ComposioHQ/awesome-claude-skills) |
| Boraztunc collection | Representative marketing workflows come from their maintained, licensed upstream. [Marketing Skills](https://github.com/coreyhaines31/marketingskills) |
| Maker Zero, loose agent definitions, and deployment documents | The historical snapshot preserves these materials. The active pack carries self-contained workflows with traceable source and licensing. |

For the retained copy of an individual skill, look up its name in [the catalog](catalog.md). The `legacy_path` fields in [catalog.json](../catalog.json) identify relocated entries from the old tree.
