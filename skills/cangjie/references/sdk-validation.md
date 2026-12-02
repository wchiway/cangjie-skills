# SDK 验证记录

最新实际验证日期：**2026-12-01**。编译器和项目管理工具均为 **1.0.5**，后端 **CJNative**，目标 **x86_64-unknown-linux-gnu**，编译诊断为英文。

此前 2026-10-09、2026-10-10 的验证覆盖 4 个代码块及相同 SDK / 平台。本次加入两个任务范例，并把编译反例从人工核对升级为自动检查已实测诊断；没有扩大 SDK 或平台支持范围。

## 范围与结果

- 主技能 `cangjie/references/` Markdown 中登记的全部 **6 个** `cangjie` 代码块：5 个可执行程序通过编译和精确输出检查；1 个单元测试示例通过 cjpm 执行。正例不允许编译警告。工具技能中的格式化、lint 与调试样例属于独立的[工具流程验收](tool-validation.md)，不计入这六个语言回归块。
- 新增 [集合与 Resource 范例](recipes.md)：词频统计使用显式键顺序、检查缺失键；Resource 验证正常退出、业务异常、异常捕获前已关闭及关闭后拒绝使用。均以完整程序运行，不访问网络或创建用户文件。
- `cjpm init`、release build/run、debug build、test `--no-run` 通过；仅编译结果不计为用例执行。
- Release、Debug、coverage 各执行 **13 个用例、29 个断言**：技能示例 1 个、语义回归 12 个；各模式零失败、零跳过。
- `--filter=SmokeTests.*` 执行 **1 个用例、1 个断言**，明确跳过 **12 个**，无失败。coverage 产生 `.gcda` 和 `.gcno` 原始数据，不据此声称特定覆盖率百分比。
- 6 个反例均返回编译失败，且与下表的预期诊断相符；27 条 SDK 命令全部符合各自预期。反例的非零退出是预期结果，不是正例通过。
- `results.json` 的代码块数量来自实际提取集合；负例数量来自通过检查的命令记录；每种测试模式的执行、跳过与断言数量来自 XML，而非把预期常量当作实际结果。

语义回归仍覆盖：命名参数、Option/as、数组及 repeat 对象共享、struct 值拷贝与 mut、HashMap 缺失键异常、引用状态闭包、默认溢出异常、协作取消、超时不取消、Mutex 与原子返回值、异常时 Resource 关闭、Range 与 Tuple。

## 编译反例的诊断契约

本机 1.0.5 编译器未输出稳定的数值错误码。脚本登记实际英文 `error:` 标题；类型错误另核对关键类型细节，不猜测错误码。

| 反例 | 预期诊断标题 |
| --- | --- |
| 位置参数默认值 | `expected ',' or ')', found '='` |
| let struct 调 mut | `cannot use mutable function on immutable value` |
| class mut 方法 | `unexpected modifier 'mut' on function declaration in class body` |
| 局部 var 闭包逃逸 | `lambda capturing mutable variables needs to be called directly` |
| 将 as 结果赋给 String | `mismatched types`；同时包含 `expected 'Struct-String', found 'Enum-Option<Struct-String>'` |
| 非穷尽 match | `non-exhaustive patterns` |

匹配必须满足：非零的正常退出码、一个已登记的错误标题、该诊断定位到本次编译的 `main.cj`、所需类型细节。仅在源码回显中出现预期文字、来自其他文件的错误、无关 `unexpected token` 或额外编译错误均不能使反例通过。ANSI 颜色与 CRLF 换行可归一化，不翻译或宽泛匹配诊断。

脚本先检查编译器版本、后端、目标和 cjpm 版本，未知组合立即明确失败；已知版本但诊断语言或文字不符也失败。新增兼容配置前需在该 SDK / 平台实际检查全部反例及正例，不能通过接受任意错误来兼容未知版本。

## 重新验证

先激活已安装的 SDK 环境，使 `cjc`、`cjpm` 及运行时动态库可用。Linux SDK 通常提供 `envsetup.sh`，按实际安装路径在当前 shell 中 source；不要把维护者路径写进用户配置。

```bash
python3 -B <skill-dir>/scripts/test_sdk.py
```

Windows 可使用 `python` 替代 `python3` 启动脚本；这不代表已核对 Windows SDK，当前诊断配置会明确拒绝未验证的平台。

脚本使用 Python 3.9+ 标准库，不联网、不克隆仓库、不安装 SDK，也不执行用户项目的构建脚本。它在新建的系统临时目录中提取技能代码块，创建独立 cjpm 项目，并复制 [语义测试](../scripts/sdk_semantics_test.cj)。每条命令有 120 秒超时。

输出目录包含源码、编译产物、逐命令日志、XML 报告和 `results.json`；结束时打印路径并保留，便于检查。可用 `--work-dir <新目录>` 指定位置，但拒绝复用已存在目录，避免覆写用户文件。原始日志不纳入技能包或 Git 提交。

命令超时或无法启动时也会记录失败项；超时日志保留可取得的部分 stdout/stderr。未知 SDK、诊断不匹配或 XML 检查失败时，最终报告保持 `passed: false`。

无 SDK 时，可在仓库根目录运行离线逻辑测试：

```bash
python3 -B -m unittest tests.test_sdk_runner -v
```

本次该模块 **12 项通过**，覆盖示例登记、无关错误、真实诊断特征、错误位置、额外错误、Option 类型细节、未知 SDK、日志与 XML/报告计数；mock 测试不等同于执行仓颉代码。

如新增/修改技能代码块，更新 `test_sdk.py` 中的预期输出；脚本会拒绝未登记代码块。语义用例执行门禁仍要求各完整模式 13 项、筛选模式 1 执行 / 12 跳过；调整用例集时应同时审查门禁，不能只改摘要数字。

## 尚未验证

未对 `docs/` 全部示例做批量编译，也未实际构建宏包、C/Java/ObjC/ArkTS 互操作或 stdx 网络程序；未覆盖 Windows、macOS、OpenHarmony、交叉编译及 SDK 1.1。Resource 范例不覆盖申请失败、多资源关闭顺序或 close 本身抛异常。运行时参数、发布与 API/ABI 规则仍需按具体项目单独验证。
