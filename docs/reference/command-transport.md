# 命令传输、单行边界与重试

当前模型入口为 run/job ID。Core 提供 `command_request_dedup=durable-submit-v1` 和 `model_tasks=job-authority-v2` 能力；版本字符串或源文件存在不能代替运行能力检查。

## 命令只由目标 Shell 解释

| 路径 | 传递方式 |
| --- | --- |
| Codex → MCP → Core | terminal_run 的 JSON text |
| ChatGPT → RDC → Adapter → Core | CLI --text 或file 模式；Adapter 校验并消费文件后通过 Unix socket 传原文 text |

每个协议边界只解析一次 JSON。不额外展开美元符、引号和反斜杠，不 trim 命令，不把目标命令拼入本地启动 Shell。无损传输只保证原文，不保证目标语法正确。

真正 CR/LF、NUL、Ctrl+C 等 ASCII 控制字符不作为 run 文本输入；字面量反斜杠转义不自动变成控制键。Agent 仅使用 job interrupt 中断，不提供任意文本/按键回复命令。真正多行执行、自动拆分、目标脚本与 marker 注入均不提供。


## file 模式

复杂命令使用 `stb run SESSION --file DIGEST16`。先执行 bootstrap 获取 command_directory 和 Python 示例，用本机文件工具写入 UTF-8 原文。文件名为原始字节 SHA-256 前 16 个小写十六进制字符加 .cmd。正文不添加尾随换行，最多 65536 字节，保持单行。

接收端在文件锁内读取、核对摘要、校验格式并删除文件，随后将同一份内存文本提交 Core。并发引用最多一个调用成功消费。校验失败保留文件，删除失败禁止提交。文件已消费后，即使 Core 失败或响应丢失，也先核对会话或原 job，不能自动重建引用重提。引用只接受摘要，拒绝符号链接与非普通文件。目录权限为 0700。

短且简单的文本用 --text，超过 200 个 Unicode 字符或含引号、反斜杠、反引号、美元符时使用 --file。旧 --base64 和 --base64-chunks 已删除。MCP 仍使用结构化 text。已有同名文件时先逐字节比对，相同复用，不同报告冲突。

## 逻辑请求身份

普通 run 的 request_id 由 Core 自动生成，模型不主动提供；内部显式重试仍按逻辑 request_id 去重。JSON-RPC ID 是传输编号，不能代替命令身份。run 的观察窗口 wait_ms/wait_id 可以改变，命令身份参数必须保持一致。

| 情况 | 行为 |
| --- | --- |
| 相同 ID、相同命令身份 | 继续观察原 job，不续授权、不再次输入 |
| 相同 ID、不同命令身份 | COMMAND_REQUEST_CONFLICT |
| 处理中或崩溃仅留下预留 | COMMAND_REQUEST_AMBIGUOUS，查询证据或交人工，不换 ID 猜测重发 |
| 人工取消后重试旧 ID | 返回原任务状态，不重放取消的步骤 |
| 新的明确决策 | 新 ID，按本地接收顺序处理；高风险仍批准 |

Core 在执行前持久预留 ID 与参数指纹，再保存提交回执和 job。崩溃窗口存在，因此承诺“不盲目重放”，不是跨崩溃 exactly-once。若已提交但 job 被清理，报无法找到，不重新执行。

## 持久化与容量

去重记录随私有 daemon 状态持久化，文件权限 0600。虽然指纹不另存命令原文，缓存结果或错误可能包含命令，应按敏感运行状态保护。不要删状态来绕过去重。

最多保留 10000 个逻辑 ID，满后以 COMMAND_REQUEST_CAPACITY 拒绝新增，不静默淘汰保护记录；当前没有自动归档入口。

## 实现与回归

- `bridge/runtime/command_requests.py`：预留、指纹和结果；`state.py`：恢复。
- `bridge/execution/run.py`：执行去重、观察可重复；底层 submit 校验不属于模型兼容接口。
- `tests/test_command_transport.py`：MCP 特殊字符、去重、中断、恢复和控制字符拒绝。
- `tests/test_rdc_transport_integration.py`：相邻 Adapter 经文本/file CLI、真实 Unix socket，验证逐字传输与响应丢失重试；独立仓库 CI 可跳过。
- `tests/host_tmux/test_command_quoting.py`：隔离真实 tmux/Shell 输出，不只核对回显。

内部步骤见 [Run](terminal-run.md)，模型调用见 [任务接口](model-tasks.md)，RDC 封装见 [任务调用协议](../../../shared-terminal-bridge-rdc/docs/reference/stdio-transport.md)。

## 跨会话测试提示词

给人复制到另一个会话时，外层用四个反引号包住整个提示词，内层用三个反引号标明命令边界。复制外层内容后，目标会话能区分自然语言与待执行命令。ChatGPT 测试将 stb 改为“通过 RDC 调用 stb-rdc”。

````text
请使用 stb，在 local-mac 会话执行 pwd，再执行下面代码块中的命令，并确认输出正确：

```sh
python3 -c 'import json; print(json.dumps({"中文":"你好 世界","quote":"a\"b","path":"C:\\Temp\\demo","literal":"$HOME"},ensure_ascii=False))'
```
````

正确命令原始 UTF-8 字节的摘要前 16 位为 `834df08331fe8022`。该固定值仅用于本例核对，正式调用仍由代码根据实际原文计算。file 保证读取后的原文传递，不会修正复制前或写入前已经变形的语法。不要将本地 Python 普通字符串的转义再叠加到命令原文上；bootstrap 示例使用 raw 字符串。
