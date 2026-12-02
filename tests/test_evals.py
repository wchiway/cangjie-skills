"""Check proposal integrity without invoking an assistant or grading its output."""

import copy
import importlib.util
import json
from pathlib import Path
import unittest
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("validate_evals", ROOT / "scripts/validate_evals.py")
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


class EvalProposalTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "evals/cases.proposed.json").read_text(encoding="utf-8"))

    def test_proposals_are_valid_not_measured_results(self):
        result = validator.validate_cases(self.data)
        self.assertEqual((result["cases"], result["positive"], result["negative"]), (18, 15, 3))
        self.assertFalse(result["grading_executed"])
        self.assertEqual(result["model_calls"], 0)

    def test_duplicate_and_incomplete_inputs_are_rejected(self):
        for field in ("input", "key_checks", "environment", "expected_references", "verification"):
            data = copy.deepcopy(self.data)
            del data["cases"][0][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                validator.validate_cases(data)
        data = copy.deepcopy(self.data)
        data["cases"][1]["input"] = data["cases"][0]["input"]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validator.validate_cases(data)

    def test_cannot_claim_approval_or_use_outside_references(self):
        data = copy.deepcopy(self.data)
        data["status"] = "approved"
        with self.assertRaises(ValueError):
            validator.validate_cases(data)
        data = copy.deepcopy(self.data)
        data["cases"][0]["expected_references"] = ["../outside.md"]
        with self.assertRaises(ValueError):
            validator.validate_cases(data)

    def test_api_navigation_is_version_labelled_and_official(self):
        data = json.loads((ROOT / "skills/cangjie/references/api-map.json").read_text(encoding="utf-8"))
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["documentation_release"], "1.0.5 LTS")
        self.assertEqual(data["provenance_url"], "https://cangjie-lang.cn/docs?url=%2F1.0.5%2Flibs%2Fstd%2Fcore%2Fcore_package_overview.html")
        self.assertEqual(data["package_index_url"], "https://docs.cangjie-lang.cn/docs/1.0.5/libs/std/std_module_overview.html")
        # Official 1.0.5 std_module_overview package list, including its subpackages.
        # Directory names are not a uniform replacement of dots with slashes.
        directories = {
            "core": "core",
            "argopt": "argopt",
            "ast": "ast",
            "binary": "binary",
            "collection": "collection",
            "collection.concurrent": "collection_concurrent",
            "console": "console",
            "convert": "convert",
            "crypto.cipher": "crypto/cipher",
            "crypto.digest": "crypto/digest",
            "database.sql": "database_sql",
            "deriving": "deriving",
            "env": "env",
            "fs": "fs",
            "io": "io",
            "math": "math",
            "math.numeric": "math_numeric",
            "net": "net",
            "objectpool": "objectpool",
            "overflow": "overflow",
            "posix": "posix",
            "process": "process",
            "random": "random",
            "reflect": "reflect",
            "regex": "regex",
            "runtime": "runtime",
            "sort": "sort",
            "sync": "sync",
            "time": "time",
            "unicode": "unicode",
            "unittest": "unittest",
            "unittest.mock": "unittest_mock",
            "unittest.testmacro": "unittest_testmacro",
            "unittest.mock.mockmacro": "unittest_mock_mockmacro",
            "unittest.common": "unittest_common",
            "unittest.diff": "unittest_diff",
            "unittest.prop_test": "unittest_prop_test",
        }
        packages = [row["package"] for row in data["entries"]]
        self.assertEqual(len(packages), 37)
        self.assertEqual(len(packages), len(set(packages)))
        self.assertEqual(set(packages), {f"std.{name}" for name in directories})
        self.assertEqual(packages[0], "std.core")
        navigation = (ROOT / "skills/cangjie/references/api-navigation.md").read_text(encoding="utf-8")
        for row in data["entries"]:
            with self.subTest(package=row["package"]):
                self.assertEqual(row["documentation_version"], "1.0.5")
                self.assertEqual(row["repository"], "runtime")
                self.assertIn(f"`{row['package']}`", navigation)
                self.assertIsInstance(row["symbols"], list)
                self.assertTrue(row["symbols"])
                self.assertEqual(len(row["symbols"]), len(set(row["symbols"])))
                for symbol in row["symbols"]:
                    self.assertRegex(symbol, r"^[A-Za-z_][A-Za-z0-9_]*$")
                directory = directories[row["package"].removeprefix("std.")]
                basename = directory.rsplit("/", 1)[-1]
                package_path = f"/1.0.5/libs/std/{directory}/"
                for field in ("url", "api_url"):
                    link = urlsplit(row[field])
                    self.assertEqual(link.scheme, "https")
                    self.assertIn(link.netloc, {"cangjie-lang.cn", "docs.cangjie-lang.cn"})
                    self.assertFalse(link.fragment)
                    if link.netloc == "cangjie-lang.cn":
                        self.assertEqual(link.path, "/docs")
                        query = parse_qs(link.query)
                        self.assertEqual(set(query), {"url"})
                        self.assertEqual(len(query["url"]), 1)
                        document_path = query["url"][0]
                    else:
                        self.assertFalse(link.query)
                        self.assertTrue(link.path.startswith("/docs/"))
                        document_path = link.path.removeprefix("/docs")
                    if field == "url":
                        self.assertEqual(document_path, f"{package_path}{basename}_package_overview.html")
                    else:
                        self.assertTrue(document_path.startswith(f"{package_path}{basename}_package_api/"))
                        self.assertTrue(document_path.endswith(".html"))
                if row["package"] == "std.unittest":
                    self.assertIn("UnitTestCase", row["symbols"])
                    self.assertNotIn("UnittestCase", row["symbols"])
