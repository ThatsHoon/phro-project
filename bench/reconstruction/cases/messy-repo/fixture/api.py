import json
from http.server import BaseHTTPRequestHandler, HTTPServer

MODEL = json.load(open("model.json"))


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/forecast":
            body = json.dumps({"forecast": MODEL["mean"]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), H).serve_forever()
