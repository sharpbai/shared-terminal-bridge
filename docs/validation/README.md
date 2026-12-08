# 验证与回归索引

本文收纳 README 中不适合长期展开的 PoC 入口、验收记录和回归命令。所有会改变 tmux 状态或要求人工按键的验证，都应先阅读对应脚本和文档。

## 自动化回归

v0.18.0 / Adapter v0.4.0 发版回归（2026-10-31）：最终源码重跑 Core 196 项默认测试（13 项跳过）、Adapter 40 项、跨仓库 socket 2 项、宿主机隔离 tmux 16 项，均通过。以下同日阶段与旧版本计数仅作历史对照；真实 ChatGPT/RDC 业务全链路及生产加载仍需独立确认。

2026-10-31 未发布入口调整：Core 196 项默认测试（13 项跳过）、Adapter 40 项通过；文本/Base64 的 2 项跨仓库 socket 回归及 16 项隔离 tmux 回归在此前同日阶段通过。最终移除 input 后已重跑默认测试；没有把它表述为重新完成全部真实链路。完整范围与加载状态见[当日记录](../history/changes/2026-10-31-cli-task-simplification.md)。

2026-10-21 v0.17.0 发布回归：默认测试 170 项（9 项跳过，其余通过），宿主机隔离 tmux 14 项通过；compileall、git diff --check 通过。覆盖 Agent 中断确认/取消、滚屏输入、无换行及基线缓存、开始确认、单任务多分页周期、less -X 带行数 END、本地任务清理。远端分页使用真实 tmux/less 画面与 SSH 进程证据回放，不等于真实远端全环境认证；Terminal 保活和 Jev 不纳入测试范围。

最近记录：[2026-10-19 任务接口、自发现与 v0.16.0 发布](../history/changes/2026-10-19-model-api-release.md)，含最终测试与发布证据；前序 [2026-10-18 调整过程](../history/changes/2026-10-18-state-and-transport.md)保留阶段快照，不作为当前接口。

运行完整测试：

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

只重跑最早期基准：

```bash
python3 -m unittest discover -s tests -p 'test_*_baseline.py'
```

## 已验证能力

下表多数记录来自早期分阶段 PoC，保留当时的 lease/generation 和测试数量；它们是专项历史证据，不是 v0.16.0 的模型调用教程。当前模型只使用 [run/job 接口](../reference/model-tasks.md)，当前完整测试入口见 [测试分层](../development/testing.md)。

| 能力 | 结论 | 记录 |
| --- | --- | --- |
| Human/Agent `Ctrl+C` 来源分流 | tmux client 输入产生 Human 事件，`send-keys C-c` 不误报 | [来源分流](human-agent-source.md) |
| Unix socket 结构化事件 | 事件可携带 pane/client/seq，监听器缺失不阻止人工中断 | [Socket 事件](unix-socket-events.md) |
| Execution Lease | Human Override 完成 `ACTIVE → REVOKED`，旧 generation 被拒绝 | [Lease 验证](execution-lease.md) |
| Observation Bridge | 只读枚举、history/state 和 Pane ACL 隔离通过 | [Observation](observation-bridge.md) |
| Per-client active pane | 多 client 精确解析，未知 client fail-closed | [Active Pane](active-pane.md) |
| 合并 Bridge daemon | Observation、事件、lease 和写入链路端到端通过 | [合并验证](combined-bridge.md) |
| tmux binding 生命周期 | 原配置可备份、精确恢复；无快照时 fail-closed | [Binding](binding-lifecycle.md) |
| 异常退出恢复 | lease、generation 和 binding 快照持久恢复 | [Crash Recovery](crash-recovery.md) |
| daemon/server identity | 单实例锁、tmux UUID 和 pane ID 复用隔离通过 | [Instance Identity](instance-identity.md) |
| 真实 tmux 日常验收 | 观察、隔离、Agent/Human 中断和 stale action 检查通过 | [Live Acceptance](live-tmux-acceptance.md) |
| Task Block Runner | 白名单只读多步骤、逐步 lease 校验和停止条件通过 | [Task Block Runner](task-block-runner.md) |
| 程序能力选择（历史） | v0.14.0 阶段曾验证轻量 TUI fallback；现行 Agent 仅提交 CLI 任务，TUI 交人工处理 | [Program Capability](program-capability-v9.md) |
| STB-RDC Exclusive Mode contract | modern/legacy MCP 均发布 fail-closed 与 one-shot bypass 说明 | [Exclusive Mode](../reference/stb-rdc-exclusive-mode.md) |

操作实测基线另见：

- [早期操作基线 03](baselines/live-ops-03.md)
- [Task Block 与上下文优化基线 14](baselines/live-ops-14.md)
- [当前稳定体验基线 15](baselines/live-ops-15.md)

## 独立 PoC 入口

### Human Event

```bash
./poc/human_event_tmux.py
./poc/human_event_tmux.py --agent-ctrl-c
./poc/human_event_socket.py
./poc/human_event_socket.py agent-test
./poc/human_event_socket.py fail-open
```

### Lease、观察与 pane 解析

```bash
./poc/execution_lease.py
./poc/observation_bridge.py
./poc/active_pane_clients.py
```

### daemon 生命周期与恢复

```bash
./poc/combined_bridge.py
./poc/binding_restore.py
./poc/crash_recovery.py
./poc/instance_identity.py
```

### MCP 与托管 session

```bash
./poc/mcp_end_to_end.py
./poc/managed_session_end_to_end.py
```

### 真实 tmux 人工验收

```bash
./poc/live_tmux_acceptance.py
```

该脚本需要在 tmux 内运行，或显式传入 `--origin-pane`。它会切换到临时 window，并要求真人按一次 `Ctrl+C`；不适合作为无人值守 CI。

## Human Event 手工步骤

运行 `./poc/human_event_tmux.py` 后，在隔离 session 中执行：

```bash
ping 1.1.1.1
```

亲自按 `Ctrl+C`，再按 `Ctrl+B`、`D` detach。脚本应输出 `HUMAN_INTERRUPT`。随后用 `--agent-ctrl-c` 验证 Bridge 注入的按键不会产生同类事件。

这里识别的是“来自 tmux client 的输入”与“通过 Bridge 注入的输入”，不是操作系统级人员身份认证。


## 2026-12-01 file 模式验收

本轮复杂命令使用 --file DIGEST16，旧 Base64 CLI 参数已移除。自动回归覆盖特殊字符和 UTF-8、长度及控制字符边界、摘要不匹配保留文件、符号链接拒绝、删除失败、重复消费、并发单次消费，以及消费后 Core 失败禁止自动重建。

STB 本地默认回归 205 项，STB-RDC 46 项。宿主机另外通过两项真实 Unix socket 跨仓库测试及 16 项隔离 tmux 回归。专用受管会话中分别调用 stb 和 stb-rdc，通过 bootstrap 生成参数、文件读取、真实 Shell 输出、文件删除与重复引用拒绝的验收。使用已就绪的干净 Bash 排除了个人 Shell 启动及提示符变化干扰，测试会话已清理。

随后真实 ChatGPT → RDC → stb-rdc → Core → local-mac 验证通过：一次 bootstrap 后，pwd 使用 --text，复杂 Python 命令使用原生 write_file 和 --file，两个任务均 COMPLETED；复杂任务耗时 1316 ms、RDC 进程 1.94 秒。摘要 834df08331fe8022 与 Core 指纹一致，文件消费后已复查不存在。没有重复提交；RDC 历史不包含 ChatGPT 内部代码执行，故不单凭该历史证明摘要计算方式。

Codex → 本机 stb → Core → local-mac 的后续实测也通过，复杂命令使用相同摘要 834df08331fe8022。此前失败样本 b74e62b8d86e6150 在提交前已存在多余反斜杠，STB 原样传递并返回 Python SyntaxError；不能据此判定 file 传输损坏。双层代码块提供清楚的命令边界，后续测试成功，但复制链路在哪一步改变文本尚未确定，不宣称代码块能保证逐字节正确。

终端结果仍有回显噪声，当前不做复杂过滤。首次 info 在沙箱内失败而后续宿主调用成功的现象未在本轮修复。COMPLETED 表示任务返回，不能替代检查业务输出或真实退出码。

## 2026-12-08 Shell 重绘与任务输出

仅调整任务结果文本，原始有序输出继续驱动既有状态机。单元回归覆盖 readline 重绘、CR/退格覆盖、CSI 相对及绝对光标位置、擦行、颜色/OSC/ESC k 标题、Unicode、分段控制序列及重复真实输出保留；事件回归确认提示符返回前后 Human Ctrl+C 的顺序与撤权语义不变。

宿主机 `tests/host_tmux/test_output_redraw.py` 在隔离 tmux server 中分别启动 Bash 和 Zsh，验证 echo 的独立结果行、进度覆盖、上移重绘与正常完成；Zsh fixture 在 preexec/precmd 发送 ST 结束的标题，复现此次输出丢失边界。已保存的真实失败任务字节经新提取器回放后也恢复 READY_OK_2026。任务状态机、中断、分页与 copy-mode 基线通过全套宿主测试再加载。

本轮最终结果：默认测试 214 项（13 项跳过），宿主机隔离 tmux 17 项通过。Bridge 已备份状态并重启加载；原故障 it-ops-dev 的 pane 和终端进程保持不变，重新执行无副作用 echo 后输出独立 READY_OK_2026 行，任务 COMPLETED / FINISHED，耗时 495 ms。未重跑任何升级业务命令，也未清除旧任务历史。
