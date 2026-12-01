#!/usr/bin/env python3
"""Validate proposed evaluation inputs; never run models, generated code or grading."""

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
VERIFICATION = {"trace-review", "human-review", "sdk-build-and-test"}


def validate_cases(data, root=ROOT):
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValueError("Unsupported evaluation proposal schema")
    if data.get("status") != "proposed-not-approved" or not isinstance(data.get("provenance"), str):
        raise ValueError("Inputs must retain their explicit proposal status and provenance")
    rows = data.get("cases")
    if not isinstance(rows, list) or not rows:
        raise ValueError("At least one proposed case is required")
    identifiers, prompts = set(), set()
    positive = 0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Each case must be an object")
        identifier = row.get("id")
        if not isinstance(identifier, str) or not re.fullmatch(r"[a-z0-9-]+", identifier) or identifier in identifiers:
            raise ValueError("Case IDs must be unique lowercase identifiers")
        identifiers.add(identifier)
        prompt = row.get("input")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(f"{identifier}: input must be nonempty")
        normalized = " ".join(prompt.casefold().split())
        if normalized in prompts:
            raise ValueError("Duplicate proposed input")
        prompts.add(normalized)
        if type(row.get("expected_trigger")) is not bool or not isinstance(row.get("environment"), dict):
            raise ValueError(f"{identifier}: trigger label and environment must be explicit")
        positive += row["expected_trigger"]
        for field in ("tags", "key_checks", "forbidden_behaviors"):
            items = row.get(field)
            if not isinstance(items, list) or not items or not all(isinstance(item, str) and item.strip() for item in items):
                raise ValueError(f"{identifier}: {field} must be a nonempty string list")
        if row.get("verification") not in VERIFICATION:
            raise ValueError(f"{identifier}: unknown verification proposal")
        references = row.get("expected_references")
        if not isinstance(references, list) or (row["expected_trigger"] and not references):
            raise ValueError(f"{identifier}: expected references are missing")
        for reference in references:
            if not isinstance(reference, str):
                raise ValueError(f"{identifier}: reference must be a relative path")
            target = (root / reference).resolve()
            if Path(reference).is_absolute() or not target.is_relative_to(root.resolve()) or not target.is_file():
                raise ValueError(f"{identifier}: invalid reference {reference}")
    return {"status": data["status"], "cases": len(rows), "positive": positive,
            "negative": len(rows) - positive, "grading_executed": False,
            "model_calls": 0, "notice": "Schema checks only; inputs and grading still require human approval."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=ROOT / "evals/cases.proposed.json")
    args = parser.parse_args(argv)
    try:
        summary = validate_cases(json.loads(args.cases.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
