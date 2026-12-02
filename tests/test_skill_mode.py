"""Offline regression for skill routing, project guidance, and doctor (MIT)."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import doctor
import project_init

ROOT = Path(__file__).resolve().parents[1]
VISIBLE = {"cangjie", "cangjie-doctor", "cangjie-docs", "cangjie-cjpm-init"}
INTERNAL = {"cangjie-init", "cangjie-cjc", "cangjie-cjpm", "cangjie-cjdb", "cangjie-cjfmt", "cangjie-cjlint"}


class SkillModeTests(unittest.TestCase):
    def test_exactly_four_visible_skills(self):
        folders = {path.name for path in (ROOT / "skills").iterdir() if path.is_dir()}
        self.assertEqual(folders, VISIBLE | INTERNAL)
        for name in folders:
            self.assertRegex(name, r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
            text = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
            frontmatter = text.split("---", 2)[1]
            self.assertIn(f"name: {name}\n", frontmatter)
            self.assertNotIn("disable-model-invocation: true", frontmatter)
            self.assertEqual("user-invocable: false" in frontmatter, name in INTERNAL)
            self.assertEqual((ROOT / "skills" / name / "LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes())
            self.assertTrue((ROOT / "skills" / name / "NOTICE.md").is_file())

    def test_main_routes_every_skill_and_preserves_language_rules(self):
        text = (ROOT / "skills/cangjie/SKILL.md").read_text(encoding="utf-8")
        for name in (VISIBLE | INTERNAL) - {"cangjie"}:
            self.assertIn(f"../{name}/SKILL.md", text)
        self.assertIn("main()", text)
        self.assertIn("不是后台进程", text)
        self.assertIn("不创建项目文件", text)


class ProjectInitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        original_exclude_plan = project_init.git_exclude_plan

        def isolated_exclude_plan(root):
            if (self.root / ".git").is_dir():
                return original_exclude_plan(root)
            return {"status": "not-a-git-project"}, None

        # Do not append exclusions to an unrelated repository enclosing /tmp.
        patch = mock.patch.object(project_init, "git_exclude_plan", side_effect=isolated_exclude_plan)
        patch.start()
        self.addCleanup(patch.stop)

    def test_create_and_repeat_are_idempotent(self):
        with mock.patch.object(project_init.shutil, "which", return_value=None):
            first = project_init.initialize(self.root)
            before = (self.root / "AGENTS.md").read_bytes()
            info = (self.root / "AGENTS.md").stat()
            second = project_init.initialize(self.root)
        self.assertEqual(first["status"], "created")
        self.assertEqual(second["status"], "unchanged")
        self.assertEqual(before, project_init.GUIDE.encode())
        self.assertEqual(info.st_mtime_ns, (self.root / "AGENTS.md").stat().st_mtime_ns)
        for name in VISIBLE | INTERNAL:
            self.assertIn(name, before.decode())

    def test_preserves_existing_bytes_and_crlf(self):
        agents = self.root / "AGENTS.md"
        original = b"# Existing project rules\r\nDo not change these."
        agents.write_bytes(original)
        with mock.patch.object(project_init.shutil, "which", return_value=None):
            result = project_init.initialize(self.root)
            second = project_init.initialize(self.root)
        self.assertEqual(result["status"], "appended")
        self.assertEqual(second["status"], "unchanged")
        raw = agents.read_bytes()
        self.assertTrue(raw.startswith(original))
        self.assertEqual(raw.count(project_init.START.encode()), 1)
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))

    def test_dry_run_writes_neither_agents_nor_exclude(self):
        self.init_git()
        exclude = self.root / ".git/info/exclude"
        before = exclude.read_bytes()
        result = project_init.initialize(self.root, dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertEqual(before, exclude.read_bytes())

    def test_conflicting_markers_and_encoding_are_not_overwritten(self):
        for raw in (project_init.START.encode(), project_init.GUIDE.replace("四个", "三个").encode(), b"\xff"):
            with self.subTest(raw=raw):
                agents = self.root / "AGENTS.md"
                agents.write_bytes(raw)
                with self.assertRaises(ValueError):
                    project_init.initialize(self.root)
                self.assertEqual(agents.read_bytes(), raw)

    def test_rejects_symlink_agents_and_exclude(self):
        if not hasattr(os, "symlink"):
            self.skipTest("symlinks unavailable")
        outside = self.root / "outside.md"
        outside.write_bytes(b"keep")
        agents = self.root / "AGENTS.md"
        try:
            agents.symlink_to(outside)
        except OSError:
            self.skipTest("symlink creation not permitted")
        with self.assertRaises((OSError, ValueError)):
            project_init.initialize(self.root)
        self.assertEqual(outside.read_bytes(), b"keep")
        agents.unlink()
        self.init_git()
        exclude = self.root / ".git/info/exclude"
        exclude.unlink()
        exclude.symlink_to(outside)
        with self.assertRaises((OSError, ValueError)):
            project_init.initialize(self.root)
        self.assertFalse(agents.exists())
        self.assertEqual(outside.read_bytes(), b"keep")

    def test_rejects_non_regular_and_oversized_agents(self):
        agents = self.root / "AGENTS.md"
        agents.mkdir()
        with self.assertRaises(ValueError):
            project_init.initialize(self.root)
        agents.rmdir()
        agents.write_bytes(b"a" * (project_init.MAX_BYTES + 1))
        with self.assertRaises(ValueError):
            project_init.initialize(self.root)

    def test_missing_windows_fstat_ids_use_consistent_path_snapshots(self):
        original_fstat = os.fstat

        def without_inode(descriptor):
            info = original_fstat(descriptor)
            return SimpleNamespace(st_dev=info.st_dev, st_ino=0, st_size=info.st_size, st_mtime_ns=info.st_mtime_ns, st_mode=info.st_mode)

        agents = self.root / "AGENTS.md"
        original = b"existing project rules\n"
        agents.write_bytes(original)
        with mock.patch.object(project_init.os, "fstat", side_effect=without_inode):
            first = project_init.initialize(self.root)
            second = project_init.initialize(self.root)
        self.assertEqual(first["status"], "appended")
        self.assertEqual(second["status"], "unchanged")
        self.assertTrue(agents.read_bytes().startswith(original))

    def test_append_refuses_a_changed_snapshot(self):
        agents = self.root / "AGENTS.md"
        agents.write_bytes(b"old")
        _, addition, info = project_init.plan_agents(agents)
        agents.write_bytes(b"concurrent user content")
        with self.assertRaises(ValueError):
            project_init.append_checked(agents, addition, info)
        self.assertEqual(agents.read_bytes(), b"concurrent user content")

    def test_create_refuses_a_concurrent_file(self):
        agents = self.root / "AGENTS.md"
        _, addition, info = project_init.plan_agents(agents)
        agents.write_bytes(b"concurrent")
        with self.assertRaises(FileExistsError):
            project_init.append_checked(agents, addition, info)
        self.assertEqual(agents.read_bytes(), b"concurrent")

    def test_root_discovery_prefers_git_then_nearest_manifest(self):
        original_exists = Path.exists

        def isolated_exists(path):
            if path.name == ".git" and self.root not in path.parents:
                return False
            return original_exists(path)

        # The test must not depend on whether a parent of the system temp dir is a repository.
        with mock.patch.object(Path, "exists", new=isolated_exists):
            (self.root / "cjpm.toml").write_text("[package]\n", encoding="utf-8")
            nested = self.root / "package/src"
            nested.mkdir(parents=True)
            (nested.parent / "cjpm.toml").write_text("[package]\n", encoding="utf-8")
            self.assertEqual(project_init.find_project_root(nested), nested.parent)
            (self.root / ".git").mkdir()
            self.assertEqual(project_init.find_project_root(nested), self.root)
            (self.root / ".git").rmdir()
            (self.root / "cjpm.toml").unlink()
            (nested.parent / "cjpm.toml").unlink()
            self.assertEqual(project_init.find_project_root(nested), nested)

    def init_git(self, *arguments):
        if not shutil.which("git"):
            self.skipTest("Git unavailable")
        subprocess.run(["git", "init", *arguments, str(self.root)], check=True, capture_output=True)

    def test_empty_template_creates_info_only_when_applying(self):
        self.init_git("--template=")
        info = self.root / ".git/info"
        before = set(self.root.rglob("*"))
        self.assertFalse(info.exists())
        preview = project_init.initialize(self.root, dry_run=True)
        self.assertEqual(preview["exclude"]["status"], "added")
        self.assertEqual(set(self.root.rglob("*")), before)
        first = project_init.initialize(self.root)
        self.assertEqual(first["status"], "created")
        self.assertEqual((info / "exclude").read_bytes(), b"/AGENTS.md\n")
        second = project_init.initialize(self.root)
        self.assertEqual(second["status"], "unchanged")
        self.assertEqual(second["exclude"]["status"], "unchanged")
        self.assertEqual((info / "exclude").read_bytes(), b"/AGENTS.md\n")
        ignored = subprocess.run(["git", "-C", str(self.root), "check-ignore", "AGENTS.md"], capture_output=True)
        self.assertEqual(ignored.returncode, 0)

    def test_empty_template_worktree_uses_missing_shared_info(self):
        self.init_git("--template=")
        worktree = self.root / "linked worktree"
        # An unborn worktree needs no commit or Git identity in the test repository.
        subprocess.run(
            ["git", "-C", str(self.root), "worktree", "add", "--orphan", "-b", "fixture", str(worktree)],
            check=True, capture_output=True,
        )
        self.assertTrue((worktree / ".git").is_file())
        common_info = self.root / ".git/info"
        self.assertFalse(common_info.exists())
        before = set(self.root.rglob("*"))
        project_init.initialize(worktree, dry_run=True)
        self.assertEqual(set(self.root.rglob("*")), before)
        result = project_init.initialize(worktree)
        self.assertEqual(result["exclude"]["status"], "added")
        self.assertEqual((common_info / "exclude").read_bytes(), b"/AGENTS.md\n")
        self.assertEqual((worktree / "AGENTS.md").read_bytes(), project_init.GUIDE.encode("utf-8"))
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertEqual(list((self.root / ".git/worktrees").glob("*/info")), [])
        self.assertEqual(project_init.initialize(worktree)["exclude"]["status"], "unchanged")
        ignored = subprocess.run(["git", "-C", str(worktree), "check-ignore", "AGENTS.md"], capture_output=True)
        self.assertEqual(ignored.returncode, 0)

    def test_exclude_rejects_a_non_directory_info_parent(self):
        self.init_git("--template=")
        info = self.root / ".git/info"
        info.write_bytes(b"existing user data")
        for dry_run in (True, False):
            with self.subTest(dry_run=dry_run), self.assertRaises((OSError, ValueError)):
                project_init.initialize(self.root, dry_run=dry_run)
            self.assertEqual(info.read_bytes(), b"existing user data")
            self.assertFalse((self.root / "AGENTS.md").exists())

    def test_exclude_rejects_a_symlink_info_parent(self):
        self.init_git("--template=")
        info = self.root / ".git/info"
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "exclude").write_bytes(b"existing outside exclusions\n")
        try:
            info.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"Symlink creation not permitted: {error}")
        for dry_run in (True, False):
            with self.subTest(dry_run=dry_run), self.assertRaises((OSError, ValueError)):
                project_init.initialize(self.root, dry_run=dry_run)
            self.assertEqual((outside / "exclude").read_bytes(), b"existing outside exclusions\n")
            self.assertFalse((self.root / "AGENTS.md").exists())

    def test_info_creation_preserves_a_concurrent_entry(self):
        self.init_git("--template=")
        info = self.root / ".git/info"
        mkdir = Path.mkdir

        def create_concurrent_file(path, *arguments, **kwargs):
            if path == info:
                path.write_bytes(b"concurrent user data")
            return mkdir(path, *arguments, **kwargs)

        with mock.patch.object(Path, "mkdir", create_concurrent_file):
            with self.assertRaises(FileExistsError):
                project_init.initialize(self.root)
        self.assertEqual(info.read_bytes(), b"concurrent user data")
        self.assertFalse((self.root / "AGENTS.md").exists())

    def test_new_info_directory_replacement_blocks_exclude_append(self):
        self.init_git("--template=")
        info = self.root / ".git/info"
        moved = self.root / "original-info"
        append = project_init.append_checked

        def replace_info(path, *arguments, **kwargs):
            if path == info / "exclude":
                info.rename(moved)
                info.mkdir()
                (info / "user.txt").write_bytes(b"concurrent user data")
            return append(path, *arguments, **kwargs)

        with mock.patch.object(project_init, "append_checked", side_effect=replace_info):
            with self.assertRaisesRegex(ValueError, "Parent directory changed"):
                project_init.initialize(self.root)
        self.assertEqual(list(moved.iterdir()), [])
        self.assertEqual({path.name for path in info.iterdir()}, {"user.txt"})
        self.assertEqual((info / "user.txt").read_bytes(), b"concurrent user data")
        self.assertFalse((self.root / "AGENTS.md").exists())

    def test_new_exclude_preserves_a_concurrent_file(self):
        self.init_git("--template=")
        exclude = self.root / ".git/info/exclude"
        append = project_init.append_checked

        def create_concurrent_exclude(path, *arguments, **kwargs):
            if path == exclude:
                path.write_bytes(b"concurrent user exclusions\n")
            return append(path, *arguments, **kwargs)

        with mock.patch.object(project_init, "append_checked", side_effect=create_concurrent_exclude):
            with self.assertRaises(FileExistsError):
                project_init.initialize(self.root)
        self.assertEqual(exclude.read_bytes(), b"concurrent user exclusions\n")
        self.assertFalse((self.root / "AGENTS.md").exists())

    def test_git_excludes_exact_path_and_is_idempotent(self):
        self.init_git()
        result = project_init.initialize(self.root)
        before = (self.root / ".git/info/exclude").read_bytes()
        second = project_init.initialize(self.root)
        self.assertEqual(result["exclude"]["pattern"], "/AGENTS.md")
        self.assertEqual(second["exclude"]["status"], "unchanged")
        self.assertEqual(before, (self.root / ".git/info/exclude").read_bytes())
        ignored = subprocess.run(["git", "-C", str(self.root), "check-ignore", "AGENTS.md"], capture_output=True)
        self.assertEqual(ignored.returncode, 0)
        child = self.root / "sub project"
        child.mkdir()
        child_result = project_init.initialize(child)
        self.assertEqual(child_result["exclude"]["pattern"], "/sub project/AGENTS.md")

    def test_git_wildmatch_characters_are_escaped(self):
        self.init_git()
        # '*' and '?' cannot be filenames on Windows; brackets are portable.
        child = self.root / "sub[1]"
        child.mkdir()
        result = project_init.initialize(child)
        self.assertEqual(result["exclude"]["pattern"], r"/sub\[1\]/AGENTS.md")
        ignored = subprocess.run(["git", "-C", str(self.root), "check-ignore", "sub[1]/AGENTS.md"], capture_output=True)
        self.assertEqual(ignored.returncode, 0)

    def test_tracked_agents_remain_tracked(self):
        self.init_git()
        agents = self.root / "AGENTS.md"
        agents.write_bytes(b"tracked project rules\n")
        subprocess.run(["git", "-C", str(self.root), "add", "AGENTS.md"], check=True, capture_output=True)
        before = (self.root / ".git/info/exclude").read_bytes()
        result = project_init.initialize(self.root)
        self.assertEqual(result["exclude"]["status"], "already-tracked")
        self.assertEqual(before, (self.root / ".git/info/exclude").read_bytes())
        tracked = subprocess.run(["git", "-C", str(self.root), "ls-files", "--error-unmatch", "AGENTS.md"], capture_output=True)
        self.assertEqual(tracked.returncode, 0)

    def test_git_uses_reported_worktree_exclude_path_without_trimming_spaces(self):
        self.init_git()
        repository = self.root / "repository "
        repository.mkdir()
        common = self.root / "common/info"
        common.mkdir(parents=True)
        exclude = common / "exclude"
        exclude.write_bytes(b"# existing common exclusions\n")
        before = (self.root / ".git/info/exclude").read_bytes()
        replies = [
            subprocess.CompletedProcess([], 0, os.fsencode(repository) + b"\n", b""),
            subprocess.CompletedProcess([], 1, b"", b"untracked"),
            subprocess.CompletedProcess([], 0, os.fsencode(exclude) + b"\n", b""),
        ]
        with mock.patch.object(project_init.subprocess, "run", side_effect=replies) as run:
            result = project_init.initialize(repository)
        self.assertEqual(result["exclude"]["pattern"], "/AGENTS.md")
        self.assertEqual(exclude.read_bytes(), b"# existing common exclusions\n/AGENTS.md\n")
        self.assertEqual(before, (self.root / ".git/info/exclude").read_bytes())
        self.assertEqual(run.call_args_list[-1].args[0][-3:], ["rev-parse", "--git-path", "info/exclude"])

    def test_cli_returns_machine_readable_error(self):
        with redirect_stdout(io.StringIO()) as output:
            status = project_init.main(["--project-root", str(self.root / "missing"), "--json"])
        self.assertEqual(status, 1)
        self.assertEqual(json.loads(output.getvalue())["status"], "error")


class DoctorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def test_default_discovery_is_read_only_and_does_not_run_tools(self):
        def which(name):
            return str(self.root / name) if name in {"cjc", "cjpm"} else None
        with mock.patch.object(doctor.shutil, "which", side_effect=which), mock.patch.object(doctor.subprocess, "run") as run:
            result = doctor.diagnose(self.root)
        run.assert_not_called()
        self.assertTrue(result["ok"])
        self.assertFalse(result["probed"])
        self.assertEqual(set(result["tools"]), set(doctor.TOOLS))
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_task_specific_required_tools(self):
        with mock.patch.object(doctor.shutil, "which", side_effect=lambda name: "/tool/cjfmt" if name == "cjfmt" else None):
            result = doctor.diagnose(self.root, required=["cjfmt"])
            missing = doctor.diagnose(self.root)
        self.assertTrue(result["ok"])
        self.assertFalse(missing["ok"])
        self.assertEqual(missing["missing_required"], ["cjc", "cjpm"])

    def test_only_compiler_and_manager_are_probed(self):
        result = subprocess.CompletedProcess([], 0, b"version 1.0.5\n", b"")
        with mock.patch.object(doctor.shutil, "which", side_effect=lambda name: f"/tools/{name}"), mock.patch.object(doctor.subprocess, "run", return_value=result) as run:
            report = doctor.diagnose(self.root, probe=True, timeout=3)
        self.assertTrue(report["ok"])
        self.assertEqual(run.call_count, 2)
        self.assertEqual([call.args[0] for call in run.call_args_list], [["/tools/cjc", "-v"], ["/tools/cjpm", "-v"]])
        self.assertTrue(all(call.kwargs["timeout"] == 3 for call in run.call_args_list))

    def test_timeout_preserves_partial_output_and_fails(self):
        timeout = subprocess.TimeoutExpired(["cjc", "-v"], 1, output=b"partial version", stderr=b"details")
        with mock.patch.object(doctor.shutil, "which", return_value="/tools/tool"), mock.patch.object(doctor.subprocess, "run", side_effect=timeout):
            report = doctor.diagnose(self.root, probe=True, timeout=1)
        self.assertFalse(report["ok"])
        self.assertEqual(report["failed_probes"], ["cjc", "cjpm"])
        self.assertIn("partial version", report["tools"]["cjc"]["version"]["output"])

    def test_nonzero_empty_and_startup_failures_are_not_versions(self):
        for failure in (subprocess.CompletedProcess([], 2, b"bad", b"error"), subprocess.CompletedProcess([], 0, b"", b""), OSError("cannot start")):
            with self.subTest(failure=failure), mock.patch.object(doctor.subprocess, "run", side_effect=failure if isinstance(failure, OSError) else None, return_value=failure):
                self.assertEqual(doctor.probe_version("cjc", 2, self.root)["status"], "error")

    def test_manifest_minimum_is_information_not_version_match(self):
        (self.root / "cjpm.toml").write_text('[package]\ncjc-version = "1.0.0" # minimum\n', encoding="utf-8")
        with mock.patch.object(doctor.shutil, "which", return_value="/tools/tool"):
            report = doctor.diagnose(self.root)
        self.assertEqual(report["project"]["minimum_cjc_version"], "1.0.0")
        self.assertTrue(report["ok"])
        self.assertIn("not compilation", report["note"])

    def test_invalid_manifest_is_reported_without_overwrite(self):
        manifest = self.root / "cjpm.toml"
        manifest.write_bytes(b"\xff")
        with mock.patch.object(doctor.shutil, "which", return_value="/tools/tool"):
            report = doctor.diagnose(self.root)
        self.assertFalse(report["ok"])
        self.assertIn("error", report["project"])
        self.assertEqual(manifest.read_bytes(), b"\xff")

    def test_timeout_and_required_validation(self):
        for timeout in (0, -1, float("inf"), float("nan")):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                doctor.diagnose(self.root, timeout=timeout)
        for required in ([], ["unknown"]):
            with self.assertRaises(ValueError):
                doctor.diagnose(self.root, required=required)

    def test_cli_json_failure_and_success(self):
        with mock.patch.object(doctor.shutil, "which", return_value=None), redirect_stdout(io.StringIO()) as output:
            status = doctor.main(["--project-root", str(self.root), "--json"])
        self.assertEqual(status, 1)
        self.assertFalse(json.loads(output.getvalue())["ok"])
        with mock.patch.object(doctor.shutil, "which", return_value="/tools/tool"), redirect_stdout(io.StringIO()) as output:
            status = doctor.main(["--project-root", str(self.root), "--json"])
        self.assertEqual(status, 0)
        self.assertTrue(json.loads(output.getvalue())["ok"])


class BundleModeSmokeTests(unittest.TestCase):
    def test_installed_doctor_docs_and_project_init_run_independently(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            installed = root / "installed"
            project = root / "project"
            project.mkdir()
            env = dict(os.environ, PATH="", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
            env.pop("PYTHONPATH", None)
            env.pop("PYTHONHOME", None)

            def run(script, *arguments):
                return subprocess.run([sys.executable, "-B", str(script), *arguments], cwd=str(root), env=env, capture_output=True, timeout=30)

            result = run(ROOT / "scripts/install_skill.py", "--skills-dir", str(installed))
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
            scripts = installed / "cangjie/scripts"
            result = run(scripts / "doctor.py", "--project-root", str(project), "--json")
            self.assertEqual(result.returncode, 1)  # PATH is deliberately empty, not a CI SDK dependency.
            report = json.loads(result.stdout)
            self.assertEqual(report["missing_required"], ["cjc", "cjpm"])
            self.assertEqual(set(report["tools"]), set(doctor.TOOLS))
            self.assertFalse((project / "AGENTS.md").exists())
            result = run(scripts / "cloud_docs.py", "search", "cjpm", "--area", "tools", "--json")
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
            self.assertTrue(json.loads(result.stdout))
            for options, expected in ((["--dry-run"], "created"), ([], "created"), ([], "unchanged")):
                result = run(scripts / "project_init.py", "--project-root", str(project), "--json", *options)
                self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
                report = json.loads(result.stdout)
                self.assertEqual(report["status"], expected)
                self.assertEqual(report["exclude"]["status"], "git-unavailable")
                self.assertEqual((project / "AGENTS.md").exists(), not bool(options))
            self.assertEqual((project / "AGENTS.md").read_text(encoding="utf-8"), project_init.GUIDE)


class UpdateCliSmokeTests(unittest.TestCase):
    def test_cli_updates_legacy_without_deletion_and_preserves_custom_notes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            installed = root / "skills"
            primary = installed / "cangjie"
            primary.mkdir(parents=True)
            legacy = "---\nname: cangjie\ndescription: Legacy Cangjie installation\n---\n\n# Old installed guide\n"
            legacy_bytes = legacy.replace("\n", "\r\n").encode("utf-8")
            (primary / "SKILL.md").write_bytes(legacy_bytes)
            shutil.copyfile(ROOT / "LICENSE", primary / "LICENSE")
            shutil.copyfile(ROOT / "skills/cangjie/NOTICE.md", primary / "NOTICE.md")
            notes = primary / "references/local-notes.md"
            notes.parent.mkdir()
            notes.write_bytes(b"local notes: preserve exactly\n")
            backup = root / "backups"
            env = dict(os.environ, PATH="", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
            env.pop("PYTHONPATH", None)
            env.pop("PYTHONHOME", None)

            def run(*arguments):
                return subprocess.run(
                    [sys.executable, "-B", str(ROOT / "scripts/install_skill.py"), "--skills-dir", str(installed), "--backup-dir", str(backup), "--update", *arguments],
                    cwd=str(root), env=env, capture_output=True, timeout=30,
                )

            before = {path.relative_to(installed): path.read_bytes() for path in installed.rglob("*") if path.is_file()}
            preview = run("--dry-run")
            self.assertEqual(preview.returncode, 0, preview.stderr.decode(errors="replace"))
            self.assertEqual(before, {path.relative_to(installed): path.read_bytes() for path in installed.rglob("*") if path.is_file()})
            self.assertFalse(backup.exists())
            updated = run()
            self.assertEqual(updated.returncode, 0, updated.stderr.decode(errors="replace"))
            expected = (ROOT / "skills/cangjie/SKILL.md").read_bytes()
            self.assertEqual((primary / "SKILL.md").read_bytes(), expected)
            self.assertEqual(notes.read_bytes(), b"local notes: preserve exactly\n")
            self.assertEqual({path.name for path in installed.iterdir() if path.is_dir()}, VISIBLE | INTERNAL)
            saved_guides = list(backup.rglob("SKILL.md"))
            self.assertTrue(any(path.read_bytes() == legacy_bytes for path in saved_guides))
            repeated = run()
            self.assertEqual(repeated.returncode, 0, repeated.stderr.decode(errors="replace"))
            modified = expected + b"\nLocal managed-file edit\n"
            (primary / "SKILL.md").write_bytes(modified)
            refused = run()
            self.assertEqual(refused.returncode, 1)
            self.assertEqual((primary / "SKILL.md").read_bytes(), modified)
            approved = run("--overwrite-modified")
            self.assertEqual(approved.returncode, 0, approved.stderr.decode(errors="replace"))
            self.assertEqual((primary / "SKILL.md").read_bytes(), expected)
            self.assertEqual(notes.read_bytes(), b"local notes: preserve exactly\n")
