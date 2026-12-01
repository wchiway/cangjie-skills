#!/usr/bin/env python3
"""Build a deterministic standalone skill ZIP with license and checksum.

Publication uses two file replacements, not an atomic two-file transaction. A lock
serializes cooperating packagers; readers must wait for it to disappear. Caught
publication failures restore the previous pair. Hard termination or power loss
can leave mixed outputs: inspect the retained staging backups and lock before
retrying; stale locks are never removed automatically.
"""

import argparse
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

from skill_files import payload_files


def package(output):
    files = payload_files()
    output.mkdir(parents=True, exist_ok=True)
    lock = output / ".cangjie-package.lock"
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise FileExistsError(f"Existing publication lock; inspect any in-progress or interrupted package before retrying: {lock}") from error
    staging = None
    preserve_recovery = False
    archive = output / "cangjie-skill.zip"
    checksum = output / "SHA256SUMS"
    try:
        staging = Path(tempfile.mkdtemp(prefix=".cangjie-package-", dir=output))
        temporary_archive = staging / archive.name
        temporary_checksum = staging / checksum.name
        with zipfile.ZipFile(temporary_archive, "w", compression=zipfile.ZIP_DEFLATED) as stream:
            for source, relative in files:
                entry = zipfile.ZipInfo(f"cangjie/{relative.as_posix()}", date_time=(2026, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                stream.writestr(entry, source.read_bytes())
        temporary_checksum.write_text(
            f"{hashlib.sha256(temporary_archive.read_bytes()).hexdigest()}  {archive.name}\n", encoding="utf-8",
        )
        previous = {}
        for target in (archive, checksum):
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise ValueError(f"Artifact target must be a regular file or absent: {target}")
            backup = staging / f"previous-{target.name}"
            if target.exists():
                shutil.copyfile(target, backup)
                previous[target] = backup
            else:
                previous[target] = None
        published = []
        try:
            for temporary, target in ((temporary_archive, archive), (temporary_checksum, checksum)):
                # Record the intended inode first, including interruptions immediately after replace.
                published.append((target, temporary.lstat()))
                temporary.replace(target)
        except BaseException as error:
            failures = []
            for target, replacement in reversed(published):
                try:
                    try:
                        current = target.lstat()
                    except FileNotFoundError:
                        continue
                    if (current.st_dev, current.st_ino) != (replacement.st_dev, replacement.st_ino):
                        continue  # The replacement did not happen, or another writer replaced it.
                    if previous[target] is None:
                        target.unlink()
                    else:
                        previous[target].replace(target)
                except OSError as rollback_error:
                    failures.append(f"{target}: {rollback_error}")
            if failures:
                preserve_recovery = True
                raise OSError(
                    f"Publication failed: {error}; rollback incomplete: {'; '.join(failures)}. "
                    f"Recovery files retained at {staging}; inspect them and publication lock {lock} before retrying."
                ) from error
            raise
    finally:
        if not preserve_recovery:
            try:
                if staging is not None:
                    shutil.rmtree(staging)
                lock.rmdir()
            except OSError as error:
                raise OSError(f"Package cleanup incomplete; inspect staging {staging} and publication lock {lock}: {error}") from error
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("dist"), help="Generated artifact directory (default: dist)")
    args = parser.parse_args()
    try:
        print(package(args.output))
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
