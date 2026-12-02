---
name: cangjie-init
description: 仅进入 cangjie 编程助手模式时自动加载，在实际项目根目录安全创建或补充 AGENTS.md 的技能使用说明；不初始化 cjpm 项目。
user-invocable: false
---

# 项目技能说明初始化（内部）

由 [cangjie 主入口](../cangjie/SKILL.md) 每次进入编程助手模式时自动读取；不要独立匹配普通任务并修改文件。`<skill-dir>` 是本文件所在目录，Windows 可将 `python3` 换成 `python`。

1. 确认正在处理的项目根目录，先检查 Git 状态与现有 `AGENTS.md`。优先使用用户指定根目录，其次 Git 根目录，非 Git 项目使用最近的 `cjpm.toml` 所在目录，无标记时用当前目录。不要把技能安装目录当作项目根目录。
2. 自动执行以下辅助脚本，路径带空格时加引号；进入 `/cangjie` 已包含创建本地说明的意图，但仍遵守宿主文件权限。未授权写入、文件符号链接/冲突或 Python 缺失时报告阻塞，不偷偷修改别的配置。

   ```bash
   python3 <skill-dir>/../cangjie/scripts/project_init.py --project-root /path/to/project --json
   ```

   省略 `--project-root` 时从工作目录发现根目录；`--dry-run` 只预览，不写文件或 Git 排除。
3. 脚本只新建 `AGENTS.md` 或在没有本技能标记的已有普通 UTF-8 文件末尾追加说明，保留原内容。相同受管块已存在时不重复写；旧块或不完整标记明确报冲突，不擅自替换用户修改。不跟随说明文件/排除文件符号链接。
4. 在 Git 项目为说明文件增加精确的 `.git/info/exclude` 本地排除，工作树由 Git 定位真实排除文件。若 `AGENTS.md` 已被跟踪，只报告这一事实，不修改索引、删除或取消跟踪。无 Git 时跳过排除。
5. 成功后返回主入口继续编程助手模式。这不是 `cjpm init`、SDK 检测、安装器或后台常驻服务，不运行构建、网络请求或付费模型调用。

`AGENTS.md` 记录四个可见入口、六个内部技能、版本核验与权限边界；不写入本机用户名、SDK 绝对路径或凭据，也不替换项目已有的业务规则。
