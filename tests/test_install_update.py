"""Regression tests for backed-up, identity-checked sibling skill updates."""

import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import install_skill
import skill_update
from skill_files import SKILL_NAMES, bundle_payload_files


class InstallUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        # Canonicalize only the trusted fixture root: macOS /var and Windows
        # short temp paths otherwise differ from the update planner's paths.
        self.base = Path(self.temporary.name).resolve()
        self.source = self.base / "source"
        self.parent = self.base / "installed/skills"
        self.target = self.parent / "cangjie"
        self.backups = self.base / "backups"
        for name in SKILL_NAMES:
            skill = self.source / name
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text(f"---\nname: {name}\ndescription: fixture\n---\n", encoding="utf-8")
            (skill / "LICENSE").write_bytes(b"license v1\n")
            (skill / "NOTICE.md").write_bytes(b"notice\n")
        shared = self.source / "cangjie"
        (shared / "references").mkdir()
        (shared / "references/api-map.json").write_bytes(b"{}\n")
        (shared / "scripts").mkdir()
        (shared / "scripts/tool.py").write_bytes(b"print('v1')\n")
        self.selector = patch.object(skill_update, "bundle_payload_files", side_effect=lambda: bundle_payload_files(self.source))
        self.selector.start()
        self.addCleanup(self.selector.stop)
        self.output = io.StringIO()
        self.capture = contextlib.redirect_stdout(self.output)
        self.capture.__enter__()
        self.addCleanup(self.capture.__exit__, None, None, None)

    def update(self, **kwargs):
        return skill_update.update(self.target, backup_dir=self.backups, **kwargs)

    def legacy(self):
        self.target.parent.mkdir(parents=True)
        shutil.copytree(self.source / "cangjie", self.target)
        return self.target

    def contents(self, directory=None):
        directory = self.parent if directory is None else directory
        if not directory.exists():
            return {}
        return {path.relative_to(directory).as_posix(): path.read_bytes() for path in directory.rglob("*") if path.is_file()}

    def symlink(self, link, target, *, directory=False):
        try:
            link.symlink_to(target, target_is_directory=directory)
        except OSError as error:
            self.skipTest(f"Symlinks are unavailable: {error}")

    def test_legacy_single_skill_migrates_without_deleting_user_files(self):
        self.legacy()
        (self.target / "notes.txt").write_bytes(b"personal notes")
        (self.target / "scripts/extra.py").write_bytes(b"unmanaged")
        (self.source / "cangjie/scripts/tool.py").write_bytes(b"print('v2')\n")
        count, backup = self.update()
        self.assertGreater(count, 10)
        self.assertTrue((backup / "COMPLETE").is_file())
        self.assertEqual((backup / "previous/skills/cangjie/scripts/tool.py").read_bytes(), b"print('v1')\n")
        self.assertEqual((self.target / "scripts/tool.py").read_bytes(), b"print('v2')\n")
        self.assertEqual((self.target / "notes.txt").read_bytes(), b"personal notes")
        self.assertEqual((self.target / "scripts/extra.py").read_bytes(), b"unmanaged")
        self.assertIn("Legacy migration", self.output.getvalue())
        self.assertIn("cannot be detected", self.output.getvalue())
        self.assertEqual({path.name for path in self.parent.iterdir()}, set(SKILL_NAMES))
        for name in SKILL_NAMES:
            manifest = json.loads((self.parent / name / skill_update.MANIFEST).read_text())
            self.assertEqual(set(manifest), {"schema", "files"})
            self.assertEqual(manifest["schema"], 1)
            for relative, digest in manifest["files"].items():
                self.assertFalse(Path(relative).is_absolute())
                self.assertEqual(digest, hashlib.sha256((self.parent / name / relative).read_bytes()).hexdigest())
            self.assertNotIn(str(self.base), json.dumps(manifest))

    def test_complete_bundle_updates_and_repeated_update_is_idempotent(self):
        _, first_backup = self.update()
        original = self.contents()
        count, second_backup = self.update()
        self.assertEqual(count, 0)
        self.assertEqual(self.contents(), original)
        self.assertNotEqual(first_backup, second_backup)
        self.assertTrue((second_backup / "previous/skills/cangjie" / skill_update.MANIFEST).is_file())
        (self.source / "cangjie-doctor/LICENSE").write_bytes(b"license v2\n")
        count, third_backup = self.update()
        self.assertGreater(count, 0)
        self.assertEqual((self.parent / "cangjie-doctor/LICENSE").read_bytes(), b"license v2\n")
        self.assertEqual((third_backup / "previous/skills/cangjie-doctor/LICENSE").read_bytes(), b"license v1\n")

    def test_managed_local_edits_conflict_then_explicitly_overwrite_with_backup(self):
        self.update()
        local = self.target / "scripts/tool.py"
        local.write_bytes(b"user edits")
        (self.source / "cangjie/scripts/tool.py").write_bytes(b"upstream v2")
        before = self.contents()
        previous_backups = list(self.backups.iterdir())
        with self.assertRaisesRegex(ValueError, "Modified managed file"):
            self.update()
        self.assertEqual(self.contents(), before)
        self.assertEqual(list(self.backups.iterdir()), previous_backups)
        _, backup = self.update(overwrite_modified=True)
        self.assertEqual(local.read_bytes(), b"upstream v2")
        self.assertEqual((backup / "previous/skills/cangjie/scripts/tool.py").read_bytes(), b"user edits")

    def test_obsolete_unmodified_file_is_removed_and_backed_up(self):
        source = self.source / "cangjie/scripts/obsolete.py"
        source.write_bytes(b"old tool")
        self.update()
        source.unlink()
        _, backup = self.update()
        self.assertFalse((self.target / "scripts/obsolete.py").exists())
        self.assertEqual((backup / "previous/skills/cangjie/scripts/obsolete.py").read_bytes(), b"old tool")
        manifest = json.loads((self.target / skill_update.MANIFEST).read_text())
        self.assertNotIn("scripts/obsolete.py", manifest["files"])

    def test_modified_obsolete_file_is_preserved_and_unmanaged(self):
        source = self.source / "cangjie/scripts/obsolete.py"
        source.write_bytes(b"old tool")
        self.update()
        source.unlink()
        target = self.target / "scripts/obsolete.py"
        target.write_bytes(b"my maintained tool")
        self.update(overwrite_modified=True)
        self.assertEqual(target.read_bytes(), b"my maintained tool")
        manifest = json.loads((self.target / skill_update.MANIFEST).read_text())
        self.assertNotIn("scripts/obsolete.py", manifest["files"])
        self.update()
        self.assertEqual(target.read_bytes(), b"my maintained tool")

    def test_unmanaged_collision_is_never_overwritten_even_with_override(self):
        self.update()
        target = self.target / "references/new.md"
        target.write_bytes(b"my notes")
        (self.source / "cangjie/references/new.md").write_bytes(b"new upstream chapter")
        before = self.contents()
        with self.assertRaisesRegex(ValueError, "Unmanaged file collides"):
            self.update(overwrite_modified=True)
        self.assertEqual(self.contents(), before)

    def test_missing_managed_file_and_sibling_are_reinstalled(self):
        self.update()
        (self.target / "scripts/tool.py").unlink()
        shutil.rmtree(self.parent / "cangjie-docs")
        self.update()
        self.assertTrue((self.target / "scripts/tool.py").is_file())
        self.assertTrue((self.parent / "cangjie-docs" / skill_update.MANIFEST).is_file())

    def test_unidentified_directory_and_other_skill_identity_are_rejected(self):
        sibling = self.parent / "cangjie-cjlint"
        sibling.mkdir(parents=True)
        (sibling / "notes.txt").write_bytes(b"keep")
        with self.assertRaisesRegex(ValueError, "missing SKILL.md"):
            self.update()
        self.assertFalse(self.backups.exists())
        (sibling / "SKILL.md").write_text("---\nname: unrelated\n---\n")
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            self.update()
        self.assertEqual((sibling / "notes.txt").read_bytes(), b"keep")

    def test_source_skill_identity_must_match(self):
        path = self.source / "cangjie-cjlint/SKILL.md"
        path.write_text("---\nname: unrelated\n---\n")
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            self.update()
        self.assertFalse(self.parent.exists())

    def test_bad_manifests_and_unsafe_paths_are_rejected_without_writes(self):
        self.update()
        manifest_path = self.target / skill_update.MANIFEST
        valid = json.loads(manifest_path.read_text())
        original = manifest_path.read_bytes()
        invalid = [b"broken json", b'{"schema":1,"schema":1,"files":{}}', b'{"schema":true,"files":{}}']
        for relative in ("../outside.md", "/outside.md", "C:/outside.md", "scripts/../LICENSE", "scripts\\outside.py", "notes.txt", ".cangjie-install.json", "scripts//file.py"):
            value = json.loads(original)
            value["files"][relative] = "0" * 64
            invalid.append(json.dumps(value).encode())
        value = json.loads(original)
        value["files"]["LICENSE"] = "not a digest"
        invalid.append(json.dumps(value).encode())
        for data in invalid:
            with self.subTest(data=data):
                manifest_path.write_bytes(data)
                before = self.contents()
                previous_backups = list(self.backups.iterdir())
                with self.assertRaises(ValueError):
                    self.update()
                self.assertEqual(self.contents(), before)
                self.assertEqual(list(self.backups.iterdir()), previous_backups)
        manifest_path.write_text(json.dumps(valid))

    def test_symlink_target_payload_manifest_and_backup_are_rejected(self):
        self.legacy()
        payload = self.target / "LICENSE"
        moved = self.base / "moved-license"
        payload.rename(moved)
        self.symlink(payload, moved)
        with self.assertRaisesRegex(ValueError, "Symbolic links"):
            self.update()
        payload.unlink()
        moved.rename(payload)
        self.symlink(self.target / skill_update.MANIFEST, moved)
        with self.assertRaisesRegex(ValueError, "Symbolic links"):
            self.update()
        (self.target / skill_update.MANIFEST).unlink()
        alias = self.base / "backup-alias"
        alias.mkdir()
        self.symlink(self.backups, alias, directory=True)
        with self.assertRaisesRegex(ValueError, "Symbolic links"):
            self.update()
        self.assertEqual(list(alias.iterdir()), [])

    def test_symlink_skill_directory_and_destination_ancestor_are_rejected(self):
        self.parent.mkdir(parents=True)
        self.symlink(self.parent / "cangjie-cjlint", self.source / "cangjie-cjlint", directory=True)
        with self.assertRaisesRegex(ValueError, "Symbolic links"):
            self.update()
        (self.parent / "cangjie-cjlint").unlink()
        moved = self.base / "moved-parent"
        self.parent.rename(moved)
        self.symlink(self.parent, moved, directory=True)
        with self.assertRaisesRegex(ValueError, "Symbolic links"):
            self.update()
        self.assertEqual(list(moved.iterdir()), [])

    def test_source_target_and_backup_nesting_is_rejected(self):
        for backup in (self.parent, self.parent / "backups", self.base, self.source / "backups"):
            with self.subTest(backup=backup):
                with self.assertRaisesRegex(ValueError, "must not overlap"):
                    skill_update.update(self.target, backup_dir=backup)
        with self.assertRaisesRegex(ValueError, "must not overlap"):
            skill_update.update(self.source / "cangjie", backup_dir=self.backups)
        self.assertFalse(self.parent.exists())

    def test_dry_run_reports_legacy_changes_and_conflicts_without_any_writes(self):
        self.legacy()
        before = self.contents()
        count, backup = self.update(dry_run=True)
        self.assertGreater(count, 10)
        self.assertFalse(backup.exists())
        self.assertFalse(self.backups.exists())
        self.assertEqual(self.contents(), before)
        self.assertIn("planned; not created", self.output.getvalue())
        self.update()
        (self.target / "LICENSE").write_bytes(b"local changes")
        before = self.contents()
        backups = list(self.backups.iterdir())
        with self.assertRaisesRegex(ValueError, "Modified managed file"):
            self.update(dry_run=True)
        self.assertEqual(self.contents(), before)
        self.assertEqual(list(self.backups.iterdir()), backups)
        self.assertIn("Conflict:", self.output.getvalue())

    def test_fresh_dry_run_does_not_create_target_or_cache(self):
        self.update(dry_run=True)
        self.assertFalse(self.parent.exists())
        self.assertFalse(self.backups.exists())

    def test_existing_lock_and_interrupted_staging_entries_block_updates(self):
        self.legacy()
        lock = self.parent / skill_update.LOCK
        lock.mkdir()
        (lock / "backup.txt").write_text("inspect this backup")
        with self.assertRaisesRegex(FileExistsError, "backup.txt"):
            self.update()
        self.assertEqual((lock / "backup.txt").read_text(), "inspect this backup")
        (lock / "backup.txt").unlink()
        lock.rmdir()
        trace = self.target / (skill_update.TEMP_PREFIX + "interrupted.old")
        trace.write_bytes(b"recover me")
        with self.assertRaisesRegex(ValueError, "Interrupted update entry"):
            self.update()
        self.assertEqual(trace.read_bytes(), b"recover me")

    def test_backup_write_failure_preserves_installation_and_partial_backup(self):
        self.legacy()
        before = self.contents()
        write = skill_update.write_exclusive

        def fail_backup(path, data, guards):
            if "previous" in path.parts:
                raise OSError("backup disk full")
            return write(path, data, guards)

        with patch.object(skill_update, "write_exclusive", side_effect=fail_backup):
            with self.assertRaisesRegex(OSError, "backup disk full"):
                self.update()
        self.assertEqual(self.contents(), before)
        self.assertFalse((self.parent / skill_update.LOCK).exists())
        retained = list(self.backups.iterdir())
        self.assertEqual(len(retained), 1)
        self.assertTrue((retained[0] / "recovery.json").is_file())
        self.assertIn(str(retained[0]), self.output.getvalue())

    def test_publication_failure_rolls_back_all_original_entries(self):
        self.update()
        (self.target / "notes.txt").write_bytes(b"keep")
        before = self.contents()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        (self.source / "cangjie/NOTICE.md").write_bytes(b"notice v2")
        publish = skill_update.publish
        calls = 0

        def fail_second(*args):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("publication failed")
            return publish(*args)

        with patch.object(skill_update, "publish", side_effect=fail_second):
            with self.assertRaisesRegex(OSError, "publication failed"):
                self.update()
        self.assertEqual(self.contents(), before)
        self.assertFalse((self.parent / skill_update.LOCK).exists())
        self.assertEqual(len(list(self.backups.iterdir())), 2)

    def test_interrupt_immediately_after_link_rolls_back_complete_legacy_migration(self):
        self.legacy()
        before = self.contents()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        link = skill_update.os.link
        interrupted = False

        def interrupt_after_link(source, target, **kwargs):
            nonlocal interrupted
            result = link(source, target, **kwargs)
            if not interrupted and str(source).endswith(".new"):
                interrupted = True
                raise KeyboardInterrupt("publication interrupted")
            return result

        with patch.object(skill_update.os, "link", side_effect=interrupt_after_link):
            with self.assertRaisesRegex(OSError, "publication interrupted"):
                self.update()
        self.assertEqual(self.contents(), before)
        self.assertEqual({path.name for path in self.parent.iterdir()}, {"cangjie"})
        self.assertFalse((self.parent / skill_update.LOCK).exists())

    def test_interrupt_immediately_after_rename_restores_previous_file(self):
        self.legacy()
        before = self.contents()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        rename = skill_update.rename_exclusive
        interrupted = False

        def interrupt_after_rename(path, target):
            nonlocal interrupted
            result = rename(path, target)
            if not interrupted and path.name == "LICENSE":
                interrupted = True
                raise KeyboardInterrupt("rename interrupted")
            return result

        with patch.object(skill_update, "rename_exclusive", interrupt_after_rename):
            with self.assertRaisesRegex(OSError, "rename interrupted"):
                self.update()
        self.assertEqual(self.contents(), before)

    def test_rollback_failure_retains_backup_lock_and_recovery_entries(self):
        self.legacy()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        (self.source / "cangjie/NOTICE.md").write_bytes(b"notice v2")
        publish = skill_update.publish
        link = skill_update.os.link
        calls = 0

        def fail_second(*args):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("publish failed")
            return publish(*args)

        def fail_restore(source, target, **kwargs):
            if str(source).endswith(".old"):
                raise PermissionError("restore denied")
            return link(source, target, **kwargs)

        with patch.object(skill_update, "publish", side_effect=fail_second), patch.object(skill_update.os, "link", side_effect=fail_restore):
            with self.assertRaisesRegex(OSError, "rollback incomplete"):
                self.update()
        lock = self.parent / skill_update.LOCK
        self.assertTrue(lock.is_dir())
        backup = Path((lock / "backup.txt").read_text().strip())
        self.assertEqual((backup / "previous/skills/cangjie/LICENSE").read_bytes(), b"license v1\n")
        self.assertTrue(list(self.target.glob(skill_update.TEMP_PREFIX + "*.old")))
        with self.assertRaisesRegex(FileExistsError, "Existing update lock"):
            self.update()

    def test_concurrent_file_added_before_publication_is_not_overwritten(self):
        self.update()
        source = self.source / "cangjie/references/new.md"
        source.write_bytes(b"upstream chapter")
        target = self.target / "references/new.md"
        publish = skill_update.publish

        def add_concurrent_file(change, *args):
            if change["target"] == target:
                target.write_bytes(b"user concurrent notes")
            return publish(change, *args)

        with patch.object(skill_update, "publish", side_effect=add_concurrent_file):
            with self.assertRaisesRegex(OSError, "changed concurrently"):
                self.update()
        self.assertEqual(target.read_bytes(), b"user concurrent notes")

    def test_concurrent_file_after_old_file_is_moved_is_never_overwritten(self):
        self.legacy()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        link = skill_update.os.link
        added = False

        def add_before_link(source, target, **kwargs):
            nonlocal added
            if not added and str(source).endswith(".new"):
                added = True
                Path(target).write_bytes(b"user concurrent replacement")
            return link(source, target, **kwargs)

        with patch.object(skill_update.os, "link", side_effect=add_before_link):
            with self.assertRaisesRegex(OSError, "rollback incomplete"):
                self.update()
        self.assertEqual((self.target / "LICENSE").read_bytes(), b"user concurrent replacement")
        self.assertTrue((self.parent / skill_update.LOCK).exists())
        backup = next(self.backups.iterdir())
        self.assertEqual((backup / "previous/skills/cangjie/LICENSE").read_bytes(), b"license v1\n")

    def test_concurrent_changed_file_moved_during_rename_is_restored_without_overwrite(self):
        self.legacy()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        rename = skill_update.rename_exclusive
        changed = False

        def change_before_rename(path, target):
            nonlocal changed
            if not changed and path.name == "LICENSE":
                changed = True
                path.write_bytes(b"concurrent local changes")
            return rename(path, target)

        with patch.object(skill_update, "rename_exclusive", change_before_rename):
            with self.assertRaisesRegex(OSError, "changed concurrently"):
                self.update()
        self.assertEqual((self.target / "LICENSE").read_bytes(), b"concurrent local changes")

    def test_source_changed_during_publication_rolls_back_previous_payload(self):
        self.legacy()
        before = self.contents()
        source = self.source / "cangjie/LICENSE"
        source.write_bytes(b"v2")
        publish = skill_update.publish
        changed = False

        def mutate_source(*args):
            nonlocal changed
            result = publish(*args)
            if not changed:
                changed = True
                source.write_bytes(b"source changed concurrently")
            return result

        with patch.object(skill_update, "publish", side_effect=mutate_source):
            with self.assertRaisesRegex(OSError, "changed concurrently"):
                self.update()
        self.assertEqual(self.contents(), before)
        self.assertEqual(source.read_bytes(), b"source changed concurrently")

    def test_backup_directory_replaced_by_symlink_is_not_followed(self):
        self.legacy()
        before = self.contents()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "notes.txt").write_bytes(b"keep")
        publish = skill_update.publish
        changed = False
        moved = self.base / "retained-backup"

        def replace_backup(*args):
            nonlocal changed
            result = publish(*args)
            if not changed:
                changed = True
                backup = next(self.backups.iterdir())
                backup.rename(moved)
                self.symlink(backup, outside, directory=True)
            return result

        with patch.object(skill_update, "publish", side_effect=replace_backup):
            with self.assertRaisesRegex(OSError, "Symbolic links"):
                self.update()
        self.assertEqual(self.contents(), before)
        self.assertEqual({path.name for path in outside.iterdir()}, {"notes.txt"})
        self.assertEqual((moved / "previous/skills/cangjie/LICENSE").read_bytes(), b"license v1\n")

    def test_replaced_target_root_is_retained_and_lock_protects_recovery(self):
        self.legacy()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        moved = self.base / "moved-installation"
        publish = skill_update.publish
        changed = False

        def replace_root(*args):
            nonlocal changed
            result = publish(*args)
            if not changed:
                changed = True
                self.target.rename(moved)
                self.target.mkdir()
                (self.target / "user.txt").write_bytes(b"new user directory")
            return result

        with patch.object(skill_update, "publish", side_effect=replace_root):
            with self.assertRaisesRegex(OSError, "rollback incomplete"):
                self.update()
        self.assertEqual({path.name for path in self.target.iterdir()}, {"user.txt"})
        self.assertEqual((self.target / "user.txt").read_bytes(), b"new user directory")
        self.assertTrue((self.parent / skill_update.LOCK).is_dir())
        self.assertTrue(list(moved.glob(skill_update.TEMP_PREFIX + "*.old")))

    def test_replaced_staging_file_is_not_published_or_deleted(self):
        self.legacy()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        original = (self.target / "LICENSE").read_bytes()
        publish = skill_update.publish
        replaced = []

        def replace_stage(change, stage, *args):
            if stage is not None and not replaced:
                stage.unlink()
                stage.write_bytes(b"concurrent staging replacement")
                replaced.append(stage)
            return publish(change, stage, *args)

        with patch.object(skill_update, "publish", side_effect=replace_stage):
            with self.assertRaisesRegex(OSError, "rollback incomplete"):
                self.update()
        self.assertEqual((self.target / "LICENSE").read_bytes(), original)
        self.assertEqual(replaced[0].read_bytes(), b"concurrent staging replacement")
        self.assertTrue((self.parent / skill_update.LOCK).is_dir())

    def test_partial_stage_write_keeps_recovery_lock_and_old_payload(self):
        self.legacy()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        original = (self.target / "LICENSE").read_bytes()
        write = skill_update.write_exclusive

        def fail_stage(path, data, guards):
            if path.name.endswith(".new"):
                path.write_bytes(b"partial")
                raise OSError("stage disk full")
            return write(path, data, guards)

        with patch.object(skill_update, "write_exclusive", side_effect=fail_stage):
            with self.assertRaisesRegex(OSError, "Partial staging entry retained"):
                self.update()
        self.assertEqual((self.target / "LICENSE").read_bytes(), original)
        self.assertTrue((self.parent / skill_update.LOCK).is_dir())
        retained = list(self.target.glob(skill_update.TEMP_PREFIX + "*.new"))
        self.assertEqual(len(retained), 1)
        self.assertEqual(retained[0].read_bytes(), b"partial")

    def test_concurrent_user_notes_in_new_sibling_are_not_removed_on_failure(self):
        self.legacy()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        original = (self.target / "LICENSE").read_bytes()
        foreign = self.parent / "cangjie-docs/user.txt"
        publish = skill_update.publish
        calls = 0

        def fail_with_notes(*args):
            nonlocal calls
            calls += 1
            if calls == 2:
                foreign.write_bytes(b"concurrent user notes")
                raise OSError("publish failed")
            return publish(*args)

        with patch.object(skill_update, "publish", side_effect=fail_with_notes):
            with self.assertRaisesRegex(OSError, "rollback incomplete"):
                self.update()
        self.assertEqual((self.target / "LICENSE").read_bytes(), original)
        self.assertEqual(foreign.read_bytes(), b"concurrent user notes")

    def test_directory_collision_at_payload_path_is_rejected(self):
        self.legacy()
        path = self.target / "LICENSE"
        path.unlink()
        path.mkdir()
        (path / "user.txt").write_bytes(b"keep")
        with self.assertRaisesRegex(ValueError, "regular file"):
            self.update()
        self.assertEqual((path / "user.txt").read_bytes(), b"keep")
        self.assertFalse(self.backups.exists())

    def test_default_backup_location_is_outside_skills_and_private_on_posix(self):
        with patch.object(Path, "home", return_value=self.base):
            _, backup = skill_update.update(self.target)
        self.assertEqual(backup.parent, self.base / ".cache/cangjie-skills/backups")
        self.assertNotIn(self.parent, backup.parents)
        if sys.platform != "win32":
            self.assertEqual(backup.stat().st_mode & 0o077, 0)

    def test_interrupt_during_success_cleanup_retains_lock_and_backup(self):
        self.legacy()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        remove = skill_update.remove_owned
        interrupted = False

        def interrupt_cleanup(path, *args):
            nonlocal interrupted
            if not interrupted and path.name.endswith(".old"):
                interrupted = True
                raise KeyboardInterrupt("cleanup interrupted")
            return remove(path, *args)

        with patch.object(skill_update, "remove_owned", side_effect=interrupt_cleanup):
            with self.assertRaisesRegex(OSError, "published but staging cleanup incomplete"):
                self.update()
        self.assertEqual((self.target / "LICENSE").read_bytes(), b"v2")
        self.assertTrue((self.parent / skill_update.LOCK).is_dir())
        backup = next(self.backups.iterdir())
        self.assertTrue((backup / "COMPLETE").is_file())
        self.assertEqual((backup / "previous/skills/cangjie/LICENSE").read_bytes(), b"license v1\n")

    def test_windows_reparse_point_is_rejected_even_without_is_symlink(self):
        from types import SimpleNamespace
        original_lstat = Path.lstat

        def windows_reparse(path):
            if path == self.backups:
                return SimpleNamespace(st_mode=0o040755, st_file_attributes=0x400)
            return original_lstat(path)

        with patch.object(Path, "lstat", windows_reparse):
            with self.assertRaisesRegex(ValueError, "Windows reparse points"):
                self.update()
        self.assertFalse(self.parent.exists())

    def test_plain_install_also_respects_existing_update_lock(self):
        self.parent.mkdir(parents=True)
        lock = self.parent / skill_update.LOCK
        lock.mkdir()
        (lock / "backup.txt").write_text("persistent recovery backup")
        with self.assertRaisesRegex(FileExistsError, "Existing update lock"):
            install_skill.install(self.target)
        self.assertEqual({path.name for path in self.parent.iterdir()}, {skill_update.LOCK})

    def test_concurrent_quarantine_entry_is_not_overwritten(self):
        self.legacy()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        original = (self.target / "LICENSE").read_bytes()
        rename = skill_update.rename_exclusive
        collided = []

        def collide_before_rename(source, target):
            if not collided:
                target.write_bytes(b"concurrent quarantine file")
                collided.append(target)
            return rename(source, target)

        with patch.object(skill_update, "rename_exclusive", side_effect=collide_before_rename):
            with self.assertRaisesRegex(OSError, "rollback incomplete"):
                self.update()
        self.assertEqual((self.target / "LICENSE").read_bytes(), original)
        self.assertEqual(collided[0].read_bytes(), b"concurrent quarantine file")
        self.assertTrue((self.parent / skill_update.LOCK).is_dir())

    def test_unsupported_exclusive_rename_fails_without_destroying_old_installation(self):
        self.legacy()
        before = self.contents()
        (self.source / "cangjie/LICENSE").write_bytes(b"v2")
        with patch.object(skill_update, "rename_exclusive", side_effect=OSError("exclusive rename unsupported")):
            with self.assertRaisesRegex(OSError, "exclusive rename unsupported"):
                self.update()
        self.assertEqual(self.contents(), before)
        self.assertFalse((self.parent / skill_update.LOCK).exists())
        self.assertTrue((next(self.backups.iterdir()) / "previous/skills/cangjie/LICENSE").is_file())

    def test_backup_creation_denied_does_not_claim_a_completed_backup(self):
        self.legacy()
        before = self.contents()
        mkdir = Path.mkdir

        def deny_backup(path, *args, **kwargs):
            if path == self.backups:
                raise PermissionError("backup directory denied")
            return mkdir(path, *args, **kwargs)

        with patch.object(Path, "mkdir", deny_backup):
            with self.assertRaisesRegex(OSError, "may be incomplete"):
                self.update()
        self.assertEqual(self.contents(), before)
        self.assertFalse(self.backups.exists())
        self.assertFalse((self.parent / skill_update.LOCK).exists())

    def test_first_install_writes_manifest_and_first_update_rejects_local_edit(self):
        with patch.object(install_skill, "bundle_payload_files", side_effect=lambda: bundle_payload_files(self.source)):
            count = install_skill.install(self.target)
        self.assertEqual(count, len(bundle_payload_files(self.source)))
        for name in SKILL_NAMES:
            manifest = json.loads((self.parent / name / skill_update.MANIFEST).read_text())
            self.assertEqual(manifest["schema"], 1)
            for relative, digest in manifest["files"].items():
                self.assertEqual(digest, hashlib.sha256((self.parent / name / relative).read_bytes()).hexdigest())
        self.assertFalse(any(relative.name == skill_update.MANIFEST for _, relative in bundle_payload_files(self.parent)))
        skill = self.target / "SKILL.md"
        skill.write_bytes(skill.read_bytes() + b"\nLocal custom instructions.\n")
        before = self.contents()
        with self.assertRaisesRegex(ValueError, "Modified managed file"):
            self.update()
        self.assertEqual(self.contents(), before)
        self.assertFalse(self.backups.exists())

    def test_first_install_manifest_failure_rolls_back_only_owned_files(self):
        with patch.object(install_skill, "bundle_payload_files", side_effect=lambda: bundle_payload_files(self.source)), patch.object(skill_update, "manifest_bytes", side_effect=ValueError("manifest generation failed")):
            with self.assertRaisesRegex(ValueError, "manifest generation failed"):
                install_skill.install(self.target)
        self.assertEqual(list(self.parent.iterdir()), [])

    def test_first_install_preserves_concurrently_created_manifest_collision(self):
        copy = install_skill.shutil.copyfileobj
        manifest = self.target / skill_update.MANIFEST
        added = False

        def add_foreign_manifest(source, destination):
            nonlocal added
            result = copy(source, destination)
            if not added:
                added = True
                manifest.write_bytes(b"foreign metadata")
            return result

        with patch.object(install_skill, "bundle_payload_files", side_effect=lambda: bundle_payload_files(self.source)), patch.object(install_skill.shutil, "copyfileobj", side_effect=add_foreign_manifest):
            with self.assertRaisesRegex(OSError, "cleanup incomplete"):
                install_skill.install(self.target)
        self.assertEqual(manifest.read_bytes(), b"foreign metadata")
        self.assertEqual({path.name for path in self.parent.iterdir()}, {"cangjie"})

    def test_cli_update_and_option_validation(self):
        self.legacy()
        self.assertEqual(install_skill.main(["--skills-dir", str(self.parent), "--update", "--backup-dir", str(self.backups), "--dry-run"]), 0)
        self.assertFalse(self.backups.exists())
        self.assertEqual(install_skill.main(["--destination", str(self.target), "--update", "--backup-dir", str(self.backups)]), 0)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(install_skill.main(["--destination", str(self.target)]), 1)
            for option in (["--overwrite-modified"], ["--backup-dir", str(self.backups)]):
                with self.assertRaises(SystemExit):
                    install_skill.main(["--destination", str(self.target), *option])


if __name__ == "__main__":
    unittest.main()
