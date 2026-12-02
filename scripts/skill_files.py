"""Select the portable skill payload, excluding local caches and build output."""

from pathlib import Path
import stat


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "cangjie"
SKILL_NAMES = (
    "cangjie", "cangjie-doctor", "cangjie-docs", "cangjie-cjpm-init",
    "cangjie-init", "cangjie-cjc", "cangjie-cjpm", "cangjie-cjdb",
    "cangjie-cjfmt", "cangjie-cjlint",
)
DIRECTORIES = {"agents", "assets", "references", "scripts"}
ROOT_FILES = {"SKILL.md", "LICENSE", "NOTICE.md"}
SUFFIXES = {".md", ".jsonl", ".yaml", ".py", ".cj", ".svg"}


def reject_symlink_path(path):
    """Reject symlinks and Windows reparse points, including parent components."""
    path = Path(path).expanduser().absolute()
    for component in reversed((path, *path.parents)):
        try:
            current = component.lstat()
        except FileNotFoundError:
            continue
        reparse = getattr(current, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
        if stat.S_ISLNK(current.st_mode) or reparse:
            raise ValueError(f"Symbolic links or Windows reparse points are not allowed in payload or destination paths: {component}")


def payload_files(source=SKILL, *, required_files=None):
    """Select one skill; the shared skill's original API remains compatible."""
    source = Path(source)
    reject_symlink_path(source)
    # Only this reviewed public JSON is selected; arbitrary JSON may be private configuration.
    required = ROOT_FILES | {"references/api-map.json"} if required_files is None else set(required_files)
    files = []
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
            continue
        selected = (
            relative.as_posix() in required
            or relative.as_posix() in ROOT_FILES
            or (relative.parts[0] in DIRECTORIES and path.suffix in SUFFIXES)
        )
        if path.is_symlink():
            raise ValueError(f"Skill payload must not contain symbolic links: {relative}")
        if path.is_file() and selected:
            files.append((path, relative))
    missing = required - {relative.as_posix() for _, relative in files}
    if missing:
        raise ValueError(f"Missing required skill files in {source}: {', '.join(sorted(missing))}")
    return files


def bundle_payload_files(source=None):
    """Return the complete bundle, with paths relative to its skills directory."""
    source = SKILL.parent if source is None else Path(source)
    reject_symlink_path(source)
    files = []
    for name in SKILL_NAMES:
        required = None if name == "cangjie" else ROOT_FILES
        for path, relative in payload_files(source / name, required_files=required):
            files.append((path, Path(name) / relative))
    return files
