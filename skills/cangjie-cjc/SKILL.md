---
name: cangjie-cjc
description: 仅在已进入 cangjie 仓颉编程助手模式后，按单文件/整包编译、编译参数、导入与链接、诊断输出或交叉编译任务按需加载；不是全局编程模式入口，执行仍受任务授权和工具权限约束。
user-invocable: false
---

# cjc 编译助手（内部）

只服务于已启用的 `cangjie` 编程任务；普通对话、仓颉输入法任务不加载本技能，也不自行切换模式。

1. 先读项目入口、包结构、`cjpm.toml` 和现有构建方式；有项目管理配置时通常沿用 `cjpm`，不只编译入口后宣称整项目正常。
2. 可用时先取 `cjc -v`、`cjc -h`，确认 SDK、CJNative/其他后端、宿主与目标平台。最低版本字段不是安装版本；缺少工具交给 doctor 报告，不自动下载、安装或修改环境。
3. 按任务读取 [编译用法与证据](references/usage.md)，再按 [工具链](../cangjie/references/toolchain.md) 与 [文档导航](../cangjie/references/docs-map.md) 获取对应版本的具体选项；CLI 在线补查先 Context7，未收录目标版本再读官方原文。
4. 明确编译输入、产物目录和允许执行的范围；编译可能加载宏及构建逻辑，实际执行必须遵守权限，不自动运行生成程序。
5. 区分编译、链接和部署失败。回复给出实际命令、工具版本、退出码、关键诊断和产物；没有 SDK 时写明“基于文档核对，未编译验证”。

`cjc` 的 `exe/staticlib/dylib` 不等于 `cjpm.toml` 的 `executable/static/dynamic`。未核实的版本参数先查该版本 help，不猜写法。参考文中的命令是按需选择的配方，不是自动执行清单。
