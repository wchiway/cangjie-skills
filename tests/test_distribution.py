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
from skill_files import payload_files


class DistributionTests(unittest.TestCase):
    def test_public_navigation_json_is_required_but_other_json_is_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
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
            target = Path(directory) / "skills/cangjie"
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
            target = Path(directory) / "cangjie"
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
            target = Path(directory) / "cangjie"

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
            target = Path(directory) / "cangjie"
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
            output = Path(directory)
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
            output = Path(directory)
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
            base = Path(directory)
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
            output = Path(directory)
            old = self.old_artifacts(output)
            missing = output / "missing-source"
            with patch.object(package_skill, "payload_files", return_value=[(missing, Path("SKILL.md"))]):
                with self.assertRaises(OSError):
                    package_skill.package(output)
            self.assert_artifacts(output, old)

    def test_failed_checksum_build_preserves_previous_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            old = self.old_artifacts(output)
            with patch.object(Path, "write_text", side_effect=PermissionError("checksum write failed")):
                with self.assertRaisesRegex(OSError, "checksum write failed"):
                    package_skill.package(output)
            self.assert_artifacts(output, old)

    def test_failed_first_publish_preserves_previous_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            old = self.old_artifacts(output)
            with patch.object(Path, "replace", side_effect=PermissionError("publish failed")):
                with self.assertRaisesRegex(OSError, "publish failed"):
                    package_skill.package(output)
            self.assert_artifacts(output, old)

    def test_failed_second_publish_restores_complete_or_partial_previous_pair(self):
        names = ("cangjie-skill.zip", "SHA256SUMS")
        for previous in ((), names[:1], names[1:], names):
            with self.subTest(previous=previous), tempfile.TemporaryDirectory() as directory:
                output = Path(directory)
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
                output = Path(directory)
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
            output = Path(directory)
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
            output = Path(directory)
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
            target = Path(directory) / "skills/cangjie"
            self.assertGreater(install_skill.install(target), 10)
            for source, relative in payload_files():
                self.assertEqual(source.read_bytes(), (target / relative).read_bytes())
            marker = target / "user.txt"
            marker.write_text("keep")
            with self.assertRaises(FileExistsError):
                install_skill.install(target)
            self.assertEqual(marker.read_text(), "keep")

    def test_dry_run_and_assistant_locations(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            project = Path(directory)
            for assistant, location in install_skill.LOCATIONS.items():
                self.assertEqual(install_skill.main(["--assistant", assistant, "--project", directory, "--dry-run"]), 0)
                self.assertFalse((project / location).exists())
            self.assertEqual(install_skill.main(["--assistant", "claude", "--project", directory]), 0)
            self.assertTrue((project / ".claude/skills/cangjie/LICENSE").is_file())

    def test_existing_destination_is_reported(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(install_skill.main(["--destination", directory]), 1)

    def test_archive_is_reproducible_and_self_contained(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            archive = package_skill.package(output)
            original = archive.read_bytes()
            package_skill.package(output)
            self.assertEqual(original, archive.read_bytes())
            self.assertEqual((output / "SHA256SUMS").read_text().split()[0], hashlib.sha256(original).hexdigest())
            with zipfile.ZipFile(archive) as stream:
                names = stream.namelist()
                self.assertIn("cangjie/LICENSE", names)
                self.assertIn("cangjie/NOTICE.md", names)
                self.assertFalse(any("__pycache__" in name or name.endswith(".pyc") for name in names))
                stream.extractall(output / "unpacked")
            skill = output / "unpacked/cangjie"
            result = subprocess.run([sys.executable, "-B", str(skill / "scripts/cloud_docs.py"), "search", "Option", "--lang", "all"], capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([sys.executable, "-B", str(skill / "scripts/test_cloud_docs.py")], capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
