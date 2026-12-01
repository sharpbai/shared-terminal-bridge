"""Read-only named-session onboarding and context refresh for Agent CLI."""
import json

from stb_cli.client import bridge_call
from stb_cli.discovery import discovery
from stb_cli.workflow import command_guide, local_workflow


def read_context(args):
    session = bridge_call(args.bridge_socket, "terminal_session_resolve", {"name": args.name})
    pane = session["pane"]
    state = bridge_call(args.bridge_socket, "terminal_state", {"pane": pane})
    terminal = bridge_call(args.bridge_socket, "terminal_read", {"pane": pane, "lines": args.lines})
    return dict(session=session, terminal_state=state, context=terminal)


def bootstrap(args):
    info = bridge_call(args.bridge_socket, "bridge_info")
    ready = (info.get("run_auto_request_id") is True
             and info.get("terminal_run") == "receipt-scoped-run-v1"
             and info.get("model_tasks") == "job-authority-v2")
    if not ready:
        raise RuntimeError("BOOTSTRAP_CORE_INCOMPATIBLE：当前 Core 缺少任务能力，请升级并重启 Bridge。")
    result = read_context(args)
    result["session"] = {key: result["session"][key] for key in ("name", "pane")}
    result["context"].pop("execution", None)
    rules = discovery(args.bridge_socket)
    result.update(instructions=rules["instructions"], cli_execution=rules["cli_execution"],
                  commands=command_guide(args.name), workflow=local_workflow(args.name))
    jobs = bridge_call(args.bridge_socket, "terminal_job_list").get("jobs", [])
    fields = ("job_id", "state", "execution_phase", "elapsed_ms", "attention_reason")
    active = [{key: job[key] for key in fields if key in job}
              for job in jobs if job.get("pane") == result["session"]["pane"]
              and job.get("execution_phase") == "EXECUTING"]
    if active:
        result["current_jobs"] = active
    if args.detailed:
        result["diagnostics"] = {
            "bridge": {key: info.get(key) for key in ("name", "version", "api_version")},
            "capabilities": {key: info.get(key) for key in
                             ("run_auto_request_id", "terminal_run", "model_tasks")}
        }
    return result


def handle_context_command(args):
    if args.command not in {"context", "bootstrap"}:
        return None
    result = bootstrap(args) if args.command == "bootstrap" else read_context(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
