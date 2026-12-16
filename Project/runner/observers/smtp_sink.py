import asyncio
import socket
from threading import Thread

from aiosmtpd.smtp import SMTP


class MailHandler:
    def __init__(self, journal, reject):
        self.journal = journal
        self.reject = reject

    async def handle_MAIL(self, server, session, envelope, address, mail_options):
        if self.reject:
            return "451 4.3.0 Synthetic route unavailable"
        envelope.mail_from = address
        envelope.mail_options.extend(mail_options)
        return "250 OK"

    async def handle_DATA(self, server, session, envelope):
        ip, port, *_ = session.peer
        self.journal.emit("smtp-message", {
            "mailFrom": envelope.mail_from, "rcptTo": envelope.rcpt_tos, "peer": f"{ip}:{port}",
        }, envelope.original_content)
        return "250 OK"


class SmtpSink:
    def __init__(self, journal, port, reject=False):
        self.loop = asyncio.new_event_loop()
        handler = MailHandler(journal, reject)
        listener = socket.socket()
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            try:
                listener.bind(("127.0.0.1", port))
            except OSError:
                if not port:
                    raise
                listener.bind(("127.0.0.1", 0))
            self.server = self.loop.run_until_complete(self.loop.create_server(
                lambda: SMTP(handler, decode_data=False, data_size_limit=4 * 1024 * 1024), sock=listener,
            ))
        except BaseException:
            listener.close()
            self.loop.close()
            raise
        self.port = self.server.sockets[0].getsockname()[1]
        self.thread = Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()

    def close(self):
        async def shutdown():
            self.server.close()
            await self.server.wait_closed()

        asyncio.run_coroutine_threadsafe(shutdown(), self.loop).result(5)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join()
        self.loop.close()
