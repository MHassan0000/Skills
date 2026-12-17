---
name: find-skills
description: Find and evaluate agent skills in the current project, a named GitHub repo, or the public skills.sh catalog. Use when the user asks which skill fits a task or asks to install a skill for Codex.
---

# Find Skills

Find skills the user can reuse in Codex. Start with the project or repository they named. Use the public catalog when searching beyond those files.

## When to Use This Skill

Use this skill when the user:

- Asks to find or install a skill for a task
- Asks whether an installable skill exists for a capability or workflow
- Expresses interest in extending agent capabilities with skills

Ordinary how-to questions do not require this skill unless the user is looking for an installable skill.

## Search the project or repository

- Use the repository or folder the user specifies. Otherwise, start in the current project. For Skills Workbench, look for the repository in the current project or use [MHassan0000/Skills](https://github.com/MHassan0000/Skills).
- Read the project's skill index first when it has one, such as `catalog.json` or `docs/catalog.md`. Confirm promising entries from their `SKILL.md` files or the author's download link in the catalog. For Skills Workbench, those files live in `plugins/workbench/skills` and the named plugin directories.
- In a Git checkout, enumerate skill entrypoints with `git ls-files --cached --others --exclude-standard -- SKILL.md ':(glob)**/SKILL.md'`. In other directories, use `rg --files --hidden -g SKILL.md -g '!.git/**'` and check the target's skill folders. Check `.agents/skills` directly when looking for skills already installed in the project.
- For a repository URL, inspect the requested branch or commit with GitHub's read tools or a temporary checkout. Keep discovery read-only. Return the canonical file path or source URL and say whether the candidate is already available in Codex or needs installation.
- Rank by fit for the task, whether supporting files and tools are usable, and compatibility with the project's stack. Read a candidate's instructions before recommending it and group duplicate copies under the best-maintained source.

## What is the Skills CLI?

The Skills CLI (`npx skills`) is the package manager for the open agent skills ecosystem. Skills are modular packages that extend agent capabilities with specialized knowledge, workflows, and tools.

**Key commands:**

- `npx skills find [query] [--owner <owner>]` - Search for skills interactively or by keyword, optionally scoped to a GitHub owner
- `npx skills add <package>` - Install a skill from GitHub or other sources
- `npx skills update` - Update all installed skills

**Browse skills at:** https://skills.sh/

## How to Help Users Find Skills

### Step 1: Understand What They Need

When a user is looking for an installable skill, identify:

1. The domain (e.g., React, testing, design, deployment)
2. The specific task (e.g., writing tests, creating animations, reviewing PRs)
3. Whether this is a common enough task that a skill likely exists

### Step 2: Check the Leaderboard First

For public discovery, check the [skills.sh leaderboard](https://skills.sh/) for established options. Keep a project-only or repo-only search within the requested scope. Use generic task keywords for public searches.

For example, top skills for web development include:
- `vercel-labs/agent-skills` — React, Next.js, web design (100K+ installs each)
- `anthropics/skills` — Frontend design, document processing (100K+ installs)

### Step 3: Search for Skills

If the leaderboard doesn't cover the user's need, run the find command:

```bash
npx skills find [query] [--owner <owner>]
```

For example:

- User asks "is there a skill for improving React performance?" → `npx skills find react performance`
- User asks "find a skill to help with PR reviews" → `npx skills find pr review`
- User asks "is there an installable skill for creating changelogs?" → `npx skills find changelog`

### Step 4: Verify Quality Before Recommending

Open the source `SKILL.md` for promising matches. Check that its scope matches the task, its references and tools are available, and the source has clear provenance. Treat popularity and repository activity as supporting signals.

### Step 5: Present Options to the User

When you find relevant skills, present them to the user with:

1. The skill name and why it fits the work
2. A source link or local file path, plus any prerequisites
3. Whether Codex already has it available or the user would need to install it

Example response:

```
I found a skill that might help! The "react-best-practices" skill provides
React and Next.js performance optimization guidelines from Vercel Engineering.
(185K installs)

To install it:
npx skills add vercel-labs/agent-skills@react-best-practices --agent codex --global

Learn more: https://skills.sh/vercel-labs/agent-skills/react-best-practices
```

### Step 6: Install for Codex when requested

Use the scope the user asks for. For a personal Codex install:

```bash
npx skills add <owner/repo@skill> --agent codex --global --yes
```

For an explicitly requested project install, omit `--global` and run from that project. A skill Codex already lists can be invoked directly, for example with a `$` mention.

## Common Skill Categories

When searching, consider these common categories:

| Category        | Example Queries                          |
| --------------- | ---------------------------------------- |
| Web Development | react, nextjs, typescript, css, tailwind |
| Testing         | testing, jest, playwright, e2e           |
| DevOps          | deploy, docker, kubernetes, ci-cd        |
| Documentation   | docs, readme, changelog, api-docs        |
| Code Quality    | review, lint, refactor, best-practices   |
| Design          | ui, ux, design-system, accessibility     |
| Productivity    | workflow, automation, git                |

## Tips for Effective Searches

1. **Use specific keywords**: "react testing" is better than just "testing"
2. **Try alternative terms**: If "deploy" doesn't work, try "deployment" or "ci-cd"
3. **Check popular sources**: Many skills come from `vercel-labs/agent-skills` or `ComposioHQ/awesome-claude-skills`

## When No Skills Are Found

If no relevant skills exist:

1. Acknowledge that no existing skill was found
2. Offer to help with the task directly using your general capabilities
3. Suggest the user could create their own skill with `npx skills init`

Example:

```
I searched for skills related to "xyz" but didn't find any matches.
I can still help you with this task directly! Would you like me to proceed?

If this is something you do often, you could create your own skill:
npx skills init my-xyz-skill
```
