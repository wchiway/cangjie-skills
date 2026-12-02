"""Explicit, backed-up updates for the complete sibling skill bundle.

Updates are serialized by a lock, not an atomic ten-directory transaction. Readers
should wait for the lock to disappear. Caught failures restore only unchanged
entries owned by this update. Hard termination retains the lock, persistent backup,
and any local staging files for inspection; stale locks are never removed here.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import uuid

from skill_files import DIRECTORIES, ROOT_FILES, SKILL_NAMES, SUFFIXES, bundle_payload_files, reject_symlink_path

MANIFEST = ".cangjie-install.json"
LOCK = ".cangjie-update.lock"
TEMP_PREFIX = ".cangjie-update-"


@dataclass(frozen=True)
class Snapshot:
    identity: tuple
    data: bytes

    @property
    def digest(self):
        return hashlib.sha256(self.data).hexdigest()


def normalize(path):
    path = Path(path).expanduser().absolute()
    reject_symlink_path(path)
    return path.resolve(strict=False)


def identity(path):
    result = path.lstat()
    return result.st_dev, result.st_ino


def snapshot(path):
    """Use lstat consistently, including on Windows where fstat IDs can differ."""
    reject_symlink_path(path)
    try:
        before = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(before.st_mode):
        raise ValueError(f"Expected a regular file, not a directory or special file: {path}")
    if path.name == MANIFEST and before.st_size > 2_000_000:
        raise ValueError(f"Installation manifest is too large: {path}")
    with path.open("rb") as stream:
        data = stream.read()
    after = path.lstat()
    attributes = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns")
    if any(getattr(before, key) != getattr(after, key) for key in attributes):
        raise OSError(f"File changed while being inspected; left untouched: {path}")
    return Snapshot((after.st_dev, after.st_ino), data)


def expect(path, original):
    current = snapshot(path)
    if current != original:
        raise OSError(f"Entry changed concurrently; left untouched: {path}")


def safe_relative(value):
    if not isinstance(value, str) or not value or len(value) > 500:
        raise ValueError("Manifest file paths must be nonempty relative POSIX paths")
    if any(character in value for character in "\\:\x00<>\"|?*"):
        raise ValueError(f"Unsafe manifest path: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or path.as_posix() != value or any(part in ("", ".", "..") or part.startswith(".") or part == "__pycache__" for part in value.split("/")):
        raise ValueError(f"Unsafe manifest path: {value!r}")
    if value not in ROOT_FILES and value != "references/api-map.json" and not (path.parts[0] in DIRECTORIES and path.suffix in SUFFIXES):
        raise ValueError(f"Manifest path is outside the portable payload: {value!r}")
    return Path(*path.parts)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate manifest key: {key}")
        result[key] = value
    return result


def manifest_bytes(hashes):
    """Use the same private metadata format for first installs and later updates."""
    return (json.dumps({"schema": 1, "files": hashes}, sort_keys=True, indent=2) + "\n").encode("utf-8")


def load_manifest(saved, path):
    if saved is None:
        return None
    if len(saved.data) > 2_000_000:
        raise ValueError(f"Installation manifest is too large: {path}")
    try:
        value = json.loads(saved.data.decode("utf-8"), object_pairs_hook=unique_object)
    except (ValueError, UnicodeError) as error:
        raise ValueError(f"Invalid installation manifest {path}: {error}") from error
    if not isinstance(value, dict) or set(value) != {"schema", "files"} or type(value["schema"]) is not int or value["schema"] != 1:
        raise ValueError(f"Unsupported installation manifest schema: {path}")
    files = value["files"]
    if not isinstance(files, dict) or len(files) > 10_000 or not ROOT_FILES.issubset(files):
        raise ValueError(f"Invalid installation manifest file map: {path}")
    for relative, digest in files.items():
        safe_relative(relative)
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"Invalid installation manifest hash: {path}: {relative}")
    return files


def verify_skill(saved, name, path):
    if saved is None:
        raise ValueError(f"Existing directory is not an identified {name} skill (missing SKILL.md): {path}")
    try:
        lines = saved.data.decode("utf-8").splitlines()
        end = lines.index("---", 1) if lines and lines[0] == "---" else 0
    except (ValueError, UnicodeError) as error:
        raise ValueError(f"Invalid SKILL.md identity: {path}") from error
    declared = [line[5:].strip().strip("\"'") for line in lines[1:end] if line.startswith("name:")]
    if declared != [name] or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise ValueError(f"Skill identity mismatch; expected name: {name}: {path}")


def check_guards(guards):
    for path, original in guards.items():
        reject_symlink_path(path)
        if not path.is_dir() or identity(path) != original:
            raise OSError(f"Directory changed concurrently; left untouched: {path}")


def inspect_directories(paths):
    guards = {}
    for path in paths:
        for parent in (path, *path.parents):
            reject_symlink_path(parent)
            if parent.exists():
                if not parent.is_dir():
                    raise ValueError(f"Expected a directory: {parent}")
                guards[parent] = identity(parent)
    return guards


def plan_update(destination, *, backup_dir=None, overwrite_modified=False):
    destination = normalize(destination)
    if destination.name != "cangjie":
        raise ValueError("Use --skills-dir PARENT or --destination PARENT/cangjie; shared references require the cangjie name")
    parent = destination.parent
    lock = parent / LOCK
    if lock.exists() or lock.is_symlink():
        raise FileExistsError(f"Existing update lock; inspect recovery instructions at {lock / 'backup.txt'} before retrying: {lock}")
    files = bundle_payload_files()
    sources = {}
    source_roots = set()
    for source, relative in files:
        source = normalize(source)
        if relative.parts[0] not in SKILL_NAMES or len(relative.parts) < 2:
            raise ValueError(f"Invalid bundle path: {relative}")
        safe_relative(Path(*relative.parts[1:]).as_posix())
        if relative.as_posix() in sources:
            raise ValueError(f"Duplicate bundle path: {relative}")
        sources[relative.as_posix()] = (source, snapshot(source))
        if sources[relative.as_posix()][1] is None:
            raise ValueError(f"Missing source payload: {source}")
        source_roots.add(source.parents[len(relative.parts) - 1])
    backup_dir = normalize(backup_dir if backup_dir is not None else Path.home() / ".cache/cangjie-skills/backups")
    locations = [parent, backup_dir, *source_roots]
    for index, first in enumerate(locations):
        for second in locations[index + 1:]:
            if first == second or first in second.parents or second in first.parents:
                raise ValueError(f"Source, skills directory and backup directory must not overlap or be nested: {first}, {second}")
    roots = {name: parent / name for name in SKILL_NAMES}
    guards = inspect_directories([parent, backup_dir, *source_roots])
    changes, warnings, conflicts, targets = [], [], [], {}
    for name, root in roots.items():
        reject_symlink_path(root)
        exists = root.exists()
        if exists:
            if not root.is_dir():
                raise ValueError(f"Skill target must be a directory: {root}")
            for path in root.rglob("*"):
                reject_symlink_path(path)
                if path.name.startswith(TEMP_PREFIX):
                    raise ValueError(f"Interrupted update entry; inspect it and retained backups before retrying: {path}")
            verify_skill(snapshot(root / "SKILL.md"), name, root / "SKILL.md")
        saved_manifest = snapshot(root / MANIFEST)
        tracked = load_manifest(saved_manifest, root / MANIFEST)
        targets[(root / MANIFEST)] = saved_manifest
        if exists and tracked is None:
            warnings.append(f"Legacy migration: {name}; no hash manifest exists, so local edits to known payload cannot be detected. Known payload is backed up; unknown files are preserved.")
        incoming = {key.split("/", 1)[1]: value for key, value in sources.items() if key.split("/", 1)[0] == name}
        if "SKILL.md" not in incoming:
            raise ValueError(f"Missing source skill identity: {name}")
        verify_skill(incoming["SKILL.md"][1], name, incoming["SKILL.md"][0])
        for relative in sorted(set(incoming) | set(tracked or {})):
            target = root / safe_relative(relative)
            current = snapshot(target)
            targets[target] = current
            new = incoming.get(relative)
            if new is not None:
                if tracked is not None and current is not None and relative not in tracked:
                    conflicts.append(f"Unmanaged file collides with new payload (never overwritten): {target}")
                    continue
                modified = tracked is not None and current is not None and relative in tracked and current.digest != tracked[relative]
                if modified and not overwrite_modified:
                    conflicts.append(f"Modified managed file: {target}; use --overwrite-modified with --update to back it up and replace it")
                    continue
                if current is None or current.data != new[1].data:
                    changes.append({"relative": f"{name}/{relative}", "target": target, "before": current, "after": new[1].data})
            elif current is not None:
                if current.digest == tracked[relative]:
                    changes.append({"relative": f"{name}/{relative}", "target": target, "before": current, "after": None})
                else:
                    warnings.append(f"Preserving modified obsolete file and removing it from management: {target}")
        hashes = {relative: item[1].digest for relative, item in incoming.items()}
        manifest_data = manifest_bytes(hashes)
        if saved_manifest is None or saved_manifest.data != manifest_data:
            changes.append({"relative": f"{name}/{MANIFEST}", "target": root / MANIFEST, "before": saved_manifest, "after": manifest_data})
    guards.update(inspect_directories([root for root in roots.values() if root.exists()] + [path.parent for path in targets]))
    # Capture source directory identity too; files are checked again before use.
    guards.update(inspect_directories([source.parent for source, _ in sources.values()]))
    backup = backup_dir / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex)
    return {"roots": roots, "parent": parent, "lock": lock, "guards": guards, "targets": targets,
            "sources": sources, "changes": changes, "warnings": warnings, "conflicts": conflicts,
            "backup": backup, "backup_dir": backup_dir}


def print_plan(plan, *, dry_run):
    print(f"{'Would update' if dry_run else 'Updating'} {len(plan['roots'])} skills; {len(plan['changes'])} file changes")
    print(f"Persistent backup{' (planned; not created)' if dry_run else ''}: {plan['backup']}")
    for name, root in plan["roots"].items():
        print(f"  {name}: {root}")
    for warning in plan["warnings"]:
        print(f"Warning: {warning}")
    for change in plan["changes"]:
        action = "remove" if change["after"] is None else "create" if change["before"] is None else "replace"
        print(f"  {action}: {change['relative']}")
    for conflict in plan["conflicts"]:
        print(f"Conflict: {conflict}")


def create_directory(path, guards, created, *, mode=0o755):
    if path in guards:
        check_guards({path: guards[path]})
        return
    create_directory(path.parent, guards, created, mode=mode)
    reject_symlink_path(path)
    path.mkdir(mode=mode, exist_ok=False)
    original = identity(path)
    guards[path] = original
    created.append((path, original))


def write_exclusive(path, data, guards):
    check_guards(guards)
    reject_symlink_path(path)
    with path.open("xb") as stream:
        stream.write(data)
    saved = snapshot(path)
    if saved is None or saved.data != data:
        raise OSError(f"Incomplete write: {path}")
    return saved


def remove_owned(path, saved, guards):
    check_guards({directory: original for directory, original in guards.items() if directory in path.parents})
    expect(path, saved)
    path.unlink()


def rename_exclusive(source, target):
    """Atomically move aside without clobbering an unexpected quarantine entry.

    Windows rename is already exclusive. POSIX rename would silently overwrite;
    use the native Linux/macOS no-replace operation and fail closed if unavailable.
    """
    if os.name == "nt":
        source.rename(target)
        return
    library = ctypes.CDLL(None, use_errno=True)
    try:
        if sys.platform.startswith("linux"):
            function = library.renameat2
            function.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
            function.restype = ctypes.c_int
            result = function(-100, os.fsencode(source), -100, os.fsencode(target), 1)  # AT_FDCWD, RENAME_NOREPLACE
        elif sys.platform == "darwin":
            function = library.renamex_np
            function.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
            function.restype = ctypes.c_int
            result = function(os.fsencode(source), os.fsencode(target), 4)  # RENAME_EXCL
        else:
            raise AttributeError("no exclusive rename implementation")
    except AttributeError as error:
        raise OSError(errno.ENOTSUP, "This platform does not provide safe exclusive rename for updates", str(target)) from error
    if result != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(target))


def publish(change, stage, quarantine, journal, guards):
    """Move the old entry aside, then publish exclusively instead of overwriting."""
    check_guards(guards)
    expect(change["target"], change["before"])
    if stage is not None:
        expect(stage, change["stage_snapshot"])
    entry = {"change": change, "stage": stage, "quarantine": quarantine,
             "replacement": change.get("stage_snapshot")}
    journal.append(entry)  # Includes interrupts immediately after rename or link.
    if change["before"] is not None:
        if quarantine.exists() or quarantine.is_symlink():
            raise FileExistsError(f"Unexpected staging entry: {quarantine}")
        rename_exclusive(change["target"], quarantine)
        expect(quarantine, change["before"])
    if stage is not None:
        check_guards(guards)
        os.link(stage, change["target"])  # Atomic exclusive create: a concurrent file wins, never gets replaced.


def rollback(journal, guards):
    failures = []
    for entry in reversed(journal):
        change, target = entry["change"], entry["change"]["target"]
        try:
            check_guards({directory: original for directory, original in guards.items() if directory in target.parents})
            current = snapshot(target)
            if current is not None and entry["replacement"] is not None and current == entry["replacement"]:
                remove_owned(target, current, guards)
            elif current is not None and current != change["before"]:
                raise OSError(f"Concurrent file retained; not restoring over it: {target}")
            quarantine = entry["quarantine"]
            if quarantine.exists():
                moved = snapshot(quarantine)
                if snapshot(target) is None:
                    os.link(quarantine, target)
                else:
                    expect(target, moved)
                remove_owned(quarantine, moved, guards)
            elif change["before"] is not None:
                expect(target, change["before"])
        except (OSError, ValueError) as error:
            failures.append(str(error))
    return failures


def update(destination, *, backup_dir=None, overwrite_modified=False, dry_run=False):
    """Return (change_count, persistent_backup_path); dry runs create nothing."""
    plan = plan_update(destination, backup_dir=backup_dir, overwrite_modified=overwrite_modified)
    print_plan(plan, dry_run=dry_run or bool(plan["conflicts"]))
    if plan["conflicts"]:
        raise ValueError("Update conflicts; nothing was written. " + "; ".join(plan["conflicts"]))
    if dry_run:
        return len(plan["changes"]), plan["backup"]
    guards = dict(plan["guards"])
    created_dirs, temporary, journal = [], [], []
    pending_stage = None
    lock_identity, lock_pointer = None, None
    preserve_lock = False
    try:
        check_guards(guards)
        create_directory(plan["parent"], guards, [])
        plan["lock"].mkdir(mode=0o700, exist_ok=False)
        lock_identity = identity(plan["lock"])
        guards[plan["lock"]] = lock_identity
        lock_pointer = write_exclusive(plan["lock"] / "backup.txt", (str(plan["backup"]) + "\n").encode("utf-8"), guards)
        create_directory(plan["backup_dir"], guards, [], mode=0o700)
        create_directory(plan["backup"], guards, [], mode=0o700)
        for source, saved in plan["sources"].values():
            expect(source, saved)
        for target, saved in plan["targets"].items():
            expect(target, saved)
        recovery = {"schema": 1, "changes": [{"path": change["relative"],
            "before_sha256": change["before"].digest if change["before"] else None,
            "after_sha256": hashlib.sha256(change["after"]).hexdigest() if change["after"] is not None else None}
            for change in plan["changes"]]}
        write_exclusive(plan["backup"] / "recovery.json", (json.dumps(recovery, sort_keys=True, indent=2) + "\n").encode("utf-8"), guards)
        # Backup all known existing payload, even when an idempotent update changes nothing.
        for target, saved in plan["targets"].items():
            if saved is not None:
                backup = plan["backup"] / "previous/skills" / target.relative_to(plan["parent"])
                create_directory(backup.parent, guards, [])
                expect(target, saved)
                write_exclusive(backup, saved.data, guards)
        for root in plan["roots"].values():
            create_directory(root, guards, created_dirs)
        for change in plan["changes"]:
            create_directory(change["target"].parent, guards, created_dirs)
            token = uuid.uuid4().hex
            quarantine = change["target"].parent / (TEMP_PREFIX + token + ".old")
            stage = None
            if change["after"] is not None:
                stage = change["target"].parent / (TEMP_PREFIX + token + ".new")
                pending_stage = stage
                saved = write_exclusive(stage, change["after"], guards)
                temporary.append((stage, saved))
                pending_stage = None
                change["stage_snapshot"] = saved
            if change["relative"] in plan["sources"]:
                source, original_source = plan["sources"][change["relative"]]
                expect(source, original_source)
            publish(change, stage, quarantine, journal, guards)
        # Make sure unchanged and newly published payload still matches the planned bundle.
        for relative, (_, expected) in plan["sources"].items():
            target = plan["parent"] / relative
            actual = snapshot(target)
            if actual is None or actual.data != expected.data:
                raise OSError(f"Payload changed during publication: {target}")
        for entry in journal:
            if entry["replacement"] is not None:
                expect(entry["change"]["target"], entry["replacement"])
        for source, saved in plan["sources"].values():
            expect(source, saved)
        write_exclusive(plan["backup"] / "COMPLETE", b"Update completed. previous/skills contains the retained original known files.\n", guards)
    except BaseException as error:
        failures = rollback(journal, guards)
        if pending_stage is not None and (pending_stage.exists() or pending_stage.is_symlink()):
            failures.append(f"Partial staging entry retained for inspection: {pending_stage}")
        for path, saved in reversed(temporary):
            try:
                if path.exists() or path.is_symlink():
                    remove_owned(path, saved, guards)
            except (OSError, ValueError) as cleanup_error:
                failures.append(str(cleanup_error))
        for path, original in reversed(created_dirs):
            try:
                check_guards({directory: expected for directory, expected in guards.items() if directory in path.parents})
                reject_symlink_path(path)
                if path.exists():
                    if identity(path) != original:
                        raise OSError(f"Directory replaced; retained: {path}")
                    path.rmdir()  # Never recursively delete a concurrent user's file.
                    guards.pop(path, None)
            except (OSError, ValueError) as cleanup_error:
                failures.append(str(cleanup_error))
        if failures:
            preserve_lock = True
            raise OSError(f"Update failed: {error}; rollback incomplete: {'; '.join(failures)}. Persistent backup location (may be incomplete): {plan['backup']}; inspect lock {plan['lock']} and recovery.json before retrying.") from error
        raise OSError(f"Update failed: {error}; previous or concurrent entries retained or restored. Persistent backup location (may be incomplete): {plan['backup']}") from error
    else:
        try:
            for entry in journal:
                quarantine = entry["quarantine"]
                if quarantine.exists():
                    remove_owned(quarantine, entry["change"]["before"], guards)
            for path, saved in temporary:
                remove_owned(path, saved, guards)
        except BaseException as error:
            preserve_lock = True
            raise OSError(f"Update published but staging cleanup incomplete: {error}; persistent backup: {plan['backup']}; inspect lock {plan['lock']}") from error
    finally:
        if lock_identity is not None and not preserve_lock:
            try:
                check_guards({plan["lock"]: lock_identity})
                if lock_pointer is not None:
                    remove_owned(plan["lock"] / "backup.txt", lock_pointer, {plan["lock"]: lock_identity})
                plan["lock"].rmdir()
            except (OSError, ValueError) as error:
                raise OSError(f"Update lock cleanup incomplete; persistent backup: {plan['backup']}; inspect {plan['lock']}: {error}") from error
    print(f"Updated {len(plan['roots'])} skills. Persistent backup retained at {plan['backup']}")
    return len(plan["changes"]), plan["backup"]
