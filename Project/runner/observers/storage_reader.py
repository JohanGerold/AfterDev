import shutil
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from ..execution.canonical import canonical, sha256

STORAGE = {
    "dbRelativePath": "orders.db", "table": "orders", "columns": {
        "correlationId": "correlation_id", "orderId": "order_id", "customerEmail": "customer_email",
        "amountMinor": "amount_minor", "currency": "currency",
    },
}


@contextmanager
def scratch_directory(root):
    path = Path(root) / uuid4().hex
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path)


def database_read(journal, data_dir, mapping, correlation, scratch):
    result = {"ok": False, "error": None, "dbSha256": None, "rowCount": None, "rows": []}
    try:
        source = (data_dir / mapping["dbRelativePath"]).resolve()
        if not source.is_relative_to(data_dir.resolve()):
            raise ValueError("Database is outside DATA_DIR")
        with scratch_directory(scratch) as directory:
            target = directory / "snapshot.db"
            sources = [source.with_name(source.name + part) for part in ("", "-wal", "-shm")]
            before = {file: stamp(file) for file in sources}
            for file, metadata in before.items():
                if metadata:
                    shutil.copyfile(file, target.with_name(target.name + file.name[len(source.name):]))
            if before != {file: stamp(file) for file in sources}:
                raise OSError("Database changed during capture")
            result["dbSha256"] = sha256(target.read_bytes())
            columns = mapping["columns"]
            names = ", ".join(f"{quoted(value)} AS {quoted(key)}" for key, value in columns.items())
            query = f"SELECT {names} FROM {quoted(mapping['table'])} WHERE {quoted(columns['correlationId'])} = ?"
            with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                rows = [dict(row) for row in db.execute(query, (correlation,))]
            if any(type(item) not in (str, int) for row in rows for item in row.values()):
                raise ValueError("Invalid mapped column types")
            result.update(ok=True, rowCount=len(rows), rows=rows)
    except (OSError, sqlite3.Error, ValueError) as exc:
        result["error"] = type(exc).__name__
    journal.emit("storage-read", result)
    return result["ok"] and result["rowCount"] == 1


def quoted(name):
    return '"' + name.replace('"', '""') + '"'


def stamp(file):
    try:
        stat = file.stat()
        return stat.st_size, stat.st_mtime_ns, stat.st_ino
    except FileNotFoundError:
        return None


def datadir_hash(journal, directory, phase, excludes):
    files = []
    for file in sorted(directory.rglob("*"), key=lambda p: p.relative_to(directory).as_posix().encode("utf-8")):
        if file.is_symlink() or file.is_junction():
            raise ValueError("Linked DATA_DIR content")
        if file.is_file() and file.name not in excludes:
            files.append({"path": file.relative_to(directory).as_posix(), "sha256": sha256(file.read_bytes())})
    journal.emit("datadir-hash", {"phase": phase, "treeSha256": sha256(canonical(files)), "fileCount": len(files)})


def volume_identity(journal, directory, phase):
    stat = directory.stat()
    identity = sha256(f"{stat.st_dev}:{stat.st_ino}:{directory.resolve()}".encode("utf-8"))
    journal.emit("volume-identity", {"phase": phase, "volumeId": identity})
