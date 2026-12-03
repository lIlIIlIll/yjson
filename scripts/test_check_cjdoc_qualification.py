#!/usr/bin/env python3
"""Exercise the fail-closed cjdoc release qualification record.

The fixtures build a fake release install with a real executable shell binary,
a real cjc/cjpm pair on PATH, and an independently written receipt, so every
accepted field and every rejection path is observed rather than echoed back
from the production record builder.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import pathlib
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

from check_cjdoc_qualification import (
    CjdocQualificationError,
    RELEASE_MANIFEST_FILE_COUNT,
    RELEASE_QUALIFICATION_SCHEMA,
    main,
    qualification_record,
    toolchain_versions,
    validate_qualification,
    validate_release_config,
)


REPOSITORY = "https://github.com/lIlIIlIll/cjdoc"
VERSION = "0.7.8"
REVISION = "5c065affd2c45f61549c06808537731ce46b436b"
SOURCE_TREE = "55994754cf3895b04d59889c2dfe2f9d5eb61be9"
ASSET_SHA256 = "03200265" + "b" * 56
STDX_DIGEST = "e62289d5" + "e" * 56
SDK_ARCHIVE_SHA256 = "8c5fd944" + "c" * 56
STDX_ARCHIVE_SHA256 = "c036a192" + "d" * 56
CJC_LINE = "Cangjie Compiler: 1.2.1 (cjnative)"
CJPM_LINE = "Cangjie Project Manager: 1.2.1"


def digest_of(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ReleaseFixture:
    """A self-contained qualified release tree plus an unrelated toolchain PATH."""

    def __init__(self, root: pathlib.Path) -> None:
        self.root = root
        self.toolchain = root / "toolchain"
        self.toolchain.mkdir(parents=True)
        self.write_script(self.toolchain / "cjc", f"{CJC_LINE}\nTarget: x86_64-unknown-linux-gnu")
        self.write_script(self.toolchain / "cjpm", CJPM_LINE)
        self.install = root / "install"
        (self.install / "bin").mkdir(parents=True)
        self.binary = self.install / "bin" / "cjdoc"
        self.receipt_path = self.binary.parent / "qualification.json"
        self.config_path = root / "cjdoc-tool.toml"
        self.install_script(f"cjdoc {VERSION}")
        self.write_config()

    @staticmethod
    def write_script(path: pathlib.Path, output: str) -> None:
        text = f"#!/bin/sh\nprintf '%s\\n' '{output}'\n"
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def install_script(self, output: str) -> str:
        """Replace the fake binary with one printing ``output`` and re-pin its digest."""
        self.write_script(self.binary, output)
        self.binary_sha256 = digest_of(self.binary)
        return self.binary_sha256

    def install_script_text(self, text: str) -> str:
        self.binary.write_text(text, encoding="utf-8")
        self.binary.chmod(0o755)
        self.binary_sha256 = digest_of(self.binary)
        return self.binary_sha256

    def config_text(self, **overrides: object) -> str:
        fields: dict[str, object] = {
            "schema_version": 5,
            "status": "qualified",
            "reason": "Official v0.7.8 release asset verified",
            "distribution": "release",
            "platform": "linux-x64",
            "version": VERSION,
            "version_output": f"cjdoc {VERSION}",
            "version_args": ["--version"],
            "release_tag": f"v{VERSION}",
            "release_asset_url": (
                f"{REPOSITORY}/releases/download/v{VERSION}/cjdoc-{VERSION}-linux-x64.tar.gz"
            ),
            "release_asset_sha256": ASSET_SHA256,
            "source_directory": f"cjdoc-{VERSION}",
            "binary_path": f"cjdoc-{VERSION}/cjdoc",
            "binary_sha256": self.binary_sha256,
            "manifest_path": f"cjdoc-{VERSION}/release-manifest.json",
            "source_revision": REVISION,
            "source_tree": SOURCE_TREE,
            "source_url": f"{REPOSITORY}/tree/{REVISION}",
            "license_spdx": "MIT",
            "license_url": f"{REPOSITORY}/blob/{REVISION}/LICENSE",
            "manual_url": f"{REPOSITORY}/blob/{REVISION}/docs/README.md",
            "declared_sdk_version": "1.2.0",
            "declared_stdx_digest": STDX_DIGEST,
            "declared_sdk_archive_sha256": SDK_ARCHIVE_SHA256,
            "declared_stdx_archive_sha256": STDX_ARCHIVE_SHA256,
            "cjc_channel": "sts",
            "cjc_version": "1.2.1",
        }
        fields.update(overrides)
        return "".join(
            f"{name} = {json.dumps(value, ensure_ascii=False)}\n"
            for name, value in fields.items()
        )

    def write_config(self, **overrides: object) -> None:
        self.config_path.write_text(self.config_text(**overrides), encoding="utf-8")

    def receipt(self) -> dict:
        return {
            "schemaVersion": RELEASE_QUALIFICATION_SCHEMA,
            "version": VERSION,
            "releaseTag": f"v{VERSION}",
            "assetSha256": ASSET_SHA256,
            "binarySha256": self.binary_sha256,
            "sourceRevision": REVISION,
            "sourceTree": SOURCE_TREE,
            "versionOutput": f"cjdoc {VERSION}",
            "runtimeDeclared": {
                "sdkVersion": "1.2.0",
                "stdxDigest": STDX_DIGEST,
                "sdkArchiveSha256": SDK_ARCHIVE_SHA256,
                "stdxArchiveSha256": STDX_ARCHIVE_SHA256,
            },
            "manifestFilesVerified": RELEASE_MANIFEST_FILE_COUNT,
            "toolchainVersions": {"cjc": CJC_LINE, "cjpm": CJPM_LINE},
        }

    def write_receipt(self, receipt: dict) -> None:
        self.receipt_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")

    def write_default_receipt(self) -> None:
        self.write_receipt(self.receipt())

    def config(self) -> dict:
        return tomllib.loads(self.config_path.read_text(encoding="utf-8"))

    def validate(self):
        return validate_qualification(
            self.config_path, root=self.root, binary_override=self.binary
        )


class QualificationTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = pathlib.Path(temporary.name)
        self.fixture = ReleaseFixture(self.root)
        path = os.pathsep.join([str(self.fixture.toolchain), "/usr/bin", "/bin"])
        patcher = mock.patch.dict(
            os.environ, {"PATH": path, "YJSON_CJDOC_BINARY": ""}, clear=False
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def assert_rejected(self, pattern: str) -> None:
        with self.assertRaisesRegex(CjdocQualificationError, pattern):
            self.fixture.validate()


class AcceptanceTest(QualificationTestCase):
    def test_accepts_release_asset_with_matching_receipt(self) -> None:
        self.fixture.write_default_receipt()
        binary, digest = self.fixture.validate()
        self.assertEqual(binary, self.fixture.binary)
        self.assertEqual(digest, digest_of(self.fixture.binary))

    def test_accepts_relative_config_under_explicit_root(self) -> None:
        self.fixture.write_default_receipt()
        binary, _ = validate_qualification(
            pathlib.Path("cjdoc-tool.toml"),
            root=self.root,
            binary_override=self.fixture.binary,
        )
        self.assertEqual(binary, self.fixture.binary)

    def test_accepts_environment_selected_binary(self) -> None:
        self.fixture.write_default_receipt()
        with mock.patch.dict(os.environ, {"YJSON_CJDOC_BINARY": str(self.fixture.binary)}):
            binary, _ = validate_qualification(self.fixture.config_path, root=self.root)
        self.assertEqual(binary, self.fixture.binary)

    def test_requires_a_binary_selector(self) -> None:
        self.fixture.write_default_receipt()
        with self.assertRaisesRegex(CjdocQualificationError, "requires --binary"):
            validate_qualification(self.fixture.config_path, root=self.root)

    def test_passes_configured_version_arguments(self) -> None:
        self.fixture.install_script_text(
            "#!/bin/sh\n"
            "[ \"$1\" = '--version' ] && [ \"$2\" = '--short' ] || exit 9\n"
            f"printf '%s\\n' 'cjdoc {VERSION}'\n"
        )
        self.fixture.write_config(version_args=["--version", "--short"])
        self.fixture.write_default_receipt()
        binary, _ = self.fixture.validate()
        self.assertEqual(binary, self.fixture.binary)

    def test_reports_first_version_lines_of_current_toolchain(self) -> None:
        self.assertEqual(
            toolchain_versions(self.fixture.config()),
            {"cjc": CJC_LINE, "cjpm": CJPM_LINE},
        )

    def test_cli_reports_success(self) -> None:
        self.fixture.write_default_receipt()
        stdout = io.StringIO()
        with mock.patch.object(
            sys, "argv",
            ["check_cjdoc_qualification.py", "--config", str(self.fixture.config_path),
             "--binary", str(self.fixture.binary)],
        ), contextlib.redirect_stdout(stdout):
            self.assertEqual(main(), 0)
        self.assertIn("cjdoc qualification passed", stdout.getvalue())

    def test_cli_reports_failure(self) -> None:
        self.fixture.binary.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        self.fixture.binary.chmod(0o755)
        stderr = io.StringIO()
        with mock.patch.object(
            sys, "argv",
            ["check_cjdoc_qualification.py", "--config", str(self.fixture.config_path),
             "--binary", str(self.fixture.binary)],
        ), contextlib.redirect_stderr(stderr):
            self.assertEqual(main(), 1)
        self.assertIn("cjdoc qualification error", stderr.getvalue())


class ConfigTest(QualificationTestCase):
    def test_accepts_the_canonical_record(self) -> None:
        validate_release_config(self.fixture.config())

    def test_rejects_unqualified_record(self) -> None:
        self.fixture.write_config(status="unqualified", reason="missing asset")
        with self.assertRaisesRegex(CjdocQualificationError, "missing asset"):
            validate_release_config(self.fixture.config())

    def test_rejects_schema_distribution_and_platform_drift(self) -> None:
        for field, value, message in (
            ("schema_version", 4, "schema_version"),
            ("distribution", "source", "distribution must be release"),
            ("platform", "linux-x86_64", "platform"),
        ):
            with self.subTest(field=field):
                self.fixture.write_config(**{field: value})
                with self.assertRaisesRegex(CjdocQualificationError, message):
                    validate_release_config(self.fixture.config())

    def test_rejects_release_tag_not_matching_version(self) -> None:
        self.fixture.write_config(release_tag="v0.7.7")
        with self.assertRaisesRegex(CjdocQualificationError, "release_tag"):
            validate_release_config(self.fixture.config())

    def test_rejects_non_semantic_version(self) -> None:
        self.fixture.write_config(version="0.7", release_tag="v0.7")
        with self.assertRaisesRegex(CjdocQualificationError, "semantic version"):
            validate_release_config(self.fixture.config())

    def test_rejects_unofficial_asset_urls(self) -> None:
        for url in (
            f"https://example.test/cjdoc-{VERSION}-linux-x64.tar.gz",
            f"http://github.com/lIlIIlIll/cjdoc/releases/download/v{VERSION}/"
            f"cjdoc-{VERSION}-linux-x64.tar.gz",
            f"{REPOSITORY}/releases/download/v0.7.7/cjdoc-{VERSION}-linux-x64.tar.gz",
            f"{REPOSITORY}/releases/download/v{VERSION}/cjdoc-linux-x64.tar.gz",
            f"{REPOSITORY}/releases/download/v{VERSION}/cjdoc-{VERSION}-linux-x64.zip",
            f"{REPOSITORY}/releases/download/v{VERSION}/../v0.7.7/cjdoc-{VERSION}-linux-x64.tar.gz",
        ):
            with self.subTest(url=url):
                self.fixture.write_config(release_asset_url=url)
                with self.assertRaisesRegex(CjdocQualificationError, "release_asset_url"):
                    validate_release_config(self.fixture.config())

    def test_rejects_unpinned_source_documents(self) -> None:
        for field, url in (
            ("source_url", f"{REPOSITORY}/tree/main"),
            ("source_url", f"https://example.test/cjdoc/tree/{REVISION}"),
            ("license_url", f"{REPOSITORY}/blob/main/LICENSE"),
            ("manual_url", f"{REPOSITORY}/blob/{REVISION}/README.md"),
        ):
            with self.subTest(field=field, url=url):
                self.fixture.write_config(**{field: url})
                with self.assertRaisesRegex(CjdocQualificationError, field):
                    validate_release_config(self.fixture.config())

    def test_rejects_uppercase_or_malformed_digests(self) -> None:
        for field in (
            "release_asset_sha256", "binary_sha256", "declared_stdx_digest",
            "declared_sdk_archive_sha256", "declared_stdx_archive_sha256",
        ):
            for value in (ASSET_SHA256.upper(), ASSET_SHA256[:63], ASSET_SHA256 + "0"):
                with self.subTest(field=field, value=value):
                    self.fixture.write_config(**{field: value})
                    with self.assertRaisesRegex(CjdocQualificationError, "lowercase SHA-256"):
                        validate_release_config(self.fixture.config())

    def test_rejects_malformed_source_identity(self) -> None:
        for field in ("source_revision", "source_tree"):
            for value in (REVISION.upper(), REVISION[:39], "main"):
                with self.subTest(field=field, value=value):
                    self.fixture.write_config(**{field: value})
                    with self.assertRaisesRegex(CjdocQualificationError, "lowercase Git object id"):
                        validate_release_config(self.fixture.config())

    def test_rejects_unsafe_or_misrooted_archive_paths(self) -> None:
        cases = (
            ("binary_path", "/usr/bin/cjdoc"),
            ("binary_path", f"../cjdoc-{VERSION}/cjdoc"),
            ("binary_path", f"cjdoc-{VERSION}\\cjdoc"),
            ("binary_path", f"cjdoc-{VERSION}/../../cjdoc"),
            ("binary_path", f"cjdoc-{VERSION}/"),
            ("binary_path", "cjdoc"),
            ("binary_path", "cjdoc-0.7.7/cjdoc"),
            ("manifest_path", f"release-manifest-{VERSION}.json"),
            ("manifest_path", f"cjdoc-{VERSION}/../../manifest.json"),
            ("source_directory", "cjdoc-0.7.7"),
        )
        for field, value in cases:
            with self.subTest(field=field, value=value):
                self.fixture.write_config(**{field: value})
                with self.assertRaisesRegex(
                    CjdocQualificationError,
                    "safe relative path|identify the release archive root",
                ):
                    validate_release_config(self.fixture.config())

    def test_rejects_toolchain_policy_drift(self) -> None:
        for field, value, message in (
            ("cjc_channel", "nightly", "STS Cangjie channel"),
            ("cjc_version", "1.2.0-alpha", "pinned STS compiler version"),
            ("declared_sdk_version", "1.1.3", "declared_sdk_version"),
            ("declared_sdk_version", "1.2.2", "declared_sdk_version"),
            ("declared_sdk_version", "1.2.0-alpha", "declared_sdk_version"),
        ):
            with self.subTest(field=field):
                self.fixture.write_config(**{field: value})
                with self.assertRaisesRegex(CjdocQualificationError, message):
                    validate_release_config(self.fixture.config())

    def test_rejects_missing_fields(self) -> None:
        for field in ("version_output", "version_args", "license_spdx", "status", "release_tag"):
            with self.subTest(field=field):
                self.fixture.config_path.write_text(
                    "".join(
                        f"{line}\n"
                        for line in self.fixture.config_text().splitlines()
                        if not line.startswith(f"{field} = ")
                    ),
                    encoding="utf-8",
                )
                with self.assertRaises(CjdocQualificationError):
                    validate_release_config(self.fixture.config())


class BinaryTest(QualificationTestCase):
    def test_rejects_tampered_binary_bytes(self) -> None:
        self.fixture.write_default_receipt()
        self.fixture.binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        self.fixture.binary.chmod(0o755)
        self.assert_rejected("binary sha256 mismatch")

    def test_rejects_symlinked_binary(self) -> None:
        self.fixture.write_default_receipt()
        link = self.root / "install" / "bin" / "cjdoc-link"
        link.symlink_to(self.fixture.binary)
        with self.assertRaisesRegex(CjdocQualificationError, "symbolic link"):
            validate_qualification(
                self.fixture.config_path, root=self.root, binary_override=link
            )

    def test_rejects_non_executable_binary(self) -> None:
        self.fixture.write_default_receipt()
        self.fixture.binary.chmod(0o644)
        self.assert_rejected("not executable")

    def test_rejects_directory_binary(self) -> None:
        with self.assertRaisesRegex(CjdocQualificationError, "binary is missing"):
            validate_qualification(
                self.fixture.config_path,
                root=self.root,
                binary_override=self.fixture.install,
            )

    def test_rejects_binary_reporting_another_version(self) -> None:
        self.fixture.install_script("cjdoc 0.7.7")
        self.fixture.write_config()
        self.fixture.write_default_receipt()
        self.assert_rejected("version mismatch")

    def test_rejects_binary_failing_version_command(self) -> None:
        self.fixture.install_script_text("#!/bin/sh\nexit 3\n")
        self.fixture.write_config()
        self.fixture.write_default_receipt()
        self.assert_rejected("version command failed with exit 3")

    def test_rejects_receipt_recording_other_version_output(self) -> None:
        receipt = self.fixture.receipt()
        receipt["versionOutput"] = f"cjdoc {VERSION}-dev"
        self.fixture.write_receipt(receipt)
        self.assert_rejected("versionOutput mismatch")


class ReceiptTest(QualificationTestCase):
    def test_rejects_missing_receipt(self) -> None:
        self.assert_rejected("qualification record is missing")

    def test_rejects_symlinked_receipt(self) -> None:
        other = self.root / "receipt.json"
        other.write_text(json.dumps(self.fixture.receipt()), encoding="utf-8")
        self.fixture.receipt_path.symlink_to(other)
        self.assert_rejected("qualification record is missing")

    def test_rejects_undecodable_receipt(self) -> None:
        self.fixture.receipt_path.write_text("{not json", encoding="utf-8")
        self.assert_rejected("not valid JSON")

    def test_rejects_non_object_receipt(self) -> None:
        self.fixture.receipt_path.write_text("[]", encoding="utf-8")
        self.assert_rejected("must be an object")

    def test_rejects_each_tampered_field(self) -> None:
        cases = (
            ("schemaVersion", "yjson.cjdoc-build/2"),
            ("version", "0.7.7"),
            ("releaseTag", "v0.7.7"),
            ("assetSha256", "f" * 64),
            ("binarySha256", "e" * 64),
            ("sourceRevision", "0" * 40),
            ("sourceTree", "1" * 40),
            ("manifestFilesVerified", RELEASE_MANIFEST_FILE_COUNT - 1),
            ("manifestFilesVerified", RELEASE_MANIFEST_FILE_COUNT + 1),
            ("manifestFilesVerified", str(RELEASE_MANIFEST_FILE_COUNT)),
            ("toolchainVersions", {"cjc": CJC_LINE, "cjpm": "Cangjie Project Manager: 1.1.3"}),
            ("toolchainVersions", {"cjc": CJC_LINE}),
            ("runtimeDeclared", {
                "sdkVersion": "1.2.0",
                "stdxDigest": "0" * 64,
                "sdkArchiveSha256": SDK_ARCHIVE_SHA256,
                "stdxArchiveSha256": STDX_ARCHIVE_SHA256,
            }),
            ("runtimeDeclared", {"sdkVersion": "1.2.0"}),
        )
        for field, value in cases:
            with self.subTest(field=field, value=value):
                receipt = self.fixture.receipt()
                receipt[field] = value
                self.fixture.write_receipt(receipt)
                self.assert_rejected(f"{field} mismatch|record fields mismatch")

    def test_rejects_extra_receipt_field(self) -> None:
        receipt = self.fixture.receipt()
        receipt["configSha256"] = "a" * 64
        self.fixture.write_receipt(receipt)
        self.assert_rejected("fields mismatch")

    def test_rejects_removed_receipt_field(self) -> None:
        receipt = self.fixture.receipt()
        del receipt["sourceTree"]
        self.fixture.write_receipt(receipt)
        self.assert_rejected("fields mismatch")

    def test_rejects_receipt_with_private_path(self) -> None:
        receipt = self.fixture.receipt()
        receipt["versionOutput"] = f"cjdoc {VERSION} from {self.root}"
        self.fixture.write_receipt(receipt)
        self.assert_rejected("versionOutput mismatch")


class RecordTest(QualificationTestCase):
    def test_builds_the_shared_deterministic_record(self) -> None:
        record = qualification_record(
            self.fixture.config(),
            version_output=f"  cjdoc {VERSION}\n",
            manifest_files_verified=RELEASE_MANIFEST_FILE_COUNT,
            versions={"cjc": f"  {CJC_LINE}  ", "cjpm": CJPM_LINE},
        )
        self.assertEqual(record, self.fixture.receipt())
        self.assertEqual(
            list(record),
            [
                "schemaVersion", "version", "releaseTag", "assetSha256",
                "binarySha256", "sourceRevision", "sourceTree", "versionOutput",
                "runtimeDeclared", "manifestFilesVerified", "toolchainVersions",
            ],
        )

    def test_rejects_incomplete_manifest_verification(self) -> None:
        for count in (
            0, RELEASE_MANIFEST_FILE_COUNT - 1, RELEASE_MANIFEST_FILE_COUNT + 1,
            str(RELEASE_MANIFEST_FILE_COUNT), True, float(RELEASE_MANIFEST_FILE_COUNT),
        ):
            with self.subTest(count=count):
                with self.assertRaisesRegex(CjdocQualificationError, "manifestFilesVerified"):
                    qualification_record(
                        self.fixture.config(),
                        version_output=f"cjdoc {VERSION}",
                        manifest_files_verified=count,
                        versions={"cjc": CJC_LINE, "cjpm": CJPM_LINE},
                    )

    def test_rejects_unusable_version_output(self) -> None:
        for output in ("", "   ", None, f"cjdoc {VERSION}\x00"):
            with self.subTest(output=output):
                with self.assertRaisesRegex(CjdocQualificationError, "versionOutput"):
                    qualification_record(
                        self.fixture.config(),
                        version_output=output,
                        manifest_files_verified=RELEASE_MANIFEST_FILE_COUNT,
                        versions={"cjc": CJC_LINE, "cjpm": CJPM_LINE},
                    )

    def test_rejects_unusable_toolchain_versions(self) -> None:
        for versions in (
            {}, {"cjc": CJC_LINE}, {"cjc": CJC_LINE, "cjpm": CJPM_LINE, "cjc2": "x"},
            {"cjc": "", "cjpm": CJPM_LINE},
            {"cjc": f"{CJC_LINE}\nTarget: x", "cjpm": CJPM_LINE},
            {"cjc": CJC_LINE, "cjpm": "Cangjie Project Manager: 1.1.3"},
        ):
            with self.subTest(versions=versions):
                with self.assertRaisesRegex(
                    CjdocQualificationError, "toolchainVersions|pinned STS version"
                ):
                    qualification_record(
                        self.fixture.config(),
                        version_output=f"cjdoc {VERSION}",
                        manifest_files_verified=RELEASE_MANIFEST_FILE_COUNT,
                        versions=versions,
                    )

    def test_rejects_incomplete_config(self) -> None:
        config = self.fixture.config()
        del config["release_asset_sha256"]
        with self.assertRaisesRegex(CjdocQualificationError, "release_asset_sha256"):
            qualification_record(
                config,
                version_output=f"cjdoc {VERSION}",
                manifest_files_verified=RELEASE_MANIFEST_FILE_COUNT,
                versions={"cjc": CJC_LINE, "cjpm": CJPM_LINE},
            )


class ToolchainPolicyTest(QualificationTestCase):
    def test_rejects_wrong_or_non_sts_toolchain_versions(self) -> None:
        for command, output in (
            ("cjc", "Cangjie Compiler: 1.1.1 (cjnative)"),
            ("cjc", "Cangjie Compiler: 1.2.0 (cjnative)"),
            ("cjc", "Cangjie Compiler: 1.2.0-alpha.20260829040003 (cjnative)"),
            ("cjc", ""),
            ("cjpm", "Cangjie Project Manager: 1.1.3"),
            ("cjpm", "Cangjie Project Manager: 1.2.0"),
            ("cjpm", "Cangjie Project Manager: 1.2.0-alpha.20261026040003"),
        ):
            with self.subTest(command=command, output=output):
                versions = {"cjc": CJC_LINE, "cjpm": CJPM_LINE}
                versions[command] = output
                with self.assertRaises(CjdocQualificationError):
                    qualification_record(
                        self.fixture.config(),
                        version_output=f"cjdoc {VERSION}",
                        manifest_files_verified=RELEASE_MANIFEST_FILE_COUNT,
                        versions=versions,
                    )

    def test_rejects_product_ci_nightly_producer_environment(self) -> None:
        with mock.patch.dict(os.environ, {"YJSON_CI_SDK_ROOT": str(self.root / "nightly")}):
            with self.assertRaisesRegex(CjdocQualificationError, "pinned STS SDK"):
                toolchain_versions(self.fixture.config())

    def test_rejects_absent_current_toolchain(self) -> None:
        with mock.patch.dict(os.environ, {"PATH": str(self.root / "empty")}):
            with self.assertRaisesRegex(CjdocQualificationError, "cannot query the current cjc"):
                toolchain_versions(self.fixture.config())


if __name__ == "__main__":
    unittest.main()
