"""Create and verify local commit-reveal records for a two-subject blind test."""

import argparse
import hmac
import json
import os
import re
import secrets
import sys
from pathlib import Path

from ..execution.canonical import PROJECT, sha256, utc_now
from ..intake.registry import COMMIT, SANDBOX_RECIPES, Registry, Source

VERSION = 1
SEAL_VERSION = 2
ALIASES = ("subject-alpha", "subject-beta")
HEX_256 = re.compile(r"[0-9a-f]{64}")
DEFAULT_SECRET = PROJECT / "private" / "mapping.local.json"


class CustodianError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise CustodianError(message)


def fields(value, names, message):
    require(isinstance(value, dict) and value.keys() == set(names.split()), message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate key in JSON input")
        result[key] = value
    return result


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def load_json(path):
    value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    canonical(value)  # Reject non-finite numbers and strings that cannot be encoded as UTF-8.
    return value


def valid_label(label):
    return isinstance(label, str) and 0 < len(label) <= 128 and label == label.strip() and label.isprintable()


def valid_hex(value, pattern=HEX_256):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def verify_hash(value, *hashes):
    computed = sha256(canonical(value))
    require(all(valid_hex(digest) and hmac.compare_digest(computed, digest) for digest in hashes),
            "Commitment mismatch")


def write_new(path, data, mode):
    payload = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), mode)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(payload)
    except BaseException:
        path.unlink()
        raise


def write_pair(public_path, public, private_path, private):
    require(public_path.resolve() != private_path.resolve(), "Public and private outputs must be distinct")
    private_path.parent.mkdir(parents=True, exist_ok=True, mode=0o777 if os.name == "nt" else 0o700)
    write_new(private_path, private, 0o600)
    try:
        write_new(public_path, public, 0o644)
    except BaseException:
        private_path.unlink()
        raise


def seal_expectation(args):
    require(valid_label(args.label), "Invalid expectation label")
    metadata = {"version": SEAL_VERSION, "label": args.label, "sealedUtc": utc_now()}
    if args.commit is not None:
        require(valid_hex(args.commit, COMMIT), "Expected a full pinned Git commit")
        metadata["pinnedCommit"] = args.commit
    payload = {**metadata, "nonce": secrets.token_hex(32), "expected": load_json(args.expected_json)}
    digest = sha256(canonical(payload))
    seal = {**metadata, "commitmentSha256": digest}
    reveal = {**payload, "commitmentSha256": digest}
    write_pair(args.out_seal, seal, args.out_reveal, reveal)


def shuffle_register(args):
    registry = Registry()
    subjects = []
    for key in ("a", "b"):
        repo = getattr(args, f"repo_{key}").resolve(strict=True)
        ref = getattr(args, f"ref_{key}")
        recipe = getattr(args, f"recipe_{key}")
        label = repo.name
        expectation_label = getattr(args, f"expectation_label_{key}") or label
        require(valid_label(label) and valid_label(expectation_label), "Invalid subject or expectation label")
        source = Source(f"registration-{key}", "git", ref, recipe, location=str(repo))
        try:
            registry.register(source)  # Resolve and validate the tag or full commit through local_git.
        except ValueError as exc:
            raise CustodianError("Each subject needs a local repository and a pinned tag or full commit") from exc
        pinned = registry.sources[source.handle]
        subjects.append({"label": label, "expectationLabel": expectation_label, "repo": pinned.location,
                         "ref": ref, "recipe": recipe, "pinnedCommit": pinned.pinned_commit})
    require(subjects[0]["repo"] != subjects[1]["repo"], "The subjects must use separate local repositories")
    require(subjects[0]["expectationLabel"] != subjects[1]["expectationLabel"], "Expectation labels must be distinct")
    if secrets.randbelow(2):
        subjects.reverse()
    mapping = dict(zip(ALIASES, subjects, strict=True))
    payload = {"nonce": secrets.token_hex(32), "mapping": mapping}
    digest = sha256(canonical(payload))
    public = {"subjects": {alias: {"pinnedCommit": entry["pinnedCommit"]} for alias, entry in mapping.items()},
              "mappingCommitmentSha256": digest}
    secret = {**payload, "mappingCommitmentSha256": digest}
    write_pair(args.out_public, public, args.out_secret, secret)


def verify_mapping(public, secret):
    fields(public, "subjects mappingCommitmentSha256", "Invalid public handles file")
    fields(secret, "nonce mapping mappingCommitmentSha256", "Invalid private mapping file")
    require(valid_hex(secret["nonce"]), "Invalid mapping nonce")
    mapping = secret["mapping"]
    fields(mapping, " ".join(ALIASES), "Invalid subject aliases in private mapping")
    fields(public["subjects"], " ".join(ALIASES), "Invalid subject aliases in public handles")
    verify_hash({"nonce": secret["nonce"], "mapping": mapping},
                public["mappingCommitmentSha256"], secret["mappingCommitmentSha256"])
    for alias, entry in mapping.items():
        fields(entry, "label expectationLabel repo ref recipe pinnedCommit", "Invalid private subject entry")
        require(valid_label(entry["label"]) and valid_label(entry["expectationLabel"]), "Invalid private subject label")
        commit = entry["pinnedCommit"]
        require(valid_hex(commit, COMMIT) and public["subjects"][alias] == {"pinnedCommit": commit},
                "Public pin does not match the committed mapping")
    require(len({entry["expectationLabel"] for entry in mapping.values()}) == len(ALIASES),
            "Duplicate expectation labels in mapping")
    return mapping


def verify_expectations(seal_paths, reveal_paths, mapping):
    metadata_keys = "version label sealedUtc"

    def by_label(paths, keys):
        indexed = {}
        for path in paths:
            record = load_json(path)
            require(isinstance(record, dict) and type(record.get("version")) is int
                    and record["version"] == SEAL_VERSION,
                    "Unsupported expectation seal version. Create a new seal with the current CLI.")
            pin_key = " pinnedCommit" if "pinnedCommit" in record else ""
            fields(record, metadata_keys + " commitmentSha256" + keys + pin_key, "Invalid expectation record fields")
            label = record["label"]
            require(valid_label(label) and label not in indexed, "Invalid or duplicate label in expectation records")
            indexed[label] = record
        return indexed

    seals = by_label(seal_paths, "")
    reveals = by_label(reveal_paths, " nonce expected")
    pins = {entry["expectationLabel"]: entry["pinnedCommit"] for entry in mapping.values()}
    require(seals.keys() == reveals.keys() and seals.keys() <= pins.keys(), "Seals and reveals must cover the same known labels")
    for label, seal in seals.items():
        reveal = reveals[label]
        require(valid_hex(reveal["nonce"]), "Invalid expectation nonce")
        payload = {field: value for field, value in reveal.items() if field != "commitmentSha256"}
        verify_hash(payload, seal["commitmentSha256"], reveal["commitmentSha256"])
        require({field: value for field, value in reveal.items() if field not in {"nonce", "expected"}} == seal,
                "Commitment mismatch in seal metadata")
        if "pinnedCommit" in seal:
            commit = seal["pinnedCommit"]
            require(valid_hex(commit, COMMIT) and commit == pins[label], "Expectation pin differs from the committed mapping")
    return reveals


def load_results(path, frozen_digest, mapping):
    raw = path.read_bytes()
    digest = sha256(raw)
    if frozen_digest is not None:
        require(valid_hex(frozen_digest) and hmac.compare_digest(digest, frozen_digest), "Results snapshot digest mismatch")
    results = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    canonical(results)
    fields(results, "subjects", "Invalid results file")
    subjects = results["subjects"]
    require(isinstance(subjects, dict) and subjects.keys() <= set(ALIASES), "Invalid result subject aliases")
    for alias, result in subjects.items():
        keys = "pinnedCommit verdict inputDigest" if isinstance(result, dict) and "inputDigest" in result else "pinnedCommit verdict"
        fields(result, keys, "Invalid observed result fields")
        require(result["pinnedCommit"] == mapping[alias]["pinnedCommit"], "Observed result pin differs from the committed mapping")
        if "inputDigest" in result:
            require(valid_hex(result["inputDigest"]), "Invalid observed run input digest")
    return subjects, digest


def reveal_and_verify(args):
    mapping = verify_mapping(load_json(args.public), load_json(args.secret))
    reveals = verify_expectations(args.seals, args.reveals, mapping)
    observed, digest = load_results(args.results, args.results_sha256, mapping)
    counts = {status: 0 for status in ("matched", "mismatched", "missingResult", "noSealedExpectation")}
    subjects = {}
    for alias, entry in mapping.items():
        expected = reveals.get(entry["expectationLabel"])
        result = observed.get(alias)
        if expected is None:
            status = "noSealedExpectation"
        elif result is None:
            status = "missingResult"
        elif canonical(expected["expected"]) == canonical(result["verdict"]):
            status = "matched"
        else:
            status = "mismatched"
        counts[status] += 1
        row = {"label": entry["label"], "pinnedCommit": entry["pinnedCommit"], "status": status}
        if expected is not None:
            row["expected"] = expected["expected"]
        if result is not None:
            row["observed"] = result["verdict"]
            if "inputDigest" in result:
                row["inputDigest"] = result["inputDigest"]
        subjects[alias] = row
    report = {"version": VERSION, "commitmentsVerified": 1 + len(reveals), "resultsSha256": digest,
              "frozenResultsDigestVerified": args.results_sha256 is not None, "counts": {"subjects": len(subjects), **counts},
              "subjects": subjects}
    print(json.dumps(report, indent=2))
    return 2 if args.fail_on_mismatch and counts["mismatched"] else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="subcommand", required=True)
    seal = commands.add_parser("seal-expectation")
    seal.add_argument("--label", required=True)
    seal.add_argument("--commit", help="Bind this expectation to a full pinned Git commit.")
    for flag in ("--expected-json", "--out-seal", "--out-reveal"):
        seal.add_argument(flag, type=Path, required=True)
    seal.set_defaults(action=seal_expectation)
    shuffle = commands.add_parser("shuffle-register")
    for key in ("a", "b"):
        shuffle.add_argument(f"--repo-{key}", type=Path, required=True)
        shuffle.add_argument(f"--ref-{key}", required=True)
        shuffle.add_argument(f"--recipe-{key}", choices=sorted(SANDBOX_RECIPES), required=True)
        shuffle.add_argument(f"--expectation-label-{key}", help="Use the builder's opaque seal label instead of the checkout name.")
    shuffle.add_argument("--out-public", type=Path, required=True)
    shuffle.add_argument("--out-secret", type=Path, default=DEFAULT_SECRET)
    shuffle.set_defaults(action=shuffle_register)
    reveal = commands.add_parser("reveal-and-verify")
    for flag in ("--public", "--secret", "--results"):
        reveal.add_argument(flag, type=Path, required=True)
    for flag in ("--seals", "--reveals"):
        reveal.add_argument(flag, type=Path, nargs="+", required=True)
    reveal.add_argument("--results-sha256", help="Verify a SHA-256 digest of the observed results frozen before the reveal.")
    reveal.add_argument("--fail-on-mismatch", action="store_true", help="Exit 2 if any observed verdict differs from its expectation.")
    reveal.set_defaults(action=reveal_and_verify)
    args = parser.parse_args(argv)
    try:
        return args.action(args) or 0
    except CustodianError as exc:
        print(f"Custodian verification failed. {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, RecursionError):
        print("Custodian could not read or write an input or output file. Check JSON, permissions, and existing output paths.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
