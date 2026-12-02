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
        packages = [row["package"] for row in data["entries"]]
        self.assertEqual(len(packages), len(set(packages)))
        self.assertEqual(set(packages), {"std.core", "std.collection", "std.fs", "std.io", "std.unittest", "std.sync"})
        for row in data["entries"]:
            self.assertEqual(row["documentation_version"], "1.0.5")
            self.assertEqual(row["repository"], "runtime")
            package_path = f"/1.0.5/libs/std/{row['package'].split('.', 1)[1]}/"
            for field in ("url", "api_url"):
                link = urlsplit(row[field])
                self.assertEqual(link.scheme, "https")
                self.assertIn(link.netloc, {"cangjie-lang.cn", "docs.cangjie-lang.cn"})
                if link.netloc == "cangjie-lang.cn":
                    self.assertEqual(link.path, "/docs")
                    query = parse_qs(link.query)
                    self.assertEqual(set(query), {"url"})
                    self.assertEqual(len(query["url"]), 1)
                    self.assertTrue(query["url"][0].startswith(package_path))
                else:
                    self.assertTrue(link.path.startswith("/docs" + package_path))
            if row["package"] == "std.unittest":
                self.assertIn("UnitTestCase", row["symbols"])
