# cjlint 扫描、规则、依赖与报告

## 版本与证据

- 实际验证：2026-12-02，Linux x86_64（WSL2），CJNative SDK 1.0.5，`cjlint -v` 显示 1.0.5。独立临时目录已验证 JSON/CSV 报告、`-e` 分隔行为、有告警、语法错误和空目录的退出码；实测细节及未覆盖边界见下文。`-h` 的冒号分隔说明与实现不符，空格分隔才在本样例生效。

- 用户提供的 [1.0.5 cjlint 官网入口](https://cangjie-lang.cn/docs?url=%2F1.0.5%2Ftools%2Fsource_zh_cn%2Fcmd-tools%2Fcjlint_manual.html) 网页抽取只得到导航外壳；已核对 [1.0.5 直达正文](https://docs.cangjie-lang.cn/docs/1.0.5/tools/source_zh_cn/cmd-tools/cjlint_manual.html)。
- 补充读取并校验 `cangjie_docs` 固定提交 `169f052c0517299bdab66723eab870552883b0e9` 的 `docs/tools/source_zh_cn/cmd-tools/cjlint_manual.md` 使用/规则章节；固定快照不是 1.0.5 SDK。
- Context7 请求 1.0.5 实际返回 1.0.0 文档，只用来辅助定位，不冒充目标版本。版本冲突和 help/正文差异必须说明，具体执行以安装版本核验为准。
- 共享 [工具链](../../cangjie/references/toolchain.md)、[文档导航](../../cangjie/references/docs-map.md) 与 [工具流程验收](../../cangjie/references/tool-validation.md)。

## 先确认扫描范围

```bash
cjlint -v
cjlint -h

# 输入是源码目录，输出位置须属于任务且先检查
cjlint -f ./src -r json -o ./lint-output/report
cjlint -f ./src -r csv -o ./lint-output/report
```

按任务选择一种报告，不自动执行全部命令。`-f` 后是 `.cj` 所在目录；1.0.5 正文明确不支持单个源码文件独立检查，建议单包路径，不能写成 `-f src/example.cj`。扫描多包/模块的支持范围随版本及中英文表述变化，应核对项目结构与安装版本。

- `-r` 只确认 `json/csv`，默认 JSON；无 `-o` 时，即使指定 `-r` 也不生成报告。
- 建议显式使用 `-o ./lint-output/report.json` 或 `report.csv`，本次两种文件名均按原样生成。无后缀的 `-o ./report` 实测生成 `report.json`，但名称以 `json`/`csv` 结尾却没有点号时（如 `warn-json`、`reportcsv`）可能直接使用原名；不要凭格式参数推断实际路径。
- 检查新目录是否能创建、是否会覆盖旧报告；旧报告存在不说明本次成功。记录此次退出码、扫描日志与产物。
- 没有官方证据支持 HTML/SARIF 或单文件模式，不猜选项。静态检查不能代替 `cjc` 编译、`cjpm test` 或完整安全审计。

## 参数、配置与依赖

| 已核对参数 | 含义 | 关键限制 |
| --- | --- | --- |
| `-f DIR` | 检查源码目录 | 不接受独立 `.cj` 输入；按版本核对包粒度 |
| `-o PATH` | 报告输出位置 | 写入前检查目标 |
| `-r json/csv` | 报告格式 | 配合 `-o` |
| `-c DIR` | `config` 所在父目录 | 不是直接指定某个 JSON 配置文件 |
| `-m DIR` | `modules` 所在父目录 | 不等同于 `--import-path` |
| `--import-path DIR` | 额外 `.cjo` 搜索路径 | 需要有效匹配版本/目标的接口产物 |
| `-e ...` | 文件/目录/配置排除 | 本次 1.0.5 实测空格分隔生效；冒号分隔未排除目标文件 |

假设任务选择的目录结构确实是 `./tools/cjlint/config` 与 `./tools/cjlint/modules`，父目录用法为：

```bash
cjlint -f ./src -c ./tools/cjlint -m ./tools/cjlint -r json -o ./lint-output/report

# 假设依赖接口在这些有效路径；不是安装或构建依赖的命令
cjlint -f ./src --import-path "./target/release ./dependency-interfaces" -r json -o ./lint-output/report
```

1.0.5 文档默认查工具目录下的 `config/modules`；固定快照改为 `$CANGJIE_HOME/tools/config` 与 `$CANGJIE_HOME/modules`。不要给所有版本固定同一个默认目录。先检查 SDK 实际布局和 help，必要时显式传合法父目录。

源代码分析可能需要依赖 `.cjo` 及宏包，缺失路径/不兼容产物会导致分析失败。不能把找不到 import 的失败、扫描 0 文件或早期中止当作“0 告警”。处理宏输入按执行授权审查，不能仅因这是 lint 就认定绝无代码执行。

## 规则列表和局部屏蔽

优先解释并修复真实告警，屏蔽只能用于明确误报或有依据的例外；记录理由和范围。SDK 的全局规则配置不默认修改，若任务允许项目定制，可使用独立配置目录并显式 `-c`。

官方规则配置文件名为 `cjlint_rule_list.json`，键为 `RuleList`，例如以下**只检查三条规则**，不是可直接覆盖默认配置的清单：

```json
{
  "RuleList": ["G.FMT.01", "G.EXP.03", "G.OTH.01"]
}
```

规则名单随版本增加，默认启用/可选规则不同；不将这张小列表称为完整覆盖。`G.SYN.01` 是可选“语法禁用”策略，需要显式配置，不能当作仓颉语言本身禁止 let、class 或 spawn。

`exclude_lists.json` 可按规则和位置屏蔽；1.0.5 文档键名写作 `colum`（不是自行改成 `column`），`path` 是含 `.cj` 的模糊匹配，`line` 精确匹配。只有核对目标版本后才使用该 schema：

```json
{
  "G.OTH.01": [{"path": "src/example.cj", "line": "42", "colum": "2"}]
}
```

路径过短可能匹配多个文件，行号变化可能使例外失效；不以宽泛路径隐藏真实问题。

源码局部注释的官方形态：

```cangjie
// 单行：必须与告警所在源码行处于同一行；此处只展示注释写法
// cjlint-ignore !G.FUN.02 已审核的例外理由

// 多行起止形态
// cjlint-ignore -start !G.FUN.02 已审核的例外理由
// 需屏蔽的代码位于这里
// cjlint-ignore -end
```

单行示意注释若单独放在上一行并不会屏蔽下一行；需要将注释附在真实告警行。`cjlint-ignore`、`-start/-end` 和规则须在同一行，多规则间以空格分隔，描述与规则也用空格分隔。结束标记匹配上方最近的 start，避免无边界或嵌套歧义。

## 文件排除与版本冲突

1.0.5 的 help 将 `-e` 描述为冒号分隔，文件级屏蔽正文却要求用双引号包裹、空格分隔；固定快照 help 已改为空格。本次 1.0.5 Linux 实测支持正文的空格写法：对含 `a.cj`、`b.cj`、`keep.cj` 的目录，`-e "a.cj b.cj"` 只剩 `keep.cj` 的告警；`-e "a.cj:b.cj"` 仍报告三个文件。两个进程均返回 0，退出码不能证明排除生效。其他版本仍以目标 SDK 的最小试验核对：

```bash
cjlint -f src/ -e "generated/ test_only.cj" -r json -o ./lint-output/report
```

`-e` 的路径相对 `-f` 源码目录；支持正则不代表可以把所有 shell glob 无条件视为正则。不要根据文档 `*.cj` 示例猜严格正则语义，优先用明确路径并验证实际排除集合。

`.cfg` 文件每行可写一条相对该配置文件目录的排除规则；默认文件名 `cjlint_file_exclude.cfg` 位于 `-f` 目录下。1.0.5 说明通过 `-e` 指定了其他有效 `.cfg` 后不会再检查默认配置，不能误认二者必然叠加。

必须报告有效排除项和未扫描范围，不能通过排除生产代码把失败“变绿”。不修改用户现有排除列表，除非任务明确授权。

## 分析结果与修复顺序

1. 先确认扫描完成、依赖完整和实际文件范围；再解释规则告警，按真实位置读源码。
2. 对副作用、异常、并发、路径/日志等规则区分“潜在问题”与已经证实的行为，结合上下文验证，不能以规则名自动推断可利用漏洞。
3. JSON/CSV 的具体字段先观察目标 SDK 的真实报告；本次 JSON 顶层是数组，CSV 存在表头/数据列数不一致，详见下文。不要假定 `.issues` 或完整 severity 枚举，也不能用进程返回 0 判断无告警或语法有效。
4. 优先最小修复，检查 diff 和必要构建/测试；重复同范围 cjlint 验证相关告警消失且没有新问题。
5. 只在有理由时采用最窄屏蔽；检查原规则仍启用，避免让规则列表和路径排除意外缩小。

1.0.5 规格列出部分锁别名/宏场景未覆盖或需要特定路径，不能因为“无告警”宣布没有数据竞争、死锁、秘密泄露或宏问题。

## 1.0.5 最小流程实测

在独立新临时目录创建 `src/` 和 `reports/`。`src/a.cj` 内容如下；另存同包的 `src/b.cj`、`src/keep.cj`，分别把函数名改为 `Other_Name`、`Third_Name`，返回值改为 `2`、`3`，保留其余内容：

```cangjie
package lintcase
func Bad_Name(): Int64 {
    return 1
}
```

保持 SDK 默认规则配置，不传 `-c/-m`，从临时目录运行；`timeout` 是 Linux 外部时间限制：

```bash
timeout 30s cjlint -f src -r json -o reports/warnings.json
timeout 30s cjlint -f src -r csv -o reports/warnings.csv
timeout 30s cjlint -f src -e "a.cj b.cj" -r json -o reports/exclude-space.json
timeout 30s cjlint -f src -e "a.cj:b.cj" -r json -o reports/exclude-colon.json
```

四次均返回 `0`；JSON/CSV 基线各有 3 条 `G.NAM.04` 函数命名建议；空格排除后 1 条，冒号排除后仍 3 条。实际 JSON 是顶层数组，单条记录形态如下（路径已换为示意路径）：

```json
[
  {
    "file": "/temporary-example/src/a.cj",
    "line": 2,
    "column": 1,
    "endLine": 4,
    "endColumn": 2,
    "analyzerName": "cangjieCodeCheck",
    "description": "G.NAM.04: Function name 'Bad_Name' recommend to use lower camel case",
    "defectLevel": "SUGGESTIONS",
    "defectType": "G_NAM_04_function_naming_information",
    "language": "cangjie"
  }
]
```

这里观察到的 `SUGGESTIONS` 只是本样例级别，不是完整枚举。CSV 表头是 `SourceFile,Line,Column,Description,DefectType,DefectLevel` 六列，数据却是八列：路径、起始行、起始列、结束行、结束列、描述、类型、级别。本样例每条数据的起止位置为 `2,1,4,2`；不能直接按六列表头把描述映射到第 4 列。自动化优先使用本次已核对的 JSON 数组，并在升级 SDK 后重新确认 schema。

另外分别扫描有效的 `main() { println(1) }`、语法错误的下列文件、空目录及不存在目录，结果为：

```cangjie
main() {
    let value =
}
```

| 输入 | cjlint 退出码 | 实际结果 |
| --- | --- | --- |
| 有效且本样例无告警的目录 | `0` | JSON 为 `[]` |
| 上述语法错误文件所在目录 | `0` | JSON 仍为 `[]`，标准输出/错误为空 |
| 空目录或不存在目录 | `255` | 输出 `There is no cangjie file or all cangjie files are excluded`，无报告 |

同一语法错误文件经 `cjc main.cj -o invalid` 返回 `1`，诊断为 `expected expression after '=', found '}'`。因此 `cjlint` 的 `0 + []` 在此版本不能替代编译成功；CI 还需独立确认构建有效、报告成功生成，并按项目政策解析真实告警。不要把本样例的语法错误退出码推广为所有错误都返回 0。

本次未覆盖自定义规则/依赖路径、宏、多包、`.cfg` 排除及注释屏蔽，也未据此验证完整规则的误报/漏报率。原始报告含绝对源码路径，作为日志共享前须按任务要求处理。

## 按篇取证和报告

`<tool-skill-dir>` 为本技能根，按需调用相邻脚本：

```bash
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py read docs/tools/source_zh_cn/cmd-tools/cjlint_manual.md --heading '使用说明'
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py read docs/tools/source_zh_cn/cmd-tools/cjlint_manual.md --heading '文件级告警屏蔽'
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py --ref '<项目对应的文档提交或分支>' read docs/tools/source_zh_cn/cmd-tools/cjlint_manual.md --heading '规格说明'
```

全局 `--ref` 放子命令前，不下载全库，不将默认快照当 SDK 版本。结果给出实际版本、扫描输入、配置/依赖路径、规则和排除范围、退出码、真实报告路径、告警摘要与未覆盖内容。工具缺失交给 doctor；未执行时明确“基于文档核对，未执行 cjlint”。报告可能包含私有源码和路径，不未经许可上传。
