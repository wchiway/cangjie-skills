"""Check proposal integrity without invoking an assistant or grading its output."""

import copy
import importlib.util
import json
from pathlib import Path
import unittest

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
        self.assertGreaterEqual(len(data["entries"]), 4)
        for row in data["entries"]:
            self.assertEqual(row["documentation_version"], "1.0.0")
            for field in ("url", "api_url"):
                self.assertTrue(row[field].startswith("https://docs.cangjie-lang.cn/docs/1.0.0/libs/std/"))
