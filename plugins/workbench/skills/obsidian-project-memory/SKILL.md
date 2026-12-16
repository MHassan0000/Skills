---
name: obsidian-project-memory
description: Capture durable project decisions, ingest sources, or answer questions from an existing Obsidian or Markdown project wiki. Use when the user asks to set up a project wiki, remember a decision across sessions, or reconcile notes across projects.
---

# Obsidian project memory

Use the vault or project wiki directory the user identifies. If none is clear, check the project's instructions and nearby wiki index before asking where notes belong. Keep unrelated vaults and project files out of the search.

- **Set up a wiki.** Start with `index.md`, `sources/`, and `wiki/` inside the selected directory. Put conventions for naming, links, and provenance in the index. Use an existing layout when the wiki already has one.
- **Ingest a source.** Keep user-supplied source material intact. Add or update the relevant synthesis page under `wiki/`, link to the source and affected pages, and summarize what changed. Record the source date or commit when available. If evidence disagrees, record the disagreement and its sources.
- **Record a decision.** Capture the decision, date, rationale, and what would cause the team to revisit it. Add the smallest useful entry to an existing topic page or decision log. Give a decision its own page when it will be linked from several topics.
- **Answer a question.** Start with `index.md`, follow links, and read underlying evidence when the synthesis is stale, ambiguous, or consequential. Cite the wiki pages and sources used. Save the answer as a note when the user asks to keep it.
- **Maintain the wiki.** Check for broken links, missing source links, and contradictory or superseded decisions. Preserve user-authored notes and flag uncertain changes for review. Update the index when pages move or a new topic needs an entry.

Follow the vault's existing wikilink or Markdown-link convention. Use a vault-relative path when duplicate note titles make a link ambiguous. Keep credentials and private conversation transcripts out of project memory. Share or sync notes only when the user requests it.

The source-and-synthesis layout is inspired by [Andrej Karpathy's LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f).
