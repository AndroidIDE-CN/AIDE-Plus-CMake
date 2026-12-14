"""Offline contract and reproducibility tests."""
import tempfile
import unittest
from pathlib import Path

from packager.archive import make_archive
from packager.build import api26_libuv, patch_cmake
from packager.elf import dependencies
from packager.index import check, filename, identify
from packager.package import toolchain
from packager.upstream import CONFIG, SOURCES, api, checksum, key, select


class PackagerTests(unittest.TestCase):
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

    def test_initial_versions_cover_the_requested_catalog(self):
        expected = {'4.5.1','4.1.2','4.1.1','4.1.0','4.0.3','4.0.2','3.31.6','3.31.5',
                    '3.31.4','3.31.1','3.31.0','3.30.5','3.30.4','3.30.3','3.29.3','3.25.1',
                    '3.22.1','3.18.1','3.10.2','3.6.0'}
        self.assertEqual(set(CONFIG['initial']), expected)
        self.assertEqual(len(expected), CONFIG['limit'])

    def test_select_includes_patches_skips_previews_and_obeys_cap(self):
        def rel(tag, date, preview=False):
            return {'tag_name':tag,'published_at':date,'prerelease':preview}
        releases = [rel('v4.5.2','2026-12-20T00:00:00Z'),rel('v4.5.1','2026-12-20T00:00:00Z'),
                    rel('v9.0.0-rc1','2026-12-21T00:00:00Z',True)]
        config = {'initial':[],'skip':{},'since':'2026-12-14T00:00:00Z','limit':5}
        self.assertEqual(select(releases, {'4.5.1'}, config), ['4.5.2'])

    def test_index_keeps_legacy_installer_fields_and_ninja_version(self):
        meta = dict(identify('4.1.2'),ninja='1.13.2',sha256='a'*64,size=123,expandedSize=500,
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
