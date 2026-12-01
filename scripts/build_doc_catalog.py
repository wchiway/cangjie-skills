#!/usr/bin/env python3
"""Build a deterministic, unverified documentation catalog from an explicit tree.

Run this trusted script from outside the input tree, preferably with python -I.
Only docs/**/*.md and docs/**/*.png are scanned. No Git/network commands, input
scripts, symlinks, hidden entries or credential-like paths are opened. A supplied
--ref is a claim requiring maintainer review, NOT evidence of Git provenance.
"""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import uuid


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "cangjie" / "scripts"))
from doc_catalog import (  # noqa: E402
    REPOSITORIES,
    extract_sections,
    validate_catalog_path,
    validate_manifest,
    validate_ref,
    validate_repository,
)


MAX_FILE_BYTES = 32 * 1024 * 1024
_SENSITIVE = re.compile(
    r"(?:^|[-_.])(?:secrets?|credentials?|tokens?|passwords?|"
    r"private[-_]?keys?|api[-_]?keys?)(?:[-_.]|$)", re.IGNORECASE
)
PROVENANCE = {
    "method": "content-scan",
    "verification": "unverified",
    "note": "The supplied ref is a maintainer claim; scanned content has not been verified against that Git commit.",
}


def _directory_flags():
    if not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd or os.scandir not in os.supports_fd:
        raise ValueError("This platform does not support the no-follow directory operations required for safe scanning.")
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


@contextmanager
def _open_directory(path):
    """Open each absolute path component without following symbolic links."""
    path = Path(os.path.abspath(os.fspath(path)))
    flags = _directory_flags()
    fd = os.open(path.anchor, flags)
    try:
        for name in path.parts[1:]:
            child = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _sensitive(name):
    return name.startswith(".") or _SENSITIVE.search(name) is not None


def _language(path):
    parts = path.split("/")
    if any(part in {"source_zh", "source_zh_cn", "zh", "zh_cn", "zh-CN"} for part in parts):
        return "zh"
    if any(part in {"source_en", "en", "en_US", "en-US"} for part in parts):
        return "en"
    return "shared"


def _read_row(directory_fd, name, path):
    validate_catalog_path(path)
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(name, flags, dir_fd=directory_fd)
    with os.fdopen(fd, "rb") as stream:
        metadata = os.fstat(stream.fileno())
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("Documentation input must be a regular file: {}".format(path))
        if metadata.st_size > MAX_FILE_BYTES:
            raise ValueError("Documentation input exceeds the size limit: {}".format(path))
        digest = hashlib.sha256()
        size = 0
        chunks = [] if path.endswith(".md") else None
        while True:
            chunk = stream.read(64 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                raise ValueError("Documentation input exceeds the size limit: {}".format(path))
            digest.update(chunk)
            if chunks is not None:
                chunks.append(chunk)
        after = os.fstat(stream.fileno())
        if (metadata.st_size, metadata.st_mtime_ns, metadata.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError("Documentation input changed while scanning: {}".format(path))
    row = {
        "path": path,
        "kind": "markdown" if chunks is not None else "image",
        "language": _language(path),
        "sha256": digest.hexdigest(),
        "bytes": size,
    }
    if chunks is not None:
        try:
            text = b"".join(chunks).decode("utf-8-sig")
        except UnicodeError as error:
            raise ValueError("Markdown input is not UTF-8: {}".format(path)) from error
        sections = extract_sections(text)
        row.update({
            "title": sections[0]["title"] if sections else Path(name).stem,
            "headings": [section["title"] for section in sections],
            "sections": sections,
            "lines": len(text.splitlines()),
        })
    return row


def _scan(directory_fd, prefix):
    # scandir(fd) plus relative no-follow opens also avoids symlink replacement
    # races between checking a directory entry and reading its contents.
    with os.scandir(directory_fd) as entries:
        entries = sorted(entries, key=lambda entry: entry.name)
    rows = []
    for entry in entries:
        if _sensitive(entry.name) or entry.is_symlink():
            continue
        path = prefix + "/" + entry.name
        if entry.is_dir(follow_symlinks=False):
            child_fd = os.open(entry.name, _directory_flags(), dir_fd=directory_fd)
            try:
                rows.extend(_scan(child_fd, path))
            finally:
                os.close(child_fd)
        elif entry.is_file(follow_symlinks=False) and Path(entry.name).suffix in {".md", ".png"}:
            rows.append(_read_row(directory_fd, entry.name, path))
    return rows


def build_manifest(source_dir, repository, ref):
    """Scan an explicitly supplied docs directory or a source tree's docs child."""
    validate_repository(repository)
    validate_ref(ref)
    source_dir = Path(os.path.abspath(os.fspath(source_dir)))
    with _open_directory(source_dir) as source_fd:
        if source_dir.name == "docs":
            rows = _scan(source_fd, "docs")
        else:
            docs_fd = os.open("docs", _directory_flags(), dir_fd=source_fd)
            try:
                rows = _scan(docs_fd, "docs")
            finally:
                os.close(docs_fd)
    manifest = {
        "schema_version": 1,
        "repository": repository,
        "ref": ref,
        "provenance": dict(PROVENANCE),
        "files": sorted(rows, key=lambda row: row["path"]),
    }
    return validate_manifest(manifest, repository)


def write_manifest(manifest, output):
    """Publish complete JSON atomically without replacing any existing entry."""
    output = Path(os.path.abspath(os.fspath(output)))
    payload = (json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    with _open_directory(output.parent) as directory_fd:
        temporary = ".doc-catalog-" + uuid.uuid4().hex + ".tmp"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        fd = os.open(temporary, flags, 0o644, dir_fd=directory_fd)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temporary, output.name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd, follow_symlinks=False)
        finally:
            os.unlink(temporary, dir_fd=directory_fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, help="Explicit docs directory, or source tree containing docs/.")
    parser.add_argument("--repository", required=True, choices=sorted(REPOSITORIES), help="Fixed public source identifier.")
    parser.add_argument("--ref", required=True, help="Claimed full lowercase 40-character commit SHA; not provenance proof.")
    parser.add_argument("--output", required=True, help="New manifest path (parent must exist; existing files are never replaced).")
    args = parser.parse_args(argv)
    try:
        if os.path.lexists(args.output):
            raise ValueError("Output already exists; refusing to overwrite it.")
        manifest = build_manifest(args.source_dir, args.repository, args.ref)
        write_manifest(manifest, args.output)
    except (OSError, ValueError, RecursionError) as error:
        parser.exit(2, "error: {}\n".format(error))
    print("Wrote {} files; content scan is UNVERIFIED against the supplied Git ref.".format(len(manifest["files"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
