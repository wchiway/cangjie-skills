# Cangjie Skills

面向 AI 编程助手的仓颉（Cangjie）语言技能集，帮助编写、解释、重构和排查仓颉代码，并提供工具链使用指导与官方文档查询。

![Cangjie Skills 推广图](assets/cangjie-skills-promo-minimal.png)

项目采用按需加载：保留语言规则与轻量文档目录，需要细节时按篇读取官方原文，不要求下载或克隆仓颉官方文档整库。

[GitHub](https://github.com/wchiway/cangjie-skills) · [GitCode](https://gitcode.com/chiway/cangjie-skills) · [变更记录](CHANGELOG.md)

## 功能

- 仓颉语法、类型、泛型、集合、模式匹配与错误处理。
- `cjc` 编译与链接、`cjpm` 包管理与构建测试、`cjdb` 调试、`cjfmt` 格式化、`cjlint` 静态检查。
- 并发、同步、文件与网络 I/O。
- 宏、反射、跨语言互操作与跨平台文档导航。
- 官方文档的标题、路径和章节检索，以及标准库、扩展库 API 导航。

## 技能

提供 **4 个可见入口 + 6 个内部技能**，以 `cangjie` 为主入口。

| 可见入口 | 用途 |
| --- | --- |
| [`cangjie`](skills/cangjie/SKILL.md) | 初始化项目技能说明，进入当前会话的仓颉编程助手模式，按任务加载技能 |
| [`cangjie-doctor`](skills/cangjie-doctor/SKILL.md) | 检测 SDK 环境及五个工具的可用性 |
| [`cangjie-docs`](skills/cangjie-docs/SKILL.md) | 搜索文档、读取章节与查询 API 导航 |
| [`cangjie-cjpm-init`](skills/cangjie-cjpm-init/SKILL.md) | 使用 `cjpm init` 创建仓颉项目 |

内部技能由主入口按需读取，无需逐个调用：
[`cangjie-init`](skills/cangjie-init/SKILL.md)、
[`cangjie-cjc`](skills/cangjie-cjc/SKILL.md)、
[`cangjie-cjpm`](skills/cangjie-cjpm/SKILL.md)、
[`cangjie-cjdb`](skills/cangjie-cjdb/SKILL.md)、
[`cangjie-cjfmt`](skills/cangjie-cjfmt/SKILL.md)、
[`cangjie-cjlint`](skills/cangjie-cjlint/SKILL.md)。

## 安装与更新

完整安装步骤见 [INSTALL.md](INSTALL.md)。通用 AI Agents 只需将十个完整 Skill 目录放入对应的 Skill 父目录。

使用安装器或 Python 辅助脚本需要 Python 3.9+；复制技能目录和查询文档目录不需要仓颉 SDK。Windows 可将 `python3` 换成 `python`。

以 Claude Code 为例：

```bash
git clone https://github.com/wchiway/cangjie-skills.git
cd cangjie-skills
python3 -B scripts/install_skill.py --assistant claude
```

Codex / Cursor 分别使用 `--assistant codex` / `--assistant cursor`。

已有安装可直接更新，无需先删除旧目录：

```bash
python3 -B scripts/install_skill.py --assistant claude --update
```

## 使用

Claude Code 使用 `/cangjie`，Codex 使用 `$cangjie`。例如：

```text
使用 cangjie，先核对项目 SDK 版本，再帮我排查这个 Option 类型错误。
```

也可独立使用文档查询入口。以下命令在本仓库根目录检索随包目录，不访问网络：

```bash
python3 -B skills/cangjie/scripts/cloud_docs.py search Option --lang all --json
```

实际编译、调试和库 API 使用应按项目 SDK 版本与平台核对对应资料。

## 文档

- [安装、更新与宿主接入](INSTALL.md)
- [官方文档来源与版本选择](skills/cangjie/references/docs-map.md)
- [标准库与扩展库 API 导航](skills/cangjie/references/api-navigation.md)
- [SDK 验证范围](skills/cangjie/references/sdk-validation.md)
- [宿主加载与安装验收](docs/host-validation.md)

## 来源与许可

语言规则与文档整理基于 [Cangjie/cangjie_docs](https://gitcode.com/Cangjie/cangjie_docs)，原文档版权归 Huawei Technologies Co., Ltd.（2025）。这是独立社区项目，不是仓颉官方产品。

文档、技能与仓颉示例采用 **CC BY 4.0**；原创 Python 辅助脚本与测试采用 **MIT**。完整条款见 [LICENSE](LICENSE)，上游署名与修改说明见 [NOTICE](skills/cangjie/NOTICE.md)。
