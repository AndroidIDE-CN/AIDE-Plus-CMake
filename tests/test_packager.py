"""Offline contract and reproducibility tests."""
import tempfile
import unittest
from pathlib import Path

from packager.archive import make_archive
from packager.build import api26_libuv, patch_cmake
from packager.elf import dependencies
from packager.index import check, filename, identify
from packager.package import toolchain
from packager.upstream import SOURCES, api, checksum, key, sdk_versions, select


class PackagerTests(unittest.TestCase):
    def test_libuv_apple_only_spawn_needs_no_patch(self):
        text = '''#if defined(UV_USE_APPLE_POSIX_SPAWN)
static uv_once_t posix_spawn_init_once = UV_ONCE_INIT;
static uv__posix_spawn_fncs_t posix_spawn_fncs;
static void uv__spawn_init_posix_spawn(void) {}
#endif
static int uv__spawn_and_init_child_fork(void) { return fork(); }'''
        self.assertEqual(api26_libuv(text), text)

    def test_libuv_keeps_fork_and_error_pipe(self):
        text = '''static uv_once_t posix_spawn_init_once = UV_ONCE_INIT;
static struct state { int flags; } posix_spawn_fncs;
static void child(void) { execvp(file, args); }
static void uv__spawn_init_posix_spawn(void) {}
static int uv__spawn_and_init_child_fork(void) { return fork(); }
static int spawn(void) {
  uv_once(&posix_spawn_init_once, uv__spawn_init_posix_spawn);
  if (posix_spawn()) return err;
  /* This pipe is used by the parent */
  return uv__spawn_and_init_child_fork();
}'''
        patched = api26_libuv(text)
        self.assertNotIn('posix_spawn', patched)
        self.assertIn('execvp(file, args)', patched)
        self.assertIn('return fork()', patched)
        self.assertIn('This pipe is used by the parent', patched)
        self.assertEqual(patched, api26_libuv(patched))

    def test_android_shell_and_api26_libarchive(self):
        with tempfile.TemporaryDirectory() as temp:
            src = Path(temp)
            (src/'Modules').mkdir()
            (src/'Source/Modules').mkdir(parents=True)
            host = src/'Modules/CMakeDetermineSystem.cmake'
            host.write_text('exec_program(uname ARGS -s OUTPUT_VARIABLE CMAKE_HOST_SYSTEM_NAME)')
            command = src/'Source/cmExecProgramCommand.cxx'
            command.write_text('const char* cmd[] = { "/bin/sh", "-c", command, 0 };')
            utilities = src/'Source/Modules/CMakeBuildUtilities.cmake'
            utilities.write_text('set(ENABLE_ICONV ON)\nset(ENABLE_BZip2 ON)\n')
            patch_cmake(src)
            patch_cmake(src)
            self.assertIn('"/system/bin/sh", "-c"', command.read_text())
            self.assertEqual(utilities.read_text(), 'set(ENABLE_ICONV OFF)\nset(ENABLE_BZip2 ON)\n')
            self.assertIn('exec_program(uname', host.read_text())

    def test_cmake_versions_are_official(self):
        self.assertEqual(key('4.1.2'), (4, 1, 2))
        for value in ('v4.1.2', '4.1', '4.1.2-1', '../4.1.2'):
            with self.subTest(value=value), self.assertRaises(ValueError): key(value)

    def test_sdk_packages(self):
        xml = '''<repo xmlns="urn:google">
        <remotePackage path="cmake;3.6.4111459"/><remotePackage path="cmake;3.10.2.4988404"/>
        <remotePackage path="cmake;3.31.1"/><remotePackage path="ndk;27.0.0"/>
        <remotePackage path="cmake;4.0.0-rc1"/>
        <remotePackage path="cmake;5.0.0"><revision><preview>1</preview></revision></remotePackage>
        </repo>'''
        self.assertEqual(sdk_versions(xml), {'3.6.0', '3.10.2', '3.31.1'})
        with self.assertRaises(ValueError):
            sdk_versions('<repo/>')

    def test_select_numeric_latest_and_all_stable_from_four(self):
        releases = [dict(tag_name='v'+v, prerelease=False) for v in
                    ('3.5.2','3.6.0','3.6.3','3.31.1','3.31.2','3.31.10','3.31.9','4.0.0',
                     '4.0.1','4.1.3','5.0.0','5.0.1','5.0.2-rc1')]
        releases.extend([dict(tag_name='v5.1.0', prerelease=True),
                         dict(tag_name='v5.1.1', prerelease=False, draft=True)])
        config = dict(initial=['3.31.1'], skip={'4.1.3': 'held'}, limit=20)
        expected = ['5.0.1','5.0.0','4.0.1','4.0.0','3.31.10','3.31.1','3.6.3','3.6.0']
        self.assertEqual(select(releases, {'3.31.9'}, config, sdk={'3.6.0'}), expected)
        self.assertEqual(select(releases, {'5.0.1'}, dict(config, limit=2)), ['5.0.0','4.0.1'])
        self.assertEqual(select(releases, expected, config), [])

    def test_index_keeps_legacy_installer_fields_and_ninja_version(self):
        meta = dict(identify('4.1.2'),ninja='1.13.2',companions=[],sha256='a'*64,size=123,expandedSize=500,
                    prerelease=False,source='official source',upstream={'url':'https://github.com/Kitware/CMake/releases/download/v4.1.2/cmake-4.1.2.tar.gz','sha256':'b'*64,'date':'2025-09-30'},
                    build={'packager':'c'*40,'date':'2026-12-14'})
        meta.update(url='https://github.com/AndroidIDE-CN/AIDE-Plus-CMake/releases/download/4.1.2/cmake-4.1.2-aarch64-linux-android.tar.xz')
        check({'format':1,'repository':'AndroidIDE-CN/AIDE-Plus-CMake','packages':[meta]})
        self.assertEqual(filename('4.1.2'),'cmake-4.1.2-aarch64-linux-android.tar.xz')
        self.assertEqual(meta['archiveRoot'],'cmake-4.1.2')
        self.assertEqual(meta['minApi'],26)

    def test_checksum_requires_exact_unique_basename(self):
        self.assertEqual(checksum('a'*64+'  cmake-4.1.2.tar.gz\n','cmake-4.1.2.tar.gz'),'a'*64)
        with self.assertRaises(ValueError): checksum('a'*64+' other.tar.gz\n','cmake-4.1.2.tar.gz')
        with self.assertRaises(ValueError): checksum(('a'*64+' cmake.tar.gz\n')*2,'cmake.tar.gz')

    def test_github_api_uses_available_token(self):
        import io
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {'GH_TOKEN':'fixture-token'}), \
             patch('packager.upstream.urllib.request.urlopen', return_value=io.BytesIO(b'{}')) as urlopen:
            self.assertEqual(api('Kitware/CMake/releases/tags/v4.1.2'), {})
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header('Authorization'), 'Bearer fixture-token')

    def test_elf_policy_rejects_static_wrong_interpreter_and_glibc(self):
        good = 'ELF64 AArch64 Type: DYN DYNAMIC [Requesting program interpreter: /system/bin/linker64] (FLAGS_1) PIE (NEEDED) [libc.so]'
        self.assertEqual(dependencies(good),{'libc.so'})
        for text in (good.replace('DYN','EXEC'),good.replace('linker64','ld-linux.so'),good.replace('[libc.so]','[libc.so.6]'),good+' RUNPATH'):
            with self.subTest(text=text), self.assertRaises(ValueError): dependencies(text)

    def test_reproducible_archive_metadata_and_layout(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp); root=base/'cmake-4.1.2'; (root/'bin').mkdir(parents=True)
            binary=root/'bin/cmake'; binary.write_bytes(b'fake'); binary.chmod(0o755)
            (root/'data').write_text('x')
            a,b=base/'a.tar.xz',base/'b.tar.xz'
            make_archive(root,a); make_archive(root,b)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            import tarfile
            with tarfile.open(a) as tar:
                members=tar.getmembers()
                self.assertEqual(tar.getnames(),['cmake-4.1.2','cmake-4.1.2/bin','cmake-4.1.2/bin/cmake','cmake-4.1.2/data'])
                self.assertTrue(all(m.uid==0 and m.gid==0 and m.mtime==0 for m in members))
                self.assertEqual(members[2].mode,0o755)
                self.assertEqual(members[3].mode,0o644)

    def test_ndk_source_revision_is_checked(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp); (d/'source.properties').write_text('Pkg.Revision = 27.3.13750724\n')
            from unittest.mock import patch
            with patch.dict(SOURCES, {'ndk':{'release':'r27d','revision':'27.3.13750724','sha1':'0'*40}}):
                self.assertEqual(toolchain(d,d),d)
            (d/'source.properties').write_text('Pkg.Revision = 27.3.13750725\n')
            with patch.dict(SOURCES, {'ndk':{'release':'r27d','revision':'27.3.13750724','sha1':'0'*40}}):
                with self.assertRaises(ValueError): toolchain(d,d)


if __name__ == '__main__': unittest.main()
