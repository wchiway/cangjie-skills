# cjfmt 安全格式化与配置

## 版本与证据

- 实际验证：2026-12-02，Linux x86_64（WSL2），CJNative SDK 1.0.5；`cjfmt -v` 显示 1.0.5，`cjfmt -h` 确认下文参数。独立临时目录中已验证默认输出、显式两空格配置、`-l 3:5` 行范围和源文件保留，三个格式化命令均返回 0；可复现样例见下文。

- 用户提供的 [1.0.5 cjfmt 官网入口](https://cangjie-lang.cn/docs?url=%2F1.0.5%2Ftools%2Fsource_zh_cn%2Fcmd-tools%2Fcjfmt_manual.html) 本次抽取只获得导航外壳；已核对 [1.0.5 直达正文](https://docs.cangjie-lang.cn/docs/1.0.5/tools/source_zh_cn/cmd-tools/cjfmt_manual.html)。
- 补充通过共用脚本读取并校验 `cangjie_docs` 固定提交 `169f052c0517299bdab66723eab870552883b0e9` 中 `docs/tools/source_zh_cn/cmd-tools/cjfmt_manual.md` 的使用/配置章节。快照不是 SDK 版本声明。
- CLI 在线补查先 Context7；未收录目标版本或未返回格式化原文时，使用官方版本页面。实际执行前以 `cjfmt -v`、`cjfmt -h` 核对安装版本，不猜新选项。
- 共用 [工具链](../../cangjie/references/toolchain.md)、[文档导航](../../cangjie/references/docs-map.md) 和 [工具流程验收](../../cangjie/references/tool-validation.md)。

## 默认流程：先输出，再比较

先读 Git 状态、相关 `.cj`、已有配置和输出目标；默认只格式化任务相关文件。输出路径也可能覆盖已有文件，使用任务允许的新位置，不使用固定全局临时文件名。

```bash
cjfmt -v
cjfmt -h

# ./format-preview/ 及其输出文件须是已检查的任务输出位置
cjfmt -f src/example.cj -o ./format-preview/example.cj -c ./cangjie-format.toml

# 预览某个单文件的行片段
cjfmt -f src/example.cj -o ./format-preview/example.cj -c ./cangjie-format.toml -l 10:25
```

命令中的文件与行范围须替换为真实项目对象，不同时执行全部示例。没有项目配置时不要伪造配置存在；根据任务选择不带 `-c` 的命令并注明采用何种默认配置。

将输出与原文比较、审查实际 diff，再决定是否按任务授权覆盖。不要声称工具存在 `--check`、`--dry-run` 或“只打印差异”选项；本次官方证据只确认下表。CI 的格式检查应格式化到独立输出后比较，而不是发明检查开关。

## 已核对参数

| 1.0.5 参数 | 用途 | 注意 |
| --- | --- | --- |
| `-h` | 查看帮助 | 只读查询 |
| `-v` | 查看版本 | 不假定与 cjc 版本一致 |
| `-f FILE` | 格式化一个源文件 | 不带 `-o` 覆盖原文件 |
| `-d DIR` | 格式化源码目录 | 不带 `-o` 改目录内源码，先核对范围 |
| `-o PATH` | 指定输出 | 单文件时是文件名，目录时是目录 |
| `-c FILE` | 指定配置文件 | 不是配置目录；失败可能回退默认配置 |
| `-l START:END` | 只处理所选文件行范围 | 从 1 开始，仅 `-f` 有效，不支持目录片段 |

只在已明确授权修改源文件时选择：

```bash
cjfmt -f src/example.cj -c ./cangjie-format.toml
```

目录任务应优先输出到源码树外、非输入子目录的新位置，避免无关重排与重复处理：

```bash
cjfmt -d src -o ./format-preview-tree -c ./cangjie-format.toml
```

1.0.5 文档说明目录输出可创建不存在的目录结构，也可指向现有目录。已有目录不能当作安全临时位置，写入前仍检查。Windows/Linux 路径限制不同，支持相对/绝对路径不代表路径长度无限。

## 配置键与回退

沿用项目配置；确需新建时，以下是 1.0.5 已核对的键与默认值，不是强制用户项目采用的风格：

```toml
indentWidth = 4
linelimitLength = 120
lineBreakType = "LF"
allowMultiLineMethodChain = false
multipleLineMethodChainLevel = 5
multipleLineMethodChainOverLineLength = true
```

- `indentWidth` 的已核对范围为 0–8；`linelimitLength` 为 1–120，注意原文注释误写了范围变量名，但配置键应保持上述拼写，不能自行“修正”为 `lineLimitLength`。
- `lineBreakType` 为 `LF` 或 `CRLF`，遵守仓库既有换行风格；不能以平台为由让所有文件换行发生变化。
- 方法链级别范围为 2–10，相关三个键应一起核对使用，不能只凭长行就猜拆分规则。
- 1.0.5 自定义配置读取失败时会尝试 `$CANGJIE_HOME/tools/config/cangjie-format.toml`，再失败则用内置配置；某键读取失败可能单独回退该键。
- 因而“命令成功”并不证明所选配置生效。先检查配置文件存在、可读和内容正确，再比较可观察的缩进/换行效果；配置缺失不是允许静默换风格的理由。
- SDK 配置属于共享环境，默认不修改；需要项目定制时用项目内配置并显式 `-c`。

## 限制与验证

1.0.5 手册说明语法错误代码与元编程格式化暂不支持。先修复对应语法问题，宏代码按目标版本能力处理；不要把跳过的文件称为已格式化，也不要为了格式化删除宏。

工具可能调整空白、注释对齐或修饰符顺序，但格式化不等于语义验证。保留版权、注释、敏感信息屏蔽规则与代码意图；审查输出是否意外移除内容。大范围规则调整是独立任务，不与小修复混合。

实际运行后验证退出码、预期输出确实存在、原文件是否按计划保持或改变，以及最终 `git diff` 的范围。根据变更性质运行必要构建/测试，不能用格式化成功证明程序可编译。工具缺失交给 doctor，不自动安装。

## 1.0.5 最小流程实测

以下是在独立新临时目录运行的小样例，不是对业务仓库执行格式化。将下列八行保存为 `input.cj`，保留未格式化空白：

```cangjie
main() {
let first=1
if(first>0){
println(first)
}
let second=2
println(second)
}
```

将上文完整六键配置另存为 `two.toml`，仅把 `indentWidth` 改为 `2`。在该临时目录运行，输出文件均使用新位置；`timeout` 是本次 Linux 验证的外部时间限制，不是 cjfmt 参数：

```bash
cp input.cj input.cj.before
timeout 15s cjfmt -f input.cj -o default.cj
timeout 15s cjfmt -f input.cj -o two.cj -c two.toml
timeout 15s cjfmt -f input.cj -o range.cj -c two.toml -l 3:5
cmp input.cj input.cj.before
```

实测三个格式化进程均返回 `0`，原文件逐字节不变。默认 SDK 配置生成四空格缩进；显式配置生成两空格缩进。`range.cj` 只改第 3–5 行，得到以下完整输出，范围外仍保留原空白：

```cangjie
main() {
let first=1
  if (first > 0) {
    println(first)
  }
let second=2
println(second)
}
```

该样例确认了输出文件、缩进配置和行范围行为；未实测目录递归、原地覆盖、配置失败回退、CRLF、方法链、宏或语法错误输入。不能把单文件样例扩展为这些边界已通过。

## 按篇取证

`<tool-skill-dir>` 为本技能根，共用脚本位于相邻技能：

```bash
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py read docs/tools/source_zh_cn/cmd-tools/cjfmt_manual.md --heading '使用说明'
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py read docs/tools/source_zh_cn/cmd-tools/cjfmt_manual.md --heading '格式化配置文件'
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py --ref '<项目对应的文档提交或分支>' read docs/tools/source_zh_cn/cmd-tools/cjfmt_manual.md --heading '注意事项'
```

不下载全库；全局参数在子命令前。无有效缓存/网络时说明目标版本证据缺失，不擅自换版本。

## 结果说明

报告版本、文件/目录/行范围、实际配置、输出位置、退出码和最终 diff；说明是否覆盖原文件及未处理文件。仅给出配方时明确“未执行 cjfmt”；不宣称文档示例已在用户平台验证。
