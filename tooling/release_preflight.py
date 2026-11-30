#!/usr/bin/env python3
"""What a release build must prove before it may create a draft.

The workflow (.github/workflows/release-apk.yml) asks each question as its own
step, so a red run names the answer that failed:

    version   Which version name does app/pubspec.yaml own? A dispatch input may
              repeat it but never contradict it; the tag is v + that name.
    admit     Did this exact commit pass CI OK on a push to main? A dispatch can
              name any commit, and only one that already passed the full baseline
              may ship.
    apk       Does the built APK carry the runtime manifest, arm64 only, every JNI
              library the bundle declares, and no companion pack?
    assets    Does dist/ hold exactly the three release assets for this version?

`admit` is the only subcommand that runs `gh`. `push_runs` and `ci_ok` are
the decision itself, so the rule can be read and tested without a network.
"""

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import zipfile


ROOT = pathlib.Path(__file__).resolve().parent.parent
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?$")
RUNTIME_MANIFEST = "assets/runtime/manifest.json"
COMPANION_PACK = "whale-girl.zip"


class PreflightError(ValueError):
    pass


def version_name(pubspec: str) -> str:
    match = re.search(r"(?m)^version:[ \t]*([^\s#]+)", pubspec)
    if match is None:
        raise PreflightError("app/pubspec.yaml has no version: line")
    full = match.group(1)
    name = full.split("+", 1)[0]
    if VERSION_RE.fullmatch(name) is None:
        raise PreflightError(f"not a release version name: {full!r}")
    return name


def tag(name: str) -> str:
    return "v" + name


def expect(actual: str, requested: str) -> str:
    if requested and requested != actual:
        raise PreflightError(
            f"version_name input {requested!r} disagrees with app/pubspec.yaml ({actual!r}); "
            "app/pubspec.yaml owns the version name"
        )
    return actual


def push_runs(runs: list, sha: str) -> list:
    candidates = [
        run
        for run in runs
        if run.get("headSha") == sha
        and run.get("event") == "push"
        and run.get("headBranch") == "main"
    ]
    if not candidates:
        raise PreflightError(
            f"no push@main run for {sha}: the commit never passed the full baseline, "
            "so there is no CI OK to admit it"
        )
    return candidates


def ci_ok(jobs: list) -> None:
    for job in jobs:
        if job.get("name") == "CI OK":
            if job.get("conclusion") == "success":
                return
            raise PreflightError(
                f"CI OK on this commit is {job.get('conclusion') or job.get('status')}, not success"
            )
    raise PreflightError("the push@main run has no CI OK job")


def gh_json(*arguments: str):
    result = subprocess.run(["gh", *arguments], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise PreflightError(f"gh {' '.join(arguments)} failed: {result.stderr.strip()}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise PreflightError(f"gh {' '.join(arguments)} returned no JSON: {error}") from error


def admit(repo: str, sha: str) -> None:
    runs = gh_json(
        "run", "list", "--repo", repo, "--commit", sha, "--event", "push",
        "--branch", "main", "--workflow", "ci.yml", "--limit", "20",
        "--json", "databaseId,headSha,event,headBranch,workflowName,status,conclusion",
    )
    if not isinstance(runs, list):
        raise PreflightError("gh run list returned no run list")
    failures = []
    for run in push_runs(runs, sha):
        payload = gh_json("run", "view", str(run["databaseId"]), "--repo", repo, "--json", "jobs")
        try:
            ci_ok((payload or {}).get("jobs") or [])
        except PreflightError as error:
            failures.append(f"run {run['databaseId']}: {error}")
            continue
        print(f"admitted {sha}: {run.get('workflowName')} run {run['databaseId']} passed CI OK")
        return
    raise PreflightError("no push@main run for this commit passed CI OK: " + "; ".join(failures))


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def check_apk(apk: pathlib.Path, runtime_root: pathlib.Path, abi: str = "arm64-v8a") -> None:
    manifest = runtime_root / "assets" / "runtime" / "manifest.json"
    if not manifest.is_file():
        raise PreflightError(f"the runtime bundle has no manifest: {manifest}")
    try:
        declared = json.loads(manifest.read_text(encoding="utf-8")).get("jniLibs")
    except (OSError, ValueError) as error:
        raise PreflightError(f"{manifest}: {error}") from error
    if not isinstance(declared, dict) or not declared:
        raise PreflightError(f"{manifest}: jniLibs is not a non-empty record")
    if not apk.is_file():
        raise PreflightError(f"no APK at {apk}")
    try:
        with zipfile.ZipFile(apk) as archive:
            names = archive.namelist()
    except (OSError, zipfile.BadZipFile) as error:
        raise PreflightError(f"cannot read {apk}: {error}") from error
    if RUNTIME_MANIFEST not in names:
        raise PreflightError(f"the APK carries no {RUNTIME_MANIFEST}; it cannot install the on-device engine")
    packs = sorted(name for name in names if name.endswith(COMPANION_PACK))
    if packs:
        raise PreflightError(f"the APK carries the licensed companion pack: {', '.join(packs)}")
    abis = sorted({name.split("/")[1] for name in names if name.startswith("lib/") and name.count("/") >= 2})
    if abis != [abi]:
        raise PreflightError(f"the APK holds {abis or 'no ABI'} under lib/, expected only {abi}")
    missing = sorted(name for name in declared if f"lib/{abi}/{name}" not in names)
    if missing:
        raise PreflightError("the APK is missing JNI libraries: " + ", ".join(missing))
    print(f"APK preflight passed: {apk} ({abi}, {len(names)} entries)")


def check_assets(dist: pathlib.Path, name: str) -> None:
    apk = f"dsh-go-{name}-arm64.apk"
    wanted = {apk, "SHA256SUMS", "update.json"}
    if not dist.is_dir():
        raise PreflightError(f"no {dist}/: the release assets were not built")
    found = {path.name for path in dist.iterdir() if path.is_file()}
    missing = sorted(wanted - found)
    extra = sorted(found - wanted)
    if missing or extra:
        raise PreflightError(
            f"{dist}/ must hold exactly {', '.join(sorted(wanted))}; "
            f"missing {missing or 'none'}, unexpected {extra or 'none'}"
        )
    sums = {}
    for line in (dist / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            sums[parts[1].strip().lstrip("*")] = parts[0]
    digest = sha256_file(dist / apk)
    if sums.get(apk) != digest:
        raise PreflightError(f"SHA256SUMS does not list {apk}'s sha256")
    try:
        manifest = json.loads((dist / "update.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise PreflightError(f"{dist / 'update.json'}: {error}") from error
    if not isinstance(manifest, dict):
        raise PreflightError(f"{dist / 'update.json'} is not a JSON object")
    shipped = str(manifest.get("version", "")).split("+", 1)[0]
    if shipped != name:
        raise PreflightError(f"update.json is for {shipped!r}, not {name!r}")
    print(f"release assets passed: {dist} ({', '.join(sorted(wanted))})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    one = sub.add_parser("version", help="print the version name app/pubspec.yaml owns")
    one.add_argument("--pubspec", type=pathlib.Path, default=ROOT / "app" / "pubspec.yaml")
    one.add_argument("--expect", default="", help="the workflow_dispatch input; empty takes the pubspec")
    one.add_argument("--output", help="GITHUB_OUTPUT file to append version_name and tag to")

    two = sub.add_parser("admit", help="fail unless this commit passed CI OK on a push to main")
    two.add_argument("--repo", required=True)
    two.add_argument("--sha", required=True)

    three = sub.add_parser("apk", help="fail unless the APK is the release APK")
    three.add_argument("--apk", type=pathlib.Path, required=True)
    three.add_argument("--runtime-root", type=pathlib.Path, required=True)
    three.add_argument("--abi", default="arm64-v8a")

    four = sub.add_parser("assets", help="fail unless dist/ holds exactly the three release assets")
    four.add_argument("--dist", type=pathlib.Path, default=ROOT / "dist")
    four.add_argument("--version", required=True)

    args = parser.parse_args()
    try:
        if args.command == "version":
            name = expect(version_name(args.pubspec.read_text(encoding="utf-8")), args.expect)
            lines = [f"version_name={name}", f"tag={tag(name)}"]
            if args.output:
                with open(args.output, "a", encoding="utf-8") as stream:
                    stream.write("\n".join(lines) + "\n")
            print("\n".join(lines))
        elif args.command == "admit":
            admit(args.repo, args.sha)
        elif args.command == "apk":
            check_apk(args.apk, args.runtime_root, args.abi)
        else:
            check_assets(args.dist, args.version)
    except PreflightError as error:
        print(f"release preflight: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
