# cjdb 调试准备、断点与仓颉线程

## 版本与证据

- 实际验证：2026-12-02，Linux x86_64（WSL2），CJNative SDK 1.0.5；`cjdb -v` 显示 LLDB 15.0.4 / cangjie 1.0.5，`cjc -v` 显示 1.0.5、目标 `x86_64-unknown-linux-gnu`。已在独立临时目录对自写最小程序完成带调试信息编译、源码断点、运行、变量、栈、步入/步过/返回及退出，详情见下文的有界批处理验证。
- 用户提供的 [1.0.5 cjdb 官网入口](https://cangjie-lang.cn/docs?url=%2F1.0.5%2Ftools%2Fsource_zh_cn%2Fcmd-tools%2Fcjdb_manual.html) 网页抽取只返回导航外壳；已核对 [1.0.5 直达正文](https://docs.cangjie-lang.cn/docs/1.0.5/tools/source_zh_cn/cmd-tools/cjdb_manual.html)。下面基本命令依据该正文。
- 补充核对 `cangjie_docs` 固定提交 `169f052c0517299bdab66723eab870552883b0e9` 的 `docs/tools/source_zh_cn/cmd-tools/cjdb_manual.md`，尤其仓颉线程/launch 章节。快照已增加旧版没有的线程控制功能，不代表 1.0.5 SDK。
- Context7 请求 1.0.5 实际返回 1.0.0 页面，不能将其冒充目标版本。CLI 在线核验先 Context7，版本未收录时读上述官方原文，并检查安装版本的 help。
- 共享规则见 [工具链](../../cangjie/references/toolchain.md)、[文档导航](../../cangjie/references/docs-map.md) 与 [工具流程验收](../../cangjie/references/tool-validation.md)。

## 使用方式和权限

cjdb 是基于 LLDB 的交互调试器，SDK 通常包含在 `tools/bin`，Windows 用 `cjdb.exe`。尽可能保持编译器、runtime、cjdb 和被调程序同一工具链版本；不要自动用系统 LLDB 替换。

下文交互流程提供给用户在真实终端执行，不在 Bash 中启动无退出条件的交互会话。任务已明确授权运行受审查程序时，也可以采用下文有超时、禁用初始化文件、带退出命令的批处理。加载二进制、运行、attach、断点控制、表达式执行都有不同副作用；执行仍须属于任务授权范围，不因技能加载而获得权限。先核对源码与产物对应关系、输入参数、工作目录和环境。

缺少工具时交给 doctor 报告；不要自动安装 SDK、提权、修改安全配置或调用未知调试扩展脚本。

## 生成调试产物

在构建任务已获授权时，选择项目原有构建方式：

```bash
# 单文件
cjc -g -O0 test.cj -o test

# cjpm 项目（不是同时运行两种编译方式）
cjpm build -g
```

0.53.13 编译选项及固定快照要求 `-g` 配合 `-O0`；1.0.5 cjdb 手册明确要求 debug 产物。检查项目额外优化参数是否冲突、是否剥离符号、源码路径是否仍可定位。`target/debug/bin/main` 只是常见默认路径，Windows/自定义产物和 workspace 应以真实构建输出为准。

## 用户终端最小流程

```bash
cjdb ./test
```

进入 cjdb 后，以下每条是调试器命令，不是 shell 命令；行号、函数和变量必须替换为真实程序中存在的对象。

```text
help
breakpoint set --file test.cj --line 4
r
locals
print a
n
s
finish
c
```

- `cjdb ./test` 启动并加载程序，但还未开始运行；也可以先 `cjdb`，再用 `file ./test` 加载。
- `r` 开始运行（1.0.5 官方调试示例）；运行前先设断点，确认其解析位置。函数断点可能匹配多个位置，不能把“已添加断点”当作一定能命中。
- `n/next` 对应 `thread step-over`，执行当前调用到下一行；`s/step` 对应 `thread step-in`，进入有调试信息的函数；`finish` 执行至返回调用者；`c` 继续至下一停点。
- 这些命令会执行程序；可能写文件、联网或继续其他线程，不是纯观察。
- 停止/退出会话的具体命令及是否终止或分离目标，先在该版本会话中查 `help quit`、`help process`；不猜退出后被调进程的生命周期。

如果程序在进入用户断点前失败，保留退出码、stop reason 和真实线程/栈信息；不要连续发送 continue 忽略崩溃。不在自动化环境启动没有退出条件的交互会话。

## 1.0.5 有界批处理实测

此流程用于已获授权的最小验证，不包含 attach、远程端口或环境权限修改。先以 `cjdb -h` 确认安装版本支持 `--batch`、`--no-lldbinit` 和 `-s/--source`；本次 1.0.5 帮助确认：`--batch` 执行命令后退出，`--no-lldbinit` 禁止自动加载 `.lldbinit`，`-s` 在加载目标后读取调试器命令文件。另以批处理查询过 `help quit`、`help process launch`、`help frame variable`、`help thread backtrace`，返回 0。

在独立新临时目录保存下列十行为 `debug.cj`，行号必须保持一致：

```cangjie
func addOne(value: Int64): Int64 {
    let result = value + 1
    return result
}

main() {
    let number = 41
    let answer = addOne(number)
    println(answer)
}
```

将以下内容保存为 `debug.commands`；其中每行都是 cjdb 命令：

```text
breakpoint set --file debug.cj --line 8
run
locals
print number
step
thread backtrace
next
locals
finish
next
print answer
continue
quit
```

从该临时目录运行；`timeout` 是本次 Linux 验证所用的外部超时，不是调试器选项：

```bash
timeout 45s cjc -g -O0 debug.cj -o debug
timeout 35s cjdb --batch --no-lldbinit ./debug -s debug.commands
```

编译器和调试器进程均返回 `0`。真实停点与结果如下：

| 步骤 | 实际观察 |
| --- | --- |
| 设置断点、`run` | 断点解析到 `debug.cj:8`，以 `stop reason = breakpoint 1.1` 停止 |
| `print number` | `(Int64) ... = 41` |
| `step` | 进入 `addOne(value=41)`，停在第 2 行 |
| `thread backtrace` | 栈含 `addOne`、`main` 及 runtime 入口 |
| `next`、`locals` | 第 3 行，`value = 41`、`result = 42` |
| `finish`、`next` | 返回调用处，再完成赋值，停在第 9 行 |
| `print answer` | `(Int64) ... = 42` |
| `continue`、`quit` | 程序打印 `42`，目标以状态 0 退出，调试器随后退出 |

第 8 行的赋值执行前，`locals` 可能把尚未初始化的 `answer` 显示为任意整数；`finish` 回到该赋值行时也不能立刻读取它。这里通过再执行 `next` 确认赋值完成，不能把此前的显示当成程序计算错误。

本次系统 C 库出现 `Unable to initialize decompressor ... zlib is not available` 调试节警告，但未阻止上述仓颉停点、变量和单步。仅验证了该 Linux 环境的最小单线程程序；未覆盖其他平台、仓颉线程命令、条件断点、观察点、复杂表达式、attach 或远程调试。如果目标环境报 ptrace/启动权限错误，应保留真实诊断和未完成步骤，不提权、不改安全配置，也不把“断点已解析”称为“已经命中”。

## 断点与变量

| 1.0.5 命令 | 用途 | 说明 |
| --- | --- | --- |
| `breakpoint set --file test.cj --line 4` | 源码断点 | 多文件时明确文件名 |
| `breakpoint set --name test` | 函数断点 | 函数名与符号匹配范围按实际输出核对 |
| `breakpoint set --file test.cj --line 4 --condition a==12` | 条件断点 | 条件必须在该停点可求值；有空格时按帮助核对引用 |
| `locals` | 当前栈帧局部变量 | 只可靠查看已初始化、当前生命周期内变量 |
| `globals` | 全局变量 | 1.0.5 不支持通过包名前缀打印单个全局变量 |
| `print a` / `p a` | 查看变量 | 输出 `<unavailable>` 不等于程序中的 null |
| `expression -- a + b` / `expr a + b` | 表达式求值 | 支持范围与平台限制见下文 |
| `watchpoint set variable -w write a` | 写观察点 | 1.0.5 只支持基础类型，类型可为 read/write/read_write |

查看断点列表、删除/禁用和普通栈帧的原生 LLDB 功能，先用 `help breakpoint`、`help frame`、`help thread` 查目标版本支持，不猜 GDB 命令或批处理参数。必要时只给待核实命令，不把它标为已验证。

优先读取变量，慎用表达式或 `set` 修改：函数调用、赋值及其他副作用会改变现场。1.0.5 `set` 的支持类型有限（包括特定数值类型；Bool/Rune 的示例用数值），不要直接推荐任意类型赋值。

## 仓颉线程与栈

**1.0.5 官方手册**支持列出仓颉线程及指定线程回溯，明确暂不支持切换：

```text
cjthread list
cjthread backtrace 1
```

`1` 必须来自当前 `cjthread list` 的仓颉线程 ID，不是某行 OS `thread #1` 或进程 PID。读取线程状态（running/pending 等）、函数、源码位置，结合阻塞 I/O、锁或 Future 等代码判断；单次栈不能证明死锁，需要关联等待条件。

**固定快照的新能力**，仅在安装版本 help 确认支持后使用：

```text
help cjthread
cjthread info 2
cjthread select 2
cjthread backtrace
```

该快照 `backtrace` 示例查看当前线程，且有 `cjthread s/n/si/ni/finish` 控制说明，不能把旧版带 ID 的回溯与新版切换语义混拼。快照正文列出 `ni`，示例却出现 `sn`，存在差异；不把 `sn` 作为可依赖命令，先以安装版本 `help cjthread` 为准。

切换和线程控制改变调试现场及调度，调试可能改变并发错误出现概率；先保存观察，不通过改线程数或禁用同步“修复”问题。

## attach 与跨平台边界

1.0.5 文档提供对运行进程 `attach PID` 的方式。只有明确授权的目标进程才可附加；先确认 PID、所有权、程序和预期暂停影响，不能 attach 任意服务。

远程调试涉及设备部署、端口监听/转发、网络暴露、代码签名和权限，不纳入默认本地流程。固定快照含 Android/iOS 章节，不代表 1.0.5 或任意宿主支持；先读取匹配版本平台章节，确认监听仅在任务授权的地址与范围内。

- 1.0.5 的 macOS FAQ 说明表达式计算暂不支持，Windows 对 Float16/异常求值等有限制；不要跨平台承诺任意表达式可用。
- 1.0.5 表达式不支持的类别包括命名参数函数调用、互操作、扩展、属性、别名、插值字符串等，最小变量显示也需核对平台。
- 高版本系统编译的 C 调试信息可能与 cjdb 不兼容。C FFI 没有行号不自动意味着 `.cj` 未带调试信息。
- 单步无法进入 catch 时，可在 catch 内设置源码断点；不要修改业务异常处理以配合调试器。
- 官方 FAQ 中放宽容器 seccomp/AppArmor、删除 debugserver、修改源码泛型参数名等是环境/版本特定建议，不自动执行，不作为默认修复。先收集错误并检查版本及权限边界。
- 信号处理设置会改变异常现场，本次不默认屏蔽信号。需要捕获或透传特定信号时先查 `help process handle` 和匹配版本文档。

## 获取章节与汇报

`<tool-skill-dir>` 为本技能根，按篇读取：

```bash
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py info docs/tools/source_zh_cn/cmd-tools/cjdb_manual.md
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py read docs/tools/source_zh_cn/cmd-tools/cjdb_manual.md --heading '设置源码断点'
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py read docs/tools/source_zh_cn/cmd-tools/cjdb_manual.md --heading '仓颉线程'
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py --ref '<项目对应的文档提交或分支>' read docs/tools/source_zh_cn/cmd-tools/cjdb_manual.md --heading 'launch 方式'
```

报告真实工具/目标版本、符号、程序路径、停点、线程 ID、关键栈与变量、已经执行和未执行的步骤。仅文档核对时明确“未启动调试验证”；日志/变量可含私有数据，不未经用户许可上传到外部服务。
