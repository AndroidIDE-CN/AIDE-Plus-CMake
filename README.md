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
- **OpenSSL 3.5.10** (from 3.18.1 in this batch): official source with a pinned GitHub SHA-256. CMake 3.6.0 and
  3.10.2 bundle older curl code incompatible with this OpenSSL. Use a newer CMake for built-in HTTPS downloads.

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
The current AIDE+ `ToolchainCatalog` reads a JSON array from its bundled `catalog.json`, so the upstream-facing adapter
must read this envelope's `packages` array (or add a remote-index wrapper) rather than pass the whole object to Gson.
Package entries must replace—not append beside—old CMake entries for versions that already have an ID or install
directory in the bundled catalog. For versions that have other providers, reconcile the IDs and `directoryName` so
`ToolchainCatalog`'s unique-ID check and `android-sdk/cmake/<directoryName>` stay unambiguous.

`ToolchainInstaller` already requires `bin/cmake` and `bin/ninja`, installs CMake under `android-sdk/cmake/<version>`,
and patches the **NDK's** CMake toolchain file to use the `linux-aarch64` host-tag directory on Android. No installer
change is required for this package layout. `CmakeToolchainSelection` already supplies a CMake 4 policy minimum for
legacy projects. Test the catalog merge and installation before switching the old provider entries.

### Runtime host compatibility

We checked real CMake projects with downloaded Homu 3.6.0, 3.10.2, 3.18.1, 3.22.1 and 4.1.2 executables. They report
`CMAKE_HOST_SYSTEM_NAME=Linux` for the pre-3.18 releases and `Android` from 3.18 onward. Kitware introduced Android
host detection in newer CMake source; the older source derives its name from `uname` and reports Linux. The package
build preserves this version-dependent behavior. In particular, the 4.1.2 package must report `Android`, matching
Homu 4.1.2; no AIDE+ host-name workaround is needed. If a future official tag changes that result, the arm64 smoke
test fails before publication and the difference must be resolved in AIDE+'s host handling rather than silently
rewriting the reported system name.

## Releases

`ci.yml` checks unit tests and the index schema. Following the verified
[4.1.2 canary](https://github.com/AndroidIDE-CN/AIDE-Plus-CMake/actions/runs/49297875107), `release.yml` checks
Kitware Releases daily at 03:17 UTC for stable versions, including patches on older branches. Each run selects up to 20
missing versions, with at most eight concurrent builds and a per-version lock. Each version must pass its own arm64
smoke test to publish. The final job rebuilds the index from all public releases even on partial failures or empty
plans. Dispatch with `version` blank for discovery, or specify one version and `force=true` to replace an existing
asset. Record persistent failures and reasons in `repository.json` under `skip` to exclude them from discovery.

Top-level token permissions are empty. Build and smoke jobs are read-only; only publishing and index-update jobs request
`contents: write`. Actions are pinned to commit SHA. Publishing can replace an asset only inside this repository's own
release; no external release is changed.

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
