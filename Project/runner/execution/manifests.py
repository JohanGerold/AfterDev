import importlib.metadata
import platform

from .canonical import canonical, sha256

EXCLUDED_NAMES = ("__pycache__", ".git", ".pytest_cache")
EXCLUDED_SUFFIXES = (".db", ".db-wal", ".db-shm", ".log", ".pyc")
FIXTURE_ROOT_METADATA = frozenset({"readme.md"})
DATA_EXCLUDES = ()
DEPENDENCIES = ("fastapi", "uvicorn", "pydantic", "qrcode", "Pillow", "aiosmtpd")
RESOURCES = ("clientSmtp", "agencySmtp", "clientVpa", "agencyVpa")
PROFILE_FIELDS = ("artifactDigest", "environmentDigest", "profile", "grants", "endpoints",
                  "stateGenerations", "declaredSubstitutions")
EXCLUSION_DIGEST = sha256(canonical({
    "names": list(EXCLUDED_NAMES), "suffixes": list(EXCLUDED_SUFFIXES), "data": list(DATA_EXCLUDES),
    "fixtureRootMetadata": sorted(FIXTURE_ROOT_METADATA),
}))


def artifact_files(directory):
    files = []
    for path in directory.rglob("*"):
        relative = path.relative_to(directory)
        if any(part in EXCLUDED_NAMES for part in relative.parts) or path.name.endswith(EXCLUDED_SUFFIXES):
            continue
        if path.is_symlink() or path.is_junction():
            raise ValueError("Linked artifact file")
        if path.is_file():
            raw = path.read_bytes()
            files.append({"path": relative.as_posix(), "class": "artifact", "sha256": sha256(raw), "size": len(raw)})
    return sorted(files, key=lambda file: file["path"].encode("utf-8"))


def artifact_digest(files):
    return sha256(canonical({"files": [file for file in files if file["class"] == "artifact"]}))


def environment(fault):
    decoder_distributions = importlib.metadata.packages_distributions().get("cv2", [])
    dependencies = sorted(
        ({"name": package, "version": importlib.metadata.version(package)}
         for package in (*DEPENDENCIES, *decoder_distributions)),
        key=lambda item: item["name"].encode("utf-8"),
    )
    return {
        "os": platform.platform(), "runtime": {"name": platform.python_implementation(), "version": platform.python_version()},
        "installedDependencies": dependencies, "initialDatasetSha256": sha256(canonical([])),
        "invariantConfig": {"fixtureFaultMode": fault, "testMode": True, "egressScope": "owned CPython fixture"},
        "observerImplementation": "AfterDev runner observation interface v1", "clockPolicy": "perf_counter_ns",
    }


def manifest(*, phase, profile, run_id, files, invariant, grants, endpoints, generations):
    result = {
        "v": 1, "phase": phase, "profile": profile, "runId": run_id, "files": files,
        "artifactDigest": artifact_digest(files), "environment": invariant,
        "environmentDigest": sha256(canonical(invariant)), "grants": grants, "endpoints": endpoints,
        "stateGenerations": generations,
        "declaredSubstitutions": {"recipient": "per-attempt", "clientVpa": "per-attempt", "ports": "per-profile"},
    }
    result["profileDigest"] = sha256(canonical({key: result[key] for key in PROFILE_FIELDS}))
    return result
