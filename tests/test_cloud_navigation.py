"""Chapter navigation, structured output and explicit version selection."""

import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cloud_docs as docs
from doc_catalog import extract_sections


class NavigationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cache = Path(self.temp.name) / "cache"
        self.path = "docs/dev-guide/source_zh_cn/topic.md"
        self.body = "# Intro\npreamble\n## Target\nvalue\n### Child\nnested\n## Other\nend\n"
        self.row = {
            "path": self.path, "title": "Intro", "kind": "markdown", "language": "zh",
            "bytes": len(self.body.encode()), "lines": len(self.body.splitlines()),
            "sha256": hashlib.sha256(self.body.encode()).hexdigest(),
            "headings": [s["title"] for s in extract_sections(self.body)],
            "sections": extract_sections(self.body),
        }

    def run_cli(self, *args, rows=None):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(docs, "load_catalog", return_value=rows or [self.row]):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = docs.main(["--cache-dir", str(self.cache), *args])
        return code, out.getvalue(), err.getvalue()

    def test_search_json_reports_matches_and_truncation(self):
        rows = [self.row, {**self.row, "path": "docs/dev-guide/source_zh_cn/second.md"}]
        code, out, _ = self.run_cli("search", "Target", "--limit", "1", "--json", rows=rows)
        result = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(result["total_matches"], 2)
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["results"]), 1)
        self.assertEqual(result["results"][0]["sections"][0]["start_line"], 3)
        self.assertEqual(result["catalog_ref"], docs.SNAPSHOT)

    def test_symbol_title_outranks_many_substring_heading_matches(self):
        option = {**self.row, "path": "docs/dev-guide/source_zh_cn/option.md", "title": "Option type", "headings": ["Option type"]}
        options = {**self.row, "path": "docs/tools/source_zh_cn/options.md", "title": "Compiler options", "headings": [f"Option flag {i}" for i in range(40)]}
        code, out, _ = self.run_cli("search", "Option", "--json", rows=[options, option])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["results"][0]["path"], option["path"])

    def test_search_never_presents_old_section_lines_as_requested_ref(self):
        code, out, _ = self.run_cli("--ref", "release/1.1", "search", "Target", "--json")
        result = json.loads(out)
        self.assertEqual(code, 0)
        self.assertTrue(result["snapshot_metadata_only"])
        self.assertEqual(result["results"][0]["sections"], [])

    def test_no_match_and_errors_are_structured_json(self):
        code, out, _ = self.run_cli("search", "unlisted", "--json")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["total_matches"], 0)
        code, out, _ = self.run_cli("read", "../secret.md", "--json")
        self.assertEqual(code, 2)
        self.assertIn("error", json.loads(out))

    def test_heading_includes_children_but_not_next_sibling(self):
        with patch.object(docs, "download", return_value=self.body):
            code, out, _ = self.run_cli("read", self.path, "--heading", "Target", "--json")
        result = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual((result["start_line"], result["end_line"]), (3, 6))
        self.assertIn("nested", result["content"])
        self.assertNotIn("Other", result["content"])
        self.assertIsNone(result["next_command"])
        self.assertEqual(result["origin"], "network")

    def test_heading_is_located_in_actual_requested_version(self):
        body = "\n" * 100 + self.body
        with patch.object(docs, "download", return_value=body):
            code, out, _ = self.run_cli("--ref", "release/1.1", "read", self.path, "--heading", "Target", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["start_line"], 103)

    def test_repeated_and_missing_heading_are_explicit(self):
        body = "# Same\nfirst\n# Same\nsecond\n"
        with patch.object(docs, "download", return_value=body):
            self.assertEqual(self.run_cli("--ref", "main", "read", self.path, "--heading", "Same")[0], 2)
            code, out, _ = self.run_cli("--ref", "main", "read", self.path, "--heading", "Same", "--occurrence", "2", "--json")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["start_line"], 3)
            self.assertEqual(self.run_cli("--ref", "main", "read", self.path, "--heading", "missing")[0], 2)
            self.assertEqual(self.run_cli("--ref", "main", "read", self.path, "--heading", "Same", "--occurrence", "3")[0], 2)

    def test_heading_options_are_checked_before_network(self):
        with patch.object(docs, "download") as download:
            self.assertEqual(self.run_cli("read", self.path, "--occurrence", "1")[0], 2)
            self.assertEqual(self.run_cli("read", self.path, "--heading", "Target", "--end", "5")[0], 2)
        download.assert_not_called()

    def test_version_manifest_selects_its_own_ref_and_hash(self):
        manifest = {"repository": "docs", "ref": "a" * 40, "files": [self.row], "provenance": "content-scan-unverified"}
        with patch.object(docs, "load_manifest", return_value=manifest):
            with patch.object(docs, "download", return_value=self.body) as download:
                code, out, _ = self.run_cli("--catalog", "/catalog.json", "read", self.path, "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["requested_ref"], manifest["ref"])
        self.assertIn(manifest["ref"], download.call_args.args[0])
        self.assertEqual(download.call_args.args[1], self.row["sha256"])

    def test_uppercase_commit_keeps_pinned_content_validation(self):
        with patch.object(docs, "download", return_value=self.body) as download:
            code, out, _ = self.run_cli("--ref", docs.SNAPSHOT.upper(), "read", self.path, "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["requested_ref"], docs.SNAPSHOT)
        self.assertEqual(download.call_args.args[1], self.row["sha256"])

    def test_real_manifest_can_read_a_document_directly_under_docs(self):
        row = {**self.row, "path": "docs/topic.md"}
        manifest = {"schema_version": 1, "repository": "docs", "ref": "a" * 40, "files": [row],
                    "provenance": {"method": "content-scan", "verification": "unverified", "note": "fixture"}}
        catalog = Path(self.temp.name) / "catalog.json"
        catalog.write_text(json.dumps(manifest), encoding="utf-8")
        with patch.object(docs, "download", return_value=self.body) as download:
            code, out, _ = self.run_cli("--catalog", str(catalog), "read", row["path"], "--heading", "Target", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["provenance"]["verification"], "unverified")
        self.assertEqual(download.call_args.args[1], row["sha256"])
        with patch.object(docs, "download") as download:
            code, _, _ = self.run_cli("--repository", "runtime", "--catalog", str(catalog), "read", row["path"], "--json")
        self.assertEqual(code, 2)
        download.assert_not_called()

    def test_library_sources_require_independent_ref_and_known_provider(self):
        with patch.object(docs, "download") as download:
            code, _, _ = self.run_cli("--repository", "runtime", "url", self.path)
            self.assertEqual(code, 2)
            code, out, _ = self.run_cli("--repository", "runtime", "--ref", "b" * 40, "url", self.path)
            self.assertEqual(code, 0)
            self.assertIn("Cangjie/cangjie_runtime", out)
            self.assertNotIn(docs.SNAPSHOT, out)
            self.assertEqual(self.run_cli("--repository", "runtime", "--ref", "b" * 40, "--source", "github", "url", self.path)[0], 2)
        download.assert_not_called()

    def test_next_json_page_preserves_repository_catalog_and_format(self):
        manifest = {"repository": "runtime", "ref": "b" * 40, "files": [self.row]}
        catalog = str(Path(self.temp.name).resolve() / "catalog.json")
        with patch.object(docs, "load_manifest", return_value=manifest):
            with patch.object(docs, "download", return_value=self.body):
                code, out, _ = self.run_cli("--repository", "runtime", "--catalog", catalog, "read", self.path, "--end", "2", "--json")
        self.assertEqual(code, 0)
        command = json.loads(out)["next_command"]
        for flag in ("--repository", "runtime", "--catalog", catalog, "--json"):
            self.assertIn(flag, command)

    def test_api_navigation_is_offline_and_version_labelled(self):
        with patch.object(docs, "download") as download:
            code, out, _ = self.run_cli("api", "std.fs", "--json")
        self.assertEqual(code, 0)
        result = json.loads(out)
        self.assertTrue(result["results"])
        self.assertTrue(all(row["documentation_version"] == "1.0.5" for row in result["results"]))
        self.assertFalse(result["sdk_version_matched"])
        download.assert_not_called()

    def test_core_lts_navigation_uses_requested_overview_and_known_symbols(self):
        overview = "https://cangjie-lang.cn/docs?url=%2F1.0.5%2Flibs%2Fstd%2Fcore%2Fcore_package_overview.html"
        with patch.object(docs, "download") as download:
            for query in ("std.core", "Array", "String", "Option", "Resource", "Object"):
                with self.subTest(query=query):
                    code, out, _ = self.run_cli("api", query, "--json")
                    self.assertEqual(code, 0)
                    result = json.loads(out)
                    core = next(row for row in result["results"] if row["package"] == "std.core")
                    self.assertEqual(core["documentation_version"], "1.0.5")
                    self.assertEqual(core["url"], overview)
                    self.assertFalse(result["sdk_version_matched"])
            code, out, _ = self.run_cli("api", "std.core")
            self.assertEqual(code, 0)
            self.assertIn("docs 1.0.5", out)
            self.assertIn(overview, out)
        download.assert_not_called()
