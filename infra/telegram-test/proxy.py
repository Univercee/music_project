"""An HTTP proxy, as far as the test needs one (infra/telegram-test/test.sh). The proxy a
real installation uses is the repository telegram-proxy; this one stands for any.

It opens a tunnel (CONNECT) for whoever gives its password (PROXY_CREDENTIALS,
user:password) and refuses the rest with 407, as a proxy does; each tunnel's
destination goes to /tmp/tunnels, one per line.
"""

from __future__ import annotations

import base64
import os
import select
import socket
import socketserver

EXPECTED = "Basic " + base64.b64encode(os.environ["PROXY_CREDENTIALS"].encode()).decode()
TUNNELS = "/tmp/tunnels"


class Tunnel(socketserver.StreamRequestHandler):
    def refuse(self, status: bytes) -> None:
        self.wfile.write(b"HTTP/1.1 " + status + b"\r\nContent-Length: 0\r\n\r\n")

    def handle(self) -> None:
        request = self.rfile.readline().decode().split()
        headers = {}
        while line := self.rfile.readline().decode().strip():
            name, _, value = line.partition(":")
            headers[name.strip().lower()] = value.strip()
        if len(request) < 2 or request[0] != "CONNECT":
            self.refuse(b"405 Method Not Allowed")
            return
        if headers.get("proxy-authorization") != EXPECTED:
            self.refuse(b"407 Proxy Authentication Required")
            return
        host, _, port = request[1].rpartition(":")
        upstream = socket.create_connection((host, int(port)), timeout=10)
        with open(TUNNELS, "a") as tunnels:
            tunnels.write(request[1] + "\n")
        self.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        self.wfile.flush()
        ends = [self.connection, upstream]
        with upstream:
            while ready := select.select(ends, [], [], 30)[0]:
                for end in ready:
                    data = end.recv(65536)
                    if not data:
                        return
                    (upstream if end is self.connection else self.connection).sendall(data)


class Proxy(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    Proxy(("0.0.0.0", 8888), Tunnel).serve_forever()
