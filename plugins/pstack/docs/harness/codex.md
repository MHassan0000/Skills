# pstack in Codex

Invoke pstack from Codex's skill picker or with a `$` mention. Use this adapter for Cursor-specific references in the bundled skills.

| The skill asks for | In Codex |
| --- | --- |
| Another pstack skill | Read the matching `skills/<name>/SKILL.md` inside this plugin. Use its local references and playbooks. |
| Cursor Task, ask, or todo tools | Use the available Codex collaboration, user input, and planning tools. Spawn workers only when the user authorizes delegation. Give them the relevant task, files, and constraints. |
| `poteto-agent` or `comment-sicko` | Use the corresponding brief under `agents/` as context for an authorized worker. Use the current Codex model unless the user asks for another one. |
| A Cursor model or effort selector | Map the requested role to a currently supported Codex model or keep the session default. |
| Cursor Bugbot, cloud agents, or automations | Use available CI or forge information for the authorized project. Mark any step that depends on unavailable tools in the handoff. |
| `deslop`, `control-cli`, or `control-ui` from Cursor Team Kit | Apply `unslop` for prose. Use the project's CLI, browser, and existing verification tools for behavior. |
| Cursor's session history | Use the context available in the current Codex session and project. Ask for a specific prior artifact if its evidence is needed. |

For model selection in Codex, use the session's normal model controls. Git pushes, PR changes, external messages, and deployments need the user's authorization for that action. Keep edits and verification within the project the user requests.
