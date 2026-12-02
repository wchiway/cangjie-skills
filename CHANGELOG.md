# Changelog

## Unreleased

## 0.3.0 - 2026-12-02

Release notes: [v0.3.0](docs/releases/v0.3.0.md).

### Fixed

- Restore the Linux/macOS/Windows Python 3.9/3.14 CI matrix with a compatible
  Linux runner and portable temporary-path, newline and backup test fixtures.
- Initialize Git-local exclusions safely when an empty Git template leaves the
  info directory absent, including shared worktree metadata and concurrent edits.
- Publish tagged versions with their explicit release notes rather than generated
  commit summaries.
- Check all allowed mirror caches before retrying a failed primary source.
- Preserve concurrent or pre-existing installation files during failure cleanup.
- Build artifacts in staging and restore previous outputs after caught publication
  failures; document the non-atomic two-file boundary and interrupted-run locks.
- Rank actual symbol titles ahead of many incidental substring heading matches.
- Require each negative SDK case's registered diagnostic rather than any source
  error; reject unverified compiler/platform diagnostic profiles explicitly.

### Added

- A root INSTALL.md for assistant-neutral installation, safe updates, target
  selection, complete-bundle verification, loading and permission boundaries.
- Explicit `--update` installation with persistent backups, legacy single-skill
  migration, managed-file hashes, local-file preservation, update previews,
  conflict checks and failure recovery; existing installs need not be deleted.
- Four visible Cangjie entry skills and six non-user-invocable internal skills;
  the main entry initializes local project guidance and routes session tasks.
- Read-only five-tool doctor with bounded optional compiler/manager version
  probes, and append-only AGENTS.md initialization with Git-local excludes.
- Version-labelled cjc/cjpm/cjdb/cjfmt/cjlint usage guides, full ten-skill
  installation and reproducible bundle packaging with sibling-path support.
- Two complete collection/resource task recipes verified on SDK 1.0.5 / CJNative /
  Linux x86_64; report counts from actual examples, commands and test XML.
- Chapter reads from actual Markdown, duplicate-heading selection, JSON results,
  total-match/truncation metadata, and source-preserving continuation commands.
- Explicit per-repository version manifests and an offline, non-overwriting
  catalog generator with chapter ranges and unverified source-claim provenance.
- Restricted independent runtime/stdx sources and standard-library package
  navigation based on the official 1.0.5 LTS index; documentation versions do not
  imply automatic SDK matching.
- Actual Codex skill-discovery and Claude Code independent-entry checks, with
  explicit outstanding menu, routing and Cursor acceptance boundaries.
- Reproducible cjfmt/cjlint/cjdb tool-validation records and release procedures.
- Eighteen proposed evaluation inputs, review criteria and an offline schema
  validator; no model comparison or paid evaluation has been run.
- Capability-first assistant guidance and Windows Python command alternatives.

### Unchanged

- The audited development-guide snapshot and SDK/platform compatibility
  boundaries; standard-library navigation does not replace that baseline. No
  guessed library mirrors, automatic SDK installation or new runtime dependencies.

## 0.2.0 - 2026-10-10

### Fixed

- Validate each redirect before contacting its target; reject host changes,
  HTTPS downgrades, alternate ports, and URL credentials.
- Handle interrupted HTTP responses through normal error reporting and
  same-commit mirror fallback without changing requested versions.
- Preserve partial output and failed-command records when SDK commands time
  out or cannot start.
- Include full licenses and attribution in every standalone skill copy.

### Added

- Offline `info` metadata, explicit multi-term AND search (`--match all`),
  next-page commands, and clearer CLI help; `url` no longer needs the catalog.
- Root-discoverable offline tests for catalog integrity, reference reachability,
  SDK diagnostics, redirects, concurrent caching, installation, and packaging.
- Non-overwriting Python installer for Codex, Cursor, Claude Code, and custom
  destinations; documented Continue rule bridge.
- Reproducible standalone ZIP and SHA-256 checksum, CI on Linux/macOS/Windows
  with Python 3.9 and 3.14, automatic tagged releases, and opt-in SDK workflow.
- Quick start, installation and update guidance, FAQ, changelog, ignore rules,
  stable line endings, and supported Codex icon/color/invocation metadata.

### Unchanged

- Audited documentation commit and Cangjie semantics; no new SDK compatibility
  claims, runtime dependencies, automatic SDK installation, or cache eviction.
- Literal phrase search remains the default; offline caches are retained.

## 0.1.0 - 2026-10-09

- Initial Cangjie skill, task-oriented references, 297-file documentation catalog,
  version-aware retrieval, and SDK 1.0.5 validation examples.
