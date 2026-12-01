"""Focused tests for offline catalog generation and manifest input validation."""

import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "cangjie" / "scripts"))
import doc_catalog

_spec = importlib.util.spec_from_file_location("build_doc_catalog", ROOT / "scripts" / "build_doc_catalog.py")
builder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(builder)
REF = "0123456789abcdef0123456789abcdef01234567"


def markdown_row(text="# Chapter\nbody\n## Child\ncontent\n"):
    sections = doc_catalog.extract_sections(text)
    return {
        "path": "docs/source_en/chapter.md",
        "kind": "markdown",
        "language": "en",
        "title": "Chapter",
        "headings": [section["title"] for section in sections],
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
        "lines": len(text.splitlines()),
        "bytes": len(text.encode()),
        "sections": sections,
    }


def manifest():
    return {"schema_version": 1, "repository": "docs", "ref": REF, "files": [markdown_row()]}


class SectionTests(unittest.TestCase):
    def test_atx_parent_ranges_include_children_and_keep_duplicates(self):
        text = "# Main\nintro\n## Same\ntext\n### Leaf\ntext\n## Same\ntext\n# Next\nlast\n"
        self.assertEqual(doc_catalog.extract_sections(text), [
            {"title": "Main", "level": 1, "start_line": 1, "end_line": 8},
            {"title": "Same", "level": 2, "start_line": 3, "end_line": 6},
            {"title": "Leaf", "level": 3, "start_line": 5, "end_line": 6},
            {"title": "Same", "level": 2, "start_line": 7, "end_line": 8},
            {"title": "Next", "level": 1, "start_line": 9, "end_line": 10},
        ])

    def test_setext_and_multiline_titles_start_at_title_not_underline(self):
        text = "First\nline\n=====\nbody\n\nSecond\n------\nbody\n# Third\n"
        self.assertEqual(doc_catalog.extract_sections(text), [
            {"title": "First line", "level": 1, "start_line": 1, "end_line": 8},
            {"title": "Second", "level": 2, "start_line": 6, "end_line": 8},
            {"title": "Third", "level": 1, "start_line": 9, "end_line": 9},
        ])

    def test_fences_use_same_marker_and_length_and_ignore_headings(self):
        text = "# Main\n````cj\n# Not a heading\n```\n## Still code\n~~~~\n`````\n~~~\nWrong\n=====\n```\n~~~~\n## Real\n"
        self.assertEqual(doc_catalog.extract_sections(text), [
            {"title": "Main", "level": 1, "start_line": 1, "end_line": 13},
            {"title": "Real", "level": 2, "start_line": 13, "end_line": 13},
        ])

    def test_unclosed_fence_hides_remaining_headings(self):
        self.assertEqual(doc_catalog.extract_sections("# Yes\n```\n# No\n"), [
            {"title": "Yes", "level": 1, "start_line": 1, "end_line": 3},
        ])

    def test_bom_crlf_trailing_hashes_and_atx_whitespace(self):
        text = chr(0xFEFF) + "# Main ###\r\n    # Indented\r\n#Not\r\n####### Not\r\n## C#\r\n#\r\n"
        self.assertEqual(doc_catalog.extract_sections(text), [
            {"title": "Main", "level": 1, "start_line": 1, "end_line": 5},
            {"title": "C#", "level": 2, "start_line": 5, "end_line": 5},
            {"title": "", "level": 1, "start_line": 6, "end_line": 6},
        ])

    def test_no_sections_and_blank_document(self):
        for text in ("", chr(0xFEFF), "ordinary text\n", "---\n", "    # Code\n", "> # Quote\n", "- item\n---\n"):
            with self.subTest(text=text):
                self.assertEqual(doc_catalog.extract_sections(text), [])

    def test_setext_heading_does_not_absorb_prior_heading_or_code(self):
        text = "# First\n\n    code\n---\n## Second\n"
        self.assertEqual([s["title"] for s in doc_catalog.extract_sections(text)], ["First", "Second"])

    def test_empty_atx_and_backtick_info(self):
        self.assertEqual(doc_catalog.extract_sections("# ###\n# Real\n")[0]["title"], "")
        self.assertEqual([s["title"] for s in doc_catalog.extract_sections("```bad`info\n# Real\n")], ["Real"])

    def test_nontext_input_fails_cleanly(self):
        with self.assertRaises(ValueError):
            doc_catalog.extract_sections(b"# Main")


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "manifest.json"

    def load(self, value, repository="docs"):
        self.path.write_text(json.dumps(value), encoding="utf-8")
        return doc_catalog.load_manifest(self.path, repository)

    def test_only_verified_source_repository_mappings_are_registered(self):
        self.assertEqual(doc_catalog.REPOSITORIES, {
            "docs": {"gitcode": "Cangjie/cangjie_docs", "github": "cangjielanguage/cangjie_docs"},
            "runtime": {"gitcode": "Cangjie/cangjie_runtime"},
            "stdx": {"gitcode": "Cangjie/cangjie_stdx"},
        })

    def test_valid_round_trip_and_legacy_rows(self):
        value = manifest()
        del value["files"][0]["sections"]
        value["files"].append({"path": "docs/figures/a.png", "kind": "image", "language": "shared", "bytes": 0, "sha256": "a" * 64})
        self.assertEqual(self.load(value), value)

    def test_existing_inventory_rows_remain_schema_compatible(self):
        inventory = ROOT / "skills" / "cangjie" / "references" / "docs-inventory.jsonl"
        value = manifest()
        value["files"] = [json.loads(line) for line in inventory.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(self.load(value)["files"]), len(value["files"]))

    def test_valid_sections_duplicates_and_sectionless_documents(self):
        for text in ("# Main\n## Same\n## Same\n", "", "text\n"):
            with self.subTest(text=text):
                value = manifest()
                value["files"] = [markdown_row(text)]
                self.assertEqual(self.load(value), value)

    def test_empty_catalog_is_valid(self):
        value = manifest()
        value["files"] = []
        self.assertEqual(self.load(value), value)

    def test_schema_repository_and_ref_are_not_interchangeable(self):
        for key, invalid in (
            ("schema_version", 2), ("schema_version", True), ("schema_version", "1"),
            ("repository", "runtime"), ("repository", "unknown"), ("repository", {}),
            ("ref", "main"), ("ref", REF.upper()), ("ref", REF[:-1]), ("ref", REF + "0"), ("ref", 1),
        ):
            with self.subTest(key=key, value=invalid):
                value = manifest()
                value[key] = invalid
                with self.assertRaises(ValueError):
                    self.load(value)
        for requested in ("runtime", "stdx", "https://example.invalid/repo", [], None):
            with self.subTest(requested=requested):
                with self.assertRaises(ValueError):
                    self.load(manifest(), requested)

    def test_runtime_and_stdx_only_load_for_matching_explicit_source(self):
        for repository in ("runtime", "stdx"):
            value = manifest()
            value["repository"] = repository
            self.assertEqual(self.load(value, repository)["repository"], repository)
            with self.assertRaises(ValueError):
                self.load(value, "docs")

    def test_reject_paths_outside_docs_or_not_normalized(self):
        for path in (
            "https://example.invalid/docs/a.md", "/docs/a.md", "docs/../a.md", "docs/a/../../b.md",
            "docs/./a.md", "docs//a.md", "docs\\a.md", "docs/a.txt", "docs/a.MD", "docs/a.md/",
            "docs/a\n.md", "docs/a\x00.md", "docs/a\x7f.md", "docs/a\x85.md", "docs/a" + chr(0x202E) + ".md", None,
        ):
            with self.subTest(path=path):
                value = manifest()
                value["files"][0]["path"] = path
                with self.assertRaises(ValueError):
                    self.load(value)

    def test_duplicate_paths_and_unknown_fields_fail(self):
        value = manifest()
        value["files"].append(copy.deepcopy(value["files"][0]))
        with self.assertRaises(ValueError):
            self.load(value)
        for target, key in (("manifest", "source_url"), ("row", "repository")):
            value = manifest()
            obj = value if target == "manifest" else value["files"][0]
            obj[key] = "https://example.invalid"
            with self.assertRaises(ValueError):
                self.load(value)

    def test_duplicate_json_keys_fail_instead_of_overriding_source_or_version(self):
        for content in (
            '{"schema_version":2,"schema_version":1,"repository":"docs","ref":"' + REF + '","files":[]}',
            '{"schema_version":1,"repository":"runtime","repository":"docs","ref":"' + REF + '","files":[]}',
        ):
            self.path.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
                doc_catalog.load_manifest(self.path, "docs")

    def test_invalid_row_metadata_fails(self):
        for key, invalid in (
            ("kind", "image"), ("language", "xx"), ("language", []), ("bytes", True), ("bytes", -1),
            ("lines", True), ("lines", -1), ("title", None), ("headings", "Chapter"),
            ("headings", [1]), ("sha256", "A" * 64), ("sha256", "a" * 63),
        ):
            with self.subTest(key=key, value=invalid):
                value = manifest()
                value["files"][0][key] = invalid
                with self.assertRaises(ValueError):
                    self.load(value)

    def test_sections_require_valid_ranges_levels_and_consistent_headings(self):
        for key, invalid in (
            ("start_line", 0), ("start_line", 5), ("start_line", True),
            ("end_line", 0), ("end_line", 3), ("end_line", 5), ("end_line", True),
            ("level", 0), ("level", 7), ("level", True), ("title", "Forged"),
        ):
            with self.subTest(key=key, value=invalid):
                value = manifest()
                value["files"][0]["sections"][0][key] = invalid
                with self.assertRaises(ValueError):
                    self.load(value)
        for invalid in (None, {}, "sections", [{"title": "Main"}]):
            value = manifest()
            value["files"][0]["sections"] = invalid
            with self.assertRaises(ValueError):
                self.load(value)

    def test_section_order_and_peer_end_boundaries_are_checked(self):
        value = manifest()
        value["files"] = [markdown_row("# First\ntext\n# Next\n")]
        value["files"][0]["sections"][0]["end_line"] = 3
        with self.assertRaises(ValueError):
            self.load(value)
        value["files"][0]["sections"].reverse()
        with self.assertRaises(ValueError):
            self.load(value)

    def test_image_rows_cannot_smuggle_section_metadata(self):
        value = manifest()
        value["files"] = [{"path": "docs/image.png", "kind": "image", "language": "shared", "bytes": 1, "sha256": "a" * 64, "sections": []}]
        with self.assertRaises(ValueError):
            self.load(value)

    def test_provenance_cannot_claim_verified_git_origin(self):
        value = manifest()
        value["provenance"] = dict(builder.PROVENANCE)
        self.assertEqual(self.load(value), value)
        value["provenance"]["verification"] = "verified"
        with self.assertRaises(ValueError):
            self.load(value)

    def test_invalid_json_encoding(self):
        for content in (b"not json", b"\xff", b"[]"):
            self.path.write_bytes(content)
            with self.assertRaises(ValueError):
                doc_catalog.load_manifest(self.path, "docs")
        self.path.write_bytes(b"\xef\xbb\xbf" + json.dumps(manifest()).encode())
        self.assertEqual(doc_catalog.load_manifest(self.path, "docs"), manifest())

    def test_symlink_manifest(self):
        self.path.write_text(json.dumps(manifest()), encoding="utf-8")
        link = self.path.with_name("link.json")
        try:
            link.symlink_to(self.path)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"Symlinks are unavailable: {error}")
        with self.assertRaises(ValueError):
            doc_catalog.load_manifest(link, "docs")

    def test_manifest_size_limit(self):
        self.path.write_text(json.dumps(manifest()), encoding="utf-8")
        with patch.object(doc_catalog, "MAX_MANIFEST_BYTES", 1):
            with self.assertRaisesRegex(ValueError, "size limit"):
                doc_catalog.load_manifest(self.path, "docs")


class BuilderPlatformTests(unittest.TestCase):
    def test_missing_no_follow_capability_fails_closed(self):
        with patch.object(os, "supports_dir_fd", set()):
            with self.assertRaisesRegex(ValueError, "no-follow"):
                builder._directory_flags()


@unittest.skipUnless(
    hasattr(os, "O_NOFOLLOW") and os.open in os.supports_dir_fd and os.scandir in os.supports_fd,
    "Catalog generation requires POSIX no-follow directory operations",
)
class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        # macOS temporary paths may include /var -> /private/var; use the real sandbox root.
        self.base = Path(self.directory.name).resolve()
        self.tree = self.base / "source"
        self.docs = self.tree / "docs"
        (self.docs / "source_en").mkdir(parents=True)
        (self.docs / "source_zh_cn").mkdir()
        (self.docs / "source_en" / "a.md").write_bytes(b"\xef\xbb\xbf# Chapter\r\n## Child\r\n")
        (self.docs / "source_zh_cn" / "z.md").write_text("# 章节\n", encoding="utf-8")
        (self.docs / "image.png").write_bytes(b"image bytes")
        self.output = self.base / "manifest.json"

    def cli(self, **changes):
        args = {"source-dir": self.tree, "repository": "docs", "ref": REF, "output": self.output}
        args.update(changes)
        command = [sys.executable, "-I", "-B", str(ROOT / "scripts" / "build_doc_catalog.py")]
        for key, value in args.items():
            command.extend(["--" + key, str(value)])
        return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=20)

    def test_source_tree_and_docs_directory_give_identical_sorted_results(self):
        value = builder.build_manifest(self.tree, "docs", REF)
        self.assertEqual(value, builder.build_manifest(self.docs, "docs", REF))
        self.assertEqual([row["path"] for row in value["files"]], ["docs/image.png", "docs/source_en/a.md", "docs/source_zh_cn/z.md"])
        self.assertEqual([row["language"] for row in value["files"]], ["shared", "en", "zh"])
        row = value["files"][1]
        raw = (self.docs / "source_en" / "a.md").read_bytes()
        self.assertEqual(row["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(row["bytes"], len(raw))
        self.assertEqual(row["lines"], 2)
        self.assertEqual(row["sections"][0]["end_line"], 2)
        self.assertEqual(value["provenance"]["verification"], "unverified")
        self.assertNotIn("source_dir", value)

    def test_cli_deterministic_bytes_and_clearly_unverified_provenance(self):
        result = self.cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("UNVERIFIED", result.stdout)
        first = self.output.read_bytes()
        self.assertEqual(doc_catalog.load_manifest(self.output, "docs"), builder.build_manifest(self.tree, "docs", REF))
        result = self.cli(output=self.base / "second.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(first, (self.base / "second.json").read_bytes())
        self.assertFalse(list(self.base.glob(".doc-catalog-*.tmp")))

    def test_cli_existing_file_and_symlink_are_never_overwritten(self):
        self.output.write_bytes(b"user owned")
        result = self.cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("refusing to overwrite", result.stderr)
        self.assertEqual(self.output.read_bytes(), b"user owned")
        link = self.base / "link.json"
        link.symlink_to(self.output)
        result = self.cli(output=link)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(link.is_symlink())
        self.assertEqual(self.output.read_bytes(), b"user owned")

    def test_atomic_writer_never_replaces_a_racing_output_entry(self):
        value = builder.build_manifest(self.tree, "docs", REF)
        self.output.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            builder.write_manifest(value, self.output)
        self.assertEqual(self.output.read_bytes(), b"existing")
        self.assertFalse(list(self.base.glob(".doc-catalog-*.tmp")))

    def test_unknown_source_and_bad_ref_fail_without_output(self):
        for changes in ({"repository": "https://example.invalid/repo"}, {"repository": "unknown"}, {"ref": "main"}, {"ref": REF.upper()}):
            with self.subTest(changes=changes):
                result = self.cli(**changes)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.output.exists())

    def test_sensitive_hidden_nondoc_and_symlink_entries_are_not_read(self):
        outside = self.base / "private.md"
        outside.write_bytes(b"\xff")
        for name in ("secrets.md", "credentials.md", "api-key.md", ".hidden.md", "passwords.md"):
            (self.docs / name).write_bytes(b"\xff")
        sensitive_dir = self.docs / "private_keys"
        sensitive_dir.mkdir()
        (sensitive_dir / "readme.md").write_bytes(b"\xff")
        (self.docs / "outside.md").symlink_to(outside)
        (self.docs / "outside-dir").symlink_to(self.base, target_is_directory=True)
        (self.docs / "not-doc.txt").write_bytes(b"\xff")
        (self.tree / "README.md").write_bytes(b"\xff")
        self.assertEqual(len(builder.build_manifest(self.tree, "docs", REF)["files"]), 3)

    def test_cli_does_not_import_or_execute_input_tree_code(self):
        marker = self.base / "executed"
        poison = "from pathlib import Path\nPath({!r}).write_text('bad')\nraise RuntimeError('untrusted code ran')\n".format(str(marker))
        (self.tree / "json.py").write_text(poison, encoding="utf-8")
        (self.tree / "sitecustomize.py").write_text(poison, encoding="utf-8")
        (self.docs / "build.py").write_text(poison, encoding="utf-8")
        result = self.cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(marker.exists())

    def test_symlink_source_docs_and_parent_paths_are_rejected(self):
        root_link = self.base / "linked-source"
        root_link.symlink_to(self.tree, target_is_directory=True)
        parent_link = self.base / "linked-parent"
        parent_link.symlink_to(self.base, target_is_directory=True)
        for path in (root_link, parent_link / "source"):
            with self.subTest(path=path):
                with self.assertRaises(OSError):
                    builder.build_manifest(path, "docs", REF)
        other = self.base / "other"
        other.mkdir()
        (other / "docs").symlink_to(self.docs, target_is_directory=True)
        with self.assertRaises(OSError):
            builder.build_manifest(other, "docs", REF)

    def test_symlink_output_parent_is_rejected_without_writing_target(self):
        link = self.base / "linked-parent"
        link.symlink_to(self.base, target_is_directory=True)
        result = self.cli(output=link / "new.json")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.base / "new.json").exists())

    def test_invalid_utf8_path_or_file_limit_fail_without_partial_output(self):
        bad = self.docs / "bad.md"
        bad.write_bytes(b"\xff")
        result = self.cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.output.exists())
        bad.unlink()
        bad = self.docs / "bad\n.md"
        bad.write_bytes(b"# Title\n")
        result = self.cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.output.exists())
        bad.unlink()
        with patch.object(builder, "MAX_FILE_BYTES", 1):
            with self.assertRaisesRegex(ValueError, "size limit"):
                builder.build_manifest(self.tree, "docs", REF)

    def test_nonregular_entries_are_not_opened(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO requires POSIX")
        os.mkfifo(self.docs / "pipe.md")
        self.assertEqual(len(builder.build_manifest(self.tree, "docs", REF)["files"]), 3)

    def test_sectionless_file_uses_filename_title_and_zero_empty_lines(self):
        (self.docs / "empty.md").write_bytes(b"")
        value = builder.build_manifest(self.docs, "stdx", REF)
        row = next(row for row in value["files"] if row["path"] == "docs/empty.md")
        self.assertEqual(row["title"], "empty")
        self.assertEqual(row["sections"], [])
        self.assertEqual(row["headings"], [])
        self.assertEqual(row["lines"], 0)

    def test_missing_docs_and_output_parent_fail_cleanly(self):
        empty_tree = self.base / "empty-tree"
        empty_tree.mkdir()
        result = self.cli(**{"source-dir": empty_tree})
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.output.exists())
        result = self.cli(output=self.base / "missing" / "catalog.json")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
