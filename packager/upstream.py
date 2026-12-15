"""Official release discovery and authenticated GitHub API reads."""
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / 'repository.json').read_text())
SOURCES = json.loads((ROOT / 'sources.json').read_text())
REPO = CONFIG['repository']
VERSION = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+')
SDK_URL = 'https://dl.google.com/android/repository/repository2-3.xml'
MAX_ATTEMPTS = 3


def key(version):
    if not VERSION.fullmatch(version):
        raise ValueError(f'Invalid stable version {version!r}')
    return tuple(map(int, version.split('.')))


def digest(path, algorithm='sha256'):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def download(url, path, expected=None, algorithm='sha256'):
    subprocess.run(['curl', '-fsSL', '--proto', '=https', '--retry', '4', '--connect-timeout', '30',
                    '--max-time', '1200', '-o', path, url], check=True)
    if expected is not None and digest(path, algorithm) != expected:
        raise ValueError(f'{algorithm} mismatch: {url}')
    return path


def api(path):
    headers = {'User-Agent': 'AIDE-Plus-CMake'}
    token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request('https://api.github.com/repos/' + path, headers=headers)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as response:
                return json.load(response)
        except (urllib.error.URLError, TimeoutError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def releases(repo):
    page = 1
    while True:
        items = api(f'{repo}/releases?per_page=100&page={page}')
        yield from (r for r in items if not r['draft'])
        if len(items) < 100:
            return
        page += 1


def sdk_versions(xml):
    versions = set()
    for package in ET.fromstring(xml).findall('.//{*}remotePackage'):
        match = re.fullmatch(r'cmake;([0-9]+\.[0-9]+\.[0-9]+)(?:\.[0-9]+)?', package.get('path', ''))
        if not match or package.find('{*}revision/{*}preview') is not None:
            continue
        # The first SDK release used the Android build ID in place of micro.
        v = match[1]
        versions.add('3.6.0' if v == '3.6.4111459' else v)
    if not versions:
        raise ValueError('No CMake packages in Google SDK repository')
    return versions


def select(upstream, published, config=CONFIG, *, sdk=(), failures=None, now=None):
    extras = set(config.get('initial', ())) | set(sdk)
    wanted, latest = set(), {}
    for release in upstream:
        v = release['tag_name'].removeprefix('v')
        if release.get('draft') or release['prerelease'] or not VERSION.fullmatch(v):
            continue
        major, minor, patch = key(v)
        if major >= 4 or v in extras:
            wanted.add(v)
        if major == 3 and minor >= 6 and (minor not in latest or patch > key(latest[minor])[2]):
            latest[minor] = v
    wanted.update(latest.values())
    wanted.difference_update(published, config['skip'])
    now = now or datetime.now(timezone.utc)
    for v, failure in (failures or {}).items():
        if (failure['attempts'] >= MAX_ATTEMPTS or
                now - datetime.fromisoformat(failure['lastFailure']) < timedelta(days=1)):
            wanted.discard(v)
    return sorted(wanted, key=key, reverse=True)[:config['limit']]


def plan(version, force, retry_failed=False):
    if force and not version:
        raise ValueError('force requires one explicit version')
    if version and retry_failed:
        raise ValueError('use either version or retry-failed')
    if version:
        key(version)
    published = {r['tag_name'] for r in releases(REPO)}
    if version:
        return [version] if force or version not in published else []
    with TemporaryDirectory() as directory:
        sdk = sdk_versions(download(SDK_URL, Path(directory)/'repository.xml').read_bytes())
    failures = json.loads((ROOT/'failed.json').read_bytes())
    if retry_failed:
        # An operator can expedite retries after a fix, but not clear manual holds.
        failures = {v: f for v, f in failures.items() if f['attempts'] >= MAX_ATTEMPTS}
    return select(releases('Kitware/CMake'), published, sdk=sdk, failures=failures)


def cmake_url(version):
    key(version)
    return f'https://github.com/Kitware/CMake/releases/download/v{version}/cmake-{version}.tar.gz'


def checksum(text, filename):
    matches = [m.group(1) for line in text.splitlines() if
               (m := re.fullmatch(r'([0-9a-fA-F]{64})\s+\*?' + re.escape(filename), line))]
    if len(matches) != 1:
        raise ValueError(f'Expected one official checksum for {filename}')
    return matches[0].lower()


def cmake_release(version, work):
    url = cmake_url(version)
    release = api(f'Kitware/CMake/releases/tags/v{version}')
    if release['draft'] or release['prerelease'] or release['tag_name'] != 'v' + version:
        raise ValueError('Expected a public Kitware stable release')
    name = url.rsplit('/', 1)[1]
    assets = {a['name']: a for a in release['assets']}
    hashes = f'cmake-{version}-SHA-256.txt'
    file = download(assets[hashes]['browser_download_url'], work / hashes)
    sha = checksum(file.read_text(), name)
    if assets[name]['browser_download_url'] != url or assets[name].get('digest') not in (None, 'sha256:'+sha):
        raise ValueError('Kitware and GitHub disagree')
    day = release['published_at'][:10]
    # Some pre-2018 release records were imported to GitHub years later.
    if key(version) < (3, 13, 0):
        tagged = api(f'Kitware/CMake/commits/v{version}')['commit']['author']['date']
        if datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() - \
                datetime.fromisoformat(tagged.replace('Z', '+00:00')).timestamp() > 365 * 86400:
            day = tagged[:10]
    return {'url': url, 'sha256': sha, 'date': day}


def ninja_commit():
    ref = api('ninja-build/ninja/git/ref/tags/' + SOURCES['ninja']['tag'])['object']
    if ref['type'] == 'tag':
        ref = api('ninja-build/ninja/git/tags/' + ref['sha'])['object']
    if ref['type'] != 'commit' or ref['sha'] != SOURCES['ninja']['commit']:
        raise ValueError('Pinned Ninja commit is not the official release tag')
    return ref['sha']
