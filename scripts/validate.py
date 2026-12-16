#!/usr/bin/env python3
"""Validate skill packages and render the checked-in catalog."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit

import yaml

from skills import REPO, WORKBENCH


FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)^---[ \t]*\n", re.MULTILINE | re.DOTALL)
NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
LINK = re.compile(r"\]\((?:<([^>\n]+)>|([^\s)]+))(?:\s+\"[^\"]*\")?\)")
FENCED_CODE = re.compile(r"^\s*(`{3,}|~{3,}).*?\n.*?^\s*\1[ \t]*$", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"(`+)(?!`)[^\n]*?(?<!`)\1(?!`)")
CATALOG = REPO / "docs" / "catalog.md"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_entry(path, errors):
    entry = path.read_text(encoding="utf-8")
    match = FRONTMATTER.match(entry)
    if match is None:
        errors.append(f"{path.relative_to(REPO)} has no YAML frontmatter")
        return {}, entry
    try:
        fields = yaml.safe_load(match.group(1))
    except yaml.YAMLError as error:
        errors.append(f"{path.relative_to(REPO)} has invalid YAML: {error}")
        return {}, entry[match.end():]
    return fields if isinstance(fields, dict) else {}, entry[match.end():]


def check_links(path, body, allowed_root, errors):
    prose = INLINE_CODE.sub("", FENCED_CODE.sub("", body))
    for enclosed, bare in LINK.findall(prose):
        link = urlsplit(enclosed or bare)
        if link.scheme or link.netloc or not link.path:
            continue
        target = (path.parent / unquote(link.path)).resolve()
        if not target.is_relative_to(allowed_root) or not target.exists():
            errors.append(f"{path.relative_to(REPO)} has an unavailable local link: {link.path}")


def check_skills(folder, errors, standalone=False):
    descriptions = {}
    hashes = {}
    entries = sorted(folder.glob("*/SKILL.md"))
    if not entries:
        errors.append(f"{folder.relative_to(REPO)} has no skill entrypoints")
    for path in entries:
        name = path.parent.name
        fields, body = read_entry(path, errors)
        label = path.relative_to(REPO)
        if len(name) > 64 or not NAME.fullmatch(name) or fields.get("name") != name:
            errors.append(f"{label} must declare its kebab-case folder name")
        description = fields.get("description")
        if not isinstance(description, str) or not description.strip() or len(description) > 1024:
            errors.append(f"{label} must have a description of 1–1024 characters")
        else:
            descriptions[name] = " ".join(description.split())

        if standalone:
            digest = sha256(" ".join(body.split()).encode()).hexdigest()
            if digest in hashes:
                errors.append(f"{label} duplicates {hashes[digest]}")
            hashes[digest] = label
        check_links(path, body, path.parent if standalone else folder.parent, errors)

    if set(entries) != set(folder.rglob("SKILL.md")):
        errors.append(f"{folder.relative_to(REPO)} contains nested entrypoints")
    return descriptions


def check_marketplaces(errors):
    for filename, flavor in ((".agents/plugins/marketplace.json", "codex"),
                             (".claude-plugin/marketplace.json", "claude")):
        market = load_json(REPO / filename)
        names = set()
        for plugin in market["plugins"]:
            name = plugin["name"]
            source = plugin["source"]
            location = (REPO / (source["path"] if isinstance(source, dict) else source)).resolve()
            if name in names or not location.is_relative_to(REPO / "plugins"):
                errors.append(f"Invalid or repeated plugin {name} in {filename}")
            names.add(name)
            manifest = load_json(location / f".{flavor}-plugin" / "plugin.json")
            if manifest["name"] != name or not manifest.get("version"):
                errors.append(f"Plugin manifest name or version is invalid for {name}")
            if not (location / manifest.get("skills", "./skills")).is_dir():
                errors.append(f"Plugin {name} refers to a missing skills directory")


def source_link(skill, catalog):
    source = catalog["sources"][skill["source"]]
    url = source["url"]
    if "upstream_path" in skill:
        url += f"/tree/{skill['upstream_revision']}/{quote(skill['upstream_path'], safe='/')}"
    return f"[{source['title']}]({url})"


def render(catalog, descriptions, pstack_count):
    skills = catalog["skills"]
    counts = Counter(entry["group"] for entry in skills.values())
    labels = {group: group.capitalize() for group in catalog["groups"]}
    lines = [
        "# Skill catalog", "",
        f"**{len(skills)} Workbench skills** · **{pstack_count} pstack skills** · [gstack](native-stacks.md)", "",
        "Install a group or a specific skill with the [Workbench installer](../README.md#install-selected-skills).",
        "",
        " · ".join(f"[{label} ({counts[group]})](#{group})" for group, label in labels.items()),
    ]
    for group, label in labels.items():
        lines += ["", f"## {label}", "", catalog["groups"][group] + ".", "",
                  "| Skill | Use it for | Source |", "| --- | --- | --- |"]
        for name, skill in sorted(skills.items()):
            if skill["group"] != group:
                continue
            description = descriptions[name]
            if len(description) > 180:
                description = description[:177].rsplit(" ", 1)[0] + "…"
            description = description.replace("|", r"\|")
            path = f"../plugins/workbench/skills/{name}/SKILL.md"
            lines.append(f"| [{name}]({path}) | {description} | {source_link(skill, catalog)} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate the Markdown catalog")
    args = parser.parse_args()
    catalog = load_json(REPO / "catalog.json")
    errors = []
    workbench = check_skills(WORKBENCH, errors, standalone=True)
    pstack = check_skills(REPO / "plugins" / "pstack" / "skills", errors)
    check_marketplaces(errors)
    if set(workbench) != set(catalog["skills"]):
        errors.append("Workbench skill folders and catalog entries differ")
    if not set(catalog["starter"]).issubset(catalog["skills"]):
        errors.append("The starter group names a missing skill")
    for name, skill in catalog["skills"].items():
        if skill["group"] not in catalog["groups"] or skill["source"] not in catalog["sources"]:
            errors.append(f"Invalid group or source for {name}")
        if skill["source"] != "workbench" and not any((WORKBENCH / name).glob("LICENSE*")):
            errors.append(f"Missing license for {name}")
    if errors:
        parser.exit(1, "\n".join(f"- {error}" for error in errors) + "\n")

    markdown = render(catalog, workbench, len(pstack))
    if args.write:
        CATALOG.parent.mkdir(exist_ok=True)
        CATALOG.write_text(markdown, encoding="utf-8", newline="\n")
    elif not CATALOG.exists() or CATALOG.read_text(encoding="utf-8") != markdown:
        parser.exit(1, "Skill catalog is stale. Run python scripts/validate.py --write\n")
    print(f"Validated {len(workbench)} Workbench and {len(pstack)} pstack skills.")


if __name__ == "__main__":
    main()
