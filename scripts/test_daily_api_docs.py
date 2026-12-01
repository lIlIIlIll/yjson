#!/usr/bin/env python3
"""Keep nightly inputs on one exact SDK, with no fallback or ambiguous assets."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True

from daily_api_docs import SDK_DOWNLOAD, sdk_asset, select_cjdoc, verify_archive

SDK = '1.3.0-alpha.20261130001031'
OLD_SDK = '1.3.0-alpha.20261129001031'
DIGEST = hashlib.sha256(b'archive').hexdigest()


def release(sequence: int, sdk: str = SDK) -> dict:
    commit = f'{sequence:040x}'
    return {'id': sequence, 'tag_name': f'nightly-{sdk}-{commit}',
            'draft': False, 'prerelease': True, 'published_at': f'2026-11-30T0{sequence}:00:00Z',
            'assets': [{'name': f'cjdoc-0.7.9-nightly.sdk{sdk}.g{commit}-linux-x64.tar.gz',
                        'digest': f'sha256:{DIGEST}'}]}


class NightlyToolTests(unittest.TestCase):
    def test_selects_newest_published_linux_release_for_exact_sdk(self):
        earlier, latest = release(1), release(2)
        draft = {**release(3), 'draft': True}
        prior_sdk = release(4, OLD_SDK)
        tag, revision, asset = select_cjdoc([draft, earlier, prior_sdk, latest], SDK)
        self.assertEqual((tag, revision, asset), (latest['tag_name'], f'{2:040x}', latest['assets'][0]))

    def test_rejects_no_linux_asset_for_requested_sdk(self):
        current = release(2)
        current['assets'] = [{'name': current['assets'][0]['name'].replace('linux-x64', 'macos-arm64')}]
        with self.assertRaisesRegex(ValueError, 'no cjdoc Linux x64 nightly prerelease'):
            select_cjdoc([release(1, OLD_SDK), current], SDK)

    def test_rejects_ambiguous_assets_in_newest_matching_release(self):
        current = release(2)
        current['assets'] *= 2
        with self.assertRaisesRegex(ValueError, 'ambiguous cjdoc Linux x64 assets'):
            select_cjdoc([release(1), current], SDK)

    def test_checks_sdk_and_stdx_asset_identity(self):
        for name in (f'cangjie-sdk-linux-x64-{SDK}.tar.gz', f'cangjie-stdx-linux-x64-{SDK}.1.zip'):
            with self.subTest(name=name):
                url = f'{SDK_DOWNLOAD}/{SDK}/{name}'
                asset = {'name': name, 'browser_download_url': url, 'digest': f'sha256:{DIGEST}'}
                self.assertEqual(sdk_asset([asset], SDK, name, DIGEST), asset)
                with self.assertRaisesRegex(ValueError, 'disagree'):
                    sdk_asset([asset], SDK, name, '0' * 64)
                with self.assertRaisesRegex(ValueError, 'disagree'):
                    sdk_asset([{**asset, 'browser_download_url': url.replace(SDK, OLD_SDK, 1)}], SDK, name, DIGEST)
                with self.assertRaisesRegex(ValueError, 'has no published SHA-256'):
                    sdk_asset([{**asset, 'digest': ''}], SDK, name, DIGEST)
                for assets in ([], [asset, asset]):
                    with self.assertRaisesRegex(ValueError, 'expected one published asset'):
                        sdk_asset(assets, SDK, name, DIGEST)

    def test_rejects_corrupted_archive(self):
        asset = release(1)['assets'][0]
        with tempfile.TemporaryDirectory() as temporary:
            archive = Path(temporary) / asset['name']
            archive.write_bytes(b'archive')
            verify_archive(archive, asset)
            archive.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'archive checksum mismatch'):
                verify_archive(archive, asset)


if __name__ == '__main__':
    unittest.main()
