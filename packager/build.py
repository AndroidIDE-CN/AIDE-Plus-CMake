"""Android host adaptations and cross build. Only operates on extracted copies."""
import os
from pathlib import Path
import subprocess


def run(*args, cwd=None, env=None):
    print('+', *args, flush=True)
    subprocess.run(args, check=True, cwd=cwd, env=env)


def patch_ninja(src):
    # API 26 has no posix_spawn. Retain Ninja's pipe setup, signal mask, process
    # group and console semantics. Only async-signal-safe calls after fork.
    path = src / 'src/subprocess-posix.cc'
    code = path.read_text().replace('#include <spawn.h>', '#include <unistd.h>')
    start = code.index('  posix_spawn_file_actions_t action;')
    end = code.index('  if (!use_console_)\n    close(subproc_stdout_fd);', start)
    path.write_text(code[:start] + '''  const char* cmd = command.c_str();
  pid_ = fork();
  if (pid_ < 0) Fatal("fork: %s", strerror(errno));
  if (pid_ == 0) {
    if (!use_console_) {
      if (setpgid(0, 0) < 0) _exit(126);
      close(fd_);
      int input = open("/dev/null", O_RDONLY);
      if (input < 0 || dup2(input, 0) < 0 || dup2(subproc_stdout_fd, 1) < 0 ||
          dup2(subproc_stdout_fd, 2) < 0) _exit(126);
      if (input > 2) close(input);
      if (subproc_stdout_fd > 2) close(subproc_stdout_fd);
    }
    if (sigprocmask(SIG_SETMASK, &set->old_mask_, nullptr) < 0) _exit(126);
    execl("/system/bin/sh", "sh", "-c", cmd, (char*)nullptr);
    _exit(127);
  }
''' + code[end:])


def api26_libuv(text):
    # Older libuv already excludes this implementation on every non-Apple host.
    if '#if defined(UV_USE_APPLE_POSIX_SPAWN)' in text:
        return text
    # Recent libuv builds the posix_spawn fast path even when its runtime
    # probe selects fork. API 26 has no declarations for those functions.
    init = 'static uv_once_t posix_spawn_init_once = UV_ONCE_INIT;'
    if init not in text or 'static void uv__spawn_init_posix_spawn(void)' not in text:
        return text
    start = text.index(init)
    end = text.index('} posix_spawn_fncs;', start) + len('} posix_spawn_fncs;')
    impl = text.index('static void uv__spawn_init_posix_spawn(void)', end)
    fallback = text.index('static int uv__spawn_and_init_child_fork(', impl)
    call = text.index('  uv_once(&posix_spawn_init_once, uv__spawn_init_posix_spawn);', fallback)
    pipe = text.index('  /* This pipe is used by the parent', call)
    return text[:start] + text[end:impl] + text[fallback:call] + text[pipe:]


def patch_cmake(src):
    # Legacy exec_program launches uname through a hard-coded Unix shell.
    command = src / 'Source/cmExecProgramCommand.cxx'
    if command.exists():
        command.write_text(command.read_text().replace('"/bin/sh"', '"/system/bin/sh"'))
    # bionic added iconv in API 28. CMake 4.5 overrides the cache option
    # in the parent scope, so select libarchive's no-iconv path there.
    utilities = src / 'Source/Modules/CMakeBuildUtilities.cmake'
    if utilities.exists():
        utilities.write_text(utilities.read_text().replace('set(ENABLE_ICONV ON)', 'set(ENABLE_ICONV OFF)'))
    # 64-bit bionic already has wide off_t. Android's separate libarchive
    # compatibility header is not distributed in the upstream tarball.
    la = src / 'Utilities/cmlibarchive/libarchive'
    if la.exists():
        (la / 'android_lf.h').write_text('#include <sys/types.h>\n')
    uv = src / 'Utilities/cmlibuv'
    if uv.exists():
        path = uv / 'CMakeLists.txt'
        text = path.read_text().replace('uv_libraries dl rt)', 'uv_libraries dl)')
        fixes = 'src/unix/pthread-fixes.c'
        if (uv / fixes).exists() and fixes not in text:
            text = text.replace('add_library(cmlibuv', f'list(APPEND uv_sources {fixes})\nadd_library(cmlibuv')
        path.write_text(text)
    # bionic does not expose the Linux pthread affinity API at API 26.
    for path in (uv / 'src/unix/process.c', src / 'Source/cmAffinity.cxx'):
        if path.exists():
            text = path.read_text().replace('defined(__linux__) || defined(__FreeBSD__)',
                                            'defined(__FreeBSD__)')
            path.write_text(api26_libuv(text) if path.name == 'process.c' else text)
    path = src / 'Modules/CMakeDetermineSystem.cmake'
    text = path.read_text()
    # Standalone Android installations have no Termux PREFIX or API header.
    text = text.replace('if(NOT DEFINED CMAKE_SYSTEM_VERSION)\n        set(_ANDROID_API_LEVEL_H',
                        'if(NOT DEFINED CMAKE_SYSTEM_VERSION AND EXISTS "$ENV{PREFIX}/include/android/api-level.h")\n        set(_ANDROID_API_LEVEL_H')
    path.write_text(text)


def compile_project(src, build, prefix, ndk, tls, jobs):
    tc = ndk / 'toolchains/llvm/prebuilt/linux-x86_64'
    cc = tc / 'bin/aarch64-linux-android26-clang'
    flags = f'-ffile-prefix-map={src.parent}=. -Wno-unused-command-line-argument'
    compat = src.parent / 'api26.o'
    run(cc, '-c', '-fPIC', '-fvisibility=hidden', Path(__file__).with_name('api26.c'), '-o', compat)
    opts = dict(CMAKE_C_COMPILER=cc, CMAKE_CXX_COMPILER=str(cc)+'++', CMAKE_ASM_COMPILER=cc,
                CMAKE_AR=tc/'bin/llvm-ar', CMAKE_RANLIB=tc/'bin/llvm-ranlib', CMAKE_STRIP=tc/'bin/llvm-strip',
                CMAKE_SYSTEM_NAME='Linux', CMAKE_SYSTEM_PROCESSOR='aarch64', CMAKE_SYSROOT=tc/'sysroot',
                CMAKE_FIND_ROOT_PATH_MODE_LIBRARY='ONLY', CMAKE_FIND_ROOT_PATH_MODE_INCLUDE='ONLY',
                CMAKE_FIND_ROOT_PATH_MODE_PACKAGE='ONLY', CMAKE_FIND_ROOT_PATH_MODE_PROGRAM='NEVER',
                CMAKE_BUILD_TYPE='MinSizeRel', CMAKE_INSTALL_PREFIX=prefix, BUILD_TESTING='OFF',
                BUILD_SHARED_LIBS='OFF', CMAKE_C_FLAGS=flags, CMAKE_CXX_FLAGS=flags,
                CMAKE_EXE_LINKER_FLAGS=f'{compat} -pie -static-libstdc++ -Wl,-z,max-page-size=16384',
                CMAKE_SKIP_RPATH='ON', CMAKE_POLICY_VERSION_MINIMUM='3.5')
    if src.name.startswith('cmake-'):
        opts.update(BUILD_CursesDialog='OFF', CMAKE_USE_OPENSSL='ON' if tls else 'OFF',
                    CMAKE_USE_SYSTEM_LIBRARIES='OFF', HAVE_GLIBC_STRERROR_R=0, HAVE_POSIX_STRERROR_R=1,
                    HAVE_POLL_FINE_EXITCODE=0, KWSYS_LFS_WORKS=1, KWSYS_LFS_WORKS__TRYRUN_OUTPUT='',
                    HAVE_POSIX_STRERROR_R__TRYRUN_OUTPUT='', HAVE_FSETXATTR_5=1, HAVE_FSETXATTR_6=0, HAVE_MEMMOVE=1,
                    HAVE_POSIX_SPAWNP=0, HAVE_LCHMOD=0, HAVE_NL_LANGINFO=0,
                    HAVE_FSETXATTR_5__TRYRUN_OUTPUT='', HAVE_FSETXATTR_6__TRYRUN_OUTPUT='')
        if tls:
            opts.update(OPENSSL_INCLUDE_DIR=tls/'include', OPENSSL_SSL_LIBRARY=tls/'lib/libssl.a',
                        OPENSSL_CRYPTO_LIBRARY=tls/'lib/libcrypto.a', OPENSSL_USE_STATIC_LIBS='ON')
    else:
        opts.update(NINJA_BUILD_BINARY='ON', NINJA_BUILD_TESTS='OFF')
    run('cmake', '-S', src, '-B', build, '-G', 'Ninja', *(f'-D{k}={v}' for k,v in opts.items()))
    run('cmake', '--build', build, '-j', str(jobs))
    run('cmake', '--install', build, '--strip')
