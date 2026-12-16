from .recording_proxy import Listener, read_http


def payment_sink(journal, port):
    def receive(handler):
        raw, _, _ = read_http(handler.rfile)
        peer, port = handler.client_address
        journal.emit("pay-callback", {
            "peer": f"{peer}:{port}", "listenerPort": handler.server.server_address[1],
        }, raw)
        handler.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 11\r\nContent-Type: application/json\r\n"
                            b"Connection: close\r\n\r\n{\"ok\":true}")

    return Listener(port, receive)
