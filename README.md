# AIDE-Plus-CMake

[简体中文](README.zh-CN.md)

Builds official Kitware CMake source releases for **aarch64 Android** and includes Ninja in the same package.
See [`index.json`](index.json) for the AIDE+ package feed and [RESULTS.md](RESULTS.md) for initial verification.

## Package and runtime

Each asset is `cmake-<version>-aarch64-linux-android.tar.xz`, with exactly one root directory `cmake-<version>/` and
the installer layout `bin/cmake`, `bin/ctest`, `bin/cpack`, `bin/ninja`, documentation, licenses and
`NOTICE-ANDROID.txt`. AIDE+ installs it at `android-sdk/cmake/<version>`. The index's additional `ninja` field records
the bundled Ninja release.

Executables are arm64 Android **dynamic PIEs**, built with the official Android NDK r27d at API 26. Their interpreter is
`/system/bin/linker64`; C++ runtime and optional OpenSSL are linked statically, so dynamic dependencies are limited to
Android system libraries. `api26.c` supplies compatibility entry points for optional newer bionic APIs. Ninja starts
commands with `/system/bin/sh` and uses `fork`/`exec`; Android 8 does not provide the `posix_spawn` API used by the
unmodified Ninja 1.13 sources. No glibc or static host executable is used, so CMake can run under PRoot, uProot, or a
direct Android linker without relying on a glibc rootfs.

## Sources and verification

- **CMake**: exact official `Kitware/CMake` release tarball and tag. The packager downloads that release's
  `cmake-<version>-SHA-256.txt`, requires one exact filename match, and checks the archive SHA-256 before extraction.
- **Ninja 1.13.2**: source at the pinned upstream `ninja-build/ninja` release tag and commit; the tag-to-commit mapping and
  downloaded source archive SHA-256 are verified.
- **NDK r27d / 27.3.13750724**: the archive SHA-1 is pinned from Google's `repository2-3.xml`; `source.properties` must
  report the exact revision.
- **OpenSSL 3.5.10** is built from a pinned official release starting with CMake 3.18. For compatibility with legacy
  curl and libarchive, the 3.6–3.17 series omit built-in HTTPS downloads. Use 3.18 or newer for HTTPS.
  API 26 lacks `iconv`, which limits filename conversion for legacy character sets in newer libarchive builds.

Before a release can be published, the build checks every packaged ELF with `readelf`: AArch64 ELF64, PIE, the Android
linker, allowed `NEEDED` libraries, no RPATH/RUNPATH, and all imported symbols present in the NDK API-26 stubs. The
archive has one root and deterministic paths, permissions, uid/gid and timestamps. It is created twice and the resulting
SHA-256 values must match.

The arm64 smoke test uses the pinned aarch64 `termux/termux-docker` userspace (not a glibc distribution). It checks
`cmake`, `ctest`, `cpack` and Ninja versions; configures an actual CMake project with the bundled Ninja; checks the
expected runtime `CMAKE_HOST_SYSTEM_NAME`; then builds a custom target that starts `/system/bin/sh` and executes
`cmake -E copy`. A test that merely prints `--version` is not sufficient for publication.

For CMake 4.1.2 the unpacked Homu package contains 3,913 regular files. Its installed tools comprise CMake's four
executables and documentation; this build keeps that install layout and adds `NOTICE-ANDROID.txt` plus explicit
component-license copies. The only extra files in the Homu package's tool tree are
`share/cmake-4.1/Modules/Internal/CPack/.gitattributes` and `share/cmake-4.1/Templates/.gitattributes`; they are Git
metadata, not runtime inputs. The four executable files are rebuilt for Android rather than copied from Homu. See
[`docs/research.md`](docs/research.md) for the reproducible comparison method and the host-name findings.

This repository uses MIT for its scripts and documentation. Package notices and license texts travel with every asset.
The HomuHomu833 CMake package and build scripts were inspected as an implementation reference only; their scripts,
patches, and built binaries are not copied here.

## Index and AIDE+ integration

Stable URL: <https://raw.githubusercontent.com/AndroidIDE-CN/AIDE-Plus-CMake/main/index.json>. It is generated from all
public releases, includes upstream and package hashes/sizes, archive root, `minApi`, prerelease state, provenance,
packager commit/date and Ninja version, and sorts CMake versions newest first. It uses the field names understood by
`ToolchainPackage` plus the outer `format`/`repository`/`packages` envelope used by the shared index specification.
AIDE+ reads the remote feed directly, so installing a new version requires no app update. Each CMake package has
`companions: []` because Ninja is bundled. The index generator supplies this field for earlier releases as well.

`ToolchainInstaller` already requires `bin/cmake` and `bin/ninja`, installs CMake under `android-sdk/cmake/<version>`,
and patches the **NDK's** CMake toolchain file to use the `linux-aarch64` host-tag directory on Android. No installer
change is required for this package layout. `CmakeToolchainSelection` already supplies a CMake 4 policy minimum for
legacy projects.

### Runtime host compatibility

Homu 3.6.0 and 3.10.2 reported `CMAKE_HOST_SYSTEM_NAME=Linux` in real projects. Homu 3.18.1, 3.22.1 and 4.1.2
reported `Android`. Kitware checks `__ANDROID__` starting with
[3.17.0](https://github.com/Kitware/CMake/blob/v3.17.0/Source/cmStateSnapshot.cxx). The smoke test requires Linux
through 3.16 and Android from 3.17. If this changes upstream, publication stops for review of AIDE+ host handling.

## Releases

When run manually from the Actions tab (there is no schedule), `release.yml` checks all public stable Kitware releases and Google's
[`repository2-3.xml`](https://dl.google.com/android/repository/repository2-3.xml). It combines these sets.

- All stable releases of 4.x and every later major, including `.0` and every patch. Drafts, previews and RCs are excluded.
- The highest stable patch of each 3.x minor starting with 3.6. Later fixes on older branches enter the queue
  automatically. Previously published packages stay available.
- SDK `cmake` packages plus any supplemental `initial` entries in `repository.json`. The fourth SDK build component
  is dropped and `3.6.4111459` maps to `3.6.0`. Each version must match a stable Kitware release.

Discovery removes published versions, permanent `skip` entries and retries on hold. It takes up to 20 versions in
numeric descending order, with eight concurrent builds and per-version locking. Later manual runs drain the backlog.
Future major releases inherit the latest recipe. Every version independently passes ELF, reproducibility and arm64
smoke checks before publishing. Even a partial failure or empty plan triggers an index rebuild from all public releases.
`ci.yml` and the index job validate the schema and uniqueness. The index job also rejects loss of an existing package.

### Failures and manual recovery

[`failed.json`](failed.json) records attempt counts, UTC timestamps, diagnostics and links to the failed jobs and runs.
Scheduled retries wait at least 24 hours after each failure. After three failures in total the version goes on `manual`
hold. The workflow opens a [build-failure issue](https://github.com/AndroidIDE-CN/AIDE-Plus-CMake/issues?q=label%3Abuild-failure)
per version, comments on further failures, then clears the record and closes the issue on successful publication.
For a permanent exclusion, record the version, specific reason and failed run URL under `skip` in `repository.json`.

After inspecting the logs and merging a fix into `main`, use Actions → release → Run workflow or the CLI.

```sh
gh workflow run release.yml --ref main                         # normal discovery
gh workflow run release.yml --ref main -f version=3.17.5       # one unpublished version, including manual holds
gh workflow run release.yml --ref main -f retry_failed=true    # include early retries, keep manual holds
gh workflow run release.yml --ref main -f version=3.17.5 -f force=true  # replace this repository's asset in place
```

Top-level permissions are empty. Build and smoke jobs are read-only. Only publish and index jobs request `contents: write`.
The index job uses `actions: read` for failure diagnostics. Only the issue job has `issues: write`. Actions are SHA-pinned.

## Build locally

Ubuntu 24.04, Python 3.12+, CMake, Ninja, curl, unzip, xz-utils, make, `readelf`, and an Android NDK are required. For a
local NDK path:

```sh
python3 -m unittest discover -s tests -v
python3 -m packager check
python3 -m packager plan
python3 -m packager build 4.1.2 --ndk /path/to/android-ndk-r27d --jobs 4 --out out
```

To exercise an emitted artifact on a native arm64 machine with Docker:

```sh
python3 -m packager verify 4.1.2 --out out
python3 -m packager smoke 4.1.2 --out out
```

## License

The packager is [MIT-licensed](LICENSE). Each upstream component's copyright and license information is included in the
asset under `licenses/` and referenced by `NOTICE-ANDROID.txt`.
