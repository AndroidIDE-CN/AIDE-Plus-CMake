# Research notes / 调研记录

## Upstream inputs

| Component | Pinned source | Authentication |
|---|---|---|
| CMake | `https://github.com/Kitware/CMake/releases/download/v<VERSION>/cmake-<VERSION>.tar.gz` and `v<VERSION>` | The same official Release's `cmake-<VERSION>-SHA-256.txt`, exact basename; compare the GitHub release API digest when present. |
| Ninja | `ninja-build/ninja` `v1.13.2`, commit `3441b633c2fe2c494e958780ba0f4227b1327634` | Confirm the official Git ref names that commit; pin the codeload source archive SHA-256. Build from source because the official aarch64 Linux executable targets glibc, not Android. |
| Android NDK | Google's `android-ndk-r27d-linux.zip`; revision `27.3.13750724` | Google `repository2-3.xml` SHA-1: `22105e410cf29afcf163760cc95522b9fb981121`; assert `Pkg.Revision`. |
| OpenSSL | Official `openssl-3.5.10.tar.gz` | GitHub release digest: `809c73022dfbda5dc7c6c6908cb838d59cbbace61c02f4e6b5cbf0b3c456ca03`. |

CMake release lookup and the SHA file download happen at build time. CMake source archives are never accepted just because a
tag name or asset URL looks right. NDK and OpenSSL pins are in `sources.json`; Ninja's official tag, commit and download
digest are in that same file.

## AIDE+ source findings (read-only)

The queried CodeGraph source shows:

* `ToolchainInstaller.installed()` checks CMake packages for both `bin/cmake` and `bin/ninja`.
* `ToolchainPackage.directory()` selects `android-sdk/<kind>/<directoryName-or-version>`; CMake is `kind=cmake`.
* `ToolchainInstaller.install()` runs `cmake --version` and `ninja --version` before committing an unpacked CMake package.
* The CMake 4 policy fallback is already in `CmakeToolchainSelection`.
* The current bundled `ToolchainCatalog` reads an array from `catalog.json`; the remote index object therefore needs an
  adapter that selects `packages`. Existing same-version IDs and directories must be replaced or disambiguated.
* NDK-only source patching adds the `CMAKE_HOST_SYSTEM_NAME STREQUAL Android` arm and chooses `linux-aarch64`; it is not
  a CMake package patch and does not change CMake's runtime system-name report.

Files were only queried/read under `D:/AndroidStudio/AIDE-Plus-Private`; no Gradle, source write, or branch operation was
performed there. That worktree already had an unrelated untracked `idx.json`; it was left untouched.

## Runtime host name

On 2026-12-14 we downloaded Homu Android archives and configured the same minimal project with each complete install tree
under QEMU user emulation. Observed stdout:

| Homu tag | `CMAKE_HOST_SYSTEM_NAME` |
|---|---|
| 3.6.0 | Linux |
| 3.10.2 | Linux |
| 3.18.1 | Android |
| 3.22.1 | Android |
| 4.1.2 | Android |

The difference is in upstream CMake's Android host detection, not AIDE+'s NDK `android.toolchain.cmake` patch. The build
does not replace `CMAKE_HOST_SYSTEM_NAME`. The packaged 4.1.2 host assertion is Android; the legacy 3.6/3.10 source
lineage remains Linux. The arm64 artifact smoke runs the installed executable rather than inferring this from source.

## Homu 4.1.2 tree comparison

Command/method: download `HomuHomu833/cmake-custom` release 4.1.2 `cmake-aarch64-linux-android.tar.xz`, verify its API
SHA-256 `3b40b375ac467a5d8edc6098f8c9aba066a54b9ae8932997fc6fef0292bb5131`, unpack and inventory regular paths; compare
with a CMake 4.1.2 `cmake --install` tree. Homu contains 3,913 regular files. CMake's 4.1 documentation paths, executable
names and CMake/Ninja install layout are used here. Homu additionally contains these two source-control metadata files,
which are intentionally omitted:

* `share/cmake-4.1/Modules/Internal/CPack/.gitattributes`
* `share/cmake-4.1/Templates/.gitattributes`

Our package additionally includes `NOTICE-ANDROID.txt` and `licenses/`; the four host tools have independently compiled
Android PIE bytes, so matching filenames must not be interpreted as binary equality. The final 4.1.2 package inventory
and digest are recorded in `RESULTS.md` after a completed build/release.

## Reference repository

Inspected `AIDE-Plus-Tools` README, CI/release workflows and index updater for report structure, least-privilege jobs,
serial release planning and index regeneration. Inspected (but did not copy) `HomuHomu833/cmake-custom` release
`4.1.2`, `scripts/build.sh`, `scripts/make-cmake.sh`, the Android workflow, and its CMake/Ninja runtime layout. The
Homu repository declares MIT for its scripts. This project independently implements Android API-26 dynamic PIE builds;
it does not reuse the Homu build scripts, patches or artifacts.

## Toolchain references

* [CMake releases](https://github.com/Kitware/CMake/releases) and [Android toolchain manual](https://cmake.org/cmake/help/latest/manual/cmake-toolchains.7.html)
* [Ninja releases](https://github.com/ninja-build/ninja/releases)
* [Android NDK r27d revision history](https://developer.android.com/ndk/downloads/revision_history)
* [Termux Docker](https://github.com/termux/termux-docker) documents its Android userspace/linker and non-root entrypoint.
* [GitHub Actions permissions/workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)
* [Homu CMake releases](https://github.com/HomuHomu833/cmake-custom/releases)

For old CMake releases imported to GitHub later than their upstream release, the source date falls back to the official tag commit date if the GitHub release timestamp differs by more than a year. CMake 3.6.0's tag commit is dated 2016-07-07; the GitHub release page was created in 2018.
