import os
from wsgiref.simple_server import make_server

from orderflow.web import app

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    with make_server("127.0.0.1", port, app) as server:
        print("serving on http://127.0.0.1:%d" % port)
        server.serve_forever()
