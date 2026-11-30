#!/usr/bin/env python3
"""Install and verify the exact nightly toolchain used by product CI."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
RELEASES = 'https://gitcode.com/Cangjie/nightly_build/releases/download'
PLATFORMS = {
    ('linux', 'x86_64'): ('linux-x64', 'linux_x86_64_cjnative'),
    ('win32', 'amd64'): ('windows-x64', 'windows_x86_64_cjnative'),
    ('darwin', 'arm64'): ('mac-aarch64', 'darwin_aarch64_cjnative'),
}


def read_pin() -> dict:
    with (ROOT / 'release/cjdoc-tool.toml').open('rb') as stream:
        pin = tomllib.load(stream)['ci_sdk']
    if not re.fullmatch(r'\d+\.\d+\.\d+-alpha\.\d{14}', pin['version']):
        raise ValueError('CI must pin a timestamped nightly compiler')
    if not re.fullmatch(r'\d+\.\d+\.\d+-alpha\.\d+', pin['cjpm_version']):
        raise ValueError('CI must pin the actual nightly project manager version')
    for label, _ in PLATFORMS.values():
        for component in ('sdk', 'stdx'):
            if not re.fullmatch(r'[0-9a-f]{64}', pin[label][component]):
                raise ValueError(f'invalid {label} {component} archive digest')
    return pin


def target() -> tuple[str, str]:
    key = sys.platform, platform.machine().lower()
    if key not in PLATFORMS:
        raise ValueError(f'no nightly CI SDK is pinned for {key}')
    return PLATFORMS[key]


def digest(path: pathlib.Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def unpack(archive: pathlib.Path, output: pathlib.Path) -> None:
    if archive.suffix == '.zip':
        with zipfile.ZipFile(archive) as source:
            for entry in source.infolist():
                name = pathlib.PurePosixPath(entry.filename)
                if (name.is_absolute() or '..' in name.parts or '\\' in entry.filename
                        or ':' in entry.filename or entry.external_attr >> 28 == 0xA):
                    raise ValueError(f'unsafe archive entry: {entry.filename}')
            source.extractall(output)
    else:
        with tarfile.open(archive) as source:
            source.extractall(output, filter='data')


def setup(root: pathlib.Path) -> None:
    pin = read_pin()
    label, abi = target()
    version = pin['version']
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    sdk_extension = 'zip' if sys.platform == 'win32' else 'tar.gz'
    for component, name, destination in (
        ('sdk', f'cangjie-sdk-{label}-{version}.{sdk_extension}', root),
        ('stdx', f'cangjie-stdx-{label}-{version}.1.zip', root / 'stdx'),
    ):
        archive = root / name
        with urllib.request.urlopen(f'{RELEASES}/{version}/{name}', timeout=120) as response, archive.open('xb') as output:
            shutil.copyfileobj(response, output, length=1024 * 1024)
        if digest(archive) != pin[label][component]:
            raise ValueError(f'{name} archive SHA-256 mismatch')
        unpack(archive, destination)
        archive.unlink()

    home = root / 'cangjie'
    runtime = home / 'runtime/lib' / abi
    stdx = root / 'stdx' / abi
    dynamic = stdx / 'dynamic'
    static = stdx / 'static'
    extern = stdx / 'static-static-link-extern'
    for path in (home / 'bin', home / 'tools/bin', home / 'tools/lib', runtime, dynamic / 'stdx', static / 'stdx'):
        if not path.is_dir():
            raise ValueError(f'installed nightly SDK is missing {path.relative_to(root)}')
    commands = [home / 'bin', home / 'tools/bin']
    libraries = [runtime, home / 'tools/lib', dynamic / 'stdx']
    variable = 'DYLD_FALLBACK_LIBRARY_PATH' if sys.platform == 'darwin' else 'LD_LIBRARY_PATH'
    env = {
        'CANGJIE_HOME': home.as_posix(), 'CANGJIE_SDK_ROOT': home.as_posix(),
        'CANGJIE_STDX_PATH': (dynamic / 'stdx').as_posix(),
        'CANGJIE_STDX_PATH_DYNAMIC': dynamic.as_posix(),
        'CANGJIE_STDX_PATH_STATIC': static.as_posix(),
        'CANGJIE_STDX_PATH_STATIC_STATIC_LINK_EXTERN': extern.as_posix(),
        'YJSON_CI_SDK_ROOT': root.as_posix(),
    }
    if sys.platform == 'darwin':
        env['SDKROOT'] = subprocess.check_output(
            ['xcrun', '--sdk', 'macosx', '--show-sdk-path'], text=True, timeout=30,
        ).strip()
    if sys.platform == 'win32':
        commands.extend(libraries)
    else:
        # Do not inherit the producer toolchain's library path in the docs job.
        env[variable] = os.pathsep.join(p.as_posix() for p in libraries)
    path = os.pathsep.join([*(p.as_posix() for p in commands), os.environ['PATH']])
    receipt = describe_installation(root, {**os.environ, **env, 'PATH': path})
    serialized = json.dumps(receipt, sort_keys=True)
    (root / 'installation.json').write_text(serialized + '\n', encoding='utf-8')
    print(serialized)
    for variable, lines in ('GITHUB_ENV', [f'{key}={value}' for key, value in env.items()]), ('GITHUB_PATH', [p.as_posix() for p in commands]):
        with open(os.environ[variable], 'a', encoding='utf-8', newline='\n') as stream:
            stream.writelines(line + '\n' for line in lines)


def describe_installation(root: pathlib.Path, env: dict) -> dict:
    pin = read_pin()
    label, abi = target()
    home = root / 'cangjie'
    stdx = root / 'stdx' / abi / 'dynamic/stdx'
    if pathlib.Path(env['CANGJIE_STDX_PATH']).resolve() != stdx.resolve() or not stdx.is_dir() or not any(stdx.iterdir()):
        raise ValueError('product CI must use the pinned nightly stdx installation')
    outputs, binaries = {}, {}
    for cmd, relative, flag, expected in (
        ('cjc', 'bin', '-v', f"Cangjie Compiler: {pin['version']} (cjnative)"),
        ('cjpm', 'tools/bin', '--version', f"Cangjie Project Manager: {pin['cjpm_version']}"),
    ):
        suffix = '.exe' if sys.platform == 'win32' else ''
        path = home / relative / (cmd + suffix)
        on_path = shutil.which(cmd, path=env['PATH'])
        if on_path is None or pathlib.Path(on_path).resolve() != path.resolve():
            raise ValueError(f'{cmd} is not the pinned nightly executable on PATH')
        output = subprocess.check_output([str(path), flag], env=env, text=True, timeout=30).strip()
        if not output or output.splitlines()[0] != expected:
            raise ValueError(f'{cmd} does not match the pinned nightly version')
        outputs[cmd], binaries[cmd] = output, digest(path)
    return {'schemaVersion': 'yjson.cangjie-ci-installation/1', 'version': pin['version'],
            'cjcVersion': outputs['cjc'], 'cjpmVersion': outputs['cjpm'], 'sdkTuple': label,
            'sdkArchiveSha256': pin[label]['sdk'], 'stdxArchiveSha256': pin[label]['stdx'],
            'binarySha256': binaries,
            'stdxSha256': hashlib.sha256(json.dumps({
                path.relative_to(stdx).as_posix(): digest(path)
                for path in stdx.rglob('*') if path.is_file()
            }, sort_keys=True, separators=(',', ':')).encode()).hexdigest()}


def identity() -> dict:
    root = pathlib.Path(os.environ['YJSON_CI_SDK_ROOT'])
    expected = json.loads((root / 'installation.json').read_text(encoding='utf-8'))
    observed = describe_installation(root, os.environ)
    if observed != expected:
        raise ValueError('nightly installation differs from the checksum-verified SDK and stdx receipt')
    return observed


def run_root_tests(phase: str, serial_build: bool = False) -> int:
    command = ['cjpm', 'test', '--no-color']
    if phase == 'build':
        command += ['--no-run', '--verbose']
        if serial_build:
            command += ['--jobs', '1']
    elif phase == 'run':
        command += ['--skip-build']
    workaround = read_pin()['version'] == '1.3.0-alpha.20261129001031'
    if not (workaround or serial_build):
        return subprocess.run(command, check=False).returncode

    manifest = pathlib.Path('cjpm.toml')
    original = manifest.read_bytes()
    config = tomllib.loads(original.decode('utf-8'))
    if (config['package']['name'] != 'yjson' or config['package']['compile-option'] != '-O2'
            or 'test' in config.get('profile', {})):
        raise ValueError('nightly root test requires the default yjson -O2 test profile')

    options = ['-O2']
    if workaround:
        # This nightly binds imported Float codecs to the wrong test-local implementations.
        options.append('--fno-chir-devirtualization')
    if serial_build:
        # cjpm's --jobs limits its scheduler, not the test compiler's worker count.
        options.append('--jobs=1')
    flags = ' '.join(options)
    profile = f'\n[profile.test.build]\ncompile-option = "{flags}"\n'.encode()
    print(f'Nightly yjson test package: {flags}', flush=True)
    try:
        manifest.write_bytes(original + b'\n' + profile)
        return subprocess.run(command, check=False).returncode
    finally:
        manifest.write_bytes(original)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--print-pinned-version', action='store_true')
    action.add_argument('--validate-version')
    action.add_argument('--install', type=pathlib.Path)
    action.add_argument('--check-installed', action='store_true')
    action.add_argument('--test-root', nargs='?', const='all', choices=('all', 'build', 'run'))
    parser.add_argument('--serial-test-build', action='store_true')
    args = parser.parse_args()
    if args.serial_test_build and args.test_root != 'build':
        parser.error('--serial-test-build requires --test-root build')
    try:
        if args.install:
            setup(args.install.resolve())
        elif args.check_installed:
            print(json.dumps(identity(), sort_keys=True))
        elif args.test_root:
            return run_root_tests(args.test_root, args.serial_test_build)
        else:
            version = read_pin()['version']
            if args.validate_version is not None and args.validate_version != version:
                raise ValueError(f'CI nightly is pinned to {version}')
            print(version)
        return 0
    except (KeyError, ValueError, OSError, subprocess.SubprocessError, tarfile.TarError, zipfile.BadZipFile) as error:
        print(f'yjson: invalid product CI SDK: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
