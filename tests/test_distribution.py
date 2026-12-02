import contextlib
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import install_skill
import package_skill
from skill_files import SKILL_NAMES, bundle_payload_files, payload_files


class DistributionTests(unittest.TestCase):
    # Resolve trusted temp roots before constructing payload and destination paths;
    # links introduced below those roots must still exercise the rejection checks.
    def make_bundle(self, source):
        for name in SKILL_NAMES:
            skill = source / name
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text(f"---\nname: {name}\n---\n", encoding="utf-8")
            for filename in ("LICENSE", "NOTICE.md"):
                (skill / filename).write_text("fixture", encoding="utf-8")
        shared = source / "cangjie"
        (shared / "references").mkdir()
        (shared / "references/api-map.json").write_text("{}", encoding="utf-8")
        return source

    def symlink(self, link, target, *, directory=False):
        try:
            link.symlink_to(target, target_is_directory=directory)
        except OSError as error:
            self.skipTest(f"Symlinks are unavailable: {error}")

    def test_bundle_skill_names_use_hyphens(self):
        self.assertEqual(set(SKILL_NAMES), {
            "cangjie", "cangjie-doctor", "cangjie-docs", "cangjie-cjpm-init",
            "cangjie-init", "cangjie-cjc", "cangjie-cjpm", "cangjie-cjdb",
            "cangjie-cjfmt", "cangjie-cjlint",
        })
        self.assertEqual(len(SKILL_NAMES), 10)
        self.assertFalse(any("_" in name for name in SKILL_NAMES))
        for name in SKILL_NAMES:
            self.assertRegex(name, r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

    def test_bundle_requires_each_skill_and_excludes_unrelated_skills(self):
        with tempfile.TemporaryDirectory() as directory:
            source = self.make_bundle(Path(directory).resolve() / "source")
            unrelated = source / "unrelated"
            unrelated.mkdir()
            (unrelated / "SKILL.md").write_text("private")
            files = bundle_payload_files(source)
            self.assertEqual({relative.parts[0] for _, relative in files}, set(SKILL_NAMES))
            self.assertEqual(len(files), len(SKILL_NAMES) * 3 + 1)
            (source / "cangjie-cjlint/SKILL.md").unlink()
            with self.assertRaisesRegex(ValueError, "cangjie-cjlint.*SKILL.md"):
                bundle_payload_files(source)

    def test_bundle_requires_license_and_notice_in_every_skill(self):
        with tempfile.TemporaryDirectory() as directory:
            source = self.make_bundle(Path(directory).resolve() / "source")
            for name in SKILL_NAMES:
                for filename in ("LICENSE", "NOTICE.md"):
                    with self.subTest(skill=name, filename=filename):
                        path = source / name / filename
                        content = path.read_bytes()
                        path.unlink()
                        with self.assertRaisesRegex(ValueError, filename.replace(".", r"\.")):
                            bundle_payload_files(source)
                        path.write_bytes(content)

    def test_bundle_rejects_symlink_skill_root_and_source_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            source = self.make_bundle(base / "source")
            sibling = source / "cangjie-docs"
            moved = base / "moved"
            sibling.rename(moved)
            self.symlink(sibling, moved, directory=True)
            with self.assertRaisesRegex(ValueError, "Symbolic links"):
                bundle_payload_files(source)
            sibling.unlink()
            moved.rename(sibling)
            alias = base / "alias"
            self.symlink(alias, source, directory=True)
            with self.assertRaisesRegex(ValueError, "Symbolic links"):
                bundle_payload_files(alias)

    def test_bundle_rejects_nested_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            source = self.make_bundle(Path(directory).resolve() / "source")
            link = source / "cangjie-docs/references"
            self.symlink(link, source / "cangjie/references", directory=True)
            with self.assertRaisesRegex(ValueError, "symbolic links"):
                bundle_payload_files(source)

    def test_existing_sibling_aborts_before_installing_any_skill(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory).resolve() / "skills"
            existing = parent / "cangjie-cjlint"
            existing.mkdir(parents=True)
            (existing / "user.txt").write_text("keep")
            with self.assertRaisesRegex(FileExistsError, "cangjie-cjlint"):
                install_skill.install(parent / "cangjie")
            self.assertEqual({path.name for path in parent.iterdir()}, {"cangjie-cjlint"})
            self.assertEqual((existing / "user.txt").read_text(), "keep")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(install_skill.main(["--skills-dir", str(parent), "--dry-run"]), 1)

    def test_install_rejects_symlink_sibling_and_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            real = base / "real"
            real.mkdir()
            alias = base / "alias"
            self.symlink(alias, real, directory=True)
            with self.assertRaisesRegex(ValueError, "Symbolic links"):
                install_skill.install(alias / "cangjie")
            self.assertEqual(list(real.iterdir()), [])
            sibling = real / "cangjie-cjlint"
            for referent in (base / "missing", base):
                self.symlink(sibling, referent, directory=True)
                try:
                    with self.assertRaises(FileExistsError):
                        install_skill.install(real / "cangjie")
                    self.assertEqual(list(real.iterdir()), [sibling])
                finally:
                    sibling.unlink()

    def test_late_sibling_failure_rolls_back_whole_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory).resolve() / "skills"
            copy = install_skill.shutil.copyfileobj

            def fail_last(source, destination):
                if Path(destination.name).parts[-2] == "cangjie-cjlint":
                    destination.write(b"partial")
                    raise OSError("last sibling failed")
                return copy(source, destination)

            with patch.object(install_skill.shutil, "copyfileobj", side_effect=fail_last):
                with self.assertRaisesRegex(OSError, "last sibling failed"):
                    install_skill.install(parent / "cangjie")
            self.assertEqual(list(parent.iterdir()), [])

    def test_keyboard_interrupt_rolls_back_whole_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory).resolve() / "skills"
            with patch.object(install_skill.shutil, "copyfileobj", side_effect=KeyboardInterrupt("interrupted")):
                with self.assertRaises(KeyboardInterrupt):
                    install_skill.install(parent / "cangjie")
            self.assertEqual(list(parent.iterdir()), [])

    def test_failed_install_preserves_foreign_file_in_other_sibling(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory).resolve() / "skills"
            foreign = parent / "cangjie-docs/user.txt"

            def fail_copy(source, destination):
                foreign.write_text("keep")
                raise OSError("interrupted")

            with patch.object(install_skill.shutil, "copyfileobj", side_effect=fail_copy):
                with self.assertRaisesRegex(OSError, "cleanup incomplete"):
                    install_skill.install(parent / "cangjie")
            self.assertEqual({path.name for path in parent.iterdir()}, {"cangjie-docs"})
            self.assertEqual(foreign.read_text(), "keep")

    def test_skills_directory_and_legacy_primary_destination(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()) as output:
            base = Path(directory).resolve()
            parent = base / "skills"
            self.assertEqual(install_skill.main(["--skills-dir", str(parent), "--dry-run"]), 0)
            self.assertFalse(parent.exists())
            for name in SKILL_NAMES:
                self.assertIn(str(parent / name), output.getvalue())
            self.assertEqual(install_skill.main(["--skills-dir", str(parent)]), 0)
            self.assertEqual({path.name for path in parent.iterdir()}, set(SKILL_NAMES))
            legacy = base / "legacy/cangjie"
            self.assertGreater(install_skill.install(legacy), 10)
            self.assertTrue((legacy / "SKILL.md").is_file())
            self.assertFalse((legacy / "cangjie").exists())
            for name in SKILL_NAMES[1:]:
                self.assertTrue((legacy.parent / name / "SKILL.md").is_file())

    def test_primary_destination_must_not_collide_with_sibling(self):
        with tempfile.TemporaryDirectory() as directory:
            for name in ("cangjie-docs", "renamed"):
                with self.assertRaisesRegex(ValueError, "must be named cangjie"):
                    install_skill.install(Path(directory).resolve() / name)
            self.assertEqual(list(Path(directory).resolve().iterdir()), [])

    @unittest.skipIf(sys.platform == "win32", "Windows cannot rename a skill containing an open payload file")
    def test_install_preserves_replaced_root_and_does_not_follow_its_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            target = base / "skills/cangjie"
            moved = base / "moved"
            outside = base / "outside"
            outside.mkdir()
            (outside / "user.txt").write_text("keep")
            copy = install_skill.shutil.copyfileobj
            replaced = False

            def replace_root(source, destination):
                nonlocal replaced
                copy(source, destination)
                if not replaced:
                    replaced = True
                    target.rename(moved)
                    self.symlink(target, outside, directory=True)

            with patch.object(install_skill.shutil, "copyfileobj", side_effect=replace_root):
                with self.assertRaisesRegex(OSError, "cleanup incomplete"):
                    install_skill.install(target)
            self.assertTrue(target.is_symlink())
            self.assertTrue(moved.is_dir())
            self.assertEqual({path.name for path in outside.iterdir()}, {"user.txt"})
            self.assertEqual((outside / "user.txt").read_text(), "keep")
            self.assertEqual(list(target.parent.iterdir()), [target])

    @unittest.skipIf(sys.platform == "win32", "Windows cannot rename a directory containing an open payload file")
    def test_install_preserves_replaced_nested_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            target = base / "skills/cangjie"
            moved = base / "moved"
            outside = base / "outside"
            outside.mkdir()
            (outside / "user.txt").write_text("keep")
            copy = install_skill.shutil.copyfileobj
            replaced = False

            def replace_directory(source, destination):
                nonlocal replaced
                copy(source, destination)
                parent = Path(destination.name).parent
                if not replaced and parent.name == "references":
                    replaced = True
                    parent.rename(moved)
                    self.symlink(parent, outside, directory=True)

            with patch.object(install_skill.shutil, "copyfileobj", side_effect=replace_directory):
                with self.assertRaisesRegex(OSError, "cleanup incomplete"):
                    install_skill.install(target)
            self.assertTrue((target / "references").is_symlink())
            self.assertEqual({path.name for path in outside.iterdir()}, {"user.txt"})
            self.assertEqual((outside / "user.txt").read_text(), "keep")
            self.assertEqual(list(target.parent.iterdir()), [target])

    def test_package_dry_run_is_read_only_and_lists_all_skills(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()) as output:
            target = Path(directory).resolve() / "missing/output"
            self.assertEqual(package_skill.main(["--output", str(target), "--dry-run"]), 0)
            self.assertFalse(target.exists())
            for name in SKILL_NAMES:
                self.assertIn(f"skills/{name}/", output.getvalue())
            target.mkdir(parents=True)
            (target / ".cangjie-package.lock").mkdir()
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(package_skill.main(["--output", str(target), "--dry-run"]), 1)

    def test_package_rejects_symlink_output_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            real = base / "real"
            real.mkdir()
            alias = base / "alias"
            self.symlink(alias, real, directory=True)
            with self.assertRaisesRegex(ValueError, "Symbolic links"):
                package_skill.package(alias)
            self.assertEqual(list(real.iterdir()), [])

    def test_public_navigation_json_is_required_but_other_json_is_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory).resolve()
            for name in ("SKILL.md", "LICENSE", "NOTICE.md"):
                (source / name).write_text("fixture", encoding="utf-8")
            references = source / "references"
            references.mkdir()
            navigation = references / "api-map.json"
            navigation.write_text("{}", encoding="utf-8")
            (references / "credentials.json").write_text("{}", encoding="utf-8")
            selected = {path.as_posix() for _, path in payload_files(source)}
            self.assertIn("references/api-map.json", selected)
            self.assertNotIn("references/credentials.json", selected)
            navigation.unlink()
            with self.assertRaisesRegex(ValueError, "api-map"):
                payload_files(source)

    def test_failed_install_removes_only_its_partial_files_and_can_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve() / "skills/cangjie"
            copy = install_skill.shutil.copyfileobj
            calls = 0

            def fail_second(source, destination):
                nonlocal calls
                calls += 1
                if calls == 2:
                    destination.write(b"partial")
                    raise OSError("disk full")
                return copy(source, destination)

            with patch.object(install_skill.shutil, "copyfileobj", side_effect=fail_second):
                with self.assertRaisesRegex(OSError, "disk full"):
                    install_skill.install(target)
            self.assertFalse(target.exists())
            self.assertGreater(install_skill.install(target), 10)

    def test_failed_install_reports_cleanup_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve() / "cangjie"
            rmdir = Path.rmdir

            def fail_cleanup(path):
                if path == target:
                    raise PermissionError("cleanup denied")
                return rmdir(path)

            with patch.object(install_skill.shutil, "copyfileobj", side_effect=OSError("disk full")), patch.object(Path, "rmdir", fail_cleanup):
                with self.assertRaisesRegex(OSError, "cleanup incomplete") as result:
                    install_skill.install(target)
            self.assertIn(str(target), str(result.exception))
            self.assertIn("disk full", str(result.exception))
            self.assertTrue(target.is_dir())

    def test_failed_install_preserves_concurrently_added_files(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve() / "cangjie"

            def fail_copy(source, destination):
                (target / "user.txt").write_text("keep", encoding="utf-8")
                raise OSError("copy failed")

            with patch.object(install_skill.shutil, "copyfileobj", side_effect=fail_copy):
                with self.assertRaisesRegex(OSError, "cleanup incomplete"):
                    install_skill.install(target)
            self.assertEqual((target / "user.txt").read_text(), "keep")
            self.assertEqual(list(target.iterdir()), [target / "user.txt"])

    @unittest.skipIf(sys.platform == "win32", "Windows cannot replace a payload file while it is open")
    def test_failed_install_preserves_replaced_payload_file(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve() / "cangjie"
            replaced = []

            def replace_copy(source, destination):
                path = Path(destination.name)
                path.unlink()
                path.write_text("user replacement", encoding="utf-8")
                replaced.append(path)
                raise OSError("copy interrupted")

            with patch.object(install_skill.shutil, "copyfileobj", side_effect=replace_copy):
                with self.assertRaisesRegex(OSError, "entry was replaced"):
                    install_skill.install(target)
            self.assertEqual(replaced[0].read_text(), "user replacement")

    def test_package_rejects_symlink_artifact_targets(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory).resolve()
            referent = output / "user-file"
            referent.write_text("keep")
            for name in ("cangjie-skill.zip", "SHA256SUMS"):
                target = output / name
                try:
                    target.symlink_to(referent)
                except OSError as error:
                    self.skipTest(f"Symlinks are unavailable: {error}")
                try:
                    with self.assertRaisesRegex(ValueError, "regular file"):
                        package_skill.package(output)
                    self.assertTrue(target.is_symlink())
                    self.assertEqual(referent.read_text(), "keep")
                    self.assertEqual({path.name for path in output.iterdir()}, {name, "user-file"})
                finally:
                    target.unlink()

    def test_package_cli_reports_existing_lock_without_traceback(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory).resolve()
            (output / ".cangjie-package.lock").mkdir()
            result = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/package_skill.py"), "--output", str(output)],
                capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("publication lock", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_install_rejects_existing_and_dangling_symlinks(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory).resolve()
            existing = base / "existing"
            existing.mkdir()
            (existing / "user.txt").write_text("keep")
            for referent in (existing, base / "missing"):
                target = base / "cangjie"
                try:
                    target.symlink_to(referent, target_is_directory=True)
                except OSError as error:
                    self.skipTest(f"Symlinks are unavailable: {error}")
                try:
                    with self.assertRaises(FileExistsError):
                        install_skill.install(target)
                    self.assertTrue(target.is_symlink())
                    self.assertEqual((existing / "user.txt").read_text(), "keep")
                finally:
                    target.unlink()

    def old_artifacts(self, output, names=("cangjie-skill.zip", "SHA256SUMS")):
        old = {"cangjie-skill.zip": b"previous archive", "SHA256SUMS": b"previous checksum\n"}
        for name in names:
            (output / name).write_bytes(old[name])
        return {name: old[name] for name in names}

    def assert_artifacts(self, output, expected):
        self.assertEqual({path.name for path in output.iterdir()}, set(expected))
        for name, content in expected.items():
            self.assertEqual((output / name).read_bytes(), content)

    def test_failed_zip_build_preserves_previous_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory).resolve()
            old = self.old_artifacts(output)
            missing = output / "missing-source"
            with patch.object(package_skill, "bundle_payload_files", return_value=[(missing, Path("cangjie/SKILL.md"))]):
                with self.assertRaises(OSError):
                    package_skill.package(output)
            self.assert_artifacts(output, old)

    def test_failed_checksum_build_preserves_previous_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory).resolve()
            old = self.old_artifacts(output)
            with patch.object(Path, "write_text", side_effect=PermissionError("checksum write failed")):
                with self.assertRaisesRegex(OSError, "checksum write failed"):
                    package_skill.package(output)
            self.assert_artifacts(output, old)

    def test_failed_first_publish_preserves_previous_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory).resolve()
            old = self.old_artifacts(output)
            with patch.object(Path, "replace", side_effect=PermissionError("publish failed")):
                with self.assertRaisesRegex(OSError, "publish failed"):
                    package_skill.package(output)
            self.assert_artifacts(output, old)

    def test_failed_second_publish_restores_complete_or_partial_previous_pair(self):
        names = ("cangjie-skill.zip", "SHA256SUMS")
        for previous in ((), names[:1], names[1:], names):
            with self.subTest(previous=previous), tempfile.TemporaryDirectory() as directory:
                output = Path(directory).resolve()
                old = self.old_artifacts(output, previous)
                replace = Path.replace

                def fail_checksum(path, target):
                    if path.name == "SHA256SUMS":
                        raise PermissionError("checksum publish failed")
                    return replace(path, target)

                with patch.object(Path, "replace", fail_checksum):
                    with self.assertRaisesRegex(OSError, "checksum publish failed"):
                        package_skill.package(output)
                self.assert_artifacts(output, old)

    def test_interrupt_immediately_after_replacement_restores_previous_pair(self):
        for name in ("cangjie-skill.zip", "SHA256SUMS"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                output = Path(directory).resolve()
                old = self.old_artifacts(output)
                replace = Path.replace

                def interrupt_after_replace(path, target):
                    result = replace(path, target)
                    if path.name == name:
                        raise KeyboardInterrupt("publication interrupted")
                    return result

                with patch.object(Path, "replace", interrupt_after_replace):
                    with self.assertRaises(KeyboardInterrupt):
                        package_skill.package(output)
                self.assert_artifacts(output, old)

    def test_failed_rollback_reports_and_retains_recovery_files(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory).resolve()
            old = self.old_artifacts(output)
            replace = Path.replace

            def fail_publish_and_restore(path, target):
                if path.name in ("SHA256SUMS", "previous-cangjie-skill.zip"):
                    raise PermissionError("replacement denied")
                return replace(path, target)

            with patch.object(Path, "replace", fail_publish_and_restore):
                with self.assertRaisesRegex(OSError, "rollback incomplete") as result:
                    package_skill.package(output)
            recovery = list(output.glob(".cangjie-package-*/previous-cangjie-skill.zip"))
            self.assertEqual(len(recovery), 1)
            self.assertEqual(recovery[0].read_bytes(), old["cangjie-skill.zip"])
            self.assertIn(str(recovery[0].parent), str(result.exception))
            self.assertTrue((output / ".cangjie-package.lock").is_dir())

    def test_existing_publication_lock_is_not_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory).resolve()
            old = self.old_artifacts(output)
            lock = output / ".cangjie-package.lock"
            lock.mkdir()
            (lock / "user.txt").write_text("keep")
            with self.assertRaisesRegex(OSError, "publication lock"):
                package_skill.package(output)
            self.assertEqual((lock / "user.txt").read_text(), "keep")
            for name, content in old.items():
                self.assertEqual((output / name).read_bytes(), content)

    def test_install_is_complete_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory).resolve() / "skills/cangjie"
            self.assertGreater(install_skill.install(target), 10)
            for source, relative in bundle_payload_files():
                self.assertEqual(source.read_bytes(), (target.parent / relative).read_bytes())
            self.assertEqual({path.name for path in target.parent.iterdir()}, set(SKILL_NAMES))
            marker = target / "user.txt"
            marker.write_text("keep")
            with self.assertRaises(FileExistsError):
                install_skill.install(target)
            self.assertEqual(marker.read_text(), "keep")

    def test_dry_run_and_assistant_locations(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            project = Path(directory).resolve()
            for assistant, location in install_skill.LOCATIONS.items():
                self.assertEqual(install_skill.main(["--assistant", assistant, "--project", str(project), "--dry-run"]), 0)
                self.assertFalse((project / location).exists())
            self.assertEqual(install_skill.main(["--assistant", "claude", "--project", str(project)]), 0)
            self.assertTrue((project / ".claude/skills/cangjie/LICENSE").is_file())

    def test_existing_destination_is_reported(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(install_skill.main(["--destination", str(Path(directory).resolve())]), 1)

    def test_archive_is_reproducible_and_self_contained(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory).resolve()
            archive = package_skill.package(output)
            original = archive.read_bytes()
            package_skill.package(output)
            self.assertEqual(original, archive.read_bytes())
            self.assertEqual((output / "SHA256SUMS").read_text().split()[0], hashlib.sha256(original).hexdigest())
            with zipfile.ZipFile(archive) as stream:
                names = stream.namelist()
                self.assertIn("skills/cangjie/LICENSE", names)
                self.assertIn("skills/cangjie/NOTICE.md", names)
                self.assertEqual({Path(name).parts[1] for name in names}, set(SKILL_NAMES))
                for name in SKILL_NAMES:
                    for filename in ("SKILL.md", "LICENSE", "NOTICE.md"):
                        self.assertIn(f"skills/{name}/{filename}", names)
                    skill_text = stream.read(f"skills/{name}/SKILL.md").decode("utf-8")
                    declared = [line.removeprefix("name:").strip() for line in skill_text.splitlines() if line.startswith("name:")]
                    self.assertEqual(declared, [name])
                    self.assertRegex(declared[0], r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
                self.assertTrue(all(name.startswith("skills/") for name in names))
                self.assertFalse(any("__pycache__" in name or name.endswith(".pyc") for name in names))
                stream.extractall(output / "unpacked")
            skill = output / "unpacked/skills/cangjie"
            result = subprocess.run([sys.executable, "-B", str(skill / "scripts/cloud_docs.py"), "search", "Option", "--lang", "all"], capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([sys.executable, "-B", str(skill / "scripts/test_cloud_docs.py")], capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
