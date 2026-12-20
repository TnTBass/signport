"""Render the exact Markdown used for a SignPort release destination."""

import argparse
from pathlib import Path
import re
import sys

VERSION_PATTERN = r"[0-9]+\.[0-9]+\.[0-9]+\+mc[0-9]+(\.[0-9]+)*"
REPO_ROOT = Path(__file__).resolve().parents[1]


def render_notes(root, version, loader=None, override=None):
    if loader:
        path = root / (override or f"changelogs/{version}/{loader}.md")
        if path.is_file():
            body = path.read_text(encoding="utf-8-sig").strip()
            if body:
                return body + "\n"

    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8-sig")
    heading = f"## {version}"
    lines = []
    found = False
    for line in changelog.splitlines():
        if not found:
            found = line == heading or line.startswith(heading + " - ")
        elif line.startswith("## "):
            break
        else:
            lines.append(line)

    body = "\n".join(lines).strip()
    if not body:
        raise ValueError(f"Missing or empty public changelog section for {version}.")
    return body + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="Release version without the leading v")
    parser.add_argument("--loader", choices=["fabric", "neoforge"], help="Select marketplace notes")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help="Checkout containing the changelogs")
    parser.add_argument("--override", help="Explicit marketplace notes path relative to the checkout")
    parser.add_argument("--output", type=Path, help="Write Markdown to this file instead of stdout")
    args = parser.parse_args()
    if not re.fullmatch(VERSION_PATTERN, args.version):
        parser.error("version must match <major>.<minor>.<patch>+mc<mc-version>")
    if args.override and not args.loader:
        parser.error("--override requires --loader")

    try:
        notes = render_notes(args.root, args.version, args.loader, args.override).encode("utf-8")
        if args.output:
            args.output.write_bytes(notes)
        else:
            sys.stdout.buffer.write(notes)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
