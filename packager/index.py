"""Release metadata is part of the release body, checked against GitHub's asset records."""
from datetime import date, datetime, timezone
import json
import re
import subprocess
from pathlib import Path
from .upstream import REPO, SOURCES, cmake_url, digest, key, releases


def filename(v):
    key(v)
    return f'cmake-{v}-aarch64-linux-android.tar.xz'


def identify(v):
    return dict(id='cmake-'+v, kind='cmake', version=v, label='CMake '+v,
                url=f'https://github.com/{REPO}/releases/download/{v}/{filename(v)}',
                archiveRoot='cmake-'+v, minApi=26, prerelease=False)


def entry(v, upstream, archive, expanded):
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    ninja = SOURCES['ninja']['version']
    return dict(**identify(v), sha256=digest(archive), size=archive.stat().st_size, expandedSize=expanded,
                ninja=ninja, companions=[], source=f"Kitware CMake {v} ({upstream['date']}) + Ninja {ninja}, Android NDK r27d",
                upstream=upstream, build=dict(packager=commit, date=datetime.now(timezone.utc).date().isoformat()))


def validate(p):
    v = p['version']
    key(p['ninja'])
    if (any(type(p.get(k)) != type(value) or p[k] != value for k, value in identify(v).items())
            or not re.fullmatch('[a-f0-9]{40}', p['build']['packager'])
            or not all(re.fullmatch('[a-f0-9]{64}', m['sha256']) for m in [p, p['upstream']])
            or p['upstream']['url'] != cmake_url(v) or not p['source'].strip()
            or {'directoryName', 'nestedZip', 'repairTextLinks', 'ollvm'}.intersection(p)
            or p['companions'] != []
            or type(p['size']) is not int or not 0 < p['size'] <= 16 * 2**30
            or type(p['expandedSize']) is not int or not 0 < p['expandedSize'] <= 16 * 2**30):
        raise ValueError(f'Invalid package {v}')
    for item in (p['build'], p['upstream']):
        if date.fromisoformat(item['date']).isoformat() != item['date']:
            raise ValueError('Expected YYYY-MM-DD')


def notes(p):
    build = p['build']
    return (f"CMake {p['version']} + Ninja {p['ninja']} · Android arm64 API 26+\n\n"
            f"Packager `{build['packager']}` · {build['date']} UTC\n\n"
            f"SHA-256 `{p['sha256']}`\n\n```json\n{json.dumps(p, indent=2)}\n```\n")


def from_release(r):
    v = r['tag_name']
    asset, = [a for a in r['assets'] if a['name'] == filename(v)]
    block, = re.findall(r'```json\n(.*?)\n```', r['body'].replace('\r',''), re.S)
    p = json.loads(block)
    # Packages published before the explicit companions field had no companions.
    p.setdefault('companions', [])
    validate(p)
    if (v != p['version'] or r['prerelease'] != p['prerelease'] or asset['size'] != p['size']
            or asset['digest'] != 'sha256:' + p['sha256'] or asset['browser_download_url'] != p['url']):
        raise ValueError(f'Release metadata does not match asset for {v}')
    return p


def check(index):
    packages = index['packages']
    if (type(index['format']) is not int or index['format'] != 1 or
            index['repository'] != REPO or not isinstance(packages, list)):
        raise ValueError('Unexpected index format')
    for p in packages:
        validate(p)
    for field in ('id', 'url'):
        if len({p[field] for p in packages}) != len(packages):
            raise ValueError(f'Duplicate package {field}')
    versions = [key(p['version']) for p in packages]
    if versions != sorted(set(versions), reverse=True):
        raise ValueError('Expected unique packages, newest first')


def make_index(out=Path('index.json')):
    packages = sorted((from_release(r) for r in releases(REPO)), key=lambda p: key(p['version']), reverse=True)
    index = dict(format=1, repository=REPO, packages=packages)
    check(index)
    if out.exists():
        previous = json.loads(out.read_bytes())['packages']
        removed = {p['id'] for p in previous} - {p['id'] for p in packages}
        if removed:
            raise ValueError(f'Missing previously indexed releases: {sorted(removed)}')
    out.write_text(json.dumps(index, indent=2) + '\n')


def verify_output(folder, v):
    p = json.loads((folder/'package.json').read_text())
    validate(p)
    file = folder / filename(v)
    if p['version'] != v or p['size'] != file.stat().st_size or p['sha256'] != digest(file):
        raise ValueError('Archive does not match metadata')
    return p
