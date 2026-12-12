"""Forward only the FZ3B Vision Console ports over the pinned SSH connection."""
import socket
import socketserver
import threading
from contextlib import ExitStack, contextmanager

from fz3b_ssh import open_link


def pump(source, target, observe=None):
    try:
        while True:
            data = source.recv(131072)
            if not data:
                break
            if observe:
                observe(data)
            target.sendall(data)
    except (EOFError, OSError):
        pass
    finally:
        try:
            target.shutdown(socket.SHUT_WR)
        except (EOFError, OSError):
            pass


class Forward(socketserver.BaseRequestHandler):
    def handle(self):
        dest = self.server.server_address
        with self.server.transport.open_channel('direct-tcpip', dest, self.client_address,
                                                timeout=5) as remote:
            sender = threading.Thread(target=pump, args=(self.request, remote), daemon=True)
            sender.start()
            pump(remote, self.request, self.server.observe)


@contextmanager
def forward(client, observers=None):
    with ExitStack() as stack:
        for port in (8765, 8766):
            server = stack.enter_context(socketserver.ThreadingTCPServer(
                ('127.0.0.1', port), Forward))
            server.daemon_threads = True
            server.transport = client.get_transport()
            server.observe = (observers or {}).get(port)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
        yield


if __name__ == '__main__':
    try:
        with open_link() as client, forward(client):
            print('Vision Console host 127.0.0.1 (SSH). Press Ctrl+C to disconnect.', flush=True)
            client.get_transport().join()
    except KeyboardInterrupt:
        pass
