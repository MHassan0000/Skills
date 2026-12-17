#!/usr/bin/env python3
"""List and install Workbench skills for Codex and Claude Code."""

import argparse
import filecmp
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile


REPO = Path(__file__).resolve().parents[1]
WORKBENCH = REPO / "plugins" / "workbench" / "skills"
MAX_DOWNLOAD_BYTES = 2 * 1024 * 1024


def installed_files(folder):
    return sorted(path.relative_to(folder) for path in folder.rglob("*") if path.is_file())


def same_skill(source, target):
    if not is_skill_directory(target):
        return False
    files = installed_files(source)
    return files == installed_files(target) and all(
        filecmp.cmp(source / path, target / path, shallow=False) for path in files
    )


def is_skill_directory(path):
    return path.is_dir() and not path.is_symlink() and not path.is_junction()


def same_upstream_skill(target, skill):
    entrypoint = target / "SKILL.md"
    return (
        is_skill_directory(target)
        and not entrypoint.is_symlink()
        and installed_files(target) == [Path("SKILL.md")]
        and sha256(entrypoint.read_bytes()).hexdigest() == skill["skill_sha256"]
    )


def download_skill(name, skill):
    try:
        with urlopen(skill["download_url"], timeout=30) as response:
            archive = response.read(MAX_DOWNLOAD_BYTES + 1)
        if len(archive) > MAX_DOWNLOAD_BYTES or sha256(archive).hexdigest() != skill["archive_sha256"]:
            raise ValueError("archive checksum did not match the catalog")
        with ZipFile(BytesIO(archive)) as package:
            entry = package.getinfo(f"{name}/SKILL.md")
            if entry.file_size > MAX_DOWNLOAD_BYTES:
                raise ValueError("skill file exceeds the download limit")
            content = package.read(entry)
        if sha256(content).hexdigest() != skill["skill_sha256"]:
            raise ValueError("skill checksum did not match the catalog")
        return content
    except (OSError, ValueError, BadZipFile, KeyError) as error:
        raise ValueError(f"Could not download {name} from its upstream source: {error}") from error


def skill_root(agent, project):
    if project is not None:
        return project / (".agents" if agent == "codex" else ".claude") / "skills"
    if agent == "codex":
        return Path.home() / ".agents" / "skills"
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(config).expanduser() if config else Path.home() / ".claude") / "skills"


def install(names, roots, upstream, dry_run):
    changes = []
    conflicts = []
    current = 0
    for root in roots:
        for name in sorted(names):
            target = root / name
            if target.exists() or target.is_symlink():
                if name in upstream:
                    matches = same_upstream_skill(target, upstream[name])
                else:
                    matches = same_skill(WORKBENCH / name, target)
                if matches:
                    current += 1
                else:
                    conflicts.append(target)
            else:
                changes.append((name, target))

    if conflicts:
        for target in conflicts:
            print(f"Existing skill differs: {target}", file=sys.stderr)
        return 1

    downloads = {}
    if not dry_run:
        needed = {name for name, _ in changes} & upstream.keys()
        downloads = {name: download_skill(name, upstream[name]) for name in sorted(needed)}
    for name, target in changes:
        print(f"{'Would install' if dry_run else 'Install'} {target}")
        if dry_run:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".workbench-", dir=target.parent.parent) as staging:
            staged = Path(staging) / name
            if name in downloads:
                staged.mkdir()
                (staged / "SKILL.md").write_bytes(downloads[name])
            else:
                shutil.copytree(WORKBENCH / name, staged)
            if target.exists() or target.is_symlink():
                if same_skill(staged, target):
                    continue
                raise FileExistsError(f"A different skill appeared at {target}")
            staged.rename(target)

    action = "would be installed" if dry_run else "installed"
    print(f"{len(changes)} {action}, {current} already current")
    return 0


def main():
    catalog = json.loads((REPO / "catalog.json").read_text(encoding="utf-8"))
    upstream = catalog.get("upstream_skills", {})
    skills = catalog["skills"] | upstream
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
        return install(names, roots, upstream, args.dry_run)
    except (OSError, ValueError) as error:
        print(f"Could not finish installation: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
