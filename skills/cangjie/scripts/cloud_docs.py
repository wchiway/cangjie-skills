#!/usr/bin/env python3
"""Search a bundled chapter catalog and fetch individual public Cangjie documents."""

import argparse
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from doc_catalog import REPOSITORIES, extract_sections, load_manifest


SKILL_DIR = Path(__file__).resolve().parents[1]
INVENTORY = SKILL_DIR / "references" / "docs-inventory.jsonl"
SNAPSHOT = "169f052c0517299bdab66723eab870552883b0e9"
SOURCES = {
    "gitcode": (
        "https://raw.gitcode.com/Cangjie/cangjie_docs/raw",
        "https://gitcode.com/Cangjie/cangjie_docs/blob",
    ),
    "github": (
        "https://raw.githubusercontent.com/cangjielanguage/cangjie_docs",
        "https://github.com/cangjielanguage/cangjie_docs/blob",
    ),
}
MAX_BYTES = 3 * 1024 * 1024
BRANCH_CACHE_SECONDS = 300


def validate_redirect(original, target):
    before, after = urlsplit(original), urlsplit(target)
    if (
        after.scheme != "https"
        or after.hostname != before.hostname
        or after.port not in (None, 443)
        or after.username is not None
        or after.password is not None
    ):
        raise ValueError("Unexpected redirect away from the public raw-document host.")


class DocumentRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Validate every hop before urllib can send a request to its target.
        try:
            validate_redirect(req.full_url, newurl)
        except ValueError:
            fp.close()
            raise
        return super().redirect_request(req, fp, code, msg, headers, newurl)


urlopen = build_opener(DocumentRedirectHandler()).open


def load_catalog():
    return [json.loads(line) for line in INVENTORY.read_text(encoding="utf-8").splitlines()]


def validate_path(path):
    from doc_catalog import validate_catalog_path

    validate_catalog_path(path)
    if not path.endswith(".md"):
        raise ValueError("Use a normalized docs/... Markdown path, not a URL or local path.")
    return path


def validate_ref(ref):
    if not re.fullmatch(r"[A-Za-z0-9_./-]+", ref) or any(
        part in ("", ".", "..") for part in ref.split("/")
    ):
        raise ValueError("Invalid Git ref; use a commit, tag, or branch such as release/1.1.")
    return ref


def immutable(ref):
    return re.fullmatch(r"[0-9a-fA-F]{40}", ref) is not None


def urls(source, ref, path, repository="docs"):
    from doc_catalog import REPOSITORIES

    if repository not in REPOSITORIES or source not in REPOSITORIES[repository]:
        raise ValueError("This repository/source combination is not registered.")
    suffix = f"{quote(ref, safe='')}/{quote(path, safe='/')}"
    if repository == "docs":
        raw, web = SOURCES[source]
    else:
        repo_path = REPOSITORIES[repository][source]
        raw = f"https://raw.gitcode.com/{repo_path}/raw"
        web = f"https://gitcode.com/{repo_path}/blob"
    return f"{raw}/{suffix}", f"{web}/{suffix}"


def validate_body(raw, expected_hash=None):
    if len(raw) > MAX_BYTES:
        raise ValueError("Document exceeds the 3 MiB limit.")
    text = raw.decode("utf-8")
    start = text.lstrip("\ufeff \t\r\n").lower()
    if not start or start.startswith(("<!doctype html", "<html", "<head", "<body")):
        raise ValueError("Server returned an empty page or HTML, not Markdown.")
    if expected_hash and hashlib.sha256(raw).hexdigest() != expected_hash:
        raise ValueError("Content does not match the pinned document SHA-256.")
    return text


def download(url, expected_hash=None):
    validate_redirect(url, url)
    request = Request(url, headers={"User-Agent": "cangjie-skill/1", "Accept": "text/plain"})
    with urlopen(request, timeout=20) as response:
        validate_redirect(url, response.geturl())
        if response.status != 200:
            raise ValueError(f"Unexpected HTTP status: {response.status}")
        if "html" in response.headers.get("Content-Type", "").lower():
            raise ValueError("Server returned HTML instead of a raw document.")
        return validate_body(response.read(MAX_BYTES + 1), expected_hash)


def default_cache():
    if os.environ.get("XDG_CACHE_HOME"):
        base = Path(os.environ["XDG_CACHE_HOME"])
    elif os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        base = Path(os.environ["LOCALAPPDATA"])
    else:
        base = Path.home() / ".cache"
    return base / "cangjie-skill"


def fetch_document(path, args, catalog):
    validate_path(path)
    repository = getattr(args, "repository", "docs")
    catalog_ref = getattr(args, "catalog_ref", SNAPSHOT)
    if args.ref is None:
        if repository != "docs":
            raise ValueError("Library repositories require an independent ref.")
        args.ref = catalog_ref or SNAPSHOT
    if immutable(args.ref):
        args.ref = args.ref.lower()
    expected = next((row["sha256"] for row in catalog if row["path"] == path), None) if args.ref == catalog_ref else None
    providers = allowed_sources(args)
    errors = []
    for source in providers:
        raw_url, web_url = urls(source, args.ref, path, repository)
        cache_file = args.cache_dir / (hashlib.sha256(raw_url.encode()).hexdigest() + ".json")
        if not args.refresh:
            try:
                item = json.loads(cache_file.read_text(encoding="utf-8"))
                if not isinstance(item, dict) or not isinstance(item.get("text"), str):
                    raise ValueError("Invalid cache record")
                raw = item["text"].encode("utf-8")
                text = validate_body(raw, expected)
                if item["url"] != raw_url or hashlib.sha256(raw).hexdigest() != item["sha256"]:
                    raise ValueError("Invalid cache metadata")
                fresh = immutable(args.ref) or 0 <= time.time() - item["fetched_at"] < BRANCH_CACHE_SECONDS
                if fresh or args.offline:
                    return text, web_url, raw_url, "offline cache" if args.offline else "cache"
            except (OSError, ValueError, KeyError, TypeError):
                pass
    if args.offline:
        raise ValueError("No valid cached document for the allowed sources; offline mode never uses network.")
    for source in providers:
        raw_url, web_url = urls(source, args.ref, path, repository)
        cache_file = args.cache_dir / (hashlib.sha256(raw_url.encode()).hexdigest() + ".json")
        try:
            text = download(raw_url, expected)
        except (OSError, ValueError, URLError, HTTPException) as error:
            errors.append(f"{source}: {error}")
            continue
        item = {"url": raw_url, "fetched_at": time.time(), "text": text, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}
        temporary = None
        try:
            args.cache_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.cache_dir, delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(item, stream, ensure_ascii=False)
            temporary.replace(cache_file)
        except OSError as error:
            print(f"Warning: document fetched but cache could not be saved: {error}", file=sys.stderr)
        finally:
            if temporary is not None and temporary.exists():
                try:
                    temporary.unlink()
                except OSError:
                    pass
        return text, web_url, raw_url, "network"
    raise ValueError("; ".join(errors) + ". No version was substituted; use the printed URL with a web reader if needed.")



def allowed_sources(args):
    repository = getattr(args, "repository", "docs")
    registered = REPOSITORIES[repository]
    if args.source != "auto":
        if args.source not in registered:
            raise ValueError("This repository/source combination is not registered.")
        return [args.source]
    return list(registered) if immutable(args.ref) else ["gitcode"]


def configure_catalog(args):
    args.catalog_ref = SNAPSHOT if args.repository == "docs" else None
    args.catalog_provenance = "audited-baseline" if args.repository == "docs" else None
    if args.catalog:
        manifest = load_manifest(args.catalog, args.repository)
        args.catalog_ref = manifest["ref"]
        args.catalog_provenance = manifest.get("provenance", "content-scan-unverified")
        catalog = manifest["files"]
    else:
        catalog = load_catalog() if args.repository == "docs" and args.command != "url" else []
    args.ref = args.ref or args.catalog_ref
    if args.ref is None:
        raise ValueError("Library repositories require their own explicit --ref or --catalog; the docs snapshot is not a library version.")
    validate_ref(args.ref)
    if immutable(args.ref):
        args.ref = args.ref.lower()
    allowed_sources(args)
    if args.repository != "docs" and args.command in ("list", "search", "info") and not args.catalog:
        raise ValueError("Select a versioned --catalog for library title/heading searches; use api for bundled API navigation.")
    return catalog


def catalog_metadata(args):
    return {"repository": args.repository, "catalog_ref": args.catalog_ref,
            "requested_ref": args.ref, "snapshot_metadata_only": args.ref != args.catalog_ref,
            "provenance": args.catalog_provenance}


def catalog_search(catalog, args):
    query = args.query.casefold().strip() if args.command == "search" else ""
    if args.command == "search" and not query:
        raise ValueError("Search query must not be empty.")
    terms = query.split() if args.command == "search" and args.match == "all" else [query]
    results = []
    for row in catalog:
        if row["kind"] != "markdown":
            continue
        if args.lang != "all" and row["language"] != args.lang:
            continue
        if args.area != "all" and not row["path"].startswith(f"docs/{args.area}/"):
            continue
        fields = [row["title"], row["path"], *row.get("headings", [])]
        matches = [field for field in fields if any(term in field.casefold() for term in terms)]
        if not all(any(term in field.casefold() for field in fields) for term in terms):
            continue
        title = fields[0].casefold()
        score = sum(
            100 * (term == title)
            + 40 * bool(re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", title))
            + 20 * (term in title) + 10 * (term in fields[1].casefold())
            for term in terms
        ) + min(len(matches), 3)
        results.append((score, row, matches))
    results.sort(key=lambda result: (-result[0], result[1]["path"]))
    limit = args.limit if args.command == "search" else len(results)
    rendered = []
    source = allowed_sources(args)[0]
    for _, row, matches in results[:limit]:
        raw, web = urls(source, args.ref, row["path"], args.repository)
        sections = [s for s in row.get("sections", []) if any(term in s["title"].casefold() for term in terms)] if args.ref == args.catalog_ref else []
        rendered.append({"path": row["path"], "title": row["title"], "matches": matches,
                         "sections": sections, "source_url": web, "raw_url": raw})
    payload = {**catalog_metadata(args), "search_scope": "title/path/heading, NOT live full-text search",
               "total_matches": len(results), "truncated": len(results) > limit, "results": rendered}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Bundled catalog at {args.catalog_ref}; title/path/heading search, NOT live full-text search.")
        if args.ref != args.catalog_ref:
            print(f"Requested ref: {args.ref}. Catalog paths may differ; consult that ref's online table of contents.")
        print(f"Matches: {len(results)}; shown: {len(rendered)}; truncated: {payload['truncated']}")
        if not results:
            print("No catalog matches. Try a shorter topic, or web search the public repository.")
        for row in rendered:
            print(f"\n{row['path']} | {row['title']}\nSource: {row['source_url']}\nRaw: {row['raw_url']}")
            if query:
                for heading in [m for m in row["matches"] if m not in (row["title"], row["path"])][:3]:
                    print(f"  Heading: {heading}")
                for section in row["sections"][:3]:
                    print(f"  Lines: {section['start_line']}-{section['end_line']} ({section['title']})")
    return 0 if results else 1


def catalog_info(catalog, args):
    row = next((row for row in catalog if row["path"] == args.path), None)
    if row is None:
        raise ValueError("Path is not in the bundled catalog; use url/read to check the requested ref.")
    raw, web = urls(allowed_sources(args)[0], args.ref, args.path, args.repository)
    metadata = {**row, **catalog_metadata(args), "source_url": web, "raw_url": raw}
    print(json.dumps(metadata, ensure_ascii=False, indent=2))
    return 0


def api_search(args):
    entries = json.loads((SKILL_DIR / "references/api-map.json").read_text(encoding="utf-8"))["entries"]
    query = args.query.casefold().strip()
    if not query:
        raise ValueError("API query must not be empty.")
    results = [row for row in entries if query in " ".join([row["package"], *row["symbols"]]).casefold()
               and (args.repository == "docs" or row["repository"] == args.repository)]
    payload = {"results": results[:args.limit], "total_matches": len(results),
               "truncated": len(results) > args.limit, "sdk_version_matched": False,
               "notice": "Navigation only: documentation_version is explicit, not an automatic match to your SDK. Read the target version's signature."}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(payload["notice"])
        for row in payload["results"]:
            print(f"{row['package']} | docs {row['documentation_version']}\nSource: {row['url']}\nAPI: {row['api_url']}")
    return 0 if results else 1


def next_read_command(args, start):
    command = [sys.executable, str(Path(__file__).resolve()), "--ref", args.ref,
               "--source", args.source, "--cache-dir", str(args.cache_dir)]
    if args.repository != "docs":
        command.extend(["--repository", args.repository])
    if args.catalog:
        command.extend(["--catalog", str(args.catalog)])
    if args.offline:
        command.append("--offline")
    command.extend(["read", args.path, "--start", str(start)])
    if args.json:
        command.append("--json")
    if os.name == "nt":
        return "& " + " ".join("'" + part.replace("'", "''") + "'" for part in command)
    return shlex.join(command)


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("value must be positive")
    return number


def parser():
    result = argparse.ArgumentParser(description=__doc__, epilog="Put global options (--ref, --repository, --catalog, --source, --offline) before the subcommand.")
    result.add_argument("--ref", help="Git commit, tag, or branch; default is the selected catalog commit")
    result.add_argument("--repository", choices=list(REPOSITORIES), default="docs")
    result.add_argument("--catalog", type=Path, help="Explicit versioned JSON manifest; never silently treated as an audited SDK version")
    result.add_argument("--source", choices=["auto", *SOURCES], default="auto")
    result.add_argument("--cache-dir", type=Path, default=default_cache())
    mode = result.add_mutually_exclusive_group()
    mode.add_argument("--refresh", action="store_true", help="Bypass cache")
    mode.add_argument("--offline", action="store_true", help="Read only existing cache; never use network")
    commands = result.add_subparsers(dest="command", required=True)
    for name in ("list", "search"):
        sub = commands.add_parser(name, help="Search catalog titles, paths and headings without network")
        sub.add_argument("--json", action="store_true")
        sub.add_argument("--area", choices=["all", "dev-guide", "tools", "central-repo"], default="all")
        sub.add_argument("--lang", choices=["zh", "en", "all"], default="zh")
        if name == "search":
            sub.add_argument("query", help="Literal phrase in catalog titles, paths, or headings")
            sub.add_argument("--limit", type=positive, default=8)
            sub.add_argument("--match", choices=["phrase", "all"], default="phrase")
    sub = commands.add_parser("api", help="Offline navigation to version-labelled official library API pages")
    sub.add_argument("query")
    sub.add_argument("--limit", type=positive, default=8)
    sub.add_argument("--json", action="store_true")
    for name in ("read", "url", "info"):
        sub = commands.add_parser(name, help={"read": "Read lines or a named chapter", "url": "Print URLs without downloading", "info": "Print catalog metadata as JSON"}[name])
        sub.add_argument("path", help="Public repository path: docs/.../*.md")
        sub.add_argument("--json", action="store_true")
        if name == "read":
            location = sub.add_mutually_exclusive_group()
            location.add_argument("--start", type=positive)
            location.add_argument("--heading", help="Case-insensitive title; parents include child chapters")
            sub.add_argument("--occurrence", type=positive, help="1-based occurrence when multiple headings match")
            sub.add_argument("--end", type=positive)
    return result


def read_document(catalog, args):
    if args.occurrence and not args.heading:
        raise ValueError("--occurrence requires --heading.")
    if args.heading is not None and (not args.heading.strip() or args.end is not None):
        raise ValueError("--heading must be nonempty and cannot be combined with --end.")
    start = args.start or 1
    end = args.end if args.end is not None else start + 79
    if end < start:
        raise ValueError("--end must be greater than or equal to --start.")
    raw, web = urls(allowed_sources(args)[0], args.ref, args.path, args.repository)
    if not args.json:
        print(f"Requested ref: {args.ref}\nSource: {web}\nRaw: {raw}", flush=True)
    text, web, raw, origin = fetch_document(args.path, args, catalog)
    lines = text.lstrip("﻿").splitlines()
    section = None
    if args.heading:
        sections = extract_sections(text)
        query = args.heading.strip().casefold()
        matches = [s for s in sections if s["title"].casefold() == query]
        if not matches:
            matches = [s for s in sections if query in s["title"].casefold()]
        if not matches:
            raise ValueError("No matching heading in the retrieved document.")
        if len(matches) > 1 and args.occurrence is None:
            raise ValueError("Multiple headings match; select --occurrence. Candidates: " + ", ".join(f"{s['title']}@{s['start_line']}" for s in matches))
        occurrence = args.occurrence or 1
        if occurrence > len(matches):
            raise ValueError("--occurrence exceeds the number of matching headings.")
        section = matches[occurrence - 1]
        start, end = section["start_line"], section["end_line"]
    if start > len(lines):
        raise ValueError(f"--start exceeds document length ({len(lines)} lines).")
    end = min(end, len(lines))
    next_command = next_read_command(args, end + 1) if section is None and end < len(lines) else None
    payload = {**catalog_metadata(args), "source_url": web, "raw_url": raw, "origin": origin,
               "path": args.path, "total_lines": len(lines), "start_line": start, "end_line": end,
               "section": section, "content": "\n".join(lines[start - 1:end]), "next_command": next_command}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"Retrieved via {origin}: {raw}\nCitation: {web}\n{args.path} ({len(lines)} lines)")
        if args.repository != "docs" or args.ref != SNAPSHOT:
            print("Not the audited snapshot; a branch/tag cache may be up to 5 minutes old (offline cache may be older).")
        for number in range(start, end + 1):
            print(f"{number}: {lines[number - 1]}")
        if next_command:
            print(f"Next: {next_command}")
            print("Next command shell: " + ("PowerShell" if os.name == "nt" else "POSIX shell"))
    return 0


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "api":
            return api_search(args)
        catalog = configure_catalog(args)
        if args.command in ("list", "search"):
            return catalog_search(catalog, args)
        validate_path(args.path)
        if args.command == "url":
            rows = []
            sources = list(REPOSITORIES[args.repository]) if args.source == "auto" else [args.source]
            for source in sources:
                raw, web = urls(source, args.ref, args.path, args.repository)
                rows.append({"source": source, "source_url": web, "raw_url": raw})
                if not args.json:
                    print(f"{source}\nSource: {web}\nRaw: {raw}")
            if args.json:
                print(json.dumps({"repository": args.repository, "requested_ref": args.ref, "results": rows}, ensure_ascii=False, indent=2))
            return 0
        if args.command == "info":
            return catalog_info(catalog, args)
        return read_document(catalog, args)
    except (OSError, ValueError) as error:
        if args.json:
            print(json.dumps({"error": str(error)}, ensure_ascii=False))
        else:
            print(f"Error: {error}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
