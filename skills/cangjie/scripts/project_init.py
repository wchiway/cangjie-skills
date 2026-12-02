#!/usr/bin/env python3
"""Create an append-only, local AGENTS.md skill guide (Python 3.9+, MIT)."""

import argparse
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

START = "<!-- cangjie-skills:begin -->"
END = "<!-- cangjie-skills:end -->"
MAX_BYTES = 1024 * 1024
GUIDE = """<!-- cangjie-skills:begin -->
## 仓颉 Skills 使用约定

- 主入口 `cangjie`：先自动执行内部 `cangjie-init`，再进入当前会话的仓颉编程助手模式。
- 可见入口仅四个：`cangjie`、`cangjie-doctor`（环境检测）、`cangjie-docs`（文档查询）、`cangjie-cjpm-init`（创建 cjpm 项目）。
- 内部技能 `cangjie-init`、`cangjie-cjc`、`cangjie-cjpm`、`cangjie-cjdb`、`cangjie-cjfmt`、`cangjie-cjlint` 不作为用户菜单入口；进入编程模式后按任务自动读取对应 SKILL.md，再执行已授权操作，不要求用户逐个调用。
- 从当前助手已安装的技能目录定位入口与相邻技能；保留完整技能集的相邻目录结构。宿主不支持隐藏字段时按文件读取路由，不保证菜单隐藏。
- `cangjie-init` 只维护本说明，不运行 `cjpm init`；仅用户明确要求新项目时调用 `cangjie-cjpm-init`，拒绝覆盖已有项目。
- `cangjie-doctor` / `cangjie-docs` 可独立使用，不自动进入编程模式或修改项目文件。
- 先核对项目 cjpm.toml、SDK 版本、平台及构建脚本；cjc-version 是最低要求，不是精确版本锁。官方文档快照与实际 SDK 版本分别标注。
- 无 SDK 时明确“基于文档核对，未编译验证”。编译、测试和调试可能执行代码；格式化会写文件。自动路由不提升权限，不自动安装 SDK、改全局环境、发布或上传制品。
- 只加载任务相关技能和文档。用户退出模式或切换到无关任务时停止仓颉路由；保留并遵守项目原有规则，不以本说明覆盖其他指令。
<!-- cangjie-skills:end -->
"""


def find_project_root(start=None):
    """Prefer the enclosing Git root; otherwise nearest manifest, then cwd."""
    current = Path(start or Path.cwd()).expanduser().resolve(strict=True)
    if not current.is_dir():
        raise ValueError("Project root must be an existing directory")
    manifest = None
    for directory in (current, *current.parents):
        if (directory / ".git").exists():
            return directory
        if manifest is None and (directory / "cjpm.toml").is_file():
            manifest = directory
    return manifest or current


def _check_parents(path):
    for parent in path.parents:
        try:
            info = parent.lstat()
        except FileNotFoundError:
            continue
        reparse = getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
        if stat.S_ISLNK(info.st_mode) or reparse:
            raise ValueError(f"Refusing symlink or reparse-point parent: {parent}")
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"Not a directory: {parent}")


def _prepare_exclude_parent(path):
    """Create only Git's missing info directory, without recursive mkdir or merging."""
    _check_parents(path)
    try:
        info = path.parent.lstat()
    except FileNotFoundError:
        path.parent.mkdir()  # Fail exclusively if another entry appears first.
        info = path.parent.lstat()
    _check_parents(path)
    return info


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _opened_file_matches(path, opened, snapshot):
    """Use path stat IDs consistently; older Windows fstat may omit file IDs."""
    current = path.lstat()
    if not stat.S_ISREG(opened.st_mode) or not stat.S_ISREG(current.st_mode):
        return False
    if _identity(current) != _identity(snapshot):
        return False
    if opened.st_size != snapshot.st_size or opened.st_mtime_ns != snapshot.st_mtime_ns:
        return False
    if opened.st_ino and snapshot.st_ino:
        return (opened.st_dev, opened.st_ino) == (snapshot.st_dev, snapshot.st_ino)
    return True


def read_regular(path):
    """Bounded reading, without following a final symlink or blocking on a FIFO."""
    _check_parents(path)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    before = path.lstat()  # Also rejects symlinks on platforms without O_NOFOLLOW.
    if not stat.S_ISREG(before.st_mode):
        raise ValueError(f"Not a regular file: {path}")
    descriptor = os.open(str(path), flags)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not _opened_file_matches(path, info, before):
            raise ValueError(f"File changed while opening: {path}")
        raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError(f"File exceeds {MAX_BYTES} bytes: {path}")
        if _identity(os.fstat(stream.fileno())) != _identity(info) or not _opened_file_matches(path, info, before):
            raise ValueError(f"File changed while reading: {path}")
    return raw, before


def append_checked(path, addition, snapshot=None, *, parent_snapshot=None):
    """Create exclusively or append only if the inspected file is unchanged."""
    def check_parent():
        _check_parents(path)
        if parent_snapshot is not None:
            current = path.parent.lstat()
            if (current.st_dev, current.st_ino) != (parent_snapshot.st_dev, parent_snapshot.st_ino):
                raise ValueError(f"Parent directory changed before append: {path.parent}")

    check_parent()
    flags = os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    if snapshot is None:
        flags |= os.O_CREAT | os.O_EXCL
    else:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or _identity(before) != _identity(snapshot):
            raise ValueError(f"File changed before append: {path}")
        flags |= os.O_APPEND
    descriptor = os.open(str(path), flags, 0o644)
    with os.fdopen(descriptor, "ab") as stream:
        check_parent()
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or (snapshot is not None and not _opened_file_matches(path, info, snapshot)):
            raise ValueError(f"File changed while opening for append: {path}")
        stream.write(addition)
        stream.flush()
    # On an I/O failure, never remove a file which may contain user/concurrent data.


def plan_agents(path):
    try:
        raw, info = read_regular(path)
    except FileNotFoundError:
        return "created", GUIDE.encode("utf-8"), None
    text = raw.decode("utf-8")
    if START in text or END in text:
        if text.count(START) != 1 or text.count(END) != 1:
            raise ValueError("Conflicting or incomplete cangjie skill markers in AGENTS.md")
        start, end = text.index(START), text.index(END) + len(END)
        if end < start or text[start:end].replace("\r\n", "\n") != GUIDE.rstrip("\n"):
            raise ValueError("Existing cangjie guide differs; inspect it instead of overwriting")
        return "unchanged", b"", info
    newline = b"\r\n" if b"\r\n" in raw else b"\n"
    prefix = newline if not raw or raw.endswith(b"\n") else newline * 2
    addition = prefix + GUIDE.encode("utf-8").replace(b"\n", newline)
    return "appended", addition, info


def git_exclude_plan(root):
    """Ask Git for worktree-aware paths; never change the index or tracked files."""
    git = shutil.which("git")
    if not git:
        return {"status": "git-unavailable"}, None

    def run(*args):
        return subprocess.run([git, "-C", str(root), *args], capture_output=True, timeout=5)

    top = run("rev-parse", "--show-toplevel")
    if top.returncode:
        # A visible Git marker means a broken repository, not a non-Git project.
        if any((parent / ".git").exists() for parent in (root, *root.parents)):
            raise ValueError("Cannot resolve Git repository; inspect its configuration")
        return {"status": "not-a-git-project"}, None
    git_root = Path(os.fsdecode(top.stdout).rstrip("\r\n")).resolve(strict=True)
    relative = (root / "AGENTS.md").relative_to(git_root).as_posix()
    tracked = run("ls-files", "--error-unmatch", "--", relative)
    if tracked.returncode == 0:
        return {"status": "already-tracked", "warning": "Local excludes do not untrack AGENTS.md"}, None
    if tracked.returncode != 1:
        raise ValueError("Cannot determine whether AGENTS.md is tracked")
    result = run("rev-parse", "--git-path", "info/exclude")
    if result.returncode:
        raise ValueError("Cannot resolve Git local exclude file")
    path = Path(os.fsdecode(result.stdout).rstrip("\r\n"))
    if not path.is_absolute():
        path = root / path
    if "\n" in relative or "\r" in relative:
        raise ValueError("Project path cannot contain newlines in a Git exclude pattern")
    pattern = "/" + relative
    # Escape Git wildmatch metacharacters in an exact project path.
    pattern = "".join("\\" + char if char in "\\*?[]" else char for char in pattern)
    try:
        raw, info = read_regular(path)
    except FileNotFoundError:
        raw, info = b"", None
    text = raw.decode("utf-8")
    if pattern in text.splitlines():
        return {"status": "unchanged", "pattern": pattern}, None
    prefix = b"" if not raw or raw.endswith(b"\n") else b"\n"
    return {"status": "added", "pattern": pattern}, (path, prefix + pattern.encode("utf-8") + b"\n", info)


def initialize(root=None, dry_run=False):
    root = Path(root).expanduser().resolve(strict=True) if root is not None else find_project_root()
    if not root.is_dir():
        raise ValueError("Project root must be an existing directory")
    agents = root / "AGENTS.md"
    status, addition, info = plan_agents(agents)
    exclude, pending = git_exclude_plan(root)
    if not dry_run:
        if pending is not None:
            parent_snapshot = _prepare_exclude_parent(pending[0])
            append_checked(*pending, parent_snapshot=parent_snapshot)
        if addition:
            append_checked(agents, addition, info)
    return {"project_root": str(root), "agents": str(agents), "status": status, "dry_run": dry_run, "exclude": exclude}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, help="Explicit existing project root; otherwise discover from cwd")
    parser.add_argument("--dry-run", action="store_true", help="Preview without creating or appending files")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = initialize(args.project_root, args.dry_run)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        if args.json:
            print(json.dumps({"status": "error", "error": str(error)}, ensure_ascii=False))
        else:
            print(f"Initialization failed: {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"AGENTS.md: {result['status']} ({result['agents']}); local exclude: {result['exclude']['status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
