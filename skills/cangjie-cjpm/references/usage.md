# cjpm 依赖、构建、运行与测试

## 版本与证据

- 本机只读核验：2026-12-02，Linux x86_64，`cjpm -v` 显示 1.0.5；已读取 `build/run/test -h`，确认下文构建、透传参数、测试筛选、报告和跳过执行的主要选项。本次没有构建、运行、执行测试或更新依赖。

- 用户提供的 [0.53.13 / OpenHarmony cjpm 使用](https://docs.cangjie-lang.cn/docs/0.53.13/user_manual/source_zh_cn/Compile-And-Build/cjpm_usage_OHOS.html) 是旧版本及特定平台入口；不能据此推断全部 CJNative/多平台功能。
- 用户提供的 [1.0.5 cjpm 官网入口](https://cangjie-lang.cn/docs?url=%2F1.0.5%2Ftools%2Fsource_zh_cn%2Fcmd-tools%2Fcjpm_manual.html) 本次网页抽取仅得到导航外壳；已核对 [1.0.5 直达正文](https://docs.cangjie-lang.cn/docs/1.0.5/tools/source_zh_cn/cmd-tools/cjpm_manual.html)。下面常用子命令参数以该正文为基础。
- 依赖/构建脚本补充核对了 `cangjie_docs` 固定提交 `169f052c0517299bdab66723eab870552883b0e9` 的 `docs/tools/source_zh_cn/cmd-tools/cjpm_manual.md`；固定快照不是 1.0.5 SDK 版本声明。
- Context7 对 1.0.5 请求返回了 1.0.0 页面，不能把它冒称 1.0.5。执行前以实际 SDK help 和对应版本手册核验。共享 [工具链](../../cangjie/references/toolchain.md)、[文档导航](../../cangjie/references/docs-map.md)。

## 前置检查与副作用

```bash
cjc -v
cjpm -v
cjpm -h
cjpm build -h
cjpm test -h
```

读取 `cjpm.toml`、`cjpm.lock`、`build.cj`、依赖和工作空间配置，确定项目根、SDK、后端、架构、目标与产物目录。`cjc-version` 是最低兼容版本，不是安装版本或精确锁定。不要覆盖已有配置、依赖或并发改动。

`check/tree/update/build` 可能执行 `build.cj`，并可能联网、缓存依赖或写锁文件。`run/test/bench` 还执行用户代码；`clean` 删除产物。执行前按任务授权审查构建脚本和依赖，不把“查询依赖”理解为必然只读。

1.0.5 支持 `--skip-script`，可在已授权且目标版本支持时明确选择跳过脚本；这不是沙箱，也不使下载、宏展开或程序执行变成无副作用。跳过必要生成步骤会改变构建结果，应在报告中注明。

## 新项目和配置形态

仅对用户指定的新目录初始化；先查看目标，已有项目不要重新 init“修复”。

```bash
cjpm init --name demo --path project
cjpm init --type=static --name demo_lib --path library_project
```

下面是**1.0.5 项目配置形态示例**，不是让已有项目替换其版本信息：

```toml
[package]
cjc-version = "1.0.5"
name = "demo"
version = "0.1.0"
output-type = "executable"

[dependencies]
helper = { path = "./helper" }
```

本地依赖路径必须指向有效模块，键名/包名前缀与模块一致。`output-type` 是 `executable/static/dynamic`，不是 cjc 的 `exe/staticlib/dylib`。`src-dir`、`target-dir` 与 workspace 可改变默认目录。

- `[package]` 与 `[workspace]` 不能同时作为顶层项目模式使用。
- `workspace.members` 为成员模块路径；`build-members`、`test-members` 限制构建和测试集合，应读取项目原值后选成员，不默认测试全部。
- `[dependencies]` 为源码依赖；`[test-dependencies]` 为测试额外依赖；`[script-dependencies]` 专供构建脚本。脚本不会自动继承源码/测试依赖。
- Git 依赖先核对目标版本支持的 `git/branch/tag/commitId` 字段及锁文件规则。固定快照建议最多选择一种引用字段；不要猜 `rev` 或搬用 Cargo/npm 语法。
- 中心仓依赖、组织、二进制依赖、FFI 和 target 字段查目标手册相应节；不在缺少来源和许可时新加远程依赖。

## 检查和维护依赖

```bash
cjpm check
cjpm tree --depth 2 -p demo
cjpm tree --invert demo.helper --verbose

# 仅在任务明确需要刷新依赖/锁文件时使用
cjpm update
```

`check` 检查依赖和包编译顺序，不是源码静态检查器。`tree` 用于依赖树/反向依赖；包名必须是实际项目包名。循环依赖按报错链逐包定位 import，移除冗余依赖或拆分公共包，不以删除锁文件、忽略错误来掩盖。

`update` 将配置更新到 `cjpm.lock`，可能改变 Git 依赖的解析提交。先检查锁文件 diff 和网络来源；不要为了构建通过自动升级。构建可以创建锁文件，是否提交遵守用户项目规则。

## 构建与产物

```bash
cjpm build
cjpm build -V
cjpm build -i -j 4
cjpm build -g

# 工作空间：member 替换为已确认的成员模块
cjpm build -m member
```

| 1.0.5 参数 | 用途 | 限制 |
| --- | --- | --- |
| `-V/--verbose` | 打印编译日志和实际 cjc 命令 | 仍执行构建 |
| `-i/--incremental` | 包级增量编译 | 导入二进制库变更需重新全量构建；不等于函数级增量 |
| `-j N` | 编译并发上限 | 与测试执行的 `--parallel` 不同 |
| `-g` | debug 产物 | 与优化/调试符号配置一致 |
| `-m/--member NAME` | 指定 workspace 成员 | 不是任意源码路径 |
| `--target TRIPLE` | 交叉编译目标 | 先核对 SDK、平台配置和工具链 |
| `--target-dir DIR` | 指定产物目录 | 写入前确认安全范围 |
| `-o/--output NAME` | 指定可执行产物名 | 默认 main / Windows main.exe，配置可能覆盖 |
| `-l/--lint` | 构建时调用 cjlint | 不能替代实际编译/测试 |

默认 release 可执行目录 `target/release/bin`，debug 为 `target/debug/bin`；实际输出以项目配置和日志为准。普通 build 忽略测试专用源码，build 成功不能说明 `_test.cj` 可编译或测试已通过。

## 运行参数

仅在用户授权运行项目程序时选择：

```bash
cjpm run
cjpm run -g
cjpm run --run-args="a b c"
cjpm run --build-args="-j 4" --run-args="a b c"
```

1.0.5 的 `--run-args` 透传程序参数，`--build-args` 控制构建参数，`--name NAME` 选择产物；不猜其他工具常见的裸 `--` 分隔语义。`run` 默认构建，`--skip-build` 仅运行已有产物，必须核对产物是否对应当前源码/目标。交叉编译成功的产物不一定可在宿主运行。

## 编译和执行测试要分开

```bash
cjpm test
cjpm test src/example
cjpm test src/example src/other
cjpm test --filter='SmokeTests.*'
cjpm test --no-run
cjpm test --dry-run
cjpm test src/example --report-path=reports --report-format=xml
```

- 路径参数指定单包，可多个；不指定时默认当前模块，不自动执行所有依赖模块的测试。workspace 使用 `-m member`；1.0.5 的 `--module` 可显式选择当前/依赖模块，先查 help。
- `--filter` 用 `测试类.测试用例` 模式，给通配符加引号防 shell 展开；复杂包含/排除规则按目标手册核对，不凭名称推断执行范围。
- `--no-run` 仅编译测试；`--dry-run` 仅打印用例、不执行；`--skip-build` 仅运行已有测试产物。三者不能报告为本次测试通过。
- `-j N` 是编译并发，`--parallel` 是测试执行并行策略；测试有共享外部资源时不要无依据开启并行。
- 1.0.5 报告参数为 `--report-path` 和 `--report-format=xml`；不要猜 JSON/HTML 格式。核对报告确实生成，再统计实际执行、通过、失败、错误和 skipped。
- 1.0.5 的筛选 XML 可能仍列出未选中的 skipped，用例总条目数不等于执行数；空筛选必须报告执行 0 个。
- 测试入口由框架生成，不手写多余 main；`--coverage` 的测试不会把生产 main 当入口运行，main 显示未覆盖不是自动证明业务逻辑未测试。
- `cjpm bench` 执行性能用例，不是普通测试或不执行模式；其报告格式、mock 限制单独查同版本 bench 节。

## 清理、安装与发布

清理先核对实际 target、覆盖率文件和用户产物，再获得必要授权；不用 clean 作为每次排错的默认动作。1.0.5 的 `clean --target-dir` 由开发者保证安全，不能指向未知目录。

`install/uninstall` 修改安装产物，发布涉及外部服务与凭据。固定快照还有 `bundle/publish`，1.0.5 的主命令列表未列出它们，不假定旧工具可用；先检查目标 help 和 [发布与兼容](../../cangjie/references/distribution.md)。不自动执行安装、上传、登录或删除缓存。

## 按需获取完整章节

`<tool-skill-dir>` 为本技能根，使用相邻技能的脚本：

```bash
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py info docs/tools/source_zh_cn/cmd-tools/cjpm_manual.md
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py read docs/tools/source_zh_cn/cmd-tools/cjpm_manual.md --heading build
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py read docs/tools/source_zh_cn/cmd-tools/cjpm_manual.md --heading script-dependencies
python3 <tool-skill-dir>/../cangjie/scripts/cloud_docs.py --ref '<项目对应的文档提交或分支>' read docs/tools/source_zh_cn/cmd-tools/cjpm_manual.md --heading workspace
```

`--ref` 为全局参数，放子命令前。目录标题检索不是云端全文检索，默认快照不与 SDK 自动配对，不下载整个仓库。

## 验证报告

给出版本/目标、工作目录与成员、实际命令、退出码、锁文件/配置 diff、产物位置、执行用例数与失败/跳过数。指出构建脚本及运行是否执行、哪些步骤因工具/权限/网络而跳过；无 SDK 时明确“基于文档核对，未构建或执行测试”。
