import argparse
import sys
from pathlib import Path
from threading import Thread

import uvicorn

from .app import app, create_app


def main(argv=None):
    parser = argparse.ArgumentParser(description="Serve the local AfterDev API and viewer.")
    parser.add_argument("--runtime-dir", type=Path)
    parser.add_argument("--port", type=int, default=8787, help="Use 0 for an ephemeral loopback port.")
    parser.add_argument("--stop-on-stdin-eof", action="store_true")
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    application = app if args.runtime_dir is None else create_app(args.runtime_dir)
    server = uvicorn.Server(uvicorn.Config(application, host="127.0.0.1", port=args.port, access_log=False))
    if args.stop_on_stdin_eof:
        def stop_on_eof():
            sys.stdin.read()
            server.should_exit = True

        Thread(target=stop_on_eof, daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
