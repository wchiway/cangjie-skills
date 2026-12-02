from pathlib import Path
import re
import shlex
import subprocess
import sys
import unittest

import cloud_docs


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/cangjie"


class RepositoryTests(unittest.TestCase):
    def test_catalog_integrity(self):
        rows = cloud_docs.load_catalog()
        paths = set()
        self.assertTrue(rows)
        for row in rows:
            with self.subTest(path=row.get("path")):
                path = row["path"]
                self.assertNotIn(path, paths)
                paths.add(path)
                self.assertTrue(path.startswith("docs/"))
                self.assertNotIn("..", path.split("/"))
                self.assertRegex(row["sha256"], r"^[a-f0-9]{64}$")
                self.assertIs(type(row["bytes"]), int)
                self.assertGreaterEqual(row["bytes"], 0)
                self.assertIn(row["language"], {"zh", "en", "shared"})
                self.assertIn(row["kind"], {"markdown", "image"})
                if row["kind"] == "markdown":
                    cloud_docs.validate_path(path)
                    self.assertIsInstance(row["title"], str)
                    self.assertIsInstance(row["headings"], list)
                    self.assertTrue(all(isinstance(heading, str) for heading in row["headings"]))
                    self.assertIs(type(row["lines"]), int)
                    self.assertGreaterEqual(row["lines"], 0)

    def test_relative_links_exist_and_references_are_reachable(self):
        documents = [ROOT / "README.md", ROOT / "INSTALL.md", *sorted((ROOT / "skills").rglob("*.md"))]
        graph = {}
        for document in documents:
            targets = []
            for link in re.findall(r"\]\(([^)]+)\)", document.read_text(encoding="utf-8")):
                if "://" in link or link.startswith("#"):
                    continue
                target = (document.parent / link.split("#")[0]).resolve()
                self.assertTrue(target.exists(), f"Broken link in {document}: {link}")
                targets.append(target)
            graph[document.resolve()] = targets
        pending, visited = [(SKILL / "SKILL.md").resolve()], set()
        while pending:
            document = pending.pop()
            if document not in visited:
                visited.add(document)
                pending.extend(graph.get(document, []))
        references = {path.resolve() for path in (ROOT / "skills").rglob("references/*.md")}
        self.assertTrue(references <= visited, f"Unreachable references: {references - visited}")

    def test_cited_document_files_exist_in_catalog(self):
        paths = {row["path"] for row in cloud_docs.load_catalog()}
        for document in (SKILL / "references").glob("*.md"):
            for path in re.findall(r"`(docs/[^`\s]+\.md)`", document.read_text(encoding="utf-8")):
                self.assertIn(path, paths, f"Unknown citation in {document}")

    def test_standalone_license_matches_root(self):
        self.assertEqual((ROOT / "LICENSE").read_bytes(), (SKILL / "LICENSE").read_bytes())
        self.assertIn(cloud_docs.SNAPSHOT, (SKILL / "NOTICE.md").read_text())

    def test_ui_metadata_uses_documented_fields(self):
        # Metadata is deliberately a small scalar-only YAML subset (no dependency needed).
        text = (SKILL / "agents/openai.yaml").read_text(encoding="utf-8")
        allowed = {"interface", "policy", "display_name", "short_description", "default_prompt", "brand_color", "icon_small", "icon_large", "allow_implicit_invocation"}
        for key in re.findall(r"^\s*([a-z_]+):", text, re.M):
            self.assertIn(key, allowed)
        self.assertIn("$cangjie", text)
        for asset in re.findall(r'icon_(?:small|large): "([^"]+)"', text):
            self.assertTrue((SKILL / asset).is_file())


    def test_install_guide_matches_installer_options_and_bundle_names(self):
        guide = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
        self.assertIn("(INSTALL.md)", (ROOT / "README.md").read_text(encoding="utf-8"))
        help_result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/install_skill.py"), "--help"],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        supported = set(re.findall(r"--[a-z][a-z0-9-]*", help_result.stdout))
        commands = re.findall(r"^python3 -B scripts/install_skill\.py .+$", guide, re.M)
        self.assertTrue(commands)
        for command in commands:
            with self.subTest(command=command):
                arguments = shlex.split(command)[3:]
                options = {argument for argument in arguments if argument.startswith("--")}
                self.assertTrue(options <= supported, f"Unknown installer options: {options - supported}")
                if "--help" in options:
                    continue
                self.assertEqual(len(options & {"--assistant", "--skills-dir", "--destination"}), 1)
                if options & {"--backup-dir", "--overwrite-modified"}:
                    self.assertIn("--update", options)
                if "--project" in options:
                    self.assertIn("--assistant", options)
                if "--assistant" in options:
                    self.assertIn(arguments[arguments.index("--assistant") + 1], {"codex", "cursor", "claude"})
        for directory in (ROOT / "skills").iterdir():
            if directory.is_dir():
                self.assertIn(f"`{directory.name}`", guide)
        self.assertEqual(len(re.findall(r"^\s*```", guide, re.M)) % 2, 0)

    def test_generic_agent_guide_is_directory_copy_only(self):
        guide = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
        generic = guide.split("### 通用 AI Agents：仅复制 Skills\n", 1)[1].split("\n## 3.", 1)[0]
        self.assertIn("只复制 `skills/`", generic)
        self.assertIn("不运行安装器或更新器", generic)
        self.assertIn("不生成 `.cangjie-install.json`", generic)
        self.assertIn("不创建 `AGENTS.md`、`CLAUDE.md`", generic)
        self.assertIn("本流程的部署改动只限对应 Skill 父目录", generic)
        self.assertNotRegex(generic, r"(?m)^\s*python3 .*scripts/")
        self.assertIn("本安装流程不采用项目规则桥接", guide)
        self.assertNotIn("可在用户授权后采用项目规则桥接", guide)

    def test_install_guide_prefers_domestic_gitcode_mirror(self):
        guide = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
        domestic = "git clone https://gitcode.com/chiway/cangjie-skills.git"
        github = "git clone https://github.com/wchiway/cangjie-skills.git"
        self.assertIn("国内环境默认优先使用", guide)
        self.assertIn(domestic, guide)
        self.assertIn(github, guide)
        self.assertLess(guide.index(domestic), guide.index(github))
        self.assertIn("镜像可能存在同步延迟", guide)
        self.assertIn("不要连续执行两条克隆命令", guide)
