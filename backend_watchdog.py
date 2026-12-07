"""后端看门狗：常驻检测 8000 端口，死亡自动拉起（分离进程）。"""
import os
import socket
import subprocess
import time

BASE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(BASE, "backend")
RUNNER = os.path.join(BASE, "backend_run.py")
PYTHON = r"C://Users//huhan//.conda//envs//fintech//python.exe"


def alive() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", 8000)) == 0


def spawn():
    env = {**os.environ}
    for k in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"):
        env.pop(k, None)
    # CREATE_BREAKAWAY_FROM_JOB：允许脱离作业对象（会话回收不连带）
    subprocess.Popen(
        [PYTHON, RUNNER],
        cwd=BACKEND, env=env,
        creationflags=0x00000008 | 0x01000000,  # DETACHED | BREAKAWAY
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


if __name__ == "__main__":
    print(f"[watchdog] 启动，每30秒巡检 8000")
    while True:
        try:
            if not alive():
                print(f"[watchdog] {time.strftime('%H:%M:%S')} 后端死亡，拉起")
                spawn()
                time.sleep(20)  # 给启动留时间
        except Exception as exc:
            print(f"[watchdog] err: {exc}")
        time.sleep(30)
