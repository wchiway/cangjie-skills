# 标准库 API 导航与独立文档来源

仅在查询标准库或扩展库 API 时加载。这里提供包级轻量导航，不包含完整签名，也不证明 API 与项目 SDK 兼容。

## 离线定位

```bash
python3 <skill-dir>/scripts/cloud_docs.py api std.core --json
python3 <skill-dir>/scripts/cloud_docs.py api std.collection.concurrent --json
python3 <skill-dir>/scripts/cloud_docs.py api std.crypto.digest --json
python3 <skill-dir>/scripts/cloud_docs.py api std.database.sql --json
python3 <skill-dir>/scripts/cloud_docs.py api std.unittest.testmacro --json
python3 <skill-dir>/scripts/cloud_docs.py api BigInt --json
```

数据见 [API 导航目录](api-map.json)。标准库导航使用 **1.0.5 LTS**，保留官方 [std.core 入口](https://cangjie-lang.cn/docs?url=%2F1.0.5%2Flibs%2Fstd%2Fcore%2Fcore_package_overview.html)为来源入口，以同版本[标准库总览的包列表](https://docs.cangjie-lang.cn/docs/1.0.5/libs/std/std_module_overview.html#包列表)为完整包清单依据。已于 2026-12-02 逐项读取总览列出的 **37 个包**（含子包）的概要和每包一个代表性 API 分类页，并核对少量查询符号。文档版本不代表与项目 SDK 自动匹配；使用时仍须核对实际类型、签名、平台和版本。

## 按用途选包

下表覆盖上述官方包列表；数据按官方顺序排列，`std.core` 优先。

| 用途 | 包 |
| --- | --- |
| 核心、命令行与运行环境 | `std.core`、`std.argopt`、`std.console`、`std.env`、`std.runtime` |
| 集合、数值与文本 | `std.binary`、`std.collection`、`std.collection.concurrent`、`std.convert`、`std.math`、`std.math.numeric`、`std.overflow`、`std.random`、`std.regex`、`std.sort`、`std.unicode` |
| 文件与输入输出 | `std.fs`、`std.io` |
| 网络与数据库接口 | `std.net`、`std.database.sql` |
| 系统、并发与时间 | `std.objectpool`、`std.posix`、`std.process`、`std.sync`、`std.time` |
| 密码与摘要接口 | `std.crypto.cipher`、`std.crypto.digest` |
| 语法树、派生宏与反射 | `std.ast`、`std.deriving`、`std.reflect` |
| 单元测试、mock 与属性测试 | `std.unittest`、`std.unittest.mock`、`std.unittest.testmacro`、`std.unittest.mock.mockmacro`、`std.unittest.common`、`std.unittest.diff`、`std.unittest.prop_test` |

官方 1.0.5 文档将 `std.console` 标为 deprecated，并建议使用 `std.env`；`std.posix` 的全部内容、`std.objectpool.ObjectPool` 类也标为 deprecated。导航保留这些官方列出的包；新增代码应核对弃用说明和替代能力。其他包内也可能存在弃用成员，包被列入导航不代表其中每个成员仍被推荐使用。

## 从包导航读取定义

`url` 是官方包概要入口，`api_url` 是包内一个代表性 API 分类页。查询符号仅用于选包，不保证全部符号定义都在 `api_url` 中：例如 `std.core` 的 `Array`、`String` 在结构体页，`Option`、`Resource`、`Object` 分属枚举、接口和类；`std.fs.Path` 是结构体，`std.sync.Condition` 是接口。应从包概要中的 API 表继续定位相应定义。

官方导航入口可能只返回“加载中”的网页外壳；读取正文时可使用同版本的[直接文档页面](https://docs.cangjie-lang.cn/docs/1.0.5/libs/std/core/core_package_overview.html)。例如入口的 `url=/1.0.5/libs/std/...` 对应 `https://docs.cangjie-lang.cn/docs/1.0.5/libs/std/...`，保持版本和完整路径一致。使用已核对链接，不从包名猜路径：`std.collection.concurrent` 使用 `collection_concurrent/`，`std.database.sql` 使用 `database_sql/`，而 `std.crypto.cipher` 使用 `crypto/cipher/`。

`api` 不联网，不进行全文检索，不自动更换文档 URL 中的版本。按包名或收录的代表符号查询；结果过多时使用完整包名或调整 `--limit`。无命中仅说明轻量导航未收录该符号，不能据此断言 API 不存在。完整 API 来源仍是官方库文档。

## 按库选择来源

| `--repository` | 官方 GitCode 仓库 | 范围 |
| --- | --- | --- |
| `docs` | `Cangjie/cangjie_docs` | 开发指南、工具、中心仓；默认审核快照 |
| `runtime` | `Cangjie/cangjie_runtime` | 标准库 API；需要独立 ref 或版本目录 |
| `stdx` | `Cangjie/cangjie_stdx` | 扩展库 API；需要独立 ref 或版本目录 |

只允许已登记来源，不接受任意 URL 或任意仓库。仅开发指南登记 GitHub 镜像；runtime/stdx 未登记未经确认的 GitHub 镜像。分支不自动跨镜像切换，固定提交仍受内容和来源校验约束。

使用已生成的库目录：

```bash
python3 <skill-dir>/scripts/cloud_docs.py --repository runtime --catalog /path/to/runtime-catalog.json search File --lang all --json
python3 <skill-dir>/scripts/cloud_docs.py --repository stdx --catalog /path/to/stdx-catalog.json search HTTP --lang all --json
```

目录中的 ref 默认成为请求 ref；可显式指定其他 ref，但这时目录元数据仍属于原提交，结果会标明不匹配，也不会把旧章节行号冒充新版本行号。库目录必须来自同一个 `--repository`。无库目录时可用 `api` 导航；不要沿用 `cangjie_docs` 的 SHA 来假装标准库或扩展库版本已经锁定。

## 证据边界

- 完整性限于官方 **1.0.5 标准库总览列出的 37 个包**。已核对每包概要和一个代表性 API 分类页，未逐一审核全部成员、重载、依赖或平台条件，也未执行 SDK 编译验证。
- 官方总览列出的子包独立收录；没有为 `std.crypto`、`std.database` 等未单列项目虚构包概要或符号。
- 目录生成工具只提供来源声明、内容哈希和章节定位；扫描一个目录不能证明它真属于手工指定的提交，更不等于语义审核。
- `stdx.net.http` 等扩展库不在这份标准库包清单内；其完整签名和依赖仍须查看目标版本的扩展库资料。
- stdx 必须匹配实际 SDK、平台与构建依赖；核心 SDK 的存在不表示全部 stdx 可用。
- 未取回目标版本签名时标明证据不足，不照搬其他语言 API，不静默回退其他文档版本；使用当前可用的官方文档检索或网页读取工具即可，不要求固定 MCP 服务。
