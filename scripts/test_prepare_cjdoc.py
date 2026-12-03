#!/usr/bin/env python3
"""Exercise release-asset installation, cache reuse, and tamper rejection.

Every fixture here is an independent fake release: a generated tar.gz with its
own manifest, candidate receipt, payload hashes, and a real executable shell
script that answers the version probe. Nothing is copied from the real
upstream asset, so a failure means the installer's own checks failed.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import tarfile
import tempfile
import textwrap
import tomllib
import unittest
from unittest import mock

from check_cjdoc_qualification import (
    RELEASE_MANIFEST_FILE_COUNT,
    RELEASE_QUALIFICATION_SCHEMA,
    CjdocQualificationError,
    qualification_record,
    validate_qualification,
)
from prepare_cjdoc import (
    MAX_ARCHIVE_BYTES,
    CjdocPrepareError,
    download_archive,
    prepare,
)


VERSION = "0.7.8"
RELEASE_TAG = "v0.7.8"
SOURCE_REVISION = "5c065affd2c45f61549c06808537731ce46b436b"
SOURCE_TREE = "55994754cf3895b04d59889c2dfe2f9d5eb61be9"
ASSET_SHA256 = "0" * 64
STDX_DIGEST = "e" * 64
SDK_ARCHIVE_SHA256 = "8" * 64
STDX_ARCHIVE_SHA256 = "c" * 64
CJC_VERSION = "Cangjie Compiler: 1.2.1 (cjnative)"
CJPM_VERSION = "Cangjie Project Manager: 1.2.1"
VERSIONS = {"cjc": CJC_VERSION, "cjpm": CJPM_VERSION}
SOURCE_DIRECTORY = f"cjdoc-{VERSION}"
BINARY_BODY = b"#!/bin/sh\nprintf '%s\\n' 'cjdoc 0.7.8'\n"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: pathlib.Path) -> str:
    return sha256_bytes(path.read_bytes())


def cache_root_name(config_path: pathlib.Path) -> str:
    digest = sha256_file(config_path)
    return f"{VERSION}-{SOURCE_REVISION[:12]}-{digest[:16]}"


class FakeRelease:
    """Build a self-consistent release archive plus the config that pins it."""

    def __init__(self, root: pathlib.Path) -> None:
        self.root = root
        self.source = root / SOURCE_DIRECTORY
        self.archive = root / "cjdoc-release.tar.gz"
        self.config_path = root / "cjdoc-tool.toml"

    def payload_files(self, count: int = RELEASE_MANIFEST_FILE_COUNT) -> dict[str, bytes]:
        files = {
            "LICENSE": b"MIT License fixture\n",
            "README.md": b"# cjdoc fixture\n",
            "THIRD_PARTY_NOTICES.md": b"fixture notices\n",
            "cjdoc": BINARY_BODY,
        }
        schema_total = count - len(files) - 1
        if schema_total < 0:
            raise AssertionError("fixture file count is too small")
        for index in range(schema_total):
            files[f"docs/schema/schema-{index:02d}.json"] = json.dumps(
                {"schema": index}
            ).encode("utf-8")
        return files

    def create(
        self,
        *,
        binary_body: bytes = BINARY_BODY,
        manifest_mutator=None,
        candidate_mutator=None,
        payload_mutator=None,
        manifest_file_count: int = RELEASE_MANIFEST_FILE_COUNT,
        extra_members: tuple[tuple[str, str], ...] = (),
        binary_sha256_override: str | None = None,
    ) -> pathlib.Path:
        self.source.mkdir(parents=True)
        files = self.payload_files()
        files["cjdoc"] = binary_body
        for name, content in files.items():
            target = self.source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            if name == "cjdoc":
                target.chmod(0o755)

        candidate = {
            "schemaVersion": "cjdoc.release-candidate/1",
            "source": {
                "commit": SOURCE_REVISION,
                "tag": RELEASE_TAG,
                "tree": SOURCE_TREE,
                "releaseVersion": VERSION,
                "dirty": False,
            },
            "platform": {"id": "linux-x64", "os": "Linux", "architecture": "x86_64"},
            "toolchain": {
                "sdkVersion": "1.2.0",
                "stdxVersion": "1.2.0",
                "stdxDigest": STDX_DIGEST,
                "sdkArchiveSha256": SDK_ARCHIVE_SHA256,
                "stdxArchiveSha256": STDX_ARCHIVE_SHA256,
            },
            "binary": {
                "path": "target/release/bin/main",
                "sha256": sha256_bytes(binary_body),
                "size": len(binary_body),
                "versionOutput": "cjdoc 0.7.8",
            },
        }
        if candidate_mutator is not None:
            candidate = candidate_mutator(candidate)
        candidate_bytes = json.dumps(candidate, indent=2).encode("utf-8")
        (self.source / "release-candidate.json").write_bytes(candidate_bytes)

        manifest_files = {}
        for name in sorted(files):
            path = self.source / name
            manifest_files[name] = {
                "sha256": sha256_file(path),
                "size": path.stat().st_size,
            }
        manifest_files["release-candidate.json"] = {
            "sha256": sha256_bytes(candidate_bytes),
            "size": len(candidate_bytes),
        }
        selected = dict(list(sorted(manifest_files.items()))[:manifest_file_count])
        manifest = {
            "schemaVersion": "cjdoc.release-package/4",
            "releaseTag": RELEASE_TAG,
            "version": VERSION,
            "platform": "linux-x64",
            "sourceCommit": SOURCE_REVISION,
            "sourceTree": SOURCE_TREE,
            "runtime": {
                "requiresCangjieSdk": True,
                "requiresStdx": True,
                "sdkVersion": "1.2.0",
                "stdxVersion": "1.2.0",
                "sdkArchiveSha256": SDK_ARCHIVE_SHA256,
                "stdxArchiveSha256": STDX_ARCHIVE_SHA256,
            },
            "candidateReceiptSha256": sha256_bytes(candidate_bytes),
            "files": selected,
        }
        if manifest_mutator is not None:
            manifest = manifest_mutator(manifest)
        (self.source / "release-manifest.json").write_bytes(
            json.dumps(manifest, indent=2).encode("utf-8")
        )

        if payload_mutator is not None:
            payload_mutator(self.source)

        with tarfile.open(self.archive, "w:gz") as archive:
            for path in sorted(self.source.rglob("*")):
                if not path.is_file():
                    continue
                relative = path.relative_to(self.source).as_posix()
                archive.add(path, arcname=f"{SOURCE_DIRECTORY}/{relative}")
            for name, kind in extra_members:
                self.add_extra(archive, name, kind)

        self.write_config(
            asset_sha256=sha256_file(self.archive),
            binary_sha256=binary_sha256_override or sha256_bytes(binary_body),
        )
        return self.config_path

    @staticmethod
    def add_extra(archive: tarfile.TarFile, name: str, kind: str) -> None:
        if kind == "file":
            import io

            payload = b"extra\n"
            info = tarfile.TarInfo(name)
            info.size = len(payload)
            info.mode = 0o644
            archive.addfile(info, io.BytesIO(payload))
        elif kind == "link":
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            info.mode = 0o777
            archive.addfile(info)
        else:
            raise AssertionError(f"unknown extra member kind {kind}")

    def write_config(self, *, asset_sha256: str, binary_sha256: str) -> None:
        self.config_path.write_text(
            textwrap.dedent(f'''
                schema_version = 5
                status = "qualified"
                reason = "fixture release asset"
                distribution = "release"
                platform = "linux-x64"

                version = "{VERSION}"
                version_output = "cjdoc {VERSION}"
                version_args = ["--version"]

                release_tag = "{RELEASE_TAG}"
                release_asset_url = "https://github.com/lIlIIlIll/cjdoc/releases/download/{RELEASE_TAG}/cjdoc-{VERSION}-linux-x64.tar.gz"
                release_asset_sha256 = "{asset_sha256}"
                source_directory = "{SOURCE_DIRECTORY}"
                binary_path = "{SOURCE_DIRECTORY}/cjdoc"
                binary_sha256 = "{binary_sha256}"
                manifest_path = "{SOURCE_DIRECTORY}/release-manifest.json"
                source_revision = "{SOURCE_REVISION}"
                source_tree = "{SOURCE_TREE}"
                source_url = "https://github.com/lIlIIlIll/cjdoc/tree/{SOURCE_REVISION}"
                license_spdx = "MIT"
                license_url = "https://github.com/lIlIIlIll/cjdoc/blob/{SOURCE_REVISION}/LICENSE"
                manual_url = "https://github.com/lIlIIlIll/cjdoc/blob/{SOURCE_REVISION}/docs/README.md"

                declared_sdk_version = "1.2.0"
                declared_stdx_digest = "{STDX_DIGEST}"
                declared_sdk_archive_sha256 = "{SDK_ARCHIVE_SHA256}"
                declared_stdx_archive_sha256 = "{STDX_ARCHIVE_SHA256}"

                cjc_channel = "sts"
                cjc_version = "1.2.1"
            ''').lstrip(),
            encoding="utf-8",
        )


class PrepareCjdocTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = pathlib.Path(self.temporary.name)
        self.fixture = FakeRelease(self.root)
        self.cache = self.root / "cache"
        self.downloads: list[str] = []
        patches = (
            mock.patch("prepare_cjdoc.download_archive", side_effect=self.download),
            mock.patch("prepare_cjdoc.toolchain_versions", return_value=dict(VERSIONS)),
            mock.patch(
                "check_cjdoc_qualification.toolchain_versions",
                return_value=dict(VERSIONS),
            ),
        )
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    def download(self, url: str, destination: pathlib.Path) -> None:
        self.downloads.append(url)
        destination.write_bytes(self.fixture.archive.read_bytes())

    def build(self) -> pathlib.Path:
        return prepare(self.fixture.config_path, self.cache, None)

    def test_installs_release_and_reuses_unchanged_cache(self) -> None:
        config_path = self.fixture.create()
        binary = self.build()

        self.assertEqual(
            binary,
            self.cache / cache_root_name(config_path) / "bin" / "cjdoc",
        )
        self.assertTrue(binary.is_file())
        self.assertEqual(binary.read_bytes(), BINARY_BODY)
        self.assertEqual(self.downloads, [
            f"https://github.com/lIlIIlIll/cjdoc/releases/download/{RELEASE_TAG}/"
            f"cjdoc-{VERSION}-linux-x64.tar.gz",
        ])
        installed = {
            path.relative_to(binary.parent.parent).as_posix()
            for path in binary.parent.parent.rglob("*")
        }
        self.assertEqual(installed, {"bin", "bin/cjdoc", "bin/qualification.json"})

        config = tomllib.loads(config_path.read_text(encoding="utf-8"))
        record = json.loads(
            (binary.parent / "qualification.json").read_text(encoding="utf-8")
        )
        self.assertEqual(record, qualification_record(
            config,
            version_output="cjdoc 0.7.8",
            manifest_files_verified=RELEASE_MANIFEST_FILE_COUNT,
            versions=VERSIONS,
        ))
        self.assertEqual(record["schemaVersion"], RELEASE_QUALIFICATION_SCHEMA)
        self.assertEqual(len(record), 11)
        self.assertNotIn(str(self.root), json.dumps(record))
        self.assertEqual(record["toolchainVersions"], VERSIONS)

        # A second run reuses the qualified cache without touching the network.
        self.assertEqual(self.build(), binary)
        self.assertEqual(len(self.downloads), 1)
        self.assertEqual(
            validate_qualification(config_path, binary_override=binary)[0], binary
        )

    def test_rejects_archive_digest_mismatch_without_creating_cache(self) -> None:
        self.fixture.create()
        tampered = self.root / "tampered.tar.gz"
        data = bytearray(self.fixture.archive.read_bytes())
        data[-1] ^= 0xFF
        tampered.write_bytes(bytes(data))
        with self.assertRaisesRegex(CjdocPrepareError, "archive checksum mismatch"):
            prepare(self.fixture.config_path, self.cache, tampered)
        self.assertFalse(any(self.cache.glob("*")) if self.cache.exists() else False)
        self.assertEqual(self.downloads, [])

    def test_rejects_tampered_payload(self) -> None:
        def mutate(source: pathlib.Path) -> None:
            (source / "README.md").write_bytes(b"tampered\n")

        self.fixture.create(payload_mutator=mutate)
        with self.assertRaisesRegex(CjdocPrepareError, "release payload mismatch"):
            self.build()
        self.assertFalse((self.cache / cache_root_name(self.fixture.config_path)).exists())

    def test_rejects_manifest_field_drift(self) -> None:
        def mutate(manifest: dict) -> dict:
            manifest["releaseTag"] = "v0.7.7"
            return manifest

        self.fixture.create(manifest_mutator=mutate)
        with self.assertRaisesRegex(CjdocPrepareError, "release manifest releaseTag mismatch"):
            self.build()

    def test_rejects_manifest_file_count_drift(self) -> None:
        self.fixture.create(manifest_file_count=RELEASE_MANIFEST_FILE_COUNT - 1)
        with self.assertRaisesRegex(
            CjdocPrepareError,
            f"must list {RELEASE_MANIFEST_FILE_COUNT} files",
        ):
            self.build()

    def test_rejects_candidate_toolchain_drift(self) -> None:
        def mutate(candidate: dict) -> dict:
            candidate["toolchain"]["stdxDigest"] = "f" * 64
            return candidate

        self.fixture.create(candidate_mutator=mutate)
        with self.assertRaisesRegex(
            CjdocPrepareError, "release candidate toolchain stdxDigest mismatch"
        ):
            self.build()

    def test_rejects_candidate_receipt_digest_drift(self) -> None:
        def mutate(manifest: dict) -> dict:
            manifest["candidateReceiptSha256"] = "b" * 64
            return manifest

        self.fixture.create(manifest_mutator=mutate)
        with self.assertRaisesRegex(
            CjdocPrepareError, "candidateReceiptSha256 mismatch"
        ):
            self.build()

    def test_rejects_binary_digest_mismatch(self) -> None:
        self.fixture.create(binary_sha256_override="a" * 64)
        with self.assertRaisesRegex(CjdocPrepareError, "cjdoc binary SHA-256 mismatch"):
            self.build()

    def test_rejects_version_output_drift(self) -> None:
        body = b"#!/bin/sh\nprintf '%s\\n' 'cjdoc 0.7.7'\n"
        self.fixture.create(
            binary_body=body,
            candidate_mutator=lambda candidate: {
                **candidate,
                "binary": {
                    **candidate["binary"],
                    "sha256": sha256_bytes(body),
                    "size": len(body),
                    "versionOutput": f"cjdoc {VERSION}",
                },
            },
        )
        with self.assertRaisesRegex(CjdocPrepareError, "unexpected version"):
            self.build()

    def test_rejects_traversal_member(self) -> None:
        self.fixture.create(extra_members=(("../escape.txt", "file"),))
        with self.assertRaisesRegex(CjdocPrepareError, "unsafe cjdoc archive member"):
            self.build()

    def test_rejects_member_outside_expected_root(self) -> None:
        self.fixture.create(extra_members=(("other-root/file.txt", "file"),))
        with self.assertRaisesRegex(CjdocPrepareError, "unsafe cjdoc archive member"):
            self.build()

    def test_rejects_link_member(self) -> None:
        self.fixture.create(
            extra_members=((f"{SOURCE_DIRECTORY}/escape-link", "link"),)
        )
        with self.assertRaisesRegex(
            CjdocPrepareError, "unsupported cjdoc archive member"
        ):
            self.build()

    def test_rejects_duplicate_member(self) -> None:
        self.fixture.create(
            extra_members=((f"{SOURCE_DIRECTORY}/LICENSE", "file"),)
        )
        with self.assertRaisesRegex(CjdocPrepareError, "duplicate cjdoc archive member"):
            self.build()

    def test_rejects_missing_archive_override(self) -> None:
        self.fixture.create()
        with self.assertRaisesRegex(CjdocPrepareError, "release archive is missing"):
            prepare(self.fixture.config_path, self.cache, self.root / "absent.tar.gz")

    def test_rejects_oversized_archive_override(self) -> None:
        self.fixture.create()
        with mock.patch("prepare_cjdoc.MAX_ARCHIVE_BYTES", 64):
            with self.assertRaisesRegex(CjdocPrepareError, "exceeds"):
                prepare(self.fixture.config_path, self.cache, self.fixture.archive)
        self.assertEqual(self.downloads, [])

    def test_download_enforces_size_limit(self) -> None:
        class Response:
            def __init__(self) -> None:
                self.chunks = [b"x" * 8, b"x" * 8]

            def read(self, _: int) -> bytes:
                return self.chunks.pop(0) if self.chunks else b""

            def __enter__(self) -> "Response":
                return self

            def __exit__(self, *_: object) -> None:
                return None

        destination = self.root / "limited.tar.gz"
        with mock.patch("urllib.request.urlopen", return_value=Response()):
            with mock.patch("prepare_cjdoc.MAX_ARCHIVE_BYTES", 10):
                with self.assertRaisesRegex(CjdocPrepareError, "exceeds"):
                    download_archive("https://example.invalid/cjdoc.tar.gz", destination)

    def test_preserves_invalid_existing_cache(self) -> None:
        self.fixture.create()
        final_root = self.cache / cache_root_name(self.fixture.config_path)
        (final_root / "bin").mkdir(parents=True)
        stale = final_root / "bin" / "cjdoc"
        stale.write_bytes(b"stale")
        with self.assertRaisesRegex(CjdocPrepareError, "invalid cjdoc cache exists"):
            self.build()
        self.assertEqual(stale.read_bytes(), b"stale")
        self.assertEqual(
            sorted(path.name for path in final_root.rglob("*")),
            ["bin", "cjdoc"],
        )
        self.assertEqual(self.downloads, [])

    def test_install_failure_leaves_no_partial_cache(self) -> None:
        self.fixture.create()
        with mock.patch("prepare_cjdoc.os.replace", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(
                CjdocPrepareError, "cannot install qualified cjdoc cache"
            ):
                self.build()
        self.assertFalse((self.cache / cache_root_name(self.fixture.config_path)).exists())
        self.assertEqual(
            [path for path in self.cache.iterdir()], [],
        )

    def test_rejects_config_that_is_not_a_release(self) -> None:
        self.fixture.create()
        text = self.fixture.config_path.read_text(encoding="utf-8").replace(
            'distribution = "release"', 'distribution = "source"'
        )
        self.fixture.config_path.write_text(text, encoding="utf-8")
        with self.assertRaises(CjdocQualificationError):
            self.build()
        self.assertEqual(self.downloads, [])


if __name__ == "__main__":
    unittest.main()
