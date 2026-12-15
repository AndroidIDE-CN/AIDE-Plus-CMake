"""Compile verified inputs into a fresh staging tree."""
from pathlib import Path
import json
import os
import re
import shutil
import tarfile
import tempfile

from .archive import make_archive
from .build import compile_project, patch_cmake, patch_ninja, run
from .elf import check_tree
from .index import entry, filename, validate
from .upstream import ROOT, SOURCES, cmake_release, digest, download, key, ninja_commit


def source(work, name, url, sha):
    path = download(url, work/(name+'.tar.gz'), sha)
    with tarfile.open(path, 'r:gz') as tar:
        if any(m.name.split('/')[0] != name for m in tar):
            raise ValueError(f'Wrong source root for {name}')
        tar.extractall(work, filter='data')
    return work/name


def toolchain(work, local):
    spec = SOURCES['ndk']
    if local:
        ndk = local.resolve()
    else:
        name = 'android-ndk-' + spec['release']
        url = f'https://dl.google.com/android/repository/{name}-linux.zip'
        archive = download(url, work/'ndk.zip', spec['sha1'], 'sha1')
        run('unzip', '-q', archive, '-d', work)
        ndk = work/name
    text = (ndk/'source.properties').read_text()
    if not re.search(r'^Pkg\.Revision\s*=\s*'+re.escape(spec['revision'])+r'\s*$', text, re.M):
        raise ValueError('Wrong NDK revision')
    return ndk


def openssl(work, ndk, jobs):
    spec = SOURCES['openssl']
    name = 'openssl-' + spec['version']
    url = f'https://github.com/openssl/openssl/releases/download/{name}/{name}.tar.gz'
    src = source(work, name, url, spec['sha256'])
    env = dict(os.environ, ANDROID_NDK_ROOT=str(ndk),
               PATH=f"{ndk}/toolchains/llvm/prebuilt/linux-x86_64/bin:{os.environ['PATH']}:{ndk}/prebuilt/linux-x86_64/bin")
    run('./Configure', 'android-arm64', '-D__ANDROID_API__=26', 'no-shared', 'no-tests', 'no-apps',
        'no-module', 'no-engine', 'no-dso', 'no-legacy', '--prefix=/usr', '--libdir=lib',
        '--openssldir=/system/etc/security', f'-ffile-prefix-map={src}=.', cwd=src, env=env)
    run('make', f'-j{jobs}', 'build_libs', cwd=src, env=env)
    run('make', 'install_dev', f'DESTDIR={work}/ssl', cwd=src, env=env)
    return work/'ssl/usr'


def notices(root, cmake, ninja, ndk, tls, upstream):
    licenses = root/'licenses'
    licenses.mkdir()
    for path in [ndk/'NOTICE', ndk/'NOTICE.toolchain', ROOT/'LICENSE']:
        shutil.copyfile(path, licenses/path.name)
    shutil.copyfile(ninja/'COPYING', licenses/'Ninja-COPYING')
    for path in [*cmake.glob('LICENSE*'), *cmake.glob('Copyright*'), *(cmake/'Utilities').rglob('*')]:
        if path.is_file() and path.name.lower().split('.')[0] in ('license','copying','copyright','notice'):
            dest = licenses/'CMake'/path.relative_to(cmake)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
    spec = SOURCES['ninja']
    text = (f"CMake {upstream['url']} SHA-256 {upstream['sha256']}\n"
            f"Ninja {spec['version']} https://github.com/ninja-build/ninja/tree/{spec['commit']}\n"
            'Android NDK r27d libc++ and compiler runtime: https://developer.android.com/ndk/downloads/revision_history\n'
            'Android host changes (libuv, platform detection, Ninja process launch, API 26 compatibility):\n'
            'https://github.com/AndroidIDE-CN/AIDE-Plus-CMake/tree/main/packager\n'
            'See licenses/ and doc/ for license texts and notices.\n')
    if tls:
        name = 'openssl-' + SOURCES['openssl']['version']
        shutil.copyfile(cmake.parent/name/'LICENSE.txt', licenses/'OpenSSL-LICENSE.txt')
        text += f'OpenSSL https://github.com/openssl/openssl/releases/tag/{name}\n'
    else:
        text += 'Built without built-in HTTPS download support (legacy bundled curl).\n'
    (root/'NOTICE-ANDROID.txt').write_text(text)


def build(v, output, ndk_path=None, jobs=4):
    key(v)
    output.mkdir(parents=True, exist_ok=True)
    os.environ.update(SOURCE_DATE_EPOCH='0', LC_ALL='C', TZ='UTC')
    with tempfile.TemporaryDirectory(prefix='aide-cmake-') as tmp:
        work = Path(tmp)
        upstream = cmake_release(v, work)
        cmake = source(work, 'cmake-'+v, upstream['url'], upstream['sha256'])
        spec = SOURCES['ninja']
        commit = ninja_commit()
        # Only GitHub API reads need credentials, never the source build systems.
        os.environ.pop('GH_TOKEN', None)
        os.environ.pop('GITHUB_TOKEN', None)
        url = 'https://codeload.github.com/ninja-build/ninja/tar.gz/' + spec['commit']
        ninja = source(work, 'ninja-'+commit, url, spec['sha256'])
        ndk = toolchain(work, ndk_path)
        patch_cmake(cmake)
        patch_ninja(ninja)
        root = work/'stage'/('cmake-'+v)
        compile_project(ninja, work/'bn', root, ndk, None, jobs)
        # These legacy bundled curl/libarchive sources require pre-1.1 OpenSSL.
        tls = openssl(work, ndk, jobs) if key(v) >= (3, 18, 0) else None
        compile_project(cmake, work/'bc', root, ndk, tls, jobs)
        notices(root, cmake, ninja, ndk, tls, upstream)
        check_tree(root, ndk)
        archive = output/filename(v)
        expanded = make_archive(root, archive)
        again = work/'again.tar.xz'
        make_archive(root, again)
        if digest(archive) != digest(again):
            raise ValueError('Archive is not reproducible')
        p = entry(v, upstream, archive, expanded)
        validate(p)
        (output/'package.json').write_text(json.dumps(p, indent=2)+'\n')
        print(json.dumps(p))
