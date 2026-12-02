# cjc 编译、链接与诊断

## 版本与官方证据

- 本机只读核验：2026-12-02，Linux x86_64，`cjc -v` 显示 1.0.5 / CJNative；`cjc -h` 确认下文主要选项、诊断值 `default/noColor/json` 与输出类型 `exe/staticlib/dylib`。本次只查版本/帮助，未编译或执行程序，不把参数存在当作所有示例运行通过。

- 用户提供的 [0.53.13 cjc 使用](https://docs.cangjie-lang.cn/docs/0.53.13/user_manual/source_zh_cn/Compile-And-Build/cjc_usage.html) 和 [0.53.13 编译选项](https://docs.cangjie-lang.cn/docs/0.53.13/user_manual/source_zh_cn/Appendix/compile_options.html) 已核对正文；它们不是 1.0.5 或其他 SDK 的参数保证。
- 补充证据为 `cangjie_docs` 固定提交 `169f052c0517299bdab66723eab870552883b0e9`，路径 `docs/dev-guide/source_zh_cn/compile_and_build/cjc_usage.md` 和 `docs/dev-guide/source_zh_cn/Appendix/compile_options.md`。快照并非已发布 SDK 版本。
- Context7 收录了仓颉站点，但本次请求 1.0.5 得到的是 1.0.0 页面；检索结果只能辅助定位，不能冒称 1.0.5 证据。实际 SDK 的版本/help、对应版本原文与最小编译验证共同确定适用性。
- 完整证据入口见 [文档导航](../../cangjie/references/docs-map.md)，共用规则见 [工具链](../../cangjie/references/toolchain.md)。

以下命令以项目根目录、已安装并可用的 SDK 为前提。路径是示例，应替换为用户项目的真实路径；按任务选用，不连续执行全部配方。

## 先确认输入和工具

```bash
cjc -v
cjc -h
```

`-v/--version` 只显示版本，`-h/--help` 只显示可用选项。`-V/--verbose` 是编译详细输出，不能混为版本查询。记录编译器、后端、宿主、目标平台与项目输出类型。已有 `cjpm.toml` 时通常让 `cjpm` 管理多包依赖和构建脚本。

单文件程序与同包多文件采用 `cjc [option] file...`；包目录用 `-p`。包输入中的源码必须属于同一包，包目录不等于任意源码树。不要用单个入口文件构建结果替代多包项目验证。

## 单文件和整包编译

```bash
# 单文件：只编译，不运行产物
cjc main.cj -o main

# 生成可供调试器使用的产物
cjc main.cj -g -O0 -o main_debug

# 整包静态库：log/ 中的源码应声明同一个 package
cjc -p log --output-type=staticlib -o liblog.a

# 假设 log 包的接口产物和库位于编译器可搜索的位置
cjc main.cj liblog.a -o main
```

0.53.13 官方选项说明及固定快照要求 `-g` 配合 `-O0`；不要在高优化产物上假定单步和变量显示正确。Windows 可执行文件通常用 `.exe`，命名及产物扩展按实际目标确认。

| 参数 | 已核对含义 | 注意 |
| --- | --- | --- |
| `--output-type=exe` | 可执行文件（默认） | 需要有效入口 |
| `--output-type=staticlib` | 静态库 | 常规产物为 `.a`，LTO 等模式另有规则 |
| `--output-type=dylib` | 动态库 | Linux `.so`、Windows `.dll`、macOS `.dylib` |
| `-p` / `--package` | 指定一个包目录 | 不是自动递归编译整个项目 |
| `--module-name NAME` | 指定模块名 | import 的模块前缀须与之匹配 |
| `-o PATH` / `--output PATH` | 指定最终输出路径 | 写入前检查，不能覆盖用户已有产物 |
| `--output-dir DIR` | 中间及最终产物目录 | 与 `-o` 同用时，0.53.13 要求 `-o` 是相对路径，最终为 `DIR/PATH` |

`cjpm.toml` 的 `executable/static/dynamic` 与上表的 `exe/staticlib/dylib` 是不同字段的值，不要互换。`.cjo` 是导入接口/AST 产物，不是可执行文件；保存库和匹配的接口产物，不能假定跨 SDK/平台兼容。

## 导入与链接分开排查

```bash
# 例：libs/myModule/log.cjo 是被导入包的接口，库也需单独参与链接
cjc main.cj --import-path ./libs -L ./libs/myModule -l myModule -o main

# C 库例：已存在且目标兼容的 libcProg.so / 其他平台对应库
cjc main.cj -L . -l cProg -o main
```

- `--import-path DIR`：用于查找导入模块的 `.cjo`，不是链接器库目录。0.53.13 中优先于 `CANGJIE_PATH`。
- `-L DIR` / `--library-path DIR`：链接器库搜索目录，0.53.13 中优先于 `LIBRARY_PATH`。
- `-l NAME` / `--library NAME`：库逻辑名，例如 `-l cProg` 搜索 `libcProg` 的平台产物，不写成 `-l libcProg.so`。
- 先确认符号和接口的可见性，再确认链接依赖闭包、架构和 ABI。`--import-path` 解决语义导入不等于已经链接库。
- 编译链接成功不等于启动成功；动态加载器仍要能找到 runtime 与第三方库。Linux 的 `LD_LIBRARY_PATH` 不能机械套到 Windows/macOS；若任务允许临时设置环境，只在单个进程范围设置。
- 仓颉动态模块涉及 `--dy-std`、`--dy-libs`。0.53.13 有联动规则，其他版本和中英文描述可能变化，按目标 SDK 手册/help 核对成套选项，不混拼版本，不全局改 runtime 路径。

## 诊断与中间产物

```bash
# 0.53.13 支持的无颜色和 JSON 诊断；先核对项目 SDK 的 help
cjc main.cj --diagnostic-format=noColor -o main
cjc main.cj --diagnostic-format=json -o main

# 展示实际编译、后端和链接命令（仍会编译）
cjc main.cj -V -o main

# 明确输出到任务指定、已检查的目录
cjc main.cj --save-temps ./compile-temps -o main
```

`--diagnostic-format` 的已核对值是 `default/noColor/json`，不是猜出的 `text`。抓取实际 stdout/stderr 与退出码；不假定诊断一定在哪个流，也不假定每个版本 JSON 的固定 schema。提取首个有效错误、文件位置、上下文与后续级联错误，不仅截取最后一行。

`--save-temps DIR` 可保留 `.bc`、`.o` 等中间文件；它不是干运行。不要把中间文件加入源码提交，也不未经许可上传诊断中的私有路径/代码。

## 测试入口与交叉编译

```bash
# 仅构建同包测试入口，不自动执行生成的测试程序
cjc -p src/example --test -o example_tests
```

`--test` 使用测试宏生成的入口，不能再要求手写测试 `main`；构建成功仅证明测试编译。需要实际运行测试时遵守执行授权，并报告实际通过/失败/跳过数。多包测试通常用 `cjpm test`。

交叉编译先检查对应 SDK、目标 runtime、ABI 与工具链是否已存在，再核对 `--target`、`--sysroot`、`--toolchain/-B` 的目标版本语义。0.53.13 列出的支持矩阵很窄，不能据此宣布现在支持所有宿主/目标组合。仅作为语法形态：

```text
cjc main.cj --target=<已核实的目标triple> --sysroot <已核实的工具链根目录> -o <产物>
```

这是需替换占位符的示意，不可原样执行。目标程序可能无法在宿主运行；“产物已生成”不等于“已在设备验证”。不自动安装交叉工具链、禁用反射、启用实验性 CPU/LTO/PGO 或修改内核。

## 按篇读取更多选项

`<tool-skill-dir>` 为本技能 `SKILL.md` 所在目录，共用脚本位于相邻 `cangjie` 目录。脚本只读取任务相关篇章：

```bash
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py search '编译选项' --area dev-guide
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py read docs/dev-guide/source_zh_cn/Appendix/compile_options.md --start 1 --end 100
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py --ref '<项目对应的文档提交或分支>' read docs/dev-guide/source_zh_cn/compile_and_build/cjc_usage.md
```

全局 `--ref` 在子命令前；基线目录元数据不代表请求版本已经审核。没有网络且没有有效缓存时说明证据缺失，不切换到其他版本冒充兼容。

## 结果与边界

回报实际版本、输入范围、产物类型/路径、命令、退出码和关键诊断；分清编译、链接、程序启动和测试执行。工具缺失交给 doctor，未执行写明原因。编译宏可以涉及代码执行，构建新目录也会写文件，均受现有任务与工具权限约束；本技能不授予额外执行许可。
