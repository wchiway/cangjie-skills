---
name: cangjie-cjpm
description: 仅在已进入 cangjie 仓颉编程助手模式后，按包管理、依赖解析、cjpm.toml、工作空间、构建、运行、测试及产物排错任务按需加载；不全局启动编程模式，不自动升级、发布或安装依赖工具。
user-invocable: false
---

# cjpm 项目与包管理助手（内部）

本技能不是编程模式入口；仅处理 `cangjie` 已授权任务中的项目工具问题。

1. 先读 `cjpm.toml`、`cjpm.lock`、源码目录、workspace 配置和当前模块及依赖的 `build.cj`。记录已有改动，保留依赖版本与用户构建约定。
2. 可用时取 `cjc -v`、`cjpm -v`、相关子命令 help；工具缺失交给 doctor 报告，不自行安装或改 shell 配置。
3. 按任务读取 [依赖、构建与测试配方](references/usage.md)，对照 [工具链](../cangjie/references/toolchain.md) 与 [文档导航](../cangjie/references/docs-map.md) 获取相同版本手册。在线 CLI 核验先 Context7，未收录目标版本再读官方原文。
4. `check/tree/update/build` 并不天然只读：可能编译执行构建脚本、访问依赖或写锁文件。`run/test/bench` 执行程序；`clean` 删除产物；安装、更新和发布必须分别遵守任务与权限边界。
5. 用实际产物、日志、退出码验证构建；用实际执行的用例数、失败和跳过数验证测试。仅 build、`--no-run`、`--dry-run` 或空筛选不能说明测试通过。

不在已有项目重跑 init 作为修复，不删除锁文件“解决”依赖冲突，不把 `cjc-version` 当作精确 SDK 锁定，不套用其他包管理器的参数语义。
