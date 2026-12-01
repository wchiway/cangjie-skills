"""Validated version-specific catalogs for the three public documentation sources.

A manifest describes content and a claimed commit, not proof of its provenance.
Callers must still verify fetched content against the row's SHA-256 digest.
"""

import json
import os
from pathlib import PurePosixPath
import re
import stat
import unicodedata


REPOSITORIES = {
    "docs": {"gitcode": "Cangjie/cangjie_docs", "github": "cangjielanguage/cangjie_docs"},
    "runtime": {"gitcode": "Cangjie/cangjie_runtime"},
    "stdx": {"gitcode": "Cangjie/cangjie_stdx"},
}
SCHEMA_VERSION = 1
MAX_MANIFEST_BYTES = 64 * 1024 * 1024
_ATX = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*)|$)")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_BLOCK = re.compile(r"^ {0,3}(?:>|[-+*][ \t]+|\d+[.)][ \t]+)")


def extract_sections(text):
    """Return inclusive, 1-based top-level ATX/setext section ranges.

    Parent ranges include descendants. Duplicate and empty heading titles are
    preserved. Fenced and indented code are not headings. Setext paragraph
    titles can span multiple lines; their range begins at the paragraph start.
    This is a heading extractor, not a complete Markdown renderer (for example,
    headings embedded in list items or block quotes are not interpreted).
    """
    if not isinstance(text, str):
        raise ValueError("Markdown content must be text.")
    lines = text.lstrip(chr(0xFEFF)).splitlines()
    sections = []
    paragraph = []
    paragraph_start = 0
    fence = None
    for number, line in enumerate(lines, 1):
        if fence is not None:
            marker, length = fence
            if re.fullmatch(r" {0,3}" + re.escape(marker) + r"{" + str(length) + r",}[ \t]*", line):
                fence = None
            continue
        match = _FENCE.match(line)
        if match and not (match[1][0] == "`" and "`" in match[2]):
            fence = (match[1][0], len(match[1]))
            paragraph = []
            continue
        match = _ATX.match(line)
        if match:
            title = (match[2] or "").strip()
            title = re.sub(r"(?:^|[ \t]+)#+[ \t]*$", "", title).strip()
            sections.append({"title": title, "level": len(match[1]), "start_line": number})
            paragraph = []
            continue
        match = _SETEXT.fullmatch(line)
        if match:
            if paragraph:
                sections.append({
                    "title": " ".join(paragraph),
                    "level": 1 if match[1][0] == "=" else 2,
                    "start_line": paragraph_start,
                })
            paragraph = []
            continue
        if not line.strip() or line.startswith(("    ", "\t")) or _BLOCK.match(line):
            paragraph = []
            continue
        # A thematic break is a block boundary, not a setext title candidate.
        compact = line.strip().replace(" ", "").replace("\t", "")
        if len(compact) >= 3 and set(compact) in ({"*"}, {"-"}, {"_"}):
            paragraph = []
            continue
        if not paragraph:
            paragraph_start = number
        paragraph.append(line.strip())
    stack = []
    for section in sections:
        while stack and stack[-1]["level"] >= section["level"]:
            stack.pop()["end_line"] = section["start_line"] - 1
        stack.append(section)
    for section in stack:
        section["end_line"] = len(lines)
    return sections


def validate_repository(repository):
    if not isinstance(repository, str) or repository not in REPOSITORIES:
        raise ValueError("Repository must be one of: docs, runtime, stdx.")
    return repository


def validate_ref(ref):
    if not isinstance(ref, str) or re.fullmatch(r"[0-9a-f]{40}", ref) is None:
        raise ValueError("Manifest ref must be a full 40-character lowercase commit SHA.")
    return ref


def validate_catalog_path(path):
    """Accept only normalized docs-relative Markdown/PNG paths, never URLs."""
    if not isinstance(path, str):
        raise ValueError("Catalog path must be text.")
    parts = path.split("/")
    if (
        len(parts) < 2
        or parts[0] != "docs"
        or any(part in ("", ".", "..") for part in parts)
        or "\\" in path
        or any(unicodedata.category(char) in ("Cc", "Cf", "Cs") for char in path)
        or PurePosixPath(path).as_posix() != path
        or PurePosixPath(path).suffix not in (".md", ".png")
    ):
        raise ValueError("Use a normalized docs/... .md or .png catalog path.")
    return path


def _integer(value, field, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError("{} must be an integer >= {}.".format(field, minimum))


def _titles(value, field):
    if not isinstance(value, list) or any(not isinstance(title, str) for title in value):
        raise ValueError("{} must be a list of heading strings.".format(field))


def _validate_sections(row):
    sections = row["sections"]
    if not isinstance(sections, list):
        raise ValueError("sections must be a list.")
    previous = 0
    stack = []
    for section in sections:
        if not isinstance(section, dict) or set(section) != {"title", "level", "start_line", "end_line"}:
            raise ValueError("Each section must contain title, level, start_line, end_line.")
        if not isinstance(section["title"], str):
            raise ValueError("Section title must be text.")
        _integer(section["level"], "section level", 1)
        if section["level"] > 6:
            raise ValueError("Section level must be between 1 and 6.")
        _integer(section["start_line"], "section start_line", 1)
        _integer(section["end_line"], "section end_line", 1)
        if not previous < section["start_line"] <= section["end_line"] <= row["lines"]:
            raise ValueError("Section line ranges must be ordered and within the document.")
        previous = section["start_line"]
        while stack and stack[-1]["level"] >= section["level"]:
            if stack.pop()["end_line"] != section["start_line"] - 1:
                raise ValueError("Section end_line disagrees with the next peer/parent heading.")
        stack.append(section)
    if any(section["end_line"] != row["lines"] for section in stack):
        raise ValueError("Final sections must extend to the document's last line.")
    if [section["title"] for section in sections] != row["headings"]:
        raise ValueError("sections titles must exactly match headings, including duplicates.")


def validate_manifest(manifest, repository):
    """Validate an in-memory schema-v1 manifest; return it without rewriting rows."""
    validate_repository(repository)
    if not isinstance(manifest, dict):
        raise ValueError("Manifest must be a JSON object.")
    allowed = {"schema_version", "repository", "ref", "files", "provenance"}
    required = allowed - {"provenance"}
    if not required <= set(manifest) or set(manifest) - allowed:
        raise ValueError("Manifest contains missing or unknown fields.")
    if type(manifest["schema_version"]) is not int or manifest["schema_version"] != SCHEMA_VERSION:
        raise ValueError("Unsupported manifest schema_version (expected 1).")
    validate_repository(manifest["repository"])
    if manifest["repository"] != repository:
        raise ValueError("Manifest repository does not match the requested repository.")
    validate_ref(manifest["ref"])
    if "provenance" in manifest:
        provenance = manifest["provenance"]
        if (
            not isinstance(provenance, dict)
            or set(provenance) != {"method", "verification", "note"}
            or provenance["method"] != "content-scan"
            or provenance["verification"] != "unverified"
            or not isinstance(provenance["note"], str)
        ):
            raise ValueError("Unsupported provenance; content scans cannot claim verified Git origin.")
    if not isinstance(manifest["files"], list):
        raise ValueError("Manifest files must be a list.")
    paths = set()
    for row in manifest["files"]:
        if not isinstance(row, dict):
            raise ValueError("Each catalog row must be an object.")
        base = {"path", "kind", "language", "sha256", "bytes"}
        if not base <= set(row) or set(row) - (base | {"title", "headings", "lines", "sections"}):
            raise ValueError("Catalog row contains missing or unknown fields.")
        path = validate_catalog_path(row["path"])
        if path in paths:
            raise ValueError("Duplicate catalog path: {}".format(path))
        paths.add(path)
        kind = "markdown" if path.endswith(".md") else "image"
        if row["kind"] != kind:
            raise ValueError("Catalog kind does not match the path extension.")
        if not isinstance(row["language"], str) or row["language"] not in {"zh", "en", "shared"}:
            raise ValueError("Unknown catalog language.")
        if not isinstance(row["sha256"], str) or re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is None:
            raise ValueError("Catalog sha256 must be 64 lowercase hexadecimal characters.")
        _integer(row["bytes"], "bytes")
        if kind == "image":
            if set(row) != base:
                raise ValueError("Image rows must not contain Markdown metadata.")
            continue
        if not {"title", "headings", "lines"} <= set(row):
            raise ValueError("Markdown rows require title, headings, and lines.")
        if not isinstance(row["title"], str):
            raise ValueError("Markdown title must be text.")
        _titles(row["headings"], "headings")
        _integer(row["lines"], "lines")
        if "sections" in row:
            _validate_sections(row)
    return manifest


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key: {}".format(key))
        result[key] = value
    return result


def load_manifest(path, repository):
    """Read and fully validate a local manifest for the requested fixed source.

    Unknown schema versions, duplicate JSON keys/paths and source mismatches
    fail before any caller can use this catalog to select a remote document.
    The claimed ref is syntactically validated, not independently authenticated.
    """
    validate_repository(repository)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    if os.path.islink(path):
        raise ValueError("Manifest must not be a symbolic link.")
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        metadata = os.fstat(stream.fileno())
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("Manifest must be a regular file.")
        if metadata.st_size > MAX_MANIFEST_BYTES:
            raise ValueError("Manifest exceeds the size limit.")
        content = stream.read(MAX_MANIFEST_BYTES + 1)
    if len(content) > MAX_MANIFEST_BYTES:
        raise ValueError("Manifest exceeds the size limit.")
    try:
        manifest = json.loads(content.decode("utf-8-sig"), object_pairs_hook=_unique_object)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("Manifest is not valid UTF-8 JSON: {}".format(error)) from error
    return validate_manifest(manifest, repository)
