#!/usr/bin/env python3
"""Build a nightly API preview without changing STS release qualification."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile

sys.dont_write_bytecode = True

from generate_api_docs import create_workspace, documentation_stack, run_generator, source_identity
from prepare_cjdoc import safe_extract, sha256_file
from release_graph import load_release_graph

NIGHTLY_MANIFEST = 'https://raw.githubusercontent.com/Zxilly/cangjie-version-manifest/master/nightly.json'
SDK_API = 'https://api.gitcode.com/api/v5/repos/Cangjie/nightly_build/releases/tags'
SDK_DOWNLOAD = 'https://gitcode.com/Cangjie/nightly_build/releases/download'
CJDOC_REPO = 'lIlIIlIll/cjdoc'
BUILD_RECORD = 'daily-build.json'


def curl(*args: str, timeout: int = 60) -> bytes:
    return subprocess.check_output(['curl', '--fail', '--silent', '--show-error', '--location',
                                    '--proto', '=https', '--proto-redir', '=https',
                                    '--max-time', str(timeout), *args])


def one_asset(assets: list[dict], name: str) -> dict:
    matches = [asset for asset in assets if asset['name'] == name]
    if len(matches) != 1:
        raise ValueError(f'expected one published asset named {name}, found {len(matches)}')
    return matches[0]


def asset_sha256(asset: dict) -> str:
    match = re.fullmatch(r'sha256:([0-9a-f]{64})', asset.get('digest') or '')
    if not match:
        raise ValueError(f"{asset['name']} has no published SHA-256")
    return match[1]


def verify_archive(path: Path, asset: dict) -> None:
    if sha256_file(path) != asset_sha256(asset):
        raise ValueError(f"archive checksum mismatch: {asset['name']}")


def sdk_asset(assets: list[dict], sdk: str, name: str, cjdoc_sha256: str) -> dict:
    asset = one_asset(assets, name)
    if (asset['browser_download_url'] != f'{SDK_DOWNLOAD}/{sdk}/{name}'
            or asset_sha256(asset) != cjdoc_sha256):
        raise ValueError(f'cjdoc and GitCode disagree on {name}')
    return asset


def select_cjdoc(releases: list[dict], sdk: str) -> tuple[str, str, dict]:
    tag_pattern = re.compile(rf'nightly-{re.escape(sdk)}-([0-9a-f]{{40}})')
    candidates = []
    for release in releases:
        tag = tag_pattern.fullmatch(release['tag_name'])
        if not tag or release['draft'] or not release['prerelease'] or not release['published_at']:
            continue
        pattern = re.compile(rf'cjdoc-[0-9]+\.[0-9]+\.[0-9]+-nightly\.sdk{re.escape(sdk)}\.g{tag[1]}-linux-x64\.tar\.gz')
        assets = [asset for asset in release['assets'] if pattern.fullmatch(asset['name'])]
        if assets:
            candidates.append((release, tag[1], assets))
    if not candidates:
        raise ValueError(f'no cjdoc Linux x64 nightly prerelease for latest SDK {sdk}')
    release, revision, assets = max(candidates, key=lambda candidate: (candidate[0]['published_at'], candidate[0]['id']))
    if len(assets) != 1:
        raise ValueError(f"ambiguous cjdoc Linux x64 assets for {release['tag_name']}")
    return release['tag_name'], revision, assets[0]


def prepare(work: Path) -> None:
    manifest = json.loads(curl(NIGHTLY_MANIFEST))
    sdk = manifest['latest']
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+-alpha\.[0-9]{14}', sdk) or sdk not in manifest['versions']:
        raise ValueError('upstream manifest does not identify an exact nightly SDK')
    pages = json.loads(subprocess.check_output([
        'gh', 'api', '--paginate', '--slurp', f'/repos/{CJDOC_REPO}/releases?per_page=100']))
    tag, revision, cjdoc_asset = select_cjdoc([release for page in pages for release in page], sdk)
    cjdoc_sha = asset_sha256(cjdoc_asset)
    sdk_release = json.loads(curl(f'{SDK_API}/{sdk}'))
    if sdk_release['tag_name'] != sdk or sdk_release.get('draft'):
        raise ValueError(f'GitCode did not return the published SDK release for {sdk}')

    work.mkdir(parents=True)
    archive = work / cjdoc_asset['name']
    subprocess.run(['gh', 'release', 'download', tag, '--repo', CJDOC_REPO,
                    '--pattern', cjdoc_asset['name'], '--output', str(archive)], check=True)
    verify_archive(archive, cjdoc_asset)
    root_name = cjdoc_asset['name'].removesuffix('-linux-x64.tar.gz')
    extracted = safe_extract(archive, work / 'cjdoc-package', root_name)
    package = json.loads((extracted / 'release-manifest.json').read_text(encoding='utf-8'))
    if (package['releaseTag'], package['sourceCommit'], package['platform'], package['version']) != (
            tag, revision, 'linux-x64', root_name.removeprefix('cjdoc-')):
        raise ValueError('cjdoc package identity does not match its release asset')
    runtime = package['runtime']
    stdx = runtime['stdxVersion']
    if runtime['sdkVersion'] != sdk or not re.fullmatch(re.escape(sdk) + r'\.[1-9][0-9]*', stdx):
        raise ValueError('cjdoc package does not declare the selected nightly SDK and matching stdx')

    for kind, name in (('sdk', f'cangjie-sdk-linux-x64-{sdk}.tar.gz'),
                       ('stdx', f'cangjie-stdx-linux-x64-{stdx}.zip')):
        asset = sdk_asset(sdk_release['assets'], sdk, name, runtime[f'{kind}ArchiveSha256'])
        archive = work / name
        curl('--output', str(archive), asset['browser_download_url'], timeout=900)
        verify_archive(archive, asset)
        if kind == 'sdk':
            with tarfile.open(archive, 'r:gz') as source:
                source.extractall(work / kind, filter='data')
        else:
            with zipfile.ZipFile(archive) as source:
                source.extractall(work / kind)
        archive.unlink()

    for name in ('cjdoc', 'chir-worker-main'):
        if not (extracted / name).is_file() or not os.access(extracted / name, os.X_OK):
            raise ValueError(f'cjdoc package is missing executable {name}')
    extracted.rename(work / 'cjdoc')
    record = {'channel': 'nightly', 'sdkVersion': sdk, 'sdkArchiveSha256': runtime['sdkArchiveSha256'],
              'stdxVersion': stdx, 'stdxArchiveSha256': runtime['stdxArchiveSha256'],
              'cjdocTag': tag, 'cjdocRevision': revision, 'cjdocArchiveSha256': cjdoc_sha,
              'cjdocVersionOutput': 'cjdoc ' + package['version'].split('-nightly.', 1)[0]}
    (work / BUILD_RECORD).write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(f'Nightly inputs: SDK {sdk}, stdx {stdx}, cjdoc {tag}', flush=True)


def validate_preview(site: Path, package_names: tuple[str, ...]) -> dict:
    document = json.loads((site / 'docs.json').read_text(encoding='utf-8'))
    declarations = document['declarations']
    documented = {item['packageName'] for item in declarations if item['visibility'] == 'public'}
    if (Counter(package['name'] for package in document['packages']) != Counter(package_names)
            or not set(package_names) <= documented
            or any(item['severity'] == 'error' for item in document['diagnostics'])):
        raise ValueError('nightly Doc IR must contain public declarations for every release package and no errors')
    for relative in ('html/index.html', 'markdown/index.md', 'coverage/quality.json'):
        if not (site / relative).is_file():
            raise ValueError(f'cjdoc nightly output is missing {relative}')
    return {'schema': document['schemaVersion'], 'status': document['status'],
            'apiCollectionState': document['apiCollectionState'], 'declarations': len(declarations)}


def generate(work: Path, output: Path) -> None:
    if output.exists() or output.is_symlink():
        raise ValueError('daily API documentation output already exists')
    record = json.loads((work / BUILD_RECORD).read_text(encoding='utf-8'))
    cjdoc = str(work / 'cjdoc/cjdoc')
    for name, command in (('cjcVersion', ['cjc', '-v']), ('cjpmVersion', ['cjpm', '--version']),
                          ('cjdocVersionOutput', [cjdoc, '--version'])):
        observed = subprocess.check_output(command, text=True).splitlines()[0].strip()
        expected = (f"Cangjie Compiler: {record['sdkVersion']} (cjnative)" if name == 'cjcVersion'
                    else record.get(name))
        if expected is not None and observed != expected:
            raise ValueError(f'{name}: expected {expected!r}, got {observed!r}')
        record[name] = observed
        print(observed, flush=True)

    graph = load_release_graph()
    before = source_identity()
    record['sourceRevision'] = before['revision']
    record['macroRevision'] = before['macroRevision']
    record['sourceSha256'] = before['sha256']
    workspace = work / 'workspace'
    create_workspace(workspace, revisions=before)
    documentation_stack()
    environment = {**os.environ, 'cjHeapSize': '2GB'}
    project = [cjdoc, 'check', '--project', str(workspace)]
    run_generator(project, environment, work / 'check.log')
    print('cjdoc check passed', flush=True)
    site = work / 'site'
    run_generator([cjdoc, 'generate', '--project', str(workspace), '--semantic', 'chir',
                   '--audience', 'external', '--include-path-dependencies', '--jobs', '1', '--no-cache',
                   '--format', 'html', '--format', 'markdown', '--format', 'json', '--format', 'coverage',
                   '--doc-version', graph.version, '--output', str(site)], environment, work / 'generate.log')
    record['docIr'] = validate_preview(site, graph.names)
    if source_identity() != before:
        raise ValueError('documentation inputs changed during nightly generation')
    (site / BUILD_RECORD).write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    shutil.move(site, output)
    print(f"Daily API documentation generated: {len(graph.names)} packages, "
          f"{record['docIr']['declarations']} declarations, "
          f"API collection {record['docIr']['apiCollectionState']}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    commands.add_parser('prepare').add_argument('work', type=Path)
    generation = commands.add_parser('generate')
    generation.add_argument('work', type=Path)
    generation.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        if args.mode == 'prepare':
            prepare(args.work.resolve())
        else:
            generate(args.work.resolve(), args.output.absolute())
    except (ValueError, OSError, KeyError, TypeError, IndexError, subprocess.SubprocessError,
            tarfile.TarError, zipfile.BadZipFile) as error:
        print(f'Daily API docs error: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
