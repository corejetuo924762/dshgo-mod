#!/usr/bin/env python3
"""The versions every workflow builds with: tooling/versions.json, read in one place.

A workflow cannot read a JSON file into its own `env`, so each workflow exports the
values it needs through this script instead of writing them twice:

    eval "$(python3 tooling/version.py env FLUTTER_VERSION NOTO_CJK_VERSION)"
    echo "FLUTTER_SHA256=$(python3 tooling/version.py value flutter.archives.macosArm64Sha256)" >> "$GITHUB_ENV"

    python3 tooling/version.py value noto.emojiSha256
    python3 tooling/version.py env FLUTTER_VERSION NODE_VERSION   # shell assignments
    python3 tooling/version.py check                              # versions.json is well formed

`check` is also the guard against the drift this file exists to stop: it fails when a
workflow still spells one of these versions out by hand.
"""

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
VERSIONS = ROOT / "tooling" / "versions.json"

# Path -> the env name a workflow reads it as. Only names whose value is a plain
# string stay in this map; the ones a workflow reads directly are asked for by path.
ENV_NAMES = {
    "flutter.version": "FLUTTER_VERSION",
    "flutter.archives.macosArm64Sha256": "FLUTTER_SHA256",

    "node.version": "NODE_VERSION",
    "gradle.version": "GRADLE_VERSION",
    "noto.cjkVersion": "NOTO_CJK_VERSION",
    "noto.emojiVersion": "NOTO_EMOJI_VERSION",
    "noto.emojiSha256": "NOTO_EMOJI_SHA256",
    "alpineRootfs.fileName": "ALPINE_ROOTFS_FILE",
    "alpineRootfs.sha256": "ALPINE_ROOTFS_SHA256",
    "ndk.version": "NDK_VERSION",
    "ndk.archiveUrl": "NDK_ARCHIVE_URL",
    "ndk.archiveSha1": "NDK_ARCHIVE_SHA1",
    "ndk.archiveRoot": "NDK_ARCHIVE_ROOT",
}

# The NDK is pinned next to the code that compiles against it, not here:
# runtime/tawcroot/source.json is that pin's home, and copying the number into a
# second file is the drift this manifest exists to stop.
NDK_SOURCE = ROOT / "runtime" / "tawcroot" / "source.json"

WORKFLOWS = ROOT / ".github" / "workflows"
# Files that legitimately spell a version out: only the manifest itself. The
# workstation toolchain script reads it too, rather than carrying its own copy.
EXEMPT = {
    ROOT / "tooling" / "versions.json",
}


def load() -> dict:
    return json.loads(VERSIONS.read_text(encoding="utf-8"))


# Keys that live in runtime/tawcroot/source.json rather than in the manifest above,
# because the version and the archive it comes from belong to whatever compiles
# against them. Splitting them across two files is how the archive ends up a
# different NDK than the one the version names.
NDK_KEYS = {
    "ndk.version": "ndkVersion",
    "ndk.archiveUrl": "ndkArchiveUrl",
    "ndk.archiveSha1": "ndkArchiveSha1",
    "ndk.archiveRoot": "ndkArchiveRoot",
}


def value(path: str) -> str:
    if path in NDK_KEYS:
        source = json.loads(NDK_SOURCE.read_text(encoding="utf-8"))
        return source[NDK_KEYS[path]]
    node = load()
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            raise KeyError(f"versions.json has no {path}")
        node = node[part]
    if not isinstance(node, str):
        raise KeyError(f"versions.json {path} is not a string")
    return node


def env(names: list[str]) -> list[str]:
    by_name = {env_name: path for path, env_name in ENV_NAMES.items()}
    lines = []
    for name in names:
        if name not in by_name:
            raise KeyError(f"no versions.json path is exported as {name}")
        lines.append(f"export {name}='{value(by_name[name])}'")
    return lines


def outputs(names: list[str]) -> list[str]:
    """NAME=value lines for GITHUB_OUTPUT, so later steps read steps.<id>.outputs.NAME."""
    by_name = {env_name: path for path, env_name in ENV_NAMES.items()}
    lines = []
    for name in names:
        if name not in by_name:
            raise KeyError(f"no versions.json path is exported as {name}")
        lines.append(f"{name}={value(by_name[name])}")
    return lines


def check() -> list[str]:
    problems: list[str] = []
    manifest = load()
    if manifest.get("schema") != 1:
        problems.append("versions.json schema is not 1")
    for path in ENV_NAMES:
        try:
            value(path)
        except KeyError as error:
            problems.append(str(error))
    # Drift: a workflow that still spells a version out by hand is the thing this
    # manifest exists to stop, so it fails rather than passes silently.
    literals = {value(path) for path in ENV_NAMES}
    for workflow in sorted(WORKFLOWS.glob("*.y*ml")):
        if workflow in EXEMPT:
            continue
        for number, line in enumerate(workflow.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            for literal in literals:
                if re.search(rf"(?<![-\w.]){re.escape(literal)}(?![-\w.])", line):
                    problems.append(
                        f"{workflow.relative_to(ROOT)}:{number}: spells out {literal}, "
                        "which tooling/versions.json owns"
                    )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("value", help="print one value")
    one.add_argument("path")
    many = sub.add_parser("env", help="shell assignments for named values")
    many.add_argument("names", nargs="+")
    outs = sub.add_parser("outputs", help="NAME=value lines for GITHUB_OUTPUT")
    outs.add_argument("names", nargs="+")
    sub.add_parser("check", help="validate the manifest and fail on drift")
    args = parser.parse_args()

    if args.command == "value":
        print(value(args.path))
    elif args.command == "env":
        print("\n".join(env(args.names)))
    elif args.command == "outputs":
        print("\n".join(outputs(args.names)))
    else:
        found = check()
        for problem in found:
            print(problem, file=sys.stderr)
        return 1 if found else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
