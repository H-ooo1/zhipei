"""后端看门狗：常驻检测 8000 端口，死亡自动拉起（分离进程）。"""
import os
import socket
import subprocess
import sys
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


_last_backup_date = None


def daily_backup():
    """每日一次全库备份（mysqldump → data/backups/，保留最近 7 份）。"""
    global _last_backup_date
    today = time.strftime("%Y-%m-%d")
    if _last_backup_date == today:
        return
    _last_backup_date = today
    try:
        # 看门狗主进程需要能导入 app 配置（backend 加入 sys.path）
        sys.path.insert(0, os.path.join(BASE, "backend"))
        os.chdir(os.path.join(BASE, "backend"))
        from app.core.config import get_settings  # 复用服务配置

        url = get_settings().database_url
        # mysql+pymysql://user:pass@host:port/db → 解析
        import re as _re
        m = _re.match(r"mysql\+pymysql://([^:]+):([^@]+)@([^:/]+):(\d+)/(\w+)", url)
        if not m:
            print("[watchdog] 备份跳过：无法解析数据库配置")
            return
        user, pwd, host, port, dbname = m.groups()
        bdir = os.path.join(BASE, "backend", "data", "backups")
        os.makedirs(bdir, exist_ok=True)
        out = os.path.join(bdir, f"zhipie_{today}.sql")
        subprocess.run(
            [r"C://Program Files//MySQL//MySQL Server 8.4//bin//mysqldump.exe",
             f"-h{host}", f"-P{port}", f"-u{user}", f"-p{pwd}", dbname],
            stdout=open(out, "wb"), stderr=subprocess.DEVNULL, check=True)
        # 保留最近 7 份
        dumps = sorted(f for f in os.listdir(bdir) if f.endswith(".sql"))
        for old_f in dumps[:-7]:
            os.remove(os.path.join(bdir, old_f))
        print(f"[watchdog] {time.strftime('%H:%M')} 每日备份完成: {out} ({os.path.getsize(out)//1024}KB)")
    except FileNotFoundError:
        # mysqldump 不在默认路径 → 尝试常见安装位
        print("[watchdog] 备份跳过：未找到 mysqldump（数据仍由 MySQL 持久化保护）")
    except Exception as exc:
        print(f"[watchdog] 备份失败: {exc}")


if __name__ == "__main__":
    print(f"[watchdog] 启动，每30秒巡检 8000 + 每日自动备份")
    while True:
        try:
            if not alive():
                print(f"[watchdog] {time.strftime('%H:%M:%S')} 后端死亡，拉起")
                spawn()
                time.sleep(20)  # 给启动留时间
            else:
                daily_backup()  # 服务活着时做每日备份
        except Exception as exc:
            print(f"[watchdog] err: {exc}")
        time.sleep(30)
