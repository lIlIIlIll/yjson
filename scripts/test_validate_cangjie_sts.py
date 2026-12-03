#!/usr/bin/env python3
"""Regression tests for the hosted-CI STS resolver."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


SCRIPT = pathlib.Path(__file__).with_name("validate_cangjie_sts.py")
WORKFLOW = SCRIPT.parents[1] / ".github" / "workflows" / "ci.yml"
SPEC = importlib.util.spec_from_file_location("validate_cangjie_sts", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
STS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(STS)

VERSION = "1.2.1"
CJC = f"Cangjie Compiler: {VERSION} (cjnative)\nTarget: x86_64-unknown-linux-gnu"
CJPM = f"Cangjie Project Manager: {VERSION}"


class StsResolverTests(unittest.TestCase):
    def test_exact_pinned_version_validation(self) -> None:
        self.assertEqual(STS.pinned_sts_version(), VERSION)
        self.assertEqual(STS.validate_version(VERSION), VERSION)
        for invalid in (
            "",
            "sts",
            "1.1",
            VERSION + " ",
            "1.2.0",
            "1.1.0",
            "1.2.0-alpha.20260831010012",
            "1.2.0-beta.1",
            "1.2.0.1",
            "1.1.3",
            "1.1.2",
            "1.1.4",
        ):
            with self.subTest(version=invalid):
                with self.assertRaises(ValueError):
                    STS.validate_version(invalid)

    def test_validate_version_cli_is_network_free(self) -> None:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            status = STS.main(["--validate-version", VERSION])
        self.assertEqual(status, 0)
        self.assertEqual(stdout.getvalue(), VERSION + "\n")

    def test_installed_tools_reject_old_daily_and_mismatched_resolution(self) -> None:
        with mock.patch.dict(os.environ, {"YJSON_RESOLVED_CANGJIE": ""}):
            self.assertEqual(STS.validate_installed_outputs(CJC, CJPM), VERSION)
            for compiler, manager in (
                (CJC.replace(VERSION, "1.2.0"), CJPM),
                (CJC.replace(VERSION, "1.2.0-alpha.20261026040003"), CJPM),
                (CJC, CJPM.replace(VERSION, "1.2.0")),
                (CJC, CJPM + "-alpha.20261026040003"),
                ("", CJPM), (CJC, ""),
            ):
                with self.subTest(cjc=compiler, cjpm=manager), self.assertRaises(ValueError):
                    STS.validate_installed_outputs(compiler, manager)
        with mock.patch.dict(os.environ, {"YJSON_RESOLVED_CANGJIE": "1.1.3"}):
            with self.assertRaises(ValueError):
                STS.validate_installed_outputs(CJC, CJPM)

    def test_installation_record_uses_real_cjv_receipts_without_local_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            binary = root / "bin/cjc"
            binary.parent.mkdir()
            binary.write_bytes(b"compiler")
            manager = root / "tools/bin/cjpm"
            manager.parent.mkdir(parents=True)
            manager.write_bytes(b"manager")
            receipt = root / ".cjv/toolchain.toml"
            receipt.parent.mkdir()
            receipt.write_text(f'release = "sts-{VERSION}"\ntuple = "linux-x64"\nsha256 = "' + "a" * 64 + '"\n')
            component = root / ".cjv/components/manifest-stdx"
            component.parent.mkdir()
            component.write_text("dynamic/stdx/encoding.json.cjo\n")
            with mock.patch.object(STS.shutil, "which", side_effect=lambda name: str(binary if name == "cjc" else manager)):
                record = STS.installation_record(VERSION, CJC, CJPM)
                self.assertEqual(record["sdkArchiveSha256"], "a" * 64)
                self.assertEqual(set(record["binarySha256"]), {"cjc", "cjpm"})
                self.assertNotIn(str(root), str(record))
                receipt.write_text(receipt.read_text().replace(f"sts-{VERSION}", "sts-1.2.0"))
                with self.assertRaisesRegex(ValueError, "pinned STS release"):
                    STS.installation_record(VERSION, CJC, CJPM)
                receipt.write_text(receipt.read_text().replace("sts-1.2.0", f"sts-{VERSION}"))
                component.unlink()
                with self.assertRaisesRegex(ValueError, "stdx installation manifest"):
                    STS.installation_record(VERSION, CJC, CJPM)
                receipt.unlink()
                with self.assertRaisesRegex(ValueError, "installation receipt"):
                    STS.installation_record(VERSION, CJC, CJPM)


class HostedWorkflowWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")

    def test_ci_pin_is_exact_and_independent_of_release_toolchain(self) -> None:
        nightly = SCRIPT.with_name("cangjie_ci_sdk.py")
        result = subprocess.run([sys.executable, str(nightly), "--print-pinned-version"],
                                text=True, capture_output=True, check=True)
        version = result.stdout.strip()
        self.assertRegex(version, r"^\d+\.\d+\.\d+-alpha\.\d{14}$")
        for invalid in ("latest", "nightly", VERSION, version + "0"):
            with self.subTest(invalid=invalid):
                outcome = subprocess.run([sys.executable, str(nightly), "--validate-version", invalid],
                                         text=True, capture_output=True)
                self.assertEqual(outcome.returncode, 2)
                self.assertEqual(outcome.stdout, "")
        self.assertEqual(STS.pinned_sts_version(), VERSION)

    def test_product_jobs_use_nightly_without_relaxing_cjdoc_qualification(self) -> None:
        blocks = re.split(r"(?m)(?=^  [a-zA-Z0-9_-]+:\s*$)", self.workflow)
        jobs = {block.splitlines()[0].strip().rstrip(":"): block for block in blocks}
        for name in ("tests", "pure-platforms", "api-docs", "api-doc-examples-pure", "coverage"):
            with self.subTest(job=name):
                self.assertIn("EXPECTED_NIGHTLY: ${{ needs.sts.outputs.nightly }}", jobs[name])
                self.assertIn('scripts/cangjie_ci_sdk.py --install "$RUNNER_TEMP/yjson-nightly"', jobs[name])
        for name in ("pure-platforms", "api-doc-examples-pure", "coverage"):
            self.assertNotIn("channel: sts", jobs[name])
        self.assertIn("os: [windows-2022, macos-15]", jobs["api-doc-examples-pure"])
        self.assertIn("if: matrix.gate == 'cjdoc-qualification'", jobs["tests"])
        self.assertIn("if: matrix.gate != 'cjdoc-qualification'", jobs["tests"])
        self.assertIn("channel: sts", jobs["api-docs"])
        self.assertIn("version: ${{ needs.sts.outputs.version }}", jobs["api-docs"])
        producer = jobs["api-docs"]
        stages = [producer.index(command) for command in (
            '> "$RUNNER_TEMP/yjson-doc-sts-sdk.json"',
            'scripts/ci_job.sh api-docs generate-only',
            'scripts/cangjie_ci_sdk.py --install "$RUNNER_TEMP/yjson-nightly"',
            'scripts/run_api_doc_examples.py target/api-docs',
            '--ci-nightly "$RUNNER_TEMP/yjson-doc-sts-sdk.json"',
            'uses: actions/upload-artifact@',
        )]
        self.assertEqual(stages, sorted(stages))


if __name__ == "__main__":
    unittest.main(verbosity=2)
