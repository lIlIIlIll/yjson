#!/usr/bin/env python3
"""Install the pinned cjdoc release asset into a content-addressed cache.

The installer downloads (or accepts) the official release archive, checks the
archive and every payload digest against the publisher's manifest, verifies the
candidate receipt and declared runtime facts, executes the binary's version
command, and installs only the executable plus its qualification record.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.request

from check_cjdoc_qualification import (
    RELEASE_MANIFEST_FILE_COUNT,
    CjdocQualificationError,
    qualification_record,
    toolchain_versions,
    validate_qualification,
    validate_release_config,
)


ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "release" / "cjdoc-tool.toml"
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
RELEASE_PACKAGE_SCHEMA = "cjdoc.release-package/4"
RELEASE_CANDIDATE_SCHEMA = "cjdoc.release-candidate/1"
CANDIDATE_RECEIPT = "release-candidate.json"
SHA256 = re.compile(r"[0-9a-f]{64}")


class CjdocPrepareError(ValueError):
    pass


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def download_archive(url: str, destination: pathlib.Path) -> None:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "yjson-cjdoc-qualification/1"},
    )
    total = 0
    with urllib.request.urlopen(request, timeout=60) as response:
        with destination.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_ARCHIVE_BYTES:
                    raise CjdocPrepareError(
                        f"cjdoc release archive exceeds {MAX_ARCHIVE_BYTES} bytes"
                    )
                output.write(chunk)


def _safe_parts(name: str, what: str) -> tuple[str, ...]:
    relative = pathlib.PurePosixPath(name)
    if (
        not name
        or "\x00" in name
        or relative.is_absolute()
        or not relative.parts
        or ".." in relative.parts
    ):
        raise CjdocPrepareError(f"unsafe {what}: {name}")
    return relative.parts


def safe_extract(
    archive_path: pathlib.Path,
    destination: pathlib.Path,
    expected_root: str,
) -> pathlib.Path:
    destination.mkdir(parents=True)
    seen: set[tuple[str, ...]] = set()
    with tarfile.open(archive_path, "r:gz") as archive:
        members = archive.getmembers()
        if not members:
            raise CjdocPrepareError("cjdoc release archive is empty")
        for member in members:
            parts = _safe_parts(member.name, "cjdoc archive member")
            if parts[0] != expected_root:
                raise CjdocPrepareError(
                    f"unsafe cjdoc archive member: {member.name}"
                )
            if parts in seen:
                raise CjdocPrepareError(
                    f"duplicate cjdoc archive member: {member.name}"
                )
            seen.add(parts)
            target = destination.joinpath(*parts)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if not member.isfile():
                raise CjdocPrepareError(
                    f"unsupported cjdoc archive member: {member.name}"
                )
            target.parent.mkdir(parents=True, exist_ok=True)
            source = archive.extractfile(member)
            if source is None:
                raise CjdocPrepareError(
                    f"cannot read cjdoc archive member: {member.name}"
                )
            with source, target.open("wb") as output:
                shutil.copyfileobj(source, output)
            target.chmod(member.mode & 0o777)
    return destination / expected_root


def _load_json(path: pathlib.Path, what: str) -> dict:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CjdocPrepareError(f"cjdoc {what} is not valid JSON: {error}") from error
    if not isinstance(document, dict):
        raise CjdocPrepareError(f"cjdoc {what} must be a JSON object")
    return document


def _release_member(source_root: pathlib.Path, config: dict, field: str) -> pathlib.Path:
    parts = _safe_parts(str(config[field]), field)
    if parts[0] != config["source_directory"]:
        raise CjdocPrepareError(f"{field} must stay inside the release root")
    member = source_root.joinpath(*parts[1:])
    if member.is_symlink() or not member.is_file():
        raise CjdocPrepareError(f"cjdoc release does not contain {config[field]}")
    return member


def verify_manifest(source_root: pathlib.Path, config: dict) -> tuple[dict, int]:
    """Authenticate the publisher manifest and every listed payload byte."""
    manifest_file = _release_member(source_root, config, "manifest_path")
    manifest = _load_json(manifest_file, "release manifest")
    if manifest.get("schemaVersion") != RELEASE_PACKAGE_SCHEMA:
        raise CjdocPrepareError(
            f"cjdoc release manifest schemaVersion must be {RELEASE_PACKAGE_SCHEMA}"
        )
    for field, expected in (
        ("releaseTag", config["release_tag"]),
        ("sourceCommit", config["source_revision"]),
        ("sourceTree", config["source_tree"]),
        ("version", config["version"]),
        ("platform", config["platform"]),
    ):
        if manifest.get(field) != expected:
            raise CjdocPrepareError(f"release manifest {field} mismatch")
    runtime = manifest.get("runtime")
    if not isinstance(runtime, dict):
        raise CjdocPrepareError("release manifest runtime section is missing")
    if runtime.get("sdkVersion") != config["declared_sdk_version"]:
        raise CjdocPrepareError("release manifest runtime sdkVersion mismatch")
    files = manifest.get("files")
    if not isinstance(files, dict):
        raise CjdocPrepareError("release manifest files section is missing")
    if len(files) != RELEASE_MANIFEST_FILE_COUNT:
        raise CjdocPrepareError(
            "release manifest must list "
            f"{RELEASE_MANIFEST_FILE_COUNT} files, found {len(files)}"
        )
    for name in sorted(files):
        parts = _safe_parts(name, "release manifest path")
        entry = files[name]
        if not isinstance(entry, dict):
            raise CjdocPrepareError(f"release manifest entry is invalid: {name}")
        digest = entry.get("sha256")
        size = entry.get("size")
        if not isinstance(digest, str) or SHA256.fullmatch(digest) is None:
            raise CjdocPrepareError(
                f"release manifest entry {name} must declare a lowercase SHA-256"
            )
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise CjdocPrepareError(
                f"release manifest entry {name} must declare a byte size"
            )
        payload = source_root.joinpath(*parts)
        if payload.is_symlink() or not payload.is_file():
            raise CjdocPrepareError(f"release payload is missing: {name}")
        actual_size = payload.stat().st_size
        if actual_size != size or sha256_file(payload) != digest:
            raise CjdocPrepareError(f"release payload mismatch: {name}")
    return manifest, len(files)


def verify_candidate(source_root: pathlib.Path, config: dict, manifest: dict) -> dict:
    """Authenticate the candidate receipt and its declared toolchain facts."""
    receipt_digest = manifest.get("candidateReceiptSha256")
    if not isinstance(receipt_digest, str) or SHA256.fullmatch(receipt_digest) is None:
        raise CjdocPrepareError(
            "release manifest must declare a lowercase candidateReceiptSha256"
        )
    candidate_file = source_root / CANDIDATE_RECEIPT
    if candidate_file.is_symlink() or not candidate_file.is_file():
        raise CjdocPrepareError(f"release payload is missing: {CANDIDATE_RECEIPT}")
    if sha256_file(candidate_file) != receipt_digest:
        raise CjdocPrepareError("release manifest candidateReceiptSha256 mismatch")
    candidate = _load_json(candidate_file, "release candidate")
    if candidate.get("schemaVersion") != RELEASE_CANDIDATE_SCHEMA:
        raise CjdocPrepareError(
            f"cjdoc release candidate schemaVersion must be {RELEASE_CANDIDATE_SCHEMA}"
        )
    source = candidate.get("source")
    if not isinstance(source, dict):
        raise CjdocPrepareError("release candidate source section is missing")
    for field, expected in (
        ("commit", config["source_revision"]),
        ("tag", config["release_tag"]),
        ("tree", config["source_tree"]),
        ("releaseVersion", config["version"]),
    ):
        if source.get(field) != expected:
            raise CjdocPrepareError(f"release candidate source {field} mismatch")
    if source.get("dirty") is not False:
        raise CjdocPrepareError("release candidate source must be clean")
    platform = candidate.get("platform")
    if not isinstance(platform, dict) or platform.get("id") != config["platform"]:
        raise CjdocPrepareError("release candidate platform mismatch")
    toolchain = candidate.get("toolchain")
    if not isinstance(toolchain, dict):
        raise CjdocPrepareError("release candidate toolchain section is missing")
    for field, expected in (
        ("sdkVersion", config["declared_sdk_version"]),
        ("stdxDigest", config["declared_stdx_digest"]),
        ("sdkArchiveSha256", config["declared_sdk_archive_sha256"]),
        ("stdxArchiveSha256", config["declared_stdx_archive_sha256"]),
    ):
        if toolchain.get(field) != expected:
            raise CjdocPrepareError(f"release candidate toolchain {field} mismatch")
    binary = candidate.get("binary")
    if not isinstance(binary, dict):
        raise CjdocPrepareError("release candidate binary section is missing")
    if binary.get("versionOutput") != config["version_output"]:
        raise CjdocPrepareError("release candidate binary versionOutput mismatch")
    return candidate


def verify_binary(
    source_root: pathlib.Path,
    config: dict,
    candidate: dict,
) -> tuple[pathlib.Path, str]:
    binary = _release_member(source_root, config, "binary_path")
    if not os.access(binary, os.X_OK):
        raise CjdocPrepareError(f"release cjdoc is not executable: {config['binary_path']}")
    actual_sha = sha256_file(binary)
    if actual_sha != config["binary_sha256"]:
        raise CjdocPrepareError(
            "cjdoc binary SHA-256 mismatch: "
            f"expected {config['binary_sha256']}, got {actual_sha}"
        )
    declared = candidate["binary"]
    if declared.get("sha256") != actual_sha:
        raise CjdocPrepareError("release candidate binary sha256 mismatch")
    if declared.get("size") != binary.stat().st_size:
        raise CjdocPrepareError("release candidate binary size mismatch")
    return binary, actual_sha


def observed_version(binary: pathlib.Path, config: dict) -> str:
    version_args = config.get("version_args")
    if (
        not isinstance(version_args, list)
        or not version_args
        or not all(isinstance(item, str) and item for item in version_args)
    ):
        raise CjdocPrepareError("qualified cjdoc is missing version_args")
    result = subprocess.run(
        [str(binary), *version_args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=30,
        check=False,
    )
    output = result.stdout.strip()
    if result.returncode != 0:
        raise CjdocPrepareError(
            f"cjdoc version command failed with exit {result.returncode}: {output}"
        )
    if str(config["version_output"]) not in output:
        raise CjdocPrepareError(f"cjdoc reports an unexpected version: {output}")
    return output


def _install_invalid_cache_error(final_root: pathlib.Path) -> CjdocPrepareError:
    return CjdocPrepareError(
        f"invalid cjdoc cache exists at {final_root}; remove that exact "
        "cache directory before reinstalling"
    )


def prepare(
    config_path: pathlib.Path,
    cache_root: pathlib.Path,
    archive_override: pathlib.Path | None = None,
) -> pathlib.Path:
    config_bytes = config_path.read_bytes()
    config = tomllib.loads(config_bytes.decode("utf-8"))
    validate_release_config(config)
    versions = toolchain_versions(config)

    config_sha = hashlib.sha256(config_bytes).hexdigest()
    version = str(config["version"])
    revision = str(config["source_revision"])
    final_root = cache_root / f"{version}-{revision[:12]}-{config_sha[:16]}"
    final_binary = final_root / "bin" / "cjdoc"
    if final_root.exists():
        if not final_binary.is_file() or final_binary.is_symlink():
            raise _install_invalid_cache_error(final_root)
        try:
            validate_qualification(
                config_path,
                root=ROOT,
                binary_override=final_binary,
            )
        except (CjdocQualificationError, OSError, ValueError) as error:
            raise _install_invalid_cache_error(final_root) from error
        return final_binary

    cache_root.mkdir(parents=True, exist_ok=True)
    temporary = pathlib.Path(
        tempfile.mkdtemp(prefix=".cjdoc-install-", dir=cache_root)
    )
    try:
        archive = temporary / "cjdoc-release.tar.gz"
        if archive_override is None:
            download_archive(str(config["release_asset_url"]), archive)
        else:
            if archive_override.is_symlink() or not archive_override.is_file():
                raise CjdocPrepareError(
                    f"cjdoc release archive is missing: {archive_override}"
                )
            if archive_override.stat().st_size > MAX_ARCHIVE_BYTES:
                raise CjdocPrepareError(
                    f"cjdoc release archive exceeds {MAX_ARCHIVE_BYTES} bytes"
                )
            shutil.copyfile(archive_override, archive)
        archive_sha = sha256_file(archive)
        if archive_sha != config["release_asset_sha256"]:
            raise CjdocPrepareError(
                "cjdoc release archive checksum mismatch: "
                f"expected {config['release_asset_sha256']}, got {archive_sha}"
            )

        source_root = safe_extract(
            archive,
            temporary / "release",
            str(config["source_directory"]),
        )
        manifest, verified = verify_manifest(source_root, config)
        candidate = verify_candidate(source_root, config, manifest)
        binary, binary_sha = verify_binary(source_root, config, candidate)
        version_output = observed_version(binary, config)

        evidence = qualification_record(
            config,
            version_output=version_output,
            manifest_files_verified=verified,
            versions=versions,
        )
        staged_root = temporary / "qualified"
        staged_bin = staged_root / "bin"
        staged_bin.mkdir(parents=True)
        staged_binary = staged_bin / "cjdoc"
        shutil.copyfile(binary, staged_binary)
        staged_binary.chmod(0o755)
        if sha256_file(staged_binary) != binary_sha:
            raise CjdocPrepareError("staged cjdoc binary checksum mismatch")
        (staged_bin / "qualification.json").write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        try:
            os.replace(staged_root, final_root)
        except OSError as error:
            if final_binary.is_file() and not final_binary.is_symlink():
                validate_qualification(
                    config_path,
                    root=ROOT,
                    binary_override=final_binary,
                )
                return final_binary
            raise CjdocPrepareError(
                f"cannot install qualified cjdoc cache: {error}"
            ) from error
        validate_qualification(
            config_path,
            root=ROOT,
            binary_override=final_binary,
        )
        return final_binary
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=pathlib.Path, default=DEFAULT_CONFIG)
    parser.add_argument("--cache-dir", type=pathlib.Path, default=ROOT / ".cache" / "cjdoc")
    parser.add_argument("--archive", type=pathlib.Path)
    args = parser.parse_args()
    try:
        binary = prepare(
            args.config.resolve(),
            args.cache_dir.resolve(),
            args.archive.resolve() if args.archive else None,
        )
    except (
        CjdocPrepareError,
        CjdocQualificationError,
        OSError,
        subprocess.SubprocessError,
        tarfile.TarError,
        tomllib.TOMLDecodeError,
    ) as error:
        print(f"cjdoc prepare error: {error}", file=sys.stderr)
        return 1
    print(binary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
