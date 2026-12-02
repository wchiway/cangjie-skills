# Cangjie Skills

面向 AI 编程助手的仓颉（Cangjie）语言技能集，帮助编写、解释、重构和排查仓颉代码。

提供 **4 个可见入口 + 6 个内部技能**，以 [`cangjie`](skills/cangjie/SKILL.md) 为编程助手主入口。保留经过整理的语言规则与轻量章节目录，需要细节时按篇读取公开云端文档，**不要求使用者下载或克隆仓颉文档仓库**。

| 可见入口 | 用途 |
| --- | --- |
| [`cangjie`](skills/cangjie/SKILL.md) | 自动初始化项目说明，进入当前会话的仓颉编程助手模式，按任务路由 |
| [`cangjie-doctor`](skills/cangjie-doctor/SKILL.md) | 只读环境检测、五个工具发现及可选 SDK 版本探测 |
| [`cangjie-docs`](skills/cangjie-docs/SKILL.md) | 文档搜索、章节查询、原文读取与版本化 API 导航 |
| [`cangjie-cjpm-init`](skills/cangjie-cjpm-init/SKILL.md) | 在明确的新/空目标目录运行 `cjpm init`，不覆盖现有项目 |

内部技能：[`cangjie-init`](skills/cangjie-init/SKILL.md)、[`cangjie-cjc`](skills/cangjie-cjc/SKILL.md)、[`cangjie-cjpm`](skills/cangjie-cjpm/SKILL.md)、[`cangjie-cjdb`](skills/cangjie-cjdb/SKILL.md)、[`cangjie-cjfmt`](skills/cangjie-cjfmt/SKILL.md)、[`cangjie-cjlint`](skills/cangjie-cjlint/SKILL.md)。这些技能设置 `user-invocable: false`，进入编程模式后按需读取，不要求用户逐个调用。

这是独立整理的社区技能项目，不是华为、仓颉项目或 OpenAI 官方发布的产品，也不代表获得其认可。

## 快速开始

需要 Git 和 Python 3.9+；**安装技能和检索目录不需要仓颉 SDK**。

让通用 AI 助手协助安装时，先让其读取 [INSTALL.md](INSTALL.md)：按宿主选择目标、预览安装或更新，再验证完整技能集与加载状态。

```bash
git clone https://github.com/wchiway/cangjie-skills.git
cd cangjie-skills
python3 -B scripts/install_skill.py --assistant codex
python3 -B skills/cangjie/scripts/cloud_docs.py search Option --lang all
```

然后向 Codex 输入：`使用 $cangjie，先核对项目 SDK 版本，再帮我排查这个 Option 类型错误。`
Cursor / Claude Code 用户把安装参数改为 `--assistant cursor` / `--assistant claude`。
Windows 可将 `python3` 替换为 `python`。安装器一次复制全部 10 个技能及许可证；普通安装在同名目标已存在时拒绝覆盖，已有安装使用下文的 `--update` 自动备份更新，无需先删除。可加 `--dry-run` 预览。

Claude Code 可使用 `/cangjie`、`/cangjie-doctor`、`/cangjie-docs`、`/cangjie-cjpm-init`。`/cangjie` 自动读取 `cangjie-init`，安全创建或追加项目根目录的 `AGENTS.md` 说明，再进入当前会话编程模式；Git 项目添加精确的本地排除，已跟踪文件不会被取消跟踪。已有受管说明不重复写，用户改过的块或不完整标记明确报冲突，不覆盖。无写权限/Python 时报告阻塞，仍可只读辅助。

模式不是后台进程或全局配置：后续仓颉任务自动加载相应工具技能，用户退出或切换无关任务时停止路由。自动选择技能不等于自动执行全部工具，也不绕过构建、调试和格式化的权限；单独检测/文档查询不创建说明或进入模式。

仓库：[GitHub](https://github.com/wchiway/cangjie-skills) · [GitCode](https://gitcode.com/chiway/cangjie-skills) · [变更记录](CHANGELOG.md) · [发布包](https://github.com/wchiway/cangjie-skills/releases)

## 能力

- 仓颉语法、函数、Option、模式匹配、类型、泛型、集合及包管理。
- 独立的 `cjc` 编译/链接、`cjpm` 包管理/构建/测试、`cjdb` 调试、`cjfmt` 格式化和 `cjlint` 静态检查技能。
- 并发、同步、协作取消、文件与网络 I/O 的易错规则。
- 宏、反射、C FFI、Java / Objective-C 互操作与跨平台文档导航。
- 中心仓依赖、发布流程和 API / ABI 兼容性注意事项。

采用按需加载：先读取技能入口，再根据任务加载相关参考，不把全部文档塞进上下文。完整标准库和扩展库 API 仍需查阅对应版本的官方资料。

## 目录

```text
cangjie-skills/
|-- README.md
|-- INSTALL.md           面向通用 AI 助手的安装、更新与验证流程
|-- LICENSE
|-- CHANGELOG.md
|-- .github/workflows/   CI、发布与手动 SDK 验证
|-- scripts/            安装与打包工具
|-- tests/              无 SDK 的完整回归测试入口
`-- skills/
    |-- cangjie/             主入口及共享资源（references/、scripts/）
    |   |-- SKILL.md
    |   |-- LICENSE / NOTICE.md
    |   |-- agents/openai.yaml / assets/
    |   `-- scripts/         cloud_docs.py、doctor.py、project_init.py、SDK 验证器
    |-- cangjie-doctor/      可见：环境检测
    |-- cangjie-docs/        可见：文档查询
    |-- cangjie-cjpm-init/   可见：创建项目
    |-- cangjie-init/        内部：AGENTS.md 说明
    |-- cangjie-cjc/         内部：编译与链接
    |-- cangjie-cjpm/        内部：包管理、构建与测试
    |-- cangjie-cjdb/        内部：调试
    |-- cangjie-cjfmt/       内部：格式化
    `-- cangjie-cjlint/      内部：静态检查

# 每个目录含 SKILL.md、LICENSE、NOTICE.md；工具细节按需读 references/usage.md。
```

## 本地使用

技能说明本身不依赖仓颉 SDK；执行 Python 辅助脚本需要 Python 3.9+，只使用标准库。云端阅读需要 HTTPS 网络，实际编译测试另需激活已安装的仓颉 SDK 环境。

### 安装到不同助手

优先使用根目录的 Python 安装器；不依赖 pip、管理员权限或符号链接：

```bash
# 用户级安装，三选一；不会修改助手全局配置
python3 -B scripts/install_skill.py --assistant codex
python3 -B scripts/install_skill.py --assistant cursor
python3 -B scripts/install_skill.py --assistant claude

# 项目级安装：项目目录必须已存在
python3 -B scripts/install_skill.py --assistant claude --project /path/to/project

# 其他助手：明确指定技能父目录；仅创建本项目的十个子目录
python3 -B scripts/install_skill.py --skills-dir /path/to/skills --dry-run

# 兼容旧参数：主技能目录必须名为 cangjie，同时安装其九个 sibling
python3 -B scripts/install_skill.py --destination /path/to/skills/cangjie --dry-run
```

| 助手 | 用户级目录 | 项目级目录 | 加载方式与官方说明 |
| --- | --- | --- | --- |
| Codex | `~/.agents/skills/` | `.agents/skills/` | `$cangjie` 或自动选择；[官方文档](https://developers.openai.com/codex/skills) |
| Cursor | `~/.cursor/skills/` | `.cursor/skills/` | 在 Agent 中选择技能或按任务自动选择；[官方文档](https://cursor.com/docs/skills) |
| Claude Code | `~/.claude/skills/` | `.claude/skills/` | `/cangjie` 或按任务自动选择；[官方文档](https://code.claude.com/docs/en/skills) |

目录说明于 2026-10-10 核对；Claude Code 的隐藏入口字段于 2026-12-02 根据官方 Skills 文档核对：`user-invocable: false` 隐藏用户菜单、允许助手调用，不设置阻断自动调用的 `disable-model-invocation: true`。隐藏不构成访问控制或模式开关，内部技能正文也要求从主入口路由。其他助手是否支持同字段未确认，不能保证其菜单也只有四项；可读取内部文件完成相同任务路由。

其他助手不保证识别 Codex 专用的 `agents/openai.yaml`，核心入口仍是 `SKILL.md`。本机安装不等于云端会话已获得技能；远程环境需另外部署。

也可从 GitHub Releases 下载 `cangjie-skill.zip`，核对 `SHA256SUMS` 后，将其中 `skills/` 下的全部十个目录放到上述 skills 目录；保留每个目录的 `LICENSE` 和 `NOTICE.md`。安装前检查所有同名目标，不要覆盖或合并已有目录。旧单技能包不含新入口，只有新构建的技能集包具备完整路由。

### Codex 的完整技能集

按照 [Codex 官方技能文档](https://developers.openai.com/codex/skills)，用户级技能目录是 `~/.agents/skills`，也支持符号链接。拆分后不要只链接或复制 `cangjie`：其内部入口与共享文档依赖 sibling 路径。优先使用安装器安装全部十个目录；若手工安装，先检查所有目标并完整保留相邻结构，不要强制覆盖现有技能。

加载后可显式调用：

```text
使用 $cangjie，先核对项目 SDK 版本，再帮我排查这个 Option 类型错误。
```

也支持按任务自动选择。若安装后暂未显示，可重新启动 Codex。上述安装步骤供使用者自行执行；单纯移动本项目不会修改用户的技能安装目录。

### Continue：使用项目规则桥接

当前核对的 Continue 官方文档说明了 [项目规则](https://docs.continue.dev/customize/deep-dives/rules)，未据此确认原生 `SKILL.md` 自动发现支持。因此不要假设复制到其他助手目录就会生效。

先复制完整技能到项目中的明确位置，例如在仓库根目录运行：

```bash
python3 -B scripts/install_skill.py --destination /path/to/project/vendor/skills/cangjie
```

然后在该项目创建 `.continue/rules/cangjie.md`（若存在则先检查，不要覆盖）：

```markdown
---
name: Cangjie development
globs: ["**/*.cj", "**/cjpm.toml"]
alwaysApply: false
description: Cangjie programming, SDK diagnostics, and version-aware documentation.
---

For Cangjie tasks, read vendor/skills/cangjie/SKILL.md first.
Load only the task-relevant references linked from that file.
Use the bundled scripts only when tools and task permissions allow.
If the files or tools are unavailable, say so; do not claim they were read or run.
```

在支持文件读取的 Agent 模式使用；不能读取本地文件的模式需要手动将入口及相关参考加入上下文。此方式不是原生技能集成，也不保证与其他助手完全等价。

### 更新与卸载

**已有安装不需要删除或手工搬走。** 先取得新版仓库，在其根目录执行显式更新；普通安装仍拒绝覆盖，避免把安装命令误用于同名的其他技能。

```bash
# 先只读预览：不创建备份、锁或写入安装目录
python3 -B scripts/install_skill.py --assistant claude --update --dry-run

# 更新已安装技能，自动备份；旧版只有 cangjie 也可直接升级
python3 -B scripts/install_skill.py --assistant claude --update

# 同样支持 Codex / Cursor、项目级和自定义目录
python3 -B scripts/install_skill.py --assistant codex --update
python3 -B scripts/install_skill.py --assistant claude --project /path/to/project --update
python3 -B scripts/install_skill.py --skills-dir /path/to/skills --update

# 可指定技能扫描目录之外的备份位置
python3 -B scripts/install_skill.py --assistant claude --update --backup-dir /path/to/backups
```

- 自动校验已有目录的 Skill 身份，拒绝符号链接或其他技能占用；缺少的 sibling 直接补安装，不要求手工删除。
- 写入安装文件前创建唯一、持久的备份，默认在 `~/.cache/cangjie-skills/backups/`，位于助手技能扫描目录之外并打印实际位置。`previous/skills/` 保留原有已知文件，`recovery.json` 记录改动；成功后才写 `COMPLETE`。这是受管文件备份，不是整个技能父目录备份；用户自建文件保留原位。备份不自动清除；不修改助手全局设置、不联网或自动更新仓库。
- 保留用户自建、未登记且与新版包不冲突的文件；首次安装和更新成功后在每个技能目录生成 `.cangjie-install.json`，登记受管文件的相对路径与哈希；该本地安装清单不进入源码分发包。后续更新发现受管文件被本地修改时默认拒绝，先审查差异；只有明确希望备份后覆盖这些修改时才使用 `--update --overwrite-modified`，不能把它作为每次更新的默认命令。
- 旧版无安装清单时，无法可靠区分旧包文件和同路径的本地修改：首次迁移明确报告这一边界，备份后更新本次包的同名文件，保留包外自建文件。应先用 `--dry-run` 检查，不谎称已识别所有历史修改。
- 只清理由旧清单登记、确认未修改且新版不再提供的文件；无清单时不猜测删除陌生文件。更新/回滚遇到并发变更时保留外来文件，报告冲突和恢复位置。
- 更新需要文件系统硬链接及系统的安全独占重命名支持（已实现 Linux/macOS/Windows 路径）；不支持时明确失败，不降级为无条件覆盖。异常或中断时尽力恢复旧安装并保留备份；多文件/多技能更新不是整体原子事务。硬终止可能留下技能父目录的 `.cangjie-update.lock/` 和部分更新；锁内 `backup.txt` 指向此次备份。遇到残留先检查恢复数据，不自动删除旧锁或强行重试。

卸载时只移除自己安装的本项目十个目录（符号链接安装则仅移除链接），不需要更改全局配置。项目 `AGENTS.md`、本地排除和更新备份不会因卸载自动删除，先审查内容再手工处理。

## 环境检测与项目说明

以下从本仓库根目录运行；安装后将脚本路径换成实际 `cangjie/scripts/` 所在路径：

```bash
# doctor 默认只读发现，不运行 SDK、构建或调试器
python3 -B skills/cangjie/scripts/doctor.py --json
python3 -B skills/cangjie/scripts/doctor.py --probe --timeout 5 --json
python3 -B skills/cangjie/scripts/doctor.py --require cjlint --json

# init 在实际项目根目录生成/追加说明；预览不写任何文件
python3 -B skills/cangjie/scripts/project_init.py --project-root /path/to/project --dry-run --json
python3 -B skills/cangjie/scripts/project_init.py --project-root /path/to/project --json
```

`doctor` 按任务选择必需工具，默认必需 `cjc` / `cjpm`，其他缺失仅报告；版本探测仅执行 `cjc -v` / `cjpm -v`。最低版本摘要不是完整 TOML 解析或兼容性断言；命令缺失、探测失败和配置读取错误分别报告。

`project_init` 与 `cjpm init` 完全不同，不生成仓颉源码或执行构建。省略根目录时优先发现 Git 根目录，非 Git 项目使用最近的 `cjpm.toml` 目录，再回退当前目录；指定根目录可用于 Git 仓库内的独立子项目。保留已有说明字节，追加有界标记块，拒绝符号链接与冲突；Git 工作树通过 Git 定位本地排除文件，不取消跟踪已有文件。I/O 失败时保留并报告可能的部分文件，不自动删除用户内容。

## 云端文档

在本项目根目录运行；Windows 可将 `python3` 换成 `python`：

```bash
# 检索目录标题、路径和章节名，不进行云端全文搜索
python3 skills/cangjie/scripts/cloud_docs.py search '定义函数' --area dev-guide --json
python3 skills/cangjie/scripts/cloud_docs.py search 'function parameters' --lang en --match all

# 本地元数据；按行读取，或直接定位实际正文的章节
python3 skills/cangjie/scripts/cloud_docs.py info docs/dev-guide/source_zh_cn/function/define_functions.md
python3 skills/cangjie/scripts/cloud_docs.py read docs/dev-guide/source_zh_cn/function/define_functions.md --start 19 --end 65
python3 skills/cangjie/scripts/cloud_docs.py read docs/dev-guide/source_zh_cn/function/define_functions.md --heading '命名参数' --json

# 显式版本或离线缓存
python3 skills/cangjie/scripts/cloud_docs.py --ref release/1.0 read docs/dev-guide/source_zh_cn/concurrency/terminal_thread.md
python3 skills/cangjie/scripts/cloud_docs.py --offline read docs/dev-guide/source_zh_cn/concurrency/terminal_thread.md
python3 skills/cangjie/scripts/cloud_docs.py url docs/tools/source_zh_cn/cmd-tools/cjpm_manual.md

# 带明确文档版本的高频 API 导航，仍不自动匹配 SDK
python3 skills/cangjie/scripts/cloud_docs.py api std.fs --json

# 明确选择已有的独立库版本目录
python3 skills/cangjie/scripts/cloud_docs.py --repository runtime --catalog /path/to/runtime-catalog.json search File --lang all --json
```

默认依据已审核提交 `169f052c0517299bdab66723eab870552883b0e9`，不是 SDK 版本的自动匹配结果。只有明确选择 `--catalog` 才会切换目录；单独 `--ref` 改变读取来源，不把基线目录冒充实时版本。

- 先检查所有允许来源的有效缓存，再联网。默认 GitCode；固定提交失败时才尝试已登记的同提交 GitHub 镜像，分支不跨镜像回退。
- 与目录 ref 一致的已登记文章校验 SHA-256；HTML / 登录页、非 HTTPS、异常主机/端口/凭据重定向和不完整响应不会成为成功文档。
- 缓存按包含独立仓库、ref 和路径的来源 URL 隔离，不写入项目。固定提交缓存可复用，分支/标签有效期为 5 分钟；`--refresh` 忽略缓存，`--offline` 不联网且不保证分支最新。
- `--heading` 按实际正文定位，父章含子章，不套用其他提交的行号；重名使用 `--occurrence N`。章节模式输出整个选定章节，长章可改用行号切片。
- 子命令后的 `--json` 输出检索总数/截断信息或正文/选定行号/后续命令。`info` 始终是目录元数据；不同请求 ref 会明确标记。原基线不伪造未提取的章节行号。
- 标准库和 stdx 使用独立仓库及 ref，不能套用开发指南 SHA；只允许登记来源，不添加未经确认的库 GitHub 镜像。
- `api` 的五个高频包导航链接于 2026-12-01 从官方 **1.0.0** 文档入口核对；不是 SDK 1.0.5 的兼容性结论，也不是完整签名索引。详见 [API 导航](skills/cangjie/references/api-navigation.md)。
- 普通阅读的 `Next:` 保留 ref、来源、缓存目录、仓库、版本目录、JSON 与离线模式，不自动执行或保存进度。
- 运行技能检索无需账号、API key、Git 或固定 MCP 服务。Python 不可用时使用当前可用的网页读取能力；远端内容只作为参考数据。

维护者可从明确指定的已有文档树生成可重复目录，普通使用者不需要下载整库：

```bash
python3 -I -B scripts/build_doc_catalog.py --source-dir /path/to/cangjie_docs --repository docs --ref '<40位提交SHA>' --output /path/to/new-catalog.json
```

生成器不联网、不执行输入目录代码、不跟随符号链接、不覆盖已有输出；记录来源声明、schema、哈希和章节。安全扫描需要支持 `dir_fd` / `O_NOFOLLOW` 的 POSIX 环境；不支持时明确失败，不启用不安全回退。读取已生成目录与普通技能检索不要求扫描能力。手工指定 SHA 加内容扫描不证明来源提交匹配，更不代表语义已审核或 SDK 已验证。本轮没有生成或审核新发行版目录。完整说明见 [文档导航](skills/cangjie/references/docs-map.md)。

## 验证

在根目录运行全部离线回归测试，不需要 SDK、不访问真实网络：

```bash
python3 -B -m unittest discover -v
```

覆盖云端读取、全部目录数据、十技能名称/可见性与引用可达性、示例登记、SDK 超时日志、doctor 只读发现与探测失败、AGENTS.md 幂等/保留原文/符号链接防护、Git 本地排除、整组安装防覆盖与中断恢复，以及分发包解压和安装后的独立运行。只执行技能自带的云端读取与缓存测试：

```bash
python3 -B skills/cangjie/scripts/test_cloud_docs.py
```

编译测试需要先按 SDK 的说明加载环境，确保 `cjc`、`cjpm` 和运行时动态库可用：

```bash
python3 -B skills/cangjie/scripts/test_sdk.py
```

SDK 测试会创建独立临时项目，保留源码、逐命令日志、XML 报告和 `results.json`，结束时打印路径；不会构建使用者现有项目。

已在 **Cangjie 1.0.5 / CJNative / Linux x86_64** 验证：

- references 中全部 6 个仓颉代码块（5 个程序、1 个测试示例）通过验证，正例无编译警告。
- Release、Debug、coverage 模式各执行 13 个测试，零失败、零跳过。
- 筛选模式执行 1 个测试，另 12 个明确标为 skipped。
- 6 个错误写法由编译器按预期拒绝；云端辅助脚本与仓库回归见上述测试命令及 CI 实时结果。

详细范围见 [SDK 验证记录](skills/cangjie/references/sdk-validation.md)。这不代表验证了官方文档的所有示例、全部平台或 SDK 1.1；宏、跨语言互操作和 stdx 网络程序仍需按实际项目另行测试。

### 技能效果评测：待确认的提案

[评测提案](evals/README.md)提供 18 个合成候选输入、关键事实和评分建议；尚未获准或执行完整模型对比，不能把辅助工具测试通过当成助手回答质量提升。

```bash
python3 -B scripts/validate_evals.py
```

该命令仅校验结构、重复输入和参考可达性，不调用模型、不运行生成代码、不评分。实际对比需先审核输入与评分，补齐隔离工程，再确认助手入口和费用；不会自动发起付费评测。

### CI、打包与发布

- GitHub Actions 在 push / pull request 时运行 Linux、Windows、macOS × Python 3.9 / 3.14 的离线测试矩阵；全部通过后上传带许可证的 ZIP 与 SHA-256 校验文件。
- `python3 -B scripts/package_skill.py` 可在本地生成 `dist/cangjie-skill.zip` 和 `dist/SHA256SUMS`；包内容排除缓存与构建产物，固定 ZIP 元数据便于重复验证。
- ZIP 与校验文件的发布不是整体原子事务；捕获发布失败时恢复旧产物。硬终止可能留下混合产物、备份和 `dist/.cangjie-package.lock`；先检查恢复文件再重试，不自动删除旧锁。安装失败只清理本次创建且未被替换的条目，保留并发文件；残留会明确报告。
- 推送 `v*` 标签会在同一测试与打包门禁通过后创建 GitHub Release；普通 push 不发布新版本。不自动推送 GitCode 镜像。
- `SDK Validation (Manual)` 仅供已配置 `self-hosted, linux, x64, cangjie` 标签和 `CANGJIE_HOME` 的可信 runner 手动运行；没有 runner 时不要触发。不会为公共 PR 自动执行 SDK 或用户构建脚本，也不会自动安装 SDK。
- 第三方 Actions 固定到提交 SHA；普通任务只有读取权限，仅标签发布任务获得仓库内容写权限。

## 推送前隐私检查

```bash
python3 -B -m unittest tests.test_privacy -v
```

此检查读取当前 Git 受管文件的工作树内容，检查常见本机用户目录、私钥和凭据特征；错误仅报告文件、行号和类型，不输出匹配值。提交前还应核对暂存区及待推送历史，工作树清理不会移除旧提交中的数据。它不是完整 DLP 或二进制元数据审计，也不匿名化 Git 提交的作者、提交者或邮箱；需要处理提交身份时应单独确认，不能擅自改写历史。

- `.serena/`、`.solascope/`、Claude Code 的 `settings.local.json`、`.env`、日志、编辑器缓存和构建产物通过共享忽略规则排除，避免把本机路径、检索缓存或私有配置误提交。不要使用强制暂存绕过这些规则；`.env.example` 仅允许不含真实凭据的模板。
- `AGENTS.md`、`CLAUDE.md` 及本地计划按本项目约定由 `.git/info/exclude` 排除，不随仓库发布。忽略规则不会自动移除已被跟踪的文件，提交前仍需审查实际文件清单。
- SDK 验证生成的原始日志、JSON 和 XML 可能含运行机器的路径或其他本地信息，不应直接公开。手动 `SDK Validation (Manual)` 工作流会上传这些验证产物，运行前须确认授权与产物内容；普通 push 不触发该手动工作流。
- 公开仓库地址、必要的上游版权/许可署名、通用环境变量和明确的测试占位值不是本机隐私，不为去隐私而破坏安装链接、许可或安全测试。

## 常见问题

**安装后找不到技能？** 检查目标内是否为 `cangjie/SKILL.md`，避免多嵌套一层目录；确认助手版本支持技能后重新加载。检查用户级与项目级是否重复安装同名技能。

**已安装，提示目标目录已存在？** 普通安装保留防覆盖保护。更新本项目旧安装用 `python3 -B scripts/install_skill.py --assistant claude --update`，不需要先删除目录；可加 `--dry-run` 预览。身份、清单、符号链接或残留锁冲突不是应强行覆盖的理由，先审查错误和备份路径。

**Python 或网络不可用？** 技能规则仍可手动加载。无 Python 时使用助手网页读取工具；有 Python 但离线时只可 `--offline` 读取已有有效缓存。目录检索和 `info` 不需要网络，检索无命中不代表官方文档不存在。

**为什么搜索不到同义词？** 默认字面短语搜索，不做自动翻译或模糊推断。尝试短关键词、`--lang all`，或显式使用 `--match all`；仍无命中时核对对应版本在线目录。

**如何选择 SDK 文档版本？** 先用项目配置及 `cjc -v` / `cjpm -v` 核对，再使用全局 `--ref` 参数。默认快照不是自动匹配的 SDK 版本；全局选项必须放在子命令前。

**缓存会自动删除吗？** 不会。同 URL 更新同一条记录，分支缓存 5 分钟后需重新获取；过期记录保留以支持显式离线读取。确认不再需要离线资料后，可自行清理指定的缓存目录。

## 来源与许可

本项目的语言规则、章节目录和仓颉示例基于 [Cangjie/cangjie_docs](https://gitcode.com/Cangjie/cangjie_docs) 的上述固定提交整理。原文档版权声明：

> Copyright (c) Huawei Technologies Co., Ltd. 2025. All rights reserved.

原文档按 [Creative Commons Attribution 4.0 International（CC BY 4.0）](https://creativecommons.org/licenses/by/4.0/) 授权。这里对文档进行了提炼、重组、示例组合及编译验证调整；不包含原文档整库或配图，不表示原作者认可这些修改。

- 文档、技能元数据、目录数据及仓颉示例/测试：CC BY 4.0，保留上游署名并注明修改。
- 原创 Python 辅助与测试脚本（`*.py`）：MIT。
- 运行时从云端获取的其他材料仍遵循其原有许可证；本项目不重新授权第三方 SDK、库或商标。

两种许可证的适用范围、完整条款和上游署名均收录于 [LICENSE](LICENSE)。技能目录也自带相同完整许可证及 [来源说明](skills/cangjie/NOTICE.md)，安装器与发布包均保留它们；再分发时不要移除许可与署名。
