"""前端启动包装。"""
import os
import sys
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend", "logs", "frontend.log")
os.makedirs(os.path.dirname(LOG), exist_ok=True)
sys.stdout = open(LOG, "ab", buffering=0)
sys.stderr = sys.stdout
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend"))
os.execv(r"C:/Users/huhan/.workbuddy/binaries/node/versions/22.23.4-6/node.exe",
         [r"C:/Users/huhan/.workbuddy/binaries/node/versions/22.23.4-6/node.exe",
          "node_modules/vite/bin/vite.js", "--port", "5173"])
