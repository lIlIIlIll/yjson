#!/usr/bin/env python3
"""Regression tests for the hosted-CI STS resolver."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import pathlib
import re
import tempfile
import unittest
from unittest import mock


SCRIPT = pathlib.Path(__file__).with_name("validate_cangjie_sts.py")
WORKFLOW = SCRIPT.parents[1] / ".github" / "workflows" / "ci.yml"
SETUP_ACTION = WORKFLOW.parents[1] / "actions" / "setup-sts" / "action.yml"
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

    def test_product_jobs_install_the_exact_shared_sts_with_stdx(self) -> None:
        blocks = re.split(r"(?m)(?=^  [a-zA-Z0-9_-]+:\s*$)", self.workflow)
        jobs = {block.splitlines()[0].strip().rstrip(":"): block for block in blocks}
        self.assertIn("scripts/validate_cangjie_sts.py --print-pinned-version", jobs["sts"])
        self.assertIn('scripts/validate_cangjie_sts.py --validate-version "$REQUESTED_VERSION"', jobs["sts"])
        for name in ("tests", "pure-platforms", "api-docs", "api-doc-examples-pure", "coverage"):
            with self.subTest(job=name):
                self.assertRegex(jobs[name], r"(?m)^    needs: .*\bsts\b")
                self.assertIn("uses: ./.github/actions/setup-sts", jobs[name])
                self.assertIn("version: ${{ needs.sts.outputs.version }}", jobs[name])
        self.assertNotIn("yjson-nightly", self.workflow)
        self.assertLess(jobs["tests"].index("python-version: '3.12'"),
                        jobs["tests"].index("uses: ./.github/actions/setup-sts"))
        setup = SETUP_ACTION.read_text(encoding="utf-8")
        for required in ("channel: sts", "version: ${{ inputs.version }}",
                         "components: stdx", "--check-installed", "--record-installation"):
            self.assertIn(required, setup)

    def test_documentation_uses_the_same_sdk_before_and_after_generation(self) -> None:
        producer = self.workflow.split("\n  api-docs:\n")[1].split("\n  api-doc-examples-pure:\n")[0]
        stages = [producer.index(command) for command in (
            'uses: ./.github/actions/setup-sts',
            'scripts/ci_job.sh api-docs generate-only',
            'scripts/run_api_doc_examples.py target/api-docs',
            'scripts/check_api_documentation.py target/api-docs',
            'uses: actions/upload-artifact@',
        )]
        self.assertEqual(stages, sorted(stages))


if __name__ == "__main__":
    unittest.main(verbosity=2)
