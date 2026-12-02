# 宿主加载与安装验收

本项目将文件安装、宿主发现、菜单展示和实际任务路由分别验证。安装目录完整不代表宿主已经重载；辅助脚本通过也不代表模型已按主入口自动调用内部技能。

## 已执行的宿主检查

核对日期：2026-12-02；本机环境：Linux x86_64 / WSL2。

| 宿主 | 实际检查 | 结果与边界 |
| --- | --- | --- |
| Codex CLI 0.172.0 | 在新建临时项目的 `.agents/skills/` 安装十个 Skills，通过真实 `codex app-server --stdio` 的 `skills/list` 请求强制重新发现 | 十项均被发现且 `enabled: true`，没有相关加载错误；未调用模型，未验证用户菜单或模型自动路由 |
| Claude Code 当前会话 | 宿主向模型提供十项技能入口；实际加载 `cangjie-doctor`，从已安装位置运行只读 `doctor.py --probe` | 独立入口加载成功；发现五个 SDK 工具，cjc/cjpm 1.0.5 探测成功；六个内部入口的 `user-invocable: false` 已静态核对，用户菜单仍需界面验收 |
| Cursor | 检查 `cursor`、`cursor.exe`、`cursor-agent`、`agent` 命令入口，并用 Windows PowerShell 只读检查用户级和 Program Files 常见安装位置 | 均未找到可用客户端，未执行真实 Cursor 加载、菜单或路由验收；不据此断言其他位置或系统上没有安装 Cursor |

Codex 的检查使用本机导出的 app-server JSON Schema，而非猜测协议字段。进程只使用标准输入输出，不创建监听端口，不发起模型任务，也不改变用户的全局助手配置。

复现发现请求时先按当前 CLI 的 `codex app-server generate-json-schema --help` 导出协议，再按顺序发送以下 JSON 消息；`/path/to/project` 必须替换为已安装十个项目级 Skills 的实际目录：

```json
{"id":1,"method":"initialize","params":{"clientInfo":{"name":"cangjie-skills-local-check","version":"0.3.0"}}}
{"method":"initialized","params":{}}
{"id":2,"method":"skills/list","params":{"cwds":["/path/to/project"],"forceReload":true}}
```

等待初始化响应后再发送发现请求。检查返回路径确实属于此次安装目录、十个名称完整、`enabled` 全为真且没有相关错误；验证进程应设置超时并在检查后退出。其他用户技能可能同时出现在结果里，不应删除或修改它们。

## 项目脚本与更新检查

自动回归覆盖十目录安装、遗留安装迁移、备份与受管修改冲突、安装后共享脚本独立运行、项目说明追加与幂等、可见性字段和相邻路径路由。它们验证的是确定性的文件与脚本行为。

基础修复提交 `d367f60` 的[实际 CI 记录](https://github.com/wchiway/cangjie-skills/actions/runs/46848446347)中，Ubuntu 24.04、Windows、macOS 的 Python 3.9/3.14 六组测试及独立打包均通过。该记录证明此修复快照的脚本回归；正式版本还需查看对应标签提交的 CI，不能据此宣称客户端界面或所有 SDK 平台已通过。

另外已在独立的新安装中运行实际 `project_init.py` CLI：对 `git init --template=` 创建、尚无 `.git/info/` 的项目，确认预览零写入、正式初始化创建本地排除、`git check-ignore AGENTS.md` 生效、重复调用幂等。回归还覆盖真实 worktree 使用共享 `info/exclude`，以及目录和文件并发替换时保留他人内容。

真实宿主使用时，仍应从实际安装位置验证目录查询，并在临时项目中确认 `AGENTS.md` 只追加一次、现有内容保留、Git 本地排除有效。独立文档和 doctor 查询不应创建项目说明。安全测试中故意引入的符号链接或 reparse point 应继续被拒绝，不能为了通过验收而关闭防护。

## 界面与任务路由验收

在已具备对应宿主的机器上，用新建的隔离项目依次完成：

1. 安装十个 Skills，按宿主规则重载；从菜单或技能面板检查加载错误。Claude Code 可在本地终端用 `/skills` 查看已加载技能，用 `/reload-skills` 重新加载；`/` 菜单应显示四个用户入口，六个内部入口隐藏。Codex、Cursor 的展示以当前宿主实际支持为准，不假定兼容 Claude Code 的隐藏字段。
2. 独立调用 `cangjie-docs`、`cangjie-doctor`，检查结果来源和版本，确认项目没有因此创建 `AGENTS.md` 或启动 `cjpm init`。
3. 调用主入口 `cangjie`，观察真实工具轨迹：先读取 `cangjie-init`，安全初始化项目说明，再按任务读取相应内部 Skill。再次调用时不重复追加说明。
4. 对编译、格式化或静态检查分别给出明确任务，确认只加载需要的内部技能，并遵守实际任务范围；没有执行的工具不能报告成功。
5. 更新后重载，确认新内容已被宿主读取，同时保留自建文件；受管文件冲突仍需明确处理。

记录宿主版本、安装范围、发现结果、菜单截图或工具轨迹、退出码和未完成项。缺少宿主或未操作界面时，保留“未验收”状态，不将静态字段检查升级为界面通过。

工具链的实际运行证据见 [cjfmt/cjlint/cjdb 验证](../skills/cangjie/references/tool-validation.md)，语言与 cjc/cjpm 的验证范围见 [SDK 验证记录](../skills/cangjie/references/sdk-validation.md)。
