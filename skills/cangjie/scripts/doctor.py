#!/usr/bin/env python3
"""Read-only Cangjie tool discovery and optional version probes (MIT)."""

import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from project_init import find_project_root, read_regular

TOOLS = ("cjc", "cjpm", "cjdb", "cjfmt", "cjlint")
VERSION_TOOLS = ("cjc", "cjpm")


def probe_version(executable, timeout, cwd):
    command = [executable, "-v"]
    try:
        result = subprocess.run(command, cwd=str(cwd), capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        return {"status": "timeout", "timeout": timeout, "output": _decode(error.stdout) + _decode(error.stderr)}
    except OSError as error:
        return {"status": "error", "error": str(error)}
    output = _decode(result.stdout) + _decode(result.stderr)
    return {"status": "ok" if result.returncode == 0 and output.strip() else "error", "returncode": result.returncode, "output": output}


def _decode(value):
    if value is None:
        return ""
    return value if isinstance(value, str) else value.decode("utf-8", errors="replace")


def diagnose(root=None, required=("cjc", "cjpm"), probe=False, timeout=5):
    required = tuple(required)
    if not required or any(tool not in TOOLS for tool in required):
        raise ValueError("Required tools must be chosen from cjc, cjpm, cjdb, cjfmt, cjlint")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("Timeout must be a finite positive number")
    root = Path(root).expanduser().resolve(strict=True) if root is not None else find_project_root()
    if not root.is_dir():
        raise ValueError("Project root must be an existing directory")
    manifest = root / "cjpm.toml"
    project = {"manifest_present": manifest.exists(), "minimum_cjc_version": None}
    if manifest.exists() or manifest.is_symlink():
        try:
            raw, _ = read_regular(manifest)
            text = raw.decode("utf-8")
            # Informational only: not a full TOML parse, lock, or compatibility check.
            match = re.search(r'^\s*cjc-version\s*=\s*[\'"]([^\'"\n]+)[\'"]\s*(?:#.*)?$', text, re.M)
            project["minimum_cjc_version"] = match.group(1) if match else None
        except (OSError, ValueError) as error:
            project["error"] = str(error)
    tools = {}
    for tool in TOOLS:
        executable = shutil.which(tool)
        item = {"found": executable is not None, "path": executable, "required": tool in required}
        if probe and executable and tool in VERSION_TOOLS:
            item["version"] = probe_version(executable, timeout, root)
        tools[tool] = item
    missing = [tool for tool in required if not tools[tool]["found"]]
    failed = [tool for tool, item in tools.items() if item.get("version", {}).get("status") in {"error", "timeout"}]
    return {
        "ok": not missing and not failed and "error" not in project,
        "project_root": str(root),
        "project": project,
        "tools": tools,
        "missing_required": missing,
        "failed_probes": failed,
        "cangjie_home_set": bool(os.environ.get("CANGJIE_HOME")),
        "probed": probe,
        "note": "Tool discovery/version output is not compilation or SDK compatibility validation.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path)
    parser.add_argument("--require", nargs="+", choices=TOOLS, default=["cjc", "cjpm"])
    parser.add_argument("--probe", action="store_true", help="Execute only cjc -v and cjpm -v, not builds or debugger sessions")
    parser.add_argument("--timeout", type=float, default=5)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = diagnose(args.project_root, args.require, args.probe, args.timeout)
    except (OSError, ValueError) as error:
        if args.json:
            print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        else:
            print(f"Doctor failed: {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Project: {result['project_root']}")
        for tool, item in result["tools"].items():
            print(f"{tool}: {item['path'] or 'not found'}{' (required)' if item['required'] else ''}")
            if "version" in item:
                print(f"  version: {item['version']['status']} {item['version'].get('output', item['version'].get('error', '')).strip()}")
        if "error" in result["project"]:
            print(f"Manifest: {result['project']['error']}")
        print(result["note"])
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
