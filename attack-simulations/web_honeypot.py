#!/usr/bin/env python3
from http.server import HTTPServer, BaseHTTPRequestHandler
import datetime

LOG_FILE = "/var/log/auth.log"
PORT = 8080

class HoneypotHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        ts = datetime.datetime.now().strftime("%b %d %H:%M:%S")
        client_ip = self.client_address[0]
        log_entry = f"{ts} soc-host webhoneypot: [HONEYPOT-404] src={client_ip} path={self.path} status=404\n"
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(log_entry)
        self.send_response(404)
        self.end_headers()
    def log_message(self, format, *args):
        pass

if __name__ == "__main__":
    print(f"[*] Starting Web Honeypot on port {PORT}...")
    server = HTTPServer(("0.0.0.0", PORT), HoneypotHandler)
    server.serve_forever()
