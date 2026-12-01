#!/usr/bin/env python3
"""Rebuild the Pages artifact without changing the other documentation channel."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile

SNAPSHOT_STEP = 'Confirm combined snapshot still targets main HEAD'
DEPLOY_STEP = 'Deploy GitHub Pages'
DAILY_HOME = '''<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>yjson Daily API 文档</title></head>
<body>
<h1>yjson Daily API 文档</h1>
<p>此预览使用 Cangjie Nightly SDK 和 cjdoc。正式文档使用固定 STS 工具链。</p>
<ul>
<li><a href="html/">浏览 Daily API 文档</a></li>
<li><a href="daily-build.json">查看工具版本、源码和收集状态</a></li>
<li><a href="../">返回正式文档</a></li>
</ul>
</body>
</html>
'''


def github_api(endpoint: str, *, paginate: bool = False):
    options = ['--paginate', '--slurp'] if paginate else []
    return json.loads(subprocess.check_output(['gh', 'api', *options, endpoint], timeout=120))


def published_snapshot(repo: str, server: str, *, api=github_api) -> dict | None:
    """Use the successful environment deployment, never the newest build artifact."""
    base = f'repos/{repo}'
    pages = api(f'{base}/deployments?environment=github-pages&per_page=100', paginate=True)
    inactive = False
    for deployment in (item for page in pages for item in page):
        statuses = api(f"{base}/deployments/{deployment['id']}/statuses?per_page=1")
        if not statuses:
            continue
        status = statuses[0]
        if status['state'] == 'in_progress':
            raise ValueError('another Pages deployment is still in progress')
        if status['state'] == 'inactive':
            inactive = True
        if status['state'] != 'success':
            continue
        match = re.fullmatch(re.escape(f'{server}/{repo}/actions/runs/') + r'(\d+)/job/(\d+)',
                             status.get('log_url') or '', flags=re.IGNORECASE)
        if not match:
            raise ValueError('active Pages deployment does not identify a workflow job')
        run_id, job_id = match.groups()
        job = api(f'{base}/actions/jobs/{job_id}')
        steps = {step['name']: step['conclusion'] for step in job['steps']}
        if steps.get(DEPLOY_STEP) == 'skipped' and not status.get('environment_url'):
            continue  # An environment job can succeed without changing Pages.
        run = api(f'{base}/actions/runs/{run_id}')
        stable = (run['path'], run['event']) == ('.github/workflows/ci.yml', 'push')
        daily = run['path'] == '.github/workflows/daily-docs.yml' and run['event'] in ('schedule', 'workflow_dispatch')
        sha = deployment['sha']
        if (not (stable or daily) or deployment['ref'] not in ('main', 'refs/heads/main')
                or run['head_branch'] != 'main' or run['head_sha'] != sha or job['head_sha'] != sha
                or str(job['run_id']) != run_id or steps.get(DEPLOY_STEP) != 'success'
                or not status.get('environment_url') or not re.fullmatch(r'[0-9a-f]{40}', sha)):
            raise ValueError('active Pages deployment is not a recognized main documentation publication')
        if steps.get(SNAPSHOT_STEP) == 'success':
            return {'run': run_id, 'name': f"github-pages-{run_id}-{job['run_attempt']}", 'sha': sha}
        if stable and steps.get('Check deployment still targets main HEAD') == 'success' and SNAPSHOT_STEP not in steps:
            return None  # The previous workflow did not publish /daily or retain a combined snapshot.
        raise ValueError('active Pages deployment does not have a combined snapshot')
    if inactive:
        raise ValueError('Pages has deployment history but no active published snapshot')
    return None


def is_main_head(repo: str, revision: str) -> bool:
    head = github_api(f'repos/{repo}/git/ref/heads/main')['object']['sha']
    if head != revision:
        print(f'Skipping superseded Pages deployment: source={revision}, main={head}')
        return False
    return True


def set_outputs(**values: str) -> None:
    with Path(os.environ['GITHUB_OUTPUT']).open('a', encoding='utf-8') as stream:
        for name, value in values.items():
            stream.write(f'{name}={value}\n')


def resolve(channel: str) -> None:
    repo, revision = os.environ['GITHUB_REPOSITORY'], os.environ['GITHUB_SHA']
    if not is_main_head(repo, revision):
        set_outputs(deploy='false')
        return
    snapshot = published_snapshot(repo, os.environ['GITHUB_SERVER_URL'])
    if channel == 'daily' and (snapshot is None or snapshot['sha'] != revision):
        print('Skipping Daily Pages deployment until STS-qualified documentation for main HEAD is published')
        set_outputs(deploy='false')
    else:
        set_outputs(deploy='true', **(snapshot or {}))


def unpack_snapshot(archive: Path, destination: Path) -> None:
    destination.mkdir()
    with tarfile.open(archive, 'r:') as source:
        members = source.getmembers()
        seen = set()
        for member in members:
            relative = PurePosixPath(member.name)
            if (relative.is_absolute() or '..' in relative.parts or '\\' in member.name
                    or relative in seen or not (member.isfile() or member.isdir())
                    or (not relative.parts and not member.isdir())):
                raise ValueError(f'unsafe Pages snapshot member: {member.name!r}')
            seen.add(relative)
        source.extractall(destination, members=members, filter='data')


def require_stable(site: Path, revision: str) -> None:
    record = json.loads((site / 'api-docs.json').read_text(encoding='utf-8'))
    if (record.get('qualificationStatus') != 'qualified' or record.get('source', {}).get('revision') != revision
            or not (site / 'index.html').is_file()):
        raise ValueError('Pages root does not match the expected STS-qualified source')


def compose(channel: str, source: Path, destination: Path, revision: str,
            *, archive: Path | None = None, previous_sha: str = '') -> None:
    if destination.exists() or destination.is_symlink():
        raise ValueError('Pages output already exists')
    previous = destination.with_name(destination.name + '-previous')
    if archive is not None:
        unpack_snapshot(archive, previous)
        require_stable(previous, previous_sha)
    preview = previous / 'daily'
    if channel == 'stable':
        require_stable(source, revision)
        if (source / 'daily').exists() or (source / 'daily').is_symlink():
            raise ValueError('stable artifact occupies the reserved /daily path')
        if preview.exists():
            preview.rename(source / 'daily')
        source.rename(destination)
    else:
        if archive is None or previous_sha != revision:
            raise ValueError('Daily Pages publication requires a published STS root for the same main commit')
        record = json.loads((source / 'daily-build.json').read_text(encoding='utf-8'))
        if (record.get('channel') != 'nightly' or record.get('sourceRevision') != revision
                or not (source / 'html/index.html').is_file()):
            raise ValueError('daily artifact does not match the expected Nightly source')
        homepage = source / 'index.html'
        if homepage.is_symlink():
            raise ValueError('daily landing page cannot be a symlink')
        homepage.write_text(DAILY_HOME, encoding='utf-8')
        if preview.exists():
            shutil.rmtree(preview)
        source.rename(preview)
        previous.rename(destination)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('resolve').add_argument('channel', choices=('stable', 'daily'))
    merge = commands.add_parser('compose')
    merge.add_argument('channel', choices=('stable', 'daily'))
    merge.add_argument('source', type=Path)
    merge.add_argument('destination', type=Path)
    merge.add_argument('--previous', type=Path)
    merge.add_argument('--previous-sha', default='')
    args = parser.parse_args()
    try:
        if args.command == 'resolve':
            resolve(args.channel)
        else:
            compose(args.channel, args.source, args.destination, os.environ['GITHUB_SHA'],
                    archive=args.previous, previous_sha=args.previous_sha)
    except (ValueError, KeyError, OSError, tarfile.TarError, subprocess.SubprocessError) as error:
        print(f'Pages publication error: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
