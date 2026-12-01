#!/usr/bin/env python3
"""Copy the complete skill to an assistant directory without replacing existing files."""

import argparse
from pathlib import Path
import shutil
import sys

from skill_files import payload_files


LOCATIONS = {"codex": ".agents/skills", "cursor": ".cursor/skills", "claude": ".claude/skills"}


def cleanup_install(created):
    """Remove only recorded creations, leaving replacement or foreign files alone."""
    destination, original, _ = created[0]
    try:
        current = destination.lstat()
    except FileNotFoundError:
        return []
    except OSError as error:
        return [f"{destination}: {error}"]
    if (current.st_dev, current.st_ino) != (original.st_dev, original.st_ino):
        return [f"{destination}: destination was replaced; left untouched"]
    errors = []
    for path, original, directory in reversed(created):
        try:
            current = path.lstat()
            if (current.st_dev, current.st_ino) != (original.st_dev, original.st_ino):
                errors.append(f"{path}: entry was replaced; left untouched")
                continue
            if directory:
                path.rmdir()
            else:
                path.unlink()
        except FileNotFoundError:
            pass
        except OSError as error:
            errors.append(f"{path}: {error}")
    return errors


def install(destination):
    files = payload_files()
    # Exclusive mkdir, not rename: existing directories and links are never merged.
    # A hard process termination may leave a partial destination for manual inspection.
    destination.mkdir(parents=True, exist_ok=False)
    created = [(destination, destination.lstat(), True)]
    directories = {destination}
    try:
        for source, relative in files:
            parent = destination
            for part in relative.parts[:-1]:
                parent = parent / part
                if parent not in directories:
                    parent.mkdir()
                    created.append((parent, parent.lstat(), True))
                    directories.add(parent)
            target = destination / relative
            with source.open("rb") as incoming, target.open("xb") as outgoing:
                # Use the same stat API as cleanup; older Windows fstat may omit file IDs.
                created.append((target, target.lstat(), False))
                shutil.copyfileobj(incoming, outgoing)
    except BaseException as error:
        residual = cleanup_install(created)
        if residual:
            raise OSError(f"Installation failed: {error}; cleanup incomplete; inspect residual entries: {'; '.join(residual)}") from error
        raise
    return len(files)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--assistant", choices=LOCATIONS, help="Use the assistant's documented skills directory")
    target.add_argument("--destination", type=Path, help="Exact new skill directory, including the cangjie folder")
    parser.add_argument("--project", type=Path, help="Existing project root; default is a user-level installation")
    parser.add_argument("--dry-run", action="store_true", help="Print the destination without writing anything")
    args = parser.parse_args(argv)
    if args.project and not args.assistant:
        parser.error("--project requires --assistant")
    base = args.project.expanduser().absolute() if args.project else Path.home()
    if args.project and not base.is_dir():
        parser.error("--project must be an existing directory")
    destination = args.destination.expanduser().absolute() if args.destination else base / LOCATIONS[args.assistant] / "cangjie"
    try:
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(f"Destination exists; inspect it before updating: {destination}")
        if args.dry_run:
            print(f"Would install {len(payload_files())} files to {destination}")
            return 0
        count = install(destination)
    except (OSError, ValueError) as error:
        print(f"Error: {error}. Existing installations are never overwritten; inspect any partial destination before retrying.", file=sys.stderr)
        return 1
    print(f"Installed {count} files to {destination}")
    print("Reload the assistant if needed. LICENSE and NOTICE.md are included.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
