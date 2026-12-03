#!/usr/bin/env python3
"""Fail closed unless the configured cjdoc executable is a qualified release asset."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tomllib


ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "release" / "cjdoc-tool.toml"

RELEASE_QUALIFICATION_SCHEMA = "yjson.cjdoc-release-qualification/1"
# The official linux-x64 archive ships exactly this many files in its release
# manifest; the installer checks every one and the receipt records the count.
RELEASE_MANIFEST_FILE_COUNT = 33
QUALIFICATION_SCHEMA = 5
CJDOC_REPOSITORY = "https://github.com/lIlIIlIll/cjdoc"
CJDOC_PLATFORM = "linux-x64"

SHA256 = re.compile(r"[0-9a-f]{64}")
REVISION = re.compile(r"[0-9a-f]{40}")
SEMANTIC_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
CJC_STS = re.compile(
    r"Cangjie Compiler: ([0-9]+\.[0-9]+\.[0-9]+) \(cjnative\)"
)
CJPM_VERSION = re.compile(
    r"Cangjie Project Manager: ([0-9]+\.[0-9]+\.[0-9]+)"
)


class CjdocQualificationError(ValueError):
    pass


def _required_string(config: dict, name: str) -> str:
    value = config.get(name)
    if not isinstance(value, str) or not value.strip():
        raise CjdocQualificationError(f"qualified cjdoc is missing {name}")
    return value.strip()


def _required_string_array(config: dict, name: str) -> list[str]:
    value = config.get(name)
    if not isinstance(value, list) or not value or not all(
        isinstance(item, str) and item for item in value
    ):
        raise CjdocQualificationError(f"qualified cjdoc is missing {name}")
    return value


def _required_sha256(config: dict, name: str) -> str:
    digest = _required_string(config, name)
    if SHA256.fullmatch(digest) is None:
        raise CjdocQualificationError(f"{name} must be a lowercase SHA-256 digest")
    return digest


def _required_revision(config: dict, name: str) -> str:
    revision = _required_string(config, name)
    if REVISION.fullmatch(revision) is None:
        raise CjdocQualificationError(f"{name} must be a lowercase Git object id")
    return revision


def _pinned_sdk_version(config: dict) -> str:
    if config.get("cjc_channel") != "sts":
        raise CjdocQualificationError("qualified cjdoc must use the STS Cangjie channel")
    version = config.get("cjc_version")
    if not isinstance(version, str) or SEMANTIC_VERSION.fullmatch(version) is None:
        raise CjdocQualificationError(
            "qualified cjdoc is missing a pinned STS compiler version"
        )
    return version


def _safe_release_path(config: dict, name: str, source_directory: str) -> pathlib.PurePosixPath:
    raw = _required_string(config, name)
    relative = pathlib.PurePosixPath(raw)
    if (
        raw.endswith("/")
        or relative.is_absolute()
        or ".." in relative.parts
        or "\\" in raw
        or len(relative.parts) < 2
        or relative.parts[0] != source_directory
    ):
        raise CjdocQualificationError(f"{name} must be a safe relative path")
    return relative


def _first_line(output: str) -> str:
    for line in output.splitlines():
        if line.strip():
            return line.strip()
    return ""


def validate_toolchain_policy(config: dict, cjc_output: str, cjpm_output: str) -> str:
    """Validate the installed toolchain versions against the pinned STS version."""
    if os.environ.get("YJSON_CI_SDK_ROOT"):
        raise CjdocQualificationError(
            "cjdoc qualification requires its own pinned STS SDK, not the product CI nightly"
        )
    expected = _pinned_sdk_version(config)
    cjc_match = CJC_STS.fullmatch(_first_line(cjc_output))
    if cjc_match is None:
        raise CjdocQualificationError("current cjc is not a complete STS version")
    if cjc_match.group(1) != expected:
        raise CjdocQualificationError(
            f"current cjc version {cjc_match.group(1)} does not match "
            f"the pinned STS version {expected}"
        )
    cjpm_match = CJPM_VERSION.fullmatch(_first_line(cjpm_output))
    if cjpm_match is None:
        raise CjdocQualificationError("current cjpm version output is invalid")
    if cjpm_match.group(1) != expected:
        raise CjdocQualificationError(
            "current cjpm does not match the pinned STS version"
        )
    return cjc_match.group(1)


def validate_release_config(config: dict) -> None:
    """Validate the pinned release asset record before trusting or executing it."""
    if config.get("schema_version") != QUALIFICATION_SCHEMA:
        raise CjdocQualificationError("unsupported cjdoc qualification schema_version")
    if config.get("status") != "qualified":
        reason = config.get("reason", "qualification record is not complete")
        raise CjdocQualificationError(f"cjdoc is not qualified: {reason}")
    if config.get("distribution") != "release":
        raise CjdocQualificationError("qualified cjdoc distribution must be release")

    platform = _required_string(config, "platform")
    if platform != CJDOC_PLATFORM:
        raise CjdocQualificationError(
            f"canonical cjdoc platform must be {CJDOC_PLATFORM}"
        )

    version = _required_string(config, "version")
    if SEMANTIC_VERSION.fullmatch(version) is None:
        raise CjdocQualificationError("version must be a released semantic version")
    release_tag = _required_string(config, "release_tag")
    if release_tag != f"v{version}":
        raise CjdocQualificationError("release_tag must name the pinned version tag")
    expected_asset_url = (
        f"{CJDOC_REPOSITORY}/releases/download/{release_tag}/"
        f"cjdoc-{version}-{platform}.tar.gz"
    )
    if _required_string(config, "release_asset_url") != expected_asset_url:
        raise CjdocQualificationError(
            "release_asset_url must be the official pinned release asset"
        )
    _required_sha256(config, "release_asset_sha256")
    _required_sha256(config, "binary_sha256")

    revision = _required_revision(config, "source_revision")
    _required_revision(config, "source_tree")
    for field, expected in (
        ("source_url", f"{CJDOC_REPOSITORY}/tree/{revision}"),
        ("license_url", f"{CJDOC_REPOSITORY}/blob/{revision}/LICENSE"),
        ("manual_url", f"{CJDOC_REPOSITORY}/blob/{revision}/docs/README.md"),
    ):
        if _required_string(config, field) != expected:
            raise CjdocQualificationError(
                f"{field} must pin the qualified source revision"
            )

    source_directory = _required_string(config, "source_directory")
    if (
        source_directory != f"cjdoc-{version}"
        or "/" in source_directory
        or "\\" in source_directory
        or source_directory in {".", ".."}
    ):
        raise CjdocQualificationError(
            "source_directory must identify the release archive root"
        )
    _safe_release_path(config, "binary_path", source_directory)
    _safe_release_path(config, "manifest_path", source_directory)

    _required_string(config, "version_output")
    _required_string_array(config, "version_args")
    _required_string(config, "license_spdx")

    declared_sdk_version = _required_string(config, "declared_sdk_version")
    if SEMANTIC_VERSION.fullmatch(declared_sdk_version) is None:
        raise CjdocQualificationError("declared_sdk_version must be a complete STS version")
    declared = tuple(map(int, declared_sdk_version.split(".")))
    installed = tuple(map(int, _pinned_sdk_version(config).split(".")))
    if declared[:2] != installed[:2] or declared > installed:
        raise CjdocQualificationError(
            "declared_sdk_version must be in the pinned STS series and no newer than it"
        )
    _required_sha256(config, "declared_stdx_digest")
    _required_sha256(config, "declared_sdk_archive_sha256")
    _required_sha256(config, "declared_stdx_archive_sha256")


def toolchain_versions(config: dict) -> dict[str, str]:
    """Report the first version line of the cjc and cjpm found on the current PATH."""
    versions: dict[str, str] = {}
    for command, arguments in (("cjc", ("-v",)), ("cjpm", ("--version",))):
        try:
            result = subprocess.run(
                [command, *arguments],
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=30,
                check=False,
            )
        except OSError as error:
            raise CjdocQualificationError(
                f"cannot query the current {command}"
            ) from error
        if result.returncode != 0:
            raise CjdocQualificationError(f"cannot query the current {command}")
        versions[command] = _first_line(result.stdout)
    validate_toolchain_policy(config, versions["cjc"], versions["cjpm"])
    return versions


def qualification_record(
    config: dict,
    *,
    version_output: str,
    manifest_files_verified: int,
    versions: dict[str, str],
) -> dict:
    """Build the deterministic release qualification record shared with the installer."""
    validate_release_config(config)
    if (
        not isinstance(version_output, str)
        or not version_output.strip()
        or "\x00" in version_output
    ):
        raise CjdocQualificationError(
            "versionOutput must record the observed cjdoc version output"
        )
    if (
        type(manifest_files_verified) is not int
        or manifest_files_verified != RELEASE_MANIFEST_FILE_COUNT
    ):
        raise CjdocQualificationError(
            "manifestFilesVerified must record the complete release manifest file count"
        )
    if not isinstance(versions, dict) or set(versions) != {"cjc", "cjpm"}:
        raise CjdocQualificationError(
            "toolchainVersions must record the cjc and cjpm version lines"
        )
    reported: dict[str, str] = {}
    for command in ("cjc", "cjpm"):
        line = versions[command]
        if (
            not isinstance(line, str)
            or not line.strip()
            or "\n" in line.strip()
            or "\x00" in line
        ):
            raise CjdocQualificationError(
                f"toolchainVersions must record the first {command} version line"
            )
        reported[command] = line.strip()
    validate_toolchain_policy(config, reported["cjc"], reported["cjpm"])
    return {
        "schemaVersion": RELEASE_QUALIFICATION_SCHEMA,
        "version": config["version"],
        "releaseTag": config["release_tag"],
        "assetSha256": config["release_asset_sha256"],
        "binarySha256": config["binary_sha256"],
        "sourceRevision": config["source_revision"],
        "sourceTree": config["source_tree"],
        "versionOutput": version_output.strip(),
        "runtimeDeclared": {
            "sdkVersion": config["declared_sdk_version"],
            "stdxDigest": config["declared_stdx_digest"],
            "sdkArchiveSha256": config["declared_sdk_archive_sha256"],
            "stdxArchiveSha256": config["declared_stdx_archive_sha256"],
        },
        "manifestFilesVerified": manifest_files_verified,
        "toolchainVersions": reported,
    }


def _validate_record(evidence: object, expected: dict) -> None:
    if not isinstance(evidence, dict):
        raise CjdocQualificationError(
            "cjdoc release qualification record must be an object"
        )
    if sorted(evidence) != sorted(expected):
        raise CjdocQualificationError(
            "cjdoc release qualification record fields mismatch"
        )
    for name, value in expected.items():
        if evidence[name] != value:
            raise CjdocQualificationError(
                f"cjdoc release qualification record {name} mismatch"
            )


def _observed_version_output(binary: pathlib.Path, config: dict) -> str:
    version_args = _required_string_array(config, "version_args")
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
        raise CjdocQualificationError(
            f"cjdoc version command failed with exit {result.returncode}: {output}"
        )
    expected_version = config["version_output"]
    if expected_version not in output:
        raise CjdocQualificationError(
            f"cjdoc version mismatch: expected output containing {expected_version!r}"
        )
    return output


def validate_qualification(
    config_path: pathlib.Path = DEFAULT_CONFIG,
    *,
    root: pathlib.Path = ROOT,
    binary_override: pathlib.Path | None = None,
) -> tuple[pathlib.Path, str]:
    config_path = pathlib.Path(config_path)
    if not config_path.is_absolute():
        config_path = pathlib.Path(root) / config_path
    config = tomllib.loads(config_path.read_bytes().decode("utf-8"))
    validate_release_config(config)

    if binary_override is None:
        environment_binary = os.environ.get("YJSON_CJDOC_BINARY", "").strip()
        if not environment_binary:
            raise CjdocQualificationError(
                "release-qualified cjdoc requires --binary or YJSON_CJDOC_BINARY"
            )
        candidate = pathlib.Path(environment_binary)
    else:
        candidate = pathlib.Path(binary_override)
    if candidate.is_symlink():
        raise CjdocQualificationError(
            f"qualified cjdoc binary must not be a symbolic link: {candidate}"
        )
    binary = candidate.resolve()
    if not binary.is_file():
        raise CjdocQualificationError(f"qualified cjdoc binary is missing: {binary}")
    if not os.access(binary, os.X_OK):
        raise CjdocQualificationError(
            f"qualified cjdoc binary is not executable: {binary}"
        )
    actual_sha = hashlib.sha256(binary.read_bytes()).hexdigest()
    if actual_sha != config["binary_sha256"]:
        raise CjdocQualificationError(
            f"cjdoc binary sha256 mismatch: expected {config['binary_sha256']}, "
            f"got {actual_sha}"
        )

    evidence_path = binary.parent / "qualification.json"
    if evidence_path.is_symlink() or not evidence_path.is_file():
        raise CjdocQualificationError(
            f"cjdoc release qualification record is missing: {evidence_path}"
        )
    try:
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as error:
        raise CjdocQualificationError(
            f"cjdoc release qualification record is not valid JSON: {evidence_path}"
        ) from error

    version_output = _observed_version_output(binary, config)
    versions = toolchain_versions(config)
    expected = qualification_record(
        config,
        version_output=version_output,
        manifest_files_verified=RELEASE_MANIFEST_FILE_COUNT,
        versions=versions,
    )
    _validate_record(evidence, expected)
    return binary, actual_sha


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=pathlib.Path, default=DEFAULT_CONFIG)
    parser.add_argument("--binary", type=pathlib.Path)
    args = parser.parse_args()
    try:
        binary, digest = validate_qualification(
            args.config.resolve(),
            binary_override=args.binary.resolve() if args.binary else None,
        )
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"cjdoc qualification error: {error}", file=sys.stderr)
        return 1
    print(f"cjdoc qualification passed binary={binary} sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
