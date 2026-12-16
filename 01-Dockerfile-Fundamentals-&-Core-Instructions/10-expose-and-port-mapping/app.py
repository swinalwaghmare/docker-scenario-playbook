import sys, threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from flask import Flask

app = Flask(__name__)

@app.route("/")
def home():
    return "Hello from port 5000\n"

class Metrics(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers()
        self.wfile.write(b"metrics ok\n")

def run_metrics():
    HTTPServer(("0.0.0.0", 9090), Metrics).serve_forever()

if __name__ == "__main__":
    host = sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0"
    threading.Thread(target=run_metrics, daemon=True).start()
    app.run(host=host, port=5000)
    