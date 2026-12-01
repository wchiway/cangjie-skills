import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import sys

import test_sdk as sdk


class SDKRunnerTests(unittest.TestCase):
    def test_example_inventory_without_sdk(self):
        self.assertEqual(sdk.collect_examples().keys(), sdk.EXPECTED.keys())

    def test_unregistered_example_fails(self):
        with patch.object(sdk, "EXPECTED", {}):
            with self.assertRaisesRegex(RuntimeError, "Example set changed"):
                sdk.collect_examples()

    def test_timeout_and_start_failure_are_logged(self):
        errors = [
            subprocess.TimeoutExpired(["cjc"], 120, output=b"partial output", stderr=b"partial error"),
            FileNotFoundError("cjc missing"),
        ]
        for error in errors:
            with self.subTest(error=type(error).__name__), tempfile.TemporaryDirectory() as directory:
                runner = sdk.Runner(Path(directory))
                with patch.object(sdk.subprocess, "run", side_effect=error):
                    with self.assertRaises(RuntimeError):
                        runner.run("compile", ["cjc"], Path(directory))
                result = runner.results[0]
                self.assertFalse(result["passed"])
                self.assertIsNone(result["exit_code"])
                self.assertEqual(result["timed_out"], isinstance(error, subprocess.TimeoutExpired))
                text = Path(result["log"]).read_text()
                self.assertIn("cjc", text)
                if result["timed_out"]:
                    self.assertIn("partial output", text)
                    self.assertIn("partial error", text)

    def test_negative_without_registered_diagnostic_fails(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            runner = sdk.Runner(Path(directory))
            completed = subprocess.CompletedProcess(["cjc"], 1, "", "error: unexpected token\n ==> main.cj:1:1:\n")
            with patch.object(sdk.subprocess, "run", return_value=completed):
                with self.assertRaises(RuntimeError):
                    runner.run("unrelated", ["cjc"], Path(directory), expected_code=None)
            self.assertFalse(runner.results[0]["passed"])

    def test_each_registered_negative_accepts_only_its_diagnostic(self):
        diagnostics = {
            "positional-default": "expected ',' or ')', found '='",
            "immutable-struct-mut": "cannot use mutable function on immutable value",
            "class-mut": "unexpected modifier 'mut' on function declaration in class body",
            "escaping-var": "lambda capturing mutable variables needs to be called directly",
            "cast-is-not-unwrapped": "mismatched types",
            "non-exhaustive-match": "non-exhaustive patterns",
        }
        for name, message in diagnostics.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
                runner = sdk.Runner(Path(directory))
                detail = "expected 'Struct-String', found 'Enum-Option<Struct-String>'" if name == "cast-is-not-unwrapped" else ""
                diagnostic = f"\x1b[31merror: {message}\x1b[0m\r\n ==> main.cj:1:1:\r\n  | {detail}\r\n"
                completed = subprocess.CompletedProcess(["cjc"], 1, "", diagnostic)
                with patch.object(sdk.subprocess, "run", return_value=completed):
                    runner.run(name, ["cjc"], Path(directory), expected_code=None, diagnostic=sdk.NEGATIVE[name])
                self.assertTrue(runner.results[0]["passed"])
                self.assertEqual(runner.results[0]["expected_diagnostic"], sdk.NEGATIVE[name]["category"])
                unrelated = subprocess.CompletedProcess(["cjc"], 1, "", "error: unexpected token\n ==> main.cj:1:1:\n")
                with patch.object(sdk.subprocess, "run", return_value=unrelated):
                    with self.assertRaises(RuntimeError):
                        runner.run(name, ["cjc"], Path(directory), expected_code=None, diagnostic=sdk.NEGATIVE[name])
                self.assertFalse(runner.results[-1]["passed"])

    def test_negative_rejects_wrong_location_extra_error_and_source_text(self):
        expected = sdk.NEGATIVE["immutable-struct-mut"]
        message = "cannot use mutable function on immutable value"
        diagnostics = [
            f"error: {message}\n ==> other.cj:1:1:\n",
            f"error: {message}\n ==> other/main.cj:1:1:\n",
            f"error: {message}\n",
            f"error: {message}\n ==> main.cj:1:1:\nerror: unexpected token\n ==> main.cj:2:1:\n",
            f"error: {message}\n ==> main.cj:1:1:\nerror: unexpected token",
            f"error: unexpected token\n ==> main.cj:1:1:\n  | error: {message}\n",
        ]
        for diagnostic in diagnostics:
            with self.subTest(diagnostic=diagnostic), tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
                runner = sdk.Runner(Path(directory))
                completed = subprocess.CompletedProcess(["cjc"], 1, "", diagnostic)
                with patch.object(sdk.subprocess, "run", return_value=completed):
                    with self.assertRaises(RuntimeError):
                        runner.run("bad", ["cjc"], Path(directory), expected_code=None, diagnostic=expected)
                self.assertFalse(runner.results[0]["passed"])

    def test_cast_negative_requires_option_string_type_detail(self):
        for detail, returncode in [("expected 'Int64', found 'Bool'", 1), ("", 1), ("expected 'Struct-String', found 'Enum-Option<Struct-String>'", 0), ("expected 'Struct-String', found 'Enum-Option<Struct-String>'", -9)]:
            with self.subTest(detail=detail, returncode=returncode), tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
                runner = sdk.Runner(Path(directory))
                completed = subprocess.CompletedProcess(["cjc"], returncode, "", f"error: mismatched types\n ==> main.cj:1:1:\n  | {detail}\n")
                with patch.object(sdk.subprocess, "run", return_value=completed):
                    with self.assertRaises(RuntimeError):
                        runner.run("cast", ["cjc"], Path(directory), expected_code=None, diagnostic=sdk.NEGATIVE["cast-is-not-unwrapped"])

    def test_unknown_sdk_does_not_report_pass(self):
        known = "Cangjie Compiler: 1.0.5 (cjnative)\nTarget: x86_64-unknown-linux-gnu\n"
        for compiler, manager in [
            (known.replace("1.0.5", "1.1.0"), "Cangjie Package Manager: 1.0.5\n"),
            (known.replace("cjnative", "cjvm"), "Cangjie Package Manager: 1.0.5\n"),
            (known.replace("x86_64-unknown-linux-gnu", "aarch64-unknown-linux-gnu"), "Cangjie Package Manager: 1.0.5\n"),
            (known, "Cangjie Package Manager: 1.1.0\n"),
        ]:
            with self.subTest(compiler=compiler, manager=manager), tempfile.TemporaryDirectory() as directory:
                work = Path(directory) / "work"
                versions = [subprocess.CompletedProcess(["cjc"], 0, compiler, ""), subprocess.CompletedProcess(["cjpm"], 0, manager, "")]
                with patch.object(sys, "argv", ["test_sdk.py", "--work-dir", str(work)]), patch.object(sdk.shutil, "which", return_value="tool"), patch.object(sdk.subprocess, "run", side_effect=versions):
                    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as stderr:
                        self.assertEqual(sdk.main(), 1)
                report = json.loads((work / "results.json").read_text())
                self.assertFalse(report["passed"])
                self.assertEqual(len(report["commands"]), 2)
                self.assertIn("Unverified SDK diagnostic profile", stderr.getvalue())

    def test_success_and_warnings(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            runner = sdk.Runner(Path(directory))
            with patch.object(sdk.subprocess, "run", return_value=subprocess.CompletedProcess(["cjc"], 0, "7\n", "")):
                self.assertEqual(runner.run("ok", ["cjc"], Path(directory), output="7\n"), "7\n")
            with patch.object(sdk.subprocess, "run", return_value=subprocess.CompletedProcess(["cjc"], 0, "", "warning: issue")):
                with self.assertRaises(RuntimeError):
                    runner.run("warn", ["cjc"], Path(directory))

    def test_main_preserves_failed_command_in_results_json(self):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory) / "work"
            with patch.object(sys, "argv", ["test_sdk.py", "--work-dir", str(work)]):
                with patch.object(sdk.shutil, "which", return_value="tool"):
                    with patch.object(sdk.subprocess, "run", side_effect=subprocess.TimeoutExpired(["cjc"], 120, output=b"diagnostic")):
                        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                            self.assertEqual(sdk.main(), 1)
            report = json.loads((work / "results.json").read_text())
            self.assertFalse(report["passed"])
            self.assertEqual(len(report["commands"]), 1)
            self.assertTrue(report["commands"][0]["timed_out"])

    def test_verify_summary_counts_inventory_and_actual_xml_results(self):
        examples = {("toolchain.md", 1): "package demo\n", ("language.md", 1): "main() {}\n"}
        expected = {("toolchain.md", 1): None, ("language.md", 1): ""}
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            work = Path(directory)
            runner = sdk.Runner(work)
            calls = []

            def run(name, command, cwd, **kwargs):
                calls.append((name, kwargs))
                runner.results.append({"name": name, "passed": True})
                if name == "compiler-version":
                    return sdk.DIAGNOSTIC_PROFILE["compiler"] + "\n"
                if name == "cjpm-version":
                    return sdk.DIAGNOSTIC_PROFILE["cjpm"] + "\n"
                if name == "cjpm-init":
                    (work / "project/src").mkdir(parents=True)
                if name in ("test-release", "test-debug", "test-filter", "test-coverage"):
                    mode = name.removeprefix("test-")
                    report = work / f"project/reports-{mode}"
                    report.mkdir()
                    if mode == "filter":
                        cases = '<testcase assertions="3"/>' + '<testcase><skipped/></testcase>' * 12
                    else:
                        cases = '<testcase assertions="4"/>' + '<testcase assertions="1"/>' * 12
                    (report / "report.xml").write_text(f"<testsuite>{cases}</testsuite>")
                    if mode == "coverage":
                        coverage = work / "project/cov_output"
                        coverage.mkdir()
                        (coverage / "test.gcda").touch()
                        (coverage / "test.gcno").touch()
                return ""

            with patch.object(sdk, "collect_examples", return_value=examples), patch.object(sdk, "EXPECTED", expected), patch.object(runner, "run", side_effect=run):
                summary = sdk.verify(runner)
            self.assertEqual(summary["code_blocks"], 2)
            self.assertEqual(summary["executable_examples"], 1)
            self.assertEqual(summary["semantic_tests"], 12)
            self.assertEqual(summary["negative_tests"], len(sdk.NEGATIVE))
            for mode in ("release", "debug", "coverage"):
                self.assertEqual(summary["test_modes"][mode], {"executed": 13, "skipped": 0, "failed": 0, "assertions": 16})
            self.assertEqual(summary["test_modes"]["filter"], {"executed": 1, "skipped": 12, "failed": 0, "assertions": 3})
            for name, kwargs in calls:
                if name in sdk.NEGATIVE:
                    self.assertIsNone(kwargs["expected_code"])
                    self.assertEqual(kwargs["diagnostic"], sdk.NEGATIVE[name])

    def test_xml_counts_skips_and_assertions(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            report = Path(directory) / "report.xml"
            report.write_text('<testsuite><testcase assertions="1"/><testcase><skipped/></testcase></testsuite>')
            sdk.verify_xml(Path(directory), 1, 1)
            with self.assertRaises(RuntimeError):
                sdk.verify_xml(Path(directory), 2)
            for case in ('<testcase assertions="0"/>', '<testcase assertions="1"><failure/></testcase>'):
                report.write_text(f"<testsuite>{case}</testsuite>")
                with self.assertRaises(RuntimeError):
                    sdk.verify_xml(Path(directory), 1)
