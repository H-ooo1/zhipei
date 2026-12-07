"""后端启动包装：进程内部重定向 stdout（DETACHED 无 console 场景必需）。"""
import os
import sys
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend", "logs", "backend.log")
os.makedirs(os.path.dirname(LOG), exist_ok=True)
sys.stdout = open(LOG, "ab", buffering=0)
sys.stderr = sys.stdout
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend"))
os.execv(r"C:/Users/huhan/.conda/envs/fintech/python.exe",
         [r"C:/Users/huhan/.conda/envs/fintech/python.exe", "-m", "uvicorn", "app.main:app", "--port", "8000"])
