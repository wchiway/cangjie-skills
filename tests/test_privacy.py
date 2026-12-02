"""Local publication checks; findings never print matched private values (MIT)."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

# Generic signatures only: do not embed the current user's name, email or keys.
PRIVATE_TEXT = (
    ("literal user-home path", re.compile(r"/(?:home|Users|mnt/[A-Za-z]/Users)/[^/\s\"'<>]+/")),
    ("literal Windows user path", re.compile(r"[A-Za-z]:[\\/]Users[\\/][^\\/\s\"'<>]+[\\/]", re.I)),
    ("private key header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("AWS access key", re.compile(r"(?:AKIA|ASIA)[0-9A-Z]{16}")),
    ("GitHub access token", re.compile(r"gh(?:p|o|u|s|r)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}")),
    ("API secret key", re.compile(r"sk-(?:ant-|proj-)?[A-Za-z0-9_-]{24,}")),
    ("literal bearer token", re.compile(r"[Bb]earer\s+[A-Za-z0-9._-]{24,}")),
)
PRIVATE_DIRECTORIES = {".serena", ".solascope", ".vscode", "__pycache__", ".cache", ".venv", "dist", "artifacts"}


class PublicationPrivacyTests(unittest.TestCase):
    def setUp(self):
        self.git = shutil.which("git")
        if not self.git:
            self.skipTest("Git is required to inspect the publication file list")

    def run_git(self, *arguments, cwd=ROOT, input_text=None):
        return subprocess.run(
            [self.git, "-C", str(cwd), *arguments], input=input_text,
            capture_output=True, text=True, timeout=15,
        )

    def tracked_files(self):
        result = self.run_git("ls-files", "-z")
        self.assertEqual(result.returncode, 0, result.stderr)
        return [name for name in result.stdout.split("\0") if name]

    def test_shared_ignore_rules_work_without_local_excludes(self):
        paths = {
            ".serena/project.yml", "nested/.serena/memories/local.md",
            ".solascope/index.sqlite", "nested/.solascope/cache.json",
            ".claude/settings.local.json", "nested/.claude/settings.local.json",
            ".env", ".env.local", ".vscode/settings.json",
            "dist/package.zip", "artifacts/results.json", "compile.log",
        }
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary).resolve()
            result = self.run_git("init", "--template=", ".", cwd=directory)
            self.assertEqual(result.returncode, 0, result.stderr)
            shutil.copyfile(ROOT / ".gitignore", directory / ".gitignore")
            # NUL delimiters avoid text-mode CRLF translation on Windows.
            result = self.run_git("check-ignore", "-z", "--stdin", cwd=directory, input_text="\0".join(sorted(paths)) + "\0")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(set(result.stdout.rstrip("\0").split("\0")), paths)
            result = self.run_git("check-ignore", "--", ".env.example", cwd=directory)
            self.assertEqual(result.returncode, 1)

    def test_private_local_files_are_not_tracked(self):
        findings = []
        for name in self.tracked_files():
            path = Path(name)
            private = bool(set(path.parts) & PRIVATE_DIRECTORIES)
            private |= path.name.startswith(".env") and path.name != ".env.example"
            private |= path.name == "settings.local.json" and ".claude" in path.parts
            private |= path.suffix == ".log"
            private |= bool(re.fullmatch(r"(?:AGENTS|CLAUDE)(?:\.[^/]+)?\.md", path.name))
            private |= name.startswith("docs/plans/")
            if private:
                findings.append(name)
        self.assertFalse(findings, "Private/local files are tracked: " + ", ".join(findings))

    def test_tracked_text_has_no_common_local_privacy_signatures(self):
        findings = []
        for name in self.tracked_files():
            path = ROOT / name
            if path.is_symlink():
                text = os.readlink(path)
            elif path.is_file():
                raw = path.read_bytes()
                if b"\0" in raw:
                    continue  # This check is not a binary metadata or full DLP audit.
                text = raw.decode("utf-8", errors="replace")
            else:
                continue
            for label, pattern in PRIVATE_TEXT:
                for match in pattern.finditer(text):
                    line = text.count("\n", 0, match.start()) + 1
                    findings.append(f"{name}:{line}: {label}")
        self.assertFalse(findings, "Publication privacy signatures found (values redacted):\n" + "\n".join(findings))
