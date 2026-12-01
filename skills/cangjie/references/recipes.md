# 经过 SDK 验证的任务范例

以下两个完整程序登记在 [SDK 验证器](../scripts/test_sdk.py) 中；以 Cangjie **1.0.5 / CJNative / Linux x86_64** 编译、运行并逐字检查输出，不推断其他 SDK 或平台也已通过。验证结果见 [SDK 验证记录](sdk-validation.md)。

## 集合：统计词频，显式处理缺失键

任务：向可增长的列表添加项目，再统计每个词的次数。`let` 不阻止修改 ArrayList/HashMap 的内容；缺失键先检查 `contains`，不能把 `map[key]` 当作 Option 查询。输出使用显式键顺序，不依赖 HashMap 的遍历顺序。

```cangjie
import std.collection.{ArrayList, HashMap}

main() {
    let words = ArrayList<String>(["pear", "apple", "pear"])
    words.add("apple")
    let counts = HashMap<String, Int64>()
    for (word in words) {
        if (counts.contains(word)) {
            counts[word] = counts[word] + 1
        } else {
            counts[word] = 1
        }
    }
    for (key in ["apple", "pear"]) {
        println("${key}=${counts[key]}")
    }
    if (!counts.contains("plum")) {
        println("plum=missing")
    }
    println("items=${words.size}")
}
```

预期输出：

```text
apple=2
pear=2
plum=missing
items=4
```

失败边界：直接读取不存在的键会抛异常；索引越界同样不是 Option。这里的检查后访问只适用于没有并发修改的局部集合，不是线程安全方案；此例也不声称容器复制会深拷贝对象。

文档依据：`cangjie_docs` 的 `docs/dev-guide/source_zh_cn/collections/collection_arraylist.md`（构造、add、size）及 `collection_hashmap.md`（contains、下标、遍历无序）。示例使用的实际 API 由目标 SDK 编译确认。

## Resource：正常路径和异常路径都确定性关闭

任务：用可观察状态的 Resource 测试生命周期，不创建文件、不访问网络，也不依赖 GC。`Resource` 属于隐式导入的 `std.core`；实现 `isClosed(): Bool` 与 `close(): Unit`。退出 try-with-resources 时，未关闭的资源被关闭；此例让业务异常传到外层 catch，检查 catch 执行之前已经关闭。

```cangjie
class TrackedResource <: Resource {
    private var closed: Bool = false
    public var closeCalls: Int64 = 0

    public func isClosed(): Bool {
        closed
    }

    public func close(): Unit {
        if (!closed) {
            closed = true
            closeCalls += 1
        }
    }

    public func work(fail!: Bool): Unit {
        if (closed) {
            throw IllegalArgumentException("resource is closed")
        }
        println("working")
        if (fail) {
            throw IllegalArgumentException("expected business failure")
        }
    }
}

func useResource(resource: TrackedResource, fail!: Bool): Unit {
    try (held = resource) {
        held.work(fail: fail)
    }
}

main() {
    let normal = TrackedResource()
    useResource(normal, fail: false)
    println("normal=${normal.closeCalls}:${normal.isClosed()}")

    let failing = TrackedResource()
    var caught = false
    try {
        useResource(failing, fail: true)
    } catch (_: IllegalArgumentException) {
        caught = true
        println("exception=${failing.closeCalls}:${failing.isClosed()}")
    }
    println("caught=${caught}")

    try {
        failing.work(fail: false)
    } catch (_: IllegalArgumentException) {
        println("closed=blocked")
    }
}
```

预期输出：

```text
working
normal=1:true
working
exception=1:true
caught=true
closed=blocked
```

失败边界：本例的 `close()` 不抛异常；没有验证申请资源失败、多资源关闭顺序或关闭本身抛异常时的传播规则。实际文件/流应使用目标 SDK 的 Resource 实现，不用这个教学类替代 I/O；不要再在 finally 中冗余关闭同一资源。

文档依据：`cangjie_docs` 的 `docs/dev-guide/source_zh_cn/error_handle/handle.md` 的 try-with-resources 章节及目标 SDK 的最小编译、运行验证。查阅服务未提供精确 1.0.5 文档时，其返回的其他版本资料只作导航，不冒充 1.0.5 签名证据。
