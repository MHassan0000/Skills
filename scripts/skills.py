#!/usr/bin/env python3
"""List and copy portable Workbench skills for Codex and Claude Code."""

import argparse
import filecmp
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


REPO = Path(__file__).resolve().parents[1]
WORKBENCH = REPO / "plugins" / "workbench" / "skills"


def installed_files(folder):
    return sorted(path.relative_to(folder) for path in folder.rglob("*") if path.is_file())


def same_skill(source, target):
    if not target.is_dir() or target.is_symlink() or target.is_junction():
        return False
    files = installed_files(source)
    return files == installed_files(target) and all(
        filecmp.cmp(source / path, target / path, shallow=False) for path in files
    )


def skill_root(agent, project):
    if project is not None:
        return project / (".agents" if agent == "codex" else ".claude") / "skills"
    if agent == "codex":
        return Path.home() / ".agents" / "skills"
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(config).expanduser() if config else Path.home() / ".claude") / "skills"


def install(names, roots, dry_run):
    changes = []
    conflicts = []
    current = 0
    for root in roots:
        for name in sorted(names):
            source = WORKBENCH / name
            target = root / name
            if target.exists() or target.is_symlink():
                if same_skill(source, target):
                    current += 1
                else:
                    conflicts.append(target)
            else:
                changes.append((source, target))

    if conflicts:
        for target in conflicts:
            print(f"Existing skill differs: {target}", file=sys.stderr)
        return 1

    for source, target in changes:
        print(f"{'Would install' if dry_run else 'Install'} {target}")
        if dry_run:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".workbench-", dir=target.parent.parent) as staging:
            staged = Path(staging) / source.name
            shutil.copytree(source, staged)
            if target.exists() or target.is_symlink():
                if same_skill(source, target):
                    continue
                raise FileExistsError(f"A different skill appeared at {target}")
            staged.rename(target)

    action = "would be installed" if dry_run else "installed"
    print(f"{len(changes)} {action}, {current} already current")
    return 0


def main():
    catalog = json.loads((REPO / "catalog.json").read_text(encoding="utf-8"))
    skills = catalog["skills"]
    groups = catalog["groups"]
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="list portable skills")
    listing.add_argument("--group", choices=["starter", *groups])
    installer = commands.add_parser("install", help="copy a selection into an agent's skills directory")
    installer.add_argument("--agent", choices=("codex", "claude", "both"), default="both")
    scope = installer.add_mutually_exclusive_group()
    scope.add_argument("--project", type=Path, help="target project (defaults to the current directory)")
    scope.add_argument("--user", action="store_true", help="install for all projects on this machine")
    installer.add_argument("--group", choices=["starter", "all", *groups], action="append", default=[])
    installer.add_argument("--skill", choices=sorted(skills), action="append", default=[])
    installer.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.command == "list":
        for name, skill in sorted(skills.items()):
            matches = args.group in (None, skill["group"])
            if matches or (args.group == "starter" and name in catalog["starter"]):
                print(f"{name:36} {skill['group']}")
        return 0

    project = None if args.user else (args.project or Path.cwd()).expanduser().resolve()
    if project is not None and not project.is_dir():
        parser.error(f"Project directory does not exist: {project}")

    names = set(args.skill)
    for group in args.group or ([] if names else ["starter"]):
        if group == "starter":
            names.update(catalog["starter"])
        else:
            names.update(name for name, skill in skills.items() if group in ("all", skill["group"]))

    agents = ("codex", "claude") if args.agent == "both" else (args.agent,)
    roots = list(dict.fromkeys(skill_root(agent, project).resolve() for agent in agents))
    if project is not None and any(not root.is_relative_to(project) for root in roots):
        parser.error("A project skills directory resolves outside the target project")
    try:
        return install(names, roots, args.dry_run)
    except OSError as error:
        print(f"Could not finish installation: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
