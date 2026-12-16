# Native engineering stacks

## pstack

The Workbench marketplace includes pstack **0.15.51**, using Lauren Tan's generated Claude Code bundle and a Codex adapter. Start with `poteto-help` for the workflow picker. Claude Code users can run `/pstack:setup-pstack` to choose models. Codex uses its session's model controls. [pstack upstream](https://github.com/cursor/plugins/tree/14cbf90e1d08dea23b764167d86db02974ec17b3/pstack)

In Cursor, run `/add-plugin pstack`. For a pinned local Cursor install, copy the entire upstream `pstack/` directory into `~/.cursor/plugins/local/pstack/`. Keep its `.cursor-plugin`, `docs`, and `skills` directories together. [Cursor marketplace](https://cursor.com/marketplace/cursor/pstack), [local plugin documentation](https://docs.grok.com/build/agents-window/plugins)

## gstack

gstack **1.111.7.0** builds host-specific skills and runtime tools from a pinned upstream checkout. Core covers office hours, planning, review, QA, shipping, and command guards. Keep the checkout in a stable directory outside your project's tracked files. [gstack install guide](https://github.com/garrytan/gstack/blob/694b1771f249b2a0777e42cd5afa33276bb21118/docs/install.md)

Use `$office-hours`, `$review`, `$qa`, and `$gstack-ship` in Codex. With the prefix option below, use `/gstack-office-hours`, `/gstack-review`, `/gstack-qa`, and `/gstack-ship` in Claude Code.

On Windows, use PowerShell with current Git for Windows, Node.js, and a working Bun 1.4.2 or later. Clone from the directory where you want to keep the checkout.

```powershell
git -c core.autocrlf=false clone --depth 1 --revision=694b1771f249b2a0777e42cd5afa33276bb21118 https://github.com/garrytan/gstack.git
Set-Location gstack
.\setup.ps1 --host codex --prefix --no-team
.\setup.ps1 --host claude --prefix --no-team --no-timeline-stop-hook --no-plan-tune-hooks
.\setup.ps1 --status
```

On macOS or Linux with current Git and Bun installed, run the same clone command and use `./setup` in place of `.\setup.ps1`. Add `--no-browser` when you want to defer Chromium setup to the first browser workflow. In Codex, trust the gstack command guard from the hooks UI if you want it enforced. [Supported hosts and behavior](https://github.com/garrytan/gstack/blob/694b1771f249b2a0777e42cd5afa33276bb21118/docs/hosts.md)

gstack can send relevant code and diffs to a second provider for outside reviews by default. To keep reviews on the current provider and keep this checkout pinned, run these settings commands with Bash from the checkout. [gstack privacy settings](https://github.com/garrytan/gstack/blob/694b1771f249b2a0777e42cd5afa33276bb21118/docs/privacy.md)

```sh
bash bin/gstack-config set codex_reviews disabled
bash bin/gstack-config set update_check false
bash bin/gstack-config set telemetry off
```
