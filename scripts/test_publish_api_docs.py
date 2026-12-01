#!/usr/bin/env python3
"""Exercise Pages channel replacement and exact deployment discovery offline."""
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

sys.dont_write_bytecode = True

from publish_api_docs import compose, published_snapshot

SHA = 'a' * 40
NEXT = 'b' * 40
REPO = 'example/yjson'
SERVER = 'https://github.com'


def write_stable(root, sha, content):
    (root / 'downloads').mkdir(parents=True)
    (root / 'index.html').write_text(content, encoding='utf-8')
    (root / 'downloads/offline.zip').write_bytes(b'\0archive')
    (root / 'api-docs.json').write_text(json.dumps({
        'qualificationStatus': 'qualified', 'source': {'revision': sha},
    }), encoding='utf-8')


def write_daily(root, sha, content):
    (root / 'html/packages/yjson').mkdir(parents=True)
    (root / 'index.html').write_text('generator landing page', encoding='utf-8')
    (root / 'html/index.html').write_text('<a href="packages/yjson/">yjson</a>', encoding='utf-8')
    (root / 'html/packages/yjson/index.html').write_text(content, encoding='utf-8')
    (root / 'daily-build.json').write_text(json.dumps({
        'channel': 'nightly', 'sourceRevision': sha,
    }), encoding='utf-8')


def files(directory, *, exclude_daily=False):
    return {path.relative_to(directory).as_posix(): path.read_bytes()
            for path in directory.rglob('*') if path.is_file()
            and not (exclude_daily and path.relative_to(directory).parts[0] == 'daily')}


def snapshot(root, target):
    with tarfile.open(target, 'w') as archive:
        archive.add(root, arcname='.')
    return target


class ComposeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_bootstraps_stable_without_a_previous_snapshot(self):
        fresh, result = self.root / 'fresh', self.root / 'result'
        write_stable(fresh, SHA, 'stable')
        before = files(fresh)
        compose('stable', fresh, result, SHA)
        self.assertEqual(files(result), before)

    def test_daily_replaces_only_daily_and_stable_preserves_it(self):
        previous, fresh, initial = (self.root / name for name in ('previous', 'fresh', 'initial'))
        write_stable(previous, SHA, 'stable')
        write_daily(previous / 'daily', SHA, 'old nightly')
        (previous / 'daily/obsolete.html').write_text('obsolete', encoding='utf-8')
        write_daily(fresh, SHA, 'new nightly')
        compose('daily', fresh, initial, SHA,
                archive=snapshot(previous, self.root / 'before.tar'), previous_sha=SHA)
        self.assertEqual(files(previous, exclude_daily=True), files(initial, exclude_daily=True))
        self.assertFalse((initial / 'daily/obsolete.html').exists())
        self.assertEqual((initial / 'daily/html/packages/yjson/index.html').read_text(), 'new nightly')
        self.assertIn('href="html/"', (initial / 'daily/index.html').read_text())

        release, final = self.root / 'release', self.root / 'final'
        write_stable(release, NEXT, 'new stable')
        expected_root = files(release)
        compose('stable', release, final, NEXT,
                archive=snapshot(initial, self.root / 'initial.tar'), previous_sha=SHA)
        self.assertEqual(files(final, exclude_daily=True), expected_root)
        self.assertEqual(files(initial / 'daily'), files(final / 'daily'))

    def test_daily_refuses_an_unqualified_or_different_stable_root(self):
        previous, fresh, result = (self.root / name for name in ('previous', 'fresh', 'result'))
        write_stable(previous, SHA, 'stable')
        write_daily(fresh, NEXT, 'nightly')
        archive = snapshot(previous, self.root / 'before.tar')
        with self.assertRaisesRegex(ValueError, 'requires a published STS root'):
            compose('daily', fresh, result, NEXT, archive=archive, previous_sha=SHA)
        self.assertFalse(result.exists())
        self.assertTrue(fresh.exists())

    def test_never_overwrites_a_reserved_stable_path(self):
        fresh, result = self.root / 'fresh', self.root / 'result'
        write_stable(fresh, SHA, 'stable')
        (fresh / 'daily').mkdir()
        with self.assertRaisesRegex(ValueError, 'reserved /daily path'):
            compose('stable', fresh, result, SHA)
        self.assertFalse(result.exists())

    def test_does_not_expand_snapshot_paths_outside_destination(self):
        fresh, result, archive = (self.root / name for name in ('fresh', 'result', 'invalid.tar'))
        write_daily(fresh, SHA, 'nightly')
        with tarfile.open(archive, 'w') as tar:
            member = tarfile.TarInfo('../outside')
            member.size = 4
            tar.addfile(member, io.BytesIO(b'fail'))
        with self.assertRaisesRegex(ValueError, 'unsafe Pages snapshot'):
            compose('daily', fresh, result, SHA, archive=archive, previous_sha=SHA)
        self.assertFalse((self.root / 'outside').exists())
        self.assertFalse(result.exists())


class SnapshotTests(unittest.TestCase):
    def test_uses_deployed_job_attempt_not_a_newer_failed_or_skipped_run(self):
        base = f'repos/{REPO}'
        successful = {'state': 'success', 'environment_url': 'https://example.test/yjson/',
                      'log_url': f'{SERVER}/{REPO}/actions/runs/20/job/30'}
        skipped = {**successful, 'environment_url': '', 'log_url': f'{SERVER}/{REPO}/actions/runs/25/job/35'}
        responses = {
            f'{base}/deployments?environment=github-pages&per_page=100': [[
                {'id': 4, 'ref': 'main', 'sha': NEXT}, {'id': 3, 'ref': 'main', 'sha': NEXT},
                {'id': 2, 'ref': 'main', 'sha': SHA},
            ]],
            f'{base}/deployments/4/statuses?per_page=1': [{'state': 'failure'}],
            f'{base}/deployments/3/statuses?per_page=1': [skipped],
            f'{base}/deployments/2/statuses?per_page=1': [successful],
            f'{base}/actions/jobs/35': {'steps': [{'name': 'Deploy GitHub Pages', 'conclusion': 'skipped'}]},
            f'{base}/actions/jobs/30': {'run_id': 20, 'run_attempt': 1, 'head_sha': SHA, 'steps': [
                {'name': 'Confirm combined snapshot still targets main HEAD', 'conclusion': 'success'},
                {'name': 'Deploy GitHub Pages', 'conclusion': 'success'},
            ]},
            f'{base}/actions/runs/20': {'path': '.github/workflows/daily-docs.yml', 'event': 'schedule',
                                       'head_branch': 'main', 'head_sha': SHA, 'run_attempt': 2},
        }
        def api(path, **kwargs):
            return responses[path]
        self.assertEqual(published_snapshot(REPO, SERVER, api=api),
                         {'run': '20', 'name': 'github-pages-20-1', 'sha': SHA})
        responses[f'{base}/actions/runs/20']['path'] = '.github/workflows/unknown.yml'
        with self.assertRaisesRegex(ValueError, 'not a recognized main documentation publication'):
            published_snapshot(REPO, SERVER, api=api)
        responses[f'{base}/deployments/4/statuses?per_page=1'] = [{'state': 'in_progress'}]
        with self.assertRaisesRegex(ValueError, 'another Pages deployment is still in progress'):
            published_snapshot(REPO, SERVER, api=api)


if __name__ == '__main__':
    unittest.main()
