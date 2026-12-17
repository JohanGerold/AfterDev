import hashlib
import json
import socket
import subprocess
import sys
from functools import partial
from pathlib import Path

import psutil
import pytest

from Project.runner.execution.sandbox import DATA_DIR, PROBE
from Project.runner.intake.registry import local_git
from Project.runner.tools import sandbox_preflight as preflight

ROOT = Path(__file__).resolve().parents[3]
BASE_ID = "sha256:" + "a" * 64
BUILT_ID = "sha256:" + "b" * 64
ALIASES = {"subject-alpha", "subject-beta"}


def tool(module, *args):
    return subprocess.run([sys.executable, "-B", "-m", f"Project.runner.tools.{module}", *map(str, args)],
                          cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120)


def save(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def mock_preflight(monkeypatch, evidence_root, command):
    for name in preflight.BASE_ENV.values():
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(preflight, "WORK_ROOT", evidence_root)
    monkeypatch.setattr(preflight, "wsl_status", lambda: {"status": "WSL2_PRESENT", "distros": []})
    monkeypatch.setattr(preflight.shutil, "which", lambda name: "docker")
    monkeypatch.setattr(preflight, "check_sandbox", partial(preflight.check_sandbox, docker_command=command))


def test_preflight_reports_unavailable_daemon(monkeypatch, capsys, evidence_root):
    def stopped(argv, **kwargs):
        if argv[5:] == ["info", "--format", "{{.OSType}}"]:
            raise subprocess.CalledProcessError(1, argv, stderr="Docker engine is stopped")
        pytest.fail("Preflight attempted a build or probe without the daemon")

    mock_preflight(monkeypatch, evidence_root, stopped)
    assert preflight.main(["--json", "--live-self-test", "--python-base-image", BASE_ID]) == 1
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert captured.err == ""
    assert report["status"] == report["daemon"]["status"] == "DOCKER_DAEMON_UNAVAILABLE"
    assert report["daemon"]["detail"] == "Docker engine is stopped"
    assert report["dockerCli"] == {"present": True}
    assert report["liveSelfTest"]["status"] == "NOT_RUN"
    assert report["baseImages"]["python-store-v1"]["status"] == "NOT_CHECKED"
    assert any(report["daemon"]["host"] in step and "info --format" in step for step in report["remediation"])
    if sys.platform == "win32":
        assert any("Start menu" in step for step in report["remediation"])
        assert any("WSL 2 based engine" in step for step in report["remediation"])


def test_wsl_preflight_decodes_utf16_distro_status_on_windows(monkeypatch):
    monkeypatch.setattr(preflight.sys, "platform", "win32")
    monkeypatch.setattr(preflight.shutil, "which", lambda name: "wsl.exe")
    calls = []

    def wsl(argv, **kwargs):
        calls.append(argv)
        results = {"--quiet": "docker-desktop\r\nUbuntu Staging\r\n",
                   "--verbose": "  NAME             STATE     VERSION\r\n"
                                "  docker-desktop   Stopped   2\r\n* Ubuntu Staging   Running   1\r\n"}
        return subprocess.CompletedProcess(argv, 0, results[argv[-1]].encode("utf-16-le"), b"")

    monkeypatch.setattr(preflight.subprocess, "run", wsl)
    report = preflight.wsl_status()
    assert calls == [["wsl.exe", "--list", "--quiet"], ["wsl.exe", "--list", "--verbose"]]
    assert report["status"] == "WSL2_PRESENT"
    assert report["distros"] == [{"name": "docker-desktop", "version": 2, "state": "Stopped"},
                                 {"name": "Ubuntu Staging", "version": 1, "state": "Running"}]


@pytest.mark.parametrize(("args", "base_status", "live_status"), [
    ([], "NOT_CONFIGURED", "NOT_REQUESTED"),
    (["--python-base-image", BASE_ID], "PRELOADED", "NOT_REQUESTED"),
    (["--live-self-test"], "NOT_CONFIGURED", "BLOCKED"),
    (["--live-self-test", "--python-base-image", BUILT_ID], "SANDBOX_BASE_NOT_PRELOADED", "BLOCKED"),
])
def test_preflight_reachable_without_verified_live_run(monkeypatch, capsys, evidence_root, args, base_status, live_status):
    def docker(argv, **kwargs):
        command = argv[5:]
        if command[0] == "info":
            return subprocess.CompletedProcess(argv, 0, "linux", "")
        assert command[:2] == ["image", "inspect"]
        if command[2] != BASE_ID:
            raise subprocess.CalledProcessError(1, argv)
        image = {"Id": BASE_ID, "Os": "linux", "Config": {}}
        return subprocess.CompletedProcess(argv, 0, json.dumps([image]), "")

    mock_preflight(monkeypatch, evidence_root, docker)
    assert preflight.main(["--json", *args]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "DAEMON_REACHABLE_UNVERIFIED"
    assert report["daemon"]["status"] == "LINUX_DAEMON_REACHABLE"
    assert report["baseImages"]["python-store-v1"]["status"] == base_status
    assert report["liveSelfTest"]["status"] == live_status


@pytest.mark.parametrize("node_flags", [[], ["--node-base-image", BUILT_ID], ["--node-base-image", BASE_ID]])
def test_preflight_live_self_test_against_mock_docker(monkeypatch, capsys, evidence_root, node_flags):
    calls = []
    launches = 0
    volume = None
    marker = None

    def docker(argv, **kwargs):
        nonlocal launches, volume, marker
        if argv[0] == "git":
            return subprocess.run(argv, **kwargs)
        args = argv[5:]
        calls.append(args)
        output = ""
        if args[0] == "info":
            output = "linux"
        elif args[:2] == ["image", "inspect"]:
            if args[2] != BASE_ID:
                raise subprocess.CalledProcessError(1, argv)
            output = json.dumps([{"Id": BASE_ID, "Os": "linux", "Config": {}}])
        elif args[0] == "build":
            assert {"--network=none", "--pull=false"} <= set(args)
            context = Path(args[-1])
            assert {path.name for path in context.iterdir()} == {"app.py", "requirements.lock"}
            assert "threading.Event().wait()" in (context / "app.py").read_text(encoding="utf-8")
            Path(args[args.index("--iidfile") + 1]).write_text(BUILT_ID, encoding="ascii")
        elif args[:2] == ["network", "create"]:
            assert "--internal" in args
        elif args[:2] == ["network", "inspect"]:
            output = json.dumps([{"Internal": True}])
        elif PROBE in args:
            assert args[args.index("--network") + 1].startswith("afterdev-")
            output = json.dumps({"clockDomainId": "linux:CLOCK_MONOTONIC:fake", "bootId": "fake",
                                 "kernel": "test", "implementation": "test", "egressBlocked": True,
                                 "monotonicNs": len(calls)})
        elif args[:2] == ["volume", "create"]:
            volume = args[-1]
        elif args[0] == "run" and "--detach" in args:
            launches += 1
        elif args[:2] == ["container", "inspect"]:
            output = json.dumps([{"Id": str(launches), "HostConfig": {"ReadonlyRootfs": True},
                                  "Mounts": [{"Type": "volume", "Name": volume, "Destination": DATA_DIR, "RW": True}]}])
        elif preflight.WRITE_MARKER in args:
            assert launches == 1
            marker = args[-1]
        elif preflight.READ_MARKER in args:
            assert launches == 2 and marker is not None
            output = marker
        return subprocess.CompletedProcess(argv, 0, output, "")

    mock_preflight(monkeypatch, evidence_root, docker)
    ready = BUILT_ID not in node_flags
    assert preflight.main(["--json", "--live-self-test", "--python-base-image", BASE_ID, *node_flags]) == (0 if ready else 1)
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == ("READY" if ready else "DAEMON_REACHABLE_UNVERIFIED")
    assert report["baseImages"]["python-store-v1"]["status"] == "PRELOADED"
    assert report["baseImages"]["node-store-v1"]["status"] == (
        "NOT_CONFIGURED" if not node_flags else "PRELOADED" if ready else "SANDBOX_BASE_NOT_PRELOADED"
    )
    assert report["liveSelfTest"]["status"] == "PASS"
    assert report["liveSelfTest"]["buildImageId"] == BUILT_ID
    assert all(report["liveSelfTest"][field] for field in ("egressBlocked", "internalNetwork", "containerRecreated",
                                                           "readOnlyRootfs", "volumeOnlyPersistence"))
    assert [args[:2] for args in calls[-4:]] == [["rm", "-f"], ["volume", "rm"], ["network", "rm"], ["image", "rm"]]
    assert not list(evidence_root.glob("sandbox-preflight-*"))


@pytest.mark.parametrize("mode", ["reuse-current-python", "fresh-venv"])
def test_rehearsal_end_to_end(evidence_root, mode):
    output = evidence_root / f"rehearsal-{mode}.json"
    completed = tool("rehearse_clean_env", f"--{mode}", "--output", output)
    assert completed.returncode == 0, (completed.stderr, completed.stdout, read(output) if output.exists() else None)
    report = read(output)
    assert report["version"] == 1 and report["criterion"] == "R-04"
    assert report["scope"] == "same_host_isolated_rehearsal"
    assert report["evidenceKind"] == "automated_supporting_evidence"
    assert report["status"] == "REHEARSAL_SUCCEEDED"
    assert report["platform"]["system"] and report["python"]["version"]
    assert {"fastapi", "uvicorn", "psutil"} <= report["installedPackages"].keys()
    assert report["startedUtc"] <= report["finishedUtc"] and report["durationSeconds"] > 0
    assert report["friction"] == [] and report["workspaceRemoved"]
    commands = report["commands"]
    assert all(command["durationSeconds"] > 0 and command["returnCode"] == 0 for command in commands)
    if mode == "fresh-venv":
        assert report["python"]["prefix"] != report["python"]["basePrefix"]
        assert commands[0]["argv"][2:6] == ["-m", "venv", "--system-site-packages", "--without-pip"]
        assert report["dependencySource"] in {"system_site_packages", "current_venv_and_system_site_packages"}
    assert [command["argv"][3] for command in commands[-2:]] == ["Project.runner.api.run_server"] * 2
    assert all(command["argv"][-3:] == ["--port", "0", "--stop-on-stdin-eof"] for command in commands[-2:])
    assert report["runtimeReset"]["removed"] and report["runtimeReset"]["emptyBeforeRestart"]
    assert report["oldTokenStatusAfterReset"] == 401
    for instance in report["servers"]:
        assert instance["cleanStop"] and instance["portReleased"]
        assert instance["leakedPids"] == instance["survivingPids"] == []
        assert not psutil.pid_exists(instance["pid"])
        assert not any(psutil.pid_exists(pid) for pid in instance["descendants"])
        with socket.socket() as connection:
            connection.settimeout(1)
            assert connection.connect_ex((instance["host"], instance["port"])) != 0
    http = {(check["phase"], check["method"], check["path"], check["status"]) for check in report["httpChecks"]}
    for phase in ("initial", "after-reset"):
        assert {(phase, "GET", path, 200) for path in ("/", "/check.html", "/api/v1/spec/verdict-map")} <= http
        assert (phase, "POST", "/api/v1/checks", 201) in http
    old_path, = [path for phase, method, path, status in http if phase == "after-reset" and status == 401]
    assert ("initial", "GET", old_path, 200) in http
    assert "buyerToken" not in output.read_text(encoding="utf-8")


def make_git_repo(path, tag, content):
    path.mkdir()
    local_git(str(path), "init", "--template=")
    (path / "version.txt").write_text(content, encoding="utf-8")
    local_git(str(path), "add", "version.txt")
    identity = ("-c", "user.name=AfterDev Test", "-c", "user.email=tests@example.test")
    try:
        local_git(str(path), *identity, "-c", "commit.gpgsign=false", "commit", "-m", "Test source")
        local_git(str(path), *identity, "-c", "tag.gpgsign=false", "tag", "-m", "Test source", tag)
        return local_git(str(path), "rev-parse", "HEAD")
    finally:
        for item in (path / ".git" / "objects").rglob("*"):
            if item.is_file():
                item.chmod(0o644)


def test_custodian_seal_shuffle_reveal_and_reject_tampering(evidence_root):
    root = evidence_root / "custody"
    root.mkdir()
    repo_a, repo_b = (root / "private-orchid-app", root / "private-maple-app")
    tag_a, tag_b = "blind-test-v1", "clean-control-v2"
    commit_a = make_git_repo(repo_a, tag_a, "A")
    commit_b = make_git_repo(repo_b, tag_b, "B")
    expected = {"case-57": {"headlineKey": "requiredFailure"}, "case-92": {"headlineKey": "allPassed"}}
    seals, reveals = [], []
    for label, verdict in expected.items():
        expectation = save(root / f"{label}.json", verdict)
        seal, reveal = (root / f"{label}.seal.json", root / f"{label}.reveal.local.json")
        pin_args = ["--commit", commit_a] if label == "case-57" else []
        completed = tool("blind_custodian", "seal-expectation", "--label", label, "--expected-json", expectation,
                         "--out-seal", seal, "--out-reveal", reveal, *pin_args)
        assert completed.returncode == 0, completed.stderr
        seals.append(seal)
        reveals.append(reveal)
        seal_keys = {"version", "label", "commitmentSha256", "sealedUtc"}
        if pin_args:
            seal_keys.add("pinnedCommit")
            assert read(seal)["pinnedCommit"] == read(reveal)["pinnedCommit"] == commit_a
        assert read(seal).keys() == seal_keys
        assert read(reveal).keys() == seal_keys | {"nonce", "expected"}
        assert read(seal)["version"] == 2
        assert len(bytes.fromhex(read(reveal)["nonce"])) == 32

    public, secret = (root / "public-handles.json", root / "mapping.local.json")
    completed = tool("blind_custodian", "shuffle-register", "--repo-a", repo_a, "--ref-a", tag_a,
                     "--recipe-a", "node-store-v1", "--expectation-label-a", "case-57", "--repo-b", repo_b,
                     "--ref-b", commit_b, "--recipe-b", "python-store-v1", "--expectation-label-b", "case-92",
                     "--out-public", public, "--out-secret", secret)
    assert completed.returncode == 0, completed.stderr
    handles = read(public)
    assert handles.keys() == {"subjects", "mappingCommitmentSha256"}
    assert handles["subjects"].keys() == ALIASES
    assert all(subject.keys() == {"pinnedCommit"} for subject in handles["subjects"].values())
    assert {subject["pinnedCommit"] for subject in handles["subjects"].values()} == {commit_a, commit_b}
    public_text = public.read_text(encoding="utf-8")
    for private in (repo_a.name, repo_b.name, tag_a, tag_b, "case-57", "case-92", "node-store-v1", "python-store-v1"):
        assert private not in public_text

    results = save(root / "results.json", {"subjects": {
        alias: {"pinnedCommit": pin["pinnedCommit"], "inputDigest": hashlib.sha256(alias.encode()).hexdigest(),
                "verdict": expected["case-57" if pin["pinnedCommit"] == commit_a else "case-92"]}
        for alias, pin in handles["subjects"].items()
    }})
    frozen = hashlib.sha256(results.read_bytes()).hexdigest()
    verify = ["reveal-and-verify", "--public", public, "--secret", secret, "--seals", *seals,
              "--reveals", *reversed(reveals), "--results", results, "--results-sha256", frozen]
    completed = tool("blind_custodian", *verify)
    assert completed.returncode == 0, completed.stderr
    report = json.loads(completed.stdout)
    assert report["commitmentsVerified"] == 3 and report["frozenResultsDigestVerified"]
    assert report["counts"] == {"subjects": 2, "matched": 2, "mismatched": 0, "missingResult": 0,
                                "noSealedExpectation": 0}
    labels = {commit_a: repo_a.name, commit_b: repo_b.name}
    assert {alias: row["label"] for alias, row in report["subjects"].items()} == {
        alias: labels[handle["pinnedCommit"]] for alias, handle in handles["subjects"].items()
    }

    def reject(path, tamper, message):
        saved = path.read_bytes()
        doc = read(path)
        tamper(doc)
        save(path, doc)
        failed = tool("blind_custodian", *verify)
        assert failed.returncode != 0 and not failed.stdout and message in failed.stderr
        assert repo_a.name not in failed.stderr and repo_b.name not in failed.stderr
        path.write_bytes(saved)

    reject(reveals[0], lambda doc: doc.update(nonce="0" * 64), "Commitment mismatch")
    reject(reveals[0], lambda doc: doc["expected"].update(headlineKey="allPassed"), "Commitment mismatch")
    reject(seals[0], lambda doc: doc.update(sealedUtc="2020-01-01T00:00:00Z"), "Commitment mismatch")
    reject(reveals[0], lambda doc: doc.update(sealedUtc="2020-01-01T00:00:00Z"), "Commitment mismatch")
    reject(seals[0], lambda doc: doc.update(pinnedCommit=commit_b), "Commitment mismatch")
    reject(reveals[0], lambda doc: doc.update(pinnedCommit=commit_b), "Commitment mismatch")
    reject(seals[0], lambda doc: doc.update(version=1), "Unsupported expectation seal version")
    reject(seals[1], lambda doc: doc.update(commitmentSha256="f" * 64), "Commitment mismatch")
    reject(secret, lambda doc: doc["mapping"]["subject-alpha"].update(label="substituted"), "Commitment mismatch")
    reject(public, lambda doc: doc["subjects"]["subject-beta"].update(pinnedCommit="f" * 40), "Public pin")
    reject(results, lambda doc: doc["subjects"].pop("subject-alpha"), "Results snapshot digest mismatch")

    wrong_seal, wrong_reveal = root / "wrong-seal.json", root / "wrong-reveal.json"
    completed = tool("blind_custodian", "seal-expectation", "--label", "case-57", "--commit", commit_b,
                     "--expected-json", root / "case-57.json", "--out-seal", wrong_seal, "--out-reveal", wrong_reveal)
    assert completed.returncode == 0, completed.stderr
    wrong_pin = [wrong_seal if arg == seals[0] else wrong_reveal if arg == reveals[0] else arg for arg in verify]
    completed = tool("blind_custodian", *wrong_pin)
    assert completed.returncode != 0 and not completed.stdout and "Expectation pin differs" in completed.stderr

    assert tool("blind_custodian", *verify, "--fail-on-mismatch").returncode == 0
    result_doc = read(results)
    result_doc["subjects"]["subject-alpha"]["verdict"] = {"headlineKey": "blocked"}
    save(results, result_doc)
    completed = tool("blind_custodian", *verify[:-2])
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["counts"]["mismatched"] == 1
    mismatch_digest = hashlib.sha256(results.read_bytes()).hexdigest()
    completed = tool("blind_custodian", *verify[:-1], mismatch_digest, "--fail-on-mismatch")
    assert completed.returncode == 2, completed.stderr
    assert json.loads(completed.stdout)["counts"]["mismatched"] == 1
