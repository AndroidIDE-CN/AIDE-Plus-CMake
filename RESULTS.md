# AIDE-Plus-CMake release report

Updated after a completed canary and each initial release batch.

## Repository and workflow

* Repository: <https://github.com/AndroidIDE-CN/AIDE-Plus-CMake>
* Main-branch index: <https://raw.githubusercontent.com/AndroidIDE-CN/AIDE-Plus-CMake/main/index.json>
* CI: `.github/workflows/ci.yml` — unit tests and index validation.
* Release: `.github/workflows/release.yml` — manual canary; after validation, daily planning can be enabled; no more than
  20 versions per run.
* Package/smoke: `.github/workflows/package.yml` — source cross-build on x86_64 then smoke on native arm64 Android
  userspace before any Release is published.

## Release ledger

No canary has been run yet. A version is listed here only after its public asset, digest, size, arm64 smoke result and
Actions run are observed.

| Tag | Asset | SHA-256 | Bytes | Smoke | Actions run |
|---|---|---|---:|---|---|
| (pending) | | | | | |

First canary: CMake 4.1.2. Planned unique versions (newest first):

`4.5.1, 4.1.2, 4.1.1, 4.1.0, 4.0.3, 4.0.2, 3.31.6, 3.31.5, 3.31.4, 3.31.1, 3.31.0, 3.30.5, 3.30.4, 3.30.3, 3.29.3, 3.25.1, 3.22.1, 3.18.1, 3.10.2, 3.6.0`.

## Verification and integration notes

* The caller AIDE+ repository remains read-only. Its current `ToolchainCatalog` consumes a JSON array; adapt the remote
  `index.json` object's `packages` array. Replace old entries with matching `id`/version/directory rather than append
  duplicates. Install path: `android-sdk/cmake/<version>`.
* `ToolchainInstaller` requires `bin/cmake` and `bin/ninja`; package root and file names satisfy that contract. Its NDK
  host tag patch is separate from the runtime CMake host name.
* Observed Homu host names by version and 4.1.2 tree comparison: [`docs/research.md`](docs/research.md).
* Versions that fail build or smoke are recorded with the observed log/error and are not retried indefinitely.
