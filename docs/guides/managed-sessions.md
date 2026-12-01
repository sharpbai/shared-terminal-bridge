# 托管 tmux Session 与 stb 快捷命令

人工管理统一使用 `stb-manage`：create/enter/stop、daemon、history、cleanup-tasks、mcp。`stb` 只提供 Agent 发现、观察和任务执行；只读 list/info 两边共享。两个入口使用同一 Core，不构成不同宿主权限边界。将仓库 bin 加入 PATH 后两条命令均可使用；旧管理子命令不保留别名。

`stb` 默认连接本机实例，不暴露 socket 参数。确需操作隔离实例时，人工使用 `stb-manage --tmux-socket NAME --bridge-socket PATH ...`；MCP 自定义连接配置也由 `stb-manage mcp` 引导，不让 Agent 在普通执行中选择连接端点。

使用 `stb info NAME` 或 `stb info NAME --json` 统一查看所有窗口的面板和当前任务 ID；独立 panes/jobs 命令已移除。任务详情用 `stb job JOB_ID`，继续等待用 `stb wait JOB_ID`。Bridge 不可用会标记任务状态未知；没有跟踪任务不代表没有人工命令。

## 启用 Bridge 和 MCP

Bridge 必须显式允许托管 session：

```bash
python3 bridge/local_bridge.py serve \
  --tmux-socket default \
  --allow-session-management
```

MCP server 增加对应工具：

```bash
python3 mcp_server/server.py \
  --bridge-socket /tmp/shared-terminal-bridge.sock \
  --enable-actions \
  --enable-session-management
```

MCP 可调用：

```text
terminal_session_list
terminal_session_create {name, cwd}
terminal_session_stop {name}
```

`terminal_session_create` 创建的 session 会写入 tmux user options：

```text
@shared_terminal_managed=1
@shared_terminal_id=<uuid>
@shared_terminal_created_at=<timestamp>
```

首个 pane 自动加入 Bridge 动态 ACL。停止 session 时移出 ACL，并撤销该 pane
的 ACTIVE lease。

创建时还会显式追加托管配置：

```text
history-limit 100000
mouse on
```

鼠标配置使用 session 作用域。由于 tmux 在 pane 创建时固化 `history-limit`，Bridge 会在
创建首个托管 session 前将当前 tmux server 的全局 `history-limit` 设为 100000。因此已有
普通 pane 不会改变，但同一 server 此后新建的普通 pane 也会继承 10 万行历史。
这样可以保证托管 session 的初始 pane 和后续 window 都真实获得 10 万行，而不是只显示
一个创建后才写入、对现有 pane 无效的 option。
`stb list` 和 `stb info` 会返回实际 `history_limit` 和 `mouse` 值。

## 一键进入

MCP 创建 session 并返回 `name` 后，在项目目录执行：

```bash
./stb-manage enter SESSION_NAME
```

- 当前不在 tmux 中：执行 `tmux attach-session`。
- 当前已在 tmux 中：执行 `tmux switch-client`。
- 目标没有 managed 标记：拒绝进入，避免名称输错时切换到普通 session。

如需在任意目录使用 `stb`，可将项目的 `bin` 目录加入 `PATH`，或自行建立
指向本项目 `stb` 的符号链接。

## 手工管理命令

以下是人工管理面，不是 Agent 的逐步执行协议。模型日常使用 run/job ID；lease/release 仅保留给管理员诊断，不能为查看历史抢占任务权限。

```bash
./stb list
./stb list --json
./stb-manage create NAME --cwd /absolute/path
./stb-manage create NAME --cwd /absolute/path --enter
./stb info NAME
./stb-manage enter NAME
./stb job JOB_ID
./stb wait JOB_ID
./stb interrupt JOB_ID
./stb-manage stop NAME
```

`stb-manage create` 发现默认 Bridge socket 不存在时会自动在后台启动 daemon，因此无需先手工
执行 `bridge/local_bridge.py serve`。后台进程可通过以下命令管理：

```bash
stb-manage daemon start
stb-manage daemon status
stb-manage daemon logs
stb-manage daemon stop

# 查询持久化的 tmux/STB 操作历史
stb-manage history <会话名称> --limit 100
```

默认运行文件：

```text
/tmp/shared-terminal-bridge.sock
/tmp/shared-terminal-events.sock
/tmp/shared-terminal-bridge-state.json
/tmp/shared-terminal-bridge.pid
/tmp/shared-terminal-bridge.log
```

如果 tmux server 尚不存在，自动启动会创建一个短暂 bootstrap session；目标托管 session
创建成功或失败后都会清理 bootstrap。

`create` 默认通过 Bridge 创建，以便同步动态 ACL。`stop` 默认也通过
Bridge，以便移除 ACL 并撤销 lease。

Bridge 不可用且确实需要紧急停止时：

```bash
./stb-manage stop NAME --direct
```

`--direct` 仍只能停止带 managed 标记的 session。Bridge 下次启动时会清理
已不存在的托管 session 状态。

## 终端已返回但任务仍显示 RUNNING

用 `stb info SESSION` 核对当前 pane 和 job ID，再用 `stb context SESSION` 看当前画面，用 `stb job JOB_ID` 核对任务状态。终端输出和 Bridge 任务状态是两个观察结果。若命令已结束、画面已回到可输入的提示符，但任务仍是 `RUNNING / EXECUTING` 或新调用报 `TERMINAL_JOB_ALREADY_RUNNING`，由操作者按 pane 清理。任务是否已结束应结合终端画面与操作者确认。

```sh
stb-manage daemon status
stb-manage cleanup-tasks --pane %8
stb-manage cleanup-tasks --pane %8 --yes
stb-manage daemon status
stb info local-57
```

`local-57` 与 `%8` 是实例，执行时使用实时返回的会话和 pane。第一条清理命令只预览。确认后，清理会备份状态、停止 Bridge、删除匹配的未结束任务并重启 Bridge，撤销现有租约。tmux、SSH 和 pane 里的进程继续运行。成功后核对控制 socket 可用，旧 job 不再出现在目标 pane 的当前任务里。备份路径由命令输出。

曾遇到 `daemon status` 同时显示「进程未运行」和「控制 socket 可用」。PID 文件已丢失，旧 Bridge 仍在内存里保留任务。v0.19.0 的清理入口会同时检查磁盘和实时任务，通过控制 socket 核实进程。如果无法唯一确认进程、旧进程未退出或重启后仍有未结束任务，命令会报错。排查时保留命令的原始输出，用 `stb-manage daemon logs` 和 `stb info SESSION` 核对。

## 安全边界

- 普通 tmux session 不会出现在 `stb list`。
- `stb-manage enter/stop/info` 均拒绝未标记 session。
- MCP session management 默认不注册，必须显式启用。
- 创建 session 不等于取得 execution lease；MCP 仍不暴露 lease acquisition。
- session 名限制为 1–64 位字母、数字、`.`、`_`、`-`。

## 验证

```bash
./poc/managed_session_end_to_end.py
python3 -m unittest tests/test_stb_cli.py
```

端到端测试已覆盖 MCP create、动态 ACL、`stb list/info/panes/lease/release/stop`、
普通 session 防误删和审计链。

## CLI 自发现与 MCP 接入

`stb discover --json` 仅返回 Agent 离线能力导航、执行与安全规则，不输出 socket 配置。`stb-manage mcp` 返回 MCP stdio 启动参数、全局注册命令与中文接入说明，亦支持 `--json`。两者均不连接 daemon、不修改客户端配置、不申请授权或执行终端任务。

注册命令使用当前 Python 和仓库的绝对路径，保留 `--bridge-socket` 全局参数。已有同名 MCP 时先核对配置，不覆盖定制参数。长等待需在全局配置对应 server 段设置 `tool_timeout_sec = 660`；注册后重连 MCP 或新建任务。日常操作按运行中的 MCP instructions 与 schema，无需读取 skill。

## SSH 终端显示排障

退格、输入行重绘异常或 Vim 报终端类型未知时，见[SSH 退格与 terminfo](ssh-terminfo-backspace.md)。
