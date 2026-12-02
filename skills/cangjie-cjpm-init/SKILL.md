---
name: cangjie-cjpm-init
description: 使用 cjpm init 在用户指定的新目录或空目录初始化仓颉项目，核对目标版本和输出类型，拒绝覆盖现有项目；不同于 AGENTS.md 技能说明初始化。
---

# 创建 cjpm 项目

这是四个可见入口之一。用户明确要求创建项目时可独立调用，或由 [cangjie](../cangjie/SKILL.md) 自动加载；不能仅因为进入编程模式就运行 `cjpm init`。

1. 从用户请求确定目标目录、包名、可执行/静态库/动态库类型；常规新项目默认可执行。未给目标目录且当前目录非空时，询问新目录，不猜覆盖位置。先检查 Git 状态、现有文件和符号链接；已有 `cjpm.toml`、源码或其他文件时停止，不能重新初始化“修复”项目。
2. 用 [cangjie-doctor](../cangjie-doctor/SKILL.md) 确认 cjpm 可用并核对 `cjpm -v`、`cjc -v`。读取 [cjpm 用法](../cangjie-cjpm/SKILL.md) 的版本资料，运行当前工具 `cjpm init -h` 确认 `--name`、`--path`、`--type` 等支持；不要将 0.53.13 OHOS 参数直接套给 1.0.5 CJNative。
3. 在获准的项目创建任务中按参数数组或正确引号执行，例如已有验证器核对过的 CJNative 1.0.5 命令：

   ```bash
   cjpm init --name demo --path /path/to/new-project
   ```

   指定静态/动态输出时先核对本版本的 `--type` 值；`cjpm.toml` 的 `executable` / `static` / `dynamic` 与 `cjc --output-type` 的 `exe` / `staticlib` / `dylib` 不是同一套参数。不要生成虚构 CLI 选项。
4. 命令失败时报告退出码及已生成的文件，不删除或重试覆盖。成功后检查 `cjpm.toml`、包名、源码入口和输出类型；`cjc-version` 是最低要求，不是已安装版本锁。
5. 自动读取内部 [cangjie-init](../cangjie-init/SKILL.md)，显式传入新项目的根目录，为其创建本地 `AGENTS.md` 使用说明。若原本由主入口调用，返回主入口继续编程模式；独立调用只完成初始化，不隐式开启持久模式。
6. 用户需要构建/运行时才交给 [cangjie-cjpm](../cangjie-cjpm/SKILL.md)，检查生成的源码与构建脚本再按授权执行；初始化成功不等于编译或测试通过。不自动安装依赖、发布包或修改全局环境。

官方入口与详细选项由 [cjpm 参考](../cangjie-cjpm/SKILL.md) 按版本核对；需要原文查询用 [cangjie-docs](../cangjie-docs/SKILL.md)。
