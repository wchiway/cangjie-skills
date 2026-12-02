#!/usr/bin/env python3
"""Install all ten sibling skills; update existing installations only with --update.

--destination remains the primary cangjie path; the other skills go beside it.
Explicit updates retain persistent backups and refuse conflicting local changes.
Hard termination retains an update lock and recovery files for manual inspection.
"""

import argparse
import hashlib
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
    from skill_update import LOCK
    lock = destination.parent / LOCK
    if lock.exists() or lock.is_symlink():
        raise FileExistsError(f"Existing update lock; inspect recovery instructions at {lock / 'backup.txt'} before installing: {lock}")
    targets = {name: destination.parent / name for name in SKILL_NAMES}
    for target in targets.values():
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Destination exists; inspect it before updating: {target}")
        reject_symlink_path(target)
    return targets


def install(destination):
    """Install one complete sibling bundle and return its total payload file count."""
    from skill_update import MANIFEST, manifest_bytes
    files = bundle_payload_files()
    targets = installation_targets(destination)
    hashes = {name: {} for name in SKILL_NAMES}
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
                # Hash the opened source, not a later user edit to the installed file.
                incoming.seek(0)
                hashes[name][Path(*relative.parts[1:]).as_posix()] = hashlib.sha256(incoming.read()).hexdigest()
        for name, root in targets.items():
            manifest = root / MANIFEST
            reject_symlink_path(manifest)
            original = creations[name][0][1]
            current = root.lstat()
            if (current.st_dev, current.st_ino) != (original.st_dev, original.st_ino):
                raise OSError(f"{root}: entry was replaced; left untouched")
            with manifest.open("xb") as outgoing:
                creations[name].append((manifest, manifest.lstat(), False))
                outgoing.write(manifest_bytes(hashes[name]))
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
    parser.add_argument("--update", action="store_true", help="Update identified skills, retaining a persistent backup and local unmanaged files")
    parser.add_argument("--backup-dir", type=Path, help="Persistent update backups outside source and skills directories (requires --update)")
    parser.add_argument("--overwrite-modified", action="store_true", help="Back up and replace locally modified managed payload (requires --update)")
    args = parser.parse_args(argv)
    if (args.backup_dir or args.overwrite_modified) and not args.update:
        parser.error("--backup-dir and --overwrite-modified require --update")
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
        if args.update:
            from skill_update import update
            update(destination, backup_dir=args.backup_dir, overwrite_modified=args.overwrite_modified, dry_run=args.dry_run)
            return 0
        targets = installation_targets(destination)
        if args.dry_run:
            print(f"Would install {len(bundle_payload_files())} files across {len(targets)} skills:")
            for name, path in targets.items():
                print(f"  {name}: {path}")
            return 0
        count = install(destination)
    except (OSError, ValueError) as error:
        guidance = "Inspect the reported backup, conflicts and recovery lock before retrying." if args.update else "Existing installations are never overwritten without --update; inspect any partial destination before retrying."
        print(f"Error: {error}. {guidance}", file=sys.stderr)
        return 1
    print(f"Installed {count} files across {len(targets)} skills to {destination.parent}")
    for name, path in targets.items():
        print(f"  {name}: {path}")
    print("Reload the assistant if needed. LICENSE and NOTICE.md are included in every skill.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
