"""Install the owned-fixture instrumentation before entering the copied artifact."""
import json
import sys
from asyncio import Runner

from ..observers.egress_tripwire import install_tripwire, reporter


def main():
    settings = json.loads(sys.argv[1])
    from pathlib import Path
    sys.path.insert(0, str(Path(settings["artifact"]).resolve()))
    commit = reporter(settings["storagePort"], settings["storageToken"])
    with Runner() as runner:
        runner.get_loop()  # Windows asyncio establishes its internal loopback socket pair here.
        install_tripwire(settings["egressPort"], settings["egressToken"], settings["allowedPorts"])
        from app import build_server
        server = build_server(lambda correlation, lo, hi: commit("commit-bracket", {
            "correlationId": correlation, "aLoNs": lo, "aHiNs": hi,
        }))
        runner.run(server.serve())


if __name__ == "__main__":
    main()
