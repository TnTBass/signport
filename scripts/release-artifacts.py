"""Create and verify the manifest for the original SignPort runtime jars."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import tomllib
from zipfile import BadZipFile, ZipFile

DIRECTORIES = {"fabric": Path("build/libs"), "neoforge": Path("neoforge/build/libs")}
METADATA = {"fabric": "fabric.mod.json", "neoforge": "META-INF/neoforge.mods.toml"}


def jar_name(loader, version):
    return f"signport-{loader}-{version}.jar"


def sha256(path):
    with path.open("rb") as jar:
        return hashlib.file_digest(jar, "sha256").hexdigest()


def verify_metadata(path, loader, version):
    with ZipFile(path) as jar:
        expected = METADATA[loader]
        names = jar.namelist()
        if names.count(expected) != 1 or any(name in names for name in METADATA.values() if name != expected):
            raise ValueError(f"{path.name} does not contain unambiguous {loader} metadata.")
        metadata = jar.read(expected).decode("utf-8")
        if loader == "fabric":
            mod = json.loads(metadata)
            versions = [mod.get("version")] if mod.get("id") == "signport" else []
        else:
            mods = tomllib.loads(metadata)["mods"]
            versions = [mod.get("version") for mod in mods if mod.get("modId") == "signport"]

    # The +mc suffix labels the release asset. The mod metadata may use a build suffix.
    public_version = version.split("+mc", 1)[0]
    if len(versions) != 1 or not isinstance(versions[0], str) or versions[0].split("+", 1)[0] != public_version:
        raise ValueError(f"{path.name} does not report the expected SignPort version {public_version}.")


def create_manifest(version, commit, output):
    hashes = {}
    for loader, directory in DIRECTORIES.items():
        name = jar_name(loader, version)
        path = directory / name
        verify_metadata(path, loader, version)
        hashes[name] = sha256(path)
    manifest = {"source_commit": commit, "sha256": hashes}
    output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def verify_artifact(version, commit, loader, jar, manifest_path):
    expected_name = jar_name(loader, version)
    if jar.name != expected_name:
        raise ValueError(f"Expected release asset {expected_name}, got {jar.name}.")
    if manifest_path:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["source_commit"] != commit:
            raise ValueError("Release manifest source commit does not match the checked-out tag.")
        hashes = manifest["sha256"]
        names = {jar_name(name, version) for name in DIRECTORIES}
        if set(hashes) != names or not all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in hashes.values()):
            raise ValueError("Release manifest must contain SHA-256 values for both runtime jars.")
        if hashes[expected_name] != sha256(jar):
            raise ValueError(f"SHA-256 mismatch for {expected_name}.")
    verify_metadata(jar, loader, version)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    create = modes.add_parser("create")
    verify = modes.add_parser("verify")
    for mode in (create, verify):
        mode.add_argument("--version", required=True)
        mode.add_argument("--commit", required=True)
    create.add_argument("--output", type=Path, required=True)
    verify.add_argument("--loader", choices=DIRECTORIES, required=True)
    verify.add_argument("--jar", type=Path, required=True)
    source = verify.add_mutually_exclusive_group(required=True)
    source.add_argument("--manifest", type=Path)
    source.add_argument("--legacy", action="store_true", help="Verify embedded metadata for a pre-manifest release")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+\+mc[0-9]+(\.[0-9]+)*", args.version):
        parser.error("version must match <major>.<minor>.<patch>+mc<mc-version>")
    if not re.fullmatch(r"[0-9a-f]{40}", args.commit):
        parser.error("commit must be a full Git commit SHA")
    try:
        if args.mode == "create":
            create_manifest(args.version, args.commit, args.output)
        else:
            verify_artifact(args.version, args.commit, args.loader, args.jar, args.manifest)
            label = "manifest and embedded metadata" if args.manifest else "embedded metadata (legacy release)"
            print(f"Verified {args.jar.name} against {label}.")
    except (OSError, BadZipFile, ValueError, KeyError, AttributeError, TypeError) as error:
        parser.exit(1, f"Release artifact verification failed: {error}\n")


if __name__ == "__main__":
    main()
