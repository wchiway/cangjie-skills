---
name: cangjie-cjfmt
description: 仅在已进入 cangjie 仓颉编程助手模式后，按 cjfmt 文件、目录、行范围格式化及格式配置排错任务按需加载；不全局开启编程模式，不未经授权覆盖文件或全仓格式化。
user-invocable: false
---

# cjfmt 格式化助手（内部）

本技能仅接续已启用的 `cangjie` 编程任务。

1. 先检查 Git 状态、待格式化文件和项目的 `cangjie-format.toml`；不覆盖并发改动，不新增全仓格式变更。
2. 可用时先取 `cjfmt -v`、`cjfmt -h`；工具缺失交给 doctor 报告，不自动下载、安装或改 SDK 配置。
3. 阅读 [格式化配方与配置](references/usage.md)，结合 [工具链](../cangjie/references/toolchain.md) 与 [文档导航](../cangjie/references/docs-map.md) 核对目标版本；CLI 在线补查先 Context7，未收录目标版本再读官方原文。
4. 默认把格式化结果写入任务指定的新输出文件/目录并比较；`-f` 或 `-d` 不带 `-o` 会改源文件，只有任务授权覆盖时才用，写入已有输出目标前也先检查。
5. 验证命令退出码、实际输出、配置是否生效和最终 diff。语法/宏限制导致的失败不能称为“已格式化”；没有 cjfmt 时写明未执行。

`-l start:end` 仅用于单文件、行号从 1 开始；没有官方证据的 `--check`、`--dry-run`、排除 glob 或目录片段格式化参数不要编造。
