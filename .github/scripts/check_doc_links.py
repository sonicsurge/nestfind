"""Fail if a Markdown file links to a missing file or heading in this repository."""

import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote


def prose(path: Path) -> str:
    return re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.S)


def anchors(path: Path) -> set[str]:
    """Heading anchors, built the way GitHub builds them."""
    found = set()
    for heading in re.findall(r"^#{1,6}\s+(.+?)\s*$", prose(path), re.M):
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", heading).lower()
        found.add(re.sub(r"[^\w\- ]", "", text).replace(" ", "-"))
    return found


listed = subprocess.run(
    ["git", "ls-files", "*.md"], capture_output=True, text=True, check=True
).stdout.split("\n")
problems = []
for page in (Path(name) for name in listed if name):
    for link in re.findall(r"\]\(([^)\s]+)\)", prose(page)):
        if re.match(r"[a-z]+:", link):
            continue
        name, _, anchor = link.partition("#")
        target = page.parent / unquote(name) if name else page
        if not target.exists():
            problems.append(f"{page}: {link} does not exist")
        elif anchor and target.suffix == ".md" and anchor not in anchors(target):
            problems.append(f"{page}: {link} has no such heading")

print("\n".join(problems) or "All links between documents work.")
sys.exit(bool(problems))
