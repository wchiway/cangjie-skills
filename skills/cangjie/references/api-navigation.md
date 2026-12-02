# 高频 API 导航与独立文档来源

仅在查询标准库或扩展库 API 时加载。这里提供轻量导航，不包含完整签名，也不证明 API 与项目 SDK 兼容。

## 离线定位

```bash
python3 <skill-dir>/scripts/cloud_docs.py api std.core --json
python3 <skill-dir>/scripts/cloud_docs.py api std.collection --json
python3 <skill-dir>/scripts/cloud_docs.py api std.fs --json
python3 <skill-dir>/scripts/cloud_docs.py api std.io --json
python3 <skill-dir>/scripts/cloud_docs.py api std.unittest --json
python3 <skill-dir>/scripts/cloud_docs.py api std.sync --json
```

数据见 [API 导航目录](api-map.json)。标准库导航使用 **1.0.5 LTS**，以官方 [std.core 入口](https://cangjie-lang.cn/docs?url=%2F1.0.5%2Flibs%2Fstd%2Fcore%2Fcore_package_overview.html)为来源入口，已于 2026-12-02 核对上述六个包的概要与代表性 API 正文。文档版本不代表与项目 SDK 自动匹配；使用时仍须核对实际类型、签名、平台和版本。

`url` 是官方文档导航入口，`api_url` 是包内一个代表性 API 分类页。查询符号仅用于选包，不保证全部符号定义都在 `api_url` 中：例如 `std.core` 的 `Array`、`String` 在结构体页，`Option`、`Resource`、`Object` 分属枚举、接口和类；`std.fs.Path` 是结构体，`std.sync.Condition` 是接口。应从包概要中的 API 表继续定位相应定义。

官方导航入口可能只返回“加载中”的网页外壳；读取正文时可使用同版本的[直接文档页面](https://docs.cangjie-lang.cn/docs/1.0.5/libs/std/core/core_package_overview.html)。例如入口的 `url=/1.0.5/libs/std/...` 对应 `https://docs.cangjie-lang.cn/docs/1.0.5/libs/std/...`，保持版本和完整路径一致。

`api` 不联网，不进行全文检索，不自动更换文档 URL 中的版本。无命中仅说明轻量导航未收录该项，不能据此断言 API 不存在。完整 API 来源仍是官方库文档。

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

- 目录生成工具只提供来源声明、内容哈希和章节定位；扫描一个目录不能证明它真属于手工指定的提交，更不等于语义审核或 SDK 编译验证。
- 标准库导航的已核对范围目前是上述六个包，不覆盖完整标准库。`stdx.net.http` 的完整签名和依赖仍须查看目标版本的扩展库资料。
- stdx 必须匹配实际 SDK、平台与构建依赖；核心 SDK 的存在不表示全部 stdx 可用。
- 未取回目标版本签名时标明证据不足，不照搬其他语言 API；使用当前可用的官方文档检索或网页读取工具即可，不要求固定 MCP 服务。
