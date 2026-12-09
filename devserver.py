"""开发 / 测试用：在普通浏览器里打开界面（http://127.0.0.1:端口/），后台接口与桌面版完全相同。

用法：python devserver.py [端口]   （只监听本机 127.0.0.1）
环境变量 WENSUO_DATA 可指定数据目录（测试时用临时目录，不影响正式数据）。
"""
import http.server
import json
import os
import sys
import threading

import backend
import config

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "webui")
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "application/javascript; charset=utf-8", ".svg": "image/svg+xml"}


def make_handler(bridge):
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, data, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = self.path.split("?")[0].split("#")[0]
            if path == "/":
                path = "/index.html"
            fp = os.path.normpath(os.path.join(WEB, path.lstrip("/")))
            if not fp.startswith(WEB) or not os.path.isfile(fp):
                return self._send(404, b"not found", "text/plain")
            with open(fp, "rb") as f:
                data = f.read()
            if fp.endswith("index.html"):
                data = data.replace(b"<!--DEV-->", b"<script>window.WS_DEV = true;</script>")
            self._send(200, data, TYPES.get(os.path.splitext(fp)[1], "application/octet-stream"))

        def do_POST(self):
            if self.path != "/api/call":
                return self._send(404, b"{}", "application/json")
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8"))
            res = bridge.call(req.get("name"), req.get("args") or [])
            self._send(200, json.dumps(res, ensure_ascii=False, default=str).encode("utf-8"),
                       "application/json; charset=utf-8")
    return H


def serve(port=0, data_dir=None):
    if data_dir:
        os.makedirs(data_dir, exist_ok=True)
        config.data_dir = lambda: data_dir
    b = backend.Backend(data_dir)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), make_handler(backend.Bridge(b)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, b


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    srv, b = serve(port, os.environ.get("WENSUO_DATA"))
    print("文索界面：http://127.0.0.1:%d/" % srv.server_address[1], flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        b.shutdown()
