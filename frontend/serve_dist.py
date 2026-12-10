"""dist 静态托管（SPA 回退到 index.html）。"""
import http.server
import os

DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dist")

class SPAHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=DIST, **kw)

    def do_GET(self):
        # 非 /api 路径且文件不存在 → 回退 index.html（SPA 路由）
        path = self.translate_path(self.path)
        if not self.path.startswith("/api") and (not os.path.exists(path) or os.path.isdir(path)):
            self.path = "/index.html"
        super().do_GET()

if __name__ == "__main__":
    http.server.test(HandlerClass=SPAHandler, port=5173)
