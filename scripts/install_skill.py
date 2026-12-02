#!/usr/bin/env python3
"""Install all ten sibling skills without merging or replacing existing directories.

--destination remains the primary skill path; the other skills go beside it.
For updates, install the complete bundle in a fresh directory and inspect it before
manually replacing a previous installation. Hard termination may leave partial
skills; never retry by merging them with a fresh bundle.
"""

import argparse
from pathlib import Path
import shutil
import sys

from skill_files import SKILL_NAMES, bundle_payload_files, reject_symlink_path


LOCATIONS = {"codex": ".agents/skills", "cursor": ".cursor/skills", "claude": ".claude/skills"}


def cleanup_install(created):
    """Remove only recorded creations, leaving replacement or foreign files alone."""
    destination, original, _ = created[0]
    try:
        reject_symlink_path(destination.parent)
        current = destination.lstat()
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        return [f"{destination}: {error}"]
    if (current.st_dev, current.st_ino) != (original.st_dev, original.st_ino):
        return [f"{destination}: destination was replaced; left untouched"]
    errors = []
    for path, original, directory in reversed(created):
        try:
            reject_symlink_path(path.parent)
            for parent, parent_original, is_directory in created:
                if is_directory and parent in path.parents:
                    parent_current = parent.lstat()
                    if (parent_current.st_dev, parent_current.st_ino) != (parent_original.st_dev, parent_original.st_ino):
                        raise OSError(f"{parent}: entry was replaced; left untouched")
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
        except (OSError, ValueError) as error:
            errors.append(f"{path}: {error}")
    return errors


def installation_targets(destination):
    """Map bundle names to destinations, preserving the legacy primary path."""
    destination = Path(destination).expanduser().absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Destination exists; inspect it before updating: {destination}")
    if destination.name != "cangjie":
        raise ValueError("The primary destination must be named cangjie so sibling shared-resource references remain valid; use --skills-dir PARENT or --destination PARENT/cangjie")
    targets = {name: destination.parent / name for name in SKILL_NAMES}
    for target in targets.values():
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Destination exists; inspect it before updating: {target}")
        reject_symlink_path(target)
    return targets


def install(destination):
    """Install one complete sibling bundle and return its total payload file count."""
    files = bundle_payload_files()
    targets = installation_targets(destination)
    creations = {}
    directories = set()
    try:
        # Preflight all siblings first; exclusive mkdir/open prevents accidental merging.
        # A hard process termination may leave partial skills for manual inspection.
        for name, root in targets.items():
            reject_symlink_path(root)
            root.mkdir(parents=True, exist_ok=False)
            creations[name] = [(root, root.lstat(), True)]
            directories.add(root)
        for source, relative in files:
            name = relative.parts[0]
            root = targets[name]
            created = creations[name]
            parent = root
            for part in relative.parts[1:-1]:
                parent = parent / part
                if parent not in directories:
                    reject_symlink_path(parent)
                    parent.mkdir()
                    created.append((parent, parent.lstat(), True))
                    directories.add(parent)
            target = root.joinpath(*relative.parts[1:])
            reject_symlink_path(target)
            for directory, original, is_directory in created:
                if is_directory and (directory == root or directory in target.parents):
                    current = directory.lstat()
                    if (current.st_dev, current.st_ino) != (original.st_dev, original.st_ino):
                        raise OSError(f"{directory}: entry was replaced; left untouched")
            reject_symlink_path(source)
            with source.open("rb") as incoming, target.open("xb") as outgoing:
                # Use the same stat API as cleanup; older Windows fstat may omit file IDs.
                created.append((target, target.lstat(), False))
                shutil.copyfileobj(incoming, outgoing)
    except BaseException as error:
        residual = []
        for created in reversed(tuple(creations.values())):
            residual.extend(cleanup_install(created))
        if residual:
            raise OSError(f"Installation failed: {error}; cleanup incomplete; inspect residual entries: {'; '.join(residual)}") from error
        raise
    return len(files)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--assistant", choices=LOCATIONS, help="Use the assistant's documented skills directory")
    target.add_argument("--destination", type=Path, help="Primary skill path; all other skills are installed beside it")
    target.add_argument("--skills-dir", type=Path, help="Parent directory for all ten sibling skills")
    parser.add_argument("--project", type=Path, help="Existing project root; default is a user-level installation")
    parser.add_argument("--dry-run", action="store_true", help="Validate and list all destinations without writing anything")
    args = parser.parse_args(argv)
    if args.project and not args.assistant:
        parser.error("--project requires --assistant")
    base = args.project.expanduser().absolute() if args.project else Path.home()
    if args.project and not base.is_dir():
        parser.error("--project must be an existing directory")
    if args.destination:
        destination = args.destination.expanduser().absolute()
    elif args.skills_dir:
        destination = args.skills_dir.expanduser().absolute() / "cangjie"
    else:
        destination = base / LOCATIONS[args.assistant] / "cangjie"
    try:
        targets = installation_targets(destination)
        if args.dry_run:
            print(f"Would install {len(bundle_payload_files())} files across {len(targets)} skills:")
            for name, path in targets.items():
                print(f"  {name}: {path}")
            return 0
        count = install(destination)
    except (OSError, ValueError) as error:
        print(f"Error: {error}. Existing installations are never overwritten; inspect any partial destination before retrying.", file=sys.stderr)
        return 1
    print(f"Installed {count} files across {len(targets)} skills to {destination.parent}")
    for name, path in targets.items():
        print(f"  {name}: {path}")
    print("Reload the assistant if needed. LICENSE and NOTICE.md are included in every skill.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
