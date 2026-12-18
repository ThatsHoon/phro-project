import http.server
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
FILES = {
    "/audit.js": ROOT / "audit.js",
    "/measure.js": ROOT / "upstream" / "viewport-audit" / "measure.js",
}


class Handler(http.server.BaseHTTPRequestHandler):
    def head(self, code, size=0):
        self.send_response(code)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Content-Type", "text/javascript; charset=utf-8")
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def do_OPTIONS(self):
        self.head(204)

    def do_GET(self):
        path = FILES.get(self.path.split("?")[0])
        if not path:
            self.head(404)
            return
        body = path.read_bytes()
        self.head(200, len(body))
        self.wfile.write(body)

    def log_message(self, *args):
        pass


port = int(sys.argv[1]) if len(sys.argv) > 1 else 8737
server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
print(f"SERVING\thttp://127.0.0.1:{port}", flush=True)
server.serve_forever()
