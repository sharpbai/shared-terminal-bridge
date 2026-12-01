"""Concrete local CLI task path, with one-use command file preparation."""
import shlex

from stb_cli.command_input import command_directory


def command_guide(name):
    session = shlex.quote(name)
    return {
        "context": {"purpose": "人工操作或环境变化后刷新画面", "command": f"stb context {session} --lines 40"},
        "run": {"purpose": "提交新任务并观察，默认 60 秒",
                "text": f"stb run {session} --text 'df -h /'",
                "file": f"stb run {session} --file DIGEST16"},
        "job": {"purpose": "查询原任务状态及输出", "command": "stb job JOB_ID"},
        "wait": {"purpose": "继续等原任务，--seconds 为 1–600 秒，默认 60",
                 "command": "stb wait JOB_ID --seconds 60"},
        "interrupt": {"purpose": "发送 Agent Ctrl+C 并等待提示符",
                      "command": "stb interrupt JOB_ID"},
        "info": {"purpose": "实际占用或缺少 job ID 时核对会话", "command": f"stb info {session}"},
    }


def local_workflow(name):
    commands = command_guide(name)
    directory = str(command_directory())
    script = (
        "import hashlib,pathlib,shlex\n"
        's=r"""printf example"""  # 替换为已核对的单行命令\n'
        "raw=s.encode('utf-8'); ref=hashlib.sha256(raw).hexdigest()[:16]\n"
        f"p=pathlib.Path({directory!r})/(ref+'.cmd')\n"
        "try:\n"
        "    with p.open('xb') as f: f.write(raw)\n"
        "except FileExistsError:\n"
        "    if p.is_symlink() or not p.is_file() or p.read_bytes()!=raw: raise RuntimeError('FILE_REF_CONFLICT')\n"
        f"print(shlex.join(['stb','run',{name!r},'--file',ref]))"
    )
    return {
        "observe": "本次 bootstrap 已包含画面，确认实际主机和输入行后执行。后续看当前画面用 context；已有完整结果无需重复 bootstrap、discover 或 context。未知会话名先 stb list。",
        "choose_input": "选择标准见 cli_execution。run_text/run_file 是流程标签。只运行非交互单行 CLI 任务，交互提示或 TUI 请人工操作。",
        "run_text": {"command": commands["run"]["text"],
                     "then": "用本机执行工具调用，按 collect 收集结果。"},
        "run_file": {
            "command_directory": directory,
            "python_example": script,
            "write": "用本机 Python 运行示例，直接写入 UTF-8 原文并输出最终 run 命令。保留原文引号、反斜杠和空格，不加尾随换行。",
            "command": commands["run"]["file"],
            "then": "用同一本机执行工具执行输出的命令。摘要和格式通过后文件在提交 Core 前自动删除。校验失败保留文件，删除失败禁止提交。"
        },
        "collect": "本机执行工具若返回仍在运行的进程句柄，先读取同一进程的剩余输出，不能重新 run。进程句柄属于本机执行工具，job_id 属于 STB 任务，不能混用。拿到 job_id 后使用 job/wait/interrupt。MCP 直接使用对应结构化工具。",
        "handle_result": {
            "COMPLETED": "使用结果继续，已有完整结果无需额外查询。",
            "RUNNING_OR_WAIT_TIMEOUT": "继续 wait 同一 job，观察窗口结束不代表目标停止。",
            "STRATEGY_REVIEW_REQUIRED": "10 分钟后结合实际进展和预期复查；有正常进展继续等原 job，明显超出合理预期再评估换方案或交给人工。",
            "NEEDS_ATTENTION": "按返回原因判断，遇到交互提示或 TUI 请人工操作。",
            "INTERRUPTED_BY_HUMAN": "停止旧执行链，按 instructions 处理。",
            "ERROR": "保留真实错误，状态不明先查原进程或 job；文件已消费后不能自动重建重提。实际占用时按返回 job ID 查询，缺少 ID 用 info 找回。"
        },
        "follow_up": {
            "query": commands["job"]["command"],
            "wait": commands["wait"]["command"],
            "interrupt": commands["interrupt"]["command"],
            "interrupt_result": "termination_confirmed=false 时继续观察原 job，未确认停止前不提交新命令，不重复中断。"
        },
    }
