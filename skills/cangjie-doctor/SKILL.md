---
name: cangjie-doctor
description: 检测仓颉项目和 cjc、cjpm、cjdb、cjfmt、cjlint 工具可用性，核对 SDK 版本与环境问题；默认只读，不安装 SDK、不创建 AGENTS.md、不构建项目。
---

# 仓颉环境检测

可独立调用，也可由 [cangjie](../cangjie/SKILL.md) 在遇到环境问题时自动加载。`<skill-dir>` 为当前目录；Windows 可用 `python`。

```bash
# 只读 PATH 工具发现与项目配置摘要，不执行工具
python3 <skill-dir>/../cangjie/scripts/doctor.py --project-root /path/to/project --json
# 显式探测 cjc / cjpm 的 -v；每个命令有超时
python3 <skill-dir>/../cangjie/scripts/doctor.py --probe --timeout 5 --json
# 格式化任务只将 cjfmt 视为必需；其他缺失仅报告
python3 <skill-dir>/../cangjie/scripts/doctor.py --require cjfmt --json
```

1. 报告实际项目根目录、五个工具的发现路径、`CANGJIE_HOME` 是否设置，以及 `cjpm.toml` 中最低 `cjc-version` 的文本声明。这个声明不是已安装 SDK 版本或精确锁定；脚本不是完整 TOML 解析器，不据摘要自动判兼容。
2. 默认 `cjc` / `cjpm` 为必需；按当前任务用 `--require` 指定工具。缺失必需工具或显式探测失败返回非零；没有 `cjdb` 不阻止文档查询或单文件编译。
3. `--probe` 只执行找到的 `cjc -v`、`cjpm -v`，不猜其他工具的版本参数、不启动调试器。失败/超时保留状态，不能当作版本成功。其他工具版本/选项按当前 SDK 手册和帮助人工核对。
4. 工具不在 PATH 不等于没有安装。核对 SDK 是否已激活、shell 是否加载环境、目标系统/架构/后端与运行时库；根据用户已安装 SDK 的官方说明，在获准的当前进程作用域加载环境。不安装、升级 SDK，不改全局 PATH 或 shell 配置，不输出全量环境变量。
5. Python 不可用时用宿主只读工具发现可执行文件，再按任务授权核对 `cjc -v` / `cjpm -v`。检测不是编译验证；没有 SDK 时明确“基于文档核对，未编译验证”。

构建与版本边界见 [工具链](../cangjie/references/toolchain.md)，需要原文时用 [cangjie-docs](../cangjie-docs/SKILL.md)。SDK 语义回归是独立的 [验证器](../cangjie/scripts/test_sdk.py)，不由 doctor 自动运行。
