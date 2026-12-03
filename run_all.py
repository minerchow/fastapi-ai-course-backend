"""在 backend/ 目录下一键启停三个后端服务（FastAPI / MCP / Chroma）。

用法：
    python run_all.py start      # 启动全部（后台运行，日志写入 logs/）
    python run_all.py stop       # 停止全部
    python run_all.py status     # 查看运行状态
    python run_all.py restart    # 重启全部
    python run_all.py logs       # 实时跟踪全部日志（Ctrl+C 退出，不影响服务）

被 uv 管理的项目里，既可用 `uv run python run_all.py start`，
也可用激活了虚拟环境的 `python run_all.py start`。
"""
import os
import shutil
import signal
import subprocess
import sys
import time

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BACKEND_DIR, "logs")
PID_FILE = os.path.join(BACKEND_DIR, ".run_all.pid")
IS_WIN = os.name == "nt"

# 每个服务：名称 + 启动命令。若已处于虚拟环境中则直接调用可执行文件，
# 否则用 `uv run` 拉起（保留 README 里 chroma 的 --no-sync）。
def _services():
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix) or bool(
        os.environ.get("VIRTUAL_ENV")
    )
    exe = sys.executable

    def uv_or(mod_args, *, no_sync=False):
        if in_venv:
            return [exe] + mod_args
        prefix = ["uv", "run"] + (["--no-sync"] if no_sync else [])
        return prefix + mod_args

    def chroma_cmd(args, *, no_sync=False):
        # chroma 是控制台脚本而非 python 模块，不能 `-m chroma`
        if in_venv:
            script = shutil.which("chroma")
            if script is None:
                venv_bin = os.path.dirname(exe)
                script = os.path.join(
                    venv_bin, "chroma.exe" if IS_WIN else "chroma"
                )
            return [script] + args
        prefix = ["uv", "run"] + (["--no-sync"] if no_sync else [])
        return prefix + ["chroma"] + args

    return [
        (
            "fastapi",
            uv_or(
                ["-m", "uvicorn", "app.main:app", "--reload",
                 "--host", "127.0.0.1", "--port", "8000"],
            ),
        ),
        ("mcp", uv_or(["-m", "app.mcp_server"])),
        (
            "chroma",
            chroma_cmd(
                ["run", "--host", "127.0.0.1", "--port", "8002",
                 "--path", "./data/chroma"],
                no_sync=True,
            ),
        ),
    ]


def _popen_kwargs():
    """让子进程脱离当前控制台，成为独立进程组，便于整组停止。"""
    kwargs = {"cwd": BACKEND_DIR, "stdout": subprocess.DEVNULL,
              "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL}
    if IS_WIN:
        # CREATE_NEW_PROCESS_GROUP 便于发送信号；DETACHED 使其脱离父控制台
        kwargs["creationflags"] = (
            subprocess.CREATE_NEW_PROCESS_GROUP
            | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        )
    else:
        kwargs["start_new_session"] = True
    return kwargs


def _read_pids():
    if not os.path.exists(PID_FILE):
        return []
    pids = []
    with open(PID_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    pids.append(int(line))
                except ValueError:
                    pass
    return pids


def _is_alive(pid):
    if IS_WIN:
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}"],
            capture_output=True, text=True,
        )
        return str(pid) in out.stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _kill(pid):
    if IS_WIN:
        # /T 连同子进程树（uv -> python -> reload worker）一起结束
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(pid)],
            capture_output=True, text=True,
        )
    else:
        try:
            os.killpg(os.getpgid(pid), signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            return
        for _ in range(20):
            if not _is_alive(pid):
                break
            time.sleep(0.2)
        if _is_alive(pid):
            try:
                os.killpg(os.getpgid(pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass


def cmd_start():
    existing = [p for p in _read_pids() if _is_alive(p)]
    if existing:
        print(f"检测到已有服务在运行（PID: {existing}），请先执行 stop。")
        return 1

    os.makedirs(LOG_DIR, exist_ok=True)
    launched = []
    procs = []
    for name, command in _services():
        log_path = os.path.join(LOG_DIR, f"{name}.log")
        logf = open(log_path, "a", encoding="utf-8", buffering=1)
        kwargs = _popen_kwargs()
        kwargs["stdout"] = logf
        try:
            p = subprocess.Popen(command, **kwargs)
        except FileNotFoundError:
            print(f"启动 {name} 失败，找不到命令：{' '.join(command)}")
            continue
        procs.append((p, logf))
        launched.append((name, p.pid, command))
        logf.close()

    with open(PID_FILE, "w", encoding="utf-8") as f:
        for _, pid, _ in launched:
            f.write(f"{pid}\n")

    time.sleep(1.0)
    print("已启动：")
    for name, pid, cmd in launched:
        alive = "运行中" if _is_alive(pid) else "已退出，请查看日志"
        print(f"  [{name}] pid={pid} ({alive})  日志: logs/{name}.log")
        print(f"         $ {' '.join(cmd)}")
    if not launched:
        print("没有任何服务被启动。")
    return 0


def cmd_stop():
    pids = _read_pids()
    if not pids:
        print("没有记录中的服务，可能已停止。")
        return 0
    for pid in pids:
        if _is_alive(pid):
            _kill(pid)
            print(f"已停止 pid={pid}")
        else:
            print(f"pid={pid} 已不在运行")
    if os.path.exists(PID_FILE):
        os.remove(PID_FILE)
    return 0


def cmd_status():
    pids = _read_pids()
    if not pids:
        print("无运行记录（未启动或已停止）。")
        return 0
    for pid in pids:
        print(f"  pid={pid}: {'运行中' if _is_alive(pid) else '已停止'}")
    return 0


def cmd_logs():
    names = [n for n, _ in _services()]
    paths = [os.path.join(LOG_DIR, f"{n}.log") for n in names]
    missing = [p for p in paths if not os.path.exists(p)]
    for p in missing:
        open(p, "a", encoding="utf-8").close()
    print(f"跟踪日志：{', '.join(paths)}  (Ctrl+C 退出，不影响服务)\n")
    try:
        tail_args = ["-f"] + ["-n", "50"]
        subprocess.run(["tail", *tail_args, *paths])
    except FileNotFoundError:
        # Windows 无 tail 时的退化实现
        pos = {p: os.path.getsize(p) for p in paths}
        while True:
            for p in paths:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    f.seek(pos[p])
                    chunk = f.read()
                    if chunk:
                        sys.stdout.write(f"[{os.path.basename(p)}] {chunk}")
                        sys.stdout.flush()
                    pos[p] = f.tell()
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n已停止查看日志。")
    return 0


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    action = sys.argv[1]
    handlers = {
        "start": cmd_start,
        "stop": cmd_stop,
        "status": cmd_status,
        "restart": lambda: (cmd_stop(), time.sleep(1.0), cmd_start())[-1],
        "logs": cmd_logs,
    }
    handler = handlers.get(action)
    if handler is None:
        print(f"未知命令：{action}\n可用命令：start | stop | status | restart | logs")
        return 1
    return handler()


if __name__ == "__main__":
    sys.exit(main())
