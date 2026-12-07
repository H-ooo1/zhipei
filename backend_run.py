"""后端启动包装：OS 级日志重定向（dup2 固化 fd1/fd2，跨 execv 保留）+ execv uvicorn。"""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(BASE, "backend")
LOG = os.path.join(BACKEND, "logs", "backend.log")
os.makedirs(os.path.dirname(LOG), exist_ok=True)

log_fd = os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
os.dup2(log_fd, 1)  # OS 级 stdout → 日志文件（execv 后保留）
os.dup2(log_fd, 2)  # OS 级 stderr → 日志文件
os.close(log_fd)
os.chdir(BACKEND)

env = dict(os.environ)
for k in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"):
    env.pop(k, None)
env["PYTHONIOENCODING"] = "utf-8"

os.execve(r"C:/Users/huhan/.conda/envs/fintech/python.exe",
          [r"C:/Users/huhan/.conda/envs/fintech/python.exe", "-m", "uvicorn", "app.main:app", "--port", "8000"],
          env)
