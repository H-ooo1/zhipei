"""直面 RiskFit 服务管理：智能启动/停止（桌面 bat 调用本脚本）。

启动: python server_manager.py start   → 端口未占用才启动（os.system start 方式）
停止: python server_manager.py stop    → 按端口精确杀进程（GBK 解码）
"""
import os
import socket
import subprocess
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(BASE_DIR, "backend")
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
PYTHON_EXE = r"C:\Users\huhan\.conda\envs\fintech\python.exe"
NODE_EXE = r"C:\Users\huhan\.workbuddy\binaries\node\versions\22.23.4-6\node.exe"
RUN_BACKEND = os.path.join(BASE_DIR, "backend_run.py")
RUN_FRONTEND = os.path.join(BASE_DIR, "frontend_run.py")
LOG_DIR = os.path.join(BACKEND_DIR, "logs")


WATCHDOG = os.path.join(BASE_DIR, "backend_watchdog.py")


def watchdog_running() -> bool:
    """检查看门狗进程是否存活（按命令行匹配）。"""
    try:
        out = subprocess.check_output(
            ["wmic", "process", "where", "name='python.exe'", "get", "commandline"],
            text=True, encoding="gbk", errors="ignore")
        return "backend_watchdog" in out
    except Exception:
        return False


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def log(msg: str) -> None:
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(os.path.join(LOG_DIR, "server_manager.log"), "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")


def start_all():
    results = []
    if not port_in_use(8000):
        os.system(f'start "RiskFit-Backend" /min "{PYTHON_EXE}" "{RUN_BACKEND}"')
        results.append("后端 8000 → 已启动")
    else:
        results.append("后端 8000 → 已在运行，跳过")
    if not port_in_use(5173):
        os.system(f'start "RiskFit-Frontend" /min "{PYTHON_EXE}" "{RUN_FRONTEND}"')
        results.append("前端 5173 → 已启动")
    else:
        results.append("前端 5173 → 已在运行，跳过")

    # 看门狗：常驻巡检 8000，后端死亡 30 秒自动拉起（本启动器的核心保障）
    if not watchdog_running():
        os.system(f'start "zhipie-watchdog" /min "{PYTHON_EXE}" "{WATCHDOG}"')
        results.append("看门狗 → 已启动（30秒巡检自愈）")
    else:
        results.append("看门狗 → 已在运行，跳过")

    ok_b = ok_f = False
    for _ in range(25):
        time.sleep(1)
        ok_b = ok_b or port_in_use(8000)
        ok_f = ok_f or port_in_use(5173)
        if ok_b and ok_f:
            break
    results.append(f"后端就绪: {'✓' if ok_b else '✗'} | 前端就绪: {'✓' if ok_f else '✗'}")
    msg = "\n".join(results)
    log(msg)
    print(msg)


def stop_all():
    results = []
    # 先停看门狗（否则它会 30 秒内把后端拉回来）
    try:
        out = subprocess.check_output(
            ["wmic", "process", "where", "name='python.exe'", "get", "processid,commandline"],
            text=True, encoding="gbk", errors="ignore")
        for line in out.splitlines():
            if "backend_watchdog" in line:
                pid = line.strip().split()[-1]
                if pid.isdigit():
                    subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True)
                    results.append(f"看门狗 → 已停止 (PID {pid})")
    except Exception:
        pass
    for port, name in ((8000, "后端"), (5173, "前端")):
        if port_in_use(port):
            out = subprocess.check_output("netstat -ano", text=True, encoding="gbk", errors="ignore")
            pids = set()
            for line in out.splitlines():
                if f":{port} " in line and "LISTENING" in line:
                    pids.add(int(line.split()[-1]))
            for pid in pids:
                subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
            results.append(f"{name} {port} → 已停止")
            log(f"停止 {name} {port} PID {pids}")
        else:
            results.append(f"{name} {port} → 本来就没在运行")
    print("\n".join(results))
    log("\n".join(results))


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "start"
    if action == "stop":
        stop_all()
    else:
        start_all()
